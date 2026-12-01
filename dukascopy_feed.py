"""Hourly bid candles straight from Dukascopy's public datafeed, the source the
research used (dukascopy-node, bid side). Standard library only.

dukascopy-node now gets HTTP 403 from Dukascopy's newer candle API, so this
reads the datafeed files that API was built on:
  finished months   {SYM}/{YYYY}/{MM}/BID_candles_hour_1.bi5      (MM is 0-based)
  finished days     {SYM}/{YYYY}/{MM}/{DD}/BID_candles_min_1.bi5  (minutes, grouped to hours)
  today             {SYM}/{YYYY}/{MM}/{DD}/{HH}h_ticks.bi5        (bid ticks, grouped to hours)
Each file is LZMA-compressed fixed-size big-endian records; prices are integers
in points, so they are divided by the instrument's point factor. Only hours
that have closed by `now` are returned, and an hour with no prices has no candle.
"""
import lzma
import os
import struct
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

UTC = timezone.utc
BASE = "https://datafeed.dukascopy.com/datafeed"
# Datafeed symbol and point factor (price = integer / factor), as dukascopy-node lists them.
INSTRUMENTS = {
    "xauusd": ("XAUUSD", 1000),
    "xagusd": ("XAGUSD", 1000),
    "eurusd": ("EURUSD", 100000),
    "gbpusd": ("GBPUSD", 100000),
    "eurjpy": ("EURJPY", 1000),
    "lightcmdusd": ("LIGHTCMDUSD", 1000),
    "usatechidxusd": ("USATECHIDXUSD", 1000),
}


# Attempts per file. The tracking step sets FEED_TRIES=1 so that it never waits on
# Dukascopy while it holds the signals lock; a failed file skips that market's run.
TRIES = int(os.environ.get("FEED_TRIES") or 6)


def _get(path, cache=None, final=False):
    """The decompressed file, or b"" when Dukascopy has no file there (404) or it
    is empty. Answers are kept in `cache` (a directory): every file this module
    asks for covers a finished month, day or hour, so it never changes. An empty
    answer is kept only when `final` (the period ended long enough ago that its
    file would have been published), because a file can still appear."""
    local = os.path.join(cache, path) if cache else None
    if local and os.path.exists(local):
        with open(local, "rb") as f:
            return f.read()
    data, tries = None, TRIES
    for k in range(tries):
        try:
            req = urllib.request.Request(f"{BASE}/{path}", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
            data = lzma.decompress(raw) if raw else b""
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                data = b""
                break
            if k == tries - 1:
                raise
            if e.code == 429:   # too many requests: wait as long as Dukascopy asks
                wait = e.headers.get("Retry-After", "")
                time.sleep(min(int(wait), 300) if wait.isdigit() else 30 * (k + 1))
                continue
        except (OSError, lzma.LZMAError):   # URLError and socket timeouts are OSErrors
            if k == tries - 1:
                raise
        time.sleep(5 * 2 ** k)   # Dukascopy answers 503 when asked too fast
    if local and (data or final):
        os.makedirs(os.path.dirname(local), exist_ok=True)
        with open(local, "wb") as f:
            f.write(data)
    return data or b""


def _candles(data, t0, factor):
    """Candle records (seconds offset, open, close, low, high, volume) from t0."""
    out = {}
    for off, o, c, lo, hi, vol in struct.iter_unpack(">5if", data):
        if vol <= 0 and o == c == lo == hi:
            continue
        out[t0 + timedelta(seconds=off)] = (o / factor, hi / factor, lo / factor, c / factor)
    return out


def _to_hours(rows):
    """Group finer candles {time: (o, h, l, c)} into hourly ones."""
    out = {}
    for t in sorted(rows):
        o, h, l, c = rows[t]
        k = t.replace(minute=0, second=0, microsecond=0)
        if k not in out:
            out[k] = [o, h, l, c]
        else:
            x = out[k]
            x[1], x[2], x[3] = max(x[1], h), min(x[2], l), c
    return {k: tuple(v) for k, v in out.items()}


def _ticks_hour(data, t0, factor):
    """One hour of ticks (ms offset, ask, bid, ask volume, bid volume) as a bid candle."""
    bids = [b / factor for _ms, _a, b, _av, _bv in struct.iter_unpack(">3i2f", data)]
    return {t0: (bids[0], max(bids), min(bids), bids[-1])} if bids else {}


def hourly(inst, start, now=None, cache=None, workers=3):
    """Hourly bid candles from the day of `start` to `now`, as
    [(time_utc, open, high, low, close)] oldest first, closed hours only.
    `cache`: a directory that keeps downloaded files between runs."""
    sym, factor = INSTRUMENTS[inst]
    now = now or datetime.now(UTC)
    start = start.replace(hour=0, minute=0, second=0, microsecond=0)
    month0 = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    jobs = []
    m = start.replace(day=1)
    while m < month0:
        jobs.append(("month", m))
        m = (m + timedelta(days=32)).replace(day=1)
    d = month0
    while d < today:
        jobs.append(("day", d))
        d += timedelta(days=1)
    h = today
    while h + timedelta(hours=1) <= now:
        jobs.append(("hour", h))
        h += timedelta(hours=1)

    def run(job):
        kind, t = job
        if kind == "month":
            end = (t + timedelta(days=32)).replace(day=1)
            raw = _get(f"{sym}/{t.year}/{t.month - 1:02d}/BID_candles_hour_1.bi5", cache, now > end + timedelta(days=7))
            rows = _candles(raw, t, factor)
            if not raw:
                # a month Dukascopy has not packed yet: read it day by day
                rows, d = {}, t
                while d.month == t.month:
                    rows.update(run(("day", d)))
                    d += timedelta(days=1)
            return rows
        if kind == "day":
            raw = _get(f"{sym}/{t.year}/{t.month - 1:02d}/{t.day:02d}/BID_candles_min_1.bi5", cache,
                       now > t + timedelta(days=3))
            rows = _to_hours(_candles(raw, t, factor))
            if not rows and t.weekday() < 5 and t >= now - timedelta(days=4):
                # a recent weekday whose minute file is not out yet: read its hours
                # from ticks, so a missing day never sits between hours that are there
                for hh in range(24):
                    rows.update(run(("hour", t + timedelta(hours=hh))))
            return rows
        raw = _get(f"{sym}/{t.year}/{t.month - 1:02d}/{t.day:02d}/{t.hour:02d}h_ticks.bi5", cache,
                   now > t + timedelta(hours=6))
        return _ticks_hour(raw, t, factor)

    rows = {}
    with ThreadPoolExecutor(workers) as ex:
        for part in ex.map(run, jobs):
            rows.update(part)
    return [(t, *rows[t]) for t in sorted(rows) if start <= t and t + timedelta(hours=1) <= now]


def _ticks_minutes(data, t0, factor):
    """One hour of ticks as 1-minute bid candles."""
    out = {}
    for ms, _a, b, _av, _bv in struct.iter_unpack(">3i2f", data):
        k = t0 + timedelta(minutes=ms // 60000)
        p = b / factor
        if k not in out:
            out[k] = [p, p, p, p]
        else:
            x = out[k]
            x[1], x[2], x[3] = max(x[1], p), min(x[2], p), p
    return {k: tuple(v) for k, v in out.items()}


def minutes(inst, start, now=None, cache=None, workers=3):
    """1-minute bid candles from the day of `start` to `now`, as
    [(time_utc, open, high, low, close)] oldest first, closed minutes only: each
    finished day's minute file, and today's hours from ticks."""
    sym, factor = INSTRUMENTS[inst]
    now = now or datetime.now(UTC)
    start = start.replace(hour=0, minute=0, second=0, microsecond=0)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    jobs, d = [], start
    while d < today:
        if d.weekday() != 5:
            jobs.append(("day", d))
        d += timedelta(days=1)
    h = today
    while h <= now:
        jobs.append(("hour", h))
        h += timedelta(hours=1)

    def run(job):
        kind, t = job
        if kind == "day":
            raw = _get(f"{sym}/{t.year}/{t.month - 1:02d}/{t.day:02d}/BID_candles_min_1.bi5", cache,
                       now > t + timedelta(days=3))
            rows = _candles(raw, t, factor)
            if not rows and t.weekday() < 5 and t >= now - timedelta(days=4):
                for hh in range(24):
                    rows.update(run(("hour", t + timedelta(hours=hh))))
            return rows
        if t + timedelta(hours=1) <= now:
            raw = _get(f"{sym}/{t.year}/{t.month - 1:02d}/{t.day:02d}/{t.hour:02d}h_ticks.bi5", cache,
                       now > t + timedelta(hours=6))
        else:
            # the current hour's file grows until the hour ends, so it is never cached
            raw = _get(f"{sym}/{t.year}/{t.month - 1:02d}/{t.day:02d}/{t.hour:02d}h_ticks.bi5")
        return _ticks_minutes(raw, t, factor)

    rows = {}
    with ThreadPoolExecutor(workers) as ex:
        for part in ex.map(run, jobs):
            rows.update(part)
    return [(t, *rows[t]) for t in sorted(rows) if start <= t and t + timedelta(minutes=1) <= now]
