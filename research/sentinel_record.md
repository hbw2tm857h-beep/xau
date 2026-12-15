# The Sentinel's live record

Updated 15 Dec 2026 12:01 UTC by `sentinel_log.py`. Rules and the review are fixed in `research/SENTINEL.md`. 101 observations settled. Unproven: nothing here changes the alerts.

| Variant | Reads | Won | Average R | Total R |
|---|---|---|---|---|
| v1_pullback | 0 | 0 | – | – |
| v2_pullback_choch | 0 | 0 | – | – |
| v3_retest | 0 | 0 | – | – |
| v4_hourly_agrees | 0 | 0 | – | – |
| v5_no_level | 7 | 2 | -0.170 | -1.19 |

## Costs (5 days)

Minute-to-minute moves in gold's spot price, and the bid-ask spread on Swissquote's public feed (from 3 Dec 2026; minutes on the gold-api fallback have no spread).

| When (UTC hour) | Minutes | Average jump | Largest | Average spread | Widest |
|---|---|---|---|---|---|
| h00 | 120 | $1.18 | $4.52 | $0.50 | $0.50 |
| h01 | 120 | $1.80 | $6.27 | $0.51 | $0.64 |
| h02 | 120 | $1.27 | $4.37 | $0.50 | $0.50 |
| h03 | 120 | $1.12 | $5.33 | $0.50 | $0.50 |
| h04 | 120 | $0.75 | $3.48 | $0.50 | $0.50 |
| h05 | 120 | $1.44 | $7.80 | $0.50 | $0.50 |
| h06 | 120 | $1.03 | $4.30 | $0.50 | $0.50 |
| h07 | 120 | $1.17 | $5.04 | $0.50 | $0.50 |
| h08 | 120 | $1.21 | $3.71 | $0.50 | $0.50 |
| h09 | 170 | $0.91 | $3.72 | $0.50 | $0.64 |
| h10 | 180 | $0.94 | $4.23 | $0.50 | $0.64 |
| h11 | 180 | $0.79 | $3.28 | $0.50 | $0.50 |
| h12 | 180 | $0.99 | $3.86 | $0.50 | $0.50 |
| h13 | 213 | $2.38 | $41.23 | $0.52 | $2.87 |
| h14 | 240 | $1.98 | $10.30 | $0.50 | $0.50 |
| h15 | 188 | $1.87 | $9.43 | $0.50 | $0.64 |
| h16 | 180 | $1.23 | $6.50 | $0.50 | $0.50 |
| h17 | 180 | $0.99 | $5.02 | $0.50 | $0.50 |
| h18 | 180 | $0.86 | $3.48 | $0.50 | $0.50 |
| h19 | 180 | $0.84 | $3.72 | $0.50 | $0.50 |
| h20 | 180 | $0.89 | $3.93 | $0.50 | $0.64 |
| h21 | 144 | $0.59 | $2.64 | $0.50 | $0.64 |
| h22 | 30 | $0.00 | $0.00 | $0.50 | $0.50 |
| h23 | 108 | $0.93 | $4.03 | $0.51 | $0.64 |
| news | 20 | $5.59 | $41.23 | $0.62 | $2.87 |

## Level crossings (225)

How far past a level the first minute beyond it landed: an upper bound on a stop order's slippage.

| Level | Crossings | Median overshoot | 90th percentile | Near news |
|---|---|---|---|---|
| channel | 76 | $0.83 | $2.48 | 4 |
| day | 35 | $0.61 | $1.75 | 2 |
| fvg | 72 | $0.86 | $2.94 | 6 |
| structure | 42 | $0.69 | $1.81 | 0 |

## Round 47's add at TP1, followed live

On each live gold trend trade that reaches TP1, a shadow add of half the position (stop at entry, target 3R). Backtest: +0.030R a trade on 2008-26, p 0.077, a near miss.

No adds settled yet.

Review at 50 closed V1 reads (50 to go).
