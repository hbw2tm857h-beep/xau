"""Famous indicators as desk readings (9 Dec 2026).

Bradley asked which famous indicators we could make our own version of that would help the
stack. Rounds 4 and 5 already tested 41 popular TradingView indicators as filters and triggers
for the bot (only the 4-hour Ichimoku cloud was adopted), and rounds 23 and 34 tested the
London and New York opening-range breakouts as trades (both failed). What has never been
tested is whether the famous *levels* behind three of the most-used scripts carry information
the desk could show as a plain chance, the way the reach ladder does:

  A  ICT killzones / session ranges (e.g. "ICT Killzones & Pivots [TFO]"): the Asia range
     (00:00-06:00 UTC). Does the state at the London open (where price sits in the Asia range,
     how big the range is against the average day) predict whether London (07:00-10:00 UTC)
     and the rest of the day take the Asia high or low, better than one flat rate?
  B  Market Profile point of control (TPO POC, no volume needed): is the previous day's POC
     reached today more often than a ghost level at the same distance from today's open?
  C  VWAP standard-deviation bands (built here as a time-weighted VWAP, since spot gold has
     no real volume): when a close is 2 sigma from the day's VWAP, does price get back to VWAP
     before running a further 1 sigma more often than distance alone says it should?

Pre-stated bar, the same as the reach ladder: a reading counts only if, on the held-out years
(2019-2022), it beats the flat or geometric baseline in both the build years (to 2018) and
the held-out years, on at least 9 of the 13 markets, and A's held-out tables stay calibrated
(trade-weighted gap at most 5 points). 2023 onwards stays sealed.

Run: PYTHONPATH=. ~/dev/xau/.venv/bin/python research/desk_famous.py
Writes research/desk_famous.json.
"""
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from engine.lab import harness as H  # noqa: E402

SEALED, VAL = pd.Timestamp("2023-01-01"), 2019
SHIFT = {m: (0 if m in ("BTCUSD", "ETHUSD") else 2) for m in H.MARKETS}


def days(m):
    df = H._read(H.FILES[m])
    df = df[df.index < SEALED].copy()
    df["day"] = (df.index + pd.Timedelta(hours=SHIFT[m])).normalize()
    df["hr"] = df.index.hour
    g = df.groupby("day").agg(hi=("high", "max"), lo=("low", "min"), n=("high", "size"))
    g = g[g.n >= 18]
    g["adr"] = (g.hi - g.lo).rolling(14).mean().shift(1)
    return df[df.day.isin(g.index)], g


def brier(p, y):
    return float(np.mean((p - y) ** 2))


# ---------------------------------------------------------------- A: Asia range and London
def test_a(df, g):
    rows = []
    for d, x in df.groupby("day"):
        a = x[x.hr <= 5]
        lon = x[(x.hr >= 7) & (x.hr <= 9)]
        rest = x[x.hr >= 7]
        if len(a) < 6 or len(lon) < 3 or np.isnan(g.adr.get(d, np.nan)):
            continue
        ahi, alo = a.high.max(), a.low.min()
        if ahi <= alo:
            continue
        o = lon.open.iloc[0]
        pos = (o - alo) / (ahi - alo)
        if pos < 0 or pos > 1:
            continue                       # London opens outside the range: one side already taken
        rows.append(dict(day=d, pos=min(int(pos * 3), 2), size=(ahi - alo) / g.adr[d],
                         lon_hi=float(lon.high.max() > ahi), lon_lo=float(lon.low.min() < alo),
                         day_hi=float(rest.high.max() > ahi), day_lo=float(rest.low.min() < alo)))
    z = pd.DataFrame(rows)
    tr, te = z[z.day.dt.year < VAL], z[z.day.dt.year >= VAL]
    cuts = tr["size"].quantile([1 / 3, 2 / 3]).to_numpy()
    for q in (tr, te):
        q["sz"] = np.digitize(q["size"], cuts)
    out = {"days_held_out": int(len(te))}
    for k in ("lon_hi", "lon_lo", "day_hi", "day_lo"):
        t = tr.groupby(["pos", "sz"])[k].mean()
        p = te.set_index(["pos", "sz"]).index.map(t).to_numpy(float)
        p = np.where(np.isnan(p), tr[k].mean(), p)
        y = te[k].to_numpy()
        bins = np.minimum((p * 10).astype(int), 9)
        gaps = [(abs(p[bins == b].mean() - y[bins == b].mean()), (bins == b).sum()) for b in range(10) if (bins == b).sum()]
        out[k] = {"flat_rate": round(float(tr[k].mean()), 3), "brier_flat": round(brier(np.full(len(y), tr[k].mean()), y), 4),
                  "brier_table": round(brier(p, y), 4), "gap": round(sum(a * n for a, n in gaps) / sum(n for _, n in gaps), 4),
                  "table": {f"{a}{b}": round(float(v), 3) for (a, b), v in t.items()}}
        # the same check on the build years (the table is fitted there, so this is in-sample)
        pb = tr.set_index(["pos", "sz"]).index.map(t).to_numpy(float)
        out[k]["build_gain"] = round(brier(np.full(len(tr), tr[k].mean()), tr[k].to_numpy()) - brier(pb, tr[k].to_numpy()), 4)
    return out


# ---------------------------------------------------------------- B: previous day's TPO POC
def tpo_poc(x, bins=40):
    lo, hi = x.low.min(), x.high.max()
    if hi <= lo:
        return np.nan
    edges = np.linspace(lo, hi, bins + 1)
    w = np.zeros(bins)
    for l_, h_ in zip(x.low.to_numpy(), x.high.to_numpy()):
        a = max(0, np.searchsorted(edges, l_, "right") - 1)
        b = min(bins - 1, np.searchsorted(edges, h_, "left") - 1)
        b = max(a, b)
        w[a:b + 1] += 1.0 / (b - a + 1)
    k = int(np.argmax(w))
    return (edges[k] + edges[k + 1]) / 2


def test_b(df, g):
    recs = []
    prev = None
    for d, x in df.groupby("day"):
        if prev is not None and not np.isnan(g.adr.get(d, np.nan)):
            poc = tpo_poc(prev)
            o = x.open.iloc[0]
            dist = (poc - o) / g.adr[d]
            if abs(dist) >= 0.05:
                recs.append(dict(day=d, side=np.sign(dist), dist=abs(dist), hi=x.high.max(), lo=x.low.min(), o=o, adr=g.adr[d],
                                 hit=float(x.high.max() >= poc >= x.low.min())))
        prev = x
    z = pd.DataFrame(recs)
    rng = np.random.default_rng(7)
    # ghost: a level on the same side at a distance taken from another day's POC
    gd = np.empty(len(z))
    for s in (-1, 1):
        idx = np.flatnonzero(z.side.to_numpy() == s)
        gd[idx] = z.dist.to_numpy()[rng.permutation(idx)]
    lvl = z.o + z.side * gd * z.adr
    z["ghost"] = ((z.hi >= lvl) & (lvl >= z.lo)).astype(float)
    out = {}
    for name, q in (("build", z[z.day.dt.year < VAL]), ("held_out", z[z.day.dt.year >= VAL])):
        out[name] = {"poc_hit": round(float(q.hit.mean()), 3), "ghost_hit": round(float(q.ghost.mean()), 3), "n": int(len(q))}
    return out


# ---------------------------------------------------------------- C: VWAP 2-sigma bands
def test_c(df, g):
    recs = []
    for d, x in df.groupby("day"):
        tp = ((x.high + x.low + x.close) / 3).to_numpy()
        h, l, c = x.high.to_numpy(), x.low.to_numpy(), x.close.to_numpy()
        n = np.arange(1, len(tp) + 1)
        m = np.cumsum(tp) / n
        sd = np.sqrt(np.maximum(np.cumsum(tp ** 2) / n - m ** 2, 0))
        done = set()
        for i in range(4, len(c) - 1):
            if sd[i] <= 0:
                continue
            z_ = (c[i] - m[i]) / sd[i]
            s = 1 if z_ >= 2 else -1 if z_ <= -2 else 0
            if s == 0 or s in done:
                continue
            done.add(s)
            back, stop = m[i], c[i] + s * sd[i]
            res = None
            for j in range(i + 1, len(c)):
                hit_b = l[j] <= back if s == 1 else h[j] >= back
                hit_s = h[j] >= stop if s == 1 else l[j] <= stop
                if hit_b and hit_s:
                    break
                if hit_b or hit_s:
                    res = float(hit_b)
                    break
            if res is None:
                continue
            geo = sd[i] / (abs(c[i] - back) + sd[i])        # a driftless walk's chance of the far target first
            recs.append(dict(day=d, back=res, geo=geo))
    z = pd.DataFrame(recs)
    out = {}
    for name, q in (("build", z[z.day.dt.year < VAL]), ("held_out", z[z.day.dt.year >= VAL])):
        out[name] = {"back_to_vwap": round(float(q.back.mean()), 3), "distance_says": round(float(q.geo.mean()), 3), "n": int(len(q))}
    return out


def main():
    res = {}
    for m in H.MARKETS:
        df, g = days(m)
        res[m] = {"A": test_a(df, g), "B": test_b(df, g), "C": test_c(df, g)}
        a, b, c = res[m]["A"], res[m]["B"], res[m]["C"]
        print(f"{m:7s} A lon_hi {a['lon_hi']['brier_flat']:.4f}->{a['lon_hi']['brier_table']:.4f} day_hi {a['day_hi']['brier_flat']:.4f}->{a['day_hi']['brier_table']:.4f}"
              f" | B poc {b['held_out']['poc_hit']} ghost {b['held_out']['ghost_hit']} (build {b['build']['poc_hit']}/{b['build']['ghost_hit']})"
              f" | C back {c['held_out']['back_to_vwap']} vs {c['held_out']['distance_says']} (build {c['build']['back_to_vwap']}/{c['build']['distance_says']})", flush=True)
    with open(os.path.join(ROOT, "research", "desk_famous.json"), "w") as f:
        json.dump(res, f, indent=1, default=float)


if __name__ == "__main__":
    main()


# ---------------------------------------------------------------- tables for the desk
# The Asia-range reading passed the calibration bar on these markets (held-out gap at most
# 5 points on both sides); the desk's tables are built on every year up to 2022.
DESK_MARKETS = ("XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "AUDUSD")


def desk_tables():
    out = {}
    for m in DESK_MARKETS:
        df, g = days(m)
        rows = []
        for d, x in df.groupby("day"):
            a, lon = x[x.hr <= 5], x[(x.hr >= 7) & (x.hr <= 9)]
            if len(a) < 6 or len(lon) < 3 or np.isnan(g.adr.get(d, np.nan)):
                continue
            ahi, alo = a.high.max(), a.low.min()
            o = lon.open.iloc[0]
            if ahi <= alo or not alo <= o <= ahi:
                continue
            rows.append(dict(pos=min(int((o - alo) / (ahi - alo) * 3), 2), size=(ahi - alo) / g.adr[d],
                             hi=float(lon.high.max() > ahi), lo=float(lon.low.min() < alo)))
        z = pd.DataFrame(rows)
        cuts = z["size"].quantile([1 / 3, 2 / 3]).to_numpy()
        z["sz"] = np.digitize(z["size"], cuts)
        t = z.groupby(["pos", "sz"])[["hi", "lo"]].mean().reindex(pd.MultiIndex.from_product([range(3), range(3)])).fillna(0.5)
        out[m] = {"size_cuts_adr": [round(float(c), 4) for c in cuts], "days": int(len(z)),
                  "hi": [round(float(v), 3) for v in t.hi], "lo": [round(float(v), 3) for v in t.lo]}
    with open(os.path.join(ROOT, "research", "desk_asia_tables.json"), "w") as f:
        json.dump(out, f, indent=1)
    return out
