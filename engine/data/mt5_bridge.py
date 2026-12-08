"""Reads what mt5/LumnBridge.mq5 writes to the MT5 terminal's Common\\Files\\lumn folder.

MetaTrader's own Python package only runs on Windows. On a Mac the terminal runs under
Wine, so the EA writes files and this module reads them: account.json, symbols.json,
heartbeat.json and one ticks_<SYMBOL>_<YYYYMMDD>.csv per symbol and day. Nothing here
can place an order.

Health checks follow engine/README.md: a terminal that stopped writing its heartbeat or
lost its connection, a symbol with no new tick for longer than its stale limit, spreads
above the market's limit, ticks out of order and duplicate ticks. Missing data is reported,
never filled in.
"""
from __future__ import annotations

import glob
import json
import os
import time
from dataclasses import dataclass, field

import pandas as pd

WINE = os.path.expanduser("~/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/users")
CONFIG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "markets.json")
TICK_COLUMNS = ["time_msc", "bid", "ask", "last", "volume", "flags"]


def bridge_dir(explicit: str | None = None) -> str | None:
    """The lumn folder: LUMN_BRIDGE_DIR, else the Wine user whose folder has a heartbeat."""
    explicit = explicit or os.environ.get("LUMN_BRIDGE_DIR")
    if explicit:
        return explicit
    found = glob.glob(os.path.join(WINE, "*", "AppData", "Roaming", "MetaQuotes", "Terminal", "Common", "Files", "lumn"))
    found.sort(key=lambda p: os.path.getmtime(os.path.join(p, "heartbeat.json")) if os.path.exists(os.path.join(p, "heartbeat.json")) else 0,
               reverse=True)
    return found[0] if found else None


def load_markets(path: str = CONFIG) -> dict:
    with open(path) as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith("_")}


def read_json(folder: str, name: str):
    p = os.path.join(folder, name)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8", errors="replace") as f:
        return json.load(f)


def resolve_symbols(symbols: list[dict], markets: dict) -> dict:
    """Canonical market name -> the broker's symbol (or None when the broker has none):
    an exact candidate first, then a symbol that starts with a candidate (XAUUSD.pro)."""
    names = [s["name"] for s in symbols]
    upper = {n.upper(): n for n in names}
    out = {}
    for market, prof in markets.items():
        hit = None
        for c in prof["candidates"]:
            if c.upper() in upper:
                hit = upper[c.upper()]
                break
        if hit is None:
            for c in prof["candidates"]:
                pref = [n for n in names if n.upper().startswith(c.upper())]
                if pref:
                    hit = sorted(pref, key=len)[0]
                    break
        out[market] = hit
    return out


def read_ticks(folder: str, symbol: str, day: str) -> pd.DataFrame:
    """One symbol's ticks for one day (YYYYMMDD) as written by the EA, in file order."""
    p = os.path.join(folder, f"ticks_{symbol}_{day}.csv")
    if not os.path.exists(p):
        return pd.DataFrame(columns=TICK_COLUMNS)
    df = pd.read_csv(p, names=TICK_COLUMNS, header=None)
    df["spread"] = df.ask - df.bid
    return df


def candles(ticks: pd.DataFrame, rule: str = "1min") -> pd.DataFrame:
    """Bid candles from ticks. 'ticks' is the number of quotes, labelled as tick volume:
    it is not traded volume, which the broker does not supply for these markets."""
    if ticks.empty:
        return pd.DataFrame(columns=["open", "high", "low", "close", "tick_volume", "spread_max"])
    t = ticks.copy()
    t.index = pd.to_datetime(t.time_msc, unit="ms", utc=True)
    g = t.resample(rule, label="left", closed="left")
    out = g.bid.ohlc()
    out["tick_volume"] = g.bid.count()
    out["spread_max"] = g.spread.max()
    return out[out.tick_volume > 0]


@dataclass
class Health:
    ok: bool
    problems: list[str] = field(default_factory=list)
    detail: dict = field(default_factory=dict)


def check(folder: str | None = None, now_ms: int | None = None, markets: dict | None = None) -> Health:
    folder = bridge_dir(folder)
    if not folder or not os.path.isdir(folder):
        return Health(False, ["no bridge folder: LumnBridge is not running in the MT5 terminal"])
    markets = markets or load_markets()
    now_ms = now_ms or int(time.time() * 1000)
    problems, detail = [], {}
    beat = read_json(folder, "heartbeat.json")
    beat_age = (now_ms / 1000 - os.path.getmtime(os.path.join(folder, "heartbeat.json"))) if beat else None
    if beat is None:
        problems.append("no heartbeat.json")
    elif beat_age > 10:
        problems.append(f"heartbeat {beat_age:.0f}s old: the terminal or the EA has stopped")
    elif not beat.get("connected"):
        problems.append("terminal is not connected to the broker")
    syms = read_json(folder, "symbols.json") or []
    mapping = resolve_symbols(syms, markets)
    day = time.strftime("%Y%m%d", time.gmtime(now_ms / 1000))
    weekend = time.gmtime(now_ms / 1000).tm_wday >= 5
    for market, sym in mapping.items():
        prof = markets[market]
        if sym is None:
            problems.append(f"{market}: the broker lists no matching symbol")
            continue
        last = (beat or {}).get("symbols", {}).get(sym, 0)
        age = (now_ms - last) / 1000 if last else None
        ticks = read_ticks(folder, sym, day)
        d = {"symbol": sym, "last_tick_age_s": None if age is None else round(age, 1), "ticks_today": len(ticks)}
        if not ticks.empty:
            diffs = ticks.time_msc.diff().dropna()
            d["out_of_order"] = int((diffs < 0).sum())
            d["duplicates"] = int(ticks.duplicated(subset=["time_msc", "bid", "ask"]).sum())
            d["spread_now"] = float(ticks.spread.iloc[-1])
            d["spread_median"] = float(ticks.spread.median())
            if d["out_of_order"]:
                problems.append(f"{market}: {d['out_of_order']} ticks out of order today")
            if d["duplicates"]:
                problems.append(f"{market}: {d['duplicates']} duplicate ticks today")
            if d["spread_now"] > prof["max_spread"]:
                problems.append(f"{market}: spread {d['spread_now']} above its limit {prof['max_spread']}")
        market_open = prof.get("weekends") or not weekend
        if market_open and (age is None or age > prof["stale_after_s"]):
            problems.append(f"{market}: no tick for {'ever' if age is None else f'{age:.0f}s'} (stale, or the market is closed)")
        detail[market] = d
    return Health(not problems, problems, {"folder": folder, "account": read_json(folder, "account.json"), "markets": detail})


if __name__ == "__main__":
    h = check()
    print(json.dumps({"ok": h.ok, "problems": h.problems, "detail": h.detail}, indent=1, default=str))


def write_watch(folder: str | None = None, markets: dict | None = None) -> dict:
    """Write lumn/watch.txt, the broker symbols LumnBridge follows, from the broker's own
    symbol list and the canonical market profiles. Returns the mapping used."""
    folder = bridge_dir(folder)
    mapping = resolve_symbols(read_json(folder, "symbols.json") or [], markets or load_markets())
    names = [s for s in mapping.values() if s]
    with open(os.path.join(folder, "watch.txt"), "w") as f:
        f.write(",".join(names))
    return mapping
