"""Round 49 (research/SRSMC_V2.md): round 43's setups and round 44's filters on
the improved indicators (srsmc_v2.py).

    python research/round49_improved.py      # writes round49_results.json
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path[:0] = [HERE, ROOT]
import ict_lab as L  # noqa: E402
import round37_new_inputs as R37  # noqa: E402
import round44_structure_filters as R44  # noqa: E402
import signals as S  # noqa: E402
import srsmc_lab as SR  # noqa: E402
import srsmc_round as R43  # noqa: E402
import srsmc_v2 as V  # noqa: E402

UTC = timezone.utc


def part_a():
    out = {}
    with open(os.path.join(HERE, "srsmc_results.json")) as f:
        orig = json.load(f)["frames"]
    for tf, rule in R43.FRAMES.items():
        B = L.load_m15() if tf == "m15" else SR.load_h1()
        F = V.Frame2(B)
        rows = {}
        for fam, name, build, ex in SR.variants():
            tr = L.simulate(F.C, build(F), ex, flat=False, min_risk=SR.BUF)
            rows[name] = {"family": fam, "search": R43.stats([t for t in tr if t["t"] < R43.SEARCH_END]), "_t": tr}
        picks = {}
        for fam in R43.FAMILIES:
            ok = [(r["search"]["avg_r"], k) for k, r in rows.items() if r["family"] == fam and r["search"]["n"] >= rule["min_search"]]
            if not ok:
                picks[fam] = {"pick": None}
                print(tf, fam, "no variant with enough trades")
                continue
            _, k = max(ok)
            ho = [t for t in rows[k]["_t"] if t["t"] >= R43.SEARCH_END]
            a, b = [t for t in ho if t["t"] < R43.HALF], [t for t in ho if t["t"] >= R43.HALF]
            hs, sa, sb = R43.stats(ho), R43.stats(a), R43.stats(b)
            passed = bool(hs["n"] >= rule["min_hold"] and hs["avg_r"] > 0 and hs["p"] < R43.ALPHA and sa["avg_r"] > 0 and sb["avg_r"] > 0)
            o = orig[tf]["picks"].get(fam, {})
            picks[fam] = {"pick": k, "search": rows[k]["search"], "holdout": hs, "2019-22": sa, "2023-26": sb, "pass": passed,
                          "original": {"pick": o.get("pick"), "holdout": o.get("holdout")}}
            print(f"{tf} {fam}: {k} | hold-out {hs['avg_r']:+.3f}R ({hs['n']}), p={hs['p']:.3g} | 2019-22 {sa['avg_r']:+.3f} | "
                  f"2023-26 {sb['avg_r']:+.3f} | {'PASS' if passed else 'fail'} | original {o.get('holdout', {}).get('avg_r')}", flush=True)
        out[tf] = {"variants": {k: {x: v for x, v in r.items() if x != "_t"} for k, r in rows.items()}, "picks": picks}
    return out


def indicators_v2(bars):
    B = {"t": [b["t"] for b in bars], **{k: np.array([b[k] for b in bars]) for k in ("o", "h", "l", "c")}}
    idx = {b["t"] + timedelta(hours=1): i for i, b in enumerate(bars)}
    return V.sr_channels_v2(B), V.smc_v2(B), idx


def part_b():
    cfg = S.CONFIG
    bars = S.closed_h1(S.load_history(cfg), datetime.now(UTC))
    old_bars = R37.load_csv_bars(os.path.join(R37.DATA, "xauusd_h1_2003_2007.csv.gz"))
    _, new = R37.trend_trades(cfg, bars, R37.D(2008), R37.D(2030))
    _, old = R37.trend_trades(cfg, old_bars, *R37.OLD[1:])
    for trades, bb in ((new, bars), (old, old_bars)):
        sr, smc, idx = indicators_v2(bb)
        R44.tag(trades, sr, smc, idx, cfg)
    trades = [t for t in new + old if t["i"] is not None]
    alpha = R37.ALPHA
    R37.ALPHA = 0.05 / 4           # four tests (round 44 had five)
    rows = [R37.split_test("R1 a channel stands between entry and target", R37.grouped(trades, lambda t: t["blocked"])),
            R37.split_test("R2 entry at a channel on its own side", R37.grouped(trades, lambda t: t["at_level"])),
            R37.split_test("R3 hourly SMC structure agrees", R37.grouped(trades, lambda t: t["agree"])),
            R37.split_test("R4 CHoCH in the trade's direction in the last 12 candles", R37.grouped(trades, lambda t: t["fresh"]))]
    R37.ALPHA = alpha
    return {"trades_2008_26": len(new), "trades_2004_07": len(old), "tests": rows}


def main():
    print("Part A: round 43's setups on the improved indicators")
    a = part_a()
    print("\nPart B: round 44's filters on the improved indicators")
    b = part_b()
    with open(os.path.join(HERE, "round49_results.json"), "w") as f:
        json.dump({"part_a": a, "part_b": b}, f, indent=1, default=str)


if __name__ == "__main__":
    main()
