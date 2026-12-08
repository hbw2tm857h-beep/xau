"""Today's reach, one table per market (8 Dec 2026).

Bradley noticed that most reach calls say the same percentage (often 79%) whatever chart he
opens. The reason: every market reads one table built from gold and bitcoin, and a call can
only come from 29 of its 90 cells. This builds the table from each market's own hourly
history and judges it the way desk_reach_lock.py judged the shared one.

Rule (unchanged): read the table on the first candle of each sixth of the day from the second
sixth on; call the first time the likelier side's chance of a new high (low) is at least 60%
and at least 40 points ahead of the other side's; freeze the side, the median stop and the 80%
cap until the day ends.

Judged on the last 30% of each market's days, with the table built on the first 70%. A market
gets its own table in the desk if, before looking (pre-stated here):
  * at least 150 held-out days;
  * a call on at least 30% of held-out days;
  * the called side broke at least as often as stated, minus 3 points;
  * the 80% cap held at least 75% of the time.
Markets that fail show "no table for this market" instead of borrowing another's numbers.
For comparison, the shared gold + bitcoin table is scored on the same held-out days.

The day rolls at 22:00 UTC (the desk's day for metals, FX and index CFDs), and at 00:00 UTC
for bitcoin and ether, as in the original research.

Writes research/desk_reach_markets.json (tables built on all days, for the desk) and prints
the held-out scores. Run: PYTHONPATH=. python research/desk_reach_markets.py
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

KEYS = ["fb", "ub", "pb"]
FULL = pd.MultiIndex.from_product([range(6), range(6), range(3)], names=KEYS)
SHIFT = {m: (0 if m in ("BTCUSD", "ETHUSD") else 2) for m in H.MARKETS}


def load(m):
    df = H._read(H.FILES[m]).reset_index()
    return df[["t", "open", "high", "low", "close"]]


def table(z):
    t = z.groupby(KEYS).agg(p_up=("up_in", "mean"), p_dn=("dn_in", "mean"),
                            u80=("rem_up", lambda x: x.quantile(0.8)), d80=("rem_dn", lambda x: x.quantile(0.8)),
                            n=("up_in", "size"))
    up, dn = z[z.rem_up > 0], z[z.rem_dn > 0]
    t = t.join(up.groupby(KEYS).rem_up.median().rename("u50")).join(dn.groupby(KEYS).rem_dn.median().rename("d50"))
    t = t.reindex(FULL)
    # cells never seen: no call (both chances 0.5) and the table's median distances
    return t.fillna({"p_up": 0.5, "p_dn": 0.5, "u80": t.u80.median(), "d80": t.d80.median(),
                     "u50": t.u50.median(), "d50": t.d50.median(), "n": 0})


def score(te, t):
    te = te.join(t[["p_up", "p_dn", "u80", "d80"]], on=KEYS).copy()
    te["pu"], te["pd"] = 1 - te.p_up, 1 - te.p_dn
    te["side"] = np.where(te.pu >= te.pd, 1, -1)
    te["p"] = np.where(te.side == 1, te.pu, te.pd)
    te["q"] = np.where(te.side == 1, te.pd, te.pu)
    first = te[(te.fb != te.groupby("day").fb.shift(1)) & (te.fb >= 1)]
    c = first[(first.p >= 0.6) & (first.p - first.q >= 0.4)].groupby("day").head(1)
    ndays = te.day.nunique()
    if len(c) == 0:
        return {"days": ndays, "called": 0.0}
    hit = np.where(c.side == 1, c.up_in == 0, c.dn_in == 0)
    oth = np.where(c.side == 1, c.dn_in == 0, c.up_in == 0)
    cap = np.where(c.side == 1, c.rem_up <= c.u80, c.rem_dn <= c.d80)
    vals = np.round(c.p * 100).astype(int)
    return {"days": ndays, "called": round(len(c) / ndays, 3), "broke": round(float(hit.mean()), 3),
            "stated": round(float(c.p.mean()), 3), "other_broke": round(float(oth.mean()), 3),
            "cap_held": round(float(cap.mean()), 3), "distinct_pct": int(vals.nunique()),
            "most_common_pct": int(vals.mode().iloc[0]), "most_common_share": round(float((vals == vals.mode().iloc[0]).mean()), 3)}


def main():
    Z = {m: frame(load(m), SHIFT[m]) for m in H.MARKETS}
    shared_tr = pd.concat([Z["XAUUSD"][~Z["XAUUSD"].test], Z["BTCUSD"][~Z["BTCUSD"].test]])
    shared = table(shared_tr)
    out = {}
    print(f"{'market':8s} {'days':>5s} {'called':>6s} {'broke':>6s} {'stated':>6s} {'other':>6s} {'cap':>5s} {'#pct':>4s} {'top%':>9s}  shared table: broke/stated   own table?")
    for m in H.MARKETS:
        z = Z[m]
        own = score(z[z.test], table(z[~z.test]))
        sh = score(z[z.test], shared)
        ok = (own["days"] >= 150 and own["called"] >= 0.30 and own["broke"] >= own["stated"] - 0.03 and own["cap_held"] >= 0.75)
        full = table(z)
        out[m] = {"held_out_own": own, "held_out_shared": sh, "include": bool(ok),
                  "table": {c: [round(float(v), 3) for v in full[c].values] for c in ("p_up", "p_dn", "u80", "d80", "u50", "d50")},
                  "cells_under_30_days": int((full.n < 30).sum())}
        print(f"{m:8s} {own['days']:5d} {own['called']:6.0%} {own.get('broke', 0):6.1%} {own.get('stated', 0):6.1%} "
              f"{own.get('other_broke', 0):6.1%} {own.get('cap_held', 0):5.0%} {own.get('distinct_pct', 0):4d} "
              f"{own.get('most_common_pct', 0):3d}%/{own.get('most_common_share', 0):4.0%}  "
              f"{sh.get('broke', 0):6.1%}/{sh.get('stated', 0):6.1%} called {sh.get('called', 0):4.0%}   {'yes' if ok else 'no'}")
    with open(os.path.join(ROOT, "research", "desk_reach_markets.json"), "w") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
