# The language sweep: pre-registered plan

Written 29 November 2026, before any sweep result was computed. Code: `aurum/sweep.py`.

## The question

Across every chart we hold, on every timeframe, which sentences in the Aurum language are followed
by price movement strong and steady enough to trade after costs? A pattern only counts if it survives
every gate below. A sweep this wide will throw up thousands of things that look good by chance, so the
gates are set to be hard to pass by luck.

## Data

* Every hourly file in `data/` and `data/markets/`: gold (2003-), silver, platinum, palladium,
  copper, oil (WTI, Brent), gas, diesel, cocoa, coffee, cotton, sugar, orange juice, soybeans, 33
  currency pairs, 17 stock indices and 6 cryptocurrencies. Each is read on its own **H1**, and on
  **H4** and **D** bars built from it (New York 17:00 day).
* **M15**: gold (2008-). **M30**: Nasdaq 100. Any other 15-minute files present when the sweep runs.
* Splits, the same calendar for every market: discovery 2008-2017, validation 2018-2021, holdout
  2022-01-01 to 2026-11-23 (opened once per surviving pattern, only after validation), forward after.
  Markets whose data starts late simply have fewer discovery years.

## The reading of a bar

Every bar is read twice, once as a long and once as a short, in ten slots. Words are fixed rules on
what was known when the bar closed. Lengths scale with the timeframe ("higher frame" means 4x and 24x
the bar for M15 and H1, 6x and 30x for H4, 5x and 21x for D).

| Slot | Words | Rule |
|---|---|---|
| Tide | with, against, split | close above/below the 20-bar average of each higher frame |
| Pulse | turning, driving, fading, dead | 6-bar move of 1.5 ATR or more; turning = breaks the 8-bar extreme after a 1-ATR move the other way over 24 bars |
| Ground | stretched, wall, cramped, fair, open | more than 2 ATR beyond the 20-bar average; room to the 100-bar extreme under 0.5 / 1.5 / 3 ATR, or more |
| Clock | news, asia, london, new york, late (intraday); day (D) | UTC hour of the bar's close; US release windows first |
| Hand | clean, costly | costs at least 20% of the test trade's risk |
| Side | long, short | the direction itself (catches one-way drift) |
| Range | compressed, normal, expanded | ATR(14) / ATR(100) below 0.75 or above 1.33 |
| Day | mon ... fri, weekend | UTC weekday of the bar's close |
| Rhythm | inside, outside, push, reject, plain | the bar's shape: inside/outside the previous bar, close in the trade's or the opposite quarter of its range |
| Kin | with, against, quiet | the market's group (currencies, metals, energy, softs, indices, crypto), each peer signed by its discovery-period correlation, moved 0.75 ATR or more with or against the trade over 24 bars |

A phrase is one, two or three words from different slots.

## The test trades (probes)

Each reading is scored by three fixed trades entered at the next bar's open:

* **P1** stop 1.5 ATR, target 2R, out after 24 bars.
* **P2** out after 6 bars, measured in ATR.
* **P3** out after 24 bars, measured in ATR.

Costs per market group (spread in basis points of price, charged once; plus slippage of 3% of an
hourly-equivalent ATR on entry and exit): gold uses the lab's cost model; major currency pairs 0.8 bp,
other pairs 1.5 bp, emerging-market pairs 5 bp; stock indices 1.5 bp; oil 4 bp, gas and diesel 8 bp,
copper 6 bp, silver 8 bp, platinum and palladium 10 bp, softs 10 bp; Bitcoin and Ether 6 bp, other
coins 15 bp. Every result is also recomputed at 1.5x costs.

## Statistics

Trades from neighbouring bars overlap, so every t-statistic is cluster-robust: clusters are days
(M15, M30, H1), weeks (H4) or months (D). Pooled results cluster by calendar date across markets,
because markets move together.

## Gates (fixed now)

**Market patterns** (one phrase, one market, one timeframe, one probe):
1. Discovery: at least 200 trades, average net R above 0 at 1.5x costs, and significant after a
   Benjamini-Hochberg correction at q = 0.01 across every market test in the round.
2. Validation: at least 60 trades, average net R above 0, cluster t of 2.5 or more, and positive in at
   least 3 of the 4 validation years.
3. Holdout, opened once: average net R above 0 with t of 2 or more is a **proven pattern**; above 0
   but weaker is **weak**; below 0 is **contradicted**.

**Universal patterns** (one phrase, one timeframe, one probe, pooled over markets):
1. Discovery: at least 1,000 trades from at least 8 markets with 30 or more each; average above 0 at
   1.5x costs; BH q = 0.01 across every universal test; positive in at least 70% of those markets.
2. Validation: pooled t of 3 or more, positive in at least 60% of markets and in 3 of 4 years.
3. Holdout once, as above.

Patterns that pass validation are grouped where they share most of their trades, and each group is
reported once by its simplest phrase. Every test counts as a trial in the ledger.

## Rounds

Round 1 is everything above. If round 1 yields no proven pattern, round 2 runs once with the same
gates on four-word phrases built only from the slots that appeared in round 1's validated patterns,
or, if there are none, on Clock x Day x Side x Range (time-of-week drift). The sweep stops after
round 2 and reports what it found, including nothing. A proven pattern goes to silent live tracking,
like every other candidate. Members only see it if it then holds up on live data, and that call stays
Bradley's.

## Correction after round 1 (data quality, decided before round 1b ran)

Round 1's 98 discovery passes were almost all one market, cadjpy, whose 2008-2010 hourly data has stretches
of frozen quotes: the ATR collapses, so the test trades' stops become tiny and a normal move scores +10R
or more. That is a data fault, not a pattern. Round 1b repeats round 1 unchanged except for one generic
filter applied to every market: a reading is dropped when its ATR is under 15% of the market's median
ATR-to-price, or when any bar in its 24-bar test window has a range above 15 ATR. Round 1's tests stay
counted in the ledger; round 1b's are added to them.

## Results (29 November 2026)

| Round | Tests | Passed discovery | Passed validation | Holdouts opened |
|---|---|---|---|---|
| 1 (no data filter) | 1,205,445 market, 41,466 universal | 98 market, 0 universal | 0 | 0 |
| 1b (data filter) | 1,204,530 market, 41,457 universal | 6 market, 0 universal | 0 | 0 |
| 2 (Clock x Day x Side x Range) | 16,560 market, 768 universal | 0 | 0 | 0 |

No phrase in the language, on any of 68 markets and five timeframes, survived. Every holdout stays sealed.

What the strongest results were, and why they fail:

* **Round 1's and most of round 1b's top results are cadjpy's broken 2008-2010 data** (frozen quotes, so
  near-zero ATR and test trades scoring +7R to +24R on average). The filter removed most of it but not all;
  none of it held in validation. The rest of the cadjpy history is usable; that stretch is not.
* **The nearest genuine result is the S&P 500 at a 100-day high on the daily chart** (Ground = open,
  Side = long, held 24 days): +2.06 ATR per trade over 205 trades in discovery (t 4.8), +0.96 over 357 in
  validation (t 2.0). It is the well-known equity momentum effect, real but short of this plan's bar:
  not significant after correcting for 1.2 million tests, and below t 2.5 in validation.
* **Nasdaq 100 on H4, long after an expanded-range bar with a plain close**: t 4.9 in discovery, nothing
  in validation (+0.07).
* **The strongest universal phrases are all daily longs** (for example Tide = split + Side = long +
  Rhythm = reject, positive on 72% of 39 markets): the general upward drift of most markets from 2008
  to 2017, at t 3.2 at best in discovery, against a bar near t 5 after the correction. None reached t 3 in
  validation.
* **Time of week does not predict direction** on any market or pooled (round 2).

What it means: in price alone, read through these words, there is no pattern strong enough to trade that
also holds up on later years. The language's value so far is in describing how trades fail (the slots'
fault words), not in finding entries from price shape. As the plan says, the sweep stops here.
