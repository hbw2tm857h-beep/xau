"""Engine round 3 (research/ENGINE_ROUND3.md): the edge lab's four leads and four VIX rules,
judged on 2023-01-01 to 13 Nov 2026. Writes research/engine_round3.json.

Run: PYTHONPATH=. python research/engine_round3.py
"""
import json
import math
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from engine.lab import harness as H  # noqa: E402

HOLD = pd.Timestamp("2023-01-01")
HALF = pd.Timestamp("2025-01-01")
K = 8
INDICES = ["SPX500", "NAS100", "US30", "DE40"]
NON_CRYPTO = [m for m in H.MARKETS if m not in ("BTCUSD", "ETHUSD")]


# ---------------------------------------------------------------- VIX
def vix(raw: dict | None = None) -> pd.DataFrame:
    """Daily VIX family indexed by the time each close may be used: 22:00 UTC on its date.
    raw: optional {"VIX": DataFrame, "VIX3M": DataFrame} in Cboe's CSV layout (live feed);
    otherwise the copies in data/vix/."""
    out = None
    for name in ("VIX", "VIX3M"):
        d = raw[name].copy() if raw else pd.read_csv(os.path.join(ROOT, "data", "vix", f"{name}.csv"))
        d["date"] = pd.to_datetime(d["DATE"], format="%m/%d/%Y")
        s = d.set_index("date")["CLOSE"].rename(name.lower())
        out = s.to_frame() if out is None else out.join(s, how="left")
    out["sma10"] = out.vix.rolling(10).mean()
    out["med252"] = out.vix.rolling(252).median()
    out["spike"] = out.vix >= 1.10 * out.sma10
    out.index = out.index + pd.Timedelta(hours=22)
    return out


def spx_rv() -> pd.Series:
    """S&P 500 20-day realised volatility (annualised, in VIX points), indexed by the 22:00 UTC
    roll at which each daily close is complete."""
    h1 = H._read(H.FILES["SPX500"])
    day = h1.close.resample("1D", offset="22h").last().dropna()
    day.index = day.index + pd.Timedelta(days=1)          # label = end of the day bucket
    r = np.log(day).diff()
    return (r.rolling(20).std() * math.sqrt(252) * 100).rename("rv")


def daily_events(df: pd.DataFrame, when: pd.DatetimeIndex) -> np.ndarray:
    """Positions in df of the first candle starting at or after each time in `when`."""
    pos = df.index.searchsorted(when, side="left")
    return np.unique(pos[pos < len(df)])


def on_candles(df: pd.DataFrame, s: pd.Series) -> pd.Series:
    """Latest value of a 22:00-indexed daily series available at each candle's start."""
    return s.reindex(s.index.union(df.index)).ffill().reindex(df.index)


# ---------------------------------------------------------------- signals
def donchian48(df):
    h, l, c = df.high, df.low, df.close.to_numpy(float)
    ph = h.shift(1).rolling(48).max().to_numpy()
    pl = l.shift(1).rolling(48).min().to_numpy()
    pc = np.r_[np.nan, c[:-1]]
    with np.errstate(invalid="ignore"):
        up = (c > ph) & (pc <= ph)
        dn = (c < pl) & (pc >= pl)
    return np.where(up & ~dn, 1, np.where(dn & ~up, -1, 0))


def new_displacement(df):
    d = df.disp_dir.fillna(0).to_numpy()
    prev = np.r_[0, d[:-1]]
    return np.where((d != 0) & (d != prev), np.sign(d), 0)


def wti_eia(df):
    loc = df.index.tz_localize("UTC").tz_convert("America/New_York")
    body = (df.close - df.open).to_numpy(float) / df.atr.to_numpy(float)
    m = (loc.weekday == 2) & (loc.hour == 10) & (np.abs(body) >= 1.0)
    return np.where(m, np.sign(body), 0)


def at_events(df, times):
    s = np.zeros(len(df))
    s[daily_events(df, times)] = 1
    return s


# ---------------------------------------------------------------- scoring
def run(df, side, market, exit_kw, cost_mult=1.0):
    c0 = H.COST[market]
    H.COST[market] = c0 * cost_mult
    try:
        return H.simulate(df, side, market, **exit_kw)
    finally:
        H.COST[market] = c0


def pooled(markets, tf, signal_fn, exit_kw, cost_mult=1.0):
    frames = []
    for m in markets:
        df = H.build(m, tf)
        T = run(df, signal_fn(df, m), m, exit_kw, cost_mult)
        T["market"] = m
        frames.append(T)
    return pd.concat(frames, ignore_index=True)


def tstat(r):
    r = np.asarray(r, float)
    if len(r) < 2 or r.std(ddof=1) == 0:
        return None, None
    t = r.mean() / (r.std(ddof=1) / math.sqrt(len(r)))
    return t, 0.5 * math.erfc(t / math.sqrt(2))


def welch_p(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 2 or len(b) < 2:
        return None
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    if se == 0:
        return None
    return 0.5 * math.erfc(((a.mean() - b.mean()) / se) / math.sqrt(2))


def avg(x):
    return round(float(x.mean()), 4) if len(x) else None


def score(name, T, T15, new_rule, C=None):
    h = T[T.t >= HOLD]
    t, p = tstat(h.r)
    res = {"rule": name, "pre2023": {"n": int((T.t < HOLD).sum()), "avg": avg(T[T.t < HOLD].r)},
           "hold": {"n": len(h), "avg": avg(h.r), "gross": avg(h.r_gross), "t": None if t is None else round(t, 2),
                    "p": p, "win": round(float((h.r > 0).mean()), 3) if len(h) else None},
           "hold_2023_24": avg(h[h.t < HALF].r), "hold_2025_26": avg(h[h.t >= HALF].r),
           "hold_cost15": avg(T15[T15.t >= HOLD].r)}
    ok = (len(h) >= 40 and (res["hold"]["avg"] or 0) > 0 and p is not None and p < 0.05 / K
          and (res["hold_2023_24"] or 0) > 0 and (res["hold_2025_26"] or 0) > 0 and (res["hold_cost15"] or 0) > 0)
    if new_rule:
        ok = ok and (res["pre2023"]["avg"] or 0) > 0
    if C is not None:
        ch = C[C.t >= HOLD]
        wp = welch_p(h.r, ch.r)
        res["control"] = {"hold_n": len(ch), "hold_avg": avg(ch.r), "pre2023_avg": avg(C[C.t < HOLD].r), "welch_p": wp}
        ok = ok and wp is not None and wp < 0.05 and (res["hold"]["avg"] or 0) > (res["control"]["hold_avg"] or 0)
    res["pass"] = bool(ok)
    return res


def main():
    V = vix()
    rv = spx_rv()
    V = V.join(rv.reindex(V.index, method="ffill"))
    V["vrp"] = V.vix - V.rv
    all_days = V.index
    spike_days = V.index[V.spike.fillna(False).to_numpy()]
    vrp_days = V.index[((V.vrp >= 4) & (V.vix <= V.vix3m)).fillna(False).to_numpy()]
    calm = (V.vix < V.med252).astype(float).where(V.med252.notna())

    trend = dict(stop_atr=3.0, target_r=None, max_bars=48)
    rules = [
        ("1 BTC trend", ["BTCUSD"], "1h", lambda df, m: donchian48(df), trend, False, None),
        ("2 ETH trend", ["ETHUSD"], "1h", lambda df, m: donchian48(df), trend, False, None),
        ("3 Displacement continuation, wide stop (13 markets, 4h)", H.MARKETS, "4h",
         lambda df, m: new_displacement(df), dict(stop_atr=2.0, target_r=2.0, max_bars=30), False, None),
        ("4 WTI inventory candle", ["WTI"], "1h", lambda df, m: wti_eia(df),
         dict(stop_atr=1.5, target_r=None, max_bars=24), False, None),
        ("5 VIX spike, buy indices", INDICES, "4h", lambda df, m: at_events(df, spike_days),
         dict(stop_atr=6.0, target_r=None, max_bars=30), True, lambda df, m: at_events(df, all_days)),
        ("6 Calm-VIX breakouts (11 markets, 1h)", NON_CRYPTO, "1h",
         lambda df, m: donchian48(df) * (on_candles(df, calm).fillna(0).to_numpy() == 1), trend, True, None),
        ("7 Variance premium, buy indices", INDICES, "4h", lambda df, m: at_events(df, vrp_days),
         dict(stop_atr=3.0, target_r=None, max_bars=6), True, lambda df, m: at_events(df, all_days)),
        ("8 VIX spike, buy gold", ["XAUUSD"], "4h", lambda df, m: at_events(df, spike_days),
         dict(stop_atr=6.0, target_r=None, max_bars=30), True, lambda df, m: at_events(df, all_days)),
    ]
    out = []
    for name, mk, tf, fn, ex, new_rule, ctrl in rules:
        T = pooled(mk, tf, fn, ex)
        T15 = pooled(mk, tf, fn, ex, 1.5)
        C = pooled(mk, tf, ctrl, ex) if ctrl else None
        res = score(name, T, T15, new_rule, C)
        res["per_market_hold"] = {m: avg(T[(T.market == m) & (T.t >= HOLD)].r) for m in mk}
        out.append(res)
        hd = res["hold"]
        print(f"{name[:52]:52s} pre n={res['pre2023']['n']:5d} avg={res['pre2023']['avg']} | hold n={hd['n']:4d} "
              f"avg={hd['avg']} gross={hd['gross']} t={hd['t']} | 23-24={res['hold_2023_24']} 25-26={res['hold_2025_26']} "
              f"1.5x={res['hold_cost15']}" + (f" | ctrl={res['control']['hold_avg']} welch p={res['control']['welch_p']:.3g}"
                                               if C is not None and res['control']['welch_p'] is not None else "")
              + ("  PASS" if res["pass"] else ""), flush=True)
    with open(os.path.join(ROOT, "research", "engine_round3.json"), "w") as f:
        json.dump({"K": K, "bar_p": 0.05 / K, "results": out}, f, indent=1, default=str)
    print(f"\n{sum(r['pass'] for r in out)} of {K} rules passed")


if __name__ == "__main__":
    main()
