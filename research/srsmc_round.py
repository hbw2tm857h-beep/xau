"""Round 43 (research/SRSMC.md): Support/Resistance Channels and SMC Structures
on 15-minute and hourly gold. Search 2008-2018, hold-out 2019-2026 used once.

    python research/srsmc_round.py          # writes srsmc_results.json
"""
import json
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ict_lab as L  # noqa: E402
import srsmc_lab as S  # noqa: E402

SEARCH_END = datetime(2019, 1, 1, tzinfo=L.UTC)
HALF = datetime(2023, 1, 1, tzinfo=L.UTC)
FAMILIES = ["S1", "S2", "M1", "M2", "M3", "M4", "C1"]
FRAMES = {"m15": {"min_search": 150, "min_hold": 100}, "h1": {"min_search": 100, "min_hold": 60}}
ALPHA = 0.05 / (len(FAMILIES) * len(FRAMES))


def stats(tr):
    n, m, t, p = L.summary(tr)
    return {"n": n, "avg_r": round(m, 4), "t": round(t, 3), "p": round(p, 5)}


def main():
    out = {"alpha": ALPHA, "frames": {}}
    for tf, rule in FRAMES.items():
        B = L.load_m15() if tf == "m15" else S.load_h1()
        F = S.Frame(B)
        rows = {}
        for fam, name, build, ex in S.variants():
            tr = L.simulate(F.C, build(F), ex, flat=False, min_risk=S.BUF)
            se = [t for t in tr if t["t"] < SEARCH_END]
            rows[name] = {"family": fam, "exit": ex, "search": stats(se), "_trades": tr}
            print(tf, name, rows[name]["search"], flush=True)
        picks = {}
        for fam in FAMILIES:
            ok = [(r["search"]["avg_r"], k) for k, r in rows.items()
                  if r["family"] == fam and r["search"]["n"] >= rule["min_search"]]
            if not ok:
                picks[fam] = {"pick": None}
                continue
            _, k = max(ok)
            tr = rows[k]["_trades"]
            ho = [t for t in tr if t["t"] >= SEARCH_END]
            a = [t for t in ho if t["t"] < HALF]
            b = [t for t in ho if t["t"] >= HALF]
            hs, sa, sb = stats(ho), stats(a), stats(b)
            passed = (hs["n"] >= rule["min_hold"] and hs["avg_r"] > 0 and hs["p"] < ALPHA
                      and sa["avg_r"] > 0 and sb["avg_r"] > 0)
            picks[fam] = {"pick": k, "search": rows[k]["search"], "holdout": hs,
                          "2019-22": sa, "2023-26": sb, "pass": passed}
            print(tf, fam, picks[fam], flush=True)
        out["frames"][tf] = {"variants": {k: {x: v for x, v in r.items() if x != "_trades"} for k, r in rows.items()},
                             "picks": picks}
    with open(os.path.join(HERE, "srsmc_results.json"), "w") as f:
        json.dump(out, f, indent=1, default=str)


if __name__ == "__main__":
    main()
