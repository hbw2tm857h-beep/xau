# Round 52: a pattern atlas for gold (pre-registered 4 Dec 2026)

Bradley shared a 1-minute gold chart: a CHoCH, then a BOS, then price pulled back
into an order block and a fair value gap sitting on the 50% and 61.8% retracement
of the move, and carried on. He asked for as many patterns like this as possible,
with all their variations, to be found and tested, running enough simulations of
price action to see where real logic forms. This file is committed before any
pattern is joined to an outcome.

Rounds 42, 43 and 49 tested single SMC setups (BOS, CHoCH, Fibonacci pullback,
gap with structure, channel breaks and rejections) and none passed. This round
tests the combinations: break, then pullback into one zone or two overlapping
zones, then an entry trigger, filtered by higher-timeframe direction and session.

## Data

15-minute gold, 2008 to Nov 2026 (`data/xauusd_m15_*.csv.gz`). There is no
1-minute history; the 15-minute chart is the finest with enough years.

## The grammar

A pattern is one choice from each row. Structure uses round 49's improved SMC
(`srsmc_v2.smc_v2`): swings confirmed by k candles on each side, one break per
swing.

| Part | Choices |
|---|---|
| Swing length k | 3, 5, 8 |
| Break | CHoCH; BOS; a BOS within 40 candles of a CHoCH the same way (a confirmed shift); any break |
| Zone (static, from the leg at the break: origin = the swing low or high the leg started from, top = the break candle's extreme) | 38.2%, 50%, 61.8% and 78.6% retracement lines; the newest unfilled FVG made during the leg; the order block (the last opposite candle in the leg before the break); the nearest hourly S/R channel (round 49's v2 channels) inside the leg; the previous day's high or low inside the leg (with 0.1 ATR either side); and six overlaps: FVG with the 50-61.8% band, OB with the band, FVG with OB, S/R with the band, S/R with FVG, previous day level with the band |
| Entry | E1: a limit order at the zone's near edge, filled on the first touch; E2: after the touch, the first close back beyond the zone's near edge within 8 candles; E3: after the touch, the first close beyond the high (low for shorts) of the three candles before it, within 8 candles |
| Higher timeframe | any; hourly structure (smc_v2, k = 5, last completed hour) agrees; the daily close is on the trade's side of its 50-day average (last completed day); both |
| Session of the entry (UTC) | any; London 07-12; New York 12-17; the rest |

3 x 4 x 14 x 3 x 4 x 4 = 8,064 patterns.

A setup is live for 48 candles after the break, until the close goes beyond the
leg's origin, or until the next break either way, whichever is first. The touch
must come in that window.

## The trade

Stop 0.1 ATR (15-minute ATR 14) beyond the leg's origin; skipped if that is less
than 0.2 ATR from the entry. Target 2R; otherwise closed after 48 candles (12
hours). A candle that reaches both stop and target counts as a stop. Cost $0.35 a
trade, as the live gold setups. The result is in R. A second, trade-free outcome
is also recorded: the move over the next 16 candles in ATR, minus the cost.

## Simulated price

The same search is run on simulated gold: within each day the 15-minute candles
are put in a random order (their shapes, the day's volatility and the day's net
move kept), so any sequence a pattern relies on is destroyed. 20 simulations of
2008-2020. They show how many patterns pass the discovery and validation steps
by chance; the real data has to beat that.

## Steps

1. **Discovery, 2008-15.** A pattern goes forward if it has at least 150 trades,
   an average above 0 and a day-clustered t above 3.
2. **Validation, 2016-20.** Of those, the ones with a one-sided day-clustered
   p below the Benjamini-Hochberg line at 10% go forward.
3. **Hold-out, 2021-26, looked at once.** Each survivor passes if its average R
   is above 0 with p below 0.05 divided by the number of survivors, and the
   20 simulations produced on average fewer validation survivors than the real
   data did.

A pass is tracked silently live first, like rounds 42-49, then offered to
Bradley for promotion. hypotheses_tested rises by 8,064.
