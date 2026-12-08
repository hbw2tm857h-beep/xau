# Engine round 3: the lab's leads and the VIX, pre-registered

Pre-registered on 8 Dec 2026, before any trade from these rules was simulated. Code:
`research/engine_round3.py`. Data: the edge lab's hourly and 4-hour store
(`engine/lab/harness.py`, 2008 or first year to 13 Nov 2026) and Cboe's daily VIX, VIX3M,
VIX9D and VVIX history (`data/vix/`, downloaded from cdn.cboe.com on 8 Dec 2026).

## Why

Edge lab run 1 (`research/lab/RESULTS.md`) tested 1,124 ideas and found no edge, but left four
leads. Bradley asked to begin testing them and to use the VIX however it can be used. The VIX
has not been touched by any earlier round.

## Periods and honesty

* **Judged on 2023-01-01 to 13 Nov 2026 (hold-out).** These years were opened once by the lab's
  gate, for two other rules only (a USDJPY breakout and a US30 session follow). None of the rules
  below has been simulated on them.
* 2008-2022 is reported beside each rule. The four leads were found on it, so it is not evidence
  for them; for the VIX rules (never simulated anywhere) it must also be positive.
* Caveat stated up front: the author knows the broad market history of 2023-2026 (for example
  the VIX spikes of August 2024 and April 2025). Parameters below come from the lab's notes and
  from the published VIX literature, not from those episodes.
* Every rule then runs forward in shadow mode on live prices; forward results are the final word.

## Timing of the VIX

Cboe's daily close (16:15 New York) of date D is used only from 22:00 UTC on date D, the desk's
day roll, which is after 16:15 New York all year. A signal fires on the first 4-hour candle that
starts at or after that time, and the trade enters at that candle's close.

## Simulation and costs

The lab's simulator and costs, unchanged: entry at the candle close, one trade at a time per
rule and market, stop/target ties by random-walk odds, one round-trip spread per trade
(XAUUSD 0.46, BTCUSD 20, ETHUSD 2, SPX500 0.6, NAS100 2.8, US30 3.5, DE40 2.0, WTI 0.04, FX as
in the harness).

## The rules (K = 8)

**Leads from the lab**

1. **BTC trend.** BTCUSD 1h: first close beyond the previous 48 candles' high (buy) or low
   (sell). Stop 3 ATR, no target, exit after 48 candles.
2. **ETH trend.** The same rule on ETHUSD.
3. **Displacement continuation, wide stop.** 4h, pooled over all 13 markets: when the desk's
   displacement direction turns up (down) on a candle, buy (sell) at its close. Stop 2 ATR,
   target 2R, exit after 30 candles.
4. **WTI inventory candle.** WTI 1h, Wednesdays: the candle starting 10:00 New York (holds the
   10:30 EIA report). If its body is at least 1 ATR, trade in its direction at its close.
   Stop 1.5 ATR, no target, exit after 24 candles.

**VIX rules**

5. **VIX spike, buy indices.** VIX close at least 10% above its 10-day average: buy SPX500,
   NAS100, US30 and DE40 (4h, pooled). Stop 6 ATR, no target, exit after 30 candles (about five
   days).
6. **Calm-VIX breakouts.** The rule-1 breakout (48 candles, 1h, 3 ATR stop, no target, 48
   candles) on the 11 non-crypto markets, taken only while the VIX is below its trailing
   252-day median (pooled).
7. **Variance premium, buy indices.** VIX minus the S&P 500's 20-day realised volatility
   (annualised, from SPX500 daily closes) at least 4 points and VIX at or below VIX3M (contango):
   buy the four indices at the next 4h close, stop 3 ATR, no target, exit after 6 candles
   (about one day). Pooled.
8. **VIX spike, buy gold.** Rule 5's trigger, buying XAUUSD 4h, stop 6 ATR, no target, exit
   after 30 candles.

Rules 5, 7 and 8 only buy, so in a rising market they could pass by drift alone. Each is
compared with a **control**: the same market(s), entry and exit on every eligible day (the
first 4h candle after each 22:00 UTC roll), one trade at a time.

## Pass bar (hold-out)

* At least 40 trades; average R after costs > 0; one-sided t-test p < 0.05 / 8.
* Average positive in 2023-24 and in 2025-26.
* Still positive with costs at 1.5x.
* Rules 5-8 (never simulated before): 2008-2022 average also positive.
* Rules 5, 7, 8: average also above the control's, with a one-sided Welch p < 0.05.

Every rule is reported, pass or fail. A pass becomes a proposal for shadow mode and nothing
trades live without Bradley's switch.

## Results (run 8 Dec 2026, after the rules above were committed)

**0 of 8 rules passed.** Hold-out = 2023-01-01 to 13 Nov 2026; R after costs.

| Rule | 2008-22 avg | Hold-out n | Hold-out avg | t | 2023-24 | 2025-26 | 1.5x cost | Control | Why it fails |
|---|---|---|---|---|---|---|---|---|---|
| 1 BTC trend | +0.239 | 569 | +0.095 | 1.20 | +0.105 | +0.084 | +0.083 | | p too high |
| 2 ETH trend | +0.085 | 569 | +0.072 | 0.98 | +0.085 | +0.057 | +0.051 | | p too high |
| 3 Displacement continuation | +0.040 | 1,267 | +0.062 | 1.66 | +0.018 | +0.115 | +0.052 | | p too high |
| 4 WTI inventory candle | +0.147 | 77 | -0.251 | -1.60 | -0.383 | -0.044 | -0.283 | | loses |
| 5 VIX spike, buy indices | +0.031 | 226 | +0.130 | 2.92 | +0.129 | +0.131 | +0.129 | +0.098 (Welch p 0.27) | no better than buying any day |
| 6 Calm-VIX breakouts | -0.017 | 2,905 | -0.058 | -2.20 | -0.062 | -0.052 | -0.073 | | loses |
| 7 Variance premium, buy indices | +0.015 | 1,317 | +0.005 | 0.26 | -0.010 | +0.016 | +0.000 | +0.022 (Welch p 0.80) | flat |
| 8 VIX spike, buy gold | +0.047 | 57 | +0.196 | 1.90 | +0.075 | +0.313 | +0.193 | +0.136 (Welch p 0.30) | p too high; no better than control |

Reading:

* Rule 5 clears the p-value bar on its own (p 0.002 < 0.00625) but not the control: buying the
  indices on any day made +0.098R in the same years. The VIX-spike entries were somewhat better
  (+0.130R) and that difference is not significant. In 2008-2022 the spike entries made only
  +0.031R. The VIX on its own did not time the indices beyond the bull market's drift.
* Crypto trend-following (rules 1-2) and displacement continuation (rule 3) were positive in both
  hold-out halves and at 1.5x costs, but too weak to separate from luck over four years. They are
  the ones worth running forward in shadow mode.
* A calm VIX does not help breakouts (rule 6 loses), and the variance premium does not time the
  indices (rule 7).
