# Lumn Desk: today's map (6 Dec 2026)

Bradley's critique of the 10-candle range bracket: it rode along with live
price and had no forecasting substance. Code: `desk_daymap.py`, pre-registered
in its docstring; each part built on the first 70% of the history and scored on
the last 30% (hourly gold 2008-2026, hourly bitcoin).

## Results

| Test | Gold | Bitcoin | Verdict |
|---|---|---|---|
| Race between the previous day's high and low: distance alone vs distance + trend readings (Brier) | 0.1913 vs 0.1915 | 0.2017 vs 0.2028 | The readings add nothing. Not used. |
| Session map band (10th-90th percentile of the day's remaining extension, by time of day and range used): coverage of the 80% band | high 0.90, low 0.92 | 0.91, 0.89 | Over-covers: the day's extreme is often already in. |
| Same band, width vs a band from the open alone | 1.12 vs 2.01 ADR | 1.03 vs 2.13 ADR | Half the width: real information. |
| Chance today's high is already in (by sixth of the day, range used, position in today's range), Brier | 0.138 vs 0.250 flat | 0.153 vs 0.249 | Strong and calibrated (bins within about 3 points on gold, 5 on bitcoin). |
| Chance today's low is already in, Brier | 0.145 vs 0.250 | 0.161 vs 0.250 | Same. |
| One-sided 80% room left for the high / low | held 0.835 / 0.856 | 0.841 / 0.817 | Slightly conservative, usable. |
| Gold-built table scored on bitcoin (high already in) | | 0.161 | Transfers across markets. |

## What the desk does with it

Lumn Desk embeds the table built on both markets (108 groups, each with at
least 30 days): for the current sixth of the day, range used in quarters of
the 14-day average daily range, and position in today's range, it reads the
chance that today's high and low are already in and the 80% room beyond each.
The panel's Today row says which extreme is still likely ahead (the path the
day has left); the chart draws today's high and low to the end of the day with
their room as dotted lines, the side still likely ahead thicker. The table was
built on hourly data; on other timeframes the same day is read the same way.

## Follow-up: where price most typically stops (6 Dec 2026)

`median_stop` in `desk_daymap.py`: for each cell, the median of the further
move among the days whose high (low) was not yet in. Held out (last 30%),
49.3% of breakout highs and 50.9% of breakout lows stopped short of the line,
against 50% for a perfectly placed median. The desk draws it as a thin line
inside the forecast zone: half of breakouts stop before it.
