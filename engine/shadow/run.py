"""Shadow mode: run the round-3 rules forward on live prices, paper only, no orders.

Rules tracked (research/ENGINE_ROUND3.md, same code and exits as the back-test):
  1 BTC trend, 2 ETH trend, 3 displacement continuation (4h, 13 markets),
  5 VIX spike buy indices, 8 VIX spike buy gold.
Rules 4, 6 and 7 lost in the hold-out and are not tracked.

Each run fetches recent candles, rebuilds every desk reading, recomputes the signals, keeps
only entries at or after SHADOW_START, and simulates them with the research simulator and
costs. The result replaces the trades table in data/shadow/shadow.sqlite, so a run is
idempotent and a missed hour costs nothing. Only completed candles are used.

Run: PYTHONPATH=. python -m engine.shadow.run
"""
from __future__ import annotations

import importlib.util
import os
import sqlite3
import sys
import time
import traceback

import numpy as np
import pandas as pd

from engine.lab import harness as H
from engine.shadow import feeds

ROOT = H.ROOT
DB = os.path.join(ROOT, "data", "shadow", "shadow.sqlite")
SHADOW_START = pd.Timestamp("2026-12-08 22:00")     # first day roll after the rules were fixed


def _round3():
    spec = importlib.util.spec_from_file_location("engine_round3", os.path.join(ROOT, "research", "engine_round3.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


R3 = _round3()
TREND = dict(stop_atr=3.0, target_r=None, max_bars=48)
SPIKE = dict(stop_atr=6.0, target_r=None, max_bars=30)
RULES = [
    ("1 BTC trend", ["BTCUSD"], "1h", "trend", TREND),
    ("2 ETH trend", ["ETHUSD"], "1h", "trend", TREND),
    ("3 Displacement continuation", list(H.MARKETS), "4h", "disp", dict(stop_atr=2.0, target_r=2.0, max_bars=30)),
    ("5 VIX spike, buy indices", ["SPX500", "NAS100", "US30", "DE40"], "4h", "spike", SPIKE),
    ("8 VIX spike, buy gold", ["XAUUSD"], "4h", "spike", SPIKE),
]


def vix_spike_times() -> pd.DatetimeIndex:
    V = R3.vix({"VIX": feeds.cboe("VIX"), "VIX3M": feeds.cboe("VIX3M")})
    return V.index[V.spike.fillna(False).to_numpy()]


def signal(kind: str, df: pd.DataFrame, spikes: pd.DatetimeIndex) -> np.ndarray:
    if kind == "trend":
        s = R3.donchian48(df)
    elif kind == "disp":
        s = R3.new_displacement(df)
    else:
        s = R3.at_events(df, spikes)
    s = np.asarray(s, float)
    s[df.index < SHADOW_START] = 0
    return s


def run_once() -> pd.DataFrame:
    spikes = vix_spike_times()
    cache: dict[str, pd.DataFrame] = {}
    frames = []
    for name, markets, tf, kind, ex in RULES:
        for m in markets:
            if m not in cache:
                cache[m] = feeds.h1(m)
            df = H.frame(cache[m], tf)
            T = H.simulate(df, signal(kind, df, spikes), m, **ex)
            T.insert(0, "market", m)
            T.insert(0, "rule", name)
            T["last_candle"] = df.index[-1]
            frames.append(T)
    return pd.concat(frames, ignore_index=True)


def save(T: pd.DataFrame, ok: bool, note: str):
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    with sqlite3.connect(DB) as con:
        con.execute("CREATE TABLE IF NOT EXISTS runs (ts TEXT, ok INTEGER, trades INTEGER, note TEXT)")
        if ok:
            out = T.copy()
            for c in ("t", "t_exit", "last_candle"):
                out[c] = out[c].astype(str)
            out.to_sql("trades", con, if_exists="replace", index=False)
        con.execute("INSERT INTO runs VALUES (?, ?, ?, ?)",
                    (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), int(ok), len(T), note[:2000]))


def summary(T: pd.DataFrame) -> str:
    if T.empty:
        return f"no shadow trades yet (tracking from {SHADOW_START} UTC)"
    lines = []
    for rule, g in T.groupby("rule"):
        c = g[g.status == "closed"]
        lines.append(f"{rule}: {len(c)} closed, avg {c.r.mean():+.3f}R, total {c.r.sum():+.2f}R; "
                     f"{(g.status == 'open').sum()} open")
    return "\n".join(lines)


def main():
    try:
        T = run_once()
        save(T, True, "")
        print(summary(T))
    except Exception:
        note = traceback.format_exc()
        save(pd.DataFrame(), False, note)
        print(note, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
