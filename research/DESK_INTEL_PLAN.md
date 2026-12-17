# Lumn Desk: intelligence and execution plan (audit first)

Written 17 Dec 2026 for Bradley's brief "Lumn Desk: Intelligence & Execution Enhancement". This file covers steps 1 to 4 of the brief's "before implementing" list: the audit, what can be reused, the repaint and calculation risks, and the proposed changes. Nothing in the indicator has changed yet.

Source audited: `tradingview/lumn_desk.pine` on main (2,254 lines, Pine v6).

## 1. What the desk is today

| Area | What exists | Where |
|---|---|---|
| Daily bias | Daily Heikin Ashi + 50 EMA trend from the bot, last completed day (`dailyTrend()[1]`, lookahead on) | lines 257-268 |
| HTF structure | `structureDir(k)` on an auto or chosen higher timeframe, last completed HTF candle | 271-295 |
| Stack | daily structure + % in daily range, 4H direction, chart direction ("Aligned ▲/▼" or "n of 4") | 300-346, panel row 4 |
| Chart structure | confirmed pivots (`ta.pivothigh/low`), BOS/CHoCH with one break per swing, strong/weak highs and lows | ~600 on |
| Zones | order blocks (`addOb`), FVG, IFVG with flip and spent rules, S/R channels from pivots and touches | 433-760 |
| Liquidity | EQH/EQL, PDH/PDL, PWH/PWL, WO/MO, Asia H/L, stop-liquidity bands with "N% reached first" | 490, 880-1130, 1588 |
| Trend tools | EMA 21 (flow ribbon), EMA 240, Supertrend (factor 1.5) | 875-893 |
| Conditions | momentum, volatility, displacement, flow (momentum + volume) | ~800-870 |
| Expectation | Today's reach heat bar (per-market tables), off by default | 920-1110, 1499-1555 |
| Profile | session volume profile from 1-minute data, last week's value area | 1318-1765 |
| Panel | Story panel rows 1-10: Context, Regime, Structure, Stack, Participation, Liquidity, Price action, Turns, Levels, Value | 1799-2190 |
| Alerts | 11 `alertcondition` (BOS, CHoCH, gap traded into, IFVG formed/retested, S/R broken, squeeze, flow turns, daily trend) and 2 `alert()` | 2244-2254 |

Most of what the brief lists as categories A to E already exists. The brief needs those readings arranged into a hierarchy and a state machine, plus a zone score. Little new measurement is needed.

## 2. Limits that decide the shape of the build

These come from Bradley's TradingView Basic plan and earlier versions that broke on his chart:

- **Time limit.** The red "!" (RE10110) came back several times in December. The 1-minute chart is the tightest. New work must run on confirmed candles with running values (ema/sma, `var` state), or on the last candle only. There must be no new loops over zones on every candle.
- **Plot budget (64).** About 35 plot-type calls are used today (8 plot, 6 plotshape, 6 fill, 4 bgcolor, 11 alertcondition). New machine-readable alerts will use `alert()` with JSON text, because `alert()` does not count as a plot. Only a few new `alertcondition` entries will be added, for the TradingView alert dialog.
- **Script length.** "The main body of the script is too long" appeared on the full compile (v158). Meta+S does not run that check. Each phase must be compiled with "Add to chart", and the console must say "Compiled." before the work is called done.
- **One saved script, two indicators per chart.** Everything goes inside Lumn Desk.
- **Security calls.** Six `request.security` and one `request.security_lower_tf` are in use. The 1H/30M/15M framework adds at most two more. Each one returns a single packed tuple so the calls stay cheap.

## 3. Repaint and lookahead audit

| Item | Finding | Action |
|---|---|---|
| Daily, HTF, 4H, week and 60-minute requests | All use `expr[1]` with `lookahead_on`, the standard non-repainting form: they read the last completed candle only | Keep. Use the same form for the new 30M and 15M requests |
| HTF selection (line 226) | When the chosen HTF is not above the chart, `htfUse` silently switches to the auto timeframe. The brief forbids silent substitution | Show the substitution in the panel ("1H → auto 4H") and in alerts, or refuse with a visible "HTF must be above chart" |
| Pivots | `ta.pivothigh/low(prd, prd)` confirm `prd` candles late. They are drawn back at the pivot, but decided on the confirming candle | Keep. Execution logic must use the confirmation candle's time, never the pivot's |
| Existing alerts | All gated by `barstate.isconfirmed` except "Daily trend changed" | Fine: the daily value changes only at a new day. New alerts are all gated on confirmed candles |
| Flow ticks (`varip`) | Live-candle tick split, intentionally live | Panel only. Never feeds a confirmed signal |
| Lower-timeframe data on a higher chart | `request.security` on "1" from 30M returned empty arrays (v240 lesson) | 15M-on-30M and similar use `request.security_lower_tf` or a confirmed `request.security` read only. If data comes back empty the panel says "no data", never a chart-timeframe fallback |

No live repaint bug was found in the existing confirmed-candle logic. The one rule break is the silent HTF fallback.

## 4. The evidence so far (sets what the desk may claim)

- Round 56 (DESK56.md): 0 of 7 desk readings, including the conditions grade and displacement, predicted direction. They stay descriptions.
- 7 Dec multi-timeframe study: top-down D + H4 + H1 CHoCH stacking was weakly positive (+0.23R at 2R, n = 84, t ≈ 1.5) and lost money in 2016-20.
- Stop-band direction ideas (12 Dec, two tests) failed. Distance alone predicts which side is reached first.

So the new "Confirmed entry" state is an **analytical** label: the defined sequence happened. It is not a profitability claim. Section 7 tests it properly before any wording on the chart or in alerts implies an edge.

## 5. Proposed design

### 5.1 Hierarchy (brief §1)

One `var` record per side (bull, bear), updated on confirmed candles only:

- **A Bias** (from existing readings): daily trend, HTF structure, 1H EMA 21/240 order, Supertrend. Shown as Bullish / Bearish / Neutral, with how many agree.
- **B Structure**: chart and 15M BOS/CHoCH, swing state, HTF versus LTF agreement.
- **C Liquidity**: EQH/EQL, PDH/PDL, weak highs and lows, sweep flag (wick through a pool and close back inside).
- **D Location**: best zone touched (from the score in 5.2), premium/discount.
- **E Execution**: displacement candle, LTF BOS/CHoCH, momentum/volume pressure, rejection, retest.

A gates the preferred direction. B and D make a setup **Developing**. Only E can make it **Confirmed**. Countertrend setups are allowed, labelled "Counter", and score lower.

### 5.2 Zone score (brief §2)

Every OB, FVG and IFVG gets its score once, when it is created, with a few cheap updates when it is touched or mitigated. Nothing is recomputed every candle:

| Factor | Default weight | Source |
|---|---|---|
| Created the BOS/CHoCH | 25 | already known at creation (`addOb` and `addBreak` share the swing) |
| Displacement of the origin move (body / ATR) | 20 | the creation candle |
| Higher-timeframe origin (zone also exists on the 30M or 1H) | 15 | the 30M pack |
| Fresh (0 touches) / 1 touch / 2+ touches | 15 / 8 / 0 | touch counter |
| Aligned with daily bias | 15 | `trend` |
| Liquidity next to it (pool within 0.5 ATR outside the zone) | 10 | existing pool list |
| Mitigated beyond 50% or invalidated | −30 / removed | existing mitigation logic |

The total is 0-100: High is 65 or more, Medium 40-64, Low under 40. Every weight is an input in a "Zone score" group, and the weights are written in the hover text. Distance is not part of the score. It is only used to pick the nearest High zone each side for the panel, so the closest zone is never assumed to be the most important. The visuals use the existing grammar: High zones keep today's look, Medium are lighter, Low are drawn as an outline only. Where zones overlap, the lower-scored zone is drawn as outline-only behind the higher one instead of being deleted.

### 5.3 Execution sequence (brief §3)

A small state machine per side, using the existing names: Idle → **Early** (price inside a Medium/High zone or a pool) → **Developing** (a sweep or rejection, plus 15M displacement) → **Confirmed** (15M BOS/CHoCH in the setup's direction on a confirmed candle, with momentum not against it) → **Invalidated** (a close beyond the zone's far edge, or a timeout of N candles). The required items are inputs ("require sweep", "require displacement", "minimum score"), so the model is configurable without firing on every candle. Confirmed setups print the entry area (the zone or the LTF breaker), the invalidation (beyond the zone or the sweep extreme) and one or two target references (the next opposite pool and the opposite High zone). These are drawn with existing hairlines and short titles, one setup at a time per side.

Bearish and bullish logic is one function called with a side, so it is symmetrical by construction. The brief asks for extra attention to bearish displacement. That is a sensitivity input per side (displacement threshold), not separate code.

### 5.4 Multi-timeframe (brief §4)

Inputs: context TF (1H), setup TF (30M), execution TF (15M). There is one packed request per TF above the chart, each `[1]` + lookahead on. When the chart is above the execution TF, the LTF read uses `request.security_lower_tf` on confirmed candles. When a requested TF is below the chart, or returns no data, the panel row says so plainly and nothing is substituted. The confluence score adds weight when the TFs agree (for example 1H bearish + 30M supply touched + 15M bearish CHoCH with displacement). It never blocks a countertrend setup; it labels it.

### 5.5 Panel (brief §5)

The panel stays the Story panel with the same look. It gets rows for Bias, Alignment (1H/30M/15M chips), Structure, Supply (nearest High), Demand (nearest High), Liquidity, Momentum, Volatility, Setup (Early / Developing / Confirmed / Invalidated, with side) and Confluence (0-100). Existing rows that duplicate these (Context, Stack, Structure, Participation) are merged rather than repeated, so the panel does not grow taller than today. Hover notes keep the definitions and state that confirmation is not tested as an edge.

### 5.6 Alerts (brief §6)

All new alerts use one `alert()` per confirmed candle carrying JSON, for example:

```
{"src":"lumn_desk","v":1,"sym":"XAUUSD","tf":"15","dir":"short","type":"entry_confirmed",
 "price":3651.2,"zone":"OB-30-1734430800","score":72,"status":"confirmed","stop":3662.4,"t1":3631.0}
```

The `type` values are: bias_change, sweep, zone_touch_high, structure_confirm, setup_developing, entry_confirmed, setup_invalidated. The existing 11 `alertcondition` entries stay as they are. There is no order execution in the indicator. The LumnFx side can read these through a webhook later.

## 6. Build phases (incremental, each compiled with "Add to chart")

1. **Phase 1**: hierarchy record + zone score + panel rows, no new drawings. Fix the silent HTF fallback. Check that the time limit holds on 1m, 15m, 30m and 4h.
2. **Phase 2**: the 30M/15M packs and the execution state machine; setup drawings (entry area, invalidation, targets).
3. **Phase 3**: JSON alerts and overlap handling for zones.
4. **Phase 4**: the test in section 7. Wording on the chart is adjusted to what passes.

The complete updated source is delivered at the end of each phase in `tradingview/lumn_desk.pine`, and pushed to TradingView with the save-only routine.

## 7. Testing

- **Script checks** for each phase: compile through "Add to chart"; no time-limit "!" on 1m, 15m, 30m and 4h for XAUUSD, BTCUSD and ETHUSD. Bar replay on a known bearish day and a known bullish day to confirm that no state appears before the confirming 15M candle closes. Checks for overlapping zones, fresh versus mitigated zones, and a countertrend case.
- **Historical test** (Python, the same rules ported, as done for earlier desk rounds): XAUUSD 2016-2019 and 2020-2026 from the repo's M15/H1 history, and ETHUSD 2023-2026. The rules are fixed before the test is run, with costs included. Measures: hit rate and R of Confirmed setups at the printed stop and targets, compared with random entries in the same zones at the same times, and compared by zone score band (does a High zone actually hold better than a Low one?). The zone weights are tuned on 2016-2019 only and judged on 2020-2026 and ETH.
- **Reporting**: analytical checks (the desk does what it says) are reported apart from profitability. No improvement is claimed without the held-out numbers.

## 8. Decisions for Bradley before Phase 1

1. Merge the duplicate panel rows (Context/Stack/Structure/Participation) into the new Bias/Alignment/Structure/Momentum rows, or keep the old rows and add the new ones under them? The panel would get taller.
2. The default zone weights in 5.2: keep them as proposed, or set your own?
3. Should the desk draw setups at all before the historical test (section 7) reports, or show them in the panel only until then?
