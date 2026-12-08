# Momentum and regime agent

**Result: 240 tests, 0 survivors. `momentum.py` has an empty `CANDIDATES` list.**

All tests went through `harness.test` and are in the ledger under agent `momentum`.

## What was tested (tests = markets x ideas)

| Idea | TF | Exit | Tests | Discovery / validation read |
|---|---|---|---|---|
| 55-bar Donchian breakout | 4h | 2 ATR stop, no target, 60 bars, BE at 1R | 13 | Gold +0.09 / +0.24 (t 0.9 / 1.0); BTC val +0.54 t 2.19 but only 49 discovery trades; FX flat |
| Sign of 100-bar return, state | 4h | 3 ATR, time 30 | 13 | noise everywhere |
| Daily trend flip (desk `trend`) with 4h agreement | 1h | 1 ATR, 2R | 13 | too few trades (20-60) |
| Squeeze fire (compress then expand) with EMA21/240 | 4h | 1.5 ATR, 2R | 13 | noise |
| Intraday momentum, US indices (prev close to 19:00 UTC, hold 2h) | 1h | 2 ATR, time 2 | 3 | negative after costs; cost is ~0.1R a trade |
| 20-bar Donchian with daily trend | 1h | 1.5 ATR, no target, 48, BE 1R | 13 | gold disc +0.18 t 2.0, val +0.06 |
| 55-bar Donchian with daily trend | 4h | as above | 13 | BTC val +0.69 t 2.23 on 38 discovery trades |
| New daily Heikin Ashi colour, first 1h bar with 4h agreement | 1h | 1 ATR, 2R, 48 | 13 | negative: metals and crypto lose to 1h costs |
| Asian-range (00-07 UTC) breakout 07-10 UTC | 1h | 1.5 ATR, 2R, 12 | 7 | negative |
| Sign of 20-bar return, crypto | 1h | 2 ATR, time 24 | 2 | BTC +0.18 disc, +0.03 val |
| Sign of 3-month / 12-month return, state | 4h | 4 ATR, 5-day hold | 26 | small positive gross on most markets, no significance |
| Day-open +/- 0.5 x prior-day range breakout (Williams) | 1h | stop at day open, 12 bars | 13 | gold disc +0.06 t 2.3, val +0.04 |
| Previous-day high/low breakout with daily trend | 1h | stop at opposite prior-day extreme, 24 | 13 | gold disc t 2.1, val +0.01; GBP val t 2.2 on negative discovery |
| Day-open breakout + filter: trend / ATR rank < 0.5 / >= 0.5 | 1h | as above | 39 | low-vol filter raises gross on most markets; gold disc t 3.05, val +0.05 |
| 20-bar range breakout from compression (range width in lowest 20%) | 4h | 2 ATR, no target, 30, BE | 13 | noise outside crypto |
| 20-bar Donchian, crypto + gold | 4h | 2 ATR, no target, 30, BE | 3 | BTC +0.83 / +0.22 (t 1.67), too few discovery trades |
| 48-bar Donchian, crypto | 1h | 3 ATR, no target, 48 (with and without BE) | 3 | BTC +0.49-0.55 disc (t 2.7-2.9), val +0.12-0.15 (t 1.4-1.6) |
| Trend pullback (5-bar move against trend, resume bar) | 4h | 2 ATR, 2R, 30 | 13 | noise |
| Gold low-vol day-open breakout held 24 bars | 1h | stop day open, 24 | 1 | disc +0.23 t 4.2, val +0.05 t 0.6 |

## What the numbers say

* **Costs decide most of it.** At the harness spreads, one round trip costs about 0.15 ATR on
  gold 1h, 0.3 ATR on silver 1h and 0.33 ATR on BTC 1h in discovery. A 1h idea with a 1 ATR
  stop has to make 0.15-0.3R gross before it breaks even. Many ideas are positive gross and
  negative net.
* **Crypto trends the hardest.** Every BTC breakout variant was positive in both periods
  (validation +0.12 to +0.69R), but on 4h the 2017-2018 discovery window gives fewer than 150
  trades, and on 1h validation falls short of t = 2 (best 1.63). The discovery years were the
  2017 bubble and the 2018 crash, so the large discovery averages overstate the effect.
* **Gold momentum is real but thin.** Gold was positive in both periods in almost every
  breakout test, at about +0.03 to +0.10R net in validation, which is t < 1 on 100-350 trades.
  Every gold idea that looked strong in discovery (t 2-4) lost about three quarters of its
  edge in validation. That is the usual pattern of choosing on a period.
* **Low volatility helps breakouts.** Filtering day-open breakouts to ATR rank < 0.5 raised
  gross R in validation on 10 of 13 markets compared with the high-volatility half. It is
  consistent with compression-then-expansion, but the gain is too small to pay costs alone.
* **FX and equity indices show no momentum edge** at these horizons after costs. US index
  intraday momentum is negative net, mainly because cost is about 0.1R a trade.
* The daily Heikin Ashi colour ride with 4h agreement (the earlier +0.18R gold finding) did
  not reproduce in this harness on 1h with a 1 ATR stop: gold -0.35R in discovery. The earlier
  study used different exits and costs. The harness charges 0.46 a round trip on gold, which is
  about 0.2R at 1h ATR in 2008-2018.

## Near misses (did NOT survive, listed so nobody re-runs them blind)

| Test | Discovery n / avg / t | Validation n / avg / t |
|---|---|---|
| donch48_1h_noBE BTCUSD | 162 / +0.549 / 2.86 | 559 / +0.147 / 1.63 |
| donch48_1h_crypto BTCUSD | 170 / +0.490 / 2.67 | 575 / +0.119 / 1.39 |
| donch55_4h_trend BTCUSD | 38 / +1.126 / 1.15 | 113 / +0.689 / 2.23 (too few discovery trades) |
| donch55_4h_ride BTCUSD | 49 / +0.962 / 1.25 | 147 / +0.541 / 2.19 (too few discovery trades) |
| pd_break_trend GBPUSD | 954 / -0.030 / -1.0 | 323 / +0.168 / 2.2 (negative discovery) |
| vol_breakout_lowvol_hold24 XAUUSD | 831 / +0.227 / 4.18 | 316 / +0.050 / 0.62 |

## Caveats

* 240 tests by this agent alone; at that count a few validation t > 2 results appear by chance
  (two did, both failing the discovery leg). Not promoting them is deliberate.
* Trades are sequential and non-overlapping, but trend rides produce serially correlated
  outcomes, so the reported t-stats are somewhat optimistic.
* BTC/ETH discovery is only 2017-2018 (ETH from Dec 2017), which makes the 150-trade discovery
  floor hard to meet for anything slower than 1h.
* Signals were checked to give identical values on data cut mid-period for the custom
  helpers (daily HA colour, day-open, Asian range).
