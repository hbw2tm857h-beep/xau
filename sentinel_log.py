"""Copies the Sentinel's settled observations and reads (bot/src/reads.js) into
the repo, so its live record is kept with the rest of the research and survives
the Durable Object. Writes data/sentinel/observations.jsonl and reads.jsonl, and
research/sentinel_record.md with each variant's record so far.

Run by .github/workflows/sentinel-log.yml every three hours. Environment:
SENTINEL_ADMIN_KEY (the Worker's ADMIN_KEY).
"""
import json
import os
import statistics as st
import sys
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(ROOT, "data", "sentinel")
URL = os.environ.get("SENTINEL_URL", "https://lumnfx-bot.hvbfmwjzn9.workers.dev/admin/brain/export")
FILES = {"obs": os.path.join(DIR, "observations.jsonl"), "read": os.path.join(DIR, "reads.jsonl"),
         "cost": os.path.join(DIR, "costs.jsonl"), "cross": os.path.join(DIR, "crossings.jsonl"),
         "add": os.path.join(DIR, "shadow_adds.jsonl")}
CURSOR = os.path.join(DIR, "cursor.json")
REPORT = os.path.join(ROOT, "research", "sentinel_record.md")
VARIANTS = ["v1_pullback", "v2_pullback_choch", "v3_retest", "v4_hourly_agrees", "v5_no_level"]
REVIEW_AT = 50


def load(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(x) for x in f if x.strip()]


def main():
    key = os.environ.get("SENTINEL_ADMIN_KEY", "")
    if not key:
        sys.exit("SENTINEL_ADMIN_KEY is missing")
    os.makedirs(DIR, exist_ok=True)
    since = json.load(open(CURSOR))["since"] if os.path.exists(CURSOR) else 0
    added = {k: 0 for k in FILES}
    while True:
        req = urllib.request.Request(f"{URL}?since={since}", headers={"x-admin-key": key, "User-Agent": "xau-sentinel-log"})
        with urllib.request.urlopen(req, timeout=60) as r:
            rows = json.load(r)["rows"]
        if not rows:
            break
        for kind, path in FILES.items():
            have = {x["id"] for x in load(path)}
            new = [x for x in rows if x["kind"] == kind and x["id"] not in have]
            with open(path, "a") as f:
                for x in new:
                    f.write(json.dumps({k: v for k, v in x.items() if k != "u"}, separators=(",", ":")) + "\n")
            added[kind] += len(new)
        since = max(x["u"] for x in rows)
        if len(rows) < 2000:
            break
    with open(CURSOR, "w") as f:
        json.dump({"since": since}, f)
    report()
    print("added " + ", ".join(f"{n} {k}" for k, n in added.items()))


def report():
    reads, obs = load(FILES["read"]), load(FILES["obs"])
    lines = ["# The Sentinel's live record", "",
             f"Updated {datetime.now(timezone.utc):%d %b %Y %H:%M} UTC by `sentinel_log.py`. Rules and the review are fixed in "
             f"`research/SENTINEL.md`. {len(obs)} observations settled. Unproven: nothing here changes the alerts.", "",
             "| Variant | Reads | Won | Average R | Total R |", "|---|---|---|---|---|"]
    for v in VARIANTS:
        rs = [x["R"] for x in reads if x["variant"] == v]
        lines.append(f"| {v} | {len(rs)} | {sum(r > 0 for r in rs)} | "
                     + (f"{st.mean(rs):+.3f} | {sum(rs):+.2f}" if rs else "– | –") + " |")
    days, cross = load(FILES["cost"]), load(FILES["cross"])
    if days:
        tot = {}
        for d in days:
            for k, b in d["buckets"].items():
                t = tot.setdefault(k, {"n": 0, "sum": 0.0, "max": 0.0, "sn": 0, "ssum": 0.0, "smax": 0.0})
                t["n"] += b["n"]; t["sum"] += b["sum"]; t["max"] = max(t["max"], b["max"])
                t["sn"] += b.get("sn", 0); t["ssum"] += b.get("ssum", 0.0); t["smax"] = max(t["smax"], b.get("smax", 0.0))
        lines += ["", f"## Costs ({len(days)} days)", "",
                  "Minute-to-minute moves in gold's spot price, and the bid-ask spread on Swissquote's public "
                  "feed (from 3 Dec 2026; minutes on the gold-api fallback have no spread).", "",
                  "| When (UTC hour) | Minutes | Average jump | Largest | Average spread | Widest |", "|---|---|---|---|---|---|"]
        for k in sorted(tot):
            t = tot[k]
            sp = f"${t['ssum'] / t['sn']:.2f} | ${t['smax']:.2f}" if t["sn"] else "– | –"
            lines.append(f"| {k} | {t['n']} | ${t['sum'] / t['n']:.2f} | ${t['max']:.2f} | {sp} |")
    if cross:
        lines += ["", f"## Level crossings ({len(cross)})", "",
                  "How far past a level the first minute beyond it landed: an upper bound on a stop order's slippage.", "",
                  "| Level | Crossings | Median overshoot | 90th percentile | Near news |", "|---|---|---|---|---|"]
        kinds = sorted({c["level_kind"] for c in cross})
        for k in kinds:
            o = sorted(c["overshoot"] for c in cross if c["level_kind"] == k)
            lines.append(f"| {k} | {len(o)} | ${o[len(o) // 2]:.2f} | ${o[int(0.9 * (len(o) - 1))]:.2f} | "
                         f"{sum(1 for c in cross if c['level_kind'] == k and c['near_news'])} |")
    adds = load(FILES["add"])
    lines += ["", "## Round 47's add at TP1, followed live", "",
              "On each live gold trend trade that reaches TP1, a shadow add of half the position (stop at entry, "
              "target 3R). Backtest: +0.030R a trade on 2008-26, p 0.077, a near miss."]
    if adds:
        rs = [x["R"] for x in adds]
        lines.append(f"\n{len(rs)} adds, {sum(r > 0 for r in rs)} won, {sum(rs):+.2f}R in all, {st.mean(rs):+.3f}R an add.")
    else:
        lines.append("\nNo adds settled yet.")
    n1 = sum(1 for x in reads if x["variant"] == "v1_pullback")
    lines += ["", f"Review at {REVIEW_AT} closed V1 reads ({max(0, REVIEW_AT - n1)} to go)." if n1 < REVIEW_AT
              else "**Review point reached**: judge once, by the rule in research/SENTINEL.md."]
    with open(REPORT, "w") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
