"""Exploratory supplement to engine round 2 (not part of the pre-registered cells): the same
rules on gold's 15-minute history in the repo (2008-2026), 15-minute and 1-hour charts,
trades managed on 15-minute candles. Same split (last 40% held out), costs and judging."""
import glob
import json
import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))
from engine.features.desk import desk, confluence, resample  # noqa: E402
from engine_confluence import simulate, judge, COST  # noqa: E402

files = sorted(glob.glob(os.path.join(ROOT, "data", "xauusd_m15_20*.csv.gz")))
m15 = pd.concat(pd.read_csv(f, parse_dates=["time_utc"]) for f in files).drop_duplicates("time_utc").set_index("time_utc").sort_index()
m15 = m15[m15.high > m15.low]
day = resample(m15, "1D", offset="22h")
out = []
for tf, sig in (("15min", m15), ("1h", resample(m15, "1h"))):
    R = desk(sig, tf, day)
    V = confluence(R)
    t0, t1 = sig.index[0], sig.index[-1]
    cut = t0 + (t1 - t0) * 0.6
    mid = cut + (t1 - cut) / 2
    for trig in ("T1", "T2"):
        T = simulate(sig, R, V, m15, pd.Timedelta(tf), trig, COST["XAUUSD"], 60)
        res = {"tf": tf, "trigger": trig, **judge(T, cut, mid, 100)}
        out.append(res)
        print(f"gold {tf} {trig}: hold n={res['n_hold']} avg={res['avg_hold']} gross={res['avg_hold_gross']} rho={res['H1_rho']:.3f} "
              f"| desk7>=6 hold {res['H2']['n_hold']} {res['H2']['avg_hold']} (disc {res['H2']['avg_disc']}) | ext13>=10 hold {res['H3']['n_hold']} {res['H3']['avg_hold']}", flush=True)
        print("   by desk7:", res["by_desk7_hold"], flush=True)
json.dump(out, open(os.path.join(ROOT, "research", "engine_confluence_gold_m15.json"), "w"), indent=1, default=str)
