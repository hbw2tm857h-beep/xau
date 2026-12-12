"""Coil box breakout study for the desk (12 Dec 2026).

Follow-up to research/desk_bbands.py, which found the Bollinger coil times a somewhat bigger range
but no reading called the direction. Bradley asked whether the desk can show where a breakout is.
The candidate here is the classic range breakout: a box over the squeeze's own high and low, and a
close beyond its edge as the breakout.

Definitions (fixed before looking at results):
  - Squeeze, coil depth and fire exactly as in desk_bbands.py (Bollinger 20/2 inside a Keltner
    Channel of 1.5 x Wilder's ATR 20; fire = first candle out after at least 6 squeeze candles;
    loaded = tightest tenth of 120 candles or 24+ squeeze candles).
  - Box: the highest high and lowest low of the squeeze candles.
  - Breakout: the first close above the box high or below the box low, from the fire candle up to
    20 candles after it (the box is dropped after that). Only the first break of each box counts.
  - Outcomes from the breakout candle's close:
      atr1     +1 ATR in the break's direction before -1 ATR (within 30 candles; neither = dropped)
      measured the box's height beyond the broken edge before price returns to the box middle
               (within 60 candles; neither = dropped). On a random walk this is about 1 in 3.
      failed   a close back inside the box within 3 candles
  - Ghost: the same box height, side and distances placed on the candle 200 candles later (the
    same market, no squeeze or break there), so the measured-move share has a direct baseline.
  - Splits: loaded coil vs not; break within 5 candles of the fire vs later; break candle body at
    least 1 ATR (displacement) vs smaller; box height under vs over 2 ATR.

Questions, stated before looking:
  Q1 Does a box break call the first 1-ATR side better than 50%?
  Q2 Does it reach the measured move before the box middle more often than its ghost?
  Q3 Does any split lift Q1 or Q2 by at least 3 points on both build and held-out years?
  Q4 How often do box breaks fail, and when they do, does the other side come first?
A reading counts only if the held-out years (2019-2022) agree with the build years (to 2018) within
3 points, beat the baseline on both by at least 3 points, and the held-out group has at least 300
events. 2023 onwards stays sealed.
Run: PYTHONPATH=. ~/dev/xau/.venv/bin/python research/desk_coilbox.py
(from a worktree: XAU_DATA_ROOT=~/dev/xau)
Writes research/desk_coilbox.json.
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
from desk_bbands import candles, wilder, N, MULT, KC, RANK, MIN_SQ, VAL_START  # noqa: E402

BRK_WIN, T_ATR, T_MM, FAIL_WIN, GHOST = 20, 30, 60, 3, 200


def race(h, l, i, side, good, bad, timeout):
    """+1 if `good` is reached before `bad` (side 1 = good above), -1 if bad first, 0 if neither or
    both in one candle."""
    for j in range(i + 1, min(i + 1 + timeout, len(h))):
        hg = h[j] >= good if side == 1 else l[j] <= good
        hb = l[j] <= bad if side == 1 else h[j] >= bad
        if hg and hb:
            return 0
        if hg:
            return 1
        if hb:
            return -1
    return 0


def study(df):
    o, h, l, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
    t = df.index
    sma = pd.Series(c).rolling(N).mean().to_numpy()
    sd = pd.Series(c).rolling(N).std(ddof=0).to_numpy()
    up, dn = sma + MULT * sd, sma - MULT * sd
    tr = np.maximum(h - l, np.maximum(abs(h - np.r_[c[0], c[:-1]]), abs(l - np.r_[c[0], c[:-1]])))
    atr = wilder(tr, N)
    sq = (up < sma + KC * atr) & (dn > sma - KC * atr)
    rank = pd.Series((up - dn) / sma).rolling(RANK).rank(pct=True).to_numpy()
    rows = []
    run = 0
    end = len(c) - T_MM - GHOST - 2
    for i in range(RANK + N, end):
        if sq[i]:
            run += 1
            continue
        if run >= MIN_SQ:
            s0 = i - run
            bh, bl = h[s0:i].max(), l[s0:i].min()
            loaded = rank[i - 1] < 0.1 or run >= 24
            b, side = None, 0
            for j in range(i, min(i + BRK_WIN + 1, end)):
                if c[j] > bh:
                    b, side = j, 1
                    break
                if c[j] < bl:
                    b, side = j, -1
                    break
            if b is not None:
                a = atr[b]
                height = bh - bl
                mid = (bh + bl) / 2
                edge = bh if side == 1 else bl
                ev = {"t": t[b], "loaded": loaded, "early": b - i <= 5, "disp": abs(c[b] - o[b]) >= a,
                      "small_box": height < 2 * a, "side": side}
                ev["atr1"] = race(h, l, b, side, c[b] + side * a, c[b] - side * a, T_ATR)
                ev["mm"] = race(h, l, b, side, edge + side * height, mid, T_MM)
                # ghost: the same distances from the close, GHOST candles later
                g = b + GHOST
                ev["g_atr1"] = race(h, l, g, side, c[g] + side * a, c[g] - side * a, T_ATR)
                ev["g_mm"] = race(h, l, g, side, c[g] + (edge + side * height - c[b]), c[g] + (mid - c[b]), T_MM)
                fail = None
                for j in range(b + 1, b + 1 + FAIL_WIN):
                    if bl <= c[j] <= bh:
                        fail = j
                        break
                ev["failed"] = fail is not None
                ev["fail_other"] = race(h, l, fail, -side, bl if side == 1 else bh, edge + side * a, T_ATR) if fail is not None else 0
                rows.append(ev)
        run = 0
    return pd.DataFrame(rows)


def share(x):
    x = x[x != 0]
    return (round(float((x > 0).mean()), 3), int(len(x))) if len(x) else (None, 0)


def summarise(E):
    out = {"breaks": int(len(E))}
    groups = {"all": E, "loaded": E[E.loaded], "not_loaded": E[~E.loaded], "early": E[E.early], "late": E[~E.early],
              "disp": E[E.disp], "no_disp": E[~E.disp], "small_box": E[E.small_box], "big_box": E[~E.small_box],
              "loaded_early": E[E.loaded & E.early]}
    for name, g in groups.items():
        out[name] = {"atr1": share(g.atr1), "ghost_atr1": share(g.g_atr1), "mm": share(g.mm), "ghost_mm": share(g.g_mm)}
    out["failed_rate"] = round(float(E.failed.mean()), 3) if len(E) else None
    out["failed_then_other_side"] = share(E[E.failed].fail_other)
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
    with open(os.path.join(ROOT, "research", "desk_coilbox.json"), "w") as f:
        json.dump(res, f, indent=1, default=str)


if __name__ == "__main__":
    main()
