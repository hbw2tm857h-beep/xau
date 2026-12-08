"""LIQUIDITY agent: sweeps of obvious levels (previous day, previous week, Asian range,
equal highs/lows, N-bar extremes), failed breakouts versus acceptance, round numbers.

Every function here uses only information up to and including the candle it labels: levels
come from completed days/weeks/sessions or from swing points that were already confirmed,
and nothing looks forward. See liquidity.md for what was tried and what survived.
"""
import numpy as np
import pandas as pd


# ----------------------------------------------------------------- levels (causal)
def _trade_day(idx):
    """Trading-day label: the day rolls at 22:00 UTC (same convention as the harness pdh/pdl)."""
    return (idx + pd.Timedelta(hours=2)).normalize()


def prev_week_levels(df):
    """High and low of the previous completed trading week (weeks roll Sunday 22:00 UTC)."""
    day = _trade_day(df.index)
    week = (day - pd.to_timedelta(day.weekday, unit="D"))  # Monday of the trading week
    g = pd.DataFrame({"w": week, "h": df.high.to_numpy(), "l": df.low.to_numpy()})
    wk = g.groupby("w").agg(h=("h", "max"), l=("l", "min"))
    prev = wk.shift(1)
    pwh = prev.h.reindex(week).to_numpy()
    pwl = prev.l.reindex(week).to_numpy()
    return pwh, pwl


def asian_range(df, start=0, end=7):
    """High/low of the candles from start:00 to end:00 UTC on the same calendar date, known
    only once the session is over (hour >= end); NaN before that."""
    hr = df.index.hour
    date = df.index.normalize()
    ins = (hr >= start) & (hr < end)
    g = pd.DataFrame({"d": date, "h": np.where(ins, df.high, np.nan), "l": np.where(ins, df.low, np.nan)})
    agg = g.groupby("d").agg(h=("h", "max"), l=("l", "min"))
    ah = agg.h.reindex(date).to_numpy()
    al = agg.l.reindex(date).to_numpy()
    ok = hr >= end
    return np.where(ok, ah, np.nan), np.where(ok, al, np.nan)


def equal_levels(df, k=3, tol=0.15, lookback=200):
    """Equal highs/lows: two confirmed swing highs (lows) within tol x ATR of each other, not yet
    traded through. A swing at bar j is confirmed at bar j+k (k candles each side). Returns the
    nearest live EQH level above and EQL level below known at each candle's open (before the
    candle trades), so a candle can sweep them."""
    h, l = df.high.to_numpy(float), df.low.to_numpy(float)
    atr = df.atr.to_numpy(float)
    n = len(df)
    eqh = np.full(n, np.nan)
    eql = np.full(n, np.nan)
    piv_h, piv_l = [], []      # (bar, price)
    lev_h, lev_l = [], []      # live equal levels (price, born)
    for i in range(n):
        # levels known before candle i trades
        if lev_h:
            eqh[i] = min(p for p, _ in lev_h)
        if lev_l:
            eql[i] = max(p for p, _ in lev_l)
        # candle i trades: levels taken out are spent (record after the snapshot above)
        lev_h = [(p, b) for p, b in lev_h if h[i] <= p and i - b < lookback]
        lev_l = [(p, b) for p, b in lev_l if l[i] >= p and i - b < lookback]
        piv_h = [(b, p) for b, p in piv_h if p >= h[i] and i - b < lookback]
        piv_l = [(b, p) for b, p in piv_l if p <= l[i] and i - b < lookback]
        # swing confirmed at close of i: bar j = i-k
        j = i - k
        if j - k >= 0 and np.isfinite(atr[i]):
            if h[j] == h[j - k:i + 1].max() and h[j] >= h[i - k + 1:i + 1].max():
                for b, p in piv_h:
                    if abs(p - h[j]) <= tol * atr[i] and j - b >= k:
                        lev_h.append((max(p, h[j]), i))
                        break
                piv_h.append((j, h[j]))
            if l[j] == l[j - k:i + 1].min():
                for b, p in piv_l:
                    if abs(p - l[j]) <= tol * atr[i] and j - b >= k:
                        lev_l.append((min(p, l[j]), i))
                        break
                piv_l.append((j, l[j]))
    return eqh, eql


def prior_extreme(df, n=20, min_age=4):
    """Previous n-candle high/low (excluding the current candle) and how many candles ago it
    was set; the current candle can then sweep it."""
    h, l = df.high, df.low
    ph = h.shift(1).rolling(n).max()
    pl = l.shift(1).rolling(n).min()
    age_h = h.shift(1).rolling(n).apply(lambda x: n - 1 - np.argmax(x), raw=True) + 1
    age_l = l.shift(1).rolling(n).apply(lambda x: n - 1 - np.argmin(x), raw=True) + 1
    return ph.to_numpy(), pl.to_numpy(), age_h.to_numpy(), age_l.to_numpy()


# ----------------------------------------------------------------- generic signals
def sweep_reversal(df, hi, lo):
    """Wick through a level and close back inside: fade it (short after a high sweep, long
    after a low sweep). Both on one candle: no trade."""
    h, l, c = df.high.to_numpy(float), df.low.to_numpy(float), df.close.to_numpy(float)
    with np.errstate(invalid="ignore"):
        up = (h > hi) & (c < hi)
        dn = (l < lo) & (c > lo)
    return np.where(up & ~dn, -1, np.where(dn & ~up, 1, 0))


def acceptance(df, hi, lo):
    """Close beyond a level for the first time (previous close inside): go with it."""
    c = df.close.to_numpy(float)
    pc = np.r_[np.nan, c[:-1]]
    with np.errstate(invalid="ignore"):
        up = (c > hi) & (pc <= hi)
        dn = (c < lo) & (pc >= lo)
    return np.where(up & ~dn, 1, np.where(dn & ~up, -1, 0))


def sweep_stop(df, sig, buf=0.1, min_atr=0.5):
    """Stop beyond the sweep candle's extreme plus buf x ATR, at least min_atr x ATR away."""
    c, h, l, a = (df[x].to_numpy(float) for x in ("close", "high", "low", "atr"))
    long_st = np.minimum(l - buf * a, c - min_atr * a)
    short_st = np.maximum(h + buf * a, c + min_atr * a)
    return np.where(sig == 1, long_st, np.where(sig == -1, short_st, np.nan))



def sweep_reclaim(df, hi, lo, within=6):
    """A level is swept (wick or close beyond it), and within `within` candles price displaces
    back the other way: a candle closes back on the inside with a displacement or break of
    structure in the reversal direction. Long after a low sweep, short after a high sweep."""
    h, l, c = df.high.to_numpy(float), df.low.to_numpy(float), df.close.to_numpy(float)
    disp = df.disp_dir.to_numpy()
    brk = (df.bos | df.choch).to_numpy()
    d = df.dir.to_numpy()
    n = len(df)
    out = np.zeros(n, int)
    last_lo, last_hi = -10 ** 9, -10 ** 9
    lvl_lo, lvl_hi = np.nan, np.nan
    for i in range(n):
        if np.isfinite(lo[i]) and l[i] < lo[i]:
            last_lo, lvl_lo = i, lo[i]
        if np.isfinite(hi[i]) and h[i] > hi[i]:
            last_hi, lvl_hi = i, hi[i]
        up = (disp[i] == 1) or (brk[i] and d[i] == 2)
        dn = (disp[i] == -1) or (brk[i] and d[i] == 1)
        if i - last_lo <= within and c[i] > lvl_lo and up:
            out[i] = 1
            last_lo = -10 ** 9
        elif i - last_hi <= within and c[i] < lvl_hi and dn:
            out[i] = -1
            last_hi = -10 ** 9
    return out


def round_levels(df):
    """Nearest round number above and below the candle's open, one 'big figure' step apart:
    10^(floor(log10(price)) - 2) x 5 (gold 1800 -> 50, EURUSD 1.10 -> 0.005, NAS 12000 -> 500)."""
    o = df.open.to_numpy(float)
    step = 5 * 10 ** (np.floor(np.log10(o)) - 2)
    up = np.ceil(o / step) * step
    dn = np.floor(o / step) * step
    return up, dn


# ----------------------------------------------------------------- survivors
def donchian48_accept(df):
    """Self-contained: the first 1h close beyond the previous 48 candles' high (low), the prior
    close having been at or inside that level: go with the break (acceptance beyond the 2-day
    range, i.e. continuation after the stops above/below it are taken)."""
    h, l, c = df.high, df.low, df.close.to_numpy(float)
    ph = h.shift(1).rolling(48).max().to_numpy()
    pl = l.shift(1).rolling(48).min().to_numpy()
    pc = np.r_[np.nan, c[:-1]]
    with np.errstate(invalid="ignore"):
        up = (c > ph) & (pc <= ph)
        dn = (c < pl) & (pc >= pl)
    return np.where(up & ~dn, 1, np.where(dn & ~up, -1, 0))


# One survivor of 276 tests; discovery is flat (+0.016R, t 0.43) and the pass rests on the
# 2019-2022 validation window, so treat it as probably luck (see liquidity.md).
CANDIDATES = [
    {"name": "donchian48_1h_time", "market": "USDJPY", "tf": "1h", "signal": donchian48_accept,
     "exit": {"stop_atr": 2.0, "target_r": None, "max_bars": 24}},
]
