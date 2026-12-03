"""Round 44: round 43's S/R channels and SMC structure as filters and an exit on
the live gold trend strategy (pre-registered 3 Dec 2026, before any of them was
joined to a trade).

Round 43 found no edge in either indicator as an entry rule. The live trend
strategy has one (about +0.2R a trade on unseen data), so this round asks whether
the same indicators improve it, the way a discretionary trader would use them:
don't buy into resistance, prefer buying at support, trade with the structure,
and get out when it turns. hypotheses_tested rises from 1,623 to 1,628.

Trades: every gold trend trade the live state machine takes
(similar_setups.replay with signals.CONFIG), 2008-26 from the live history and
2004-07 from round 27's sealed file, exactly as round 37. The indicators are
computed on the same hourly candles with research/srsmc_lab.py (default inputs)
and read at the signal candle's close, using nothing later.

  R1 Room. A trade is "blocked" when a shown S/R channel starts between 0.1R
     and the final target beyond the entry (for a buy, a channel whose bottom is
     above entry + 0.1R and below the target). Blocked trades vs the rest.
  R2 At a level. A buy is "at support" when a shown channel's top lies between
     1R below the entry and the entry, or the entry is inside a channel; sells
     mirror this. At-level trades vs the rest.
  R3 Structure agrees. The hourly SMC structure at the signal is bullish for a
     buy (bearish for a sell) vs against it; no structure yet is left out.
  R4 Fresh CHoCH. A CHoCH in the trade's direction on the signal candle or the
     11 before it, vs the rest.
  R5 CHoCH exit. After TP1 (half closed, stop at entry), the rest is closed at
     the close of the first hourly candle that prints a CHoCH against the
     trade. Each trade is re-run from its fill with the live bar order and
     compared with itself.

Pass, as round 37. R1-R4: the difference in average R (group minus the rest)
has a two-sided Welch p < 0.05 / 5 = 0.01 on 2008-26, and the same sign in each
of 2008-15, 2016-24 and 2025-26 and in 2004-07, counting only periods with at
least 5 trades in each group. R5: the paired gain is above zero with one-sided
p < 0.01 on 2008-26 and positive in each of those periods.

A pass goes to Bradley as a proposal; the live alerts change only with his
decision. Research only: the hypotheses_tested counter in signals.py is not
touched.
"""
import json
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


def indicators(bars):
    B = {"t": [b["t"] for b in bars], "o": np.array([b["o"] for b in bars]), "h": np.array([b["h"] for b in bars]),
         "l": np.array([b["l"] for b in bars]), "c": np.array([b["c"] for b in bars])}
    idx = {b["t"] + timedelta(hours=1): i for i, b in enumerate(bars)}   # signal time = the candle's close
    return SR.sr_channels(B), SR.smc_structure(B), idx


def tag(trades, sr, smc, idx, cfg):
    for tr in trades:
        i = idx.get(tr["t"])
        tr["i"] = i
        if i is None:
            continue
        d, e, r = tr["dir"], tr["entry"], tr["risk"]
        target = e + d * cfg["target_r"] * r
        chs = sr["channels"][i]
        if d == 1:
            tr["blocked"] = any(e + 0.1 * r < b < target for t, b in chs)
            tr["at_level"] = any(e - r <= t <= e for t, b in chs) or any(b <= e <= t for t, b in chs)
        else:
            tr["blocked"] = any(target < t < e - 0.1 * r for t, b in chs)
            tr["at_level"] = any(e <= b <= e + r for t, b in chs) or any(b <= e <= t for t, b in chs)
        sd = int(smc["dir"][i])
        tr["agree"] = None if sd == 0 else (sd == 2) == (d == 1)
        tr["fresh"] = bool((smc["choch"][max(0, i - 11):i + 1] == d).any())


def simulate_choch(bars, k, d, entry, stop, cfg, risk, choch):
    """R37.simulate with the R5 exit: after TP1, close the rest at the close of the
    first candle that prints a CHoCH against the trade."""
    cost = cfg["cost_per_trade"]
    partial = entry + d * cfg["partial_r"] * risk
    target = entry + d * cfg["target_r"] * risk
    done = booked = 0.0
    for j in range(k, len(bars)):
        b = bars[j]
        if b["l"] <= stop if d == 1 else b["h"] >= stop:
            return booked + (1 - done) * (stop - entry) * d / risk - cost / risk
        if j == k:
            continue
        if not done and (b["h"] >= partial if d == 1 else b["l"] <= partial):
            done, booked, stop = cfg["partial_frac"], cfg["partial_frac"] * cfg["partial_r"], entry
        if b["h"] >= target if d == 1 else b["l"] <= target:
            return booked + (1 - done) * (target - entry) * d / risk - cost / risk
        if done and choch[j] == -d:
            return booked + (1 - done) * (b["c"] - entry) * d / risk - cost / risk
    return None


def r5(sets, cfg):
    gains = {}
    for bars, trades, smc in sets:
        for tr in trades:
            v = simulate_choch(bars, tr["k"], tr["dir"], tr["entry"], tr["stop"], cfg, tr["risk"], smc["choch"])
            if v is not None:
                gains.setdefault(R37.period_of(tr["t"]), []).append(v - tr["r"])
    allg = [x for p, _, _ in R37.PERIODS for x in gains.get(p, [])]
    m, t, p = R37.one_sided(allg)
    names = [x[0] for x in R37.PERIODS] + [R37.OLD[0]]
    parts = [f"{pn} {st.mean(gains[pn]):+.3f}R ({len(gains[pn])})" if gains.get(pn) else f"{pn} n/a" for pn in names]
    ok = m > 0 and p < R37.ALPHA and all(gains.get(pn) and st.mean(gains[pn]) > 0 for pn, _, _ in R37.PERIODS)
    changed = sum(1 for v in allg if abs(v) > 0.002)   # the journal rounds R to 3 decimals
    print(f"  R5 CHoCH exit after TP1\n     2008-26: {m:+.3f}R a trade ({len(allg)}, {changed} changed), p={p:.2g} | "
          + " | ".join(parts) + f" | {'PASS' if ok else 'fail'}")
    return {"test": "R5 CHoCH exit after TP1", "n": len(allg), "changed": changed, "gain": round(m, 3),
            "p": f"{p:.2g}", "periods": parts, "verdict": "PASS" if ok else "fail"}


def main():
    cfg = S.CONFIG
    bars = S.closed_h1(S.load_history(cfg), datetime.now(UTC))
    old_bars = R37.load_csv_bars(os.path.join(R37.DATA, "xauusd_h1_2003_2007.csv.gz"))
    _, new = R37.trend_trades(cfg, bars, R37.D(2008), R37.D(2030))
    _, old = R37.trend_trades(cfg, old_bars, *R37.OLD[1:])
    bad = sum(1 for bb, ts in ((bars, new), (old_bars, old)) for tr in ts
              if abs((R37.simulate(bb, tr["k"], tr["dir"], tr["entry"], tr["stop"], cfg, tr["risk"]) or 99) - tr["r"]) > 0.002)
    print(f"{len(new)} trend trades 2008-26, {len(old)} in 2004-07; exit re-run differs from the live R on {bad}")
    sr_n, smc_n, idx_n = indicators(bars)
    sr_o, smc_o, idx_o = indicators(old_bars)
    tag(new, sr_n, smc_n, idx_n, cfg)
    tag(old, sr_o, smc_o, idx_o, cfg)
    missing = sum(1 for tr in new + old if tr["i"] is None)
    print(f"signal candle not found for {missing} trades")
    trades = [tr for tr in new + old if tr["i"] is not None]
    rows = [R37.split_test("R1 a channel stands between entry and target", R37.grouped(trades, lambda t: t["blocked"])),
            R37.split_test("R2 entry at a channel on its own side", R37.grouped(trades, lambda t: t["at_level"])),
            R37.split_test("R3 hourly SMC structure agrees", R37.grouped(trades, lambda t: t["agree"])),
            R37.split_test("R4 CHoCH in the trade's direction in the last 12 candles",
                           R37.grouped(trades, lambda t: t["fresh"])),
            r5([(bars, new, smc_n), (old_bars, old, smc_o)], cfg) if not bad else {"test": "R5", "verdict": "void"}]
    passed = [r["test"] for r in rows if r["verdict"] == "PASS"]
    print(f"\n{len(passed)} of {len(rows)} pass" + (": " + ", ".join(passed) if passed else ""))
    with open(os.path.join(HERE, "round44_results.json"), "w") as f:
        json.dump({"trades_2008_26": len(new), "trades_2004_07": len(old), "rerun_mismatch": bad, "tests": rows}, f, indent=1)


if __name__ == "__main__":
    main()
