# Silver: pre-registered plan (written 29 November 2026, before any silver data was downloaded)

Question: is there an edge in silver (XAGUSD) that the LumnFx bot could alert on? Silver is researched
on its own terms: gold's rules are tested on it only as a transfer check, not assumed to work.

## Data and protocol

* Dukascopy XAGUSD hourly and 15-minute bars from 2008, built from minute data (`aurum-history.yml`).
* Splits, the same years as gold: discovery 2008-2017, validation 2018-2021, holdout 2022-01-01 to
  2026-11-23 (opened at most once per hypothesis, only after validation passes), forward after that.
* Costs: spread 8 bp (about 2.5 cents at $30), slippage 3% of an hourly ATR, doubled in US news windows,
  1.5x at the daily rollover. Every result is net of costs, and must stay positive at 1.5x costs.
* Gate for every hypothesis (fixed now): discovery average net R > 0 with t >= 2 and at least 60 trades;
  validation average net R > 0 with t >= 1.5 and at least 30 trades; then the holdout once. Every
  variant tried counts as a trial in the ledger, failures included.

## Hypotheses

**S1. Transfer of the bot's gold rules.** The bot's gold trend and inside-day strategies run on silver
unchanged (same parameters, silver's own costs). Expectation: weaker than on gold; reported either way.

**S2. Gold leads, silver follows.** Silver often reacts to the same news as gold, later and harder.
Entry: at the close of an hourly bar where gold has moved at least 1.5 of its hourly ATR over the last
3 hours while silver has moved less than half as far in its own ATR, the same direction. Trade silver in
gold's direction; stop 1.5 silver ATR, target 2R, time exit 24 hours. Variants: gold move 1.0 / 1.5 / 2.0 ATR
(3 trials).

**S3. Gold/silver ratio extremes.** The ratio is mean-reverting over weeks. Daily: when the ratio's
60-day z-score is above +2 (silver cheap against gold) and the ratio closes lower than the day before,
buy silver at the next open; mirror for z below -2. Exit when the z-score crosses 0 or after 20 days;
stop 2 daily ATR. Variants: z 1.5 / 2.0 / 2.5 (3 trials).

**S4. Breakouts gold confirms.** Silver breaking its Asia-session range during London, taken only when
gold breaks its own Asia range the same way within the same hour, versus silver breaking alone. Stop at
the opposite side of the Asia range (capped at 2 ATR), target 2R, exit at the New York close. Two arms
(confirmed, unconfirmed), compared on the same gate (2 trials).

**S5. Aurum on silver.** The opportunity model, anatomy, fingerprints, the Aurum language and the SMC/ICT
study on silver's own candidates, exactly as on the other markets (logged by those modules).

## What happens with a pass

A hypothesis that passes validation and is not contradicted on the holdout is proposed for silent live
tracking (the bot posts it only to the staff candidates channel), like every other candidate. Members
only see silver alerts if it then holds up on live data, and that promotion stays Bradley's decision.
