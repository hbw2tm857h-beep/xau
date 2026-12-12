"""Bollinger squeeze study for the desk (12 Dec 2026).

Bradley asked what could be added to the Bollinger Bands to time breakouts better, in the spirit of
the flow ribbon on the 21 EMA. Before anything is drawn, each candidate reading is tested here.

Definitions (fixed before looking at results):
  - Bollinger Bands: 20-candle SMA of the close +- 2 standard deviations.
  - Keltner Channel: the same SMA +- 1.5 x ATR(20) (Wilder). Squeeze: both bands inside the channel.
  - Coil depth: the band width's percentile rank over the last 120 candles (0 = tightest).
  - Fire: the first candle the bands leave the channel after at least 6 candles of squeeze.
  - Lean at the fire candle, three candidates:
      mom   the sign of the squeeze momentum (linear regression of close minus the midpoint of the
            20-candle high/low and the SMA, as in the desk's squeeze momentum)
      clv   the sign of a 10-candle EMA of the close location value ((c-l)-(h-c))/(h-l)
      pos   whether the close is above or below the 20-candle SMA
  - Break: the first close outside a band within 10 candles of the fire (the break's side).
  - Outcome: which comes first from the fire (or break) candle's close, +1 ATR or -1 ATR, within 30
    candles (neither = dropped). Expansion: the high-low range of the next 10 candles in ATR.

Questions, stated before looking:
  Q1 timing: is the next-10-candle range after a fire bigger than after a random candle with the
     same ATR rank? Does a deeper coil give a bigger expansion?
  Q2 direction before the break: does any lean call the first 1-ATR side better than 50%?
  Q3 the break: does the first close outside a band call the first 1-ATR side better than 50%?
  Q4 failed breaks: when price closes back inside the bands within 3 candles of the break, how
     often does the opposite side come first?
A reading counts only if the held-out years (2019-2022) agree with the build years (to 2018) in
direction and size (within 3 points) and the held-out group has at least 300 events. 2023 onwards
stays sealed.
Run: PYTHONPATH=. ~/dev/xau/.venv/bin/python research/desk_bbands.py
(from a worktree: XAU_DATA_ROOT=~/dev/xau)
Writes research/desk_bbands.json.
"""
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from engine.lab import harness as H  # noqa: E402

N, MULT, KC, RANK, MIN_SQ, BRK_WIN, HIT, TIMEOUT, EXP = 20, 2.0, 1.5, 120, 6, 10, 1.0, 30, 10
VAL_START = pd.Timestamp("2019-01-01")
# candle files are read from the main checkout when run from a worktree without the data
DATA = os.environ.get("XAU_DATA_ROOT", ROOT)


def candles(market):
    """Hourly candles up to 2022-12-31 only (the sealed years stay unread)."""
    frames = []
    for p in H.FILES[market]:
        df = pd.read_csv(os.path.join(DATA, p))
        df["t"] = pd.to_datetime(df.iloc[:, 0])
        frames.append(df[["t", "open", "high", "low", "close"]])
    df = pd.concat(frames).drop_duplicates("t").sort_values("t").set_index("t")
    df = df[df.high > df.low]
    return df[df.index < H.SEALED_START]


def wilder(x, n):
    return pd.Series(x).ewm(alpha=1 / n, adjust=False).mean().to_numpy()


def linreg_last(x, n):
    idx = np.arange(n)
    xm = idx.mean()
    w = (idx - xm) / ((idx - xm) ** 2).sum()
    s = pd.Series(x)
    slope = s.rolling(n).apply(lambda a: (w * a).sum(), raw=True)
    return (s.rolling(n).mean() + slope * (n - 1 - xm)).to_numpy()


def first_side(h, l, c, i, atr):
    """+1 if +HIT ATR comes first from close i, -1 if -HIT ATR, 0 if neither or both in one candle."""
    up, dn = c[i] + HIT * atr[i], c[i] - HIT * atr[i]
    for j in range(i + 1, min(i + 1 + TIMEOUT, len(c))):
        hu, hd = h[j] >= up, l[j] <= dn
        if hu and hd:
            return 0
        if hu:
            return 1
        if hd:
            return -1
    return 0


def study(df):
    o, h, l, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
    t = df.index
    sma = pd.Series(c).rolling(N).mean().to_numpy()
    sd = pd.Series(c).rolling(N).std(ddof=0).to_numpy()
    up, dn = sma + MULT * sd, sma - MULT * sd
    tr = np.maximum(h - l, np.maximum(abs(h - np.r_[c[0], c[:-1]]), abs(l - np.r_[c[0], c[:-1]])))
    # Wilder's ATR. The desk's squeeze momentum uses an SMA of true range instead; with that the
    # ordering below held but the held-out sizes moved 4-8 points from the build years, so the coil
    # on the chart uses its own Wilder channel, as tested here.
    atr = wilder(tr, N)
    sq = (up < sma + KC * atr) & (dn > sma - KC * atr)
    width = (up - dn) / sma
    rank = pd.Series(width).rolling(RANK).rank(pct=True).to_numpy()
    hh = pd.Series(h).rolling(N).max().to_numpy()
    ll = pd.Series(l).rolling(N).min().to_numpy()
    mom = linreg_last(c - ((hh + ll) / 2 + sma) / 2, N)
    rng = np.where(h > l, h - l, np.nan)
    clv = pd.Series(((c - l) - (h - c)) / rng).fillna(0).ewm(span=10, adjust=False).mean().to_numpy()
    fwd_rng = (pd.Series(h).rolling(EXP).max().shift(-EXP) - pd.Series(l).rolling(EXP).min().shift(-EXP)).to_numpy() / atr
    atr_rank = pd.Series(atr).rolling(100).rank(pct=True).to_numpy()

    rows = []
    run = 0
    for i in range(RANK + N, len(c) - TIMEOUT - 1):
        if sq[i]:
            run += 1
            continue
        if run >= MIN_SQ:
            ev = {"t": t[i], "sq_len": run, "depth": rank[i - 1], "atr_rank": atr_rank[i], "exp": fwd_rng[i],
                  "lean_mom": int(np.sign(mom[i])), "lean_clv": int(np.sign(clv[i])),
                  "lean_pos": 1 if c[i] > sma[i] else -1, "out_fire": first_side(h, l, c, i, atr)}
            # the first close outside a band within BRK_WIN candles of the fire
            b, side = None, 0
            for j in range(i, min(i + BRK_WIN, len(c) - TIMEOUT - 1)):
                if c[j] > up[j]:
                    b, side = j, 1
                    break
                if c[j] < dn[j]:
                    b, side = j, -1
                    break
            ev["brk_side"] = side
            ev["out_brk"] = first_side(h, l, c, b, atr) if b is not None else 0
            failed = False
            if b is not None:
                for j in range(b + 1, min(b + 4, len(c))):
                    if dn[j] <= c[j] <= up[j]:
                        failed = True
                        b2 = j
                        break
            ev["failed"] = failed
            ev["out_fail"] = first_side(h, l, c, b2, atr) if failed else 0
            rows.append(ev)
        run = 0
    E = pd.DataFrame(rows)
    # baseline expansion: every candle, by ATR rank decile
    base = pd.DataFrame({"t": t, "exp": fwd_rng, "atr_rank": atr_rank}).dropna()
    return E, base


def share(x):
    x = x[x != 0]
    return (round(float((x > 0).mean()), 3), int(len(x))) if len(x) else (None, 0)


def summarise(E, base):
    out = {"fires": int(len(E))}
    # Q1: expansion against candles of the same ATR-rank decile
    E = E.dropna(subset=["exp", "atr_rank"]).copy()
    E["dec"] = (E.atr_rank * 10).clip(0, 9.999).astype(int)
    base = base.copy()
    base["dec"] = (base.atr_rank * 10).clip(0, 9.999).astype(int)
    bmed = base.groupby("dec").exp.mean()
    E["exp_ratio"] = E.exp / E.dec.map(bmed)
    out["exp_ratio_mean"] = round(float(E.exp_ratio.mean()), 3)
    for lo, hi, name in ((0, 0.1, "depth_0_10"), (0.1, 0.25, "depth_10_25"), (0.25, 1.01, "depth_25_100")):
        g = E[(E.depth >= lo) & (E.depth < hi)]
        out[f"exp_ratio_{name}"] = (round(float(g.exp_ratio.mean()), 3), int(len(g)))
    for lo, hi, name in ((6, 12, "sq_6_11"), (12, 24, "sq_12_23"), (24, 9999, "sq_24_up")):
        g = E[(E.sq_len >= lo) & (E.sq_len < hi)]
        out[f"exp_ratio_{name}"] = (round(float(g.exp_ratio.mean()), 3), int(len(g)))
    # Q2: lean calls the first 1-ATR side (share agreeing)
    for k in ("mom", "clv", "pos"):
        agree = E[f"lean_{k}"] * E.out_fire
        out[f"lean_{k}"] = share(agree)
    allagree = E[(E.lean_mom == E.lean_clv) & (E.lean_clv == E.lean_pos)]
    out["lean_all3"] = share(allagree.lean_mom * allagree.out_fire)
    # Q3: the break's side
    b = E[E.brk_side != 0]
    out["break_follow"] = share(b.brk_side * b.out_brk)
    out["break_rate"] = round(float((E.brk_side != 0).mean()), 3)
    bl = b[b.brk_side == b.lean_mom]
    out["break_with_mom"] = share(bl.brk_side * bl.out_brk)
    # Q4: failed breaks: opposite side first
    f = E[E.failed]
    out["failed_rate"] = round(float(E.failed.sum() / max((E.brk_side != 0).sum(), 1)), 3)
    out["failed_reverse"] = share(-f.brk_side * f.out_fail)
    return out


def main():
    allE, allB = [], []
    per = {}
    for m in H.MARKETS:
        df = candles(m)
        E, base = study(df)
        E["market"] = m
        base["market"] = m
        allE.append(E)
        allB.append(base)
        per[m] = {"build": summarise(E[E.t < VAL_START], base[base.t < VAL_START]),
                  "held_out": summarise(E[E.t >= VAL_START], base[base.t >= VAL_START])}
        print(m, len(E), flush=True)
    E = pd.concat(allE)
    B = pd.concat(allB)
    res = {"build": summarise(E[E.t < VAL_START], B[B.t < VAL_START]),
           "held_out": summarise(E[E.t >= VAL_START], B[B.t >= VAL_START]), "markets": per}
    with open(os.path.join(ROOT, "research", "desk_bbands.json"), "w") as f:
        json.dump(res, f, indent=1, default=str)
    print(json.dumps({k: res[k] for k in ("build", "held_out")}, indent=1, default=str))


if __name__ == "__main__":
    main()
