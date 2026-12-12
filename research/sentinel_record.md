# The Sentinel's live record

Updated 12 Dec 2026 14:50 UTC by `sentinel_log.py`. Rules and the review are fixed in `research/SENTINEL.md`. 64 observations settled. Unproven: nothing here changes the alerts.

| Variant | Reads | Won | Average R | Total R |
|---|---|---|---|---|
| v1_pullback | 0 | 0 | – | – |
| v2_pullback_choch | 0 | 0 | – | – |
| v3_retest | 0 | 0 | – | – |
| v4_hourly_agrees | 0 | 0 | – | – |
| v5_no_level | 5 | 1 | -0.430 | -2.15 |

## Costs (2 days)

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
| h09 | 60 | $0.80 | $2.69 | $0.50 | $0.50 |
| h10 | 60 | $0.78 | $2.93 | $0.50 | $0.50 |
| h11 | 60 | $0.71 | $2.64 | $0.50 | $0.50 |
| h12 | 60 | $0.79 | $2.48 | $0.50 | $0.50 |
| h13 | 93 | $3.49 | $41.23 | $0.54 | $2.87 |
| h14 | 120 | $2.39 | $10.30 | $0.50 | $0.50 |
| h15 | 68 | $2.38 | $7.40 | $0.50 | $0.50 |
| h16 | 60 | $1.33 | $6.50 | $0.50 | $0.50 |
| h17 | 60 | $0.82 | $3.02 | $0.50 | $0.50 |
| h18 | 60 | $1.09 | $3.48 | $0.50 | $0.50 |
| h19 | 60 | $1.06 | $3.72 | $0.50 | $0.50 |
| h20 | 60 | $1.09 | $3.93 | $0.51 | $0.64 |
| h21 | 60 | $0.60 | $2.64 | $0.51 | $0.64 |
| h22 | 15 | $0.00 | $0.00 | $0.50 | $0.50 |
| h23 | 54 | $0.78 | $4.03 | $0.51 | $0.64 |
| news | 20 | $5.59 | $41.23 | $0.62 | $2.87 |

## Level crossings (138)

How far past a level the first minute beyond it landed: an upper bound on a stop order's slippage.

| Level | Crossings | Median overshoot | 90th percentile | Near news |
|---|---|---|---|---|
| channel | 44 | $0.61 | $2.03 | 4 |
| day | 26 | $0.59 | $1.72 | 2 |
| fvg | 38 | $0.99 | $3.64 | 6 |
| structure | 30 | $0.59 | $1.81 | 0 |

## Round 47's add at TP1, followed live

On each live gold trend trade that reaches TP1, a shadow add of half the position (stop at entry, target 3R). Backtest: +0.030R a trade on 2008-26, p 0.077, a near miss.

No adds settled yet.

Review at 50 closed V1 reads (50 to go).
