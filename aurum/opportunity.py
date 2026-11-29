"""Opportunity intelligence: how good was an opportunity BEFORE its outcome was known?

The lab's other modules ask why trades lose. This module asks a different question: given only
what was knowable at the decision bar, how good was the opportunity, and does that estimate
hold up on data the estimator never saw? A loss is never treated as proof of a bad signal.

1. path_labels    first-passage outcomes on the M15 path (+1R before -1R, +2R before -1R),
                  48-hour MFE/MAE, follow-through, immediate invalidation, false-breakout return,
                  stop bar inside a news window, and an hourly R path for shape clustering.
2. anatomy        an outcome anatomy for every candidate (how it succeeded or failed), each with
                  a measurable definition. This is ex-post: it explains, it never filters.
3. archetypes     extra ex-ante failure archetypes (regime transitions, weak displacement,
                  repeated rejection at the level ahead, stop inside the signal bar's noise,
                  stop sized for calmer volatility). Built from decision-time columns only.
4. quality model  anchored walk-forward gradient boosting with a 72h embargo. For every test year
                  the models train only on candidates that closed before it, and the probability
                  models are calibrated with isotonic regression on the two years before it,
                  using a model trained before those two years. Estimates: P(+1R first),
                  P(+2R first), E[net R], E[MFE], E[MAE], P(follow-through), P(invalidation).
                  Setup quality (market state only) is kept apart from execution quality
                  (entry location, stop placement, cost share of the risk).
5. evaluation     decile tables, precision among the top, recall of strong opportunities, false
                  rejection rate, calibration (Brier, ECE), cost stress, selection-size
                  neighbourhood, regime x direction, all on design splits only.
6. gate           a pre-registered gate on validation. The holdout is scored once per model
                  family, ever; after that, model changes are judged on forward data only.
7. quadrants      good/bad opportunity x won/lost, with the anatomy of each.

Nothing here touches signals.py, places orders or connects to a broker.
"""
from __future__ import annotations

import hashlib
import json
import time

import numpy as np
import pandas as pd

from .config import STORE, CACHE, SPLITS, DESIGN_SPLITS, DEFAULT, EMBARGO_HOURS
from .discovery import NUMERIC_FEATURES
from .taxonomy import M as MISTAKES, BREAK
from .stats import summarise, welch, jsonable

HORIZON_H = 48          # same as the trade time stop
FOLLOW_H = 6            # follow-through: +1R within 6 hours of the fill
INVALID_H = 2           # immediate invalidation: -1R within 2 hours with no meaningful progress first
PATH_HOURS = 24         # hourly R path used for shape clustering
STRONG = "hit2"         # a "strong opportunity" reached +2R before -1R

EX_ANTE_FLAGS = [f"flag_{m.id}" for m in MISTAKES if m.phase == "ex_ante"]
ENTRY_FLAGS = [f"flag_{m.id}" for m in MISTAKES if m.phase == "ex_ante" and m.family == "Entry location"]

# ------------------------------------------------------------------ 1. path labels


def path_labels(T: pd.DataFrame, path) -> pd.DataFrame:
    """First-passage and path-shape labels for every filled candidate.

    Everything is measured from the fill (entry mid price) in units of the planned risk, on the
    path bars after the fill, over a fixed 48-hour horizon that does not depend on how the trade
    was managed. Ties inside one bar count against the trade (stop first), like the simulator.
    """
    t, h, l, c, news = path.t, path.h, path.l, path.c, path.news
    n_path = len(t)
    hz = np.timedelta64(HORIZON_H, "h")
    out = {k: np.full(len(T), np.nan) for k in
           ("hit1", "hit2", "mfe48", "mae48", "h_to_1r", "h_to_stop", "mfe6", "ft", "inv", "stop_news")}
    k0 = T["fill_idx"].astype(int).values
    mid, risk, d = T["entry_mid"].values, T["risk"].values, T["direction"].values
    ft_ = T["fill_time"].values.astype("datetime64[ns]")
    ends = np.searchsorted(t, ft_ + hz, side="left")
    for i in range(len(T)):
        a, b = k0[i], min(max(ends[i], k0[i] + 1), n_path)
        if d[i] > 0:
            fav, adv = (h[a:b] - mid[i]) / risk[i], (mid[i] - l[a:b]) / risk[i]
        else:
            fav, adv = (mid[i] - l[a:b]) / risk[i], (h[a:b] - mid[i]) / risk[i]
        js = np.flatnonzero(adv >= 1.0)
        j1, j2 = np.flatnonzero(fav >= 1.0), np.flatnonzero(fav >= 2.0)
        s = js[0] if len(js) else 10 ** 9
        out["hit1"][i] = float(len(j1) > 0 and j1[0] < s)
        out["hit2"][i] = float(len(j2) > 0 and j2[0] < s)
        upto = min(s + 1, len(fav))                       # the trade is over once the stop is hit
        out["mfe48"][i] = fav[:upto].max()
        out["mae48"][i] = min(adv[:upto].max(), 1.0) if s < 10 ** 9 else adv.max()
        tt = (t[a:b] - t[a]) / np.timedelta64(1, "h")
        out["h_to_1r"][i] = tt[j1[0]] if len(j1) and j1[0] < s else np.nan
        out["h_to_stop"][i] = tt[s] if s < 10 ** 9 else np.nan
        w6 = tt < FOLLOW_H
        out["mfe6"][i] = fav[w6 & (np.arange(len(fav)) < upto)].max() if w6.any() else 0.0
        out["ft"][i] = float(len(j1) > 0 and j1[0] < s and tt[j1[0]] < FOLLOW_H)
        # the stop bar itself is excluded: a tie inside one bar is resolved stop-first
        inv = s < 10 ** 9 and tt[s] < INVALID_H and (fav[:s].max() if s > 0 else 0.0) < 0.25
        out["inv"][i] = float(inv)
        out["stop_news"][i] = float(s < 10 ** 9 and bool(news[a + s]))
    L = pd.DataFrame(out)
    L.insert(0, "trade_id", T["trade_id"].values)
    # hourly R path (close-based, unconditional) for shape clustering and false-break checks
    hrs = np.arange(1, PATH_HOURS + 1) * np.timedelta64(1, "h")
    q = (ft_[:, None] + hrs[None, :]).ravel()
    j = np.clip(np.searchsorted(t, q, side="left") - 1, 0, n_path - 1).reshape(len(T), PATH_HOURS)
    rp = d[:, None] * (c[j] - mid[:, None]) / risk[:, None]
    for k in range(PATH_HOURS):
        L[f"p{k + 1}"] = np.clip(rp[:, k], -3, 3).astype(np.float32)
    ref = T["ref_level"].values
    back = (d[:, None] * (c[j[:, :3]] - ref[:, None]) < 0).any(axis=1)
    L["false_break"] = (T["setup"].isin(BREAK).values & back).astype(float)
    return L


# ------------------------------------------------------------------ 2. outcome anatomy

ANATOMY = [
    # (id, name, definition) in priority order; the first that applies wins
    ("W1", "Clean follow-through", "Won, and never went more than 0.5R against the entry."),
    ("W2", "Won after heat", "Won after going at least 0.5R against the entry first."),
    ("W3", "Small time-out gain", "Closed at the 48-hour time stop with a gain."),
    ("F1", "News shock", "Stopped out on a bar inside an FOMC, CPI or jobs-report window."),
    ("F2", "Gap through the stop", "Gross loss beyond 1.15R: price jumped past the stop."),
    ("F3", "False breakout", "A breakout setup whose price closed back across the broken level "
                             "within 3 hours, then lost."),
    ("F4", "Stop hunt", "Stopped out, then price reached the original target within 24 hours."),
    ("F5", "Immediate invalidation", "Stopped within 2 hours without ever reaching +0.25R."),
    ("F6", "Failed follow-through", "Reached at least +1R, then reversed into a loss."),
    ("F7", "Faded after a start", "Reached +0.5R to +1R, then reversed into a loss."),
    ("F8", "Never got going", "Never reached +0.5R and lost (after the first 2 hours)."),
    ("F9", "Time decay", "Closed at the 48-hour time stop with a loss."),
]
ANATOMY_NAME = {a: n for a, n, _ in ANATOMY}


def anatomy(T: pd.DataFrame) -> pd.Series:
    r, mfe, mae = T["r"].values, T["mfe_r"].values, T["mae_r"].values
    timed = (T["exit_reason"] == "time").values
    win = r > 0
    conds = [
        win & ~timed & (mae < 0.5),
        win & ~timed,
        win & timed,
        ~win & (T["stop_news"].values == 1),
        ~win & (T["r_gross"].values < -1.15),
        ~win & (T["false_break"].values == 1),
        ~win & T["post_hit_target"].fillna(False).astype(bool).values,
        ~win & (T["inv"].values == 1),
        ~win & ~timed & (mfe >= 1.0),
        ~win & ~timed & (mfe >= 0.5),
        ~win & ~timed,
        ~win & timed,
    ]
    return pd.Series(np.select(conds, [a for a, _, _ in ANATOMY], "F8"), index=T.index)


# ------------------------------------------------------------------ 3. extra ex-ante archetypes

ARCHETYPES = [
    ("A1", "Trend just turned to range", "The daily regime reads ranging now but trending 5 trading days ago."),
    ("A2", "Range just turned to trend", "The daily regime reads trending now but ranging 5 trading days ago."),
    ("A3", "Weak displacement", "A continuation setup whose signal bar is small (under 0.8 ATR) "
                                "with a body under half its range."),
    ("A4", "Repeatedly defended level ahead", "The next opposing level has been touched 3+ times "
                                               "and sits within 1 ATR of the entry."),
    ("A5", "Stop inside the signal bar's noise", "The stop is closer than the signal bar's own range."),
    ("A6", "Stop sized for calmer volatility", "Hourly volatility is expanding (ATR ratio above 1.4) "
                                               "and the stop is under 1 ATR."),
    ("A7", "Reversal into a strong move", "A reversal or mean-reversion setup taken against a move of "
                                          "more than 3 ATR over the last 6 hours."),
]
ARCH_NAME = {a: n for a, n, _ in ARCHETYPES}


def add_archetypes(T: pd.DataFrame, f: pd.DataFrame) -> pd.DataFrame:
    """Decision-time archetype flags. Every input is a column of the decision frame at the
    decision bar (or earlier), so the flags pass the same truncation audit as the frame."""
    rc = f["regime_char"]
    prev = rc.shift(120).values                      # 5 trading days of H1 bars earlier
    idx = T["idx"].astype(int).values
    now, before = rc.values[idx], prev[idx]
    fam = T["family"].values
    T = T.copy()
    T["arch_A1"] = ((now == "ranging") & (before == "trending")).astype(int)
    T["arch_A2"] = ((now == "trending") & (before == "ranging")).astype(int)
    T["arch_A3"] = ((fam == "continuation") & (T["range_atr"] < 0.8) & (T["body_frac"] < 0.5)).astype(int)
    T["arch_A4"] = ((T["opp_touches"] >= 3) & (T["room_fwd"] < 1.0)).astype(int)
    T["arch_A5"] = (T["stop_atr"] < T["range_atr"]).astype(int)
    T["arch_A6"] = ((T["atr_ratio"] > 1.4) & (T["stop_atr"] < 1.0)).astype(int)
    T["arch_A7"] = ((fam != "continuation") & (T["rel_mom6"] < -3.0)).astype(int)
    # execution inputs known when the order is sent
    c = DEFAULT.costs
    news = (T["event"].fillna("") != "").values
    spread = np.array([c.spread(p, n) for p, n in zip(T["close"].values, news)])
    slip = np.array([c.slippage(a, n) for a, n in zip(T["atr"].values, news)])
    plan_risk = (T["plan_entry"] - T["stop"]).abs().clip(lower=1e-9)
    T["cost_frac"] = (spread + 2 * slip) / plan_risk
    T["entry_ext"] = T["direction"] * (T["plan_entry"] - T["ref_level"]) / T["atr"]
    return T


ARCH_FLAGS = [f"arch_{a}" for a, _, _ in ARCHETYPES]

# ------------------------------------------------------------------ 4. quality model

CODES = {
    "family": {"continuation": 0, "reversal": 1, "mean_reversion": 2},
    "session": {"asia": 0, "london": 1, "ny_overlap": 2, "ny_late": 3, "rollover": 4},
    "regime_trend": {"bear": -1, "neutral": 0, "bull": 1, "unknown": 0},
    "regime_vol": {"lowvol": 0, "midvol": 1, "highvol": 2},
    "regime_char": {"ranging": 0, "trending": 1},
}
EXEC_FEATURES = ["stop_atr", "room_in_r", "room_in_r_htf", "rel_dist_ema20", "rel_pos20", "fwd_wick",
                 "cost_frac", "entry_ext", "flag_V3", "flag_V4", "arch_A5", "arch_A6"] + ENTRY_FLAGS

MODEL_SPEC = {
    "version": 1,
    "learner": "HistGradientBoosting depth 3, lr 0.05, 150 iterations, min leaf 200, l2 1.0",
    "calibration": "isotonic, fitted on the two years before each test year with a model trained before them",
    "walk_forward": "anchored, yearly, 72h embargo on exit time, first test year 2011",
    "universe": "all 18 lab setups x both directions, archive (2003-07) excluded",
    "targets": ["hit1", "hit2", "ft", "inv", "r", "r_setup", "mfe48", "mae48", "anat"],
    "decile_cutoffs": "from in-sample predictions on the last two training years (prior data only)",
}

GATE = {
    "description": "Pre-registered 2026-11-28 before the model was first run. Scored on walk-forward "
                   "predictions for the validation split (2018-21). Top = deciles 8-10 (top 30%).",
    "top_minus_all_min": 0.05,     # R per trade
    "top_minus_all_t": 2.0,
    "top_avg_r_min": 0.0,          # the selected set must be net positive after costs
    "spearman_min": 0.6,           # decile number vs average R
    "ece_p1_max": 0.05,
    "discovery_oos_same_sign": True,   # 2011-17 walk-forward years must agree in sign
}


def feature_list(T: pd.DataFrame, setup_only: bool = False) -> list[str]:
    feats = [c for c in NUMERIC_FEATURES if c in T] + ["hour", "dow", "direction"]
    feats += [f"{k}_code" for k in CODES]
    feats += [c for c in EX_ANTE_FLAGS + ARCH_FLAGS + ["cost_frac", "entry_ext"] if c in T]
    feats += sorted(c for c in T if c.startswith("ctx_"))   # market-specific context (other markets only)
    if setup_only:
        feats = [c for c in feats if c not in EXEC_FEATURES]
    # a feature with no values at all (volume on markets without it) cannot be binned
    feats = [c for c in feats if c not in T or T[c].notna().any()]
    return list(dict.fromkeys(feats))


def model_id() -> str:
    key = json.dumps({"spec": MODEL_SPEC, "gate": GATE, "arch": ARCHETYPES, "anat": ANATOMY}, sort_keys=True)
    return "Q" + hashlib.sha1(key.encode()).hexdigest()[:10]


def prepare(T: pd.DataFrame) -> pd.DataFrame:
    d = T.copy()
    for k, m in CODES.items():
        d[f"{k}_code"] = d[k].map(m).fillna(-1).astype(int) if k in d else -1
    for c in EX_ANTE_FLAGS + ARCH_FLAGS:
        if c in d:
            d[c] = d[c].fillna(0).astype(int)
    if "r" in d:
        d["r_clip"] = d["r"].clip(-1.5, 2.5)
    if "anatomy" in d:
        d["anat_group"] = d["anatomy"].map(ANAT_GROUP).fillna("never got going")
    return d


def _fit(kind: str, X, y, seed: int = 0):
    from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
    kw = dict(max_depth=3, learning_rate=0.05, max_iter=150, min_samples_leaf=200,
              l2_regularization=1.0, random_state=seed, early_stopping=False)
    m = HistGradientBoostingClassifier(**kw) if kind == "cls" else HistGradientBoostingRegressor(**kw)
    return m.fit(X, y)


ANAT_GROUP = {"W1": "worked", "W2": "worked", "W3": "worked", "F5": "invalidated at once",
              "F6": "faded after a start", "F7": "faded after a start", "F8": "never got going",
              "F9": "never got going", "F1": "shock, false break or hunt", "F2": "shock, false break or hunt",
              "F3": "shock, false break or hunt", "F4": "shock, false break or hunt"}

TARGETS = {  # name: (kind, column, feature set)
    "hit1": ("cls", "hit1", "full"), "hit2": ("cls", "hit2", "full"),
    "ft": ("cls", "ft", "full"), "inv": ("cls", "inv", "full"),
    "r": ("reg", "r_clip", "full"), "r_setup": ("reg", "r_clip", "setup"),
    "mfe48": ("reg", "mfe48", "full"), "mae48": ("reg", "mae48", "full"),
    "anat": ("multi", "anat_group", "full"),
}


def fit_models(d: pd.DataFrame, end: pd.Timestamp) -> dict:
    """Fit every target on candidates that closed at least the embargo before ``end``.

    Probability targets are calibrated with isotonic regression: a second model trained on data
    that closed before ``end - 2 years`` predicts the two years before ``end``, and the mapping
    from its raw scores to observed rates is applied to the main model.
    """
    from sklearn.isotonic import IsotonicRegression
    F = {"full": feature_list(d), "setup": feature_list(d, setup_only=True)}
    emb = pd.Timedelta(hours=EMBARGO_HOURS)
    cal_start = end - pd.DateOffset(years=2)
    tr = d[d["exit_time"] < end - emb]
    trA = d[d["exit_time"] < cal_start - emb]
    cal = d[(d["tc"] >= cal_start) & (d["exit_time"] < end - emb)]
    if len(trA) < 3000 or len(cal) < 500:
        return {}
    ym = {}
    for name, (kind, col, fs) in TARGETS.items():
        X = F[fs]
        m = _fit("cls" if kind != "reg" else "reg", tr[X], tr[col])
        iso = None
        if kind == "cls":
            mA = _fit(kind, trA[X], trA[col])
            iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(mA.predict_proba(cal[X])[:, 1], cal[col])
        ym[name] = (m, iso, X)
    # decile cutoffs from prior data only: in-sample predictions on the last two training years
    ref = tr[tr["tc"] >= cal_start]
    cuts = np.quantile(ym["r"][0].predict(ref[F["full"]]), np.linspace(0.1, 0.9, 9))
    return {"models": ym, "cuts": cuts, "end": str(end), "n_train": int(len(tr))}


def predict(M: dict, g: pd.DataFrame) -> pd.DataFrame:
    P = pd.DataFrame(index=g.index)
    for name, (m, iso, cols) in M["models"].items():
        Z = g.reindex(columns=cols)
        kind = TARGETS[name][0]
        if kind == "cls":
            P[name + "_raw"] = m.predict_proba(Z)[:, 1]
            P[name] = iso.predict(P[name + "_raw"])
        elif kind == "multi":
            pr = m.predict_proba(Z)
            P[name] = m.classes_[pr.argmax(axis=1)]
            P[name + "_conf"] = pr.max(axis=1)
        else:
            P[name] = m.predict(Z)
    P["decile"] = np.searchsorted(M["cuts"], P["r"].values, side="right") + 1
    P["exec_q"] = P["r"] - P["r_setup"]
    return P


def walk_forward(T: pd.DataFrame, first_year: int = 2011, keep_models: bool = False,
                 verbose: bool = True) -> tuple[pd.DataFrame, dict]:
    """Predictions for every candidate from models that never saw its year.

    Returns (predictions, models). ``models[year]`` holds the fitted models for that year
    (only when keep_models), so other candidate sets (the bot's trades, near misses) can be
    scored by exactly the model that was live for their year.
    """
    d = prepare(T[T["split"] != "archive"])
    years = sorted(int(y) for y in d["year"].unique() if y >= first_year)
    preds, models = [], {}
    for y in years:
        te = d[d["year"] == y]
        t0 = time.time()
        M = fit_models(d, pd.Timestamp(f"{y}-01-01"))
        if not M or not len(te):
            continue
        P = predict(M, te)
        P.insert(0, "trade_id", te["trade_id"].values)
        P["year"] = y
        preds.append(P.reset_index(drop=True))
        if keep_models:
            models[y] = M
        if verbose:
            print(f"[quality] {y}: train {M['n_train']:,}, test {len(te):,} in {time.time() - t0:.0f}s")
    return pd.concat(preds, ignore_index=True), models


def score_with(models: dict, X: pd.DataFrame, year_col: str = "year") -> pd.DataFrame:
    """Score an outside candidate set (e.g. the bot's trades) with the model live in its year."""
    d = prepare(X)
    out = [predict(models[int(y)], g) for y, g in d.groupby(year_col) if int(y) in models]
    return pd.concat(out) if out else pd.DataFrame()


# ------------------------------------------------------------------ 5. evaluation


def ece(p: np.ndarray, y: np.ndarray, bins: int = 10) -> float:
    edges = np.quantile(p, np.linspace(0, 1, bins + 1))
    b = np.clip(np.searchsorted(edges, p, side="right") - 1, 0, bins - 1)
    e = 0.0
    for k in range(bins):
        m = b == k
        if m.any():
            e += m.mean() * abs(p[m].mean() - y[m].mean())
    return float(e)


def reliability(p: np.ndarray, y: np.ndarray, bins: int = 10) -> list[dict]:
    edges = np.quantile(p, np.linspace(0, 1, bins + 1))
    b = np.clip(np.searchsorted(edges, p, side="right") - 1, 0, bins - 1)
    return [{"bin": int(k + 1), "pred": float(p[b == k].mean()), "obs": float(y[b == k].mean()), "n": int((b == k).sum())}
            for k in range(bins) if (b == k).any()]


def evaluate(D: pd.DataFrame) -> dict:
    """D = candidates with labels + walk-forward predictions, already restricted to one split."""
    if len(D) < 50:
        return {"n": int(len(D))}
    r = D["r"].values
    dec = []
    for k in range(1, 11):
        g = D[D["decile"] == k]
        if len(g):
            dec.append({"decile": k, "n": int(len(g)), "avg_r": float(g["r"].mean()), "win": float(g["win"].mean()),
                        "hit1": float(g["hit1"].mean()), "hit2": float(g["hit2"].mean()),
                        "pred_r": float(g["r_pred"].mean()), "pred_hit1": float(g["hit1_pred"].mean()),
                        "inv": float(g["inv"].mean()), "ft": float(g["ft"].mean()),
                        "mfe": float(g["mfe48"].mean()), "mae": float(g["mae48"].mean())})
    top = D[D["decile"] >= 8]
    bot = D[D["decile"] <= 3]
    strong = D[STRONG] == 1
    from scipy.stats import spearmanr
    sp = spearmanr([x["decile"] for x in dec], [x["avg_r"] for x in dec]).statistic if len(dec) > 3 else np.nan
    tm, tp = welch(top["r"].values, D.loc[D["decile"] < 8, "r"].values)
    neigh = {}
    for frac in (0.1, 0.2, 0.3, 0.4, 0.5):
        cut = D.groupby("year")["r_pred"].transform(lambda s: s.quantile(1 - frac))
        sel = D[D["r_pred"] >= cut]
        neigh[f"top{int(frac * 100)}"] = {"n": int(len(sel)), "avg_r": float(sel["r"].mean()), "win": float(sel["win"].mean())}
    costs = {}
    for k in (1.0, 1.5, 2.0):
        rk = top["r"] - (k - 1) * top["cost_r"]
        costs[f"x{k:g}"] = {"top_avg_r": float(rk.mean()), "all_avg_r": float((D["r"] - (k - 1) * D["cost_r"]).mean())}
    rd = []
    for (reg, dr), g in D.groupby(["regime_trend", "direction"]):
        tg = g[g["decile"] >= 8]
        rd.append({"regime": reg, "direction": int(dr), "n": int(len(g)), "all_avg_r": float(g["r"].mean()),
                   "top_n": int(len(tg)), "top_avg_r": float(tg["r"].mean()) if len(tg) else None,
                   "bottom_avg_r": float(g.loc[g["decile"] <= 3, "r"].mean()) if (g["decile"] <= 3).any() else None})
    by_dir = []
    for dr, g in D.groupby("direction"):
        tg = g[g["decile"] >= 8]
        by_dir.append({"direction": int(dr), "n": int(len(g)), "all_avg_r": float(g["r"].mean()),
                       "top_avg_r": float(tg["r"].mean()) if len(tg) else None, "top_n": int(len(tg))})
    y1, p1 = D["hit1"].values, D["hit1_pred"].values
    y2, p2 = D["hit2"].values, D["hit2_pred"].values
    base1 = y1.mean()
    return {
        "n": int(len(D)), "all": summarise(r), "top30": summarise(top["r"].values), "bottom30": summarise(bot["r"].values),
        "top_minus_rest": float(top["r"].mean() - D.loc[D["decile"] < 8, "r"].mean()), "top_minus_rest_t": float(tm),
        "top_minus_all": float(top["r"].mean() - r.mean()),
        "accept_rate": float(len(top) / len(D)), "reject_rate": float(len(bot) / len(D)),
        "precision_top_hit1": float(top["hit1"].mean()), "base_hit1": float(base1),
        "precision_top_win": float(top["win"].mean()), "base_win": float(D["win"].mean()),
        "recall_strong_top30": float((strong & (D["decile"] >= 8)).sum() / max(strong.sum(), 1)),
        "false_rejection_rate": float((strong & (D["decile"] <= 3)).sum() / max(strong.sum(), 1)),
        "spearman_decile": float(sp),
        "calibration": {
            "hit1": {"ece": ece(p1, y1), "brier": float(np.mean((p1 - y1) ** 2)),
                     "brier_base": float(np.mean((base1 - y1) ** 2)), "curve": reliability(p1, y1)},
            "hit2": {"ece": ece(p2, y2), "brier": float(np.mean((p2 - y2) ** 2)),
                     "brier_base": float(np.mean((y2.mean() - y2) ** 2)), "curve": reliability(p2, y2)},
            "r": [{"decile": x["decile"], "pred": x["pred_r"], "obs": x["avg_r"]} for x in dec],
        },
        "deciles": dec, "neighbourhood": neigh, "cost_stress": costs, "regime_direction": rd, "direction": by_dir,
        "setup_vs_execution": _setup_exec(D),
        "anatomy_prediction": _anat_acc(D),
    }


def _anat_acc(D: pd.DataFrame) -> dict:
    if "anat_pred" not in D:
        return {}
    truth = D["anatomy"].map(ANAT_GROUP)
    hit = (D["anat_pred"] == truth)
    base = truth.value_counts(normalize=True)
    by = [{"predicted": k, "n": int(len(g)), "correct": float(hit[g.index].mean())} for k, g in D.groupby("anat_pred")]
    return {"accuracy": float(hit.mean()), "majority_baseline": float(base.iloc[0]), "majority_class": str(base.index[0]),
            "by_prediction": by}


def _setup_exec(D: pd.DataFrame) -> dict:
    """Does execution quality add anything once setup quality is known? 3x3 grid of terciles."""
    sq = pd.qcut(D["r_setup_pred"].rank(method="first"), 3, labels=["weak", "mid", "strong"])
    eq = pd.qcut(D["exec_q"].rank(method="first"), 3, labels=["poor", "mid", "good"])
    g = D.groupby([sq, eq], observed=True)["r"].agg(["mean", "size"]).reset_index()
    g.columns = ["setup_quality", "execution_quality", "avg_r", "n"]
    return {"grid": g.to_dict("records"),
            "setup_spread": float(D.groupby(sq, observed=True)["r"].mean().agg(lambda s: s.iloc[-1] - s.iloc[0])),
            "execution_spread": float(D.groupby(eq, observed=True)["r"].mean().agg(lambda s: s.iloc[-1] - s.iloc[0]))}


def gate(ev_valid: dict, ev_disc: dict) -> dict:
    g = GATE
    checks = {
        "top_minus_rest": ev_valid.get("top_minus_rest", -1) >= g["top_minus_all_min"],
        "top_minus_rest_t": ev_valid.get("top_minus_rest_t", 0) >= g["top_minus_all_t"],
        "top_net_positive": (ev_valid.get("top30") or {}).get("avg_r", -1) > g["top_avg_r_min"],
        "monotonic": ev_valid.get("spearman_decile", 0) >= g["spearman_min"],
        "calibrated": ev_valid.get("calibration", {}).get("hit1", {}).get("ece", 1) <= g["ece_p1_max"],
        "discovery_same_sign": ev_disc.get("top_minus_rest", -1) > 0,
    }
    return {"checks": checks, "passed": all(checks.values())}


# ------------------------------------------------------------------ 7. quadrants

QUADRANTS = {
    "good_won": "Good opportunity, behaved as expected",
    "good_lost": "Good opportunity that lost",
    "bad_won": "Poor opportunity that won by chance",
    "bad_lost": "Poor opportunity that lost",
}


def quadrant(D: pd.DataFrame) -> pd.Series:
    good, bad = D["decile"] >= 8, D["decile"] <= 3
    win = D["r"] > 0
    q = np.select([good & win, good & ~win, bad & win, bad & ~win],
                  ["good_won", "good_lost", "bad_won", "bad_lost"], "middle")
    return pd.Series(q, index=D.index)


def quadrant_report(D: pd.DataFrame) -> list[dict]:
    out = []
    for q, label in QUADRANTS.items():
        g = D[D["quadrant"] == q]
        if not len(g):
            continue
        an = g["anatomy"].value_counts(normalize=True).round(4)
        out.append({"quadrant": q, "label": label, "n": int(len(g)), "avg_r": float(g["r"].mean()),
                    "mfe": float(g["mfe48"].mean()), "mae": float(g["mae48"].mean()),
                    "inv": float(g["inv"].mean()), "ft": float(g["ft"].mean()),
                    "anatomy": [{"id": k, "name": ANATOMY_NAME.get(k, k), "share": float(v)} for k, v in an.items()]})
    return out


# ------------------------------------------------------------------ orchestration


def _market(lab) -> str:
    return getattr(lab, "market", "gold")


def _mspec(spec: dict, market: str) -> dict:
    """Gold keeps its original spec (and so its hypothesis ids); other markets are tagged."""
    return spec if market == "gold" else {**spec, "market": market}


def build(lab, verbose: bool = True, first_year: int = 2011) -> pd.DataFrame:
    """Labels + archetypes + walk-forward predictions for every candidate (cached by model id + data end)."""
    import pickle
    T = lab.trades
    mk = _market(lab)
    key = f"opportunity_{'' if mk == 'gold' else mk + '_'}{model_id()}_{str(T['tc'].max())[:13].replace(' ', '_').replace(':', '')}.pkl"
    p = CACHE / key
    if p.exists():
        D, lab.opp_models = pickle.loads(p.read_bytes())
        return D
    t0 = time.time()
    L = path_labels(T, lab.path)
    D = T.merge(L, on="trade_id", how="left")
    D.index = T.index
    D = add_archetypes(D, lab.f)
    D["anatomy"] = anatomy(D)
    P, models = walk_forward(D, first_year=first_year, keep_models=True, verbose=verbose)
    P = P.drop(columns=["year"]).rename(columns={k: k + "_pred" for k in TARGETS})
    lab.opp_models = models
    D = D.merge(P, on="trade_id", how="left")
    D["quadrant"] = quadrant(D.fillna({"decile": 5}))
    D.loc[D["decile"].isna(), "quadrant"] = "unscored"
    CACHE.mkdir(parents=True, exist_ok=True)
    p.write_bytes(pickle.dumps((D, models)))
    if verbose:
        print(f"[opportunity] {len(D):,} candidates labelled and scored in {time.time() - t0:.0f}s")
    return D


def anatomy_table(D: pd.DataFrame) -> list[dict]:
    """Outcome anatomy on the design splits: frequency, average R, and how often each failure
    mode hit opportunities the model rated good (so 'good opportunity that lost' is visible)."""
    d = D[D["split"].isin(DESIGN_SPLITS)]
    out = []
    for a, name, definition in ANATOMY:
        g = d[d["anatomy"] == a]
        if not len(g):
            continue
        out.append({"id": a, "name": name, "definition": definition, "n": int(len(g)),
                    "share": float(len(g) / len(d)), "avg_r": float(g["r"].mean()),
                    "share_top30": float((g["decile"] >= 8).mean()) if g["decile"].notna().any() else None,
                    "share_bottom30": float((g["decile"] <= 3).mean()) if g["decile"].notna().any() else None,
                    "long_share": float((g["direction"] > 0).mean())})
    return out


def archetype_table(D: pd.DataFrame) -> list[dict]:
    """Each ex-ante archetype: effect on net R in discovery and in validation (nothing refitted)."""
    rows = []
    for a, name, definition in ARCHETYPES:
        c = f"arch_{a}"
        rec = {"id": a, "name": name, "definition": definition}
        for sp in DESIGN_SPLITS:
            g = D[D["split"] == sp]
            on, off = g.loc[g[c] == 1, "r"].values, g.loc[g[c] == 0, "r"].values
            t, p = welch(on, off) if len(on) > 10 else (np.nan, np.nan)
            rec[sp] = {"n": int(len(on)), "avg_r": float(on.mean()) if len(on) else None,
                       "delta_r": float(on.mean() - off.mean()) if len(on) else None, "t": float(t), "p": float(p)}
        dv, vv = rec["discovery"], rec["validation"]
        if dv["n"] >= 40 and vv["n"] >= 20 and dv["p"] < 0.05 and np.sign(dv["delta_r"]) == np.sign(vv["delta_r"]) and vv["t"] * np.sign(dv["delta_r"]) >= 1.0:
            rec["verdict"] = "harmful (replicated)" if dv["delta_r"] < 0 else "helpful (replicated)"
        elif dv["n"] >= 40 and dv["p"] < 0.05:
            rec["verdict"] = "did not replicate"
        else:
            rec["verdict"] = "no measurable effect"
        rows.append(rec)
    return rows


def run(lab, ledger=None, verbose: bool = True, first_year: int = 2011) -> dict:
    from .ledger import Ledger, hyp_id
    led = ledger or Ledger()
    mk = _market(lab)
    D = build(lab, verbose, first_year=first_year)
    sc = D[D["decile"].notna()]
    ev = {sp: evaluate(sc[sc["split"] == sp]) for sp in DESIGN_SPLITS}
    g = gate(ev["validation"], ev["discovery"])
    spec = _mspec({"origin": "opportunity", "kind": "quality_model", "model_id": model_id(), "spec": MODEL_SPEC, "gate": GATE}, mk)
    tag = "" if mk == "gold" else f" ({mk})"
    hid = hyp_id(spec)
    if not led.tested(hid, "discovery"):
        led.append({"hyp_id": hid, "split": "discovery", "origin": "opportunity", "spec": spec,
                    "description": "Opportunity quality model: top 30% by predicted net R beats the rest" + tag,
                    "status": "tested", "trials": 1, "stats": {"n": ev["discovery"].get("n"),
                    "avg_r": ev["discovery"].get("top_minus_rest"), "t": ev["discovery"].get("top_minus_rest_t")}})
    if not led.tested(hid, "validation"):
        led.append({"hyp_id": hid, "split": "validation", "origin": "opportunity", "spec": spec,
                    "description": "Opportunity quality model gate" + tag, "status": "passed_validation" if g["passed"] else "failed_validation",
                    "gate": g, "stats": {"n": ev["validation"].get("n"), "avg_r": ev["validation"].get("top_minus_rest"),
                                         "t": ev["validation"].get("top_minus_rest_t")}})
    aspec = _mspec({"origin": "opportunity", "kind": "archetypes", "ids": [a for a, _, _ in ARCHETYPES]}, mk)
    if not led.tested(hyp_id(aspec), "discovery"):
        led.append({"hyp_id": hyp_id(aspec), "split": "discovery", "origin": "opportunity", "spec": aspec,
                    "trials": len(ARCHETYPES), "status": "tested", "description": "Ex-ante archetypes A1-A7 vs net R" + tag})
    holdout = _holdout_once(led, hid, spec, g, sc)
    dd = D[D["split"].isin(DESIGN_SPLITS) & D["decile"].notna()]
    out = {
        "market": mk, "model_id": model_id(), "hyp_id": hid, "first_test_year": first_year, "spec": MODEL_SPEC, "gate_spec": GATE, "gate": g,
        "evaluation": ev, "holdout": holdout,
        "anatomy": anatomy_table(D), "anatomy_defs": [{"id": a, "name": n, "definition": x} for a, n, x in ANATOMY],
        "archetypes": archetype_table(D),
        "quadrants": quadrant_report(dd),
        "quality_hist": _hist(dd),
        "curve": _curve(dd),
        "universe": {"candidates": int(len(D)), "scored": int(D["decile"].notna().sum()),
                     "by_split": D["split"].value_counts().to_dict(), "setups": int(D["setup"].nunique())},
    }
    lab.opp = D
    return jsonable(out)


def _holdout_once(led, hid: str, spec: dict, g: dict, sc: pd.DataFrame) -> dict:
    """The holdout is opened at most once for the whole quality-model family. Later versions of
    the model are judged on forward data only, so the holdout cannot be mined by iteration.
    Each market has its own holdout, opened at most once."""
    mk = spec.get("market", "gold")
    fam = [r for r in led.records() if r.get("origin") == "opportunity" and r.get("split") == "holdout"
           and (r.get("spec") or {}).get("kind") == "quality_model"
           and (r.get("spec") or {}).get("market", "gold") == mk]
    if fam:
        r = fam[0]
        return {"status": "already_opened", "opened_by": r.get("hyp_id"), "opened_on": r.get("ts"),
                "result": r.get("result"), "this_model": hid,
                "note": "The holdout was opened once for this model family. This version is judged on forward data."}
    if not g["passed"]:
        return {"status": "sealed", "note": "The model did not pass the validation gate, so the holdout stays sealed."}
    ev = evaluate(sc[sc["split"] == "holdout"])
    keep = {k: ev.get(k) for k in ("n", "all", "top30", "bottom30", "top_minus_rest", "top_minus_rest_t",
                                    "spearman_decile", "recall_strong_top30", "false_rejection_rate")}
    keep["ece_hit1"] = ev.get("calibration", {}).get("hit1", {}).get("ece")
    verdict = ("validated" if keep["top_minus_rest"] > 0 and keep["top_minus_rest_t"] >= 2 and keep["top30"]["avg_r"] > 0
               else "weak_holdout" if keep["top_minus_rest"] > 0 else "contradicted_holdout")
    led.append({"hyp_id": hid, "split": "holdout", "origin": "opportunity", "spec": spec, "status": verdict,
                "description": "Opportunity quality model, holdout opened once" + ("" if mk == "gold" else f" ({mk})"), "result": keep,
                "stats": {"n": keep["n"], "avg_r": keep["top_minus_rest"], "t": keep["top_minus_rest_t"]}})
    return {"status": "opened_now", "verdict": verdict, "result": keep}


def _curve(D: pd.DataFrame) -> dict:
    """Cumulative net R by month for the best and poorest 30% (walk-forward estimates, design years only)."""
    d = D.sort_values("tc")
    m = d["tc"].dt.to_period("M")
    top = d[d["decile"] >= 8].groupby(m[d["decile"] >= 8])["r"].sum()
    bot = d[d["decile"] <= 3].groupby(m[d["decile"] <= 3])["r"].sum()
    idx = top.index.union(bot.index).sort_values()
    return {"t": [str(x) for x in idx],
            "top": top.reindex(idx, fill_value=0).cumsum().round(2).tolist(),
            "bottom": bot.reindex(idx, fill_value=0).cumsum().round(2).tolist()}


def _hist(D: pd.DataFrame) -> dict:
    bins = np.linspace(-0.6, 0.6, 25)
    return {"bins": bins.tolist(),
            "won": np.histogram(D.loc[D["r"] > 0, "r_pred"].clip(-0.6, 0.6), bins)[0].tolist(),
            "lost": np.histogram(D.loc[D["r"] <= 0, "r_pred"].clip(-0.6, 0.6), bins)[0].tolist()}
