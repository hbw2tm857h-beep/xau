"""Lumn Desk's swing structure, ported line for line from tradingview/lumn_desk.pine
(section "swing structure on the chart"), so the engine and the indicator agree.

Definitions, exactly as the Pine script computes them on each closed candle i:

* ATR 14 is the simple average of the true range over 14 candles (ta.sma(ta.tr(true), 14)).
* A swing high is confirmed at candle i when high[i-k] is strictly above every high of the
  k candles before it and at least as high as every high of the k candles after it
  (k = "Swing strength", default 3). Swing lows mirror this. A swing is known only at i.
* A bullish break: the last swing high is still unbroken and the close is above it. It is
  a BOS if structure was already bullish, otherwise a CHoCH. Structure turns bullish and
  the range is reset: the STRONG LOW is the lowest low from the broken swing high's candle
  to the break candle (at most 999 candles back), and the WEAK HIGH starts at the break
  candle's high. Bearish breaks mirror this (STRONG HIGH, WEAK LOW).
* While bullish, a new high above the weak high moves the weak high up; the strong low
  does not move until the next break. While bearish, a new low moves the weak low down.

Outputs are aligned to the candle at which they are known; nothing looks ahead.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def atr14(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> np.ndarray:
    prev = np.concatenate([[np.nan], close[:-1]])
    tr = np.maximum(high - low, np.maximum(np.abs(high - prev), np.abs(low - prev)))
    tr[0] = high[0] - low[0]   # ta.tr(true): the first candle's true range is its range
    return pd.Series(tr).rolling(14).mean().to_numpy()


def lumn_structure(df: pd.DataFrame, k: int = 3) -> pd.DataFrame:
    """Per candle: dir (2 bullish, 1 bearish, 0 none), sH and sL (the structure high and
    low), bos and choch (a break on this candle), struct_id (increments on every break),
    plus strong (the protected level: sL when bullish, sH when bearish) and weak."""
    h = df["high"].to_numpy(float)
    l = df["low"].to_numpy(float)
    c = df["close"].to_numpy(float)
    n = len(df)
    out_dir = np.zeros(n, np.int8)
    out_sh = np.full(n, np.nan)
    out_sl = np.full(n, np.nan)
    bos = np.zeros(n, bool)
    choch = np.zeros(n, bool)
    sid = np.zeros(n, np.int64)

    swHp = swLp = np.nan
    swHi = swLi = -1
    swHb = swLb = True
    d = 0
    sH = sL = np.nan
    brk = 0
    for i in range(n):
        if i >= 2 * k:
            p = i - k
            hb = h[i - 2 * k:i - k].max()          # ta.highest(high, k)[k + 1]
            ha = h[i - k + 1:i + 1].max()          # ta.highest(high, k)
            if h[p] > hb and h[p] >= ha:
                swHp, swHi, swHb = h[p], p, False
            lb = l[i - 2 * k:i - k].min()
            la = l[i - k + 1:i + 1].min()
            if l[p] < lb and l[p] <= la:
                swLp, swLi, swLb = l[p], p, False
        if not swHb and c[i] > swHp:
            swHb = True
            bos[i], choch[i] = d == 2, d != 2
            d = 2
            low_at = max(swHi, i - 999)
            for j in range(0, min(i - swHi, 999) + 1):
                if l[i - j] < l[low_at]:
                    low_at = i - j
            sL, sH = l[low_at], h[i]
            brk += 1
        elif not swLb and c[i] < swLp:
            swLb = True
            bos[i], choch[i] = d == 1, d != 1
            d = 1
            high_at = max(swLi, i - 999)
            for j in range(0, min(i - swLi, 999) + 1):
                if h[i - j] > h[high_at]:
                    high_at = i - j
            sH, sL = h[high_at], l[i]
            brk += 1
        elif d == 2 and h[i] > sH:
            sH = h[i]
        elif d == 1 and l[i] < sL:
            sL = l[i]
        out_dir[i], out_sh[i], out_sl[i], sid[i] = d, sH, sL, brk

    res = pd.DataFrame({"dir": out_dir, "sH": out_sh, "sL": out_sl, "bos": bos, "choch": choch,
                        "struct_id": sid}, index=df.index)
    res["strong"] = np.where(res.dir == 2, res.sL, np.where(res.dir == 1, res.sH, np.nan))
    res["weak"] = np.where(res.dir == 2, res.sH, np.where(res.dir == 1, res.sL, np.nan))
    res["atr"] = atr14(h, l, c)
    return res
