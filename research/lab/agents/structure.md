# Structure agent: results (8 Dec 2026)

Area: Lumn Desk market structure (BOS/CHoCH, strong/weak levels, premium/discount, order
blocks, displacement, higher-timeframe alignment) and confluence readings.

**Tests run: 278 (all through `harness.test`, agent "structure" in the ledger). Survivors: 0.**
`structure.py` holds the signal functions for reproducibility and an empty `CANDIDATES`.

## What was tried

| Family | Ideas | Tests | tf | Result |
|---|---|---|---|---|
| Failed break (fade a BOS/CHoCH that closes back through the broken level) | failed_break_6 | 13 | 4h | Negative on 13/13 in discovery; silver t -5 |
| Break retest (the inverse: enter with the break on the pull-back) | break_retest_6 | 13 | 4h | Negative after costs almost everywhere; gross about 0 |
| CHoCH back with the higher timeframe (pullback over) | choch_with_daily, choch_mtf_1h | 16 | 4h, 1h | Flat on 4h; 1h positive in discovery on FX, negative on 10/10 in validation |
| CHoCH follow (reversal, no filter) | choch_follow | 13 | 4h | Mixed. EURUSD validation t 3.07 but discovery negative, NAS100 validation t -3.2 |
| Order-block pullback with 4h and daily structure aligned | ob_pullback_daily | 6 | 4h | Flat to negative |
| Premium/discount in trend (buy discount <0.25 of range) | discount_trend_25 | 6 | 4h | Negative on 6/6 in both periods |
| Strong-level retest (buy the protected low holding) | strong_retest | 13 | 4h | Negative on most; the "strong" level does not protect |
| Strong-level pressure (the inverse) | strong_pressure | 13 | 4h | Flat |
| Displacement follow-through (any / with daily trend / high volatility / wide stop / 1h / 1h aligned with 4h and daily) | disp_any, disp_follow_trend, disp_highvol, disp_any_wide, disp_any_1h, disp_mtf_1h | 77 | 4h, 1h | The only family with positive gross R on most markets (+0.03 to +0.15 R), but too small to survive costs; no market reached validation t >= 2 with enough trades in both periods |
| Squeeze breakout (break after volatility compression) | compress_break | 6 | 4h | Flat |
| Liquidity sweep of the previous day's high/low in the trend direction | sweep_trend | 13 | 1h | Negative on 11/13; silver t -6 |
| Momentum exhaustion fade at the range extreme | exhaust_fade_1h | 5 | 1h | Negative |
| Trend run (BOS aligned with 4h and daily, strong-level stop, no target, breakeven at 1R) | bos_aligned_run, bos_mtf_crypto_1h | 15 | 4h, 1h | Flat; crypto positive but too few trades in discovery |
| Daily structure flip, followed on 4h | daily_flip | 13 | 4h | Too few trades, no consistent sign |
| Break sequence (2nd break after a CHoCH; fade or follow the 4th+ BOS) | second_break, late_break_fade, late_break_follow | 39 | 4h | Flat; fading late breaks loses (continuation, not exhaustion) |
| Session structure (BOS in the London 07-09 / NY 13-15 UTC open) | london_bos, ny_bos | 7 | 1h | Flat; SPX500 NY validation t 1.76 with discovery negative |
| Index drift, long-only (buy bearish breaks in a daily uptrend; buy bullish BOS with bullish daily structure) | dip_break_long, long_bos_daily | 12 | 1h, 4h | Not enough trades on 4h; 1h negative after costs |

Parameters were fixed up front (stops 1-3 ATR or the strong level clipped to 0.5-3 ATR,
targets 1-2R or time exit) and not swept; screens ran on 6-13 markets per idea.

## Survivors

None. Nothing met discovery n >= 150 with positive average R plus validation n >= 80,
positive average R and t >= 2.0.

## What the data says about structure

* Fading structure loses consistently: failed-break fades, sweep reversals, strong-level
  bounces, exhaustion fades and late-break fades are negative on most markets in both
  periods. Where structure carries any information it points to continuation, not reversal.
* Continuation (displacement, late breaks, CHoCH follow) is positive before costs on most
  markets, typically +0.03 to +0.15 R per trade. That is smaller than the round-trip spread
  in R on 1h for most markets and only roughly break-even on 4h.
* Costs dominate silver and crypto: silver costs about 0.2 R per trade on 4h and about 0.27 R
  on 1h at these stop sizes. Crypto discovery has too little history (2017-2018) for 150
  trades on 4h.
* Neither the higher-timeframe alignment filters (htf_dir, h4_dir, d_dir, trend) nor the
  premium/discount and order-block zones lifted any entry above costs. This agrees with the
  earlier finding that the desk's 0-7 grade does not predict results.

## Caveats

* Near-misses are not candidates: EURUSD choch_follow (validation +0.31 R, t 3.07, discovery
  -0.07 R) and US30 disp_highvol (validation t 2.54 on 49 trades, discovery -0.32 R) look like
  noise from the number of tests. Roughly 1-2% of null tests would pass by luck, so about 3-5
  false survivors would be expected across 278 tests; finding none fits "no edge here".
* The inverse ideas (break_retest, strong_pressure, late_break_follow) were picked after seeing
  their counterparts' results in both periods, so their validation numbers are not clean.
  None of them passed anyway.
* 122 tests of the 400 budget were left unused on purpose: the remaining ideas would have been
  parameter variations on families that are flat before costs, which only adds false positives.
