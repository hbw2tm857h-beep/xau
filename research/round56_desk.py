"""Round 56: Lumn Desk's momentum, volatility, displacement and conditions readings
on gold (research/DESK56.md, pre-registered).

Part A tests six fixed filters on the live trend trades. Part B tests one fixed
displacement-continuation rule with the Aurum simulator and cost model. Every
reading at hourly candle i uses candles up to i only.
"""
import json
import math
import os
import statistics as st
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import round37_new_inputs as R37  # noqa: E402
import round50_confirmation as R50  # noqa: E402
import signals as S  # noqa: E402
import srsmc_v2 as V2  # noqa: E402
from aurum import data as D  # noqa: E402
from aurum import simulator as SIM  # noqa: E402

UTC = timezone.utc
PERIODS = [("2008-15", 2008, 2016), ("2016-24", 2016, 2025), ("2025-26", 2025, 2030)]
FILTERS = ["A1", "A2", "A3", "A4", "A5", "A6"]
ALPHA_A = 0.05 / len(FILTERS)
WARM = 300


# ---------------------------------------------------------------- readings
def percentrank_prev(x, n):
    """TradingView ta.percentrank: share of the previous n values <= the current one."""
    out = np.full(len(x), np.nan)
    for i in range(n, len(x)):
        w = x[i - n:i]
        if np.isfinite(x[i]) and np.isfinite(w).all():
            out[i] = 100.0 * np.mean(w <= x[i])
    return out


def pstdev(x, n):
    out = np.full(len(x), np.nan)
    for i in range(n - 1, len(x)):
        out[i] = np.std(x[i - n + 1:i + 1])
    return out


def ny_hours(times):
    idx = pd.DatetimeIndex(times)
    if idx.tz is None:
        idx = idx.tz_localize("UTC")
    return idx.tz_convert("America/New_York").hour.values


def htf_dir(times, o, h, l, c):
    """smc_v2 direction on completed 4-hour UTC blocks, mapped to each hourly candle."""
    keys = [(pd.Timestamp(t).date(), pd.Timestamp(t).hour // 4) for t in times]
    blocks, last = [], None
    for i, k in enumerate(keys):
        if k != last:
            blocks.append([o[i], h[i], l[i], c[i]]); last = k
        else:
            b = blocks[-1]; b[1] = max(b[1], h[i]); b[2] = min(b[2], l[i]); b[3] = c[i]
    arr = np.array(blocks)
    d4 = V2.smc_v2({"o": arr[:, 0], "h": arr[:, 1], "l": arr[:, 2], "c": arr[:, 3]})["dir"]
    out, j, last = np.zeros(len(c), int), -1, None
    for i, k in enumerate(keys):
        if k != last:
            j += 1; last = k
        done = i + 1 >= len(c) or keys[i + 1] != k
        out[i] = d4[j] if done else (d4[j - 1] if j >= 1 else 0)
    return out


def inversion_gaps(fvgs, c, n, keep=4):
    """Lumn Desk's IFVG: a gap a candle closes through flips sides; spent on a close back."""
    born = {}
    for g in fvgs:
        e = g[4]
        if e is None or e >= n:
            continue
        if g[0] == 1 and c[e] < g[1]:
            born.setdefault(e, []).append([-1, g[1], g[2]])
        elif g[0] == -1 and c[e] > g[2]:
            born.setdefault(e, []).append([1, g[1], g[2]])
    live, per_bar = [], [None] * n
    for i in range(n):
        live = [z for z in live if not (z[0] == 1 and c[i] < z[1]) and not (z[0] == -1 and c[i] > z[2])]
        for z in born.get(i, []):
            live.append(z)
            while len(live) > keep:
                live.pop(0)
        per_bar[i] = list(live)
    return per_bar


def desk_states(times, o, h, l, c):
    n = len(c)
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
    atr_sma = R50.sma(tr, 14)
    atr_w = R50.rma(tr, 14)
    # squeeze (Bollinger multiplier 2.0, as on the desk) and its momentum
    basis = R50.sma(c, 20)
    dev = 2.0 * pstdev(c, 20)
    kc = 1.5 * R50.sma(tr, 20)
    sqz = dev < kc
    mid = ((R50.rolling(h, 20, np.max) + R50.rolling(l, 20, np.min)) / 2 + basis) / 2
    mom = R50.linreg_last(np.nan_to_num(c - mid), 20)
    # WaveTrend
    ap = (h + l + c) / 3
    esa = R50.ema(ap, 10)
    dd = R50.ema(abs(ap - esa), 10)
    ci = np.where(dd == 0, 0, (ap - esa) / (0.015 * np.where(dd == 0, 1, dd)))
    wt1 = R50.ema(ci, 21)
    wt2 = R50.sma(wt1, 4)
    prev = lambda x: np.r_[x[0], x[:-1]]
    wt_up = (wt1 > wt2) & (prev(wt1) <= prev(wt2))
    wt_dn = (wt1 < wt2) & (prev(wt1) >= prev(wt2))
    mom_up = mom > 0
    mom_rising = mom > prev(mom)
    mom_strong = mom_up == mom_rising
    am = np.abs(mom)
    peak = am >= R50.rolling(am, 100, np.max)
    since, last_peak = np.full(n, 999), -10_000
    for i in range(n):
        if peak[i]:
            last_peak = i
        since[i] = i - last_peak
    exhausted = ((since <= 3) & ~mom_strong) | ((prev(wt1) > 53) & wt_dn) | ((prev(wt1) < -53) & wt_up)
    pr = percentrank_prev(atr_w, 100)
    fired = prev(sqz) & ~sqz
    compress = sqz | (np.nan_to_num(pr, nan=100) <= 20)
    expand = fired | ((atr_w > prev(atr_w)) & (h - l > 1.5 * atr_w))
    # structure, gaps and displacement
    sm = V2.smc_v2({"o": o, "h": h, "l": l, "c": c})
    d1 = sm["dir"]
    broke = (sm["bos"] != 0) | (sm["choch"] != 0)
    raw_bull = np.zeros(n, bool); raw_bear = np.zeros(n, bool)
    raw_bull[2:] = l[2:] - h[:-2] >= 0.1 * atr_sma[2:]
    raw_bear[2:] = l[:-2] - h[2:] >= 0.1 * atr_sma[2:]
    rng = h - l
    big = (rng > 0) & (abs(c - o) >= 1.5 * atr_w)
    disp_bull = big & (c > o) & (h - c <= 0.25 * rng) & (raw_bull | (broke & (d1 == 2)))
    disp_bear = big & (c < o) & (c - l <= 0.25 * rng) & (raw_bear | (broke & (d1 == 1)))
    hold_dir = np.zeros(n, int)
    ddir, dat, dmid = 0, -10_000, np.nan
    for i in range(n):
        if disp_bull[i] or disp_bear[i]:
            ddir, dat, dmid = (1 if disp_bull[i] else -1), i, (h[i] + l[i]) / 2
        if ddir != 0 and i - dat <= 20 and (c[i] > dmid if ddir == 1 else c[i] < dmid):
            hold_dir[i] = ddir
    # zones: live gaps and inversion gaps
    gaps = sm["fvgs"]
    zone_long = np.zeros(n, bool); zone_short = np.zeros(n, bool)
    starts = {}
    for g in gaps:
        starts.setdefault(g[3], []).append(g)
    live = []
    for i in range(n):
        live = [g for g in live if g[4] is None or g[4] > i]
        live.extend(starts.get(i, []))
        for g in live:
            if h[i] >= g[1] and l[i] <= g[2]:
                if g[0] == 1:
                    zone_long[i] = True
                else:
                    zone_short[i] = True
    for i, zs in enumerate(inversion_gaps(gaps, c, n)):
        for z in zs:
            if h[i] >= z[1] and l[i] <= z[2]:
                if z[0] == 1:
                    zone_long[i] = True
                else:
                    zone_short[i] = True
    span = sm["s_high"] - sm["s_low"]
    zpos = np.where(span > 0, (c - sm["s_low"]) / np.where(span > 0, span, 1), np.nan)
    hours = ny_hours(times)
    warm = np.arange(n) >= WARM
    return {
        "mom_up": mom_up, "mom_strong": mom_strong, "exhausted": exhausted,
        "compress": compress, "expand": expand, "disp_bull": disp_bull & warm, "disp_bear": disp_bear & warm,
        "hold_dir": hold_dir, "d1": d1, "d4": htf_dir(times, o, h, l, c), "zpos": zpos,
        "zone_long": zone_long, "zone_short": zone_short, "session": (hours >= 7) & (hours <= 9),
        "atr_w": atr_w, "warm": warm,
    }


def conditions(s, i, d):
    want = 2 if d == 1 else 1
    z = s["zpos"][i]
    pts = [
        s["d1"][i] == want,
        s["d4"][i] == want,
        bool(np.isfinite(z) and (z < 0.5 if d == 1 else z > 0.5)),
        bool(s["zone_long"][i] if d == 1 else s["zone_short"][i]),
        bool((s["mom_up"][i] if d == 1 else not s["mom_up"][i]) and not s["exhausted"][i]),
        bool(not s["compress"][i] or s["expand"][i]),
        bool(s["session"][i]),
    ]
    return sum(pts)


def keep(s, code, i, d):
    if code == "A1":
        return bool((s["mom_up"][i] if d == 1 else not s["mom_up"][i]) and s["mom_strong"][i])
    if code == "A2":
        return not bool(s["exhausted"][i])
    if code == "A3":
        return bool(not s["compress"][i] or s["expand"][i])
    if code == "A4":
        return s["hold_dir"][i] == d
    if code == "A5":
        return conditions(s, i, d) >= 6
    if code == "A6":
        return conditions(s, i, d) >= 4
    raise ValueError(code)


# ---------------------------------------------------------------- statistics
def welch_one_sided(a, b):
    if len(a) < 2 or len(b) < 2:
        return float("nan"), 1.0
    va, vb = st.variance(a) / len(a), st.variance(b) / len(b)
    t = (st.mean(a) - st.mean(b)) / math.sqrt(va + vb) if va + vb > 0 else 0.0
    return st.mean(a) - st.mean(b), 0.5 * math.erfc(t / math.sqrt(2))


def summary(rs):
    if not rs:
        return {"n": 0}
    rs = list(rs)
    wins = [r for r in rs if r > 0]
    losses = [-r for r in rs if r < 0]
    eq = np.cumsum(rs)
    dd = float(np.max(np.maximum.accumulate(np.r_[0, eq])[1:] - eq)) if len(eq) else 0.0
    return {
        "n": len(rs), "win": round(len(wins) / len(rs), 3), "avg_r": round(st.mean(rs), 3),
        "pf": round(sum(wins) / sum(losses), 2) if losses else None, "total_r": round(sum(rs), 1),
        "max_dd_r": round(dd, 1),
        "dist": {"below_-1": round(np.mean([r < -1 for r in rs]), 3), "-1_to_0": round(np.mean([-1 <= r <= 0 for r in rs]), 3),
                 "0_to_1": round(np.mean([0 < r <= 1 for r in rs]), 3), "above_1": round(np.mean([r > 1 for r in rs]), 3)},
    }


def year(t):
    return pd.Timestamp(t).year


# ---------------------------------------------------------------- part A
def part_a(new, old, s_new, s_old):
    out = {"baseline": {"2008-26": summary([t["r"] for t in new]), "2004-07": summary([t["r"] for t in old])}}
    for name, lo, hi in PERIODS:
        out["baseline"][name] = summary([t["r"] for t in new if lo <= year(t["t"]) < hi])
    for code in FILTERS:
        kept = [t for t in new if keep(s_new, code, t["i"], t["dir"])]
        drop = [t for t in new if not keep(s_new, code, t["i"], t["dir"])]
        diff, p = welch_one_sided([t["r"] for t in kept], [t["r"] for t in drop])
        per = {}
        beats = True
        for name, lo, hi in PERIODS:
            k = [t["r"] for t in kept if lo <= year(t["t"]) < hi]
            a = [t["r"] for t in new if lo <= year(t["t"]) < hi]
            per[name] = {"kept": summary(k), "all_avg": round(st.mean(a), 3)}
            beats = beats and bool(k) and st.mean(k) > st.mean(a)
        ok_ = [t["r"] for t in old if keep(s_old, code, t["i"], t["dir"])]
        od = [t["r"] for t in old if not keep(s_old, code, t["i"], t["dir"])]
        old_ok = len(ok_) >= 5 and len(od) >= 5 and st.mean(ok_) > st.mean(od)
        passed = len(kept) >= 100 and diff > 0 and p < ALPHA_A and beats and old_ok
        out[code] = {
            "kept": summary([t["r"] for t in kept]), "dropped": summary([t["r"] for t in drop]),
            "diff": round(diff, 3), "p": round(p, 4), "periods": per,
            "sealed_2004_07": {"kept": summary(ok_), "dropped": summary(od)},
            "verdict": "PASS" if passed else "fail",
        }
    return out


# ---------------------------------------------------------------- part B
def daily_trend_at(h1):
    d = D.resample(h1, 24)
    o, h, l, c = (d[k].values for k in ("open", "high", "low", "close"))
    ha_c = (o + h + l + c) / 4
    ha_o = np.empty(len(c))
    ha_o[0] = (o[0] + c[0]) / 2
    for i in range(1, len(c)):
        ha_o[i] = (ha_o[i - 1] + ha_c[i - 1]) / 2
    e50 = R50.ema(c, 50)
    tr = np.where((ha_c > ha_o) & (c > e50), 1, np.where((ha_c < ha_o) & (c < e50), -1, 0))
    tr[:60] = 0
    tc = d["tc"].values.astype("datetime64[ns]")
    close_t = (h1["t"] + pd.Timedelta(hours=1)).values.astype("datetime64[ns]")
    j = np.searchsorted(tc, close_t, side="right") - 1
    return np.where(j >= 0, tr[np.clip(j, 0, None)], 0)


def part_b(h1, path, s):
    trend = daily_trend_at(h1)
    t = h1["t"].values
    hh, ll = h1["high"].values, h1["low"].values
    trades = []
    busy_until = np.datetime64("1970-01-01")
    for i in range(WARM, len(h1) - 1):
        d = 1 if (s["disp_bull"][i] and trend[i] == 1) else -1 if (s["disp_bear"][i] and trend[i] == -1) else 0
        if d == 0:
            continue
        decision = t[i] + np.timedelta64(1, "h")
        if decision < busy_until:
            continue
        k = path.start_index(pd.Timestamp(decision))
        stop = ll[i] if d == 1 else hh[i]
        res = SIM.simulate(path, k, d, stop, None, 24 * 60, float(s["atr_w"][i]), entry_type="market", target_r=2.0)
        if not res.get("filled"):
            continue
        trades.append({"t": pd.Timestamp(t[i]), "dir": d, "r": float(res["r"])})
        exit_t = res.get("exit_time")
        busy_until = np.datetime64(exit_t) if exit_t is not None else decision + np.timedelta64(24, "h")
    new = [x for x in trades if year(x["t"]) >= 2008]
    old = [x for x in trades if year(x["t"]) < 2008]
    days = {}
    for x in new:
        days.setdefault(x["t"].date(), []).append(x["r"])
    dm = [st.mean(v) for v in days.values()]
    se = st.stdev(dm) / math.sqrt(len(dm)) if len(dm) > 1 else float("nan")
    tstat = st.mean(dm) / se if se and se > 0 else 0.0
    p = 0.5 * math.erfc(tstat / math.sqrt(2))
    out = {"2008-26": summary([x["r"] for x in new]), "2004-07": summary([x["r"] for x in old]),
           "day_blocks": len(dm), "p": round(p, 4), "longs": sum(x["dir"] == 1 for x in new), "shorts": sum(x["dir"] == -1 for x in new)}
    for name, lo, hi in PERIODS:
        out[name] = summary([x["r"] for x in new if lo <= year(x["t"]) < hi])
    allm = out["2008-26"]
    passed = (allm.get("n", 0) > 0 and allm["avg_r"] > 0 and p < 0.05 and (allm["pf"] or 0) > 1.1
              and all(out[nm].get("n", 0) > 0 and out[nm]["avg_r"] > 0 for nm, _, _ in PERIODS)
              and out["2004-07"].get("n", 0) > 0 and out["2004-07"]["avg_r"] > 0)
    out["verdict"] = "PASS" if passed else "fail"
    return out


# ---------------------------------------------------------------- main
def arrays(bars):
    return ([b["t"] for b in bars], np.array([b["o"] for b in bars]), np.array([b["h"] for b in bars]),
            np.array([b["l"] for b in bars]), np.array([b["c"] for b in bars]))


def main():
    cfg = S.CONFIG
    bars = S.closed_h1(S.load_history(cfg), datetime.now(UTC))
    old_bars = R37.load_csv_bars(os.path.join(R37.DATA, "xauusd_h1_2003_2007.csv.gz"))
    _, new = R37.trend_trades(cfg, bars, R37.D(2008), R37.D(2030))
    _, old = R37.trend_trades(cfg, old_bars, *R37.OLD[1:])
    new, old = R50.tag(new, bars), R50.tag(old, old_bars)
    print(f"part A: {len(new)} trend trades 2008-26, {len(old)} in 2004-07", flush=True)
    s_new = desk_states(*arrays(bars))
    s_old = desk_states(*arrays(old_bars))
    a = part_a(new, old, s_new, s_old)
    print(json.dumps({k: v.get("verdict") for k, v in a.items() if k != "baseline"}), flush=True)

    h1 = D.load_h1()
    m15 = D.load_m15()
    path = SIM.Path.build(h1, m15)
    s_b = desk_states(h1["t"].values, h1["open"].values, h1["high"].values, h1["low"].values, h1["close"].values)
    b = part_b(h1, path, s_b)
    print(json.dumps({"part_b": b["verdict"], "2008-26": b["2008-26"], "2004-07": b["2004-07"], "p": b["p"]}), flush=True)
    with open(os.path.join(HERE, "round56_results.json"), "w") as f:
        json.dump({"part_a": a, "part_b": b}, f, indent=1, default=str)


if __name__ == "__main__":
    main()
