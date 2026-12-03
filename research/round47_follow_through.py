"""Round 47: follow-through, cut the trades that don't run and add to the ones
that do (pre-registered 3 Dec 2026, before any of it was run).

Round 45 found the live gold trend trades' edge sits in the trades that run at
once: those whose price came back made -0.12R to -0.36R, those that never did
about +0.65R. Two ways to use that are untested. Round 2's time stops closed
every trade after N candles; these cut only the trades that have not followed
through. Nothing has tested adding to a winner. Because round 45 saw the pattern
on the 2008-26 trades, those are not a clean test of it: the bar below also
requires the sealed 2004-07 trades to agree, and anything that passes is still
only a proposal until the live record agrees. hypotheses_tested rises from
1,633 to 1,637.

Trades: every gold trend trade the live state machine takes
(similar_setups.replay with signals.CONFIG), 2008-26 and the sealed 2004-07, as
rounds 37, 44 and 45. Each is re-run from its fill with the live exits (half at
TP1 = 1R and the stop to entry, the rest at TP2 = 2R), and one rule changed.
Results are in the live trade's R. Cost $0.35 a position, scaled to its size.

  F1 No follow-through, 4 hours. If TP1 has not been hit and the best price since
     the fill is under 0.5R in favour when the 4th hourly candle after the fill
     closes, close the whole trade at that close.
  F2 As F1, at the 8th candle.
  P1 Add at TP1. When TP1 is hit, add half the original position at the TP1
     price, stop at the entry (so it risks 0.5R), target the trade's TP2.
  P2 As P1, but the added half targets 3R and keeps its stop at the entry.

Pass: the paired gain (rule minus live, per trade) has a one-sided
p < 0.05 / 4 on 2008-26 and is positive in each of 2008-15, 2016-24, 2025-26 and
2004-07. A pass goes to Bradley as a proposal; nothing changes the live alerts
without his decision. Research only.
"""
import json
import os
import statistics as st
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path[:0] = [HERE, ROOT]
import round37_new_inputs as R37  # noqa: E402
import signals as S  # noqa: E402

UTC = timezone.utc
ALPHA = 0.05 / 4


def run(bars, tr, cfg, rule=None):
    """The live exits from the fill on candle k, with one rule changed; R of the live risk."""
    k, d, e, stop, r = tr["k"], tr["dir"], tr["entry"], tr["stop"], tr["risk"]
    cost = cfg["cost_per_trade"]
    partial_px, target_px = e + d * cfg["partial_r"] * r, e + d * cfg["target_r"] * r
    frac = cfg["partial_frac"]
    done, booked, best = 0.0, 0.0, 0.0
    main_open, R_main = True, None
    add = None                      # [price, stop, target, size] once added
    R_add = 0.0
    for j in range(k, len(bars)):
        b = bars[j]
        if main_open:
            if b["l"] <= stop if d == 1 else b["h"] >= stop:
                R_main = (booked + (1 - done) * (stop - e) * d - cost) / r
                main_open = False
            elif j > k:
                if not done and (b["h"] >= partial_px if d == 1 else b["l"] <= partial_px):
                    done, booked, stop = frac, frac * (partial_px - e) * d, e
                    if rule in ("P1", "P2") and add is None:
                        add = [partial_px, e, target_px if rule == "P1" else e + d * 3 * r, 0.5, j]
                if b["h"] >= target_px if d == 1 else b["l"] <= target_px:
                    R_main = (booked + (1 - done) * (target_px - e) * d - cost) / r
                    main_open = False
                else:
                    best = max(best, (b["h"] - e) * d if d == 1 else (e - b["l"]))
                    n = j - k
                    if rule in ("F1", "F2") and n == (4 if rule == "F1" else 8) and not done and best < 0.5 * r:
                        R_main = ((b["c"] - e) * d - cost) / r
                        main_open = False
        if add is not None and j > add[4]:
            px, s_, t_, size = add[:4]
            if b["l"] <= s_ if d == 1 else b["h"] >= s_:
                R_add = size * ((s_ - px) * d - cost) / r
                add = "closed"
            elif b["h"] >= t_ if d == 1 else b["l"] <= t_:
                R_add = size * ((t_ - px) * d - cost) / r
                add = "closed"
        if not main_open and (add is None or add == "closed"):
            return R_main + R_add
    return None


def main():
    cfg = S.CONFIG
    bars = S.closed_h1(S.load_history(cfg), datetime.now(UTC))
    old_bars = R37.load_csv_bars(os.path.join(R37.DATA, "xauusd_h1_2003_2007.csv.gz"))
    sets = []
    for bb, (lo, hi) in ((bars, (R37.D(2008), R37.D(2030))), (old_bars, R37.OLD[1:])):
        _, trades = R37.trend_trades(cfg, bb, lo, hi)
        sets.append((bb, trades))
    bad = sum(1 for bb, ts in sets for tr in ts if abs((run(bb, tr, cfg) or 99) - tr["r"]) > 0.002)
    print(f"{len(sets[0][1])} trend trades 2008-26, {len(sets[1][1])} in 2004-07; re-run differs from the live R on {bad}")
    names = [x[0] for x in R37.PERIODS] + [R37.OLD[0]]
    rows = []
    for rule in ("F1", "F2", "P1", "P2"):
        gains, changed = {}, 0
        for bb, ts in sets:
            for tr in ts:
                x = run(bb, tr, cfg, rule)
                if x is None:
                    continue
                g = x - tr["r"]
                gains.setdefault(R37.period_of(tr["t"]), []).append(g)
                changed += abs(g) > 0.002
        allg = [g for pn, _, _ in R37.PERIODS for g in gains.get(pn, [])]
        m, t, p = R37.one_sided(allg)
        ok = m > 0 and p < ALPHA and all(gains.get(pn) and st.mean(gains[pn]) > 0 for pn in names)
        parts = [f"{pn} {st.mean(gains[pn]):+.3f}R ({len(gains[pn])})" if gains.get(pn) else f"{pn} n/a" for pn in names]
        print(f"{rule}: gain {m:+.3f}R a trade on 2008-26, p={p:.2g}, {changed} trades changed | "
              + " | ".join(parts) + f" | {'PASS' if ok else 'fail'}")
        rows.append({"rule": rule, "gain": round(m, 3), "p": f"{p:.2g}", "changed": int(changed),
                     "periods": parts, "verdict": "PASS" if ok else "fail"})
    with open(os.path.join(HERE, "round47_results.json"), "w") as f:
        json.dump({"rerun_mismatch": bad, "tests": rows}, f, indent=1)


if __name__ == "__main__":
    main()
