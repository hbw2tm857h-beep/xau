"""Round 51: early profit-taking on the inside-day breakout (see IB_EXITS.md).

Replays the live inside-day rules with signals.ib_step, then re-runs each
trade's hourly path under five alternative exits.
"""
import csv
import gzip
import json
import math
import os
import statistics as st
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import signals as S  # noqa: E402

UTC = timezone.utc
RULES = ["T1", "T15", "P1", "BE1", "L05"]


def load(path):
    op = gzip.open if path.endswith(".gz") else open
    bars = {}
    with op(path, "rt") as f:
        for r in csv.DictReader(f):
            t = datetime.strptime(r["time_utc"], "%Y-%m-%d %H:%M").replace(tzinfo=UTC)
            o, h, l, c = float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])
            if h - l <= 0 and o == c:
                continue
            bars[t] = {"t": t, "o": o, "h": h, "l": l, "c": c}
    return [bars[k] for k in sorted(bars)]


def trades(h1, cfg):
    """Every inside-day trade the live code takes, with its hourly path."""
    F = S.Features(h1, cfg)
    st_, out, open_ = {}, [], None
    for i in range(1, len(F.h1)):
        for e in S.ib_step(F, i, st_, cfg):
            if e["type"] == "ib_entry":
                open_ = {"i": i, **e["idea"]}
            elif e["type"] in ("ib_stop", "ib_close") and open_:
                open_.update(j=i, exit=e["price"], r=e["r"], how=e["type"])
                out.append(open_)
                open_ = None
    for tr in out:
        tr["path"] = F.h1[tr["i"] + 1:tr["j"] + 1]
        tr["t"] = F.h1[tr["i"]]["t"]
    return out


def replay(tr, rule, cost):
    """R for one trade under an alternative exit."""
    d, e, risk = tr["dir"], tr["entry"], tr["risk"]
    if not risk or tr["how"] == "ib_stop" and not tr["path"]:
        return tr["r"]
    lvl = lambda x: e + d * x * risk          # noqa: E731
    stop, booked, left, touched = tr["stop"], 0.0, 1.0, False
    target = {"T1": 1.0, "T15": 1.5}.get(rule)
    for b in tr["path"]:
        hit_stop = b["l"] <= stop if d == 1 else b["h"] >= stop
        if hit_stop:
            return booked + left * (stop - e) * d / risk - cost / risk
        hi = b["h"] if d == 1 else b["l"]
        fav = (hi - e) * d / risk
        if target and fav >= target:
            return target - cost / risk
        if not touched and fav >= 1.0:
            touched = True
            if rule == "P1":
                booked, left, stop = 0.5, 0.5, e
            elif rule == "BE1":
                stop = e
            elif rule == "L05":
                stop = lvl(0.5)
    return booked + left * (tr["exit"] - e) * d / risk - cost / risk


def pt(diff):
    """One-sided paired t p-value (normal approximation for large n)."""
    n = len(diff)
    if n < 3:
        return float("nan")
    m, sd = st.mean(diff), st.stdev(diff)
    if sd == 0:
        return float("nan")
    z = m / (sd / math.sqrt(n))
    return 0.5 * math.erfc(z / math.sqrt(2))


def table(label, trs, cost, rules=["NOW"] + RULES):
    rows = {}
    for rule in rules:
        rs = [tr["r"] if rule == "NOW" else replay(tr, rule, cost) for tr in trs]
        rows[rule] = rs
    print(f"\n{label}: {len(trs)} trades")
    for rule, rs in rows.items():
        print(f"  {rule:4s} avg {st.mean(rs):+.3f}R  total {sum(rs):+7.1f}R  winners {100 * sum(r > 0 for r in rs) / len(rs):.0f}%")
    return rows


def main():
    res = {}
    # Ether
    cfg = S.market_cfg("eth")
    eth = trades(load(os.path.join(HERE, "..", "data", "markets", "ethusd_h1.csv.gz")), cfg)
    cut = datetime(2023, 1, 1, tzinfo=UTC)
    tr_e, te_e = [t for t in eth if t["t"] < cut], [t for t in eth if t["t"] >= cut]
    a = table("Ether before 2023 (choose)", tr_e, cfg["cost_per_trade"])
    pick = max(RULES, key=lambda k: st.mean(a[k]))
    b = table("Ether 2023-26 (test)", te_e, cfg["cost_per_trade"])
    diff = [x - y for x, y in zip(b[pick], b["NOW"])]
    p = pt(diff)
    ok = st.mean(diff) > 0 and p < 0.05
    print(f"Ether pick {pick}: test difference {st.mean(diff):+.3f}R per trade, p = {p:.3g} -> {'PASS' if ok else 'fail'}")
    res["eth"] = {"pick": pick, "n_train": len(tr_e), "n_test": len(te_e),
                  "train": {k: round(st.mean(v), 4) for k, v in a.items()},
                  "test": {k: round(st.mean(v), 4) for k, v in b.items()},
                  "diff": round(st.mean(diff), 4), "p": p, "pass": ok}

    # Gold
    cfg = S.CONFIG
    gold = trades(S.load_history(cfg), cfg)
    lo, hi = datetime(2008, 1, 1, tzinfo=UTC), datetime(2020, 1, 1, tzinfo=UTC)
    tr_g = [t for t in gold if lo <= t["t"] < hi]
    te_g = [t for t in gold if t["t"] >= hi]
    a = table("Gold 2008-19 (choose)", tr_g, cfg["cost_per_trade"])
    pick = max(RULES, key=lambda k: st.mean(a[k]))
    b = table("Gold 2020-26 (test)", te_g, cfg["cost_per_trade"])
    diff = [x - y for x, y in zip(b[pick], b["NOW"])]
    p = pt(diff)
    sealed = trades(load(os.path.join(HERE, "..", "data", "xauusd_h1_2003_2007.csv.gz")), cfg)
    sealed = [t for t in sealed if t["t"] >= datetime(2004, 1, 1, tzinfo=UTC)]
    c = table("Gold 2004-07 (sealed)", sealed, cfg["cost_per_trade"], ["NOW", pick])
    sd = st.mean(x - y for x, y in zip(c[pick], c["NOW"])) if sealed else float("nan")
    ok = st.mean(diff) > 0 and p < 0.05 and sd > 0
    print(f"Gold pick {pick}: test difference {st.mean(diff):+.3f}R per trade, p = {p:.3g}; "
          f"sealed {sd:+.3f} -> {'PASS' if ok else 'fail'}")
    res["gold"] = {"pick": pick, "n_train": len(tr_g), "n_test": len(te_g), "n_sealed": len(sealed),
                   "train": {k: round(st.mean(v), 4) for k, v in a.items()},
                   "test": {k: round(st.mean(v), 4) for k, v in b.items()},
                   "diff": round(st.mean(diff), 4), "p": p, "sealed_diff": round(sd, 4), "pass": ok}
    with open(os.path.join(HERE, "round51_results.json"), "w") as f:
        json.dump(res, f, indent=2)


if __name__ == "__main__":
    main()
