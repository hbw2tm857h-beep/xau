"""Pressure under a stop band (12 Dec 2026).

Follow-up to research/desk_trendrace.py (trend alignment added nothing). Bradley's chart showed
price sitting tight just under the nearest buy-stop band: small candles, repeated pokes into it.
This tests whether that pressure predicts the band being reached, broken, or reached sooner.

Definitions (fixed before looking at results), on hourly candles:
  - Pools: untaken swing highs above and swing lows below (3 candles each side), as on the desk.
  - A setup: the close is within 0.5 ATR(14) of the nearest pool on one side (the near pool) and
    at least 0.3 ATR from it; the nearest pool on the other side is the far pool. Starts every
    5th candle.
  - Pressure at the start candle, against the near pool:
      dwell  how many of the last 10 candles came within 0.5 ATR of the pool without trading
             through it; high = 5 or more, low = 0-1
      tight  the last 5 candles' mean range under 0.7 ATR
  - Outcomes:
      first   the near pool is traded before the far pool (within 200 candles), against the
              distance chance d_far / (d_near + d_far) (the desk's %)
      break   from the candle after the one that reaches the near pool: 1 ATR beyond it before
              1 ATR back (within 50 candles)
      soon    the near pool is reached within 5 candles

Questions, stated before looking:
  Q1 Does high dwell (or tight) beat low dwell by at least 3 points on first (as a gap against the
     distance chance), break, or soon?
A reading counts only if the difference is at least 3 points on both the build years (to 2018)
and the held-out years (2019-2022), in the same direction, with at least 300 held-out events in
each group compared. 2023 onwards stays sealed.
Run: PYTHONPATH=. ~/dev/xau/.venv/bin/python research/desk_pressure.py
(from a worktree: XAU_DATA_ROOT=~/dev/xau)
Writes research/desk_pressure.json.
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
from desk_trendrace import first  # noqa: E402

K, STRIDE, RACE, BRK, NEAR, MIN_D = 3, 5, 200, 50, 0.5, 0.3


def study(df):
    h, l, c = (df[k].to_numpy() for k in ("high", "low", "close"))
    t = df.index
    n = len(c)
    tr = np.maximum(h - l, np.maximum(abs(h - np.r_[c[0], c[:-1]]), abs(l - np.r_[c[0], c[:-1]])))
    atr = pd.Series(tr).rolling(14).mean().to_numpy()
    rng5 = pd.Series(h - l).rolling(5).mean().to_numpy()
    highs, lows = [], []
    rows = []
    for i in range(300, n - RACE - BRK - 2):
        highs = [p for p in highs if p >= h[i]] if highs and h[i] > min(highs) else highs
        lows = [p for p in lows if p <= l[i]] if lows and l[i] < max(lows) else lows
        j = i - K
        if h[j] > h[j - K:j].max() and h[j] >= h[j + 1:i + 1].max():
            highs.append(h[j])
        if l[j] < l[j - K:j].min() and l[j] <= l[j + 1:i + 1].min():
            lows.append(l[j])
        if i % STRIDE or not highs or not lows or not atr[i] > 0:
            continue
        ups = [p for p in highs if p > c[i]]
        dns = [p for p in lows if p < c[i]]
        if not ups or not dns:
            continue
        up, dn = min(ups), max(dns)
        a = atr[i]
        du, dd = (up - c[i]) / a, (c[i] - dn) / a
        for side, dnear, dfar, near, far in ((1, du, dd, up, dn), (-1, dd, du, dn, up)):
            if not (MIN_D <= dnear <= NEAR):
                continue
            w = slice(i - 9, i + 1)
            if side == 1:
                dwell = int(((h[w] >= near - NEAR * a) & (h[w] <= near)).sum())
                hn = first(h[i + 1:i + 1 + RACE] > near)
                hf = first(l[i + 1:i + 1 + RACE] < far)
            else:
                dwell = int(((l[w] <= near + NEAR * a) & (l[w] >= near)).sum())
                hn = first(l[i + 1:i + 1 + RACE] < near)
                hf = first(h[i + 1:i + 1 + RACE] > far)
            if hn < 0 and hf < 0 or hn == hf:
                continue
            nf = hf < 0 or (0 <= hn < hf)
            brk = 0
            if hn >= 0:
                b = i + 1 + hn
                ab = atr[b]
                beyond = first((h[b + 1:b + 1 + BRK] >= near + ab) if side == 1 else (l[b + 1:b + 1 + BRK] <= near - ab))
                back = first((l[b + 1:b + 1 + BRK] <= near - ab) if side == 1 else (h[b + 1:b + 1 + BRK] >= near + ab))
                brk = 0 if beyond < 0 and back < 0 or beyond == back else 1 if back < 0 or (0 <= beyond < back) else -1
            rows.append({"t": t[i], "p": dfar / (dnear + dfar), "first": nf, "brk": brk,
                         "soon": 0 <= hn < 5, "dwell": dwell, "tight": rng5[i] < 0.7 * a})
    return pd.DataFrame(rows)


def grp(g):
    b = g[g.brk != 0]
    return {"n": int(len(g)), "first_gap": round(float(g["first"].mean() - g.p.mean()), 3),
            "first": round(float(g["first"].mean()), 3), "pred": round(float(g.p.mean()), 3),
            "break": round(float((b.brk > 0).mean()), 3) if len(b) else None, "break_n": int(len(b)),
            "soon": round(float(g.soon.mean()), 3)}


def summarise(E):
    return {"all": grp(E), "dwell_high": grp(E[E.dwell >= 5]), "dwell_mid": grp(E[(E.dwell >= 2) & (E.dwell <= 4)]),
            "dwell_low": grp(E[E.dwell <= 1]), "tight": grp(E[E.tight]), "loose": grp(E[~E.tight]),
            "high_and_tight": grp(E[(E.dwell >= 5) & E.tight])}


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
    with open(os.path.join(ROOT, "research", "desk_pressure.json"), "w") as f:
        json.dump(res, f, indent=1, default=str)


if __name__ == "__main__":
    main()
