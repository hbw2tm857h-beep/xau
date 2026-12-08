# ML meta-labelling agent: result

**Survivors: none.** I ran 67 `H.test` calls (all recorded in the ledger as agent `ml_meta`), and none
passed the protocol bar. `CANDIDATES` in `ml_meta.py` is empty.

## Method

Every model was a learned filter over a simple, frequent base entry. Five base entries were used
(`ml_meta.BASES`):

| Base | Entry |
|---|---|
| `trend_break` | structure break (`bos`) in the direction of the daily trend |
| `pullback` | daily trend up (down), `zone_pos` < 0.4 (> 0.6), candle closes in the trend direction |
| `mom20` | the 20-candle move crosses 2 ATR (fresh momentum) |
| `sweep` | previous-day high/low swept and closed back inside: fade it |
| `choch` | change of character: trade the new structure direction |

* **Features.** There are 42 desk readings at the entry close, all oriented to the trade's side so that a
  positive value means "with the trade". They cover structure and HTF/daily direction, trend, displacement,
  flow, zone position, gap/IFVG/OB/channel flags, momentum and volatility flags, Supertrend, the EMA votes,
  NY session, the desk7/ext13 grades, hour, weekday, distance to the previous-day high/low and to the swing
  high/low in ATR, sweep flags, returns over 1/5/20/100 candles, ATR rank, body and range (`ml_meta.features`).
* **Labels.** Each base trade is simulated independently with the harness exit rules and costs, using only
  the candles of the training slice (`ml_meta.label`).
* **Models.** All three are small and regularised: logistic regression (C=0.05), and HistGradientBoosting at
  depth 2 or depth 3 (100 trees, learning rate 0.05, 80 samples per leaf, L2 = 1, no early stopping,
  random_state 7). The target is P(trade wins after costs).
* **Selection (discovery only).** I used inner chronological splits inside 2008-2018:
  * Per-market models: two folds, training on the first 60% and 80% of discovery and testing on the next 20%.
  * Pooled models: training before 2016, testing 2016-2018.

  The threshold is a top-q quantile of the model's own training scores, with q in {0.5, 0.3, 0.2, 0.1}.
* **Signal.** Each signal function retrains on base trades before 2019-01-01 only and then scores every
  candle, so it is causal and gives identical results on cut and full data. Validation (2019-2022) was seen
  only through `H.test`.

## Rounds

| Round | What | Tests | Discovery (trades, avg R) | Validation (trades, avg R) | Validation positive |
|---|---|---|---|---|---|
| 1 | Per-market models: 28 (market, tf, base) configurations that beat their base in both inner folds; 1 ATR stop, 2R, 24 (1h) / 12 (4h) bars | 28 | 11,039, **+0.46** | 4,913, **-0.045** | 11 of 28 |
| 2 | Pooled 13-market logistic model, 4h sweep, top 20% | 13 | 3,826, +0.04 | 2,165, -0.019 | 5 of 13 |
| 3a | Pooled HGB depth 3, 1h trend_break, top 20%, 2 ATR stop, 2R, 48 bars | 13 | 1,567, +0.40 | 916, **+0.042** | 8 of 13 |
| 3b | Pooled HGB depth 3, 4h sweep, top 20%, 2 ATR stop, 2R, 30 bars | 13 | 2,757, +0.23 | 1,494, -0.045 | 4 of 13 |

* **Round 1** showed textbook overfitting. The in-sample discovery t-stats were 3 to 14, but validation was
  slightly negative on average. The best validation results all failed:
  * EURUSD 4h choch: +0.18, t 1.31, 106 trades.
  * GBPUSD 4h trend_break: +0.50, t 1.94, only 34 trades.
  * DE40 4h sweep: +0.14, t 1.86.
* **Round 2.** DE40 reached validation t 2.72, but its discovery average was negative, so it fails.
* **Round 3a** is the least bad result. Pooled over markets, validation averaged +0.04R over 916 trades
  (t about 1). No single market had both 150 discovery trades and validation t >= 2. Most markets had
  fewer than 150 discovery trades at top 20%.

## What carried information

* **Inner-holdout AUCs were 0.49-0.54 for every base and model**, which means the desk readings barely rank
  winners above losers.
* **Permutation importance** (pooled HGB, 2016-2018 holdout, drop in AUC) was dominated by price-derived
  context, not the desk's votes:
  * `back_swing` (distance back to the protective swing)
  * `room_pd` and `back_pd` (distance to the previous-day high/low)
  * `zone_pos`
  * `ret100` and `ret5`
  * `body` and `ret1`
  * `atr_rank`
  * `hour` (for pullbacks)
  * `in_channel` (for 4h choch and pullback)
* **`desk7`, `ext13` and the individual `v_*` votes scored near zero** in every model.
* **Wider exits helped.** A 2 ATR stop instead of 1 ATR halves the cost drag, and that moved the inner-holdout
  results more than any model change did.

## Caveats and read

* **Nothing here is an edge.** The discovery figures for every ML candidate are in-sample by construction,
  because the model is trained on those years. Only validation counts, and it is flat to negative.
* **The 1h trend_break pooled filter (round 3a) is the only thing worth a second look**, and only as a
  research lead. It was positive in 8 of 13 markets in validation, but at about +0.04R and t of about 1 it
  is well inside noise. Treat it as a lead for a non-ML agent: a hand rule built on `back_swing` and
  `zone_pos` with wide exits.
* The ledger total across all agents is the right denominator for anything later claimed from this lab.
