"""The edge lab: one shared harness for every research agent (research/lab/PROTOCOL.md).

Agents get data and run tests ONLY through this module, so every idea is judged with the
same candles, costs, simulator and ledger, and none of them can see the sealed years.

Periods (hourly and 4-hour charts, 13 markets):
  discovery   start .. 2018-12-31
  validation  2019-01-01 .. 2022-12-31
  sealed      2023-01-01 .. end      <- only research/lab/gate.py opens this, once

Data available to agents stops at 2022-12-31; load() never returns later candles.
"""
from __future__ import annotations

import json
import math
import os
import time
from typing import Callable

import numpy as np
import pandas as pd

from engine.features.desk import confluence, desk, resample

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(ROOT, ".cache", "lab")
LEDGER = os.path.join(ROOT, "research", "lab", "ledger.jsonl")
VAL_START, SEALED_START = pd.Timestamp("2019-01-01"), pd.Timestamp("2023-01-01")

FILES = {"XAUUSD": ["data/xauusd_h1_2008_2015.csv", "data/xauusd_h1.csv"], "XAGUSD": ["data/xagusd_h1.csv"],
         "EURUSD": ["data/eurusd_h1.csv"], "GBPUSD": ["data/gbpusd_h1.csv"], "USDJPY": ["data/usdjpy_h1.csv"],
         "AUDUSD": ["data/audusd_h1.csv"], "BTCUSD": ["data/markets/btcusd_h1.csv.gz"],
         "ETHUSD": ["data/markets/ethusd_h1.csv.gz"], "NAS100": ["data/markets/usatechidxusd_h1.csv.gz"],
         "US30": ["data/markets/usa30idxusd_h1.csv.gz"], "SPX500": ["data/markets/usa500idxusd_h1.csv.gz"],
         "DE40": ["data/markets/deuidxeur_h1.csv.gz"], "WTI": ["data/markets/lightcmdusd_h1.csv.gz"]}
# round-trip cost in price: OANDA demo spreads measured 8 Dec 2026 where available, otherwise
# typical retail spreads (stated assumptions)
COST = {"XAUUSD": 0.46, "XAGUSD": 0.035, "EURUSD": 0.00008, "GBPUSD": 0.00012, "USDJPY": 0.012,
        "AUDUSD": 0.0001, "BTCUSD": 20.0, "ETHUSD": 2.0, "NAS100": 2.8, "US30": 3.5, "SPX500": 0.6,
        "DE40": 2.0, "WTI": 0.04}
MARKETS = list(FILES)


def _read(paths):
    frames = []
    for p in paths:
        df = pd.read_csv(os.path.join(ROOT, p))
        df["t"] = pd.to_datetime(df.iloc[:, 0])
        frames.append(df[["t", "open", "high", "low", "close"]])
    df = pd.concat(frames).drop_duplicates("t").sort_values("t").set_index("t")
    return df[df.high > df.low]


def _extras(df: pd.DataFrame, R: pd.DataFrame, day: pd.DataFrame) -> pd.DataFrame:
    """Session, calendar, previous-day levels, sweeps, recent returns, volatility rank."""
    h, l, c = df.high.to_numpy(), df.low.to_numpy(), df.close.to_numpy()
    atr = R["atr"].to_numpy()
    X = pd.DataFrame(index=df.index)
    X["hour"] = df.index.hour
    X["weekday"] = df.index.weekday
    # previous completed day's high/low/close (day rolls 22:00 UTC)
    pd_ = day[["high", "low", "close"]].shift(1)
    pd_.index = day.index
    m = pd_.reindex(df.index, method="ffill")
    X["pdh"], X["pdl"], X["pdc"] = m.high.to_numpy(), m.low.to_numpy(), m.close.to_numpy()
    X["dist_pdh_atr"] = (X.pdh - c) / atr
    X["dist_pdl_atr"] = (c - X.pdl) / atr
    X["sweep_pdh"] = (h > X.pdh) & (c < X.pdh)
    X["sweep_pdl"] = (l < X.pdl) & (c > X.pdl)
    for n in (1, 5, 20, 100):
        X[f"ret{n}_atr"] = (pd.Series(c) - pd.Series(c).shift(n)).to_numpy() / atr
    X["atr_rank100"] = pd.Series(atr).rolling(100).rank(pct=True).to_numpy()
    X["body_atr"] = (df.close - df.open).to_numpy() / atr
    X["range_atr"] = (h - l) / atr
    return X


def build(market: str, tf: str) -> pd.DataFrame:
    """OHLC + every desk reading + confluence votes + extras, for the whole history (cached).
    Internal: agents use load()."""
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, f"{market}_{tf}.pkl")
    if os.path.exists(path):
        return pd.read_pickle(path)
    out = frame(_read(FILES[market]), tf)
    out.to_pickle(path)
    return out


def frame(h1: pd.DataFrame, tf: str) -> pd.DataFrame:
    """OHLC + desk readings + votes + extras from any hourly candles (files or a live feed)."""
    day = resample(h1, "1D", offset="22h")
    sig = h1 if tf == "1h" else resample(h1, tf)
    R = desk(sig, tf, day)
    V = confluence(R).add_prefix("v_")
    out = pd.concat([sig, R, V, _extras(sig, R, day)], axis=1)
    return out.loc[:, ~out.columns.duplicated()]


def load(market: str, tf: str = "1h") -> pd.DataFrame:
    """Everything an agent may see: candles and readings up to 2022-12-31 only."""
    df = build(market, tf)
    return df[df.index < SEALED_START].copy()


# ---------------------------------------------------------------- simulation
def _first_hit(o, h, l, side, stop, target):
    hs = (l <= stop) if side == 1 else (h >= stop)
    ht = (h >= target) if side == 1 else (l <= target)
    if hs and ht:
        ds, dt = abs(o - stop), abs(o - target)
        return "both", (dt / (ds + dt) if ds + dt > 0 else 0.5)
    return ("stop" if hs else "target" if ht else None), None


def simulate(df: pd.DataFrame, side: np.ndarray, market: str, stop_atr: float = 1.0, target_r: float = 2.0,
             max_bars: int = 24, stop_level: np.ndarray | None = None, trail_be_at_r: float | None = None) -> pd.DataFrame:
    """Enter at the close of each candle where side is +1 (buy) or -1 (sell), one trade at a
    time. Stop: stop_level if given (price), else stop_atr x ATR 14 from entry. Target:
    target_r x risk (None = no target, exit by time). Exit at the close of the max_bars-th
    candle otherwise. Optional: move the stop to entry once price reaches trail_be_at_r x risk.
    Stop/target touched in the same candle: expected exit from a random walk from the open
    (no edge on random walks). Costs: one round trip of COST[market] per trade. A trade still
    running at the last candle is marked status "open", valued at that candle's close."""
    o, h, l, c = (df[x].to_numpy(float) for x in ("open", "high", "low", "close"))
    atr = df["atr"].to_numpy(float)
    cost = COST[market]
    rows, i, n = [], 0, len(df)
    side = np.asarray(side)
    while i < n - 1:
        s = int(side[i]) if np.isfinite(side[i]) else 0
        if s == 0 or not np.isfinite(atr[i]) or atr[i] <= 0:
            i += 1
            continue
        e = c[i]
        st = stop_level[i] if stop_level is not None else e - s * stop_atr * atr[i]
        risk = (e - st) * s
        if not np.isfinite(risk) or risk <= 0:
            i += 1
            continue
        tg = e + s * target_r * risk if target_r is not None else None
        px, j = None, i
        moved = False
        for j in range(i + 1, min(i + 1 + max_bars, n)):
            hit, p = _first_hit(o[j], h[j], l[j], s, st, tg if tg is not None else (np.inf if s == 1 else -np.inf))
            if hit == "both":
                px = p * st + (1 - p) * tg
            elif hit == "stop":
                px = st if ((o[j] > st) if s == 1 else (o[j] < st)) else o[j]
            elif hit == "target":
                px = tg
            if px is not None:
                break
            if trail_be_at_r is not None and not moved and ((h[j] - e) * s if s == 1 else (e - l[j])) >= trail_be_at_r * risk:
                st, moved = e, True
        status = "closed"
        if px is None:
            j = min(i + max_bars, n - 1)
            px = c[j]
            status = "open" if i + max_bars > n - 1 else "closed"
        rows.append({"t": df.index[i], "side": s, "r": ((px - e) * s - cost) / risk, "r_gross": (px - e) * s / risk,
                     "entry": e, "stop": e - s * risk, "t_exit": df.index[j], "exit": px, "status": status})
        i = j + 1
    return pd.DataFrame(rows, columns=["t", "side", "r", "r_gross", "entry", "stop", "t_exit", "exit", "status"])


def stats(T: pd.DataFrame) -> dict:
    def one(x):
        r = x.r.to_numpy()
        n = len(r)
        if n < 2:
            return {"n": n, "avg": float(r.mean()) if n else None, "t": None, "win": None, "pf": None}
        sd = r.std(ddof=1)
        pos, neg = r[r > 0].sum(), -r[r < 0].sum()
        return {"n": n, "avg": round(float(r.mean()), 4), "t": round(float(r.mean() / (sd / math.sqrt(n))), 2) if sd > 0 else None,
                "win": round(float((r > 0).mean()), 3), "pf": round(float(pos / neg), 2) if neg > 0 else None,
                "gross": round(float(x.r_gross.mean()), 4)}
    return {"disc": one(T[T.t < VAL_START]), "val": one(T[(T.t >= VAL_START) & (T.t < SEALED_START)])}


def survives(s: dict, min_disc: int = 150, min_val: int = 80) -> bool:
    """The bar a candidate must clear before the gate (research/lab/PROTOCOL.md)."""
    d, v = s["disc"], s["val"]
    return (d["n"] >= min_disc and (d["avg"] or 0) > 0 and v["n"] >= min_val and (v["avg"] or 0) > 0
            and (v["t"] or 0) >= 2.0)


def record(agent: str, name: str, family: str, description: str, market: str, tf: str, params: dict, s: dict) -> bool:
    """Append one tested idea to the ledger (every test is recorded, pass or fail)."""
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    ok = survives(s)
    with open(LEDGER, "a") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "agent": agent, "name": name, "family": family,
                            "description": description, "market": market, "tf": tf, "params": params, "stats": s,
                            "survives": ok}, default=str) + "\n")
    return ok


def test(agent: str, name: str, family: str, description: str, market: str, tf: str,
         signal: Callable[[pd.DataFrame], np.ndarray], **exit_kw) -> dict:
    """Load, signal, simulate, score and record in one call. signal(df) returns +1/-1/0 per
    candle using only information up to and including that candle's close."""
    df = load(market, tf)
    side = np.nan_to_num(np.asarray(signal(df), dtype=float))
    stop_level = exit_kw.pop("stop_level_fn", None)
    T = simulate(df, side, market, stop_level=stop_level(df) if stop_level else None, **exit_kw)
    s = stats(T)
    ok = record(agent, name, family, description, market, tf, exit_kw, s)
    return {"name": name, "market": market, "tf": tf, "survives": ok, **s}
