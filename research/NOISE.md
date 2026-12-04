# Round 53: studying the noise (pre-registered 4 Dec 2026)

Bradley clarified what he wants from round 52: not named setups, but the
indicators' own mathematics (the Supertrend line's distance, slope, flat steps
and flips; volatility squeezes; where price sits in its structure; distances to
gaps, channels and averages) measured on every candle, and the data left to show
which states, alone or together, line up with what price does next. "Study the
noise until a pattern forms." This file is committed before any feature is
joined to a forward return.

## Data and features

15-minute gold, 2008 to Nov 2026. About 55 features at each candle's close,
using nothing later (listed in `round53_noise.py`): three Supertrends (10/3,
10/1.5, 20/5) each with direction, distance from the line in ATR, candles since
the flip, the line's slope, how long it has been flat and flips in the last 50
candles; ATR 14 against ATR 100; distances to and slopes of EMA 21, 50 and 200;
RSI, MACD histogram, Bollinger %B and width, squeeze on or off, WaveTrend;
round 49's structure (direction, candles since the last break, position in the
range); distances to the nearest unfilled gap each side and to the hourly S/R
channels and previous day's high and low; candle shape and recent returns; hour
and weekday; the hourly and 4-hour Supertrend and the daily trend.

The target is the move over the next 16 candles (4 hours) in ATR.

## Two searches

**A. Cells.** Each feature is cut into five equal-count bins on 2008-15 (or its
own values if it has fewer). Every single bin and every pair of bins from two
features is a cell (about 37,000). A cell's direction is the sign of its 2008-15
average.
1. Discovery, 2008-15: at least 2,000 candles, |average| at least 0.10 ATR, and
   a day-clustered |t| above 4.
2. Validation, 2016-20: same sign, Benjamini-Hochberg at 10%.
3. Hold-out, 2021-26, once: trading the cell's direction for 16 candles from
   each candle in it, net of the $0.35 cost, is above 0 with p below 0.05
   divided by the number of survivors.

**B. A model.** Gradient-boosted trees (scikit-learn) learn the 16-candle move
from all features on 2008-15 (every 4th candle), stopping early on 2016-20. On
2021-26 the top and bottom 10% of its predictions are traded in their direction
for 16 candles, net of cost. Pass: average above 0 with day-clustered p below
0.05.

## Simulated price

Both searches are rerun on 10 simulations of 2008-26 with each day's candles in
a random order. A cell result passes only if the real data has more validation
survivors than every simulation; the model passes only if its hold-out result
beats every simulation's.

hypotheses_tested rises by the number of cells plus 1.
