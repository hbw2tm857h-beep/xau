"""Winner/loser fingerprints: conditional relationships, not single thresholds.

Three searches, all fitted on the discovery split only and then checked, without refitting,
on the validation split. Every cell, leaf and cluster counts as a trial in the ledger.

1. context flips      a warning sign (ex-ante mistake flag or archetype) whose effect reverses or
                      only appears inside one market context (regime, volatility, session, family,
                      direction). "A normally useful signal becomes unreliable here."
2. contrasts          shallow decision trees that separate genuine from false breakouts,
                      continuation from exhaustion, valid from premature reversals and good from
                      structurally poor entries. Each leaf is a readable rule; a leaf only counts
                      if its rate difference repeats in validation.
3. discovered states  k-means clusters of the decision-time state. A cluster whose candidates do
                      better or worse than their own setup's average, in both periods, is a market
                      state the taxonomy did not name. This is how new archetypes are found.
4. path shapes        k-means clusters of the first 24 hours after entry (R path). Used to name
                      outcome shapes and to flag a live trade whose path matches none of them.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .config import STORE
from .discovery import NUMERIC_FEATURES
from .opportunity import EX_ANTE_FLAGS, ARCH_FLAGS, ARCH_NAME, ANATOMY_NAME, PATH_HOURS, CODES
from .stats import welch, benjamini_hochberg, jsonable
from .taxonomy import M as MISTAKES, BREAK

FLAG_NAME = {f"flag_{m.id}": f"{m.id} {m.name}" for m in MISTAKES}
FLAG_NAME.update({f"arch_{k}": f"{k} {v}" for k, v in ARCH_NAME.items()})

LABEL = {  # plain names for the features that show up in rules and cluster descriptions
    "rel_mom3": "3h move with the trade", "rel_mom6": "6h move with the trade", "rel_mom12": "12h move with the trade",
    "rel_mom24": "24h move with the trade", "rel_rsi": "RSI in the trade's favour", "rel_run_len": "bars in a row with the trade",
    "rel_h4_mom6": "4H momentum with the trade", "rel_d_mom20": "20-day move with the trade", "adx": "ADX",
    "er10": "10-bar efficiency", "er30": "30-bar efficiency", "rel_ema20_slope": "EMA20 slope with the trade",
    "rel_ema50_slope": "EMA50 slope with the trade", "rel_d_ema50_slope": "daily EMA50 slope with the trade",
    "atr_pct": "volatility percentile", "atr_ratio": "volatility expansion", "bb_width_pct": "Bollinger width percentile",
    "d_volpct": "daily volatility percentile", "range20_atr": "20-bar range (ATR)", "range_atr": "signal bar range (ATR)",
    "rel_body": "signal body with the trade", "rel_clv": "close location with the trade", "fwd_wick": "wick against the trade",
    "back_wick": "rejection wick in favour", "stop_atr": "stop distance (ATR)", "rel_dist_ema20": "distance from EMA20",
    "rel_dist_ema50": "distance from EMA50", "rel_dist_ema200": "distance from EMA200", "rel_pos20": "position in 20-bar range",
    "rel_pos50": "position in 50-bar range", "rel_d_ext": "daily extension", "room_fwd": "room to the next level (ATR)",
    "room_in_r": "room to the next level (R)", "room_fwd_htf": "room to the next 4H/daily level (ATR)",
    "room_back_htf": "4H/daily level behind (ATR)", "room_in_r_htf": "room to the next 4H/daily level (R)",
    "dist_prev_day_fwd": "distance to yesterday's extreme ahead", "dist_round50": "distance to a $50 number",
    "opp_touches": "touches of the level ahead", "rel_h4_dist_ema20": "4H distance from EMA20",
    "rel_mtf_votes": "timeframes agreeing", "vol_rel": "relative tick volume", "rel_real_yield_chg20": "real yields with the trade",
    "rel_usd_chg20": "dollar with the trade", "vix": "VIX", "hour": "hour (UTC)", "dow": "weekday", "direction": "direction",
    "cost_frac": "cost share of the risk", "entry_ext": "entry beyond the level (ATR)",
    "family_code": "setup family", "session_code": "session", "regime_trend_code": "daily regime",
    "regime_vol_code": "volatility regime", "regime_char_code": "trending vs ranging",
}


def label(c: str) -> str:
    return LABEL.get(c) or FLAG_NAME.get(c) or c


def _contexts(D: pd.DataFrame) -> dict[str, pd.Series]:
    rel = D["regime_trend"].map(CODES["regime_trend"]).fillna(0) * D["direction"]
    return {
        "daily regime vs trade": pd.Series(np.select([rel > 0, rel < 0], ["with", "against"], "neutral"), index=D.index),
        "volatility": D["regime_vol"], "market": D["regime_char"], "session": D["session"],
        "family": D["family"], "direction": D["direction"].map({1: "long", -1: "short"}),
    }


# ------------------------------------------------------------------ 1. context flips


def context_flips(D: pd.DataFrame, min_n: int = 40) -> dict:
    disc, val = D[D["split"] == "discovery"], D[D["split"] == "validation"]
    cx_d, cx_v = _contexts(disc), _contexts(val)
    rows = []
    for fl in [c for c in EX_ANTE_FLAGS + ARCH_FLAGS if c in D]:
        on, off = disc[fl] == 1, disc[fl] == 0
        if on.sum() < min_n:
            continue
        overall = disc.loc[on, "r"].mean() - disc.loc[off, "r"].mean()
        _, p_all = welch(disc.loc[on, "r"], disc.loc[off, "r"])
        for cname, cs in cx_d.items():
            for val_ in cs.dropna().unique():
                m = cs == val_
                a, b = disc.loc[m & on, "r"].values, disc.loc[m & off, "r"].values
                if len(a) < min_n or len(b) < min_n:
                    continue
                t, p = welch(a, b)
                rows.append({"flag": fl, "name": label(fl), "context": cname, "value": str(val_),
                             "overall_delta": float(overall), "overall_p": float(p_all),
                             "delta": float(a.mean() - b.mean()), "t": float(t), "p": float(p), "n": int(len(a))})
    C = pd.DataFrame(rows)
    if not len(C):
        return {"cells": 0, "rows": []}
    C["q"] = benjamini_hochberg(C["p"].values)
    flip = (np.sign(C["delta"]) != np.sign(C["overall_delta"])) & (C["p"] < 0.05)
    only = (C["overall_p"] > 0.2) & (C["p"] < 0.05)
    C["kind"] = np.select([flip, only], ["reverses here", "only matters here"], "")
    cand = C[C["kind"] != ""].copy()
    vd, vt, vn = [], [], []
    for r in cand.itertuples():
        m = (cx_v[r.context].astype(str) == r.value)
        a = val.loc[m & (val[r.flag] == 1), "r"].values
        b = val.loc[m & (val[r.flag] == 0), "r"].values
        t, _ = welch(a, b)
        vd.append(float(a.mean() - b.mean()) if len(a) else np.nan); vt.append(float(t)); vn.append(int(len(a)))
    cand["valid_delta"], cand["valid_t"], cand["valid_n"] = vd, vt, vn
    cand["replicated"] = (np.sign(cand["valid_delta"]) == np.sign(cand["delta"])) & \
                         (cand["valid_t"].abs() >= 1.0) & (cand["valid_n"] >= 20)
    cand = cand.sort_values(["replicated", "p"], ascending=[False, True])
    return {"cells": int(len(C)), "candidates": int(len(cand)), "replicated": int(cand["replicated"].sum()),
            "expected_false_p05": float(0.05 * len(C)), "fdr_survivors": int((C["q"] < 0.05).sum()),
            "rows": cand.head(60).to_dict("records")}


# ------------------------------------------------------------------ 2. contrasts


def _contrast_sets(D: pd.DataFrame) -> dict:
    fam = D["family"]
    return {
        "breakouts": ("Genuine vs false breakouts", D["setup"].isin(BREAK),
                      (D["hit1"] == 1) & (D["false_break"] == 0), (D["false_break"] == 1) & (D["r"] < 0)),
        "continuation": ("Momentum continuation vs exhaustion", fam == "continuation",
                         D["ft"] == 1, D["anatomy"].isin(["F5", "F8"])),
        "reversals": ("Valid vs premature reversals", fam.isin(["reversal", "mean_reversion"]),
                      D["hit1"] == 1, (D["r"] < 0) & (D["mfe48"] < 0.5)),
        "entries": ("Good vs structurally poor entries", pd.Series(True, index=D.index),
                    (D["r"] > 0) & (D["mae48"] < 0.3), D["inv"] == 1),
    }


def _rules(tree, feats: list[str]) -> dict[int, list[str]]:
    t = tree.tree_
    out = {}

    def walk(node, conds):
        if t.children_left[node] == -1:
            out[node] = conds
            return
        f, thr = feats[t.feature[node]], t.threshold[node]
        walk(t.children_left[node], conds + [f"{label(f)} <= {thr:.3g}"])
        walk(t.children_right[node], conds + [f"{label(f)} > {thr:.3g}"])
    walk(0, [])
    return out


def contrasts(D: pd.DataFrame) -> dict:
    from sklearn.tree import DecisionTreeClassifier
    from .opportunity import feature_list, prepare
    P = prepare(D)
    feats = feature_list(P)
    out, n_leaves = [], 0
    for key, (title, scope, pos, neg) in _contrast_sets(P).items():
        lab_ = np.where(pos, 1, np.where(neg, 0, -1))
        S = P[scope & (lab_ >= 0)].assign(y=lab_[scope & (lab_ >= 0)])
        d, v = S[S["split"] == "discovery"], S[S["split"] == "validation"]
        if len(d) < 600 or len(v) < 200:
            continue
        clf = DecisionTreeClassifier(max_depth=3, min_samples_leaf=150, random_state=0).fit(d[feats].fillna(-999), d["y"])
        rules = _rules(clf, feats)
        ld, lv = clf.apply(d[feats].fillna(-999)), clf.apply(v[feats].fillna(-999))
        base_d, base_v = d["y"].mean(), v["y"].mean()
        leaves = []
        for leaf, conds in rules.items():
            md, mv = ld == leaf, lv == leaf
            n_leaves += 1
            if md.sum() == 0:
                continue
            rd, rv = d.loc[md, "y"].mean(), (v.loc[mv, "y"].mean() if mv.any() else np.nan)
            nv = int(mv.sum())
            se = np.sqrt(base_v * (1 - base_v) / max(nv, 1))
            z = (rv - base_v) / se if nv else np.nan
            leaves.append({"rule": " and ".join(conds), "disc_n": int(md.sum()), "disc_rate": float(rd), "disc_lift": float(rd - base_d),
                           "valid_n": nv, "valid_rate": float(rv), "valid_lift": float(rv - base_v), "z": float(z),
                           "valid_avg_r": float(v.loc[mv, "r"].mean()) if nv else None,
                           "replicated": bool(nv >= 30 and np.sign(rv - base_v) == np.sign(rd - base_d) and abs(z) >= 2)})
        leaves.sort(key=lambda x: -abs(x["disc_lift"]))
        out.append({"key": key, "title": title, "disc_n": int(len(d)), "valid_n": int(len(v)),
                    "base_disc": float(base_d), "base_valid": float(base_v), "leaves": leaves,
                    "replicated": int(sum(x["replicated"] for x in leaves))})
    return {"leaves_tested": n_leaves, "contrasts": out}


# ------------------------------------------------------------------ 3. discovered market states


def discovered_states(D: pd.DataFrame, k: int = 16, seed: int = 0) -> dict:
    from sklearn.cluster import KMeans
    feats = [c for c in NUMERIC_FEATURES if c in D]
    disc, val = D[D["split"] == "discovery"], D[D["split"] == "validation"]
    mu, sd = disc[feats].mean(), disc[feats].std().replace(0, 1)
    Z = lambda x: ((x[feats] - mu) / sd).fillna(0).clip(-4, 4).values  # noqa: E731
    km = KMeans(n_clusters=k, n_init=4, random_state=seed).fit(Z(disc))
    cd, cv = km.labels_, km.predict(Z(val))
    # lift relative to the candidate's own setup and direction in the same period
    base_d = disc.groupby(["setup", "direction"])["r"].transform("mean")
    base_v = val.groupby(["setup", "direction"])["r"].transform("mean")
    xd, xv = (disc["r"] - base_d).values, (val["r"] - base_v).values
    rows = []
    for c in range(k):
        md, mv = cd == c, cv == c
        td, pd_ = welch(xd[md], xd[~md])
        tv, _ = welch(xv[mv], xv[~mv])
        z = pd.Series(km.cluster_centers_[c], index=feats)
        top = z.abs().sort_values(ascending=False).head(4).index
        desc = ", ".join(f"{label(f)} {'high' if z[f] > 0 else 'low'} ({z[f]:+.1f} sd)" for f in top)
        g = disc[md]
        rows.append({"cluster": c, "description": desc, "disc_n": int(md.sum()), "disc_lift": float(xd[md].mean()),
                     "disc_t": float(td), "disc_p": float(pd_), "valid_n": int(mv.sum()),
                     "valid_lift": float(xv[mv].mean()) if mv.any() else None, "valid_t": float(tv),
                     "disc_avg_r": float(g["r"].mean()), "long_share": float((g["direction"] > 0).mean()),
                     "top_setups": g["setup"].value_counts(normalize=True).head(3).round(3).to_dict()})
    R = pd.DataFrame(rows)
    R["replicated"] = (R["disc_p"] < 0.05) & (np.sign(R["disc_lift"]) == np.sign(R["valid_lift"])) & (R["valid_t"].abs() >= 1.0)
    R["kind"] = np.where(R["disc_lift"] < 0, "poor state", "strong state")
    return {"k": k, "rows": R.sort_values("disc_lift").to_dict("records"), "replicated": int(R["replicated"].sum())}


# ------------------------------------------------------------------ 4. path shapes

PATH_COLS = [f"p{i}" for i in range(1, PATH_HOURS + 1)]
SHAPES = STORE / "path_shapes.json"


def shapes_path(market: str = "gold"):
    """Gold's shapes stay where they were; each other market keeps its own under store/markets/."""
    if market == "gold":
        return SHAPES
    p = STORE / "markets" / market
    p.mkdir(parents=True, exist_ok=True)
    return p / "path_shapes.json"


def path_shapes(D: pd.DataFrame, k: int = 10, seed: int = 0, market: str = "gold") -> dict:
    from sklearn.cluster import KMeans
    disc = D[D["split"] == "discovery"]
    X = disc[PATH_COLS].fillna(0).values
    km = KMeans(n_clusters=k, n_init=4, random_state=seed).fit(X)
    dist = np.linalg.norm(X - km.cluster_centers_[km.labels_], axis=1)
    thr = float(np.quantile(dist, 0.99))
    rows = []
    for c in range(k):
        m = km.labels_ == c
        cen = km.cluster_centers_[c]
        g = disc[m]
        rows.append({"shape": c, "name": _shape_name(cen), "n": int(m.sum()), "share": float(m.mean()),
                     "path": np.round(cen, 3).tolist(), "avg_r": float(g["r"].mean()),
                     "anatomy": {ANATOMY_NAME.get(a, a): float(s) for a, s in
                                 g["anatomy"].value_counts(normalize=True).head(3).round(3).items()}})
    out = {"k": k, "unknown_threshold": thr, "centroids": km.cluster_centers_.round(4).tolist(), "shapes": rows}
    shapes_path(market).write_text(json.dumps(jsonable(out)))
    return out


def _shape_name(c: np.ndarray) -> str:
    end, peak, low = c[-1], c.max(), c.min()
    early = c[:3].mean()
    if peak > 1.5 and end > 1.0:
        return "Ran early and kept going" if early > 0.5 else "Slow start, strong finish"
    if peak > 0.8 and end < 0.2:
        return "Rose, then gave it all back"
    if low < -0.8 and end < -0.5:
        return "Went against at once and stayed there" if early < -0.3 else "Drifted against"
    if low < -0.5 and end > 0.3:
        return "Dipped first, then recovered"
    return "Went nowhere"


def match_shape(paths: np.ndarray, shapes: dict | None = None, market: str = "gold") -> tuple[np.ndarray, np.ndarray]:
    """Nearest shape and whether the path is unlike every shape seen in discovery."""
    s = shapes or json.loads(shapes_path(market).read_text())
    C = np.asarray(s["centroids"])
    d = np.linalg.norm(paths[:, None, :] - C[None, :, :], axis=2)
    j = d.argmin(axis=1)
    return j, d[np.arange(len(j)), j] > s["unknown_threshold"]


# ------------------------------------------------------------------ orchestration


def run(D: pd.DataFrame, ledger=None, market: str = "gold") -> dict:
    from .ledger import Ledger, hyp_id
    led = ledger or Ledger()
    cf = context_flips(D)
    ct = contrasts(D)
    ds = discovered_states(D)
    ps = path_shapes(D, market=market)
    # each search is logged once per definition; re-running it does not add trials again
    for name, n in (("context_flips", cf["cells"]), ("contrasts", ct["leaves_tested"]), ("discovered_states", ds["k"])):
        spec = {"origin": "opportunity", "kind": f"fingerprint_{name}", "version": 1}
        if market != "gold":
            spec["market"] = market
        hid = hyp_id(spec)
        if not led.tested(hid, "discovery"):
            led.append({"hyp_id": hid, "split": "discovery", "origin": "opportunity", "spec": spec, "trials": int(n),
                        "status": "tested", "description": f"Fingerprint search: {name} ({n} cells, discovery only)"
                        + ("" if market == "gold" else f" ({market})")})
    return jsonable({"context_flips": cf, "contrasts": ct, "discovered_states": ds,
                     "path_shapes": {k: v for k, v in ps.items() if k != "centroids"}})
