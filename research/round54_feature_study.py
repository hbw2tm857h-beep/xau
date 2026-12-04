"""Round 54: a pre-registered price-action feature study (FEATURE_STUDY.md).

Measures a fixed catalog of 37 indicator states on every eligible 15-minute gold
candle, 14 outcomes after it, and their associations, with block-robust
statistics, a bounded search (559 tests), three null models and a leakage audit.
Exploratory: nothing here reaches the live bot, the shadow alerts, the nursery
or the promotion workflow.

    python3 research/round54_feature_study.py --freeze   # write round54/plan_lock.json (before any result)
    python3 research/round54_feature_study.py            # run the study (checks the lock first)

Reuses Aurum's conventions: aurum.data (H4/D1 on the 17:00 New York close,
attach-by-close, news windows), aurum.config.CostModel and aurum.stats.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
from aurum import data as AD  # noqa: E402
from aurum.config import CostModel  # noqa: E402
from aurum.stats import benjamini_hochberg  # noqa: E402
import srsmc_v2 as V  # noqa: E402

OUT = os.path.join(HERE, "round54")
PLAN = os.path.join(HERE, "FEATURE_STUDY.md")
DATA = os.path.join(ROOT, "data")
YEARS = range(2008, 2027)

HORIZONS = (4, 16, 64)
TRADE_H, STOP_ATR, TARGET_ATR = 16, 1.0, 1.5
WARMUP = 2000
BLOCK_DAYS = 5
EMBARGO_DAYS = 90
SPLITS = {"discovery": ("2008-01-01", "2015-01-01"), "validation": ("2015-01-01", "2021-01-01"),
          "touched": ("2021-01-01", "2100-01-01")}
N1_SHIFTS, N2_SIMS, N3_SIMS = 200, 20, 10
COSTS = CostModel()

FEATURES = ["st_dir", "st_dist", "st_slope", "st_age", "st_flat", "atr_bps", "atr_pct", "atr_ratio", "compress",
            "compress_age", "expansion", "pos_32", "pos_256", "swing_hi_dist", "swing_lo_dist", "brk_up_dist",
            "brk_dn_dist", "hh_ll", "sr_above", "sr_below", "body", "wick_up", "wick_dn", "clv", "gap", "r1", "r4",
            "r16", "r96", "h1_st_dir", "h1_st_dist", "h4_trend", "d1_trend", "d1_atr_pct", "session", "news", "dow"]
OUTCOMES = [f"{k}_{h}" for h in HORIZONS for k in ("ret", "mfe", "mae", "range")] + ["tl", "ts"]
PAIRS = [("st_dist", "atr_ratio"), ("st_age", "compress"), ("st_slope", "st_dist"), ("st_flat", "st_dist"),
         ("pos_256", "d1_trend"), ("brk_up_dist", "compress"), ("body", "pos_32"), ("h1_st_dir", "st_dir"),
         ("expansion", "r16"), ("clv", "swing_lo_dist")]
PAIR_OUTCOMES = ["ret_16", "range_16", "tl", "ts"]
RIDGE_ALPHAS = (0.1, 1.0, 10.0, 100.0, 1000.0)
assert len(FEATURES) == 37 and len(OUTCOMES) == 14


# =============================================================== data quality
def load_raw() -> pd.DataFrame:
    parts = []
    for y in YEARS:
        p = os.path.join(DATA, f"xauusd_m15_{y}.csv.gz")
        df = pd.read_csv(p)
        parts.append(df)
    df = pd.concat(parts, ignore_index=True)
    df["t"] = pd.to_datetime(df["time_utc"])
    return df.drop(columns=["time_utc"])


def quality(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Apply the pre-registered rules in order; every exclusion is counted."""
    rep = {"raw_rows": int(len(df))}
    o, h, l, c = (df[k].astype(float) for k in ("open", "high", "low", "close"))
    bad = ~(np.isfinite(o) & np.isfinite(h) & np.isfinite(l) & np.isfinite(c)) | (o <= 0) | (h <= 0) | (l <= 0) | (c <= 0) \
        | (h < np.maximum(o, c)) | (l > np.minimum(o, c))
    rep["malformed"] = int(bad.sum()); df = df[~bad]
    n0 = len(df); df = df.sort_values("t").drop_duplicates("t", keep="last"); rep["duplicate_stamps"] = int(n0 - len(df))
    dow, hr = df["t"].dt.dayofweek, df["t"].dt.hour
    wk = ~((dow < 5) | ((dow == 6) & (hr >= 21)))
    rep["weekend"] = int(wk.sum()); df = df[~wk]
    flat = df["high"] == df["low"]
    rep["flat"] = int(flat.sum()); df = df[~flat].reset_index(drop=True)
    same = (df["open"].diff() == 0) & (df["high"].diff() == 0) & (df["low"].diff() == 0) & (df["close"].diff() == 0)
    run_id = (~same).cumsum()
    run_len = same.groupby(run_id).transform("sum") + 1
    frozen = run_len >= 4
    rep["frozen_runs"] = int(df.loc[frozen].groupby(run_id[frozen]).ngroups); rep["frozen_rows"] = int(frozen.sum())
    df = df[~frozen].reset_index(drop=True)
    pc = df["close"].shift(1)
    tr = np.maximum(df["high"] - df["low"], np.maximum((df["high"] - pc).abs(), (df["low"] - pc).abs()))
    atr_prev = rma(tr.values, 14)
    atr_prev = np.r_[np.nan, atr_prev[:-1]]
    spike = tr.values > 20 * atr_prev
    rep["spikes"] = int(np.nansum(spike)); df = df[~spike].reset_index(drop=True)
    step = df["t"].diff().dt.total_seconds() / 60
    dowp = df["t"].shift(1).dt.dayofweek
    weekend_break = (dowp == 4) & (df["t"].dt.dayofweek.isin([6, 0]))
    rep["gaps_over_15m"] = int(((step > 15) & ~weekend_break).sum())
    rep["gaps_over_2h"] = int(((step > 120) & ~weekend_break).sum())
    rep["eligible_rows"] = int(len(df))
    rep["first"], rep["last"] = str(df["t"].iloc[0]), str(df["t"].iloc[-1])
    df["tc"] = df["t"] + pd.Timedelta(minutes=15)
    return df.rename(columns={"open": "o", "high": "h", "low": "l", "close": "c"})[["t", "tc", "o", "h", "l", "c"]], rep


# =============================================================== indicators
def rma(x: np.ndarray, n: int) -> np.ndarray:
    x = np.asarray(x, float)
    out = np.full(len(x), np.nan)
    ok = np.nonzero(np.isfinite(x))[0]
    if len(ok) < n:
        return out
    s = ok[0]
    if s + n > len(x):
        return out
    out[s + n - 1] = np.mean(x[s:s + n])
    for i in range(s + n, len(x)):
        xi = x[i] if np.isfinite(x[i]) else out[i - 1]
        out[i] = (out[i - 1] * (n - 1) + xi) / n
    return out


def true_range(h, l, c):
    pc = np.r_[np.nan, c[:-1]]
    tr = np.fmax(h - l, np.fmax(np.abs(h - pc), np.abs(l - pc)))
    tr[0] = h[0] - l[0]
    return tr


def supertrend(h, l, c, n=10, m=3.0):
    a = rma(true_range(h, l, c), n)
    hl2 = (h + l) / 2
    N = len(c)
    up, dn, line = np.full(N, np.nan), np.full(N, np.nan), np.full(N, np.nan)
    d = np.zeros(N)
    for i in range(N):
        if not np.isfinite(a[i]):
            continue
        bu, bd = hl2[i] - m * a[i], hl2[i] + m * a[i]
        pu, pd_ = (up[i - 1], dn[i - 1]) if i else (np.nan, np.nan)
        up[i] = bu if not np.isfinite(pu) or c[i - 1] < pu else max(bu, pu)
        dn[i] = bd if not np.isfinite(pd_) or c[i - 1] > pd_ else min(bd, pd_)
        prev = d[i - 1] if i else 0
        if prev == 0:
            d[i] = 1
        elif prev == -1 and c[i] > pd_:
            d[i] = 1
        elif prev == 1 and c[i] < pu:
            d[i] = -1
        else:
            d[i] = prev
        line[i] = up[i] if d[i] == 1 else dn[i]
    d[~np.isfinite(line)] = np.nan
    return d, line


def run_length(flag: np.ndarray) -> np.ndarray:
    out = np.zeros(len(flag))
    for i in range(len(flag)):
        out[i] = (out[i - 1] + 1) if (flag[i] and i) else (1.0 if flag[i] else 0.0)
    return out


def since_flip(d: np.ndarray) -> np.ndarray:
    out = np.full(len(d), np.nan); last = None
    for i in range(len(d)):
        if not np.isfinite(d[i]):
            continue
        if i and np.isfinite(d[i - 1]) and d[i] != d[i - 1]:
            last = i
        if last is None:
            last = i
        out[i] = i - last
    return out


def trailing_pct(x: np.ndarray, w: int) -> np.ndarray:
    """Share of the previous w values below x_t (NaN until w previous values exist)."""
    n = len(x); out = np.full(n, np.nan)
    from numpy.lib.stride_tricks import sliding_window_view
    xf = x.astype(np.float64)
    for a in range(w, n, 20000):
        b = min(n, a + 20000)
        win = sliding_window_view(xf[a - w:b - 1], w)          # rows: previous w values for t = a..b-1
        cur = xf[a:b][:, None]
        with np.errstate(invalid="ignore"):
            v = np.where(np.isfinite(win).all(1), (win < cur).mean(1), np.nan)
        out[a:b] = np.where(np.isfinite(xf[a:b]), v, np.nan)
    return out


def roll(x: np.ndarray, w: int, fn: str) -> np.ndarray:
    s = pd.Series(x)
    r = getattr(s.rolling(w, min_periods=w), fn)()
    return r.values


def swing_levels(h, l, k=5):
    """Last confirmed swing high/low: a high above the k before and at least the k after, known k candles later."""
    n = len(h)
    hi, lo = np.full(n, np.nan), np.full(n, np.nan)
    prev_max = roll(h, k, "max"); prev_max = np.r_[np.nan, prev_max[:-1]]          # max of the k before p
    next_max = roll(h[::-1], k, "max")[::-1]; next_max = np.r_[next_max[1:], np.nan]  # max of the k after p
    prev_min = roll(l, k, "min"); prev_min = np.r_[np.nan, prev_min[:-1]]
    next_min = roll(l[::-1], k, "min")[::-1]; next_min = np.r_[next_min[1:], np.nan]
    ph = (h > prev_max) & (h >= next_max)
    pl = (l < prev_min) & (l <= next_min)
    known_h = np.full(n, np.nan); known_l = np.full(n, np.nan)
    p = np.nonzero(ph)[0]; p = p[p + k < n]; known_h[p + k] = h[p]
    p = np.nonzero(pl)[0]; p = p[p + k < n]; known_l[p + k] = l[p]
    hi = pd.Series(known_h).ffill().values; lo = pd.Series(known_l).ffill().values
    return hi, lo


def last_done(src_tc: np.ndarray, tc: np.ndarray) -> np.ndarray:
    """Index of the last higher-timeframe bar whose close is at or before each row's close (-1 if none)."""
    return np.searchsorted(src_tc, tc, side="right") - 1


def features(df: pd.DataFrame) -> pd.DataFrame:
    t = df["t"]; tc = df["tc"].values
    o, h, l, c = (df[k].values.astype(float) for k in ("o", "h", "l", "c"))
    n = len(c)
    tr = true_range(h, l, c)
    A = rma(tr, 14)
    A = np.where(A > 0, A, np.nan)
    A200 = rma(tr, 200)
    F = {}
    d, line = supertrend(h, l, c, 10, 3.0)
    F["st_dir"] = d
    F["st_dist"] = (c - line) / A
    F["st_slope"] = (line - np.r_[np.full(4, np.nan), line[:-4]]) / A
    F["st_age"] = np.log1p(since_flip(d))
    still = np.r_[False, np.round(line[1:], 3) == np.round(line[:-1], 3)]
    F["st_flat"] = np.where(np.isfinite(line), np.log1p(run_length(still)), np.nan)
    F["atr_bps"] = A / c * 1e4
    F["atr_pct"] = trailing_pct(A, 2000)
    F["atr_ratio"] = A / A200
    F["compress"] = (roll(h, 16, "max") - roll(l, 16, "min")) / A
    F["compress_age"] = np.where(np.isfinite(A200), np.log1p(run_length(A < A200)), np.nan)
    F["expansion"] = tr / np.r_[np.nan, A[:-1]]
    for w in (32, 256):
        mx, mn = roll(h, w, "max"), roll(l, w, "min")
        F[f"pos_{w}"] = (c - mn) / np.where(mx > mn, mx - mn, np.nan)
    sh, sl = swing_levels(h, l, 5)
    F["swing_hi_dist"] = (sh - c) / A
    F["swing_lo_dist"] = (c - sl) / A
    F["brk_up_dist"] = (np.r_[np.nan, roll(h, 96, "max")[:-1]] - c) / A
    F["brk_dn_dist"] = (c - np.r_[np.nan, roll(l, 96, "min")[:-1]]) / A
    upm = np.r_[np.nan, (h[1:] > h[:-1]).astype(float)]
    dnm = np.r_[np.nan, (l[1:] < l[:-1]).astype(float)]
    F["hh_ll"] = (roll(upm, 16, "sum") - roll(dnm, 16, "sum")) / 16
    # hourly bars from complete hours of 15-minute candles
    key = t.dt.floor("h")
    g = df.groupby(key)
    H = pd.DataFrame({"t": g["t"].first().dt.floor("h"), "o": g["o"].first(), "h": g["h"].max(), "l": g["l"].min(),
                      "c": g["c"].last(), "n": g["o"].size()})
    H = H[H["n"] == 4].reset_index(drop=True)
    H["tc"] = H["t"] + pd.Timedelta(hours=1)
    hh_, hl_, hc_ = H["h"].values, H["l"].values, H["c"].values
    hd = last_done(H["tc"].values, tc)
    okh = hd >= 0
    hdi = np.maximum(hd, 0)
    sr = V.sr_channels_v2({"h": hh_, "l": hl_, "c": hc_, "o": H["o"].values})["channels"]
    above, below = np.full(n, np.nan), np.full(n, np.nan)
    for i in range(n):
        if not okh[i]:
            continue
        ch = sr[hdi[i]]
        if ch is None or not np.isfinite(A[i]):
            continue
        ua, ub = 10.0, 10.0
        for top, bot in ch:
            if bot <= c[i] <= top:
                ua = ub = 0.0
                break
            if bot > c[i]:
                ua = min(ua, (bot - c[i]) / A[i])
            elif top < c[i]:
                ub = min(ub, (c[i] - top) / A[i])
        above[i], below[i] = ua, ub
    F["sr_above"], F["sr_below"] = above, below
    F["body"] = (c - o) / A
    F["wick_up"] = (h - np.maximum(o, c)) / A
    F["wick_dn"] = (np.minimum(o, c) - l) / A
    F["clv"] = (c - l) / np.where(h > l, h - l, np.nan)
    F["gap"] = (o - np.r_[np.nan, c[:-1]]) / A
    for k in (1, 4, 16, 96):
        F[f"r{k}"] = (c - np.r_[np.full(k, np.nan), c[:-k]]) / A
    h1d, h1line = supertrend(hh_, hl_, hc_, 10, 3.0)
    F["h1_st_dir"] = np.where(okh, h1d[hdi], np.nan)
    F["h1_st_dist"] = np.where(okh, (c - h1line[hdi]) / A, np.nan)
    base = df.rename(columns={"o": "open", "h": "high", "l": "low", "c": "close"})[["t", "tc", "open", "high", "low", "close"]]
    for hours, name in ((4, "h4"), (24, "d1")):
        R = AD.resample(base, hours)
        rc, rh, rl = R["close"].values, R["high"].values, R["low"].values
        ra = rma(true_range(rh, rl, rc), 14)
        sma = roll(rc, 50, "mean")
        idx = last_done(R["tc"].values, tc)
        ok = idx >= 0; ii = np.maximum(idx, 0)
        trend = (rc - sma) / ra
        F[f"{name}_trend"] = np.where(ok, trend[ii], np.nan)
        if name == "d1":
            F["d1_atr_pct"] = np.where(ok, trailing_pct(ra, 60)[ii], np.nan)
    hr = t.dt.hour.values
    F["session"] = np.where((hr >= 22) | (hr < 7), 0, np.where(hr < 12, 1, np.where(hr < 17, 2, 3))).astype(float)
    F["news"] = (AD.mark_events(t).values != "").astype(float)
    F["dow"] = t.dt.dayofweek.values.astype(float)
    out = pd.DataFrame({k: F[k] for k in FEATURES})
    return out


# =============================================================== outcomes
def outcomes(df: pd.DataFrame) -> pd.DataFrame:
    """Every outcome uses rows t+1 ... t+h only (asserted in the audit)."""
    t = df["t"].values
    o, h, l, c = (df[k].values.astype(float) for k in ("o", "h", "l", "c"))
    n = len(c)
    A = rma(true_range(h, l, c), 14)
    step = np.r_[0, np.diff(t).astype("timedelta64[m]").astype(float)]
    big = (step > 120).astype(float)
    cs_big = np.cumsum(big)
    O = {}
    for H_ in HORIZONS:
        j = np.arange(n) + H_
        ok = j < n
        jj = np.minimum(j, n - 1)
        gap_in = (cs_big[jj] - cs_big) > 0           # a gap over 2h at any step t+1..t+h
        valid = ok & ~gap_in & np.isfinite(A) & (A > 0)
        fmax = pd.Series(h).rolling(H_).max().shift(-H_).values
        fmin = pd.Series(l).rolling(H_).min().shift(-H_).values
        O[f"ret_{H_}"] = np.where(valid, (c[jj] - c) / A, np.nan)
        O[f"mfe_{H_}"] = np.where(valid, (fmax - c) / A, np.nan)
        O[f"mae_{H_}"] = np.where(valid, (c - fmin) / A, np.nan)
        O[f"range_{H_}"] = np.where(valid, (fmax - fmin) / A, np.nan)
    O["tl"], O["ts"] = trades(df, A, cs_big)
    return pd.DataFrame(O)


def h1_atr(df: pd.DataFrame) -> np.ndarray:
    key = df["t"].dt.floor("h")
    g = df.groupby(key)
    H = pd.DataFrame({"h": g["h"].max(), "l": g["l"].min(), "c": g["c"].last(), "n": g["o"].size()})
    H = H[H["n"] == 4]
    a = rma(true_range(H["h"].values, H["l"].values, H["c"].values), 14)
    tc = (H.index + pd.Timedelta(hours=1)).values
    idx = last_done(tc, df["tc"].values)
    return np.where(idx >= 0, a[np.maximum(idx, 0)], np.nan)


def trades(df, A, cs_big):
    t = df["t"]
    o, h, l, c = (df[k].values.astype(float) for k in ("o", "h", "l", "c"))
    n = len(c)
    news = (AD.mark_events(t).values != "")
    hr = t.dt.hour.values
    roll_ = (hr >= 21) & (hr < 23)
    ah1 = h1_atr(df)
    res = {}
    for d in (1, -1):
        R = np.full(n, np.nan)
        e_i = np.arange(n) + 1
        last = np.arange(n) + TRADE_H
        ok = (last < n) & np.isfinite(A) & (A > 0) & np.isfinite(ah1)
        ok &= (cs_big[np.minimum(last, n - 1)] - cs_big) == 0
        idx = np.nonzero(ok)[0]
        ei = e_i[idx]
        nw = news[ei]
        slip = np.array([COSTS.slippage(a, b) for a, b in zip(ah1[idx], nw)])
        spread = np.array([COSTS.spread(p, b, r) for p, b, r in zip(o[ei], nw, roll_[ei])])
        entry = o[ei] + d * slip
        risk = STOP_ATR * A[idx]
        stop = entry - d * risk
        target = entry + d * TARGET_ATR * A[idx]
        done = np.zeros(len(idx), bool)
        exitp = np.full(len(idx), np.nan)
        for k in range(TRADE_H):
            b = idx + 1 + k
            hit_s = (l[b] <= stop) if d == 1 else (h[b] >= stop)
            hit_t = (h[b] >= target) if d == 1 else (l[b] <= target)
            new_s = ~done & hit_s
            if k > 0:
                gapped = new_s & (((o[b] - stop) * d) < 0)
                px = np.where(gapped, o[b], stop)
            else:
                px = stop
            exitp = np.where(new_s, px - d * slip, exitp)
            done |= new_s
            new_t = ~done & hit_t
            exitp = np.where(new_t, target, exitp)
            done |= new_t
        b = idx + TRADE_H
        exitp = np.where(done, exitp, c[b] - d * slip)
        R[idx] = ((exitp - entry) * d - spread) / risk
        res[d] = R
    return res[1], res[-1]


# =============================================================== splits
def split_masks(t: pd.Series, valid_rows: np.ndarray) -> dict:
    tt = t.values
    end64 = np.r_[tt[64:], np.full(64, np.datetime64("2100-01-01"), dtype=tt.dtype)]
    out = {}
    for name, (a, b) in SPLITS.items():
        a_, b_ = np.datetime64(a), np.datetime64(b)
        start = a_ + np.timedelta64(EMBARGO_DAYS, "D") if name != "discovery" else a_
        m = valid_rows & (tt >= start) & (tt < b_) & (end64 < b_)
        out[name] = m
    return out


# =============================================================== statistics
def zscores(x, mask):
    from scipy.stats import rankdata
    r = rankdata(x[mask])
    return (r - r.mean()) / r.std()


def block_ids(t: pd.Series) -> np.ndarray:
    day = t.dt.normalize()
    tdays = np.unique(day.values)
    pos = np.searchsorted(tdays, day.values)
    return pos // BLOCK_DAYS


def corr_test(zx, zy, blk):
    """Spearman rho (ranks standardised within the split), block-robust SE, z, effective n."""
    p = zx * zy
    n = len(p)
    rho = p.mean()
    ub, bi = np.unique(blk, return_inverse=True)
    S = np.bincount(bi, p - rho)
    var_b = (S ** 2).sum() / n ** 2
    var_i = p.var() / n
    se = math.sqrt(var_b) if var_b > 0 else float("nan")
    return float(rho), float(rho / se) if se else 0.0, float(n * var_i / var_b) if var_b > 0 else float("nan")


def p2(z):
    return math.erfc(abs(z) / math.sqrt(2))


def p1(z):
    return 0.5 * math.erfc(z / math.sqrt(2))


def quintile_edges(x, mask):
    v = x[mask & np.isfinite(x)]
    e = np.unique(np.quantile(v, [0.2, 0.4, 0.6, 0.8]))
    return e


def quintile_means(x, y, mask, edges):
    m = mask & np.isfinite(x) & np.isfinite(y)
    q = np.searchsorted(edges, x[m], side="right")
    nb = len(edges) + 1
    cnt = np.bincount(q, minlength=nb); s = np.bincount(q, y[m], minlength=nb)
    return [float(a / b) if b else None for a, b in zip(s, cnt)], [int(b) for b in cnt]


def singles(Fv, Ov, masks, blk, edges):
    """All 37 x 14 single tests in every split."""
    rows = []
    for sp, m in masks.items():
        zF = {f: None for f in FEATURES}
        for f in FEATURES:
            pass
        for oc in OUTCOMES:
            mm = m & np.isfinite(Ov[oc])
            if mm.sum() < 100:
                continue
            zy = zscores(Ov[oc], mm)
            b = blk[mm]
            for f in FEATURES:
                zx = zscores(Fv[f], mm)
                rho, z, neff = corr_test(zx, zy, b)
                qm, qn = quintile_means(Fv[f], Ov[oc], mm, edges[f])
                good = [x for x in qm if x is not None]
                rows.append({"split": sp, "kind": "single", "feature": f, "outcome": oc, "n": int(mm.sum()),
                             "n_eff": neff, "rho": rho, "z": z, "q_means": qm, "q_counts": qn,
                             "q5_minus_q1": (good[-1] - good[0]) if len(good) >= 2 else None})
    return rows


def ecdf_map(x, ref_mask):
    v = np.sort(x[ref_mask & np.isfinite(x)])
    return np.searchsorted(v, x, side="right") / len(v) - 0.5


def ols(X, y):
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    return beta


def pairs(Fv, Ov, masks, blk):
    rows = []
    md = masks["discovery"]
    for a, b in PAIRS:
        ua, ub = ecdf_map(Fv[a], md), ecdf_map(Fv[b], md)
        for oc in PAIR_OUTCOMES:
            y = Ov[oc]
            fit = md & np.isfinite(y) & np.isfinite(ua) & np.isfinite(ub)
            XA = np.column_stack([np.ones(fit.sum()), ua[fit], ub[fit]])
            XB = np.column_stack([XA, ua[fit] * ub[fit]])
            bA, bB = ols(XA, y[fit]), ols(XB, y[fit])
            # discovery: the product term against the two-feature model (residual correlation, block-robust)
            ry = y[fit] - XA @ bA
            rp = (ua[fit] * ub[fit]) - XA @ ols(XA, ua[fit] * ub[fit])
            zr = (ry - ry.mean()) / ry.std(); zp = (rp - rp.mean()) / rp.std()
            rho, z, neff = corr_test(zr, zp, blk[fit])
            rows.append({"split": "discovery", "kind": "pair", "feature": f"{a} x {b}", "outcome": oc,
                         "n": int(fit.sum()), "n_eff": neff, "rho": rho, "z": z,
                         "coef_product": float(bB[3])})
            for sp in ("validation", "touched"):
                mm = masks[sp] & np.isfinite(y) & np.isfinite(ua) & np.isfinite(ub)
                XA_ = np.column_stack([np.ones(mm.sum()), ua[mm], ub[mm]])
                XB_ = np.column_stack([XA_, ua[mm] * ub[mm]])
                eA, eB = y[mm] - XA_ @ bA, y[mm] - XB_ @ bB
                g = eA ** 2 - eB ** 2                     # > 0 when the product term helps out of sample
                gbar = g.mean()
                _, bi = np.unique(blk[mm], return_inverse=True)
                S = np.bincount(bi, g - gbar)
                se = math.sqrt((S ** 2).sum()) / len(g)
                rows.append({"split": sp, "kind": "pair", "feature": f"{a} x {b}", "outcome": oc, "n": int(mm.sum()),
                             "incr_r2": float(gbar / np.var(y[mm])), "z": float(gbar / se) if se else 0.0,
                             "r2_two_feature": float(1 - np.mean(eA ** 2) / np.var(y[mm]))})
    return rows


def ridge_model(Fv, Ov, masks, blk, t):
    from sklearn.linear_model import Ridge
    tt = t.values
    m_fit = masks["discovery"] & (tt < np.datetime64("2013-01-01"))
    m_tune = masks["discovery"] & (tt >= np.datetime64("2013-01-01"))
    U = np.column_stack([ecdf_map(Fv[f], m_fit) for f in FEATURES])
    y = Ov["ret_16"]
    fin = np.isfinite(U).all(1) & np.isfinite(y)
    best = None
    for a in RIDGE_ALPHAS:
        mdl = Ridge(alpha=a).fit(U[m_fit & fin][::4], y[m_fit & fin][::4])
        pr = mdl.predict(U[m_tune & fin])
        cr = float(np.corrcoef(pr, y[m_tune & fin])[0, 1])
        if best is None or cr > best[1]:
            best = (a, cr, mdl)
    a, cr, mdl = best
    pt = mdl.predict(U[m_tune & fin])
    lo, hi = np.quantile(pt, [0.1, 0.9])
    out = {"alpha": a, "tune_corr": cr, "coefs": dict(zip(FEATURES, map(float, mdl.coef_)))}
    for sp in ("validation", "touched"):
        mm = masks[sp] & fin
        pr = mdl.predict(U[mm])
        zp = (pr - pr.mean()) / pr.std(); zy = (y[mm] - y[mm].mean()) / y[mm].std()
        rho, z, neff = corr_test(zp, zy, blk[mm])
        tl, ts = Ov["tl"][mm], Ov["ts"][mm]
        sel_l, sel_s = pr >= hi, pr <= lo
        r = np.r_[tl[sel_l], ts[sel_s]]; r = r[np.isfinite(r)]
        bl = np.r_[blk[mm][sel_l], blk[mm][sel_s]][np.isfinite(np.r_[tl[sel_l], ts[sel_s]])]
        net, zn = block_mean(r, bl)
        d1 = Fv["d1_trend"][mm]
        rb = np.where(d1 > 0, tl, np.where(d1 < 0, ts, np.nan)); okb = np.isfinite(rb)
        bnet, bz = block_mean(rb[okb], blk[mm][okb])
        out[sp] = {"corr": rho, "z": z, "n": int(mm.sum()), "n_eff": neff, "trades": int(len(r)),
                   "net_r": net, "net_z": zn, "baseline_net_r": bnet, "baseline_z": bz, "baseline_trades": int(okb.sum())}
    return out


def block_mean(r, blk):
    if len(r) < 2:
        return float("nan"), 0.0
    m = r.mean()
    _, bi = np.unique(blk, return_inverse=True)
    S = np.bincount(bi, r - m)
    se = math.sqrt((S ** 2).sum()) / len(r)
    return float(m), float(m / se) if se else 0.0


# =============================================================== nulls
def max_abs_z(Fv, Ov, masks, blk, ymap=None, cache=None):
    """Largest |z| over the 518 single tests in each split (the search statistic). With ymap
    (N1), outcome values are taken from the shifted rows; feature ranks are computed once per
    split and outcome-row set and cached, which changes no number."""
    from scipy.stats import rankdata
    cache = {} if cache is None else cache
    out = {}
    for sp, m in masks.items():
        best = 0.0
        idx = np.nonzero(m)[0]
        for oc in OUTCOMES:
            y = Ov[oc][idx] if ymap is None else Ov[oc][ymap[sp]]
            ok = np.isfinite(y)
            if ok.sum() < 100:
                continue
            sel = idx[ok]
            ry = rankdata(y[ok]); zy = (ry - ry.mean()) / ry.std()
            b = blk[sel]
            key = (sp, ok.tobytes().__hash__(), len(sel))
            if key not in cache:
                zs = {}
                for f in FEATURES:
                    rx = rankdata(Fv[f][sel]); zs[f] = (rx - rx.mean()) / rx.std()
                cache[key] = zs
            for f in FEATURES:
                _, z, _ = corr_test(cache[key][f], zy, b)
                best = max(best, abs(z))
        out[sp] = best
    return out


def shift_maps(t: pd.Series, masks: dict, rng) -> dict:
    """N1: for each split, the row each row's outcome is taken from: same time a whole number
    of weeks (>= 8) later, wrapping around within the split."""
    tt = t.values.astype("datetime64[m]").astype(np.int64)
    out = {}
    for sp, m in masks.items():
        idx = np.nonzero(m)[0]
        ts_ = tt[idx]
        span = ts_[-1] - ts_[0] + 1
        weeks = span // (7 * 1440)
        k = int(rng.integers(8, max(9, weeks - 8)))
        target = ts_[0] + ((ts_ - ts_[0]) + k * 7 * 1440) % span
        j = np.searchsorted(ts_, target)
        j = np.minimum(j, len(idx) - 1)
        out[sp] = idx[j]
    return out


def rebuild_days(df: pd.DataFrame, rng, mode: str) -> pd.DataFrame:
    """N2 (moving blocks of 5 days) or N3 (candles shuffled within each day)."""
    o, h, l, c = (df[k].values.astype(float) for k in ("o", "h", "l", "c"))
    pc = np.r_[o[0], c[:-1]]
    gap, up, dn, body = o - pc, h - o, l - o, c - o
    day = df["t"].dt.normalize().values
    udays, starts = np.unique(day, return_index=True)
    ends = np.r_[starts[1:], len(day)]
    tod = (df["t"].values - day)
    if mode == "N3":
        perm = np.arange(len(o))
        for a, b in zip(starts, ends):
            perm[a:b] = a + rng.permutation(b - a)
        times = df["t"].values
    else:
        nd = len(udays)
        chosen = []
        while len(chosen) < nd:
            s = int(rng.integers(0, nd - BLOCK_DAYS))
            chosen += list(range(s, s + BLOCK_DAYS))
        chosen = chosen[:nd]
        perm = np.concatenate([np.arange(starts[k], ends[k]) for k in chosen])
        times = np.concatenate([udays[slot] + tod[starts[k]:ends[k]] for slot, k in enumerate(chosen)])
    g, u, dd, bo = gap[perm], up[perm], dn[perm], body[perm]
    no = np.empty(len(perm)); nc = np.empty(len(perm)); prev = o[0] - g[0]
    for i in range(len(perm)):
        no[i] = prev + g[i]; nc[i] = no[i] + bo[i]; prev = nc[i]
    out = pd.DataFrame({"t": pd.to_datetime(times), "o": no, "h": no + u, "l": no + dd, "c": nc})
    out = out.sort_values("t", kind="stable").drop_duplicates("t").reset_index(drop=True)
    out["tc"] = out["t"] + pd.Timedelta(minutes=15)
    return out[["t", "tc", "o", "h", "l", "c"]]


def build(df):
    Fd = features(df); Od = outcomes(df)
    Fv = {f: Fd[f].values for f in FEATURES}; Ov = {k: Od[k].values for k in OUTCOMES}
    valid = np.isfinite(np.column_stack([Fv[f] for f in FEATURES])).all(1)
    valid[:WARMUP] = False
    masks = split_masks(df["t"], valid)
    return Fv, Ov, masks, block_ids(df["t"]), valid


_G = None


def n1_job(i):
    """One N1 search: shift number i, with its own seed (5401 + i)."""
    Fv, Ov, masks, blk, t = _G
    return max_abs_z(Fv, Ov, masks, blk, ymap=shift_maps(t, masks, np.random.default_rng(5401 + i)))


def null_job(args):
    mode, seed = args
    df, _ = quality(load_raw())
    rng = np.random.default_rng(seed)
    S = rebuild_days(df, rng, mode)
    Fv, Ov, masks, blk, _ = build(S)
    return mode, seed, max_abs_z(Fv, Ov, masks, blk)


# =============================================================== leakage audit
def leakage_audit(df: pd.DataFrame, n_cuts=25, seed=54) -> dict:
    rng = np.random.default_rng(seed)
    start0 = int(np.searchsorted(df["t"].values, np.datetime64("2009-01-01")))
    rows = []
    for k in sorted(rng.integers(start0 + 30000, len(df) - 2000, n_cuts)):
        s = k - 30000
        full = features(df.iloc[s:k + 2000].reset_index(drop=True)).iloc[k - s]
        cut = features(df.iloc[s:k + 1].reset_index(drop=True)).iloc[k - s]
        for f in FEATURES:
            a, b = full[f], cut[f]
            same = (pd.isna(a) and pd.isna(b)) or (np.isfinite(a) and np.isfinite(b) and abs(a - b) <= 1e-9 * max(1, abs(a)))
            rows.append({"cut": str(df["t"].iloc[k]), "feature": f, "match": bool(same), "full": float(a), "truncated": float(b)})
    # outcomes: recompute a sample directly from rows t+1..t+h
    O = outcomes(df)
    c, h, l = df["c"].values, df["h"].values, df["l"].values
    A = rma(true_range(h, l, c), 14)
    bad = 0; checked = 0
    for i in rng.integers(WARMUP, len(df) - 100, 2000):
        for H_ in HORIZONS:
            v = O[f"mfe_{H_}"].iloc[i]
            if np.isnan(v):
                continue
            checked += 1
            if abs(v - (h[i + 1:i + 1 + H_].max() - c[i]) / A[i]) > 1e-9:
                bad += 1
    mism = [r for r in rows if not r["match"]]
    return {"feature_checks": len(rows), "feature_mismatches": len(mism), "mismatches": mism[:50],
            "outcome_checks": checked, "outcome_mismatches": bad, "pass": not mism and bad == 0}


# =============================================================== plan lock
def sha(path):
    hsh = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            hsh.update(chunk)
    return hsh.hexdigest()


def lock_contents():
    files = [PLAN, os.path.abspath(__file__)] + [os.path.join(DATA, f"xauusd_m15_{y}.csv.gz") for y in YEARS]
    return {os.path.relpath(p, ROOT): sha(p) for p in files}


def freeze():
    os.makedirs(OUT, exist_ok=True)
    lock = {"frozen_at": datetime.now(timezone.utc).isoformat(), "sha256": lock_contents(),
            "search": {"features": len(FEATURES), "outcomes": len(OUTCOMES), "horizons": list(HORIZONS),
                       "single_tests": len(FEATURES) * len(OUTCOMES), "pair_tests": len(PAIRS) * len(PAIR_OUTCOMES),
                       "model_configs": len(RIDGE_ALPHAS), "model_tests": 1,
                       "total_tests": len(FEATURES) * len(OUTCOMES) + len(PAIRS) * len(PAIR_OUTCOMES) + 1}}
    with open(os.path.join(OUT, "plan_lock.json"), "w") as f:
        json.dump(lock, f, indent=2)
    print(json.dumps(lock["search"]))


def check_lock():
    with open(os.path.join(OUT, "plan_lock.json")) as f:
        lock = json.load(f)
    now = lock_contents()
    changed = [k for k, v in lock["sha256"].items() if now.get(k) != v]
    return lock, changed


# =============================================================== main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", action="store_true")
    args = ap.parse_args()
    if args.freeze:
        return freeze()
    lock, changed = check_lock()
    if changed:
        print("PLAN OR DATA CHANGED SINCE THE FREEZE:", changed, "- results are exploratory", flush=True)
    raw = load_raw()
    df, qrep = quality(raw)
    print("quality:", json.dumps(qrep), flush=True)
    Fv, Ov, masks, blk, valid = build(df)
    qrep["warmup_or_missing_feature_rows"] = int((~valid).sum())
    qrep["split_rows"] = {k: int(v.sum()) for k, v in masks.items()}
    print("split rows:", qrep["split_rows"], flush=True)
    audit = leakage_audit(df)
    print(f"leakage audit: {audit['feature_mismatches']} feature mismatches of {audit['feature_checks']}, "
          f"{audit['outcome_mismatches']} outcome mismatches of {audit['outcome_checks']}", flush=True)
    edges = {f: quintile_edges(Fv[f], masks["discovery"]) for f in FEATURES}
    S1 = singles(Fv, Ov, masks, blk, edges)
    S2 = pairs(Fv, Ov, masks, blk)
    M = ridge_model(Fv, Ov, masks, blk, df["t"])
    # ---- discovery: BH over the full family of 559
    disc = [r for r in S1 + S2 if r["split"] == "discovery"]
    pv = np.array([p2(r["z"]) for r in disc] + [p1(M["tune_corr"] * math.sqrt(max(1, masks["discovery"].sum() / 8)))])
    q = benjamini_hochberg(pv)
    for r, qq, pp in zip(disc, q[:-1], pv[:-1]):
        r["p"], r["q"] = float(pp), float(qq)
    M["discovery_p"], M["discovery_q"] = float(pv[-1]), float(q[-1])
    short = [r for r in disc if r["q"] < 0.10]
    model_short = M["discovery_q"] < 0.10
    # ---- validation: Holm over the frozen shortlist, same sign
    look = {(r["kind"], r["feature"], r["outcome"], r["split"]): r for r in S1 + S2}
    vals = []
    for r in short:
        v = look.get((r["kind"], r["feature"], r["outcome"], "validation"))
        if v is None:
            continue
        sign = np.sign(r["rho"]) if r["kind"] == "single" else 1.0
        vals.append((p1(v["z"] * sign), r, v))
    if model_short:
        vals.append((p1(M["validation"]["z"]), {"kind": "model", "feature": "ridge", "outcome": "ret_16"}, M["validation"]))
    vals.sort(key=lambda z: z[0])
    m_ = len(vals); passed = []
    for i, (p, r, v) in enumerate(vals):
        if p <= 0.05 / (m_ - i):
            passed.append((p, r, v))
        else:
            break
    # ---- touched period, once, for the validation survivors
    results_hold = []
    for p, r, v in passed:
        if r["kind"] == "model":
            h_ = M["touched"]; sign = 1.0
        else:
            h_ = look[(r["kind"], r["feature"], r["outcome"], "touched")]
            sign = np.sign(r["rho"]) if r["kind"] == "single" else 1.0
        actionable = None
        if r["kind"] == "single" and r["outcome"] in ("tl", "ts"):
            fav = -1 if r["rho"] > 0 else 0
            vq, hq = v["q_means"][fav], h_["q_means"][fav]
            actionable = bool(vq is not None and hq is not None and vq > 0 and hq > 0)
        if r["kind"] == "model":
            actionable = bool(M["validation"]["net_r"] > 0 and M["touched"]["net_r"] > 0)
        results_hold.append({"test": f"{r['kind']} {r['feature']} -> {r['outcome']}", "validation_p_one_sided": p,
                             "touched_z_same_sign": float(h_["z"] * sign), "touched_same_sign": bool(h_["z"] * sign > 0),
                             "potentially_actionable": actionable})
    # ---- nulls
    real_max = max_abs_z(Fv, Ov, masks, blk)
    global _G
    _G = (Fv, Ov, masks, blk, df["t"])
    import multiprocessing as mp
    with ProcessPoolExecutor(max_workers=int(os.environ.get("WORKERS", "9")), mp_context=mp.get_context("fork")) as ex:
        n1 = list(ex.map(n1_job, range(N1_SHIFTS)))
    print("N1 done", flush=True)
    jobs = [("N2", 100 + i) for i in range(N2_SIMS)] + [("N3", 200 + i) for i in range(N3_SIMS)]
    with ProcessPoolExecutor(max_workers=int(os.environ.get("WORKERS", "9"))) as ex:
        nn = list(ex.map(null_job, jobs))
    nulls = {"N1": n1, "N2": [r for m, s, r in nn if m == "N2"], "N3": [r for m, s, r in nn if m == "N3"]}
    null_cmp = {}
    for name, lst in nulls.items():
        null_cmp[name] = {sp: {"real_max_abs_z": real_max[sp], "null_max_abs_z": [x[sp] for x in lst],
                               "share_null_at_least_real": float(np.mean([x[sp] >= real_max[sp] for x in lst]))}
                          for sp in masks}
    # ---- outputs
    os.makedirs(OUT, exist_ok=True)
    pd.DataFrame(S1).to_csv(os.path.join(OUT, "singles.csv.gz"), index=False)
    pd.DataFrame(S2).to_csv(os.path.join(OUT, "pairs.csv"), index=False)
    shortlist = [h for h in results_hold if h["touched_same_sign"]]
    summary = {"lock_changed_files": changed, "quality": qrep, "leakage_audit": audit, "model": M,
               "discovery_shortlist": len(short), "validation_passed": len(passed), "touched": results_hold,
               "nulls": null_cmp, "shortlist": shortlist,
               "ledger": {"single_tests_per_split": len(FEATURES) * len(OUTCOMES), "pair_tests": len(PAIRS) * len(PAIR_OUTCOMES),
                          "model_tests": 1, "model_configurations": len(RIDGE_ALPHAS), "family": len(disc) + 1,
                          "validation_tests": m_, "touched_tests": len(results_hold),
                          "null_searches": {k: len(v) for k, v in nulls.items()},
                          "splits": list(SPLITS), "horizons": list(HORIZONS), "markets": ["XAUUSD"], "timeframes": ["M15"]},
               "run": datetime.now(timezone.utc).isoformat()}
    with open(os.path.join(OUT, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1, default=float)
    with open(os.path.join(OUT, "shortlist.json"), "w") as f:
        json.dump({"frozen_at": summary["run"], "eligible_for": "a new forward-only paper test on data after this date",
                   "hypotheses": shortlist}, f, indent=1, default=float)
    atlas(S1, null_cmp, summary)
    print(f"discovery shortlist {len(short)} of {len(disc) + 1}; validation passed {len(passed)}; "
          f"touched same sign {len(shortlist)}", flush=True)
    for sp in masks:
        print(f"max |z| {sp}: real {real_max[sp]:.2f}; N1 95th pct {np.quantile([x[sp] for x in n1], 0.95):.2f}; "
              f"N2 max {max(x[sp] for x in nulls['N2']):.2f}; N3 max {max(x[sp] for x in nulls['N3']):.2f}", flush=True)


def atlas(S1, null_cmp, summary):
    df = pd.DataFrame(S1)
    L = ["# Round 54 anatomy atlas", "",
         "Each feature's five quintiles (edges from 2008-14) and the average outcome in each, on 2015-20 (validation),",
         "in ATR (trades in R, after costs). rho is the Spearman correlation and z its block-robust z on 2015-20.",
         "Descriptive and predictive only: see summary.json for which tests survived the corrections.", ""]
    for oc, title in (("ret_16", "Direction: move over the next 4 hours"), ("range_16", "Volatility: range of the next 4 hours"),
                      ("mfe_16", "Favourable excursion (long), next 4 hours"), ("mae_16", "Adverse excursion (long), next 4 hours"),
                      ("tl", "Long trade (1 ATR stop, 1.5 ATR target, 4 hours), net R"),
                      ("ts", "Short trade, net R")):
        L += [f"## {title}", "", "| Feature | Q1 | Q2 | Q3 | Q4 | Q5 | rho | z |", "|---|---|---|---|---|---|---|---|"]
        d = df[(df["split"] == "validation") & (df["outcome"] == oc)].copy()
        d["az"] = d["z"].abs()
        for _, r in d.sort_values("az", ascending=False).iterrows():
            qs = [("%+.3f" % x) if x is not None else "" for x in r["q_means"]] + [""] * (5 - len(r["q_means"]))
            L.append(f"| {r['feature']} | " + " | ".join(qs[:5]) + f" | {r['rho']:+.3f} | {r['z']:+.1f} |")
        L.append("")
    with open(os.path.join(OUT, "ATLAS.md"), "w") as f:
        f.write("\n".join(L))


if __name__ == "__main__":
    main()
