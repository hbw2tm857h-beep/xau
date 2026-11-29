"""The lens atlas (aurum/LENSES.md, Part 2): about 40 measures from 15 ways of reading a chart, each
correlated with what came next (direction, size of move, smoothness of path, the test trades), per market
and timeframe, on discovery and validation. Also which measures are the same thing under different
names (redundancy) and which change the meaning of which (interactions).

    python -m aurum lenses           # writes store/lenses_atlas.json
"""
from __future__ import annotations

import json
import math
import time

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform
from scipy.stats import rankdata

from . import sweep as SW
from .config import STORE
from .stats import jsonable

OUT = STORE / "lenses_atlas.json"

FIELDS = {
    "trend": ["ret20", "ret100", "dist_sma50", "dist_sma200", "slope50"],
    "structure": ["since_high20", "since_low20", "pos_range20", "pos_range100", "failed_breaks50"],
    "oscillator": ["rsi14", "z20", "ibs"],
    "volatility": ["atr_ratio", "park_ratio", "range_last", "bbw_rank", "volvol20"],
    "auction": ["dist_value50", "va_pos50"],
    "persistence": ["er20", "er100", "vr5", "ac1_100"],
    "information": ["entropy50"],
    "distribution": ["skew100", "kurt100", "maxbar20"],
    "behaviour": ["dist_high250d", "dist_low250d", "round_dist", "round_side", "prevday_pos"],
    "time": ["sess_overlap", "sess_asia"],
    "intermarket": ["kin24", "resid24"],
    # Unconventional lenses, added 29 Nov 2026 before the first run: bar sequences and shapes, echoes of
    # the same hour or weekday, compression age, and calendar and lunar cycles (Dichev and Janes 2003).
    "sequence": ["ret5", "streak", "inside10", "wick5", "pivots50", "bigbar_sign20"],
    "echo": ["echo_day", "gap"],
    "compression": ["comp_age"],
    "cycle": ["moon", "turn_month", "friday", "hour_sin", "hour_cos"],
    # Market psychology, as far as it can be read live from data we hold at the bar's close: where recent
    # buyers sit (capital-gains overhang, Grinblatt and Han 2005, with bar range standing in for volume),
    # climax bars, acceleration (fear of missing out), the crowd's market-wide energy and whether this
    # market is moving alone (attention), and fear in options (the VIX level against its year and its
    # 5-day change, from the previous US close so nothing is seen early).
    # The Strat (Rob Smith; taught by Sara the Strat Sniper and others), added 29 Nov 2026: bar scenarios
    # (1 inside, 2 one side broken, 3 both sides), the inside-bar break behind 2-1-2 and 3-1-2, the 2-2 and
    # 1-2-2 reversals, full timeframe continuity (price against the current day's, week's and month's
    # open; week, month and quarter on daily bars), the "A+" trigger that agrees with full continuity,
    # and broadening (outside bars in the last 10).
    "strat": ["strat_ftfc", "strat_ib_break", "strat_22rev", "strat_122rev", "strat_aplus", "strat_outside10"],
    "psychology": ["overhang50", "trapped20", "climax", "accel", "crowd_energy", "alone", "vix_rank", "vix_chg5"],
}
FEATURES = [f for fs in FIELDS.values() for f in fs]
DIRECTIONAL = {"ret20", "ret100", "dist_sma50", "dist_sma200", "slope50", "since_high20", "since_low20", "pos_range20",
               "pos_range100", "rsi14", "z20", "ibs", "dist_value50", "va_pos50", "skew100", "dist_high250d", "dist_low250d",
               "round_side", "prevday_pos", "kin24", "ac1_100", "resid24", "ret5", "streak", "wick5",
               "bigbar_sign20", "echo_day", "gap", "overhang50", "trapped20", "climax", "accel",
               "strat_ftfc", "strat_ib_break", "strat_22rev", "strat_122rev", "strat_aplus"}
TARGETS = ["ret6", "ret24", "range24", "eff24", "probe_long", "probe_short"]
BARS_PER_DAY = {"H1": 24, "H4": 6, "D": 1}


def _roll(x, n, fn, minp=None):
    return getattr(pd.Series(x).rolling(n, min_periods=minp or n), fn)().values


def features(f: pd.DataFrame, tf: str, kin: np.ndarray, ctx: dict | None = None) -> pd.DataFrame:
    o, h, l, c = (f[k].values.astype(float) for k in ("open", "high", "low", "close"))
    a = SW._atr(h, l, c)
    r1 = np.diff(np.log(c), prepend=np.nan)
    X = {}
    sh = lambda x, k: np.concatenate([np.full(k, np.nan), x[:-k]])  # noqa: E731
    X["ret20"] = (c - sh(c, 20)) / a
    X["ret100"] = (c - sh(c, 100)) / a
    s50, s200, s20 = _roll(c, 50, "mean"), _roll(c, 200, "mean"), _roll(c, 20, "mean")
    X["dist_sma50"], X["dist_sma200"] = (c - s50) / a, (c - s200) / a
    X["slope50"] = (s50 - sh(s50, 10)) / a
    hh20, ll20 = _roll(h, 20, "max"), _roll(l, 20, "min")
    hh100, ll100 = _roll(h, 100, "max"), _roll(l, 100, "min")
    X["since_high20"] = pd.Series(h).rolling(20).apply(lambda w: 19 - np.argmax(w), raw=True).values
    X["since_low20"] = pd.Series(l).rolling(20).apply(lambda w: 19 - np.argmin(w), raw=True).values
    X["pos_range20"] = (c - ll20) / np.where(hh20 > ll20, hh20 - ll20, np.nan)
    X["pos_range100"] = (c - ll100) / np.where(hh100 > ll100, hh100 - ll100, np.nan)
    phh20 = sh(hh20, 1)
    fb = ((h > phh20) & (c < phh20)).astype(float) - ((l < sh(ll20, 1)) & (c > sh(ll20, 1))).astype(float)
    X["failed_breaks50"] = _roll(fb, 50, "sum")
    d = np.diff(c, prepend=np.nan)
    up, dn = _roll(np.clip(d, 0, None), 14, "mean"), _roll(np.clip(-d, 0, None), 14, "mean")
    X["rsi14"] = 100 - 100 / (1 + up / np.where(dn > 0, dn, np.nan))
    sd20 = _roll(c, 20, "std")
    X["z20"] = (c - s20) / np.where(sd20 > 0, sd20, np.nan)
    X["ibs"] = (c - l) / np.where(h > l, h - l, np.nan)
    X["atr_ratio"] = a / _roll(a, 100, "mean")
    park = np.sqrt(_roll(np.log(h / l) ** 2, 20, "mean") / (4 * math.log(2)))
    cc = _roll(r1, 20, "std")
    X["park_ratio"] = park / np.where(cc > 0, cc, np.nan)
    X["range_last"] = (h - l) / sh(a, 1)
    bbw = 4 * sd20 / s20
    X["bbw_rank"] = pd.Series(bbw).rolling(100).rank(pct=True).values
    X["volvol20"] = _roll(np.log(np.where(h > l, h - l, np.nan)), 20, "std")
    tp = (h + l + c) / 3
    med = pd.Series(tp).rolling(50).median().values
    q15, q85 = pd.Series(tp).rolling(50).quantile(0.15).values, pd.Series(tp).rolling(50).quantile(0.85).values
    X["dist_value50"] = (c - med) / a
    X["va_pos50"] = (c - q15) / np.where(q85 > q15, q85 - q15, np.nan)
    ad = np.abs(d)
    X["er20"] = np.abs(c - sh(c, 20)) / _roll(ad, 20, "sum")
    X["er100"] = np.abs(c - sh(c, 100)) / _roll(ad, 100, "sum")
    r5 = np.log(c / sh(c, 5))
    X["vr5"] = _roll(r5, 100, "var") / (5 * _roll(r1, 100, "var"))
    X["ac1_100"] = pd.Series(r1).rolling(100).corr(pd.Series(r1).shift(1)).values
    pu = _roll((d > 0).astype(float), 50, "mean")
    X["entropy50"] = -(pu * np.log2(np.clip(pu, 1e-9, 1)) + (1 - pu) * np.log2(np.clip(1 - pu, 1e-9, 1)))
    X["skew100"] = _roll(r1, 100, "skew")
    X["kurt100"] = _roll(r1, 100, "kurt")
    X["maxbar20"] = _roll((h - l) / sh(a, 1), 20, "max")
    bpd = BARS_PER_DAY[tf]
    X["dist_high250d"] = (c - _roll(h, 250 * bpd, "max", 50 * bpd)) / a
    X["dist_low250d"] = (c - _roll(l, 250 * bpd, "min", 50 * bpd)) / a
    atr_day = a * math.sqrt(1440 / SW.TF[tf]["minutes"])
    step = 10 ** np.round(np.log10(np.where(atr_day > 0, 2 * atr_day, np.nan)))
    near = np.round(c / step) * step
    X["round_dist"] = np.abs(c - near) / a
    X["round_side"] = (c - near) / a
    if tf == "D":
        X["prevday_pos"] = (c - sh(l, 1)) / np.where(sh(h, 1) > sh(l, 1), sh(h, 1) - sh(l, 1), np.nan)
    else:
        ny = f["t"].dt.tz_localize("UTC").dt.tz_convert("America/New_York")
        day = (ny + pd.Timedelta(hours=7)).dt.normalize().dt.tz_localize(None)
        g = pd.DataFrame({"day": day.values, "h": h, "l": l}).groupby("day").agg(h=("h", "max"), l=("l", "min"))
        g = g.shift(1)
        ph, pl = g["h"].reindex(day.values).values, g["l"].reindex(day.values).values
        X["prevday_pos"] = (c - pl) / np.where(ph > pl, ph - pl, np.nan)
    hr = f["tc"].dt.hour.values
    X["sess_overlap"] = ((hr >= 12) & (hr < 17)).astype(float) if tf != "D" else np.full(len(c), np.nan)
    X["sess_asia"] = ((hr >= 22) | (hr < 7)).astype(float) if tf != "D" else np.full(len(c), np.nan)
    X["kin24"] = kin
    X["resid24"] = (c - sh(c, 24)) / a - kin
    X["ret5"] = (c - sh(c, 5)) / a
    sg = np.sign(np.nan_to_num(d))
    run_id = np.cumsum(np.concatenate([[1], sg[1:] != sg[:-1]]))
    X["streak"] = sg * pd.Series(np.ones(len(c))).groupby(run_id).cumsum().values
    X["inside10"] = _roll(((h < sh(h, 1)) & (l > sh(l, 1))).astype(float), 10, "sum")
    rng = np.where(h > l, h - l, np.nan)
    X["wick5"] = _roll(((h - np.maximum(o, c)) - (np.minimum(o, c) - l)) / rng, 5, "mean")
    piv = (sh(h, 2) == _roll(h, 5, "max")).astype(float) + (sh(l, 2) == _roll(l, 5, "min")).astype(float)
    X["pivots50"] = _roll(piv, 50, "sum")   # confirmed 5-bar swing points: many means a choppy, two-way market
    rr = pd.Series(h - l).rolling(20)
    arg = rr.apply(np.argmax, raw=True).values
    body = (c - o) / sh(a, 1)
    idx = np.arange(len(c)) - 19 + np.nan_to_num(arg, nan=0).astype(int)
    X["bigbar_sign20"] = np.where(np.isfinite(arg) & (idx >= 0), body[np.clip(idx, 0, None)], np.nan)
    bpd = BARS_PER_DAY[tf]
    lag = bpd if tf != "D" else 5
    X["echo_day"] = sh(r1, lag) / np.where(cc > 0, cc, np.nan)
    X["gap"] = (o - sh(c, 1)) / sh(a, 1)
    amin = _roll(a, 100, "min")
    X["comp_age"] = pd.Series(a == amin).astype(float).pipe(
        lambda z: z.groupby(z.cumsum()).cumcount()).values / 100.0
    X["comp_age"][~np.isfinite(amin)] = np.nan
    tc = f["tc"]
    days = (tc - pd.Timestamp("2000-01-06 18:14")).dt.total_seconds().values / 86400.0
    X["moon"] = np.cos(2 * np.pi * days / 29.530589)   # 1 at new moon, -1 at full moon
    dom = tc.dt.day.values
    X["turn_month"] = ((dom >= 28) | (dom <= 3)).astype(float)
    X["friday"] = (tc.dt.day_of_week.values == 4).astype(float)
    hh = tc.dt.hour.values
    X["hour_sin"] = np.sin(2 * np.pi * hh / 24) if tf != "D" else np.full(len(c), np.nan)
    X["hour_cos"] = np.cos(2 * np.pi * hh / 24) if tf != "D" else np.full(len(c), np.nan)
    ph, pl = sh(h, 1), sh(l, 1)
    up_b, dn_b = h > ph, l < pl
    two = np.where(up_b & ~dn_b, 1.0, np.where(dn_b & ~up_b, -1.0, 0.0))   # 2-up, 2-down, else 0
    inside, outside = (~up_b & ~dn_b), (up_b & dn_b)
    inside[:1] = outside[:1] = False
    X["strat_ib_break"] = np.where(sh(inside.astype(float), 1) == 1, two, 0.0)
    X["strat_22rev"] = np.where((sh(two, 1) != 0) & (two == -sh(two, 1)), two, 0.0)
    X["strat_122rev"] = np.where((sh(inside.astype(float), 2) == 1) & (sh(two, 1) != 0) & (two == -sh(two, 1)), two, 0.0)
    X["strat_outside10"] = _roll(outside.astype(float), 10, "sum")
    ts = tc.dt.tz_localize(None) if tc.dt.tz is not None else tc
    periods = ("D", "W", "M") if tf != "D" else ("W", "M", "Q")
    ftfc = np.zeros(len(c))
    for per in periods:
        key = ts.dt.to_period(per).astype(str).values if per != "D" else ts.dt.normalize().values
        po = pd.Series(o).groupby(key).transform("first").values   # the period's open, known from its first bar
        ftfc += np.sign(c - po)
    X["strat_ftfc"] = ftfc
    X["strat_aplus"] = np.where((np.abs(ftfc) == 3) & (np.sign(ftfc) == X["strat_ib_break"]), X["strat_ib_break"], 0.0)
    w = np.nan_to_num(rng)
    ref = _roll(c * w, 50, "sum") / np.where(_roll(w, 50, "sum") > 0, _roll(w, 50, "sum"), np.nan)
    X["overhang50"] = (c - ref) / a
    X["trapped20"] = sum((sh(c, k) > c).astype(float) for k in range(1, 21)) / 20.0
    X["trapped20"][:20] = np.nan
    X["climax"] = np.where(X["range_last"] >= 2, X["range_last"] * (2 * X["ibs"] - 1), 0.0)
    X["climax"][~np.isfinite(X["range_last"])] = np.nan
    X["accel"] = X["ret5"] - X["ret20"] / 4
    ctx = ctx or {}
    crowd = ctx.get("crowd")
    mv = (c - sh(c, 24)) / a
    if crowd is not None:
        cr = crowd.reindex(tc.values).values
        X["crowd_energy"] = cr
        X["alone"] = np.abs(mv) / np.where(cr > 0, cr, np.nan)
    else:
        X["crowd_energy"] = X["alone"] = np.full(len(c), np.nan)
    vix = ctx.get("vix")
    if vix is not None:
        key = pd.DataFrame({"tc": tc.values.astype("datetime64[ns]")})
        key["day"] = key["tc"].dt.normalize() - pd.Timedelta(days=1)   # the previous day's close, at the latest
        j = pd.merge_asof(key.sort_values("day"), vix, left_on="day", right_index=True).sort_values("tc")
        X["vix_rank"], X["vix_chg5"] = j["rank"].values, j["chg5"].values
    else:
        X["vix_rank"] = X["vix_chg5"] = np.full(len(c), np.nan)
    return pd.DataFrame(X)


def targets(f: pd.DataFrame, tf: str, name: str) -> pd.DataFrame:
    o, h, l, c = (f[k].values.astype(float) for k in ("open", "high", "low", "close"))
    n, H = len(c), 24
    a = SW._atr(h, l, c)
    Y = {k: np.full(n, np.nan) for k in TARGETS}
    m = n - H - 1
    if m <= 0:
        return pd.DataFrame(Y)
    e = o[1:m + 1]
    Y["ret6"][:m] = (c[6:6 + m] - e) / a[:m]
    Y["ret24"][:m] = (c[H:H + m] - e) / a[:m]
    Y["range24"][:m] = (SW.swv(h[1:], H)[:m].max(1) - SW.swv(l[1:], H)[:m].min(1)) / a[:m]
    path = np.abs(np.diff(SW.swv(c[1:], H)[:m], axis=1)).sum(1) + np.abs(c[1:m + 1] - e)
    Y["eff24"][:m] = np.abs(c[H:H + m] - e) / np.where(path > 0, path, np.nan)
    B = SW.base_frame(f, tf)
    Y["probe_long"] = SW.probes(B, 1, name, tf)[0]
    Y["probe_short"] = SW.probes(B, -1, name, tf)[0]
    return pd.DataFrame(Y)


def ic_matrix(X: pd.DataFrame, Y: pd.DataFrame) -> np.ndarray:
    """Rank correlation of every feature with every target: each column ranked once over its own finite
    values, then the Pearson correlation of the ranks on the rows both have (close to Spearman, far faster)."""
    RX, RY = X.rank().values, Y.rank().values
    out = np.full((X.shape[1], Y.shape[1]), np.nan)
    for j in range(RY.shape[1]):
        y = RY[:, j]
        oky = np.isfinite(y)
        for i in range(RX.shape[1]):
            x = RX[:, i]
            ok = oky & np.isfinite(x)
            if ok.sum() < 300 or np.nanstd(x[ok]) == 0:
                continue
            out[i, j] = np.corrcoef(x[ok], y[ok])[0, 1]
    return out


CELL_TARGETS = ["ret24", "range24", "probe_long", "probe_short"]
PAIR_TARGETS = ["probe_long", "probe_short"]
MIN_CELL = 30


def bins(X: pd.DataFrame, k: int) -> np.ndarray:
    """Each feature cut into k equal-count bins by rank within this market and split (-1 where missing)."""
    P = ((X.rank() - 1) / X.notna().sum()).values
    Q = np.where(np.isfinite(P), np.minimum(np.floor(np.nan_to_num(P) * k), k - 1), -1).astype(np.int16)
    for i in range(X.shape[1]):
        col = Q[:, i]
        if len(np.unique(col[col >= 0])) < 2:   # constant: nothing to cut (binary features keep two bins)
            Q[:, i] = -1
    return Q


def decile_means(Q10: np.ndarray, Y: pd.DataFrame) -> np.ndarray:
    """Mean of each cell target in each decile of each feature: features x targets x 10 (NaN if thin).
    This sees what a single correlation misses: effects only at one extreme, U shapes, and reversals."""
    F = Q10.shape[1]
    out = np.full((F, len(CELL_TARGETS), 10), np.nan)
    for j, t in enumerate(CELL_TARGETS):
        y = Y[t].values
        oky = np.isfinite(y)
        for i in range(F):
            q = Q10[:, i]
            ok = oky & (q >= 0)
            if ok.sum() < 300:
                continue
            n = np.bincount(q[ok], minlength=10)
            sm = np.bincount(q[ok], y[ok], minlength=10)
            out[i, j] = np.where(n >= MIN_CELL, sm / np.maximum(n, 1), np.nan)
    return out


def pair_means(Q5: np.ndarray, Y: pd.DataFrame) -> np.ndarray:
    """Every pair of features, each cut into fifths: the mean net R of the long and short test trades in
    each of the 25 cells. pairs x 2 x 25. This is the exhaustive search for two readings that together
    make a trade, in either direction, including pairs where each reading alone says nothing."""
    F = Q5.shape[1]
    pairs = [(i, j) for i in range(F) for j in range(i + 1, F)]
    out = np.full((len(pairs), len(PAIR_TARGETS), 25), np.nan, dtype=np.float32)
    usable = (Q5 >= 0).any(0)
    for t_i, t in enumerate(PAIR_TARGETS):
        y = Y[t].values
        oky = np.isfinite(y)
        for p_i, (i, j) in enumerate(pairs):
            if not (usable[i] and usable[j]):
                continue
            ok = oky & (Q5[:, i] >= 0) & (Q5[:, j] >= 0)
            if ok.sum() < 1000:
                continue
            code = Q5[ok, i] * 5 + Q5[ok, j]
            n = np.bincount(code, minlength=25)
            sm = np.bincount(code, y[ok], minlength=25)
            out[p_i, t_i] = np.where(n >= MIN_CELL, sm / np.maximum(n, 1), np.nan)
    return out


def across(A: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Markets on axis 0: mean, t across markets, share of markets with the mean's sign, market count."""
    M = np.nanmean(A, 0)
    S = np.nanstd(A, 0, ddof=1)
    N = np.isfinite(A).sum(0)
    T = M / (S / np.sqrt(np.maximum(N, 1)))
    share = (np.sign(A) == np.sign(M)[None]).sum(0) / np.maximum(N, 1)
    return M, T, share, N


def summarise(ics: dict[str, np.ndarray]) -> pd.DataFrame:
    """Across markets: mean IC, t across markets, share of markets with the mean's sign."""
    A = np.stack(list(ics.values()))           # markets x features x targets
    M = np.nanmean(A, 0)
    S = np.nanstd(A, 0, ddof=1)
    N = np.isfinite(A).sum(0)
    T = M / (S / np.sqrt(np.maximum(N, 1)))
    share = (np.sign(A) == np.sign(M)[None]).sum(0) / np.maximum(N, 1)
    rows = []
    for i, fe in enumerate(FEATURES):
        for j, ta in enumerate(TARGETS):
            rows.append({"feature": fe, "field": next(k for k, v in FIELDS.items() if fe in v), "target": ta,
                         "ic": M[i, j], "t": T[i, j], "share": share[i, j], "markets": int(N[i, j])})
    return pd.DataFrame(rows)


def _both(d_stat, v_stat, need_share):
    """Same sign in discovery and validation, |t| >= 3 in both, and the share of markets agreeing."""
    (Md, Td, Sd, _), (Mv, Tv, Sv, _) = d_stat, v_stat
    return (np.abs(Td) >= 3) & (np.abs(Tv) >= 3) & (np.sign(Md) == np.sign(Mv)) & (Sd >= need_share) & (Sv >= need_share)


def shape_table(dec: dict) -> tuple[list, list]:
    """Non-linear readings of each feature against each cell target. Tail: top decile minus bottom decile
    (a negative tail is an inverse relation). U: both extremes against the middle (positive means the
    extremes lead to more, whichever side). Also every single decile whose test trade pays after costs."""
    mk = sorted(set(dec["discovery"]) & set(dec["validation"]))
    A = {s: np.stack([dec[s][m] for m in mk]) for s in dec}      # markets x F x T x 10
    shapes, cells = [], []
    stats = {}
    for s in A:
        a = A[s]
        tail = a[..., 9] - a[..., 0]
        u = (a[..., 0] + a[..., 9]) / 2 - np.nanmean(a[..., 3:7], -1)
        stats[s] = {"tail": across(tail), "u": across(u), "cell": across(a), "profile": np.nanmean(a, 0)}
    for kind in ("tail", "u"):
        real = _both(stats["discovery"][kind], stats["validation"][kind], 0.75)
        for i, fe in enumerate(FEATURES):
            for j, ta in enumerate(CELL_TARGETS):
                d, v = stats["discovery"][kind], stats["validation"][kind]
                if abs(d[1][i, j]) >= 3 or real[i, j]:
                    shapes.append({"feature": fe, "target": ta, "kind": kind, "real": bool(real[i, j]),
                                   "mean": d[0][i, j], "t": d[1][i, j], "share": d[2][i, j],
                                   "mean_val": v[0][i, j], "t_val": v[1][i, j], "share_val": v[2][i, j],
                                   "profile": stats["discovery"]["profile"][i, j].tolist(),
                                   "profile_val": stats["validation"]["profile"][i, j].tolist()})
    d, v = stats["discovery"]["cell"], stats["validation"]["cell"]
    real = _both(d, v, 0.7)
    for j, ta in enumerate(CELL_TARGETS):
        if not ta.startswith("probe"):
            continue
        for i, fe in enumerate(FEATURES):
            for q in range(10):
                if real[i, j, q]:
                    cells.append({"feature": fe, "target": ta, "decile": q, "mean_r": d[0][i, j, q], "t": d[1][i, j, q],
                                  "share": d[2][i, j, q], "mean_r_val": v[0][i, j, q], "t_val": v[1][i, j, q],
                                  "share_val": v[2][i, j, q], "markets": int(d[3][i, j, q])})
    return shapes, cells


def pair_table(prs: dict) -> tuple[list, int]:
    """Cells of feature pairs whose test trade's mean net R holds the same sign with |t| >= 3 across
    markets and agreement in 70% of markets, in discovery and in validation. Positive cells are trades;
    negative cells are conditions to stand aside (or to fade, which the other probe direction measures)."""
    F = len(FEATURES)
    pairs = [(i, j) for i in range(F) for j in range(i + 1, F)]
    mk = sorted(set(prs["discovery"]) & set(prs["validation"]))
    d = across(np.stack([prs["discovery"][m] for m in mk]).astype(float))
    v = across(np.stack([prs["validation"][m] for m in mk]).astype(float))
    real = _both(d, v, 0.7) & (d[3] >= 20) & (v[3] >= 20)
    hits = []
    for p_i, t_i, c in zip(*np.nonzero(real)):
        i, j = pairs[p_i]
        hits.append({"a": FEATURES[i], "a_fifth": int(c // 5), "b": FEATURES[j], "b_fifth": int(c % 5),
                     "probe": PAIR_TARGETS[t_i], "mean_r": d[0][p_i, t_i, c], "t": d[1][p_i, t_i, c],
                     "share": d[2][p_i, t_i, c], "markets": int(d[3][p_i, t_i, c]), "mean_r_val": v[0][p_i, t_i, c],
                     "t_val": v[1][p_i, t_i, c], "share_val": v[2][p_i, t_i, c]})
    hits.sort(key=lambda r: -abs(r["t"]) - abs(r["t_val"]))
    tests = int(np.isfinite(d[0]).sum())
    return hits, tests


def run(tfs=("H1", "H4", "D")) -> dict:
    t0 = time.time()
    h1 = SW.load_h1_all()
    from .current import fred
    v = fred("VIXCLS")
    vix = pd.DataFrame({"rank": v.rolling(250, min_periods=120).rank(pct=True),
                        "chg5": np.log(v / v.shift(5))}).sort_index()
    vix.index = vix.index.astype("datetime64[ns]")
    plan = {"H1": h1, "H4": {k: SW.resample(f, "H4") for k, f in h1.items()}, "D": {k: SW.resample(f, "D") for k, f in h1.items()}}
    out = {"features": FIELDS, "targets": TARGETS, "tfs": {}}
    for tf in tfs:
        frames = {k: f for k, f in plan[tf].items() if len(f) > (600 if tf == "D" else 3000)}
        bases = {k: SW.base_frame(f, tf) for k, f in frames.items()}
        kin = SW.kin_moves(frames, bases)
        panel = pd.concat({k: pd.Series(np.abs(bases[k]["mv24"]), index=frames[k]["tc"].values) for k in frames}, axis=1)
        crowd = panel.mean(1).where(panel.notna().sum(1) >= 10)
        crowd = crowd[~crowd.index.duplicated()]
        ctx = {"crowd": crowd, "vix": vix}
        ic = {"discovery": {}, "validation": {}}
        dec = {"discovery": {}, "validation": {}}
        prs = {"discovery": {}, "validation": {}}
        pooled = []
        inter_rows = {}
        for k, f in frames.items():
            X = features(f, tf, kin[k], ctx)[FEATURES]
            Y = targets(f, tf, k)
            ok = SW.quality(bases[k])
            sp = SW.split_code(f["tc"].values)
            for s, name in ((0, "discovery"), (1, "validation")):
                sel = ok & (sp == s)
                if sel.sum() < 500:
                    continue
                Xs, Ys = X[sel].reset_index(drop=True), Y[sel].reset_index(drop=True)
                ic[name][k] = ic_matrix(Xs, Ys)
                dec[name][k] = decile_means(bins(Xs, 10), Ys)
                prs[name][k] = pair_means(bins(Xs, 5), Ys)
            sel = ok & (sp == 0)
            if sel.sum() >= 500:
                pooled.append(X[sel].sample(min(3000, int(sel.sum())), random_state=0))
                inter_rows[k] = (X[sel].reset_index(drop=True), Y[sel].reset_index(drop=True))
            print(f"  {tf} {k} {time.time() - t0:.0f}s", flush=True)
        shapes, cells_dec = shape_table(dec)
        pair_hits, pair_tests = pair_table(prs)
        D_ = summarise(ic["discovery"])
        V_ = summarise(ic["validation"])
        J = D_.merge(V_[["feature", "target", "ic", "t", "share", "markets"]], on=["feature", "target"], suffixes=("", "_val"))
        J["real"] = (J["share"] >= 0.75) & (J["share_val"] >= 0.75) & (J["t"].abs() >= 3) & (J["t_val"].abs() >= 3) \
            & (np.sign(J["ic"]) == np.sign(J["ic_val"]))
        # redundancy: pooled rank correlations between features, clustered
        P = pd.concat(pooled, ignore_index=True)[FEATURES].dropna(axis=1, how="all")
        R = P.rank().corr().values
        cols = list(P.columns)
        dist = np.clip(1 - np.abs(np.nan_to_num(R)), 0, None)
        np.fill_diagonal(dist, 0)
        Z = linkage(squareform(dist, checks=False), "average")
        clusters = fcluster(Z, t=0.5, criterion="distance")
        groups = {}
        for c_, fe in zip(clusters, cols):
            groups.setdefault(int(c_), []).append(fe)
        # interactions: the IC of the strongest direction and energy features inside thirds of the others
        top_dir = J[(J["target"] == "ret24") & J["feature"].isin(DIRECTIONAL)].assign(a=lambda x: x["t"].abs()).nlargest(6, "a")["feature"].tolist()
        top_en = J[J["target"] == "range24"].assign(a=lambda x: x["t"].abs()).nlargest(4, "a")["feature"].tolist()
        conds = [f_ for f_ in ["atr_ratio", "er20", "entropy50", "dist_sma200", "z20", "bbw_rank", "sess_overlap", "kin24", "ac1_100"] if f_ in cols]
        inter = []
        for fe in top_dir:
            for cnd in conds:
                if cnd == fe:
                    continue
                vals = {0: [], 1: [], 2: []}
                for k, (X, Y) in inter_rows.items():
                    cv = X[cnd].values
                    if np.isfinite(cv).sum() < 1000:
                        continue
                    q = np.nanquantile(cv, [1 / 3, 2 / 3])
                    if q[0] == q[1]:
                        continue
                    for b, sel in enumerate([cv <= q[0], (cv > q[0]) & (cv <= q[1]), cv > q[1]]):
                        x, y = X[fe].values[sel], Y["ret24"].values[sel]
                        okk = np.isfinite(x) & np.isfinite(y)
                        if okk.sum() > 300:
                            vals[b].append(np.corrcoef(rankdata(x[okk]), rankdata(y[okk]))[0, 1])
                if all(len(v) >= 10 for v in vals.values()):
                    m = [float(np.mean(v)) for v in vals.values()]
                    t_ = [float(np.mean(v) / (np.std(v, ddof=1) / np.sqrt(len(v)))) for v in vals.values()]
                    inter.append({"feature": fe, "given": cnd, "ic_low": m[0], "ic_mid": m[1], "ic_high": m[2],
                                  "t_low": t_[0], "t_mid": t_[1], "t_high": t_[2], "markets": len(vals[0])})
        out["tfs"][tf] = {"markets": len(frames), "ic": J.to_dict("records"), "groups": groups, "interactions": inter,
                          "top_direction": top_dir, "top_energy": top_en, "shapes": shapes,
                          "decile_cells": cells_dec, "pair_tests": pair_tests, "pairs_found": len(pair_hits),
                          "pairs_positive": [r for r in pair_hits if r["mean_r"] > 0],
                          "pairs": pair_hits[:100]}   # the strongest 100; nearly all are cells to stand aside
        print(f"{tf}: {len(frames)} markets, {time.time() - t0:.0f}s", flush=True)
    OUT.write_text(json.dumps(jsonable(out), indent=1, default=str))
    record(out)
    return out


def record(out: dict, ledger=None) -> int:
    """Count every atlas comparison in the ledger, once per timeframe: IC rows, shape tests, decile cells
    and pair cells. The atlas reads discovery and validation only."""
    from .ledger import Ledger, hyp_id
    led = ledger or Ledger()
    total = 0
    for tf, d in out["tfs"].items():
        n = len(d["ic"]) + 2 * len(FEATURES) * len(CELL_TARGETS) + 10 * len(FEATURES) * 2 + int(d["pair_tests"])
        spec = {"origin": "lenses", "tf": tf, "version": 1}
        hid = hyp_id(spec)
        if not led.tested(hid, "discovery"):
            led.append({"hyp_id": hid, "split": "discovery", "origin": "lenses", "spec": spec, "trials": n,
                        "description": f"Lens atlas {tf}: IC, shapes, deciles and pair cells",
                        "status": "measured", "stats": {"real_ic": sum(r["real"] for r in d["ic"]),
                                                        "pairs_positive": len(d["pairs_positive"])}})
        total += n
    return total
