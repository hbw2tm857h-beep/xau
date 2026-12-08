"""Today's reach as a ladder of levels (8 Dec 2026).

Bradley asked for the reach to go back to one of the first designs: lines far to the right,
each with small text, showing which areas price is most and least likely to reach today. So
instead of one call, the desk draws a ladder on both sides: today's high (low) itself and the
levels a quarter, a half and three quarters of the 14-day average daily range (ADR) beyond it,
each with the chance that price reaches it before the day ends.

The chances come from the same state as before (sixth of the day, range used in quarters of
ADR, position in today's range in thirds), one table per market, read on the first candle of
each sixth of the day. Built on the first 70% of each market's days, judged on the last 30%.

A market gets a ladder in the desk if, before looking (pre-stated here), its held-out ladder is
calibrated: grouping every held-out (read, level) pair into ten bins of stated chance, the
trade-weighted mean gap between stated and observed is at most 5 points, and no bin with at
least 100 pairs is off by more than 10 points. The Brier score against one flat rate per level
is reported beside it.

Writes research/desk_reach_ladder.json (tables built on all days, for the desk).
Run: PYTHONPATH=. python research/desk_reach_ladder.py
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
from desk_reach_lock import frame  # noqa: E402
from desk_reach_markets import KEYS, FULL, SHIFT, load  # noqa: E402

STEPS = (0.0, 0.25, 0.5, 0.75)        # beyond today's high (low), in ADR


def reach_cols(z):
    """Did price reach each ladder level after this candle, before the day ended?"""
    z = z.copy()
    for k, x in enumerate(STEPS):
        z[f"u{k}"] = (z.rem_up > x).astype(float)
        z[f"d{k}"] = (z.rem_dn > x).astype(float)
    return z


def ladder(z):
    cols = [f"u{k}" for k in range(len(STEPS))] + [f"d{k}" for k in range(len(STEPS))]
    t = z.groupby(KEYS)[cols].mean().join(z.groupby(KEYS).size().rename("n")).reindex(FULL)
    # unseen cells: the level's overall rate
    return t.fillna({c: z[c].mean() for c in cols}).fillna({"n": 0})


def judge(te, t):
    cols = [f"u{k}" for k in range(len(STEPS))] + [f"d{k}" for k in range(len(STEPS))]
    j = te.join(t[cols].add_prefix("p_"), on=KEYS)
    pred = np.concatenate([j[f"p_{c}"].to_numpy() for c in cols])
    obs = np.concatenate([j[c].to_numpy() for c in cols])
    flat = np.concatenate([np.full(len(j), te[c].mean()) for c in cols])     # unfair to flat: uses test rate
    b = np.minimum((pred * 10).astype(int), 9)
    rows = []
    for k in range(10):
        m = b == k
        if m.sum():
            rows.append((k, int(m.sum()), float(pred[m].mean()), float(obs[m].mean())))
    gaps = np.array([abs(p - o) for _, _, p, o in rows])
    w = np.array([n for _, n, _, _ in rows])
    worst = max([abs(p - o) for _, n, p, o in rows if n >= 100] or [0])
    return {"pairs": int(len(pred)), "mean_gap": round(float((gaps * w).sum() / w.sum()), 4), "worst_bin_gap": round(float(worst), 4),
            "brier": round(float(((pred - obs) ** 2).mean()), 4), "brier_flat_per_level": round(float(((flat - obs) ** 2).mean()), 4),
            "bins": [{"bin": k, "n": n, "stated": round(p, 3), "happened": round(o, 3)} for k, n, p, o in rows]}


def main():
    out = {}
    print(f"{'market':8s} {'reads':>6s} {'gap':>6s} {'worst':>6s} {'brier':>6s} {'flat':>6s}  ladder?")
    for m in H.MARKETS:
        z = reach_cols(frame(load(m), SHIFT[m]))
        first = z[z.fb != z.groupby("day").fb.shift(1)]          # first candle of each sixth
        tr, te = first[~first.test], first[first.test]
        res = judge(te, ladder(tr))
        ok = res["mean_gap"] <= 0.05 and res["worst_bin_gap"] <= 0.10
        full = ladder(first)
        out[m] = {"held_out": res, "include": bool(ok), "steps_adr": list(STEPS),
                  "table": {c: [round(float(v), 3) for v in full[c].values] for c in full.columns if c != "n"},
                  "cells_under_30": int((full.n < 30).sum())}
        print(f"{m:8s} {len(te):6d} {res['mean_gap']:6.3f} {res['worst_bin_gap']:6.3f} {res['brier']:6.3f} {res['brier_flat_per_level']:6.3f}  {'yes' if ok else 'no'}")
    with open(os.path.join(ROOT, "research", "desk_reach_ladder.json"), "w") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
