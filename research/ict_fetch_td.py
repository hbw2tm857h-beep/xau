"""Five-minute gold and silver from Twelve Data, for round 42 (research/ICT.md,
amendment 4).

Dukascopy throttles GitHub's runners so hard that one year of 5-minute candles took
over three hours, so the round's history comes from Twelve Data instead, 5,000
candles a request, paging back from now to 2016. Twelve Data's terms do not allow
redistribution and the repo is public, so the candles are written to a folder that
is never committed (ICT_DATA, default data/ict_td, gitignored); the workflow keeps
it in the Actions cache between runs, runs the round on the runner and commits only
the results. Each run spends only the day's credits above a reserve kept for the
live bot, and the next run carries on from the earliest cached candle.

Usage: TWELVEDATA_API_KEY=... python research/ict_fetch_td.py
"""
import gzip
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
UTC = timezone.utc
OUT = os.environ.get("ICT_DATA") or os.path.join(ROOT, "data", "ict_td")
SYMBOLS = {"xauusd": "XAU/USD", "xagusd": "XAG/USD"}
START = datetime(2015, 1, 1, tzinfo=UTC)
PAUSE = 10   # seconds between requests: the free plan allows 8 a minute, shared with the bot
RESERVE = 300   # daily credits always left for the live bot


def budget(key):
    """Requests this run may make today without touching the bot's reserve."""
    with urllib.request.urlopen("https://api.twelvedata.com/api_usage?apikey=" + key, timeout=60) as r:
        d = json.load(r)
    left = int(d.get("plan_daily_limit", 800)) - int(d.get("daily_usage", 0)) - RESERVE
    print(f"Twelve Data: {d.get('daily_usage')} of {d.get('plan_daily_limit')} used today; budget {max(left, 0)}")
    return max(left, 0)


def load_cached(sym):
    rows = {}
    if not os.path.isdir(OUT):
        return rows
    for f in sorted(os.listdir(OUT)):
        if f.startswith(sym + "_m5_") and f.endswith(".csv.gz"):
            with gzip.open(os.path.join(OUT, f), "rt") as fh:
                next(fh)
                for line in fh:
                    t, *v = line.rstrip("\n").split(",")
                    rows[t] = tuple(v)
    return rows


def page(key, symbol, end):
    q = {"symbol": symbol, "interval": "5min", "outputsize": 5000, "timezone": "UTC", "order": "DESC",
         "end_date": end.strftime("%Y-%m-%d %H:%M:%S"), "apikey": key}
    for k in range(5):
        try:
            with urllib.request.urlopen("https://api.twelvedata.com/time_series?" + urllib.parse.urlencode(q),
                                        timeout=60) as r:
                d = json.load(r)
        except OSError:
            time.sleep(20 * (k + 1))
            continue
        if d.get("status") == "ok":
            return d["values"]
        if d.get("code") == 429:     # per-minute limit: wait for the next minute
            time.sleep(65)
            continue
        if d.get("code") == 400 and "No data" in str(d.get("message")):
            return []
        raise RuntimeError(f"Twelve Data error: {d.get('code')} {d.get('message')}")
    raise RuntimeError("Twelve Data did not answer")


def fetch(key, sym, allowance):
    """Page back from the earliest cached candle (or now) while the allowance lasts.
    Returns the candles and whether the history reaches START."""
    rows = load_cached(sym)
    done = os.path.exists(os.path.join(OUT, f"complete_{sym}"))
    end = datetime.strptime(min(rows), "%Y-%m-%d %H:%M").replace(tzinfo=UTC) - timedelta(minutes=5) if rows \
        else datetime.now(UTC)
    while end > START and not done:
        if allowance[0] <= 0:
            return rows, False
        allowance[0] -= 1
        try:
            vals = page(key, SYMBOLS[sym], end)
        except RuntimeError as e:   # keep what was fetched; the next run carries on from here
            print(f"{sym}: stopped at {end:%Y-%m-%d}: {e}", flush=True)
            # Twelve Data hangs on requests before the start of its history, so stopping at
            # the same point on two runs in a row means the history is complete
            mark = os.path.join(OUT, f"stop_{sym}")
            same = os.path.exists(mark) and open(mark).read() == f"{end:%Y-%m-%d}"
            open(mark, "w").write(f"{end:%Y-%m-%d}")
            if same:
                print(f"{sym}: history starts {min(rows) if rows else 'nowhere: none served'}", flush=True)
                return rows, True
            return rows, False
        if not vals:
            print(f"{sym}: Twelve Data has nothing before {end:%Y-%m-%d}", flush=True)
            break
        for v in vals:
            rows[v["datetime"][:16]] = (v["open"], v["high"], v["low"], v["close"])
        first = datetime.strptime(vals[-1]["datetime"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
        print(f"{sym}: back to {first:%Y-%m-%d %H:%M}, {len(rows):,} candles", flush=True)
        if first >= end:
            break
        end = first - timedelta(minutes=5)
        time.sleep(PAUSE)
    return rows, True


def main():
    key = os.environ["TWELVEDATA_API_KEY"]
    os.makedirs(OUT, exist_ok=True)
    allowance = [budget(key)]
    complete = True
    for sym in sys.argv[1:] or list(SYMBOLS):
        rows, done = fetch(key, sym, allowance)
        complete &= done
        if done:
            open(os.path.join(OUT, f"complete_{sym}"), "w").close()
        by_year = {}
        for t in sorted(rows):
            by_year.setdefault(t[:4], []).append(t)
        for y, ts in by_year.items():
            with gzip.open(os.path.join(OUT, f"{sym}_m5_{y}.csv.gz"), "wt") as f:
                f.write("time_utc,open,high,low,close\n")
                for t in ts:
                    f.write(f"{t}," + ",".join(rows[t]) + "\n")
        print(f"{sym}: {len(rows):,} candles in {len(by_year)} years{'' if done else ' (not finished: out of credits for today)'}",
              flush=True)
    if not complete:
        sys.exit(3)   # the workflow skips the round and carries on tomorrow from the cache


if __name__ == "__main__":
    main()
