"""Round 43 (research/SRSMC.md): two TradingView indicators ported to Python, and
the setups built on them.

* ``sr_channels``: "Support Resistance Channels" by LonesomeTheBlue (Pine v6, MPL 2.0).
* ``smc_structure``: "SMC Structures and FVG" by LudoGH68 (Pine v5, MPL 2.0).

Both are ported line by line, quirks included, so the bot sees what a TradingView chart
of the same candles shows. Every output at candle i uses only candles up to i.

The setups reuse round 42's context (``ict_lab.Ctx``: the live bot's daily trend) and
simulator (``ict_lab.simulate``) in its swing mode (``flat=False``).
"""
from __future__ import annotations

import csv
import os
from datetime import datetime

import numpy as np

import ict_lab as L

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")

BUF = L.BUF          # stops sit $0.20 beyond the level that defines them
ORDER_LIFE = 48      # candles a limit order lives (M3, M4)
INF = float("inf")

# Support Resistance Channels, default inputs
SR_PRD = 10          # pivot period
SR_WIDTH = 5         # maximum channel width, % of the 300-candle range
SR_MIN_STRENGTH = 1
SR_MAXNUM = 6 - 1    # the script subtracts 1 from its input
SR_LOOPBACK = 290

# SMC Structures and FVG, default inputs
SMC_LOOKBACK = 10
FVG_KEEP = 5         # "Number of FVG to show"; the script keeps one more box than this
FIBS = (0.786, 0.705, 0.618, 0.5, 0.382)


# ---------------------------------------------------------------- data
def load_h1() -> dict:
    """The committed hourly gold candles, 2008 on (the same filter as ict_lab.load)."""
    rows = {}
    for name in ("xauusd_h1_2008_2015.csv", "xauusd_h1.csv"):
        with open(os.path.join(ROOT, "data", name)) as f:
            for r in csv.DictReader(f):
                o, h, l, c = float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])
                if h - l <= 0 and o == c:
                    continue
                rows[r["time_utc"]] = (o, h, l, c)
    keys = sorted(rows)
    ts = [datetime.strptime(k, "%Y-%m-%d %H:%M").replace(tzinfo=L.UTC) for k in keys]
    return L.from_rows(ts, np.array([rows[k] for k in keys], dtype=float))


def resample_h1(B: dict) -> dict:
    """Hourly candles from 15-minute ones (the live tracker's hourly frame)."""
    out_t, out = [], []
    for t, o, h, l, c in zip(B["t"], B["o"], B["h"], B["l"], B["c"]):
        hr = t.replace(minute=0, second=0, microsecond=0)
        if out_t and out_t[-1] == hr:
            p = out[-1]
            out[-1] = (p[0], max(p[1], h), min(p[2], l), c)
        else:
            out_t.append(hr)
            out.append((o, h, l, c))
    return L.from_rows(out_t, np.array(out, dtype=float).reshape(-1, 4))


# ---------------------------------------------------------------- Pine helpers
def pivots(src: np.ndarray, prd: int, high: bool) -> np.ndarray:
    """ta.pivothigh / ta.pivotlow(src, prd, prd): the value at candle i - prd, reported
    at candle i, when the prd candles before it are strictly lower (higher) and the prd
    after it lower or equal (higher or equal). NaN otherwise."""
    n = len(src)
    out = np.full(n, np.nan)
    for i in range(2 * prd, n):
        k = i - prd
        v = src[k]
        left, right = src[k - prd:k], src[k + 1:i + 1]
        if high:
            if (left < v).all() and (right <= v).all():
                out[i] = v
        elif (left > v).all() and (right >= v).all():
            out[i] = v
    return out


def rolling(a: np.ndarray, n: int, fn) -> np.ndarray:
    """ta.highest / ta.lowest(n): NaN until n candles exist."""
    out = np.full(len(a), np.nan)
    if len(a) >= n:
        w = np.lib.stride_tricks.sliding_window_view(a, n)
        out[n - 1:] = fn(w, axis=1)
    return out


# ---------------------------------------------------------------- Support Resistance Channels
def sr_channels(B: dict, prd: int = SR_PRD, width_pct: float = SR_WIDTH, min_strength: int = SR_MIN_STRENGTH,
                maxnumsr: int = SR_MAXNUM, loopback: int = SR_LOOPBACK) -> dict:
    """Port of LonesomeTheBlue's script with its default High/Low source.

    Returns per candle: ``channels`` (the shown channels as (top, bottom), strongest
    first), ``res_broken`` / ``sup_broken`` (the script's two alerts) and the channel each
    alert refers to (``res_ch`` the broken channel with the highest top, ``sup_ch`` the
    one with the lowest bottom)."""
    h, l, c = B["h"], B["l"], B["c"]
    n = len(c)
    ph, pl = pivots(h, prd, True), pivots(l, prd, False)
    cwidth = (rolling(h, 300, np.max) - rolling(l, 300, np.min)) * width_pct / 100

    pivotvals: list[float] = []
    pivotlocs: list[int] = []
    sr = [0.0] * 20                      # top, bottom of up to 10 channels
    shown = min(9, maxnumsr) + 1
    channels, res_ch, sup_ch = [None] * n, [None] * n, [None] * n
    res_broken, sup_broken = np.zeros(n, bool), np.zeros(n, bool)

    for i in range(n):
        is_ph, is_pl = not np.isnan(ph[i]) and ph[i] != 0, not np.isnan(pl[i]) and pl[i] != 0
        if is_ph or is_pl:
            pivotvals.insert(0, ph[i] if is_ph else pl[i])
            pivotlocs.insert(0, i)
            for x in range(len(pivotvals) - 1, -1, -1):
                if i - pivotlocs[x] > loopback:
                    pivotvals.pop()
                    pivotlocs.pop()
                    continue
                break

            cw = cwidth[i]
            npv = len(pivotvals)
            supres = []                  # strength, hi, lo per pivot
            for x in range(npv):
                lo = hi = pivotvals[x]
                numpp = 0
                for cpp in pivotvals:
                    wdth = hi - cpp if cpp <= hi else cpp - lo
                    if wdth <= cw:       # False while cw is NaN, as in Pine
                        if cpp <= hi:
                            lo = min(lo, cpp)
                        else:
                            hi = max(hi, cpp)
                        numpp += 20
                supres += [numpp, hi, lo]
            # every candle of the loop-back whose high or low is inside the channel
            j0 = max(0, i - loopback)
            hw, lw = h[j0:i + 1], l[j0:i + 1]
            for x in range(npv):
                hh, ll = supres[x * 3 + 1], supres[x * 3 + 2]
                s = int((((hw <= hh) & (hw >= ll)) | ((lw <= hh) & (lw >= ll))).sum())
                supres[x * 3] += s

            sr = [0.0] * 20
            stren = [0.0] * 10
            src = 0
            for x in range(npv):
                stv, stl = -1.0, -1
                for y in range(npv):
                    if supres[y * 3] > stv and supres[y * 3] >= min_strength * 20:
                        stv, stl = supres[y * 3], y
                if stl >= 0:
                    hh, ll = supres[stl * 3 + 1], supres[stl * 3 + 2]
                    sr[src * 2], sr[src * 2 + 1] = hh, ll
                    stren[src] = supres[stl * 3]
                    for y in range(npv):
                        if ll <= supres[y * 3 + 1] <= hh or ll <= supres[y * 3 + 2] <= hh:
                            supres[y * 3] = -1
                    src += 1
                    if src >= 10:
                        break
            # the script's sort: it never writes the larger strength back to slot x
            for x in range(9):
                for y in range(x + 1, 10):
                    if stren[y] > stren[x]:
                        stren[y] = stren[x]
                        sr[y * 2], sr[x * 2] = sr[x * 2], sr[y * 2]
                        sr[y * 2 + 1], sr[x * 2 + 1] = sr[x * 2 + 1], sr[y * 2 + 1]

        channels[i] = [(sr[x * 2], sr[x * 2 + 1]) for x in range(shown) if sr[x * 2] != 0]
        if i == 0:
            continue
        cl, cp = c[i], c[i - 1]
        if any(sr[x * 2 + 1] <= cl <= sr[x * 2] for x in range(shown)):
            continue
        rb = [(sr[x * 2], sr[x * 2 + 1]) for x in range(shown) if cp <= sr[x * 2] < cl]
        sb = [(sr[x * 2], sr[x * 2 + 1]) for x in range(shown) if cp >= sr[x * 2 + 1] > cl]
        if rb:
            res_broken[i], res_ch[i] = True, max(rb)
        if sb:
            sup_broken[i], sup_ch[i] = True, min(sb, key=lambda t: t[1])
    return {"channels": channels, "res_broken": res_broken, "sup_broken": sup_broken,
            "res_ch": res_ch, "sup_ch": sup_ch}


# ---------------------------------------------------------------- SMC Structures and FVG
def _extreme_bars(a: np.ndarray, i: int, n: int, high: bool) -> int:
    """ta.highestbars / ta.lowestbars(a, n) at candle i: the offset (0 or negative) of the
    highest (lowest) of the last n candles, the most recent on a tie."""
    w = a[max(0, i - n + 1):i + 1][::-1]
    return -int(np.argmax(w) if high else np.argmin(w))


def smc_structure(B: dict, lookback: int = SMC_LOOKBACK, body_break: bool = True) -> dict:
    """Port of LudoGH68's structure and fair value gap logic with its default inputs.

    Per candle: ``bos`` / ``choch`` (+1 bullish, -1 bearish, 0 none), and the structure
    after the candle: ``dir`` (1 bearish, 2 bullish, 0 none yet, as the script codes it),
    ``s_high``, ``s_low`` and their start candles. ``fvgs`` lists every gap the script
    draws: (+1/-1, bottom, top, third candle, candle it was deleted or None, first
    candle that traded into it or None)."""
    o, h, l, c = B["o"], B["h"], B["l"], B["c"]
    n = len(c)
    bos, choch = np.zeros(n, int), np.zeros(n, int)
    d_arr = np.zeros(n, int)
    sh_arr, sl_arr = np.zeros(n), np.zeros(n)
    shs_arr, sls_arr = np.zeros(n, int), np.zeros(n, int)

    s_high = s_low = 0.0
    hs = ls = 0                           # structureHighStartIndex, structureLowStartIndex
    direction = 0
    idx_h = idx_l = 0                     # the functions' `var int idx`
    brk = c if body_break else None

    def hval(a, k):                       # a[k] or NaN before the first candle
        return a[k] if k >= 0 else np.nan

    fvgs: list[list] = []                 # every gap drawn
    live: list[int] = []                  # indices into fvgs still drawn

    for i in range(n):
        # ---- fair value gaps (the script's block runs before the structure block)
        if i >= 3:
            if h[i - 3] < l[i - 1]:
                fvgs.append([1, h[i - 3], l[i - 1], i - 1, None, None])
                live.append(len(fvgs) - 1)
                if len(live) > FVG_KEEP + 1:
                    fvgs[live.pop(0)][4] = i
            if l[i - 3] > h[i - 1]:
                fvgs.append([-1, h[i - 1], l[i - 3], i - 1, None, None])
                live.append(len(fvgs) - 1)
                if len(live) > FVG_KEEP + 1:
                    fvgs[live.pop(0)][4] = i
        for k in list(live):
            g = fvgs[k]
            if g[0] == 1:
                if l[i] <= g[1]:
                    g[4] = i
                    if g[5] is None:
                        g[5] = i
                    live.remove(k)
                elif l[i] < g[2] and g[5] is None:
                    g[5] = i
            else:
                if h[i] >= g[2]:
                    g[4] = i
                    if g[5] is None:
                        g[5] = i
                    live.remove(k)
                elif h[i] > g[1] and g[5] is None:
                    g[5] = i

        # ---- structures
        if i == 0:
            hs = ls = 0
            s_high, s_low = h[0], l[0]

        # get_structure_highest_bar / get_structure_lowest_bar (both run every candle)
        span = lookback if i > lookback else i + 1
        max_bar = _extreme_bars(h, i, span, True)
        for k in range(lookback):
            if hval(h, i - k - 1) > hval(h, i - k - 2) and hval(h, i - k) <= hval(h, i - k - 1) and -(k + 1) >= max_bar:
                idx_h = -(k + 1)
        idx_h = max_bar if idx_h == 0 else idx_h
        min_bar = _extreme_bars(l, i, span, False)
        for k in range(lookback):
            if hval(l, i - k - 1) < hval(l, i - k - 2) and hval(l, i - k) >= hval(l, i - k - 1) and -(k + 1) >= min_bar:
                idx_l = -(k + 1)
        idx_l = min_bar if idx_l == 0 else idx_l
        s_max_bar, s_min_bar = i + idx_h, i + idx_l

        lo_p = brk if brk is not None else l
        hi_p = brk if brk is not None else h
        old3 = i >= 3
        low_broken = (old3 and lo_p[i] < s_low and lo_p[i - 1] >= s_low and lo_p[i - 2] >= s_low and lo_p[i - 3] >= s_low
                      and i - 3 > ls) or (direction == 1 and lo_p[i] < s_low)
        high_broken = (old3 and hi_p[i] > s_high and hi_p[i - 1] <= s_high and hi_p[i - 2] <= s_high
                       and hi_p[i - 3] <= s_high and i - 3 > hs) or (direction == 2 and hi_p[i] > s_high)

        if low_broken:
            if direction == 1:
                bos[i] = -1
            else:
                choch[i] = -1
            direction = 1
            hs, ls = s_max_bar, i
            s_high, s_low = h[hs], l[i]
        elif high_broken:
            if direction == 2:
                bos[i] = 1
            else:
                choch[i] = 1
            direction = 2
            hs, ls = i, s_min_bar
            s_high, s_low = h[i], l[ls]
        else:
            recent_h = i - 1 > hs and i - 2 > hs and i - 3 > hs
            recent_l = i - 1 > ls and i - 2 > ls and i - 3 > ls
            if h[i] > s_high and direction in (0, 2):
                if not body_break or not recent_h:
                    s_high, hs = h[i], i
            elif l[i] < s_low and direction in (0, 1):
                if not body_break or not recent_l:
                    s_low, ls = l[i], i

        d_arr[i], sh_arr[i], sl_arr[i], shs_arr[i], sls_arr[i] = direction, s_high, s_low, hs, ls

    return {"bos": bos, "choch": choch, "dir": d_arr, "s_high": sh_arr, "s_low": sl_arr,
            "hs": shs_arr, "ls": sls_arr, "fvgs": fvgs}


def fib_price(direction: int, s_high: float, s_low: float, f: float) -> float:
    """The script's Fibonacci level f of the current structure."""
    rng = abs(s_high - s_low)
    return s_high - (rng - rng * f) if direction == 1 else s_low + (rng - rng * f)


# ---------------------------------------------------------------- setups
class Frame:
    """Candles plus both indicators, computed once."""

    def __init__(self, B: dict):
        self.C = L.Ctx(B)
        self.sr = sr_channels(B)
        self.smc = smc_structure(B)


def _market(F: Frame, i: int, d: int, stop: float, tag: str) -> L.Order:
    return L.Order(i, d, d * INF, stop, None, i + 1, tag)


def _ok(F: Frame, i: int, d: int, ctx: str) -> bool:
    return F.C.context_ok(i, d, ctx, F.C.B["c"][i])


def _break_stop(F: Frame, i: int, d: int) -> float:
    s = F.smc
    return s["s_low"][i] - BUF if d == 1 else s["s_high"][i] + BUF


def fam_sr_break(F: Frame, ctx: str) -> list:
    out = []
    for i in range(F.C.n - 1):
        if F.sr["res_broken"][i] and _ok(F, i, 1, ctx):
            out.append(_market(F, i, 1, F.sr["res_ch"][i][1] - BUF, "sr_break"))
        elif F.sr["sup_broken"][i] and _ok(F, i, -1, ctx):
            out.append(_market(F, i, -1, F.sr["sup_ch"][i][0] + BUF, "sr_break"))
    return out


def fam_sr_reject(F: Frame, ctx: str) -> list:
    h, l, c = F.C.B["h"], F.C.B["l"], F.C.B["c"]
    out = []
    for i in range(1, F.C.n - 1):
        chs = F.sr["channels"][i]
        lo_c = [(t, b) for t, b in chs if b > 0 and t < c[i - 1] and l[i] <= t and c[i] > t]
        hi_c = [(t, b) for t, b in chs if b > 0 and b > c[i - 1] and h[i] >= b and c[i] < b]
        if lo_c and _ok(F, i, 1, ctx):
            t, b = max(lo_c)
            out.append(_market(F, i, 1, b - BUF, "sr_reject"))
        elif hi_c and _ok(F, i, -1, ctx):
            t, b = min(hi_c, key=lambda x: x[1])
            out.append(_market(F, i, -1, t + BUF, "sr_reject"))
    return out


def fam_smc_break(F: Frame, ctx: str, kind: str) -> list:
    sig = F.smc[kind]
    out = []
    for i in range(F.C.n - 1):
        d = int(sig[i])
        if d and _ok(F, i, d, ctx):
            out.append(_market(F, i, d, _break_stop(F, i, d), kind))
    return out


def fam_fib(F: Frame, ctx: str, f: float) -> list:
    s = F.smc
    brk = np.flatnonzero((s["bos"] != 0) | (s["choch"] != 0))
    out = []
    for n_, i in enumerate(brk):
        d = 1 if s["dir"][i] == 2 else -1
        if not _ok(F, i, d, ctx):
            continue
        entry = fib_price(s["dir"][i], s["s_high"][i], s["s_low"][i], f)
        stop = _break_stop(F, i, d)
        target = s["s_high"][i] if d == 1 else s["s_low"][i]
        nxt = brk[n_ + 1] if n_ + 1 < len(brk) else F.C.n
        out.append(L.Order(int(i), d, entry, stop, target, int(min(i + ORDER_LIFE, nxt)), f"fib{f}"))
    return out


def fam_fvg(F: Frame, ctx: str) -> list:
    s = F.smc
    out = []
    for d, bottom, top, i, gone, _ in s["fvgs"]:
        want = 2 if d == 1 else 1
        if s["dir"][i] != want or not _ok(F, i, d, ctx):
            continue
        entry, stop = (top, bottom - BUF) if d == 1 else (bottom, top + BUF)
        until = min(i + ORDER_LIFE, gone if gone is not None else F.C.n)
        out.append(L.Order(i, d, entry, stop, None, until, "fvg"))
    return out


def fam_both(F: Frame, ctx: str) -> list:
    s, r = F.smc, F.sr
    out = []
    for i in range(F.C.n - 1):
        d = int(s["bos"][i] or s["choch"][i])
        if not d:
            continue
        if ((d == 1 and r["res_broken"][i]) or (d == -1 and r["sup_broken"][i])) and _ok(F, i, d, ctx):
            out.append(_market(F, i, d, _break_stop(F, i, d), "both"))
    return out


CTXS = ["none", "htf"]
EXITS = ["2r", "half"]


def variants():
    """Every pre-registered variant: (family, name, builder(F), exit rule)."""
    v = []
    for ctx in CTXS:
        for ex in EXITS:
            v.append(("S1", f"S1 {ctx} {ex}", lambda F, c=ctx: fam_sr_break(F, c), ex))
            v.append(("S2", f"S2 {ctx} {ex}", lambda F, c=ctx: fam_sr_reject(F, c), ex))
            v.append(("M1", f"M1 {ctx} {ex}", lambda F, c=ctx: fam_smc_break(F, c, "bos"), ex))
            v.append(("M2", f"M2 {ctx} {ex}", lambda F, c=ctx: fam_smc_break(F, c, "choch"), ex))
            v.append(("M4", f"M4 {ctx} {ex}", lambda F, c=ctx: fam_fvg(F, c), ex))
            v.append(("C1", f"C1 {ctx} {ex}", lambda F, c=ctx: fam_both(F, c), ex))
        for f in (0.618, 0.705, 0.786):
            v.append(("M3", f"M3 {ctx} {f}", lambda F, c=ctx, f=f: fam_fib(F, c, f), "target"))
    return v
