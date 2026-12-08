# Session & calendar agent

111 `H.test` calls (all in the ledger under agent `session`). One survivor, and it is weak.

## Method

Session times come from each candle's UTC start time, converted to local wall-clock time with
`tz_convert` (America/New_York, Europe/London, Europe/Berlin, Asia/Tokyo). That handles
daylight saving from the date alone, so the signals stay causal. Parameters were picked up front
from the idea or from discovery results. The one exception is the robustness checks at the end,
which were run after validation results had been seen and are marked as such.

## What was tried (all failed unless noted)

| Family | Idea | Markets | Tests | Result |
|---|---|---|---|---|
| Overnight vs intraday | Long from cash close to next morning; long from 10:00 to close | SPX, NAS, US30, DE40 | 8 | Overnight is about flat after costs; intraday is negative |
| FX local-hours drift (Breedon-Ranaldo) | Short EUR/GBP in the London morning, long vs USD in the NY afternoon, long USDJPY and short AUDUSD in Tokyo hours | EUR, GBP, AUD, JPY | 7 | Gross drift is about 0.01-0.03R, below costs; Tokyo legs have the wrong sign |
| Metals night effect | Long gold or silver overnight, short during US hours | XAU, XAG | 4 | Gold makes about +0.02R gross at night, which costs (0.034R) wipe out; silver costs are prohibitive at 1h |
| Asian-range breakout at London open | First close beyond the 00-07 London range, with a 2R target or a time exit | GBP, EUR, XAU, DE40, JPY | 10 | Nothing; DE40 is slightly positive (t about 1.1-1.4) |
| Turn of month | Daily entries on business days -2, -1, +1, +2 | SPX, NAS, US30, DE40 | 4 | Flat |
| NY / Xetra opening-range breakout | Break of the 09:00 candle range | SPX, NAS, US30, DE40 | 4 | Negative after costs |
| Cash-open gap fill | Fade the overnight move of 1 ATR or more, targeting the previous close | SPX, NAS, US30, DE40 | 4 | Negative after costs |
| Release-bar follow | 08:00 ET candle of 1.5 ATR or more (08:30 data) | XAU, EUR, JPY, GBP, SPX | 5 | Nothing |
| WTI EIA (Wednesday 10:30 ET) | Follow or fade a big 10:00 ET candle; variants; API on Tuesday | WTI | 6 | **Near miss**: following is positive in both periods (disc +0.08 to +0.12R, val +0.05 to +0.08R) but val t is under 1; fading is clearly negative |
| Last-hour momentum (Gao et al.) | Sign of the open-to-10:00 move, traded over the last hour | SPX, US30 | 2 | Negative; costs on a one-hour hold are too high |
| London 16:00 fix reversal | Fade a London-session move of 2 ATR or more | EUR, GBP, XAU | 3 | Negative |
| Weekend gap fill | Fade the weekend gap on the first candle of the week | 11 markets plus 2 XAU thresholds | 13 | Gold is positive (val +0.15R, t 1.38, n 80); the rest are mixed or negative |
| Cross-session momentum | NY move into Asia; Asia move into London | XAU, EUR, JPY, GBP, SPX | 9 | Nothing |
| Overnight after the cash session | Fade the cash-session move, then follow it | SPX, NAS, US30, DE40 | 7 + 8 | Fading is negative in every market and both periods, so following it is the survivor family (below) |
| Same idea, other markets | Follow the 09-16 ET move overnight | XAU, WTI, EUR | 6 | Small or mixed |
| Crypto session follow | Same as above | BTC, ETH | 2 | Discovery is too short (45 and 32 trades) |
| Friday week-squaring | Fade a large week move into the Friday close | EUR, GBP, JPY, XAU, SPX | 5 | Nothing |
| Robustness (after validation was seen) | k = 2.5 on 3 indices; US30 with a 6 ATR stop | | 4 | See below |

The main lesson: hour-of-day drifts are real in gross terms (gold at night, FX local hours,
index overnight), but they are about 0.01-0.03 ATR per hour. One round-trip spread costs
0.05-0.3 hourly ATR depending on the market, so a pure time-of-day rule cannot pay at 1h on these
costs. Only setups with larger expected moves come close.

## Survivor

**us30_cash_to_overnight_follow_k2** (US30, 1h). At the close of the candle starting 15:00 New
York time (the 16:00 cash close), trade in the direction of the move since the open of the 09:00
New York candle when that move is at least 2 hourly ATR. Stop 4 ATR, no target, exit after 16
candles (around the next cash open).

| | n | avg R (net) | gross R | t |
|---|---|---|---|---|
| Discovery (2013-2018) | 411 | +0.0167 | +0.0377 | 0.57 |
| Validation (2019-2022) | 371 | +0.0496 | +0.0592 | 2.09 |

The reasoning: a strong cash session reflects information and institutional order flow that is
not finished at the close. It carries on overnight (intraday-momentum and tug-of-war
literature). The mirror-image test supports this: fading the cash-session move lost money in
all four indices and in both periods.

## Caveats

* **Weak.** Discovery t is 0.57, and validation only just clears t = 2.0. Across 111 tests this
  is about what luck alone would produce.
* The threshold was not chosen on discovery. k = 3 looked better there (positive in 3 of 4
  indices), but k = 3 fails the validation t on every index. US30 k = 2 survives one of 8 cells
  in a 2-value by 4-market grid.
* Robustness checks (run after validation was seen): k = 2.5 on US30 gives val t 1.55, and on NAS
  t 2.21 with a negative discovery average. US30 k = 2 with a 6 ATR stop gives val t 1.99. The
  sign is consistent, but no variant is clearly strong.
* The edge is gross positive in both periods on all three US indices. Net discovery is near zero
  because the cost is a fixed number of points, and index levels were much lower in 2011-2016.
  That cost drag shrinks at today's index levels, which helps in the sealed years but is also a
  reason the discovery evidence is thin.
* `max_bars = 16` is an approximate time exit; the number of overnight candles varies with the
  CFD maintenance break and holidays.

My read: probably not a tradable edge on its own. It is a plausible, small effect worth
watching. The gate's K-adjusted p threshold will very likely reject it.

Near misses worth a second look by another agent: WTI EIA-candle follow (consistent sign,
too few trades for significance) and gold weekend-gap fill.
