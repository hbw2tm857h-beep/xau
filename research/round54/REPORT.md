# Round 54 report: price-action feature study on 15-minute gold

Plan: `research/FEATURE_STUDY.md`, frozen in `plan_lock.json` (commits 5fdca3d, then
68c7e81 after plan change 1, made before any test result existed). Code:
`research/round54_feature_study.py`. Every number below is in `summary.json`,
`singles.csv.gz` (all 518 single tests in all three splits) and `pairs.csv` (all 40
pair tests).

## What was run

| Item | Count |
|---|---|
| Market, timeframe | XAUUSD, 15-minute (one market, one timeframe) |
| Features | 37 (section 2 of the plan) |
| Outcomes | 14: return, favourable excursion, adverse excursion and range at 1, 4 and 16 hours; a long and a short trade (1 ATR stop, 1.5 ATR target, 4 hours, Aurum's costs) |
| Single tests | 518 per split (37 x 14) |
| Pair tests | 40 (10 pre-chosen pairs x 4 outcomes) |
| Model | 1 ridge regression, 5 penalties tried on 2013-14 only |
| Family for correction | 559 tests (BH at q = 0.10 on discovery; Holm at 0.05 on validation) |
| Null searches | 200 circular shifts (N1), 20 moving-block day resamples (N2), 10 within-day shuffles (N3) |
| Follow-up analyses | the effect-size readout in this report (quintile means of tests already in the results table); nothing new was tested |

## Data quality and leakage

| Check | Result |
|---|---|
| Raw candles | 554,329 |
| Malformed / duplicate stamps | 0 / 0 |
| Weekend candles excluded | 81,984 |
| Flat candles excluded | 20,035 |
| Frozen runs (4+ identical candles) | 1 run, 6 candles excluded |
| Spikes (true range over 20 ATR) | 9 excluded |
| Gaps over 15 minutes / over 2 hours (outside the weekend) | 2,950 / 141 (counted; outcome windows across a 2-hour gap dropped) |
| Eligible candles | 452,295 (2008-01-01 to 2026-11-27 19:30) |
| Rows per split after warm-up, embargo and purge | discovery 163,789; validation 135,859; touched 133,882 |
| Leakage audit: features rebuilt from truncated data at 25 cut points | 0 mismatches in 925 checks |
| Leakage audit: outcomes recomputed from rows t+1..t+h | 0 mismatches in 5,570 checks |

## Results

**Discovery:** 353 of 559 tests passed Benjamini-Hochberg at q = 0.10.
**Validation:** 162 passed Holm at 0.05 with the same sign. **Touched period:** all 162
kept their sign. **Potentially actionable: 0.**

What the 162 are, by outcome: 122 are about the *size* of the next move (range,
favourable and adverse excursion), 28 are the long or short trade and 12 are direction
(10 at 1 hour, 2 at 4 hours). One of the 162 is a pair; the rest are single features.

1. **Volatility is predictable; that is the bulk of the survivors.** The ATR
   percentile, ATR against its 200-candle average, the session and news windows
   predict how far price will travel in the next 1-16 hours (for example ATR
   percentile against the 4-hour range: rho -0.35 on 2015-20, -0.35 on 2021-26;
   relative to today's ATR, quiet markets travel further and busy ones less, the
   usual reversion of volatility). This is descriptive and well known; it says
   nothing about direction.
2. **The trade outcomes are a cost effect, not direction.** The same feature
   predicts both the long and the short trade with the same sign (atr_bps: rho
   +0.43 on longs, +0.41 on shorts). When ATR is large relative to price, the
   fixed spread is a smaller share of the 1 ATR stop, so both trades lose less.
   Every quintile of every feature loses money on both trades after costs, in
   both later periods: the best is -0.09R.
3. **Direction: a small one-hour reversal.** A strong up candle (large body, close
   near its high) is followed by a slightly weaker next hour, and the reverse for
   a strong down candle: rho -0.03 on 2015-20 and -0.02 on 2021-26 (z -13.7 and
   -7.2, block-robust). The difference between the top and bottom quintiles is
   about 0.03 ATR, against costs of about 0.2 ATR for a round trip. It is real in
   the statistical sense and far too small to trade. Supertrend distance shows the
   same tiny reversal (rho -0.02).
4. **Pairs add almost nothing.** 1 of the 40 pre-chosen pairs improved
   out-of-sample prediction over its two features and survived: candle body with
   position in the 8-hour range, for the size of the next 4 hours' range. None
   relates to direction.
5. **The ridge model failed.** It did not pass discovery (q 0.38). On 2015-20 its
   correlation with the 4-hour move was +0.017 (z 1.6) and trading its top and
   bottom 10% lost 0.25R a trade; the bot-style baseline (trade with the daily
   trend) lost 0.25R a trade on the same candles. On 2021-26: -0.20R against
   -0.14R.

## Null models

| Split | Real largest abs z | N1 (shift) 95th percentile | N2 (block days) largest | N3 (shuffle) largest |
|---|---|---|---|---|
| Discovery | 72.6 | 39.1 | 71.1 | 37.9 |
| Validation | 62.3 | 36.9 | 69.5 | 42.3 |

The real search beats every N1 and N3 search, but not N2: on validation and the
touched period N2's best search was as large as or larger than the real one. N2
keeps each day intact and therefore keeps volatility clustering and the
time-of-day pattern, which is what the largest statistics measure (volatility,
not direction). The largest statistic on direction outcomes alone was 17.3, 13.7
and 8.0 in the three splits; a direction-only null comparison was not part of the
plan and is not claimed.

## Anatomy atlas

`ATLAS.md` lists, for six outcomes (4-hour direction, range, favourable and
adverse excursion, the long and the short trade), every feature's quintile means
on 2015-20 with rho and z, sorted by the size of z.

## Shortlist

`shortlist.json` holds the 162 tests that passed validation and kept their sign,
as the frozen rule defines. None is potentially actionable. They are eligible for
a forward-only paper test of whether the associations persist on data after
4 Dec 2026, not for trading. Nothing was added to the live bot, the shadow
alerts, the nursery or the promotion workflow, and no existing strategy was
tuned.

## Limitations

* **The out-of-sample periods were not virgin.** Rounds 42-53 used the same data;
  rounds 52 and 53 looked at 2021-26 with overlapping features. 2021-26 is
  reported as touched and is not confirmatory.
* **One feed, one market, one timeframe.** Prices are treated as mid; the real
  broker's spread was about $0.50 when the Sentinel measured it, above Aurum's
  model ($0.20-0.30 at these prices), so costs here may be too low.
* **No intrabar order.** Without finer data before 2026, a candle reaching stop
  and target counts as a stop, which biases the trade outcomes down slightly.
* **Nulls.** N1 keeps everything but the alignment, so it is the right null for
  "does the feature carry information", but its shifts are by whole weeks within
  a split and can align similar regimes. N2 destroys dependence across 5-day
  blocks and is conservative for intraday effects. N3 is anti-conservative.
  Results are sensitive to the choice: the real search beats N1 and N3, not N2.
* **Recursive features** (Supertrend, RMA ATR) carry state from the first candle;
  the 90-day embargo covers their effective memory but not, in principle, all of it.
* **Selection bias remains** from earlier rounds that shaped which features were
  chosen here (Supertrend, structure and candle shape were picked because
  Bradley uses them).
* **What this cannot establish:** that any feature causes a move, that the
  one-hour reversal would survive a real broker's costs (it would not on these
  numbers), or anything about other markets or timeframes.
