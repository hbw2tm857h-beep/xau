"""Lumn Desk's readings, ported from tradingview/lumn_desk.pine for the engine's confluence
system. Every value is known at the close of its candle (no look-ahead); higher-timeframe
values come from the last COMPLETED higher-timeframe candle, as the desk's
request.security(..., expr[1], lookahead_on) does.

Ported with the desk's defaults:
* daily trend: daily Heikin Ashi colour and close against the daily 50 EMA, last completed day;
* structure: engine/features/structure.py (BOS, CHoCH, strong/weak high and low);
* higher-timeframe structure direction (the desk's automatic choice: under 1 hour -> 1 hour,
  under 4 hours -> 4 hours, under a day -> daily) and the 4-hour structure (stack row);
* fair value gaps (min 0.1 ATR, 5 kept), inversion gaps (4 kept), order blocks (3 a side);
* support/resistance channels (pivot period 10, width 5% of the 300-candle range, loopback 290);
* squeeze momentum, WaveTrend, momentum state and exhaustion, volatility state;
* displacement (body >= 1.5 ATR, closing in the outer quarter, leaving a gap or breaking
  structure), Supertrend (10, 3), EMA 21 and 240, flow (momentum part; these feeds have no
  volume, so the desk's own fallback applies), New York 07:00-10:00.

Two simplifications, both stated: the desk works S/R channels out only on its last 500
candles and the 100-candle momentum-peak and ATR-rank checks only on the last candle (to fit
TradingView's free plan); here they are worked out on every candle, which is what the panel
would show if it were read on that candle.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from engine.features.structure import lumn_structure


# ---------------------------------------------------------------- helpers
def ema(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy()


def sma(x, n):
    return pd.Series(x).rolling(n).mean().to_numpy()


def true_range(h, l, c):
    prev = np.concatenate([[np.nan], c[:-1]])
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev), np.abs(l - prev)))
    tr[0] = h[0] - l[0]
    return tr


def rma(x, n):
    """Wilder's moving average (ta.rma / ta.atr)."""
    out = np.full(len(x), np.nan)
    a = 1.0 / n
    s = None
    for i, v in enumerate(x):
        if np.isnan(v):
            continue
        if s is None:
            if i >= n - 1:
                s = np.nanmean(x[i - n + 1:i + 1])
        else:
            s = a * v + (1 - a) * s
        out[i] = s if s is not None else np.nan
    return out


def linreg_last(y: np.ndarray, n: int) -> np.ndarray:
    """ta.linreg(y, n, 0): the least-squares line's value at the latest point."""
    s = pd.Series(y)
    x = np.arange(n, dtype=float)
    xm = x.mean()
    denom = ((x - xm) ** 2).sum()

    def f(w):
        ym = w.mean()
        b = ((x - xm) * (w - ym)).sum() / denom
        return ym + b * (n - 1 - xm)
    return s.rolling(n).apply(f, raw=True).to_numpy()


def resample(df: pd.DataFrame, rule: str, offset: str | None = None) -> pd.DataFrame:
    return df.resample(rule, label="left", closed="left", offset=offset).agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def from_higher(df: pd.DataFrame, higher: pd.DataFrame, values: pd.DataFrame, rule: str, offset=None) -> pd.DataFrame:
    """Values of the last COMPLETED higher-timeframe candle, aligned to df's candles: a
    higher candle starting at T with length L is complete for every df candle whose close
    is at or after T + L."""
    step = pd.tseries.frequencies.to_offset(rule)
    close_time = higher.index + step
    v = values.copy()
    v.index = close_time
    cand_close = df.index + (df.index[1] - df.index[0] if len(df) > 1 else pd.Timedelta(0))
    out = v.reindex(v.index.union(cand_close)).ffill().reindex(cand_close)
    out.index = df.index
    return out


# ---------------------------------------------------------------- components
def daily_trend(day: pd.DataFrame) -> pd.Series:
    """dailyTrend(): Heikin Ashi candle colour and close vs the 50 EMA, on daily candles."""
    o, h, l, c = (day[x].to_numpy(float) for x in ("open", "high", "low", "close"))
    haC = (o + h + l + c) / 4
    haO = np.empty_like(haC)
    for i in range(len(c)):
        haO[i] = (o[i] + c[i]) / 2 if i == 0 else (haO[i - 1] + haC[i - 1]) / 2
    e50 = ema(c, 50)
    t = np.where((haC > haO) & (c > e50), 1, np.where((haC < haO) & (c < e50), -1, 0))
    return pd.Series(t, index=day.index)


def zones(df: pd.DataFrame, S: pd.DataFrame, min_gap_atr=0.1, keep_gaps=5, keep_ifvg=4, keep_ob=3) -> pd.DataFrame:
    """Per candle: whether it trades into a live bullish/bearish FVG, IFVG or order block
    (the desk's inZones/inBoxes), with the desk's creation, touch, inversion and expiry rules."""
    o, h, l, c = (df[x].to_numpy(float) for x in ("open", "high", "low", "close"))
    atr = S["atr"].to_numpy()
    brk_up = (S["bos"] | S["choch"]).to_numpy() & (S["dir"].to_numpy() == 2)
    brk_dn = (S["bos"] | S["choch"]).to_numpy() & (S["dir"].to_numpy() == 1)
    sL, sH = S["sL"].to_numpy(), S["sH"].to_numpy()
    n = len(df)
    gaps, ifvgs, obb, obs = [], [], [], []   # gaps: [top, bot, dir, born]; ifvg: [top, bot, dir]; ob: [top, bot]
    cols = {k: np.zeros(n, bool) for k in ("in_gap_bull", "in_gap_bear", "in_ifvg_bull", "in_ifvg_bear", "in_ob_bull", "in_ob_bear")}
    # the low of the leg for order blocks needs the bar index of the strong low/high: recover it
    for i in range(n):
        # inversion gaps: spent when closed through the far side
        ifvgs = [g for g in ifvgs if not (c[i] < g[1] if g[2] == 1 else c[i] > g[0])]
        # gaps: filled (and maybe inverted) or still live
        keep = []
        for g in gaps:
            if g[3] < i:
                gone = l[i] <= g[1] if g[2] == 1 else h[i] >= g[0]
                inverted = c[i] < g[1] if g[2] == 1 else c[i] > g[0]
                if gone:
                    if inverted:
                        ifvgs.append([g[0], g[1], -g[2]])
                        ifvgs = ifvgs[-keep_ifvg:]
                    continue
            keep.append(g)
        gaps = keep
        if i >= 2 and np.isfinite(atr[i]):
            bull = l[i] - h[i - 2] >= min_gap_atr * atr[i]
            bear = (not bull) and l[i - 2] - h[i] >= min_gap_atr * atr[i]
            if bull or bear:
                gaps.append([l[i], h[i - 2], 1, i] if bull else [l[i - 2], h[i], -1, i])
                gaps = gaps[-keep_gaps:]
        # order blocks: spent once a candle closes through the far side
        obb = [b for b in obb if not c[i] < b[1]]
        obs = [b for b in obs if not c[i] > b[0]]
        if brk_up[i]:
            # the last bearish candle from the break back to the leg's low (the strong low)
            j = i
            while j >= 0 and l[j] != sL[i]:
                j -= 1
            low_at = max(j, i - 999, 0)
            for k in range(i, low_at - 1, -1):
                if c[k] < o[k]:
                    obb.append([h[k], l[k]])
                    obb = obb[-keep_ob:]
                    break
        if brk_dn[i]:
            j = i
            while j >= 0 and h[j] != sH[i]:
                j -= 1
            high_at = max(j, i - 999, 0)
            for k in range(i, high_at - 1, -1):
                if c[k] > o[k]:
                    obs.append([h[k], l[k]])
                    obs = obs[-keep_ob:]
                    break
        touch = lambda z: h[i] >= z[1] and l[i] <= z[0]
        cols["in_gap_bull"][i] = any(g[2] == 1 and touch(g) for g in gaps)
        cols["in_gap_bear"][i] = any(g[2] == -1 and touch(g) for g in gaps)
        cols["in_ifvg_bull"][i] = any(g[2] == 1 and touch(g) for g in ifvgs)
        cols["in_ifvg_bear"][i] = any(g[2] == -1 and touch(g) for g in ifvgs)
        cols["in_ob_bull"][i] = any(touch(b) for b in obb)
        cols["in_ob_bear"][i] = any(touch(b) for b in obs)
    return pd.DataFrame(cols, index=df.index)


def sr_channels(df: pd.DataFrame, prd=10, width_pct=5, loopback=290, max_ch=30) -> pd.Series:
    """Whether the candle trades inside one of the desk's S/R channels (recomputed whenever a
    new pivot is confirmed, as the desk does)."""
    h, l = df["high"].to_numpy(float), df["low"].to_numpy(float)
    n = len(df)
    hi300 = pd.Series(h).rolling(300, min_periods=1).max().to_numpy()
    lo300 = pd.Series(l).rolling(300, min_periods=1).min().to_numpy()
    w = 2 * prd + 1
    hmax = pd.Series(h).rolling(w).max().to_numpy()
    lmin = pd.Series(l).rolling(w).min().to_numpy()
    vals, locs = [], []
    chans: list[tuple[float, float]] = []
    inside = np.zeros(n, bool)
    for i in range(n):
        p = i - prd
        ph = p >= prd and h[p] == hmax[i] and (h[p] > h[p - prd:p]).all() if p >= prd else False
        pl = p >= prd and l[p] == lmin[i] and (l[p] < l[p - prd:p]).all() if p >= prd else False
        if ph or pl:
            vals.insert(0, h[p] if ph else l[p])
            locs.insert(0, i)
            while locs and i - locs[-1] > loopback:
                vals.pop(); locs.pop()
            cw = (hi300[i] - lo300[i]) * width_pct / 100
            sup = []
            for x in range(len(vals)):
                lo_ = hi_ = vals[x]
                num = 0
                for cpp in vals:
                    wd = hi_ - cpp if cpp <= hi_ else cpp - lo_
                    if wd <= cw:
                        if cpp <= hi_:
                            lo_ = min(lo_, cpp)
                        else:
                            hi_ = max(hi_, cpp)
                        num += 20
                a, b = max(0, i - loopback), i + 1
                hh, ll = h[a:b], l[a:b]
                num += int((((hh <= hi_) & (hh >= lo_)) | ((ll <= hi_) & (ll >= lo_))).sum())
                sup.append([num, hi_, lo_])
            chans = []
            for _ in range(len(vals)):
                best = max(range(len(sup)), key=lambda y: sup[y][0])
                if sup[best][0] < 20:
                    break
                hh_, ll_ = sup[best][1], sup[best][2]
                chans.append((hh_, ll_))
                for y in range(len(sup)):
                    if ll_ <= sup[y][1] <= hh_ or ll_ <= sup[y][2] <= hh_:
                        sup[y][0] = -1
                if len(chans) >= max_ch:
                    break
        inside[i] = any(h[i] >= b and l[i] <= t for t, b in chans)
    return pd.Series(inside, index=df.index)


def supertrend(h, l, c, factor=3.0, length=10):
    """ta.supertrend: direction -1 when price is above the line (up), 1 when below."""
    atr = rma(true_range(h, l, c), length)
    hl2 = (h + l) / 2
    up, dn = hl2 - factor * atr, hl2 + factor * atr
    n = len(c)
    d = np.ones(n, int)
    lu, ld = up.copy(), dn.copy()
    for i in range(1, n):
        if np.isnan(atr[i]):
            continue
        lu[i] = up[i] if (np.isnan(lu[i - 1]) or up[i] > lu[i - 1] or c[i - 1] < lu[i - 1]) else lu[i - 1]
        ld[i] = dn[i] if (np.isnan(ld[i - 1]) or dn[i] < ld[i - 1] or c[i - 1] > ld[i - 1]) else ld[i - 1]
        if np.isnan(atr[i - 1]):
            d[i] = 1
        elif d[i - 1] == 1:   # was down (line above)
            d[i] = -1 if c[i] > ld[i] else 1
        else:
            d[i] = 1 if c[i] < lu[i] else -1
    return d


def ny_window(index: pd.DatetimeIndex) -> np.ndarray:
    ny = index.tz_localize("UTC").tz_convert("America/New_York") if index.tz is None else index.tz_convert("America/New_York")
    return np.asarray((ny.hour >= 7) & (ny.hour < 10))


# ---------------------------------------------------------------- the whole desk on one chart
HTF_FOR = {"1min": "1h", "5min": "1h", "15min": "1h", "1h": "4h", "4h": "1D"}


def desk(df: pd.DataFrame, tf: str, day: pd.DataFrame, k: int = 3) -> pd.DataFrame:
    """All readings for a chart of timeframe tf ('1min', '5min', '15min', '1h', '4h').
    day: daily candles of the same market (for the daily trend), on the market's own day."""
    o, h, l, c = (df[x].to_numpy(float) for x in ("open", "high", "low", "close"))
    S = lumn_structure(df, k)
    out = S.copy()
    # daily trend (last completed day) and 4-hour / higher-timeframe structure
    out["trend"] = from_higher(df, day, daily_trend(day).to_frame("t"), "1D")["t"].fillna(0).astype(int).to_numpy()
    htf = HTF_FOR[tf]
    H = resample(df, htf)
    out["htf_dir"] = from_higher(df, H, lumn_structure(H, k)[["dir"]], htf)["dir"].fillna(0).to_numpy()
    if tf != "4h":
        H4 = resample(df, "4h")
        out["h4_dir"] = from_higher(df, H4, lumn_structure(H4, k)[["dir"]], "4h")["dir"].fillna(0).to_numpy()
    else:
        out["h4_dir"] = out["dir"]
    out["d_dir"] = from_higher(df, day, lumn_structure(day, k)[["dir"]], "1D")["dir"].fillna(0).to_numpy()
    # location in the structure range
    rng = (S["sH"] - S["sL"]).to_numpy()
    out["zone_pos"] = np.where((S["dir"] != 0) & (rng > 0), (c - S["sL"].to_numpy()) / np.where(rng > 0, rng, 1), np.nan)
    # zones
    out = out.join(zones(df, S))
    out["in_channel"] = sr_channels(df).to_numpy()
    # squeeze, WaveTrend, momentum, volatility
    tr = true_range(h, l, c)
    basis, dev, sqr = sma(c, 20), 2.0 * pd.Series(c).rolling(20).std(ddof=0).to_numpy(), sma(tr, 20)
    sqz_on = (basis - dev > basis - 1.5 * sqr) & (basis + dev < basis + 1.5 * sqr)
    mid = ((pd.Series(h).rolling(20).max() + pd.Series(l).rolling(20).min()) / 2 + pd.Series(sma(c, 20))) / 2
    sq_mom = linreg_last(c - mid.to_numpy(), 20)
    sq_fired = np.concatenate([[False], sqz_on[:-1] & ~sqz_on[1:]])
    ap = (h + l + c) / 3
    esa = ema(ap, 10)
    dd = ema(np.abs(ap - esa), 10)
    ci = np.where(dd == 0, 0.0, (ap - esa) / (0.015 * np.where(dd == 0, 1, dd)))
    wt1 = ema(ci, 21)
    wt2 = sma(wt1, 4)
    prev1, prev2 = np.r_[np.nan, wt1[:-1]], np.r_[np.nan, wt2[:-1]]
    wt_up, wt_dn = (wt1 > wt2) & (prev1 <= prev2), (wt1 < wt2) & (prev1 >= prev2)
    atrw = rma(tr, 14)
    mom_up = sq_mom > 0
    mom_rising = sq_mom > np.r_[np.nan, sq_mom[:-1]]
    mom_strong = mom_up == mom_rising
    absm = np.abs(np.nan_to_num(sq_mom))
    mx100 = pd.Series(absm).rolling(100, min_periods=1).max().to_numpy()
    peak_at = (absm >= mx100) & (mx100 > 0)
    peak_near = pd.Series(peak_at).rolling(4, min_periods=1).max().astype(bool).to_numpy()
    exhausted = (peak_near & ~mom_strong) | ((np.r_[np.nan, wt1[:-1]] > 53) & wt_dn) | ((np.r_[np.nan, wt1[:-1]] < -53) & wt_up)
    atr_rank = pd.Series(atrw).rolling(101).apply(lambda w: (w[:-1] <= w[-1]).sum(), raw=True).to_numpy()
    out["mom_up"], out["mom_strong"], out["mom_exhausted"] = mom_up, mom_strong, exhausted
    out["vol_compress"] = sqz_on | (atr_rank <= 20)
    out["vol_expand"] = sq_fired | ((atrw > np.r_[np.nan, atrw[:-1]]) & (h - l > 1.5 * atrw))
    # displacement
    atr14 = S["atr"].to_numpy()
    big = (h - l > 0) & (np.abs(c - o) >= 1.5 * atrw)
    rb = np.r_[False, False, (l[2:] - h[:-2]) >= 0.1 * atr14[2:]]
    rs = np.r_[False, False, (l[:-2] - h[2:]) >= 0.1 * atr14[2:]]
    brk = (S["bos"] | S["choch"]).to_numpy()
    dbull = big & (c > o) & (h - c <= 0.25 * (h - l)) & (rb | (brk & (S["dir"].to_numpy() == 2)))
    dbear = big & (c < o) & (c - l <= 0.25 * (h - l)) & (rs | (brk & (S["dir"].to_numpy() == 1)))
    ddir, dat, dmid = np.zeros(len(c), int), np.full(len(c), -10**9), np.full(len(c), np.nan)
    cur = (0, -10**9, np.nan)
    for i in range(len(c)):
        if dbull[i] or dbear[i]:
            cur = (1 if dbull[i] else -1, i, (h[i] + l[i]) / 2)
        ddir[i], dat[i], dmid[i] = cur
    recent = (ddir != 0) & (np.arange(len(c)) - dat <= 20)
    out["disp_dir"] = np.where(recent, ddir, 0)
    out["disp_holding"] = recent & np.where(ddir == 1, c > dmid, c < dmid)
    # supertrend, EMAs, flow, New York
    out["st_up"] = supertrend(h, l, c) < 0
    e21, e240 = ema(c, 21), ema(c, 240)
    out["above_e21"], out["e21_over_e240"] = c > e21, e21 > e240
    fmom = np.where(atrw > 0, (ema(c, 2) - ema(c, 6)) / np.where(atrw > 0, atrw, 1), 0.0)
    mstr = np.minimum(np.abs(fmom) / (0.4 * np.sqrt(2)), 1.0)
    fscore = ema(np.where(fmom > 0, 1, -1) * mstr, 3)
    state, fs = 0, np.zeros(len(c), int)
    for i, v in enumerate(fscore):
        if v > 0.25:
            state = 1
        elif v < -0.25:
            state = -1
        elif state == 0 and v != 0:
            state = 1 if v > 0 else -1
        fs[i] = state
    out["flow_dir"] = fs
    out["ny"] = ny_window(df.index) if tf in ("1min", "5min", "15min", "1h") else True
    return out


def confluence(R: pd.DataFrame) -> pd.DataFrame:
    """The desk's Conditions grade (0-7, with the daily trend as the direction) and the
    extended vote count (the 7 plus EMA 21 side, EMA 21/240, Supertrend, flow, a holding
    displacement and the 4-hour structure; 0-13), plus each vote, all relative to the bias."""
    b = R["trend"].to_numpy()
    up = b == 1
    dn = b == -1
    v = pd.DataFrame(index=R.index)
    v["ltf"] = (up & (R.dir == 2)) | (dn & (R.dir == 1))
    v["htf"] = (up & (R.htf_dir == 2)) | (dn & (R.htf_dir == 1))
    v["side"] = (up & (R.zone_pos < 0.5)) | (dn & (R.zone_pos > 0.5))
    v["zone"] = (up & (R.in_gap_bull | R.in_ifvg_bull | R.in_ob_bull)) | (dn & (R.in_gap_bear | R.in_ifvg_bear | R.in_ob_bear))
    v["zone"] = v["zone"] | ((b != 0) & R.in_channel)
    v["mom"] = (b != 0) & np.where(up, R.mom_up, ~R.mom_up) & ~R.mom_exhausted
    v["vol"] = ~R.vol_compress | R.vol_expand
    v["ses"] = R.ny.astype(bool)
    desk7 = v[["ltf", "htf", "side", "zone", "mom", "vol", "ses"]].sum(axis=1)
    v["e21"] = (up & R.above_e21) | (dn & ~R.above_e21)
    v["e240"] = (up & R.e21_over_e240) | (dn & ~R.e21_over_e240)
    v["st"] = (up & R.st_up) | (dn & ~R.st_up)
    v["flow"] = (up & (R.flow_dir == 1)) | (dn & (R.flow_dir == -1))
    v["disp"] = R.disp_holding & (((R.disp_dir == 1) & up) | ((R.disp_dir == -1) & dn))
    v["h4"] = (up & (R.h4_dir == 2)) | (dn & (R.h4_dir == 1))
    v = v.astype(bool)
    v["desk7"] = np.where(b != 0, desk7, 0)
    v["ext13"] = np.where(b != 0, v.drop(columns=["desk7"]).sum(axis=1), 0)
    v["bias"] = b
    return v
