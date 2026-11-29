"""Build lab_output/dashboard.html: a single self-contained research dashboard."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .config import OUTPUT
from .stats import jsonable
from .taxonomy import explain, M as MISTAKES
from .counterfactual import VARIANTS

INSPECT_COLS = ["trade_id", "setup", "family", "direction", "split", "regime", "session", "tc", "fill_time",
                "exit_time", "entry", "exit", "stop_px", "target_px", "r", "r_gross", "cost_r", "exit_reason",
                "mfe_r", "mae_r", "stop_atr", "rel_mom6", "rel_mom24", "rel_d_ext", "adx", "er30", "atr_pct",
                "rel_rsi", "room_in_r", "rel_mtf_votes", "with_daily", "rel_structure", "rel_h4_structure",
                "bb_width_pct", "rel_pos50", "ml_p", "post_hit_target", "post_mae_r", "post_mfe_r"]


def _sample_trades(lab, R, per_cell: int = 4) -> pd.DataFrame:
    T = lab.trades
    pool = T[T["split"].isin(["discovery", "validation"])]
    picks = []
    for (s, d), g in pool.groupby(["setup", "direction"]):
        for win in (1, 0):
            gg = g[g["win"] == win]
            picks.append(gg.sample(min(per_cell, len(gg)), random_state=7))
    ids = set(pd.concat(picks)["trade_id"])
    for dsc in R.get("discoveries", [])[:12]:
        ids |= set(dsc.get("examples", [])[:3]) | set(dsc.get("counterexamples", [])[:3])
    return T[T["trade_id"].isin(ids)].drop_duplicates("trade_id")


def _decision_quality(T: pd.DataFrame) -> pd.Series:
    if "ml_p" not in T:
        return np.full(len(T), "unscored")
    med = T.groupby("year")["ml_p"].transform("median")
    return np.where(T["ml_p"].isna(), "unscored", np.where(T["ml_p"] >= med, "above", "below"))


def _inspect_payload(lab, R) -> list[dict]:
    T = lab.trades.copy()
    T["quality"] = _decision_quality(T)
    S = _sample_trades(lab, R)
    S = T.loc[T["trade_id"].isin(S["trade_id"])]
    f = lab.f
    cfi = lab.cf.set_index("trade_id")
    tax = {r["id"]: r for r in R["taxonomy"]}
    tc = f["tc"].values
    out = []
    for i, row in S.iterrows():
        a = int(row["idx"])
        e = int(np.searchsorted(tc, np.datetime64(row["exit_time"]), side="left"))
        lo, hi = max(0, a - 48), min(len(f), max(e, a) + 14)
        hi = min(hi, lo + 170)
        w = f.iloc[lo:hi]
        bars = [[str(t)[:16], round(o, 2), round(h, 2), round(l, 2), round(c, 2)]
                for t, o, h, l, c in zip(w["t"], w["open"], w["high"], w["low"], w["close"])]
        flags = lab.flags.loc[i] if i in lab.flags.index else pd.Series(dtype=bool)
        ex = explain(row, flags)
        for x in ex:
            st = tax.get(x["id"], {})
            x["verdict"] = st.get("verdict"); x["delta_r"] = st.get("delta_r"); x["replicated"] = st.get("replicated")
        cfr = cfi.loc[row["trade_id"]].to_dict() if row["trade_id"] in cfi.index else {}
        rec = {k: row.get(k) for k in INSPECT_COLS if k in row}
        rec.update({"quality": row["quality"], "bars": bars, "flags": ex, "cf": cfr,
                    "ema20": [None if np.isnan(x) else round(x, 2) for x in w["ema20"]],
                    "bb_up": [None if np.isnan(x) else round(x, 2) for x in w["bb_up"]],
                    "bb_lo": [None if np.isnan(x) else round(x, 2) for x in w["bb_lo"]]})
        out.append(rec)
    return out


def _regime_series(lab) -> dict:
    f = lab.f
    d = f.groupby(f["tc"].dt.floor("D")).agg(close=("close", "last"), regime=("regime_trend", "last"))
    d = d.iloc[::2]
    return {"t": [str(x)[:10] for x in d.index], "close": d["close"].round(2).tolist(), "regime": d["regime"].tolist()}


def _distributions(lab) -> dict:
    T = lab.trades
    T = T[T["split"].isin(["discovery", "validation"])]
    bins = np.arange(-2.0, 4.01, 0.25)
    out = {"bins": bins.tolist()}
    for s, g in T.groupby("setup"):
        out[s] = np.histogram(g["r"].clip(-2, 3.99), bins)[0].tolist()
    out["ALL"] = np.histogram(T["r"].clip(-2, 3.99), bins)[0].tolist()
    eq = {}
    for (s, d), g in T.sort_values("tc").groupby(["setup", "direction"]):
        c = g["r"].cumsum().values
        st = max(1, len(c) // 150)
        eq[f"{s}|{d}"] = {"t": [str(x)[:10] for x in g["tc"].values[::st]], "r": np.round(c[::st], 2).tolist()}
    out["equity"] = eq
    return out


def build(R: dict, lab) -> str:
    # the personal-edge study is no longer part of the dashboard (2026-11-28): Aurum studies market opportunities
    payload = {k: R[k] for k in R if k not in ("personal", "personal_demo", "personal_ingest", "personal_demo_ingest", "profile")}
    # keep the page light as the ledger grows: every validated/holdout-scored card + the 40 strongest others
    ds = R.get("discoveries", [])
    keep = [d for d in ds if d.get("holdout_revealed")]
    keep += [d for d in ds if not d.get("holdout_revealed")][:40]
    payload["discoveries"] = sorted(keep, key=lambda d: -d.get("evidence_score", 0))
    payload["inspect"] = _inspect_payload(lab, R)
    payload["regime_series"] = _regime_series(lab)
    payload["dist"] = _distributions(lab)
    payload["variants"] = VARIANTS
    from .remedies import REMEDIES, describe as rdesc
    payload["remedy_text"] = {r: rdesc(r) for r in REMEDIES}
    payload["mistake_defs"] = [{"id": m.id, "name": m.name, "family": m.family, "phase": m.phase,
                               "definition": m.definition} for m in MISTAKES]
    payload["ledger"] = R.get("ledger", [])[-1500:]
    data = json.dumps(jsonable(payload), default=str, separators=(",", ":"))
    html = TEMPLATE.replace("/*__DATA__*/null", data)
    OUTPUT.mkdir(exist_ok=True)
    p = OUTPUT / "dashboard.html"
    p.write_text(html)
    print(f"[dashboard] {p} ({len(html)/1e6:.1f} MB, {len(payload['inspect'])} inspectable trades)")
    return str(p)


TEMPLATE = r"""<title>Aurum</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 16 16%27%3E%3Ccircle cx=%278%27 cy=%278%27 r=%276%27 fill=%27%234fd1a8%27/%3E%3C/svg%3E">
<meta name="claude:viewport-fit-sides" content="cover">
<meta charset="utf-8"><meta name="color-scheme" content="dark"><meta name="theme-color" content="#000000"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..800&display=swap">
<style>
/* Design system (2026-11-28). Built from LumnFx's own brand: petrol #008a6c / mint #4fd1a8 and Archivo.
   Structure follows retail-brokerage apps: one big number, one line, hairline lists, no boxed panels.
   Tokens: one accent (gains, current place, action), one coral (losses), greys for everything else.
   Radii: 12px surfaces, 8px inputs, 999px chips. Numbers: Archivo, tabular, wider at display sizes.
   Font licence: Archivo, SIL Open Font License 1.1 (Google Fonts). */
:root{
  /* Dark only (Bradley, 2026-11-28). */
  --bg:#000000; --panel:#000000; --surface:#121615; --ink:#f3f6f5; --muted:#8d9592; --line:#1f2523; --mid:#3a423f;
  --accent:#4fd1a8; --accent-soft:#0f2a22; --pos:#4fd1a8; --neg:#ff6b4a; --neg-soft:#2c1510;
  --long:#4fd1a8; --short:#ff6b4a; --gold:#4fd1a8; --gold-soft:#0f2a22; --good:#4fd1a8; --warn:#f0a83a; --crit:#ff6b4a;
  --f-display:"Archivo",system-ui,sans-serif; --f-body:"Archivo",system-ui,sans-serif; --f-mono:"Archivo",system-ui,sans-serif;
  color-scheme:dark;
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{background:var(--bg);color:var(--ink);font-family:var(--f-body);font-size:15px;line-height:1.5;margin:0;font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased}
body::before{content:"";position:fixed;inset:0 0 auto;height:env(safe-area-inset-top,0px);z-index:10;background:var(--bg)}
.wrap{padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));max-width:1120px;margin:0 auto}
header.top{position:sticky;top:env(safe-area-inset-top,0px);z-index:6;background:color-mix(in srgb,var(--bg) 92%,transparent);backdrop-filter:saturate(1.2) blur(6px);border-bottom:1px solid var(--line)}
header.top .wrap{display:flex;align-items:center;gap:28px;min-height:60px}
.brand{display:flex;align-items:center;gap:10px;font-weight:700;font-stretch:112%;font-size:18px;letter-spacing:-.01em;white-space:nowrap}
.brand i{width:10px;height:10px;border-radius:50%;background:var(--accent);display:inline-block}
nav{flex:1;min-width:0}
nav .tabs{display:flex;gap:4px;overflow-x:auto;scrollbar-width:none;-webkit-mask-image:linear-gradient(90deg,#000 calc(100% - 32px),transparent);mask-image:linear-gradient(90deg,#000 calc(100% - 32px),transparent);padding-right:24px}
nav .tabs::-webkit-scrollbar{display:none}
nav a{padding:8px 12px;color:var(--muted);text-decoration:none;white-space:nowrap;font-weight:500;font-size:14px;border-radius:999px}
nav a:hover{color:var(--ink)}
nav a.on{color:var(--ink);background:var(--surface);font-weight:600}
a:focus-visible,button:focus-visible,select:focus-visible,input:focus-visible,summary:focus-visible,th:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
main .wrap{padding-block:32px 80px;display:flex;flex-direction:column;gap:40px}
section[hidden]{display:none!important}
section{display:flex;flex-direction:column;gap:40px}
h1,h2{font-family:var(--f-display);font-weight:700;font-stretch:108%;letter-spacing:-.02em;margin:0;text-wrap:balance}
h2{font-size:clamp(26px,3.2vw,34px);line-height:1.1}
h3{font-size:18px;font-weight:600;letter-spacing:-.01em;margin:0;color:var(--ink)}
.lead{color:var(--muted);max-width:68ch;margin:-28px 0 0;font-size:16px}
.grid{display:grid;gap:40px 48px;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr))}
.grid > *{min-width:0}
.panel{display:flex;flex-direction:column;gap:14px;min-width:0;padding-top:24px;border-top:1px solid var(--line)}
.grid > .panel{border-top:1px solid var(--line)}
.kpis{display:grid;gap:0;grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr));border-top:1px solid var(--line)}
.kpi{padding:18px 16px 18px 0;border-bottom:1px solid var(--line);display:flex;flex-direction:column;gap:2px}
.kpi b{font-size:26px;font-weight:600;font-stretch:112%;letter-spacing:-.02em;order:2}
.kpi small{color:var(--muted);font-size:13px}
.kpi small:first-child{order:1;color:var(--ink);font-weight:500}
.kpi small:last-child{order:3}
.tbl{overflow-x:auto;max-height:600px;overflow-y:auto;-webkit-overflow-scrolling:touch}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:11px 12px 11px 0;border-bottom:1px solid var(--line);vertical-align:top}
th{position:sticky;top:0;background:var(--bg);color:var(--muted);font-weight:500;font-size:13px;cursor:pointer;white-space:nowrap}
th:hover{color:var(--ink)}
th.n{text-align:right}
td.n{font-variant-numeric:tabular-nums;text-align:right;white-space:nowrap;font-weight:500}
th:has(+ th), td{ }
tr.click{cursor:pointer} tr.click:hover td{background:var(--surface)}
.pos{color:var(--pos)} .neg{color:var(--neg)}
.pill{display:inline-block;padding:3px 10px;border-radius:999px;font-size:12.5px;font-weight:600;white-space:nowrap;background:var(--surface);color:var(--muted)}
.pill.good{color:var(--pos);background:var(--accent-soft)} .pill.crit{color:var(--neg);background:var(--neg-soft)}
.pill.warn{color:var(--warn);background:var(--surface)} .pill.muted{color:var(--muted)}
.chart{width:100%;min-height:320px}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
select,input{font:inherit;font-size:14px;padding:8px 12px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink);max-width:100%}
.note{font-size:13.5px;color:var(--muted);max-width:80ch;margin:0}
.callout{padding:16px 18px;background:var(--surface);border-radius:12px;max-width:none;font-size:15px}
.callout.note{color:var(--ink)}
.mono{font-family:var(--f-body);font-size:inherit;font-weight:600}
.disc{border-top:1px solid var(--line);padding-top:24px;display:flex;flex-direction:column;gap:10px}
.disc header{all:unset;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
details.disc>summary{cursor:pointer;list-style:none;display:flex;flex-direction:column;gap:8px}
details.disc>summary::-webkit-details-marker{display:none}
details.disc>summary .def::after{content:" \2192";color:var(--muted)}
details.disc[open]>summary .def::after{content:""}
.disc .def{font-size:15px;font-weight:500}
.disc-eq{margin-top:12px}
.disc-eq h3{margin-bottom:4px}
.disc a[data-tid]{color:var(--accent);text-decoration:none;font-size:13px}
.disc a[data-tid]:hover{text-decoration:underline}
dl.kv{display:grid;grid-template-columns:minmax(120px,max-content) minmax(0,1fr);gap:0 24px;margin:0;font-size:14px}
dl.kv dt,dl.kv dd{padding:10px 0;border-bottom:1px solid var(--line)}
dl.kv dt{color:var(--muted)} dl.kv dd{margin:0;text-align:right;font-weight:600;overflow-wrap:anywhere}
.flag{border-left:3px solid var(--mid);padding:4px 12px}
.flag.crit{border-color:var(--neg)} .flag.good{border-color:var(--pos)} .flag.post{border-color:var(--accent)}
details.ex{border-bottom:1px solid var(--line);padding:14px 0}
details.ex>summary{cursor:pointer;list-style:none;display:flex;gap:10px;flex-wrap:wrap;align-items:baseline}
details.ex>summary::-webkit-details-marker{display:none}
details.ex ul{margin:10px 0;padding-left:18px;color:var(--ink)}
details details>summary{cursor:pointer;color:var(--accent);font-weight:600;margin-top:6px}
/* hero: one number, one line */
.hero{display:flex;flex-direction:column;gap:6px}
.hero .label{font-size:15px;font-weight:500;color:var(--ink)}
.hero .big{font-size:clamp(44px,7vw,64px);font-weight:600;font-stretch:115%;letter-spacing:-.035em;line-height:1}
.hero .delta{font-size:15px;font-weight:600}
.hero .delta span{color:var(--muted);font-weight:400}
.chips{display:flex;gap:6px;flex-wrap:wrap;padding-top:6px;border-top:1px solid var(--line)}
.chips button{font:inherit;font-size:13px;font-weight:600;background:none;border:0;color:var(--muted);padding:8px 12px;border-radius:999px;cursor:pointer}
.chips button[aria-pressed="true"]{color:var(--accent);background:var(--accent-soft)}
.legend{display:flex;gap:18px;flex-wrap:wrap;font-size:13px;color:var(--muted)}
.legend i{display:inline-block;width:14px;height:3px;border-radius:2px;vertical-align:middle;margin-right:6px}
#subtitle{display:none}
header.top .sub{min-height:0;padding-bottom:10px}
header.top .sub nav a{font-size:13.5px;padding:6px 12px}
.split{display:grid;grid-template-columns:minmax(0,1fr) 320px;gap:56px;align-items:start}
.rail{position:sticky;top:132px;display:flex;flex-direction:column;border:1px solid var(--line);border-radius:12px;padding:6px 18px}
.rail h3{font-size:15px;padding:14px 0 10px;border-bottom:1px solid var(--line)}
.rrow{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px 0;border-bottom:1px solid var(--line)}
.rrow:last-child{border-bottom:0}
.rl{font-size:14px;font-weight:500}
.rs{font-size:12.5px;color:var(--muted)}
.rv{font-size:15px;font-weight:600;font-stretch:108%;text-align:right;white-space:nowrap}
.block{display:flex;flex-direction:column;gap:40px}
ol.findings{list-style:none;margin:0;padding:0;counter-reset:f;border-top:1px solid var(--line)}
ol.findings li{counter-increment:f;display:grid;grid-template-columns:40px 1fr;padding:16px 0;border-bottom:1px solid var(--line);font-size:15.5px;max-width:none}
ol.findings li::before{content:counter(f);color:var(--muted);font-weight:600;font-stretch:112%}
footer{border-top:1px solid var(--line);color:var(--muted);font-size:13px}
footer .wrap{display:flex;gap:8px 24px;flex-wrap:wrap;justify-content:space-between;padding-block:20px 28px}
th[aria-sort]{color:var(--ink)}
nav a,.chips button,tr.click td{transition:background-color .15s ease,color .15s ease}
@media (max-width:900px){.split{grid-template-columns:1fr;gap:32px}.rail{position:static}}
@media (max-width:640px){header.top .wrap{gap:12px} main .wrap{padding-block:24px 64px;gap:32px} .lead{margin-top:-20px}}
@media (prefers-reduced-motion: reduce){*{transition:none!important}}
</style>
<header class="top"><div class="wrap">
  <div class="brand"><i aria-hidden="true"></i>Aurum</div>
  <nav aria-label="Sections"><div class="tabs" id="tabs"></div></nav>
</div>
<div class="wrap sub" id="subtabs" hidden><nav aria-label="Pages in this section"><div class="tabs"></div></nav></div>
</header>
<p id="subtitle" hidden></p>

<main><div class="wrap" id="main"></div></main>
<footer><div class="wrap"><span>Aurum · LumnFx research</span><span id="foot"></span><span>Research only. No orders, no broker connection.</span></div></footer>

<script src="https://cdn.jsdelivr.net/npm/plotly.js-dist-min@2.35.2/plotly.min.js"></script>
<script>
const D = /*__DATA__*/null;
const $ = (s, r=document) => r.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const MINUS = "\u2212";
const num = (x, d=2) => (x===null||x===undefined||Number.isNaN(+x)) ? "–" : (+x).toFixed(d).replace(/^-/, MINUS);
const sgn = (x, d=2) => (x===null||x===undefined||Number.isNaN(+x)) ? "–" :
  (Math.abs(x) < 0.5*Math.pow(10,-d) ? (0).toFixed(d) : ((x>0?"+":"") + (+x).toFixed(d)).replace(/^-/, MINUS));
const NICE = {bb_fade:"Bollinger fade", bb_squeeze_breakout:"Squeeze breakout", breakout:"Swing breakout", burst_pullback:"Burst pullback",
  double_top_bottom:"Double top / bottom", engulfing:"Engulfing bar", exhaustion_fade:"Exhaustion fade", failed_break:"Failed break",
  ma_cross:"MA cross", momentum_bar:"Momentum bar", momentum_burst:"Momentum burst", pullback_ema:"EMA pullback",
  range_breakout:"Range breakout", retest:"Retest", rsi_extreme:"RSI extreme", session_breakout:"Session breakout",
  sweep_reversal:"Sweep reversal", wick_rejection:"Wick rejection", bot_trend:"Bot: trend", bot_h4_trend:"Bot: 4H trend",
  bot_inside_day:"Bot: inside day", trend:"Trend", h4_trend:"4H trend", inside_day:"Inside day"};
const nice = x => NICE[x] || String(x ?? "").replace(/_/g, " ").replace(/^./, c => c.toUpperCase());
const pct = x => (x===null||x===undefined) ? "–" : (100*x).toFixed(1)+"%";
const cls = x => (x===null||x===undefined||Math.abs(x) < 0.005) ? "" : (x>0 ? "pos" : "neg");
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const dirName = d => +d>0 ? "Long" : "Short";

function layout(extra={}) {
  return Object.assign({
    paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
    font: {family: "Archivo, system-ui, sans-serif", size: 12, color: css("--muted")},
    margin: {l: 48, r: 8, t: 16, b: 40},
    xaxis: {showgrid:false, zerolinecolor: css("--mid"), linecolor: css("--line"), tickfont:{color:css("--muted")}},
    yaxis: {gridcolor: css("--line"), zerolinecolor: css("--mid"), showline:false, tickfont:{color:css("--muted")}},
    legend: {orientation: "h", y: 1.12, x: 0, font:{color:css("--muted")}},
    colorway: [css("--accent"), css("--neg"), css("--mid"), css("--ink")], barcornerradius: 3, bargap: 0.25,
    hoverlabel: {bgcolor: css("--panel"), bordercolor: css("--line"), font:{color: css("--ink"), family:"Archivo, sans-serif"}},
  }, extra, {
    xaxis: Object.assign({showgrid:false, zerolinecolor: css("--mid"), linecolor: css("--line"), tickfont:{color:css("--muted")}}, extra.xaxis||{}),
    yaxis: Object.assign({gridcolor: css("--line"), zerolinecolor: css("--mid"), showline:false, tickfont:{color:css("--muted")}}, extra.yaxis||{}),
  });
}
const CFG = {displaylogo:false, responsive:true, displayModeBar:false};
const tidy = a => Array.isArray(a) ? a.map(v => (typeof v === "string" && /^[a-z][a-z0-9]*(_[a-z0-9]+)+$/.test(v)) ? nice(v) : v) : a;
function plot(id, data, lay) {
  const el = document.getElementById(id); if (!el || !window.Plotly) return;
  data.forEach(t => { t.x = tidy(t.x); t.y = tidy(t.y); if (t.name) t.name = tidy([t.name])[0]; });
  Plotly.react(el, data, layout(lay), CFG);
}

function table(rows, cols, opts={}) {
  const id = "t" + Math.random().toString(36).slice(2,8);
  const head = cols.map((c,i) => `<th data-i="${i}" scope="col" class="${c.num?'n':''}" tabindex="0" ${opts._sorted&&opts._sorted[0]===i?`aria-sort="${opts._sorted[1]?'ascending':'descending'}"`:''}>${esc(c.label)}${opts._sorted&&opts._sorted[0]===i?(opts._sorted[1]?' ↑':' ↓'):''}</th>`).join("");
  const body = rows.map((r,ri) => `<tr ${opts.click?`class="click" data-ri="${ri}"`:""}>` + cols.map(c => {
      let v = c.f ? c.f(r) : r[c.k];
      if (typeof v === "number" && Number.isInteger(v) && Math.abs(v) >= 1000) v = v.toLocaleString("en-GB");
      return `<td class="${c.num?'n ':''}${c.cls?c.cls(r):''}">${c.html ? v : esc(v)}</td>`; }).join("") + "</tr>").join("");
  setTimeout(() => {
    const t = document.getElementById(id); if (!t) return;
    if (opts.click) t.querySelectorAll("tr.click").forEach(tr => tr.onclick = () => opts.click(rows[+tr.dataset.ri]));
    t.querySelectorAll("th").forEach(th => th.onkeydown = e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); th.click(); } });
    t.querySelectorAll("th").forEach(th => th.onclick = () => {
      const c = cols[+th.dataset.i]; const key = r => c.sort ? c.sort(r) : (c.k ? r[c.k] : 0);
      const asc = th.dataset.asc !== "1"; th.dataset.asc = asc ? "1" : "0";
      opts._sorted = [+th.dataset.i, asc];
      rows.sort((a,b) => { const x = key(a), y = key(b); return (x>y?1:x<y?-1:0) * (asc?1:-1); });
      t.parentElement.outerHTML = table(rows, cols, opts);
    });
  });
  return `<div class="tbl"><table id="${id}"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

const verdictPill = v => {
  if (!v) return "";
  if (v.startsWith("confirmed")) return `<span class="pill crit">${esc(v)}</span>`;
  if (v.startsWith("CONTRA")) return `<span class="pill good">${esc(v)}</span>`;
  if (v.startsWith("SUPPORTED")) return `<span class="pill good">${esc(v)}</span>`;
  if (v.startsWith("diag")) return `<span class="pill warn">${esc(v)}</span>`;
  return `<span class="pill muted">${esc(v)}</span>`;
};
const statusPill = s => {
  const m = {validated:"good", weak_holdout:"warn", passed_validation:"warn", contradicted_holdout:"crit",
             failed_validation:"crit", negative_edge:"crit", rejected_discovery:"muted", passed_discovery:"warn",
             robustness_check:"muted"};
  return `<span class="pill ${m[s]||'muted'}">${esc(s)}</span>`;
};


/* ------------------------------------------------------------------ opportunity intelligence */
const GATE_NAMES = {top_minus_rest:"Best 30% ahead by 0.05R+", top_minus_rest_t:"Significant (t ≥ 2)", top_net_positive:"Best 30% profitable after costs",
  monotonic:"Deciles in order", calibrated:"Probabilities honest", discovery_same_sign:"Same in 2011-17"};
function oppView() {
  const O = D.opportunity; if (!O || O.error) return `<h2>Opportunities</h2><p class="lead">Not available${O&&O.error?": "+esc(O.error):""}.</p>`;
  const v = O.evaluation.validation, d = O.evaluation.discovery, g = O.gate, F = D.fingerprints||{}, N = D.nearmiss||{}, K = D.tracking||{};
  const chk = Object.entries(g.checks).map(([k,x])=>`<span class="pill ${x?'good':'crit'}">${x?'✓':'✕'} ${esc(GATE_NAMES[k]||k)}</span>`).join(" ");
  const flips = ((F.context_flips||{}).rows||[]).filter(r=>r.replicated);
  const states = ((F.discovered_states||{}).rows||[]);
  const ex = D.opp_examples||[];
  return `<h2>How good was the opportunity before the outcome</h2>
  <p class="lead">Every candidate (${O.universe.candidates.toLocaleString()} across ${O.universe.setups} setups, both sides) gets a quality estimate from a walk-forward model trained only on earlier years, before its outcome is known. Views use 2008-21 only; the holdout is ${esc(O.holdout.status)}.</p>
  <div class="callout ${g.passed?'note':'warn'}"><b>Pre-registered gate: ${g.passed?'passed':'not passed'}.</b> ${chk}<br>Validation: best 30% ${sgn(v.top30.avg_r)}R, all ${sgn(v.all.avg_r)}R, poorest 30% ${sgn(v.bottom30.avg_r)}R a trade after costs. Best 30% vs rest ${sgn(v.top_minus_rest)}R (t ${num(v.top_minus_rest_t,1)}); discovery years ${sgn(d.top_minus_rest)}R. Rank agreement ${num(v.spearman_decile,2)}; calibration error ${pct(v.calibration.hit1.ece)}.</div>
  <div class="grid">
    <div class="panel"><h3>Net R by quality decile (validation)</h3><div id="opp_dec" class="chart" style="min-height:300px"></div></div>
    <div class="panel"><h3>Calibration: chance of +1R before −1R</h3><div id="opp_cal" class="chart" style="min-height:300px"></div></div>
  </div>
  <div class="grid">
    <div class="panel"><h3>Quality estimate: winners vs losers</h3><div id="opp_hist" class="chart" style="min-height:280px"></div></div>
    <div class="panel"><h3>Rejection statistics (poorest 30% turned down)</h3><dl class="kv">
      <dt>Rejected avg R</dt><dd class="${cls(v.bottom30.avg_r)}">${sgn(v.bottom30.avg_r)}</dd>
      <dt>Strong opportunities wrongly rejected</dt><dd>${pct(v.false_rejection_rate)} (chance: 30%)</dd>
      <dt>Strong opportunities kept in best 30%</dt><dd>${pct(v.recall_strong_top30)}</dd>
      <dt>+1R first in best 30%</dt><dd>${pct(v.precision_top_hit1)} vs ${pct(v.base_hit1)} all</dd>
      <dt>Setup vs execution spread</dt><dd>${sgn(v.setup_vs_execution.setup_spread)} / ${sgn(v.setup_vs_execution.execution_spread)} R</dd>
      <dt>Outcome shape guessed right</dt><dd>${pct((v.anatomy_prediction||{}).accuracy)} (baseline ${pct((v.anatomy_prediction||{}).majority_baseline)})</dd></dl></div>
  </div>
  <div class="panel"><h3>Failure and success anatomy (2008-21)</h3>${table(O.anatomy.slice(), [
    {label:"Anatomy",f:r=>`<b>${esc(r.id)}</b> ${esc(r.name)}`,html:1},{label:"Definition",k:"definition"},
    {label:"Share",num:1,f:r=>pct(r.share),sort:r=>r.share},{label:"Avg R",num:1,f:r=>sgn(r.avg_r),cls:r=>cls(r.avg_r)},
    {label:"In best 30%",num:1,f:r=>pct(r.share_top30)},{label:"In poorest 30%",num:1,f:r=>pct(r.share_bottom30)}])}</div>
  <div class="panel"><h3>Good/bad opportunity × won/lost</h3>${table(O.quadrants.slice(), [
    {label:"Group",k:"label"},{label:"n",num:1,k:"n"},{label:"Avg R",num:1,f:r=>sgn(r.avg_r),cls:r=>cls(r.avg_r)},
    {label:"Heat",num:1,f:r=>num(r.mae,2)},{label:"Best excursion",num:1,f:r=>num(r.mfe,2)},
    {label:"Main anatomy",f:r=>r.anatomy.slice(0,3).map(x=>esc(x.name)+" "+pct(x.share)).join(" · "),html:1}])}</div>
  <div class="panel"><h3>New ex-ante archetypes</h3>${table(O.archetypes.slice(), [
    {label:"Archetype",f:r=>`<b>${esc(r.id)}</b> ${esc(r.name)}`,html:1},{label:"Definition",k:"definition"},
    {label:"Δ R 2008-17",num:1,f:r=>sgn(r.discovery.delta_r)+" (n "+r.discovery.n+")",cls:r=>cls(r.discovery.delta_r)},
    {label:"Δ R 2018-21",num:1,f:r=>sgn(r.validation.delta_r)+" (n "+r.validation.n+")",cls:r=>cls(r.validation.delta_r)},{label:"Verdict",k:"verdict"}])}</div>
  <div class="panel"><h3>Conditions that reverse or only matter in context (replicated)</h3>
    <p class="note">${(F.context_flips||{}).cells||0} cells tested; about ${Math.round((F.context_flips||{}).expected_false_p05||0)} would pass p&lt;0.05 by luck.</p>
    ${flips.length?table(flips, [{label:"Condition",k:"name"},{label:"Context",f:r=>esc(r.context)+" = "+esc(r.value),html:1},{label:"Kind",k:"kind"},
      {label:"Δ here",num:1,f:r=>sgn(r.delta),cls:r=>cls(r.delta)},{label:"Δ overall",num:1,f:r=>sgn(r.overall_delta)},{label:"Δ validation",num:1,f:r=>sgn(r.valid_delta),cls:r=>cls(r.valid_delta)}]):'<p class="note">None replicated.</p>'}</div>
  ${((F.contrasts||{}).contrasts||[]).map(c=>`<div class="panel"><h3>${esc(c.title)}: ${c.replicated} rules held</h3>${table(c.leaves.slice(), [
    {label:"Rule",k:"rule"},{label:"2008-17",num:1,f:r=>pct(r.disc_rate)+" (n "+r.disc_n+")"},{label:"2018-21",num:1,f:r=>pct(r.valid_rate)+" (n "+r.valid_n+")"},
    {label:"Base",num:1,f:r=>pct(c.base_disc)+" / "+pct(c.base_valid)},{label:"Held",f:r=>r.replicated?'<span class="pill good">yes</span>':'',html:1}])}</div>`).join("")}
  <div class="panel"><h3>Discovered market states (k-means on the decision-time state)</h3>${table(states.slice(), [
    {label:"State",f:r=>esc(r.description),html:1},{label:"n",num:1,k:"disc_n"},
    {label:"Lift 2008-17",num:1,f:r=>sgn(r.disc_lift),cls:r=>cls(r.disc_lift)},{label:"Lift 2018-21",num:1,f:r=>sgn(r.valid_lift),cls:r=>cls(r.valid_lift)},
    {label:"Held",f:r=>r.replicated?'<span class="pill good">yes</span>':'',html:1}])}</div>
  <div class="panel"><h3>Long vs short by regime (validation)</h3>${table((v.regime_direction||[]).slice(), [
    {label:"Regime",k:"regime"},{label:"Side",f:r=>dirName(r.direction)},{label:"n",num:1,k:"n"},
    {label:"All",num:1,f:r=>sgn(r.all_avg_r),cls:r=>cls(r.all_avg_r)},{label:"Best 30%",num:1,f:r=>sgn(r.top_avg_r),cls:r=>cls(r.top_avg_r)},
    {label:"Poorest 30%",num:1,f:r=>sgn(r.bottom_avg_r),cls:r=>cls(r.bottom_avg_r)}])}</div>
  ${N.bot?`<div class="panel"><h3>The bot's signals by quality tier, and its near misses (2008-21)</h3>${table(N.bot.by_tier.slice(), [
    {label:"Tier",k:"tier"},{label:"n",num:1,k:"n"},{label:"Avg R",num:1,f:r=>sgn(r.avg_r),cls:r=>cls(r.avg_r)},{label:"Won",num:1,f:r=>pct(r.win)}])}
    ${table((N.near_misses||[]).slice(), [{label:"Filter switched off",k:"name"},{label:"Extra setups",num:1,k:"n"},
    {label:"Their avg R",num:1,f:r=>sgn(r.all.avg_r),cls:r=>cls(r.all.avg_r)},{label:"Bot avg R",num:1,f:r=>sgn(r.bot_avg_r)},
    {label:"Best-30% of them",num:1,f:r=>r.rescued_n+" at "+sgn(r.rescued_avg_r)},{label:"Verdict",k:"verdict"}])}<p class="note">${esc(N.note||"")}</p></div>`:""}
  <div class="panel"><h3>Forward test (model ${esc(K.model_id||"?")}, frozen ${esc(String((K.frozen||{}).frozen_at||"?"))})</h3>
    <p class="note">${K.predictions||0} predictions logged before their outcome, ${K.resolved||0} resolved. ${K.resolved?`Predicted +1R first ${pct(K.pred_hit1_mean)}, observed ${pct(K.obs_hit1_mean)}; unknown path patterns ${K.unknown_patterns}.`:""}</p>
    ${(K.recent||[]).length?table(K.recent.slice(), [{label:"Decision",f:r=>esc(r.decision_time.slice(0,16)),html:1},{label:"Setup",f:r=>nice(r.setup),sort:r=>r.setup},{label:"Side",f:r=>dirName(r.direction)},
      {label:"Tier",k:"tier"},{label:"Pred R",num:1,f:r=>sgn(r.pred.r)},{label:"Result",num:1,f:r=>sgn(r.outcome.r),cls:r=>cls(r.outcome.r)},{label:"Anatomy",f:r=>esc(r.outcome.anatomy_name),html:1}]):""}</div>
  <div class="panel"><h3>Examples, as they looked at the time (validation)</h3>${ex.map((x,i)=>`<details class="ex"><summary><b>${dirName(x.direction)} ${esc(x.setup)}</b> · ${esc(x.decision_time)} · ${esc(x.tier)} (decile ${x.decile})</summary>
    <p>Entry ${x.entry}, stop ${x.stop}, target ${x.target}.</p><ul>${x.reasons.map(r=>`<li>${esc(r)}</li>`).join("")}</ul>
    <p class="note">Snapshot: ${Object.entries(x.snapshot).map(([k,v])=>esc(k)+" "+esc(v)).join(" · ")}. Warning signs: ${esc([...x.flags,...x.archetypes].join(", ")||"none")}.</p>
    <p class="note">Earlier look-alikes: ${x.lookalikes.map(l=>esc(l.date.slice(0,10))+" "+esc(l.setup)+" "+sgn(l.r,2)+"R").join(" · ")||"none"}</p>
    <div id="opp_ex_${i}" class="chart" style="min-height:260px"></div>
    <details><summary>Reveal what happened</summary><p><b class="${cls(x.outcome.r)}">${sgn(x.outcome.r,2)}R</b> · ${esc(x.outcome.anatomy)} · best ${num(x.outcome.mfe,2)}R, worst ${num(x.outcome.mae,2)}R · ${esc(x.quadrant_label)}</p></details></details>`).join("")}</div>`;
}
function oppAfter() {
  const O = D.opportunity; if (!O || O.error) return;
  const v = O.evaluation.validation, dec = v.deciles;
  plot("opp_dec", [{type:"bar", name:"actual", x:dec.map(r=>r.decile), y:dec.map(r=>r.avg_r), marker:{color:dec.map(r=>r.avg_r>0?css("--pos"):css("--mid"))},
    customdata:dec.map(r=>[r.n,r.hit1]), hovertemplate:"decile %{x}: %{y:+.3f}R · n=%{customdata[0]} · +1R first %{customdata[1]:.0%}<extra></extra>"},
    {type:"scatter", mode:"lines+markers", name:"predicted", x:dec.map(r=>r.decile), y:dec.map(r=>r.pred_r), line:{color:css("--gold")}}],
    {xaxis:{title:"quality decile", dtick:1}, yaxis:{title:"avg net R"}});
  const c = v.calibration.hit1.curve;
  plot("opp_cal", [{type:"scatter", mode:"lines", x:[0.2,0.6], y:[0.2,0.6], line:{color:css("--mid"), dash:"dot"}, showlegend:false, hoverinfo:"skip"},
    {type:"scatter", mode:"lines+markers", x:c.map(r=>r.pred), y:c.map(r=>r.obs), line:{color:css("--pos")}, name:"observed",
     hovertemplate:"predicted %{x:.0%} · observed %{y:.0%}<extra></extra>"}], {xaxis:{title:"predicted", tickformat:".0%"}, yaxis:{title:"observed", tickformat:".0%"}});
  const h = O.quality_hist, mids = h.bins.slice(0,-1).map((b,i)=>(b+h.bins[i+1])/2);
  plot("opp_hist", [{type:"bar", name:"won", x:mids, y:h.won, marker:{color:css("--pos")}, opacity:0.75},
    {type:"bar", name:"lost", x:mids, y:h.lost, marker:{color:css("--neg")}, opacity:0.6}], {barmode:"overlay", xaxis:{title:"predicted net R"}});
  (D.opp_examples||[]).forEach((x,i) => {
    const b = x.bars_before;
    plot("opp_ex_"+i, [{type:"candlestick", x:b.map(r=>r[0]), open:b.map(r=>r[1]), high:b.map(r=>r[2]), low:b.map(r=>r[3]), close:b.map(r=>r[4]),
      increasing:{line:{color:css("--pos")}}, decreasing:{line:{color:css("--neg")}}, showlegend:false}],
      {xaxis:{rangeslider:{visible:false}, type:"category", showticklabels:false},
       shapes:[["entry",x.entry,css("--ink")],["stop",x.stop,css("--neg")],["target",x.target,css("--pos")]].map(([n,y,col])=>({type:"line",xref:"paper",x0:0,x1:1,y0:y,y1:y,line:{color:col,width:1,dash:"dot"}})),
       margin:{l:52,r:10,t:10,b:10}});
  });
}
/* ------------------------------------------------------------------ every traded market */
function mkRows() {
  const rows = [{key:"gold", name:"Gold", op:D.opportunity||{}, tk:D.tracking||{}}];
  Object.entries(D.markets||{}).forEach(([k,m]) => rows.push({key:k, name:m.name||k, op:m.opportunity||{}, tk:m.tracking||{}, cost:m.cost_note, splits:m.splits}));
  return rows.map(r => { const v = ((r.op.evaluation||{}).validation)||{}; return {...r, v, g:r.op.gate||{}}; });
}
function marketsView() {
  const rows = mkRows();
  if (rows.length < 2) return `<h2>Every market</h2><p class="lead">No other market has been run yet. <span class="mono">python -m aurum opportunity</span> builds them.</p>`;
  if (!R.mk || !rows.some(r=>r.key===R.mk && r.key!=="gold")) R.mk = rows[1].key;
  const m = rows.find(r=>r.key===R.mk), v = m.v, O = m.op;
  const chk = Object.entries(m.g.checks||{}).map(([k,x])=>`<span class="pill ${x?'good':'crit'}">${x?'✓':'✕'} ${esc(GATE_NAMES[k]||k)}</span>`).join(" ");
  const yr = sp => sp ? String(sp[0]).slice(0,4)+"–"+String(sp[1]).slice(0,4) : "?";
  const arch = (O.archetypes||[]).filter(a=>a.verdict && a.verdict!=="no measurable effect");
  return `<h2>Every market, each on its own model</h2>
  <p class="lead">Each traded market has its own candidates (the same setup archetypes on its own hourly chart), its own costs, its own years and its own quality model, trained only on that market. Nothing found on gold is carried over. Numbers are average net R a trade on each market's validation years.</p>
  <div class="panel">${table(rows.filter(r=>!r.op.error), [
    {label:"Market",f:r=>r.key==="gold"?"<b>Gold</b>":`<a href="#markets" data-mk="${r.key}">${esc(r.name)}</a>`,html:1,sort:r=>r.name},
    {label:"Gate",html:1,f:r=>`<span class="pill ${r.g.passed?'good':'warn'}">${r.g.passed?'passed':'not passed'}</span>`},
    {label:"Best 30%",num:1,f:r=>sgn((r.v.top30||{}).avg_r),cls:r=>cls((r.v.top30||{}).avg_r),sort:r=>(r.v.top30||{}).avg_r},
    {label:"All",num:1,f:r=>sgn((r.v.all||{}).avg_r),cls:r=>cls((r.v.all||{}).avg_r)},
    {label:"Poorest 30%",num:1,f:r=>sgn((r.v.bottom30||{}).avg_r),cls:r=>cls((r.v.bottom30||{}).avg_r)},
    {label:"Best vs rest t",num:1,f:r=>num(r.v.top_minus_rest_t,1),sort:r=>r.v.top_minus_rest_t},
    {label:"Rank agreement",num:1,f:r=>num(r.v.spearman_decile,2)},
    {label:"Candidates",num:1,f:r=>((r.op.universe||{}).candidates||0).toLocaleString(),sort:r=>(r.op.universe||{}).candidates},
    {label:"Forward",num:1,f:r=>(r.tk.predictions||0)+" / "+(r.tk.resolved||0)}])}
    <p class="note">Forward = predictions logged before their outcome / resolved. ${rows.filter(r=>r.op.error).map(r=>esc(r.name)+" failed: "+esc(r.op.error)).join(" · ")}</p></div>
  <div class="chips" role="group" aria-label="Market">${rows.filter(r=>r.key!=="gold").map(r=>`<button type="button" data-mk="${r.key}" aria-pressed="${r.key===R.mk}">${esc(r.name)}</button>`).join("")}</div>
  ${O.error?`<p class="lead">${esc(m.name)}: the last run failed (${esc(O.error)}).</p>`:`
  <div class="callout ${m.g.passed?'note':'warn'}"><b>${esc(m.name)}: gate ${m.g.passed?'passed':'not passed'}.</b> ${chk}<br>
    Discovery ${yr((m.splits||{}).discovery)}, validation ${yr((m.splits||{}).validation)}, holdout from ${String(((m.splits||{}).holdout||["?"])[0]).slice(0,4)} (${esc((O.holdout||{}).status||"sealed")}${(O.holdout||{}).verdict?", "+esc(O.holdout.verdict):""}). First walk-forward test year ${O.first_test_year||"?"}. Costs: ${esc(m.cost||"")}.</div>
  <div class="grid">
    <div class="panel"><h3>Net R by quality decile (validation)</h3><div id="mk_dec" class="chart" style="min-height:300px"></div></div>
    <div class="panel"><h3>How trades ended (design years)</h3>${table((O.anatomy||[]).slice().sort((a,b)=>b.share-a.share), [
      {label:"Anatomy",f:r=>`<b>${esc(r.id)}</b> ${esc(r.name)}`,html:1},{label:"Share",num:1,f:r=>pct(r.share),sort:r=>r.share},
      {label:"Avg R",num:1,f:r=>sgn(r.avg_r),cls:r=>cls(r.avg_r)},{label:"In best 30%",num:1,f:r=>pct(r.share_top30)}])}</div>
  </div>
  <div class="panel"><h3>Archetypes with a measurable effect on ${esc(m.name)}</h3>${arch.length?table(arch, [
    {label:"Archetype",f:r=>`<b>${esc(r.id)}</b> ${esc(r.name)}`,html:1},
    {label:"Δ R discovery",num:1,f:r=>sgn(r.discovery.delta_r)+" (n "+r.discovery.n+")",cls:r=>cls(r.discovery.delta_r)},
    {label:"Δ R validation",num:1,f:r=>sgn(r.validation.delta_r)+" (n "+r.validation.n+")",cls:r=>cls(r.validation.delta_r)},{label:"Verdict",k:"verdict"}]):'<p class="note">None.</p>'}</div>
  <div class="panel"><h3>Forward test</h3><p class="note">${m.tk.predictions||0} predictions logged before their outcome, ${m.tk.resolved||0} resolved${m.tk.resolved?`; predicted +1R first ${pct(m.tk.pred_hit1_mean)}, observed ${pct(m.tk.obs_hit1_mean)}`:""}.</p></div>`}`;
}
function marketsAfter() {
  // switching market re-renders in place, keeping the scroll position
  document.querySelectorAll("[data-mk]").forEach(b => b.onclick = e => { e.preventDefault(); R.mk = b.dataset.mk;
    $("#main").innerHTML = `<section>${marketsView()}</section>`; marketsAfter(); });
  const m = mkRows().find(r=>r.key===R.mk); if (!m || m.op.error) return;
  const dec = m.v.deciles||[]; if (!dec.length) return;
  plot("mk_dec", [{type:"bar", name:"actual", x:dec.map(r=>r.decile), y:dec.map(r=>r.avg_r), marker:{color:dec.map(r=>r.avg_r>0?css("--pos"):css("--mid"))},
    customdata:dec.map(r=>[r.n,r.hit1]), hovertemplate:"decile %{x}: %{y:+.3f}R · n=%{customdata[0]} · +1R first %{customdata[1]:.0%}<extra></extra>"},
    {type:"scatter", mode:"lines+markers", name:"predicted", x:dec.map(r=>r.decile), y:dec.map(r=>r.pred_r), line:{color:css("--gold")}}],
    {xaxis:{title:"quality decile", dtick:1}, yaxis:{title:"avg net R"}});
}
/* ------------------------------------------------------------------ SMC / ICT */
function smcView() {
  const S = Object.entries(D.smc||{}).filter(([k,v]) => v && !v.error);
  if (!S.length) return `<h2>Smart-money concepts, tested</h2><p class="lead">Not run yet. It runs with the weekly cycle, or <span class="mono">python -m aurum smc</span>.</p>`;
  const MN = {gold:"Gold", ...Object.fromEntries(Object.entries(D.markets||{}).map(([k,m])=>[k,m.name||k]))};
  if (!R.smcm || !S.some(([k])=>k===R.smcm)) R.smcm = S[0][0];
  const v = (D.smc||{})[R.smcm], conds = v.conditions||[], sets = v.setups||[], mo = v.model||{};
  const fam = r => r.family==="all" ? "all" : r.family.replace("_"," ");
  const pillV = x => `<span class="pill ${/helps|passed val/.test(x)?'good':/hurts/.test(x)?'crit':'muted'}">${esc(x)}</span>`;
  const shown = conds.filter(c => c.verdict!=="no measurable effect");
  return `<h2>Smart-money concepts, tested</h2>
  <p class="lead">Order blocks, fair value gaps, breaks of structure and changes of character, liquidity sweeps, premium and discount, OTE, kill zones, silver bullet, Judas swing and power of three, each written as an exact rule that uses only closed bars, then tested on each market's own data like every other idea: discovery years, validation years, a holdout opened once, every variant counted as a trial. Each concept is read on the hourly chart and, where 15-minute history exists, on the 15-minute chart too (entries simulated on 15-minute bars).</p>
  <div class="panel">${table(S.map(([k,x])=>({k, name:MN[k]||k, x})), [
    {label:"Market",f:r=>`<a href="#smc" data-smc="${r.k}">${esc(r.name)}</a>`,html:1,sort:r=>r.name},
    {label:"Conditions that help",num:1,f:r=>(r.x.conditions||[]).filter(c=>c.verdict==="helps (replicated)").length},
    {label:"Conditions that hurt",num:1,f:r=>(r.x.conditions||[]).filter(c=>c.verdict==="hurts (replicated)").length},
    {label:"Setups passing validation",num:1,f:r=>(r.x.setups||[]).filter(x=>x.verdict==="passed validation").length+" of "+(r.x.setups||[]).length},
    {label:"Fades passing validation",num:1,f:r=>(r.x.fades||[]).filter(x=>x.verdict==="passed validation").length+" of "+(r.x.fades||[]).length},
    {label:"Repairs passing validation",num:1,f:r=>{const P=r.x.repairs||{}, all=[...(P.confirmed||[]),...(P.remedies||[]),...(P.inside||[])]; return all.filter(x=>x.verdict==="passed validation").length+" of "+all.length;}},
    {label:"Quality model with SMC",num:1,f:r=>sgn((r.x.model||{}).gain_validation,3)+"R",cls:r=>cls((r.x.model||{}).gain_validation)},
    {label:"Trials",num:1,k:"n",f:r=>r.x.n_trials}])}</div>
  <div class="chips" role="group" aria-label="Market">${S.map(([k])=>`<button type="button" data-smc="${k}" aria-pressed="${k===R.smcm}">${esc(MN[k]||k)}</button>`).join("")}</div>
  <div class="callout ${mo.adopt?'note':'warn'}"><b>${esc(MN[R.smcm]||R.smcm)}: adding the SMC features to the quality model ${mo.adopt?'improved it':'did not improve it'}.</b>
    Best 30% vs rest on validation ${sgn(((mo.without||{}).validation||{}).top_minus_rest,3)}R without, ${sgn(((mo.with||{}).validation||{}).top_minus_rest,3)}R with (needs +0.020R and agreement in the discovery years).</div>
  <div class="panel"><h3>Conditions with a measurable effect on net R (on vs off, existing candidates)</h3>${shown.length?table(shown, [
    {label:"Condition",k:"name"},{label:"Chart",f:r=>r.timeframe||"H1"},{label:"Family",f:fam},
    {label:"Share on",num:1,f:r=>pct(r.discovery.share)},
    {label:"Δ R discovery",num:1,f:r=>sgn(r.discovery.delta_r)+" (n "+r.discovery.n+")",cls:r=>cls(r.discovery.delta_r),sort:r=>r.discovery.delta_r},
    {label:"Δ R validation",num:1,f:r=>sgn(r.validation.delta_r)+" (t "+num(r.validation.t,1)+")",cls:r=>cls(r.validation.delta_r),sort:r=>r.validation.delta_r},
    {label:"Verdict",html:1,f:r=>pillV(r.verdict)}]):'<p class="note">No condition had a measurable effect in the discovery years.</p>'}
    <p class="note">${conds.length} condition × family cells tested; at p &lt; 0.05 about ${Math.round(conds.length*0.05)} would pass discovery by luck, which is why only replicated ones count.</p></div>
  <div class="panel"><h3>SMC setups as stand-alone trades (net R a trade)</h3>${table(sets.slice(), [
    {label:"Setup",f:r=>esc(r.setup.replace(/_/g," ")),html:1,sort:r=>r.setup},{label:"Chart",f:r=>r.timeframe||"H1"},{label:"Side",f:r=>dirName(r.direction)},
    {label:"Claim",k:"claim"},
    {label:"Discovery",num:1,f:r=>sgn(r.discovery.avg_r)+" (n "+r.discovery.n+")",cls:r=>cls(r.discovery.avg_r),sort:r=>r.discovery.avg_r},
    {label:"Validation",num:1,f:r=>sgn(r.validation.avg_r)+" (n "+r.validation.n+")",cls:r=>cls(r.validation.avg_r),sort:r=>r.validation.avg_r},
    {label:"Holdout",f:r=>esc(r.holdout_status)},{label:"Verdict",html:1,f:r=>pillV(r.verdict)}])}</div>
  <div class="panel"><h3>Trading the other way where a condition hurt</h3>
    <p class="note">A condition that hurts makes trades lose more, not turn into winners when reversed: the reversed trade pays costs too and has its own stop. Each condition that hurt in the discovery years was traded the other way as a full trade (structural stop, 2R target, costs) and judged like a setup.</p>
    ${(v.fades||[]).length?table(v.fades.slice(), [
    {label:"Faded condition",k:"name"},{label:"Chart",k:"timeframe"},{label:"Family",f:fam},
    {label:"Discovery",num:1,f:r=>sgn(r.discovery.avg_r)+" (n "+r.discovery.n+")",cls:r=>cls(r.discovery.avg_r),sort:r=>r.discovery.avg_r},
    {label:"Validation",num:1,f:r=>sgn(r.validation.avg_r)+" (n "+r.validation.n+")",cls:r=>cls(r.validation.avg_r),sort:r=>r.validation.avg_r},
    {label:"Holdout",f:r=>esc(r.holdout_status)},{label:"Verdict",html:1,f:r=>pillV(r.verdict)}]):'<p class="note">No condition hurt clearly enough in the discovery years to fade.</p>'}</div>
  ${repairPanel(v.repairs||{}, fam)}`;
}
function repairPanel(P, fam) {
  const cols = [{label:"Discovery",num:1,f:r=>sgn(r.discovery.avg_r)+" (n "+r.discovery.n+")",cls:r=>cls(r.discovery.avg_r),sort:r=>r.discovery.avg_r},
    {label:"Validation",num:1,f:r=>sgn(r.validation.avg_r)+" (n "+r.validation.n+")",cls:r=>cls(r.validation.avg_r),sort:r=>r.validation.avg_r},
    {label:"Holdout",f:r=>esc(r.holdout_status)},
    {label:"Verdict",html:1,f:r=>`<span class="pill ${/passed val/.test(r.verdict)?'good':/passed disc/.test(r.verdict)?'warn':'muted'}">${esc(r.verdict)}</span>`}];
  const top = (rows) => rows.slice().sort((a,b)=>(b.discovery.avg_r??-9)-(a.discovery.avg_r??-9)).slice(0,12);
  const C = P.confirmed||[], E = P.remedies||[], I = P.inside||[];
  if (!C.length && !E.length && !I.length) return "";
  const pass = [...C,...E,...I].filter(r=>r.verdict==="passed validation").length;
  return `<div class="panel"><h3>Repairs: can a condition that hurts be made to work?</h3>
    <p class="note">Three ways to repair it, each chosen on the discovery years and checked once on validation: require a confirming condition (the ICT idea that discount or a gap only counts after structure turns), execute the same trade differently (best of 160 entry, stop and exit fixes, every one counted as a trial), or find the sub-group of winners inside the bucket. ${pass} of ${C.length+E.length+I.length} repairs passed validation. Strong discovery numbers that collapse on validation are what over-fitting looks like.</p>
    ${C.length?`<h3 style="margin-top:16px">With a confirming condition</h3>${table(top(C), [{label:"Condition",k:"name"},{label:"Chart",k:"timeframe"},{label:"Family",f:fam},{label:"Only when",k:"confirm"},...cols])}`:""}
    ${E.length?`<h3 style="margin-top:16px">Same trade, different execution</h3>${table(top(E), [{label:"Condition",k:"name"},{label:"Chart",k:"timeframe"},{label:"Family",f:fam},{label:"Best fix (chosen on discovery)",k:"remedy_text"},{label:"As taken",num:1,f:r=>sgn(r.as_taken_disc),cls:r=>cls(r.as_taken_disc)},...cols])}`:""}
    ${I.length?`<h3 style="margin-top:16px">Winners inside the bucket</h3>${table(top(I), [{label:"Condition",k:"name"},{label:"Chart",k:"timeframe"},{label:"Sub-group",f:r=>esc(r.rule),html:1},...cols])}`:""}</div>`;
}
function smcAfter() {
  document.querySelectorAll("[data-smc]").forEach(b => b.onclick = e => { e.preventDefault(); R.smcm = b.dataset.smc;
    $("#main").innerHTML = `<section>${smcView()}</section>`; smcAfter(); });
}
/* ------------------------------------------------------------------ the language */
function lexView() {
  const C = D.lexicon_all||[], LM = D.lexicon||{};
  if (!C.length) return `<h2>The language</h2><p class="lead">Not built yet. <span class="mono">python -m aurum lexicon</span> builds it.</p>`;
  const mk = Object.keys(LM).filter(k=>LM[k] && !LM[k].error);
  const MN = {gold:"Gold", ...Object.fromEntries(Object.entries(D.markets||{}).map(([k,m])=>[k,m.name||k]))};
  if (!R.lexm || !mk.includes(R.lexm)) R.lexm = "gold";
  const L = LM[R.lexm], slots = L.slots;
  const gcls = g => g==="proven"?"good":g==="likely"?"warn":g==="refuted"?"crit":"muted";
  const stat = st => `<span class="pill ${/virtue/.test(st)?'good':/fault/.test(st)?'crit':/mixed/.test(st)?'warn':'muted'}">${esc(st)}</span>`;
  const pv = (L.phrases||[]).filter(x=>x.grade==="proven").sort((a,b)=>(b.validation.delta||0)-(a.validation.delta||0));
  return `<h2>The language</h2>
  <p class="lead">Every trade is read before entry as five words, one per slot: <b>Tide</b> (is the higher-timeframe current with it?), <b>Pulse</b> (what is the force right now?), <b>Ground</b> (how much room, how stretched?), <b>Clock</b> (when?) and <b>Hand</b> (how is it executed?). Each word is a fixed rule on what was known at the decision bar, the same on every market. Its meaning comes from the data: what trades carrying it earned, how they usually died, and whether that held on later years. Names are placeholders.</p>
  <div class="panel"><h3>Every word, across markets</h3>${table(C.slice(), [
    {label:"Slot",f:r=>esc(slots[r.slot].name)},{label:"Word",f:r=>`<b>${esc(r.word)}</b>`,html:1},{label:"Means",k:"definition"},
    ...mk.map(k=>({label:MN[k]||k, num:1, html:1, f:r=>{const x=r.markets[k]; if(!x) return "–"; return `<span class="${cls(x.delta)}">${sgn(x.delta)}</span> <span class="pill ${gcls(x.grade)}">${esc(x.grade[0])}</span>`;}})),
    {label:"Verdict",html:1,f:r=>stat(r.status),sort:r=>r.status}])}
    <p class="note">Numbers are the validation-years difference in net R a trade between trades with and without the word. p = proven, l = likely, r = refuted, u = unproven.</p></div>
  <div class="chips" role="group" aria-label="Market">${mk.map(k=>`<button type="button" data-lexm="${k}" aria-pressed="${k===R.lexm}">${esc(MN[k]||k)}</button>`).join("")}</div>
  <div class="panel"><h3>${esc(MN[R.lexm]||R.lexm)}: each word's meaning</h3>${table((L.words||[]).slice(), [
    {label:"Slot",f:r=>esc(slots[r.slot].name)},{label:"Word",f:r=>`<b>${esc(r.word)}</b>`,html:1},
    {label:"Share",num:1,f:r=>pct(r.discovery.share)},
    {label:"Δ R discovery",num:1,f:r=>sgn(r.discovery.delta),cls:r=>cls(r.discovery.delta),sort:r=>r.discovery.delta},
    {label:"Δ R validation",num:1,f:r=>sgn(r.validation.delta)+" (t "+num(r.validation.t,1)+")",cls:r=>cls(r.validation.delta),sort:r=>r.validation.delta},
    {label:"+1R first",num:1,f:r=>pct(r.discovery.hit1)},
    {label:"Usually dies",f:r=>{const d=(r.deaths||[]).slice().sort((a,b)=>(b.lift||0)-(a.lift||0))[0]; return d?esc(d.death)+" ("+num(d.lift,2)+"×)":"–";},html:1},
    {label:"Grade",html:1,f:r=>`<span class="pill ${gcls(r.grade)}">${esc(r.grade)}</span>`}])}</div>
  <div class="panel"><h3>Proven two-word phrases</h3>${pv.length?table(pv, [{label:"Phrase",k:"text"},
    {label:"Discovery",num:1,f:r=>sgn(r.discovery.avg_r)+" (n "+r.discovery.n+")",cls:r=>cls(r.discovery.avg_r)},
    {label:"Validation",num:1,f:r=>sgn(r.validation.avg_r)+" (n "+r.validation.n+")",cls:r=>cls(r.validation.avg_r),sort:r=>r.validation.avg_r},
    {label:"Δ vs rest",num:1,f:r=>sgn(r.validation.delta),cls:r=>cls(r.validation.delta),sort:r=>r.validation.delta}]):'<p class="note">None proven on this market.</p>'}
    <p class="note">${(L.phrases||[]).length} phrases with at least 150 discovery trades were tested; each counts as a trial. Full five-word sentences are too specific to judge (${L.n_sentences_seen} distinct sentences), so meaning is read from words and phrases.</p></div>`;
}
function lexAfter() {
  document.querySelectorAll("[data-lexm]").forEach(b => b.onclick = e => { e.preventDefault(); R.lexm = b.dataset.lexm;
    $("#main").innerHTML = `<section>${lexView()}</section>`; lexAfter(); });
}
/* ------------------------------------------------------------------ tabs */
const GROUPS = [
  ["overview","Overview",["overview"]], ["opportunity","Opportunities",["opportunity","markets"]],
  ["research","Research",["lexicon","smc","setups","mistakes","atlas","counterfactuals","lookalikes","events","behaviour"]],
  ["hypotheses","Hypotheses",["discoveries","experiments"]], ["bot","The bot",["bot"]], ["inspector","Trades",["inspector"]]];
const SUB = {lexicon:"The language", smc:"SMC / ICT", opportunity:"Gold", markets:"Every market", setups:"Setups", mistakes:"Mistakes", atlas:"Fixes", counterfactuals:"What-ifs", lookalikes:"Look-alikes",
  events:"After the signal", behaviour:"How gold moves", discoveries:"Hypotheses", experiments:"Ledger"};
const R = {};

function hero() {
  const O = D.opportunity; if (!O || O.error || !O.curve) return "";
  const v = O.evaluation.validation, g = O.gate;
  const P = [["2011-17","2011-17"],["2018-21","2018-21"],["all","All years"]];
  return `<div class="hero">
    <div class="label">Opportunity quality: best 30% vs the rest</div>
    <div class="big ${cls(v.top_minus_rest)}">${sgn(v.top_minus_rest,2)}R</div>
    <div class="delta"><span>per trade after costs · validation 2018-21 · t ${num(v.top_minus_rest_t,1)}</span></div>
    <div id="hero_chart" class="chart" style="min-height:380px" aria-label="Cumulative net R of the best and poorest 30% of opportunities"></div>
    <div class="legend"><span><i style="background:var(--accent)"></i>Best 30% by quality estimate</span><span><i style="background:var(--neg)"></i>Poorest 30%</span><span>Cumulative net R, estimates made before each year</span></div>
    <div class="chips" role="group" aria-label="Period">${P.map(([k,l])=>`<button type="button" data-p="${k}" aria-pressed="${k==="all"}">${l}</button>`).join("")}</div>
  </div>`;
}
const pill = (t, c) => `<span class="pill ${c}">${esc(t)}</span>`;
function heroAfter(period) {
  const C = (D.opportunity||{}).curve; if (!C) return;
  const rng = {"2011-17":[2011,2017], "2018-21":[2018,2021], "all":[0,9999]}[period||"all"];
  const keep = C.t.map((t,i)=>i).filter(i => { const y = +C.t[i].slice(0,4); return y>=rng[0] && y<=rng[1]; });
  if (!keep.length) return;
  const base = k => C[k][keep[0]-1] ?? 0;
  const ser = k => keep.map(i => +(C[k][i] - base(k)).toFixed(2));
  const x = keep.map(i => C.t[i]);
  plot("hero_chart", [
    {type:"scatter", mode:"lines", name:"Best 30%", x, y:ser("top"), line:{color:css("--accent"), width:2.2, shape:"spline", smoothing:0.4}, hovertemplate:"%{x}: %{y:+.1f}R<extra>Best 30%</extra>"},
    {type:"scatter", mode:"lines", name:"Poorest 30%", x, y:ser("bottom"), line:{color:css("--neg"), width:2.2, shape:"spline", smoothing:0.4}, hovertemplate:"%{x}: %{y:+.1f}R<extra>Poorest 30%</extra>"},
  ], {showlegend:false, hovermode:"x unified", margin:{l:8,r:8,t:8,b:8},
      xaxis:{visible:false}, yaxis:{visible:false, zeroline:true}});
  document.querySelectorAll(".chips button").forEach(b => {
    b.setAttribute("aria-pressed", String(b.dataset.p === (period||"all")));
    b.onclick = () => heroAfter(b.dataset.p);
  });
}
function rail() {
  const O = D.opportunity || {}, K = D.tracking || {}, ex = D.experiments || {}, audit = D.audit;
  const g = O.gate || {}, v = ((O.evaluation||{}).validation)||{};
  const rows = [
    ["Quality gate", g.passed ? pill("Passed","good") : pill("Not passed","crit"), "pre-registered, 6 checks"],
    ["Holdout 2022-26", ({sealed:"Sealed", opened_now:"Opened", already_opened:"Opened"})[(O.holdout||{}).status] || "Sealed", "opened at most once"],
    ["Forward test", `${K.resolved||0} / ${K.predictions||0}`, "resolved / predicted"],
    ["Rank agreement", num(v.spearman_decile,2), "decile vs result, 2018-21"],
    ["Calibration error", pct((v.calibration||{hit1:{}}).hit1.ece), "+1R-first probability"],
    ["Strong trades rejected", pct(v.false_rejection_rate), "chance would be 30%"],
    ["Candidates scored", ((O.universe||{}).scored||0).toLocaleString(), `${(O.universe||{}).setups||0} setups, both sides`],
    ["Trials counted", (ex.n_trials_total||0).toLocaleString(), "multiple-testing denominator"],
    ["Look-ahead audit", audit ? (audit.feature_mismatches + audit.mismatches === 0 ? "Clean" : "Leak") : "Not run", audit ? `${(audit.feature_checks||0).toLocaleString()} checks` : ""],
  ];
  return `<aside class="rail" aria-label="Status"><h3>Status</h3>${rows.map(([l,val,sub])=>
    `<div class="rrow"><div><div class="rl">${l}</div><div class="rs">${sub}</div></div><div class="rv">${val}</div></div>`).join("")}</aside>`;
}
function overview() {
  const ml = D.ml;
  return `<div class="split">${hero()}${rail()}</div>
  <div class="block"><h2>What the research says</h2>
    <p class="lead">Every figure is after spread and slippage, in R (multiples of the risk taken). The lab is built to disprove ideas; most fail, and every failure stays in the ledger.</p>
    <div id="headlines"></div></div>
  <div class="grid">
    <div class="panel"><h3>Earlier model: top 20% vs all trades, by year</h3><div id="ml_chart" class="chart"></div>
      <p class="note">Area under the curve ${Object.entries(ml.auc||{}).map(([k,v])=>k+" "+num(v,3)).join(" · ")}. Each year is scored by a model trained only on earlier years.</p></div>
    <div class="panel"><h3>Selected trades under each exit</h3>${mlExits()}<p class="note">Holdout hidden on purpose: choosing an exit from it would spend it.</p></div>
  </div>
  <p class="note">Data: ${Object.entries(D.splits).map(([k,v])=>`${k} ${v[0].slice(0,4)}–${v[1].slice(0,4)}`).join(" · ")}. ${D.data.h1_bars.toLocaleString()} hourly bars, ${D.data.h1_from.slice(0,10)} to ${D.data.h1_to.slice(0,10)}.</p>`;
}
function overviewAfter() {
  heroAfter("all");
  const py = D.ml.per_year || [];
  plot("ml_chart", [
    {type:"bar", name:"All trades", x:py.map(r=>r.year), y:py.map(r=>r.all_avg_r), marker:{color:css("--mid")}},
    {type:"bar", name:"Model top 20%", x:py.map(r=>r.year), y:py.map(r=>r.sel_avg_r), marker:{color:css("--gold")}},
  ], {barmode:"group", yaxis:{title:"avg R / trade", gridcolor:css("--line"), zerolinecolor:css("--muted")}});
  $("#headlines").innerHTML = headlines();
}
function mlExits() {
  const e = D.ml.selected_by_exit || {}; const sp = ["discovery","validation","holdout"].filter(k=>e[k]);
  if (!sp.length) return "";
  const vs = Object.keys(D.variants).filter(v => e[sp[0]][v] !== undefined && v !== "skip");
  return table(vs.map(v => ({v, ...Object.fromEntries(sp.map(k=>[k, e[k][v]]))})),
    [{label:"Exit",k:"v"}, ...sp.map(k => ({label:k, num:1, f:r=>sgn(r[k]), cls:r=>cls(r[k]), sort:r=>r[k]}))]);
}
function headlines() {
  const h = [];
  const conv = D.conventional || [];
  const anyGross = conv.filter(c => c.oos_gross_t > 2).length;
  h.push(`<b>${conv.length - anyGross} of ${conv.length}</b> textbook setups show no out-of-sample edge even <i>before</i> costs. After costs, the best is ${sgn(Math.max(...conv.map(c=>c.net_validation||-9)),2)}R per trade in validation.`);
  const tx = D.taxonomy || [];
  const contra = tx.filter(t => (t.verdict||"").startsWith("CONTRA") && t.replicated).map(t=>t.name);
  const conf = tx.filter(t => (t.verdict||"").startsWith("confirmed") && t.replicated).map(t=>t.name);
  if (contra.length) h.push(`"Mistakes" that <b>replicated as advantages</b>: ${contra.map(esc).join("; ")}.`);
  if (conf.length) h.push(`Mistakes <b>confirmed</b> in discovery and later data: ${conf.map(esc).join("; ")}.`);
  const ob = D.oaxaca; if (ob) h.push(`Shorts trail longs by ${sgn(ob.total_gap,3)}R per trade; only ${sgn(ob.composition_effect,3)}R of that is the regime mix — the rest happens within the same regimes.`);
  const sel = D.ml.oos_selected||{}, all = D.ml.oos_all||{};
  if (sel.validation) h.push(`The walk-forward model lifts validation expectancy from ${sgn(all.validation.avg_r,3)}R to ${sgn(sel.validation.avg_r,3)}R: a real but small signal that barely clears costs.`);
  const rc = D.reality_check; if (rc && rc.n_hypotheses) h.push(`White's Reality Check over ${rc.n_hypotheses} hypotheses: the best one (<span class="mono">${esc(rc.best)}</span>) has studentised p = ${num(rc.p_studentised,3)}; <b>${(rc.rw_survivors||[]).length}</b> survive family-wise correction.`);
  const hs = D.hindsight_best_alt||{}; const top = Object.entries(hs)[0];
  if (top) h.push(`In hindsight, "${esc(top[0])}" would have rescued ${pct(top[1])} of losers — yet as a rule it adds nothing. Hindsight fixes are not edges.`);
  return `<ol class="findings">${h.map(x=>`<li><span>${x}</span></li>`).join("")}</ol>`;
}

function setups() {
  return `<h2>How each setup performed</h2>
  <p class="lead">Each setup is a conventional chart idea, reconstructed bar by bar and executed with a structural stop, a 2R target and a 48h time stop. Gross = before costs.</p>
  <div class="row"><label for="sp_split">Split</label><select id="sp_split">${["discovery","validation","archive"].map(s=>`<option>${s}</option>`).join("")}</select><span class="note">Holdout (2022-01 → 2026-11-23) is sealed: it is shown only for hypotheses that passed validation.</span></div>
  <div class="panel" id="sp_tbl"></div>
  <div class="grid">
    <div class="panel"><h3>Cumulative R by setup</h3><div class="row"><select id="eq_sel"></select></div><div id="eq_chart" class="chart"></div></div>
    <div class="panel"><h3>R-multiple distribution</h3><div class="row"><select id="dist_sel"></select></div><div id="dist_chart" class="chart"></div></div>
  </div>
  <div class="panel"><h3>Conventional claims scoreboard</h3>${table(D.conventional.slice(), [
    {label:"Setup",f:r=>nice(r.setup),sort:r=>r.setup},{label:"Claim",k:"claim"},
    {label:"Gross disc",num:1,f:r=>sgn(r.gross_discovery),cls:r=>cls(r.gross_discovery)},
    {label:"Gross valid",num:1,f:r=>sgn(r.gross_validation),cls:r=>cls(r.gross_validation)},
    {label:"Net valid",num:1,f:r=>sgn(r.net_validation),cls:r=>cls(r.net_validation)},
    {label:"Valid gross t",num:1,f:r=>num(r.oos_gross_t,2)},{label:"Verdict",html:1,f:r=>verdictPill(r.verdict)}])}</div>`;
}
function setupsAfter() {
  const draw = () => {
    const sp = $("#sp_split").value;
    const rows = D.setup_perf.filter(r => r.split === sp);
    $("#sp_tbl").innerHTML = table(rows, [
      {label:"Setup",f:r=>nice(r.setup),sort:r=>r.setup},{label:"Side",f:r=>dirName(r.direction)},{label:"n",num:1,k:"n"},
      {label:"Win",num:1,f:r=>pct(r.win)},{label:"Gross R",num:1,f:r=>sgn(r.gross),cls:r=>cls(r.gross)},
      {label:"Cost R",num:1,f:r=>num(r.cost)},{label:"Net R (EV)",num:1,f:r=>sgn(r.avg_r),cls:r=>cls(r.avg_r),sort:r=>r.avg_r},
      {label:"PF",num:1,f:r=>num(r.pf,2)},{label:"Max DD R",num:1,f:r=>num(r.max_dd,1)},{label:"t",num:1,f:r=>num(r.t,2)}]);
  };
  $("#sp_split").onchange = draw; draw();
  const keys = Object.keys(D.dist.equity);
  $("#eq_sel").innerHTML = [...new Set(keys.map(k=>k.split("|")[0]))].map(s=>`<option>${s}</option>`).join("");
  const eq = () => { const s = $("#eq_sel").value;
    plot("eq_chart", [1,-1].map(d => { const e = D.dist.equity[s+"|"+d]; return e ? {type:"scatter",mode:"lines",name:dirName(d),x:e.t,y:e.r,line:{width:2,color:css(d>0?"--long":"--short")}} : null; }).filter(Boolean),
      {yaxis:{title:"cumulative R", gridcolor:css("--line"), zerolinecolor:css("--muted")}}); };
  $("#eq_sel").onchange = eq; eq();
  $("#dist_sel").innerHTML = ["ALL", ...Object.keys(D.dist).filter(k=>!["bins","equity","ALL"].includes(k))].map(s=>`<option>${s}</option>`).join("");
  const ds = () => { const s = $("#dist_sel").value, b = D.dist.bins, c = D.dist[s];
    const x = c.map((_,i)=> (b[i]+b[i+1])/2);
    plot("dist_chart", [{type:"bar", x, y:c, marker:{color:x.map(v=>v>0?css("--pos"):css("--neg"))}, hovertemplate:"R≈%{x:.2f}: %{y} trades<extra></extra>"}],
      {bargap:0.08, xaxis:{title:"R (clipped −2…4)", gridcolor:css("--line")}, yaxis:{title:"trades", gridcolor:css("--line")}}); };
  $("#dist_sel").onchange = ds; ds();
}

function mistakes() {
  const tx = D.taxonomy;
  return `<h2>Which mistakes really cost money</h2>
  <p class="lead">${tx.length} categories. <b>Ex-ante</b> mistakes are visible before entry and are tested: a "mistake" that does not lower expectancy is folklore, and one where flagged trades do better is contradicted. <b>Ex-post</b> categories diagnose what went wrong and cannot be used as filters.</p>
  <div class="row"><label for="tx_phase">Phase</label><select id="tx_phase"><option value="">all</option><option>ex_ante</option><option>ex_post</option><option>execution</option></select></div>
  <div class="panel" id="tx_tbl"></div>
  <div class="grid">
    <div class="panel"><h3>Losing trades: share flagged, by setup × category</h3><div id="tx_heat" class="chart" style="min-height:520px"></div></div>
    <div class="panel"><h3>Failed setups by hour (UTC) × weekday: average R</h3><div id="hd_heat" class="chart" style="min-height:360px"></div>
      <p class="note">All setups, discovery and validation. Red = worse than zero after costs.</p></div>
  </div>`;
}
function mistakesAfter() {
  const draw = () => {
    const ph = $("#tx_phase").value;
    const rows = D.taxonomy.filter(r => !ph || r.phase === ph);
    $("#tx_tbl").innerHTML = table(rows, [
      {label:"ID",k:"id"},{label:"Category",f:r=>`<b>${esc(r.name)}</b><br><span class="note">${esc(r.definition)}</span>`,html:1},
      {label:"Family",k:"family"},{label:"Phase",k:"phase"},{label:"n",num:1,k:"n_flagged"},
      {label:"% losers",num:1,f:r=>pct(r.freq_losers)},{label:"% winners",num:1,f:r=>pct(r.freq_winners)},
      {label:"ΔR disc",num:1,f:r=>sgn(r.delta_r),cls:r=>cls(r.delta_r),sort:r=>r.delta_r},
      {label:"q",num:1,f:r=>num(r.q_value,3)},{label:"Verdict (disc)",html:1,f:r=>verdictPill(r.verdict)},
      {label:"ΔR valid",num:1,f:r=>sgn(r.delta_r_oos),cls:r=>cls(r.delta_r_oos)},{label:"Verdict (valid)",html:1,f:r=>verdictPill(r.verdict_oos)}]);
  };
  $("#tx_phase").onchange = draw; draw();
  const mb = D.mistake_by_setup; const ids = D.mistake_defs.map(m=>m.id);
  plot("tx_heat", [{type:"heatmap", x:ids, y:mb.map(r=>r.setup), z:mb.map(r=>ids.map(i=>r[i])),
      colorscale:[[0,css("--panel")],[1,css("--neg")]], hovertemplate:"%{y} · %{x}: %{z:.0%} of losers<extra></extra>", colorbar:{tickformat:".0%"}}],
      {margin:{l:130,r:10,t:10,b:40}, xaxis:{tickangle:-60, tickfont:{size:9,color:css("--muted")}}});
  const hd = D.heat_hour_dow; const days = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"];
  const z = [0,1,2,3,4,6].map(d => Array.from({length:24},(_,h)=>{ const r = hd.find(x=>x.dow===d && x.hour===h); return r && r.size>=30 ? r.mean : null; }));
  plot("hd_heat", [{type:"heatmap", x:[...Array(24).keys()], y:[0,1,2,3,4,6].map(d=>days[d]), z, zmid:0,
      colorscale:[[0,css("--neg")],[0.5,css("--panel")],[1,css("--pos")]], hovertemplate:"%{y} %{x}:00 · avg %{z:.3f}R<extra></extra>"}],
      {margin:{l:44,r:10,t:10,b:36}, xaxis:{title:"hour UTC", dtick:2}});
}

function atlasView() {
  const A = D.atlas; if (!A) return "<h2>Fixes for each mistake</h2><p class='lead'>Not built yet.</p>";
  const nm = id => id.split("+").map(x => A.mistake_names[x] || x).join(" + ");
  return `<h2>Fixes for each mistake</h2>
  <p class="lead">Every ex-ante mistake, alone, in every pair and in every triple with ≥40 discovery trades, crossed with ${A.n_remedies} remedies (5 entry × 4 stop × 8 exit fixes, plus skip and opposite), per side and per setup. "Improves" = paired change versus the trade as taken; "profitable" = expectancy of the remedied trades after costs. Discovery only; replication is measured on validation with nothing re-fitted. The holdout is never read here.</p>
  <div class="kpis">
    <div class="kpi"><small>Cells tested</small><b>${A.n_cells.toLocaleString()}</b><small>${A.n_combos.toLocaleString()} mistake combinations × scope</small></div>
    <div class="kpi"><small>Profitable at p&lt;0.05 vs chance</small><b>${A.positive_ev_p05.toLocaleString()} / ${Math.round(A.expected_p05_under_null).toLocaleString()}</b><small>BH survivors: ${A.ev_bh_survivors.toLocaleString()}</small></div>
    <div class="kpi"><small>Profitable and replicated vs luck</small><b>${A.ev_replicated.toLocaleString()} / ${Math.round(A.ev_replicated_expected||0).toLocaleString()}</b><small>of ${A.validated_cells.toLocaleString()} re-measured on validation</small></div>
    <div class="kpi"><small>Improvement replicated vs luck</small><b>${A.delta_replicated.toLocaleString()} / ${Math.round(A.delta_replicated_expected||0).toLocaleString()}</b><small>BH survivors: ${A.delta_bh_survivors.toLocaleString()}</small></div>
    <div class="kpi"><small>Sign agreement in validation</small><b>${pct(A.ev_sign_agreement)} / ${pct(A.delta_sign_agreement)}</b><small>profit / improvement · 50% = pure chance</small></div>
  </div>
  <div class="panel"><h3>Which remedy ingredients help? (mean improvement over all single-mistake cells, discovery)</h3><div id="at_comp" class="chart" style="min-height:300px"></div></div>
  <div class="panel"><h3>Single mistakes × remedies: improvement versus the trade as taken</h3>
    <div class="row"><select id="at_scope"><option value="all">all trades</option><option value="long">longs</option><option value="short">shorts</option></select>
    <select id="at_split"><option value="disc">discovery</option><option value="valid">validation</option></select></div>
    <div id="at_heat" class="chart" style="min-height:760px"></div>
    <p class="note">Columns are grouped by entry fix, then stop, then exit. Hover for the full remedy. Blue = the remedy helps; red = it hurts.</p></div>
  <div class="panel"><h3>Best remedy for each single mistake (pooled; chosen on discovery, checked on validation)</h3>${table(A.best_per_mistake.slice(), [
    {label:"Mistake",f:r=>`<b>${esc(r.id)}</b> ${esc(r.name)}`,html:1},{label:"n",num:1,k:"n"},{label:"As taken",num:1,f:r=>sgn(r.base_ev),cls:r=>cls(r.base_ev)},
    {label:"Best remedy",k:"remedy_text"},{label:"Δ disc",num:1,f:r=>sgn(r.delta),cls:r=>cls(r.delta)},{label:"t",num:1,f:r=>num(r.delta_t,1)},
    {label:"EV disc",num:1,f:r=>sgn(r.ev),cls:r=>cls(r.ev)},{label:"Δ valid",num:1,f:r=>sgn(r.v_delta),cls:r=>cls(r.v_delta),sort:r=>r.v_delta},
    {label:"EV valid",num:1,f:r=>sgn(r.v_ev),cls:r=>cls(r.v_ev),sort:r=>r.v_ev}])}</div>
  <div class="panel"><h3>Mistake combinations that become PROFITABLE with a remedy, and stayed profitable in validation</h3>${table(A.top_ev.slice(), [
    {label:"Scope",k:"scope"},{label:"Mistakes present",f:r=>esc(r.combo_text),html:1},{label:"Remedy",k:"remedy_text"},
    {label:"n disc",num:1,k:"n"},{label:"EV disc",num:1,f:r=>sgn(r.ev),cls:r=>cls(r.ev)},{label:"t",num:1,f:r=>num(r.ev_t,1)},
    {label:"n valid",num:1,k:"v_n"},{label:"EV valid",num:1,f:r=>sgn(r.v_ev),cls:r=>cls(r.v_ev)},{label:"t valid",num:1,f:r=>num(r.v_ev_t,1),sort:r=>r.v_ev_t}])}
    <p class="note">The strongest of these go to the experiment engine as hypotheses (origin "atlas") for their one look at the holdout, and the Reality Check counts all ${A.n_cells.toLocaleString()} cells.</p></div>
  <div class="panel"><h3>Largest replicated improvements (may still lose money)</h3>${table(A.top_delta.slice(0,40), [
    {label:"Scope",k:"scope"},{label:"Mistakes present",f:r=>esc(r.combo_text),html:1},{label:"Remedy",k:"remedy_text"},
    {label:"n",num:1,k:"n"},{label:"Δ disc",num:1,f:r=>sgn(r.delta),cls:r=>cls(r.delta)},{label:"Δ valid",num:1,f:r=>sgn(r.v_delta),cls:r=>cls(r.v_delta)},
    {label:"EV valid",num:1,f:r=>sgn(r.v_ev),cls:r=>cls(r.v_ev)}])}</div>
  <div class="panel"><h3>Hindsight map: what would have fixed each after-the-fact mistake</h3>
    <p class="note">Descriptive only (discovery + validation). These diagnoses are known only after the trade, so the remedy cannot be chosen in advance.</p>
    ${table(A.hindsight.slice(), [{label:"Diagnosis",f:r=>`<b>${esc(r.id)}</b> ${esc(r.name)}`,html:1},{label:"n",num:1,k:"n"},
      {label:"Best remedy in hindsight",k:"best_remedy_text"},{label:"Improvement",num:1,f:r=>sgn(r.best_improvement),cls:r=>cls(r.best_improvement)}])}</div>`;
}
function atlasAfter() {
  const A = D.atlas; if (!A) return;
  const C = A.components, parts = ["entry","stop","exit"];
  plot("at_comp", parts.map((p,i) => { const g = C.filter(c=>c.part===p);
    return {type:"bar", name:p, x:g.map(c=>c.value), y:g.map(c=>c.mean_delta), marker:{color:[css("--gold"),css("--long"),css("--short")][i]},
      customdata:g.map(c=>c.share_positive), hovertemplate:"%{x}: %{y:+.3f}R · helps in %{customdata:.0%} of cells<extra>"+p+"</extra>"}; }),
    {yaxis:{title:"mean Δ R vs as taken", zerolinecolor:css("--muted")}});
  const draw = () => { const h = A.heat[$("#at_scope").value], z = h[$("#at_split").value];
    plot("at_heat", [{type:"heatmap", x:h.cols.map((c,i)=>i), y:h.rows.map(r=>r+" "+(A.mistake_names[r]||"")), z, zmid:0, zmin:-0.4, zmax:0.4,
      colorscale:[[0,css("--neg")],[0.5,css("--panel")],[1,css("--pos")]], customdata:h.rows.map(()=>h.cols.map(c=>D.remedy_text[c]||c)),
      hovertemplate:"%{y}<br>%{customdata}<br>Δ %{z:+.3f}R<extra></extra>"}],
      {margin:{l:300,r:10,t:10,b:30}, xaxis:{showticklabels:false, title:"remedies (entry → stop → exit)"}, yaxis:{tickfont:{size:10}, autorange:"reversed"}}); };
  $("#at_scope").onchange = draw; $("#at_split").onchange = draw; draw();
}

function counterfactuals() {
  return `<h2>What if the trade had been taken differently</h2>
  <p class="lead">Every trade was re-run 17 ways. The <b>policy</b> view applies one alternative to all trades of a setup, winners included. That is the only view that could become a rule. The <b>hindsight</b> view picks the best alternative after the fact and is shown only to demonstrate how misleading it is.</p>
  <div class="row"><label for="cf_split">Data</label><select id="cf_split"><option value="discovery">discovery</option><option value="oos">validation</option></select></div>
  <div class="panel"><h3>Change in expectancy vs. base (R per trade, in original-risk units)</h3><div id="cf_heat" class="chart" style="min-height:620px"></div></div>
  <div class="grid">
    <div class="panel"><h3>Hindsight: best alternative for each loser</h3><div id="hs_chart" class="chart"></div></div>
    <div class="panel"><h3>Alternatives</h3>${table(Object.entries(D.variants).map(([k,v])=>({k,v})),[{label:"Variant",k:"k"},{label:"Definition",k:"v"}])}
      <p class="note">"enter_earlier_1" needs knowledge of the signal before it existed. It measures how much of the move happens inside the signal candle, and is not actionable.</p></div>
  </div>`;
}
function counterfactualsAfter() {
  const draw = () => {
    const rows = D.policy[$("#cf_split").value];
    const vs = Object.keys(D.variants).filter(v => v!=="base");
    plot("cf_heat", [{type:"heatmap", x:vs, y:rows.map(r=>r.setup+" "+(r.direction>0?"L":"S")),
      z:rows.map(r=>vs.map(v=>r[v]-r.base)), zmid:0, zmin:-0.3, zmax:0.3,
      colorscale:[[0,css("--neg")],[0.5,css("--panel")],[1,css("--pos")]],
      hovertemplate:"%{y} · %{x}: %{z:+.3f}R vs base<extra></extra>"}], {margin:{l:150,r:10,t:10,b:90}, xaxis:{tickangle:-40}});
  };
  $("#cf_split").onchange = draw; draw();
  const hs = Object.entries(D.hindsight_best_alt);
  plot("hs_chart", [{type:"bar", orientation:"h", y:hs.map(x=>x[0]).reverse(), x:hs.map(x=>x[1]).reverse(), marker:{color:css("--gold")},
     hovertemplate:"%{y}: %{x:.1%} of losers<extra></extra>"}], {margin:{l:120,r:10,t:10,b:36}, xaxis:{tickformat:".0%"}});
}

function lookalikes() {
  const rows = D.lookalike || [];
  return `<h2>Winners vs. losers that looked the same</h2>
  <p class="lead">${D.lookalike_pairs.toLocaleString()} loser→winner pairs matched on what the chart showed at the signal candle (candle shape, wicks, stop size, short-term move). The table lists hidden context features that differ inside pairs. "Replicates" requires the same sign with q&lt;0.05 in discovery and p&lt;0.05 in validation (holdout is sealed).</p>
  <div class="callout note">Effect sizes are tiny (a few hundredths of a standard deviation, and winners are "higher" in only ~48–50% of pairs). At the one-hour scale, setups that look the same mostly diverge on noise. Any edge built on these differences will be thin.</div>
  <div class="panel">${table(rows, [
    {label:"Feature",k:"feature"},{label:"Group",k:"group"},{label:"Winner mean",num:1,f:r=>num(r.winner_mean)},
    {label:"Loser mean",num:1,f:r=>num(r.loser_mean)},{label:"Effect (sd)",num:1,f:r=>sgn(r.effect),cls:r=>cls(r.effect)},
    {label:"Pairs winner higher",num:1,f:r=>pct(r.consistency)},{label:"q disc",num:1,f:r=>num(r.q_value,4)},
    {label:"Effect later",num:1,f:r=>sgn(r.effect_later),cls:r=>cls(r.effect_later)},{label:"p later",num:1,f:r=>num(r.p_value_later,4)},
    {label:"Replicates",html:1,f:r=>r.replicates?'<span class="pill good">yes</span>':'<span class="pill muted">no</span>'}])}</div>
  <div class="panel"><h3>By setup family (q &lt; 0.01)</h3>${table(D.lookalike_by_family||[], [
    {label:"Family",k:"fam"},{label:"Feature",k:"feature"},{label:"Effect",num:1,f:r=>sgn(r.effect),cls:r=>cls(r.effect)},
    {label:"Pairs",num:1,k:"n_pairs"},{label:"q",num:1,f:r=>num(r.q_value,4)}])}</div>`;
}

function events() {
  const P = D.event_paths.paths, keys = Object.keys(P).sort();
  const rows = keys.map(k => ({k, setup:k.split("|")[0], dir:+k.split("|")[1], ...P[k]}));
  return `<h2>What price does after each signal</h2>
  <p class="lead">Price relative to the trade direction, in ATR at the decision, from 24 hours before to 48 hours after the trigger (hour 0). Above zero = the move the setup expects. The dashed line is gold's unconditional drift, so a setup has to beat it, not zero.</p>
  <div class="row"><label for="ev_sel">Setup</label><select id="ev_sel">${keys.map(k=>`<option value="${k}">${k.split("|")[0]} ${+k.split("|")[1]>0?"long":"short"}</option>`).join("")}</select></div>
  <div class="grid"><div class="panel"><h3>Average path, interquartile band</h3><div id="ev_chart" class="chart" style="min-height:380px"></div></div>
  <div class="panel"><h3>Winners vs losers (descriptive, outcome-labelled)</h3><div id="ev_wl" class="chart" style="min-height:380px"></div></div></div>
  <div class="panel"><h3>Where every setup's average path ends up</h3>${table(rows, [{label:"Setup",f:r=>nice(r.setup),sort:r=>r.setup},{label:"Side",f:r=>dirName(r.dir)},{label:"n",num:1,k:"n"},
    {label:"Move into trigger (−24h→0)",num:1,f:r=>sgn(-r.mean[0],2),cls:r=>cls(-r.mean[0]),sort:r=>-r.mean[0]},
    {label:"+12h",num:1,f:r=>sgn(r.fwd12,3)},{label:"+48h",num:1,f:r=>sgn(r.fwd48,3)},
    {label:"+12h vs drift",num:1,f:r=>sgn(r.excess12,3),cls:r=>cls(r.excess12),sort:r=>r.excess12},
    {label:"+48h vs drift",num:1,f:r=>sgn(r.excess48,3),cls:r=>cls(r.excess48),sort:r=>r.excess48}])}
  <p class="note">"Move into trigger" is how far price had already travelled in the trade direction during the 24h before the signal. "vs drift" subtracts gold's average move over the same horizon (positive drift helps every long and hurts every short).</p></div>`;
}
function eventsAfter() {
  const E = D.event_paths;
  const draw = () => { const k = $("#ev_sel").value, p = E.paths[k], d = +k.split("|")[1];
    const drift = E.drift_long.map(v => v * d);
    plot("ev_chart", [
      {type:"scatter", mode:"lines", x:E.k, y:p.q75, line:{width:0}, showlegend:false, hoverinfo:"skip"},
      {type:"scatter", mode:"lines", x:E.k, y:p.q25, line:{width:0}, fill:"tonexty", fillcolor:"rgba(166,124,0,0.15)", name:"25–75%", hoverinfo:"skip"},
      {type:"scatter", mode:"lines", x:E.k, y:p.mean, name:"mean", line:{width:2.5, color:css("--gold")}, hovertemplate:"h %{x}: %{y:+.2f} ATR<extra></extra>"},
      {type:"scatter", mode:"lines", x:E.k, y:drift, name:"drift", line:{width:1.5, dash:"dash", color:css("--muted")}}],
      {xaxis:{title:"hours from decision"}, yaxis:{title:"ATR in trade direction", zerolinecolor:css("--muted")},
       shapes:[{type:"line", x0:0, x1:0, yref:"paper", y0:0, y1:1, line:{color:css("--ink"), width:1, dash:"dot"}}]});
    plot("ev_wl", [p.win?{type:"scatter", mode:"lines", x:E.k, y:p.win, name:"winners", line:{width:2, color:css("--pos")}}:null,
      p.loss?{type:"scatter", mode:"lines", x:E.k, y:p.loss, name:"losers", line:{width:2, color:css("--neg")}}:null].filter(Boolean),
      {xaxis:{title:"hours from decision"}, yaxis:{title:"ATR in trade direction", zerolinecolor:css("--muted")},
       shapes:[{type:"line", x0:0, x1:0, yref:"paper", y0:0, y1:1, line:{color:css("--ink"), width:1, dash:"dot"}}]}); };
  $("#ev_sel").onchange = draw; draw();
}

function behaviour() {
  const a = D.asymmetry;
  return `<h2>How gold moves</h2>
  <p class="lead">Market-level measurements that explain the setup results. Forward moves are in H1 ATR. "Excess" removes gold's average upward drift over the same horizon.</p>
  <div class="grid">
    <div class="panel"><h3>Momentum persistence: next 12h vs. last 6h</h3><div class="row"><select id="mom_sel"><option>mom6</option><option>mom1</option><option>mom24</option></select></div><div id="mom_chart" class="chart"></div>
      <p class="note">Bars above zero mean the past move continued (beyond drift); below zero mean it reverted.</p></div>
    <div class="panel"><h3>Up-moves vs. down-moves</h3>${table(a.after_strong_moves, [
      {label:"Move > ATR",num:1,k:"threshold_atr"},{label:"Side",k:"side"},{label:"n",num:1,k:"n"},
      {label:"Excess cont.",num:1,f:r=>sgn(r.excess_continuation_atr),cls:r=>cls(r.excess_continuation_atr)},
      {label:"P(continue)",num:1,f:r=>pct(r.p_continue)},{label:"Fwd adverse",num:1,f:r=>num(r.fwd_adverse12,2)},{label:"Fwd favourable",num:1,f:r=>num(r.fwd_favourable12,2)}])}
      <p class="note">Avg up-bar body ${num(a.avg_up_bar_atr,3)} ATR vs down-bar ${num(a.avg_down_bar_atr,3)} ATR; ${pct(a.share_big_bars_down)} of >2 ATR bars are down bars.</p>
      <h3>Exhaustion states (RSI extreme + 2.5 ATR from EMA20)</h3>${table(a.exhaustion, [
      {label:"State",k:"state"},{label:"n",num:1,k:"n"},{label:"Reversion (ATR)",num:1,f:r=>sgn(r.reversion_atr),cls:r=>cls(r.reversion_atr)},{label:"P(revert)",num:1,f:r=>pct(r.p_revert)}])}</div>
  </div>
  <div class="panel"><h3>Market regimes (daily, causal classification)</h3><div id="reg_chart" class="chart" style="min-height:360px"></div></div>
  <div class="panel"><h3>Setup expectancy by daily trend regime</h3><div id="sr_heat" class="chart" style="min-height:440px"></div></div>`;
}
function behaviourAfter() {
  const m = () => { const rows = D.momentum[$("#mom_sel").value];
    plot("mom_chart", [{type:"bar", x:rows.map(r=>r.bin), y:rows.map(r=>r.excess_continuation), marker:{color:rows.map(r=>r.excess_continuation>0?css("--pos"):css("--neg"))},
      customdata:rows.map(r=>[r.n, r.p_continue]), hovertemplate:"past %{x}: %{y:+.3f} ATR excess · n=%{customdata[0]}<extra></extra>"}],
      {xaxis:{title:"past move (ATR)"}, yaxis:{title:"excess continuation (ATR)", gridcolor:css("--line"), zerolinecolor:css("--muted")}}); };
  $("#mom_sel").onchange = m; m();
  const rs = D.regime_series, colors = {bull:css("--pos"), bear:css("--neg"), neutral:css("--mid"), unknown:css("--line")};
  const traces = ["bull","bear","neutral"].map(g => ({type:"scattergl", mode:"markers", name:g, x:rs.t, y:rs.close.map((c,i)=>rs.regime[i]===g?c:null), marker:{size:3,color:colors[g]}}));
  plot("reg_chart", traces, {yaxis:{type:"log", title:"XAUUSD (log)", gridcolor:css("--line")}});
  const sr = D.setup_regime, setups = [...new Set(sr.map(r=>r.setup))], regs = ["bull","neutral","bear"];
  plot("sr_heat", [{type:"heatmap", x:regs, y:setups, z:setups.map(s=>regs.map(g=>{const r=sr.find(x=>x.setup===s&&x.regime_trend===g); return r?r.mean:null;})), zmid:0,
    colorscale:[[0,css("--neg")],[0.5,css("--panel")],[1,css("--pos")]], hovertemplate:"%{y} in %{x}: %{z:+.3f}R<extra></extra>"}], {margin:{l:150,r:10,t:10,b:36}});
}

function discoveries() {
  const ds = D.discoveries || [];
  if (!ds.length) return `<h2>Hypotheses that survived</h2><p class="lead">No hypothesis has survived discovery and validation yet. Run more experiments: <span class="mono">python -m aurum experiment --budget 200</span>.</p>`;
  return `<h2>Hypotheses that survived</h2><p class="lead">Hypotheses that survived the discovery gate and were scored on validation, and on holdout only if validation passed. Each card carries the ten required fields. Status and evidence score (0–100) weigh in-sample strength, replication, regime stability and the deflated Sharpe ratio, which accounts for ${D.experiments.n_trials_total.toLocaleString()} trials.</p>
  ${ds.map((d,i) => {
    const s = d.by_split, o = d.out_of_sample;
    return `<details class="disc" data-i="${i}" ${i<3?"open":""}><summary><header>${statusPill(d.status)}<span class="pill">evidence ${num(d.evidence_score,0)}</span><span class="note">${esc(d.hyp_id)} · ${esc(d.spec.origin)}</span></header>
    <div class="def">${esc(d.definition)}</div></summary>
    ${(d.caveats||[]).map(c=>`<div class="callout note"><b>Caveat:</b> ${esc(c)}</div>`).join("")}<p class="note" style="margin:0">${esc(d.spec.rationale||"")}</p>
    ${d.holdout_revealed?"":'<p class="note" style="margin:0">Holdout withheld: this hypothesis did not pass validation, so it never earned its one look at 2022–2026.</p>'}
    ${table(["archive","discovery","validation","holdout"].filter(k=>s[k]).map(k=>({k, ...(s[k]||{})})), [
      {label:"Split",k:"k"},{label:"4 · n",num:1,k:"n"},{label:"5 · Win",num:1,f:r=>pct(r.win)},{label:"6 · Avg R",num:1,f:r=>sgn(r.avg_r),cls:r=>cls(r.avg_r)},
      {label:"7 · EV R",num:1,f:r=>sgn(r.ev)},{label:"8 · Max DD R",num:1,f:r=>num(r.max_dd,1)},{label:"t",num:1,f:r=>num(r.t,2)},
      {label:"Lift vs base",num:1,f:r=>sgn(r.lift_r)},{label:"DSR",num:1,f:r=>num(r.dsr,2)}])}
    <div class="disc-eq"><h3>Equity (R)</h3><div id="deq${i}" class="chart" style="min-height:220px"></div></div>
    <div class="grid"><div><h3>9 · Regimes</h3>${table((d.regimes||[]).filter(r=>r.dimension!=="session"), [{label:"Dim",k:"dimension"},{label:"Regime",k:"regime"},{label:"n",num:1,k:"n"},{label:"Avg R",num:1,f:r=>sgn(r.avg_r),cls:r=>cls(r.avg_r)}])}</div>
    <div><h3>10 · Out-of-sample (${d.holdout_revealed?"validation + holdout":"validation only"})</h3><dl class="kv"><dt>n</dt><dd>${o.n}</dd><dt>avg R</dt><dd class="${cls(o.avg_r)}">${sgn(o.avg_r)}</dd><dt>block-bootstrap 95% CI</dt><dd>[${num(d.oos_bootstrap_ci[0])}, ${num(d.oos_bootstrap_ci[1])}]</dd><dt>max DD</dt><dd>${num(o.max_dd,1)}R</dd><dt>trials at test</dt><dd>${Number(d.n_trials_at_test).toLocaleString()}</dd></dl>
    <h3 style="margin-top:10px">2 · Examples / 3 · counterexamples</h3><p class="mono">${(d.examples||[]).map(x=>`<a href="#inspector" data-tid="${x}">${x}</a>`).join(" ")}</p><p class="mono">${(d.counterexamples||[]).map(x=>`<a href="#inspector" data-tid="${x}">${x}</a>`).join(" ")}</p>
    ${stressHtml(d.stress)}
    ${(d.relations||[]).map(r=>`<p class="note">⟂ ${esc(r.type)}${r.with?" with "+esc(r.with):""}: ${esc(r.note)}</p>`).join("")}</div>
    </div></details>`;}).join("")}`;
}
function stressHtml(st) {
  if (!st || st.error) return "";
  const pill = st.robust ? '<span class="pill good">passes stress tests</span>' : st.flags.map(f=>`<span class="pill crit">${esc(f)}</span>`).join(" ");
  return `<h3 style="margin-top:10px">Stress (${esc(st.allowed_splits.join(" + "))})</h3><div class="row">${pill}</div>
   <dl class="kv"><dt>threshold shifts still positive</dt><dd>${st.neighbourhood_positive_share==null?"n/a (no thresholds)":pct(st.neighbourhood_positive_share)}</dd>
   <dt>break-even cost multiple</dt><dd>${num(st.breakeven_cost_mult,2)}x</dd><dt>years positive</dt><dd>${pct(st.years_positive_share)} of ${st.n_years}</dd>
   <dt>95% reshuffled max DD</dt><dd>${num(st.mc_dd_95,1)}R</dd>
   <dt>excess vs same-month benchmark</dt><dd>${sgn(st.month_matched_excess)}R (${Object.entries(st.month_matched_excess_by_split||{}).map(([k,v])=>k+" "+sgn(v)).join(", ")})</dd>
   <dt>by daily trend regime</dt><dd>${Object.entries(st.by_trend_regime||{}).map(([k,v])=>k+" "+sgn(v)).join(" · ")}</dd></dl>`;
}
function discoveriesAfter() {
  const drawDisc = (d,i) => plot("deq"+i, [{type:"scatter",mode:"lines",x:d.equity.map(e=>e.t),y:d.equity.map(e=>e.r),line:{color:css("--gold"),width:2}}], {margin:{l:40,r:8,t:8,b:30}, showlegend:false});
  document.querySelectorAll("details.disc").forEach(el => {
    const i = +el.dataset.i, d = D.discoveries[i];
    if (el.open) drawDisc(d, i);
    el.addEventListener("toggle", () => { if (el.open) drawDisc(d, i); });
  });
  document.querySelectorAll("a[data-tid]").forEach(a => a.onclick = () => { R.pendingTrade = a.dataset.tid; });
}

function experiments() {
  const e = D.experiments;
  return `<h2>Every test, in order</h2>
  <p class="lead">Append-only. ${e.n_records} records over ${e.n_hypotheses} hypotheses. Nothing is deleted; failed hypotheses count toward the ${e.n_trials_total.toLocaleString()}-trial multiple-testing denominator.</p>
  <div class="kpis">${Object.entries(e.status_counts).map(([k,v])=>`<div class="kpi"><small>${statusPill(k)}</small><b>${v}</b></div>`).join("")}</div>
  ${rcPanel()}
  <div class="panel"><h3>Forward test (data after each hypothesis was frozen)</h3>${(D.forward||[]).length ? table(D.forward, [
    {label:"Hypothesis",k:"definition"},{label:"Frozen at",f:r=>String(r.frozen_at).slice(0,16)},{label:"n",num:1,f:r=>r.forward?r.forward.n:"–"},
    {label:"Avg R",num:1,f:r=>r.forward?sgn(r.forward.avg_r):"–",cls:r=>r.forward?cls(r.forward.avg_r):""},
    {label:"Verdict",html:1,f:r=>{const v=r.verdict||""; return `<span class="pill ${v==="forward_confirmed"?"good":v==="forward_failed"?"crit":"muted"}">${esc(v)}</span>`;}}]) : '<p class="note">Nothing frozen yet.</p>'}
    <p class="note">The only truly unseen data. Hypotheses are frozen at the last bar of the current data; refresh the price files and rerun to score them.</p></div>
  <div class="panel"><h3>Next experiments proposed by the engine</h3>${table(e.next, [{label:"Priority",num:1,f:r=>num(r.priority,0)},{label:"Origin",k:"origin"},{label:"Hypothesis",k:"description"},{label:"Why",k:"rationale"}])}</div>
  <div class="row"><label for="lg_q">Filter</label><input id="lg_q" placeholder="setup, status, feature…" size="30"></div>
  <div class="panel" id="lg_tbl"></div>`;
}
function rcPanel() {
  const rc = D.reality_check; if (!rc || !rc.n_hypotheses) return "";
  const sp = D.scan_pairs || {};
  return `<div class="panel"><h3>Data-snooping controls</h3><dl class="kv">
    <dt>White's Reality Check (family)</dt><dd>${rc.n_hypotheses} hypotheses × ${rc.n_days} discovery days · p = ${num(rc.p_reality_check,3)} (raw), ${num(rc.p_studentised,3)} (studentised)</dd>
    <dt>Best hypothesis in family</dt><dd>${esc(rc.best)} · t = ${num(rc.best_t,2)} vs 95% luck threshold ${num(rc.boot_tmax_95,2)}</dd>
    <dt>Romano-Wolf survivors (FWER 5%)</dt><dd>${(rc.rw_survivors||[]).length ? rc.rw_survivors.map(esc).join("<br>") : "none"}</dd>
    <dt>Single-feature scan</dt><dd>${D.scan.cells} cells · ${D.scan.observed_p05} at p&lt;0.05 vs ${Math.round(D.scan.expected_false_at_p05)} expected by chance</dd>
    <dt>Two-feature interaction scan</dt><dd>${sp.cells||0} cells · ${sp.observed_p05||0} at p&lt;0.05 · FDR survivors ${sp.fdr_survivors||0}. Pairs are built from the best single cells on the same data, so a chance baseline does not apply; they are counted as trials and judged by the Reality Check and later splits.</dd></dl>
    <p class="note">Stationary block bootstrap of daily R (mean block 10 days), centred under "no edge". It asks whether the best result is better than the best of the same number of zero-edge strategies would be by luck.</p></div>`;
}
function experimentsAfter() {
  const draw = () => { const q = $("#lg_q").value.toLowerCase();
    const rows = D.ledger.filter(r => !q || JSON.stringify(r).toLowerCase().includes(q)).slice().reverse();
    $("#lg_tbl").innerHTML = table(rows, [{label:"Hyp",k:"hyp_id"},{label:"Split",k:"split"},{label:"Status",html:1,f:r=>statusPill(r.status)},
      {label:"Origin",k:"origin"},{label:"Hypothesis",k:"description"},{label:"n",num:1,k:"n"},{label:"Win",num:1,f:r=>pct(r.win)},
      {label:"Avg R",num:1,f:r=>sgn(r.avg_r),cls:r=>cls(r.avg_r),sort:r=>r.avg_r},{label:"t",num:1,f:r=>num(r.t,2)},{label:"Lift",num:1,f:r=>sgn(r.lift_r)},{label:"DSR",num:1,f:r=>num(r.dsr,2)}]); };
  $("#lg_q").oninput = draw; draw();
}

function botView() {
  const B = D.bot; if (!B || B.error) return `<h2>Your bot</h2><p class="lead">Not available${B&&B.error?": "+esc(B.error):""}.</p>`;
  const E = B.early, rules = Object.entries(B.rules||{});
  return `<h2>Why the bot's trades lose</h2>
  <p class="lead">The bot's own code (signals.py: trend, 4-hour trend, inside-day) replayed over ${B.n_trades.toLocaleString()} trades since 2008, dissected with the lab's tools. Design views use 2008-2021 only.</p>
  <div class="callout note"><b>The essence of a loss:</b> before entry, your losers look like your winners: ${B.ex_ante_replicated} of the lab's 40 context features separate them in both periods. The difference shows up after entry: ${pct(E.losers.share_never_half_r)} of losers never reach +0.5R, against ${pct(E.winners.share_never_half_r)} of winners. But cutting slow starters early <i>lowered</i> expectancy in every version tested, because slow starters still win often.</div>
  <div class="grid">
    <div class="panel"><h3>How losses happen</h3><div id="bot_types" class="chart" style="min-height:300px"></div></div>
    <div class="panel"><h3>Win rate by progress after 3 hours</h3><div id="bot_early" class="chart" style="min-height:300px"></div>
      <p class="note">This is what the optional "3 hours in" alert reports. Turn it on with <span class="mono">anatomy_progress: True</span> in signals.py.</p></div>
  </div>
  <div class="panel"><h3>Warning signs on the bot's trades (ex-ante mistakes, ≥30 trades)</h3>${table(B.flags.slice(), [
    {label:"Mistake",f:r=>`<b>${esc(r.id)}</b> ${esc(r.name)}`,html:1},{label:"n 2008-17",num:1,k:"discovery_n"},
    {label:"Δ R 2008-17",num:1,f:r=>sgn(r.delta_disc),cls:r=>cls(r.delta_disc),sort:r=>r.delta_disc},
    {label:"n 2018-21",num:1,k:"validation_n"},{label:"Δ R 2018-21",num:1,f:r=>sgn(r.delta_valid),cls:r=>cls(r.delta_valid)}])}
    <p class="note">Δ R = average R of flagged trades minus unflagged ones. Only "timeframes disagree" (T2) is negative in both periods for all three strategies; it is the warning sign the bot now prints on its setup alerts.</p></div>
  <div class="panel"><h3>Remedies tested on the bot (pre-declared; holdout looked at once)</h3>${table(rules.map(([k,v])=>({k,...v})), [
    {label:"Rule",k:"k"},
    {label:"2008-17",num:1,f:r=>sgn(r.discovery.delta)+" (t "+num(r.discovery.t,1)+")",cls:r=>cls(r.discovery.delta)},
    {label:"2018-21",num:1,f:r=>sgn(r.validation.delta)+" (t "+num(r.validation.t,1)+")",cls:r=>cls(r.validation.delta)},
    {label:"2022-26",num:1,f:r=>sgn(r.holdout.delta)+" (t "+num(r.holdout.t,1)+")",cls:r=>cls(r.holdout.delta)},
    {label:"Max DD before → after (2022-26)",num:1,f:r=>num(r.holdout.old_dd,1)+" → "+num(r.holdout.new_dd,1)}])}
    <p class="note">None is strong enough to change the live trading rules yet, so they are built in but off (<span class="mono">anatomy_skip_h4_conflict</span>) or documented only (trailing exits). The forward split decides.</p></div>
  ${botTransfer()}
  <div class="panel"><h3>Forward check (bot trades after ${esc(String(B.forward_from).slice(0,10))})</h3>${(B.forward||[]).length?table(B.forward,[
    {label:"Strategy",f:r=>nice(r.strategy),sort:r=>r.strategy},{label:"Trades",num:1,k:"n"},{label:"Flagged",num:1,k:"flagged_n"},
    {label:"Avg R flagged",num:1,f:r=>sgn(r.flagged_avg_r),cls:r=>cls(r.flagged_avg_r)},{label:"Avg R clean",num:1,f:r=>sgn(r.clean_avg_r),cls:r=>cls(r.clean_avg_r)}]):'<p class="note">No closed bot trades in the forward period yet.</p>'}</div>`;
}
function botTransfer() {
  const T = D.bot_transfer; if (!T || T.error) return "";
  const g = r => `<span class="pill ${r.grade==="A"?"good":r.grade==="B"?"warn":"muted"}">${r.grade}</span>`;
  const per = (r,k) => { const x=r[k]||{}; return r.kind==="warning" ? (x.delta==null?"–":sgn(x.delta)+" ("+x.n_flagged+" flagged)") : (x.delta==null?"–":sgn(x.delta)+" (t "+num(x.t,1)+")"); };
  return `<div class="panel"><h3>Knowledge transfer: ${T.n_candidates} candidate improvements tested on the bot's trades</h3>
    <p class="note">${esc(T.policy)} Grades: A forward-confirmed · B improved 2008-17 and 2018-21, frozen, forward accumulating · C one period · D no improvement. Counts: ${Object.entries(T.grades).map(([k,v])=>k+" "+v).join(", ")}.</p>
    ${table(T.all.slice().sort((a,b)=>a.grade.localeCompare(b.grade)), [{label:"Grade",html:1,f:g,sort:r=>r.grade},{label:"Kind",k:"kind"},{label:"Candidate",k:"name"},
      {label:"2008-17",num:1,f:r=>per(r,"discovery")},{label:"2018-21",num:1,f:r=>per(r,"validation")},
      {label:"Forward n",num:1,f:r=>r.forward?r.forward.n:"–"}])}</div>`;
}
function botAfter() {
  const B = D.bot; if (!B || B.error) return;
  const lt = B.loss_types;
  plot("bot_types", [{type:"bar", orientation:"h", y:lt.map(x=>x.type).reverse(), x:lt.map(x=>x.share).reverse(), marker:{color:css("--neg")},
    customdata:lt.map(x=>[x.n, x.avg_r]).reverse(), hovertemplate:"%{y}: %{x:.0%} of losses · n=%{customdata[0]} · avg %{customdata[1]:.2f}R<extra></extra>"}],
    {margin:{l:260,r:10,t:10,b:36}, xaxis:{tickformat:".0%"}});
  const S = (B.model||{}).strategies || {}, names = Object.keys(S);
  plot("bot_early", names.map((s,i) => ({type:"bar", name:s, x:S[s].by_mfe3h.map(b=>b.hi>50?">1R":"≤"+b.hi+"R"), y:S[s].by_mfe3h.map(b=>b.win),
    marker:{color:[css("--long"),css("--short"),css("--gold")][i%3]}, customdata:S[s].by_mfe3h.map(b=>[b.n,b.avg_r]),
    hovertemplate:"best so far %{x}: won %{y:.0%} · n=%{customdata[0]} · avg %{customdata[1]:+.2f}R<extra>"+s+"</extra>"})),
    {barmode:"group", yaxis:{tickformat:".0%", title:"win rate", range:[0,1]}, xaxis:{title:"best excursion in the first 3 hours"}});
}

function evidence(r) {
  const e = r.evidence || {};
  const f = s => s && s.n !== undefined ? `n=${s.n} avg ${sgn(s.avg_r)}R` : "";
  switch (r.id) {
    case "SA1": return `short ${f(e.short)} · long ${f(e.long)} · diff CI [${num(e.ci&&e.ci[0])}, ${num(e.ci&&e.ci[1])}]`;
    case "SA2": return `gap ${sgn(e.total_gap)}R: regime mix ${sgn(e.composition_effect)}R, within-regime ${sgn(e.within_regime_effect)}R`;
    case "SA3": return `with momentum ${f(e.short_with_momentum)} · against ${f(e.short_against_momentum)}`;
    case "SA4": return `fades ${f(e.fades)} · long fades ${f(e.by_side&&e.by_side.long)} · short fades ${f(e.by_side&&e.by_side.short)}`;
    case "SA5": return e.short_timing_alpha!==undefined ? `timing alpha short ${sgn(e.short_timing_alpha)}R, long ${sgn(e.long_timing_alpha)}R` : `MAE short ${num(e.short_mae,2)}R vs long ${num(e.long_mae,2)}R`;
    case "SA6": return `continuation ${f(e.continuation)} · reversal ${f(e.reversal)}`;
  }
  return "";
}

function inspector() {
  const tr = D.inspect;
  const setups = [...new Set(tr.map(t=>t.setup))].sort();
  return `<h2>Every trade, as it looked at the time</h2>
  <p class="lead">${tr.length} sampled trades (winners and losers from every setup, plus discovery examples). Choose one to see the chart as it was, the decision context, every mistake flag with its tested verdict, and all counterfactual outcomes.</p>
  <div class="row">
    <select id="in_setup"><option value="">all setups</option>${setups.map(s=>`<option>${s}</option>`).join("")}</select>
    <select id="in_out"><option value="">wins & losses</option><option value="w">winners</option><option value="l">losers</option></select>
    <select id="in_trade" style="min-width:0;flex:1 1 260px"></select>
  </div>
  <div class="grid" style="grid-template-columns:minmax(0,2fr) minmax(280px,1fr)">
    <div class="panel"><div id="in_chart" class="chart" style="min-height:440px"></div></div>
    <div class="panel" id="in_side"></div>
  </div>
  <div class="grid"><div class="panel" id="in_flags"></div><div class="panel"><h3>Counterfactual outcomes (base R)</h3><div id="in_cf" class="chart" style="min-height:360px"></div></div></div>`;
}
function inspectorAfter() {
  const fill = () => { const s = $("#in_setup").value, o = $("#in_out").value;
    const list = D.inspect.filter(t => (!s || t.setup===s) && (!o || (o==="w" ? t.r>0 : t.r<=0)));
    $("#in_trade").innerHTML = list.map(t => `<option value="${t.trade_id}">${t.trade_id} · ${t.setup} ${dirName(t.direction)} · ${sgn(t.r,2)}R · ${t.split}</option>`).join("");
    if (R.pendingTrade && list.some(t=>t.trade_id===R.pendingTrade)) $("#in_trade").value = R.pendingTrade;
    R.pendingTrade = null; show(); };
  $("#in_setup").onchange = fill; $("#in_out").onchange = fill; $("#in_trade").onchange = show; fill();
}
function grade(t) {
  const good = t.quality === "above", win = t.r > 0;
  if (t.quality === "unscored") return ["Unscored", "muted", "Before the first walk-forward year; no out-of-sample quality score."];
  if (good && win) return ["Good decision, good outcome","good","The model trained only on earlier years rated this above that year's median, and it worked."];
  if (good && !win) return ["Good decision, bad outcome","warn","Above-median ex-ante quality; the loss is consistent with normal variance. Do not 'fix' this trade."];
  if (!good && win) return ["Poor decision, lucky outcome","warn","Below-median ex-ante quality; the win does not validate the decision."];
  return ["Poor decision, bad outcome","crit","Below-median ex-ante quality and it lost: the avoidable kind of loss."];
}
function show() {
  const id = $("#in_trade").value; const t = D.inspect.find(x => x.trade_id === id); if (!t) return;
  const b = t.bars, x = b.map(r=>r[0]);
  const shapes = [], ann = [];
  const hr = v => String(v).slice(0,13) + ":00";   /* snap M15 fill/exit times onto their H1 candle */
  const t0 = hr(t.fill_time), t1 = hr(t.exit_time), dec = hr(t.tc);
  const line = (y, color, dash, name) => { shapes.push({type:"line", xref:"x", x0:t0, x1:t1, y0:y, y1:y, line:{color, width:1.5, dash}}); ann.push({x:t1, y, text:name, showarrow:false, xanchor:"left", font:{size:10,color}}); };
  line(t.entry, css("--ink"), "solid", "entry"); line(t.stop_px, css("--neg"), "dot", "stop"); line(t.target_px, css("--pos"), "dot", "target");
  shapes.push({type:"line", xref:"x", yref:"paper", x0:dec, x1:dec, y0:0, y1:1, line:{color:css("--gold"), width:1, dash:"dash"}});
  ann.push({x:dec, yref:"paper", y:1.02, text:"decision", showarrow:false, font:{size:10,color:css("--gold")}});
  plot("in_chart", [
    {type:"candlestick", x, open:b.map(r=>r[1]), high:b.map(r=>r[2]), low:b.map(r=>r[3]), close:b.map(r=>r[4]), name:"H1",
     increasing:{line:{color:css("--pos")}}, decreasing:{line:{color:css("--neg")}}},
    {type:"scatter", mode:"lines", x, y:t.ema20, name:"EMA20", line:{width:1, color:css("--gold")}},
    {type:"scatter", mode:"lines", x, y:t.bb_up, name:"BB", line:{width:1, color:css("--mid"), dash:"dot"}},
    {type:"scatter", mode:"lines", x, y:t.bb_lo, name:"BB lo", showlegend:false, line:{width:1, color:css("--mid"), dash:"dot"}},
    {type:"scatter", mode:"markers", x:[t0, t1], y:[t.entry, t.exit], name:"fill / exit", marker:{size:10, symbol:[+t.direction>0?"triangle-up":"triangle-down","x"], color:[css("--ink"), t.r>0?css("--pos"):css("--neg")], line:{width:2,color:css("--panel")}}},
  ], {xaxis:{type:"category", rangeslider:{visible:false}, nticks:8, tickfont:{size:10,color:css("--muted")}}, shapes, annotations:ann, margin:{l:56,r:50,t:30,b:40}});
  const g = grade(t);
  $("#in_side").innerHTML = `<h3>${esc(t.trade_id)}</h3>
    <div class="row"><span class="pill ${g[1]}">${g[0]}</span><span class="pill">${esc(t.split)}</span></div><p class="note" style="margin:0">${g[2]}</p>
    <dl class="kv"><dt>Setup</dt><dd>${esc(t.setup)} ${dirName(t.direction)}</dd><dt>Outcome</dt><dd class="${cls(t.r)}">${sgn(t.r,2)}R net (${sgn(t.r_gross,2)} gross, costs ${num(t.cost_r,2)}) · ${esc(t.exit_reason)}</dd>
    <dt>MFE / MAE</dt><dd>${num(t.mfe_r,2)}R / ${num(t.mae_r,2)}R</dd><dt>After exit (24h)</dt><dd>${t.post_hit_target?"reached target":"did not reach target"} · fav ${num(t.post_mfe_r,1)}R · adv ${num(t.post_mae_r,1)}R</dd>
    <dt>ML p(win), OOS</dt><dd>${num(t.ml_p,3)}</dd><dt>Regime / session</dt><dd>${esc(t.regime)} · ${esc(t.session)}</dd>
    <dt>Stop</dt><dd>${num(t.stop_atr,2)} ATR</dd><dt>Momentum 6h / 24h</dt><dd>${sgn(t.rel_mom6,2)} / ${sgn(t.rel_mom24,2)} ATR (trade-relative)</dd>
    <dt>Stretch vs daily EMA50</dt><dd>${sgn(t.rel_d_ext,2)} daily ATR</dd><dt>ADX / ER30</dt><dd>${num(t.adx,1)} / ${num(t.er30,2)}</dd>
    <dt>Vol percentile</dt><dd>${pct(t.atr_pct)}</dd><dt>Room to level</dt><dd>${num(t.room_in_r,2)}R</dd><dt>TF votes (with trade)</dt><dd>${sgn(t.rel_mtf_votes,0)}</dd></dl>`;
  const ex = t.flags.filter(f=>f.phase==="ex_ante"), post = t.flags.filter(f=>f.phase!=="ex_ante");
  const fl = f => { const k = (f.verdict||"").startsWith("confirmed") ? "crit" : ((f.verdict||"").startsWith("CONTRA") ? "good" : (f.phase!=="ex_ante"?"post":""));
    return `<div class="flag ${k}"><b>${esc(f.id)} · ${esc(f.name)}</b> ${f.verdict?verdictPill(f.verdict):""}<br><span class="note">${esc(f.text)}${f.delta_r!=null?` · tested ΔR ${sgn(f.delta_r)}`:""}</span></div>`; };
  $("#in_flags").innerHTML = `<h3>What was visible before entry (${ex.length})</h3>${ex.map(fl).join("")||'<p class="note">No ex-ante flags.</p>'}
    <h3 style="margin-top:8px">What went wrong / right afterwards (${post.length})</h3>${post.map(fl).join("")||'<p class="note">No ex-post diagnoses.</p>'}`;
  const vs = Object.keys(D.variants).filter(v => t.cf[v] !== undefined && t.cf[v] !== null);
  plot("in_cf", [{type:"bar", orientation:"h", y:vs, x:vs.map(v=>t.cf[v]), marker:{color:vs.map(v=>v==="base"?css("--gold"):(t.cf[v]>0?css("--pos"):css("--neg")))},
    hovertemplate:"%{y}: %{x:+.2f}R<extra></extra>"}], {margin:{l:120,r:10,t:10,b:36}, yaxis:{autorange:"reversed"}});
}

const VIEWS = {overview:[overview,overviewAfter], setups:[setups,setupsAfter], mistakes:[mistakes,mistakesAfter],
  atlas:[atlasView,atlasAfter], counterfactuals:[counterfactuals,counterfactualsAfter], lookalikes:[lookalikes,null], events:[events,eventsAfter], behaviour:[behaviour,behaviourAfter],
  discoveries:[discoveries,discoveriesAfter], experiments:[experiments,experimentsAfter], opportunity:[oppView,oppAfter], markets:[marketsView,marketsAfter], smc:[smcView,smcAfter], lexicon:[lexView,lexAfter], bot:[botView,botAfter], inspector:[inspector,inspectorAfter]};
function route() {
  let id = (location.hash||"#overview").slice(1);
  const grp = GROUPS.find(g => g[0] === id && !VIEWS[id]); if (grp) id = grp[2][0];
  const key = VIEWS[id] ? id : "overview";
  const G = GROUPS.find(g => g[2].includes(key)) || GROUPS[0];
  $("#tabs").innerHTML = GROUPS.map(([k,l,v]) => `<a href="#${v[0]}" class="${G[0]===k?'on':''}" ${G[0]===k?'aria-current="page"':''}>${l}</a>`).join("");
  const sub = $("#subtabs");
  sub.hidden = G[2].length < 2;
  sub.querySelector(".tabs").innerHTML = G[2].length < 2 ? "" : G[2].map(k => `<a href="#${k}" class="${k===key?'on':''}" ${k===key?'aria-current="page"':''}>${SUB[k]||k}</a>`).join("");
  $("#main").innerHTML = `<section>${VIEWS[key][0]()}</section>`;
  if (VIEWS[key][1]) VIEWS[key][1]();
  const on = $("#subtabs a.on") || $("#tabs a.on"); if (on) on.scrollIntoView({block:"nearest", inline:"center"});
  window.scrollTo(0, 0);
  try { localStorage.setItem("aurum_tab", key); } catch(e) {}
}
window.addEventListener("hashchange", route);
new MutationObserver(route).observe(document.documentElement, {attributes:true, attributeFilter:["data-theme"]});
$("#foot").textContent = `Updated ${D.generated} UTC`;
route();
</script>
"""
