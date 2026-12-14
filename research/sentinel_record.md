# The Sentinel's live record

Updated 14 Dec 2026 14:09 UTC by `sentinel_log.py`. Rules and the review are fixed in `research/SENTINEL.md`. 79 observations settled. Unproven: nothing here changes the alerts.

| Variant | Reads | Won | Average R | Total R |
|---|---|---|---|---|
| v1_pullback | 0 | 0 | – | – |
| v2_pullback_choch | 0 | 0 | – | – |
| v3_retest | 0 | 0 | – | – |
| v4_hourly_agrees | 0 | 0 | – | – |
| v5_no_level | 7 | 2 | -0.170 | -1.19 |

## Costs (4 days)

Minute-to-minute moves in gold's spot price, and the bid-ask spread on Swissquote's public feed (from 3 Dec 2026; minutes on the gold-api fallback have no spread).

| When (UTC hour) | Minutes | Average jump | Largest | Average spread | Widest |
|---|---|---|---|---|---|
| h00 | 60 | $1.07 | $3.83 | $0.50 | $0.50 |
| h01 | 60 | $2.02 | $6.27 | $0.51 | $0.64 |
| h02 | 60 | $1.37 | $4.37 | $0.50 | $0.50 |
| h03 | 60 | $1.34 | $5.33 | $0.50 | $0.50 |
| h04 | 60 | $0.82 | $3.48 | $0.50 | $0.50 |
| h05 | 60 | $1.51 | $7.80 | $0.50 | $0.50 |
| h06 | 60 | $1.09 | $4.30 | $0.50 | $0.50 |
| h07 | 60 | $1.23 | $5.04 | $0.50 | $0.50 |
| h08 | 60 | $1.11 | $3.43 | $0.50 | $0.50 |
| h09 | 110 | $1.05 | $3.72 | $0.51 | $0.64 |
| h10 | 120 | $0.86 | $3.50 | $0.51 | $0.64 |
| h11 | 120 | $0.80 | $2.83 | $0.50 | $0.50 |
| h12 | 120 | $0.90 | $3.43 | $0.50 | $0.50 |
| h13 | 153 | $2.68 | $41.23 | $0.52 | $2.87 |
| h14 | 180 | $2.16 | $10.30 | $0.50 | $0.50 |
| h15 | 128 | $2.11 | $9.43 | $0.51 | $0.64 |
| h16 | 120 | $1.38 | $6.50 | $0.50 | $0.50 |
| h17 | 120 | $0.98 | $5.02 | $0.50 | $0.50 |
| h18 | 120 | $0.91 | $3.48 | $0.50 | $0.50 |
| h19 | 120 | $0.95 | $3.72 | $0.50 | $0.50 |
| h20 | 120 | $0.95 | $3.93 | $0.51 | $0.64 |
| h21 | 120 | $0.58 | $2.64 | $0.51 | $0.64 |
| h22 | 30 | $0.00 | $0.00 | $0.50 | $0.50 |
| h23 | 108 | $0.93 | $4.03 | $0.51 | $0.64 |
| news | 20 | $5.59 | $41.23 | $0.62 | $2.87 |

## Level crossings (191)

How far past a level the first minute beyond it landed: an upper bound on a stop order's slippage.

| Level | Crossings | Median overshoot | 90th percentile | Near news |
|---|---|---|---|---|
| channel | 59 | $0.63 | $2.13 | 4 |
| day | 35 | $0.61 | $1.75 | 2 |
| fvg | 55 | $0.98 | $3.29 | 6 |
| structure | 42 | $0.69 | $1.81 | 0 |

## Round 47's add at TP1, followed live

On each live gold trend trade that reaches TP1, a shadow add of half the position (stop at entry, target 3R). Backtest: +0.030R a trade on 2008-26, p 0.077, a near miss.

No adds settled yet.

Review at 50 closed V1 reads (50 to go).
