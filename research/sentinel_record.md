# The Sentinel's live record

Updated 30 Dec 2026 06:31 UTC by `sentinel_log.py`. Rules and the review are fixed in `research/SENTINEL.md`. 431 observations settled. Unproven: nothing here changes the alerts.

| Variant | Reads | Won | Average R | Total R |
|---|---|---|---|---|
| v1_pullback | 1 | 0 | -1.019 | -1.02 |
| v2_pullback_choch | 0 | 0 | – | – |
| v3_retest | 1 | 0 | -1.019 | -1.02 |
| v4_hourly_agrees | 0 | 0 | – | – |
| v5_no_level | 33 | 13 | +0.138 | +4.55 |

## Costs (18 days)

Minute-to-minute moves in gold's spot price, and the bid-ask spread on Swissquote's public feed (from 3 Dec 2026; minutes on the gold-api fallback have no spread).

| When (UTC hour) | Minutes | Average jump | Largest | Average spread | Widest |
|---|---|---|---|---|---|
| h00 | 485 | $1.03 | $4.52 | $0.50 | $0.64 |
| h01 | 720 | $1.43 | $7.68 | $0.50 | $0.64 |
| h02 | 720 | $1.16 | $6.41 | $0.50 | $0.64 |
| h03 | 720 | $0.88 | $5.33 | $0.50 | $0.50 |
| h04 | 720 | $0.70 | $4.48 | $0.50 | $0.64 |
| h05 | 720 | $1.00 | $7.80 | $0.50 | $0.64 |
| h06 | 719 | $0.79 | $4.30 | $0.50 | $0.64 |
| h07 | 720 | $0.90 | $5.38 | $0.50 | $0.64 |
| h08 | 720 | $0.91 | $3.80 | $0.50 | $0.64 |
| h09 | 770 | $0.84 | $11.17 | $0.50 | $0.64 |
| h10 | 780 | $0.76 | $4.23 | $0.50 | $0.64 |
| h11 | 780 | $0.69 | $4.24 | $0.50 | $0.64 |
| h12 | 780 | $0.80 | $4.58 | $0.50 | $0.64 |
| h13 | 813 | $1.65 | $41.23 | $0.51 | $2.87 |
| h14 | 795 | $1.57 | $10.30 | $0.50 | $0.64 |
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

## Level crossings (906)

How far past a level the first minute beyond it landed: an upper bound on a stop order's slippage.

| Level | Crossings | Median overshoot | 90th percentile | Near news |
|---|---|---|---|---|
| channel | 311 | $0.66 | $1.96 | 7 |
| day | 125 | $0.68 | $1.90 | 2 |
| fvg | 237 | $0.82 | $2.26 | 6 |
| structure | 220 | $0.84 | $2.48 | 2 |
| trade_entry | 10 | $0.80 | $1.38 | 0 |
| trade_stop | 1 | $0.54 | $0.54 | 0 |
| trade_target | 2 | $7.12 | $3.23 | 1 |

## Round 47's add at TP1, followed live

On each live gold trend trade that reaches TP1, a shadow add of half the position (stop at entry, target 3R). Backtest: +0.030R a trade on 2008-26, p 0.077, a near miss.

4 adds, 0 won, -2.03R in all, -0.507R an add.

Review at 50 closed V1 reads (49 to go).
