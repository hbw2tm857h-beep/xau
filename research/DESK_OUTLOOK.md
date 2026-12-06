# Lumn Desk outlook: which forecast holds up out of sample (6 Dec 2026)

Pre-registered in `desk_outlook_alternatives.py` before any result was seen.
Each candidate was built on the first 70% of the history and scored on the
last 30%. Hourly gold 2008-2026 and hourly bitcoin.

| Candidate | Gold H1 | Bitcoin H1 | Verdict |
|---|---|---|---|
| A. Direction of the next 10 candles from the trend lean (what the outlook cone did) | 52.4% right (n 33,927) | 51.1% right (n 23,444) | Coin flip. Dropped. |
| B. Which of the previous day's high and low is reached first, chance = distance to the other / both distances | nearer first 70.5%; Brier 0.191 vs 0.250 for a coin | nearer first 68.0%; Brier 0.202 | Accurate and calibrated with no fitting. Kept. |
| C. 10-candle range: training 90th percentile of the highest high and lowest low reached, in ATR | 89.8% up, 90.6% down inside | 91.8% up, 90.9% down inside | Calibrated. Kept. |

Calibration of B on the held-out data (predicted chance of the high first, then
what happened):

| Gold bin | Predicted | Happened | n |
|---|---|---|---|
| 0-0.2 | 0.136 | 0.104 | 1,410 |
| 0.2-0.4 | 0.305 | 0.327 | 3,283 |
| 0.4-0.6 | 0.500 | 0.500 | 3,621 |
| 0.6-0.8 | 0.697 | 0.709 | 3,511 |
| 0.8-1.0 | 0.868 | 0.899 | 1,748 |

Bitcoin bins were within 2 points in every bin. Fitting the bins on the
training data did not beat the plain distance ratio (Brier 0.192 vs 0.191 on
gold), so the desk uses the ratio.

What this means for the desk: no combination of the readings tells direction
better than a coin, but the desk can say, accurately, which pool of stops is
likely to be taken first and how far price usually travels. Lumn Desk
version 84+ replaces the outlook cone with exactly that: the chance beside the
nearest untaken pool above and below, a Next row in the panel, and the
expected-range boxes. The desk applies the ratio to the nearest untaken pools
(previous day's high and low, equal highs and lows, the structure's high and
low); only the previous day's high and low were tested here.
