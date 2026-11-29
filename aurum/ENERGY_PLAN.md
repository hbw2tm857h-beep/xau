# Energy on the bot's own trades: pre-registered plan

Written 29 November 2026, before any energy reading was joined to a bot trade. Research only: nothing in
`signals.py` changes, whatever the result.

## Why

The lens atlas (`LENSES.md`, Part 4) found one reading that is reliable on every market and timeframe:
energy, meaning how far price is about to travel against its current ATR. ATR against its own 100-bar
average had an IC of −0.43 with the next 24 bars' range on H1 (t −36 in discovery, −35 in validation),
and both directions of the atlas's test trade did better when ATR was high against its average. Energy
says nothing about direction, so it can only help a strategy that already has direction. The live gold
strategies are the place to test it, on their own trades.

## Trades

Every closed trade of the bot's trend, 4-hour trend and inside-day strategies, from `signals.py`
replayed by `bot_anatomy.replay()` (the bot's own code, 2008 onwards), net R as the bot books it.
Each strategy is reported on its own and pooled.

## Readings (gold H1, closed bars up to the signal bar)

* **Energy ratio:** 14-bar ATR divided by its mean over the last 100 bars.
* **Compression age:** bars since the 14-bar ATR made its 100-bar low, divided by 100.

Each is ranked against its own trailing 2,000 H1 bars at the signal bar, so every threshold uses only
the past.

## Tests

| ID | Question | Favoured group |
|---|---|---|
| N1 | Do trades taken in expanded energy do better? | energy-ratio rank above 0.5 |
| N2 | Do trades taken long after the last compression do better? | compression-age rank above 0.5 |
| N3 | Does sizing by energy improve the stream? | weight 0.5 / 1.0 / 1.5 for energy-ratio rank in the bottom, middle and top third |

Directions are taken from the atlas (both test trades improved with a higher energy ratio and a longer
compression age) and fixed now. N1 and N2 compare the favoured group with the rest. N3 compares the
weighted stream with the unweighted one, month by month, after scaling the weights to average 1 within
each split.

Overlap stated now: the bot already shows an ATR band check (ATR percentile over 500 bars between 10
and 95) as information, and earlier rounds tested it as a filter without a pass. N1 measures ATR
against its recent average rather than its level, so it is related, not identical.

## Splits and the bar

Discovery 2008-2017, validation 2018-2021, holdout 2022-01-01 to 2026-11-23, opened once per test that
passes validation.

1. **Discovery:** for N1 and N2, favoured minus rest above zero with Welch t of 2.13 or more (one-sided
   p < 0.05 / 3), on the pooled trades, with at least 100 trades in each group. For N3, the monthly
   difference (weighted minus unweighted R) above zero with t of 2.13 or more.
2. **Validation:** the same sign with t of 1.5 or more.
3. **Holdout, opened once:** the same sign is a pass; anything else fails.

A pass becomes, at most, an information line on alerts and a candidate for the live record, as with the
anatomy notes. It never changes position size or filters without Bradley's decision.
