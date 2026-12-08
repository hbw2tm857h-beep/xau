# Lumn Autonomous Trading Engine

Status: **Phase 1 (audit) done; Phase 2 started: live OANDA demo prices via the v20 API (8 Dec). Research round 1 (strong high / strong
low scalping) pre-registered and running.** Nothing here places orders. Live trading is
not built and stays off until Bradley turns it on by hand.

This file is the audit, the architecture and the plan from the master brief (8 Dec 2026).
It is updated at the end of every phase.

## 1. Audit: what already exists (repo `xau`, branch `main`, 8 Dec 2026)

| Area | Where | What it does today | Reuse in the engine |
|---|---|---|---|
| Lumn Desk indicator | `tradingview/lumn_desk.pine` (Pine v6, ~1,740 lines, TradingView version 149) | Structure (BOS/CHoCH, strong/weak high and low, swing strength 3), FVG and IFVG, order blocks, S/R channels, equal highs/lows, Fibonacci 0.5/0.618, PDH/PDL, weekly/monthly opens, EMA 21/240, Supertrend, daily Heikin Ashi trend, 4-hour and daily structure (`request.security`), squeeze, WaveTrend, displacement, flow ribbons, today's reach, story panel | The strategic interface. Its definitions are ported, not rewritten (`engine/features/`). |
| Other indicators | `tradingview/smc_improved.pine`, `sr_channels_improved.pine`, `xau_levels.pine` | Standalone versions of parts of the desk | Reference only |
| Signal bot (LumnFx) | `signals.py` (4,070 lines), GitHub Actions hourly | Alert-only gold strategies (Heikin Ashi trend ride, inside day), journal, track record, Discord posts | Proven strategies become engine strategies later; Discord posting stays where it is |
| Sentinel | `bot/src/brain.js`, `sentinel_logic.js`, `brain.py` | Cloudflare Durable Object reading spot gold every minute between hourly runs | Pattern for the tick engine; it runs on a free Cloudflare plan, not locally |
| Paper desk | `bot/src/desk`, workers.dev `/desk` | Paper trading view | Superseded by the engine's shadow mode + dashboard |
| Guardrails | `guardrails.py`, `data/guardrails.json` | Drawdown / losing-streak alarms from Monte Carlo of backtests | Becomes part of the risk layer |
| Aurum lab | `aurum/` (~50 modules) | Research platform: causal features, structure, regimes, simulator on M15, mistake taxonomy, counterfactuals, experiment ledger, look-ahead audit, dashboard | The brief's "Aurum research and feedback" module already exists in research form; the engine writes its opportunities in a shape Aurum can read |
| Research rounds | `research/` (~200 files) | 49+ pre-registered rounds, ledger of 1,700+ hypotheses | Method and history; failures listed in §7 |
| Live trackers | `factory_live.py`, `ict_live.py`, `srsmc_live.py` | Silent forward tracking of candidate strategies | Same idea as shadow mode |
| MT5 | `mt5/GoldTrendEA.mq5` (v2.34, compiles clean), `AurumExportHistory.mq5` | Gold trend EA, alert-only by default, demo-only guard, broker-agnostic symbol and sizing, gap catch-up | Base for the MQL5 execution gateway |
| Data | `data/` | Gold H1 2003-2026, gold M15 2008-2026, gold M5 2026, 60+ markets H1 (Dukascopy), US30/NAS100/SPX H1 with volume, NAS100 M30, macro (FRED, COT, FOMC/CPI dates) | Training history. **No 1-minute or tick data was in the repo**; round 1 adds 1-minute candles for the five markets via Actions |
| Data feeds | `dukascopy_feed.py` (free, no account; hourly, 1-minute, ticks) | Dukascopy datafeed. Refuses bursts from home connections and did not answer this Mac on 8 Dec, so downloads run in Actions | Historical source; live source will be the MT5 demo terminal |
| Tests | `tests/` (13 files, pytest) | Aurum, markets, SMC, sweep, ICT, structure port | Engine tests go in the same folder |
| Database | none (JSON / CSV / JSONL files) | | SQLite starts in Phase 4 |

Not found: any Python-MT5 bridge (`MetaTrader5` package), any local web dashboard (the
Aurum dashboard is a static file), any SQLite database, any account or broker config.

**Update 8 Dec 2026.** Broker: OANDA (UK). MT5 on the Mac could not reach OANDA's UK demo server (neither the generic terminal nor OANDA Corporation's lists OANDA_UK-Demo-1), so live prices come from OANDA's free v20 API on the practice account (`engine/data/oanda_v20.py`, token in the macOS Keychain). First reading: XAU_USD, NAS100_USD, US30_USD and EUR_USD stream; BTC_USD is not offered on the UK account. Spreads seen: gold 0.46, NAS100 2.8, US30 3.5, EURUSD 0.00006. MT5 (bridge in `mt5/LumnBridge.mq5`) stays the planned execution gateway once its server problem is solved.

**Originally missing information** (needed before Phases 2 and 6): which broker the MT5 demo account is
with, and the exact symbol names it uses for the five markets; whether the MT5 terminal runs
on this Mac (under Wine, as MetaEditor already does) or on a Windows machine. The
`MetaTrader5` Python package only runs on Windows, so on a Mac the bridge has to go through
a file or socket link to the EA instead (see §8).

## 2. Lumn Desk as a data source

What the indicator can and cannot give the engine:

* **Readable in the script:** every value above exists as a series variable on each closed
  candle (for example `dir`, `sH`, `sL`, `isBos`, `isChoch`, `trend`, `htfDir`, `h4Dir`,
  `flowDir`, `pdh`, `pdl`, `adr`, the reach call `dcSide/dcP/dcEdge/dcCap`). Nothing is
  exported today except 11 `alertcondition`s with fixed text.
* **Structured JSON alerts** are possible with `alert()` and a dynamic message, but a free
  TradingView plan allows very few active alerts and no webhooks, so the engine must not
  depend on them (the brief agrees). Planned as an optional add-on: one `alert()` per closed
  candle carrying a JSON snapshot, off by default.
* **Therefore the engine recomputes the desk's features from raw candles**, port by port,
  each checked against the Pine source and unit-tested. Done: structure
  (`engine/features/structure.py`, tested). Planned in Phase 3: FVG/IFVG, order blocks, S/R
  channels, daily Heikin Ashi trend, flow, reach. Where a webhook snapshot is available,
  disagreements with the port are logged, not silently resolved.

## 3. Proposed directory structure

```
engine/
  README.md            this file: audit, architecture, plan, status per phase
  config/markets.yaml  one profile per market (canonical name, broker symbol, sessions,
                       spread limit, contract spec source, permitted modes, risk)
  data/                MT5 reader, Dukascopy history, candle builder, feed health checks
  features/            Lumn Desk ports (structure done), regime features
  intelligence/        regime classifier, setup evaluator, failure model, entry/exit rules
  execution/           router (tick / scalp / intraday), position manager, shadow fills
  risk/                independent limits and kill switch (the gateway calls this, not the AI)
  store/               SQLite schema and writers (opportunities, decisions, fills, outcomes)
  api/                 FastAPI app for the dashboard
  dashboard/           React + Vite + Lightweight Charts
mt5/LumnGateway.mq5    execution gateway EA (demo-only guard, re-checks risk itself)
research/engine_*.py   pre-registered research rounds that decide what the engine trades
tests/test_engine_*.py
```

## 4. Architecture

```
 MT5 demo terminal ──ticks/candles──► data/feed ──► data/health (stale, gaps, spread, dupes)
        ▲                                   │
        │ orders (file/socket bridge)       ▼
 mt5/LumnGateway.mq5 ◄── risk/ (hard limits, kill switch) ◄── execution/router ◄── intelligence/
        │                                                       ▲      (regime, setup, failure,
        └──fills, rejects──► store/ (SQLite) ◄──every opportunity, decision, rejection, outcome
                                  │
 TradingView Lumn Desk ──optional JSON alert──► api/ (compare with ports, log disagreement)
                                  ▼
                       api/ (FastAPI) ──► dashboard/ (React, Lightweight Charts)
                                  ▼
                       Aurum (research on the recorded opportunities; trains models offline;
                              models are promoted by hand only)
```

Modes: **observation** (default), **shadow** (simulated fills, real spreads), **live**
(not built; manual switch, demo-only guard in the EA, credentials only in environment
variables).

## 5. Dependencies (all free and local)

Python 3.12, numpy, pandas, scipy, scikit-learn, LightGBM, XGBoost, FastAPI, uvicorn,
pydantic, SQLite (built in), pytest; Node 20 with React, Vite and TradingView Lightweight
Charts (Apache 2.0); MetaTrader 5 terminal and MetaEditor (free, broker demo account);
Dukascopy datafeed (free, no account, rate-limited); GitHub Actions (free minutes on this
repo) for bulk downloads. PyTorch and Ollama only if a test justifies them. No paid API, no
hosted database, no paid VPS.

## 6. Phases

| Phase | Content | Done when |
|---|---|---|
| 1 | Audit, desk spec, architecture (this file) | ✅ 8 Dec 2026 |
| R1 | Research round 1: strong high/low scalping, five markets, 1m/5m (`research/ENGINE_STRONG_SCALP.md`) | results published, pass or fail |
| 2 | Market data: MT5 reader + feed health; canonical symbols; candle builder | live demo feed recorded for a week with health log |
| 3 | Desk ports (FVG, OB, channels, HA trend, flow, reach) + optional JSON alert | each port unit-tested against hand cases and a TradingView export |
| 4 | SQLite store and opportunity recorder | every candidate from shadow mode recorded with MFE/MAE |
| 5 | Intelligence: regime, setup evaluator, failure model (baseline first, walk-forward) | beats its baseline out of sample, or is reported as not beating it |
| 6 | Shadow execution + MQL5 gateway (demo) | a month of shadow trades matching gateway paper fills |
| 7 | Dashboard | all six panels on live demo data |
| 8 | Multi-market profiles, portfolio risk | correlation and exposure limits tested |
| 9 | Historical, paper and forward validation | forward results reported against backtest |

## 7. Risks and limits, stated plainly

* **Edge is the binding constraint, not software.** Across 1,700+ pre-registered hypotheses
  on gold, very few rules survived costs: the live trend ride and inside day passed; BOS,
  CHoCH, Fibonacci pullbacks and FVG setups (rounds 43, 49), ICT models (round 42) and
  spring/upthrust scalps on M5/M15 did not. A scalping engine must earn its place in a
  pre-registered test before it is built around.
* **Costs dominate scalping.** On 1-minute candles a typical stop is a few dollars on gold;
  a 0.30 round trip is a large share of it. Round 1 reports cost as a fraction of risk.
* **Data limits.** Dukascopy bid candles, not the broker's prices; no real volume for FX,
  gold or indices (tick volume only, from MT5 later); 1-minute candles hide the order of
  high and low inside the minute, so stop/target ties are resolved by rule (round 1 documents
  the rule and shows it has no bias on random walks).
* **Platform limits.** The `MetaTrader5` Python package is Windows-only; TradingView's free
  plan has no webhooks and a small alert allowance; Dukascopy throttles home connections.
* **"Autonomous" is earned in stages.** Models never promote themselves; live trading needs
  Bradley's explicit switch, and the EA keeps its own demo-only guard and risk checks.
