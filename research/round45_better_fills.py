"""Round 45: a better fill on the live gold trend trades (pre-registered 3 Dec
2026, before any of it was run).

The live strategy buys on a stop order just beyond the signal candle, so it
pays up for confirmation. A live trader often waits, after the move confirms,
for price to come back. This round asks whether that improves the trades the
strategy already takes. Round 34 is the warning: buying 15-minute dips inside
gold's trend lost, because a limit fills most often on the trades that go wrong
(adverse selection), and a limit that never fills misses the best trades. Both
effects are counted here. hypotheses_tested rises from 1,628 to 1,632.

Trades: every gold trend trade the live state machine takes
(similar_setups.replay with signals.CONFIG), 2008-26 and the sealed 2004-07,
as rounds 37 and 44. For each, the live trade is kept as the plan (same stop,
same TP1 and TP2 prices, same position size, so results are in the live trade's
R); only the fill changes. Once the live entry has triggered on candle k, a
limit is placed from candle k+1 for the window below. If it fills, the trade
runs from that fill with the live exits (half at TP1 and the stop to the fill
price, the rest at TP2). If price never comes back, the trade is missed and
scores 0R. On the fill candle only the stop is checked. Cost $0.35 a trade, as
the live replay.

  L1 a limit at the midpoint of the signal candle, for 4 hourly candles
  L2 a limit 0.25R better than the live entry, for 4 candles
  L3 a limit at the top (a sell: the bottom) of the nearest hourly S/R channel
     between the stop and the entry at the signal (srsmc_lab.sr_channels,
     default inputs), for 4 candles; with no such channel, the live fill
  L4 a limit 0.5R better than the live entry, for 8 candles

A limit at or beyond the stop is not placed (the trade is missed).

Pass: the paired gain (variant minus live, per trade, missed trades at 0R) has
a one-sided p < 0.05 / 4 on 2008-26 and is positive in each of 2008-15,
2016-24 and 2025-26; 2004-07 is reported. A pass goes to Bradley as a proposal;
nothing changes the live alerts without his decision. Research only.
"""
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
import srsmc_lab as SR  # noqa: E402

UTC = timezone.utc
ALPHA = 0.05 / 4


def run_from(bars, j0, d, fill, stop, partial_px, target_px, cfg, risk0):
    """The live exits from a fill at `fill` on candle j0, in units of the live risk."""
    cost = cfg["cost_per_trade"]
    done = booked = 0.0
    for j in range(j0, len(bars)):
        b = bars[j]
        if b["l"] <= stop if d == 1 else b["h"] >= stop:
            return (booked + (1 - done) * (stop - fill) * d - cost) / risk0
        if j == j0:
            continue
        if not done and (b["h"] >= partial_px if d == 1 else b["l"] <= partial_px):
            done = cfg["partial_frac"]
            booked, stop = done * (partial_px - fill) * d, fill
        if b["h"] >= target_px if d == 1 else b["l"] <= target_px:
            return (booked + (1 - done) * (target_px - fill) * d - cost) / risk0
    return None


def with_limit(bars, tr, limit, window, cfg):
    d, e, s, r = tr["dir"], tr["entry"], tr["stop"], tr["risk"]
    partial_px, target_px = e + d * cfg["partial_r"] * r, e + d * cfg["target_r"] * r
    if limit is None:
        return run_from(bars, tr["k"], d, e, s, partial_px, target_px, cfg, r)
    if (limit - s) * d <= 0:
        return 0.0
    for j in range(tr["k"] + 1, min(tr["k"] + 1 + window, len(bars))):
        b = bars[j]
        if b["l"] <= limit if d == 1 else b["h"] >= limit:
            fill = min(limit, b["o"]) if d == 1 else max(limit, b["o"])
            return run_from(bars, j, d, fill, s, partial_px, target_px, cfg, r)
    return 0.0


def limits(tr, bars, sr):
    d, e, r, i = tr["dir"], tr["entry"], tr["risk"], tr["i"]
    sig = bars[i]
    lvl = None
    best = None
    for top, bottom in sr["channels"][i]:
        edge = top if d == 1 else bottom
        if (edge - tr["stop"]) * d > 0 and (e - edge) * d > 0:
            if best is None or (edge - best) * d > 0:
                best = edge
    lvl = best
    return {"L1": ((sig["h"] + sig["l"]) / 2, 4), "L2": (e - d * 0.25 * r, 4),
            "L3": (lvl, 4), "L4": (e - d * 0.5 * r, 8)}


def main():
    cfg = S.CONFIG
    bars = S.closed_h1(S.load_history(cfg), datetime.now(UTC))
    old_bars = R37.load_csv_bars(os.path.join(R37.DATA, "xauusd_h1_2003_2007.csv.gz"))
    sets = []
    for bb, (lo, hi) in ((bars, (R37.D(2008), R37.D(2030))), (old_bars, R37.OLD[1:])):
        _, trades = R37.trend_trades(cfg, bb, lo, hi)
        B = {"t": [b["t"] for b in bb], **{k: np.array([b[k] for b in bb]) for k in ("o", "h", "l", "c")}}
        sr = SR.sr_channels(B)
        idx = {b["t"] + timedelta(hours=1): i for i, b in enumerate(bb)}
        for tr in trades:
            tr["i"] = idx[tr["t"]]
        sets.append((bb, trades, sr))
    bad = sum(1 for bb, ts, _ in sets for tr in ts if abs((with_limit(bb, tr, None, 0, cfg) or 99) - tr["r"]) > 0.002)
    print(f"{len(sets[0][1])} trend trades 2008-26, {len(sets[1][1])} in 2004-07; re-run differs from the live R on {bad}")
    rows = []
    names = [x[0] for x in R37.PERIODS] + [R37.OLD[0]]
    for v in ("L1", "L2", "L3", "L4"):
        gains, filled, total, live_r, new_r = {}, 0, 0, [], []
        for bb, ts, sr in sets:
            for tr in ts:
                limit, window = limits(tr, bb, sr)[v]
                x = with_limit(bb, tr, limit if not (v == "L3" and limit is None) else None, window, cfg)
                if x is None:
                    continue
                pn = R37.period_of(tr["t"])
                gains.setdefault(pn, []).append(x - tr["r"])
                if pn != R37.OLD[0]:
                    total += 1
                    filled += int(x != 0.0)
                    live_r.append(tr["r"])
                    new_r.append(x)
        allg = [g for pn, _, _ in R37.PERIODS for g in gains.get(pn, [])]
        m, t, p = R37.one_sided(allg)
        ok = m > 0 and p < ALPHA and all(gains.get(pn) and st.mean(gains[pn]) > 0 for pn, _, _ in R37.PERIODS)
        parts = [f"{pn} {st.mean(gains[pn]):+.3f}R ({len(gains[pn])})" if gains.get(pn) else f"{pn} n/a" for pn in names]
        line = (f"{v}: live {st.mean(live_r):+.3f}R vs {st.mean(new_r):+.3f}R a trade, gain {m:+.3f}R, p={p:.2g}, "
                f"filled or kept {filled}/{total} | " + " | ".join(parts) + f" | {'PASS' if ok else 'fail'}")
        print(line)
        # descriptive, not a test: the live R of trades whose price came back vs those that ran away
        came = [lr for lr, nr in zip(live_r, new_r) if nr != 0.0]
        ran = [lr for lr, nr in zip(live_r, new_r) if nr == 0.0]
        if came and ran:
            print(f"    live R where price came back {st.mean(came):+.3f} ({len(came)}), where it never did {st.mean(ran):+.3f} ({len(ran)})")
        rows.append({"variant": v, "live": round(st.mean(live_r), 3), "new": round(st.mean(new_r), 3),
                     "gain": round(m, 3), "p": f"{p:.2g}", "filled": filled, "total": total, "periods": parts,
                     "verdict": "PASS" if ok else "fail"})
    with open(os.path.join(HERE, "round45_results.json"), "w") as f:
        json.dump({"rerun_mismatch": bad, "tests": rows}, f, indent=1)


if __name__ == "__main__":
    main()
