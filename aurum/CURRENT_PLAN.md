# The Current: information beyond the chart (pre-registered plan)

Written 29 November 2026, before any of the data below was joined to a price or any test was run.
Code: `aurum/current.py` (to be written against this plan; the plan does not change after it runs).

## Why this study

The language sweep (`SWEEP_PLAN.md`) read every chart we hold in every way the language allows and
found nothing that survives validation. Price already contains what price says. An edge, if there is
one, has to come from information the chart does not contain: money moving into or out of a market,
how the crowd is positioned, what rates and the dollar are doing, and what the news turned out to be.

Forty rounds have touched this information before, almost always as a **filter on the bot's gold
trend trades**, and almost always without effect. Two leads came closest:

* **GLD flows** (round 37, T1): trend trades agreeing with the last 5 days of GLD holdings made +0.26R
  against +0.01R for the rest on 2008-26 (p 0.003), but reversed in 2004-07, GLD's launch years.
* **After big US releases** (rounds 23, 31, 38): trend trades in the 24 hours after FOMC, CPI or jobs
  reports made +0.4 to +0.5R against +0.15R, three times, never clearing the bar.

Both were looked at on every year from 2008 to 2026, so no historical split is untouched for them.
This plan therefore has two parts: **Part A** judges those two leads on live data only, and **Part B**
tests the information in a way it has never been tested here: as a **standalone signal of direction**,
on its own horizon, across the markets it naturally belongs to.

## A new slot: Current

If anything passes, it enters the language as a sixth slot, **Current** (placeholder name, Bradley's
call), alongside Tide, Pulse, Ground, Clock and Hand. Its words say whether outside information runs
with the trade: **flow** (money in or out), **crowd** (positioning), **rates** (yields and the dollar),
**fear** (volatility gauges) and **news** (the release just out). Each word is fixed by the test that
proved it, and only proven words are shown in readings.

## Part A: the two seen leads, judged forward only

`research/live_watch.py` (PR #74) already tags every live gold trend trade from 28 November 2026 with
W1 GLD flows agree, W2 within 24 hours after FOMC or jobs, W3 agrees with gold's 12-month return, and
W4 COMEX volume dried up, and fixes its review point (40 live trend trades) and reading rule in advance.
This plan adopts it unchanged and adds only automation: a monthly workflow that runs it and posts the
table to the staff channel. No historical number is used to judge Part A.

## Part B: standalone tests (never run before in this form)

### Timing (what was known when)

* **COT** (weekly, Tuesday positions released Friday 15:30 New York): acted on at the next open after
  the release, normally Sunday evening or Monday.
* **FRED and Treasury series** (daily, published after the close): acted on at the next day's open
  (New York 17:00 trading day), one full day after the value's date.
* **GLD holdings** (published after New York's close): acted on at the next day's open.
* **CBOE VIX and VIX3M** (daily closes): acted on at the next day's open.
* **Releases** (FOMC, CPI, jobs report): the release hour's own move is known when that hour closes;
  trades start at the next hour's open.

### The tests

Every test enters at the stated open and exits after a fixed number of trading days (or hours for E),
measured in the market's daily ATR (hourly ATR for E) after its costs. "Extreme" means beyond the
20th or 80th percentile of the trailing 3 years (756 trading days or 156 weeks), so every threshold
uses only the past.

| ID | Market(s) | Signal | Trade | Hold |
|---|---|---|---|---|
| **Flow** | | | | |
| F1 | Gold | GLD 5-day change in tonnes is extreme | with the flow | 5 days |
| F2 | Gold | GLD 20-day change is extreme | with the flow | 20 days |
| **Crowd** (CFTC disaggregated, managed money net long as % of open interest) | | | | |
| C1 | Gold | weekly change in the net is extreme | with the change | 5 days |
| C2 | Gold | the net itself is extreme (top or bottom 10% of 3 years) | against the crowd | 20 days |
| C3, C4 | Silver | as C1, C2 | | |
| C5, C6 | Copper | as C1, C2 | | |
| C7, C8 | WTI crude | as C1, C2 | | |
| C9, C10 | Natural gas | as C1, C2 | | |
| C11, C12 | Softs, pooled (cocoa, coffee, sugar, cotton, soybeans, orange juice) | as C1, C2 | | |
| **Rates and the dollar** (FRED) | | | | |
| R1 | Gold | 10-year real yield (DFII10) 5-day change is extreme | gold against the yield move | 5 days |
| R2 | Gold | broad dollar (DTWEXBGS) 5-day change is extreme | gold against the dollar move | 5 days |
| R3 | Gold | 10-year breakeven (T10YIE) 5-day change is extreme | gold with the breakeven move | 5 days |
| R4 | USDJPY | 2-year yield (DGS2) 5-day change is extreme | USDJPY with the yield move | 5 days |
| R5 | USD majors, pooled (EUR, GBP, AUD, NZD, CAD, CHF, JPY against USD) | 2-year yield 5-day change is extreme | the dollar with the yield move | 5 days |
| **Fear** | | | | |
| V1 | S&P 500, Nasdaq 100, Dow, Russell 2000, pooled | VIX up 25% or more over 5 days | long | 5 days |
| V2 | Same indices, pooled | VIX above VIX3M (curve inverted) at the close | long | 10 days |
| V3 | Gold | gold volatility index (GVZCLS) up 25% or more over 5 days | against gold's own 5-day move | 5 days |
| V4 | Yen crosses, pooled (AUDJPY, NZDJPY, CADJPY, EURJPY, GBPJPY, CHFJPY) | VIX up 25% or more over 5 days | short the cross (yen strength) | 5 days |
| **News** (release hour moved at least 2 hourly ATR) | | | | |
| E1 | Gold | FOMC, CPI or jobs release hour | with the release hour's move | 24 hours |
| E2 | Gold | as E1 | with the release hour's move | 72 hours |
| E3 | USD majors, pooled | as E1 | with the release hour's move | 24 hours |
| E4 | US indices, pooled | as E1 | with the release hour's move | 24 hours |
| **Cross-asset** | | | | |
| X1 | USDCAD | WTI 5-day move is extreme | against oil (oil up: sell USDCAD) | 5 days |
| X2 | Bitcoin | funding rate extreme (8-hour average over 3 days, top or bottom 10% of the past year) | against the paying side | 3 days |

29 tests in all. Signals within a test that would overlap an open trade of the same test and market
are skipped, so trades never overlap.

Overlap with earlier rounds, stated now: F1 uses the same 5-day GLD flow as round 37's T1, but as a
standalone gold trade rather than a filter on the bot's trades, so it is related, not independent.
E1 and E2 are related to the post-release trend trades of rounds 23, 31 and 38 in the same way. For
these three, a pass in this plan is still only provisional: the final word belongs to Part A's live data.
C2 for gold is related to round 20's B3 and round 26's C2 (positioning as a filter), and V1 is a
documented effect in the literature. All earlier trials stay counted in the ledger.

### Splits and costs

The lab's calendar: discovery 2008-2017, validation 2018-2021, holdout 2022-01-01 to 2026-11-23,
opened once per test that passes validation, forward after. Series that start later (GVZCLS mid-2008,
Bitcoin funding 2019, VIX3M 2007) use what they have; a test without 60 discovery trades is reported
as "too little history" and not judged. Costs are the sweep's per-market model (spread once, slippage
of 3% of an hourly-equivalent ATR on entry and exit), and every result is rechecked at 1.5x costs.

### The gate (fixed now)

1. **Discovery:** at least 60 trades, average net R above 0 at 1.5x costs, and significant after a
   Benjamini-Hochberg correction at q = 0.05 across the 29 tests (cluster-robust t by week).
2. **Validation:** at least 30 trades, average above 0, t of 2 or more, and positive in at least 3 of
   the 4 years (2 of 4 when fewer than 40 trades).
3. **Holdout, opened once:** above 0 with t of 2 or more is **proven**; above 0 but weaker is **weak**;
   below 0 is **contradicted**.
4. **Pooled tests** must also be positive on at least 60% of their markets in discovery and validation.

A proven test becomes a word in the Current slot and goes to silent live tracking (staff channel only),
like every other candidate. It reaches members only if it holds on live data and Bradley decides so.

## Data, and keeping it current

| Source | Series | How it is fetched | In the repo |
|---|---|---|---|
| CFTC open-data API (publicreporting.cftc.gov) | disaggregated COT for the ten commodity markets | script, weekly (it accepts scripts) | yes (public data) |
| SPDR Gold Shares archive | GLD tonnes held, daily since Nov 2004 | script at run time | **no**: its terms bar redistribution, so it stays in a gitignored cache |
| FRED | DFII10, DGS2, DTWEXBGS, T10YIE, GVZCLS, VIXCLS | GitHub Actions (FRED refuses this Mac's scripts); files present to 18-20 Nov 2026 | yes |
| US Treasury | daily real and nominal yield curves | script (reachable), as FRED's live fallback | yes |
| CBOE | VIX3M daily history | script | yes |
| Binance (already in `data/macro/funding_btcusdt.json`) | Bitcoin funding | script | yes |
| Dukascopy (existing files) | prices for every market above | already held | yes |

## What gets built after this plan is committed

1. `aurum/current.py`: loaders for each source with the timing rules above, the 29 tests, the gate,
   ledger records (origin "current") and `store/current.json`.
2. Tests for the timing rules (no value is used before its publication time) and the gate.
3. A `current` view in the Aurum Discord command and dashboard showing each test's verdict, and,
   for anything proven, today's reading.
4. A monthly workflow for Part A (`live_watch.py`), posting to the staff webhook only.

Nothing here changes the bot's live rules or alerts.

## Results (29 November 2026)

`aurum.current.run()`; 29 tests, BH q 0.05. **None passed discovery, so every holdout stays sealed.**
Net R per trade in the market's ATR after costs (discovery 2008-2017, validation 2018-2021):

| Test | Discovery n | R | t | Validation n | R | t | Verdict |
|---|---|---|---|---|---|---|---|
| F1 GLD 5-day flow, gold | 276 | −0.05 | −0.5 | 105 | +0.40 | 2.6 | rejected |
| F2 GLD 20-day flow, gold | 81 | −0.13 | −0.3 | 34 | +1.17 | 2.1 | rejected |
| C1 / C3 / C5 / C7 / C9 crowd change (gold, silver, copper, WTI, gas) | 97-226 | −0.34 to +0.13 | −2.0 to 1.3 | | | | rejected |
| C2 / C4 / C6 / C8 / C10 fade the crowd | 22-55 | | | | | | too little history |
| C11 / C12 softs | 4-15 | | | | | | too little history (data from 2017) |
| R1 real yields, gold | 327 | +0.11 | 1.2 | 130 | −0.04 | −0.3 | rejected |
| R2 dollar, gold | 329 | +0.01 | 0.1 | 128 | −0.28 | −2.0 | rejected |
| R3 breakevens, gold | 332 | +0.10 | 1.1 | 153 | −0.00 | −0.0 | rejected |
| R4 2-year yield, USDJPY | 307 | +0.01 | 0.1 | 116 | +0.04 | 0.2 | rejected |
| R5 2-year yield, USD majors | 2,148 | +0.04 | 0.6 | 812 | +0.09 | 0.7 | rejected |
| V1 VIX spike, buy indices | 94 | +0.62 | 1.9 | 138 | −0.19 | −0.5 | rejected |
| V2 VIX curve inverted, buy indices | 56 | +1.64 | 2.8 | 88 | +0.18 | 0.2 | too little history |
| V3 gold volatility spike | 31 | | | | | | too little history |
| V4 VIX spike, short yen crosses | 342 | +0.04 | 0.2 | 216 | +0.10 | 0.4 | rejected |
| E1 / E2 gold after a big release, 24h / 72h | 109 / 104 | +1.02 / +0.99 | 1.6 / 0.9 | 46 / 44 | −0.21 / −1.40 | | rejected |
| E3 USD majors after a big release | 643 | +0.01 | 0.0 | 263 | −0.91 | −1.7 | rejected |
| E4 US indices after a big release | 87 | −2.39 | −1.3 | 112 | +0.04 | 0.0 | rejected |
| X1 oil, USDCAD | 149 | −0.00 | −0.0 | 131 | +0.13 | 1.0 | rejected |
| X2 Bitcoin funding | 0 | | | 54 | +0.02 | 0.1 | too little history (data from 2019) |

What it says:

* **None of these sources predicts direction on its own** at the horizons it naturally moves on.
* **GLD flows changed character over time**: against the trade in 2008-2017, with it in 2018-2021 (t 2.6),
  matching round 37's filter result in the later years. An effect that flips between eras is not one to
  trade on history; Part A's live tracking is the right judge.
* **Gold after a big release** drifts with the release hour in discovery (+1.0 ATR over 24 hours) and gives
  it back in validation, so the post-release lead of rounds 23, 31 and 38 does not stand alone either.
* **The VIX curve inverting** was the strongest discovery result but had only 56 trades and nothing in
  validation.

Part A, as built: PR #74 is merged and `.github/workflows/live-watch.yml` runs `research/live_watch.py` on
the 1st of each month and commits `research/live_watch.md`. The script's own rule keeps its report out of
Discord, so the plan's monthly staff post was dropped in favour of that rule.

