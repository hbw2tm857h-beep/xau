"""OANDA v20 REST/stream price feed for the engine (free with any OANDA account, demo
included; no desktop terminal needed).

Why this exists: MetaTrader 5 on Bradley's Mac could not reach OANDA's UK demo server
(neither the generic nor OANDA Corporation's terminal lists OANDA_UK-Demo-1), so live
prices come from OANDA's own API instead, on the practice environment.

Credentials never live in the repo: the token is read from the macOS Keychain
(service "Lumn OANDA v20 token") or the OANDA_V20_TOKEN environment variable. Only the
practice host is used unless OANDA_V20_LIVE=1 is set explicitly.

Read-only: this module lists accounts and instruments, reads candles and streams prices. It has no
order functions.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.request

PRACTICE = ("https://api-fxpractice.oanda.com", "https://stream-fxpractice.oanda.com")
LIVE = ("https://api-fxtrade.oanda.com", "https://stream-fxtrade.oanda.com")
# canonical market -> OANDA v20 instrument (checked against the account's own list at start)
INSTRUMENTS = {"XAUUSD": "XAU_USD", "BTCUSD": "BTC_USD", "NAS100": "NAS100_USD", "US30": "US30_USD", "EURUSD": "EUR_USD"}


def token() -> str:
    t = os.environ.get("OANDA_V20_TOKEN")
    if t:
        return t.strip()
    out = subprocess.run(["security", "find-generic-password", "-s", "Lumn OANDA v20 token", "-w"],
                         capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError("no OANDA v20 token: store it in the Keychain as 'Lumn OANDA v20 token'")
    return out.stdout.strip()


def hosts():
    return LIVE if os.environ.get("OANDA_V20_LIVE") == "1" else PRACTICE


def _get(path: str, stream: bool = False, timeout: int = 20):
    base = hosts()[1 if stream else 0]
    req = urllib.request.Request(base + path, headers={"Authorization": f"Bearer {token()}",
                                                       "Accept-Datetime-Format": "UNIX"})
    return urllib.request.urlopen(req, timeout=timeout)


def accounts() -> list[dict]:
    with _get("/v3/accounts") as r:
        return json.load(r)["accounts"]


def instruments(account_id: str) -> dict:
    with _get(f"/v3/accounts/{account_id}/instruments") as r:
        return {i["name"]: i for i in json.load(r)["instruments"]}


def resolve(account_id: str) -> dict:
    """Canonical market -> OANDA instrument, or None when the account cannot trade it."""
    have = instruments(account_id)
    return {m: (i if i in have else None) for m, i in INSTRUMENTS.items()}


def candles(name: str, granularity: str = "H1", count: int = 5000, price: str = "B") -> list[dict]:
    """Completed candles, oldest first: time (unix seconds), open, high, low, close.
    price "B" = bid, matching the Dukascopy bid history the research used."""
    key = {"B": "bid", "M": "mid", "A": "ask"}[price]
    for attempt in range(4):                 # the practice API returns the odd 504; retry
        try:
            with _get(f"/v3/instruments/{name}/candles?granularity={granularity}&count={count}&price={price}",
                      timeout=60) as r:
                rows = json.load(r)["candles"]
            break
        except (urllib.error.URLError, TimeoutError) as e:
            if (isinstance(e, urllib.error.HTTPError) and e.code < 500) or attempt == 3:
                raise
            time.sleep(2 * (attempt + 1))
    return [{"time": float(c["time"]), **{k: float(c[key][k[0]]) for k in ("open", "high", "low", "close")}}
            for c in rows if c.get("complete")]


def stream(account_id: str, names: list[str]):
    """Yield price ticks as dicts: instrument, time (unix seconds, float), bid, ask, spread.
    Heartbeats (every ~5 s from OANDA) are yielded as {'type': 'HEARTBEAT', 'time': ...} so a
    caller can tell a quiet market from a dead connection."""
    with _get(f"/v3/accounts/{account_id}/pricing/stream?instruments={','.join(names)}", stream=True, timeout=30) as r:
        for line in r:
            if not line.strip():
                continue
            msg = json.loads(line)
            if msg.get("type") == "PRICE":
                bid, ask = float(msg["bids"][0]["price"]), float(msg["asks"][0]["price"])
                yield {"type": "PRICE", "instrument": msg["instrument"], "time": float(msg["time"]),
                       "bid": bid, "ask": ask, "spread": ask - bid, "tradeable": msg.get("tradeable")}
            else:
                yield {"type": msg.get("type"), "time": float(msg.get("time", time.time()))}


if __name__ == "__main__":
    acc = [a["id"] for a in accounts()]
    print("accounts:", acc)
    m = resolve(acc[0])
    print("instruments:", m)
    names = [v for v in m.values() if v]
    n = 0
    for tick in stream(acc[0], names):
        print(tick)
        n += 1
        if n >= 15:
            break
