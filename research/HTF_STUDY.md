# Round 55: the feature study on 4-hour and daily gold (plan, frozen 4 Dec 2026)

Round 54 found that on 15-minute gold the indicators measure volatility well but
carry almost no information about direction, and that costs are 18% of a
15-minute candle against 2% of a daily one. Bradley agreed to run the same study
on the timeframes where costs leave room and the bot's working edges live. This
plan follows round 54's (`FEATURE_STUDY.md`) and Bradley's specification; only
what differs is set out in full. It is frozen with file hashes in
`research/round55/plan_lock.json` and committed before any feature is joined to
an outcome. Exploratory: nothing reaches the live bot, the shadow alerts, the
nursery or the promotion workflow, and no strategy is tuned.

## 0. What was already seen

Rounds 1-54 used this gold history. The hourly trend, 4-hour trigger and daily
inside-day strategies were found on it, and 2004-07 served as a sealed check in
several rounds. While testing the code before the freeze, the distribution of
the long and short trade results on 2009-12 (no feature involved) was printed
once to check the simulator. No period is virgin: the "touched" period below is reported as
exploratory, and the only confirmatory step allowed is a forward-only paper test.

## 1. Data

| Item | Value |
|---|---|
| Source | hourly gold: `xauusd_h1_2003_2007.csv.gz`, `xauusd_h1_2008_2015.csv`, `xauusd_h1.csv` (May 2003 to 13 Nov 2026), extended with complete hours built from the 15-minute files to 27 Nov 2026, as `aurum.data.extend_h1_with_m15` does |
| Decision timeframes | 4-hour and daily bars from the hourly bars with `aurum.data.resample` (17:00 New York close) |
| Context timeframe | weekly bars: daily bars grouped by the ISO week of their close |
| Intrabar path | the hourly bars inside each 4-hour or daily bar (finer data, used for trade fills) |
| Quality rules | round 54's seven rules, applied to the hourly bars and reported (malformed, duplicates, weekend, flat, frozen runs of 4+, spikes over 20 ATR, gaps, a gap here being a step over 60 minutes outside the weekend); a 4-hour bin with fewer than 2 hours and a daily bin with fewer than 6 are dropped by Aurum's resample and counted |

## 2. Features (35, computed on each decision timeframe's own bars)

ATR = RMA 14 of the timeframe's true range. "Higher timeframe" (HTF) is daily
for 4-hour decisions and weekly for daily decisions; its values come from its
last completed bar only.

| # | Name | Formula |
|---|---|---|
| 1-5 | st_dir, st_dist, st_slope, st_age, st_flat | Supertrend (10, 3) as round 54 (slope over 4 bars) |
| 6 | atr_bps | ATR / close x 10,000 |
| 7 | atr_pct | percentile of ATR among the previous 120 bars |
| 8 | atr_ratio | ATR 14 / ATR 100 |
| 9 | compress | (max high - min low of the last 10 bars) / ATR |
| 10 | compress_age | ln(1 + consecutive bars with ATR 14 < ATR 100) |
| 11 | expansion | true range / previous bar's ATR |
| 12 | pos_20 | close's position in the last 20 bars' range (0-1) |
| 13 | pos_120 | same over 120 bars |
| 14-15 | swing_hi_dist, swing_lo_dist | distance to the last confirmed swing high / low (3 bars each side, known 3 bars later), in ATR |
| 16-17 | brk_up_dist, brk_dn_dist | distance to the highest high / lowest low of the previous 20 bars, in ATR |
| 18 | hh_ll | (higher highs - lower lows) over the last 10 bars / 10 |
| 19-20 | sr_above, sr_below | distance to the nearest round-49 S/R channel (v2, built on this timeframe's bars) above / below, in ATR, capped at 10 |
| 21-25 | body, wick_up, wick_dn, clv, gap | as round 54 |
| 26-29 | r1, r5, r20, r60 | (close - close k bars back) / ATR |
| 30 | ma50_dist | (close - SMA 50) / ATR |
| 31 | ma50_slope | (SMA 50 - SMA 50 ten bars back) / ATR |
| 32 | htf_st_dir | Supertrend (10, 3) direction on the higher timeframe |
| 33 | htf_trend | (HTF close - HTF SMA 20) / HTF ATR 14 |
| 34 | news | 1 if a FOMC, CPI or NFP window (`aurum.data.event_windows`) overlaps the bar |
| 35 | slot | daily: weekday of the close (0 = Monday); 4-hour: the bar's position in its trading day (0-5) |

Longest fixed lookback: 120 bars (120 trading days for daily decisions, about
170 calendar days). Warm-up: the first 150 bars of each timeframe; rows with a
missing feature are excluded and counted.

## 3. Outcomes (14 per timeframe)

Horizons h: 4-hour decisions 6, 30 and 60 bars (about 1, 5 and 10 days); daily
decisions 1, 5 and 20 bars. For each h: ret_h, mfe_h, mae_h and range_h in ATR at
t, from bars t+1 ... t+h only (as round 54). A row is dropped from an outcome if
the window contains a step between bars over 4 calendar days.

Trades (tl long, ts short), fixed: entry at the open of the first hourly bar after
the decision bar's close, plus slippage; stop 1.0 ATR from the entry, target 1.5
ATR; otherwise closed at the close of the 30th 4-hour bar or the 5th daily bar.
Stop and target are checked on the **hourly bars** of that path, in order; if one
hourly bar reaches both, the stop counts. A bar that opens beyond the stop fills
at its open. Costs: `aurum.config.CostModel` (spread per round trip, x3 in news
windows, x2 at rollover; slippage 2% of the hourly ATR on entry, stop and time
exit), plus **financing of 3% a year of the entry price for each calendar day
held, charged on both longs and shorts** (a conservative flat rate; real gold
swaps vary in size and sign). Results in R (1 R = 1.0 ATR).

## 4. Splits, embargo, purging

| Role | Dates |
|---|---|
| Discovery | 2003-05 to 2012-12-31 |
| Validation | 2013-01-01 to 2019-12-31 |
| Touched out-of-sample | 2020-01-01 to 2026-11-27 |

Embargo: the first 180 calendar days of validation and of the touched period are
excluded (longest lookback about 170 days). Purging: rows whose outcome window or
trade crosses a boundary are dropped from the earlier split.

## 5. Statistics

As round 54, per timeframe: Spearman rho, quintile means (edges from discovery),
top-minus-bottom quintile; standard errors from blocks of **25 consecutive
trading days** (longer than the longest outcome, 20 days); effective sample size
reported.

Pairs, fitted on discovery and tested on validation for incremental
out-of-sample R-squared (outcomes ret at the middle horizon, range at the middle
horizon, tl, ts):

| Pair | Why (fixed before results) |
|---|---|
| st_dist x atr_ratio | Supertrend stretch in quiet vs busy markets |
| st_age x compress | trend age as the range tightens |
| st_slope x st_dist | a steep line with price far from it |
| st_flat x st_dist | flat Supertrend steps |
| pos_120 x htf_trend | position in the long range against the higher-timeframe trend |
| brk_up_dist x compress | a tight range under the 20-bar high |
| body x pos_20 | a strong candle at the edge of the range |
| htf_st_dir x st_dir | the two Supertrends agreeing |
| expansion x r20 | a range expansion after a run |
| clv x swing_lo_dist | a strong close just above a swing low |

Ridge model per timeframe on ret at the middle horizon (5 days), all 35 feature
ranks: fitted on discovery up to 2010, penalty (0.1, 1, 10, 100, 1000) chosen on
2011-12, frozen, scored on validation and the touched period (correlation, and
the net R of tl for the top 10% and ts for the bottom 10% of predictions), against
the baseline of trading with htf_trend's sign.

Search: per timeframe 35 x 14 = 490 single tests, 40 pair tests and 1 model:
531; both timeframes **1,062 tests**. Discovery: Benjamini-Hochberg at q = 0.10
over all 1,062. Validation: Holm at 0.05 over the frozen shortlist, same sign.
Touched period: once, all reported. Labels as round 54 (descriptive, predictive,
potentially actionable: favourable quintile net R above 0 on validation and the
touched period for tl or ts).

## 6. Null models (per timeframe, same search each time)

| Null | Built how | Count |
|---|---|---|
| N1 circular shift (primary) | outcomes shifted against features by a random whole number of weeks (at least 8), wrapping within the split | 200 |
| N2 moving-block days | trading days of hourly bars resampled in blocks of 25 consecutive days, chained by returns, each day keeping its times and taking its slot's date; all bars, features and outcomes rebuilt | 20 |
| N3 shuffled within month (diagnostic) | the trading days of each calendar month put in random order | 10 |

The real search's largest |z| (over the 490 single tests, per split and
timeframe) is compared with the distribution of the largest |z| across each null.

## 7. Leakage audit

Features rebuilt from hourly data truncated at 25 sampled points (from 2005 on)
must equal the full-data values (relative tolerance 1e-9) for every feature on
both timeframes; outcomes recomputed from bars after t on a sample.

## 8. Outputs

`research/round55/`: plan lock, `REPORT.md` (data quality, audit, results,
nulls, limitations), `ATLAS.md`, `summary.json` (ledger), `singles.csv.gz`,
`pairs.csv`, `shortlist.json` (forward-only).

## Plan changes

None yet.
