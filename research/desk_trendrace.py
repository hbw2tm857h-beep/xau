"""Trend alignment and stop liquidity (12 Dec 2026).

Bradley pointed at a chart where price was pressing just under the nearest buy-stop band (78%
reached first) with the 21 EMA rising underneath and the Supertrend bullish, and asked whether the
two EMAs read alongside the Supertrend could time and predict the breakout.

Definitions (fixed before looking at results), on hourly candles:
  - Pools: every untaken swing high (3 candles each side, the desk's swing strength) above price
    and every untaken swing low below, as on the desk. The nearest one each side is the target.
  - Distance chance: P(up first) = distance to the low pool / (sum of both distances), the reading
    the desk shows today (research/desk_liquidity.py found it calibrated).
  - Alignment at the start candle, four votes, each +1 bull / -1 bear:
      close above or below the 21 EMA; the 21 EMA rising or falling over 3 candles;
      the Supertrend (factor 3, ATR 10) up or down; close above or below the 240 EMA.
    Aligned bull = all four +1, aligned bear = all four -1, otherwise mixed.
  - Race: from the start candle's close, which pool is traded first within 200 candles (neither or
    both in one candle = dropped). Starts every 5th candle, both pools at least 0.3 ATR away.
  - Break at the pool reached: from the candle after the one that reaches it, 1 ATR beyond the pool before
    1 ATR back on the near side (within 50 candles), split by whether the alignment points the
    same way as the pool reached (with), the other way (against), or is mixed.

Questions, stated before looking:
  Q1 In aligned starts, is the pool on the aligned side reached first more often than the distance
     chance predicts? (Calibration gap = actual share minus mean predicted share.)
  Q2 At the pool reached, do "with" breaks run 1 ATR beyond more often than "against" or mixed?
A reading counts only if the gap (Q1) or the with-minus-mixed difference (Q2) is at least 3 points
on both the build years (to 2018) and the held-out years (2019-2022), in the same direction, with at
least 300 held-out events. 2023 onwards stays sealed.
Run: PYTHONPATH=. ~/dev/xau/.venv/bin/python research/desk_trendrace.py
(from a worktree: XAU_DATA_ROOT=~/dev/xau)
Writes research/desk_trendrace.json.
"""
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))
from engine.lab import harness as H  # noqa: E402
from desk_bbands import candles, VAL_START  # noqa: E402

K, STRIDE, RACE, BRK, MIN_D = 3, 5, 200, 50, 0.3


def supertrend(h, l, c, factor=3.0, n=10):
    tr = np.maximum(h - l, np.maximum(abs(h - np.r_[c[0], c[:-1]]), abs(l - np.r_[c[0], c[:-1]])))
    atr = pd.Series(tr).ewm(alpha=1 / n, adjust=False).mean().to_numpy()
    hl2 = (h + l) / 2
    up, dn = hl2 - factor * atr, hl2 + factor * atr
    fu, fd, d = up.copy(), dn.copy(), np.ones(len(c), int)
    for i in range(1, len(c)):
        fu[i] = max(up[i], fu[i - 1]) if c[i - 1] > fu[i - 1] else up[i]
        fd[i] = min(dn[i], fd[i - 1]) if c[i - 1] < fd[i - 1] else dn[i]
        d[i] = 1 if c[i] > fd[i - 1] else -1 if c[i] < fu[i - 1] else d[i - 1]
    return d


def first(arr):
    i = np.argmax(arr)
    return i if arr[i] else -1


def study(df):
    o, h, l, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
    t = df.index
    n = len(c)
    tr = np.maximum(h - l, np.maximum(abs(h - np.r_[c[0], c[:-1]]), abs(l - np.r_[c[0], c[:-1]])))
    atr = pd.Series(tr).rolling(14).mean().to_numpy()
    e21 = pd.Series(c).ewm(span=21, adjust=False).mean().to_numpy()
    e240 = pd.Series(c).ewm(span=240, adjust=False).mean().to_numpy()
    st = supertrend(h, l, c)
    votes = (np.sign(c - e21) + np.sign(e21 - np.r_[[np.nan] * 3, e21[:-3]]) + st + np.sign(c - e240))
    highs, lows = [], []
    rows = []
    for i in range(300, n - RACE - BRK - 1):
        # untaken pools as of candle i
        highs = [p for p in highs if p >= h[i]] if highs and h[i] > min(highs) else highs
        lows = [p for p in lows if p <= l[i]] if lows and l[i] < max(lows) else lows
        j = i - K
        if h[j] > h[j - K:j].max() and h[j] >= h[j + 1:i + 1].max():
            highs.append(h[j])
        if l[j] < l[j - K:j].min() and l[j] <= l[j + 1:i + 1].min():
            lows.append(l[j])
        if i % STRIDE or not highs or not lows or not atr[i] > 0:
            continue
        up = min(p for p in highs if p > c[i]) if any(p > c[i] for p in highs) else None
        dn = max(p for p in lows if p < c[i]) if any(p < c[i] for p in lows) else None
        if up is None or dn is None:
            continue
        du, dd = (up - c[i]) / atr[i], (c[i] - dn) / atr[i]
        if du < MIN_D or dd < MIN_D:
            continue
        hu = first(h[i + 1:i + 1 + RACE] > up)
        hd = first(l[i + 1:i + 1 + RACE] < dn)
        if hu < 0 and hd < 0 or hu == hd:
            continue
        upf = hd < 0 or (0 <= hu < hd)
        v = votes[i]
        al = 1 if v == 4 else -1 if v == -4 else 0
        b = i + 1 + (hu if upf else hd)
        side = 1 if upf else -1
        pool = up if upf else dn
        a = atr[b]
        # from the candle after the one that reached the pool: the reaching candle's own range
        # began on the near side, so including it would count moves made before the reach
        beyond = first((h[b + 1:b + 1 + BRK] >= pool + a) if side == 1 else (l[b + 1:b + 1 + BRK] <= pool - a))
        back = first((l[b + 1:b + 1 + BRK] <= pool - a) if side == 1 else (h[b + 1:b + 1 + BRK] >= pool + a))
        brk = 0 if beyond < 0 and back < 0 or beyond == back else 1 if back < 0 or (0 <= beyond < back) else -1
        rows.append({"t": t[i], "p": dd / (du + dd), "upf": upf, "al": al, "side": side, "brk": brk,
                     "rel": "with" if al == side else "against" if al == -side else "mixed"})
    return pd.DataFrame(rows)


def summarise(E):
    out = {"races": int(len(E)), "overall_gap": round(float(E.upf.mean() - E.p.mean()), 3)}
    for al, name in ((1, "bull"), (-1, "bear"), (0, "mixed")):
        g = E[E.al == al]
        if len(g):
            # gap on the aligned side: bull = up first, bear = down first
            act = g.upf.mean() if al >= 0 else 1 - g.upf.mean()
            pred = g.p.mean() if al >= 0 else 1 - g.p.mean()
            out[name] = {"n": int(len(g)), "actual": round(float(act), 3), "predicted": round(float(pred), 3),
                         "gap": round(float(act - pred), 3)}
    for rel in ("with", "against", "mixed"):
        g = E[(E.rel == rel) & (E.brk != 0)]
        out[f"break_{rel}"] = (round(float((g.brk > 0).mean()), 3), int(len(g))) if len(g) else (None, 0)
    return out


def main():
    allE = []
    for m in H.MARKETS:
        E = study(candles(m))
        E["market"] = m
        allE.append(E)
        print(m, len(E), flush=True)
    E = pd.concat(allE)
    res = {"build": summarise(E[E.t < VAL_START]), "held_out": summarise(E[E.t >= VAL_START]),
           "markets": {m: summarise(g[g.t >= VAL_START]) for m, g in E.groupby("market")}}
    with open(os.path.join(ROOT, "research", "desk_trendrace.json"), "w") as f:
        json.dump(res, f, indent=1, default=str)
    print(json.dumps({k: res[k] for k in ("build", "held_out")}, indent=1))


if __name__ == "__main__":
    main()
