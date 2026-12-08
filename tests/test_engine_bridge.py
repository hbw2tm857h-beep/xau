"""engine.data.mt5_bridge on hand-written files (MOCK DATA: these files imitate what
mt5/LumnBridge.mq5 writes; they are not market data)."""
import json
import os

from engine.data import mt5_bridge as b


def write(folder, name, obj):
    with open(os.path.join(folder, name), "w") as f:
        f.write(obj if isinstance(obj, str) else json.dumps(obj))


def test_resolve_symbols_exact_then_prefix():
    syms = [{"name": n} for n in ("XAUUSD.pro", "BTCUSD", "US30", "NAS100", "EURUSD.pro", "GOLDX")]
    got = b.resolve_symbols(syms, b.load_markets())
    assert got == {"XAUUSD": "XAUUSD.pro", "BTCUSD": "BTCUSD", "NAS100": "NAS100", "US30": "US30", "EURUSD": "EURUSD.pro"}


def test_health_flags_stale_spread_and_order(tmp_path):
    folder = str(tmp_path)
    now = 1_765_190_000_000                     # a Monday
    write(folder, "symbols.json", [{"name": "XAUUSD"}])
    write(folder, "heartbeat.json", {"connected": True, "symbols": {"XAUUSD": now - 5_000}})
    day = __import__("time").strftime("%Y%m%d", __import__("time").gmtime(now / 1000))
    write(folder, f"ticks_XAUUSD_{day}.csv", f"{now-9000},4000.0,4000.2,0,0,6\n{now-8000},4000.1,4000.3,0,0,6\n{now-8500},4000.1,4001.3,0,0,6\n")
    os.utime(os.path.join(folder, "heartbeat.json"), (now / 1000, now / 1000))
    markets = {"XAUUSD": b.load_markets()["XAUUSD"]}
    h = b.check(folder, now, markets)
    assert not h.ok
    assert any("out of order" in p for p in h.problems)
    assert any("spread" in p for p in h.problems)
    assert h.detail["markets"]["XAUUSD"]["ticks_today"] == 3


def test_missing_folder_is_reported(tmp_path):
    h = b.check(str(tmp_path / "nope"))
    assert not h.ok and "not running" in h.problems[0]


def test_candles_label_tick_volume():
    import pandas as pd
    t = pd.DataFrame({"time_msc": [0, 30_000, 61_000], "bid": [1.0, 2.0, 1.5], "ask": [1.1, 2.1, 1.6], "last": 0, "volume": 0, "flags": 0})
    t["spread"] = t.ask - t.bid
    c = b.candles(t)
    assert list(c.tick_volume) == [2, 1] and c.high.iloc[0] == 2.0
