# Aurum

A research lab for working out why discretionary XAUUSD trades succeed or fail. It is **not** a trading bot. It never connects to a broker, never places orders and never reads live prices.

```
python -m aurum audit                    # prove there is no look-ahead (features + setup signals)
python -m aurum run --budget 150         # full research run + 150 experiments + dashboard
python -m aurum experiment --budget 300  # continue the experiment queue (append-only ledger)
python -m aurum run --trades my.csv      # add your own trade history to the edge profile
python -m aurum template                 # CSV template for your trades
python -m pytest tests                     # simulator / statistics / leakage tests
```

Open `lab_output/dashboard.html` in a browser. It is one self-contained file with Plotly loaded from a CDN.
Needs: Python 3.11+, numpy, pandas, scipy, scikit-learn (`pip install -r aurum/requirements.txt`).
The first run takes about 2 minutes. It builds caches in `aurum/store/cache/`, which git ignores.

---

## Architecture

```
data.py           load + clean H1 (2003-2026) and M15 (2008-2026); build H4/D1 on the 17:00 New York close;
                  FOMC/CPI/NFP event windows; daily macro series shifted one day so they stay causal
features.py       causal indicators: ATR, EMA, RSI, ADX, Bollinger, efficiency ratio, candle anatomy,
                  momentum, rolling-percentile volatility, divergences, sessions, Asia range, round numbers
structure.py      swing pivots that only become known R bars after the pivot; HH/HL/LH/LL structure;
                  S/R levels and touch counts; equal highs/lows (liquidity pools); sweep state
regimes.py        causal daily regimes (trend / volatility / trending-vs-ranging) using expanding percentiles
frame.py          the decision frame: row i = everything knowable at the close of H1 bar i (+H4/D1 context)
setups.py         18 discretionary archetypes x long/short (incl. momentum_burst, burst_pullback), each tied to the TA claim it embodies
simulator.py      replays every trade on M15 bars (H1 fallback for 2003-07); spread + slippage, worse costs
                  around news and rollover, gap fills, stop-first when stop and target share a bar
trades.py         decisions -> trades with a full context snapshot and trade-relative features
taxonomy.py       58 mistake categories (40 ex-ante, 16 ex-post, 2 execution), each with a measurable rule;
                  ex-ante categories are tested statistically, so folklore is labelled as folklore
counterfactual.py 20 alternatives per trade (timing, confirmation, retest, stops, targets, breakeven,
                  chandelier trailing stops, partial exits, opposite, skip). Hindsight view (per trade) is kept apart from the policy view (per setup)
comparison.py     winner vs look-alike loser: nearest-neighbour matching on what the chart showed,
                  then paired tests on hidden context, with a replication check on later data
robustness.py     White's Reality Check + studentised (SPA-style) test + Romano-Wolf step-down over the whole
                  hypothesis family; per-discovery stress: threshold neighbourhood, cost multiples, year
                  consistency, Monte-Carlo drawdown, same-month drift benchmark, regime split
forward.py        freezes surviving hypotheses at the last bar and scores them only on later data
behaviour.py      event studies (average path -24h..+48h around every setup, vs drift) and market-level studies: momentum persistence, up/down asymmetry, exhaustion,
                  long-vs-short decomposition (regime mix vs within-regime), conventional-claim scoreboard
discovery.py      exhaustive condition scan (discovery split only, every cell counted as a trial) and
                  anchored walk-forward gradient-boosting meta-labelling with an embargo
hypothesis.py     hypothesis spec, evaluation, and the 10-field discovery report
experiments.py    the autonomous engine: generate -> test -> gate -> record -> relate -> propose
ledger.py         append-only experiments.jsonl; trial counting (includes the 1,430 legacy research trials)
stats.py          expectancy, PF, drawdown, block bootstrap, Benjamini-Hochberg, deflated Sharpe ratio
validation.py     truncation (look-ahead) audits, walk-forward rule/threshold tests, cost stress
profile.py        personal edge profiling and falsification tests of the self-assessment
dashboard.py      lab_output/dashboard.html
pipeline.py       orchestration; __main__.py is the CLI
```

To extend it, add a detector to `SETUPS` in `setups.py`, a `Mistake` to `taxonomy.M`, a variant to
`counterfactual.py`, or a feature to `features.py`. Then rerun `audit` before trusting the results. The engine
picks up new setups and features on its own through seeding and the scan.

## Data

| Data | Source in repo | Use |
|---|---|---|
| XAUUSD H1 2003-05 → 2026-11 | `data/xauusd_h1*.csv(.gz)` (Dukascopy) | decision frame |
| XAUUSD M15 2008 → 2026-11 | `data/xauusd_m15_YYYY.csv.gz` | trade replay (intrabar order of stop/target) |
| XAUUSD H1 tick volume | `data/volume/xauusd_h1_vol.csv.gz` | `vol_rel` only, treated as a weak proxy (no centralised spot volume exists) |
| FOMC, CPI dates; NFP computed | `data/macro/*.json` | news windows, cost multipliers, N1 category |
| Real yields, broad USD, VIX, GVZ | `data/macro/*.csv` (FRED) | regime / macro context, lagged one day |

Data that would improve the lab, in order of value: (1) **your own trade log** for Phase 6;
(2) tick or M1 data for 2003-07 and for fill modelling around news; (3) a real spread history
(the cost model is an assumption: max($0.20, 0.8 bp) spread plus 2% of an H1 ATR slippage, x3 in news windows);
(4) COMEX GC futures volume and open interest as a real volume source; (5) a full economic calendar with surprise values.

## Validation protocol

* **Splits by decision time:** archive 2003-07 (H1 only, robustness), discovery 2008-17, validation 2018-21, holdout 2022-26.
  Trades that straddle a split boundary are embargoed.
* **Gates:** discovery n≥40, avg R>0.03 and t≥2. Validation n≥20, avg R>0 and t≥1. Only then is the holdout
  scored, **once per hypothesis**. Cards for hypotheses that fail validation never show holdout numbers.
* **Multiple testing:** every scan cell and every ledger test counts. The 1,430 rows logged by earlier `research/`
  rounds count as well, because those rounds already looked at 2008-2026. Deflated Sharpe and BH q-values use that total.
  The holdout is therefore out-of-sample for this lab, but it is not untouched data.
* **No look-ahead:** `python -m aurum audit` rebuilds the frame on data cut at random bars and checks that every
  feature and every setup signal is identical to the full-history value. Current result: 0 mismatches.
* **Costs:** all R figures are net. Gross figures are shown next to them so a cost problem is not mistaken for a bad idea.

## What the first run found (2026-11-27, 72,981 reconstructed trades, 6,692 trials counted)

These are evidence, not advice, and they will move as the engine runs more experiments.

1. **None of the 16 textbook setups has an edge out of sample, even before costs.** Every OOS gross t-stat is below 2.
   After realistic costs every one is at or below about 0 R on the holdout. Most chart setups are coin flips that pay the spread.
2. **The scan found fewer significant cells than chance would.** 35 cells had p<0.05 against 241 expected under the null,
   and none survived FDR. Conditioning simple setups on single features does not uncover a hidden edge.
3. **"Late entry" is not a mistake in gold.** Entries after more than 3 ATR of move in the trade's direction did
   **+0.17 R better** in discovery and **+0.19 R better** in later data. Momentum continues: price after a 4 ATR move over 6h carries on
   by 0.11-0.33 ATR beyond drift over the next 12h. "Trend-following in chop" also did *better* than its reputation, in both periods.
4. **Three mistakes are real and replicate:** stops under 0.75 ATR (mostly because costs eat small stops), fading RSI/BB
   extremes against an aligned H1/H4/D1 trend, and reversals taken before the liquidity pool behind them is swept.
   About 30 other "mistakes" have no measurable effect.
5. **Look-alike winners and losers differ by only a few hundredths of a standard deviation** on every hidden feature.
   At H1 resolution, identical-looking setups mostly diverge on noise. Trend strength (lower ADX, flatter EMA) and less
   24h extension are the only differences that replicated, and they are tiny.
6. **Hindsight is a trap.** "Take the opposite trade" would have rescued 49% of losers, yet as a rule it adds about 0 R.
   As policies, only *waiting for the next bar to confirm* (+0.04 R) and *entering 3 bars later* (+0.03 R) improved setups
   in both periods. That is consistent with finding 3: signals arrive late, and confirmation filters noise.
7. **A walk-forward model sees something, but not enough.** AUC is 0.52-0.54. Its top quintile lifts holdout expectancy from
   −0.06 R to −0.01 R. The signal is real but does not cover costs.
8. **The best surviving hypothesis is weak.** *Long momentum bar during the Asia session* passed discovery (+0.30 R, n=124) and
   validation (+0.22 R, n=57), then fell to +0.05 R on the holdout (n=96, t<1). It also lost money in 2003-07.
   Treat it as unproven.
9. **Gold's down-moves behave differently from up-moves.** Moderate selloffs (1-2 ATR over 6h) tend to stall. Only
   very large selloffs (>4 ATR) continue strongly. This matters for the short-side questions below.

### Personal profile status

There is no personal trade file yet, so the six self-assessment tests run on the mechanical trades as a **market baseline**.
Across all 16 setups, shorts trail longs by 0.04 R. Almost none of that gap (0.001 R) comes from regime mix; it shows up
inside the same regimes, and is consistent with gold's long-run up-drift and the down-move behaviour in finding 9.
A personal short-side edge has to beat this baseline to count as skill. Export your trades to
`aurum/store/my_trades.csv` (`python -m aurum template`) and the profile switches to your data. It then adds a
random-timing benchmark per trade (same day, same side, same stop distance), so timing skill can be told apart from drift.

## Round 2 (same day): exits, momentum, family-wise controls

Added: trailing-stop and partial-exit variants; two momentum setups built to exploit finding 3; H4/daily
"significant" levels (median 1.15 ATR away instead of 0.38); event studies; a two-feature interaction scan;
White's Reality Check over the whole family; stress tests including a same-month drift benchmark;
a forward-test registry; H1 extended to 2026-11-23 from M15. 2,091 hypotheses are now in the Reality Check, and 9,831 trials are counted.

1. **The whole family fails the data-snooping test.** The best of 2,091 hypotheses has t = 3.7. The 95% luck threshold for
   that many tries is 4.2, so the studentised Reality Check p = 0.23, and **no hypothesis survives Romano-Wolf at 5%**.
   Anything "found" by mining these setups should be treated as unproven.
2. **The momentum effect is real but too small to trade on its own.** The momentum setups have small positive gross edge
   (`momentum_burst` OOS gross t = 1.5), but net expectancy is about 0 and every trailing or threshold variant failed discovery.
   Fast moves continue by 0.1-0.3 ATR beyond drift, while the stop is 1-2 ATR plus costs.
3. **Higher-timeframe levels do not stop momentum.** Pushing a continuation trade into a nearby H4/daily level (S4, S5)
   did *better*, in discovery and later data. So did "stop wider than 2.5 ATR" (V4). Replicated real mistakes now number five:
   tight stops (V3), fading an aligned trend (K5), catching a knife against a strong 20-day trend (T4),
   trading against H4 swing structure (T8), and reversing before the liquidity behind you is swept (L3).
4. **Event studies, net of drift.** After 48h, long momentum bars, session breakouts and range-breakout shorts are the setups
   furthest ahead of drift (+0.2 to +0.3 ATR). Exhaustion fades, double tops/bottoms and sweep reversals are furthest behind
   (−0.1 to −0.4 ATR). In gold, reversal patterns are the worst category on every measure.
5. **One provisional finding: the walk-forward model's long picks, held with a 3 ATR trail switched on at +1R.**
   Results: +0.13R in discovery (n = 1,921), +0.10R in validation (n = 1,773), +0.22R in holdout (n = 1,548).
   Within the same month it beats all long trades with the same exit by +0.16R / +0.06R / +0.17R, so the selection is not
   just drift. But:
   * the exit was chosen after seeing a per-exit table that included holdout. **Its holdout is contaminated**, as recorded in
     the ledger and shown on the card. The dashboard now hides holdout from that table;
   * the profit comes from bull regimes (+0.31R; bear +0.03R, neutral +0.06R), and only 8 of 15 years were positive;
   * it does not survive the family-wise Reality Check.
   It is frozen in `store/frozen.json` and will be scored only on data after 2026-11-23. That forward score is the honest test.

## Round 3: the mistake × remedy atlas (`atlas.py`, `remedies.py`)

Every ex-ante mistake (40), every pair, and every triple with ≥40 discovery trades, crossed with **162 remedies**:
5 entry fixes (as taken, wait 1 bar, wait 3 bars, wait for a confirming close, limit back at the signal-bar midpoint) ×
4 stop fixes (planned, 1.5×, 2×, 2 ATR) × 8 exit fixes (1R/2R/3R targets, breakeven at +1R, 12h time exit, 2 ATR trail,
3 ATR trail after +1R, half at 1R plus half trailed), plus skip and take-the-opposite. These are evaluated for all trades,
longs, shorts and every setup × side. That is **2,035,040 cells** and about 11 million re-simulated trades, all counted as trials.

| Question | Discovery | Validation (nothing re-fitted) |
|---|---|---|
| Does a remedy **improve** the trades carrying a mistake? | 82,145 BH survivors | 25,192 replicate (≈4,220 expected by luck); 71% sign agreement |
| Does mistake + remedy become **profitable**? | 130,686 cells at p<0.05 (101,120 expected by luck) | 3,970 replicate (≈2,083 expected); **43% sign agreement, worse than a coin flip** |

What it means:
1. **Remedies are real, but they are defences.** For almost every mistake, the best remedy turns a −0.05 to −0.18R trade
   into roughly breakeven in validation. It does not turn it into a winner.
2. **Remedy ingredients, ranked by how often they help across all single-mistake cells:** waiting for a confirming close
   (helps in 87% of cells, +0.07R), the 3 ATR trail switched on at +1R (79%, +0.05R) and the 2 ATR trail (77%).
   **Waiting three bars hurts** (−0.06R): the signal's information decays fast. Wider stops are mixed.
3. **Profit does not generalise.** Mistake combinations that looked profitable after a remedy in 2008-17 were more likely to
   flip sign in 2018-21 than to repeat.
4. **Holdout check.** The engine re-tested the 40 best replicated cells under its normal gates. 26 failed its discovery bar,
   which is stricter than the atlas's. Of the 12 that reached the holdout, 6 were positive. A typical one is "chasing
   (E1) + trend-following in chop (T3), remedied by confirming close + 2 ATR stop + 1R target": +0.07R, t≈1.7, n≈50.
   Most were flat or negative in 2003-07. They are frozen for forward testing but are weak evidence.
5. **The hindsight fix is almost always "take the opposite trade"** for after-the-fact diagnoses (false breakout, stop hunt,
   wrong direction). It is useless as a rule, because the opposite trade loses just as reliably on average.
6. With about 2 million trials now counted, the Reality Check over the engine's 2,931 hypotheses gives p = 0.32, and
   nothing survives Romano-Wolf.

## Round 4: anatomy of the live bot's losing trades (`bot_anatomy.py`)

`signals.py` is replayed with its own code (trend, 4-hour trend and inside-day strategies: 1,968 trades since 2008,
the same counts the bot publishes). The lab then dissects every trade.

**Findings (2008-2021 only; the holdout was opened once, for the three pre-declared rules):**
1. **Before entry, the bot's losers look like its winners.** None of the lab's 40 context features separates them in
   both periods. The bot's own rules already remove the visible mistakes. The one warning sign that is negative in both
   periods for all three strategies is **timeframes disagreeing** (H1, 4-hour and daily trends not aligned, lab mistake T2):
   trend +0.07R vs +0.19R when aligned, 4-hour trend −0.09R vs +0.16R, inside-day +0.07R vs +0.12R.
2. **The essence of a loss is that it never gets going.** 68% of losers never reach +0.5R, against 4% of winners.
   Progress after 3 hours is strongly informative: a trend trade below +0.25R wins 46% of the time, while one above +1R wins 97%.
3. **But "cut it if it isn't working" is the wrong remedy.** Early exits lowered expectancy in all 18 versions tested
   (t ≈ −2.5 to −3.8 in 2008-17). Slow starters still win often, and exiting locks in about −0.3R.
4. **How losses happen:** 52% move a little and then reverse, 42% never work at all, and only 2% are stop hunts.
5. **Remedies scored once on the 2022-26 holdout:**
   - trail the whole trend trade at 3 ATR after +1R: +0.06 / +0.09 / +0.02R;
   - the same for inside-day: +0.02 / +0.05 / +0.10R (t 2.0);
   - skip conflicted 4-hour setups: +0.01 / +0.12 / −0.04R, with less drawdown.

   All are positive or neutral, and none is strong enough to change live trading without forward evidence.

**What the bot now does (signals.py)**
* `anatomy_notes: True`: every gold setup alert ends with one line saying whether the H1, 4-hour and daily trends agree,
  and what that has meant for that strategy since 2008. The flags are saved with each trade in `journal.json`, so their
  live value is measured. The stdlib implementation matches the lab's definition on 99.9% of 1,925 historical signals.
* `anatomy_progress: False` (opt-in): a "3 hours in" note giving the best excursion so far and the historical win rate at
  that stage, with an explicit "don't cut it early".
* `anatomy_skip_h4_conflict: False` (research candidate): skip 4-hour setups when timeframes disagree. Turn it on only if
  the forward results in the dashboard's "Your bot" tab support it.
* The trading rules are unchanged. These changes only take effect on `main`, because the hourly workflow runs from there.

Each research cycle re-scores all of this on new trades (forward section of the "Your bot" tab).

## Round 5: personal edge reconstruction (`ingest.py`, `personal.py`, `bot_transfer.py`)

**Your data in:** drop files in `aurum/inbox/` (see its README):
- MT5 reports (HTML/XLSX), MT4 statements, cTrader or any broker CSV/XLSX (columns matched by name);
- TradingView trade lists;
- `manual_trades.csv` for hand-kept records;
- screenshots, which a Claude session transcribes into confirmed rows.

Then run `python -m aurum personal`, or let the weekly cycle do it.
* **Clock alignment:** each file's broker time zone is detected by matching prices to the real candles. It tests fixed
  offsets and the common MetaTrader "New York + 7h" clock with daylight saving.
* **Stops are graded:** initial, broker-final, moved or missing. Missing initial stops are estimated from your own
  typical stop in ATR and labelled `estimated_stop`.

**What it produces** (dashboard → Personal edge):
1. **Short-side test, built to disprove the claim:**
   - the gap with a bootstrap confidence interval and a permutation test;
   - how much of it is explained by *when* the trades were taken (regime mix vs within-regime);
   - timing alpha against random entries on the same day, side and stop;
   - the sign in both halves of your history, and the share of years where shorts did better;
   - comparisons of momentum, structure, volatility, timeframe alignment, duration, MFE, MAE and R distributions;
   - the smallest gap your sample can detect.
2. **Decision reconstruction** for each trade:
   - what was visible at entry (closed candles plus the part of the current hour already seen);
   - what was relevant (features that separate your wins from losses and hold up in both halves);
   - what was misleading (signs the lab found to be folklore or contradicted);
   - what was avoidable;
   - whether the loss was simply variance.

   The chart shows only what you could see; the outcome is hidden until you ask.
3. **Mistake fingerprint.** Each trade gets two separate answers: whether the decision was avoidable (only warning
   signs confirmed harmful lab-wide, or in BOTH halves of your own history), and how it failed (wrong direction, poor
   timing, poor exit, regime misread, risk management judged against your own norms, or valid trade that lost).
4. **Natural setups:** your decisions clustered by context, bottom-up, without forcing them into lab categories.
5. **Edge transfer:** which lab findings and mistake verdicts agree with your results, and which your results contradict.

**Integrity:** your history is split in time (first 60% to find patterns, last 40% to check them), and every
personal test is written to the ledger. The market holdout stays sealed.

**Bot knowledge transfer** (dashboard → Your bot): 54 candidate improvements (warnings, avoidance, confirmation, exits)
were tested on the bot's own trades. 14 improved both 2008-17 and 2018-21 and are frozen for forward testing (grade B);
28 did not. Nothing is applied automatically. One grade-B *warning* is now shown on alerts as information only:
**4-hour swing structure against the trade** (trend trades +0.08R vs +0.16R, 4-hour trend trades −0.24R vs +0.10R).
It matches the lab's definition on 99.9% of historical signals.

**Status:** no personal trades have been added yet. Until they are, the tab runs on a clearly labelled DEMO: the live
bot's own trades exported in MetaTrader format. It verified the pipeline end to end, including detecting the
New York + 7h broker clock (92% price match, against 40% if read as UTC).

## Ongoing research (how the lab keeps running)

```
python -m aurum update                    # pull new candles from Dukascopy (complete UTC days -> M15 files)
python -m aurum cycle --budget 300        # one full cycle: update -> experiments -> forward test -> log
```

Each **cycle** does the following:
1. Downloads new XAUUSD candles directly from the Dukascopy feed and rebuilds the caches if the data grew.
2. Tests the **pre-registered agenda** first (`aurum/agenda.json`), then the engine's own queue: mutations, contradiction
   probes, scan cells, and coverage-seeking exploration, so the queue never runs dry.
3. Re-runs the Reality Check over the whole family. Every new hypothesis raises the bar for all the others.
4. Freezes any newly surviving hypothesis and scores all frozen ones on the **forward split**: data after 2026-11-23 that no
   test has ever used. After 30 forward trades each gets a verdict: `forward_confirmed`, `forward_failed` or `forward_inconclusive`.
5. Writes what changed to `aurum/RESEARCH_LOG.md` (newest first) and `store/cycles.jsonl`, and rebuilds the dashboard.

The holdout is now fixed at 2022-01-01 to 2026-11-23, so results stay reproducible. New data only ever lands in `forward`.

**The holdout is sealed.** Every descriptive view — taxonomy verdicts, look-alike replication, event studies, momentum and
asymmetry studies, setup tables, the ML charts — uses discovery + validation only. Holdout numbers appear only on the card of a
hypothesis that passed validation, after it has been scored. Researchers (you, me, the weekly session) design hypotheses from
what the dashboard shows, so this keeps the holdout from leaking into ideas. Two earlier leaks are recorded in the ledger
and shown on the affected cards: the ML exit choice, and the cycle-0 agenda that was built from pooled verdicts.

**Schedulers**
* **Weekly Claude research session** (Sundays 04:23 UTC). It runs a cycle, reads the results as a researcher,
  pre-registers 3-6 new hypotheses in `agenda.json` for the next cycle, writes "Researcher notes" into the log, and pushes to
  this branch. It may design hypotheses only from discovery/validation evidence, never from holdout or forward numbers.
  Manage or stop it under scheduled tasks in Claude Code on the web.
* **GitHub Actions** `.github/workflows/aurum.yml` (Sundays 03:17 UTC, or by hand). This is the mechanical cycle with no
  reasoning step. GitHub only runs scheduled workflows from the default branch, so it activates once merged to `main`.
  The Claude session skips its own cycle when one ran in the last 12 hours.

**Adding your own ideas:** append a spec to `aurum/agenda.json`, for example
`{"setup": "breakout", "direction": -1, "conditions": [{"f": "session", "op": "==", "v": "london"}], "exit": "trail_2atr", "rationale": "...", "author": "me"}`.
It is tested first in the next cycle and pays the same multiple-testing price as everything else.

## Round 6: market opportunity intelligence (`opportunity.py`, `fingerprints.py`, `nearmiss.py`, `tracking.py`, `examples.py`, `discord_view.py`)

The question changes from "why did this trade lose?" to "how good was this opportunity before anyone knew the
outcome?". A loss is never read as proof of a bad signal: each candidate gets a quality estimate from data available at
its decision bar, and outcomes are only used to check whether those estimates hold up.

**Audit before building.** Already in place and reused: the candidate universe (18 setups x both sides, 78,392 trades),
the 58-category ex-ante/ex-post mistake taxonomy, look-alike matching, the walk-forward meta-model, the Reality Check,
the append-only ledger, the forward split and the weekly GitHub Actions cycle. Incomplete: the meta-model only predicted
"win", was not calibrated, and its estimate was never evaluated as a ranking. Missing: first-passage labels, an outcome
anatomy, a setup/execution split, a ranking evaluation and gate, conditional fingerprints, the bot's near misses,
per-candidate forward tracking, and a way to follow any of it without opening the HTML file.

| Phase | Module | What it does |
|---|---|---|
| 1 Anatomy | `opportunity.path_labels`, `anatomy`, `add_archetypes` | First-passage labels on M15 (+1R before -1R, +2R before -1R, 48h MFE/MAE, follow-through within 6h, invalidation within 2h, false-breakout return). 12 outcome anatomies with measurable rules (clean follow-through, won after heat, news shock, gap through stop, false breakout, stop hunt, immediate invalidation, failed follow-through, faded after a start, never got going, time decay). 7 new ex-ante archetypes (A1-A7). |
| 2 Quality model | `opportunity.fit_models`, `walk_forward` | Anchored yearly walk-forward, 72h embargo. Estimates P(+1R first), P(+2R first), E[net R], E[MFE], E[MAE], P(follow-through), P(invalidation) and the most likely outcome shape. Probabilities are isotonic-calibrated on the two prior years with a model that never saw them. Setup quality (market state only) is a separate model from execution quality (entry location, stop placement, cost share of the risk). |
| 3 False-signal lab | `nearmiss.py`, `examples.py` | The bot's own signals (signals.py replayed) and its near misses: the same replay with one entry filter off at a time. Concrete validation examples with the decision-time snapshot, reasons, the 5 closest earlier look-alikes and the outcome kept separate. |
| 4 Fingerprints | `fingerprints.py` | Context flips (737 cells), decision-tree contrasts (genuine vs false breakouts, continuation vs exhaustion, valid vs premature reversals, good vs poor entries), k-means market states, k-means path shapes. Discovery only, checked on validation, every cell logged as a trial. |
| 5 Ranking | `opportunity.evaluate`, `gate` | Deciles, precision among the best 30%, recall of strong opportunities, false rejection rate, calibration (ECE, Brier vs a flat guess), cost stress x1.5/x2, selection-size neighbourhood, regime x direction. |
| 6 Integrity | `ledger.py`, `opportunity._holdout_once` | Pre-registered gate (below). The holdout is opened at most once for the whole quality-model family; later versions are judged on forward data only. Ledger records can stand for blocks of tests (`trials`), and a search is logged once per definition so re-runs never add trials twice. |
| 7 Continuous | `tracking.py` | Each model version is frozen with a timestamp. Every later candidate (lab setups and the bot's signals) gets a prediction record with reasons in `store/opportunity_predictions.jsonl`, then an outcome record once its 48h window passes: result, anatomy, whether the predicted shape was right, and whether the path matched any known shape (unknown pattern). |
| 8 Dashboard | `dashboard.py` tab "Opportunities", `discord_view.py` | Same content in the HTML dashboard and in Discord (`/aurum`). |

**Gate, pre-registered 2026-11-28 before the first run** (validation 2018-21, walk-forward predictions): best 30% beats
the rest by at least +0.05R with t ≥ 2, best 30% is net positive after costs, decile rank agreement ≥ 0.6, calibration
error ≤ 5%, same sign in the 2011-17 walk-forward years.

### First results (2026-11-28; design splits only)

1. **The model ranks opportunities well but does not find a profitable 30%.** Validation deciles run from −0.37R
   (poorest) to +0.02R (best), rank agreement 0.99, best 30% vs rest +0.12R (t 5.0), discovery years +0.14R (t 7.4).
   Calibration error 2.1%. But the best 30% still averages −0.02R after costs, so **the gate failed on one check and the
   holdout stays sealed**. Only the top 10% is positive (+0.03R). The gate was not relaxed after seeing this; a
   top-decile version would be a new hypothesis, judged on forward data only.
2. **Rejecting is easier than selecting.** The poorest 30% averaged −0.22R. Of the opportunities that reached +2R before
   −1R, 24% fell in the poorest 30% (a coin flip would put 30% there) and 32% in the best 30%.
3. **Setup quality matters more than execution quality**: the best-minus-worst third spread is 0.13R for the market state
   and 0.08R for entry location, stop placement and cost share.
4. **Anatomy.** Stop hunts (16% of all candidates) dominate *poor* opportunities that lost (34% of them, against 14% of
   good ones that lost). Good opportunities that lost mostly broke out falsely (21%) or never got going (19%). Immediate
   invalidation is only 6% of all outcomes. The outcome-shape guess is right 40% of the time against 36% for always
   guessing "worked": barely informative.
5. **Archetypes.** Harmful in both periods: A5 stop inside the signal bar's noise (−0.04R / −0.09R), A6 stop sized for
   calmer volatility (−0.18R / −0.17R), A7 reversal into a 3-ATR move (−0.15R / −0.14R). Regime transitions (A1, A2),
   weak displacement (A3) and a repeatedly defended level ahead (A4) had no measurable effect.
6. **Fingerprints that held up in validation.** Breakouts closing more than 0.5 ATR beyond the level are genuine far more
   often (61-79% vs a 45% base in both periods); breakouts closing within 0.27 ATR of the level with a rejection wick
   are false more often (33-36% genuine, −0.28R). Continuation in expanding volatility after 14:30 UTC rarely follows
   through (24% vs 66%, −0.64R in validation). A multi-timeframe conflict hurts mainly when the trade is *with* the
   daily regime. 7 context flips replicated out of 737 cells (about 37 would pass p < 0.05 by luck). The "entries"
   contrast is partly mechanical: invalidation is measured in R, so wide stops are invalidated less often by definition.
7. **The bot.** Scored by the model live in each year, the bot's own trades show almost no separation: best 30% +0.11R,
   middle +0.12R, poorest 30% +0.01R (n 136). Its filters reject worse trades on average (near misses: 4-hour trend
   −0.02R, 4-hour cloud −0.16R, room +0.02R, first candle +0.01R against the bot's +0.10R). Two leads, not tested as
   hypotheses: near misses from the room and first-candle filters that the model rates in its best 30% made +0.09R
   (n 94) and +0.13R (n 120).
8. **Forward.** Model Q75062910d9 is frozen at 2026-11-23 12:00. 56 candidates since then are logged, 34 resolved. These
   34 were written on the first run, after their windows had closed (`backfilled: true`); every later record is written
   before the outcome exists.

None of this changes signals.py. If a quality filter ever passes its gates (forward included), the route into the bot is
the same as for the anatomy notes: a stdlib re-implementation, matched to the lab on historical signals, shipped behind a
CONFIG switch that starts as information on alerts only.

### Running without Claude, and following it in Discord

Everything runs on GitHub Actions; no Claude session is needed:
* `aurum.yml` (Sundays 03:17 UTC): full research cycle, which now includes everything above, then rebuilds the Discord
  views, commits, and posts the weekly summary to the staff channel.
* `aurum-track.yml` (Tue-Sat 01:37 UTC): downloads the newest candles, logs predictions for new candidates and outcomes
  for finished ones, refreshes the Discord views, commits, and posts to the staff channel only when outcomes resolved.

Both activate once merged to `main` (GitHub runs schedules from the default branch only).

In Discord, `/aurum` (staff only: needs Manage Server; replies only you can see) opens any view with a menu to
move between them (16 fixed views plus one per market): overview, quality deciles, calibration, failure anatomy, poor vs strong, fingerprints, good/bad x
won/lost, rejections, the bot's signals, long vs short, hypotheses, forward test, evidence and limits, and random
examples whose outcome stays hidden behind a spoiler until tapped, all markets, and SMC / ICT. It reads `aurum/store/discord.json` and the charts in
`aurum/store/discord/` from `main`. Research is never posted to public channels.

One-time setup:
1. Create a staff-only channel (e.g. #aurum), add a webhook, and save its URL as the repo secret `AURUM_DISCORD_WEBHOOK`.
   Without it the workflows still run and `/aurum` still works; they just don't post.
2. Deploy the Worker after merging: `npx wrangler deploy --config ~/dev/xau/bot/wrangler.toml`, then re-save the
   interactions URL in the Discord developer portal so the new command registers.

```
python -m aurum opportunity [--no-fetch]   # this round only (about 10 minutes from cold caches)
python -m aurum smc                        # SMC/ICT study, every market (also weekly)
python -m aurum lexicon                    # the Aurum language, every market (also weekly)
python -m aurum discord [--post cycle|track]
```

## Every traded market (`markets.py`)

Aurum now reads every market LumnFx trades, each in its own context: Bitcoin, Ether, the S&P 500, Nasdaq 100, Dow and
Russell 2000, alongside gold. Each market gets the opportunity-intelligence layer on its own data and nothing is
carried over from gold:
* its own candidates: the same 18 setup archetypes on that market's hourly chart (Dukascopy CFD bars in `data/markets/`,
  extended daily; flat filler bars dropped; crypto keeps its weekends);
* its own costs (crypto 4-6 bp spread, indices 0.8-1.5 bp, slippage a share of the hourly ATR, doubled or tripled in
  US news windows) and its own chronological splits (crypto: discovery 2018-21, validation 2022-23, holdout 2024+;
  S&P and Nasdaq: 2012-18, 2019-21, 2022+; Dow from 2014; Russell from 2019);
* its own quality model, anatomy, archetype verdicts, fingerprints and forward log (`store/markets/<market>/`), with
  market context the model can use: a weekend flag for crypto, Bitcoin's 20-day trend for Ether, and whether the US cash
  session is open for the indices;
* its own holdout, opened at most once per market. Gold's ledger identifiers are unchanged.

First results (2026-11-29, validation years of each market, net R a trade):

| Market | Candidates | Best 30% | All | Poorest 30% | Best vs rest t | Gate |
|---|---|---|---|---|---|---|
| Gold | 78,392 | -0.02 | -0.10 | -0.22 | 5.0 | not passed (best 30% not profitable) |
| Bitcoin | 40,702 | -0.03 | -0.16 | -0.34 | 6.7 | not passed (best 30% not profitable; discovery years disagree) |
| Ether | 39,057 | +0.01 | -0.16 | -0.31 | 7.8 | passed; holdout opened once: weak (best 30% -0.05R on 2024-26) |
| S&P 500 | 43,030 | -0.02 | -0.11 | -0.21 | 4.7 | not passed (best 30% not profitable) |
| Nasdaq 100 | 42,176 | -0.02 | -0.10 | -0.18 | 3.8 | not passed |
| Dow | 40,194 | -0.10 | -0.11 | -0.15 | 0.4 | not passed (the model does not rank Dow candidates) |
| Russell 2000 | 25,971 | -0.10 | -0.18 | -0.27 | 2.7 | not passed |

The pattern holds across markets: the model ranks opportunities well (except on the Dow), but on no market is the best
30% of mechanical candidates clearly profitable after costs. The archetypes that replicate are the same harmful ones
almost everywhere: A5 (stop inside the signal bar's noise) on five of six markets, A7 (reversal into a strong move) on
four, A3 (weak displacement) on Ether and the Nasdaq.

In Discord, `/aurum view: All markets` compares them and the menu opens each market; the dashboard has the same under
Opportunities, "Every market".

## Round 7: smart-money and ICT concepts, tested (`smc.py`)

The concepts discretionary SMC/ICT traders use were written as exact rules that read only closed bars, then tested
under the same protocol as everything else, on every market. Definitions are in the module docstring; in short:
market structure (BOS and CHoCH from confirmed swings), fair value gaps, order blocks (first touch, spent on a close
through), liquidity sweeps of the previous day, the Asia range, swings and equal highs/lows, premium/discount and OTE,
kill zones and silver bullet windows on the New York clock, the Judas swing, and power of three.

Three tests per market:
1. **Conditions:** 16 conditions, alone and within each setup family, on the existing candidates (64 cells per
   timeframe, all counted as trials). Replicated = discovery p < 0.05 with at least 100 trades, and the same sign on
   validation with t >= 1.5.
2. **Setups:** eight SMC setups as stand-alone trades, long and short: sweep then change of character, fair value gap
   retrace, order-block retest, silver bullet, Judas swing, and the full ICT model (sweep, change of character, then
   the retrace into a fair value gap, the OTE zone or an order block). Pass = positive net R with t >= 2 in discovery and t >= 1.5
   in validation; only then is the holdout opened, once.
3. **Model:** the quality model refitted with the SMC features, adopted only if best 30% minus the rest improves by
   at least 0.02R on validation and the discovery years agree.

Gold is also read on 15-minute bars (2008-26): the same concepts on M15 as conditions, and the setups entered and
simulated on 15-minute bars. Fifteen-minute history for the other markets is being downloaded from Dukascopy; until a
market's history is complete it is studied on hourly bars only. The study runs with the weekly cycle
(`python -m aurum smc` runs it alone).

### Round 7 results (2026-11-29)

* **Conditions.** Power of three (entering on the manipulation side of the day's open) hurts on all seven markets
  (-0.09 to -0.14R a trade on validation). Buying discount / selling premium hurts on gold, Bitcoin, Ether and the Dow,
  and entering into a fair value gap hurts on Bitcoin, Ether and gold M15. What helps, on gold: trading with H1 and M15
  structure (+0.06 to +0.10R), a recent change of character in the trade's direction (+0.07 to +0.10R) and, on M15, a
  recent sweep of the liquidity behind the trade (+0.08R).
* **Setups.** None of the eight SMC/ICT setups (including the full ICT model: sweep, change of character, then the
  retrace into a fair value gap, the OTE zone or an order block) passed on any market or timeframe: 0 of 128 setup
  sides. The full-model sequences did not even pass discovery.
* **Model.** Adding the SMC features improved the quality model nowhere (best: S&P +0.019R against the +0.02R bar).
* **Fading what hurts.** Every condition that hurt in discovery was traded the other way as a full trade with its own
  stop and costs: 0 of 64 passed; most lost 0.05-0.18R a trade. A condition that hurts makes trades lose more; the
  other side pays costs too and is not a winner.
* **Repairs (round 7b).** Each harmful condition was then repaired three ways, chosen on discovery and checked once on
  validation: with a confirming condition (249 tries), with the best of 160 execution fixes (64 cells, 10,240
  variants counted), and by the winning sub-group inside the bucket (108 sub-groups). None passed validation on any
  market. Execution fixes picked on past data looked strong in discovery (up to +0.44R) and failed on validation, which
  is what over-fitting looks like and what the protocol is there to catch.

Reading: the SMC/ICT ideas carry information mainly as warnings, and the warnings point the opposite way to the
entry-location teaching: trades that buy cheap against the day's flow do worse, trades with structure and momentum do
better. None of it is a stand-alone edge after costs.

## The Aurum language (`lexicon.py`)

The aim of Aurum is a language for trade anatomy: read any trade before entry as a sentence, know what that sentence
tends to become and how it usually dies. Every candidate is read in five slots, one word each, using the same fixed
rules on every market (names are placeholders):

| Slot | Asks | Words |
|---|---|---|
| Tide | Is the higher-timeframe current with the trade? | with, against, split |
| Pulse | What is the force right now? | turning, driving, fading, dead |
| Ground | How much room, how stretched? | wall, stretched, cramped, open, fair |
| Clock | When? | news, asia, london, new york, late |
| Hand | How is it executed? | tight, late, costly, clean |

Each word's meaning (average net R, chance of +1R first, how its trades die) is measured per market and graded:
proven (discovery p < 0.05 and validation t >= 1.5 the same way), likely, refuted or unproven. A word proven the same way
on three or more markets is universal. Two-word phrases are tested too (each a trial); full five-word sentences are too
specific to judge (about 1,000 distinct ones on gold).

Results across seven markets (version 2, 2026-11-29):
* **Universal faults:** a *fading pulse* (price moved 1.5 ATR against the trade in 6 hours; proven on 6 of 7 markets,
  -0.08 to -0.18R), a *tight hand* (stop inside the signal bar's noise; 6 of 7) and an *against tide* (Bitcoin, S&P,
  Nasdaq; refuted on gold and Ether).
* **Universal virtues:** a *clean hand* (6 of 7, +0.04 to +0.12R) and *stretched* ground (price already more than
  2 ATR beyond its 20-hour average the trade's way; 4 of 7).
* **Market-specific:** a *driving pulse* and a *late hand* help on crypto; a *turning pulse* helps on gold.

The common thread: go with force that is already moving, execute cleanly, never against a fading pulse.

Version 1 measured Ground in R (room divided by the stop) and found "open ground" a universal fault and "a wall
ahead" a universal virtue. Both were the stop size in disguise: open-ground trades had stops of 0.92 ATR on average and
wall trades 1.83 ATR. Version 2 measures room in ATR, and both effects disappear on every market. Each version's tests
stay counted in the ledger; `lexicon.overlap` now reports how much any two slots measure the same thing (largest
overlap on gold: 0.27, Pulse with Ground and Pulse with Hand).

Every forward prediction now carries its reading and the proven virtues and faults in it, so the language itself is
being tested on data it has never seen. `python -m aurum lexicon` rebuilds it; the dashboard (Research, The language)
and `/aurum view: The language` show it.

## Limitations

* Setups are mechanical stand-ins for discretionary reads. The taxonomy explains these trades, not your judgement, until you add your log.
* Swing levels are dense (fractal pivots), so the "near an opposing level" categories flag most trades.
  Weighting levels by significance is an open experiment.
* Volume is Dukascopy tick count, not traded volume.
* Spreads are modelled, not historical.

## Silver (29 November 2026)

The pre-registered silver plan (`aurum/SILVER_PLAN.md`, hypotheses S1-S4, `aurum/silver.py`) found no
edge: all 11 variants were rejected in discovery and every holdout stays sealed. Silver does not catch up
when gold has run without it (S2, −0.08 to −0.10R), gold confirming a silver London breakout does not help
(S4, −0.16R), the gold/silver ratio does not pay as a one-legged silver trade (S3), and the bot's gold
rules repeat round 10's result on silver (S1: trend +0.24R in discovery on 66 trades, t 1.87, flat in
validation). Two of the four hypotheses overlap earlier rounds that used the older silver file; the plan
records that. S5 (Aurum's own layer on silver) runs when the full Dukascopy download lands.

## The language sweep (29 November 2026)

`aurum/sweep.py` read every bar of 68 markets on M15, M30, H1, H4 and D in ten slots (the five
language slots plus Side, Range, Day, Rhythm and Kin) and scored every phrase of up to three words with
three fixed test trades, after costs, with cluster-robust statistics and a false-discovery correction
(plan and results in `aurum/SWEEP_PLAN.md`). About 2.5 million tests across rounds 1, 1b and 2 found
nothing that survives validation, so every holdout stays sealed. The nearest real result is daily S&P 500
momentum at a 100-day high (t 4.8 in discovery, t 2.0 in validation), which is short of the bar.

