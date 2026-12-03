# Round 51: taking profit early on the inside-day breakout (pre-registered 3 Dec 2026)

On 3 Dec 2026 an Ether inside-day breakout went more than 1R into profit during
the day, then closed at the daily close for +0.18R, because the rule holds every
trade to the close of the day. Bradley asked for a way to keep more of moves like
that. This file is committed before any alternative exit is run.

## Trades

The live inside-day rules, replayed by `signals.ib_step` itself, so entries,
stops and costs are exactly what members are sent:

* **Ether**: `market_cfg("eth")` on 24/7 hourly Ether (`data/markets/ethusd_h1.csv.gz`),
  weekday inside days only, $1.40 cost.
* **Gold**: the main config on 2008-26 gold history, $0.35 cost; and the sealed
  2004-07 file as a final check.

## Exits compared

Each alternative changes only what happens between the entry and the day's close.
They are judged on hourly candles from the candle after the fill. Within one
candle a stop is assumed to be hit before a target (the cautious order), and a
stop moved by a target touch applies from the next candle.

| Code | Exit |
|---|---|
| NOW | current rule: stop at the other side, close at the day's close |
| T1 | take the whole trade off at +1R |
| T15 | take the whole trade off at +1.5R |
| P1 | take half off at +1R, move the stop to entry, the rest closes at the day's close |
| BE1 | once +1R is touched, move the stop to entry; otherwise as now |
| L05 | once +1R is touched, move the stop to +0.5R; otherwise as now |

## Test

For each market separately:

* **Choose on the early years only**: Ether before 2023, gold 2008-19. The
  alternative with the highest average R is chosen. Later years are not looked at.
* **One test on the later years** (Ether 2023-26, gold 2020-26): the per-trade
  difference, chosen minus NOW, is above 0 with one-sided p < 0.05 (paired t),
  and for gold the sealed 2004-07 difference has the same sign.

A pass changes the live rule for that market (alerts and the track record), with
the tested numbers in the alert text. A fail leaves the rule as it is.
hypotheses_tested rises by 12 (5 alternatives searched and 1 tested per market).
