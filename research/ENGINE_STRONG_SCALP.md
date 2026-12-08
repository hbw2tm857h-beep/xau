# Engine round 1: scalping the strong high / strong low

Pre-registered on 8 Dec 2026, before any 1-minute or 5-minute data for these markets was
loaded. Code: `engine/features/structure.py` (Lumn Desk's structure, ported line for line),
`research/engine_strong_scalp.py` (this round).

## Why

Bradley asked for a scalping strategy built especially on Lumn Desk's strong high / strong
low marker. Earlier structure rounds (43 and 49, `SRSMC.md`, `SRSMC_V2.md`) tested BOS,
CHoCH and Fibonacci pullbacks on 15-minute and hourly gold and none passed; the
spring/upthrust scalps on M5/M15 were negative before costs (7 Dec). The strong low itself
(the low the bullish leg broke structure from) has not been tested as an entry or exit
anchor, nor on 1-minute or 5-minute candles, nor outside gold.

## The marker

Exactly as Lumn Desk draws it (swing strength 3). After a bullish break the **strong low**
is the lowest low of the leg that broke the last swing high; it stays fixed until the next
break. The **weak high** is the highest high since the break. Bearish structure mirrors
this (strong high, weak low). "Range" below means weak minus strong, in price.

## Setups (bullish shown; bearish is the mirror image)

All need bullish structure and a range of at least 1 ATR 14 (smaller ranges are noise on
these timeframes). One open trade per market, setup and exit at a time.

* **P1 Discount limit.** A buy limit at strong low + 25% of the range, placed at the close
  of the candle the range qualifies, filled when a later candle trades down to it, cancelled
  if the structure breaks first. Stop: strong low - 0.1 ATR.
* **P2 Reclaim.** Price trades into the bottom 25% of the range without closing below the
  strong low, then a candle closes back above the 25% line: buy at that close. Stop: strong
  low - 0.1 ATR.
* **P3 Strong low lost.** A candle closes below the strong low while structure is still
  bullish (the leg's defended low gave way before a CHoCH printed): sell at that close.
  Stop: the highest high of the last 3 candles + 0.1 ATR.

Exits: P1 and P2 take profit either at the weak high as it stood at entry, or at 1.5R; P3 at
1.5R or 3R. Every trade is closed at the close of the 60th candle if neither level is hit.
When a candle touches both stop and target, the stop is assumed (conservative); a limit
filled on a candle that also touches the stop is a loss.

## Data and costs

Dukascopy 1-minute bid candles (free public datafeed), 1 Dec 2024 to 7 Dec 2026, for
XAUUSD, BTCUSD, USATECHIDXUSD (NAS100), USA30IDXUSD (US30) and EURUSD; 5-minute candles are
built from them. Each trade pays one round-trip cost in price, charged against entry:
XAUUSD 0.30, BTCUSD 20, NAS100 1.5, US30 3.0, EURUSD 0.00012 (a typical retail spread plus
commission). Results are also reported before costs, to show whether any gross edge exists.

## Test and bar

3 setups x 2 exits x 2 timeframes x 5 markets = 60 tests. Discovery: the first 60% of the
period; hold-out: the last 40%, used once. A test passes only if, after costs, it has at
least 100 hold-out trades, a positive average R in discovery and in hold-out, a positive
average in both halves of the hold-out, and a one-sided t-test p < 0.05 / 60 on the
hold-out. A pass goes to Bradley as a proposal for the engine's shadow mode, not to live
trading.
