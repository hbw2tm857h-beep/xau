# Round 54: a pre-registered price-action feature study (plan, frozen 4 Dec 2026)

This is an exploratory measurement study. It measures a fixed catalog of
indicator states on every eligible 15-minute gold candle, maps their
association with what price does next, and lists hypotheses for a later,
forward-only paper test. It changes nothing in the live bot, the shadow alerts,
the nursery or the promotion gates, and it does not tune any existing strategy.

The plan, this feature dictionary and the hashes of the input files are frozen
in `research/round54/plan_lock.json` (written by `round54_feature_study.py
--freeze`) and committed before any feature is joined to an outcome. Any change
made after results are visible is listed under "Plan changes" at the end, with
the affected results marked exploratory.

## 0. What was already seen

Rounds 42-53 used the same 15-minute gold data. Round 53 (started earlier
today, overlapping features: Supertrend distance, slope and age, ATR ratio,
structure position, candle anatomy) reported only summary counts before this
plan was frozen: 2,633 cells through its discovery and 419 through its
validation, and a model with a 2016-20 correlation of +0.032 and a 2021-26
correlation of +0.029 (net +0.015 ATR a trade, p = 0.66). No feature-level
result of round 53 was read before this plan was frozen. Round 52 looked at
2021-26 for SMC sequences.

Because of this, **2021-26 is not an untouched hold-out.** It is used once, as a
"touched out-of-sample" check, and reported as exploratory. The only
confirmatory step this study allows is a new forward-only paper test of the
frozen shortlist (section 9).

## 1. Data

| Item | Value |
|---|---|
| Market | XAUUSD spot (one market; no cross-market inference) |
| Timeframe | 15-minute candles, open-time stamped, UTC (`data/xauusd_m15_2008.csv.gz` ... `_2026.csv.gz`) |
| Eligible dates | 2008-01-01 00:00 to the last candle in the 2026 file (27 Nov 2026) |
| Higher timeframes | 1-hour bars built from the 15-minute candles (complete hours only); 4-hour and daily bars on the 17:00 New York close with `aurum.data.resample`; joined with `aurum.data.attach_htf` (last *completed* bar only) |
| News windows | `aurum.data.mark_events` (FOMC, CPI, NFP: 1 hour before to 2 hours after) |
| Costs | `aurum.config.CostModel` defaults (section 4) |
| Known limits | one retail feed, prices treated as mid; no volume; no 1-minute data before 2026, so intrabar order cannot be resolved (stop-first rule) |

### Data-quality rules (applied in this order, every count reported)

1. **Malformed**: a non-finite or non-positive price, `high < max(open, close)` or `low > min(open, close)`: excluded.
2. **Duplicate stamps**: the last row of a stamp is kept (Aurum's rule); the count of dropped rows is reported.
3. **Weekend**: Saturday, and Sunday before 21:00 UTC: excluded (Aurum's rule).
4. **Flat**: `high == low` (no trading): excluded (Aurum's rule).
5. **Frozen runs**: 4 or more consecutive candles with identical OHLC: all candles in the run are excluded.
6. **Spikes**: a candle whose true range exceeds 20 times the trailing ATR 14 (of the candles before it): flagged and excluded.
7. **Gaps**: a step between consecutive kept candles longer than 15 minutes, outside the weekend break, is counted. Features are computed across gaps as they occur. A row whose outcome window (section 3) contains a gap longer than 2 hours is excluded from that outcome.

Rows that remain are "eligible". The first 2,000 eligible candles (the longest
fixed 15-minute lookback, section 2) and any row with a missing feature are
excluded as warm-up; their count is reported.

## 2. Feature catalog (37 features, fixed)

All use only the candle's own close and earlier data. `ATR` is ATR 14 of the
15-minute candles with Wilder's (RMA) smoothing; distances are divided by it.
Higher-timeframe values come from the last completed bar of that timeframe.

| # | Name | Formula | Lookback |
|---|---|---|---|
| 1 | st_dir | Supertrend (ATR 10 RMA, factor 3, TradingView rules on hl2) direction: +1 up, -1 down | recursive |
| 2 | st_dist | (close - Supertrend line) / ATR | recursive |
| 3 | st_slope | (line_t - line_{t-4}) / ATR | 4 + recursive |
| 4 | st_age | ln(1 + candles since the last direction flip) | recursive |
| 5 | st_flat | ln(1 + consecutive candles the line has not moved, rounded to $0.001) | recursive |
| 6 | atr_bps | ATR / close x 10,000 | 14 |
| 7 | atr_pct | percentile rank of ATR among the previous 2,000 candles' ATR (0-1) | 2,000 |
| 8 | atr_ratio | ATR 14 / ATR 200 (both RMA) | 200 |
| 9 | compress | (max high - min low of the last 16 candles) / ATR | 16 |
| 10 | compress_age | ln(1 + consecutive candles with ATR 14 < ATR 200) | 200 |
| 11 | expansion | true range / ATR of the previous candle | 15 |
| 12 | pos_32 | (close - min low 32) / (max high 32 - min low 32) | 32 |
| 13 | pos_256 | same over 256 candles | 256 |
| 14 | swing_hi_dist | (last confirmed swing high - close) / ATR; a swing high has 5 lower highs each side and is known 5 candles later | 11 |
| 15 | swing_lo_dist | (close - last confirmed swing low) / ATR | 11 |
| 16 | brk_up_dist | (max high of the previous 96 candles, not this one - close) / ATR | 96 |
| 17 | brk_dn_dist | (close - min low of the previous 96 candles) / ATR | 96 |
| 18 | hh_ll | (count of candles in the last 16 whose high exceeds the previous candle's high - count whose low is below the previous candle's low) / 16 | 17 |
| 19 | sr_above | distance to the bottom of the nearest round-49 hourly S/R channel above the close, in ATR, capped at 10 (10 when none; 0 when inside a channel) | hourly, 290 hours |
| 20 | sr_below | same below | hourly, 290 hours |
| 21 | body | (close - open) / ATR | 1 |
| 22 | wick_up | (high - max(open, close)) / ATR | 1 |
| 23 | wick_dn | (min(open, close) - low) / ATR | 1 |
| 24 | clv | (close - low) / (high - low) | 1 |
| 25 | gap | (open - previous close) / ATR | 1 |
| 26 | r1 | (close - close 1 candle back) / ATR | 1 |
| 27 | r4 | same, 4 candles back | 4 |
| 28 | r16 | same, 16 candles back | 16 |
| 29 | r96 | same, 96 candles back | 96 |
| 30 | h1_st_dir | Supertrend (10, 3) direction on completed 1-hour bars | recursive |
| 31 | h1_st_dist | (close - that line) / ATR | recursive |
| 32 | h4_trend | (4-hour close - SMA 50 of 4-hour closes) / 4-hour ATR 14 (RMA) | 50 x 4h |
| 33 | d1_trend | (daily close - SMA 50 of daily closes) / daily ATR 14 (RMA) | 50 days |
| 34 | d1_atr_pct | percentile rank of the daily ATR among the previous 60 days | 60 days |
| 35 | session | UTC hour of the candle's open: 0 = Asia (22-07), 1 = London (07-12), 2 = New York (12-17), 3 = late (17-22) | 0 |
| 36 | news | 1 inside a news window, else 0 | 0 |
| 37 | dow | weekday of the candle's open (0 = Monday) | 0 |

Missing values: a feature that is not yet defined (warm-up) makes the row
ineligible; none are filled. Features 1-5, 30 and 31 are recursive (RMA and the
Supertrend line carry state from the first candle); their effective memory is
under 90 days (RMA 14 weight after 90 days is below 1e-100), which the embargo
covers.

## 3. Outcomes (fixed before any result)

For a feature row at candle t (decision at its close), using candles t+1 ... t+h
only, with h in {4, 16, 64} (1 hour, 4 hours, 16 hours), in units of ATR at t:

| Code | Outcome |
|---|---|
| ret_h | (close_{t+h} - close_t) / ATR |
| mfe_h | (max high_{t+1..t+h} - close_t) / ATR (long side) |
| mae_h | (close_t - min low_{t+1..t+h}) / ATR (long side) |
| range_h | (max high - min low over t+1..t+h) / ATR |

For a short the favourable and adverse excursions swap (mfe short = mae long).

Two trade outcomes, both fixed now, with h = 16:

| Code | Trade |
|---|---|
| tl | long: market entry at the open of t+1 (plus slippage), stop 1.0 ATR below the entry, target 1.5 ATR above, else closed at the close of t+16 |
| ts | the mirror short |

Fills: if one candle reaches both stop and target, the stop counts (no finer data
before 2026). A candle that opens beyond the stop fills at its open. Costs from
`aurum.config.CostModel`: the full spread max($0.20, 0.8 bp of price) per round
trip (x3 in a news window, x2 at 21:00-23:00 UTC rollover), plus slippage of 2% of
the hourly ATR on the market entry, a stop and a time exit (none on a target).
Results in R (1 R = the 1.0 ATR stop distance). No financing (trades last 4 hours).

That is 12 path outcomes and 2 trade outcomes: 14 outcome series.

## 4. Splits, embargo, purging

| Role | Dates |
|---|---|
| Discovery | 2008-01-01 to 2014-12-31 |
| Validation | 2015-01-01 to 2020-12-31 |
| Touched out-of-sample | 2021-01-01 to 2026-11-27 (see section 0) |

Embargo: the first 90 calendar days of validation and of the touched period are
excluded (longest fixed lookback: 50 daily bars, about 72 calendar days).
Purging: rows whose outcome window (t+64 at most) crosses a split boundary are
dropped from the earlier split. Rows are never split randomly.

## 5. Statistics

**Single features (37 x 14 = 518 tests per split).** For each feature and
outcome: the Spearman correlation (ranks within the split), and as effect sizes
the difference between the top and bottom quintile means (quintile edges from
discovery), plus all five quintile means.

**Dependence.** Rows are grouped into blocks of 5 consecutive trading days. The
standard error of the correlation comes from the block sums of the product of
the standardised ranks (a cluster-robust, HAC-style estimate; the 5-day block is
longer than the longest outcome, 16 hours, and covers the multi-day persistence
of volatility). z = rho / SE. The effective sample size is
n x (iid variance / block variance), reported with the raw count.

**Combinations (10 pairs x 4 outcomes = 40 tests), fixed now.** Each is a linear
model of the outcome on the two features' ranks and their product, fitted on
discovery; tested on validation for the *incremental* out-of-sample R-squared of
the product over the two-feature model, by the block method above. The pairs:

| Pair | Why it was chosen (before results) |
|---|---|
| st_dist x atr_ratio | Supertrend stretch in quiet vs busy markets |
| st_age x compress | how old the trend is when the range tightens |
| st_slope x st_dist | a steep line with price far from it |
| st_flat x st_dist | the flat Supertrend steps in Bradley's chart |
| pos_256 x d1_trend | where price sits in its range against the daily trend |
| brk_up_dist x compress | a tight range just under the breakout level |
| body x pos_32 | a strong candle at the edge of the short range |
| h1_st_dir x st_dir | hourly and 15-minute Supertrend agreeing |
| expansion x r16 | a range expansion after a run |
| clv x swing_lo_dist | a close near the top of its candle just above a swing low |

Outcomes for pairs: ret_16, range_16, tl, ts.

**Regularised model (1 configuration grid).** A ridge regression of ret_16 on
all 37 features' ranks, nested chronologically: fitted on 2008-12, the penalty
(one of 0.1, 1, 10, 100, 1000) chosen on 2013-14, then frozen and scored on
validation by out-of-sample correlation and by the net R of trading tl when the
prediction is in its top 10% and ts in its bottom 10% (thresholds from 2013-14).
It is compared with the existing bot's trend context as a baseline: the sign of
d1_trend (long when positive, short when negative) on the same candles.

**Multiple testing.** The full search is 518 + 40 + 1 = 559 tests. Discovery:
Benjamini-Hochberg at q = 0.10 over all 559. The discovery shortlist goes to
validation frozen (sign and test), where it must pass Holm's family-wise
correction at 0.05 over the shortlist, with the same sign. Survivors are scored
once on the touched period, all results reported. A max-statistic comparison is
also made: the largest |z| over the 518 single tests in each split against the
distribution of the largest |z| over the null searches (section 6).

**Labels.** *Descriptive*: every feature (what it measures, its quintile
outcomes). *Predictive*: a test that passes validation (Holm, same sign).
*Potentially actionable*: a predictive single-feature test on tl or ts, or the
ridge model, whose favourable quintile (the top quintile if the sign is positive,
else the bottom; for ridge, the top and bottom 10% as traded) has a net mean R
above 0 on validation and on the touched period, after the costs in section 3.

## 6. Null models

The exact same features, outcomes and search are rerun on each surrogate.

| Null | Built how | Keeps | Destroys | Count |
|---|---|---|---|---|
| N1 circular shift (primary) | the outcome series is shifted against the features by a random whole number of trading weeks (at least 8), wrapping around within the split | every autocorrelation, volatility clustering and the full time-of-day and weekday pattern of both series | only the alignment of features with later outcomes | 200 |
| N2 moving-block days | whole trading days are resampled with replacement in blocks of 5 consecutive days and chained by their returns (each candle keeps its gap from the previous close and its shape); each sampled day keeps its own times of day and takes the date of the slot it fills; prices, features and outcomes rebuilt | intraday shape and seasonality, dependence within 5 days | dependence across blocks, long trends and regimes | 20 |
| N3 shuffled within day (diagnostic only) | rounds 52-53's surrogate: each day's candles in random order | each day's volatility and net move | all order within a day | 10 |

The primary comparison is the real search's best |z| against the distribution
of the best |z| across the N1 searches (and the N2 searches as a sensitivity
check). N2 keeps any pattern that lives within a day intact and so is
conservative for intraday effects; N3 destroys real dependence and so is
anti-conservative; both are reported with that caveat.

## 7. Leakage audit

The features are rebuilt from data truncated at 25 sampled candles (from the
start of 2009 onward), and the value at each truncation point is compared with
the full-data value for all 37 features. Any mismatch beyond 1e-9 (relative) is
reported and fails the audit. Outcome columns are checked to use only rows
after t by construction (asserted in code).

## 8. Outputs

All in `research/round54/`: the plan lock, the data-quality report, the leakage
audit, the full results table for every test and split (including failures),
the null distributions, the anatomy atlas (`ATLAS.md`), the search ledger
(`ledger.json`) and the shortlist (`shortlist.json`). Findings are labelled
descriptive (what the feature measures), predictive (association with a
specified outcome) or potentially actionable (survives costs on validation and
the touched period). No adjective such as "strong" or "clean" carries a numeric
meaning.

## 9. Forward-only shortlist

A hypothesis that passes validation and stays the same sign on the touched
period is written to `shortlist.json` with its frozen definition. It becomes
eligible for a new paper test on data after the freeze only; it is not added to
the live bot, shadow alerts, the nursery or the promotion workflow.

## Plan changes

1. 4 Dec 2026, before any test result was produced (the first run was stopped
   after the data-quality report, split counts and leakage audit, which passed):
   the null-search function now caches each split's feature ranks instead of
   recomputing them for every shift, so the 200 shift nulls finish in minutes
   rather than hours, and the 200 shifts run in parallel, each with its own
   seed (5401 + shift number) instead of one shared random stream. No formula,
   test, threshold or null definition changed. The plan lock was rewritten
   after this change.
