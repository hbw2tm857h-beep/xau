"""Fetch Dukascopy 1-minute bid candles for the engine's five markets (free public
datafeed, no account). Each finished day's minute file is cached under .cache/dukascopy
so a rerun only downloads what is missing; the joined candles go to data/m1/<market>.csv.gz
(both are kept out of Git: they are large and can be rebuilt from this script).

Usage: python research/engine_fetch_m1.py [YYYY-MM-DD start] [YYYY-MM-DD end] [MARKET,...]
       python research/engine_fetch_m1.py join [folder]   (stitch CI chunk files)
"""
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import dukascopy_feed as feed  # noqa: E402

UTC = timezone.utc
# canonical name: (Dukascopy symbol, point factor, trades at weekends)
MARKETS = {
    "XAUUSD": ("XAUUSD", 1000, False),
    "BTCUSD": ("BTCUSD", 10, True),
    "NAS100": ("USATECHIDXUSD", 1000, False),
    "US30": ("USA30IDXUSD", 1000, False),
    "EURUSD": ("EURUSD", 100000, False),
}
CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".cache", "dukascopy")
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "m1")


def fetch(name, start, end, workers=int(os.environ.get("FETCH_WORKERS") or 2)):
    sym, factor, weekends = MARKETS[name]
    days, d = [], start
    while d < end:
        if weekends or d.weekday() != 5:
            days.append(d)
        d += timedelta(days=1)

    def one(t):
        try:
            raw = feed._get(f"{sym}/{t.year}/{t.month - 1:02d}/{t.day:02d}/BID_candles_min_1.bi5", CACHE, True)
        except Exception as e:   # a day that keeps failing is retried once more at the end
            return t, None, e
        return t, feed._candles(raw, t, factor), None

    rows, failed = {}, []
    with ThreadPoolExecutor(workers) as ex:
        for t, part, err in ex.map(one, days):
            if err is None:
                rows.update(part)
            else:
                failed.append(t)
    missing = []
    for t in failed:
        _, part, err = one(t)
        if err is None:
            rows.update(part)
        else:
            missing.append(t.date().isoformat())
    if missing:
        print(name, "days still missing after a retry (not filled in):", ", ".join(missing), flush=True)
    df = pd.DataFrame([(t, *rows[t]) for t in sorted(rows)], columns=["t", "open", "high", "low", "close"])
    os.makedirs(OUT, exist_ok=True)
    # a chunked download (CI splits the span across jobs) writes <market>_<start>.csv.gz;
    # join_chunks() below stitches the parts into <market>.csv.gz
    suffix = f"_{start:%Y%m%d}" if os.environ.get("FETCH_CHUNKED") else ""
    df.to_csv(os.path.join(OUT, f"{name.lower()}{suffix}.csv.gz"), index=False)
    return df


def join_chunks(folder=OUT):
    """Stitch chunk files (<market>_<YYYYMMDD>.csv.gz) into one <market>.csv.gz per market."""
    import glob
    for name in MARKETS:
        parts = sorted(glob.glob(os.path.join(folder, f"{name.lower()}_*.csv.gz")))
        if not parts:
            continue
        df = pd.concat([pd.read_csv(p) for p in parts]).drop_duplicates("t").sort_values("t")
        df.to_csv(os.path.join(folder, f"{name.lower()}.csv.gz"), index=False)
        print(name, len(parts), "chunks", len(df), "candles", df.t.iloc[0], df.t.iloc[-1], flush=True)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "join":
        join_chunks(sys.argv[2] if len(sys.argv) > 2 else OUT)
        sys.exit(0)
    start = datetime.fromisoformat(sys.argv[1]).replace(tzinfo=UTC) if len(sys.argv) > 1 else datetime(2024, 12, 1, tzinfo=UTC)
    end = datetime.fromisoformat(sys.argv[2]).replace(tzinfo=UTC) if len(sys.argv) > 2 else datetime(2026, 12, 8, tzinfo=UTC)
    for name in (sys.argv[3].split(",") if len(sys.argv) > 3 else MARKETS):
        df = fetch(name, start, end)
        print(name, len(df), "candles", df.t.min() if len(df) else "-", df.t.max() if len(df) else "-",
              "last close", df.close.iloc[-1] if len(df) else "-", flush=True)
