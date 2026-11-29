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

## Correction (29 November 2026, before the run)

The heading above says the plan was written before any silver data was downloaded. That is true of the
new Dukascopy download, but not of silver as a whole: `data/xagusd_h1.csv` (2008 to 13 November 2026)
has been in the repo since earlier research rounds, and two of these hypotheses overlap work done on it:

* **S1** is a repeat. Round 10 (`research/round10_markets.py`) ran the bot's gold rules on silver:
  trend −0.028R over 691 trades, inside day +0.063R over 726, 4-hour trend +0.018R over 482. All three
  failed. S1 here reruns it with today's bot settings and silver's own cost model.
* **S3** is a near relative of the gold/silver pairs trade in round 14 (P5, −0.14R over 65 trades) and
  the Kalman pairs round, both of which lost. S3 trades silver alone, so it is a different rule, but the
  prior evidence is against it.

S2 and S4 were not tested before. The prior trials are already counted in the ledger's legacy count.

## Results (29 November 2026)

Run with `aurum.silver.run()` on `data/xagusd_h1.csv` (the full download was still running). All 11
variants were rejected in discovery, so the holdout stays sealed for every one. Net R per trade after
silver's costs:

| Hypothesis | Variant | Discovery trades | Discovery R | t | Validation trades | Validation R |
|---|---|---|---|---|---|---|
| S1 bot rules | trend | 66 | +0.24 | 1.87 | 30 | +0.02 |
| S1 bot rules | 4-hour trend | 55 | +0.21 | 1.40 | 24 | −0.15 |
| S1 bot rules | inside day | 376 | +0.10 | 0.70 | 175 | −0.01 |
| S2 gold leads | 1.0 ATR | 2,652 | −0.10 | −4.6 | 970 | −0.13 |
| S2 gold leads | 1.5 ATR | 1,674 | −0.09 | −3.1 | 528 | −0.09 |
| S2 gold leads | 2.0 ATR | 990 | −0.08 | −2.4 | 258 | −0.03 |
| S3 ratio | z 1.5 | 107 | −0.07 | −0.7 | 40 | −0.06 |
| S3 ratio | z 2.0 | 52 | −0.07 | −0.4 | 27 | −0.09 |
| S3 ratio | z 2.5 | 15 | −0.42 | −1.7 | 11 | −0.17 |
| S4 breakout | gold confirms | 971 | −0.16 | −4.6 | 368 | −0.13 |
| S4 breakout | silver alone | 567 | −0.16 | −3.1 | 241 | −0.05 |

What it says:

* **Silver does not catch up with gold.** When gold has run and silver has lagged, silver tends to keep
  lagging: buying the laggard loses, more so the smaller gold's move. The gap is information about
  silver, not a delay.
* **Gold confirming a silver breakout makes it worse, not better** (−0.16R either way in discovery,
  −0.13R against −0.05R in validation). London breakouts of the Asia range lose on silver at these costs.
* **The ratio does not pay one-legged** at any threshold; the stops are hit before the ratio reverts.
* **The bot's trend rule is the nearest miss**, as on most trending markets: +0.24R in discovery but
  short of t 2 on only 66 trades, and flat in validation. Not a pass.

S5 (Aurum's market layer, the language and SMC on silver) runs when the full download lands.
