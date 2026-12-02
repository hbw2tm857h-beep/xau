# Round 42: The Inner Circle Trader's models on 5-minute gold

Pre-registered on 1 Dec 2026, before any 5-minute candle was read. Amended the same day, still before any 5-minute candle was read, to use ICT's own stop management (episode 41) in place of a plain 2R exit. Code: `ict_lab.py` (rules and simulator), `ict_round.py` (this round), data from `ict_fetch_m5.py`.

## Why

Bradley asked for every video on The Inner Circle Trader's YouTube channel (Michael J. Huddleston, @InnerCircleTrader) to be gone through, and for as much of the teaching as possible to be applied to the gold bot for testing.

The channel had 927 uploads on 1 Dec 2026 (756 videos, 165 live streams, 6 shorts), about 652 hours in all. The English captions of the videos are read by machine: every transcript is searched for the concepts below, and the passages that define them (times, levels, entries, stops, targets) are read in full. The core teaching series were read first: the 2022 mentorship (41 episodes and its reviews), the Core Content months, the 2024 mentorship lectures and the OTE pattern series. Transcripts are kept locally and never committed, because they are ICT's work.

Aurum round 7 (`aurum/smc.py`) already tested SMC and ICT ideas as hourly conditions (gold: 0 of 32 setups passed). This round differs in three ways: the timeframe ICT teaches (5-minute candles), ICT's own entry models as complete trade plans rather than single conditions, and the times and levels as he gives them for spot gold, which he trades on forex hours.

## What the teaching says, and the rule used

All times are New York time. The trading day runs 18:00 to 17:00 and its "midnight open" is the first price at or after 00:00.

| Concept | ICT's words (paraphrased from the transcripts) | Rule |
|---|---|---|
| Kill zones | "Seven o'clock in the morning to ten o'clock, that's your New York open kill zone" for forex; 8:30-11:00 is for index futures. London open is 2:00-5:00. | London 02:00-05:00, New York 07:00-10:00 |
| Liquidity | Buy stops rest above old highs, sell stops below old lows: the previous day's high and low, the Asia range, the London session's range. | Previous day's high/low, the 20:00-00:00 range, and in New York the London range. A level counts only if nothing has traded through it since its range ended. |
| Sweep | Price runs the stops above a high (below a low). | A candle in the kill zone trades beyond a resting level |
| Market structure shift with displacement | "Sell side taken, shift in market structure, it rallies up... you have the fair value gap." | Within 24 candles of the sweep, a close beyond the last short-term swing on the other side (a swing is a candle whose high is above both neighbours), with a fair value gap in the new direction formed between the sweep and the shift |
| Fair value gap | Three-candle imbalance: candle 3's low above candle 1's high (bullish). | At least 0.1 of the 5-minute ATR wide |
| Entry | "If it dropped down into that, just touch that level, that would have been enough for me to go long." | A limit at the gap's near edge, live for 12 candles |
| Stop | Above the high (below the low) that ran the liquidity. | The sweep's extreme, plus $0.20 |
| Daily bias | Where the day is likely to reach: premium and discount of the dealing range, closes beyond the previous day's range, failed runs. | Two versions, below |
| Power of three (AMD) | Accumulation, manipulation (the Judas swing against the day's direction), distribution; buy "at or just below" the midnight open on a bullish day. | Longs only below the midnight open, shorts only above |
| Silver bullet | 03:00-04:00, 10:00-11:00 and 14:00-15:00: the first fair value gap in the hour, toward liquidity. | Below |
| Macros | Short algorithmic windows: 08:50-09:10, 09:50-10:10, 10:50-11:10, 13:10-13:40, 15:15-15:45. | Below |
| OTE | The 62-79% retracement of the displacement leg, 70.5% the sweet spot. | Below |
| Breaker and unicorn | The breaker is the last opposite candle at the swing that is broken; a unicorn is a breaker that overlaps a fair value gap. | Below |
| SMT divergence | Correlated markets disagree at a sweep: gold makes the new low and silver does not. | Below |
| Judas swing | In London, the false move through one side of the Asia range before the real move. | Below |
| Stop management | "If it moves 50% of the expected range your stop loss can move 25%... when price moves to 75% of the targeted range the stop goes to break even, period." | The **ict** exit, below |
| Day trades | The model is a scalp; partials at the first liquidity; day trades are flat by the afternoon. | Everything still open at 16:00 is closed |

## Context filters (every family is run with each)

* **none**
* **bias**: ICT daily bias from the last two completed days. A close above the earlier day's high points up and below its low points down. A run above the earlier high that closes back inside points down; below the low and back inside points up. An inside or outside day gives no bias.
* **htf**: the live bot's daily trend (daily Heikin Ashi colour and the 50-day EMA agree): ICT's "higher-timeframe order flow".
* **pd**: premium and discount of the 20-day dealing range (IPDA's 20-day look-back): longs below its midpoint, shorts above.

## The seven families (64 variants)

* **F1 2022 mentorship model**: sweep, shift with displacement, limit at the gap's near edge, stop at the sweep's extreme, in either kill zone. Context (4) x power of three on or off (2) x exit (2) = 16.
* **F2 Silver bullet**: in each silver bullet hour, the first fair value gap whose middle candle is inside the hour, provided a resting level lies beyond it in its direction at least 2R away. Limit at the near edge until the hour ends; stop beyond the gap's first candle. Context x exit = 8.
* **F3 OTE**: after F1's sweep and shift, a limit at the 70.5% retracement of the leg from the sweep's extreme to the leg's far end, live for 24 candles and cancelled if price reaches the target first; stop at the extreme; target the leg's end (0%) or the -27% extension. Context x target = 8.
* **F4 Unicorn**: after F1's sweep and shift, the breaker (the last opposite-coloured candle at or up to 5 candles before the broken swing) must overlap the displacement gap; limit at the overlap's near edge; stop at the extreme. Context x exit = 8.
* **F5 SMT**: F1, taken only when silver, at the same candle and the 12 before it, has not traded beyond its own matching level. Context x exit = 8.
* **F6 Macros**: the first fair value gap formed inside a macro window; limit at the near edge until 10 minutes after the window; stop beyond the gap's first candle. Context x exit = 8.
* **F7 Judas swing**: London kill zone only, the Asia range's two sides as the only levels, then as F1; target the other side of the Asia range (taken only when it is at least 1R away) or the **ict** exit. Context x target = 8.

Exits: **ict** (everything at 2R, with ICT's stop management from episode 41 of the 2022 mentorship: measure the range from entry to target; once price has covered 50% of it the stop is trimmed by a quarter of its distance, and at 75% it goes to breakeven) or **half** (the live bot's: half at 1R with the stop moved to entry, the rest at 2R). Targets of F3 and F7 use ICT's stop management too. Stop moves take effect from the next candle. A limit fills when a candle trades through it, at the limit or at the open if the candle opened beyond it. On the fill candle only the stop is checked. One trade at a time per variant. Cost $0.35 a trade, as in every gold round. Anything open at 16:00, or across a gap of more than two hours, closes at that candle's close.

## Periods and the bar

* Data: Dukascopy XAUUSD and XAGUSD bid, 1-minute files grouped to 5 minutes, 2016 to Nov 2026.
* **Search 2016-2021**: per family, the variant with the highest average R among those with at least 150 trades.
* **Hold-out 2022-2026, used once**: the chosen variant passes with at least 100 trades, an average above zero with a one-sided t-test p < 0.05 / 7, and a positive average in both 2022-23 and 2024-26.
* hypotheses_tested rises by 64, from 1,459 to 1,523 (recorded in research/README.md).

## Amendment 2 (1 Dec 2026, before any result was read): 15-minute gold first

Dukascopy serves each day's file in 10-20 seconds, so the 5-minute download on Actions had not finished one year after 36 minutes. The round therefore runs first on the committed 15-minute gold candles (`data/xauusd_m15_*.csv.gz`, the files rounds 33 and 34 used; ICT: "if you're going to day trade the daily range you're going to be using the 15 and 5 minute chart"). Everything above is unchanged except:

* The time limits are kept in minutes, not candles: a shift within 2 hours of its sweep (8 candles), entries live for 1 hour (4 candles; OTE 2 hours), SMT's look-back 1 hour.
* F5 (SMT) and F6 (macros) wait for the 5-minute data: the 15-minute silver file stops in 2018, and a 20-minute macro window cannot hold a three-candle gap on 15-minute candles.
* The bar stays p < 0.05 / 7, the stricter of the two.
* `python research/ict_round.py --m15` writes `ict_results_m15.json`. When the 5-minute data is complete, the full round runs as registered and both are reported.

## Amendment 3 (1 Dec 2026, after the 15-minute results): what is tracked live until the 5-minute round

On 15-minute candles four of the five families had no variant with 150 trades in 2016-2021, so they have no pick. Until the 5-minute round chooses, `ict_live.py` tracks every family, F5 and F6 included, in its plainest form on 5-minute candles: no context filter, ICT's stop management (F3 to the leg's end, F7 to 2R). These variants were fixed by the rules above, not chosen from results.

## Amendment 4 (2 Dec 2026, before any 5-minute result): Twelve Data instead of Dukascopy

On GitHub's runners Dukascopy took 3 hours 12 minutes for 2026's 5-minute gold alone, and it refused the live tracker's downloads too. The 5-minute history and the live candles therefore come from Twelve Data, the bot's own price feed (5,000 candles a request). Its terms bar redistribution and the repo is public, so `ict-round.yml` downloads the candles on the runner (`ict_fetch_td.py`, kept in the Actions cache, never committed), spends only the day's credits above a 300-credit reserve for the live bot, resumes the next day if it runs short, and commits only `ict_results.json` and the log. Periods, rules and the bar are unchanged; if Twelve Data's history starts after 2016, the search years are whatever it has before 2022, and that is reported. `ict_live.py` reads Twelve Data's last 3,000 5-minute candles of gold and silver each hour.

## Not counted as tests (descriptive)

1. How often the ICT bias day closes in the bias direction, and reaches the previous day's high (bullish) or low (bearish), against the base rates.
2. In which kill zone the day's high and low are made, against the share of hours each zone covers.
3. How often the new week opening gap's midpoint is traded back to in the same week.

## What goes into the bot

Bradley asked for the teachings to be applied to the bot for testing, so every family's chosen variant is tracked live whether or not it passes: silently, on Dukascopy's 1-minute feed grouped to 5 minutes, with closed trades journalled under their own strategy names and posted only to the staff channel #candidate-tracking. No member channel sees them. A family that passes the hold-out is also proposed as a nursery candidate; one that fails is labelled as a failed test on its cards, so the live record is read against the backtest it came from.
