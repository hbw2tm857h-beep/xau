# Round 43: Support/Resistance Channels and SMC Structures on gold

Pre-registered on 3 Dec 2026, before either rule was run on any data. Code: `srsmc_lab.py` (the two indicators ported line by line, the setups built on them), `srsmc_round.py` (this round), `tests/test_srsmc.py`.

## Why

Bradley asked for two TradingView indicators to be implemented in the bot's logic:

1. **Support Resistance Channels** (LonesomeTheBlue, Pine v6, MPL 2.0). Pivot highs and lows of the last 290 candles are grouped into channels no wider than 5% of the 300-candle range; each channel is scored by its pivots (20 each) plus every candle whose high or low lies inside it; the six strongest are shown. It alerts "Resistance Broken" when a close crosses above a channel's top from at or below it, and "Support Broken" when a close crosses below a channel's bottom from at or above it, both only when the close is outside every channel.
2. **SMC Structures and FVG** (LudoGH68, Pine v5, MPL 2.0). It tracks one current structure (a high and a low). A close beyond the structure low (or high), after three closes that were not, breaks it; a break in the direction of the last break is a BOS, a break against it a CHoCH. After a break the structure is re-anchored on the break candle and the opposite extreme of the last ten candles. It also draws fair value gaps (three-candle gaps, tracked until price trades through them) and five Fibonacci levels (0.786, 0.705, 0.618, 0.5, 0.382) of the current structure.

Aurum round 7 (`aurum/smc.py`) and round 42 (`ICT.md`) tested other definitions of structure and gaps. These two scripts define them differently (the structure here is one running high and low, not swing points; the gaps have no minimum size; the channels are scored, not drawn from single pivots), so they are tested as written.

## The ports

Both scripts are ported as they run on TradingView, quirks included, so the live bot sees what a TradingView chart shows. Choices where Pine's behaviour is not documented:

* `ta.pivothigh(src, 10, 10)`: the candle 10 back is a pivot when the 10 candles before it are strictly lower and the 10 after it are lower or equal. Pivot lows mirror this. A pivot is known 10 candles after it formed and is stored with the candle on which it became known, as the script does.
* `ta.highestbars` and `ta.lowestbars` return the most recent candle on a tie.
* SMC's `get_structure_highest_bar` keeps its `var int idx` between candles, as Pine does, so once set it is only replaced when the loop finds a new candidate.
* The fair value gap list is walked over a copy, so a gap removed on a candle never makes the next gap be skipped on that candle.
* Default settings throughout: pivot period 10, High/Low source, channel width 5%, minimum strength 1, 6 channels, loop-back 290; structure breaks on closes; 5 gaps kept (6 boxes).

## Setups (the indicators give levels and alerts; these turn them into trades)

All prices are gold's. A **market** entry fills at the next candle's open. `BUF` is $0.20, as in round 42.

* **S1 Channel break.** On "Resistance Broken", buy at market; stop $0.20 below the bottom of the broken channel (if several broke, the one with the highest top). "Support Broken" sells, stop above the top of the broken channel with the lowest bottom.
* **S2 Channel rejection.** A long when a shown channel lies wholly below the previous close, the candle's low trades into it (low at or below its top) and the candle closes back above its top: buy at market, stop $0.20 below the channel's bottom. Shorts mirror this. If several channels qualify, the nearest one is used.
* **M1 BOS.** On a bullish BOS buy at market, stop $0.20 below the new structure low (the lowest point of the ten candles before the break, as the script re-anchors it). Bearish mirrors.
* **M2 CHoCH.** As M1, on a CHoCH.
* **M3 Fibonacci pullback.** After any structure break (BOS or CHoCH), a limit in the break's direction at the 0.618, 0.705 or 0.786 retracement of the new structure as it stands at the break candle's close; stop $0.20 beyond the structure's far end; target the structure's break-side end (the break candle's high for a long). Live until the next structure break or 48 candles, cancelled if the target trades first.
* **M4 Gap with structure.** A gap whose direction agrees with the structure (a bullish gap while the last break was bullish): a limit at its near edge, set when the gap's third candle closes, stop $0.20 beyond its far edge, live until the script deletes the gap (traded through, or pushed out of the six-box history) or 48 candles.
* **C1 Both agree.** A structure break (BOS or CHoCH) and a channel break in the same direction on the same candle: buy (sell) at market with M1's stop.

Context: **none**, or **htf** (the live bot's daily trend: daily Heikin Ashi colour and the 50-day EMA agree with the trade).

Exits (M3 uses its own target, with no stop moves): **2r** (everything at 2R) or **half** (the live bot's: half at 1R with the stop to entry, the rest at 2R). One trade at a time per variant. Cost $0.35 a trade. Positions are swing trades, not day trades: nothing is closed at 16:00, but anything open across a gap of more than two hours (a weekend) closes at the last candle's close.

Variants per timeframe: S1 4, S2 4, M1 4, M2 4, M3 6 (three levels by two contexts), M4 4, C1 4 = **30**. Timeframes: **15-minute** (the committed `data/xauusd_m15_*.csv.gz`) and **hourly** (`data/xauusd_h1_2008_2015.csv` and `data/xauusd_h1.csv`). 60 variants.

## Periods and the bar

* Data: Dukascopy gold bid, 2008 to Nov 2026.
* **Search 2008-2018**: per family and timeframe, the variant with the highest average R among those with at least 150 trades (15-minute) or 100 (hourly).
* **Hold-out 2019-2026, used once**: the pick passes with at least 100 trades (15-minute) or 60 (hourly), an average above zero with a one-sided t-test p < 0.05 / 14 (seven families on two timeframes), and a positive average in both 2019-22 and 2023-26.
* hypotheses_tested rises by 60, from 1,563 to 1,623 (recorded in research/README.md only).

## What goes into the bot

As with round 42, Bradley asked for these to be in the bot for testing, so every family's pick on each timeframe is tracked live whether or not it passes: silently, by `srsmc_live.py` every hour on Twelve Data's 15-minute gold (hourly candles are built from them), with the research code itself, so the live record measures exactly the tested rules. Closed trades are journalled under their own strategy names in nursery tier `candidate` and posted only to the staff channel #candidate-tracking. A pick that passes the hold-out is proposed as a nursery candidate; one that fails is labelled a failed test on its cards.

## Amendment (3 Dec 2026, after the first run): a minimum risk for market fills

The first run had one 15-minute S1 trade whose next open landed a fraction of a cent above its stop, so its cost in R was in the millions and it swamped the hold-out average (-64 million R). That is an artefact, not a trade anyone could take, so every fill with less than $0.20 (the stop buffer) between entry and stop is skipped, in every family, and the round was run again. No pick changed; the S1 and S2 averages moved by a few hundredths of an R. The results below are the second run; the first run's picks were the same.

## Results

Hold-out 2019-2026; the bar is p < 0.0036 with a positive average in both halves.

| Timeframe | Family | Pick | Search avg R (n) | Hold-out avg R (n) | p | 2019-22 | 2023-26 | Pass |
|---|---|---|---|---|---|---|---|---|
| 15m | S1 channel break | none, 2R | -0.386 (15,414) | -0.303 (11,893) | 1.00 | -0.348 | -0.259 | no |
| 15m | S2 channel rejection | htf, 2R | -0.327 (6,159) | -0.270 (4,775) | 1.00 | -0.343 | -0.196 | no |
| 15m | M1 BOS | none, 2R | -0.045 (2,498) | -0.022 (1,986) | 0.78 | -0.017 | -0.027 | no |
| 15m | M2 CHoCH | none, 2R | -0.052 (1,841) | -0.033 (1,446) | 0.83 | -0.060 | -0.007 | no |
| 15m | M3 Fibonacci | none, 0.618 | -0.223 (2,656) | -0.214 (1,978) | 1.00 | -0.247 | -0.182 | no |
| 15m | M4 gap with structure | none, 2R | -0.617 (13,446) | -0.546 (10,150) | 1.00 | -0.622 | -0.471 | no |
| 15m | C1 both agree | htf, 2R | -0.044 (1,006) | +0.017 (786) | 0.36 | -0.111 | +0.135 | no |
| 1h | S1 channel break | none, 2R | -0.203 (4,089) | -0.220 (3,133) | 1.00 | -0.254 | -0.187 | no |
| 1h | S2 channel rejection | htf, 2R | -0.243 (1,555) | -0.209 (1,257) | 1.00 | -0.236 | -0.180 | no |
| 1h | M1 BOS | none, 2R | -0.015 (1,068) | -0.003 (821) | 0.53 | -0.067 | +0.060 | no |
| 1h | M2 CHoCH | htf, 2R | +0.159 (229) | -0.012 (170) | 0.55 | -0.217 | +0.147 | no |
| 1h | M3 Fibonacci | none, 0.705 | -0.149 (778) | -0.113 (543) | 0.97 | -0.056 | -0.166 | no |
| 1h | M4 gap with structure | none, 2R | -0.503 (3,572) | -0.420 (2,469) | 1.00 | -0.514 | -0.325 | no |
| 1h | C1 both agree | none, half | -0.004 (888) | -0.038 (687) | 0.86 | -0.112 | +0.035 | no |

**0 of 14 pass.** Every variant is in `srsmc_results.json`.

**Verdict:** neither indicator gives gold an edge after costs as a rule. The structure breaks (M1, M2, C1) are close to break-even, which is what a coin flip with a 2R target costs; the hourly CHoCH with the daily trend looked good in 2008-18 (+0.16R) and did not hold. The channel trades lose clearly: the channels are narrow (5% of the 300-candle range is often $15-40 on gold), so a stop at the far side is small and $0.35 of costs is a large share of it. The script's gaps have no minimum size, so most M4 trades risk well under a dollar and lose about half an R to costs alone.

All 14 picks are tracked silently by `srsmc_live.py` (`srsmc-live.yml`, hourly at :50), labelled as failed tests with their hold-out averages in nursery.json, cards in #candidate-tracking only. hypotheses_tested rises by 60, from 1,563 to 1,623 (recorded in research/README.md only).
