# Strategy research (November 2026)

**Goal:** find a version of the gold Heikin Ashi strategy with a real edge, and a 70% win rate if possible, without curve-fitting.

## Method
- **Data:** about 64,000 Dukascopy XAUUSD H1 candles from 2016 to 2026 (`data/xauusd_h1.csv`, fetched by the *Fetch gold history* workflow). Weekend and flat candles are removed.
- **Costs:** $0.35 is charged on every trade.
- **Fills:** entries are stop orders. If a stop and a target both fall inside one candle, the stop is assumed to have been hit first.
- **Periods:**
  - TUNE, 2016 to 2022: settings were chosen here only.
  - VALIDATE, 2023 to 2024: checked without any re-tuning.
  - HOLDOUT, 2025 to 2026: looked at once, for the final pick.
- **Logging:** every combination tried is in `results.csv` (840 rows) and `results_stage3.csv`.

## Findings
| | Trades | Win | Avg R | PF |
|---|---|---|---|---|
| Video's rules, all 10 years | 482 | 36% | −0.00 | 1.00 |
| Asia-range breakout or fade (best of 336) | 523 | 54% | +0.04 tune, −0.01 validate | — |
| Trend pullback to the 20 EMA (best of 336) | 400 | 37% | +0.05 tune, −0.00 validate | — |
| **Chosen: HA + 4H agreement, half off at +1R, rest at +2R** | **460** | **57%** | **+0.13** | **1.30** |
| Chosen, holdout only (2025 to 2026) | 91 | 63% | +0.30 | 1.81 |

1. **The video's rules have no edge over 10 years.** The +0.06R seen earlier on 2 years of data was noise.
2. **Requiring the 4-hour Heikin Ashi candle to agree** made the signal profitable. It was positive at every nearby setting in both the tune and validate periods.
3. **Fixed take-profits beat the opposite-colour exit** on the same signals: +0.13R against +0.02R per trade.
4. **A 70% win rate is reachable, but only by giving up the edge.** Take-profit at +0.5R gave 70.5% winners and +0.01R per trade, which is break-even after costs. The best expectancy came at about 57% winners.
5. **The result holds as costs rise.** It's +0.08R per trade even at $0.80 costs.
6. **Not every year is positive.** 2017 (−7.5R) and 2019 (−4.6R) lost money. Expect losing stretches of 5 to 10R, and a worst drawdown of about 11.5R.

## Round 2 (same day): looking for more edge
Every idea was tested one at a time against the current rules on 2016–2024 only. An idea was kept only if it improved the average R by more than 0.02 in both the tune and validate periods without cutting trades below 60%. 2025–26 had already been viewed once, so it wasn't reused. Instead, **2008–2015 was downloaded as a new, untouched final test.**

- **36 single changes** (`round2.py`, `results_round2.csv`): stop placement, ATR stops, target and partial sizes, time stops, trailing, trend definitions, body size, room, freshness of the colour flip, 4H wick, daily and H1 ADX, volatility, trading hours, order expiry, breakout requirement and entry buffer. Only the entry buffer passed.
- **Entry buffer sweep and greedy combinations** (`round3.py`, `results_round3.csv`): a buffer of 0.3× H1 ATR looked best (+0.13R tune, +0.24R validate). No combination on top of it passed. Several improved both periods but halved the trade count, which is the usual sign of a lucky filter.

### Final test on 2008–2015, run once (`lockbox.py`)
| Rules | Trades | Win | Avg R | PF | Losing years |
|---|---|---|---|---|---|
| Video's original rules | 397 | 31% | −0.05 | 0.83 | 6 of 8 |
| **Current live rules** | **345** | **58%** | **+0.10** | **1.24** | **2 of 8 (−2.7R, −0.4R)** |
| Candidate (+0.3× ATR buffer) | 305 | 53% | +0.04 | 1.08 | 2 of 8 |

**Conclusions**
- The current rules held up on 8 years of data they had never seen. Combined over 2008–2026 that's 805 trades, 57% winners and +0.12R per trade after costs.
- The ATR-buffer "improvement" didn't survive the final test, so it was fitted to 2016–2024 and has been rejected. **The live bot is unchanged.**
- All data has now been looked at. From here, the honest test is **live forward results**, which the Friday scorecard tracks, and the **same rules on other markets** they were never tuned on.

## Round 3: do the gold rules work on other markets?
The exact live rules were run on 5 other markets they were never tuned on, over 2008–2026 (`cross_market.py`). Costs and entry buffer were fixed beforehand. The pass mark was +0.05R per trade or better, at least 300 trades, and a positive result in both 2008–16 and 2017–26.

| Market | Trades | Win | Avg R | Positive years | Result |
|---|---|---|---|---|---|
| **XAUUSD (reference)** | **839** | **59%** | **+0.16** | **15 / 19** | **pass** |
| XAGUSD (silver) | 788 | 51% | −0.09 | 4 / 19 | fail |
| EURUSD | 886 | 51% | −0.03 | 7 / 19 | fail |
| GBPUSD | 876 | 49% | −0.07 | 7 / 19 | fail |
| USDJPY | 896 | 52% | +0.01 | 9 / 19 | fail |
| AUDUSD | 862 | 50% | −0.04 | 7 / 19 | fail |

**Is gold's edge just the 2008–2026 bull market?** No (`gold_direction.py`):

| Gold trades | Trades | Avg R |
|---|---|---|
| Longs | 504 | +0.14 |
| Shorts | 310 | +0.12 |
| Gold's down years (2013–15, 2018, 2021–22, 2026) | 278 | +0.17 |
| Shorts in down years | 174 | +0.18 |

**Conclusions**
- **The edge is specific to gold.** It doesn't carry over to silver or the major currency pairs, so the bot stays gold-only. Adding the other markets would have added losing trades.
- **Within gold it's robust.** It works for longs and shorts, in up and down years, and in 15 of 19 years. Gold's tendency to trend smoothly once the daily, 4-hour and 1-hour timeframes line up seems to be what the rules capture.
- A pattern that worked on every market would have been stronger evidence. Gold-only means the live scorecard matters even more.

## Round 4: popular TradingView indicators (16 Nov 2026)
**Question:** do the best-known TradingView indicators add anything to the gold rules?

**What was tested** (`tv_indicators.py`, `round4_tradingview.py`, `results_round4_tradingview.csv`): 20 of the most popular **open-source** scripts, ported from their published Pine code with the **author's default settings** and no tuning on gold. They were SuperTrend, UT Bot Alerts, SSL Channel, Squeeze Momentum, WaveTrend, QQE MOD, Chandelier Exit, Range Filter, Hull Suite, HalfTrend, the LuxAlgo Smart Money Concepts structure (internal and swing), MACD, RSI, EMA 200, the Ichimoku cloud, Parabolic SAR, Stoch RSI, DMI and the Donchian midline. Each one was tested 3 ways, one at a time: as an H1 filter, as a 4H filter, and as a replacement for the Heikin Ashi trigger. That makes 60 tests.

Some scripts were left out. Protected and invite-only scripts don't publish their code. VWAP, MFI, OBV and Cipher B's money flow need volume, which spot gold doesn't have. The Nadaraya-Watson Envelope repaints, and Lorentzian Classification is a machine-learning model that would need fitting.

**Pass mark:** the same as round 2, which is better average R by more than 0.02 in both 2016–22 and 2023–24, while keeping at least 60% of the trades. Anything that passed was then checked on 2008–15 and 2025–26. Those periods had been seen before, but none of these indicators was chosen or set using them. To be adopted, a change had to beat the live rules in all four periods.

| Passed stage 1 | 2016–22 | 2023–24 | 2008–15 | 2025–26 | Verdict |
|---|---|---|---|---|---|
| Live rules (reference) | +0.094 | +0.088 | +0.104 | +0.299 | |
| **Ichimoku cloud, 4H** | **+0.136** | **+0.156** | **+0.168** | **+0.326** | **adopted** |
| Chandelier Exit, 4H | +0.117 | +0.208 | +0.129 | +0.343 | passed, not added (see below) |
| Hull Suite, H1 | +0.124 | +0.172 | +0.105 | +0.363 | flat on 2008–15 |
| Stoch RSI K/D, 4H | +0.146 | +0.294 | +0.126 | +0.398 | cuts 36% of trades; total R falls |
| WaveTrend trigger | −0.056 | +0.019 | −0.020 | +0.037 | worse than the live rules |

**Findings**
1. **None of the 20 indicators beat the Heikin Ashi trigger.** As triggers, all 20 did worse than the live rules over 2016–22. The best was the SMC swing structure at +0.085R, against +0.094R, and that came from only 34 trades.
2. **The Ichimoku cloud on 4H is a real improvement.** Over 2008–26 it removes 110 trades that averaged −0.17R. The average goes from +0.12R to +0.18R and total R from +97 to +125. It's better in 15 of 19 years. Dropping the same number of trades at random never matched the gain in 5,000 tries.
3. **Chandelier Exit 4H also passed, but it isn't stacked on top.** It measures the same thing (the 4-hour trend), and adding a second filter that was picked from the same 60 tests is how curve-fitting starts.
4. **Most H1 filters do nothing.** RSI, MACD, EMA 200, DMI and Donchian are within ±0.02R of the live rules. Gold's edge here comes from the timeframes agreeing, not from extra confirmations on the same hourly chart.
5. **Caveat:** 60 tests were run, so a few passes by luck are expected. The cloud passed four separate periods and fits the earlier finding that 4-hour agreement is where the edge comes from, but live results are still the real test.

## Round 5: everything else open-source (16 Nov 2026)
**Question:** is there any other open-source indicator, strategy or market relationship with a genuine edge on gold?

The live rules now include the 4H cloud check, so that's what every idea had to beat: 715 trades, +0.175R per trade and +124.8R over 2008–26. All settings were the authors' defaults, fixed before any result was seen. Because many more ideas were tried this round, the adoption bar was raised:
1. **Stage 1:** better average R by more than 0.02 in both 2016–22 and 2023–24, while keeping at least 60% of the trades.
2. **Stage 2:** also better in 2008–15 and 2025–26.
3. **Stage 3:** over 2008–26, total R must not fall. Dropping the same number of the live trades at random also had to match the gain in fewer than 0.1% of 10,000 tries.

### A–C: 77 more filters and triggers (`round5.py`, `tv_indicators2.py`, `results_round5.csv`)
- **A, 21 more TradingView indicators,** each tested as an H1 filter, a 4H filter and a trigger: Aroon, CCI, Williams %R, Vortex, TRIX, Fisher Transform, Elder Impulse, KAMA, Schaff Trend Cycle, Williams Alligator, Awesome Oscillator, Ultimate Oscillator, OTT, McGinley Dynamic, Coral Trend, Laguerre RSI, Pivot Point SuperTrend, LuxAlgo S/R with Breaks, EMA 9/21 cross, ZLSMA and Kijun-sen. Choppiness and "squeeze released" were tested as H1 and 4H regime filters. Every port was checked for lookahead.
- **B, calendar effects:** skip Mondays, skip Fridays, skip the 28th onwards, skip the US jobs-report Friday, and trade with the published intraday "hat" seasonality.
- **C, other markets:** a USD index built from EUR, GBP, AUD and JPY, tested on its 50-day trend, 20-day momentum and 4H Heikin Ashi colour, plus silver's daily trend and 4H colour.

| Result | |
|---|---|
| Passed stage 1 | 1 of 77: the **Vortex (14) H1 filter** |
| Vortex, all four periods | +0.161 / +0.188 / +0.180 / +0.374, against +0.136 / +0.156 / +0.168 / +0.326 |
| Vortex, stage 3 | **failed.** Random drops matched it 1.1% of the time (the limit was 0.1%), so it's not adopted |
| Best replacement trigger | Laguerre RSI at +0.036R in 2016–22, against +0.136R. All 21 were worse than Heikin Ashi |
| Calendar | none passed. Skipping Mondays helped 2023–24 (+0.235) but not 2016–22 (−0.005) |
| USD index and silver | none passed. All three USD filters made 2023–24 **worse** (by −0.03 to −0.11) |

So 41 popular indicators across rounds 4 and 5 have now been tested. The Ichimoku cloud is still the only one that adds anything. Gold's hourly edge comes from the timeframes agreeing, and more confirmation on top doesn't help.

### D: 10 well-known standalone strategies (`round5_standalone.py`, `results_round5_standalone.csv`)
**Pass mark:** a positive average in all four periods, profit factor above 1.15 and at least 100 trades.

| Strategy | Trades | Win | Avg R | PF | 2008–15 | 2016–22 | 2023–24 | 2025–26 | |
|---|---|---|---|---|---|---|---|---|---|
| Turtle System 1 (20/10) | 215 | 38% | +0.03 | 1.07 | −0.04 | −0.02 | +0.12 | +0.55 | fail |
| Turtle System 2 (55/20) | 86 | 36% | +0.51 | 1.96 | +0.24 | +0.19 | +0.67 | +4.47 | too few trades |
| Connors RSI-2 | 172 | 62% | +0.01 | 1.01 | +0.13 | −0.18 | −0.14 | +0.27 | fail |
| Bollinger reversion (20, 2) | 171 | 65% | −0.19 | 0.82 | −0.03 | −0.22 | +0.10 | −1.25 | fail |
| NR7 breakout | 700 | 49% | +0.09 | 1.23 | +0.20 | −0.01 | −0.09 | +0.13 | fail |
| **Inside-day breakout** | **726** | **49%** | **+0.10** | **1.32** | **+0.12** | **+0.04** | **+0.06** | **+0.27** | **pass** |
| Turtle Soup | 208 | 33% | −0.02 | 0.97 | +0.00 | +0.04 | −0.15 | −0.28 | fail |
| Golden/death cross (50/200) | 25 | 28% | +4.46 | 2.48 | | | | | too few trades |
| London opening range breakout | 4,872 | 37% | −0.06 | 0.91 | −0.06 | −0.09 | −0.09 | +0.08 | fail |
| Eastern-hours long (00–08 UTC) | 4,835 | 49% | −0.01 | 0.96 | −0.01 | −0.01 | +0.01 | +0.02 | fail |

Mean reversion (RSI-2, Bollinger) loses on gold, and so do opening-range and time-of-day trades. The long-term trend followers (Turtle 55/20, 50/200 cross) made money but traded too rarely to judge.

**Inside-day breakout checks** (`round5_insideday_checks.py`):
- **Costs:** it makes +0.06R per trade at $0.80 costs and breaks even at about $1.50.
- **Years:** 13 of 19 were profitable. The worst was 2017 at −9.6R.
- **Direction:** buys and sells both work.
- **Days that break both sides:** 153 of them, already booked as full losses.
- **Similar setups:** an inside day that's also NR7 makes +0.12R, and NR4 makes +0.05R, so the idea isn't a cliff edge.
- **Luck test:** t-stat 2.8. Only 0.34% of bootstrap resamples have an average of zero or less.

**Alongside the trend setups:** monthly results are almost uncorrelated (0.08). Over 2008–26:

| | Total R | Biggest drop | Sharpe (annual) |
|---|---|---|---|
| Trend setups only | +123.5 | 11.7R | 0.95 |
| Both, same size | +195.2 | 23.3R | 1.10 |
| **Both, inside-day at half size (adopted)** | **+159.4** | **17.2R** | **1.09** |

**Adopted:** the inside-day breakout is now a second, separate setup in `signals.py` and in the MT5 EA (version 2.20). It has its own alerts, sizes at half the normal risk, and has its own line in the weekly scorecard. The trend rules are unchanged. The live code reproduces the research trade for trade, apart from the warm-up period. That check caught a bug: US holiday sessions close early, and the first version missed those day closes.

**Caveats:** it's a thin edge (+0.10R). It's sensitive to costs, so check your broker's spread on gold. It needs the broker's daily candles to close at 17:00 New York. On a small account the daily range is often too wide for half-percent risk at 0.01 lots.

## Round 6: six pre-registered ideas, and a look at the split (17 Nov 2026)

`round6.py`, `results_round6.csv`, `round6b_allocation.py`, `results_round6b_allocation.csv`

By this point `results*.csv` records **1,063 tested configurations**. At a nominal p<0.05 about 53 of those would look good by luck alone, so this round deliberately tested *six* ideas rather than hundreds, each with a mechanical reason, and paid the Bonferroni price for six (p<0.0083).

Two came from something the data said. The four context checks are information only, and the grade built from them is **inverted**: grade A averages +0.12R over 235 trades against grade B's +0.20R over 475. That is not mysterious once you look at how the grade is built — `h4` is a hard filter, so it contributes a guaranteed point and the grade is really out of three, with A requiring `session`, `adx` and `atr_band` all to pass. The backtest already says that requiring `session` or `adx` **hurts**. Grade A selects for two conditions known to be mildly harmful. So the obvious question was whether their *complements* help.

| Test | tune 2016-22 | val 2023-24 | kept | p | Verdict |
|---|---|---|---|---|---|
| BASELINE live rules | +0.156 | +0.156 | — | — | 721 trades, +0.181R all-period |
| H1 outside-hours only (20-07 UK) | +0.190 | **-0.020** | 61% | 0.103 | no |
| H2 quiet trend only (ADX < 20) | **-0.027** | +0.187 | 34% | 0.067 | no |
| H3 room-aware target | -0.017 | -0.046 | 104% | 1.000 | no |
| H4 skip after a losing trade | -0.012 | +0.096 | 86% | 0.095 | no |
| H5 stop at the signal candle (swing=1) | -0.115 | -0.251 | 130% | 1.000 | no |
| H6 stop at two candles (swing=2) | +0.004 | -0.093 | 108% | 1.000 | no |

**None passed.** What the round is actually worth:

- **The inverse filters don't work either.** H1 and H2 each look good in three of four periods and fail the fourth, with H2 keeping only a third of the trades. The grade is a poor signal, but its complement is not a good one. The right conclusion is that these checks carry little information in either direction, not that they should be flipped.
- **The 5-bar swing stop is doing real work.** H5 is the most decisive result here: stopping at the signal candle alone collapses the edge from +0.181R to **+0.013R** while *increasing* trades from 721 to 935. H6 (two candles) lands in between at +0.138R. Stop width is not a free parameter, and the current setting is well chosen.
- **Capping the target at a nearby level costs money.** H3 is mildly worse everywhere, so the winners that run straight through a daily level more than pay for the ones that stall at it.
- **Losses don't usefully cluster.** H4's validate period flatters it, the tune period does not.

### Round 6b: is the inside-day setup sized right?
Not another pattern search: one parameter over two already-validated return streams. Monthly correlation between the two strategies is **+0.091**, which independently confirms they are near-uncorrelated.

| Inside-day weight | Total | Max DD | Return/DD | Sharpe |
|---|---|---|---|---|
| 0.00 (trend only) | 130.6 | 12.2 | **10.70** | 0.999 |
| 0.25 | 149.1 | 15.2 | 9.79 | 1.095 |
| **0.50 (live)** | 167.6 | 18.3 | 9.18 | 1.143 |
| 0.75 | 186.1 | 21.3 | 8.75 | **1.154** |
| 1.00 | 204.6 | 24.4 | 8.37 | 1.142 |
| 1.50 | 241.7 | 31.1 | 7.77 | 1.093 |

Sharpe sits on a flat plateau from 0.5 to 1.0 and peaks at 0.75 by **0.011**, which is noise across 224 months — and it is a re-read of the same 18 years the weight was originally chosen on, not a new test. Return-over-drawdown actually prefers trend-only. **No change recommended:** 0.5 is a defensible point on a flat curve, and the honest summary is that the two objectives disagree, so the setting is a preference about drawdown rather than a number to optimise.

### Where that leaves things
All the gold data has been seen, so nothing here can be adopted on backtest evidence. Round 6 produced no candidate, and round 6b produced no change. The remaining honest routes to more edge are (1) forward live evidence, which the `nursery.json` tiers and `gate()` now collect, (2) the feature ledger, which from now on stores every hour the bot evaluates so later questions are answered from recorded features rather than re-derived, and (3) execution quality, which H1 data cannot measure.

## Round 7: does the edge read structure, or the return distribution? (18 Nov 2026)

`round7_synthetic.py`, `results_round7.csv`

A backtest can look good because a strategy genuinely reads market structure, or because its payoff shape happens to suit the return distribution. Rounds 1–6 never separated those. This does.

**The shuffle test.** Take the real 113,133 hourly candles, keep each candle's shape and its exact return, and replay them in random order. Trends, daily levels, session effects and every sequence the rules are supposed to read are destroyed; the return distribution, each bar's own volatility and the cost model are untouched. Then run the live rules.

| | Trades | Avg R |
|---|---|---|
| Real history | 721 | **+0.181** |
| 30 shuffled histories | median 819 | mean **−0.036** (sd 0.038, best +0.079) |

**None of the thirty reached the real result** (p = 0.032), and the real figure sits **5.7 standard deviations** above the shuffled mean. Destroying the order of the candles destroys the edge, and the shuffles land slightly *negative* — which is what a cost-paying strategy should do on a structureless series. This is the strongest evidence in the project that the rules read genuine sequence rather than exploiting the shape of gold's returns.

Note the trade count rises under shuffling (819 vs 721): with the sequence broken, more candles pass the trigger and fewer setups get cancelled by a colour flip. The real market produces *fewer but better* setups.

**The random-walk control, and why it does not work.** The intent was a second null: generate GBM at 75% annualised volatility and run the same rules on a series with nothing to read. It cannot do that job, and the reason is worth recording so nobody repeats it. A GBM cannot be driftless in both measures at once:

- a martingale in **price** (`px *= 1 + e`) carries log drift −σ²/2, which over 113k hours is a ~97% decline. That is a real downtrend, and the rules shorted it for **+0.091R**.
- a martingale in **log price** (`px *= exp(e)`) carries arithmetic drift +σ²/2 by Jensen, an uptrend over the same span, which measures **+0.034R** at zero cost and **+0.026R** with cost.

One artifact for its mirror image. A trend follower reads price levels, so whichever measure you pin, the other drifts and the rules pick it up. The shuffle test has no such problem, because it uses gold's own returns and assumes nothing about drift. **Test A is the null that counts; test B is kept only as a record of why a parametric control is the wrong tool here.**

## Round 8: the multiple-testing haircut (18 Nov 2026)

`round8_multiple_testing.py`, `results_round8.csv`

Round 6 noted that 1,063 recorded configurations means ~53 would look good by luck at a nominal 5% threshold. That was an argument; this measures it, using the Deflated Sharpe Ratio (Bailey & López de Prado, *Journal of Portfolio Management* 40(5)) and the equivalent haircut in Harvey & Liu, *Backtesting* (SSRN 2345489).

The False Strategy Theorem: run N skill-free backtests and the best still posts a respectable Sharpe, purely from the spread of the trials. Its expected value is `sqrt(V[SR]) · [(1-γ)·Z(1-1/N) + γ·Z(1-1/(Ne))]`. That, not zero, is the bar a real strategy must clear.

V[SR] is normally the input nobody has, because failed backtests get deleted. This project logged **1,070** of them, so it is measured rather than assumed. Each trial's tune-period average R is divided by the live per-trade standard deviation, which is fair because every trial shares the same 1R-stop / 2R-target payoff shape.

**Compared on a like basis.** The trials were all scored on the tune period, so the candidate is too: tune-period per-trade Sharpe **0.1464** on 250 trades. (Whole period: 0.1694 per trade, ~1.05 annualised. Comparing that against the spread of 250-trade trials would pit a precise estimate against noisy ones and is wrong.)

| N independent trials | E[max SR] under no skill | as a share of the observed 0.1464 | DSR |
|---|---|---|---|
| no selection | 0.0000 | 0% | 0.989 |
| 10 | 0.2445 | 167% | 0.061 |
| 50 | 0.3535 | 241% | 0.001 |
| 100 | 0.3930 | 268% | 0.000 |
| 1,070 | 0.5085 | 347% | 0.000 |

**The in-sample Sharpe does not survive.** At just ten independent trials, the expected best result under no skill already exceeds what the rules actually achieved on the tune period. At the full trial count, luck alone would be expected to produce three and a half times the observed figure. Restricting V[SR] to variants of the adopted rules (dropping the unrelated `asia` and `pullback` sweeps) makes it harsher still, because rounds 4–5's indicator variants scatter more widely than those tightly clustered sweeps.

**What this does and does not say.** It says the backtest's in-sample Sharpe is worth approximately nothing as evidence, and that any future idea selected on in-sample performance should be assumed worthless until confirmed out of sample. It does not say the strategy has no edge, because two pieces of evidence of an entirely different kind sit outside a selection-bias calculation:

- the **sealed 2008–15 lockbox**, opened once, where the adopted rules held (345 trades, 58% winners, +0.10R) and a competing candidate was rejected
- **round 7's shuffle test**, where destroying the candle order destroyed the edge (0 of 30, 5.7 standard deviations). Selection bias cannot explain why the order of the bars matters.

One caveat cuts the strategy's way and is not resolved: V[SR] is the *observed* spread, which mixes estimation noise with real differences in strategy quality, while the theorem wants the spread under no skill. To the extent some trials were genuinely better or worse, V[SR] is overstated here.

**The practical consequence** is the nursery (`nursery.json`) and the gate, which were already built on exactly this reasoning: a backtest result earns a candidate slot and nothing more, and promotion requires live out-of-sample trades. Round 8 is the number that justifies that policy.

## Round 9: four new entry mechanisms (18 Nov 2026)

`round9_entries.py`, `results_round9.csv`

### What was already ruled out

"Try other entries" had largely been done, and it is worth stating before proposing anything: **672 of the 1,070 recorded trials were non-Heikin-Ashi entries, and both families lost money.**

- `asia`, 336 configs, mean tune avg R **−0.085**: Asia-range breakout at London *and* fade mode, which is a failed-breakout reversal, across range filters, trend filters and stop placements.
- `pullback`, 336 configs, mean tune avg R **−0.063**: daily trend + the right side of EMA50 + dip to EMA20 + Heikin Ashi confirmation.

Round 5 then ran ten well-known standalone systems and nine failed: Turtle 1 and 2, Connors RSI-2, Bollinger reversion, NR7 breakout, Turtle Soup, golden/death cross, London opening-range breakout, Eastern-hours long. Only the inside-day breakout passed.

So **mean reversion, failed breakouts, opening-range, channel breakout and moving-average crosses are tested and dead on this instrument.** Proposing them again would re-run a failed experiment and add to the multiple-testing bill.

### The four ideas and the results

| Test | Trades | Avg R | All four periods positive | p | Verdict |
|---|---|---|---|---|---|
| E1 H1 inside bar | 11,558 | **−0.200** | no | 1.000 | no |
| **E2 4H Heikin Ashi trigger** | **526** | **+0.143** | **yes** | **0.0017** | **PASS** |
| E3 rolling 12h squeeze breakout | 2,636 | −0.010 | no | 1.000 | no |
| E4 Sunday gap fill | 81 | −0.224 | no | 1.000 | no |

**E1 is the informative failure.** The inside-day setup is a volatility contraction on D1 and it works; the identical mechanism on H1 loses 0.2R per trade across 11,558 trades. The mechanism does not survive the timeframe change, which is a useful constraint on how it is understood: the daily inside bar is probably about the *daily* decision cycle, not about compression in general.

**E2 passed**: the project's own trigger, read on the 4-hour candle instead of the hourly one, with the daily trend still required. Positive in all four periods, strongest in the two most recent, 526 trades at +0.143R.

### How much E2 is actually worth

It had to be checked against the obvious objection — that it is the live strategy in slow motion:

| | E2 vs the live trend rules |
|---|---|
| Monthly return correlation | **+0.395** |
| Signals within 4 hours of a live signal | 13% |
| Same calendar day | 21%, and **always the same direction** |

It is not a duplicate: 87% of its signals fire at times the live rules do not. But it is not independent either. Both require the daily trend to agree, so the two can never take opposite sides, and +0.395 is far from the inside-day's +0.09 that made running two strategies worthwhile. Its per-trade edge is also slightly below the live rules' +0.181R.

Two further cautions. Both E2 and the live rules show their strongest results in 2025–26, when gold trended hard; that flatters any trend follower and is a regime, not a skill. And per round 8, the in-sample figure carries little weight on its own with 1,070 trials recorded — the four-period consistency is the only in-sample evidence worth anything.

**Conclusion: E2 earns a nursery candidate slot and nothing more.** It is a real, distinct trade stream with a positive expectation across every period tested, selected under a pre-registered Bonferroni-corrected rule. It is also correlated with something already live, so its portfolio contribution is modest, and all its evidence is in-sample. Tracking it silently on live data is exactly what the candidate tier exists for.

## Round 10: the gold strategies on 21 other markets (19 Nov 2026)

`round10_markets.py`, `results_round10_markets.csv`, `round10_btc_checks.py`, data in `data/markets/`

**Why:** gold alone gives about one trend setup and 0.7 inside-day setups a week. More markets would mean more signals, but only if the edge travels. This is also the cleanest test left in the project. None of the three strategies was ever tuned on any of these markets, so every result is out of sample for the rules. That's a different kind of evidence from the in-sample Sharpe that round 8 discounted.

**Pre-registered:**
- **Strategies:** the live trend rules (with the cloud), the inside-day breakout and the 4-hour trigger, nothing re-tuned.
- **Markets (21):**
  - FX: EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF, NZDUSD, EURJPY, GBPJPY, EURGBP, AUDJPY
  - Silver, WTI and Brent oil
  - Indices: S&P 500, Nasdaq 100, Dow, DAX, FTSE, Nikkei
  - Bitcoin
- **Data:** Dukascopy H1, 2008 to now. Indices start between 2011 and 2013, with some quarters of 2013 missing; Bitcoin starts in 2017.
- **Costs:** a share of price per market, 1 to 10 basis points (gold is 1.75). Gold's three $0.30 buffers are scaled by each market's typical hourly range (ATR).
- **Pass mark, 63 tests:**
  - at least 150 trades and at least +0.05R per trade
  - positive in every period with 10 or more trades, with at least 3 such periods
  - p < 0.05/63 = 0.0008

### Results
| | trend | inside-day | 4-hour |
|---|---|---|---|
| **Gold (reference)** | +0.192 ✔ | +0.111 (p 0.0011) | +0.149 ✔ |
| 11 FX pairs | best AUDJPY +0.075 (p 0.03) | best USDJPY +0.121, but 2023–24 negative | best NZDUSD +0.036 |
| Silver | −0.028 | +0.063 | +0.018 |
| WTI / Brent | −0.039 / +0.056 | **+0.130** (2025–26 −0.002) / +0.073 | +0.041 / +0.002 |
| S&P / Nasdaq / Dow | +0.007 / +0.033 / −0.023 | +0.005 / +0.016 / −0.050 | +0.023 / **+0.181** (p 0.0012) / +0.012 |
| DAX / FTSE / Nikkei | +0.063 / −0.023 / **+0.126** (p 0.0033) | −0.001 / −0.160 / +0.087 | +0.056 / −0.072 / −0.005 |
| **Bitcoin** | **+0.185 ✔** | **+0.210 ✔** | +0.166 (p 0.012) |

**2 of 63 passed, both on Bitcoin.** Even the gold reference's own inside-day setup misses at this bar (p 0.0011), which shows how strict it is. Near misses that are positive in every period but not significant after correction: Nikkei trend (p 0.0033) and Nasdaq 4-hour (p 0.0012). FX is dead for all three strategies, as round 3 found for the trend rules.

### The Bitcoin checks (`round10_btc_checks.py`)
| | trend | inside-day |
|---|---|---|
| As tested (gold's trading hours, 5 bp) | +0.185 | +0.210 |
| Costs at 10 bp / 20 bp | +0.159 / +0.107 | +0.191 / +0.152 |
| Fills at the open after a gap | +0.191 | |
| 24/7 data, weekend signals included | +0.112 (p 0.014) | +0.062 (p 0.096) |
| **Weekday signals, trades tracked through weekends (realistic)** | **+0.180, 375 trades, p 0.00078** | +0.170, but 2025–26 −0.023, p 0.009 |
| Shuffle test (20 shuffles) | 0/20 reached it, 5.0 sd | 0/20, 2.9 sd |
| Years positive | 9/10 | 10/10 |
| Buys / sells | +0.217 / +0.124 | +0.255 / +0.159 |
| Monthly correlation with gold trend / inside-day | −0.03 / +0.08 | |

- **The weekend matters.** Weekend Bitcoin signals are weak, and the inside-day passed only because the first test dropped weekend candles. A live bot would still be holding trades through the weekend.
- **Realistic test:** take signals only in gold's trading hours, but manage open trades on every candle. The trend rules still pass under that; the inside-day setup doesn't.
- **What remains:** the trend rules on Bitcoin read real sequence (the shuffle destroys the edge), are positive in 9 of 10 years, and are uncorrelated with gold. The data is shorter (2017 on), and 2017–2026 was mostly a bull market, though shorts made money too (+0.124R).

**Adopted as a shadow strategy, `btc_trend`:** Bitcoin trend setups are alerted in Slack, marked as paper with no position size, and judged by the weekly gate on live trades. Promoting it to sized is your decision. In `signals.py` it runs as an extra market: same code, its own saved state, weekday signals only, weekend candles kept, $7.50 entry buffer (gold's $0.30 × the ATR ratio over the last 12 months) and $30 costs (about 5 bp). Run through the live code with the research settings, it reproduces the research exactly (375 trades, +0.208R before costs). Gold's trades are unchanged.

Not done: the MT5 EA still trades gold only.

## Round 11: published anomalies from SSRN and the literature (19 Nov 2026)

`round11_literature.py`, `results_round11_literature.csv`, `round11_noise_checks.py`

**Sources:** SSRN, journals and quant-research sites (Quantpedia, Concretum, QuantifiedStrategies, university repositories). Reddit could not be read: it blocks this tool's crawler and returns 403 to direct requests, and getting around that would break its access terms. Every idea found was checked against the 1,137 configurations already tested.

**Not tested, with reasons:**
- **Gold in September and November (Baur 2013):** monthly seasonality that failed the original study's own data-snooping test (Quantpedia, SSRN 3202658).
- **Monthly gold moving-average and momentum timing:** no new signals, and it overlaps the trend rules.
- **Pre-FOMC drift (Lucca & Moench):** shown for stocks, with no solid evidence for gold.
- **London-fix price pressure (Caminschi & Heaney):** needs minute data, and the fix method changed in 2015.
- **Every Reddit and TradingView "gold strategy" the searches surfaced:** no testable rules or track record.

**Nine pre-registered tests** (rules as published, adapted to hourly candles; results in basis points after costs; p < 0.05/9 = 0.0056):

| Test | Source | Per week | Net bp | 2008–15 | 2016–22 | 2023–24 | 2025–26 | Years + | p | |
|---|---|---|---|---|---|---|---|---|---|---|
| L1 Gold intraday momentum | Gao, Han, Li & Zhou (JFE 2018) | 3.9 | −2.2 | −2.5 | −2.3 | −0.9 | −2.0 | 1/19 | 1 | no |
| L2 Bitcoin intraday momentum | Shen, Urquhart & Wang | 6.0 | −4.9 | | −5.6 | −4.6 | −3.7 | 1/10 | 1 | no |
| L3 Bitcoin 21–23 UTC long | Padyšák & Vojtko | 6.3 | +2.2 | | +2.6 | +4.1 | **−1.0** | 7/10 | 0.098 | no, faded after publication |
| L4 Bitcoin Monday Asia open | Concretum (2025) | 1.0 | +37.7 | | +40.8 | +41.1 | +25.2 | 8/10 | 0.019 | near miss |
| L5 Gold long between the London fixes | Bell (SSRN 6077836) | 5.0 | +3.3 | +2.5 | +2.4 | +6.9 | +5.9 | 12/19 | 0.007 | near miss |
| L6 Noise-area momentum, gold | Zarattini, Aziz & Barbon (SSRN 4824172) | 10.1 | −2.1 | −3.2 | −1.7 | −0.6 | +0.3 | 4/19 | 1 | no |
| L7 Noise-area momentum, Bitcoin | same | 11.9 | −1.0 | | −1.4 | +0.7 | −1.8 | 5/10 | 0.66 | no |
| **L8 Noise-area momentum, Nasdaq 100** | **same** | **3.0** | **+5.7** | **+5.8** | **+5.4** | **+5.2** | **+7.5** | **14/15** | **0.000008** | **PASS** |
| L9 Bitcoin at a 20-day high or low | Padyšák & Vojtko (SSRN 4081000) | 1.6 | +26.4 | | +36.7 | +27.3 | −3.1 | 7/10 | 0.032 | no |

**What the round says:**
- **Gold and Bitcoin show no edge in any of these intraday mechanisms.** Intraday momentum and the noise-area breakout both lose on gold and Bitcoin, though both are documented on stock indices. Nothing here argues against the existing gold rules: it says gold's edge is multi-timeframe trend, not intraday flow.
- **Published edges fade.** The Bitcoin 21–23 UTC effect is negative in 2025–26, the main period after its 2022 publication.
- **The pass replicates the paper's own claim.** The noise-area method was published on US index ETFs, and on the Nasdaq it holds on hourly candles in every period.

**Nasdaq noise-area stress tests (`round11_noise_checks.py`):**
- **Costs:** +4.7 bp at 2 bp costs and +3.7 bp at 3 bp, still positive in every period.
- **Direction:** buys +7.2 bp (15 of 15 years positive), sells +4.1 bp.
- **Shuffle test:** 0 of 20 shuffles reached it, about 9 standard deviations below the real result.
- **Risk:** daily Sharpe 1.59 a year, worst drop 650 bp.
- **S&P 500 (the paper's original market):** +2.6 bp, positive every period, p 0.0075.
- **Dow:** fails (−0.4 bp).

**Re-test on live-matchable candles (`round11_noise_30.py`).** A live feed (QQQ on Twelve Data) gives hourly candles from the 09:30 open, not on the hour, so the rules were re-run on 30-minute Dukascopy data rebuilt that way:

| | Net per trade | 2011–15 | 2016–22 | 2023–24 | 2025–26 | Years + | p |
|---|---|---|---|---|---|---|---|
| 09:30 candles, 1 bp | +4.4 bp | +1.4 | +5.4 | +6.6 | +4.2 | 12/15 | 0.00041 |
| 09:30 candles, 3 bp | +2.4 bp | −0.6 | +3.4 | +4.6 | +2.2 | 10/15 | 0.035 |

It still passes at realistic costs (0.5–1 bp), with buys at +5.8 bp and sells at +2.7 bp, but it's thinner and more sensitive to costs than on the on-the-hour candles. The bot's `noise_trades` reproduces these 2,242 trades exactly (`round11_noise_30.py check`): +0.074R per trade with 1R = the noise band at entry (median 41 bp), 44% winners.

**Now in the bot as a silent candidate (`ndx_noise`).** Each run fetches QQQ's hourly candles, replays the rules on complete sessions and journals new closed trades. It never alerts. That builds the live record the gate judges at no risk, and because the replay is deterministic, late runs don't matter. Before it could ever alert, it would need:
1. **On-time runs:** an external hourly trigger, since GitHub's schedule runs hours late.
2. **Alert code:** intraday entry and exit alerts, which aren't written yet.
3. **Your sizing decision:** it's an index trade alongside gold.

**Original status (before the re-test): research only, not in the bot.** It's a genuine candidate, but three things stand between it and alerts:
1. **Timing.** It acts within the hour during the US cash session. GitHub's scheduler has been running the bot hours late, and a late alert is worthless for an intraday trade. It needs the external hourly trigger first.
2. **Data.** The research used Dukascopy's Nasdaq 100 CFD with candles on the hour. A live feed (Twelve Data's NDX, or QQQ, whose candles start at :30) has to be matched to that, or the rules re-checked on it.
3. **Portfolio.** Gold, Bitcoin and an index trade are different risks. How it should be sized next to the gold setups is your decision.

## Round 12: documented edges beyond gold (19 Nov 2026)

`round12_beyond_gold.py`, `results_round12_beyond_gold.csv`, `round12_ibs_checks.py`

**Why:** the Slack system should cover more than gold. Rounds 3 and 10 showed the gold rules don't travel, so this round started from edges documented *on each market*, in the literature or in the Reddit catalogue (`reddit_catalogue.md`), and tested them on the hourly data already in `data/`. All nine rules, the costs, CFD financing for index positions held overnight, and the pass mark were committed (5b800b2) before anything ran. Pass: 150+ observations, positive in every period with 10+, one-sided p < 0.05/9 = 0.0056.

| Test | Source | n | Net bp | 2008–15 | 2016–22 | 2023–24 | 2025–26 | Years + | p | |
|---|---|---|---|---|---|---|---|---|---|---|
| M1 Time-series momentum, 22 markets (monthly, vol-scaled) | Moskowitz, Ooi & Pedersen 2012 | 214 | +9.3 | +6.8 | +6.6 | +7.1 | +30.2 | 10/18 | 0.17 | no |
| M2 FX: home currency weakens 08–12 local | Breedon & Ranaldo 2013 | 4,901 | −0.8 | −0.2 | −1.3 | −1.0 | −1.4 | 4/19 | 1 | no |
| M3 FX: dollar weakens 08–12 New York | same | 4,900 | −1.1 | −1.2 | −0.8 | −1.8 | −0.6 | 4/19 | 0.99 | no |
| M4 FX month-end hedge flows | Melvin & Prins 2015 | 158 | −2.3 | +1.2 | −4.4 | −3.8 | +2.8 | 5/14 | 0.89 | no |
| M5 Turn of the month, 6 indices | Lakonishok & Smidt; McConnell & Xu | 172 | +10.8 | +23.4 | +7.6 | −28.2 | +41.5 | 7/15 | 0.24 | no |
| M6 US overnight drift (after financing) | Cliff, Cooper & Gulen; Reddit #6 | 3,236 | +0.3 | +1.2 | +0.1 | −0.3 | +0.7 | 11/14 | 0.41 | no |
| M7 European-open drift, US indices | Boyarchenko, Larsen & Whelan 2023 | 3,346 | +0.1 | +1.1 | −0.1 | −1.0 | +0.8 | 7/14 | 0.43 | no |
| **M8 IBS band reversion, 6 indices** | **Reddit #1; Pagonidis 2013** | **1,060** | **+36.6** | **+46.7** | **+32.1** | **+31.4** | **+40.2** | **13/15** | **2.6e-07** | **PASS** |
| M9 USDJPY into the Tokyo fix | Ito & Yamada 2017 | 1,359 | −0.3 | +0.1 | −0.1 | −0.8 | −1.9 | 8/19 | 0.71 | no |

(Index data starts in 2011–13, so "2008–15" means 2011–15 for M5–M8.)

**What failed and why it matters:** the FX time-of-day effects are now slightly *negative* after costs, and so is the month-end hedge-flow trade. US overnight drift is real before financing but a long CFD position pays roughly 2 bp a night, which takes all of it. Time-series momentum is positive in every period but far too noisy at monthly frequency to clear the bar.

**IBS stress tests (`round12_ibs_checks.py`):**
- **Random entries** with the same holding periods on the same indices make +10.6 bp, which is the indices' upward drift. **None of 300 random runs reached +36.6 bp** (z = 3.8). The edge is the timing, not just being long.
- **Execution:** entering at the next session's open instead of the signal close gives +34.9 bp. Double costs give +35.3 bp. Without financing it would be +42.9 bp.
- **Clustering:** trades on different indices often fire in the same sell-off. On weekly averages it's still t = 5.1.
- **Where it works:** the three US indices carry it: S&P 500 +55 bp (p 5e-05), Nasdaq +70 bp (p 2e-05), Dow +46 bp (p 0.0003). DAX, FTSE and Nikkei are positive (+14 to +22 bp) but not significant on their own.
- **No stop, so the tail is real:** worst trades were DAX −31% (Feb 2020, held 19 sessions), FTSE −22% and Nikkei −17% (Mar 2020). Median hold 3 sessions. About 70 trades a year across six indices.
- **Correlation, monthly:** −0.03 with the gold trend setups, −0.05 with inside-day, −0.07 with `ndx_noise`. A genuinely separate stream.

**Verdict:** a nursery candidate on the three US indices, where it passes on each one alone. It stays journal-only until live trades back it. Before it could ever carry size it needs a decision on the tail: the rule as published has no stop, and the 2020 trades show what that costs.

## Round 13: does the IBS edge travel? (19 Nov 2026)

`round13_more_markets.py`, `results_round13_more_markets.csv`. Seven tests, committed before running, bar p < 0.05/7 = 0.0071.

| Test | n | Net bp | 2008–15 | 2016–22 | 2023–24 | 2025–26 | p | |
|---|---|---|---|---|---|---|---|---|
| N1 IBS band, 11 FX pairs, both sides | 4,450 | −0.8 | −4.0 | −1.3 | −3.2 | +16.5 | 0.64 | no |
| N2 IBS band, gold/silver/WTI/Brent, both sides | 1,457 | −23.2 | −34.6 | −32.9 | +37.7 | −26.2 | 0.96 | no |
| N3 IBS band, Bitcoin, long only | 118 | +120.8 | | +156.4 | +80.7 | +50.8 | 0.053 | too few trades |
| N4 Nasdaq intraday momentum (Gao et al. 2018) | 3,659 | −0.9 | +0.5 | −1.1 | −2.0 | −1.3 | 0.94 | no |
| N5 Bitcoin weekly momentum (Liu & Tsyvinski 2021) | 489 | +35.6 | | +53.1 | +4.7 | +15.3 | 0.21 | no |
| N6 Lower-low/high reversal, US indices (Reddit #3) | 1,704 | +3.3 | +0.6 | +6.2 | +3.2 | −2.8 | 0.051 | no |
| N7 Daily gap fill, US indices (Reddit #12) | 263 | +24.9 | +45.1 | +6.7 | +51.1 | +38.3 | 0.041 | no |

IBS reversion is not a general mean-reversion edge: it is flat on FX and loses on commodities, gold included. Bitcoin is promising but has only 118 trades.

## Round 14: relative value and cross-sectional (19 Nov 2026)

`round14_relative_value.py`, `results_round14_relative_value.csv`. Six tests, bar p < 0.05/6 = 0.0083.

| Test | n | Net bp | p | |
|---|---|---|---|---|
| P1 FX cross-sectional momentum (Menkhoff et al. 2012) | 225 | −16.3 | 0.97 | no |
| P2 Pairs: Brent vs WTI (z = 2, 20 days) | 106 | +12.9 | 0.20 | no |
| P3 Pairs: AUDUSD vs NZDUSD | 169 | −3.9 | 0.75 | no |
| P4 Pairs: Nasdaq 100 vs Dow | 116 | −16.4 | 0.86 | no |
| P5 Pairs: gold vs silver | 168 | −32.8 | 0.91 | no |
| P6 Weekly reversal across six indices | 419 | +4.8 | 0.22 | no |

No relative-value edge on these markets at textbook settings.

## Round 15: IBS on ten indices it had never seen (19 Nov 2026)

`round15_ibs_new_indices.py`, `results_round15_ibs_new_indices.csv`. Ten more indices were downloaded from Dukascopy for this test only (`data/markets/*idx*`). CAC 40, SMI and South Africa 40 fail in the downloader. One confirmatory test of the unchanged round 12 rule, bar p < 0.05.

**It failed.** Pooled: 1,495 trades, +1.75 bp, p 0.41, and 110 of 300 random-entry runs did as well.

| Index | From | n | Net bp | p |
|---|---|---|---|---|
| Russell 2000 | 2018 | 109 | +43.0 | 0.096 |
| Euro Stoxx 50 | 2014 | 175 | +30.8 | 0.079 |
| FTSE MIB | 2016 | 119 | +8.5 | 0.41 |
| Hang Seng | 2013 | 247 | +5.7 | 0.36 |
| WIG 20 | 2018 | 109 | +0.0 | 0.50 |
| ASX 200 | 2014 | 189 | −3.5 | 0.57 |
| AEX | 2018 | 111 | −8.3 | 0.61 |
| IBEX 35 | 2014 | 159 | −9.0 | 0.65 |
| Singapore | 2018 | 146 | −24.1 | 0.83 |
| China A50 | 2017 | 131 | −25.6 | 0.87 |

**What it means:** the IBS edge is not a property of stock indices in general. It is a US effect. All four US indices tested are positive, by +43 to +70 bp: S&P 500, Nasdaq 100 and Dow in round 12, each significant on its own, plus Russell 2000 here, the only new US index. Outside the US it is mostly flat or negative, and round 12's DAX, FTSE and Nikkei were not significant either. That fits the explanation usually given for it, persistent buying of US index dips. **So the candidate covers the US indices only**, and a non-US version is ruled out.

## Round 16: the gold strategies on 16 more markets (19 Nov 2026)

`round16_commodities_crypto.py`, `results_round16_commodities_crypto.csv`, `round16_eth_checks.py`, `round16_eth_live_check.py`

Round 10's code, costs method and pass mark, unchanged, on markets Dukascopy offers that round 10 didn't use: copper, platinum, palladium, natural gas, cocoa, coffee, sugar, cotton, soybeans, orange juice, diesel, Ether, Litecoin, Bitcoin Cash, Stellar and Cardano. 48 tests, bar p < 0.05/48 = 0.00104, committed (9fddd8f) before the data was downloaded. Most softs and the altcoins start in 2017–2021, and copper and natural gas are missing 2013 (Dukascopy fails on that year).

**1 of 48 passed: the inside-day breakout on Ether**, 376 trades, +0.223R, PF 1.83, p 5.5e-05. Near misses that don't clear the bar: orange-juice inside-day (+0.143R, p 0.0038), coffee trend (+0.136R, p 0.056) and coffee inside-day (p 0.063). Everything else is flat or negative, including every metal and all four other cryptos' trend setups.

**Ether checks** (the realistic test was fixed in advance: 24/7 data, signals only from weekday inside days, trades tracked through weekends; it must stay positive in every period at p < 0.05):

| | n | avg R | 2016–22 | 2023–24 | 2025–26 | p |
|---|---|---|---|---|---|---|
| As tested (gold's hours, 8 bp) | 376 | +0.223 | +0.315 | +0.188 | +0.023 | 5.5e-05 |
| Costs 16 bp / 32 bp | 376 | +0.199 / +0.151 | | | −0.002 / −0.052 | 0.0003 / 0.004 |
| 24/7, all signals | 543 | +0.193 | +0.220 | +0.167 | +0.157 | 2e-05 |
| **24/7, weekday signals (realistic)** | **327** | **+0.226** | **+0.241** | **+0.304** | **+0.102** | **0.0001** |

- Buys +0.229R, sells +0.217R. Positive in 8 of 10 years.
- **Shuffle test:** 0 of 20 shuffles reached it (mean −0.007R).
- **Monthly correlation:** +0.45 with Bitcoin's inside-day setup (not running), −0.01 with Bitcoin's trend setups, +0.10 with gold's trend setups, +0.00 with gold's inside-day.
- **Live code:** `round16_eth_live_check.py` replays all of Ether through `ib_step` with the live config. At zero cost 309 of the research's 327 trades match exactly and the averages agree (+0.252R live, +0.250R research). The rest are the warm-up period, and days that hit both sides, where the live code uses the hourly order instead of the research's open-price rule.

Bitcoin's inside-day setup failed this same realistic test in round 10. Ether's passes it, so **Ether's inside-day setup is now a silent nursery candidate (`eth_inside_day`)**.

## Round 17: the gold strategies on 30 more markets (19 Nov 2026)

`round17_more_fx_indices.py`, `results_round17_more_fx_indices.csv`

Round 10's code and pass mark on the ten indices downloaded for round 15 and twenty FX pairs round 10 didn't cover: USDMXN, USDZAR, USDSEK, USDNOK, USDPLN, USDHUF, USDCNH, USDSGD, USDCZK, AUDNZD, CADJPY, CHFJPY, NZDJPY, EURCHF, EURCAD, EURAUD, GBPAUD, GBPCAD, GBPCHF and AUDCAD. USDTRY was excluded in advance because of financing. 90 tests, bar p < 0.05/90 = 0.00056, committed (514da22) before the FX data was downloaded. Several pairs are missing 2013, which Dukascopy fails to serve.

**0 of 90 passed.** The closest:

| Market | Strategy | n | avg R | p |
|---|---|---|---|---|
| FTSE MIB | h4 | 170 | +0.216 | 0.0046 |
| CADJPY | insideday | 636 | +0.088 | 0.024 |
| Hang Seng | trend | 329 | +0.092 | 0.062 |
| IBEX 35 | h4 | 265 | +0.091 | 0.084 |
| Hang Seng | h4 | 252 | +0.086 | 0.1 |

That completes the sweep. Across rounds 3, 10, 16 and 17 the gold strategies have now been run on 67 other markets, and two survived: the trend rules on Bitcoin and the inside-day breakout on Ether. FX, in any form, never has.

## Round 18: does volume help? (19 Nov 2026)

`round18_volume.py`, `results_round18_volume.csv`, volume in `data/volume/`

**Why:** Bradley asked for a live volume-based probability. **The data problem first:** spot gold, FX and index CFDs have no exchange volume. The free sources for real US ETF volume either block scripts behind a browser check (Stooq) or report the broker's own small flow rather than the exchange's (Dukascopy's SPY shows ~2,000 units a day against ~60 million real shares). So the volume here is Dukascopy's own hourly volume, a proxy for activity. Five tests were committed (b630686) before it was downloaded. Each asks whether a volume condition picks out better trades from a strategy already in the bot. Bar p < 0.05/5 = 0.01.

| Test | Favoured | n | avg | Other | n | avg | p | |
|---|---|---|---|---|---|---|---|---|
| V1 US IBS, capitulation volume (RVOL ≥ 1.5) | high volume | 145 | +43 bp | normal | 447 | +61 bp | 0.77 | no, worse |
| V2 Gold trend, trigger candle RVOL ≥ 1.0 | high volume | 339 | +0.156R | low | 382 | +0.223R | 0.80 | no, worse |
| V3 Gold trend, VPIN above its 500-hour median | high VPIN | 378 | +0.132R | low | 343 | +0.257R | 0.94 | no, worse |
| V4 Gold inside-day, quiet inside day (RVOL < 1) | quiet | 426 | +0.088R | busy | 301 | +0.146R | 0.79 | no, worse |
| V5 Ether inside-day, quiet inside day (RVOL < 1) | quiet | 207 | +0.288R | busy | 120 | +0.117R | 0.073 | no |

**What it says:**
- **Volume adds nothing the strategies can use.** Four of the five favoured groups did *worse*. The classic ideas, capitulation volume, volume confirmation and informed-flow VPIN, all point the wrong way on these strategies, though none of the reversals is significant either.
- **VPIN is the "volume-based probability" in the literature, and it is not a direction signal.** Here, setups taken when it was high averaged half the R of the rest. That fits its published use as a warning of volatility and toxic flow, not as an entry signal.
- **The one hint, Ether's quiet inside days, is not enough.** It is better in all three periods, but p 0.073 misses the bar, and it would be the 1,314th configuration tested. It is not adopted. The bot already journals every Ether trade, so live trades can show whether it is real at no cost.
- A pass on proxy volume would have needed checking against real exchange volume (futures or ETF tape) before use. None passed, so that question doesn't arise.

## Round 19: the five alerted strategies as one portfolio (19 Nov 2026)

`round19_portfolio.py`. Not a rule search: nothing changes and nothing is added to the test count. It measures what the strategies are worth together. Every trade comes from the live code replaying history, in R, booked by exit month, over the 104 months all five can trade (Mar 2018 – Oct 2026), assuming 1R = 1% of the account.

| Stream | R a month | Vol | Sharpe | Total | Worst drop |
|---|---|---|---|---|---|
| Gold trend | +0.72 | 2.15 | 1.16 | +75R | 7.5R |
| Gold inside-day | +0.30 | 1.54 | 0.68 | +31R | 6.7R |
| Bitcoin trend | +0.42 | 1.74 | 0.83 | +43R | 9.7R |
| Ether inside-day | +0.71 | 2.00 | 1.22 | +74R | 5.7R |
| US IBS | +1.21 | 5.13 | 0.82 | +126R | 23.1R |

**Correlations are all low:** the highest monthly correlation is +0.22 (US IBS with gold trend); most pairs are between −0.09 and +0.17.

| Portfolio | R a month | Vol | Sharpe | Worst drop |
|---|---|---|---|---|
| Gold only (today's live set: trend 1%, inside-day 0.5%) | +0.87 | 2.36 | 1.28 | 7.6R |
| All five at 1% each | +3.36 | 7.21 | 1.62 | 24.8R |
| **All five, risk parity (inverse volatility)** | **+2.86** | **5.47** | **1.81** | **22.6R** |
| All five, mean-variance (fitted in-sample) | +3.03 | 5.59 | 1.88 | 20.7R |
| √(Σ Sharpe²), if fully uncorrelated | | | 2.16 | |

Fitted on the first half and judged on the second (52 months): gold only 1.41, equal 1% 1.76, **risk parity 1.80**, mean-variance 1.65. The mean-variance weights don't survive out of sample; risk parity, which uses no return information, does.

**What it says:**
- **Breadth is the lever.** Adding the three new streams lifts the portfolio Sharpe from 1.28 to about 1.8 with no change to any rule. At the same volatility as gold alone, that's roughly 40% more return.
- **Size US IBS at about 0.4% per R, not 1%.** Its R (the 25-day average range) is small next to a no-stop crash, so it carries most of the portfolio's volatility and drawdown. Risk parity weights per R: gold trend 0.98, gold inside-day 1.36, Bitcoin trend 1.20, Ether inside-day 1.05, US IBS 0.41.
- **The drawdown rises with the size.** All five at risk parity have a 22.6R worst drop against gold's 7.6R, mostly from US IBS in crash months. Scaled to gold's volatility the worst drop is about 9.7R. Size the whole book to the drawdown you can sit through, not the Sharpe.
- **Caveats:** in-sample history only. The three new streams have no live record yet (shadow tier). US IBS excludes financing (roughly −6 bp a trade) and has no stop. Bitcoin's live config takes a few more signals than its research version.

## Round 20: tail protection, gold macro filters, sizing (19 Nov 2026)

`round20_risk_macro_sizing.py`, `results_round20_risk_macro_sizing.json`, data in `data/macro/` (FRED real yields DFII10, broad dollar DTWEXBGS, gold volatility GVZCLS; CFTC disaggregated COT files). Nine tests, committed (bbc4677) before any macro data was downloaded. FRED and the CFTC site refuse scripted downloads from this machine, so the files were fetched through a browser; the CFTC loader reads the local zips.

**0 of 9 passed.**

| Test | Result | |
|---|---|---|
| Base: US index rebounds | 616 trades, +0.478R, worst trade −10.2R, worst run 36.4R | |
| A1 10-session time stop | +0.456R, worst run 46.7R | worse: trades cut at the bottom instead of recovering |
| A2 3R catastrophe stop | +0.368R, worst run 77.8R | much worse: the stop sells the dips the strategy buys |
| A3 only above the 200-day average | 396 trades, +0.541R, worst trade −9.5R, worst run 23.2R | fail, near miss: the run of losses fell 36% and both halves improved, but the worst single trade only 6% (25% required) |
| B1 real yields agree with the trade | +0.168R vs +0.210R, p 0.69 | no |
| B2 the dollar agrees with the trade | +0.183R vs +0.180R, p 0.49 | no |
| B3 not with an extreme futures crowd | +0.178R vs +0.223R, p 0.68 | no |
| B4 gold volatility above its median | +0.191R vs +0.189R, p 0.98 | no |
| Base: five-strategy risk parity | Sharpe 1.82, worst drop 22.4R | |
| C1 volatility targeting | Sharpe 1.60, worst drop 25.4R | worse |
| C2 drawdown brake | Sharpe 1.81, worst drop 22.4R | no change |

**What it says:**
- **Stops and time limits hurt a rebound strategy.** Its losers recover; cutting them early locks the loss in. The only protection that helped was not entering at all in a downtrend (A3), and that one is worth a decision even though it missed the pre-set bar: it gives up a third of the trades for a shallower worst run and a higher average.
- **Gold's macro drivers add nothing to the trend rules.** Real yields, the dollar, positioning and volatility all leave the average unchanged, which suggests the multi-timeframe agreement already reflects them.
- **Constant risk-parity sizing is hard to beat** with simple volatility or drawdown rules on this portfolio.

## Round 21: futures positioning and one filter per market (20 Nov 2026)

Bradley asked whether the weekly CFTC Commitments of Traders report should feed the decisions, but only if it helps the edge, and for rules that favour each market's own setups the way gold's context checks do. Eight tests were pre-registered and committed before the financial-futures positioning data was downloaded (`research/round21_positioning_and_market_filters.py`). The data is the CFTC's Traders in Financial Futures report (leveraged funds, long minus short), treated as known from the Monday six days after each Tuesday report date. Gold's positioning was already tested in round 20 (B3) and failed, so it was not retested. Pass mark: 100+ favoured trades, positive in every period, ahead of the rest in most periods, and one-sided p < 0.05 / 8 = 0.00625.

| Test | Favoured | Rest | p | Verdict |
|---|---|---|---|---|
| P1 BTC/USD trend follows the funds' weekly change | +0.041R (179) | +0.203R (197) | 0.92 | fail |
| P2 BTC/USD trend not with an extreme crowd (104 weeks) | +0.125R (242) | +0.028R (48) | 0.29 | fail |
| P3 ETH/USD inside-day follows the funds | +0.242R (85) | +0.118R (96) | 0.21 | fail |
| P4 US rebounds when funds lean short (below 52-week median) | +0.478R (330) | +0.477R (286) | 0.50 | fail |
| P5 US rebounds when funds were selling that week | +0.437R (288) | +0.514R (328) | 0.72 | fail |
| F1 BTC/USD trend on candles closing 14:00-21:00 UTC | +0.127R (121) | +0.177R (296) | 0.66 | fail |
| F2 ETH/USD tight inside day (range/ATR below the earlier median) | +0.381R (131) | +0.106R (171) | 0.021 | fail |
| F3 US rebounds from a fresh 5-day low | +0.483R (363) | +0.470R (253) | 0.46 | fail |

**0 of 8 pass.** hypotheses_tested rises from 1,322 to 1,330.

- **Positioning adds nothing.** Following the funds, fading an extreme crowd, or buying US dips when funds are short or selling all leave the averages where they were, and for Bitcoin following the funds was worse. Together with round 20's gold test, that is six positioning tests with no edge, so the COT report stays out of the alerts. The weekly report is reachable by plain script (no browser), so it could be added later without any manual step if a future test passes.
- **ETH/USD tight inside days are the one to watch.** They averaged +0.38R against +0.11R and were ahead in all three periods, but p = 0.021 is well short of the corrected 0.00625. Retesting the same split on the same history would only be data mining; it should be judged on live trades instead. The alert's "similar setups" line already reports tight and wide inside days separately, so the live record will show whether it holds.
- **No market-specific filter improves BTC/USD or the US indices.** US hours do not help Bitcoin's trend setups, and a fresh 5-day low does not make a better US dip.

## Round 22: David Paul's springs and upthrusts on gold (20 Nov 2026)

Bradley asked for anything valuable from Dr David Paul's teaching. In his talk "Wisdom From a Legend" he trades gold on a 4-hour chart with Wyckoff springs and upthrusts read alongside volume, starts traders on a mechanical method for 30 to 40 trades before changing anything, and avoids trades that "risk a mile to make half a mile". The volume part can't be tested here (round 18: no free source of real exchange volume), so two price-only versions were pre-registered (`research/round22_springs_upthrusts.py`): a bar that breaks the 20-bar low (or high) and closes back inside, in the better half of its range; a stop order beyond the bar, stop at its other end, target 2R, out after 30 bars, $0.35 cost. Pass: 100+ trades, average above zero with p < 0.05 / 2, positive in every period.

| Test | Trades | Avg R | Win rate | 2008-15 | 2016-22 | 2023-24 | 2025-26 | Verdict |
|---|---|---|---|---|---|---|---|---|
| S1 spring (long) | 500 | -0.080 | 34% | -0.099 | -0.081 | -0.032 | -0.042 | fail |
| S2 upthrust (short) | 665 | -0.099 | 32% | -0.146 | +0.017 | -0.277 | -0.120 | fail |

**0 of 2 pass.** Both lose after costs in almost every period, so the mechanical form of the setup has no edge on gold; whatever edge David Paul gets from it comes from his volume reading and judgement, which a rule can't copy. hypotheses_tested rises from 1,330 to 1,332.

What is worth taking from his teaching is already how this project works, and the server now says so: one mechanical rule set, every alert taken, judged in batches of 30 trades rather than on the last few, a fixed small risk per trade, and targets at least as large as the risk.

## Round 23: news timing, funding, cross-market confirmation, sessions, a learned filter (20 Nov 2026)

Bradley asked for a deeper and more creative search of what is published. Seven ideas from it were pre-registered and committed (9fdc12c) before the FOMC calendar or the Binance funding history was downloaded (`research/round23_events_funding_metalabel.py`). Sources: the New York Fed's pre-FOMC drift (Lucca and Moench 2015, and the 2018 Liberty Street update), studies of gold around FOMC and jobs releases (Christie-David, Chaudhry and Koch 2000; an MMU study of FOMC shocks), perpetual-futures funding (He, Manela, Ross and von Wachter), the Bitcoin-Ether lead-lag literature (Mohamad, Sifat and Shariff 2019), StoneX's "Asia buys the dip, US sells the rip" description of gold (16 Nov 2026), and Lopez de Prado's meta-labelling. Bar: p < 0.05 / 7 = 0.00714.

The first runs stopped on the Federal Reserve's page formats ("April/May" meetings, abbreviated months, cancelled meetings and notation votes). Only the date reader was fixed; no rule changed. The jobs report is approximated as the first Friday of each month, as fixed in advance.

| Test | Result | p | Verdict |
|---|---|---|---|
| E1 Gold trend, no FOMC or jobs report in the next 24h | +0.185R (680) vs +0.120R (40) | 0.35 | fail |
| E2 Gold trend, signal within 24h after FOMC or jobs report | +0.601R (40) vs +0.157R (680) | 0.0031 | fail: only 40 trades |
| E3 Pre-FOMC drift, S&P 500 / Nasdaq 100 / Dow | +17.0 bp per meeting (117), 55% up | 0.0024 | fail: 2025-26 −3.7 bp (15) |
| E4 BTC/USD trend against the funding crowd | +0.060R (100) vs +0.154R (181) | 0.75 | fail, worse |
| E5 ETH/USD inside-day when Bitcoin agrees | +0.275R (186) vs +0.163R (136) | 0.18 | fail |
| E6 Gold Asia session minus US session | −1.0 bp a day (4,781) | 0.77 | fail |
| E7 Gold trend, walk-forward meta-label (logistic, 5 features) | +0.081R (272) vs +0.273R (273) | 0.98 | fail, worse |

**0 of 7 passed.** hypotheses_tested rises from 1,332 to 1,339.

**What it says:**
- **Gold trends that start just after big US news did far better** (+0.60R against +0.16R, ahead in both periods with enough trades), and the p-value clears the corrected bar, but 40 trades in 18 years is too few to act on. It is a note to watch in the live record, not a rule.
- **The pre-FOMC drift is real in this data but fading**, as the New York Fed's own update suggested: strong in 2016-24, slightly negative in 2025-26. Not worth an alert.
- **Avoiding news before a gold trade doesn't help**; the trades with news ahead were only slightly worse, and there are few of them.
- **Funding rates, Bitcoin confirming Ether, and the Asia-versus-US session split add nothing.**
- **The learned filter picked worse trades than it rejected.** Simple features of recent price action don't predict which trend trades win; the rules already use what is there.

## Round 24: three exit changes for gold's trend trades (20 Nov 2026)

Bradley asked whether the stop and take-profits are as efficient as they can be. Round 2 tuned the exits on 2016-22 and checked them on 2023-24; nothing beat the live rules, though taking the first partial at 1.5R was ahead in both samples without clearing the bar. Three exits were pre-registered and committed (f76084e) before any was simulated (`research/round24_exits.py`). Every live gold trend trade from 2008-2026 is re-run from its fill with the live entry, stop and cost; the base re-run reproduced the live state machine's R on all 720 trades. Judged on the trades round 2 never used (2008-15 and 2025-26, 396 trades): the per-trade gain must be above zero with a paired one-sided p < 0.05 / 3 and positive in both periods.

| Test | Gain per trade, unseen | p | 2008-15 | 2025-26 | 2016-24 (already searched) | Verdict |
|---|---|---|---|---|---|---|
| X1 first partial at 1.5R | −0.021R | 0.75 | −0.046R | +0.068R | +0.035R | fail |
| X2 chandelier trail (3x ATR) on the second half, no fixed TP2 | +0.032R | 0.093 | +0.045R | −0.019R | +0.020R | fail |
| X3 second target scaled by volatility (1.5-3R) | −0.007R | 0.69 | −0.005R | −0.013R | +0.008R | fail |

The base averages +0.203R per trade on the unseen trades. **0 of 3 passed.** hypotheses_tested rises from 1,339 to 1,342.

**What it says:** the exits are as good as the data can show. The 1.5R partial that looked better in round 2 is worse on 2008-15, which is what a lucky result on one sample looks like. The chandelier trail is the closest (+0.03R a trade, p 0.09) but lost in 2025-26 and is far from the bar; it would also replace a fixed TP2 that members can set in advance with a stop they must move every hour. The 5-candle swing stop, half off at 1R with the stop to entry, and the rest at 2R stay.

## Round 25: quantitative-finance regime filters (20 Nov 2026)

Bradley asked whether anything from quantitative finance would help. The time-series momentum literature (Moskowitz, Ooi and Pedersen 2012; Georgopoulou and Wang 2016; Baltas and Kosowski; Levine and Pedersen 2016; Liu and Tsyvinski 2021 for crypto) says trend profits come from returns that keep going, and that this varies over time. Four filters were pre-registered and committed (5c25bcf) before any split was looked at (`research/round25_quant_regimes.py`), asking whether the hourly trend trades do better when slower measures say the market is trending. Bar: p < 0.05 / 4 = 0.0125.

| Test | Favoured | Rest | p | Verdict |
|---|---|---|---|---|
| Q1 Gold trend, gold's 12-month return agrees with the trade | +0.239R (477) | +0.085R (217) | 0.039 | fail, ahead in all 4 periods |
| Q2 Gold trend, 5-day variance ratio of the last 60 days above 1 | +0.140R (234) | +0.202R (486) | 0.77 | fail |
| Q3 Gold trend, autocorrelation of the last 240 hourly returns above 0 | +0.193R (284) | +0.174R (436) | 0.41 | fail |
| Q4 BTC/USD trend, Bitcoin's 28-day return agrees | +0.171R (368) | +0.093R (49) | 0.32 | fail |

**0 of 4 passed.** hypotheses_tested rises from 1,342 to 1,346.

**What it says:**
- **Trading with gold's 12-month trend is the most consistent near miss in 25 rounds.** Those trades averaged nearly three times the others and were ahead in every period, but p = 0.039 is short of 0.0125. It is not enough to filter the alerts; the live record can show whether it holds, and a retest on the same history would only be data mining.
- **Short-term measures of "trending" add nothing.** The variance ratio and the hourly autocorrelation don't pick better trades, consistent with round 6's ADX result: the hourly and 4-hour agreement the rules already require captures what these measure.
- **Bitcoin's monthly trend agrees with nearly every trend trade already**, so there is little left to filter.

## Round 26: free order-flow proxies, a cross-check of rounds 18 and 20 (21 Nov 2026)

`round26_flow.py`, `results_round26_flow.csv`, data in `data/macro/cot_gold_mm_oi.csv` (adds open interest to round 20's file; from the CFTC open-data API, which accepts scripts) and `data/volume/xauusd_h1_vol.csv.gz` (round 18's copy)

**Overlap, stated up front:** this round was run before rounds 13–25 were read, and two of its ideas had already been answered. Round 18 tested Dukascopy volume on gold's trend setups (including above-average trigger volume) and round 20 (B3) tested gold's COT positioning; both failed. This round's volume and positioning tests (C1–C3, V1) are independent re-checks with different definitions. Only the VWAP test (V2) is new. All five count toward `hypotheses_tested`.

**Why proxies:** spot gold trades over the counter, so it has no central volume, trade direction or order book. Real order flow (footprint, delta, depth) needs paid CME gold futures tick data. Before paying for that, two free sources were tested as filters on the live trend setups:
- **CFTC Commitments of Traders:** weekly hedge-fund ("managed money") positions in COMEX gold, 2006–2026, from CFTC's open-data API. Each report is used only from the Monday after its Tuesday date, so nothing is seen before it was public.
- **Dukascopy's traded volume per hourly candle:** one venue, so a proxy for participation rather than the whole market.

**Five pre-registered filters,** judged like round 5's (beat the live rules in all four periods, then the random-drop test at p < 0.05/5):

| Filter | 2016–22 | 2023–24 | 2008–15 | 2025–26 | Trades kept | Total R, 2008–26 | |
|---|---|---|---|---|---|---|---|
| Live rules | +0.136 | +0.156 | +0.168 | +0.326 | 715 | +124.8 | |
| C1 Hedge funds added in the trade's direction | +0.146 | **+0.036** | +0.167 | +0.402 | 431 | +73.0 | no |
| C2 Skip crowded positioning (top/bottom 10% over 3 years) | +0.135 | +0.155 | +0.125 | +0.310 | 561 | +87.6 | no |
| C3 Hedge funds' net position agrees | +0.104 | +0.187 | +0.133 | +0.380 | 467 | +76.7 | no |
| V1 Signal candle volume above the 20-hour average | **+0.063** | +0.332 | **+0.038** | +0.231 | 404 | +41.3 | no |
| V2 Price on the trade's side of the day's VWAP | +0.145 | +0.155 | +0.151 | +0.342 | 703 | +121.0 | no |

**None passed, which agrees with rounds 18 and 20.**
- **Positioning adds nothing hourly.** Hedge funds were net long in 95% of weeks, so C3 mostly removes sell trades. Positioning changes weekly, which is too slow to say anything about an hourly entry.
- **High-volume signal candles are *worse*,** not better (V1, two of four periods sharply lower). That's consistent with a big-volume candle often being the end of a move rather than the start.
- **The VWAP rule is already built in.** 98% of setups are on the right side of VWAP anyway, so it filters almost nothing.

**What this means for real order flow:** the free proxies give no reason to expect hourly order-flow filters to help gold's trend setups. Paid CME tick data could still test delta and order-book imbalance, which these proxies can't measure. The literature puts that effect at seconds to minutes, though, so it would need an always-on program and a different kind of strategy, not a filter on hourly setups.

## Round 27: a sealed test on 2004-07, a period no round had used (21 Nov 2026)

`round27_lockbox_2004_07.py`, `round27_results.json`, data in `data/xauusd_h1_2003_2007.csv.gz` (Dukascopy XAUUSD hourly, May 2003 to Dec 2007; 2003 is warm-up only)

Bradley asked how the bot could be pushed further. Every earlier round used 2008-2026, so the near misses from rounds 23-25 could only be settled on data none of them had seen. Dukascopy serves gold back to May 2003. The six tests were committed (868d26a) after checking only row counts per year and before any 2004-07 trade was simulated. The live rules and costs are used unchanged. Gold was $340-$842 then, so the fixed $0.35 cost and $0.30 buffers are a bigger share of price than in any period tested before. That makes the test harder, by design. Bar: p < 0.05 / 6 = 0.0083.

| Test | Result, 2004-07 | p | Verdict |
|---|---|---|---|
| L1 Gold trend rules hold | +0.057R (121 trades, 55% winners); 2004 −0.19, 2005 +0.16, 2006 +0.09, 2007 +0.13 | 0.28 | fail |
| L2 Gold inside-day holds | +0.194R (158 trades); 2004 −0.07, 2005 +0.02, 2006 +0.94, 2007 +0.13 | 0.061 | fail |
| L3 Trade with the 12-month trend (round 25 Q1) | +0.181R (86) vs −0.165R (27) | 0.065 | fail |
| L4 First partial at 1.5R (round 24 X1) | +0.000R a trade | 0.5 | fail |
| L5 Chandelier trail on the second half (round 24 X2) | −0.024R a trade | 0.77 | fail |
| L6 Signal within 24h after FOMC or jobs (round 23 E2) | +0.163R (9) vs +0.048R (112) | 0.37 | fail |

The exit re-run reproduced the live state machine's R on all 121 trend trades, so L4 and L5 are valid. **0 of 6 passed.** hypotheses_tested rises from 1,351 to 1,357.

**What it says:**
- **Both live gold strategies made money in a third independent period, but too little to prove anything on four years.** The trend rules were positive in three of the four years. Before costs they averaged +0.128R a trade; the fixed $0.35 cost took 0.071R of that, because stops were only about $5 wide with gold at $400 (median risk $4.90). Today's ~$33 stops make the same cost about 0.01R. The inside-day breakout did better (+0.19R), but most of it came from 2006.
- **The 12-month trend filter pointed the right way for the third time running.** Trades with the year's trend made +0.18R and trades against it lost 0.17R, the same direction as 2008-15, 2016-24 and 2025-26, but p = 0.065 on 113 trades. It still isn't proven. Every period agrees on direction, so it is the strongest candidate to watch in the live record. It would also remove about a quarter of the trades.
- **The exits are settled.** The 1.5R partial and the chandelier trail both did nothing or worse here, as in round 24. The 1R/2R exits stay.
- **The after-news effect can't be judged here:** only nine trades started after big US news in four years.

## Round 28: a new daily gold edge from 2004, then parts of the live edge on top (21 Nov 2026)

`round28_new_edge.py`, `round28_results.json`. Pre-registered and committed (c690387) before any of it was run.

Bradley asked for a new edge tested from 2004, with whatever from the existing strategy improves it added afterwards. The hourly candles from 2003-2026 (round 27's file plus the existing history) were turned into daily candles closing at 17:00 New York, as the live bot builds them. Four daily edges never tested in rounds 1-27 used textbook settings, with nothing tuned. Each was searched on 2004-15 and had to be confirmed on 2016-26. Gold went from $400 to $4,000, so a rule that is mostly long makes money just by holding gold. Every trade is therefore judged after removing gold's average daily drift over the period ("adj"). Bar: p < 0.05/4 on 2004-15, then p < 0.05 on 2016-26. Stage 2 would have tried five parts of the live edge on each survivor: the daily trend, the 4H Heikin Ashi, the 4H cloud, the 12-month trend and the 1R/2R exits.

| Edge | 2004-15 (search) | 2016-26 (confirm) | Verdict |
|---|---|---|---|
| N1 52-week closing breakout, exit on a 20-day low close | +1.58R adj, 16 trades, p = 0.016 | +0.68R adj, 21 trades, p = 0.19 | fail: far too few trades |
| N2 Shock continuation (a day's move > 2.5 standard deviations) | +0.01R adj, 82 trades | +0.25R adj, 75 trades, p = 0.007 | fail: nothing in 2004-15 |
| N3 Daily Heikin Ashi trend ride (live method on daily candles) | −0.08R adj, 102 trades | +0.15R adj, 101 trades | fail |
| N4 Keltner channel breakout (20-day EMA ± 2 ATR) | −0.09R adj, 71 trades | +0.04R adj, 63 trades | fail |

**0 of 4 passed, so Stage 2 was not run,** as pre-registered. hypotheses_tested rises from 1,357 to 1,361.

**What it says:**
- **The slow trend on gold shows up a third time and is still too rare to prove.** The 52-week breakout made over 1R a trade in both halves, but there were only 37 trades in 22 years. That is the same pattern as Turtle 55/20 and the 50/200 cross in round 5, and the 12-month filter in rounds 25 and 27. Gold's long trends pay, but there are too few of them to count.
- **Edges that only worked after 2016 are the bull market, not a rule.** N2, N3 and N4 lost or did nothing in 2004-15 and made money in 2016-26. Without the 2004-15 search period, N2 would have looked like a pass (p = 0.007).
- **The hourly timing is what makes the live strategy work.** The same Heikin Ashi trend ride on daily candles (N3) lost money in 2004-15, while the hourly version made money in every period. Moving the method to a slower timeframe loses the edge.

## Round 29: the 52-week breakout on 67 other markets (21 Nov 2026)

`round29_52wk_markets.py`, `round29_results.json`. Pre-registered and committed (d0b3102) before it was run. **Research only:** Bradley asked that the live system not be touched, so `signals.py`, `nursery.json`, the EA and the workflows are unchanged. That includes the `hypotheses_tested` counter in `signals.py`; this round's +1 (1,361 to 1,362) is recorded here only.

Round 28's 52-week breakout made over 1R a trade on gold in both halves of 2004-26, but with only 37 trades. This round ran the identical rule on every other market with a cost from rounds 10, 16 and 17: 31 FX pairs, 16 indices, 14 commodities and 6 cryptocurrencies, 1,842 trades in all. Each market was charged its own costs, and each trade was judged after removing that market's average drift. To pass, the edge had to be positive across markets (p < 0.05), across months (p < 0.05, which allows for markets moving together), in both halves, in 3 of 4 asset classes and at double costs.

| | Trades | Drift-adjusted R per trade |
|---|---|---|
| All 67 markets | 1,842 | **−0.077** (22 of 67 markets positive; p = 0.62 across markets, 0.90 across months) |
| FX | 1,099 | −0.128 |
| Indices | 399 | −0.338 (+0.1R before the drift adjustment: the equity uptrend, not the rule) |
| Commodities | 252 | +0.236 (silver +1.50, diesel +1.45, soybeans +0.71, Brent +0.64) |
| Crypto | 92 | +0.809 (Ether +1.54, Bitcoin +1.33) |
| Before 2017 / from 2017 | 536 / 1,306 | +0.004 / −0.110 |

**Fail.** The breakout is not a general edge: it loses on currencies and on stock indices once their drift is removed, and does nothing overall.

**What it says:**
- **Gold's result was not luck in the rule, but it is not a rule for everything either.** The breakout worked where markets have long, one-way trends, such as gold, silver, some commodities and crypto. It failed where prices tend to snap back, such as currencies and indices. That fits the trend-following literature, where commodities carry most of the profit.
- **"Commodities and crypto only" is a lead, not a result.** It was picked after seeing this table, and that subgroup has about 340 trades across 20 markets, mostly from 2017. Testing it properly would need data none of this has touched, for example earlier commodity history; most of the commodity and crypto files here start in 2017 or later.
- **Nothing changes in the bot.**

## Round 30: reverse after a breakeven stop (22 Nov 2026)

`round30_reverse_after_breakeven.py`, `round30_results.json`. Pre-registered and committed (f87ca67) before it was run. **Research only:** nothing in the bot changed, including the `hypotheses_tested` counter in `signals.py`. This round's +4 (1,362 to 1,366) is recorded here only.

Bradley's Bitcoin short (20 Nov) took half off at 1R near 55k, and the rest was stopped at entry (58,761) as price turned and rose to 61.4k. He asked whether the bot could have caught that move. The live rules trade only with the daily trend, so they never take the turn. This round tests the rule that would have caught it. Every time a trend trade's second half is stopped at entry after the first half was booked, it enters the other way at that price. The stop goes beyond the extreme the first trade reached, and the live exits are used (half at 1R, rest at 2R). V2 also requires the 4H Heikin Ashi candle to agree with the new direction. Bar: p < 0.05/4, 30+ trades, positive in both halves.

| Test | Trades | Avg R | Win | p | First half / second half | Verdict |
|---|---|---|---|---|---|---|
| V1 gold, stop and reverse (2004-26) | 237 | −0.029 | 51% | 0.66 | +0.035 / −0.092 | fail |
| V2 gold, only if 4H HA agrees | 90 | +0.029 | 53% | 0.40 | −0.063 / +0.138 | fail |
| V1 Bitcoin, stop and reverse | 98 | +0.097 | 56% | 0.18 | −0.028 / +0.203 | fail |
| V2 Bitcoin, only if 4H HA agrees | 26 | +0.102 | 54% | 0.32 | −0.311 / +0.360 | fail |

**0 of 4 passed.**

**What it says:** a breakeven stop is not a reliable sign that the trend has turned. On gold, reversing after one is a coin flip that loses slightly after costs over 22 years. On Bitcoin it made money after 2022 and lost before. That swing between periods is what noise looks like, and 98 trades is too few to tell. The move from 55k to 61.4k was one of the winners, but the rule loses on as many as it wins. The live rules stay as they are: take half at 1R, move the stop to entry, and wait for the next with-trend setup.

## Round 31: macro context and horizon forecasts (22 Nov 2026)

`round31_macro_horizon.py`, `round31_results.json`, new data in `data/macro/` (FRED DGS10, DGS2, T10YIE, VIXCLS; CPI release dates from ALFRED). Pre-registered and committed (5041321) before the new data was downloaded or any test was run. Two reader fixes followed, neither changing a rule: ALFRED returns at most 12 vintages per request, so the first CPI scan misdated releases; S&P 500 and oil candles start in 2012, so their columns are dropped from the 2008-11 training years. B7 was re-run after a numpy-bool comparison fix.

Bradley shared a trader's account of what improved their FX models: macro context alongside price action (Treasury yields, inflation expectations, US data releases, sentiment, cross-asset moves) and "horizon" models that call the direction 3, 6 or 12 hours ahead (their live EURUSD 3H/6H and GBPUSD 12H). Everything not already covered by rounds 20 and 23 was tested. 14 tests, bar p < 0.05 / 14 = 0.0036.

| Test | Favoured | Rest | p | Verdict |
|---|---|---|---|---|
| A1 10-year yield 5-day change agrees | +0.197R (508) | +0.147R (303) | 0.26 | fail |
| A2 2-year yield 5-day change agrees | +0.163R (501) | +0.119R (302) | 0.29 | fail |
| A3 10-year breakeven inflation agrees | +0.155R (419) | +0.130R (366) | 0.37 | fail |
| A4 VIX 5-day change agrees | +0.166R (415) | +0.162R (437) | 0.48 | fail |
| A5 silver's last 24 hours agree | +0.196R (481) | +0.235R (100) | 0.62 | fail |
| A6 S&P 500 risk-off in the last 24 hours | +0.191R (185) | +0.214R (185) | 0.58 | fail |
| A7 FOMC, jobs or CPI in the 24 hours before | +0.375R (83) | +0.143R (771) | 0.024 | fail, ahead in both halves |
| B7 gold trend, 12H forecast agrees | +0.151R (182) | +0.190R (363) | 0.66 | fail |

| Horizon model (walk-forward 2012-26) | Forecasts | Hit rate | Per forecast after costs, drift-adjusted | Profitable years | Median move against first | Verdict |
|---|---|---|---|---|---|---|
| B1 gold 3H | 29,728 | 52.5% | −1.5 bp | 0/15 | 14.5 bp | fail |
| B2 gold 6H | 14,540 | 51.4% | −1.6 bp | 2/15 | 22.0 bp | fail |
| B3 gold 12H | 6,881 | 50.2% | −2.0 bp | 3/15 | 34.3 bp | fail |
| B4 EURUSD 3H | 30,119 | 51.5% | −0.8 bp | 0/15 | 7.3 bp | fail |
| B5 EURUSD 6H | 14,664 | 51.1% | −0.5 bp | 1/15 | 11.0 bp | fail |
| B6 GBPUSD 12H | 6,938 | 49.8% | −1.6 bp | 4/15 | 20.1 bp | fail |

**0 of 14 pass.** hypotheses_tested rises from 1,366 to 1,380 (recorded here only; the counter in `signals.py` is left alone).

**What it says:**
- **Macro context doesn't sort gold's trend trades.** Yields, breakevens and VIX agreeing with the trade lift the average by +0.00 to +0.05R, nowhere near significant; silver and the S&P 500 make it slightly worse. With round 20 (real yields, dollar, volatility, positioning), that is ten macro filters with no edge: the daily trend and multi-timeframe checks already carry what these measure.
- **The horizon models call direction slightly better than a coin (up to 52.5%) and still lose after costs on every market and horizon, in almost every year.** A small hit-rate edge on short horizons is smaller than a spread. They also show the weakness the write-up names: before a 6-hour gold call is scored, price typically moves 22 bp (about $9 at $4,000) against it.
- **Big US news is the one recurring signal.** Gold trends that start within 24 hours after an FOMC statement, jobs report or CPI release averaged +0.38R against +0.14R, ahead before and after 2015. That's the third look (round 23 E2 p 0.003 on 40 trades; round 27 L6 had 9), and it still misses the bar. The trades overlap with E2, so this isn't independent confirmation. It stays a note for the live record, not a rule.
- **What the bot already does from the write-up:** every alert stays in the journal (`data/outcomes.csv`), win or lose, and new strategies run on paper (the shadow tier) until enough live trades judge them.

## Round 32: the setups the live rules skip (23 Nov 2026)

`round32_skipped_setups.py`, `round32_results.json`. Pre-registered and committed before it was run. The trend rules take one trade at a time, so a setup that passes every check while a trend trade is open (or on the candle one closes) is thrown away. Each skipped setup was run on its own through the live state machine, with the same order, expiry, cancel-on-flip, exits and costs. Bar p < 0.05 / 2.

| Test | Trades | Per week | Avg R | p | Halves | Verdict |
|---|---|---|---|---|---|---|
| S1 gold, 2004-26 | 452 | 0.39 | +0.036 | 0.23 | −0.033 before 2015, +0.097 from | fail |
| S2 Bitcoin, 2016-26 | 213 | 0.44 | +0.116 | 0.064 | +0.081 before 2022, +0.157 from | fail |

**0 of 2 pass.** hypotheses_tested rises from 1,380 to 1,382 (recorded here only).

- **Gold's skipped setups have little edge left.** A setup that forms while a trade is already running is late in the move. It averaged +0.04R against the taken trades' +0.17R, and lost in 2004-15. It was positive in every period since 2016 (+0.09 to +0.18R), but a split like that, after a flat decade, isn't something to trade.
- **Bitcoin's skipped setups are the closer miss:** positive in every period (+0.08 to +0.35R) but p 0.064 on 213 trades. They would also double the risk on the same move: in 14% of cases both trades lost.

## Round 33: gold's trend rules with a 15-minute trigger (23 Nov 2026)

`round33_m15_trigger.py`, `round33_results.json`, data `data/xauusd_m15_*.csv.gz` (Dukascopy, 2008-2026, 451,923 candles). Pre-registered and committed (2dad1f3) before the data was downloaded. The live state machine runs on 15-minute candles, with every candle count unchanged and the daily and 4-hour checks unchanged. Bar p < 0.05 / 2; 300+ trades; positive in every period.

| Test | Trades | Per week | Avg R | p | 2008-15 | 2016-22 | 2023-24 | 2025-26 | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| F1 15-minute trigger | 2,638 | 2.72 | +0.003 | 0.44 | +0.003 | −0.005 | −0.114 | +0.139 | fail |
| F2 F1 + the 1-hour Heikin Ashi agrees | 1,631 | 1.68 | +0.074 | 0.0032 | +0.085 | +0.033 | −0.025 | +0.239 | fail: 2023-24 negative |

On its own, the faster trigger has no edge. Adding the 1-hour candle's agreement makes it positive and significant, but it lost in 2023-24 (192 trades). 36% of its trades come while an hourly trade is already open in the same direction.

## Round 34: new rules for 15-minute gold (23 Nov 2026)

`round34_m15_new_rules.py`, `round34_results.json`. Pre-registered and committed (cdb0cd0) before round 33's results and before any 15-minute candle was read. Four families of intraday rules, with 15 variants between them. The best variant per family was picked on 2008-18 and judged once on 2019-26 (bar p < 0.05 / 4).

| Family | Best on 2008-18 | Search avg | Hold-out trades | Hold-out avg | p | Verdict |
|---|---|---|---|---|---|---|
| P Trend pullback (RSI) | RSI(14) < 30 | −0.141R | 231 | −0.034R | 0.70 | fail |
| D Donchian breakout | 96 candles | +0.036R | 702 | +0.030R | 0.20 | fail |
| A Asian-range breakout | either side, range < 1 ADR | −0.009R | 1,934 | −0.004R | 0.58 | fail |
| N New York opening range | 13:30-14:30, either side | −0.040R | 1,938 | −0.013R | 0.74 | fail |

**0 of 4 pass.** Every pullback variant lost heavily (−0.14 to −0.20R): buying 15-minute dips inside gold's trend is the wrong side of it. The opening-range breakouts are flat after costs. hypotheses_tested rises from 1,382 to 1,399 (2 + 15; recorded here only).

## Reproduce
```
python3 research/stage1.py   # video rules with different exits
python3 research/stage2.py   # 840-combination search over three strategy families
python3 research/stage3.py   # exit styles on the chosen signal
python3 research/holdout.py  # final check on the untouched holdout, by year, cost sensitivity
python3 research/round2.py   # 36 single changes vs current rules (2016-2024)
python3 research/round3.py   # entry buffer sweep + greedy combinations
python3 research/lockbox.py  # one-time final test on 2008-2015
python3 research/cross_market.py   # same rules on silver + 4 FX majors
python3 research/gold_direction.py # longs vs shorts, up vs down years
python3 research/round4_tradingview.py # 20 TradingView indicators x 3 uses
python3 research/round5.py             # 21 more indicators, calendar, USD and silver filters
python3 research/round5_standalone.py  # 10 well-known standalone strategies
python3 research/round5_insideday_checks.py # robustness of the one that passed
python3 research/round6.py              # 6 pre-registered ideas, Bonferroni-corrected
python3 research/round6b_allocation.py  # inside-day risk weight sweep
python3 research/round7_synthetic.py   # shuffle test + random-walk control
python3 research/round8_multiple_testing.py # deflated Sharpe / multiple-testing haircut
python3 research/round9_entries.py      # four new entry mechanisms
python3 research/round10_markets.py     # the three strategies on 21 other markets
python3 research/round10_btc_checks.py  # Bitcoin: costs, weekends, shuffle test
python3 research/round11_literature.py  # nine published anomalies (SSRN etc.)
python3 research/round11_noise_checks.py # stress tests on the Nasdaq noise-area pass
python3 research/round11_noise_30.py     # the Nasdaq pass on 09:30 candles (+ 'check')
python3 research/round26_flow.py         # COT positioning and volume/VWAP filters (re-check of 18/20)
python3 research/round12_beyond_gold.py   # nine documented edges on other markets
python3 research/round12_ibs_checks.py    # stress tests on the IBS index pass
python3 research/round13_more_markets.py  # IBS on FX/commodities/Bitcoin + four more
python3 research/round14_relative_value.py # pairs and cross-sectional tests
python3 research/round15_ibs_new_indices.py # IBS on ten unseen indices
python3 research/round16_commodities_crypto.py # gold strategies on 16 more markets
python3 research/round16_eth_checks.py      # stress tests on the Ether inside-day pass
python3 research/round16_eth_live_check.py  # live code vs research on Ether
python3 research/round17_more_fx_indices.py # gold strategies on 30 more markets
python3 research/round18_volume.py         # five volume tests (Dukascopy volume)
python3 research/similar_setups.py         # build data/similar_setups.json (alert history line)
python3 research/round19_portfolio.py      # the five strategies as one portfolio
python3 research/round20_risk_macro_sizing.py # tail protection, macro filters, sizing
python3 research/round21_positioning_and_market_filters.py # CFTC positioning, one filter per market
python3 research/round22_springs_upthrusts.py # David Paul's springs and upthrusts on gold H4
python3 research/round23_events_funding_metalabel.py # news timing, funding, sessions, meta-label
python3 research/round24_exits.py           # three exit changes for gold trend trades
python3 research/round25_quant_regimes.py    # quantitative-finance regime filters
python3 research/round27_lockbox_2004_07.py  # sealed 2004-07 test of the live rules and five near misses
python3 research/round28_new_edge.py         # four new daily gold edges from 2004 (+ live parts on survivors)
python3 research/round29_52wk_markets.py     # the 52-week breakout on 67 other markets (research only)
python3 research/round30_reverse_after_breakeven.py # reverse after a breakeven stop (research only)
python3 research/round33_m15_trigger.py          # gold rules with a 15-minute trigger (research only)
python3 research/round34_m15_new_rules.py        # new 15-minute rules, searched then held out (research only)
python3 research/round36_trend_shift_exit.py      # round 36b: take the second half off when the trend turns after TP1 (research only)
python3 research/round37_new_inputs.py            # GLD flows, round-number stops, options expiry, China calendar, dollar lead (research only; downloads the GLD archive)
python3 research/round38_headlines_shocks.py       # headline posts, news surprise size, shock hours (research only; downloads two post archives)
python3 research/round39_gbpjpy.py                 # four GBPJPY ideas researched for the yen crosses (research only)
python3 research/round41_real_volume_2020.py       # real COMEX gold volume, Sep 2020 on (research only; downloads Yahoo GC=F daily; round 40 is void)
python3 research/round32_skipped_setups.py      # setups skipped while a trade is open (research only)
python3 research/round31_macro_horizon.py         # macro filters and 3/6/12-hour forecasts (needs scikit-learn, ~25 min)
python3 research/round12_ibs_live_check.py  # live code vs research on US IBS
```

## Round 35: swing high/low strategies on 31 FX pairs (24 Nov 2026)

`round35_fx_swings.py`, `round35_results.json`. Pre-registered and committed (77c36a2) before it was run. Bradley asked whether a swing high/low strategy would work on forex. Swing points are daily highs (lows) above (below) the two days either side, used only once confirmed. Each pair was charged its own costs, and each trade was judged after removing the pair's average drift. Target 2R, out after 20 days at most, one trade at a time per pair.

| Test | Trades | Per week (31 pairs) | Drift-adjusted R | Pairs positive | p (pairs / months) | Before 2017 / from 2017 | Double costs |
|---|---|---|---|---|---|---|---|
| W1 breakout of the last swing, with the 50-day trend, stop at the last opposite swing | 6,146 | 6.3 | **−0.020** | 14 of 31 | 0.85 / 0.83 | −0.013 / −0.025 | −0.035 |
| W2 sweep and reclaim: trade back inside after a poke beyond a swing, stop at that day's extreme | 7,392 | 7.6 | **−0.016** | 16 of 31 | 0.78 / 0.80 | +0.003 / −0.032 | −0.056 |

**0 of 2 pass.** hypotheses_tested rises from 1,399 to 1,401 (recorded here only).

**What it says:**
- **Both are coin flips minus the spread.** Over 13,500 trades, the average is within a few hundredths of an R of zero, about half the pairs are up and half down, and both get worse from 2017. That is what a market with no edge in the rule looks like.
- **The "liquidity grab" reversal does not work on daily FX.** Before 2017 it was flat at best; since then it loses.
- **Nothing changes in the bot.** FX now has eight failed strategy families.

## Round 36: Kalman-filter pairs trading (25 Nov 2026)

Bradley asked whether HP, band-pass or Kalman filters would work.
- **HP:** the standard HP filter is two-sided: it uses future prices, so a backtest on it is fake. One-sided, it is a lagging moving average, which earlier rounds already covered.
- **Band-pass:** assumes a stable cycle length, which gold and FX don't keep.
- **Kalman:** the one genuinely new use is tracking a moving hedge ratio between two linked markets and trading the gap when it stretches. No earlier round traded a spread.

**The test.** Ten pairs, fixed in advance: gold/silver, gold/platinum, WTI/Brent, EURUSD/GBPUSD, AUDUSD/NZDUSD, EURUSD/USDCHF, AUDJPY/NZDJPY, S&P/Dow, S&P/Nasdaq, DAX/Euro Stoxx.
- **Filter:** a Kalman filter on daily log closes, y = a + b·x.
- **Entry:** when the forecast error passes 2 standard deviations, trade the gap back at the next open, with b frozen at entry.
- **Exit:** when the error crosses zero, at a stop 2 standard deviations against, or after 20 days.
- **Costs:** charged on both legs.

The script is `round36_kalman_pairs.py` and the results are in `round36_results.json`.

**Two amendments, both logged in the script.** The textbook noise settings (Ve 1e-3, delta 1e-4) are in dollar-price units. On log prices they produced 2 trades, then 10, in 18 years. The fix was a scale-free running Ve, delta 1e-7 and a diffuse start. Both changes were made only after seeing trade counts that showed the filter was mis-scaled, and the final version was run once.

| | Trades | Per week | Avg R | Win | Pairs up | p (pairs) | p (months) | Before 2017 | From 2017 | Double costs | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Kalman pairs | 373 | 0.4 | +0.042 | 57% | 4/10 | 0.34 | 0.28 | +0.067 | +0.032 | +0.013 | fail |

| Pair | Trades | Avg R | Win |
|---|---|---|---|
| WTI / Brent | 67 | +0.34 | 73% |
| EURUSD / USDCHF | 27 | +0.49 | 48% |
| S&P / Dow | 18 | +0.27 | 78% |
| AUDUSD / NZDUSD | 29 | +0.22 | 69% |
| EURUSD / GBPUSD | 32 | −0.00 | 50% |
| S&P / Nasdaq | 35 | −0.01 | 49% |
| Gold / silver | 65 | −0.14 | 52% |
| DAX / Euro Stoxx | 26 | −0.14 | 50% |
| AUDJPY / NZDJPY | 61 | −0.21 | 54% |
| Gold / platinum | 13 | −0.43 | 38% |

**Fail.** The pooled average is slightly positive (+0.04R). However, only 4 of the 10 pairs make money, and neither the across-pairs nor the across-months test is anywhere near significant.

WTI/Brent looks best (+0.34R over 67 trades). Picking it out after seeing the results would be cherry-picking, though. It would need its own pre-registered test on data it hasn't seen, and there is none left. Gold/silver, the pair most relevant to this bot, loses.

hypotheses_tested rises from 1,401 to 1,402 (recorded here only).

## Round 36b: take the second half off when the trend turns after TP1 (25 Nov 2026)

*Numbering note (added when the branches were merged on 29 Nov 2026): this round and the Kalman round 36 above ran on separate branches on the same day and both counted from 1,401. The running totals quoted from here on are therefore one below the true count of hypotheses tested.*

`round36_trend_shift_exit.py`, `round36b_results.json`. Pre-registered and committed (6c665ff) before either exit was simulated. **Research only:** nothing in the bot changed. hypotheses_tested rises from 1,401 to 1,403 (recorded here only).

Bradley asked whether the bot could tell members to start thinking about taking profits once a gold trend trade has hit TP1, has its stop at entry, and the trend is turning, making TP2 less likely. Such a heads-up only helps if acting on it pays, so the test acts on it: the second half closes at the hourly close where the turn is seen. Nothing changes before TP1 is banked, which makes this different from round 24's chandelier trail and from the old whole-trade `exit_mode "ha"`. Every live gold trend trade is re-run from its fill; the base re-run reproduced the live state machine's R on all 720 trades from 2008-26 and all 121 from 2004-07. Bar: gain above zero with paired one-sided p < 0.05 / 2, positive in 2008-15, 2016-24 and 2025-26, and not negative in 2004-07.

| Test | Trades changed | Gain per trade, 2008-26 | p | 2008-15 / 2016-24 / 2025-26 | 2004-07 | Verdict |
|---|---|---|---|---|---|---|
| T1 4-hour Heikin Ashi candle turns against the trade after TP1 | 99 of 720 | +0.002R | 0.37 | +0.007 / −0.001 / −0.007 | −0.011 | fail |
| T2 hourly Heikin Ashi candle turns against the trade after TP1 | 217 of 720 | +0.008R | 0.19 | +0.003 / +0.012 / +0.012 | +0.027 | fail |

The base averages +0.182R per trade. **0 of 2 passed.**

**What it says:**
- **Getting out early when the trend turns after TP1 makes no real difference.** The 4-hour turn is a coin flip. The hourly turn is slightly ahead in every period, but by less than a hundredth of an R a trade on 2008-26, far from the bar.
- **Why it doesn't help:** after TP1 the worst case for the second half is breakeven, so cutting it early mostly swaps a small locked-in gain for the TP2 trades it would have reached. The two roughly cancel.
- **No "consider taking profits" alert.** It would ask members to act without improving their results, and the posted track record would stop matching what they did. TP1, stop to entry, TP2 stay as they are. The hourly turn can be watched in the live record but is not a candidate.

## Round 37: five inputs the candles don't contain (25 Nov 2026)

`round37_new_inputs.py`, `round37_results.json`. Pre-registered and committed (b813d0b) before any input was joined to a trade. **Research only:** nothing in the bot changed. hypotheses_tested rises from 1,403 to 1,408 (recorded here only).

Bradley asked for more creative ways to find a concrete edge. 36 rounds searched gold's own candles, and the filters kept failing because the live multi-timeframe checks already carry what price says. This round used information the candles don't hold, or flows forced by a known schedule. T1-T4 are judged on every live gold trend trade (720 in 2008-26, 121 in 2004-07). T5 is a standalone hourly rule. Bar: p < 0.05 / 5 = 0.01 on 2008-26, with the same direction in every period that has at least 5 trades in the group, 2004-07 included.

The first run reported T2 as void because the exit re-run differed from the live R on 8 trades. The cause was rounding: the live state machine keeps the unrounded risk beside rounded prices. The re-run was changed to use the stored risk, after which it matched all 841 trades. T2's numbers had not been seen before the fix, and the other four tests are unaffected.

| Test | Group | The rest | p | 2008-15 / 2016-24 / 2025-26 / 2004-07 (group vs rest) | Verdict |
|---|---|---|---|---|---|
| T1 Trade agrees with the last 5 days of GLD ETF flows | +0.260R (476) | +0.008R (218) | 0.0031 | +0.24 vs +0.00 / +0.22 vs −0.00 / +0.47 vs +0.07 / **+0.02 vs +0.22** | fail (2004-07) |
| T2 Move a stop that sits just beyond a round price 0.25R further out | +0.014R gain (133 exposed) | | 0.41 | −0.01 / +0.05 / −0.02 / −0.18 | fail |
| T3 Signal on COMEX gold options expiry day or the day before | −0.133R (65) | +0.213R (655) | 0.0099 | +0.17 vs +0.17 / −0.44 vs +0.22 / 3 trades / +0.07 vs +0.06 | fail |
| T4 Signal in the Chinese New Year or Golden Week window | +0.315R (85) | +0.164R (635) | 0.23 | +0.21 vs +0.16 / +0.34 vs +0.13 / +0.49 vs +0.30 / −0.29 vs +0.09 | fail |
| T5 Gold catches up after a big hourly dollar move (3-hour hold) | −2.20bp a trade (1,550) | | 0.95 | −2.4 / −1.5 / −4.3 bp | fail |

**0 of 5 passed.**

**What it says:**
- **GLD flows are the strongest lead in 37 rounds, and they still fail.** On 2008-26, trades in the same direction as the last week's GLD flows made +0.26R a trade and the others made almost nothing, in every period and at p = 0.003. Keeping only those trades would have kept nearly all the profit with two thirds of the trades. The pre-registered bar also required 2004-07, and there it went the other way (+0.02R against +0.22R, 62 trades with the flow). GLD launched in November 2004 and grew from nothing through 2007, so its flows then were mostly launch buying. That may explain the reversal, but the explanation came after the result and does not rescue the test. The data cannot settle it further: every year with GLD flows has now been used. Only live trades can, so the flow direction is worth recording on each live trade and checking in a few months.
- **Options expiry looks bad only in 2016-24.** It made no difference in 2008-15 or 2004-07, and 2025-26 has 3 trades. One period carrying the whole result is what noise looks like.
- **Round-number stop runs don't hurt our stops.** Moving an exposed stop further out did nothing on average and lost in three of four periods.
- **The Chinese calendar points the right way for 2008-26 but is far from significant,** and it reversed in 2004-07.
- **Gold does not lag the dollar by an hour.** Trading the catch-up lost 2.2 basis points a trade after costs, in every period. Any lag is gone within the hour.
- **Nothing changes in the bot.**

## Round 38: headline posts, the size of the news surprise, shock hours (27 Nov 2026)

`round38_headlines_shocks.py`, `round38_results.json`. Pre-registered and committed (da826ad) before the post archives were downloaded or any split was looked at. **Research only:** nothing in the bot changed. hypotheses_tested rises from 1,408 to 1,411 (recorded here only).

The ideas came from a 27 Nov scrape of r/algotrading. Two posts there described intraday systems losing on days a presidential post or headline moved the market, and round 23's near miss (gold trend signals just after an FOMC statement or jobs report) raised the question of whether the size of the surprise is what matters. Consensus forecasts were not affordable (the only Apify calendar source charges $0.01 a row), so the surprise is measured from gold's own move in the release hour. The posts come from two free archives on GitHub: UNC's Trump_Tweets_Example (90,554 posts, Twitter and Truth Social, 2009 to 8 Jan 2026) and stiles' trump-truth-social-archive (29,469 Truth Social posts, Feb 2022 to 2 May 2026). Neither is committed. Bar: p < 0.05 / 3 = 0.0167 and the same direction in every period with at least 5 trades in the group.

| Test | Group | The rest | p | Periods (group vs rest) | Verdict |
|---|---|---|---|---|---|
| N1 Market-relevant post (tariffs, China, Fed, Iran, war, oil and similar) in the 2 hours before the signal, terms 1 and 2 only | +0.431R (15) | +0.167R (200) | 0.39 | term 1 +0.40 vs +0.08 / term 2 +0.48 vs +0.32 | fail, and the wrong way |
| N2 Signal within 24h after an FOMC, jobs or CPI release that moved gold 3x a normal hour | +0.508R (38) | +0.163R (682) | 0.019 | +0.56 vs +0.15 / +0.53 vs +0.13 / **+0.29 vs +0.34** / **+0.04 vs +0.06** | fail |
| N3 Signal within 24h after any hour that moved 3x a normal hour | +0.191R (495) | +0.162R (225) | 0.73 | +0.20 vs +0.09 / +0.15 vs +0.16 / +0.28 vs +0.46 / −0.05 vs +0.31 | fail |

**0 of 3 passed.**

**What it says:**
- **Sitting out after a headline post would not have helped the trend trades.** The 15 trades signalled within two hours of a market-relevant post did better than the rest in both terms, not worse. Headline risk hurts the scalpers on Reddit; for multi-hour trend trades, a post that moves gold tends to start the move the rules then follow. The post archive ends on 2 May 2026, so later term-2 trades all count as "no post"; that can't flip the result, because the group already did better. No news pause.
- **The size of the surprise doesn't sharpen round 23's near miss.** Trend signals after a big release did well in 2008-15 and 2016-24 again (+0.5R against +0.15R), but slightly worse than the rest in 2025-26 and 2004-07, and p missed the bar. Most of round 23's 40 trades are the same trades, so this is the same near miss seen again, not new evidence. It stays a thing to watch in the live record.
- **A big hour on its own means nothing for the next day's trend trades.** Roughly two thirds of trades follow such an hour, and they do no better than the rest.
- **Nothing changes in the bot.**

## Round 39: GBPJPY, with ideas researched for the yen crosses (27 Nov 2026)

`round39_gbpjpy.py`, `round39_results.json`. Pre-registered and committed (fb29023) before any rule was run on GBPJPY. **Research only:** nothing in the bot changed. hypotheses_tested rises from 1,411 to 1,415 (recorded here only).

Bradley asked for an edge on GBPJPY and for other markets to be researched afresh rather than tried with gold's rules. Four ideas came from how a yen carry cross works, each with someone forced or slow on the other side: equities reprice risk before the yen crosses (from the 27 Nov r/algotrading scrape); carry unwinds are forced deleveraging (Brunnermeier, Nagel and Pedersen 2008; the IMF's 2019/136 finds yen unwinds run twice as fast when VIX is high); the carry premium is pay for crash risk that arrives in stressed markets (Menkhoff et al. 2012; Clarida, Davis and Pedersen 2009); and Japanese importers buy dollars into the 9:55 Tokyo fix on gotobi days (Bessho, Sugimoto and Suzuki, arXiv 2301.13204). Costs 2.5 basis points a round trip, plus financing on positions held overnight. Bar: p < 0.05 / 4 = 0.0125.

One deviation from the pre-registration: FRED timed out from this machine, so financing uses the Bank of England and Bank of Japan policy rates by decision date instead of the OECD 3-month rates. Only G2 and G3 use financing. The 2026 BoJ steps come from press reports. Neither change moves financing by more than a fraction of a basis point a day.

| Test | Result | p | 2008/12-15 / 2016-24 / 2025-26 | Verdict |
|---|---|---|---|---|
| G1 S&P 500 moves 2 sd in an hour and GBPJPY lags: trade the catch-up for 3 hours | −1.43bp a trade (1,230) | 0.97 | −2.2 / −0.9 / −2.9 bp | fail |
| G2 Sell after a 2-sd down day, hold 5 days | −1.1bp a trade (159) | 0.53 | −17.8 / +14.1 / +3.8 bp | fail |
| G3 Hold GBPJPY long with carry only when VIX is below its 1-year median | +1.68bp a day calm (3,196) vs −0.26bp (2,397) | 0.15 | calm ahead / ahead / **behind** | fail |
| G4 Gotobi: long 18:00-01:00 UTC into the Tokyo fix | +0.12bp (1,167) vs −2.62bp on other days | 0.45 / 0.008 | +0.9 / −0.3 / −1.5 bp | fail |

**0 of 4 passed.**

**What it says:**
- **GBPJPY does not lag the S&P 500.** Trading the catch-up lost after costs in every period, as gold did against the dollar in round 37. Any lag is gone within the hour.
- **Carry unwinds don't reliably keep going.** Selling after a crash day lost heavily in 2008-15 (the bounces after 2008) and made money in 2016-24. It nets out at zero.
- **Carry in calm markets is the most economically sound result and still not enough.** Holding GBPJPY only when VIX is below its one-year median made about 2.4% a year with financing, against nothing on the other days, in 2009-15 and 2016-24, but 2025-26 went the other way and p is 0.15. It is a slow, daily, buy-and-hold-style return, not a signal stream, and would not suit alerts even if it had passed.
- **Gotobi days really are different, but not profitable.** The overnight hold into the fix did 2.7bp better on gotobi days than on other days (p 0.008), the right way in every period. But the plain hold loses on ordinary days, and on gotobi days it only breaks even after costs, so there is nothing to trade. Importers' dollar buying is visible in GBPJPY; it is smaller than the spread.
- **Nothing changes in the bot.** FX now has twelve failed strategy families.

## Rounds 40-41: real COMEX gold volume (27 Nov 2026)

`round40_real_volume.py`, `round41_real_volume_2020.py`, `round40_results.json` (void), `round41_results.json`. Pre-registered and committed (ac4deb2, 9427900) before the volume was joined to any trade in the window each one reports. **Research only:** nothing in the bot changed. hypotheses_tested rises from 1,415 to 1,421 (recorded here only; round 40's three count although void).

Round 18 found nothing in volume, but it had only Dukascopy's proxy volume, which is the broker's own flow. Real gold futures volume is the one input the research never had. Yahoo Finance serves daily candles for the continuous COMEX gold future (`GC=F`) with volume from 2000, free. The file is saved to `data/volume/gc_daily_yahoo.csv` and gitignored, because Yahoo's terms bar redistribution and the repo is public. From round 40 on, a period needs at least 20 trades in the group before it counts toward the "same direction in every period" rule, instead of 5. This was decided before round 40 because five trades let noise veto a result.

**Round 40 is void.** Yahoo's `GC=F` volume is not exchange volume before 2020. In 2008-19 its median is about 100 contracts a day; from 27 May 2020 it is about 190,000. So the early years carry one thin contract's volume. The jump also tripped the pre-registered cleaning rule (a day more than 4 times the median of the last 20 valid days is invalid), which then marked every later day invalid. Round 40's numbers therefore come only from the junk years and are not used. No trade from 2020 on had been joined to volume, so round 41 re-ran the same three tests on Sep 2020 to Nov 2026 alone, with volume read from 1 June 2020.

| Test (Sep 2020-26) | Group | The rest | p | 2020-24 / 2025-26 (group vs rest) | Verdict |
|---|---|---|---|---|---|
| Q1 Trend trade after a day with above-average volume (round 18's V2, real volume) | +0.282R (130) | +0.186R (111) | 0.50 | +0.15 vs +0.24 / +0.56 vs +0.08 | fail |
| Q2 Inside-day trade after a quiet inside day (round 18's V4, real volume) | +0.103R (163) | +0.212R (44) | 0.53 | +0.02 vs +0.29 / +0.31 vs −0.03 | fail, worse |
| Q3 Trend trade after volume dried up (last 5 days under 0.8x the previous 60) | +0.429R (48) | +0.190R (193) | 0.16 | +0.49 vs +0.12 / 19 trades | fail |

**0 of 3 passed.**

**What it says:**
- **Real volume says what proxy volume said: nothing usable.** Above-average volume before a trend trade helped in 2025-26 and hurt in 2020-24. Quiet inside days were worse, as round 18 found with proxy volume.
- **Volume drying up before a trend trade is the only lead, and it is weak.** Those trades made +0.43R against +0.19R, but on 48 trades with p = 0.16, and 2025-26 has too few to count. It is a note for the live record, not a rule.
- **The free data is the limit.** Six years of daily volume give about 245 trend trades, so only a very large effect could pass. A longer real series (Databento's 1-minute GC bars go back to June 2010) is the only way to settle the dry-up lead. It is not worth buying on this evidence alone.
- **Nothing changes in the bot.**

## Strategy factory, batch 1 (27 Nov 2026)

`factory.py`, `factory_batch1.md`, `factory_batch1.json`; design in `FACTORY.md`. Rules committed (fa45d97) before the first run. 268,128 rules on 19 markets; 8,587 passed the 2008-19 build test; the best 20 that beat random entries and did not duplicate each other were cut once on 2020-26 at p < 0.0025. **0 of 20 passed.** All 20 were versions of one entry, a break of the London first-hour range (mostly GBPUSD and EURUSD); 16 of them were still positive in 2020-26 and five came within a factor of four of the bar. hypotheses_tested rises from 1,421 to 1,441 (recorded here only). See `factory_batch1.md` for the proposals for batch 2.

## Strategy factory, batch 2 (27 Nov 2026)

`factory_batch2.py`, `factory_batch2.md`. Committed (6204f13) before the run. Part A: batch 1's five London first-hour near misses all hold at 1.5 times costs. Part B: with at most 3 rules per entry family and the London first-hour family left out, 18 rules were cut on 2020-26 and **1 passed**: a Nasdaq 100 hourly 55-candle breakout, buys only, with the 12-month return up and a 2-ATR trail (+0.262R, 568 trades, p 0.0021 against 0.0028). A check after the result shows about 40% of that is Nasdaq's rise (random buys with the same exit made +0.10R; the rule beat them at p 0.013). hypotheses_tested rises from 1,441 to 1,459 (recorded here only). Six candidates proposed for silent tracking.


## Strategy factory, live tracking (28 Nov 2026)

`../factory_live.py`, `../dukascopy_feed.py`, `factory_live_check.py`, workflow `factory.yml`. The six batch 2 candidates (the Nasdaq breakout and the five London first-hour rules at 1.5 times costs) are tracked silently on Dukascopy candles by the research harness itself. Closed trades are journalled as nursery candidates and posted only to #candidate-tracking. Replay checks are identical to the full-history research run: with a 450-day window, and when stepped every 4 hours over 60 days (98 trades, none missing or extra). Details in FACTORY.md, "Step 2 as built". No new hypotheses.


## Round 42: The Inner Circle Trader's models (1 Dec 2026)

`ICT.md` (pre-registration and amendments), `ict_lab.py`, `ict_round.py`, `ict_results_m15.json`, `ict_fetch_m5.py`; live tracking in `../ict_live.py`. Bradley asked for every video on ICT's YouTube channel (927 uploads, about 652 hours) to be gone through and the teaching applied to the bot for testing. The captions were read by machine and the defining passages in full; seven of ICT's models became exact rules (the 2022 mentorship model, silver bullet, OTE, unicorn, SMT with silver, macros, Judas swing), each with four context filters (none, ICT daily bias, the bot's daily trend, 20-day premium/discount) and two exits (ICT's own stop management from episode 41, or the bot's). Search 2016-21, hold-out 2022-26 once, bar p < 0.05 / 7.

**15-minute gold (amendment 2): 0 of 5 families pass.** The sweep, shift and gap sequence is rare on 15-minute candles (about 12 trades a year), so the 2022 model, OTE, unicorn and Judas swing had no variant with 150 trades and fail on count. The silver bullet lost in the search years (best variant −0.11R, 373 trades) and its pick was flat on the hold-out (+0.02R, 227 trades, p 0.4; −0.19R in 2022-23, +0.17R in 2024-26).

| Descriptive check (not a test) | Result |
|---|---|
| ICT daily bias: day closes in the bias direction | 51% (2016-21), 47% (2022-26) |
| ICT daily bias: day reaches the previous day's high (bullish) or low (bearish) | 65% both periods, against a base of about 48% (partly mechanical: a close beyond the earlier range leaves the next day near the level) |
| Share of the day's highs and lows made in New York 07:00-10:00 | 19.4%, in 13% of the hours |
| Same, London 02:00-05:00 | 9.5%, in 13% of the hours |
| New week opening gap midpoint traded back to in the same week | 97% (gold's weekend gaps are small) |

**5-minute gold (amendment 4, Twelve Data on the runner, `ict-round.yml`): 0 of 6 families pass.** Twelve Data's 5-minute gold starts on 16 March 2020 and it serves no 5-minute silver, so the search years are March 2020 to 2021 and SMT (F5) could not be tested. The 2022 model, unicorn, OTE and Judas swing had no variant with 150 search trades. The silver bullet and the macros had plenty, and both lost: −0.29R and −0.21R a trade in the search years for the plain versions, and the picks lost again on the hold-out (silver bullet with the daily trend −0.21R over 470 trades; macros with the daily trend −0.11R over 703). `ict_results.json`, `ict_round_log.txt`.

| Plain variant (no filter, ICT's stop management), 2022-26, not a test | Trades | Avg R |
|---|---|---|
| 2022 mentorship model | 161 | −0.09 |
| Silver bullet | 1,425 | −0.26 |
| Unicorn | 88 | −0.16 |
| Macros | 1,967 | −0.18 |
| OTE (target the leg's end) | 40 | −0.19 |
| Judas swing | 57 | −0.02 |

The descriptive checks on 5-minute candles agree with the 15-minute ones: the ICT bias day closes its way 55% (2020-21) and 48% (2022-26) of the time; New York 07:00-10:00 holds 18.7% of the day's highs and lows in 13% of the hours and London 02:00-05:00 8.9%.

**Verdict:** none of ICT's models has an edge on gold after costs in this test; the two that trade often (silver bullet, macros) lose clearly. What holds up is a timing fact, not a setup: gold's daily extremes cluster in New York's 07:00-10:00. All seven models stay tracked silently (`ict-live.yml`, hourly, Twelve Data), labelled as failed tests with their backtest averages in nursery.json, cards in #candidate-tracking only. hypotheses_tested rises by 104 in all (48 on 15-minute, 56 on 5-minute), from 1,459 to 1,563 (recorded here only).

## Round 43: Support/Resistance Channels and SMC Structures (3 Dec 2026)

`SRSMC.md`, `srsmc_lab.py`, `srsmc_round.py`, `srsmc_results.json`, `srsmc_round_log.txt`, `tests/test_srsmc.py`. Pre-registered and committed before it was run. Bradley asked for two TradingView indicators to be implemented in the bot: LonesomeTheBlue's Support Resistance Channels and LudoGH68's SMC Structures and FVG. Both are ported line by line, and seven setups were built on their alerts and levels (channel break, channel rejection, BOS, CHoCH, Fibonacci pullback, gap with structure, and structure and channel breaks together), each on 15-minute and hourly gold, 60 variants. Search 2008-18, hold-out 2019-26 at p < 0.05 / 14. One amendment after the first run: market fills less than $0.20 from their stop are skipped (one fill a fraction of a cent from its stop had swamped an average); no pick changed.

**0 of 14 passed.** The structure breaks are close to break-even (the hourly CHoCH with the daily trend made +0.16R in 2008-18 and -0.01R after); the channel trades and the script's gaps lose 0.2-0.55R a trade, mostly to costs on small stops. All 14 picks are tracked silently (`srsmc_live.py`, `srsmc-live.yml`, hourly), labelled as failed tests in nursery.json, cards in #candidate-tracking only. hypotheses_tested rises from 1,563 to 1,623 (recorded here only).

## Round 44: S/R channels and SMC structure on the gold trend strategy (3 Dec 2026)

`round44_structure_filters.py`, `round44_results.json`, `round44_log.txt`. Pre-registered and committed before it was run. Round 43 found no edge in either indicator as an entry, so this round asked whether they improve the live trend strategy the way a discretionary trader would use them: 720 trend trades 2008-26 and 121 in 2004-07 (the exit re-run matches the live R on all of them), indicators read at the signal candle's close.

| Test | Group | Rest | p | Verdict |
|---|---|---|---|---|
| R1 a channel stands between entry and target | +0.198R (239) | +0.174R (481) | 0.78 | fail |
| R2 entry at a channel on its own side | +0.122R (348) | +0.238R (372) | 0.15 | fail |
| R3 hourly SMC structure agrees | +0.192R (592) | +0.133R (128) | 0.57 | fail |
| R4 CHoCH in the trade's direction in the last 12 candles | +0.398R (73) | +0.157R (647) | 0.066 | fail |
| R5 close the rest on a CHoCH against the trade after TP1 | -0.000R a trade, 39 of 720 changed | | 0.52 | fail |

**0 of 5 passed.** Blocking resistance does not hurt the trend trades, and buying at support, if anything, does worse (it puts the stop closer to where the level breaks). The one lead is R4: trend trades taken within 12 hours of a CHoCH their way made +0.40R against +0.16R, better in all three periods since 2008 but not in 2004-07 (8 trades) and not below the bar. It goes on the watch list for the live record, not into the rules. hypotheses_tested rises from 1,623 to 1,628 (recorded here only).

## Round 45: a better fill on the live gold trend trades (3 Dec 2026)

`round45_better_fills.py`, `round45_results.json`, `round45_log.txt`. Pre-registered and committed before it was run. After the live entry triggers, wait for a limit at a better price instead; same stop, targets and size, so results are in the live trade's R, and a limit that never fills scores 0R. 720 trend trades 2008-26 (the re-run matches the live R on all of them) and 121 in 2004-07.

| Variant | Live | With the limit | Gain | Filled | Verdict |
|---|---|---|---|---|---|
| L1 midpoint of the signal candle, 4 hours | +0.182R | +0.081R | -0.101R | 435/720 | fail |
| L2 0.25R better, 4 hours | +0.182R | +0.052R | -0.130R | 419/720 | fail |
| L3 the nearest S/R channel between stop and entry, 4 hours (else the live fill) | +0.182R | +0.126R | -0.055R | 527/720 | fail |
| L4 0.5R better, 8 hours | +0.182R | +0.012R | -0.169R | 349/720 | fail |

**0 of 4 passed; every version is worse in every period since 2008.** The reason is plain in the split (descriptive): trades whose price came back to the limit made -0.12R to -0.36R live, and those that never came back made +0.64R to +0.69R. The edge is in the trades that run straight away, and a limit misses exactly those. The live stop-order entry stays. This is also a caution for the Sentinel's V1 pullback reads; its V5 control will show whether they suffer the same. hypotheses_tested rises from 1,628 to 1,632 (recorded here only).

## Round 46: guardrails for the live gold strategies (3 Dec 2026)

`round46_guardrails.py`, `round46_results.json`, `round46_log.txt`, `data/guardrails.json`; live check `guardrails.py`. Committed before it was run. Nothing here looks for edge.

**Part A, what to expect** (Monte Carlo of 10,000 resampled sequences of the backtest trades, 2008-26):

| Strategy | Trades | Avg | Next 50 trades: drawdown median / 95% / 99% | Losing streak 95% / 99% | Next 100: drawdown 95% |
|---|---|---|---|---|---|
| Trend | 720 | +0.182R | 5.1R / 10.3R / see json | 6 / see json | 12.9R |
| Inside-day | 722 | +0.103R | 4.8R / 9.9R / see json | 8 / see json | 13.2R |

`guardrails.py` now runs after every hourly check: a live drawdown or losing streak beyond the 95th percentile is a warning and beyond the 99th an alarm, posted once per change to the staff reports channel. The weekly gate still decides demotion.

**Part B, the same-direction cap** (skip a new gold trade while one is open the same way; inside-day at half risk): it skips 140 of 1,442 trades and costs 13.5% of total R (167.8R to 145.2R), and the worst drawdown does not fall (18.3R to 18.9R). It met the bar (at least 20% less drawdown for at most 10% of R) only in 2025-26. **Not proposed.** hypotheses_tested rises from 1,632 to 1,633 (recorded here only).

## Round 47: follow-through, cut the trades that don't run and add to the ones that do (3 Dec 2026)

`round47_follow_through.py`, `round47_results.json`, `round47_log.txt`. Pre-registered and committed before it was run. Round 45 found the edge sits in trend trades that run at once; round 2's time stops cut every trade, these cut only trades without follow-through, and nothing had tested adding to winners. Because round 45 saw the pattern on the 2008-26 trades, the sealed 2004-07 trades also had to agree. The re-run matches the live R on all 841 trades.

| Rule | Gain a trade, 2008-26 | p | 2008-15 | 2016-24 | 2025-26 | 2004-07 | Verdict |
|---|---|---|---|---|---|---|---|
| F1 cut at 4 hours if under +0.5R and no TP1 | -0.088R | 1 | -0.097 | -0.085 | -0.070 | -0.005 | fail |
| F2 the same at 8 hours | -0.052R | 0.99 | -0.093 | -0.015 | -0.042 | -0.021 | fail |
| P1 add half at TP1, stop at entry, target TP2 | +0.006R | 0.34 | -0.011 | +0.009 | +0.056 | +0.001 | fail |
| P2 add half at TP1, stop at entry, target 3R | +0.030R | 0.077 | +0.001 | +0.048 | +0.068 | +0.088 | fail, near miss |

**0 of 4 passed.** Cutting slow trades loses in every period: slow starters recover often enough that cutting them costs more than it saves, so round 45's split is not something a rule can act on early. Adding half at TP1 and letting it run to 3R is positive in all four periods, including the sealed 2004-07 (+0.09R), but small and not below the bar. It is the lead to watch. hypotheses_tested rises from 1,633 to 1,637 (recorded here only).

## Round 48: the risk mix across the three gold streams (3 Dec 2026)

`round48_sizing.py`, `round48_results.json`, `round48_log.txt`. Pre-registered and committed before it was run. Trend at 1, inside-day (I) and the 4-hour trigger (H) each at 0-1 in quarters, 25 mixes, judged on return per worst drawdown (MAR) on one account. Trades: the live code's replay, 720 trend (+0.182R), 722 inside-day (+0.103R), 526 four-hour (+0.139R). Monthly correlation: trend and inside-day 0.08, trend and four-hour 0.41, inside-day and four-hour 0.03.

Search 2008-18 picked I 0, H 1 (MAR 5.66 against today's 4.61). Hold-out 2019-26: it made more (+121.0R against +83.6R) with a larger drawdown (12.0R against 8.2R), so MAR was slightly lower (10.11 against 10.19), and clearly lower in 2019-22 (2.66 against 4.11). **Not proposed: today's mix (I 0.5, H 0) stays.** More total R is available from the four-hour trigger at the cost of deeper drawdowns and up to 2.0R open at once instead of 1.5R; that is a risk appetite choice, not a better mix. hypotheses_tested rises by 25, from 1,637 to 1,662 (recorded here only).

## Round 49: improved S/R channels and SMC structure (3 Dec 2026)

`SRSMC_V2.md`, `srsmc_v2.py`, `round49_improved.py`, `round49_results.json`, `round49_log.txt`. Pre-registered and committed before it was run. Bradley asked for the faults found in porting his two TradingView scripts to be fixed and the fixed versions tested: channels sized by ATR, needing two pivots and scored on recent rejections; structure from confirmed swings with one break per swing; gaps read on time and at least 0.1 ATR wide.

**Part A, round 43's setups: 0 of 14 passed.** The fixes cut the losses that came from tiny stops and unsized gaps (gap trades -0.55R to -0.32R a trade on 15-minute, -0.42R to -0.21R hourly; channel breaks -0.30R to -0.16R and -0.22R to -0.11R), but nothing turned positive except the hourly CHoCH with the daily trend (+0.066R, 361 trades, p 0.16, negative in 2019-22).

**Part B, round 44's filters: 0 of 4 passed.** The near miss from round 44 does not survive the cleaner definition: trend trades within 12 hours of a swing-based CHoCH their way made +0.14R against +0.20R. Round 44's lead was tied to the original script's quirks, so W6 in the live watch should be read with that in mind. hypotheses_tested rises by 64, from 1,662 to 1,726 (recorded here only).

**Verdict:** the improved versions are better tools for reading a chart (fewer false breaks, no noise gaps, channels that mean the same on every timeframe) and are on the desk chart and in `tradingview/`, but neither gives the bot an edge as a rule.

## Round 50: a confirmation system for gold (3 Dec 2026)

`CONFIRM.md`, `round50_confirmation.py`, `round50_results.json`, `round50_log.txt`. Pre-registered and committed before it was run. Bradley asked for the best combination of indicators to use as confirmation. Twelve candidates (RSI, MACD, EMA 21/50, EMA 200, Supertrend, squeeze momentum, ADX with DI, 4-hour EMAs, round 49's structure, WaveTrend, the day's average price, not stretched from EMA 21) in every combination of one to three, plus "k of 11 agree".

**Part A, confirmation of the live trend trades: fail.** The best of 304 combinations on 2008-19 was RSI + EMA 21/50 + not stretched (+0.275R a trade on 189 confirmed trades, against +0.144R for all 449). On 2020-26 it reversed: confirmed trades made +0.132R (117) and unconfirmed ones +0.328R (154), so filtering would have cut the hold-out from 65.9R to 15.5R. It held on 2004-07 (+0.118R against -0.011R), but the hold-out decides.

**Part B, a chart signal: fail.** The best of 297 on 2008-19 was close above EMA 200 + squeeze momentum + not stretched (+0.045 ATR over 12 hours after costs). On 2020-26 it made +0.049 ATR a day (p 0.22) and on 2004-07 -0.051 ATR.

hypotheses_tested rises by 603 (601 searched, 2 tested), from 1,726 to 2,329 (recorded here only). **Verdict:** no combination of these indicators confirms the trend trades or gives a chart signal that holds on unseen data. Filtering the trend trades by any of them risks removing the trades that pay.

## Round 51: taking profit early on the inside-day breakout (3 Dec 2026)

`IB_EXITS.md` (pre-registered, fbdbfe6), `round51_ib_exits.py`, `round51_results.json`, `round51_log.txt`. On 3 Dec an Ether breakout was more than 1R up during the day and closed at the daily close for +0.18R. Five alternative exits were replayed on every trade the live code takes, choosing on the early years and testing once on the later ones.

| Exit | Ether 2023-26 | Gold 2020-26 |
|---|---|---|
| Now: hold to the daily close | +0.216R (135) | +0.137R (235) |
| Take all at +1R | +0.097R | +0.095R |
| Take all at +1.5R | +0.101R | +0.117R |
| Half at +1R, stop to entry | +0.165R | +0.131R |
| Stop to entry once +1R is touched | +0.233R | +0.167R |
| Stop to +0.5R once +1R is touched | +0.213R | +0.158R |

**Ether: pass.** Chosen on 2017-22: stop to entry once +1R is touched. On 2023-26 it adds +0.016R per trade (paired one-sided p = 0.042). It is now the live Ether rule: an alert tells members to move the stop to entry, and the trade still closes at the daily close. The live code reproduces the research on all 328 Ether trades.

**Gold: fail.** Chosen on 2008-19: stop to +0.5R once +1R is touched. On 2020-26 it adds +0.020R per trade (p = 0.19), and on the sealed 2004-07 trades it loses 0.025R per trade. Gold's rule is unchanged.

Every take-profit version made less than holding to the close in both markets: the breakout pays through the days that run, and capping them costs more than the give-backs it saves. The breakeven move protects a trade that has been 1R up from turning into a loss; it does not lock in the 1R. hypotheses_tested rises by 12, from 2,329 to 2,341 (recorded here only).

## Round 52: a pattern atlas of SMC combinations (4 Dec 2026)

`PATTERNS.md` (pre-registered, 854d0a0), `round52_patterns.py`, `round52_results.json`, `round52_log.txt`. Bradley shared a 1-minute chart (CHoCH, BOS, pullback into an order block and a fair value gap on the 50-61.8% retracement, continuation) and asked for every pattern like it, with all its variations, to be tested against enough simulated price action to see where real logic forms. The grammar: 3 swing lengths, 4 kinds of break, 14 pullback zones (four retracement lines, FVG, order block, hourly S/R channel, previous day's level, and six overlaps of two zones), 3 entries, 4 higher-timeframe filters and 4 sessions: 8,064 patterns and 711,460 trades on 15-minute gold, 2008-26. The same search ran on 20 simulations in which each day's candles were put in a random order.

**0 of 8,064 passed; none reached validation.** No pattern had a discovery t above 3 (the best was 2.47, and it lost in 2016-20). The simulations, with the sequence inside each day destroyed, produced 0.05 discovery passes on average: real gold did no better than scrambled gold. All trades together averaged -0.16R in 2008-15, -0.19R in 2016-20 and -0.12R in 2021-26. Without the $0.35 cost, the 5-candle-swing trades average -0.011R and move +0.001 ATR over the next 16 candles: the patterns carry no information about direction, and the cost of trading them makes them lose. Deeper pullbacks did worse (78.6%: -0.33R; 38.2%: -0.13R), and confirmation entries lost less than limit orders (-0.10R against -0.22R).

hypotheses_tested rises by 8,064, from 2,341 to 10,405 (recorded here only). **Verdict:** on 15-minute gold these SMC sequences are a way of describing what price did, not of predicting what it does next. Nothing is tracked live.

## Round 53: studying the noise in indicator states (4 Dec 2026, exploratory)

`NOISE.md` (pre-registered, 794e296), `round53_noise.py`, `round53_results.json`, `round53_log.txt`. Bradley asked for the indicators' own mathematics (Supertrend distance, slope, flat steps and flips; squeezes; structure position; distances to gaps, channels and averages) to be measured on every candle and the data left to show which states line up with what price does next. 61 features on 15-minute gold; every single bin and every pair of bins (34,443 cells), and a gradient-boosted model, against 10 simulations with each day's candles shuffled.

**0 passed.** 419 cells survived validation on real gold, but the shuffled simulations produced between 2,810 and 5,091 each, so the real data did not beat chance as the test defined it. The model's 2021-26 top and bottom 10% made +0.17 ATR before costs and +0.015 ATR after (p 0.66); every simulation's model did better than that. The shuffled surrogate turned out to be a poor null: fixing each day's net move while scrambling its order creates predictable reversion inside the day, so it inflates the simulated results. Round 54 replaces it with nulls that keep the real dependence. Round 53 also swept every pair of features without restriction and had no embargo or leakage audit, so it is recorded as exploratory only. hypotheses_tested rises by 34,444, from 10,405 to 44,849 (recorded here only).

## Round 54: a pre-registered price-action feature study (4 Dec 2026, exploratory)

`FEATURE_STUDY.md` (plan and feature dictionary, frozen with file hashes in `round54/plan_lock.json`, 5fdca3d and 68c7e81), `round54_feature_study.py`, and `round54/`: `REPORT.md`, `ATLAS.md`, `summary.json` (ledger, nulls, audits), `singles.csv.gz`, `pairs.csv`, `shortlist.json`. Bradley supplied a full specification for studying indicator mathematics against what price does next. 37 features on every eligible 15-minute gold candle, 14 outcomes (direction, favourable and adverse excursion, and range at 1, 4 and 16 hours, plus a long and a short trade with Aurum's costs), 559 tests with block-robust statistics, chronological splits with a 90-day embargo and purging, a leakage audit (0 mismatches in 925 feature and 5,570 outcome checks), and three nulls (200 circular shifts, 20 moving-block resamples, 10 within-day shuffles).

**162 associations passed validation and kept their sign on 2021-26; 0 are potentially actionable.** 122 concern the size of the next move: volatility is predictable, as is well known. The 28 on the trades are a cost effect, with the same feature helping longs and shorts alike because costs shrink relative to a wider ATR; every quintile of every feature loses money on both trades after costs. Direction holds only a one-hour reversal after strong candles (rho -0.03 and -0.02; about 0.03 ATR against costs of about 0.2). The ridge model failed (2015-20 correlation +0.017, -0.25R a trade). The real search beats the shift and shuffle nulls but not the block-day null, which keeps the volatility structure that drives the largest statistics. 2021-26 was not virgin (rounds 52-53), so nothing here is confirmatory. Nothing was added to the bot. hypotheses_tested rises by 559, from 44,849 to 45,408 (recorded here only).

## Round 56: Lumn Desk's new readings (5 Dec 2026)

`DESK56.md` (plan committed in bd993a5 before any result), `round56_desk.py`, `round56_results.json`. Bradley asked for the momentum, volatility, displacement and conditions readings added to Lumn Desk (PR #142) to be tested alone and together against the daily trend rule, with realistic costs. Six fixed filters on the 720 live trend trades (2008-26) and the sealed 2004-07 trades, and one standalone displacement-continuation rule replayed with Aurum's simulator and cost model.

**0 of 7 passed.** No filter improved the trend trades: the conditions grade "Partial or better" kept the worse trades (+0.161R kept against +0.234R dropped), "Aligned" caught only 35 trades, and the momentum, volatility and displacement filters made no significant difference. Displacement continuation made +0.034R a trade (PF 1.07, p 0.46), lost money in 2016-24 and in the sealed 2004-07, and drew down 46.9R, against the trend rule's +0.182R (PF 1.44, drawdown 12.2R). Nothing changes in the bot; the readings stay on the desk as descriptions, labelled as failed tests. hypotheses_tested rises by 7, from 45,408 to 45,415 (recorded here only).


## Lumn Desk flow ribbon settings (5 Dec 2026, display choice, not a trading test)

`desk_flow_settings.py`. Bradley asked for the flow ribbon to reflect strength as close to real time as possible. On hourly gold (held out 2020-26) and Ether (held out 2023-26) with tick volume, momentum length 5, volume pressure 5 and the score smoothed over 5 candles tracked the last three candles' move at rank correlation 0.60 (gold) and 0.58 (Ether), against 0.37 and 0.32 for the old 20/10 settings, with smaller colour steps per candle (0.098 against 0.113 on gold). No setting forecast the next three candles (about -0.01). Not counted in hypotheses_tested.

Round 2 (`desk_flow_legs.py`): 640 designs scored against hindsight legs of 3 ATR or more. The 5/5/5 settings were on the right side of the leg 70% of the time on gold 2020-26 (65.5% on Ether), turning 3 candles into a new leg. The best any design reached was about 73% (EMA 3 minus EMA 9, unsmoothed, but with about 50% bigger steps per candle). Chosen: the move over 3 candles in ATR, volume pressure over 8, weighted 70/30, smoothed over 8: 72% on gold and 68.5% on Ether, turning in 3 candles, with about 25% smaller steps than 5/5/5. Volume pressure added little: price alone did as well.

Round 3 (`desk_flow_flips.py`): about half of the flow's flips undid themselves within 5 candles (48% on gold 1h, 52% on 15m). A dead zone the reading must clear before the side changes beat waiting for confirming candles at every delay. At 0.15 it cut those whipsaws to 19% (1h) and 27% (15m) and flips per 100 candles from 11.7 to 6.1 (1h), for 1.3 points of accuracy (72.0% to 70.7%) and a turn one to two candles later (median 3 to 5 on 1h, 3 to 4 on 15m). Chosen as the default.

Round 4 (`desk_flow_joint.py`): all flow settings searched together (momentum as a 2-5 candle move or a fast-minus-slow EMA, volume window, weighting, smoothing, dead zone), keeping designs whose flips undo themselves within 5 candles at most 1 time in 5 on gold 1h 2016-19 and picking the most accurate. Chosen: EMA 2 minus EMA 6 in ATR, volume over 8, 85/15, smoothing 3, dead zone 0.25. Against the round 3 defaults on held-out data: gold 1h 72.2% vs 70.7% (median turn 4 vs 5 candles, whipsaws 20% vs 19%), Ether 1h 69.0% vs 67.1%, gold 15m 71.7% vs 71.1% (whipsaws 21% vs 27%).
