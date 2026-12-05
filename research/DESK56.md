# Round 56: does Lumn Desk's new reading add anything to gold? (pre-registered 5 Dec 2026)

Lumn Desk version 29 (PR #142) added momentum and volatility states, displacement
and a conditions panel. Bradley asked for each addition to be tested on its own and
together, out of sample, with realistic costs, against the daily trend rule, before
any of it is trusted. This file is committed before any of these readings is joined
to a trade or an outcome. Code: `round56_desk.py`. Results: `round56_results.json`.

## What was already known

- Rounds 44 and 50: no structure filter and no indicator combination (best of 304)
  improved the live trend trades; round 50's best reversed out of sample.
- Round 54: after strong candles, gold shows a small one-hour reversal (rho about
  -0.03). That is evidence *against* displacement continuation on the next hour.
- Every period from 2008 to 2026 has been looked at in earlier rounds, so no
  2008-26 result here is a clean hold-out. The sealed 2004-07 file is the only
  untouched data. A pass here earns a forward paper test, nothing more.

## The readings (Lumn Desk v29 definitions, on hourly gold, using candles up to i only)

- **Squeeze momentum** (LazyBear, 20) `m`. Bullish when `m > 0`. Strengthening when
  bullish and rising or bearish and falling; otherwise weakening.
- **Exhausted**: `|m|` was its largest in 100 candles within the last 3 candles and
  momentum is now weakening, or WaveTrend (10, 21) crossed back down from above 53
  or up from below -53.
- **Volatility** (Wilder's ATR 14): compressed when the squeeze is on (Bollinger 20,
  2 inside Keltner 20, 1.5) or ATR's percent rank over the previous 100 candles is
  20 or less; expanding when the squeeze fires or ATR rises on a candle spanning
  more than 1.5 ATR.
- **Displacement**: body at least 1.5 x Wilder ATR, close in the outer quarter of the
  range, and the candle leaves a fair value gap (at least 0.1 x the 14-candle average
  true range) or breaks structure (round 49's `smc_v2`, k = 3). It **holds** while
  later closes stay beyond the candle's midpoint, for up to 20 candles.
- **Conditions** for a trade in direction d (7 points): hourly structure agrees (1);
  4-hour structure (`smc_v2` on completed 4-hour UTC blocks) agrees (1); price in
  discount for longs or premium for shorts within the current hourly structure (1);
  the candle overlaps a live fair value gap or inversion gap on the trade's side (1);
  momentum agrees and is not exhausted (1); volatility not compressed, or expanding
  (1); the candle opens 07:00-09:00 New York time (1).
  **Deviation from the chart:** order blocks and support/resistance channels are not
  reproduced in the zone point (channels failed rounds 43 and 49; order blocks need
  the chart's swing bookkeeping). This is fixed now and will not be changed.

## Part A: filters on the live trend trades

Trades: every gold trend trade the live state machine takes (`round37_new_inputs.
trend_trades`, as rounds 44 and 50), 2008-26 and the sealed 2004-07, each read at
its signal candle's close. Six filters, fixed, no search:

| Code | Keep the trade when |
|---|---|
| A1 | momentum agrees with the trade and is strengthening |
| A2 | momentum is not exhausted |
| A3 | volatility is not compressed, or is expanding |
| A4 | a displacement in the trade's direction in the last 20 candles still holds |
| A5 | conditions 6 or 7 ("Aligned") |
| A6 | conditions 4 or more ("Partial" or better) |

**Pass mark (each filter):** at least 100 kept trades in 2008-26; kept beats dropped
with a one-sided Welch p < 0.05 / 6 on 2008-26; the kept average is above the
all-trades average in each of 2008-15, 2016-24 and 2025-26; and on the sealed
2004-07 trades the kept average is above the dropped average (at least 5 of each).

## Part B: displacement continuation as a standalone setup

One fixed rule, no search. On an hourly candle that is a displacement in the
direction of the daily trend (daily Heikin Ashi colour and the 50-day EMA agree on
the last completed New York day): enter at the next open (market), stop at the
displacement candle's far extreme, target 2R, exit at the close after 24 hours if
neither is hit. One position at a time. Simulated with `aurum.simulator` on the
15-minute path (hourly before 2008) with `aurum.config.CostModel` defaults: spread
max($0.20, 0.8 bp) half each side, slippage 2% of hourly ATR on market and stop fills,
x3 in FOMC/CPI/NFP windows and x2 at the 21:00-23:00 UTC rollover; stop assumed first
when both are inside one bar.

**Pass mark:** 2008-26 average R above 0 with a one-sided p < 0.05 on daily average R;
profit factor above 1.1; average R above 0 in each of 2008-15, 2016-24, 2025-26 and
the sealed 2004-07.

## Reported for every rule

Trades, win rate, average R (expectancy), profit factor, total R, largest drawdown in
R and the R distribution (share below -1R, at -1R to 0, 0 to 1R, above 1R), per
period, next to the daily trend rule's trades over the same periods.

## Bookkeeping

Seven tests. hypotheses_tested rises by 7, from 45,408 to 45,415 (recorded in
research/README.md only). Nothing in the bot or the live alerts changes. A pass goes
to Bradley as a proposal for a forward paper test; a fail stays on the desk as a
reading aid, labelled untested or failed.

## Results (run 5 Dec 2026, after the plan above was committed in bd993a5)

**0 of 7 pass.** Nothing changes in the bot. On the desk these readings stay as a
way of describing the chart, labelled as failed tests.

The trend rule's own trades, for comparison: 720 trades in 2008-26, 60.1% won,
+0.182R a trade, profit factor 1.44, largest drawdown 12.2R (2008-15 +0.168R,
2016-24 +0.156R, 2025-26 +0.332R; sealed 2004-07 +0.057R on 121 trades).

| Filter | Kept | Kept avg R | Dropped avg R | p (bar 0.0083) | Why it failed |
|---|---|---|---|---|---|
| A1 momentum agrees and strengthening | 392 | +0.190 | +0.171 | 0.41 | no real difference; behind in 2016-24 and in 2004-07 |
| A2 momentum not exhausted | 709 | +0.189 | -0.277 (11) | 0.050 | drops only 11 trades; misses the corrected bar |
| A3 volatility not compressed | 480 | +0.176 | +0.192 | 0.58 | keeps the worse trades; 2004-07 reversed |
| A4 displacement holding | 240 | +0.172 | +0.187 | 0.57 | keeps the worse trades; 2008-15 and 2004-07 reversed |
| A5 conditions Aligned (6-7) | 35 | +0.292 | +0.176 | 0.27 | 35 trades, far short of 100; 2008-15 below average |
| A6 conditions Partial or better (4+) | 515 | +0.161 | +0.234 | 0.80 | keeps the **worse** trades in every split |

Part B, displacement continuation (679 trades in 2008-26): 45.5% won, +0.034R a
trade, profit factor 1.07, total +23.3R, largest drawdown 46.9R, p = 0.46 on daily
averages. By period: 2008-15 +0.102R, 2016-24 -0.087R (drawdown 44.5R), 2025-26
+0.284R (64 trades), sealed 2004-07 -0.081R (100 trades). Fail: not significant, PF
below 1.1, negative in 2016-24 and 2004-07. It is far worse than the trend rule on
every measure.

Reading: the conditions grade does not sort good trend trades from bad ones; if
anything a high grade picks slightly worse trades (A6), and the few "Aligned" ones
are too rare to judge. Strong-candle continuation has no edge after costs, which
fits round 54's small reversal after strong candles. hypotheses_tested rises by 7,
from 45,408 to 45,415.
