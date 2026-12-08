# Liquidity agent: sweeps, stop runs, failed breakouts, acceptance

**Tests run: 276 of the 400 budget** (all through `harness.test`, all in the ledger under agent
`liquidity`). **Survivors: 1** (USDJPY, below), and it is most likely luck.

## What was tried

Levels were all computed causally in `liquidity.py`: previous day high/low (harness `pdh/pdl`),
previous completed week high/low, the 00-07 UTC Asian range (only known from 07:00), the 00-13 UTC
overnight range for US indices, equal highs/lows (two confirmed swing points within 0.15 ATR,
known only after confirmation), prior N-candle extremes and "big figure" round numbers.

| Idea | Name in ledger | TF | Tests | Result |
|---|---|---|---|---|
| Fade a PDH/PDL sweep (wick through, close back) | `pd_sweep_rev` | 1h, 4h | 26 | Negative after costs nearly everywhere; gross about 0 to +0.09R, cost eats it |
| Same, only in the daily-structure trend direction | `pd_sweep_rev_trend` | 4h | 13 | No better |
| Same, stop beyond the sweep wick | `pd_sweep_rev_structstop` | 4h | 13 | No better |
| Sweep, then displacement/BOS reclaim within 6 candles (ICT style) | `pd_sweep_reclaim` | 4h | 13 | Noise; WTI +0.09/+0.12 not significant |
| Failed acceptance (close beyond PDH/PDL, next candle back inside: fade) | `pd_failed_accept` | 4h | 13 | Mixed signs; AUDUSD discovery t 2.5 then validation +0.03; DE40 the reverse |
| Go with first close beyond PDH/PDL | `pd_accept` | 4h | 13 | Negative |
| Previous-week high/low sweep fade / acceptance | `pw_sweep_rev`, `pw_accept` | 4h | 26 | Noise |
| Asian range sweep fade / breakout, 07-15 UTC | `asia_sweep_rev`, `asia_accept` | 1h | 26 | Gross about 0, clearly negative net |
| US indices: fade sweep of overnight range at the cash open | `us_open_overnight_fade` | 1h | 3 | Negative net |
| Equal highs/lows sweep fade | `eq_sweep_rev` | 4h | 13 | Too few trades, random signs |
| Turtle soup (new 20 / 120-candle extreme closed back inside) | `turtle_soup20`, `turtle_soup120` | 4h | 26 | Noise |
| Round-number sweep fade | `round_sweep_rev` | 4h | 13 | Negative |
| Acceptance beyond N-candle range (Donchian breakout) | `donchian*` | 1h, 4h | 78 | The only family with consistently positive gross; mostly too few trades or t < 2 |

## Findings

1. **Sweep fades do not pay.** Across PDH/PDL, weekly, Asian, overnight, equal-level, N-bar
   and round-number sweeps, with trend filters, structure stops and reclaim confirmation, the
   gross edge is roughly zero (typically -0.05 to +0.10R) and the round-trip spread turns it
   negative. This matches the earlier finding that direction after a sweep is a coin flip.
2. **Acceptance beyond multi-day ranges (breakout continuation) has a small positive gross edge**
   on most markets (gold, crypto, WTI, US indices), which is plain time-series momentum. Per
   market it is too weak to pass: trade counts on 4h are below 150 in discovery, and validation t
   stays under 2 except in crypto, where discovery (2017-18) has too few trades. Crypto
   breakouts (BTC/ETH 5- and 20-day ranges) were the strongest results: e.g. `donchian120_1h_time`
   BTC +0.78R/+0.30R, `donchian120_accept_time` 4h ETH validation +0.70R t 2.28, but all failed
   the discovery trade minimum. This belongs to the trend/momentum family more than liquidity.

## Survivor

**`donchian48_1h_time`, USDJPY 1h**: first close beyond the previous 48-candle (2-day) high/low,
go with it; stop 2 ATR, no target, exit after 24 candles.

| Period | Trades | Avg R (after costs) | t | Gross avg R |
|---|---|---|---|---|
| Discovery (2008-2018) | 1561 | +0.016 | 0.43 | +0.057 |
| Validation (2019-2022) | 574 | +0.165 | 2.30 | - |

Caveats, honestly: discovery is flat (t 0.43), so the pass rests entirely on the validation
window, which contains the 2022 yen collapse, a one-off trend that any breakout rule would ride.
The same rule on the other 12 markets passed nowhere (validation t ranged -1.96 to +1.77). The
5-day version on USDJPY shows the same shape (discovery -0.05R, validation +0.28R t 2.15). With
276 tests, about one validation pass at t >= 2 is expected by chance alone. I expect it to fail
the sealed gate; it is listed only because it met the protocol's bar.

Signal checked: the self-contained `donchian48_accept` reproduces the tested signal exactly and
gives identical signals on data cut at 2018-06-01 (no look-ahead).
