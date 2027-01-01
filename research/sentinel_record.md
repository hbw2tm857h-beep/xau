# The Sentinel's live record

Updated 01 Jan 2027 23:40 UTC by `sentinel_log.py`. Rules and the review are fixed in `research/SENTINEL.md`. 537 observations settled. Unproven: nothing here changes the alerts.

| Variant | Reads | Won | Average R | Total R |
|---|---|---|---|---|
| v1_pullback | 4 | 1 | -0.276 | -1.10 |
| v2_pullback_choch | 0 | 0 | – | – |
| v3_retest | 3 | 0 | -1.023 | -3.07 |
| v4_hourly_agrees | 2 | 1 | +0.471 | +0.94 |
| v5_no_level | 38 | 15 | +0.148 | +5.61 |

## Costs (20 days)

Minute-to-minute moves in gold's spot price, and the bid-ask spread on Swissquote's public feed (from 3 Dec 2026; minutes on the gold-api fallback have no spread).

| When (UTC hour) | Minutes | Average jump | Largest | Average spread | Widest |
|---|---|---|---|---|---|
| h00 | 587 | $0.95 | $4.52 | $0.50 | $0.64 |
| h01 | 840 | $1.42 | $7.68 | $0.50 | $0.64 |
| h02 | 840 | $1.17 | $6.41 | $0.50 | $0.64 |
| h03 | 840 | $0.91 | $5.33 | $0.50 | $0.50 |
| h04 | 840 | $0.69 | $4.48 | $0.50 | $0.64 |
| h05 | 840 | $1.00 | $7.80 | $0.50 | $0.64 |
| h06 | 839 | $0.79 | $4.30 | $0.50 | $0.64 |
| h07 | 840 | $0.87 | $5.38 | $0.50 | $0.64 |
| h08 | 840 | $0.88 | $3.80 | $0.50 | $0.64 |
| h09 | 890 | $0.82 | $11.17 | $0.50 | $0.64 |
| h10 | 900 | $0.74 | $4.23 | $0.50 | $0.64 |
| h11 | 900 | $0.69 | $4.24 | $0.50 | $0.64 |
| h12 | 887 | $0.80 | $4.58 | $0.50 | $0.64 |
| h13 | 873 | $1.62 | $41.23 | $0.51 | $2.87 |
| h14 | 819 | $1.56 | $10.30 | $0.50 | $0.64 |
| h15 | 637 | $1.39 | $9.43 | $0.50 | $0.64 |
| h16 | 537 | $1.02 | $6.50 | $0.50 | $0.64 |
| h17 | 410 | $0.79 | $5.02 | $0.50 | $0.64 |
| h18 | 360 | $0.77 | $3.48 | $0.50 | $0.50 |
| h19 | 360 | $0.78 | $3.72 | $0.50 | $0.50 |
| h20 | 360 | $0.78 | $3.97 | $0.50 | $0.64 |
| h21 | 281 | $0.49 | $2.70 | $0.50 | $0.64 |
| h22 | 75 | $0.00 | $0.00 | $0.50 | $0.50 |
| h23 | 303 | $0.84 | $4.53 | $0.51 | $1.07 |
| news | 80 | $2.86 | $41.23 | $0.55 | $2.87 |

## Level crossings (1026)

How far past a level the first minute beyond it landed: an upper bound on a stop order's slippage.

| Level | Crossings | Median overshoot | 90th percentile | Near news |
|---|---|---|---|---|
| channel | 341 | $0.69 | $2.10 | 7 |
| day | 153 | $0.69 | $1.90 | 2 |
| fvg | 261 | $0.78 | $2.42 | 6 |
| structure | 257 | $0.84 | $2.50 | 2 |
| trade_entry | 10 | $0.80 | $1.38 | 0 |
| trade_stop | 2 | $0.62 | $0.54 | 0 |
| trade_target | 2 | $7.12 | $3.23 | 1 |

## Round 47's add at TP1, followed live

On each live gold trend trade that reaches TP1, a shadow add of half the position (stop at entry, target 3R). Backtest: +0.030R a trade on 2008-26, p 0.077, a near miss.

4 adds, 0 won, -2.03R in all, -0.507R an add.

Review at 50 closed V1 reads (46 to go).
