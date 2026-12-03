"""Improved versions of the two TradingView indicators Bradley runs (round 49,
research/SRSMC_V2.md). Each fixes the faults found while porting the originals
(research/srsmc_lab.py) and returns the same structure, so round 43's setups and
round 44's filters run on them unchanged. Every output at candle i uses only
candles up to i.

Support/Resistance Channels v2 (after LonesomeTheBlue's):
* the maximum width is 1 ATR(50) of the chart's own candles, not 5% of the
  300-candle range, so a channel means the same on every timeframe;
* a channel needs at least two pivots (one pivot is a line, not a channel);
* strength counts rejections, not touches: a candle that trades into the channel
  from one side and closes back out on that side. A candle that slices through
  scores nothing. Each rejection is worth 10 and halves in weight every 100
  candles, so recent reactions count more than old ones;
* the strongest channels are sorted properly (the original's sort never wrote
  the larger strength back; harmless there, fixed here).

SMC Structures and FVG v2 (after LudoGH68's):
* structure comes from confirmed swing points (a high with 3 lower highs on each
  side, known 3 candles later). A close beyond the last swing high breaks it once:
  a BOS if structure was already bullish, a CHoCH if not. The next break needs a
  new swing, so a trend no longer prints a BOS on every candle;
* after a bullish break the structure runs from the lowest low of the leg that
  broke (the protected low) to the highest high since, extending with every new
  high (the original froze it 3 candles after the last high). Bearish mirrors;
* a fair value gap is read on the three candles just closed (the original read
  them one candle late) and must be at least 0.1 ATR(14) wide;
* nothing is kept between candles by accident (the original's `var int idx`).
"""
from __future__ import annotations

import numpy as np

import ict_lab as L
import srsmc_lab as R

SWING = 3
MIN_GAP_ATR = 0.10
WIDTH_ATR = 1.0
MIN_PIVOTS = 2
HALF_LIFE = 100
REJECT_PTS = 10.0


def atr(B: dict, n: int) -> np.ndarray:
    h, l, c = B["h"], B["l"], B["c"]
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    out = np.full(len(c), np.nan)
    if len(c) > n:
        cs = np.cumsum(tr)
        out[n:] = (cs[n:] - cs[:-n]) / n
    return out


def sr_channels_v2(B: dict, prd: int = R.SR_PRD, loopback: int = R.SR_LOOPBACK, shown: int = 6) -> dict:
    h, l, c = B["h"], B["l"], B["c"]
    n = len(c)
    ph, pl = R.pivots(h, prd, True), R.pivots(l, prd, False)
    a50 = atr(B, 50)
    vals: list[float] = []
    locs: list[int] = []
    chans: list[tuple] = []          # (top, bottom), strongest first
    channels, res_ch, sup_ch = [None] * n, [None] * n, [None] * n
    res_broken, sup_broken = np.zeros(n, bool), np.zeros(n, bool)
    for i in range(n):
        is_ph, is_pl = not np.isnan(ph[i]), not np.isnan(pl[i])
        if (is_ph or is_pl) and np.isfinite(a50[i]):
            vals.insert(0, ph[i] if is_ph else pl[i])
            locs.insert(0, i)
            while locs and i - locs[-1] > loopback:
                vals.pop(); locs.pop()
            cw = WIDTH_ATR * a50[i]
            j0 = max(1, i - loopback)
            hw, lw, cwin, cprev = h[j0:i + 1], l[j0:i + 1], c[j0:i + 1], c[j0 - 1:i]
            wts = 0.5 ** ((i - np.arange(j0, i + 1)) / HALF_LIFE)
            cand = []
            for x in range(len(vals)):
                lo = hi = vals[x]
                num = 0
                for cpp in vals:
                    w = hi - cpp if cpp <= hi else cpp - lo
                    if w <= cw:
                        lo, hi = min(lo, cpp), max(hi, cpp)
                        num += 1
                if num < MIN_PIVOTS:
                    continue
                from_above = (cprev > hi) & (lw <= hi) & (cwin > hi)
                from_below = (cprev < lo) & (hw >= lo) & (cwin < lo)
                strength = 20 * num + REJECT_PTS * float(wts[from_above | from_below].sum())
                cand.append([strength, hi, lo])
            chans = []
            while cand and len(chans) < 10:
                best = max(cand, key=lambda z: z[0])
                _, hh, ll = best
                chans.append((hh, ll))
                cand = [z for z in cand if not (ll <= z[1] <= hh or ll <= z[2] <= hh)]
        show = chans[:shown]
        channels[i] = list(show)
        if i == 0 or not show:
            continue
        cl, cp = c[i], c[i - 1]
        if any(b <= cl <= t for t, b in show):
            continue
        rb = [(t, b) for t, b in show if cp <= t < cl]
        sb = [(t, b) for t, b in show if cp >= b > cl]
        if rb:
            res_broken[i], res_ch[i] = True, max(rb)
        if sb:
            sup_broken[i], sup_ch[i] = True, min(sb, key=lambda z: z[1])
    return {"channels": channels, "res_broken": res_broken, "sup_broken": sup_broken, "res_ch": res_ch, "sup_ch": sup_ch}


def smc_v2(B: dict, k: int = SWING, keep: int = R.FVG_KEEP) -> dict:
    h, l, c = B["h"], B["l"], B["c"]
    n = len(c)
    a14 = atr(B, 14)
    bos, choch = np.zeros(n, int), np.zeros(n, int)
    d_arr = np.zeros(n, int)
    sh_arr, sl_arr = np.full(n, np.nan), np.full(n, np.nan)
    hs_arr, ls_arr = np.zeros(n, int), np.zeros(n, int)
    swing_h = swing_l = None          # [price, index, broken]
    direction, s_high, s_low, hs, ls = 0, np.nan, np.nan, 0, 0
    fvgs: list[list] = []
    live: list[int] = []
    for i in range(n):
        # gaps on the three candles just closed, at least 0.1 ATR wide
        if i >= 2 and np.isfinite(a14[i]):
            if l[i] - h[i - 2] >= MIN_GAP_ATR * a14[i]:
                fvgs.append([1, h[i - 2], l[i], i, None, None]); live.append(len(fvgs) - 1)
            elif l[i - 2] - h[i] >= MIN_GAP_ATR * a14[i]:
                fvgs.append([-1, h[i], l[i - 2], i, None, None]); live.append(len(fvgs) - 1)
            while len(live) > keep + 1:
                fvgs[live.pop(0)][4] = i
        for g_i in list(live):
            g = fvgs[g_i]
            if g[3] == i:
                continue
            if g[0] == 1:
                if l[i] <= g[1]:
                    g[4] = i; g[5] = g[5] if g[5] is not None else i; live.remove(g_i)
                elif l[i] < g[2] and g[5] is None:
                    g[5] = i
            else:
                if h[i] >= g[2]:
                    g[4] = i; g[5] = g[5] if g[5] is not None else i; live.remove(g_i)
                elif h[i] > g[1] and g[5] is None:
                    g[5] = i
        # swings confirmed now: candle i - k with k lower highs (higher lows) each side
        if i >= 2 * k:
            p = i - k
            if h[p] > h[p - k:p].max() and h[p] >= h[p + 1:i + 1].max():
                swing_h = [h[p], p, False]
            if l[p] < l[p - k:p].min() and l[p] <= l[p + 1:i + 1].min():
                swing_l = [l[p], p, False]
        if swing_h and not swing_h[2] and c[i] > swing_h[0]:
            swing_h[2] = True
            if direction == 2:
                bos[i] = 1
            else:
                choch[i] = 1
            direction = 2
            seg = l[swing_h[1]:i + 1]
            ls = swing_h[1] + int(np.argmin(seg)); s_low = l[ls]
            hs = i; s_high = h[i]
        elif swing_l and not swing_l[2] and c[i] < swing_l[0]:
            swing_l[2] = True
            if direction == 1:
                bos[i] = -1
            else:
                choch[i] = -1
            direction = 1
            seg = h[swing_l[1]:i + 1]
            hs = swing_l[1] + int(np.argmax(seg)); s_high = h[hs]
            ls = i; s_low = l[i]
        elif direction == 2 and h[i] > s_high:
            s_high, hs = h[i], i
        elif direction == 1 and l[i] < s_low:
            s_low, ls = l[i], i
        d_arr[i], sh_arr[i], sl_arr[i], hs_arr[i], ls_arr[i] = direction, s_high, s_low, hs, ls
    return {"bos": bos, "choch": choch, "dir": d_arr, "s_high": sh_arr, "s_low": sl_arr,
            "hs": hs_arr, "ls": ls_arr, "fvgs": fvgs}


class Frame2(R.Frame):
    """Round 43's frame with the improved indicators."""

    def __init__(self, B: dict):
        self.C = L.Ctx(B)
        self.sr = sr_channels_v2(B)
        self.smc = smc_v2(B)
