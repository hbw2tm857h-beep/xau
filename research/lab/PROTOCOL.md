# The edge lab: protocol (8 Dec 2026)

Bradley asked for separate agents, each responsible for one part of trading, to run a
mass-scale "free fire" search over everything we have until an edge turns up. A big search
always finds things that look like edges by luck, so the lab works like this.

## Data and periods

13 markets on hourly and 4-hour charts (XAUUSD, XAGUSD, EURUSD, GBPUSD, USDJPY, AUDUSD,
BTCUSD, ETHUSD, NAS100, US30, SPX500, DE40, WTI; Dukascopy bid candles, 2008 or the market's
first year to Nov 2026), with every Lumn Desk reading and confluence vote precomputed
(`engine/lab/harness.py`).

| Period | Years | Who sees it |
|---|---|---|
| Discovery | start - 2018 | every agent |
| Validation | 2019 - 2022 | every agent |
| **Sealed** | **2023 - Nov 2026** | **only `research/lab/gate.py`, once, at the end** |

Agents get data only through `harness.load()`, which stops at 2022-12-31.

## Costs and simulation

One simulator for everyone: entry at the candle close, stop and target or time exit, one trade
at a time, stop/target ties resolved by random-walk odds (no edge on random entries), one
round-trip spread per trade (`harness.COST`, OANDA demo spreads where measured).

## What every agent must do

* Test ideas only with `harness.test(...)`; every call is written to `research/lab/ledger.jsonl`,
  pass or fail. No ad-hoc backtests, no reading the CSVs directly.
* Signals use only information up to the candle's close (no `shift(-n)`, no centred windows,
  no future rows). The gate recomputes every signal on data cut at 2022-12-31 and rejects any
  candidate whose signals differ, so look-ahead is caught automatically.
* A candidate **survives** when discovery has at least 150 trades with a positive average R
  after costs, and validation has at least 80 trades, a positive average and t >= 2.0.
* Survivors go into `research/lab/agents/<agent>.py` as `CANDIDATES` (name, market, tf,
  signal function, exit settings) with a one-paragraph rationale in `<agent>.md`.
* Budget: about 400 tests per agent. Agents never commit to Git and never touch live systems.

## The gate (sealed years, once)

For K candidates in total: sealed-period average R after costs > 0, at least 40 trades,
one-sided p < 0.05 / K, positive in 2023-24 and in 2025-26, still positive at 1.5x costs, and
identical signals on cut and full data. What passes goes to Bradley as a proposal for shadow
mode. The ledger's total count of ideas tested is reported beside every result, so nobody
mistakes one survivor from thousands of tries for a sure thing.
