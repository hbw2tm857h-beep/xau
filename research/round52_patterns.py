"""Round 52: a pattern atlas of SMC combinations on 15-minute gold (PATTERNS.md).

Every break (CHoCH, BOS, confirmed shift) on three swing lengths, every
pullback zone and overlap of zones, three entries, two higher-timeframe filters
and three sessions: 8,064 patterns. The same search runs on simulated gold
(candles shuffled within each day) to show how many patterns pass by chance.

    python3 round52_patterns.py            # real data, then 20 simulations, then the hold-out
"""
from __future__ import annotations

import gzip
import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import srsmc_v2 as V  # noqa: E402

DATA = os.path.join(HERE, "..", "data")
COST = 0.35
KS = (3, 5, 8)
BREAKS = ("choch", "bos", "shift", "any")
FIBS = {"f382": 0.382, "f50": 0.5, "f618": 0.618, "f786": 0.786}
SINGLE = ("f382", "f50", "f618", "f786", "fvg", "ob", "sr", "pd")
PAIRS = (("fvg", "band"), ("ob", "band"), ("fvg", "ob"), ("sr", "band"), ("sr", "fvg"), ("pd", "band"))
ZONES = SINGLE + tuple(f"{a}+{b}" for a, b in PAIRS)
ENTRIES = ("E1", "E2", "E3")
HTF = ("any", "h1", "daily", "both")
SESS = ("any", "london", "newyork", "rest")
WINDOW, CONFIRM, HOLD, TARGET_R = 48, 8, 48, 2.0
DISC, VALI, HOLD_FROM = (2008, 2015), (2016, 2020), 2021
N_SIMS = 20


def load(years) -> dict:
    t, o, h, l, c = [], [], [], [], []
    for y in years:
        p = os.path.join(DATA, f"xauusd_m15_{y}.csv.gz")
        with gzip.open(p, "rt") as f:
            next(f)
            for line in f:
                ts, a, b, d, e = line.rstrip().split(",")
                a, b, d, e = float(a), float(b), float(d), float(e)
                if b - d <= 0 and a == e:
                    continue
                t.append(np.datetime64(ts.replace(" ", "T"), "m"))
                o.append(a); h.append(b); l.append(d); c.append(e)
    return {"t": np.array(t), "o": np.array(o), "h": np.array(h), "l": np.array(l), "c": np.array(c)}


def shuffle_days(B: dict, rng) -> dict:
    """Candles put in a random order within each UTC day; shapes, gaps, the day's
    volatility and its net move are kept, the sequence inside the day is not."""
    o, h, l, c = B["o"], B["h"], B["l"], B["c"]
    pc = np.r_[o[0], c[:-1]]
    gap, up, dn, body = o - pc, h - o, l - o, c - o
    day = B["t"].astype("datetime64[D]")
    idx = np.arange(len(o))
    _, starts = np.unique(day, return_index=True)
    bounds = list(starts) + [len(o)]
    perm = idx.copy()
    for a, b in zip(bounds[:-1], bounds[1:]):
        perm[a:b] = rng.permutation(idx[a:b])
    g, u, d_, bo = gap[perm], up[perm], dn[perm], body[perm]
    no = np.empty_like(o); nc = np.empty_like(o)
    prev = o[0] - g[0]
    for i in range(len(o)):
        no[i] = prev + g[i]; nc[i] = no[i] + bo[i]; prev = nc[i]
    return {"t": B["t"], "o": no, "h": no + u, "l": no + d_, "c": nc}


def resample(B: dict, unit: str) -> tuple[dict, np.ndarray]:
    """Candles of a longer timeframe, and for each 15-minute candle the index of the
    last longer candle completed by its close (-1 if none)."""
    key = B["t"].astype(f"datetime64[{unit}]")
    keys, start = np.unique(key, return_index=True)
    end = np.r_[start[1:], len(key)]
    R = {"t": keys, "o": B["o"][start], "h": np.maximum.reduceat(B["h"], start),
         "l": np.minimum.reduceat(B["l"], start), "c": B["c"][end - 1]}
    pos = np.searchsorted(keys, key, side="right") - 1          # the longer candle this one belongs to
    last_bar = (np.arange(len(key)) == end[pos] - 1)            # it is the last 15-minute candle of it
    done = np.where(last_bar, pos, pos - 1)
    return R, done


def context(B: dict) -> dict:
    n = len(B["c"])
    a14 = V.atr(B, 14)
    H, h_done = resample(B, "h")
    sh = V.smc_v2(H, 5)
    h1dir = np.where(h_done >= 0, sh["dir"][np.maximum(h_done, 0)], 0)
    h1dir = np.where(h1dir == 2, 1, np.where(h1dir == 1, -1, 0))
    sr = V.sr_channels_v2(H)["channels"]
    D, d_done = resample(B, "D")
    sma = np.full(len(D["c"]), np.nan)
    cs = np.cumsum(D["c"])
    sma[49:] = (cs[49:] - np.r_[0, cs[:-50]]) / 50
    dside = np.where(d_done >= 0, np.sign(D["c"][np.maximum(d_done, 0)] - sma[np.maximum(d_done, 0)]), 0)
    dside = np.nan_to_num(dside)
    day = B["t"].astype("datetime64[D]")
    dpos = np.searchsorted(D["t"], day)                      # the day this candle is in
    pdh = np.where(dpos >= 1, D["h"][np.maximum(dpos - 1, 0)], np.nan)
    pdl = np.where(dpos >= 1, D["l"][np.maximum(dpos - 1, 0)], np.nan)
    hour = (B["t"].astype("datetime64[h]") - B["t"].astype("datetime64[D]")).astype(int)
    sess = np.where((hour >= 7) & (hour < 12), 1, np.where((hour >= 12) & (hour < 17), 2, 3))
    return {"a14": a14, "h1dir": h1dir, "sr": sr, "h_done": h_done, "dside": dside, "pdh": pdh, "pdl": pdl,
            "sess": sess, "day": day.astype(int), "year": B["t"].astype("datetime64[Y]").astype(int) + 1970, "n": n}


def inter(a, b):
    lo, hi = max(a[0], b[0]), min(a[1], b[1])
    return (lo, hi) if lo <= hi else None


def trade(B, C, d, entry, s, first_stop_only, stop, risk):
    """R of one trade entered at `entry` on candle s (outcomes from s, or s + 1)."""
    o, h, l, c = B["o"], B["h"], B["l"], B["c"]
    n = len(c)
    target = entry + d * TARGET_R * risk
    a = s if first_stop_only else s + 1
    b = min(n, s + 1 + HOLD)
    if a >= b:
        return None
    if d == 1:
        st_hit = l[a:b] <= stop; tg_hit = h[a:b] >= target
    else:
        st_hit = h[a:b] >= stop; tg_hit = l[a:b] <= target
    if first_stop_only:
        tg_hit = tg_hit.copy(); tg_hit[0] = False
    js = np.argmax(st_hit) if st_hit.any() else None
    jt = np.argmax(tg_hit) if tg_hit.any() else None
    if js is not None and (jt is None or js <= jt):
        px = o[a + js] if (o[a + js] - stop) * d < 0 and js > 0 else stop      # a gap through the stop fills at the open
        r = (px - entry) * d / risk
    elif jt is not None:
        r = TARGET_R
    else:
        r = (c[b - 1] - entry) * d / risk
    return r - COST / risk


def events(B: dict, C: dict, k: int) -> list:
    """Every trade the grammar makes on one swing length, as tuples
    (k, break flags, zone, entry, h1 agrees, daily agrees, session, day, year, R, fwd16)."""
    o, h, l, c = B["o"], B["h"], B["l"], B["c"]
    n = len(c)
    S = V.smc_v2(B, k)
    brk = S["bos"] + S["choch"]
    idx = np.nonzero(brk)[0]
    fv = S["fvgs"]
    fv_created = np.array([g[3] for g in fv]) if fv else np.zeros(0, int)
    out = []
    last_choch = {1: -10**9, -1: -10**9}
    for q, i in enumerate(idx):
        d = int(brk[i])
        is_choch = S["choch"][i] != 0
        if is_choch:
            last_choch[d] = i
        flags = (1 if is_choch else 0) | (2 if not is_choch else 0) | \
                (4 if (not is_choch and i - last_choch[d] <= 40) else 0) | 8
        a = C["a14"][i]
        if not np.isfinite(a) or a <= 0:
            continue
        if d == 1:
            origin, top, ls = S["s_low"][i], h[i], S["ls"][i]
        else:
            origin, top, ls = S["s_high"][i], l[i], S["hs"][i]
        r = (top - origin) * d
        if not np.isfinite(r) or r <= 0:
            continue
        P = lambda f: top - d * f * r          # noqa: E731
        zones = {}
        for z, f in FIBS.items():
            zones[z] = (P(f), P(f))
        band = tuple(sorted((P(0.618), P(0.5))))
        # newest unfilled gap made during the leg, in the break's direction
        if len(fv):
            cand = np.nonzero((fv_created > ls) & (fv_created <= i))[0]
            for g_i in cand[::-1]:
                g = fv[g_i]
                if g[0] == d and (g[4] is None or g[4] > i):
                    zones["fvg"] = (g[1], g[2]); break
        # order block: the last opposite candle of the leg before the break
        seg = np.arange(ls, i)
        opp = seg[(c[seg] < o[seg]) if d == 1 else (c[seg] > o[seg])]
        if len(opp):
            j = opp[-1]; zones["ob"] = (l[j], h[j])
        hd = C["h_done"][i]
        if hd >= 0 and C["sr"][hd]:
            lo_leg, hi_leg = sorted((origin, top))
            inside = [(b_, t_) for t_, b_ in C["sr"][hd] if b_ >= lo_leg and t_ <= hi_leg]
            if inside:
                zones["sr"] = max(inside, key=lambda z: z[1]) if d == 1 else min(inside, key=lambda z: z[0])
        lo_leg, hi_leg = sorted((origin, top))
        pds = [x for x in (C["pdh"][i], C["pdl"][i]) if np.isfinite(x) and lo_leg < x < hi_leg]
        if pds:
            x = max(pds) if d == 1 else min(pds)
            zones["pd"] = (x - 0.1 * a, x + 0.1 * a)
        zones["band"] = band
        for a_, b_ in PAIRS:
            if a_ in zones and b_ in zones:
                z = inter(zones[a_], zones[b_])
                if z:
                    zones[f"{a_}+{b_}"] = z
        # the live window
        nxt = idx[q + 1] if q + 1 < len(idx) else n
        end = min(n - 1, i + WINDOW, nxt)
        w = np.arange(i + 1, end + 1)
        if not len(w):
            continue
        bad = (c[w] < origin) if d == 1 else (c[w] > origin)
        if bad.any():
            w = w[:np.argmax(bad) + 1]
        stop = origin - d * 0.1 * a
        for z in ZONES:
            if z not in zones:
                continue
            zlo, zhi = zones[z]
            edge = zhi if d == 1 else zlo
            touch = (l[w] <= edge) if d == 1 else (h[w] >= edge)
            if not touch.any():
                continue
            j = int(w[np.argmax(touch)])
            for e in ENTRIES:
                if e == "E1":
                    entry = min(o[j], edge) if d == 1 else max(o[j], edge)
                    s, first = j, True
                else:
                    m_ = np.arange(j, min(n - 1, j + CONFIRM) + 1)
                    if e == "E2":
                        ok = (c[m_] > edge) if d == 1 else (c[m_] < edge)
                    else:
                        ok = np.array([(c[m] > h[m - 3:m].max()) if d == 1 else (c[m] < l[m - 3:m].min()) for m in m_])
                    gone = (c[m_] < origin) if d == 1 else (c[m_] > origin)
                    if not ok.any() or (gone.any() and np.argmax(gone) < np.argmax(ok)):
                        continue
                    s = int(m_[np.argmax(ok)]); entry = c[s]; first = False
                risk = (entry - stop) * d
                if risk < 0.2 * a:
                    continue
                R = trade(B, C, d, entry, s, first, stop, risk)
                if R is None:
                    continue
                f16 = ((c[min(n - 1, s + 16)] - entry) * d - COST) / a
                out.append((k, flags, ZONES.index(z), ENTRIES.index(e), int(C["h1dir"][s] == d),
                            int(C["dside"][s] == d), int(C["sess"][s]), int(C["day"][s]), int(C["year"][s]),
                            float(R), float(f16)))
    return out


def run_all(B: dict) -> np.ndarray:
    C = context(B)
    rows = []
    for k in KS:
        rows += events(B, C, k)
    return np.array(rows, dtype=float) if rows else np.zeros((0, 11))


def stats(T: np.ndarray, period) -> dict:
    """Per pattern: trades, average R, day-clustered t. Keyed by pattern index."""
    y0, y1 = period
    T = T[(T[:, 8] >= y0) & (T[:, 8] <= y1)]
    out = {}
    if not len(T):
        return out
    for ki, k in enumerate(KS):
        Tk = T[T[:, 0] == k]
        for bi, _ in enumerate(BREAKS):
            Tb = Tk[(Tk[:, 1].astype(int) & (1 << bi)) > 0]
            for zi in range(len(ZONES)):
                Tz = Tb[Tb[:, 2] == zi]
                for ei in range(len(ENTRIES)):
                    Te = Tz[Tz[:, 3] == ei]
                    for hi, hn in enumerate(HTF):
                        Th = Te if hn == "any" else Te[Te[:, 4] == 1] if hn == "h1" else \
                            Te[Te[:, 5] == 1] if hn == "daily" else Te[(Te[:, 4] == 1) & (Te[:, 5] == 1)]
                        for si, sn in enumerate(SESS):
                            Ts = Th if sn == "any" else Th[Th[:, 6] == si]
                            if len(Ts) < 2:
                                continue
                            _, inv = np.unique(Ts[:, 7], return_inverse=True)
                            daym = np.bincount(inv, Ts[:, 9]) / np.bincount(inv)
                            nd = len(daym)
                            sd = daym.std(ddof=1) if nd > 1 else 0
                            t = daym.mean() / (sd / math.sqrt(nd)) if sd > 0 else 0.0
                            key = (ki, bi, zi, ei, hi, si)
                            out[key] = (len(Ts), float(Ts[:, 9].mean()), float(t), float(Ts[:, 10].mean()))
    return out


def p_one(t):
    return 0.5 * math.erfc(t / math.sqrt(2))


def search(T: np.ndarray) -> tuple[list, list]:
    """Discovery then validation (Benjamini-Hochberg at 10%)."""
    disc = stats(T, DISC)
    fwd = [key for key, (n, avg, t, _) in disc.items() if n >= 150 and avg > 0 and t > 3]
    vali = stats(T, VALI)
    ps = sorted(((p_one(vali[key][2]) if key in vali and vali[key][0] >= 2 else 1.0), key) for key in fwd)
    m = len(ps)
    cut = 0
    for r_, (p, _) in enumerate(ps, 1):
        if p <= 0.10 * r_ / m:
            cut = r_
    return fwd, [key for _, key in ps[:cut]]


def name(key):
    ki, bi, zi, ei, hi, si = key
    return f"k{KS[ki]} {BREAKS[bi]} {ZONES[zi]} {ENTRIES[ei]} htf={HTF[hi]} sess={SESS[si]}"


def sim_job(seed):
    B = load(range(2008, 2021))
    S = shuffle_days(B, np.random.default_rng(seed))
    T = run_all(S)
    fwd, surv = search(T)
    return seed, len(fwd), len(surv)


def main():
    print("loading", flush=True)
    B = load(range(2008, 2027))
    T = run_all(B)
    np.save(os.path.join(HERE, "round52_trades.npy"), T)
    print(f"trades in the atlas: {len(T):,}", flush=True)
    fwd, surv = search(T)
    print(f"real: {len(fwd)} patterns through discovery, {len(surv)} through validation", flush=True)
    disc, vali = stats(T, DISC), stats(T, VALI)
    for key in sorted(fwd, key=lambda k_: -disc[k_][2])[:30]:
        v = vali.get(key, (0, 0, 0, 0))
        print(f"  {name(key):60s} disc n={disc[key][0]:5d} {disc[key][1]:+.3f}R t={disc[key][2]:.2f} | "
              f"vali n={v[0]:4d} {v[1]:+.3f}R t={v[2]:.2f}", flush=True)
    with ProcessPoolExecutor(max_workers=int(os.environ.get("WORKERS", "9"))) as ex:
        sims = list(ex.map(sim_job, range(1, N_SIMS + 1)))
    for seed, a, b in sims:
        print(f"  simulation {seed:2d}: {a} through discovery, {b} through validation", flush=True)
    sim_disc = float(np.mean([a for _, a, _ in sims])); sim_vali = float(np.mean([b for _, _, b in sims]))
    print(f"simulations: on average {sim_disc:.1f} through discovery, {sim_vali:.2f} through validation", flush=True)
    hold = stats(T, (HOLD_FROM, 2026))
    res = []
    alpha = 0.05 / max(1, len(surv))
    beat_sims = len(surv) > sim_vali
    for key in surv:
        hv = hold.get(key, (0, 0.0, 0.0, 0.0))
        ok = hv[0] >= 2 and hv[1] > 0 and p_one(hv[2]) < alpha and beat_sims
        res.append({"pattern": name(key), "disc": disc[key], "vali": vali[key], "hold": hv,
                    "hold_p": p_one(hv[2]) if hv[0] >= 2 else 1.0, "pass": ok})
        print(f"HOLD-OUT {name(key):60s} n={hv[0]} {hv[1]:+.3f}R t={hv[2]:.2f} -> {'PASS' if ok else 'fail'}", flush=True)
    summary = {"patterns": len(KS) * len(BREAKS) * len(ZONES) * len(ENTRIES) * len(HTF) * len(SESS),
               "trades": int(len(T)), "discovery": len(fwd), "validation": len(surv),
               "sims": [{"seed": s, "discovery": a, "validation": b} for s, a, b in sims],
               "sim_mean_discovery": sim_disc, "sim_mean_validation": sim_vali, "holdout": res,
               "top_discovery": [{"pattern": name(k_), "disc": disc[k_], "vali": vali.get(k_)}
                                 for k_ in sorted(fwd, key=lambda k_: -disc[k_][2])[:50]],
               "run": datetime.now(timezone.utc).isoformat()}
    with open(os.path.join(HERE, "round52_results.json"), "w") as f:
        json.dump(summary, f, indent=2)


if __name__ == "__main__":
    main()
