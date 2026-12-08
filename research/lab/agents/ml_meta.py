"""ML meta-labelling agent (research/lab/PROTOCOL.md).

Each candidate is a simple, frequent BASE entry filtered by a small learned model. The model
predicts, from the Lumn Desk readings at entry (oriented to the trade's side), whether the
base trade wins. Every signal function retrains its model from scratch on base trades whose
entry is before 2019-01-01, labelled by simulating each trade on candles before 2019-01-01
only, with a fixed random state. It then scores every candle, so the signal uses no
validation or sealed data and is identical whether it is computed on data cut at 2022-12-31
or on the full history.

The probability threshold is a fixed quantile of the model's discovery scores, chosen with an
inner chronological split inside discovery (see ml_meta.md); validation was never used to
fit or choose anything.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from engine.lab.harness import COST

TRAIN_END = pd.Timestamp("2019-01-01")
SEED = 7


# ---------------------------------------------------------------- base entries (+1/-1/0)
def base_trend_break(df):
    """Structure break in the direction of the daily trend."""
    up = df.bos.to_numpy() & (df.trend.to_numpy() == 1) & (df.dir.to_numpy() == 2)
    dn = df.bos.to_numpy() & (df.trend.to_numpy() == -1) & (df.dir.to_numpy() == 1)
    return np.where(up, 1, np.where(dn, -1, 0))


def base_pullback(df):
    """Daily-trend pullback: price in the lower (upper) 40% of the range in an up (down)
    trend, and the candle closes in the trend direction."""
    t = df.trend.to_numpy()
    zp = df.zone_pos.to_numpy()
    r1 = df.ret1_atr.to_numpy()
    up = (t == 1) & (zp < 0.4) & (r1 > 0)
    dn = (t == -1) & (zp > 0.6) & (r1 < 0)
    return np.where(up, 1, np.where(dn, -1, 0))


def base_mom20(df):
    """Fresh 20-candle momentum: the 20-candle move crosses 2 ATR."""
    r = df.ret20_atr.to_numpy()
    p = np.r_[np.nan, r[:-1]]
    up = (r > 2) & ~(p > 2)
    dn = (r < -2) & ~(p < -2)
    return np.where(up, 1, np.where(dn, -1, 0))


def base_sweep(df):
    """Previous-day high/low sweep and close back inside: fade the sweep."""
    lo = df.sweep_pdl.to_numpy(bool)
    hi = df.sweep_pdh.to_numpy(bool)
    return np.where(lo & ~hi, 1, np.where(hi & ~lo, -1, 0))


def base_choch(df):
    """Change of character: trade the new structure direction."""
    c = df.choch.to_numpy(bool)
    d = df.dir.to_numpy()
    return np.where(c & (d == 2), 1, np.where(c & (d == 1), -1, 0))


BASES = {"trend_break": base_trend_break, "pullback": base_pullback, "mom20": base_mom20,
         "sweep": base_sweep, "choch": base_choch}


# ---------------------------------------------------------------- side-oriented features
def features(df, side):
    """Desk readings at the close, oriented so that positive means 'with the trade'."""
    s = np.where(np.asarray(side) == 0, 1, np.asarray(side)).astype(float)
    L = s > 0
    a = lambda x: df[x].to_numpy(float)
    b = lambda x: df[x].to_numpy(bool)
    ud = lambda x: np.where(a(x) == 2, 1.0, np.where(a(x) == 1, -1.0, 0.0)) * s
    atr = a("atr")
    c = a("close")
    zp = a("zone_pos")
    X = {
        "dir": ud("dir"), "htf_dir": ud("htf_dir"), "d_dir": ud("d_dir"),
        "trend": a("trend") * s, "disp_dir": a("disp_dir") * s, "flow_dir": a("flow_dir") * s,
        "disp_holding": a("disp_holding"), "bos": a("bos"), "choch": a("choch"),
        "zone_pos": np.where(L, zp, 1 - zp),
        "gap_with": np.where(L, b("in_gap_bull"), b("in_gap_bear")).astype(float),
        "gap_against": np.where(L, b("in_gap_bear"), b("in_gap_bull")).astype(float),
        "ifvg_with": np.where(L, b("in_ifvg_bull"), b("in_ifvg_bear")).astype(float),
        "ob_with": np.where(L, b("in_ob_bull"), b("in_ob_bear")).astype(float),
        "ob_against": np.where(L, b("in_ob_bear"), b("in_ob_bull")).astype(float),
        "in_channel": a("in_channel"),
        "mom_with": np.where(L, b("mom_up"), ~b("mom_up")).astype(float),
        "mom_strong": a("mom_strong"), "mom_exhausted": a("mom_exhausted"),
        "vol_compress": a("vol_compress"), "vol_expand": a("vol_expand"),
        "st_with": np.where(L, b("st_up"), ~b("st_up")).astype(float),
        "e21_with": np.where(L, b("above_e21"), ~b("above_e21")).astype(float),
        "e240_with": np.where(L, b("e21_over_e240"), ~b("e21_over_e240")).astype(float),
        "ny": a("ny"),
        "desk7": a("v_desk7") * np.where(a("trend") * s > 0, 1, -1),
        "ext13": a("v_ext13") * np.where(a("trend") * s > 0, 1, -1),
        "hour": a("hour"), "weekday": a("weekday"),
        "room_pd": np.where(L, a("dist_pdh_atr"), a("dist_pdl_atr")),
        "back_pd": np.where(L, a("dist_pdl_atr"), a("dist_pdh_atr")),
        "sweep_with": np.where(L, b("sweep_pdl"), b("sweep_pdh")).astype(float),
        "sweep_against": np.where(L, b("sweep_pdh"), b("sweep_pdl")).astype(float),
        "ret1": a("ret1_atr") * s, "ret5": a("ret5_atr") * s, "ret20": a("ret20_atr") * s,
        "ret100": a("ret100_atr") * s, "atr_rank": a("atr_rank100"), "body": a("body_atr") * s,
        "range": a("range_atr"),
        "room_swing": np.where(L, a("sH") - c, c - a("sL")) / atr,
        "back_swing": np.where(L, c - a("sL"), a("sH") - c) / atr,
    }
    X = np.column_stack([np.clip(np.nan_to_num(v, nan=0.0, posinf=0.0, neginf=0.0), -50, 50) for v in X.values()])
    return X


FEATURE_NAMES = ["dir", "htf_dir", "d_dir", "trend", "disp_dir", "flow_dir", "disp_holding", "bos", "choch",
                 "zone_pos", "gap_with", "gap_against", "ifvg_with", "ob_with", "ob_against", "in_channel",
                 "mom_with", "mom_strong", "mom_exhausted", "vol_compress", "vol_expand", "st_with", "e21_with",
                 "e240_with", "ny", "desk7", "ext13", "hour", "weekday", "room_pd", "back_pd", "sweep_with",
                 "sweep_against", "ret1", "ret5", "ret20", "ret100", "atr_rank", "body", "range", "room_swing",
                 "back_swing"]


# ---------------------------------------------------------------- labels (each event independently)
def label(df, side, market, stop_atr=1.0, target_r=2.0, max_bars=24):
    """R after costs of a trade at every candle where side != 0, simulated independently
    with the harness's exit rules, on the candles of df only (no data beyond df)."""
    o, h, l, c, atr = (df[x].to_numpy(float) for x in ("open", "high", "low", "close", "atr"))
    n, cost = len(df), COST[market]
    idx = np.flatnonzero(np.asarray(side) != 0)
    r = np.full(len(idx), np.nan)
    for k, i in enumerate(idx):
        s = int(side[i])
        if i >= n - 1 or not np.isfinite(atr[i]) or atr[i] <= 0:
            continue
        e = c[i]
        risk = stop_atr * atr[i]
        st, tg = e - s * risk, e + s * target_r * risk
        px = None
        for j in range(i + 1, min(i + 1 + max_bars, n)):
            hs = (l[j] <= st) if s == 1 else (h[j] >= st)
            ht = (h[j] >= tg) if s == 1 else (l[j] <= tg)
            if hs and ht:
                ds, dt = abs(o[j] - st), abs(o[j] - tg)
                p = dt / (ds + dt) if ds + dt > 0 else 0.5
                px = p * st + (1 - p) * tg
            elif hs:
                px = st if ((o[j] > st) if s == 1 else (o[j] < st)) else o[j]
            elif ht:
                px = tg
            if px is not None:
                break
        if px is None:
            if i + max_bars > n - 1:      # trade would run past the end of the training slice
                continue
            px = c[i + max_bars]
        r[k] = ((px - e) * s - cost) / risk
    return idx, r


# ---------------------------------------------------------------- models
def make_model(kind):
    if kind == "logit":
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        return make_pipeline(StandardScaler(), LogisticRegression(C=0.05, max_iter=2000))
    from sklearn.ensemble import HistGradientBoostingClassifier
    depth = {"hgb_s": 2, "hgb_m": 3}[kind]
    return HistGradientBoostingClassifier(max_depth=depth, max_leaf_nodes=2 ** depth, learning_rate=0.05,
                                          max_iter=100, min_samples_leaf=80, l2_regularization=1.0,
                                          early_stopping=False, random_state=SEED)


def fit_and_score(df, market, base, kind, exit_kw, train_end=TRAIN_END):
    """Train on base trades before train_end (labels from candles before train_end only),
    return (model, side, scores for every candle, training scores, training R)."""
    side = BASES[base](df)
    tr = df.index < train_end
    dtr = df[tr]
    idx, r = label(dtr, side[tr], market, **exit_kw)
    ok = np.isfinite(r)
    idx, r = idx[ok], r[ok]
    X = features(df, side)
    m = make_model(kind)
    m.fit(X[idx], (r > 0).astype(int))
    p = np.full(len(df), np.nan)
    ev = np.flatnonzero(side != 0)
    p[ev] = m.predict_proba(X[ev])[:, 1]
    return m, side, p, p[idx], r


def meta_signal(market, base, kind, q, exit_kw):
    """Signal: base entries whose model score is in the top q of the model's own discovery
    base-trade scores. Self-contained and causal (see module docstring)."""
    def signal(df):
        _, side, p, ptr, _ = fit_and_score(df, market, base, kind, exit_kw)
        thr = np.quantile(ptr, 1 - q)
        return np.where((side != 0) & (np.nan_to_num(p, nan=-1) >= thr), side, 0)
    signal.__name__ = f"ml_{base}_{kind}_q{int(q * 100)}"
    return signal


# ---------------------------------------------------------------- pooled cross-market models
_POOL = {}


def pooled_model(base, tf, kind, exit_kw):
    """One model trained on the base trades of all 13 markets before 2019-01-01 (labels from
    candles before 2019-01-01 only). Cached per process. Returns (model, training scores)."""
    key = (base, tf, kind, tuple(sorted(exit_kw.items())))
    if key not in _POOL:
        from engine.lab import harness as H
        Xs, ys = [], []
        for m in H.MARKETS:
            d = H.load(m, tf)
            d = d[d.index < TRAIN_END]
            side = BASES[base](d)
            idx, r = label(d, side, m, **exit_kw)
            ok = np.isfinite(r)
            if ok.sum():
                Xs.append(features(d, side)[idx[ok]])
                ys.append(r[ok])
        X, y = np.vstack(Xs), np.concatenate(ys)
        mdl = make_model(kind).fit(X, (y > 0).astype(int))
        _POOL[key] = (mdl, mdl.predict_proba(X)[:, 1])
    return _POOL[key]


def pooled_signal(base, tf, kind, q, exit_kw):
    """Base entries whose pooled-model score is in the top q of the pooled discovery scores."""
    def signal(df):
        mdl, ptr = pooled_model(base, tf, kind, exit_kw)
        thr = np.quantile(ptr, 1 - q)
        side = BASES[base](df)
        p = np.full(len(df), -1.0)
        ev = np.flatnonzero(side != 0)
        p[ev] = mdl.predict_proba(features(df, side)[ev])[:, 1]
        return np.where((side != 0) & (p >= thr), side, 0)
    signal.__name__ = f"mlpool_{base}_{tf}_{kind}_q{int(q * 100)}"
    return signal


# ---------------------------------------------------------------- survivors
# None of the 67 configurations tested with H.test survived (see ml_meta.md), so the list is
# empty. Format if one ever does: (market, tf, base, kind, q, exit_kw).
SURVIVORS = []

CANDIDATES = [{"name": f"ml_{m}_{tf}_{b}_{k}_q{int(q * 100)}", "market": m, "tf": tf,
               "signal": meta_signal(m, b, k, q, ex), "exit": ex} for (m, tf, b, k, q, ex) in SURVIVORS]
