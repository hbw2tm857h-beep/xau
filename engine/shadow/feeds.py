"""Live candle feeds for shadow mode, all free and read-only.

* OANDA v20 practice API (engine/data/oanda_v20.py): metals, FX, indices, oil. Bid candles,
  matching the Dukascopy bid history the research used.
* Coinbase Exchange public API: BTC and ETH (OANDA UK does not offer crypto). No key needed.
* Cboe: daily VIX and VIX3M history CSVs.
"""
from __future__ import annotations

import io
import json
import time
import urllib.error
import urllib.request

import pandas as pd

from engine.data import oanda_v20

# canonical market (research name) -> OANDA v20 instrument
OANDA = {"XAUUSD": "XAU_USD", "XAGUSD": "XAG_USD", "EURUSD": "EUR_USD", "GBPUSD": "GBP_USD",
         "USDJPY": "USD_JPY", "AUDUSD": "AUD_USD", "NAS100": "NAS100_USD", "US30": "US30_USD",
         "SPX500": "SPX500_USD", "DE40": "DE30_EUR", "WTI": "WTICO_USD"}
COINBASE = {"BTCUSD": "BTC-USD", "ETHUSD": "ETH-USD"}
UA = {"User-Agent": "Mozilla/5.0 (lumn-engine shadow)"}


def _json(url: str, timeout: int = 30):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError):
            if attempt == 3:
                raise
            time.sleep(2 * (attempt + 1))


def _frame(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    df["t"] = pd.to_datetime(df.pop("time"), unit="s")
    df = df.drop_duplicates("t").sort_values("t").set_index("t")
    return df[df.high > df.low][["open", "high", "low", "close"]]


def oanda_h1(market: str, count: int = 5000) -> pd.DataFrame:
    return _frame(oanda_v20.candles(OANDA[market], "H1", count, "B"))


def coinbase_h1(market: str, count: int = 5000) -> pd.DataFrame:
    """Completed hourly candles, paging back 300 at a time (Coinbase's limit)."""
    rows, end = [], int(time.time()) // 3600 * 3600          # drop the hour still forming
    while len(rows) < count:
        start = end - 300 * 3600
        got = _json(f"https://api.exchange.coinbase.com/products/{COINBASE[market]}/candles"
                    f"?granularity=3600&start={start}&end={end - 1}")
        if not got:
            break
        # Coinbase layout: [time, low, high, open, close, volume]
        rows += [{"time": float(g[0]), "low": float(g[1]), "high": float(g[2]), "open": float(g[3]),
                  "close": float(g[4])} for g in got if g[0] < end]
        end = start
        time.sleep(0.25)
    return _frame(rows)


def h1(market: str, count: int = 5000) -> pd.DataFrame:
    return coinbase_h1(market, count) if market in COINBASE else oanda_h1(market, count)


def cboe(name: str) -> pd.DataFrame:
    url = f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{name}_History.csv"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return pd.read_csv(io.BytesIO(r.read()))
