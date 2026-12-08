"""The sealed gate (research/lab/PROTOCOL.md). Collects CANDIDATES from every
research/lab/agents/*.py, checks each for look-ahead, and judges it on the sealed years
2023 - Nov 2026, once. Writes research/lab/gate_results.json and prints a table.

Run only at the end of the search: python research/lab/gate.py
"""
import glob
import importlib.util
import json
import math
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from engine.lab import harness as H  # noqa: E402


def candidates():
    out = []
    for path in sorted(glob.glob(os.path.join(ROOT, "research", "lab", "agents", "*.py"))):
        spec = importlib.util.spec_from_file_location(os.path.basename(path)[:-3], path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for c in getattr(mod, "CANDIDATES", []):
            out.append({**c, "agent": os.path.basename(path)[:-3]})
    return out


def run():
    C = candidates()
    K = max(1, len(C))
    n_tested = sum(1 for _ in open(H.LEDGER)) if os.path.exists(H.LEDGER) else 0
    rows = []
    for c in C:
        full = H.build(c["market"], c["tf"])
        cut = full[full.index < H.SEALED_START]
        s_full = np.nan_to_num(np.asarray(c["signal"](full.copy()), dtype=float))
        s_cut = np.nan_to_num(np.asarray(c["signal"](cut.copy()), dtype=float))
        causal = bool(np.array_equal(s_full[:len(cut)], s_cut))
        kw = dict(c.get("exit", {}))
        stop_fn = kw.pop("stop_level_fn", None)
        res = {"agent": c["agent"], "name": c["name"], "market": c["market"], "tf": c["tf"], "causal": causal}
        for mult in (1.0, 1.5):
            cost0 = H.COST[c["market"]]
            H.COST[c["market"]] = cost0 * mult
            T = H.simulate(full, s_full, c["market"], stop_level=stop_fn(full) if stop_fn else None, **kw)
            H.COST[c["market"]] = cost0
            S = T[T.t >= H.SEALED_START]
            r = S.r.to_numpy()
            key = "sealed" if mult == 1.0 else "sealed_cost15"
            if len(r) >= 2 and r.std(ddof=1) > 0:
                t = r.mean() / (r.std(ddof=1) / math.sqrt(len(r)))
                p = 0.5 * math.erfc(t / math.sqrt(2))
            else:
                t, p = None, None
            res[key] = {"n": int(len(r)), "avg": round(float(r.mean()), 4) if len(r) else None, "t": t, "p": p,
                        "avg_2023_24": round(float(S[S.t < pd.Timestamp("2025-01-01")].r.mean()), 4) if len(S) else None,
                        "avg_2025_26": round(float(S[S.t >= pd.Timestamp("2025-01-01")].r.mean()), 4) if len(S) else None}
        s1, s15 = res["sealed"], res["sealed_cost15"]
        res["pass"] = bool(causal and s1["n"] >= 40 and (s1["avg"] or 0) > 0 and s1["p"] is not None and s1["p"] < 0.05 / K
                           and (s1["avg_2023_24"] or 0) > 0 and (s1["avg_2025_26"] or 0) > 0 and (s15["avg"] or 0) > 0)
        rows.append(res)
        print(f"{res['agent']:14s} {res['name'][:38]:38s} {c['market']:7s} {c['tf']} causal={causal} sealed n={s1['n']} "
              f"avg={s1['avg']} p={s1['p'] if s1['p'] is None else round(s1['p'], 5)} 23-24={s1['avg_2023_24']} 25-26={s1['avg_2025_26']} "
              f"1.5x={s15['avg']} {'PASS' if res['pass'] else ''}", flush=True)
    out = {"candidates": K, "ideas_in_ledger": n_tested, "bar_p": 0.05 / K, "results": rows}
    with open(os.path.join(ROOT, "research", "lab", "gate_results.json"), "w") as f:
        json.dump(out, f, indent=1, default=str)
    print(f"\n{sum(r['pass'] for r in rows)} of {K} candidates passed; {n_tested} ideas tested in the ledger; bar p < {0.05 / K:.5f}")
    return out


if __name__ == "__main__":
    run()
