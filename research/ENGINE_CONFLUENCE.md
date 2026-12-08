# Engine round 2: the whole Lumn Desk as a confluence system (scalp, intraday, swing)

Pre-registered on 8 Dec 2026, before any trade from these rules was simulated. Code:
`engine/features/desk.py` (every desk reading, ported from the Pine source),
`research/engine_confluence.py` (this round). It replaces round 1's narrower question
(strong high/low only, `ENGINE_STRONG_SCALP.md`), which still runs as written.

## Why

Bradley asked for the entire indicator to act as one confluence system for scalping,
intraday and swing trading, not the strong high/low alone. The desk already grades
confluence in its panel ("Conditions", 0-7, direction from the daily trend). The question is
whether more agreement among the desk's readings means better trades, and whether the best
grades make money after costs on each horizon.

## The readings and the scores

All relative to the bias, the daily trend (daily Heikin Ashi colour and the daily 50 EMA,
last completed day); no trade without a bias.

* **desk7**, the desk's own grade, one point each: chart structure agrees, higher-timeframe
  structure agrees, price on the discount (long) / premium (short) side of the structure range,
  price in a zone (FVG, IFVG or order block on the bias side, or an S/R channel), momentum
  with the bias and not exhausted, volatility not compressed, New York 07:00-10:00 (always
  true on 4-hour charts, as on the desk).
* **ext13**: desk7's seven plus close vs EMA 21, EMA 21 vs EMA 240, Supertrend, flow, a
  holding displacement on the bias side, and the 4-hour structure (stack row).

## Horizons, charts and data

| Horizon | Charts | Data | Trades managed on |
|---|---|---|---|
| Scalp | 1-minute, 5-minute | Dukascopy 1-minute, 1 Dec 2024 - 7 Dec 2026 | 1-minute candles |
| Intraday | 15-minute, 1-hour | same | 1-minute candles |
| Swing | 4-hour | Dukascopy hourly, longest history in the repo (gold 2008-2026; others as available) | hourly candles |

Markets: XAUUSD, BTCUSD, NAS100, US30, EURUSD. Daily candles roll at 22:00 UTC.

## Entries (bullish shown; bearish mirrors)

* **T1 Break with the trend**: a BOS or CHoCH up while the bias is up. Buy at that candle's close.
* **T2 Zone reaction**: chart structure up, bias up, the candle trades into a bullish FVG, IFVG
  or order block and closes up (close > open). Buy at the close.

Stop: the strong low - 0.1 ATR. Target: 2R. Closed at the close of the 60th chart candle
(30th on 4-hour) if neither is hit. One trade at a time per market, chart and entry type.
Stop/target ties inside a managing candle use round 1's rule (expected exit from a random walk
from the open), which shows no edge on random walks.

Costs per round trip, in price (OANDA demo spreads measured on 8 Dec 2026, EURUSD and bitcoin
with an allowance): XAUUSD 0.46, BTCUSD 20, NAS100 2.8, US30 3.5, EURUSD 0.00008.

## Hypotheses and bar

Cells: 2 entries x 5 charts x 5 markets = 50. Discovery = first 60% of each dataset's span,
hold-out = last 40%, used once.

* **H1 more agreement, better trades**: in the hold-out, the Spearman correlation between desk7
  at entry and R after costs is positive with p < 0.05 / 50.
* **H2 the Aligned grade pays**: trades with desk7 >= 6 have a positive average R after costs in
  discovery and hold-out, at least 100 hold-out trades (60 on 4-hour), both hold-out halves
  positive, and one-sided p < 0.05 / 50 in the hold-out.
* **H3 the extended count pays**: the same test for ext13 >= 10.
* **H4 a learned weighting beats equal votes**: a gradient-boosted model (LightGBM; scikit-learn's
  HistGradientBoosting if LightGBM is not installed) trained on discovery only, on the 13 votes
  plus the raw readings, picks its top 20% of hold-out trades; it must beat ext13's top 20% in
  average R after costs, with a paired bootstrap p < 0.05. Reported per horizon (cells pooled).

Every cell is reported, pass or fail. A pass goes to Bradley as a proposal for shadow mode;
nothing trades live without his switch.

## Results for the scalp and intraday cells (run 8 Dec 2026, 1-minute data)

**H2, H3 and H4 fail in every cell; no trading rule passes.** Full numbers:
`research/engine_confluence_results.json`.

* **H1 passes in 10 of the 40 scalp/intraday cells**: on the 1-minute and 5-minute charts of
  gold, bitcoin, US30 and EURUSD (and gold and bitcoin 15-minute break-with-trend), trades
  taken with more of the desk's readings agreeing did better in the hold-out (Spearman
  0.05-0.27, p < 0.001). So the desk's agreement does carry some information on the fast charts.
* It is not enough to pay the spread. The desk's top grade (desk7 >= 6) lost or was flat almost
  everywhere, and the extended count (ext13 >= 10) was positive in the hold-out only on gold
  15-minute (+0.41R, 57 trades, p 0.012) and bitcoin 15-minute (+0.39R, 71 trades, p 0.005),
  both above the p < 0.001 bar and both negative or flat in discovery.
* H4: the learned weighting did not beat the plain vote count on any horizon (scalp -0.115R vs
  -0.107R; intraday -0.175R vs +0.031R).
* Before costs, scalp entries make about 0 to +0.05R; after the spread every 1-minute cell
  loses (-0.06R to -0.68R).
