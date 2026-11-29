# The lenses: every discipline that reads a chart, and how they fit together

Written 29 November 2026. Part 1 is a survey: each field that claims to read markets, what it measures,
how it is meant to be used, and what the evidence says. Part 2 is the plan for the correlational atlas
(`aurum/atlas_lenses.py`), written before it runs. Part 3 says how a language and a system come out of it.

## Why start from the disciplines

The sweep and the Current study asked "does this phrase or this source predict direction?" and the
answer was no. Starting from scratch with correlation means asking a wider question: what does each
way of reading a chart actually measure, which of them measure the same thing under different names,
and which kind of future (direction, size of move, smoothness of move) each one is related to? A trade
needs all three: a direction, enough movement to pay for the risk, and a path that does not stop it
out first. A field that cannot call direction may still call the other two.

## Part 1: the survey

Each entry: what it measures, its intended use, the horizon it works on, the evidence, and how the
atlas measures it from our data.

### 1. Trend analysis (Dow theory, moving averages, time-series momentum)
* **Measures:** whether price is making progress one way: higher highs and lows, price above rising
  averages, past return over a lookback.
* **Intended use:** trade with the trend, size up when trends agree across timeframes.
* **Evidence:** the strongest documented directional effect in markets. Time-series momentum
  (Moskowitz, Ooi and Pedersen 2012) works across 58 futures over 1 to 12 months, mostly in
  commodities and bonds; it is weak or reversing intraday. Our gold rules are a version of it.
* **Atlas:** 20- and 100-bar return in ATR, price against 20/50/200-bar averages, slope of the 50-bar average.

### 2. Market structure and price action (swing analysis, Wyckoff, SMC/ICT, Al Brooks)
* **Measures:** the sequence of swings, breaks of structure, ranges and their edges, liquidity above
  and below swings.
* **Intended use:** discretionary context: where the trend is, where a reversal could start.
* **Evidence:** little formal research. Our round 7 encoded SMC/ICT exactly: 0 of 128 setups passed,
  several replicated as harmful.
* **Atlas:** bars since the last 20-bar high or low, position inside the 20- and 100-bar range,
  count of failed breaks in the last 50 bars.

### 3. Oscillators and mean reversion (RSI, stochastics, Bollinger bands, IBS, Connors)
* **Measures:** how stretched price is from its recent centre.
* **Intended use:** fade extremes in ranges, buy dips in uptrends.
* **Evidence:** short-term reversal is documented in equity indices (IBS passed in our round 12 on US
  indices) and weak in commodities and FX, where momentum dominates.
* **Atlas:** RSI(14), z-score against the 20-bar average, internal bar strength, Bollinger %B.

### 4. Volatility (realised volatility, range estimators, GARCH, volatility regimes)
* **Measures:** how much price moves.
* **Intended use:** sizing, stop distance, choosing when to trade breakouts or ranges.
* **Evidence:** volatility clusters (Engle 1982, Bollerslev 1986): today's volatility predicts
  tomorrow's far better than anything predicts direction. Scaling exposure to volatility improves
  risk-adjusted returns (Moreira and Muir 2017). Compression often precedes expansion.
* **Atlas:** ATR against its 100-bar average, Parkinson and close-to-close volatility ratio,
  the last bar's range in ATR, Bollinger bandwidth percentile, volatility of volatility.

### 5. Auction market theory (Market Profile, volume profile, value area)
* **Measures:** where the market has accepted price (time or volume spent at a level) versus where
  it moved through quickly.
* **Intended use:** fade moves back into value, follow breaks out of a balanced range.
* **Evidence:** practitioner-led; little independent testing. Time-at-price needs no volume, so it
  can be computed from bars.
* **Atlas:** distance from the 50-bar point of control (the most-visited price band) in ATR, whether
  price is inside the 70% value area, the profile's shape (balanced or trending).

### 6. Persistence and fractals (Hurst exponent, variance ratio, Kaufman efficiency, fractal dimension)
* **Measures:** whether recent moves have tended to continue or reverse.
* **Intended use:** choose trend-following or mean-reversion tools for the current regime.
* **Evidence:** returns are close to a random walk on average (Lo and MacKinlay 1988), but regimes
  of persistence exist; efficiency ratios are used in adaptive moving averages.
* **Atlas:** efficiency ratio over 20 and 100 bars, variance ratio (5-bar against 1-bar), first-order
  autocorrelation of 1-bar returns over 100 bars.

### 7. Information theory (entropy, mutual information, transfer entropy)
* **Measures:** how ordered or random the recent sequence of moves is, and how much one series tells
  about another.
* **Intended use:** detect regimes of order; lead-lag between markets.
* **Evidence:** research-grade, mixed. Low-entropy periods are more predictable in some studies.
* **Atlas:** Shannon entropy of the signs and sizes of the last 50 bar moves.

### 8. Distribution shape (skew, kurtosis, tail events)
* **Measures:** whether recent moves are lopsided or prone to jumps.
* **Intended use:** risk control; some studies find negative skew precedes higher returns (skewness
  premium) at monthly horizons.
* **Atlas:** skew and kurtosis of the last 100 bar returns, largest bar in ATR over 20 bars.

### 9. Behavioural finance (anchoring, disposition, under- and overreaction, attention)
* **Measures:** where traders anchor (round numbers, 52-week highs, previous day's high and low),
  how they react to news.
* **Evidence:** nearness to the 52-week high predicts equity returns (George and Hwang 2004);
  round numbers cluster orders and stops (Osler 2003); under-reaction to news produces drift,
  over-reaction produces reversal.
* **Atlas:** distance to the 250-day high and low, distance to the nearest round number in ATR,
  position against the previous day's range.

### 10. Time (sessions, intraday and calendar seasonality)
* **Measures:** when in the day, week and month the bar sits.
* **Evidence:** intraday volatility and volume patterns are strong and stable; return seasonality is
  weak and fades once published (Heston, Korajczyk and Sadka 2010; our sweep's round 2 found none).
* **Atlas:** hour of day, day of week, day of month.

### 11. Intermarket analysis (Murphy; the dollar, bonds, commodities and equities)
* **Measures:** what related markets are doing.
* **Evidence:** cross-asset momentum and lead-lag exist at monthly horizons; at hourly horizons
  leads are arbitraged away (our round 37 found gold doesn't lag the dollar by an hour).
* **Atlas:** the market's group's 24-bar move (the sweep's Kin), and the dollar's 24-bar move.

### 12. Macro, flows and positioning
* **Measures:** rates, the dollar, money moving in or out, how the crowd is positioned.
* **Evidence:** tested in the Current study: no standalone directional edge on 29 tests.
* **Atlas:** not repeated here.

### 13. Derivatives (implied volatility, skew, the VIX curve, dealer gamma)
* **Measures:** what options traders expect and pay for protection.
* **Evidence:** the variance risk premium is robust; VIX curve inversion marks stress.
* **Atlas:** VIX level and curve for indices (from the Current study's data).

### 14. Risk and trade management (expectancy, Kelly, stop placement)
* **Measures:** not the market but the trade: stop distance against noise, reward against risk.
* **Evidence:** stops add value when returns are persistent and cost value when they mean-revert
  (Kaminski and Lo 2014). Most of our failure anatomy lives here: tight stops in expanding volatility.
* **Atlas:** used to define the outcome measures, not as features.

### 15. Machine learning and statistics of discovery
* **Measures:** nothing on its own: a way to combine the others.
* **Evidence:** combinations overfit easily. Purged, walk-forward validation, a count of every trial
  and deflated Sharpe ratios (Bailey and López de Prado 2014) are the defences, all used here.

### How the fields should relate (the hypothesis the atlas tests)

Most of these fields are different names for a few things:

| Dimension | Fields that measure it | Language slot |
|---|---|---|
| **Persistence** (is movement continuing?) | trend, momentum, Dow, Hurst, efficiency, structure breaks | Tide, Pulse |
| **Stretch** (how far from the centre?) | oscillators, Bollinger, value area, distance from averages | Ground |
| **Energy** (how much is it moving?) | volatility, range, compression, kurtosis | (none yet) |
| **Anchors** (where do traders care?) | round numbers, 52-week high, previous day's range, swings | Ground |
| **Order** (how random is it?) | entropy, autocorrelation, variance ratio | (none yet) |
| **Time** | sessions, calendar | Clock |
| **Context** | intermarket, macro, flows | Kin, Current |

If the atlas confirms this, the honest language has one slot per independent dimension, and each slot
is judged on the kind of future it actually predicts.

## Part 2: the atlas (fixed before it runs)

**Data:** the sweep's 68 markets on H1, H4 and D, readings filtered by the sweep's data-quality rule.
Discovery years (2008-2017) are used to measure; validation (2018-2021) to check; the holdout is not read.

**Features:** about 40 measures, at least one per field above, all computed from bars known at the
bar's close and written for a long trade (a short reading flips the sign of directional measures).

**Futures (targets), measured from the next bar's open:**
* **Direction:** the 6- and 24-bar return in ATR.
* **Energy:** the 24-bar high-to-low range in ATR.
* **Path:** the 24-bar efficiency (net move over the sum of bar moves).
* **Tradeability:** the long and short probe trades of the sweep (stop 1.5 ATR, target 2R, 24 bars).

**Measures:**
1. **Information coefficient (IC):** the rank correlation of each feature with each target, per market
   and timeframe. A feature's strength is its average IC across markets, with a t-statistic across
   markets (each market one observation) and the share of markets with the same sign, on discovery
   and again on validation.
2. **Redundancy:** rank correlations between features, pooled, clustered into dimensions.
3. **Interactions:** for the strongest features, the IC of one inside each third of another, to find
   which readings change the meaning of which (the language's grammar).

**What counts as real:** an IC whose sign holds in at least 75% of markets in both discovery and
validation, with a cross-market t of 3 or more in both.

## Part 3: from the atlas to a system

Before anything is traded, the atlas will be written up as a map: which dimensions exist, which
future each one predicts and how strongly, and which combinations change meaning. A system is then
proposed from that map in a separate pre-registered plan (rules, markets, timeframes, sizing), and
judged once on the holdout. The expected shape, from the literature, is a system that uses the
energy dimension to choose when and how big to trade and the persistence dimension, on the slower
timeframes, to choose direction; the atlas decides whether that holds on our data.

## Additions made before the first run (29 November 2026)

Bradley asked for the approach to be as unconventional as possible, inverse correlations included, then
for real-time market psychology, then for The Strat. All were added to `atlas_lenses.py` before any
result was read, which brought the feature count to 65:

* **Sequence and echo:** 5-bar return, signed streak of closes, inside bars in the last 10, wick
  imbalance, swing-point count, the direction of the biggest recent bar, the same hour's return a day
  earlier (the same weekday a week earlier on daily bars), and the opening gap.
* **Compression age:** bars since the ATR's 100-bar low.
* **Cycles:** lunar phase (Dichev and Janes 2003), turn of the month, Friday, and hour of day as a circle.
* **Relative move:** the market's 24-bar move minus its group's (`resid24`).
* **Psychology, readable live:** capital-gains overhang (Grinblatt and Han 2005, with bar range standing in
  for volume), the share of recent closes above price (trapped buyers), climax bars, acceleration,
  the crowd's market-wide energy (mean 24-bar move across all 68 markets), whether this market moves
  alone, and the VIX's rank in its year and 5-day change, taken from the previous US close.
* **The Strat** (Rob Smith; taught by Sara the Strat Sniper among others): the inside-bar break behind
  2-1-2 and 3-1-2, the 2-2 and 1-2-2 reversals, full timeframe continuity (price against the current
  day's, week's and month's open; week, month and quarter on daily bars), the "A+" trigger that agrees
  with full continuity, and outside bars in the last 10 (broadening).

Inverse relations were always in scope: every IC is signed, and a negative one that holds is as useful
as a positive one. Two non-linear scans were added so that relations a single correlation misses would
also be found:

* **Shapes:** each feature cut into deciles per market. Tail (top decile minus bottom decile) catches
  one-sided and inverse effects; U (both extremes against the middle) catches effects where either
  extreme matters. Every single decile whose test trade pays after costs is listed.
* **Pairs:** every pair of features (2,080 pairs), each cut into fifths, 25 cells a pair, for the long
  and the short test trade: about 92,000 cells per timeframe. A cell is kept when its mean net R has the
  same sign with |t| ≥ 3 across markets and agreement in 70% of markets, in discovery and in validation.

## Part 4: what the atlas found

`store/lenses_atlas.json`. 68 markets on H1 and D, 67 on H4. Discovery 2008-2017, validation 2018-2021;
the holdout was not read.

### The dimensions are real, and fewer than the fields

The redundancy clustering (rank correlation above 0.5) reduces 65 measures to about eight things:

| Dimension | Measures that turned out to be the same thing |
|---|---|
| **Short stretch** | 20-bar return, RSI, z-score, position in the 20-bar range, bars since the 20-bar high and low, distance from the 50-bar average and the value area, group move, overhang, trapped buyers, and the Strat's timeframe continuity |
| **Long trend** | 100-bar return, distance from the 200-bar average, 50-bar slope, position in the 100-bar range, failed breaks (and the 52-week high and low on daily bars) |
| **Bar close** | internal bar strength, streak (and the previous day's range on daily bars) |
| **Energy** | ATR against its average, Bollinger width, volatility of volatility, largest recent bar, compression age, crowd energy, VIX |
| **Order** | efficiency ratio and moving alone; variance ratio and autocorrelation |
| **Acceleration** | 5-bar return and acceleration |
| **Time** | session and hour |
| **Strat trigger** | inside-bar break and the A+ trigger |

Oscillators, value areas, range position, overhang and timeframe continuity are one reading of short-term
stretch under different names. The Strat's continuity adds nothing that RSI or the 20-bar range did not
already carry.

### Energy is predictable; direction almost is not

| Timeframe | Real relations (of 390) | Direction (6 or 24 bars) | Energy (24-bar range) | Path (efficiency) | Test trades |
|---|---|---|---|---|---|
| H1 | 49 | 3 | 15 | 1 | 30 |
| H4 | 34 | 0 | 13 | 0 | 21 |
| D | 20 | 0 | 10 | 0 | 10 |

* **Energy:** volatility mean-reverts and compression precedes expansion, as strongly as anything in
  markets ever measures. ATR against its 100-bar average has an IC of −0.43 with the next 24 bars' range
  in ATR on H1 (t −36 discovery, −35 validation); Bollinger width −0.22; compression age −0.12; the
  crowd's energy and the VIX's 5-day change raise the coming range. These hold in nearly every market.
* **Direction, all inverse and all small:** on H1 a close near the bar's high is followed by a lower
  6-bar return (IBS, IC −0.023, t −9.8 and −9.3), a streak of closes reverses (IC −0.019), and negative
  skew over 100 bars precedes higher returns (IC −0.014). These are real and in the expected direction
  from the literature (short-term reversal, skewness premium) but an IC of 0.02 is far below what pays
  for a spread.
* **Test trades:** the relations with the long and short test trades are almost all energy: both trade
  directions do better when ATR is high against its average and the VIX is high, because a 1.5 ATR stop
  is wider against the coming moves and costs are a smaller share of the risk. That is cheaper losing,
  not winning.

### Non-linear scans: nothing that pays intraday

* **Shapes:** 40 real shapes on H1, 24 on H4 and 16 on D, almost all on the range target (the extremes
  of stretch, gap and overhang lead to bigger ranges either way). Lunar phase has a real but tiny U on
  daily ranges (−0.085 ATR at the extremes of the cycle, t −5.0 and −4.1); it does not touch direction.
* **Single deciles:** 1,125 deciles on H1, 451 on H4 and 19 on D hold in both periods, and every one has
  a *negative* net R: conditions to stand aside, not to trade.
* **Pairs:** 84,441 of 92,314 cells on H1 and 16,916 on H4 hold in both periods, and none is positive.
  After costs, the test trades lose almost everywhere and lose more in some cells than others.
  On daily bars 338 cells hold and 12 are positive. All 12 share one reading: a market at the bottom of
  its 100-day or 52-week range, usually with the VIX in the top fifth of its year: buying fear.

### The fear rebound, tested and killed before the holdout

The 12 daily cells looked strong (up to +0.36R a trade, t 5.6 in validation) and fit the literature on
momentum crashes and capitulation (Daniel and Moskowitz 2016). They were turned into rules with trailing
thresholds only, one position per market at a time, and a t clustered by calendar month
(`aurum/fear.py`). Discovery and validation only:

| Rule | Discovery | Validation |
|---|---|---|
| F1 bottom fifth of 100-day move + VIX top fifth, long | +0.019R, 351 trades, t 0.16 | +0.120R, 315 trades, t 0.87 |
| F2 bottom fifth of distance below 52-week high + VIX top fifth, long | +0.056R, 379 trades, t 0.43 | −0.021R, 295 trades, t −0.17 |
| C1 F1's days, short (the inverse) | −0.121R, t −1.06 | −0.150R, t −1.03 |
| C2 F1's fall alone, any VIX, long | −0.002R, t −0.03 | +0.113R, t 1.40 |

The cell's strength came from overlapping daily entries and from every market rebounding in the same
crisis months: 68 markets in one week of March 2020 are one observation, not 68. Once each market holds
one trade at a time and the months are the unit, the rebound is a small positive lean with no
significance. The holdout was not opened: the plan required the rules to hold on discovery first, and
spending the holdout on a rule that does not would waste it. The pair cells' cross-market t is therefore
known to be inflated by time clustering; any future use of the atlas cells must re-test them this way.

## Part 5: the language and the system this supports

The atlas answers the question this document started with. Read through every discipline, a chart
carries one thing strongly (how much it is about to move), a few things weakly (short-term reversal of
the last bar and streak, a skew premium), and nothing directional that pays for costs on its own across
markets. Most named methods (oscillators, value areas, the Strat's continuity, overhang) measure the same
short-term stretch.

So the honest language has two layers, and they do different jobs:

1. **Energy (new, and the most reliable word in the language).** Built from ATR against its average,
   Bollinger width, compression age, crowd energy and the VIX's change. It says how far the next day of
   bars will travel against today's ATR, and it is right in nearly every market and every timeframe.
   It decides *whether a stop fits* and *how big to size*, not which way to trade.
2. **Direction (unchanged).** Taken from the strategies that already earned it on their own market (the
   gold trend rules and their live record), never from a chart reading generalised across markets. The
   tiny reversals (bar close, streak) are allowed only as a tilt on entries that are already justified,
   never as a reason to trade.

The next pre-registered test follows from that: whether the energy word, read at entry, separates the
live gold strategies' good and bad trades (stop-outs in expanding energy were the commonest failure in
the trade anatomy) or improves their sizing. That uses the bot's own trades rather than generic test
trades, and is the first place where a reliable non-directional reading can add money rather than
explain it.
