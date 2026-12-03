"""ICT (The Inner Circle Trader) models on 5-minute gold, written as exact rules.

The rules, the variants, the periods and the pass bar are pre-registered in
research/ICT.md and were committed before any result was read. This file is the
machinery: context (New York time, sessions, liquidity, daily bias), the price
patterns (swings, fair value gaps, market structure shifts, breakers, SMT), the
seven model families, and the order simulator.

Everything is causal: a value used at the close of candle i depends only on
candles up to and including i. A swing high at k (high above both neighbours) is
known at the close of k+1.

Data: data/ict/xauusd_m5_<year>.csv.gz and xagusd (research/ict_fetch_m5.py).
"""
from __future__ import annotations

import csv
import glob
import gzip
import math
import os
import statistics as st
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
UTC = timezone.utc
NY = ZoneInfo("America/New_York")
M5 = timedelta(minutes=5)

COST = 0.35         # dollars a trade, as every gold round
BUF = 0.20          # stop placed this far beyond the swing that defines it
MIN_GAP_ATR = 0.10  # a fair value gap must be at least this many 5-minute ATRs wide
FLAT_NY = 16.0      # anything open is closed at 16:00 New York
MSS_MINUTES = 120   # a shift must come within 2 hours of the sweep
ENTRY_MINUTES = 60  # an entry order lives for 1 hour after it is set

# Windows in New York hours (start, end)
LONDON_KZ = (2.0, 5.0)
NY_KZ = (7.0, 10.0)   # ICT: 07:00-10:00 for FX pairs (spot gold), 08:30-11:00 for index futures
SILVER_BULLETS = [(3.0, 4.0), (10.0, 11.0), (14.0, 15.0)]
MACROS = [(8 + 50 / 60, 9 + 10 / 60), (9 + 50 / 60, 10 + 10 / 60), (10 + 50 / 60, 11 + 10 / 60),
          (13 + 10 / 60, 13 + 40 / 60), (15 + 15 / 60, 15 + 45 / 60)]
ASIA = (20.0, 24.0)   # 20:00-00:00 New York, the evening before the midnight open


# ---------------------------------------------------------------- data
def load_m15() -> dict:
    """The committed 15-minute gold candles (data/xauusd_m15_*.csv.gz), 2008 on."""
    return load("xauusd", os.path.join(ROOT, "data"), "xauusd_m15_*.csv.gz")


def load(sym: str = "xauusd", folder: str | None = None, pattern: str | None = None) -> dict:
    folder = folder or os.path.join(ROOT, "data", "ict")
    rows = {}
    for p in sorted(glob.glob(os.path.join(folder, pattern or f"{sym}_m5_*.csv.gz"))):
        with gzip.open(p, "rt") as f:
            for r in csv.DictReader(f):
                o, h, l, c = float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])
                if h - l <= 0 and o == c:
                    continue
                rows[r["time_utc"]] = (o, h, l, c)
    keys = sorted(rows)
    if not keys:
        return {"t": [], "o": np.array([]), "h": np.array([]), "l": np.array([]), "c": np.array([])}
    ts = [datetime.strptime(k, "%Y-%m-%d %H:%M").replace(tzinfo=UTC) for k in keys]
    a = np.array([rows[k] for k in keys], dtype=float)
    return from_rows(ts, a)


def from_rows(ts: list, a: np.ndarray) -> dict:
    keep = [i for i, t in enumerate(ts) if _open(t)]
    ts = [ts[i] for i in keep]
    a = a[keep]
    return {"t": ts, "o": a[:, 0], "h": a[:, 1], "l": a[:, 2], "c": a[:, 3]}


def _open(t):
    ny = t.astimezone(NY)
    wd, h = ny.weekday(), ny.hour
    return not (wd == 5 or (wd == 4 and h >= 17) or (wd == 6 and h < 18))


# ---------------------------------------------------------------- context
class Ctx:
    """Per-candle context. Hours are New York hours of the candle's start; the
    trading day runs 18:00-17:00 New York and is named by the date it ends on."""

    def __init__(self, B: dict):
        self.B = B
        gaps = [(B["t"][k + 1] - B["t"][k]).total_seconds() / 60 for k in range(min(len(B["t"]) - 1, 500))]
        self.bar_min = int(min(gaps)) if gaps else 5   # 5 or 15: the candle length in minutes
        self.mss_within = MSS_MINUTES // self.bar_min
        self.entry_life = ENTRY_MINUTES // self.bar_min
        t, o, h, l, c = B["t"], B["o"], B["h"], B["l"], B["c"]
        n = self.n = len(t)
        ny = [x.astimezone(NY) for x in t]
        self.hr = np.array([x.hour + x.minute / 60 for x in ny])
        self.dow = np.array([x.weekday() for x in ny])
        td = [(x + timedelta(hours=6)).date() for x in ny]     # 18:00 New York starts the next day
        days = sorted(set(td))
        di = {d: k for k, d in enumerate(days)}
        self.day = np.array([di[d] for d in td])
        self.days = days
        D = len(days)
        dh, dl, do, dc = np.full(D, -np.inf), np.full(D, np.inf), np.full(D, np.nan), np.full(D, np.nan)
        for i in range(n):
            k = self.day[i]
            if np.isnan(do[k]):
                do[k] = o[i]
            dh[k], dl[k], dc[k] = max(dh[k], h[i]), min(dl[k], l[i]), c[i]
        self.dh, self.dl, self.do, self.dc = dh, dl, do, dc

        # ATR(14) on 5 minutes
        tr = np.maximum(h - l, np.maximum(np.abs(h - np.r_[c[0], c[:-1]]), np.abs(l - np.r_[c[0], c[:-1]])))
        cs = np.cumsum(tr)
        self.atr = np.full(n, np.nan)
        self.atr[14:] = (cs[14:] - cs[:-14]) / 14

        # previous-day levels, midnight open, Asia and London ranges (known only once complete)
        self.pdh, self.pdl = np.full(n, np.nan), np.full(n, np.nan)
        self.mid_open = np.full(n, np.nan)
        self.asia_h, self.asia_l = np.full(n, np.nan), np.full(n, np.nan)
        self.lon_h, self.lon_l = np.full(n, np.nan), np.full(n, np.nan)
        self.ipda_mid = np.full(n, np.nan)
        self.bias, self.htf = np.zeros(n, dtype=int), np.zeros(n, dtype=int)
        bias_d, htf_d = self._daily_bias(), self._htf()
        mo = ah = al = lh = ll = None
        cur = -1
        for i in range(n):
            k = self.day[i]
            if k != cur:
                cur, mo, ah, al, lh, ll = k, None, -np.inf, np.inf, -np.inf, np.inf
            hr = self.hr[i]
            if k >= 1:
                self.pdh[i], self.pdl[i] = dh[k - 1], dl[k - 1]
            if k >= 20:
                self.ipda_mid[i] = (dh[k - 20:k].max() + dl[k - 20:k].min()) / 2
            self.bias[i], self.htf[i] = bias_d[k], htf_d[k]
            # the session ranges are known once their last candle has closed
            if ASIA[0] <= hr < ASIA[1]:
                ah, al = max(ah, h[i]), min(al, l[i])
            if mo is None and hr < 17:
                mo = o[i]
            if mo is not None:
                self.mid_open[i] = mo
            if hr < 17 and np.isfinite(ah):
                self.asia_h[i], self.asia_l[i] = ah, al
            if LONDON_KZ[0] <= hr < LONDON_KZ[1]:
                lh, ll = max(lh, h[i]), min(ll, l[i])
            if LONDON_KZ[1] <= hr < 17 and np.isfinite(lh):
                self.lon_h[i], self.lon_l[i] = lh, ll
        # the Asia range is complete from midnight on; before that it is still forming
        forming = (self.hr >= 18) | (self.hr < 0)
        self.asia_h[forming] = np.nan
        self.asia_l[forming] = np.nan

        # 5-minute swings, known one candle later
        self.sh_at = np.full(n, -1)   # index of the last confirmed swing high known at i
        self.sl_at = np.full(n, -1)
        last_h = last_l = -1
        for i in range(n):
            if i >= 2:
                k = i - 1
                if h[k] > h[k - 1] and h[k] > h[i]:
                    last_h = k
                if l[k] < l[k - 1] and l[k] < l[i]:
                    last_l = k
            self.sh_at[i], self.sl_at[i] = last_h, last_l

        # fair value gaps formed at the close of i: (+1 bull, -1 bear), bottom, top
        self.fvg = np.zeros(n, dtype=int)
        self.fvg_lo, self.fvg_hi = np.full(n, np.nan), np.full(n, np.nan)
        for i in range(2, n):
            a = self.atr[i]
            if not np.isfinite(a):
                continue
            if l[i] - h[i - 2] >= MIN_GAP_ATR * a:
                self.fvg[i], self.fvg_lo[i], self.fvg_hi[i] = 1, h[i - 2], l[i]
            elif l[i - 2] - h[i] >= MIN_GAP_ATR * a:
                self.fvg[i], self.fvg_lo[i], self.fvg_hi[i] = -1, h[i], l[i - 2]

    def _daily_bias(self) -> np.ndarray:
        """ICT daily bias for day k, from the two completed days before it:
        a close beyond the earlier day's high (low) points higher (lower); a run
        above the earlier high (below the low) that closes back inside points the
        other way; an inside day or an outside day gives no bias."""
        dh, dl, dc = self.dh, self.dl, self.dc
        out = np.zeros(len(dh), dtype=int)
        for k in range(2, len(dh)):
            ph, pl, h1, l1, c1 = dh[k - 2], dl[k - 2], dh[k - 1], dl[k - 1], dc[k - 1]
            up, dn = h1 > ph, l1 < pl
            if up and dn:
                continue
            if c1 > ph:
                out[k] = 1
            elif c1 < pl:
                out[k] = -1
            elif up:
                out[k] = -1
            elif dn:
                out[k] = 1
        return out

    def _htf(self) -> np.ndarray:
        """The daily trend the live bot uses (daily Heikin Ashi colour and the
        50-day EMA agree), from completed days only."""
        dh, dl, do, dc = self.dh, self.dl, self.do, self.dc
        D = len(dh)
        out = np.zeros(D, dtype=int)
        ha_o = ha_c = None
        ema = None
        alpha = 2 / 51
        for k in range(D):
            if k >= 1:
                j = k - 1
                c_ = (do[j] + dh[j] + dl[j] + dc[j]) / 4
                o_ = (do[j] + dc[j]) / 2 if ha_o is None else (ha_o + ha_c) / 2
                ha_o, ha_c = o_, c_
                ema = dc[j] if ema is None else ema + alpha * (dc[j] - ema)
                if k >= 51:
                    if ha_c > ha_o and dc[j] > ema:
                        out[k] = 1
                    elif ha_c < ha_o and dc[j] < ema:
                        out[k] = -1
        return out

    def context_ok(self, i: int, d: int, ctx: str, price: float) -> bool:
        if ctx == "none":
            return True
        if ctx == "bias":
            return self.bias[i] == d
        if ctx == "htf":
            return self.htf[i] == d
        if ctx == "pd":       # long in discount, short in premium of the 20-day range
            m = self.ipda_mid[i]
            return np.isfinite(m) and (price < m if d == 1 else price > m)
        raise ValueError(ctx)

    def in_win(self, i: int, w: tuple) -> bool:
        return w[0] <= self.hr[i] < w[1]


# ---------------------------------------------------------------- setups
@dataclass
class Order:
    i: int          # set at the close of candle i
    d: int          # +1 long, -1 short
    entry: float    # limit price
    stop: float
    target: float | None   # None: the exit rule's R targets
    until: int      # last candle the order may fill on
    tag: str = ""


def liquidity(C: Ctx, i: int, window: tuple, side: int, tagged: bool = False):
    """Resting liquidity at candle i for a window: buy-side (side +1) levels above,
    sell-side below. Previous day's high/low, the Asia range, and in the New York
    window the London range. With `tagged`, each level comes with the New York
    hour its range ended (-6 for the previous day: the trading day's start)."""
    if side == 1:
        lv = [(C.pdh[i], -6.0), (C.asia_h[i], 0.0)] + ([(C.lon_h[i], LONDON_KZ[1])] if window[0] >= LONDON_KZ[1] else [])
    else:
        lv = [(C.pdl[i], -6.0), (C.asia_l[i], 0.0)] + ([(C.lon_l[i], LONDON_KZ[1])] if window[0] >= LONDON_KZ[1] else [])
    lv = [x for x in lv if np.isfinite(x[0])]
    return lv if tagged else [x[0] for x in lv]


def _resting(C: Ctx, start: int, day0: int, lv: list, side: int) -> list[float]:
    """Levels no candle traded through between the end of their range and the
    window's opening candle `start`."""
    B = C.B
    out = []
    day_hr = np.where(C.hr[day0:start] >= 18, C.hr[day0:start] - 24, C.hr[day0:start])
    for x, end_hr in lv:
        after = day_hr >= end_hr
        seg = (B["h"] if side == 1 else B["l"])[day0:start][after]
        if not len(seg) or (seg.max() <= x if side == 1 else seg.min() >= x):
            out.append(x)
    return out


def sweeps_and_shifts(C: Ctx, window: tuple, levels=None, smt=None):
    """Every sweep of resting liquidity inside the window followed by a market
    structure shift. Yields dicts with the sweep side, the extreme, the shift
    candle, the displacement leg's newest fair value gap, the leg's far end, and
    the swing that was broken. A level counts as resting if no candle of the
    trading day traded through it before the window opened. One setup per side
    per window."""
    B = C.B
    h, l, c = B["h"], B["l"], B["c"]
    n = C.n
    i = 1
    while i < n:
        if not C.in_win(i, window) or C.in_win(i - 1, window):
            i += 1
            continue
        # window opens at i
        start = i
        k = C.day[i]
        day0 = start
        while day0 > 0 and C.day[day0 - 1] == k:
            day0 -= 1
        lv_up = _resting(C, start, day0, (levels or liquidity)(C, start, window, 1, True), 1)
        lv_dn = _resting(C, start, day0, (levels or liquidity)(C, start, window, -1, True), -1)
        done = {1: False, -1: False}
        j = start
        while j < n and C.in_win(j, window) and C.day[j] == k:
            for side, lv in ((1, lv_up), (-1, lv_dn)):
                if done[side] or not lv:
                    continue
                hit = h[j] > min(lv) if side == 1 else l[j] < max(lv)
                if not hit:
                    continue
                if smt is not None and not smt(C, j, side):
                    continue
                done[side] = True
                s = _shift(C, j, side, window)
                if s:
                    yield s
            j += 1
        i = j + 1


def _shift(C: Ctx, j: int, side: int, window: tuple):
    """After a sweep at j on `side` (+1 swept highs, so the trade is short), the
    shift is the first close beyond the last swing on the other side that was
    confirmed before the sweep, within two hours and inside the window.
    A fair value gap in the trade's direction must form between the sweep and the
    shift (displacement)."""
    B = C.B
    h, l, c = B["h"], B["l"], B["c"]
    d = -side
    piv = C.sl_at[j] if d == -1 else C.sh_at[j]
    if piv < 0:
        return None
    level = l[piv] if d == -1 else h[piv]
    ext = h[j] if side == 1 else l[j]
    gap = None
    for m in range(j, min(j + C.mss_within, C.n)):
        if not C.in_win(m, window) or C.day[m] != C.day[j]:
            return None
        if side == 1:
            ext = max(ext, h[m])
        else:
            ext = min(ext, l[m])
        if C.fvg[m] == d and m > j:
            gap = m
        if (c[m] < level) if d == -1 else (c[m] > level):
            if gap is None:
                return None
            leg_end = l[j:m + 1].min() if d == -1 else h[j:m + 1].max()
            return {"j": j, "m": m, "d": d, "ext": ext, "gap": gap, "leg_end": leg_end, "piv": piv}
    return None


def _breaker(C: Ctx, s: dict):
    """The breaker for a shift: for a short, the last up-close candle at or before
    the broken swing low (the low that came before the sweep); for a long, the
    last down-close candle at or before the broken swing high."""
    B = C.B
    o, c = B["o"], B["c"]
    for k in range(s["piv"], max(s["piv"] - 6, 0), -1):
        if (s["d"] == -1 and c[k] > o[k]) or (s["d"] == 1 and c[k] < o[k]):
            return B["l"][k], B["h"][k]
    return None


def fam_model2022(C: Ctx, ctx: str, amd: bool):
    """F1, the 2022 mentorship model: sweep, shift with displacement, enter on the
    return to the fair value gap (near edge), stop beyond the sweep extreme."""
    out = []
    for w in (LONDON_KZ, NY_KZ):
        for s in sweeps_and_shifts(C, w):
            g, d = s["gap"], s["d"]
            entry = C.fvg_lo[g] if d == -1 else C.fvg_hi[g]   # near edge: first price a retrace meets
            stop = s["ext"] + BUF if d == -1 else s["ext"] - BUF
            if not C.context_ok(s["m"], d, ctx, entry):
                continue
            if amd and np.isfinite(C.mid_open[s["m"]]) and not (entry < C.mid_open[s["m"]] if d == 1 else entry > C.mid_open[s["m"]]):
                continue
            out.append(Order(s["m"], d, entry, stop, None, s["m"] + C.entry_life, "2022"))
    return out


def fam_silver_bullet(C: Ctx, ctx: str):
    """F2, the silver bullet: the first fair value gap whose displacement candle
    is inside the hour, with untaken liquidity at least 2R away in its direction.
    Enter on the return to the gap (near edge) before the hour ends; stop beyond
    the gap's first candle."""
    B = C.B
    h, l = B["h"], B["l"]
    out = []
    for w in SILVER_BULLETS:
        seen_day = -1
        for i in range(2, C.n):
            if C.day[i] == seen_day or not C.in_win(i - 1, w) or not C.in_win(i, w) or C.fvg[i] == 0:
                continue
            seen_day = C.day[i]
            d = C.fvg[i]
            entry = C.fvg_hi[i] if d == 1 else C.fvg_lo[i]
            stop = l[i - 2] - BUF if d == 1 else h[i - 2] + BUF
            risk = abs(entry - stop)
            k = C.day[i]
            day0 = i
            while day0 > 0 and C.day[day0 - 1] == k:
                day0 -= 1
            lv = _resting(C, i + 1, day0, liquidity(C, i, w, d, True), d)
            lv = [x for x in lv if (x - entry) * d > 0]
            if not lv or min(abs(x - entry) for x in lv) < 2 * risk:
                continue
            if not C.context_ok(i, d, ctx, entry):
                continue
            end = i
            while end + 1 < C.n and C.in_win(end + 1, w):
                end += 1
            out.append(Order(i, d, entry, stop, None, end, "sb"))
    return out


def fam_ote(C: Ctx, ctx: str, ext_target: bool):
    """F3, optimal trade entry: after a sweep and shift, a limit at the 70.5%
    retracement of the leg from the sweep extreme to the leg's far end; stop
    beyond the extreme; target the leg's end (0%) or the -27% extension."""
    out = []
    for w in (LONDON_KZ, NY_KZ):
        for s in sweeps_and_shifts(C, w):
            d, ext, end = s["d"], s["ext"], s["leg_end"]
            rng = abs(ext - end)
            entry = end - d * 0.705 * rng
            stop = ext - d * BUF
            target = end + d * 0.27 * rng if ext_target else end
            if not C.context_ok(s["m"], d, ctx, entry):
                continue
            out.append(Order(s["m"], d, entry, stop, target, s["m"] + 2 * C.entry_life, "ote"))
    return out


def fam_unicorn(C: Ctx, ctx: str):
    """F4, the unicorn: the shift's breaker overlaps the displacement gap; enter
    at the near edge of the overlap; stop beyond the sweep extreme."""
    out = []
    for w in (LONDON_KZ, NY_KZ):
        for s in sweeps_and_shifts(C, w):
            br = _breaker(C, s)
            if br is None:
                continue
            g, d = s["gap"], s["d"]
            lo, hi = max(br[0], C.fvg_lo[g]), min(br[1], C.fvg_hi[g])
            if lo >= hi:
                continue
            entry = lo if d == -1 else hi
            stop = s["ext"] - d * BUF
            if not C.context_ok(s["m"], d, ctx, entry):
                continue
            out.append(Order(s["m"], d, entry, stop, None, s["m"] + C.entry_life, "unicorn"))
    return out


def smt_check(C: Ctx, X: Ctx | None):
    """SMT divergence with silver: when gold sweeps a level on one side, silver
    has not traded beyond its own matching level (same session, same side)."""
    if X is None:
        return None
    idx = {t: k for k, t in enumerate(X.B["t"])}

    def ok(_C, j, side):
        k = idx.get(C.B["t"][j])
        if k is None:
            return False
        w = LONDON_KZ if C.hr[j] < LONDON_KZ[1] else NY_KZ
        lv = liquidity(X, k, w, side)
        if not lv:
            return False
        if side == 1:
            return X.B["h"][k] <= min(lv) and X.B["h"][max(k - X.entry_life, 0):k + 1].max() <= min(lv)
        return X.B["l"][k] >= max(lv) and X.B["l"][max(k - X.entry_life, 0):k + 1].min() >= max(lv)
    return ok


def fam_smt(C: Ctx, X: Ctx, ctx: str):
    """F5, the 2022 model entered only when silver does not confirm gold's sweep."""
    out = []
    check = smt_check(C, X)
    for w in (LONDON_KZ, NY_KZ):
        for s in sweeps_and_shifts(C, w, smt=check):
            g, d = s["gap"], s["d"]
            entry = C.fvg_lo[g] if d == -1 else C.fvg_hi[g]
            stop = s["ext"] - d * BUF
            if not C.context_ok(s["m"], d, ctx, entry):
                continue
            out.append(Order(s["m"], d, entry, stop, None, s["m"] + C.entry_life, "smt"))
    return out


def fam_macro(C: Ctx, ctx: str):
    """F6, the algorithmic macros: the first fair value gap formed inside a macro
    window; enter on the return to it before the window ends plus 10 minutes;
    stop beyond the gap's first candle."""
    B = C.B
    h, l = B["h"], B["l"]
    out = []
    for w in MACROS:
        seen = -1
        for i in range(2, C.n):
            if C.day[i] == seen or not C.in_win(i - 1, w) or not C.in_win(i, w) or C.fvg[i] == 0:
                continue
            seen = C.day[i]
            d = C.fvg[i]
            entry = C.fvg_hi[i] if d == 1 else C.fvg_lo[i]
            stop = l[i - 2] - BUF if d == 1 else h[i - 2] + BUF
            if not C.context_ok(i, d, ctx, entry):
                continue
            end = i
            while end + 1 < C.n and C.hr[end + 1] < w[1] + 10 / 60 and C.day[end + 1] == C.day[i]:
                end += 1
            out.append(Order(i, d, entry, stop, None, end, "macro"))
    return out


def asia_levels(C: Ctx, i: int, window: tuple, side: int, tagged: bool = False):
    x = C.asia_h[i] if side == 1 else C.asia_l[i]
    return ([(x, 0.0)] if tagged else [x]) if np.isfinite(x) else []


def fam_judas(C: Ctx, ctx: str, opposite: bool):
    """F7, the Judas swing: in the London kill zone, a run through one side of the
    Asia range, then a shift back with displacement; enter on the return to the
    gap; target the other side of the Asia range (when it is at least 1R away) or
    the exit rule's R targets."""
    out = []
    for s in sweeps_and_shifts(C, LONDON_KZ, levels=asia_levels):
        g, d, m = s["gap"], s["d"], s["m"]
        entry = C.fvg_lo[g] if d == -1 else C.fvg_hi[g]
        stop = s["ext"] - d * BUF
        if not C.context_ok(m, d, ctx, entry):
            continue
        target = None
        if opposite:
            target = C.asia_l[m] if d == -1 else C.asia_h[m]
            if not np.isfinite(target) or (target - entry) * d < abs(entry - stop):
                continue
        out.append(Order(m, d, entry, stop, target, m + C.entry_life, "judas"))
    return out


# ---------------------------------------------------------------- simulator
def simulate(C: Ctx, orders: list[Order], exit_rule: str, live: bool = False, flat: bool = True,
             min_risk: float = 0.0) -> list[dict]:
    """Limit orders, one trade at a time. A limit fills when a candle trades
    through it, at the limit or at the open if the candle opened beyond it. On the
    fill candle only the stop is checked. Exit rules: "ict" (all at 2R with ICT's
    stop management), "half" (the live bot's: half at 1R and the stop to entry,
    the rest at 2R), "own" (the order's own target with ICT's stop management),
    "2r" (all at 2R, no stop moves) or "target" (the order's own target, no stop
    moves). Anything open at 16:00 New York, or across a gap of more than two
    hours, is closed at that candle's close; with `flat` False (swing trades,
    round 43) only the gap rule applies. Fills with less than `min_risk` to the
    stop are skipped. Cost $0.35 a trade.

    With `live`, the list stops at the first order the data has not settled (an
    order that could still fill, or a trade still open), because one trade at a
    time means that order decides whether later ones happen."""
    B = C.B
    o, h, l, c = B["o"], B["h"], B["l"], B["c"]
    out, busy = [], -1
    for od in sorted(orders, key=lambda x: x.i):
        if od.i <= busy:
            continue
        d = od.d
        if abs(od.entry - od.stop) <= 0 or (od.stop - od.entry) * d >= 0:
            continue
        f = None
        for j in range(od.i + 1, min(od.until, C.n - 1) + 1):
            if flat and C.hr[j] >= FLAT_NY and C.hr[j] < 18:
                break
            if od.target is not None and ((h[j] >= od.target) if d == 1 else (l[j] <= od.target)) and \
                    not ((l[j] <= od.entry) if d == 1 else (h[j] >= od.entry)):
                break   # ran to the target without filling: the trade is gone
            if (l[j] <= od.entry) if d == 1 else (h[j] >= od.entry):
                f = j
                break
        if f is None:
            if live and od.until >= C.n - 1:
                break
            continue
        fill = min(od.entry, o[f]) if d == 1 else max(od.entry, o[f])
        risk = abs(fill - od.stop)
        if risk <= max(0.0, min_risk):
            continue   # a market fill that opened at (or within min_risk of) the stop
        # ICT's stop management (2022 mentorship, episode 41): measure the range from entry
        # to target; at 50% of it the stop is trimmed by a quarter of its distance, at 75%
        # it goes to breakeven. "half" is the live bot's exit instead.
        t1 = None
        if od.target is not None and exit_rule in ("own", "target"):
            t2 = od.target
        else:
            t2 = fill + d * 2 * risk
            if exit_rule == "half":
                t1 = fill + d * risk
        span = (t2 - fill) * d
        ict = exit_rule in ("ict", "own")
        stop, booked, done, r, k, stage = od.stop, 0.0, 0.0, None, f, 0
        while k < C.n:
            hit_stop = (l[k] <= stop) if d == 1 else (h[k] >= stop)
            if hit_stop:
                r = booked + (1 - done) * (stop - fill) * d / risk
                break
            if k > f:
                if t1 is not None and not done and ((h[k] >= t1) if d == 1 else (l[k] <= t1)):
                    booked, done, stop = 0.5, 0.5, fill
                if (h[k] >= t2) if d == 1 else (l[k] <= t2):
                    r = booked + (1 - done) * (t2 - fill) * d / risk
                    break
                if ict:
                    best = (h[k] - fill) if d == 1 else (fill - l[k])
                    if stage < 2 and best >= 0.75 * span:
                        stop, stage = fill, 2
                    elif stage < 1 and best >= 0.5 * span:
                        stop, stage = od.stop + d * 0.25 * risk, 1
            nxt_gap = k + 1 < C.n and (B["t"][k + 1] - B["t"][k]) > timedelta(hours=2)
            if (flat and FLAT_NY - C.bar_min / 60 <= C.hr[k] < 18) or nxt_gap:
                r = booked + (1 - done) * (c[k] - fill) * d / risk
                break
            k += 1
        if r is None:
            if live:
                break
            continue
        out.append({"t": B["t"][od.i], "t_fill": B["t"][f], "t_exit": B["t"][k], "d": d, "entry": fill,
                    "stop": od.stop, "risk": risk, "r": r - COST / risk, "tag": od.tag})
        busy = k
    return out


def summary(tr: list[dict]):
    rs = [t["r"] for t in tr]
    if len(rs) < 3:
        return len(rs), float("nan"), float("nan"), 1.0
    m, sd = st.mean(rs), st.stdev(rs)
    if sd == 0:
        return len(rs), m, float("inf"), 0.0
    t = m / (sd / math.sqrt(len(rs)))
    return len(rs), m, t, 0.5 * math.erfc(t / math.sqrt(2))
