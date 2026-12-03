# Round 49: improved S/R channels and SMC structure

Pre-registered on 3 Dec 2026, before either improved indicator was used in a test. Code: `srsmc_v2.py` (the improved indicators), `round49_improved.py` (this round).

## Why

Porting Bradley's two TradingView scripts line by line (round 43, `SRSMC.md`) exposed faults: the SMC script prints a BOS on nearly every candle of a trend, counts gaps of a few cents, reads gaps a candle late, can anchor its structure to a stale candle and freezes the structure three candles after a high; the channel script lets one pivot make a "channel", sizes channels by the 300-candle range (so they mean different things on each timeframe), scores levels price sliced through as strong, and weighs old touches like new ones. `srsmc_v2.py` fixes each one (its docstring lists how). Bradley asked for the improved versions to be built and tested.

## Tests

**Part A: round 43's setups on the improved indicators.** Exactly round 43's seven families and 60 variants (S1 channel break, S2 channel rejection, M1 BOS, M2 CHoCH, M3 Fibonacci pullback, M4 gap with structure, C1 both agree; contexts none and htf; exits 2r and half, M3 at 0.618, 0.705 and 0.786), on 15-minute and hourly gold, with round 43's simulator, costs, minimum risk ($0.20), periods and bar: search 2008-2018 (at least 150 trades on 15-minute, 100 hourly), hold-out 2019-2026 used once, passing with at least 100 (15-minute) or 60 (hourly) trades, p < 0.05 / 14, and a positive average in 2019-22 and 2023-26. Round 43's originals are reported beside each pick.

**Part B: round 44's filters on the improved indicators.** Round 44's R1-R4 on the live gold trend trades (2008-26 and the sealed 2004-07), read at the signal candle's close: R1 a channel between entry and target, R2 entry at a channel on its own side, R3 the hourly structure agrees, R4 a CHoCH in the trade's direction in the last 12 candles. As round 44, with the bar set for four tests: two-sided Welch p < 0.05 / 4 on 2008-26 and the same sign in 2008-15, 2016-24, 2025-26 and 2004-07.

hypotheses_tested rises by 64, from 1,662 to 1,726 (recorded in research/README.md only). A pass goes to Bradley as a proposal; nothing changes the live alerts without his decision.
