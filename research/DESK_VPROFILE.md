# Volume profile on Lumn Desk (13 Dec 2026)

Bradley asked for our own, improved version of the volume profile. Before drawing anything, `research/desk_vprofile.py` tested which profile anchor and which of its levels carry information. Results are in `research/desk_vprofile.json`.

## Set-up

- Data: hourly candles with tick volume for gold, Ether, US30, S&P 500, Nasdaq 100 and Russell 2000 (2008-2022). Build years run to 2018; 2019-2022 is held out. 2023 onwards stays sealed.
- Profile: 40 rows, with each hour's volume spread evenly over the rows its range covers. The point of control (POC) is the fullest row and the value area holds 70% of the volume. HVNs and LVNs are local peaks and troughs of the smoothed profile.
- Anchors: the previous day (D), the previous week (W) and the structure leg since the last 10-candle swing pivot (S).
- Readings, each against a baseline that already knows distance:
  - **Reaction:** does a level hold on first touch, compared with random levels in the same range?
  - **80% rule:** a day that opens outside value and closes an hour back inside. Does it reach the far edge?
  - **Acceptance:** a first close outside value. Does price run on?
- Bar: an edge of at least 3 points with the same sign in the build and held-out years on at least 4 of the 6 markets, plus a pooled held-out edge of at least 3 points with z >= 2.

## Results

| Reading | Held-out rate vs baseline | Markets agreeing | Verdict |
|---|---|---|---|
| POC, VAH, VAL, HVN, LVN reactions (all anchors) | within about 3 points of random levels | 0-2 | fail |
| LVN, previous day | held 52.5% vs 48.9% (more than random, not less) | 1 | fail |
| **80% rule, previous week** | **far edge 25.4% vs 31.2%** | **4 (z -2.7)** | **pass (negative)** |
| Acceptance, previous week | ran on 65.6% vs 62.7% | 3 | near miss |
| Same readings on time (TPO) instead of volume | same picture | | volume adds nothing |

The held-out 80%-rule rates by market were: gold 26/29, Ether 27/31, US30 29/35, S&P 500 21/32, Nasdaq 24/30 and Russell 27/29. Every market sat below its distance baseline.

## What went on the desk

- **Last week's profile** (the only anchor with a passing reading), built from hourly candles. That lets the 1-minute chart show the whole week, even though it holds only two days of its own candles. It is drawn at the start of this week as faint rows in the candle colours (up hours blue, down hours red), with the value area slightly stronger. PW POC is a solid hairline and PW VAH/VAL are dotted. Rows and levels far outside the 300-candle window are left out so the chart keeps its scale.
- **Panel row 10, "Value":** the price's position against last week's value. When today opened outside value and an hour closed back inside, it reads "Back in last week's value · far edge ~1 day in 4", and a small caption on the chart says the same.
- PW VAH/POC/VAL also join the Levels row.
- No chance is attached to the levels themselves, because they held no better than random prices.
