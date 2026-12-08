# Edge lab, run 1: results (8 Dec 2026)

Six agents (structure, liquidity, momentum, session, cross-market, ML meta-labelling) searched
13 markets on hourly and 4-hour charts under `PROTOCOL.md`. Every idea is in `ledger.jsonl`;
each agent's reasoning is in `agents/<agent>.md`.

| Agent | Ideas tested | Survived discovery + validation |
|---|---|---|
| Structure / confluence | 278 | 0 |
| Liquidity | 276 | 1 |
| Momentum / regime | 240 | 0 |
| Cross-market | 152 | 0 |
| Session / calendar | 111 | 1 |
| ML meta-labelling | 67 | 0 |
| **Total** | **1,124** | **2** |

## The sealed gate (2023 - Nov 2026, opened once)

Bar: p < 0.05 / 2 = 0.025, positive in 2023-24 and 2025-26, positive at 1.5x costs, causal.

| Candidate | Trades | Avg R after costs | p | 2023-24 | 2025-26 | 1.5x cost | Result |
|---|---|---|---|---|---|---|---|
| USDJPY 1h, go with first close beyond the 48-candle range, 2 ATR stop, 24-candle exit | 577 | -0.008 | 0.55 | -0.020 | +0.005 | -0.024 | fail |
| US30 1h, follow a 2 ATR cash-session move into the overnight, 4 ATR stop, 16-candle exit | 374 | -0.028 | 0.90 | -0.008 | -0.049 | -0.032 | fail |

Both passed the look-ahead check. Neither made money in the sealed years, as the agents
expected: each was a marginal validation pass of the kind 1,124 tries produce by chance.

## What the search did establish

* Costs decide almost everything at 1h and 4h. Many ideas earn +0.03 to +0.15R before the
  spread and lose after it.
* Lumn Desk's confluence grades (desk7, ext13, the individual votes) carry no information about
  trade outcomes: hand-built filters did not lift any entry, and the ML models ranked them near
  zero.
* Fading structure, liquidity sweeps and SMT divergence loses on most markets in both periods.
  Where structure says anything, it points to continuation.
* Leads worth a fresh, pre-registered test rather than more searching: bitcoin trend-following
  (positive in every variant, too little pre-2019 history for the bar), continuation after
  displacement with wider stops (lower cost per R), the WTI EIA-candle follow, and intermarket
  ideas that need data the lab does not have (real yields, GLD flows).
