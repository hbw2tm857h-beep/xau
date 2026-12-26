# The Sentinel's live record

Updated 26 Dec 2026 01:12 UTC by `sentinel_log.py`. Rules and the review are fixed in `research/SENTINEL.md`. 395 observations settled. Unproven: nothing here changes the alerts.

| Variant | Reads | Won | Average R | Total R |
|---|---|---|---|---|
| v1_pullback | 1 | 0 | -1.019 | -1.02 |
| v2_pullback_choch | 0 | 0 | – | – |
| v3_retest | 1 | 0 | -1.019 | -1.02 |
| v4_hourly_agrees | 0 | 0 | – | – |
| v5_no_level | 24 | 10 | +0.205 | +4.92 |

## Costs (14 days)

Minute-to-minute moves in gold's spot price, and the bid-ask spread on Swissquote's public feed (from 3 Dec 2026; minutes on the gold-api fallback have no spread).

| When (UTC hour) | Minutes | Average jump | Largest | Average spread | Widest |
|---|---|---|---|---|---|
| h00 | 420 | $1.01 | $4.52 | $0.50 | $0.64 |
| h01 | 600 | $1.45 | $7.68 | $0.50 | $0.64 |
| h02 | 600 | $1.18 | $6.41 | $0.50 | $0.50 |
| h03 | 600 | $0.87 | $5.33 | $0.50 | $0.50 |
| h04 | 600 | $0.69 | $4.48 | $0.50 | $0.64 |
| h05 | 600 | $1.01 | $7.80 | $0.50 | $0.64 |
| h06 | 599 | $0.82 | $4.30 | $0.50 | $0.64 |
| h07 | 600 | $0.90 | $5.38 | $0.50 | $0.64 |
| h08 | 600 | $0.93 | $3.80 | $0.50 | $0.64 |
| h09 | 650 | $0.87 | $11.17 | $0.50 | $0.64 |
| h10 | 660 | $0.76 | $4.23 | $0.50 | $0.64 |
| h11 | 660 | $0.69 | $4.24 | $0.50 | $0.64 |
| h12 | 660 | $0.81 | $4.58 | $0.50 | $0.64 |
| h13 | 693 | $1.73 | $41.23 | $0.51 | $2.87 |
| h14 | 675 | $1.65 | $10.30 | $0.50 | $0.64 |
| h15 | 517 | $1.45 | $9.43 | $0.50 | $0.64 |
| h16 | 417 | $1.07 | $6.50 | $0.50 | $0.64 |
| h17 | 313 | $0.87 | $5.02 | $0.50 | $0.64 |
| h18 | 300 | $0.82 | $3.48 | $0.50 | $0.50 |
| h19 | 300 | $0.80 | $3.72 | $0.50 | $0.50 |
| h20 | 300 | $0.85 | $3.97 | $0.50 | $0.64 |
| h21 | 217 | $0.54 | $2.70 | $0.50 | $0.64 |
| h22 | 45 | $0.00 | $0.00 | $0.50 | $0.50 |
| h23 | 213 | $0.85 | $4.03 | $0.50 | $0.64 |
| news | 80 | $2.86 | $41.23 | $0.55 | $2.87 |

## Level crossings (771)

How far past a level the first minute beyond it landed: an upper bound on a stop order's slippage.

| Level | Crossings | Median overshoot | 90th percentile | Near news |
|---|---|---|---|---|
| channel | 277 | $0.67 | $2.10 | 7 |
| day | 110 | $0.62 | $1.75 | 2 |
| fvg | 198 | $0.82 | $2.42 | 6 |
| structure | 173 | $0.83 | $2.54 | 2 |
| trade_entry | 10 | $0.80 | $1.38 | 0 |
| trade_stop | 1 | $0.54 | $0.54 | 0 |
| trade_target | 2 | $7.12 | $3.23 | 1 |

## Round 47's add at TP1, followed live

On each live gold trend trade that reaches TP1, a shadow add of half the position (stop at entry, target 3R). Backtest: +0.030R a trade on 2008-26, p 0.077, a near miss.

4 adds, 0 won, -2.03R in all, -0.507R an add.

Review at 50 closed V1 reads (49 to go).
