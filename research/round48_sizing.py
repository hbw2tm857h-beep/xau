"""Round 48: how much risk each gold stream should carry (pre-registered 3 Dec
2026, before any combination was run).

Entry, exits and fills are as good as the history shows (rounds 2, 24, 44, 45,
47). What is left is how the edges are combined. Three gold streams have a
positive tested edge: the trend setups (live, full risk), the inside-day setups
(live, half risk, CONFIG["inside_day_risk_mult"]) and the 4-hour trigger
(round 9 E2, a silent candidate). Their trades overlap in time and agree in
direction more often than not, so more risk is not free: the question is which
mix gives the most return for the drawdown it brings.

Trades: the live code's replay of all three on the 2008-26 history
(signals.step, ib_step and h4_step, signals.CONFIG), each in its own R. A mix
sizes trend at 1, inside-day at I and the 4-hour trigger at H, with I and H in
{0, 0.25, 0.5, 0.75, 1}: 25 mixes. Results are on one account in risk units, in
exit order: total R, the worst drawdown from a peak, and their ratio (MAR).

Search 2008-18: the mix with the highest MAR. Hold-out 2019-26, used once: the
pick is proposed if it beats today's mix (I 0.5, H 0) on MAR and on total R over
2019-26, and on MAR in each of 2019-22 and 2023-26. Reported beside it: each
stream's monthly correlation with the others, and the most risk open at once.
hypotheses_tested rises by 25, from 1,637 to 1,662. A pass goes to Bradley as a
decision; nothing changes the live sizing without it. Research only.
"""
import json
import os
import statistics as st
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path[:0] = [HERE, ROOT]
import signals as S  # noqa: E402

UTC = timezone.utc
GRID = [0, 0.25, 0.5, 0.75, 1.0]
CLOSE = ("exit", "stop", "target", "ib_stop", "ib_close", "h4_stop", "h4_target")
NOW = (0.5, 0.0)


def replay(cfg, bars):
    F = S.Features(bars, cfg)
    st_, journal = {}, []
    for i in range(len(bars)):
        if not F.warm(i):
            continue
        for e in S.step(F, i, st_, cfg) + S.ib_step(F, i, st_, cfg) + S.h4_step(F, i, st_, cfg):
            if e["type"] in CLOSE:
                S.journal_add(journal, e)
    return [j for j in journal if j.get("entry_time")]


def account(trades, w):
    ts = sorted(trades, key=lambda t: t["exit_time"])
    peak = cur = dd = 0.0
    for t in ts:
        cur += t["r"] * w[t["strategy"]]
        peak = max(peak, cur)
        dd = max(dd, peak - cur)
    return cur, dd, (cur / dd if dd else float("inf"))


def max_open_risk(trades, w):
    ev = []
    for t in trades:
        ev += [(t["entry_time"], w[t["strategy"]]), (t["exit_time"], -w[t["strategy"]])]
    cur = best = 0.0
    for _, x in sorted(ev, key=lambda e: (e[0], e[1])):
        cur += x
        best = max(best, cur)
    return best


def monthly(trades, name):
    out = {}
    for t in trades:
        if t["strategy"] == name:
            out[t["exit_time"][:7]] = out.get(t["exit_time"][:7], 0.0) + t["r"]
    return out


def corr(a, b):
    ks = sorted(set(a) | set(b))
    x, y = [a.get(k, 0.0) for k in ks], [b.get(k, 0.0) for k in ks]
    return st.correlation(x, y) if len(ks) > 2 else float("nan")


def main():
    cfg = S.CONFIG
    bars = S.closed_h1(S.load_history(cfg), datetime.now(UTC))
    trades = replay(cfg, bars)
    names = ("trend", "inside_day", "h4_trend")
    for n in names:
        rs = [t["r"] for t in trades if t["strategy"] == n]
        print(f"{n}: {len(rs)} trades, {st.mean(rs):+.3f}R a trade")
    mo = {n: monthly(trades, n) for n in names}
    cors = {f"{a}~{b}": round(corr(mo[a], mo[b]), 3) for i, a in enumerate(names) for b in names[i + 1:]}
    print("monthly correlation:", cors)
    yr = lambda t: int(t["exit_time"][:4])
    search = [t for t in trades if 2008 <= yr(t) <= 2018]
    hold = [t for t in trades if yr(t) >= 2019]
    h1, h2 = [t for t in hold if yr(t) <= 2022], [t for t in hold if yr(t) >= 2023]
    rows = []
    for I in GRID:
        for H in GRID:
            w = {"trend": 1.0, "inside_day": I, "h4_trend": H}
            tot, dd, mar = account(search, w)
            rows.append({"I": I, "H": H, "total": round(tot, 1), "dd": round(dd, 1), "mar": round(mar, 2)})
    pick = max(rows, key=lambda r: r["mar"])
    print("search 2008-18, best five by MAR:")
    for r in sorted(rows, key=lambda r: -r["mar"])[:5]:
        print(f"   I {r['I']}, H {r['H']}: {r['total']:+.1f}R, worst drawdown {r['dd']}R, MAR {r['mar']}")
    now_row = next(r for r in rows if (r["I"], r["H"]) == NOW)
    print(f"   today's mix (I 0.5, H 0): {now_row['total']:+.1f}R, drawdown {now_row['dd']}R, MAR {now_row['mar']}")
    out = {"correlation": cors, "search": rows, "pick": pick}
    wp = {"trend": 1.0, "inside_day": pick["I"], "h4_trend": pick["H"]}
    wn = {"trend": 1.0, "inside_day": NOW[0], "h4_trend": NOW[1]}
    res = {}
    for label, sub in (("2019-26", hold), ("2019-22", h1), ("2023-26", h2)):
        res[label] = {"pick": account(sub, wp), "now": account(sub, wn)}
    ok = (res["2019-26"]["pick"][2] > res["2019-26"]["now"][2] and res["2019-26"]["pick"][0] > res["2019-26"]["now"][0]
          and all(res[k]["pick"][2] > res[k]["now"][2] for k in ("2019-22", "2023-26")))
    if (pick["I"], pick["H"]) == NOW:
        ok = False
    print(f"hold-out, pick I {pick['I']}, H {pick['H']} vs today's I 0.5, H 0:")
    for k, v in res.items():
        p, n = v["pick"], v["now"]
        print(f"   {k}: {p[0]:+.1f}R / drawdown {p[1]:.1f}R / MAR {p[2]:.2f}  vs  {n[0]:+.1f}R / {n[1]:.1f}R / {n[2]:.2f}")
    print(f"most risk open at once: pick {max_open_risk(trades, wp):.2f}, today {max_open_risk(trades, wn):.2f}")
    print("PROPOSE" if ok else "keep today's mix")
    out.update({"holdout": {k: {"pick": [round(x, 2) for x in v["pick"]], "now": [round(x, 2) for x in v["now"]]}
                            for k, v in res.items()},
                "max_open_risk": {"pick": max_open_risk(trades, wp), "now": max_open_risk(trades, wn)},
                "verdict": "propose" if ok else "keep"})
    with open(os.path.join(HERE, "round48_results.json"), "w") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
