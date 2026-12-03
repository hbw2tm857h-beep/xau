"""Round 46: guardrails for the live gold strategies (3 Dec 2026). None of this
looks for edge; it protects the edge the live rules have.

Part A, baselines (not tests). From the backtest replay of both live gold
strategies (trend and inside-day, signals.CONFIG, 2008-26), a Monte Carlo of
10,000 resampled sequences gives, per strategy, the drawdown in R and the
losing streak to expect over the next 50 and 100 trades. The R lists are saved
to data/guardrails.json for guardrails.py, which checks the live record against
them every hour. The file holds R values only, no prices.

Part B, one decision analysis (pre-registered here, counted as one hypothesis:
hypotheses_tested 1,632 to 1,633). The same-direction cap: while a gold trade is
open in one direction, a new gold signal in the same direction is not taken
(whichever strategy it comes from). Both strategies' trades are put on one
account in risk units (inside-day at signals.CONFIG["inside_day_risk_mult"]).
The cap is worth proposing if it lowers the worst drawdown by at least 20% and
costs no more than 10% of total R, on 2008-26 and in each of 2008-15, 2016-24
and 2025-26. Either way it goes to Bradley as a decision; it changes no alert.
"""
import json
import os
import random
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path[:0] = [HERE, ROOT]
import similar_setups as SS  # noqa: E402
import signals as S  # noqa: E402

UTC = timezone.utc
OUT = os.path.join(ROOT, "data", "guardrails.json")
PERIODS = [("2008-26", 2008, 2030), ("2008-15", 2008, 2016), ("2016-24", 2016, 2025), ("2025-26", 2025, 2030)]


def max_dd(rs):
    peak = cur = dd = 0.0
    for r in rs:
        cur += r
        peak = max(peak, cur)
        dd = max(dd, peak - cur)
    return dd


def max_streak(rs):
    best = run = 0
    for r in rs:
        run = run + 1 if r < 0 else 0
        best = max(best, run)
    return best


def monte_carlo(rs, n, sims=10_000, seed=11):
    rnd = random.Random(seed)
    dds, sts = [], []
    for _ in range(sims):
        s = [rnd.choice(rs) for _ in range(n)]
        dds.append(max_dd(s))
        sts.append(max_streak(s))
    dds.sort(); sts.sort()
    q = lambda a, p: a[int(p * (len(a) - 1))]
    return {"dd_median": round(q(dds, 0.5), 2), "dd_95": round(q(dds, 0.95), 2), "dd_99": round(q(dds, 0.99), 2),
            "streak_median": q(sts, 0.5), "streak_95": q(sts, 0.95), "streak_99": q(sts, 0.99)}


def account(trades, cap, mult):
    """Trades on one account in risk units, in entry order; with `cap`, a trade is
    skipped while another gold trade is open in the same direction."""
    taken, open_ = [], []
    for t in sorted(trades, key=lambda x: x["entry_time"]):
        open_ = [o for o in open_ if o["exit_time"] > t["entry_time"]]
        if cap and any(o["dir"] == t["dir"] for o in open_):
            continue
        open_.append(t)
        taken.append(t)
    return [(t, t["r"] * (mult if t.get("strategy") == "inside_day" else 1.0)) for t in taken]


def main():
    cfg = S.CONFIG
    bars = S.closed_h1(S.load_history(cfg), datetime.now(UTC))
    j = [x for x in SS.replay(cfg, bars) if x.get("entry_time") and x.get("exit_time")]
    for x in j:
        x.setdefault("strategy", "trend")
    out = {"made": datetime.now(UTC).isoformat(), "source": "research/round46_guardrails.py", "strategies": {}}
    print("Part A: what to expect (Monte Carlo of the backtest trades)")
    for name in ("trend", "inside_day"):
        rs = [x["r"] for x in j if x["strategy"] == name]
        mc = {n: monte_carlo(rs, n) for n in (50, 100)}
        out["strategies"][name] = {"r": rs, "avg": round(sum(rs) / len(rs), 3), "n": len(rs), "mc": mc}
        print(f"  {name}: {len(rs)} trades, avg {sum(rs) / len(rs):+.3f}R | next 50: drawdown median {mc[50]['dd_median']}R, "
              f"95% {mc[50]['dd_95']}R, losing streak 95% {mc[50]['streak_95']} | next 100: drawdown 95% {mc[100]['dd_95']}R")
    with open(OUT, "w") as f:
        json.dump(out, f, separators=(",", ":"))

    mult = cfg["inside_day_risk_mult"]
    print(f"\nPart B: the same-direction cap (inside-day at {mult}x risk)")
    rows, ok_all = [], True
    for pn, y0, y1 in PERIODS:
        sub = [x for x in j if y0 <= int(x["entry_time"][:4]) < y1]
        a, b = account(sub, False, mult), account(sub, True, mult)
        ra, rb = [r for _, r in a], [r for _, r in b]
        overlap = len(a) - len(b)
        dd_cut = 1 - max_dd(rb) / max_dd(ra) if max_dd(ra) else 0.0
        cost = 1 - sum(rb) / sum(ra) if sum(ra) else 0.0
        ok = dd_cut >= 0.20 and cost <= 0.10
        ok_all &= ok
        rows.append({"period": pn, "trades": len(a), "skipped": overlap, "total_r": round(sum(ra), 1),
                     "total_r_cap": round(sum(rb), 1), "max_dd": round(max_dd(ra), 1), "max_dd_cap": round(max_dd(rb), 1),
                     "dd_cut": round(dd_cut, 3), "r_cost": round(cost, 3), "meets_bar": ok})
        print(f"  {pn}: {len(a)} trades, cap skips {overlap} | total {sum(ra):+.1f}R vs {sum(rb):+.1f}R ({-cost:+.1%}) | "
              f"worst drawdown {max_dd(ra):.1f}R vs {max_dd(rb):.1f}R ({-dd_cut:+.1%}) | {'meets' if ok else 'misses'} the bar")
    print(f"\nThe cap {'meets' if ok_all else 'does not meet'} the bar in every period.")
    with open(os.path.join(HERE, "round46_results.json"), "w") as f:
        json.dump({"part_a": {k: {x: v for x, v in s.items() if x != "r"} for k, s in out["strategies"].items()},
                   "part_b": rows, "cap_meets_bar": ok_all}, f, indent=1)


if __name__ == "__main__":
    main()
