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
FILES = {"obs": os.path.join(DIR, "observations.jsonl"), "read": os.path.join(DIR, "reads.jsonl")}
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
    added = {"obs": 0, "read": 0}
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
    print(f"added {added['obs']} observations and {added['read']} reads")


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
    n1 = sum(1 for x in reads if x["variant"] == "v1_pullback")
    lines += ["", f"Review at {REVIEW_AT} closed V1 reads ({max(0, REVIEW_AT - n1)} to go)." if n1 < REVIEW_AT
              else "**Review point reached**: judge once, by the rule in research/SENTINEL.md."]
    with open(REPORT, "w") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
