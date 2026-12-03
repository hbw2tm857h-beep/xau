"""Round 50: a confirmation system for gold (research/CONFIRM.md, pre-registered).

Part A searches 304 indicator combinations as confirmation of the live trend
trades on 2008-19 and tests the chosen one on 2020-26 and the sealed 2004-07
trades. Part B searches 298 combinations as a chart signal (12-hour move after the
combination turns) the same way. Every indicator at candle i uses candles up to i.
"""
import itertools
import json
import math
import os
import statistics as st
import sys
from datetime import datetime, timedelta, timezone

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import round37_new_inputs as R37  # noqa: E402
import signals as S  # noqa: E402
import srsmc_v2 as V2  # noqa: E402

UTC = timezone.utc
SEARCH_END = datetime(2020, 1, 1, tzinfo=UTC)
COST = 0.35
HORIZON = 12
CODES = ["RSI", "MACD", "EMAX", "E200", "ST", "SQZ", "ADX", "H4", "SMC", "WT", "VWAPD", "CALM"]
DIRECTIONAL = [c for c in CODES if c != "CALM"]


# ---------------------------------------------------------------- indicators
def ema(x, n):
    out = np.empty(len(x))
    a = 2 / (n + 1)
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


def rma(x, n):
    out = np.full(len(x), np.nan)
    if len(x) < n:
        return out
    out[n - 1] = np.nanmean(x[:n])
    for i in range(n, len(x)):
        out[i] = (out[i - 1] * (n - 1) + x[i]) / n
    return out


def sma(x, n):
    out = np.full(len(x), np.nan)
    cs = np.cumsum(np.r_[0, x])
    out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def rolling(x, n, fn):
    out = np.full(len(x), np.nan)
    w = np.lib.stride_tricks.sliding_window_view(x, n)
    out[n - 1:] = fn(w, axis=1)
    return out


def linreg_last(y, n):
    """ta.linreg(y, n, 0): the least-squares line through the last n values, at the last one."""
    out = np.full(len(y), np.nan)
    xs = np.arange(n)
    xm = xs.mean()
    den = ((xs - xm) ** 2).sum()
    w = np.lib.stride_tricks.sliding_window_view(y, n)
    ym = w.mean(axis=1)
    slope = ((w - ym[:, None]) * (xs - xm)).sum(axis=1) / den
    out[n - 1:] = ym + slope * (n - 1 - xm)
    return out


def states(bars):
    t = [b["t"] for b in bars]
    o = np.array([b["o"] for b in bars]); h = np.array([b["h"] for b in bars])
    l = np.array([b["l"] for b in bars]); c = np.array([b["c"] for b in bars])
    n = len(c)
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
    atr14 = rma(tr, 14)
    sgn = lambda x: np.where(np.isnan(x), 0, np.sign(x)).astype(int)
    s = {}
    # RSI 14
    ch = np.diff(c, prepend=c[0])
    up, dn = rma(np.maximum(ch, 0), 14), rma(np.maximum(-ch, 0), 14)
    rsi = 100 - 100 / (1 + up / np.where(dn == 0, np.nan, dn))
    s["RSI"] = sgn(rsi - 50)
    # MACD histogram
    m = ema(c, 12) - ema(c, 26)
    s["MACD"] = sgn(m - ema(m, 9))
    e21, e50, e200 = ema(c, 21), ema(c, 50), ema(c, 200)
    s["EMAX"] = sgn(e21 - e50)
    s["E200"] = sgn(c - e200)
    # Supertrend 10, 3 (TradingView's)
    a10 = rma(tr, 10)
    hl2 = (h + l) / 2
    ub, lb = hl2 + 3 * a10, hl2 - 3 * a10
    st_dir = np.zeros(n, int)
    fu, fl = ub.copy(), lb.copy()
    d = 1
    for i in range(1, n):
        if np.isnan(a10[i]):
            continue
        fl[i] = lb[i] if (np.isnan(fl[i - 1]) or lb[i] > fl[i - 1] or c[i - 1] < fl[i - 1]) else fl[i - 1]
        fu[i] = ub[i] if (np.isnan(fu[i - 1]) or ub[i] < fu[i - 1] or c[i - 1] > fu[i - 1]) else fu[i - 1]
        if d == -1 and c[i] > fu[i - 1]:
            d = 1
        elif d == 1 and c[i] < fl[i - 1]:
            d = -1
        st_dir[i] = d
    s["ST"] = st_dir
    # squeeze momentum
    mid = ((rolling(h, 20, np.max) + rolling(l, 20, np.min)) / 2 + sma(c, 20)) / 2
    s["SQZ"] = sgn(linreg_last(np.nan_to_num(c - mid), 20))
    # ADX 14 with DI
    upm, dnm = h - np.r_[h[0], h[:-1]], np.r_[l[0], l[:-1]] - l
    pdm = np.where((upm > dnm) & (upm > 0), upm, 0.0)
    mdm = np.where((dnm > upm) & (dnm > 0), dnm, 0.0)
    a14 = rma(tr, 14)
    pdi, mdi = 100 * rma(pdm, 14) / a14, 100 * rma(mdm, 14) / a14
    dx = 100 * abs(pdi - mdi) / np.where(pdi + mdi == 0, np.nan, pdi + mdi)
    adx = rma(np.nan_to_num(dx), 14)
    s["ADX"] = np.where(adx > 20, sgn(pdi - mdi), 0)
    # 4-hour EMA 21/50 on completed 4-hour candles
    h4_close, h4_key, last = [], [], None
    for i, ti in enumerate(t):
        k = (ti.date(), ti.hour // 4)
        if k != last:
            h4_close.append(c[i]); h4_key.append(k); last = k
        else:
            h4_close[-1] = c[i]
    hc = np.array(h4_close)
    h4s = np.sign(ema(hc, 21) - ema(hc, 50)).astype(int)
    pos, j, last = np.zeros(n, int), -1, None
    for i, ti in enumerate(t):
        k = (ti.date(), ti.hour // 4)
        if k != last:
            j += 1; last = k
        # this candle closes the 4-hour block when the next candle is in a new block
        done = i + 1 >= n or (t[i + 1].date(), t[i + 1].hour // 4) != k
        pos[i] = h4s[j] if done else (h4s[j - 1] if j >= 1 else 0)
    s["H4"] = pos
    # hourly structure, round 49
    B = {"t": t, "o": o, "h": h, "l": l, "c": c}
    sm = V2.smc_v2(B)
    s["SMC"] = np.where(sm["dir"] == 2, 1, np.where(sm["dir"] == 1, -1, 0))
    # WaveTrend
    ap = (h + l + c) / 3
    esa = ema(ap, 10)
    dd = ema(abs(ap - esa), 10)
    ci = np.where(dd == 0, 0, (ap - esa) / (0.015 * np.where(dd == 0, 1, dd)))
    wt1 = ema(ci, 21)
    s["WT"] = sgn(wt1 - sma(wt1, 4))
    # the day's average typical price since 00:00 UTC
    avg, acc, cnt, day = np.zeros(n), 0.0, 0, None
    for i, ti in enumerate(t):
        if ti.date() != day:
            acc, cnt, day = 0.0, 0, ti.date()
        acc += ap[i]; cnt += 1
        avg[i] = acc / cnt
    s["VWAPD"] = sgn(c - avg)
    s["CALM"] = np.where(abs(c - e21) <= 1.5 * atr14, 2, 0)    # 2 = agrees with either side
    warm = np.zeros(n, bool)
    warm[300:] = True
    for k in s:
        s[k] = np.where(warm, s[k], 0)
    return s, atr14, c


def agrees(s, combo, i, d):
    return all(s[k][i] == d or s[k][i] == 2 for k in combo)


def score(s, i, d):
    return sum(1 for k in DIRECTIONAL if s[k][i] == d)


COMBOS = [tuple(x) for r in (1, 2, 3) for x in itertools.combinations(CODES, r)]
SCORES = [("score", k) for k in range(6, 12)]


def confirmed(s, combo, i, d):
    if combo[0] == "score":
        return score(s, i, d) >= combo[1]
    return agrees(s, combo, i, d)


def name(combo):
    return f"at least {combo[1]} of 11 agree" if combo[0] == "score" else " + ".join(combo)


# ---------------------------------------------------------------- statistics
def welch_one_sided(a, b):
    if len(a) < 2 or len(b) < 2:
        return float("nan"), 1.0
    va, vb = st.variance(a) / len(a), st.variance(b) / len(b)
    t = (st.mean(a) - st.mean(b)) / math.sqrt(va + vb) if va + vb > 0 else 0.0
    return st.mean(a) - st.mean(b), 0.5 * math.erfc(t / math.sqrt(2))


def mean_one_sided(x):
    if len(x) < 2:
        return float("nan"), 1.0
    se = st.stdev(x) / math.sqrt(len(x))
    t = st.mean(x) / se if se > 0 else 0.0
    return st.mean(x), 0.5 * math.erfc(t / math.sqrt(2))


# ---------------------------------------------------------------- part A
def tag(trades, bars):
    idx = {b["t"] + timedelta(hours=1): i for i, b in enumerate(bars)}
    for tr in trades:
        tr["i"] = idx.get(tr["t"])
    return [tr for tr in trades if tr["i"] is not None]


def part_a(new, old, s_new, s_old):
    search = [tr for tr in new if tr["t"] < SEARCH_END]
    hold = [tr for tr in new if tr["t"] >= SEARCH_END]
    ranked = []
    for combo in COMBOS + SCORES:
        kept = [tr["r"] for tr in search if confirmed(s_new, combo, tr["i"], tr["dir"])]
        if len(kept) >= 0.4 * len(search):
            ranked.append((st.mean(kept), len(kept), combo))
    ranked.sort(key=lambda x: -x[0])
    best = ranked[0][2]
    base_search = st.mean(tr["r"] for tr in search)

    def split(trs, s):
        a = [tr["r"] for tr in trs if confirmed(s, best, tr["i"], tr["dir"])]
        b = [tr["r"] for tr in trs if not confirmed(s, best, tr["i"], tr["dir"])]
        return a, b

    ha, hb = split(hold, s_new)
    diff, p = welch_one_sided(ha, hb)
    oa, ob = split(old, s_old)
    base_hold = st.mean(tr["r"] for tr in hold)
    old_ok = len(oa) >= 5 and len(ob) >= 5 and st.mean(oa) - st.mean(ob) > 0
    ok = diff > 0 and p < 0.05 and st.mean(ha) > base_hold and old_ok
    out = {
        "combinations_searched": len(COMBOS) + len(SCORES), "eligible": len(ranked),
        "search_trades": len(search), "search_all_avg": round(base_search, 3),
        "top10_search": [{"combo": name(c), "avg": round(m, 3), "n": k} for m, k, c in ranked[:10]],
        "chosen": name(best),
        "holdout": {"confirmed": [round(st.mean(ha), 3), len(ha)], "unconfirmed": [round(st.mean(hb), 3) if hb else None, len(hb)],
                    "all": round(base_hold, 3), "diff": round(diff, 3), "p": round(p, 4),
                    "total_R_confirmed": round(sum(ha), 1), "total_R_all": round(sum(ha) + sum(hb), 1)},
        "sealed_2004_07": {"confirmed": [round(st.mean(oa), 3) if oa else None, len(oa)],
                           "unconfirmed": [round(st.mean(ob), 3) if ob else None, len(ob)]},
        "verdict": "PASS" if ok else "fail",
    }
    return out, best


# ---------------------------------------------------------------- part B
def events(s, atr, c, bars, combo, lo, hi):
    t = [b["t"] for b in bars]
    out = []
    n = len(c)
    for d in (1, -1):
        prev = False
        for i in range(n - HORIZON):
            now = agrees(s, combo, i, d)
            if now and not prev and lo <= t[i] < hi and atr[i] > 0:
                out.append((t[i].date(), d * (c[i + HORIZON] - c[i]) / atr[i] - COST / atr[i]))
            prev = now
    return out


def day_blocks(ev):
    days = {}
    for dte, v in ev:
        days.setdefault(dte, []).append(v)
    return [st.mean(v) for v in days.values()]


def part_b(bars, old_bars, s_new, s_old, atr_n, atr_o, c_n, c_o):
    lo = datetime(2008, 1, 1, tzinfo=UTC)
    ranked = []
    for combo in COMBOS:
        if combo == ("CALM",):
            continue
        ev = events(s_new, atr_n, c_n, bars, combo, lo, SEARCH_END)
        if len(ev) >= 300:
            ranked.append((st.mean(v for _, v in ev), len(ev), combo))
    ranked.sort(key=lambda x: -x[0])
    best = ranked[0][2]
    hold = events(s_new, atr_n, c_n, bars, best, SEARCH_END, datetime(2030, 1, 1, tzinfo=UTC))
    m, p = mean_one_sided(day_blocks(hold))
    old = events(s_old, atr_o, c_o, old_bars, best, datetime(2004, 1, 1, tzinfo=UTC), lo)
    om = st.mean(v for _, v in old) if old else float("nan")
    ok = m > 0 and p < 0.05 and om > 0
    return {
        "combinations_searched": len(COMBOS) - 1, "eligible": len(ranked),
        "top10_search": [{"combo": name(c), "avg_atr": round(v, 3), "events": k} for v, k, c in ranked[:10]],
        "chosen": name(best),
        "holdout": {"avg_atr": round(st.mean(v for _, v in hold), 3), "events": len(hold), "day_blocks": len(day_blocks(hold)),
                    "day_avg": round(m, 3), "p": round(p, 4)},
        "sealed_2004_07": {"avg_atr": round(om, 3), "events": len(old)},
        "verdict": "PASS" if ok else "fail",
    }


def main():
    cfg = S.CONFIG
    bars = S.closed_h1(S.load_history(cfg), datetime.now(UTC))
    old_bars = R37.load_csv_bars(os.path.join(R37.DATA, "xauusd_h1_2003_2007.csv.gz"))
    _, new = R37.trend_trades(cfg, bars, R37.D(2008), R37.D(2030))
    _, old = R37.trend_trades(cfg, old_bars, *R37.OLD[1:])
    new, old = tag(new, bars), tag(old, old_bars)
    print(f"{len(new)} trend trades 2008-26, {len(old)} in 2004-07")
    s_new, atr_n, c_n = states(bars)
    s_old, atr_o, c_o = states(old_bars)
    a, _ = part_a(new, old, s_new, s_old)
    print(json.dumps(a, indent=1))
    b = part_b(bars, old_bars, s_new, s_old, atr_n, atr_o, c_n, c_o)
    print(json.dumps(b, indent=1))
    with open(os.path.join(HERE, "round50_results.json"), "w") as f:
        json.dump({"part_a": a, "part_b": b}, f, indent=1)


if __name__ == "__main__":
    main()
