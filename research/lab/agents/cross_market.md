# Cross-market agent: relationships between markets

**Result: no survivors.** 152 `harness.test` calls, all in `research/lab/ledger.jsonl` under agent
`cross_market`. None met the bar: at least 150 discovery trades with a positive average, and at
least 80 validation trades with a positive average and t >= 2. `cross_market.py` has an empty
`CANDIDATES` list.

Every cross-market input came from `H.build(other, tf)`, lined up with the traded market on the
same candle start times and forward-filled, so it only used candles that had already closed. The
USD index is the average of -EURUSD, -GBPUSD, -AUDUSD and +USDJPY in logs. Betas are rolling
(500 to 2000 bars) and only use past data.

## What was tested (count, best and typical result)

| Family | Tests | Outcome |
|---|---|---|
| Residual reversion, 4h, 6-bar (gold/silver, BTC/ETH, EUR/GBP, SPX/NAS/US30/DE40, gold/AUD/EUR vs USD index) | 14 | All flat or negative in discovery. SPX vs NAS was +0.28R (t 2.43) in validation but -0.08R in discovery |
| Residual fade, 1h, 1-bar shock beyond 2.5 sd (12 pairs) | 12 | All negative after costs (-0.04 to -0.53R). Gross close to zero: costs take the whole effect |
| Silver vs gold fade with wider stops, 4h version | 2 | Negative |
| Lead-lag shock, 4h: leader moves beyond 2 sd, follower traded in the beta direction (10 pairs) | 10 | Gross positive in both periods for XAG after XAU, ETH after BTC and BTC after NAS (+0.10 to +0.18R), but about zero after costs |
| Same shock, only when the follower lagged (moved less than half its beta-implied move), plus 2 own-shock controls | 9 | Catch-up does not exist: flat or negative. The gross gain above is the follower's own momentum after a big candle, not a lead from the other market |
| Gold up with USD up (gold-specific bid) divergence; flight to safety (SPX down, buy gold) | 3 | Fewer than 100 trades, negative or flat |
| Cross-sectional momentum rotation across all 13 markets, 120-bar | 13 | No pattern: mixed signs, nothing near significant |
| SMT divergence (ICT): A sweeps its 20-bar high or low and closes back inside while the paired market does not; fade. 11 pairs on 1h and 4h | 22 | Negative almost everywhere (down to -0.53R on ETH 1h). SMT is not an edge in this data |
| Confirmed breakout (both markets break their 20-bar range) | 7 | Flat, except BTC with ETH confirmation (+0.75R from only 41 discovery trades, which is crypto trend in 2017-18) |
| Residual momentum, 30-bar relative-strength continuation (8 pairs) | 8 | Signs flip between discovery and validation |
| Day-end lead-lag: last 24h of the leader predicting the next day of the follower (9 pairs) | 9 | Flat or negative |
| Asia-session residual catch-up at the 08:00 UTC London open (10 pairs) | 10 | Flat or negative. Silver vs gold -0.23R and -0.36R, mostly costs |
| USD-factor time-series momentum on FX and metals, 60-bar | 6 | Negative in discovery on all 6 |
| Desk trend-break base vs the same base filtered by USD trend or a risk score (USDJPY + AUD - gold) | 12 | The filters did not improve the base on any of the 6 markets |
| Residual reversion only when correlation is high (> 0.8) | 5 | Too few trades, or discovery negative. SPX/NAS validation +0.26R again with discovery negative |
| WTI residual after SPX and USD betas, fade | 1 | Flat |
| Cross-sectional 1-day reversal across the 13 markets | 9 | Flat. GBP +0.06R (t 1.93) in discovery, +0.01R in validation |

## Survivors

None.

## Caveats and what the results suggest

* Hourly cross-market effects are smaller than the spread. On 1h, costs are 0.1 to 0.3R per
  trade on silver, indices and ETH. Several ideas had positive gross R that disappeared once
  costs were taken off.
* The one result that looks like a lead (the follower trending on after the leader makes a big
  4h candle) went away once the follower had to have lagged. That shows it is the follower's own
  momentum, not information from the other market.
* SPX vs NAS100 residual reversion came out positive in validation twice (t 2.4 and 2.1) and
  negative in discovery twice. Under the protocol that is a failure. Adjusting it until
  discovery turns positive would mean tuning on validation, so I did not. It may only reflect the
  2019-22 rotation between tech and the broad index.
* Not tested because the data is missing: real yields and Treasury rates, GLD fund flows (the
  earlier lead), CAD, copper and weekend crypto (BTC and ETH only have weekday candles here).
  If an intermarket edge exists, it is more likely to show up in flows and rates data than in
  price-on-price relationships between these 13 liquid markets.
* Slow relationships (gold/silver ratio extremes over months, risk regimes) cannot reach 150
  discovery trades at 1h or 4h with one trade at a time. The survival bar rules them out by
  construction, rather than the data rejecting them.
