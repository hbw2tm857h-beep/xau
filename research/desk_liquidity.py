"""Liquidity ladder study (9 Dec 2026).

Bradley asked how the "Liquidity Master" idea (a depth ladder of likely resting orders beside
price, with a buy wall and a sell wall and a record of how often walls held) could be improved
and rebuilt from scratch for the desk. Before anything is drawn, this script rebuilds the idea
from its published rules and checks what is actually true about it.

Pools (the published rules, rebuilt here):
  - swing stops: when a swing high confirms (STRENGTH lower highs each side), a pool of buy stops
    from the high up to 0.75 ATR above it; the mirror below a swing low
  - rejection wicks: a wick of at least 0.45 ATR becomes a pool over the wick's own range
  - every bar each pool above price is eaten up to that bar's high (below: down to its low); fully
    traded means gone; weight halves every 300 bars, dropped after four half-lives
  - every 10 bars a ladder of 80 rows over the last 300 bars' range (plus a margin) spreads each
    pool's remaining zone over the rows it overlaps, smoothed once with its neighbours
  - sell wall = biggest row at least 0.3 ATR above the close, buy wall the mirror
  - a test starts when price reaches a wall; a close 0.5 ATR through it = broke, 0.5 ATR back =
    held; no verdict within 60 bars = dropped

Questions, stated before looking at the results:
  Q1  Do walls hold more often than a "ghost" level at the same side and the same ATR distance
      taken from another moment (same reach, no liquidity)? The original claims about 5 in 10 is
      what a market that ignores walls scores; a ghost measures that directly.
  Q2  Improvement ideas, each judged on held-out years:
      a. wall type: a wall built mostly from swing STOPS should be run (stops fuel a break), one
         built mostly from WICKS (orders that already absorbed a push) should hold
      b. fresh versus already partly eaten walls
      c. walls against the trend (close vs 50 EMA) versus with it
      d. clustered walls (three or more pools in the row) versus single pools
  Q3  Draw on liquidity: which wall does price reach first? Distance alone (other side's
      distance over the sum, the rule that worked for PDH/PDL) versus distance plus the walls'
      relative size. Brier on held-out years.

A finding counts only if it holds on the held-out years (2019-2022) at least as strongly as on
the build years (up to 2018) and the held-out group has at least 200 tests. 2023 onwards stays
sealed and is not read here.

Run: PYTHONPATH=. ~/dev/xau/.venv/bin/python research/desk_liquidity.py
Writes research/desk_liquidity.json.
"""
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from engine.lab import harness as H  # noqa: E402

STRENGTH, STOP_ZONE, WICK_MIN = 4, 0.75, 0.45
HALF_LIFE, ROWS, COVER, EVERY = 300, 80, 300, 10
WALL_MIN, VERDICT, TIMEOUT, RACE = 0.3, 0.5, 60, 200
VAL_START, SEALED = pd.Timestamp("2019-01-01"), pd.Timestamp("2023-01-01")


def atr_rma(h, l, c, n=14):
    tr = np.maximum(h - l, np.maximum(abs(h - np.roll(c, 1)), abs(l - np.roll(c, 1))))
    tr[0] = h[0] - l[0]
    out = np.empty_like(tr)
    out[:n] = np.nan
    out[n - 1] = tr[:n].mean()
    for i in range(n, len(tr)):
        out[i] = (out[i - 1] * (n - 1) + tr[i]) / n
    return out


def ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy()


def pivots(h, l, s):
    """ph[i]: bar i - s was a swing high confirmed on bar i (strictly higher than s bars each side)."""
    n = len(h)
    ph, pl = np.zeros(n, bool), np.zeros(n, bool)
    for i in range(2 * s, n):
        k = i - s
        win_h = np.r_[h[k - s:k], h[k + 1:i + 1]]
        win_l = np.r_[l[k - s:k], l[k + 1:i + 1]]
        ph[i] = h[k] > win_h.max()
        pl[i] = l[k] < win_l.min()
    return ph, pl


def run(df):
    """Walk the candles once; return wall tests, ghost tests and wall races."""
    t = df.index.to_numpy()
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    a = atr_rma(h, l, c)
    e50 = ema(c, 50)
    ph, pl = pivots(h, l, STRENGTH)
    n = len(c)
    cap = 4000
    P = {k: np.zeros(cap) for k in ("lo", "hi", "eat", "w0", "birth")}
    side = np.zeros(cap, np.int8)       # +1 above price (eaten from below by highs), -1 below
    kind = np.zeros(cap, np.int8)       # 1 swing stops, 2 wick
    alive = np.zeros(cap, bool)
    rowh = np.zeros(ROWS)

    def add(lo, hi, sd, kd, eat, i):
        free = np.flatnonzero(~alive)
        j = free[0]
        P["lo"][j], P["hi"][j], P["eat"][j], P["w0"][j], P["birth"][j] = lo, hi, eat, 1.0, i
        side[j], kind[j], alive[j] = sd, kd, True

    tests, sample_walls, races = [], [], []
    active = []           # open tests: dict
    noted = None          # walls noted at the last sample: list of dicts
    for i in range(30, n):
        ai = a[i]
        if np.isnan(ai):
            continue
        # eat pools with this bar
        m = alive & (side == 1)
        P["eat"][m] = np.maximum(P["eat"][m], h[i])
        alive[m & (P["eat"] >= P["hi"])] = False
        m = alive & (side == -1)
        P["eat"][m] = np.minimum(P["eat"][m], l[i])
        alive[m & (P["eat"] <= P["lo"])] = False
        alive[alive & (i - P["birth"] > 4 * HALF_LIFE)] = False
        # new pools from this closed bar
        if ph[i]:
            k = i - STRENGTH
            hi_ = h[k] + STOP_ZONE * a[k]
            eat = h[k + 1:i + 1].max()
            if eat < hi_:
                add(h[k], hi_, 1, 1, max(eat, h[k]), i)
        if pl[i]:
            k = i - STRENGTH
            lo_ = l[k] - STOP_ZONE * a[k]
            eat = l[k + 1:i + 1].min()
            if eat > lo_:
                add(lo_, l[k], -1, 1, min(eat, l[k]), i)
        top, bot = max(o[i], c[i]), min(o[i], c[i])
        if h[i] - top >= WICK_MIN * ai:
            add(top, h[i], 1, 2, top, i)
        if bot - l[i] >= WICK_MIN * ai:
            add(l[i], bot, -1, 2, bot, i)

        # open tests: verdicts on closes
        still = []
        for T in active:
            d = (c[i] - T["level"]) * T["sd"] / T["atr"]      # + = through the wall
            if d >= VERDICT:
                T["held"] = 0
                tests.append(T)
            elif d <= -VERDICT:
                T["held"] = 1
                tests.append(T)
            elif i - T["start"] < TIMEOUT:
                still.append(T)
        active = still
        # noted walls reached this bar start a test (one open test per wall side and source)
        if noted:
            for W in noted:
                if W.get("done"):
                    continue
                reached = h[i] >= W["level"] if W["sd"] == 1 else l[i] <= W["level"]
                if reached and not any(T["sd"] == W["sd"] and T["ghost"] == W["ghost"] for T in active):
                    T = dict(W, start=i, atr=ai, year=pd.Timestamp(t[i]).year)
                    active.append(T)
                    W["done"] = True

        if i % EVERY:
            continue
        # ladder on a fixed grid over the last COVER bars plus a margin
        lo_r, hi_r = l[max(0, i - COVER):i + 1].min(), h[max(0, i - COVER):i + 1].max()
        mg = 0.1 * (hi_r - lo_r)
        step = (hi_r - lo_r + 2 * mg) / ROWS
        # snap the grid to multiples of a rounded step so rows do not slide with every tick
        mag = 10 ** np.floor(np.log10(step))
        step = np.ceil(step / mag * 4) / 4 * mag
        base = np.floor((lo_r - mg) / step) * step
        edges = base + step * np.arange(ROWS + 1)
        idx = np.flatnonzero(alive)
        if len(idx) == 0:
            continue
        r_lo = np.where(side[idx] == 1, np.maximum(P["lo"][idx], P["eat"][idx]), P["lo"][idx])
        r_hi = np.where(side[idx] == 1, P["hi"][idx], np.minimum(P["hi"][idx], P["eat"][idx]))
        ln = np.maximum(r_hi - r_lo, 1e-12)
        w = P["w0"][idx] * 0.5 ** ((i - P["birth"][idx]) / HALF_LIFE)
        ov = np.clip(np.minimum(r_hi[:, None], edges[None, 1:]) - np.maximum(r_lo[:, None], edges[None, :-1]), 0, None)
        share = ov / ln[:, None]
        contrib = share * w[:, None]
        rows = contrib.sum(0)
        rows_stop = contrib[kind[idx] == 1].sum(0)
        npools = (ov > 0).sum(0)
        fresh = (contrib * (np.where(side[idx] == 1, P["eat"][idx] <= P["lo"][idx], P["eat"][idx] >= P["hi"][idx]))[:, None]).sum(0)
        sm = np.convolve(np.r_[rows[0], rows, rows[-1]], [0.25, 0.5, 0.25], "valid")
        mid = (edges[:-1] + edges[1:]) / 2
        if sm.max() <= 0:
            continue
        up = np.flatnonzero(mid >= c[i] + WALL_MIN * ai)
        dn = np.flatnonzero(mid <= c[i] - WALL_MIN * ai)
        noted = []
        info = {}
        for sd, cand in ((1, up), (-1, dn)):
            if len(cand) == 0 or sm[cand].max() <= 0:
                continue
            r = cand[np.argmax(sm[cand])]
            W = dict(level=mid[r], sd=sd, ghost=False, dist=abs(mid[r] - c[i]) / ai, size=sm[r] / sm.max(),
                     stop_share=rows_stop[r] / max(rows[r], 1e-12), fresh_share=fresh[r] / max(rows[r], 1e-12),
                     pools=int(npools[r]), with_trend=int((c[i] > e50[i]) == (sd == -1)), t=i)
            noted.append(W)
            info[sd] = W
            sample_walls.append((i, sd, W["dist"]))
        if 1 in info and -1 in info:
            races.append(dict(i=i, du=info[1]["dist"], dd=info[-1]["dist"], su=sm[up].max(), sd_=sm[dn].max(),
                              lu=info[1]["level"], ld=info[-1]["level"], year=pd.Timestamp(t[i]).year))
        # ghosts: same side, a wall distance taken from an earlier sample (same reach, no liquidity)
        if len(sample_walls) > 50:
            for sd in (1, -1):
                past = [d for (_, s2, d) in sample_walls[-400:-20] if s2 == sd]
                if past:
                    d = past[(i * 7919) % len(past)]
                    noted.append(dict(level=c[i] + sd * d * ai, sd=sd, ghost=True, dist=d, size=np.nan, stop_share=np.nan,
                                      fresh_share=np.nan, pools=0, with_trend=int((c[i] > e50[i]) == (sd == -1)), t=i))

    # races: which wall is reached first within RACE bars
    out_r = []
    for R in races:
        i = R["i"]
        hu = np.flatnonzero(h[i + 1:i + 1 + RACE] >= R["lu"])
        hd = np.flatnonzero(l[i + 1:i + 1 + RACE] <= R["ld"])
        fu = hu[0] if len(hu) else 10**9
        fd = hd[0] if len(hd) else 10**9
        if fu == fd:          # both in the same candle or neither: no answer
            continue
        out_r.append(dict(R, up_first=int(fu < fd)))
    return pd.DataFrame(tests), pd.DataFrame(out_r)


def rate(x):
    return (round(float(x.held.mean()), 3), int(len(x))) if len(x) else (None, 0)


def brier(p, y):
    return round(float(((p - y) ** 2).mean()), 4)


def main():
    markets = H.MARKETS
    allT, allR = [], []
    for m in markets:
        df = H._read(H.FILES[m])
        df = df[df.index < SEALED]
        T, R = run(df)
        T["market"], R["market"] = m, m
        allT.append(T)
        allR.append(R)
        tr = T[(T.year < 2019)]
        print(f"{m:7s} tests {len(T):6d}  wall held {rate(T[~T.ghost])}  ghost held {rate(T[T.ghost])}", flush=True)
    # gold on 15-minute candles as a second timeframe
    m15 = H._read([f"data/xauusd_m15_{y}.csv.gz" for y in range(2008, 2023)])
    T, R = run(m15)
    T["market"], R["market"] = "XAUUSD_M15", "XAUUSD_M15"
    allT.append(T)
    allR.append(R)
    print(f"XAU M15 tests {len(T):6d}  wall held {rate(T[~T.ghost])}  ghost held {rate(T[T.ghost])}", flush=True)

    T = pd.concat(allT, ignore_index=True)
    R = pd.concat(allR, ignore_index=True)
    T.to_pickle(os.path.join(ROOT, ".cache", "liq_tests.pkl"))
    R.to_pickle(os.path.join(ROOT, ".cache", "liq_races.pkl"))
    res = {}
    for per, sel in (("build", T.year < 2019), ("held_out", T.year >= 2019)):
        X = T[sel]
        W, G = X[~X.ghost], X[X.ghost]
        r = {"wall": rate(W), "ghost": rate(G)}
        r["stops_wall"] = rate(W[W.stop_share >= 0.6])
        r["wick_wall"] = rate(W[W.stop_share <= 0.4])
        r["fresh"] = rate(W[W.fresh_share >= 0.6])
        r["eaten"] = rate(W[W.fresh_share < 0.6])
        r["with_trend"] = rate(W[W.with_trend == 1])
        r["against_trend"] = rate(W[W.with_trend == 0])
        r["ghost_with_trend"] = rate(G[G.with_trend == 1])
        r["ghost_against_trend"] = rate(G[G.with_trend == 0])
        r["cluster3"] = rate(W[W.pools >= 3])
        r["single"] = rate(W[W.pools <= 1])
        for lo_, hi_ in ((0.3, 1), (1, 2), (2, 4), (4, 99)):
            r[f"wall_d{lo_}-{hi_}"] = rate(W[(W.dist >= lo_) & (W.dist < hi_)])
            r[f"ghost_d{lo_}-{hi_}"] = rate(G[(G.dist >= lo_) & (G.dist < hi_)])
        res[per] = r
    # races: distance-only versus distance + size, fitted on build years, judged on held out
    R["x_dist"] = R.dd / (R.du + R.dd)                       # near sell wall -> up first likelier
    R["x_size"] = np.log(R.su / R.sd_)
    tr, te = R[R.year < 2019], R[R.year >= 2019]
    bins = np.linspace(0, 1, 11)
    tab = tr.groupby(pd.cut(tr.x_dist, bins)).up_first.mean()
    p_dist = pd.cut(te.x_dist, bins).map(tab).astype(float).fillna(tr.up_first.mean()).to_numpy()
    from numpy.linalg import lstsq
    Xb = np.c_[np.ones(len(tr)), np.log(tr.x_dist.clip(0.01, 0.99) / (1 - tr.x_dist.clip(0.01, 0.99))), tr.x_size]
    # logistic fit by a few Newton steps
    beta = np.zeros(3)
    for _ in range(25):
        p = 1 / (1 + np.exp(-Xb @ beta))
        g = Xb.T @ (tr.up_first.to_numpy() - p)
        Hm = (Xb * (p * (1 - p))[:, None]).T @ Xb
        beta += lstsq(Hm, g, rcond=None)[0]
    Xt = np.c_[np.ones(len(te)), np.log(te.x_dist.clip(0.01, 0.99) / (1 - te.x_dist.clip(0.01, 0.99))), te.x_size]
    p_both = 1 / (1 + np.exp(-Xt @ beta))
    y = te.up_first.to_numpy()
    res["race"] = {"held_out_races": int(len(te)), "brier_coin": brier(np.full(len(y), 0.5), y),
                   "brier_distance": brier(p_dist, y), "brier_distance_plus_size": brier(p_both, y),
                   "size_coef": round(float(beta[2]), 3), "nearer_wall_first": round(float(((p_dist > 0.5) == (y == 1)).mean()), 3),
                   "bigger_wall_first": round(float(((te.x_size > 0).to_numpy() == (y == 1)).mean()), 3)}
    with open(os.path.join(ROOT, "research", "desk_liquidity.json"), "w") as f:
        json.dump(res, f, indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
