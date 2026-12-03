# Round 50: a confirmation system for gold (pre-registered 3 Dec 2026)

Bradley asked for as many simulated tests as needed to find the best combination
of indicators to use as a confirmation system, built into a second TradingView
indicator next to Lumn Desk. This file is committed before any combination is
joined to a trade or a forward return.

## Candidates

Twelve confirmations, each read on hourly gold at a candle's close using nothing
later. Each gives +1 (bullish), -1 (bearish) or 0 (no view).

| Code | Confirmation | Bullish when |
|---|---|---|
| RSI | RSI 14 | above 50 |
| MACD | MACD 12/26/9 histogram | above 0 |
| EMAX | EMA 21 against EMA 50 | 21 above 50 |
| E200 | close against EMA 200 | above |
| ST | Supertrend 10, 3 | up |
| SQZ | LazyBear squeeze momentum (20) | above 0 |
| ADX | ADX 14 with DI | ADX above 20 and +DI above -DI (0 when ADX is 20 or below) |
| H4 | 4-hour EMA 21 against EMA 50, last completed 4-hour candle | 21 above 50 |
| SMC | hourly structure, round 49's improved SMC (`srsmc_v2.smc_v2`) | bullish |
| WT | WaveTrend 10/21, wt1 against its 4-bar average | above |
| VWAPD | close against the day's VWAP-like average (mean of typical price since 00:00 UTC, no volume) | above |
| CALM | not stretched: close within 1.5 ATR 14 of EMA 21 | agrees with either side (non-directional) |

A combination is a set of one to three codes, all of which must agree with a
direction. There are 12 + 66 + 220 = 298 combinations. Also tested: "at least k of
the eleven directional codes agree" for k = 6 to 11 (6 more).

## Part A: confirmation of the live trend trades

Trades: every gold trend trade the live state machine takes (as rounds 37 and 44),
2008-26 from live history and 2004-07 from the sealed file. A trade is
"confirmed" when the combination agrees with its direction at the signal candle.

* **Search, 2008-19 only.** For each of the 304 combinations: the average R of
  confirmed trades, keeping only combinations that confirm at least 40% of the
  trades. The one with the highest confirmed average is chosen. Nothing from 2020
  on or from 2004-07 is looked at.
* **Test, one hypothesis.** On 2020-26, confirmed minus unconfirmed average R is
  above 0 with one-sided Welch p < 0.05, and the confirmed average is above the
  all-trade average. On the sealed 2004-07 trades the difference has the same
  sign (at least 5 trades in each group).

## Part B: confirmation as a chart signal

For Bradley's own reading of a chart. An event is the first hourly close at which
a combination turns fully in one direction (it did not on the candle before). The
outcome is the move over the next 12 hourly candles in that direction, in ATR 14,
minus a cost of $0.35 in ATR.

* **Search, 2008-19 only**, over the 298 combinations with at least 300 events:
  the highest average outcome is chosen.
* **Test, one hypothesis.** On 2020-26 the chosen combination's average outcome is
  above 0 with one-sided p < 0.05, with standard errors from day blocks (events
  on the same UTC day are averaged first). On 2004-07 the average has the same
  sign.

## What follows

A pass in either part is built into the new indicator as the main readout,
labelled with its tested numbers. If nothing passes, the indicator is still built
from the best search result, labelled honestly as context that did not pass a
test, as with rounds 43 to 49. hypotheses_tested rises by 604 (recorded in
`research/README.md`; the counter in `signals.py` is not touched).
