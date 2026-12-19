# The Sentinel's live record

Updated 19 Dec 2026 21:20 UTC by `sentinel_log.py`. Rules and the review are fixed in `research/SENTINEL.md`. 213 observations settled. Unproven: nothing here changes the alerts.

| Variant | Reads | Won | Average R | Total R |
|---|---|---|---|---|
| v1_pullback | 1 | 0 | -1.019 | -1.02 |
| v2_pullback_choch | 0 | 0 | – | – |
| v3_retest | 1 | 0 | -1.019 | -1.02 |
| v4_hourly_agrees | 0 | 0 | – | – |
| v5_no_level | 17 | 6 | +0.056 | +0.96 |

## Costs (8 days)

Minute-to-minute moves in gold's spot price, and the bid-ask spread on Swissquote's public feed (from 3 Dec 2026; minutes on the gold-api fallback have no spread).

| When (UTC hour) | Minutes | Average jump | Largest | Average spread | Widest |
|---|---|---|---|---|---|
| h00 | 241 | $1.13 | $4.52 | $0.50 | $0.64 |
| h01 | 300 | $1.61 | $7.68 | $0.50 | $0.64 |
| h02 | 300 | $1.33 | $6.41 | $0.50 | $0.50 |
| h03 | 300 | $1.04 | $5.33 | $0.50 | $0.50 |
| h04 | 300 | $0.71 | $3.48 | $0.50 | $0.64 |
| h05 | 300 | $1.17 | $7.80 | $0.50 | $0.50 |
| h06 | 299 | $0.89 | $4.30 | $0.50 | $0.64 |
| h07 | 300 | $0.99 | $5.04 | $0.50 | $0.64 |
| h08 | 300 | $1.03 | $3.80 | $0.50 | $0.64 |
| h09 | 350 | $0.92 | $11.17 | $0.50 | $0.64 |
| h10 | 360 | $0.89 | $4.23 | $0.50 | $0.64 |
| h11 | 360 | $0.76 | $4.24 | $0.50 | $0.64 |
| h12 | 360 | $0.94 | $4.58 | $0.50 | $0.64 |
| h13 | 393 | $2.09 | $41.23 | $0.51 | $2.87 |
| h14 | 375 | $1.80 | $10.30 | $0.50 | $0.50 |
| h15 | 252 | $1.78 | $9.43 | $0.50 | $0.64 |
| h16 | 240 | $1.19 | $6.50 | $0.50 | $0.64 |
| h17 | 240 | $0.98 | $5.02 | $0.50 | $0.50 |
| h18 | 240 | $0.88 | $3.48 | $0.50 | $0.50 |
| h19 | 240 | $0.87 | $3.72 | $0.50 | $0.50 |
| h20 | 240 | $0.90 | $3.97 | $0.50 | $0.64 |
| h21 | 157 | $0.61 | $2.70 | $0.50 | $0.64 |
| h22 | 30 | $0.00 | $0.00 | $0.50 | $0.50 |
| h23 | 108 | $0.93 | $4.03 | $0.51 | $0.64 |
| news | 60 | $3.37 | $41.23 | $0.54 | $2.87 |

## Level crossings (522)

How far past a level the first minute beyond it landed: an upper bound on a stop order's slippage.

| Level | Crossings | Median overshoot | 90th percentile | Near news |
|---|---|---|---|---|
| channel | 195 | $0.76 | $2.33 | 7 |
| day | 72 | $0.51 | $1.70 | 2 |
| fvg | 144 | $0.88 | $2.60 | 6 |
| structure | 104 | $0.92 | $2.54 | 2 |
| trade_entry | 5 | $1.05 | $1.23 | 0 |
| trade_target | 2 | $7.12 | $3.23 | 1 |

## Round 47's add at TP1, followed live

On each live gold trend trade that reaches TP1, a shadow add of half the position (stop at entry, target 3R). Backtest: +0.030R a trade on 2008-26, p 0.077, a near miss.

2 adds, 0 won, -1.02R in all, -0.508R an add.

Review at 50 closed V1 reads (49 to go).
