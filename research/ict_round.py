"""Round 42: ICT's models on 5-minute gold (pre-registered in research/ICT.md).

Runs every variant of the seven families, picks one variant per family on the
search years (2016-2021), and judges each pick once on 2022-2026. Also reports the
descriptive checks in ICT.md (not counted as tests). Writes
research/ict_results.json and prints the tables.

Usage: python research/ict_round.py
"""
import json
import os
import statistics as st
import sys
from datetime import datetime, timezone

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ict_lab as L  # noqa: E402

UTC = timezone.utc
SEARCH_END = datetime(2022, 1, 1, tzinfo=UTC)
SPLIT = datetime(2024, 1, 1, tzinfo=UTC)
CTX = ["none", "bias", "htf", "pd"]
EXITS = ["ict", "half"]


def variants(C, X):
    v = {}
    for ctx in CTX:
        for amd in (False, True):
            for ex in EXITS:
                v.setdefault("F1 2022 model", []).append(
                    (f"F1 {ctx} amd={'on' if amd else 'off'} {ex}", lambda ctx=ctx, amd=amd: L.fam_model2022(C, ctx, amd), ex))
        for ex in EXITS:
            v.setdefault("F2 silver bullet", []).append((f"F2 {ctx} {ex}", lambda ctx=ctx: L.fam_silver_bullet(C, ctx), ex))
            v.setdefault("F4 unicorn", []).append((f"F4 {ctx} {ex}", lambda ctx=ctx: L.fam_unicorn(C, ctx), ex))
            v.setdefault("F5 SMT", []).append((f"F5 {ctx} {ex}", lambda ctx=ctx: L.fam_smt(C, X, ctx), ex))
            v.setdefault("F6 macros", []).append((f"F6 {ctx} {ex}", lambda ctx=ctx: L.fam_macro(C, ctx), ex))
        for tgt in (False, True):
            v.setdefault("F3 OTE", []).append(
                (f"F3 {ctx} target={'-27%' if tgt else '0%'}", lambda ctx=ctx, tgt=tgt: L.fam_ote(C, ctx, tgt), "own"))
        for opp in (False, True):
            v.setdefault("F7 Judas swing", []).append(
                (f"F7 {ctx} {'asia-target' if opp else 'ict'}", lambda ctx=ctx, opp=opp: L.fam_judas(C, ctx, opp),
                 "own" if opp else "ict"))
    return v


def describe(C):
    """Descriptive checks (ICT.md, 'Not counted as tests')."""
    B, out = C.B, {}
    h, l = B["h"], B["l"]
    # 1. Does the ICT daily bias call the day? Share of biased days whose close is beyond the open in the bias direction,
    #    and share that reach the previous day's high (bull) or low (bear).
    rows = []
    for k in range(2, len(C.days)):
        idx = np.nonzero(C.day == k)[0]
        if len(idx) < 0.7 * 23 * 60 / C.bar_min:
            continue
        b = C.bias[idx[0]]
        if b == 0:
            continue
        up = C.dc[k] > C.do[k]
        reach = C.dh[k] > C.dh[k - 1] if b == 1 else C.dl[k] < C.dl[k - 1]
        rows.append((B["t"][idx[0]], b, up == (b == 1), reach))
    for name, sel in (("2016-21", lambda t: t < SEARCH_END), ("2022-26", lambda t: t >= SEARCH_END)):
        r = [x for x in rows if sel(x[0])]
        out[f"bias_{name}"] = {"days": len(r), "close_agrees": round(sum(x[2] for x in r) / max(1, len(r)), 3),
                               "reaches_level": round(sum(x[3] for x in r) / max(1, len(r)), 3)}
    # base rate: how often any day reaches the previous high, and the previous low
    k_all = [k for k in range(2, len(C.days)) if (C.day == k).sum() >= 0.7 * 23 * 60 / C.bar_min]
    out["base_reach_pdh"] = round(np.mean([C.dh[k] > C.dh[k - 1] for k in k_all]), 3)
    out["base_reach_pdl"] = round(np.mean([C.dl[k] < C.dl[k - 1] for k in k_all]), 3)
    out["base_close_up"] = round(np.mean([C.dc[k] > C.do[k] for k in k_all]), 3)
    # 2. When are the day's high and low made (New York hour, by kill zone)?
    zones = {"Asia 20-00": (20, 24), "London KZ 02-05": (2, 5), "NY KZ 07-10": (7, 10), "other": None}
    cnt = {z: 0 for z in zones}
    total = 0
    for k in k_all:
        idx = np.nonzero(C.day == k)[0]
        for j in (idx[np.argmax(h[idx])], idx[np.argmin(l[idx])]):
            hr = C.hr[j]
            z = next((z for z, w in zones.items() if w and w[0] <= hr < w[1]), "other")
            cnt[z] += 1
            total += 1
    hours = {"Asia 20-00": 4, "London KZ 02-05": 3, "NY KZ 07-10": 3, "other": 13}
    out["extremes_by_zone"] = {z: {"share": round(cnt[z] / total, 3), "share_of_hours": round(hours[z] / 23, 3)}
                               for z in zones}
    # 3. New week opening gap: share of weeks that trade back to the gap's midpoint by Friday
    t, o, c = B["t"], B["o"], B["c"]
    weeks, hit = 0, 0
    i = 1
    while i < C.n:
        if (t[i] - t[i - 1]).total_seconds() > 36 * 3600 and C.dow[i] == 6:
            ce = (c[i - 1] + o[i]) / 2
            if abs(o[i] - c[i - 1]) > 0:
                j = i
                while j < C.n and (t[j] - t[i]).days < 5 and not (l[j] <= ce <= h[j]):
                    j += 1
                weeks += 1
                hit += j < C.n and (t[j] - t[i]).days < 5
        i += 1
    out["nwog_ce_reached_same_week"] = {"weeks": weeks, "share": round(hit / max(1, weeks), 3)}
    return out


def main():
    m15 = sys.argv[1:] == ["--m15"]
    if m15:
        # ICT.md, amendment 2: the five families that work without 5-minute silver or
        # 20-minute windows, on the committed 15-minute gold, same periods and bar
        B = L.load_m15()
        B = {k: [v[i] for i in range(len(B["t"])) if B["t"][i] >= datetime(2015, 1, 1, tzinfo=UTC)]
             if k == "t" else v[np.array([t >= datetime(2015, 1, 1, tzinfo=UTC) for t in B["t"]])] for k, v in B.items()}
        C, X = L.Ctx(B), None
        print(f"{C.n:,} gold 15-minute candles {B['t'][0]:%Y-%m-%d} to {B['t'][-1]:%Y-%m-%d}")
        fams = {k: v for k, v in variants(C, X).items() if not k.startswith(("F5", "F6"))}
    else:
        folder = os.environ.get("ICT_DATA")   # Twelve Data on the runner (ICT.md, amendment 4)
        B = L.load("xauusd", folder)
        C = L.Ctx(B)
        XB = L.load("xagusd", folder)
        X = L.Ctx(XB) if len(XB["t"]) else None
        print(f"{C.n:,} gold 5-minute candles {B['t'][0]:%Y-%m-%d} to {B['t'][-1]:%Y-%m-%d}; "
              f"silver {X.n if X else 0:,}")
        fams = variants(C, X)
        if X is None:   # no silver history: SMT cannot be tested
            fams.pop("F5 SMT")
    alpha = 0.05 / 7
    results, n_var = [], 0
    for fam, vs in fams.items():
        print(f"\n{fam}, search 2016-2021:")
        best, trades = None, {}
        for name, fn, ex in vs:
            n_var += 1
            tr = L.simulate(C, fn(), ex)
            trades[name] = tr
            s = [x for x in tr if x["t"] < SEARCH_END]
            n, m, tt, p = L.summary(s)
            print(f"  {name:34s} n={n:5d} avg {m:+.3f}R t={tt:+.2f}")
            if n >= 150 and (best is None or m > best[1]):
                best = (name, m)
        if best is None:
            print("  no variant with 150+ trades: fail")
            results.append({"family": fam, "verdict": "fail (too few trades)"})
            continue
        h = [x for x in trades[best[0]] if x["t"] >= SEARCH_END]
        n, m, tt, p = L.summary(h)
        a = [x["r"] for x in h if x["t"] < SPLIT]
        b = [x["r"] for x in h if x["t"] >= SPLIT]
        ok = n >= 100 and m > 0 and p < alpha and a and b and st.mean(a) > 0 and st.mean(b) > 0
        yrs = (B["t"][-1] - SEARCH_END).days / 365.25
        win = sum(x["r"] > 0 for x in h) / max(1, n)
        print(f"  HOLD-OUT {best[0]}: n={n} ({n / yrs / 52:.2f}/week) avg {m:+.3f}R win {win:.0%} p={p:.2g} | "
              f"2022-23 {st.mean(a) if a else float('nan'):+.3f} ({len(a)}), 2024-26 {st.mean(b) if b else float('nan'):+.3f} "
              f"({len(b)}) | {'PASS' if ok else 'fail'}")
        results.append({"family": fam, "chosen": best[0], "search_avg": round(best[1], 3), "n": n, "avg": round(m, 3),
                        "win": round(win, 3), "p": float(f"{p:.3g}"), "per_week": round(n / yrs / 52, 2),
                        "h1": round(st.mean(a), 3) if a else None, "h2": round(st.mean(b), 3) if b else None,
                        "verdict": "PASS" if ok else "fail"})
    # Descriptive, not a test: 2022-26 for the plain variant of every family, the one
    # ict_live.py tracks (no context filter, ICT's stop management).
    plain = {}
    for fam, vs in fams.items():
        for name, fn, ex in vs:
            if " none " in name + " " and (ex == "ict" or name.endswith("target=0%")) and "amd=on" not in name:
                h = [x for x in L.simulate(C, fn(), ex) if x["t"] >= SEARCH_END]
                n, m, tt, p = L.summary(h)
                plain[name] = {"n": n, "avg": round(m, 3), "win": round(sum(x["r"] > 0 for x in h) / max(1, n), 3)}
                print(f"  plain {name:30s} 2022-26 n={n:5d} avg {m:+.3f}R")
                break
    d = describe(C)
    d["plain_2022_26"] = plain
    print("\nDescriptive checks:", json.dumps(d, indent=1))
    passed = [r["chosen"] for r in results if r["verdict"] == "PASS"]
    print(f"\n{len(passed)} of {len(results)} families pass; {n_var} variants searched; bar p < {alpha:.4f}")
    json.dump({"families": results, "variants": n_var, "alpha": alpha, "descriptive": d},
              open(os.path.join(HERE, "ict_results_m15.json" if m15 else "ict_results.json"), "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
