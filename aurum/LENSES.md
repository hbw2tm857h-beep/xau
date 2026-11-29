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
