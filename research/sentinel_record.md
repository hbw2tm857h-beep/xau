# The Sentinel's live record

Updated 16 Dec 2026 17:16 UTC by `sentinel_log.py`. Rules and the review are fixed in `research/SENTINEL.md`. 151 observations settled. Unproven: nothing here changes the alerts.

| Variant | Reads | Won | Average R | Total R |
|---|---|---|---|---|
| v1_pullback | 0 | 0 | – | – |
| v2_pullback_choch | 0 | 0 | – | – |
| v3_retest | 0 | 0 | – | – |
| v4_hourly_agrees | 0 | 0 | – | – |
| v5_no_level | 10 | 4 | +0.221 | +2.21 |

## Costs (6 days)

Minute-to-minute moves in gold's spot price, and the bid-ask spread on Swissquote's public feed (from 3 Dec 2026; minutes on the gold-api fallback have no spread).

| When (UTC hour) | Minutes | Average jump | Largest | Average spread | Widest |
|---|---|---|---|---|---|
| h00 | 163 | $1.17 | $4.52 | $0.50 | $0.64 |
| h01 | 180 | $1.70 | $6.64 | $0.51 | $0.64 |
| h02 | 180 | $1.36 | $6.41 | $0.50 | $0.50 |
| h03 | 180 | $1.07 | $5.33 | $0.50 | $0.50 |
| h04 | 180 | $0.75 | $3.48 | $0.50 | $0.50 |
| h05 | 180 | $1.32 | $7.80 | $0.50 | $0.50 |
| h06 | 180 | $0.95 | $4.30 | $0.50 | $0.50 |
| h07 | 180 | $1.05 | $5.04 | $0.50 | $0.50 |
| h08 | 180 | $1.09 | $3.71 | $0.51 | $0.64 |
| h09 | 230 | $0.89 | $3.72 | $0.50 | $0.64 |
| h10 | 240 | $0.90 | $4.23 | $0.50 | $0.64 |
| h11 | 240 | $0.76 | $3.28 | $0.50 | $0.50 |
| h12 | 240 | $0.94 | $4.58 | $0.50 | $0.64 |
| h13 | 273 | $2.20 | $41.23 | $0.51 | $2.87 |
| h14 | 255 | $1.96 | $10.30 | $0.50 | $0.50 |
| h15 | 188 | $1.87 | $9.43 | $0.50 | $0.64 |
| h16 | 180 | $1.23 | $6.50 | $0.50 | $0.50 |
| h17 | 180 | $0.99 | $5.02 | $0.50 | $0.50 |
| h18 | 180 | $0.86 | $3.48 | $0.50 | $0.50 |
| h19 | 180 | $0.84 | $3.72 | $0.50 | $0.50 |
| h20 | 180 | $0.89 | $3.93 | $0.50 | $0.64 |
| h21 | 144 | $0.59 | $2.64 | $0.50 | $0.64 |
| h22 | 30 | $0.00 | $0.00 | $0.50 | $0.50 |
| h23 | 108 | $0.93 | $4.03 | $0.51 | $0.64 |
| news | 40 | $3.81 | $41.23 | $0.56 | $2.87 |

## Level crossings (311)

How far past a level the first minute beyond it landed: an upper bound on a stop order's slippage.

| Level | Crossings | Median overshoot | 90th percentile | Near news |
|---|---|---|---|---|
| channel | 116 | $0.83 | $2.57 | 7 |
| day | 52 | $0.51 | $1.75 | 2 |
| fvg | 75 | $0.89 | $2.94 | 6 |
| structure | 61 | $0.80 | $2.48 | 2 |
| trade_entry | 5 | $1.05 | $1.23 | 0 |
| trade_target | 2 | $7.12 | $3.23 | 1 |

## Round 47's add at TP1, followed live

On each live gold trend trade that reaches TP1, a shadow add of half the position (stop at entry, target 3R). Backtest: +0.030R a trade on 2008-26, p 0.077, a near miss.

No adds settled yet.

Review at 50 closed V1 reads (50 to go).
