"""Five-minute bid candles for gold and silver, for the ICT study (research/ICT.md).

ICT's models (the 2022 mentorship model, the silver bullet, the unicorn) are taught on
1-5 minute charts, and SMT divergence compares gold with silver, so both metals are
downloaded. Each finished day's 1-minute file from Dukascopy's datafeed (the same source
as every other research file, via dukascopy_feed.py) is grouped into 5-minute candles and
written to data/ict/<symbol>_m5_<year>.csv.gz, one file per year. A year that already has
a file is skipped, so the job can be re-run after a timeout.

Usage: python research/ict_fetch_m5.py xauusd 2016 2026
"""
import gzip
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
import dukascopy_feed as D  # noqa: E402

UTC = timezone.utc
D.INSTRUMENTS.setdefault("xagusd", ("XAGUSD", 1000))
OUT = os.path.join(ROOT, "data", "ict")


def to_m5(rows):
    out = {}
    for t in sorted(rows):
        o, h, l, c = rows[t]
        k = t.replace(minute=t.minute - t.minute % 5, second=0, microsecond=0)
        if k not in out:
            out[k] = [o, h, l, c]
        else:
            x = out[k]
            x[1], x[2], x[3] = max(x[1], h), min(x[2], l), c
    return out


def year(inst, y, now, workers=3):
    sym, factor = D.INSTRUMENTS[inst]
    days, d = [], datetime(y, 1, 1, tzinfo=UTC)
    while d.year == y and d < now - timedelta(days=1):
        if d.weekday() != 5:   # Saturday has no trading
            days.append(d)
        d += timedelta(days=1)

    def run(t):
        try:
            raw = D._get(f"{sym}/{t.year}/{t.month - 1:02d}/{t.day:02d}/BID_candles_min_1.bi5", None, True)
            return to_m5(D._candles(raw, t, factor)), None
        except Exception as e:  # noqa: BLE001 - a failed day is reported, not fatal
            return {}, f"{t:%Y-%m-%d}: {e}"

    rows, failed = {}, []
    with ThreadPoolExecutor(workers) as ex:
        for part, err in ex.map(run, days):
            rows.update(part)
            if err:
                failed.append(err)
    return rows, failed


def main():
    inst, y0, y1 = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    os.makedirs(OUT, exist_ok=True)
    now = datetime.now(UTC)
    for y in range(y1, y0 - 1, -1):
        path = os.path.join(OUT, f"{inst}_m5_{y}.csv.gz")
        if os.path.exists(path) and y < now.year:
            continue
        rows, failed = year(inst, y, now)
        if len(failed) > 5:
            print(f"{inst} {y}: {len(failed)} days failed, file not written; first: {failed[0]}")
            continue
        with gzip.open(path, "wt") as f:
            f.write("time_utc,open,high,low,close\n")
            for t in sorted(rows):
                o, h, l, c = rows[t]
                f.write(f"{t:%Y-%m-%d %H:%M},{o:g},{h:g},{l:g},{c:g}\n")
        print(f"{inst} {y}: {len(rows):,} candles, {len(failed)} failed days", flush=True)


if __name__ == "__main__":
    main()
