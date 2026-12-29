# The Sentinel's live record

Updated 29 Dec 2026 07:10 UTC by `sentinel_log.py`. Rules and the review are fixed in `research/SENTINEL.md`. 407 observations settled. Unproven: nothing here changes the alerts.

| Variant | Reads | Won | Average R | Total R |
|---|---|---|---|---|
| v1_pullback | 1 | 0 | -1.019 | -1.02 |
| v2_pullback_choch | 0 | 0 | – | – |
| v3_retest | 1 | 0 | -1.019 | -1.02 |
| v4_hourly_agrees | 0 | 0 | – | – |
| v5_no_level | 27 | 11 | +0.177 | +4.79 |

## Costs (17 days)

Minute-to-minute moves in gold's spot price, and the bid-ask spread on Swissquote's public feed (from 3 Dec 2026; minutes on the gold-api fallback have no spread).

| When (UTC hour) | Minutes | Average jump | Largest | Average spread | Widest |
|---|---|---|---|---|---|
| h00 | 480 | $1.04 | $4.52 | $0.50 | $0.64 |
| h01 | 660 | $1.45 | $7.68 | $0.50 | $0.64 |
| h02 | 660 | $1.18 | $6.41 | $0.50 | $0.64 |
| h03 | 660 | $0.86 | $5.33 | $0.50 | $0.50 |
| h04 | 660 | $0.70 | $4.48 | $0.50 | $0.64 |
| h05 | 660 | $1.02 | $7.80 | $0.50 | $0.64 |
| h06 | 659 | $0.80 | $4.30 | $0.50 | $0.64 |
| h07 | 660 | $0.91 | $5.38 | $0.50 | $0.64 |
| h08 | 660 | $0.92 | $3.80 | $0.50 | $0.64 |
| h09 | 710 | $0.85 | $11.17 | $0.50 | $0.64 |
| h10 | 720 | $0.75 | $4.23 | $0.50 | $0.64 |
| h11 | 720 | $0.69 | $4.24 | $0.50 | $0.64 |
| h12 | 720 | $0.82 | $4.58 | $0.50 | $0.64 |
| h13 | 753 | $1.69 | $41.23 | $0.51 | $2.87 |
| h14 | 735 | $1.60 | $10.30 | $0.50 | $0.64 |
| h15 | 577 | $1.42 | $9.43 | $0.50 | $0.64 |
| h16 | 477 | $1.04 | $6.50 | $0.50 | $0.64 |
| h17 | 373 | $0.82 | $5.02 | $0.50 | $0.64 |
| h18 | 360 | $0.77 | $3.48 | $0.50 | $0.50 |
| h19 | 360 | $0.78 | $3.72 | $0.50 | $0.50 |
| h20 | 360 | $0.78 | $3.97 | $0.50 | $0.64 |
| h21 | 281 | $0.49 | $2.70 | $0.50 | $0.64 |
| h22 | 75 | $0.00 | $0.00 | $0.50 | $0.50 |
| h23 | 303 | $0.84 | $4.53 | $0.51 | $1.07 |
| news | 80 | $2.86 | $41.23 | $0.55 | $2.87 |

## Level crossings (844)

How far past a level the first minute beyond it landed: an upper bound on a stop order's slippage.

| Level | Crossings | Median overshoot | 90th percentile | Near news |
|---|---|---|---|---|
| channel | 296 | $0.68 | $2.03 | 7 |
| day | 116 | $0.63 | $1.75 | 2 |
| fvg | 222 | $0.81 | $2.40 | 6 |
| structure | 197 | $0.81 | $2.48 | 2 |
| trade_entry | 10 | $0.80 | $1.38 | 0 |
| trade_stop | 1 | $0.54 | $0.54 | 0 |
| trade_target | 2 | $7.12 | $3.23 | 1 |

## Round 47's add at TP1, followed live

On each live gold trend trade that reaches TP1, a shadow add of half the position (stop at entry, target 3R). Backtest: +0.030R a trade on 2008-26, p 0.077, a near miss.

4 adds, 0 won, -2.03R in all, -0.507R an add.

Review at 50 closed V1 reads (49 to go).
