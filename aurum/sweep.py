"""The language sweep (aurum/SWEEP_PLAN.md): every chart we hold, every timeframe, read bar by bar in
the Aurum language, and every phrase of up to three words scored by three fixed test trades.

A bar is read twice, as a long and as a short, in ten slots (Tide, Pulse, Ground, Clock, Hand, Side,
Range, Day, Rhythm, Kin). Each phrase's net R is summed per cluster (a day, week or month) with
np.bincount, which gives a cluster-robust t for every phrase at once. Market patterns and universal
patterns (pooled over markets) go through the plan's gates: discovery with a Benjamini-Hochberg
correction, validation, then the holdout once.

    python -m aurum sweep            # round 1, logs to the ledger, writes store/sweep/round1.json
"""
from __future__ import annotations

import gc
import itertools
import json
import math
import time
from pathlib import Path as FPath

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view as swv
from scipy import stats as st

from . import data as D
from .config import DATA, STORE, SPLITS
from .stats import jsonable

OUT = STORE / "sweep"
LOG = OUT / "progress.log"
H_P1, H_P2, H_P3 = 24, 6, 24

# ------------------------------------------------------------------ the vocabulary

SLOTS = {
    "tide": ["with", "against", "split"],
    "pulse": ["turning", "driving", "fading", "dead"],
    "ground": ["stretched", "wall", "cramped", "fair", "open"],
    "clock": ["news", "asia", "london", "new york", "late"],
    "hand": ["clean", "costly"],
    "side": ["long", "short"],
    "range": ["compressed", "normal", "expanded"],
    "day": ["mon", "tue", "wed", "thu", "fri", "weekend"],
    "rhythm": ["inside", "outside", "push", "reject", "plain"],
    "kin": ["with", "against", "quiet"],
}
NAMES = list(SLOTS)
SIZE = {k: len(v) for k, v in SLOTS.items()}
PROBES = ["P1", "P2", "P3"]

# timeframe: minutes, higher-frame multiples, cluster unit
TF = {
    "M15": dict(minutes=15, mult=(4, 16), cluster="day"),
    "M30": dict(minutes=30, mult=(2, 8), cluster="day"),
    "H1": dict(minutes=60, mult=(4, 24), cluster="day"),
    "H4": dict(minutes=240, mult=(6, 30), cluster="week"),
    "D": dict(minutes=1440, mult=(5, 21), cluster="month"),
}

GATE = dict(m_disc_n=200, m_val_n=60, m_val_t=2.5, u_disc_n=1000, u_markets=8, u_market_n=30, u_share=0.7,
            u_val_t=3.0, u_val_share=0.6, q=0.01, years=3, hold_t=2.0)

# ------------------------------------------------------------------ markets and costs

MAJORS = {"eurusd", "gbpusd", "usdjpy", "audusd", "usdcad", "usdchf", "nzdusd"}
EM = {"usdcnh", "usdczk", "usdhuf", "usdmxn", "usdpln", "usdzar"}
SPREAD = {"brentcmdusd": 4, "lightcmdusd": 4, "gascmdusd": 8, "dieselcmdusd": 8, "coppercmdusd": 6,
          "xagusd": 8, "xptcmdusd": 10, "xpdcmdusd": 10, "btcusd": 6, "ethusd": 6}
METALS = {"xauusd", "xagusd", "xptcmdusd", "xpdcmdusd", "coppercmdusd"}
ENERGY = {"brentcmdusd", "lightcmdusd", "gascmdusd", "dieselcmdusd"}
CRYPTO = {"btcusd", "ethusd", "adausd", "bchusd", "ltcusd", "xlmusd"}


def group(name: str) -> str:
    if name in METALS:
        return "metal"
    if name in ENERGY:
        return "energy"
    if name in CRYPTO:
        return "crypto"
    if "idx" in name:
        return "index"
    if "cmd" in name:
        return "softs"
    return "fx"


def spread_bps(name: str) -> float:
    if name in SPREAD:
        return SPREAD[name]
    g = group(name)
    if g == "fx":
        return 0.8 if name in MAJORS else 5.0 if name in EM else 1.5
    return {"index": 1.5, "softs": 10.0, "crypto": 15.0}.get(g, 10.0)


def cost(name: str, price: np.ndarray, atr_h1: np.ndarray) -> np.ndarray:
    """Spread once plus slippage on entry and exit, in price units."""
    if name == "xauusd":
        return np.maximum(0.20, price * 0.8e-4) + 2 * 0.02 * atr_h1
    return price * spread_bps(name) * 1e-4 + 2 * 0.03 * atr_h1


# ------------------------------------------------------------------ data

def _read(path: FPath) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["t"] = pd.to_datetime(df["time_utc"])
    return df[["t", "open", "high", "low", "close"]]


def _clean(df: pd.DataFrame, minutes: int, crypto: bool) -> pd.DataFrame:
    df = df.sort_values("t").drop_duplicates("t", keep="last")
    df = df[df["high"] > df["low"]]
    if not crypto:
        dow, hr = df["t"].dt.dayofweek, df["t"].dt.hour
        df = df[(dow < 5) | ((dow == 6) & (hr >= 21))]
    df = df[df["t"] >= pd.Timestamp("2007-01-01")].reset_index(drop=True)
    df["tc"] = df["t"] + pd.Timedelta(minutes=minutes)
    return df


def load_h1_all() -> dict[str, pd.DataFrame]:
    out = {}
    for p in sorted((DATA / "markets").glob("*_h1.csv.gz")):
        name = p.name.replace("_h1.csv.gz", "")
        out[name] = _clean(_read(p), 60, name in CRYPTO)
    for name in ("eurusd", "gbpusd", "usdjpy", "audusd", "xagusd"):
        p = DATA / f"{name}_h1.csv"
        if name not in out and p.exists():
            out[name] = _clean(_read(p), 60, False)
    g = D.load_h1(extend=True)[["t", "open", "high", "low", "close"]]
    out["xauusd"] = _clean(g, 60, False)
    return out


def load_lower() -> dict[str, dict[str, pd.DataFrame]]:
    """15- and 30-minute charts: gold's M15, Nasdaq's M30, any market M15 downloads present."""
    out = {"M15": {}, "M30": {}}
    try:
        out["M15"]["xauusd"] = _clean(D.load_m15()[["t", "open", "high", "low", "close"]], 15, False)
    except Exception as e:  # noqa: BLE001
        print("gold M15 unavailable:", e)
    for p in sorted((DATA / "markets").glob("*_m15.csv.gz")):
        name = p.name.replace("_m15.csv.gz", "")
        out["M15"][name] = _clean(_read(p), 15, name in CRYPTO)
    for p in sorted((DATA / "markets").glob("*_m30.csv.gz")):
        name = p.name.replace("_m30.csv.gz", "")
        out["M30"][name] = _clean(_read(p), 30, name in CRYPTO)
    return out


def resample(h1: pd.DataFrame, tf: str) -> pd.DataFrame:
    """H4 bars on a 21:00 UTC grid; D bars as New York trading days (17:00 New York roll)."""
    if tf == "H4":
        key = ((h1["t"] - pd.Timestamp("2000-01-02 21:00")) // pd.Timedelta(hours=4)).values
        need = 2
    else:
        ny = h1["t"].dt.tz_localize("UTC").dt.tz_convert("America/New_York")
        key = (ny + pd.Timedelta(hours=7)).dt.normalize().dt.tz_localize(None).values
        need = 6
    g = h1.assign(k=key).groupby("k", sort=True)
    df = g.agg(t=("t", "first"), tc=("tc", "last"), open=("open", "first"), high=("high", "max"),
               low=("low", "min"), close=("close", "last"), nb=("open", "size"))
    return df[df["nb"] >= need].drop(columns="nb").reset_index(drop=True)


# ------------------------------------------------------------------ reading the bars

def _sma(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(x).rolling(n, min_periods=n).mean().values


def _atr(h, l, c, n=14):
    pc = np.concatenate([[np.nan], c[:-1]])
    tr = np.nanmax(np.vstack([h - l, np.abs(h - pc), np.abs(l - pc)]), axis=0)
    return pd.Series(tr).rolling(n, min_periods=n).mean().values


def _clock(tc: pd.Series, tf: str) -> np.ndarray:
    if tf == "D":
        return np.full(len(tc), -1, np.int8)            # no clock on daily bars
    h = tc.dt.hour.values
    out = np.where((h >= 22) | (h < 7), 1, np.where(h < 12, 2, np.where(h < 17, 3, 4))).astype(np.int8)
    news = (D.mark_events(tc) != "").values
    out[news] = 0
    return out


def base_frame(df: pd.DataFrame, tf: str) -> dict:
    """Arrays shared by both directions: prices, ATR, trends, moves, levels."""
    o, h, l, c = (df[k].values.astype(float) for k in ("open", "high", "low", "close"))
    a = _atr(h, l, c)
    m1, m2 = TF[tf]["mult"]
    tr1 = np.sign(c - _sma(c, 20 * m1))
    tr2 = np.sign(c - _sma(c, 20 * m2))
    mv6 = (c - np.roll(c, 6)) / a
    mv24 = (c - np.roll(c, 24)) / a
    mv6[:6] = np.nan
    mv24[:24] = np.nan
    hh8 = pd.Series(h).shift(1).rolling(8).max().values
    ll8 = pd.Series(l).shift(1).rolling(8).min().values
    hh100 = pd.Series(h).shift(1).rolling(100).max().values
    ll100 = pd.Series(l).shift(1).rolling(100).min().values
    dev = (c - _sma(c, 20)) / a
    rng = a / pd.Series(a).rolling(100, min_periods=100).mean().values
    ph, pl = np.roll(h, 1), np.roll(l, 1)
    pos = (c - l) / np.where(h > l, h - l, np.nan)
    return dict(o=o, h=h, l=l, c=c, a=a, tr1=tr1, tr2=tr2, mv6=mv6, mv24=mv24, hh8=hh8, ll8=ll8,
                hh100=hh100, ll100=ll100, dev=dev, rng=rng, inside=(h <= ph) & (l >= pl),
                outside=(h > ph) & (l < pl), pos=pos, n=len(c))


def words(B: dict, d: int, clock: np.ndarray, dow: np.ndarray, kin: np.ndarray, costr: np.ndarray) -> np.ndarray:
    """The ten slot codes for every bar read in direction d (+1 long, -1 short); -1 = no reading."""
    n = B["n"]
    W = np.full((n, 10), -1, np.int8)
    t1, t2 = B["tr1"] * d, B["tr2"] * d
    W[:, 0] = np.where((t1 > 0) & (t2 > 0), 0, np.where((t1 < 0) & (t2 < 0), 1, 2))
    m6, m24 = B["mv6"] * d, B["mv24"] * d
    brk = (B["c"] > B["hh8"]) if d > 0 else (B["c"] < B["ll8"])
    W[:, 1] = np.where(brk & (m24 <= -1.0), 0, np.where(m6 >= 1.5, 1, np.where(m6 <= -1.5, 2, 3)))
    room = ((B["hh100"] - B["c"]) if d > 0 else (B["c"] - B["ll100"])) / B["a"]
    W[:, 2] = np.where(B["dev"] * d > 2, 0, np.where(room <= 0, 4, np.where(room < 0.5, 1, np.where(room < 1.5, 2, np.where(room < 3, 3, 4)))))
    W[:, 3] = clock
    W[:, 4] = (costr >= 0.2).astype(np.int8)
    W[:, 5] = 0 if d > 0 else 1
    W[:, 6] = np.where(B["rng"] < 0.75, 0, np.where(B["rng"] > 1.33, 2, 1))
    W[:, 7] = dow
    shape = np.where(B["inside"], 0, np.where(B["outside"], 1,
                     np.where(B["pos"] * d + (1 - d) / 2 >= 0.75, 2, np.where(B["pos"] * d + (1 - d) / 2 <= 0.25, 3, 4))))
    W[:, 8] = shape
    W[:, 9] = np.where(np.isnan(kin), 2, np.where(kin * d >= 0.75, 0, np.where(kin * d <= -0.75, 1, 2)))
    return W


def probes(B: dict, d: int, name: str, tf: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Net R of the three test trades from every bar, the costs in R (P1, and per ATR for P2/P3) and validity."""
    o, h, l, c, a, n = B["o"], B["h"], B["l"], B["c"], B["a"], B["n"]
    a_h1 = a * math.sqrt(60 / TF[tf]["minutes"])
    R1 = np.full(n, np.nan)
    R2 = np.full(n, np.nan)
    R3 = np.full(n, np.nan)
    m = n - H_P1 - 1
    if m <= 0:
        return R1, R2, R3, np.full(n, np.nan), np.full(n, np.nan)
    entry = o[1:m + 1]
    aa = a[:m]
    cst = cost(name, entry, a_h1[:m])
    risk = 1.5 * aa
    stop = entry - d * risk
    tgt = entry + d * 2 * risk
    hw, lw, ow = swv(h[1:], H_P1)[:m], swv(l[1:], H_P1)[:m], swv(o[1:], H_P1)[:m]
    if d > 0:
        sh, th = lw <= stop[:, None], hw >= tgt[:, None]
    else:
        sh, th = hw >= stop[:, None], lw <= tgt[:, None]
    js = np.where(sh.any(1), sh.argmax(1), H_P1)
    jt = np.where(th.any(1), th.argmax(1), H_P1)
    rows = np.arange(m)
    op_s = ow[rows, np.minimum(js, H_P1 - 1)]
    stop_px = np.where(d > 0, np.minimum(stop, op_s), np.maximum(stop, op_s))
    stop_px = np.where(js == 0, stop, stop_px)          # the entry bar itself: the stop level
    exit_px = np.where((js < H_P1) & (js <= jt), stop_px, np.where(jt < H_P1, tgt, c[H_P1:H_P1 + m]))
    R1[:m] = d * (exit_px - entry) / risk - cst / risk
    R2[:m] = d * (c[6:6 + m] - entry) / aa - cst / aa
    R3[:m] = d * (c[H_P1:H_P1 + m] - entry) / aa - cst / aa
    C1 = np.full(n, np.nan)
    C1[:m] = cst / risk
    CA = np.full(n, np.nan)
    CA[:m] = cst / aa
    return R1, R2, R3, C1, CA


# ------------------------------------------------------------------ kin

def kin_moves(frames: dict[str, pd.DataFrame], bases: dict[str, dict]) -> dict[str, np.ndarray]:
    """For each market, its group peers' 24-bar moves in ATR, each signed by its discovery-period
    correlation with the market, averaged, aligned to the market's own bars."""
    disc0, disc1 = (pd.Timestamp(x) for x in SPLITS["discovery"])
    mv = {k: pd.Series(bases[k]["mv24"], index=frames[k]["tc"].values) for k in frames}
    ret = {k: pd.Series(np.diff(np.log(bases[k]["c"]), prepend=np.nan), index=frames[k]["tc"].values) for k in frames}
    out = {}
    by_group: dict[str, list[str]] = {}
    for k in frames:
        by_group.setdefault(group(k), []).append(k)
    for k in frames:
        peers = [p for p in by_group[group(k)] if p != k]
        acc, cnt = np.zeros(len(frames[k])), np.zeros(len(frames[k]))
        idx = frames[k]["tc"].values
        for p in peers:
            j = pd.concat([ret[k], ret[p]], axis=1, join="inner").dropna()
            j = j[(j.index >= disc0) & (j.index <= disc1)]
            if len(j) < 500:
                continue
            rho = np.corrcoef(j.iloc[:, 0], j.iloc[:, 1])[0, 1]
            if not np.isfinite(rho) or abs(rho) < 0.1:
                continue
            v = mv[p].reindex(idx).values * np.sign(rho)
            ok = np.isfinite(v)
            acc[ok] += v[ok]
            cnt[ok] += 1
        out[k] = np.where(cnt >= 1, acc / np.maximum(cnt, 1), np.nan)
    return out


# ------------------------------------------------------------------ data quality (round 1b)

def quality(B: dict) -> np.ndarray:
    """Readings the test trades can be trusted on. Round 1 showed frozen quotes (cadjpy 2008-2010)
    producing +10R averages on near-zero ATR. Dropped: ATR under 15% of the market's median ATR-to-price,
    and any bar in the 24-bar test window whose range exceeds 15 ATR (a bad print)."""
    rel = B["a"] / B["c"]
    ok = rel >= 0.15 * np.nanmedian(rel)
    big = (B["h"] - B["l"]) > 15 * np.concatenate([[np.nan], B["a"][:-1]])
    nxt = np.zeros(B["n"], bool)
    if B["n"] > H_P1 + 1:
        nxt[:B["n"] - H_P1] = swv(big[1:], H_P1).any(1)[:B["n"] - H_P1]
    return ok & ~nxt


# ------------------------------------------------------------------ one timeframe: rows

def split_code(tc: np.ndarray) -> np.ndarray:
    out = np.full(len(tc), -1, np.int8)
    for i, sp in enumerate(("discovery", "validation", "holdout")):
        a, b = (np.datetime64(pd.Timestamp(x)) for x in SPLITS[sp])
        out[(tc >= a) & (tc <= b)] = i
    return out


def cluster_id(tc: pd.Series, unit: str) -> np.ndarray:
    base = pd.Timestamp("2007-01-01")
    days = ((tc - base) // pd.Timedelta(days=1)).values
    if unit == "day":
        return days.astype(np.int32)
    if unit == "week":
        return (days // 7).astype(np.int32)
    return ((tc.dt.year - 2007) * 12 + tc.dt.month - 1).values.astype(np.int32)


def build_rows(frames: dict[str, pd.DataFrame], tf: str) -> dict[str, dict]:
    """Per market: word codes, probe R, costs, split and cluster for every bar in both directions."""
    bases = {k: base_frame(f, tf) for k, f in frames.items()}
    kin = kin_moves(frames, bases)
    rows = {}
    for k, f in frames.items():
        B = bases[k]
        clock = _clock(f["tc"], tf)
        dow = np.where(f["tc"].dt.dayofweek.values >= 5, 5, f["tc"].dt.dayofweek.values).astype(np.int8)
        sp = split_code(f["tc"].values)
        cl = cluster_id(f["tc"], TF[tf]["cluster"])
        yr = f["tc"].dt.year.values.astype(np.int16)
        parts = []
        for d in (1, -1):
            R1, R2, R3, C1, CA = probes(B, d, k, tf)
            W = words(B, d, clock, dow, kin[k], np.nan_to_num(C1, nan=1.0))
            ok = (sp >= 0) & np.isfinite(R1) & np.isfinite(B["a"]) & (B["a"] > 0) & np.isfinite(B["tr2"]) \
                & np.isfinite(B["hh100"]) & np.isfinite(B["rng"]) & np.isfinite(B["mv24"])
            ok &= np.arange(B["n"]) < B["n"] - H_P1 - 1
            ok &= quality(B)
            parts.append(dict(W=W[ok], R=np.vstack([R1[ok], R2[ok], R3[ok]]).astype(np.float32),
                              C=np.vstack([C1[ok], CA[ok], CA[ok]]).astype(np.float32), sp=sp[ok], cl=cl[ok], yr=yr[ok],
                              bar=np.flatnonzero(ok).astype(np.int32), d=np.full(ok.sum(), d, np.int8)))
        rows[k] = {key: np.concatenate([p[key] for p in parts], axis=-1 if key in ("R", "C") else 0) for key in parts[0]}
    return rows


# ------------------------------------------------------------------ phrase statistics

FIXED: list[tuple[int, ...]] | None = None    # round 2: the plan's fixed four-word phrase shapes


def combos(tf: str) -> list[tuple[int, ...]]:
    if FIXED is not None:
        return [c for c in FIXED if not (tf == "D" and NAMES.index("clock") in c)]
    slots = [i for i, s in enumerate(NAMES) if not (tf == "D" and s == "clock")]
    out = []
    for r in (1, 2, 3):
        out += list(itertools.combinations(slots, r))
    return out


def key_of(W: np.ndarray, combo: tuple[int, ...]) -> tuple[np.ndarray, int]:
    k = np.zeros(len(W), np.int64)
    K = 1
    for s in combo:
        k = k * SIZE[NAMES[s]] + W[:, s]
        K *= SIZE[NAMES[s]]
    return k, K


def cluster_sums(key, K, cl, G, r, c):
    """Per phrase key x cluster: sums of R, of cost-in-R, and counts."""
    idx = key * G + cl
    S = np.bincount(idx, weights=r, minlength=K * G).reshape(K, G)
    Cs = np.bincount(idx, weights=c, minlength=K * G).reshape(K, G)
    N = np.bincount(idx, minlength=K * G).reshape(K, G).astype(np.float64)
    return S, Cs, N


def phrase_stats(S, Cs, N):
    """Mean, mean at 1.5x costs, cluster-robust t and one-sided p for every phrase key."""
    n = N.sum(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        m = S.sum(1) / n
        mc = Cs.sum(1) / n
        G = (N > 0).sum(1)
        ss = (S ** 2).sum(1) - 2 * m * (S * N).sum(1) + m ** 2 * (N ** 2).sum(1)
        var = ss / n ** 2 * G / np.maximum(G - 1, 1)
        t = m / np.sqrt(var)
    p = st.norm.sf(t)
    return n, m, m - 0.5 * mc, t, p, G


def describe(combo, key: int) -> str:
    parts = []
    for s in reversed(combo):
        size = SIZE[NAMES[s]]
        parts.append(f"{NAMES[s]}={SLOTS[NAMES[s]][key % size]}")
        key //= size
    return " + ".join(reversed(parts))


def mask_of(W: np.ndarray, combo, key: int) -> np.ndarray:
    m = np.ones(len(W), bool)
    for s in reversed(combo):
        size = SIZE[NAMES[s]]
        m &= W[:, s] == key % size
        key //= size
    return m


# ------------------------------------------------------------------ the round

def log(msg: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(LOG, "a") as fh:
        fh.write(line + "\n")


def scan_tf(tf: str, frames: dict[str, pd.DataFrame]) -> tuple[list[dict], list[dict], dict]:
    """Discovery and validation stats for every phrase on one timeframe: market tests and universal tests."""
    rows = build_rows(frames, tf)
    log(f"{tf}: {len(rows)} markets, {sum(len(v['W']) for v in rows.values()):,} readings")
    G = int(max(v["cl"].max() for v in rows.values() if len(v["cl"]))) + 1
    market_tests, universal_tests = [], []
    for cid, combo in enumerate(combos(tf)):
        for pi in range(3):
            pooled = {s: None for s in (0, 1)}
            per_market = {s: {} for s in (0, 1)}
            for k, v in rows.items():
                key, K = key_of(v["W"], combo)
                for s in (0, 1):
                    sel = v["sp"] == s
                    if not sel.any():
                        continue
                    S, Cs, N = cluster_sums(key[sel], K, v["cl"][sel], G, v["R"][pi][sel], v["C"][pi][sel])
                    n, m, m15, t, p, _ = phrase_stats(S, Cs, N)
                    per_market[s][k] = (n, m, m15, t, p)
                    if pooled[s] is None:
                        pooled[s] = [S, Cs, N]
                    else:
                        pooled[s][0] += S
                        pooled[s][1] += Cs
                        pooled[s][2] += N
            for k, ms in per_market[0].items():
                n, m, m15, t, p = ms
                keys = np.flatnonzero(n >= GATE["m_disc_n"])
                if not len(keys):
                    continue
                vs = per_market[1].get(k)
                nan = np.full(len(keys), np.nan)
                market_tests.append(pd.DataFrame(dict(
                    tf=tf, probe=PROBES[pi], cid=cid, key=keys, market=k, n=n[keys].astype(np.int32),
                    m=m[keys].astype(np.float32), m15=m15[keys].astype(np.float32), t=t[keys].astype(np.float32), p=p[keys],
                    vn=vs[0][keys].astype(np.int32) if vs else np.zeros(len(keys), np.int32),
                    vm=vs[1][keys].astype(np.float32) if vs else nan, vt=vs[3][keys].astype(np.float32) if vs else nan)))
            if pooled[0] is None:
                continue
            n, m, m15, t, p, _ = phrase_stats(*pooled[0])
            vn, vm, _, vt, _, _ = phrase_stats(*pooled[1]) if pooled[1] is not None else [np.zeros_like(n)] * 6
            K = len(n)
            for key in range(K):
                big = [(k, ms[1][key]) for k, ms in per_market[0].items() if ms[0][key] >= GATE["u_market_n"]]
                if n[key] < GATE["u_disc_n"] or len(big) < GATE["u_markets"]:
                    continue
                vbig = [(k, ms[1][key]) for k, ms in per_market[1].items() if ms[0][key] >= GATE["u_market_n"]]
                universal_tests.append(dict(tf=tf, probe=PROBES[pi], cid=cid, key=key, n=int(n[key]), m=float(m[key]),
                                            m15=float(m15[key]), t=float(t[key]), p=float(p[key]), markets=len(big),
                                            share=float(np.mean([x > 0 for _, x in big])),
                                            vn=int(vn[key]), vm=float(vm[key]), vt=float(vt[key]),
                                            vshare=float(np.mean([x > 0 for _, x in vbig])) if vbig else np.nan))
        gc.collect()
    market_tests = pd.concat(market_tests, ignore_index=True) if market_tests else pd.DataFrame()
    log(f"{tf}: {len(market_tests):,} market tests, {len(universal_tests):,} universal tests")
    return market_tests, universal_tests, rows


def bh(p: np.ndarray, q: float) -> np.ndarray:
    """Benjamini-Hochberg: which hypotheses are rejected at false-discovery rate q."""
    m = len(p)
    if not m:
        return np.zeros(0, bool)
    order = np.argsort(p)
    ok = p[order] <= q * np.arange(1, m + 1) / m
    k = np.flatnonzero(ok).max() + 1 if ok.any() else 0
    out = np.zeros(m, bool)
    out[order[:k]] = True
    return out


def years_positive(v: dict, combo, key, pi, markets=None) -> tuple[int, dict]:
    """Validation years with a positive average for this phrase (pooled over the given markets)."""
    by = {}
    for k, rows in v.items():
        if markets is not None and k not in markets:
            continue
        sel = (rows["sp"] == 1) & mask_of(rows["W"], combo, key)
        for y, r in zip(rows["yr"][sel], rows["R"][pi][sel]):
            by.setdefault(int(y), []).append(r)
    means = {y: float(np.mean(r)) for y, r in by.items()}
    return sum(1 for x in means.values() if x > 0), means


def holdout(v: dict, combo, key, pi, markets=None) -> dict:
    sel_r, sel_c, G = [], [], 0
    S_all = None
    for k, rows in v.items():
        if markets is not None and k not in markets:
            continue
        sel = (rows["sp"] == 2) & mask_of(rows["W"], combo, key)
        sel_r.append(rows["R"][pi][sel])
        sel_c.append(rows["cl"][sel])
    r = np.concatenate(sel_r) if sel_r else np.zeros(0)
    cl = np.concatenate(sel_c) if sel_c else np.zeros(0, np.int32)
    if not len(r):
        return {"n": 0}
    u, inv = np.unique(cl, return_inverse=True)
    S = np.bincount(inv, weights=r)[None, :]
    N = np.bincount(inv).astype(float)[None, :]
    n, m, _, t, p, _ = phrase_stats(S, np.zeros_like(S), N)
    return {"n": int(n[0]), "avg_r": float(m[0]), "t": float(t[0])}


def run_round2(slots: list[str] | None = None) -> dict:
    """Round 2 of the plan: four-word phrases, from the slots of round 1's validated patterns or, when
    there are none, Clock x Day x Side x Range (time-of-week drift), on the intraday timeframes."""
    global FIXED
    slots = slots or ["clock", "day", "side", "range"]
    FIXED = [tuple(sorted(NAMES.index(x) for x in slots))]
    try:
        return run(2, tfs=["H1", "H4", "M15", "M30"])
    finally:
        FIXED = None


def run(round_no: int = 1, tfs: list[str] | None = None, ledger=None) -> dict:
    from .ledger import Ledger, hyp_id
    led = ledger or Ledger()
    OUT.mkdir(parents=True, exist_ok=True)
    LOG.write_text("")
    t0 = time.time()
    h1 = load_h1_all()
    lower = load_lower()
    log(f"data: {len(h1)} hourly markets; M15 {list(lower['M15'])}; M30 {list(lower['M30'])}")
    plan = {"M15": lower["M15"], "M30": lower["M30"], "H1": h1,
            "H4": {k: resample(f, "H4") for k, f in h1.items()}, "D": {k: resample(f, "D") for k, f in h1.items()}}
    result = {"round": round_no, "gate": GATE, "tfs": {}, "market_survivors": [], "universal_survivors": []}
    all_m, all_u, kept_rows = [], [], {}
    for name in ("market_top", "market_bottom", "universal_top", "universal_bottom"):
        result[name] = []
    for tf in tfs or ["H1", "H4", "D", "M15", "M30"]:
        frames = {k: f for k, f in plan[tf].items() if len(f) > 3000 or (tf == "D" and len(f) > 600)}
        if not frames:
            continue
        mt, ut, rows = scan_tf(tf, frames)
        all_m.append(mt)
        all_u += ut
        kept_rows[tf] = rows
        result["tfs"][tf] = {"markets": len(frames), "market_tests": len(mt), "universal_tests": len(ut)}
        log(f"elapsed {time.time() - t0:.0f}s")

    # discovery: BH across each level, then the remaining discovery conditions
    M = pd.concat([x for x in all_m if len(x)], ignore_index=True) if any(len(x) for x in all_m) else pd.DataFrame(columns=["p"])
    U = pd.DataFrame(all_u)
    M["bh"] = bh(M["p"].fillna(1).values, GATE["q"]) if len(M) else []
    U["bh"] = bh(U["p"].fillna(1).values, GATE["q"]) if len(U) else []
    M_d = M[M["bh"] & (M["m"] > 0) & (M["m15"] > 0)] if len(M) else M
    U_d = U[U["bh"] & (U["m"] > 0) & (U["m15"] > 0) & (U["share"] >= GATE["u_share"])] if len(U) else U
    log(f"discovery: {len(M_d):,} of {len(M):,} market tests and {len(U_d):,} of {len(U):,} universal tests pass")
    M_v = M_d[(M_d["vn"] >= GATE["m_val_n"]) & (M_d["vm"] > 0) & (M_d["vt"] >= GATE["m_val_t"])]
    U_v = U_d[(U_d["vt"] >= GATE["u_val_t"]) & (U_d["vm"] > 0) & (U_d["vshare"] >= GATE["u_val_share"])]
    log(f"validation (before the years check): {len(M_v):,} market, {len(U_v):,} universal")

    def finish(row, markets):
        pi = PROBES.index(row["probe"])
        rows = kept_rows[row["tf"]]
        combo, key = combos(row["tf"])[int(row["cid"])], int(row["key"])
        ny, means = years_positive(rows, combo, key, pi, markets)
        out = {**{k: row[k] for k in row.index if k not in ("cid", "key", "bh")},
               "phrase": describe(combo, key), "val_years_positive": ny, "val_year_means": means}
        spec = {"origin": "sweep", "round": round_no, "tf": row["tf"], "probe": row["probe"], "phrase": out["phrase"],
                "market": row.get("market", "pooled") if markets else "pooled", "version": 1}
        hid = hyp_id(spec)
        passed = ny >= GATE["years"]
        if not led.tested(hid, "validation"):
            led.append({"hyp_id": hid, "split": "validation", "origin": "sweep", "spec": spec,
                        "description": f"sweep {spec['market']} {row['tf']} {row['probe']}: {out['phrase']}",
                        "status": "passed_validation" if passed else "failed_validation",
                        "stats": {"n": row["vn"], "avg_r": row["vm"], "t": row["vt"], "years_positive": ny}})
        if passed:
            prior = [x for x in led.records() if x.get("hyp_id") == hid and x.get("split") == "holdout"]
            if prior:
                out["holdout"] = {"status": "opened before: " + prior[0].get("status", "")}
            else:
                hv = holdout(rows, combo, key, pi, markets)
                status = ("proven" if hv.get("n", 0) and hv["avg_r"] > 0 and hv["t"] >= GATE["hold_t"] else
                          "weak" if hv.get("n", 0) and hv["avg_r"] > 0 else "contradicted")
                hv["status"] = status
                out["holdout"] = hv
                led.append({"hyp_id": hid, "split": "holdout", "origin": "sweep", "spec": spec,
                            "description": f"sweep {spec['market']} {row['tf']} {row['probe']}: {out['phrase']}, holdout opened once",
                            "status": status, "stats": hv})
        out["verdict"] = out.get("holdout", {}).get("status", "failed validation years")
        return out

    for _, r in M_v.sort_values("t", ascending=False).iterrows():
        result["market_survivors"].append(finish(r, {r["market"]}))
    for _, r in U_v.sort_values("t", ascending=False).iterrows():
        result["universal_survivors"].append(finish(r, None))
    # one batch record per level, so every test counts as a trial
    for level, T, Dd in (("market", M, M_d), ("universal", U, U_d)):
        spec = {"origin": "sweep", "round": round_no, "level": level, "kind": "sweep_batch", "version": 1}
        led.append({"hyp_id": hyp_id(spec), "split": "discovery", "origin": "sweep", "spec": spec, "trials": int(len(T)),
                    "status": "tested", "description": f"sweep round {round_no}: {len(T):,} {level} phrase tests, {len(Dd):,} passed discovery"})
    # what discovery looked like, for the report: the strongest tests either way
    for level, T in (("market", M), ("universal", U)):
        if len(T):
            for name, part in ((f"{level}_top", T.nlargest(40, "t")), (f"{level}_bottom", T.nsmallest(20, "t"))):
                part = part.assign(phrase=[describe(combos(tf)[int(c)], int(k)) for tf, c, k in zip(part["tf"], part["cid"], part["key"])])
                result[name] = part[[c for c in part.columns if c not in ("cid", "key", "bh")]].to_dict("records")
    result["counts"] = {"market_tests": int(len(M)), "universal_tests": int(len(U)),
                        "market_discovery": int(len(M_d)), "universal_discovery": int(len(U_d)),
                        "market_validation": int(len(M_v)), "universal_validation": int(len(U_v))}
    result["elapsed_s"] = round(time.time() - t0)
    (OUT / f"round{round_no}.json").write_text(json.dumps(jsonable(result), indent=1, default=str))
    log(f"done in {result['elapsed_s']}s: {result['counts']}")
    return result
