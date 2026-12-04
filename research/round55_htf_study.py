"""Round 55: the feature study on 4-hour and daily gold (HTF_STUDY.md).

Round 54's method (round54_feature_study.py, whose tested helpers are reused) on
the 4-hour and daily timeframes, with horizons of 1 to 20 days, trade fills
resolved on hourly bars, and financing for multi-day holds. Exploratory: nothing
reaches the live bot, the shadow alerts, the nursery or the promotion workflow.

    python3 research/round55_htf_study.py --freeze   # write round55/plan_lock.json (before any result)
    python3 research/round55_htf_study.py            # run the study
"""
from __future__ import annotations

import argparse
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
import round54_feature_study as R54  # noqa: E402
import srsmc_v2 as V  # noqa: E402

OUT = os.path.join(HERE, "round55")
PLAN = os.path.join(HERE, "HTF_STUDY.md")
DATA = os.path.join(ROOT, "data")
H1_FILES = ["xauusd_h1_2003_2007.csv.gz", "xauusd_h1_2008_2015.csv", "xauusd_h1.csv"]

TF = {"H4": {"hours": 4, "horizons": (6, 30, 60), "trade_bars": 30},
      "D1": {"hours": 24, "horizons": (1, 5, 20), "trade_bars": 5}}
WARMUP = 150
BLOCK_DAYS = 25
EMBARGO_DAYS = 180
MAX_STEP_DAYS = 4
FIN_RATE = 0.03
SPLITS = {"discovery": ("2003-01-01", "2013-01-01"), "validation": ("2013-01-01", "2020-01-01"),
          "touched": ("2020-01-01", "2100-01-01")}
N1_SHIFTS, N2_SIMS, N3_SIMS = 200, 20, 10
COSTS = CostModel()

FEATURES = ["st_dir", "st_dist", "st_slope", "st_age", "st_flat", "atr_bps", "atr_pct", "atr_ratio", "compress",
            "compress_age", "expansion", "pos_20", "pos_120", "swing_hi_dist", "swing_lo_dist", "brk_up_dist",
            "brk_dn_dist", "hh_ll", "sr_above", "sr_below", "body", "wick_up", "wick_dn", "clv", "gap", "r1", "r5",
            "r20", "r60", "ma50_dist", "ma50_slope", "htf_st_dir", "htf_trend", "news", "slot"]
OUTCOMES = [f"{k}_{s}" for s in ("s", "m", "l") for k in ("ret", "mfe", "mae", "range")] + ["tl", "ts"]
PAIRS = [("st_dist", "atr_ratio"), ("st_age", "compress"), ("st_slope", "st_dist"), ("st_flat", "st_dist"),
         ("pos_120", "htf_trend"), ("brk_up_dist", "compress"), ("body", "pos_20"), ("htf_st_dir", "st_dir"),
         ("expansion", "r20"), ("clv", "swing_lo_dist")]
PAIR_OUTCOMES = ["ret_m", "range_m", "tl", "ts"]
RIDGE_ALPHAS = (0.1, 1.0, 10.0, 100.0, 1000.0)
assert len(FEATURES) == 35 and len(OUTCOMES) == 14

# round 54's search functions read these module globals
R54.FEATURES, R54.OUTCOMES, R54.PAIRS, R54.PAIR_OUTCOMES = FEATURES, OUTCOMES, PAIRS, PAIR_OUTCOMES
R54.BLOCK_DAYS = BLOCK_DAYS


# =============================================================== data
def load_raw() -> pd.DataFrame:
    parts = [pd.read_csv(os.path.join(DATA, f)) for f in H1_FILES]
    df = pd.concat(parts, ignore_index=True)
    df["t"] = pd.to_datetime(df["time_utc"])
    df = df.drop(columns=["time_utc"])
    last = df["t"].max()
    m15 = pd.concat([pd.read_csv(p) for p in sorted(
        os.path.join(DATA, f) for f in os.listdir(DATA) if f.startswith("xauusd_m15_") and f.endswith(".csv.gz"))
        if int(p[-11:-7]) >= last.year], ignore_index=True)
    m15["t"] = pd.to_datetime(m15["time_utc"])
    tail = m15[m15["t"] >= last + pd.Timedelta(hours=1)]
    g = tail.groupby(tail["t"].dt.floor("h"))
    add = pd.DataFrame({"t": g["t"].first().dt.floor("h"), "open": g["open"].first(), "high": g["high"].max(),
                        "low": g["low"].min(), "close": g["close"].last(), "n": g["open"].size()})
    add = add[add["n"] == 4].drop(columns="n").reset_index(drop=True)
    return pd.concat([df, add], ignore_index=True)


def quality(df):
    q, rep = R54.quality(df)            # round 54's seven rules, every exclusion counted
    q["tc"] = q["t"] + pd.Timedelta(hours=1)
    # round 54 counts gaps for 15-minute candles; for hourly bars a gap is a step over 60 minutes
    step = q["t"].diff().dt.total_seconds() / 60
    wb = (q["t"].shift(1).dt.dayofweek == 4) & q["t"].dt.dayofweek.isin([6, 0])
    rep.pop("gaps_over_15m", None)
    rep["gaps_over_1h"] = int(((step > 60) & ~wb).sum())
    rep["gaps_over_2h"] = int(((step > 120) & ~wb).sum())
    rep["source"] = "hourly"
    return q, rep


def tf_bars(h1: pd.DataFrame, hours: int) -> tuple[pd.DataFrame, int]:
    base = h1.rename(columns={"o": "open", "h": "high", "l": "low", "c": "close"})[["t", "tc", "open", "high", "low", "close"]]
    bins = AD._ny_session_key(base["t"], hours).nunique()
    B = AD.resample(base, hours)
    return B.rename(columns={"open": "o", "high": "h", "low": "l", "close": "c"}), int(bins - len(B))


def weekly(D: pd.DataFrame) -> pd.DataFrame:
    iso = D["tc"].dt.isocalendar()
    key = iso["year"].astype(int) * 100 + iso["week"].astype(int)
    g = D.groupby(key, sort=True)
    return pd.DataFrame({"t": g["t"].first(), "tc": g["tc"].last(), "o": g["o"].first(), "h": g["h"].max(),
                         "l": g["l"].min(), "c": g["c"].last()}).reset_index(drop=True)


def htf_of(name, B):
    if name == "H4":
        return None
    return weekly(B)


# =============================================================== features
def features(B: pd.DataFrame, H: pd.DataFrame, name: str, ev: pd.DataFrame) -> pd.DataFrame:
    o, h, l, c = (B[k].values.astype(float) for k in ("o", "h", "l", "c"))
    tc = B["tc"].values
    n = len(c)
    rma, roll = R54.rma, R54.roll
    tr = R54.true_range(h, l, c)
    A = rma(tr, 14); A = np.where(A > 0, A, np.nan)
    A100 = rma(tr, 100)
    F = {}
    d, line = R54.supertrend(h, l, c, 10, 3.0)
    F["st_dir"] = d
    F["st_dist"] = (c - line) / A
    F["st_slope"] = (line - np.r_[np.full(4, np.nan), line[:-4]]) / A
    F["st_age"] = np.log1p(R54.since_flip(d))
    still = np.r_[False, np.round(line[1:], 3) == np.round(line[:-1], 3)]
    F["st_flat"] = np.where(np.isfinite(line), np.log1p(R54.run_length(still)), np.nan)
    F["atr_bps"] = A / c * 1e4
    F["atr_pct"] = R54.trailing_pct(A, 120)
    F["atr_ratio"] = A / A100
    F["compress"] = (roll(h, 10, "max") - roll(l, 10, "min")) / A
    F["compress_age"] = np.where(np.isfinite(A100), np.log1p(R54.run_length(A < A100)), np.nan)
    F["expansion"] = tr / np.r_[np.nan, A[:-1]]
    for w in (20, 120):
        mx, mn = roll(h, w, "max"), roll(l, w, "min")
        F[f"pos_{w}"] = (c - mn) / np.where(mx > mn, mx - mn, np.nan)
    sh, sl = R54.swing_levels(h, l, 3)
    F["swing_hi_dist"] = (sh - c) / A
    F["swing_lo_dist"] = (c - sl) / A
    F["brk_up_dist"] = (np.r_[np.nan, roll(h, 20, "max")[:-1]] - c) / A
    F["brk_dn_dist"] = (c - np.r_[np.nan, roll(l, 20, "min")[:-1]]) / A
    upm = np.r_[np.nan, (h[1:] > h[:-1]).astype(float)]
    dnm = np.r_[np.nan, (l[1:] < l[:-1]).astype(float)]
    F["hh_ll"] = (roll(upm, 10, "sum") - roll(dnm, 10, "sum")) / 10
    sr = V.sr_channels_v2({"h": h, "l": l, "c": c, "o": o})["channels"]
    above, below = np.full(n, np.nan), np.full(n, np.nan)
    for i in range(n):
        ch = sr[i]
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
    for k in (1, 5, 20, 60):
        F[f"r{k}"] = (c - np.r_[np.full(k, np.nan), c[:-k]]) / A
    sma50 = roll(c, 50, "mean")
    F["ma50_dist"] = (c - sma50) / A
    F["ma50_slope"] = (sma50 - np.r_[np.full(10, np.nan), sma50[:-10]]) / A
    if name == "H4":
        Hh = H                                  # daily bars passed in
    else:
        Hh = H
    hd = R54.last_done(Hh["tc"].values, tc)
    ok = hd >= 0; ii = np.maximum(hd, 0)
    hh_, hl_, hc_ = (Hh[k].values.astype(float) for k in ("h", "l", "c"))
    hdir, _ = R54.supertrend(hh_, hl_, hc_, 10, 3.0)
    ha = rma(R54.true_range(hh_, hl_, hc_), 14)
    htr = (hc_ - roll(hc_, 20, "mean")) / ha
    F["htf_st_dir"] = np.where(ok, hdir[ii], np.nan)
    F["htf_trend"] = np.where(ok, htr[ii], np.nan)
    st_, en_ = ev["start"].values, ev["end"].values
    j = np.searchsorted(st_, tc, side="left") - 1
    hit = (j >= 0) & (en_[np.maximum(j, 0)] > B["t"].values)
    F["news"] = hit.astype(float)
    if name == "D1":
        F["slot"] = B["tc"].dt.dayofweek.values.astype(float)
    else:
        k4 = AD._ny_session_key(B["t"], 4); k24 = AD._ny_session_key(B["t"], 24)
        F["slot"] = ((k4 - k24) / pd.Timedelta(hours=4)).values.astype(float)
    return pd.DataFrame({k: F[k] for k in FEATURES})


# =============================================================== outcomes
def outcomes(B: pd.DataFrame, h1: pd.DataFrame, horizons, trade_bars) -> pd.DataFrame:
    o, h, l, c = (B[k].values.astype(float) for k in ("o", "h", "l", "c"))
    n = len(c)
    A = R54.rma(R54.true_range(h, l, c), 14)
    step = np.r_[0, np.diff(B["t"].values).astype("timedelta64[m]").astype(float)] / 1440
    cs_big = np.cumsum((step > MAX_STEP_DAYS).astype(float))
    O = {}
    for s, H_ in zip(("s", "m", "l"), horizons):
        j = np.arange(n) + H_
        ok = j < n
        jj = np.minimum(j, n - 1)
        valid = ok & ((cs_big[jj] - cs_big) == 0) & np.isfinite(A) & (A > 0)
        fmax = pd.Series(h).rolling(H_).max().shift(-H_).values
        fmin = pd.Series(l).rolling(H_).min().shift(-H_).values
        O[f"ret_{s}"] = np.where(valid, (c[jj] - c) / A, np.nan)
        O[f"mfe_{s}"] = np.where(valid, (fmax - c) / A, np.nan)
        O[f"mae_{s}"] = np.where(valid, (c - fmin) / A, np.nan)
        O[f"range_{s}"] = np.where(valid, (fmax - fmin) / A, np.nan)
    O["tl"], O["ts"] = trades(B, h1, A, trade_bars)
    return pd.DataFrame(O)


def trades(B, h1, A, trade_bars):
    """Entry at the first hourly bar after the decision bar's close; stop 1 ATR, target 1.5 ATR,
    checked hourly in order (stop first within one hourly bar); else out at the close of the
    trade_bars-th decision bar. Aurum's costs plus financing at FIN_RATE a year."""
    n = len(B)
    ht, htc = h1["t"].values, h1["tc"].values
    ho, hh, hl, hc = (h1[k].values.astype(float) for k in ("o", "h", "l", "c"))
    ha = R54.rma(R54.true_range(hh, hl, hc), 14)
    news = (AD.mark_events(h1["t"]).values != "")
    hr = h1["t"].dt.hour.values
    rollover = (hr >= 21) & (hr < 23)
    tc = B["tc"].values
    e = np.searchsorted(ht, tc, side="left")
    exit_t = np.r_[tc[trade_bars:], np.full(trade_bars, np.datetime64("NaT"), dtype=tc.dtype)]
    last = np.searchsorted(htc, exit_t, side="right") - 1
    ok = (np.arange(n) + trade_bars < n) & (e < len(ht)) & (last >= e) & np.isfinite(A) & (A > 0)
    ok &= np.isfinite(ha[np.clip(e - 1, 0, len(ha) - 1)]) & (e >= 1)
    idx = np.nonzero(ok)[0]
    ei, li = e[idx], last[idx]
    slip = np.array([COSTS.slippage(a, b) for a, b in zip(ha[ei - 1], news[ei])])
    spread = np.array([COSTS.spread(p, b, r) for p, b, r in zip(ho[ei], news[ei], rollover[ei])])
    risk = 1.0 * A[idx]
    L = int((li - ei).max()) + 1 if len(idx) else 0
    res = {}
    for d in (1, -1):
        entry = ho[ei] + d * slip
        stop, target = entry - d * risk, entry + d * 1.5 * risk
        done = np.zeros(len(idx), bool)
        exitp = np.full(len(idx), np.nan)
        exit_at = np.full(len(idx), np.datetime64("NaT"), dtype=htc.dtype)
        for k in range(L):
            b = ei + k
            live = ~done & (b <= li)
            bb = np.minimum(b, len(ho) - 1)
            hit_s = live & ((hl[bb] <= stop) if d == 1 else (hh[bb] >= stop))
            hit_t = live & ((hh[bb] >= target) if d == 1 else (hl[bb] <= target))
            gapped = hit_s & (k > 0) & (((ho[bb] - stop) * d) < 0)
            px = np.where(gapped, ho[bb], stop)
            exitp = np.where(hit_s, px - d * slip, exitp)
            exit_at = np.where(hit_s, htc[bb], exit_at)
            done |= hit_s
            new_t = ~done & hit_t
            exitp = np.where(new_t, target, exitp)
            exit_at = np.where(new_t, htc[bb], exit_at)
            done |= new_t
        exitp = np.where(done, exitp, hc[li] - d * slip)
        exit_at = np.where(done, exit_at, htc[li])
        days = (exit_at - ht[ei]).astype("timedelta64[m]").astype(float) / 1440
        fin = FIN_RATE * entry * days / 365
        R = np.full(n, np.nan)
        R[idx] = ((exitp - entry) * d - spread - fin) / risk
        res[d] = R
    return res[1], res[-1]


# =============================================================== splits and blocks
def split_masks(B: pd.DataFrame, valid, horizons, trade_bars):
    tc = B["tc"].values
    far = max(max(horizons), trade_bars)
    end = np.r_[tc[far:], np.full(far, np.datetime64("2100-01-01"), dtype=tc.dtype)]
    out = {}
    for name, (a, b) in SPLITS.items():
        a_, b_ = np.datetime64(a), np.datetime64(b)
        start = a_ + np.timedelta64(EMBARGO_DAYS, "D") if name != "discovery" else a_
        out[name] = valid & (tc >= start) & (tc < b_) & (end < b_)
    return out


def block_ids(B: pd.DataFrame) -> np.ndarray:
    day = B["tc"].dt.normalize().values
    u = np.unique(day)
    return np.searchsorted(u, day) // BLOCK_DAYS


# =============================================================== build one timeframe
def build_all(h1: pd.DataFrame):
    """Every timeframe's bars, features, outcomes, masks and blocks from one hourly series."""
    ev = AD.event_windows()
    D, d_drop = tf_bars(h1, 24)
    W = weekly(D)
    res = {}
    for name, cfg in TF.items():
        B, dropped = tf_bars(h1, cfg["hours"])
        H = D if name == "H4" else W
        Fd = features(B, H, name, ev)
        Od = outcomes(B, h1, cfg["horizons"], cfg["trade_bars"])
        Fv = {f: Fd[f].values for f in FEATURES}
        Ov = {k: Od[k].values for k in OUTCOMES}
        valid = np.isfinite(np.column_stack([Fv[f] for f in FEATURES])).all(1)
        valid[:WARMUP] = False
        masks = split_masks(B, valid, cfg["horizons"], cfg["trade_bars"])
        res[name] = {"B": B, "Fv": Fv, "Ov": Ov, "masks": masks, "blk": block_ids(B), "valid": valid,
                     "dropped_bins": dropped}
    return res


# =============================================================== statistics (round 54's, per timeframe)
def ridge_model(Fv, Ov, masks, blk, B):
    from sklearn.linear_model import Ridge
    tc = B["tc"].values
    m_fit = masks["discovery"] & (tc < np.datetime64("2011-01-01"))
    m_tune = masks["discovery"] & (tc >= np.datetime64("2011-01-01"))
    U = np.column_stack([R54.ecdf_map(Fv[f], m_fit) for f in FEATURES])
    y = Ov["ret_m"]
    fin = np.isfinite(U).all(1) & np.isfinite(y)
    best = None
    for a in RIDGE_ALPHAS:
        mdl = Ridge(alpha=a).fit(U[m_fit & fin], y[m_fit & fin])
        cr = float(np.corrcoef(mdl.predict(U[m_tune & fin]), y[m_tune & fin])[0, 1])
        if best is None or cr > best[1]:
            best = (a, cr, mdl)
    a, cr, mdl = best
    pt = mdl.predict(U[m_tune & fin])
    lo, hi = np.quantile(pt, [0.1, 0.9])
    n_tune = int((m_tune & fin).sum())
    out = {"alpha": a, "tune_corr": cr, "tune_n": n_tune, "coefs": dict(zip(FEATURES, map(float, mdl.coef_)))}
    for sp in ("validation", "touched"):
        mm = masks[sp] & fin
        pr = mdl.predict(U[mm])
        zp = (pr - pr.mean()) / pr.std(); zy = (y[mm] - y[mm].mean()) / y[mm].std()
        rho, z, neff = R54.corr_test(zp, zy, blk[mm])
        tl, ts = Ov["tl"][mm], Ov["ts"][mm]
        r = np.r_[tl[pr >= hi], ts[pr <= lo]]
        bl = np.r_[blk[mm][pr >= hi], blk[mm][pr <= lo]]
        okr = np.isfinite(r)
        net, zn = R54.block_mean(r[okr], bl[okr])
        ht = Fv["htf_trend"][mm]
        rb = np.where(ht > 0, tl, np.where(ht < 0, ts, np.nan)); okb = np.isfinite(rb)
        bnet, bz = R54.block_mean(rb[okb], blk[mm][okb])
        out[sp] = {"corr": rho, "z": z, "n": int(mm.sum()), "n_eff": neff, "trades": int(okr.sum()), "net_r": net,
                   "net_z": zn, "baseline_net_r": bnet, "baseline_z": bz, "baseline_trades": int(okb.sum())}
    return out


def search(T):
    """All tests of one timeframe."""
    Fv, Ov, masks, blk = T["Fv"], T["Ov"], T["masks"], T["blk"]
    edges = {f: R54.quintile_edges(Fv[f], masks["discovery"]) for f in FEATURES}
    S1 = R54.singles(Fv, Ov, masks, blk, edges)
    S2 = R54.pairs(Fv, Ov, masks, blk)
    M = ridge_model(Fv, Ov, masks, blk, T["B"])
    return S1, S2, M


# =============================================================== nulls
def rebuild(h1: pd.DataFrame, order: list) -> pd.DataFrame:
    """Hourly bars rebuilt from whole trading days taken in `order` (one source day per slot),
    each keeping its times of day and taking its slot's date, chained by returns."""
    o, h, l, c = (h1[k].values.astype(float) for k in ("o", "h", "l", "c"))
    pc = np.r_[o[0], c[:-1]]
    gap, up, dn, body = o - pc, h - o, l - o, c - o
    day = h1["t"].dt.normalize().values
    udays, starts = np.unique(day, return_index=True)
    ends = np.r_[starts[1:], len(day)]
    tod = h1["t"].values - day
    perm = np.concatenate([np.arange(starts[k], ends[k]) for k in order])
    times = np.concatenate([udays[slot] + tod[starts[k]:ends[k]] for slot, k in enumerate(order)])
    g, u, dd, bo = gap[perm], up[perm], dn[perm], body[perm]
    no = np.empty(len(perm)); nc = np.empty(len(perm)); prev = o[0] - g[0]
    for i in range(len(perm)):
        no[i] = prev + g[i]; nc[i] = no[i] + bo[i]; prev = nc[i]
    out = pd.DataFrame({"t": pd.to_datetime(times), "o": no, "h": no + u, "l": no + dd, "c": nc})
    out = out.sort_values("t", kind="stable").drop_duplicates("t").reset_index(drop=True)
    out["tc"] = out["t"] + pd.Timedelta(hours=1)
    return out[["t", "tc", "o", "h", "l", "c"]]


def null_order(h1, mode, rng):
    day = h1["t"].dt.normalize()
    udays = np.unique(day.values)
    nd = len(udays)
    if mode == "N2":
        order = []
        while len(order) < nd:
            s = int(rng.integers(0, nd - BLOCK_DAYS))
            order += list(range(s, s + BLOCK_DAYS))
        return order[:nd]
    month = pd.DatetimeIndex(udays).to_period("M")
    order = np.arange(nd)
    for m in np.unique(month):
        k = np.nonzero(month == m)[0]
        order[k] = rng.permutation(k)
    return list(order)


def null_job(args):
    mode, seed = args
    h1, _ = quality(load_raw())
    S = rebuild(h1, null_order(h1, mode, np.random.default_rng(seed)))
    res = build_all(S)
    return mode, seed, {name: R54.max_abs_z(T["Fv"], T["Ov"], T["masks"], T["blk"]) for name, T in res.items()}


_G = None


def n1_job(i):
    out = {}
    for name, T in _G.items():
        out[name] = R54.max_abs_z(T["Fv"], T["Ov"], T["masks"], T["blk"],
                                  ymap=R54.shift_maps(T["B"]["tc"], T["masks"], np.random.default_rng(5501 + i)))
    return out


# =============================================================== leakage audit
def leakage_audit(h1: pd.DataFrame, n_cuts=25, seed=55) -> dict:
    rng = np.random.default_rng(seed)
    ev = AD.event_windows()
    start0 = int(np.searchsorted(h1["t"].values, np.datetime64("2005-01-01")))
    rows = []
    for k in sorted(rng.integers(start0 + 15000, len(h1) - 600, n_cuts)):
        s = k - 15000
        cut_tc = h1["tc"].values[k]
        for name, cfg in TF.items():
            outs = []
            for end in (k + 600, k + 1):
                sub = h1.iloc[s:end].reset_index(drop=True)
                B, _ = tf_bars(sub, cfg["hours"])
                D, _ = tf_bars(sub, 24)
                H = D if name == "H4" else weekly(D)
                F = features(B, H, name, ev)
                j = int(np.searchsorted(B["tc"].values, cut_tc, side="right")) - 1
                outs.append((B["tc"].values[j], F.iloc[j]))
            (ta, a), (tb, b) = outs
            for f in FEATURES:
                va, vb = a[f], b[f]
                same = ta == tb and ((pd.isna(va) and pd.isna(vb)) or
                                     (np.isfinite(va) and np.isfinite(vb) and abs(va - vb) <= 1e-9 * max(1, abs(va))))
                rows.append({"cut": str(h1["t"].iloc[k]), "tf": name, "feature": f, "match": bool(same),
                             "full": float(va), "truncated": float(vb)})
    T = build_all(h1)
    bad = checked = 0
    for name, cfg in TF.items():
        B, Ov = T[name]["B"], T[name]["Ov"]
        h, l, c = B["h"].values, B["l"].values, B["c"].values
        A = R54.rma(R54.true_range(h, l, c), 14)
        for i in rng.integers(WARMUP, len(B) - 100, 1000):
            for s, H_ in zip(("s", "m", "l"), cfg["horizons"]):
                v = Ov[f"mfe_{s}"][i]
                if np.isnan(v):
                    continue
                checked += 1
                bad += abs(v - (h[i + 1:i + 1 + H_].max() - c[i]) / A[i]) > 1e-9
    mism = [r for r in rows if not r["match"]]
    return {"feature_checks": len(rows), "feature_mismatches": len(mism), "mismatches": mism[:50],
            "outcome_checks": checked, "outcome_mismatches": int(bad), "pass": not mism and bad == 0}, T


# =============================================================== plan lock
def lock_contents():
    files = [PLAN, os.path.abspath(__file__), os.path.join(HERE, "round54_feature_study.py")] + \
            [os.path.join(DATA, f) for f in H1_FILES] + \
            [os.path.join(DATA, f"xauusd_m15_{y}.csv.gz") for y in (2026,)]
    return {os.path.relpath(p, ROOT): R54.sha(p) for p in files}


def freeze():
    os.makedirs(OUT, exist_ok=True)
    per = len(FEATURES) * len(OUTCOMES) + len(PAIRS) * len(PAIR_OUTCOMES) + 1
    lock = {"frozen_at": datetime.now(timezone.utc).isoformat(), "sha256": lock_contents(),
            "search": {"timeframes": list(TF), "features": len(FEATURES), "outcomes": len(OUTCOMES),
                       "single_tests_per_tf": len(FEATURES) * len(OUTCOMES), "pair_tests_per_tf": len(PAIRS) * len(PAIR_OUTCOMES),
                       "model_tests_per_tf": 1, "model_configs": len(RIDGE_ALPHAS), "total_tests": per * len(TF)}}
    with open(os.path.join(OUT, "plan_lock.json"), "w") as f:
        json.dump(lock, f, indent=2)
    print(json.dumps(lock["search"]))


# =============================================================== main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", action="store_true")
    if ap.parse_args().freeze:
        return freeze()
    with open(os.path.join(OUT, "plan_lock.json")) as f:
        lock = json.load(f)
    now = lock_contents()
    changed = [k for k, v in lock["sha256"].items() if now.get(k) != v]
    if changed:
        print("PLAN OR DATA CHANGED SINCE THE FREEZE:", changed, "- results are exploratory", flush=True)
    h1, qrep = quality(load_raw())
    print("quality:", json.dumps(qrep), flush=True)
    audit, T = leakage_audit(h1)
    print(f"leakage audit: {audit['feature_mismatches']} feature mismatches of {audit['feature_checks']}, "
          f"{audit['outcome_mismatches']} outcome mismatches of {audit['outcome_checks']}", flush=True)
    for name in TF:
        qrep[f"{name}_bins_dropped_short"] = T[name]["dropped_bins"]
        qrep[f"{name}_bars"] = int(len(T[name]["B"]))
        qrep[f"{name}_warmup_or_missing"] = int((~T[name]["valid"]).sum())
        qrep[f"{name}_split_rows"] = {k: int(v.sum()) for k, v in T[name]["masks"].items()}
        print(name, "split rows:", qrep[f"{name}_split_rows"], flush=True)
    S1, S2, MS = [], [], {}
    for name in TF:
        a, b, m = search(T[name])
        for r in a + b:
            r["tf"] = name
        S1 += a; S2 += b; MS[name] = m
    disc = [r for r in S1 + S2 if r["split"] == "discovery"]
    model_p = {name: R54.p1(m["tune_corr"] * math.sqrt(max(1, m["tune_n"] / 25))) for name, m in MS.items()}
    pv = np.array([R54.p2(r["z"]) for r in disc] + [model_p[n] for n in TF])
    q = benjamini_hochberg(pv)
    for r, qq, pp in zip(disc, q[:len(disc)], pv[:len(disc)]):
        r["p"], r["q"] = float(pp), float(qq)
    for k, name in enumerate(TF):
        MS[name]["discovery_p"], MS[name]["discovery_q"] = float(pv[len(disc) + k]), float(q[len(disc) + k])
    short = [r for r in disc if r["q"] < 0.10]
    look = {(r["tf"], r["kind"], r["feature"], r["outcome"], r["split"]): r for r in S1 + S2}
    vals = []
    for r in short:
        v = look.get((r["tf"], r["kind"], r["feature"], r["outcome"], "validation"))
        if v is None:
            continue
        sign = np.sign(r["rho"]) if r["kind"] == "single" else 1.0
        vals.append((R54.p1(v["z"] * sign), r, v))
    for name, m in MS.items():
        if m["discovery_q"] < 0.10:
            vals.append((R54.p1(m["validation"]["z"]), {"tf": name, "kind": "model", "feature": "ridge", "outcome": "ret_m"},
                         m["validation"]))
    vals.sort(key=lambda z: z[0])
    m_ = len(vals); passed = []
    for i, (p, r, v) in enumerate(vals):
        if p <= 0.05 / (m_ - i):
            passed.append((p, r, v))
        else:
            break
    hold = []
    for p, r, v in passed:
        if r["kind"] == "model":
            h_ = MS[r["tf"]]["touched"]; sign = 1.0
        else:
            h_ = look[(r["tf"], r["kind"], r["feature"], r["outcome"], "touched")]
            sign = np.sign(r["rho"]) if r["kind"] == "single" else 1.0
        act = None
        if r["kind"] == "single" and r["outcome"] in ("tl", "ts"):
            fav = -1 if r["rho"] > 0 else 0
            vq, hq = v["q_means"][fav], h_["q_means"][fav]
            act = bool(vq is not None and hq is not None and vq > 0 and hq > 0)
        if r["kind"] == "model":
            act = bool(MS[r["tf"]]["validation"]["net_r"] > 0 and MS[r["tf"]]["touched"]["net_r"] > 0)
        hold.append({"test": f"{r['tf']} {r['kind']} {r['feature']} -> {r['outcome']}", "validation_p_one_sided": p,
                     "touched_z_same_sign": float(h_["z"] * sign), "touched_same_sign": bool(h_["z"] * sign > 0),
                     "potentially_actionable": act})
    real = {name: R54.max_abs_z(T[name]["Fv"], T[name]["Ov"], T[name]["masks"], T[name]["blk"]) for name in TF}
    global _G
    _G = T
    import multiprocessing as mp
    with ProcessPoolExecutor(max_workers=int(os.environ.get("WORKERS", "9")), mp_context=mp.get_context("fork")) as ex:
        n1 = list(ex.map(n1_job, range(N1_SHIFTS)))
    print("N1 done", flush=True)
    jobs = [("N2", 300 + i) for i in range(N2_SIMS)] + [("N3", 400 + i) for i in range(N3_SIMS)]
    with ProcessPoolExecutor(max_workers=int(os.environ.get("WORKERS", "9"))) as ex:
        nn = list(ex.map(null_job, jobs))
    nulls = {"N1": n1, "N2": [r for m, s, r in nn if m == "N2"], "N3": [r for m, s, r in nn if m == "N3"]}
    null_cmp = {nm: {tf: {sp: {"real_max_abs_z": real[tf][sp], "null_max_abs_z": [x[tf][sp] for x in lst],
                               "share_null_at_least_real": float(np.mean([x[tf][sp] >= real[tf][sp] for x in lst]))}
                          for sp in SPLITS} for tf in TF} for nm, lst in nulls.items()}
    os.makedirs(OUT, exist_ok=True)
    pd.DataFrame(S1).to_csv(os.path.join(OUT, "singles.csv.gz"), index=False)
    pd.DataFrame(S2).to_csv(os.path.join(OUT, "pairs.csv"), index=False)
    shortlist = [h for h in hold if h["touched_same_sign"]]
    summary = {"lock_changed_files": changed, "quality": qrep, "leakage_audit": audit, "models": MS,
               "discovery_shortlist": len(short), "validation_passed": len(passed), "touched": hold,
               "nulls": null_cmp, "shortlist": shortlist,
               "ledger": {"timeframes": list(TF), "single_tests": len(FEATURES) * len(OUTCOMES) * len(TF),
                          "pair_tests": len(PAIRS) * len(PAIR_OUTCOMES) * len(TF), "model_tests": len(TF),
                          "model_configurations": len(RIDGE_ALPHAS), "family": len(disc) + len(TF),
                          "validation_tests": m_, "touched_tests": len(hold),
                          "null_searches": {k: len(v) for k, v in nulls.items()}, "markets": ["XAUUSD"]},
               "run": datetime.now(timezone.utc).isoformat()}
    with open(os.path.join(OUT, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1, default=float)
    with open(os.path.join(OUT, "shortlist.json"), "w") as f:
        json.dump({"frozen_at": summary["run"], "eligible_for": "a new forward-only paper test on data after this date",
                   "hypotheses": shortlist}, f, indent=1, default=float)
    atlas(S1)
    print(f"discovery shortlist {len(short)} of {len(disc) + len(TF)}; validation passed {len(passed)}; "
          f"touched same sign {len(shortlist)}; potentially actionable {sum(1 for h in hold if h['potentially_actionable'])}",
          flush=True)
    for tf in TF:
        for sp in SPLITS:
            c_ = null_cmp
            print(f"max |z| {tf} {sp}: real {real[tf][sp]:.2f}; N1 95th {np.quantile(c_['N1'][tf][sp]['null_max_abs_z'], 0.95):.2f}; "
                  f"N2 max {max(c_['N2'][tf][sp]['null_max_abs_z']):.2f}; N3 max {max(c_['N3'][tf][sp]['null_max_abs_z']):.2f}",
                  flush=True)


def atlas(S1):
    df = pd.DataFrame(S1)
    L = ["# Round 55 anatomy atlas", "",
         "Each feature's five quintiles (edges from 2003-12) and the average outcome in each, on 2013-19 (validation),",
         "in ATR of the timeframe (trades in R, after costs and financing). rho is the Spearman correlation and z its",
         "block-robust z on 2013-19. Descriptive and predictive only: see summary.json for what survived.", ""]
    for tf, hz in (("D1", ("1 day", "5 days", "20 days")), ("H4", ("1 day", "5 days", "10 days"))):
        for oc, title in (("ret_m", f"Direction over {hz[1]}"), ("ret_l", f"Direction over {hz[2]}"),
                          ("range_m", f"Range over {hz[1]}"), ("tl", "Long trade (1 ATR stop, 1.5 ATR target), net R"),
                          ("ts", "Short trade, net R")):
            L += [f"## {tf}: {title}", "", "| Feature | Q1 | Q2 | Q3 | Q4 | Q5 | rho | z |", "|---|---|---|---|---|---|---|---|"]
            d = df[(df["split"] == "validation") & (df["outcome"] == oc) & (df["tf"] == tf)].copy()
            d["az"] = d["z"].abs()
            for _, r in d.sort_values("az", ascending=False).iterrows():
                qs = [("%+.3f" % x) if x is not None else "" for x in r["q_means"]] + [""] * 5
                L.append(f"| {r['feature']} | " + " | ".join(qs[:5]) + f" | {r['rho']:+.3f} | {r['z']:+.1f} |")
            L.append("")
    with open(os.path.join(OUT, "ATLAS.md"), "w") as f:
        f.write("\n".join(L))


if __name__ == "__main__":
    main()
