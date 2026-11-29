"""Checks for factory_live.py (the live tracker for the factory's nursery candidates).

1. Replay check. For each candidate, the trades the tracker finds when it is
   given only the last 450 days of the research data must equal the trades the
   research harness finds on the full history from 2008, for every trade whose
   entry falls after the tracker's filters are warm. The data ends at its last
   candle, so this also exercises the rule that open trades are held back.
2. Live replay. The tracker is run as the workflow would run it, every 4 hours
   over the last 60 days of the data, each time seeing only the candles closed
   by then. The trades it journals must be exactly the full-history trades that
   closed in those 60 days: none missing, none extra, none changed.
3. Expected figures. Each candidate's 2020-26 trade count, average R and win
   rate at the costs it is tracked at, for nursery.json.
"""
import os
import sys
from datetime import datetime, timedelta

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import factory as F  # noqa: E402
import factory_live as L  # noqa: E402


def rows_of(m):
    return [(m.ts[k], m.O[k], m.H[k], m.L[k], m.C[k]) for k in range(m.n)]


def main():
    ok_all = True
    for name, (_inst, spec, mult) in L.CANDIDATES.items():
        full = F.Market(spec["market"])
        trades = L.settled_trades(full, spec, mult)
        cut = [t for t in trades if t["t"].timestamp() >= F.BUILD_END]
        r = np.array([t["r"] for t in cut])
        print(f"{name}: 2020-26 {len(r)} trades, {r.mean():+.3f}R, {100 * (r > 0).mean():.0f}% winners")

        rows = rows_of(full)
        end = rows[-1][0]
        start = end - timedelta(days=L.HISTORY_DAYS)
        window = L.market(spec["market"], [x for x in rows if x[0] >= start])
        got = L.settled_trades(window, spec, mult)
        warm = window.ts[int(np.argmax(window.dfeat["ok"][window.cday.clip(0)] & (window.cday >= 0)))]
        ref = [t for t in trades if t["t"] > warm]
        got = [t for t in got if t["t"] > warm]
        key = lambda t: (t["t"], t["t_exit"], t["d"], round(t["entry"], 6), round(t["exit"], 6), round(t["r"], 6))
        same = [key(t) for t in ref] == [key(t) for t in got]
        ok_all &= same
        print(f"  replay from {start:%Y-%m-%d}, warm from {warm:%Y-%m-%d}: {len(got)} trades, "
              f"{'identical to the full-history run' if same else 'DIFFERENT'}")
        if not same:
            print("   full:", [key(t) for t in ref][-5:])
            print("   live:", [key(t) for t in got][-5:])
        # live replay
        recent = [x for x in rows if x[0] >= start]
        t0 = end - timedelta(days=60)
        slot, journal, step, start_mark = {}, [], t0, None
        while step <= end + timedelta(hours=1):
            seen = [x for x in recent if x[0] + timedelta(hours=1) <= step]
            L.journal_new(slot, journal, L.settled_trades(L.market(spec["market"], seen), spec, mult), name, step)
            start_mark = start_mark or slot["last_exit"]   # the first run only sets this starting point
            step += timedelta(hours=4)
        want = [t for t in L.settled_trades(full, spec, mult) if t["t_exit"].isoformat() > start_mark]
        jkey = lambda j: (j["sig_time"], j["exit_time"], j["dir"], round(j["r"], 3))
        tkey = lambda t: (t["t"].isoformat(), t["t_exit"].isoformat(), t["d"], round(t["r"], 3))
        live_ok = [jkey(j) for j in journal] == [tkey(t) for t in want]
        ok_all &= live_ok
        print(f"  live replay every 4 hours over 60 days: {len(journal)} journalled, {len(want)} closed in the full run, "
              f"{'identical' if live_ok else 'DIFFERENT'}")
        if not live_ok:
            print("   journal:", [jkey(j) for j in journal])
            print("   full:   ", [tkey(t) for t in want])
    print("all identical" if ok_all else "MISMATCH")
    return ok_all


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
