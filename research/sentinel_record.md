# The Sentinel's live record

Updated 21 Dec 2026 10:38 UTC by `sentinel_log.py`. Rules and the review are fixed in `research/SENTINEL.md`. 246 observations settled. Unproven: nothing here changes the alerts.

| Variant | Reads | Won | Average R | Total R |
|---|---|---|---|---|
| v1_pullback | 1 | 0 | -1.019 | -1.02 |
| v2_pullback_choch | 0 | 0 | – | – |
| v3_retest | 1 | 0 | -1.019 | -1.02 |
| v4_hourly_agrees | 0 | 0 | – | – |
| v5_no_level | 18 | 6 | -0.003 | -0.06 |

## Costs (10 days)

Minute-to-minute moves in gold's spot price, and the bid-ask spread on Swissquote's public feed (from 3 Dec 2026; minutes on the gold-api fallback have no spread).

| When (UTC hour) | Minutes | Average jump | Largest | Average spread | Widest |
|---|---|---|---|---|---|
| h00 | 275 | $1.10 | $4.52 | $0.50 | $0.64 |
| h01 | 360 | $1.56 | $7.68 | $0.51 | $0.64 |
| h02 | 360 | $1.32 | $6.41 | $0.50 | $0.50 |
| h03 | 360 | $0.95 | $5.33 | $0.50 | $0.50 |
| h04 | 360 | $0.70 | $4.00 | $0.50 | $0.64 |
| h05 | 360 | $1.11 | $7.80 | $0.50 | $0.50 |
| h06 | 359 | $0.85 | $4.30 | $0.50 | $0.64 |
| h07 | 360 | $0.95 | $5.04 | $0.50 | $0.64 |
| h08 | 360 | $1.00 | $3.80 | $0.50 | $0.64 |
| h09 | 410 | $0.94 | $11.17 | $0.50 | $0.64 |
| h10 | 420 | $0.86 | $4.23 | $0.50 | $0.64 |
| h11 | 420 | $0.74 | $4.24 | $0.50 | $0.64 |
| h12 | 420 | $0.92 | $4.58 | $0.50 | $0.64 |
| h13 | 453 | $2.01 | $41.23 | $0.51 | $2.87 |
| h14 | 435 | $1.77 | $10.30 | $0.50 | $0.50 |
| h15 | 312 | $1.68 | $9.43 | $0.50 | $0.64 |
| h16 | 300 | $1.19 | $6.50 | $0.51 | $0.64 |
| h17 | 253 | $0.96 | $5.02 | $0.50 | $0.50 |
| h18 | 240 | $0.88 | $3.48 | $0.50 | $0.50 |
| h19 | 240 | $0.87 | $3.72 | $0.50 | $0.50 |
| h20 | 240 | $0.90 | $3.97 | $0.50 | $0.64 |
| h21 | 157 | $0.61 | $2.70 | $0.50 | $0.64 |
| h22 | 30 | $0.00 | $0.00 | $0.50 | $0.50 |
| h23 | 162 | $0.88 | $4.03 | $0.50 | $0.64 |
| news | 60 | $3.37 | $41.23 | $0.54 | $2.87 |

## Level crossings (571)

How far past a level the first minute beyond it landed: an upper bound on a stop order's slippage.

| Level | Crossings | Median overshoot | 90th percentile | Near news |
|---|---|---|---|---|
| channel | 222 | $0.76 | $2.29 | 7 |
| day | 72 | $0.51 | $1.70 | 2 |
| fvg | 164 | $0.88 | $2.55 | 6 |
| structure | 106 | $0.92 | $2.54 | 2 |
| trade_entry | 5 | $1.05 | $1.23 | 0 |
| trade_target | 2 | $7.12 | $3.23 | 1 |

## Round 47's add at TP1, followed live

On each live gold trend trade that reaches TP1, a shadow add of half the position (stop at entry, target 3R). Backtest: +0.030R a trade on 2008-26, p 0.077, a near miss.

2 adds, 0 won, -1.02R in all, -0.508R an add.

Review at 50 closed V1 reads (49 to go).
