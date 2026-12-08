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
