"""Round 53: studying the noise (NOISE.md).

About 55 measurements of the indicators' state on every 15-minute gold candle,
then two searches for states that line up with the next 4 hours: every single
bin and pair of bins (A), and a gradient-boosted model (B). Both are rerun on
10 simulations with each day's candles shuffled.

    python3 round53_noise.py
"""
from __future__ import annotations

import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import round52_patterns as P52  # noqa: E402
import srsmc_v2 as V  # noqa: E402

COST = 0.35
H = 16
DISC, VALI, HOLD = (2008, 2015), (2016, 2020), (2021, 2026)
N_SIMS = 10
BINS = 5


# ---------------------------------------------------------------- indicators
def ema(x, n):
    out = np.empty_like(x); a = 2 / (n + 1); out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


def rma(x, n):
    out = np.full(len(x), np.nan)
    if len(x) <= n:
        return out
    out[n - 1] = np.nanmean(x[:n])
    for i in range(n, len(x)):
        out[i] = (out[i - 1] * (n - 1) + x[i]) / n
    return out


def true_range(B):
    h, l, c = B["h"], B["l"], B["c"]
    pc = np.r_[c[0], c[:-1]]
    return np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))


def supertrend(B, n, m):
    """TradingView's Supertrend: direction (+1 up), line."""
    h, l, c = B["h"], B["l"], B["c"]
    a = rma(true_range(B), n)
    hl2 = (h + l) / 2
    N = len(c)
    up, dn = np.full(N, np.nan), np.full(N, np.nan)
    d = np.zeros(N, int); line = np.full(N, np.nan)
    for i in range(N):
        if not np.isfinite(a[i]):
            continue
        bu, bd = hl2[i] - m * a[i], hl2[i] + m * a[i]
        pu, pd = up[i - 1], dn[i - 1]
        up[i] = bu if not np.isfinite(pu) or c[i - 1] < pu else max(bu, pu)
        dn[i] = bd if not np.isfinite(pd) or c[i - 1] > pd else min(bd, pd)
        prev = d[i - 1] if i else 0
        if prev == 0:
            d[i] = 1
        elif prev == -1 and c[i] > pd:
            d[i] = 1
        elif prev == 1 and c[i] < pu:
            d[i] = -1
        else:
            d[i] = prev
        line[i] = up[i] if d[i] == 1 else dn[i]
    return d, line


def since(event):
    """Candles since the last True (large if never)."""
    out = np.empty(len(event)); last = -10**6
    for i, e in enumerate(event):
        if e:
            last = i
        out[i] = i - last
    return out


def run_len_flat(x):
    out = np.zeros(len(x))
    for i in range(1, len(x)):
        out[i] = out[i - 1] + 1 if x[i] == x[i - 1] else 0
    return out


def rolling_sum(x, n):
    cs = np.cumsum(np.r_[0, x.astype(float)])
    out = cs[n:] - cs[:-n]
    return np.r_[np.full(n - 1, np.nan), out]


def rolling_mean(x, n):
    return rolling_sum(x, n) / n


def rolling_std(x, n):
    m = rolling_mean(x, n); m2 = rolling_mean(x * x, n)
    return np.sqrt(np.maximum(m2 - m * m, 0))


def rsi(c, n=14):
    d = np.diff(c, prepend=c[0])
    g, l_ = rma(np.maximum(d, 0), n), rma(np.maximum(-d, 0), n)
    return 100 - 100 / (1 + g / np.where(l_ == 0, np.nan, l_))


def features(B: dict) -> tuple[dict, np.ndarray, np.ndarray]:
    o, h, l, c = B["o"], B["h"], B["l"], B["c"]
    n = len(c)
    a14 = rma(true_range(B), 14)
    a100 = rma(true_range(B), 100)
    A = np.where(a14 > 0, a14, np.nan)
    F = {}
    for tag, (p, m) in {"st": (10, 3.0), "stf": (10, 1.5), "sts": (20, 5.0)}.items():
        d, line = supertrend(B, p, m)
        flip = np.r_[False, d[1:] != d[:-1]]
        F[f"{tag}_dir"] = d.astype(float)
        F[f"{tag}_dist"] = (c - line) / A
        F[f"{tag}_since"] = np.log1p(since(flip))
        F[f"{tag}_slope"] = (line - np.r_[np.full(3, np.nan), line[:-3]]) / A
        F[f"{tag}_flat"] = np.log1p(run_len_flat(np.round(line, 3)))
        F[f"{tag}_flips50"] = rolling_sum(flip, 50)
    F["atr_ratio"] = a14 / a100
    F["atr_chg"] = a14 / np.r_[np.full(8, np.nan), a14[:-8]]
    for p in (21, 50, 200):
        e = ema(c, p)
        F[f"ema{p}_dist"] = (c - e) / A
        F[f"ema{p}_slope"] = (e - np.r_[np.full(8, np.nan), e[:-8]]) / A
    e21, e50, e200 = ema(c, 21), ema(c, 50), ema(c, 200)
    F["ema_order"] = np.where((e21 > e50) & (e50 > e200), 1.0, np.where((e21 < e50) & (e50 < e200), -1.0, 0.0))
    r = rsi(c)
    F["rsi"] = r
    F["rsi_chg"] = r - np.r_[np.full(4, np.nan), r[:-4]]
    macd = ema(c, 12) - ema(c, 26); hist = macd - ema(macd, 9)
    F["macd_hist"] = hist / A
    F["macd_chg"] = (hist - np.r_[np.nan, hist[:-1]]) / A
    m20, s20 = rolling_mean(c, 20), rolling_std(c, 20)
    F["bb_pctb"] = (c - (m20 - 2 * s20)) / np.where(s20 > 0, 4 * s20, np.nan)
    F["bb_width"] = 4 * s20 / A
    kc = 1.5 * rolling_mean(true_range(B), 20)
    F["squeeze"] = ((2 * s20) < kc).astype(float)
    F["mom20"] = (c - m20) / A
    ap = (h + l + c) / 3
    esa = ema(ap, 10); dd = ema(np.abs(ap - esa), 10)
    ci = (ap - esa) / np.where(dd > 0, 0.015 * dd, np.nan)
    wt1 = ema(np.nan_to_num(ci), 21); wt2 = rolling_mean(wt1, 4)
    F["wt1"] = wt1; F["wt_gap"] = wt1 - wt2
    S = V.smc_v2(B, 5)
    brk = (S["bos"] != 0) | (S["choch"] != 0)
    sdir = np.where(S["dir"] == 2, 1.0, np.where(S["dir"] == 1, -1.0, 0.0))
    F["smc_dir"] = sdir
    F["smc_since"] = np.log1p(since(brk))
    rng_ = S["s_high"] - S["s_low"]
    F["smc_pos"] = (c - S["s_low"]) / np.where(rng_ > 0, rng_, np.nan)
    ch = since(S["choch"] != 0)
    F["choch_recent"] = np.where(ch <= 8, sdir, 0.0)
    # nearest unfilled gaps above and below (distance in ATR, capped at 10)
    gap_up, gap_dn, inside = np.full(n, 10.0), np.full(n, 10.0), np.zeros(n)
    starts = {}
    for g in S["fvgs"]:
        starts.setdefault(g[3], []).append(g)
    live = []
    for i in range(n):
        live = [g for g in live if g[4] is None or g[4] > i]
        live += starts.get(i, [])
        if not np.isfinite(A[i]):
            continue
        for g in live:
            lo, hi = g[1], g[2]
            if lo <= c[i] <= hi:
                inside[i] = g[0]
            elif lo > c[i]:
                gap_up[i] = min(gap_up[i], (lo - c[i]) / A[i])
            else:
                gap_dn[i] = min(gap_dn[i], (c[i] - hi) / A[i])
    F["gap_above"], F["gap_below"], F["in_gap"] = np.minimum(gap_up, 10), np.minimum(gap_dn, 10), inside
    C = P52.context(B)
    sr_up, sr_dn = np.full(n, 10.0), np.full(n, 10.0)
    for i in range(n):
        hd = C["h_done"][i]
        if hd < 0 or not C["sr"][hd] or not np.isfinite(A[i]):
            continue
        for t_, b_ in C["sr"][hd]:
            if b_ > c[i]:
                sr_up[i] = min(sr_up[i], (b_ - c[i]) / A[i])
            elif t_ < c[i]:
                sr_dn[i] = min(sr_dn[i], (c[i] - t_) / A[i])
            else:
                sr_up[i] = sr_dn[i] = 0.0
    F["sr_above"], F["sr_below"] = sr_up, sr_dn
    F["pdh_dist"] = np.clip((C["pdh"] - c) / A, -10, 10)
    F["pdl_dist"] = np.clip((c - C["pdl"]) / A, -10, 10)
    rngc = np.where(h - l > 0, h - l, np.nan)
    F["body"] = (c - o) / rngc
    F["wick_up"] = (h - np.maximum(o, c)) / rngc
    F["wick_dn"] = (np.minimum(o, c) - l) / rngc
    F["range_atr"] = (h - l) / A
    for k in (1, 4, 16):
        F[f"ret{k}"] = (c - np.r_[np.full(k, np.nan), c[:-k]]) / A
    F["hour"] = (B["t"].astype("datetime64[h]") - B["t"].astype("datetime64[D]")).astype(int).astype(float)
    F["weekday"] = ((B["t"].astype("datetime64[D]").astype(int) + 3) % 7).astype(float)
    Hb, h_done = P52.resample(B, "h")
    hd, hline = supertrend(Hb, 10, 3.0)
    ok = h_done >= 0
    F["h1_st_dir"] = np.where(ok, hd[np.maximum(h_done, 0)], 0).astype(float)
    F["h1_st_dist"] = np.where(ok, (c - hline[np.maximum(h_done, 0)]) / A, np.nan)
    H4 = {k_: v for k_, v in B.items()}
    H4["t"] = B["t"].astype("datetime64[h]")
    H4["t"] = H4["t"] - (H4["t"].astype(int) % 4).astype("timedelta64[h]")
    h4b, h4_done = P52.resample({**B, "t": H4["t"].astype("datetime64[m]")}, "h")
    d4, _ = supertrend(h4b, 10, 3.0)
    F["h4_st_dir"] = np.where(h4_done >= 0, d4[np.maximum(h4_done, 0)], 0).astype(float)
    F["daily_side"] = C["dside"].astype(float)
    y = (np.r_[c[H:], np.full(H, np.nan)] - c) / A
    return F, y, A


# ---------------------------------------------------------------- search A: cells
def binning(F, mask):
    """Bin codes per feature, edges from the masked (discovery) candles."""
    codes, labels = {}, {}
    for k, v in F.items():
        u = np.unique(v[mask & np.isfinite(v)])
        if len(u) <= BINS:
            m = {x: j for j, x in enumerate(u)}
            codes[k] = np.array([m.get(x, -1) for x in v], np.int16)
            labels[k] = [f"={x:g}" for x in u]
        else:
            q = np.nanquantile(v[mask], np.linspace(0, 1, BINS + 1)[1:-1])
            cd = np.searchsorted(q, v, side="right").astype(np.int16)
            cd[~np.isfinite(v)] = -1
            codes[k] = cd
            e = [-np.inf, *q, np.inf]
            labels[k] = [f"{e[j]:.3g}..{e[j + 1]:.3g}" for j in range(BINS)]
    return codes, labels


def cell_stats(code, nb, y, day, mask, sign=None, cost=None):
    """Per cell (0..nb-1): n, mean, day-clustered t. With sign and cost, the net
    result of trading the cell's direction."""
    m = mask & (code >= 0) & np.isfinite(y)
    cd, yy, dy = code[m], y[m], day[m]
    if cost is not None:
        yy = yy * sign[cd] - cost[m]
    ud, di = np.unique(dy, return_inverse=True)
    key = cd.astype(np.int64) * len(ud) + di
    cnt = np.bincount(key, minlength=nb * len(ud)).reshape(nb, len(ud))
    sm = np.bincount(key, yy, minlength=nb * len(ud)).reshape(nb, len(ud))
    n = cnt.sum(1)
    mean = np.divide(sm.sum(1), n, out=np.zeros(nb), where=n > 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        dm = np.where(cnt > 0, sm / np.maximum(cnt, 1), np.nan)
        nd = np.sum(cnt > 0, 1)
        mu = np.nanmean(dm, 1)
        sd = np.nanstd(dm, 1, ddof=1)
        t = mu / (sd / np.sqrt(nd))
    return n, mean, np.nan_to_num(t)


def search_cells(F, y, A, year, day):
    names = list(F)
    md = (year >= DISC[0]) & (year <= DISC[1])
    mv = (year >= VALI[0]) & (year <= VALI[1])
    mh = (year >= HOLD[0]) & (year <= HOLD[1])
    codes, labels = binning(F, md)
    cells = []                      # (name, code array, n bins)
    for i, a in enumerate(names):
        cells.append(((a,), codes[a], BINS))
        for b in names[i + 1:]:
            ca, cb = codes[a], codes[b]
            cd = np.where((ca >= 0) & (cb >= 0), ca * BINS + cb, -1).astype(np.int16)
            cells.append(((a, b), cd, BINS * BINS))
    found = []
    total = 0
    for nm, cd, nb in cells:
        n, mean, t = cell_stats(cd, nb, y, day, md)
        total += int(np.sum(n > 0))
        for j in np.nonzero((n >= 2000) & (np.abs(mean) >= 0.10) & (np.abs(t) > 4))[0]:
            found.append((nm, cd, nb, int(j), float(np.sign(mean[j])), int(n[j]), float(mean[j]), float(t[j])))
    # validation
    ps = []
    for f in found:
        nm, cd, nb, j, s, *_ = f
        n, mean, t = cell_stats(cd, nb, y, day, mv)
        tv = t[j] * s
        ps.append((0.5 * math.erfc(tv / math.sqrt(2)) if n[j] >= 2 else 1.0, f, int(n[j]), float(mean[j])))
    ps.sort(key=lambda z: z[0])
    cut = 0
    for r_, (p, *_) in enumerate(ps, 1):
        if p <= 0.10 * r_ / max(1, len(ps)):
            cut = r_
    surv = ps[:cut]

    def label(nm, j):
        if len(nm) == 1:
            return f"{nm[0]} {labels[nm[0]][j]}"
        return f"{nm[0]} {labels[nm[0]][j // BINS]} & {nm[1]} {labels[nm[1]][j % BINS]}"

    hold = []
    alpha = 0.05 / max(1, len(surv))
    cost = COST / A
    for p, f, nv, mv_ in surv:
        nm, cd, nb, j, s, nd_, md_, td_ = f
        sign = np.zeros(nb); sign[j] = s
        one = np.where(cd == j, cd, -1).astype(np.int16)
        n, mean, t = cell_stats(one, nb, y, day, mh, sign=sign, cost=cost)
        ph = 0.5 * math.erfc(t[j] / math.sqrt(2)) if n[j] >= 2 else 1.0
        hold.append({"cell": label(nm, j), "dir": "long" if s > 0 else "short",
                     "disc": [nd_, md_, td_], "vali": [nv, mv_, p], "hold_net": [int(n[j]), float(mean[j]), ph],
                     "pass": bool(n[j] >= 2 and mean[j] > 0 and ph < alpha)})
    top = sorted(found, key=lambda f: -abs(f[7]))[:40]
    return {"cells": total, "discovery": len(found), "validation": len(surv), "holdout": hold,
            "top_discovery": [{"cell": label(f[0], f[3]), "n": f[5], "mean": f[6], "t": f[7]} for f in top]}


# ---------------------------------------------------------------- search B: model
def search_model(F, y, A, year, day):
    from sklearn.ensemble import HistGradientBoostingRegressor
    X = np.column_stack([F[k] for k in F])
    ok = np.isfinite(y)
    md = ok & (year >= DISC[0]) & (year <= DISC[1])
    mv = ok & (year >= VALI[0]) & (year <= VALI[1])
    mh = ok & (year >= HOLD[0]) & (year <= HOLD[1])
    tr = np.nonzero(md)[0][::4]
    best, best_it, best_c = None, 0, -1
    for it in (50, 100, 200, 400):
        m = HistGradientBoostingRegressor(max_iter=it, learning_rate=0.05, max_leaf_nodes=31,
                                          min_samples_leaf=200, random_state=0)
        m.fit(X[tr], y[tr])
        pv = m.predict(X[mv])
        cr = float(np.corrcoef(pv, y[mv])[0, 1])
        if cr > best_c:
            best, best_it, best_c = m, it, cr
    pv = best.predict(X[mv])
    lo, hi = np.quantile(pv, [0.1, 0.9])
    ph_ = best.predict(X[mh])
    sel = (ph_ <= lo) | (ph_ >= hi)
    yh, ah, dh = y[mh][sel], A[mh][sel], day[mh][sel]
    s = np.where(ph_[sel] >= hi, 1.0, -1.0)
    net = yh * s - COST / ah
    ud, di = np.unique(dh, return_inverse=True)
    dm = np.bincount(di, net) / np.bincount(di)
    t = dm.mean() / (dm.std(ddof=1) / math.sqrt(len(dm)))
    gross = float(np.mean(yh * s))
    corr_h = float(np.corrcoef(ph_, y[mh])[0, 1])
    return {"iterations": best_it, "vali_corr": best_c, "hold_corr": corr_h, "hold_trades": int(sel.sum()),
            "hold_gross_atr": gross, "hold_net_atr": float(net.mean()), "hold_t": float(t),
            "hold_p": 0.5 * math.erfc(t / math.sqrt(2))}


def shapes(F, y, year):
    """Each feature's five bins: the average next-16-candle move (all years)."""
    m = np.isfinite(y)
    codes, labels = binning(F, m & (year <= DISC[1]))
    out = {}
    for k, cd in codes.items():
        ok = m & (cd >= 0)
        cnt = np.bincount(cd[ok], minlength=BINS)
        sm = np.bincount(cd[ok], y[ok], minlength=BINS)
        out[k] = [float(s_ / c_) if c_ else None for s_, c_ in zip(sm, cnt)]
    return out, labels


def analyse(B):
    F, y, A = features(B)
    year = B["t"].astype("datetime64[Y]").astype(int) + 1970
    day = B["t"].astype("datetime64[D]").astype(int)
    a = search_cells(F, y, A, year, day)
    b = search_model(F, y, A, year, day)
    sh, lab = shapes(F, y, year)
    return {"cells": a, "model": b, "shapes": sh, "labels": lab, "features": list(F)}


def sim_job(seed):
    B = P52.load(range(2008, 2027))
    S = P52.shuffle_days(B, np.random.default_rng(1000 + seed))
    r = analyse(S)
    return {"seed": seed, "cells_discovery": r["cells"]["discovery"], "cells_validation": r["cells"]["validation"],
            "model": r["model"], "shapes": r["shapes"]}


def main():
    B = P52.load(range(2008, 2027))
    real = analyse(B)
    c, m = real["cells"], real["model"]
    print(f"features: {len(real['features'])}; cells: {c['cells']:,}", flush=True)
    print(f"real cells: {c['discovery']} through discovery, {c['validation']} through validation", flush=True)
    for x in c["top_discovery"][:25]:
        print(f"  {x['cell']:70s} n={x['n']:6d} {x['mean']:+.3f} ATR t={x['t']:+.2f}", flush=True)
    print(f"real model: vali corr {m['vali_corr']:+.4f}, hold-out corr {m['hold_corr']:+.4f}, "
          f"top/bottom 10% gross {m['hold_gross_atr']:+.4f} ATR, net {m['hold_net_atr']:+.4f} ATR, p {m['hold_p']:.3g}", flush=True)
    with ProcessPoolExecutor(max_workers=int(os.environ.get("WORKERS", "9"))) as ex:
        sims = list(ex.map(sim_job, range(1, N_SIMS + 1)))
    for s in sims:
        print(f"  simulation {s['seed']:2d}: cells {s['cells_discovery']} / {s['cells_validation']}; model hold-out corr "
              f"{s['model']['hold_corr']:+.4f}, net {s['model']['hold_net_atr']:+.4f} ATR", flush=True)
    beat_cells = all(c["validation"] > s["cells_validation"] for s in sims)
    beat_model = all(m["hold_net_atr"] > s["model"]["hold_net_atr"] for s in sims)
    for h in c["holdout"]:
        h["pass"] = h["pass"] and beat_cells
        print(f"HOLD-OUT {h['cell']:70s} {h['dir']:5s} net {h['hold_net'][1]:+.4f} ATR p={h['hold_net'][2]:.3g} -> "
              f"{'PASS' if h['pass'] else 'fail'}", flush=True)
    model_pass = m["hold_net_atr"] > 0 and m["hold_p"] < 0.05 and beat_model
    print(f"MODEL -> {'PASS' if model_pass else 'fail'}", flush=True)
    # which features bend the next move most, against the simulations' spread
    rows = []
    for k, v in real["shapes"].items():
        vals = [x for x in v if x is not None]
        if len(vals) < 2:
            continue
        spread = max(vals) - min(vals)
        sim_sp = [max(x for x in s["shapes"][k] if x is not None) - min(x for x in s["shapes"][k] if x is not None)
                  for s in sims if k in s["shapes"]]
        rows.append((k, spread, max(sim_sp) if sim_sp else float("nan"), v))
    rows.sort(key=lambda r: -(r[1] - r[2]))
    print("features: real spread of the 5 bins' next-4h move vs the largest simulated spread (ATR)", flush=True)
    for k, sp, ss, v in rows[:20]:
        print(f"  {k:14s} real {sp:.3f} sims max {ss:.3f}  bins " + " ".join(f"{x:+.3f}" for x in v if x is not None), flush=True)
    out = {"real": {"cells": c, "model": m, "model_pass": model_pass, "shapes": real["shapes"], "labels": real["labels"]},
           "sims": sims, "beat_cells": beat_cells, "beat_model": beat_model,
           "feature_spreads": [{"feature": k, "real": sp, "sim_max": ss, "bins": v} for k, sp, ss, v in rows],
           "run": datetime.now(timezone.utc).isoformat()}
    with open(os.path.join(HERE, "round53_results.json"), "w") as f:
        json.dump(out, f, indent=1, default=float)


if __name__ == "__main__":
    main()
