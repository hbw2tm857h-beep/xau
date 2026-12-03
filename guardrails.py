"""Hourly guardrail on the live gold strategies (research/round46_guardrails.py).

The weekly gate (signals.gate) judges each strategy's average over many trades.
This checks something faster: whether the live record's current drawdown or
losing streak is worse than the backtest makes plausible. From the Monte Carlo
of each strategy's backtest trades (data/guardrails.json), a drawdown or streak
beyond the 95th percentile of the next 50 trades is a warning and beyond the
99th an alarm. Each change of level is posted once to the staff reports
channel; nothing changes the alerts. A warning is a reason to look, not proof
the edge has gone: one in twenty stretches of 50 trades goes that deep anyway.

Run by .github/workflows/signals.yml after each hourly check.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import signals as S  # noqa: E402

LEVELS = ["ok", "warning", "alarm"]


def current(rs):
    """Drawdown from the peak to now, and the losing streak running now, in R."""
    peak = cur = 0.0
    for r in rs:
        cur += r
        peak = max(peak, cur)
    streak = 0
    for r in reversed(rs):
        if r >= 0:
            break
        streak += 1
    return peak - cur, streak


def check(base, journal):
    out = {}
    for name, b in base["strategies"].items():
        rs = [j["r"] for j in journal if j.get("strategy", "trend") == name and not j.get("pre_tracking")]
        dd, streak = current(rs)
        mc = b["mc"]["50"]
        level = 0
        if dd >= mc["dd_95"] or streak >= mc["streak_95"]:
            level = 1
        if dd >= mc["dd_99"] or streak >= mc["streak_99"]:
            level = 2
        out[name] = {"n": len(rs), "dd": round(dd, 2), "streak": streak, "level": LEVELS[level], "mc": mc}
    return out


def message(name, label, now_level, r):
    mc = r["mc"]
    if now_level == "ok":
        return (f":white_check_mark: *{label}* is back inside its normal range: drawdown {r['dd']:.1f}R, "
                f"losing streak {r['streak']}.")
    icon = ":warning:" if now_level == "warning" else ":rotating_light:"
    pct = "95" if now_level == "warning" else "99"
    return (f"{icon} *{label}: guardrail {now_level}.* The live record is {r['dd']:.1f}R below its peak with "
            f"{r['streak']} loss{'es' if r['streak'] != 1 else ''} in a row, over {r['n']} live trades. In the backtest, "
            f"{pct}% of 50-trade stretches stay within {mc['dd_' + pct]}R and {mc['streak_' + pct]} losses in a row. "
            "Worth a look; the weekly gate decides on demotion.")


def post(msgs):
    # as factory_live.post, without its numpy import (the hourly job has none)
    for m in msgs:
        print(m + "\n")
        url = S.discord_url_for(m)
        if url:
            try:
                S.post_discord(url, m)
            except Exception as e:  # noqa: BLE001 - one failed post must not stop the run
                print(f"Discord post failed: {e}", file=sys.stderr)


def main():
    path = os.path.join(ROOT, "data", "guardrails.json")
    if not os.path.exists(path):
        sys.exit("data/guardrails.json is missing: run research/round46_guardrails.py")
    with open(path) as f:
        base = json.load(f)
    for s in base["strategies"].values():
        s["mc"] = {str(k): v for k, v in s["mc"].items()}
    state = S.load_json("state.json", {})
    journal = S.load_json("journal.json", [])
    nursery = S.load_nursery(S.CONFIG)
    gst = state.setdefault("guardrails", {})
    msgs = []
    for name, r in check(base, journal).items():
        prev = gst.get(name, {}).get("level", "ok")
        if r["level"] != prev:
            label = nursery["strategies"].get(name, {}).get("label", name)
            msgs.append(S.Msg(message(name, label, r["level"], r), "reports"))
        gst[name] = {k: r[k] for k in ("n", "dd", "streak", "level")}
        print(f"{name}: {r['n']} live trades, drawdown {r['dd']}R, streak {r['streak']}: {r['level']}")
    S.save_json("state.json", state)
    post(msgs)


if __name__ == "__main__":
    main()
