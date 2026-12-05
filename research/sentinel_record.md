# The Sentinel's live record

Updated 05 Dec 2026 00:59 UTC by `sentinel_log.py`. Rules and the review are fixed in `research/SENTINEL.md`. 2 observations settled. Unproven: nothing here changes the alerts.

| Variant | Reads | Won | Average R | Total R |
|---|---|---|---|---|
| v1_pullback | 0 | 0 | – | – |
| v2_pullback_choch | 0 | 0 | – | – |
| v3_retest | 0 | 0 | – | – |
| v4_hourly_agrees | 0 | 0 | – | – |
| v5_no_level | 3 | 0 | -1.027 | -3.08 |

## Costs (1 days)

Minute-to-minute moves in gold's spot price, and the bid-ask spread on Swissquote's public feed (from 3 Dec 2026; minutes on the gold-api fallback have no spread).

| When (UTC hour) | Minutes | Average jump | Largest | Average spread | Widest |
|---|---|---|---|---|---|
| h13 | 33 | $3.63 | $11.41 | $0.51 | $0.64 |
| h14 | 60 | $2.45 | $10.30 | $0.50 | $0.50 |
| h15 | 60 | $2.52 | $7.40 | $0.50 | $0.50 |
| h16 | 60 | $1.33 | $6.50 | $0.50 | $0.50 |
| h17 | 60 | $0.82 | $3.02 | $0.50 | $0.50 |
| h18 | 60 | $1.09 | $3.48 | $0.50 | $0.50 |
| h19 | 60 | $1.06 | $3.72 | $0.50 | $0.50 |
| h20 | 60 | $1.09 | $3.93 | $0.51 | $0.64 |
| h21 | 60 | $0.60 | $2.64 | $0.51 | $0.64 |
| h22 | 15 | $0.00 | $0.00 | $0.50 | $0.50 |
| h23 | 54 | $0.78 | $4.03 | $0.51 | $0.64 |

## Level crossings (92)

How far past a level the first minute beyond it landed: an upper bound on a stop order's slippage.

| Level | Crossings | Median overshoot | 90th percentile | Near news |
|---|---|---|---|---|
| channel | 20 | $0.91 | $2.57 | 4 |
| day | 26 | $0.59 | $1.72 | 2 |
| fvg | 28 | $0.91 | $4.12 | 6 |
| structure | 18 | $0.71 | $2.29 | 0 |

## Round 47's add at TP1, followed live

On each live gold trend trade that reaches TP1, a shadow add of half the position (stop at entry, target 3R). Backtest: +0.030R a trade on 2008-26, p 0.077, a near miss.

No adds settled yet.

Review at 50 closed V1 reads (50 to go).
