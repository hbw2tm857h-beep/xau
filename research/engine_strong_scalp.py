"""Engine round 1: scalping the strong high / strong low (pre-registered in
research/ENGINE_STRONG_SCALP.md). Reads data/m1/<market>.csv.gz (research/engine_fetch_m1.py),
builds 5-minute candles from them, runs Lumn Desk's structure (engine/features/structure.py)
and simulates the three setups with both exits, after costs. Writes
research/engine_strong_scalp_results.json and prints the table.
"""
import json
import math
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from engine.features.structure import lumn_structure  # noqa: E402

COST = {"XAUUSD": 0.30, "BTCUSD": 20.0, "NAS100": 1.5, "US30": 3.0, "EURUSD": 0.00012}
MAX_BARS = 60
TESTS = 60


def load(market: str, tf: str) -> pd.DataFrame:
    df = pd.read_csv(os.path.join(ROOT, "data", "m1", f"{market.lower()}.csv.gz"), parse_dates=["t"])
    df = df.sort_values("t").drop_duplicates("t").set_index("t")
    if tf == "M5":
        df = df.resample("5min", label="left", closed="left").agg(
            {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    return df


def _first_hit(o, h, l, side, stop, target):
    """Which level a 1-minute candle reached: ('stop'|'target'|'both'|None, p_stop). When it
    touched both, the order inside the minute is unknown; p_stop is the chance the stop came
    first for a random walk starting at the open (gambler's ruin: the target's distance over
    the sum of both distances), and the trade is booked at the expected exit price. Both
    simpler rules were biased on a random walk (stop always first -0.18R, nearer level first
    -0.08R)."""
    hs = (l <= stop) if side == 1 else (h >= stop)
    ht = (h >= target) if side == 1 else (l <= target)
    if hs and ht:
        ds, dt = abs(o - stop), abs(o - target)
        return "both", (dt / (ds + dt) if ds + dt > 0 else 0.5)
    return ("stop" if hs else "target" if ht else None), None


def simulate(df: pd.DataFrame, S: pd.DataFrame, setup: str, exit_: str, cost: float,
             m1: pd.DataFrame | None = None, fill_target: bool = False) -> list[dict]:
    """Setups are read on the closes of df's candles; orders and trades are managed on the
    1-minute candles that follow (m1; df itself when it is the 1-minute frame). A trade is
    closed at the close of the 60th signal-timeframe candle if neither level is hit."""
    m1 = df if m1 is None else m1
    mo, mh, ml, mc = (m1[x].to_numpy(float) for x in ("open", "high", "low", "close"))
    mt = m1.index
    h, l, c = (df[x].to_numpy(float) for x in ("high", "low", "close"))
    d, sH, sL, sid, atr = (S[x].to_numpy() for x in ("dir", "sH", "sL", "struct_id", "atr"))
    # the 1-minute candle on which each signal candle closes
    step = (df.index[1] - df.index[0]) if len(df) > 1 else pd.Timedelta("1min")
    step = min(step, pd.Timedelta("5min"))
    close_at = np.searchsorted(mt.values, (df.index + step - pd.Timedelta("1min")).values, side="left")
    sig_at = {int(j): i for i, j in enumerate(close_at) if j < len(m1) and mt[j] == df.index[i] + step - pd.Timedelta("1min")}
    max_minutes = MAX_BARS * int(step / pd.Timedelta("1min"))
    trades, pos, pend = [], None, None
    dipped, p3_used = -1, -1

    def close_trade(px, j):
        risk = abs(pos["entry"] - pos["stop"])
        trades.append({"t": pos["t"], "side": pos["side"], "r_gross": (px - pos["entry"]) * pos["side"] / risk,
                       "r": ((px - pos["entry"]) * pos["side"] - cost) / risk, "minutes": j - pos["j"], "risk": risk})

    for j in range(len(m1)):
        if pos is not None and j > pos["j"]:
            hit, p_stop = _first_hit(mo[j], mh[j], ml[j], pos["side"], pos["stop"], pos["target"])
            if hit == "both":
                close_trade(p_stop * pos["stop"] + (1 - p_stop) * pos["target"], j)
                pos = None
            elif hit == "stop":
                st = pos["stop"]
                gap = (mo[j] < st) if pos["side"] == 1 else (mo[j] > st)
                close_trade(mo[j] if gap else st, j)
                pos = None
            elif hit == "target":
                close_trade(pos["target"], j)
                pos = None
            elif j - pos["j"] >= max_minutes:
                close_trade(mc[j], j)
                pos = None
        if pend is not None and pos is None and j > pend["j"]:
            s_, L = pend["side"], pend["level"]
            if (ml[j] <= L) if s_ == 1 else (mh[j] >= L):
                e = min(L, mo[j]) if s_ == 1 else max(L, mo[j])
                if (e - pend["stop"]) * s_ <= 0:
                    # price opened at or beyond the stop: the order would be stopped at once
                    pend = None
                    continue
                tg = pend["weak"] if exit_ == "weak" else e + s_ * 1.5 * abs(e - pend["stop"])
                pos = {"side": s_, "entry": e, "stop": pend["stop"], "target": tg, "j": j, "t": mt[j]}
                pend = None
                # the rest of the fill candle: the stop lies beyond the limit, so a touch of it
                # came after the fill; the target may have been touched before the fill (the
                # candle's high can precede its dip to the limit), so it is not counted here
                if (ml[j] <= pos["stop"]) if s_ == 1 else (mh[j] >= pos["stop"]):
                    close_trade(pos["stop"], j)
                    pos = None
                elif fill_target and ((mh[j] >= tg) if s_ == 1 else (ml[j] <= tg)):
                    # optimistic bound: the target touch on the fill minute came after the fill
                    close_trade(tg, j)
                    pos = None
        i = sig_at.get(j)
        if i is None:
            continue
        if pend is not None and sid[i] != pend["sid"]:
            pend = None
        if pos is not None or pend is not None:
            continue
        if d[i] not in (1, 2) or not np.isfinite(atr[i]) or not (sH[i] - sL[i] >= atr[i]):
            continue
        s = 1 if d[i] == 2 else -1
        rng = sH[i] - sL[i]
        strong = sL[i] if s == 1 else sH[i]
        weak = sH[i] if s == 1 else sL[i]
        line = strong + s * 0.25 * rng
        stop = strong - s * 0.1 * atr[i]
        if setup == "P1":
            pend = {"side": s, "level": line, "stop": stop, "weak": weak, "sid": sid[i], "j": j}
        elif setup == "P2":
            in_zone = (l[i] <= line) if s == 1 else (h[i] >= line)
            lost = (c[i] < strong) if s == 1 else (c[i] > strong)
            back = (c[i] > line) if s == 1 else (c[i] < line)
            if lost:
                dipped = -1
            elif dipped == sid[i] and back:
                e = c[i]
                tg = weak if exit_ == "weak" else e + s * 1.5 * abs(e - stop)
                if (tg - e) * s > 0 and (e - stop) * s > 0:
                    pos = {"side": s, "entry": e, "stop": stop, "target": tg, "j": j, "t": mt[j]}
                dipped = -1
            elif in_zone:
                dipped = sid[i]
        elif setup == "P3":
            lost = (c[i] < strong) if s == 1 else (c[i] > strong)
            if lost and p3_used != sid[i]:
                p3_used = sid[i]
                e, side = c[i], -s
                st = (h[max(0, i - 2):i + 1].max() + 0.1 * atr[i]) if side == -1 else (l[max(0, i - 2):i + 1].min() - 0.1 * atr[i])
                risk = abs(e - st)
                if risk > 0:
                    mult = 1.5 if exit_ == "1.5R" else 3.0
                    pos = {"side": side, "entry": e, "stop": st, "target": e + side * mult * risk, "j": j, "t": mt[j]}
    return trades


def stats(r: np.ndarray) -> dict:
    n = len(r)
    if n < 2:
        return {"n": int(n), "avg": float(r.mean()) if n else None, "t": None, "p": None}
    m, sd = r.mean(), r.std(ddof=1)
    tv = m / (sd / math.sqrt(n)) if sd > 0 else 0.0
    p = 0.5 * math.erfc(tv / math.sqrt(2))     # one-sided, normal approximation
    return {"n": int(n), "avg": round(float(m), 4), "t": round(float(tv), 2), "p": float(p)}


def run():
    rows = []
    for market in COST:
        path = os.path.join(ROOT, "data", "m1", f"{market.lower()}.csv.gz")
        if not os.path.exists(path):
            print(market, "no data")
            continue
        for tf in ("M1", "M5"):
            df = load(market, tf)
            m1 = load(market, "M1") if tf == "M5" else None
            S = lumn_structure(df)
            t0, t1 = df.index[0], df.index[-1]
            cut = t0 + (t1 - t0) * 0.6
            mid = cut + (t1 - cut) / 2
            for setup, exits in (("P1", ("weak", "1.5R")), ("P2", ("weak", "1.5R")), ("P3", ("1.5R", "3R"))):
                for ex in exits:
                    T = pd.DataFrame(simulate(df, S, setup, ex, COST[market], m1))
                    if T.empty:
                        rows.append({"market": market, "tf": tf, "setup": setup, "exit": ex, "trades": 0})
                        continue
                    disc, hold = T[T.t < cut], T[T.t >= cut]
                    h1, h2 = hold[hold.t < mid], hold[hold.t >= mid]
                    sd, sh = stats(disc.r.to_numpy()), stats(hold.r.to_numpy())
                    ok = (sh["n"] >= 100 and (sd["avg"] or 0) > 0 and (sh["avg"] or 0) > 0
                          and len(h1) and len(h2) and h1.r.mean() > 0 and h2.r.mean() > 0
                          and sh["p"] is not None and sh["p"] < 0.05 / TESTS)
                    opt = None
                    if setup == "P1":
                        To = pd.DataFrame(simulate(df, S, setup, ex, COST[market], m1, fill_target=True))
                        opt = {"disc_avg": round(float(To[To.t < cut].r.mean()), 4), "hold_avg": round(float(To[To.t >= cut].r.mean()), 4)}
                    rows.append({"market": market, "tf": tf, "setup": setup, "exit": ex,
                                 "disc": sd, "hold": sh, "p1_optimistic": opt,
                                 "hold_gross_avg": round(float(hold.r_gross.mean()), 4) if len(hold) else None,
                                 "disc_gross_avg": round(float(disc.r_gross.mean()), 4) if len(disc) else None,
                                 "hold_halves": [round(float(h1.r.mean()), 4) if len(h1) else None,
                                                 round(float(h2.r.mean()), 4) if len(h2) else None],
                                 "median_risk": float(T.risk.median()), "cost_in_r": round(COST[market] / float(T.risk.median()), 3),
                                 "win_rate_hold": round(float((hold.r > 0).mean()), 3) if len(hold) else None,
                                 "pass": bool(ok)})
                    r = rows[-1]
                    print(f"{market:7s} {tf} {setup} {ex:5s} disc n={sd['n']:5d} avg={sd['avg']} | hold n={sh['n']:5d} avg={sh['avg']} "
                          f"gross={r['hold_gross_avg']} p={sh['p'] if sh['p'] is None else round(sh['p'], 5)} cost/risk={r['cost_in_r']} "
                          f"{'opt=' + str(opt['hold_avg']) if opt else ''} {'PASS' if ok else ''}", flush=True)
    with open(os.path.join(ROOT, "research", "engine_strong_scalp_results.json"), "w") as f:
        json.dump(rows, f, indent=1, default=str)
    return rows


if __name__ == "__main__":
    run()
