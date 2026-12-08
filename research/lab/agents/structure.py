"""Structure agent (edge lab, 8 Dec 2026): Lumn Desk market structure and confluence readings.

278 ideas were tested through harness.test (see structure.md and the ledger, agent
"structure"). None survived, so CANDIDATES is empty. The signal functions used are kept
below for reproducibility; they are causal (only data up to each candle's close).
"""
import numpy as np, pandas as pd

def _arr(df, c): return df[c].to_numpy()

def break_events(df):
    """+1 on bull break candles, -1 on bear break candles, and the level that was broken."""
    brk = (df.bos | df.choch).to_numpy()
    d = df.dir.to_numpy()
    side = np.where(brk & (d == 2), 1, np.where(brk & (d == 1), -1, 0))
    lvl = np.where(side == 1, df.sH.shift(1).to_numpy(), np.where(side == -1, df.sL.shift(1).to_numpy(), np.nan))
    return side, lvl

def failed_break(df, within=6, kind="any"):
    """Fade a break that closes back through the broken level within `within` candles."""
    side, lvl = break_events(df)
    if kind == "bos": side = np.where(df.bos.to_numpy(), side, 0)
    if kind == "choch": side = np.where(df.choch.to_numpy() & ~df.bos.to_numpy(), side, 0)
    c = df.close.to_numpy(); n = len(c); out = np.zeros(n)
    act_s, act_l, act_i = 0, np.nan, -10**9
    for i in range(n):
        if side[i] != 0:
            act_s, act_l, act_i = side[i], lvl[i], i
            continue
        if act_s != 0 and i - act_i <= within and np.isfinite(act_l):
            if act_s == 1 and c[i] < act_l:
                out[i] = -1; act_s = 0
            elif act_s == -1 and c[i] > act_l:
                out[i] = 1; act_s = 0
        elif act_s != 0 and i - act_i > within:
            act_s = 0
    return out

def stop_struct(sigfn, lo_col="sL", hi_col="sH", buf=0.1, lo=0.5, hi=3.0):
    """Stop beyond the structure extreme, distance clipped to [lo, hi] ATR."""
    def f(df):
        s = np.asarray(sigfn(df)); c = df.close.to_numpy(); a = df.atr.to_numpy()
        L = df[lo_col].to_numpy() - buf * a; Hh = df[hi_col].to_numpy() + buf * a
        dl = np.clip(c - L, lo * a, hi * a); dh = np.clip(Hh - c, lo * a, hi * a)
        return np.where(s == 1, c - dl, np.where(s == -1, c + dh, np.nan))
    return f

def _first(x):
    x = np.asarray(x, bool); p = np.r_[False, x[:-1]]
    return x & ~p

def choch_with_daily(df):
    d = df.dir.to_numpy(); dd = df.d_dir.to_numpy(); ch = (df.choch & ~df.bos).to_numpy()
    return np.where(ch & (d == 2) & (dd == 2), 1, np.where(ch & (d == 1) & (dd == 1), -1, 0))

def ob_pullback(df):
    d = df.dir.to_numpy(); dd = df.d_dir.to_numpy()
    b = _first(df.in_ob_bull.to_numpy() & (d == 2) & (dd == 2))
    s = _first(df.in_ob_bear.to_numpy() & (d == 1) & (dd == 1))
    return np.where(b, 1, np.where(s, -1, 0))

def discount_trend(df, z=0.25):
    d = df.dir.to_numpy(); tr = df.trend.to_numpy(); zp = df.zone_pos.to_numpy()
    b = _first((zp < z) & (d == 2) & (tr == 1)); s = _first((zp > 1 - z) & (d == 1) & (tr == -1))
    return np.where(b, 1, np.where(s, -1, 0))

def disp_follow(df):
    dd = df.disp_dir.to_numpy(); tr = df.trend.to_numpy(); h = df.disp_holding.to_numpy().astype(bool)
    b = _first((dd == 1) & h & (tr == 1)); s = _first((dd == -1) & h & (tr == -1))
    return np.where(b, 1, np.where(s, -1, 0))

def disp_any(df):
    dd = df.disp_dir.to_numpy(); h = df.disp_holding.to_numpy().astype(bool)
    b = _first((dd == 1) & h); s = _first((dd == -1) & h)
    return np.where(b, 1, np.where(s, -1, 0))

def compress_break(df):
    """A structure break out of a volatility squeeze (previous candle compressed)."""
    side, _ = break_events(df)
    vc = np.r_[False, df.vol_compress.to_numpy()[:-1].astype(bool)]
    return np.where(vc, side, 0)

def dip_break_long(df):
    """Long-only: buy a bearish structure break while the daily trend is up (fade the dip)."""
    side, _ = break_events(df)
    return np.where((side == -1) & (df.trend.to_numpy() == 1), 1, 0)

def sweep_trend(df):
    sl = df.sweep_pdl.to_numpy(bool); sh = df.sweep_pdh.to_numpy(bool); tr = df.trend.to_numpy()
    b = _first(sl) & (tr == 1); s = _first(sh) & (tr == -1)
    return np.where(b, 1, np.where(s, -1, 0))

def strong_retest(df, near=0.3):
    """First test of the protected (strong) level of the current structure that holds on a close."""
    d = df.dir.to_numpy(); st = df.strong.to_numpy(); a = df.atr.to_numpy()
    l = df.low.to_numpy(); h = df.high.to_numpy(); c = df.close.to_numpy(); sid = df.struct_id.to_numpy()
    b = (d == 2) & (l <= st + near * a) & (c > st)
    s = (d == 1) & (h >= st - near * a) & (c < st)
    out = np.zeros(len(c)); used = set()
    for i in np.flatnonzero(b | s):
        if sid[i] in used: continue
        used.add(sid[i]); out[i] = 1 if b[i] else -1
    return out

def stop_strong(sigfn, buf=0.2, lo=0.5, hi=3.0):
    def f(df):
        s = np.asarray(sigfn(df)); c = df.close.to_numpy(); a = df.atr.to_numpy(); st = df.strong.to_numpy()
        dist = np.clip(np.abs(c - st) + buf * a, lo * a, hi * a)
        return np.where(s == 1, c - dist, np.where(s == -1, c + dist, np.nan))
    return f

def bos_aligned(df):
    """4h BOS (continuation, not CHoCH) where 4h and daily structure both agree."""
    d = df.dir.to_numpy(); dd = df.d_dir.to_numpy(); bos = df.bos.to_numpy(bool)
    return np.where(bos & (d == 2) & (dd == 2), 1, np.where(bos & (d == 1) & (dd == 1), -1, 0))

def choch_mtf(df):
    """1h CHoCH back in the direction of both the 4h and daily structure (pullback has ended)."""
    d = df.dir.to_numpy(); h4 = df.h4_dir.to_numpy(); dd = df.d_dir.to_numpy(); ch = (df.choch & ~df.bos).to_numpy()
    return np.where(ch & (d == 2) & (h4 == 2) & (dd == 2), 1, np.where(ch & (d == 1) & (h4 == 1) & (dd == 1), -1, 0))

def exhaust_fade(df):
    """Fade momentum exhaustion at the top/bottom of the structure range."""
    ex = df.mom_exhausted.to_numpy(bool); zp = df.zone_pos.to_numpy(); mu = df.mom_up.to_numpy(bool)
    s = _first(ex & (zp > 0.9) & mu); b = _first(ex & (zp < 0.1) & ~mu)
    return np.where(b, 1, np.where(s, -1, 0))

def bos_mtf(df):
    d = df.dir.to_numpy(); h4 = df.h4_dir.to_numpy(); dd = df.d_dir.to_numpy(); bos = df.bos.to_numpy(bool)
    return np.where(bos & (d == 2) & (h4 == 2) & (dd == 2), 1, np.where(bos & (d == 1) & (h4 == 1) & (dd == 1), -1, 0))

def choch_follow(df):
    d = df.dir.to_numpy(); ch = (df.choch & ~df.bos).to_numpy()
    return np.where(ch & (d == 2), 1, np.where(ch & (d == 1), -1, 0))

def strong_pressure(df):
    return -strong_retest(df)

def disp_highvol(df):
    s = disp_any(df); r = df.atr_rank100.to_numpy()
    return np.where(r > 0.8, s, 0)

def daily_flip(df):
    """First 4h candle after the daily structure changes direction; follow the new daily direction."""
    dd = df.d_dir.to_numpy(); p = np.r_[0, dd[:-1]]
    ch = (dd != p) & (p != 0)
    return np.where(ch & (dd == 2), 1, np.where(ch & (dd == 1), -1, 0))

def break_count(df):
    """Number of consecutive breaks in the current direction, counted on each break candle (CHoCH = 1)."""
    side, _ = break_events(df); ch = (df.choch & ~df.bos).to_numpy()
    cnt = np.zeros(len(side), int); cur, k = 0, 0
    for i in range(len(side)):
        if side[i] != 0:
            if ch[i] or side[i] != cur: k = 1
            else: k += 1
            cur = side[i]; cnt[i] = k
    return side, cnt

def second_break(df):
    side, cnt = break_count(df)
    return np.where(cnt == 2, side, 0)

def late_break_fade(df):
    side, cnt = break_count(df)
    return np.where(cnt >= 4, -side, 0)

def session_bos(hours):
    def f(df):
        side, _ = break_events(df); hr = df.hour.to_numpy()
        return np.where(np.isin(hr, hours) & df.bos.to_numpy(bool), side, 0)
    return f

def late_break_follow(df):
    side, cnt = break_count(df)
    return np.where(cnt >= 4, side, 0)

def long_bos_daily(df):
    """Long-only: 4h bullish BOS while daily structure is bullish (for markets with upward drift)."""
    d = df.dir.to_numpy(); dd = df.d_dir.to_numpy(); bos = df.bos.to_numpy(bool)
    return np.where(bos & (d == 2) & (dd == 2), 1, 0)

def disp_mtf(df):
    """Holding displacement in the direction of both 4h and daily structure."""
    s = disp_any(df); h4 = df.h4_dir.to_numpy(); dd = df.d_dir.to_numpy()
    return np.where(((s == 1) & (h4 == 2) & (dd == 2)) | ((s == -1) & (h4 == 1) & (dd == 1)), s, 0)


CANDIDATES = []   # no structure idea survived discovery + validation
