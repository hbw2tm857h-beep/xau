// The desk's chart, after Bradley's TradingView layout in Lumn's colours: candles
// on any timeframe, the two scripts he runs (S/R channels; SMC structures and
// FVG), each on its own timeframe or the chart's, and EMA 21 and 240. Gold ticks
// every 3 seconds and every indicator is recalculated on the forming candle,
// as TradingView does on a live bar. Served at /desk/chart.js.
import { ema, smc, smcV2, srChannels, srChannelsV2 } from "./indicators.js";

const $ = (id) => document.getElementById(id);
const MIN = 60e3;
const TFS = [["1m", 1], ["5m", 5], ["15m", 15], ["1h", 60], ["4h", 240]];
const IND_TFS = [["chart", "Chart"], ["15m", "15m"], ["1h", "1h"], ["4h", "4h"]];
const MAX_BARS = 3000;                       // indicators run on the last 3,000 candles of their timeframe
const COL = {
  up: "#4fd1a8", down: "#ff6b4a", petrol: "#00a37f", text: "#eef3f1", muted: "#8b9a96", faint: "#56635f",
  res: "rgba(255,107,74,.11)", resLine: "rgba(255,107,74,.35)", sup: "rgba(79,209,168,.10)", supLine: "rgba(79,209,168,.35)",
  inCh: "rgba(139,154,150,.16)", inLine: "rgba(139,154,150,.4)",
  bull: "rgba(0,138,108,.42)", bear: "rgba(255,107,74,.30)", mitigated: "rgba(139,154,150,.22)",
  bos: "#a9b6b2", choch: "#4fd1a8", fib: "rgba(139,154,150,.55)",
};
const FIB_COL = { 0.786: "#7fd8bb", 0.705: "#ff8f72", 0.618: "#4fd1a8", 0.5: "#00a37f", 0.382: "#a9b6b2" };

let P = { market: "gold", tf: "15m", srTf: "1h", smcTf: "chart", sr: true, smc: true, ema: true, bot: true, srVer: "original", smcVer: "original" };
const VERS = [["original", "Original"], ["improved", "Improved"]];
try { P = { ...P, ...JSON.parse(localStorage.getItem("deskChart") || "{}") }; } catch (e) { /* defaults */ }
const save = () => { try { localStorage.setItem("deskChart", JSON.stringify(P)); } catch (e) { /* fine */ } };

const g1 = new Map();               // gold minute candles by time
let g1since = 0;
const mx = {}, mxsince = {};        // other markets: minute prices by time
let S = null;                       // the main script's last data
window.deskQuery = () => `?g1since=${g1since}${P.market !== "gold" ? `&mkt=${P.market}&mxsince=${mxsince[P.market] || 0}` : ""}`;

// ---------------------------------------------------------------- candles on any timeframe
function agg(rows, tf) {
  const ms = tf * MIN, out = [];
  for (const r of rows) {
    const b = Math.floor(r.t / ms) * ms, last = out[out.length - 1];
    if (last && last.t === b) { last.h = Math.max(last.h, r.h); last.l = Math.min(last.l, r.l); last.c = r.c; }
    else out.push({ t: b, o: r.o, h: r.h, l: r.l, c: r.c });
  }
  return out;
}
const rowsOf = (arr) => (arr || []).map(([t, o, h, l, c]) => ({ t, o, h, l, c }));
function candles(tf) {
  if (P.market !== "gold") {
    const pts = [...(mx[P.market] || new Map()).entries()].sort((a, b) => a[0] - b[0]).map(([t, p]) => ({ t, o: p, h: p, l: p, c: p }));
    return agg(pts, tf);
  }
  const own = agg([...g1.values()].sort((a, b) => a.t - b.t), tf);
  const m = S?.data?.map || {};
  let back = [];
  if (tf === 15) back = rowsOf(m.m15_recent);
  else if (tf === 60) back = rowsOf(m.h1_recent);
  else if (tf === 240) back = agg(rowsOf(m.h1_recent), 240);
  const first = own.length ? own[0].t : Infinity;
  return [...back.filter((x) => x.t < first), ...own];
}
const tfMin = (name) => (name === "chart" ? TFS.find((x) => x[0] === P.tf)[1] : TFS.find((x) => x[0] === name)[1]);

// ---------------------------------------------------------------- drawing: boxes, bands, segments and labels on the price pane
class Overlay {
  constructor() { this.items = { bands: [], boxes: [], segs: [], labels: [] }; this.times = []; }
  attached({ chart, series, requestUpdate }) { this.chart = chart; this.series = series; this.req = requestUpdate; }
  detached() {}
  set(items, times) { this.items = items; this.times = times; this.req?.(); }
  updateAllViews() {}
  x(t) {                           // a time in ms to an x on the chart, at the candle that holds it
    const ts = this.times;
    if (!ts.length) return null;
    if (t === Infinity) { const x = this.chart.timeScale().timeToCoordinate(ts[ts.length - 1]); return x === null ? null : x + 6; }
    let lo = 0, hi = ts.length - 1, s = Math.floor(t / 1000);
    if (s < ts[0]) return this.chart.timeScale().timeToCoordinate(ts[0]);
    while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (ts[mid] <= s) lo = mid; else hi = mid - 1; }
    return this.chart.timeScale().timeToCoordinate(ts[lo]);
  }
  y(p) { return this.series.priceToCoordinate(p); }
  paneViews() {
    const self = this;
    const view = (z, fn) => ({ zOrder: () => z, renderer: () => ({ draw: (target) => target.useMediaCoordinateSpace(({ context, mediaSize }) => fn(context, mediaSize)) }) });
    return [
      view("bottom", (ctx, size) => {
        for (const b of self.items.bands) {
          const y1 = self.y(b.top), y2 = self.y(b.bottom);
          if (y1 === null || y2 === null) continue;
          ctx.fillStyle = b.fill; ctx.fillRect(0, y1, size.width, Math.max(1, y2 - y1));
          ctx.strokeStyle = b.line; ctx.lineWidth = 1;
          ctx.beginPath(); ctx.moveTo(0, y1 + 0.5); ctx.lineTo(size.width, y1 + 0.5); ctx.moveTo(0, y2 + 0.5); ctx.lineTo(size.width, y2 + 0.5); ctx.stroke();
        }
        for (const b of self.items.boxes) {
          const x1 = self.x(b.t0), x2 = self.x(b.t1), y1 = self.y(b.top), y2 = self.y(b.bottom);
          if (x1 === null || x2 === null || y1 === null || y2 === null) continue;
          ctx.fillStyle = b.fill; ctx.fillRect(x1, y1, Math.max(2, x2 - x1), Math.max(1, y2 - y1));
          if (b.label && x2 - x1 > 28) {
            ctx.fillStyle = "rgba(238,243,241,.75)"; ctx.font = "600 11px Archivo, sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
            ctx.fillText(b.label, (x1 + x2) / 2, (y1 + y2) / 2);
          }
        }
      }),
      view("top", (ctx) => {
        for (const s of self.items.segs) {
          const x1 = self.x(s.t0), x2 = self.x(s.t1), y = self.y(s.price);
          if (x1 === null || x2 === null || y === null) continue;
          ctx.strokeStyle = s.color; ctx.lineWidth = s.width || 1; ctx.setLineDash(s.dash || []);
          ctx.beginPath(); ctx.moveTo(x1, Math.round(y) + 0.5); ctx.lineTo(x2, Math.round(y) + 0.5); ctx.stroke(); ctx.setLineDash([]);
          if (s.label) {
            ctx.fillStyle = s.color; ctx.font = "500 11px Archivo, sans-serif"; ctx.textBaseline = "bottom";
            ctx.textAlign = s.labelAt === "right" ? "left" : "center";
            ctx.fillText(s.label, s.labelAt === "right" ? x2 + 6 : (x1 + x2) / 2, y - 2);
          }
        }
      }),
    ];
  }
}

// ---------------------------------------------------------------- chart
let chart, series, ema21, ema240, overlay, priceLines = [], shown = [];
function build() {
  chart = LightweightCharts.createChart($("gold"), {
    autoSize: true,
    layout: { background: { color: "#000000" }, textColor: COL.muted, fontFamily: "Archivo, system-ui, sans-serif", fontSize: 12 },
    grid: { vertLines: { color: "#0c1110" }, horzLines: { color: "#0c1110" } },
    rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.14, bottom: 0.06 } },
    timeScale: { borderVisible: false, timeVisible: true, secondsVisible: false, rightOffset: 24, barSpacing: 7 },
    crosshair: { mode: 0, vertLine: { color: COL.faint, style: 3, labelBackgroundColor: "#1a2321" }, horzLine: { color: COL.faint, style: 3, labelBackgroundColor: "#1a2321" } },
    localization: { timeFormatter: (t) => new Date(t * 1000).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Europe/London" }) },
  });
  series = chart.addCandlestickSeries({ upColor: COL.up, downColor: COL.down, borderVisible: false, wickUpColor: COL.up, wickDownColor: COL.down, priceLineColor: COL.muted, priceLineStyle: 2 });
  ema21 = chart.addLineSeries({ color: "rgba(79,209,168,.85)", lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
  ema240 = chart.addLineSeries({ color: "rgba(255,107,74,.85)", lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
  overlay = new Overlay();
  series.attachPrimitive(overlay);
  chart.subscribeCrosshairMove((param) => legend(param?.seriesData?.get(series)));
}

let ind = null;          // the last indicator results, for the legend
function draw(fast = false) {
  if (!S?.data) return;
  if (!chart) build();
  const tf = tfMin("chart");
  const cs = candles(tf);
  const bars = cs.map((x) => ({ time: x.t / 1000, open: x.o, high: x.h, low: x.l, close: x.c }));
  const sameShape = fast && shown.length && bars.length === shown.length && bars[bars.length - 1]?.time === shown[shown.length - 1]?.time;
  if (sameShape) series.update(bars[bars.length - 1]);
  else series.setData(bars);
  shown = bars;
  const times = bars.map((b) => b.time);
  // EMAs on the chart's own timeframe
  const e21 = ema(cs, 21), e240 = ema(cs, 240);
  const line = (vals) => cs.map((x, i) => (vals[i] === null ? null : { time: x.t / 1000, value: vals[i] })).filter(Boolean);
  ema21.setData(P.ema ? line(e21) : []); ema240.setData(P.ema ? line(e240) : []);
  // the two scripts, each on its own timeframe
  const items = { bands: [], boxes: [], segs: [] };
  ind = { e21: e21[e21.length - 1], e240: e240[e240.length - 1], sr: null, smc: null };
  const last = cs[cs.length - 1];
  if (P.sr && last) {
    const src = (P.srTf === "chart" ? cs : candles(tfMin(P.srTf))).slice(-MAX_BARS);
    const chs = P.srVer === "improved" ? srChannelsV2(src) : srChannels(src);
    ind.sr = chs.length;
    for (const ch of chs) {
      const res = ch.bottom > last.c, sup = ch.top < last.c;
      items.bands.push({ top: ch.top, bottom: ch.bottom, fill: res ? COL.res : sup ? COL.sup : COL.inCh, line: res ? COL.resLine : sup ? COL.supLine : COL.inLine });
    }
  }
  if (P.smc && last) {
    const src = (P.smcTf === "chart" ? cs : candles(tfMin(P.smcTf))).slice(-MAX_BARS);
    if (src.length > 12) {
      const r = (P.smcVer === "improved" ? smcV2 : smc)(src, { fibs: [0.618, 0.5] }), T = (i) => src[Math.max(0, Math.min(src.length - 1, i))].t;
      ind.smc = r;
      for (const g of r.gaps) {
        items.boxes.push({ t0: T(g.from), t1: Infinity, top: g.top, bottom: g.bottom, label: "FVG",
                           fill: g.touched !== null ? COL.mitigated : g.d > 0 ? COL.bull : COL.bear });
      }
      for (const b of r.breaks) items.segs.push({ t0: T(b.from), t1: T(b.to), price: b.price, color: b.kind === "CHoCH" ? COL.choch : COL.bos, label: b.kind });
      const s = r.structure;
      items.segs.push({ t0: T(s.hs), t1: Infinity, price: s.high, color: COL.petrol, width: 2 });
      items.segs.push({ t0: T(s.ls), t1: Infinity, price: s.low, color: COL.petrol, width: 2 });
      for (const f of r.fibs) items.segs.push({ t0: T(f.from), t1: Infinity, price: f.price, color: FIB_COL[f.f] || COL.fib, dash: [4, 3], labelAt: "right", label: `${f.f} (${f.price.toFixed(2)})` });
    }
  }
  overlay.set(items, times);
  // the bot's own trades and open position, on gold
  for (const l of priceLines) series.removePriceLine(l);
  priceLines = [];
  const marks = [];
  const d = S.data;
  if (P.bot) {
    const tradeLines = (t) => {
      priceLines.push(series.createPriceLine({ price: t.entry, color: COL.up, lineWidth: 2, title: "entry", axisLabelVisible: true }));
      priceLines.push(series.createPriceLine({ price: t.stop, color: COL.down, lineWidth: 2, title: "stop", axisLabelVisible: true }));
      if (t.target != null) priceLines.push(series.createPriceLine({ price: t.target, color: COL.up, lineWidth: 2, lineStyle: 2, title: "target", axisLabelVisible: true }));
    };
    if (P.market === "gold") {
      if (d.map?.trade?.dir) tradeLines(d.map.trade);
      const t0 = cs.length ? cs[0].t : 0, ms = tf * MIN, bucket = (t) => Math.floor(t / ms) * ms / 1000, have = new Set(times);
      for (const r of (d.reads || []).filter((r) => r.variant === "v1_pullback")) {
        const ti = Date.parse(r.t);
        if (ti >= t0) marks.push({ time: bucket(ti), position: r.d > 0 ? "belowBar" : "aboveBar", color: COL.up, shape: r.d > 0 ? "arrowUp" : "arrowDown", text: "Read" });
        if (r.done && Date.parse(r.closed) >= t0) marks.push({ time: bucket(Date.parse(r.closed)), position: "inBar", color: r.R > 0 ? COL.up : COL.down, shape: "circle", text: `${r.R > 0 ? "+" : ""}${r.R.toFixed(2)}R` });
      }
      for (const j of S.journal || []) {
        if (!["trend", "inside_day", "h4_trend"].includes(j.strategy || "trend") || !j.entry_time) continue;
        const te = Date.parse(j.entry_time), tx = Date.parse(j.exit_time);
        if (te >= t0) marks.push({ time: bucket(te), position: j.dir > 0 ? "belowBar" : "aboveBar", color: COL.text, shape: j.dir > 0 ? "arrowUp" : "arrowDown", text: S.label(j.strategy) });
        if (tx >= t0) marks.push({ time: bucket(tx), position: "inBar", color: j.r > 0 ? COL.up : COL.down, shape: "square", text: `${j.r > 0 ? "+" : ""}${j.r}R` });
      }
      series.setMarkers(marks.filter((m) => have.has(m.time)).sort((a, b) => a.time - b.time));
    } else {
      for (const t of (d.others || []).filter((t) => t.market === P.market)) tradeLines(t);
      series.setMarkers([]);
    }
  } else series.setMarkers([]);
  if (!fast) toolbar();
  legend();
}

// ---------------------------------------------------------------- legend, toolbar, markets
const fmt = (v, dp = 2) => (v == null ? "–" : Number(v).toLocaleString("en-US", { minimumFractionDigits: dp, maximumFractionDigits: dp }));
function market() {
  if (P.market === "gold") return { id: "gold", name: "Gold spot / US dollar", src: "Swissquote", dp: 2 };
  const m = (S?.data?.watch || []).find((w) => w.id === P.market);
  return m ? { ...m, src: m.src === "sq" ? "Swissquote" : m.src === "cb" ? "Coinbase" : "Yahoo" } : { id: P.market, name: P.market, dp: 2 };
}
function legend(bar) {
  const b = bar || shown[shown.length - 1];
  const m = market(), dp = m.dp ?? 2;
  if (!b) { $("tvlegend").innerHTML = `<div class="row"><span class="sym">${m.name} · ${P.tf}</span>Waiting for candles</div>`; return; }
  const col = b.close >= b.open ? COL.up : COL.down;
  const ch = b.close - b.open;
  const rows = [`<div class="row"><span class="sym">${m.name} · ${P.tf} · ${m.src || ""}</span>`
    + `O <b style="color:${col}">${fmt(b.open, dp)}</b> H <b style="color:${col}">${fmt(b.high, dp)}</b> L <b style="color:${col}">${fmt(b.low, dp)}</b> C <b style="color:${col}">${fmt(b.close, dp)}</b> `
    + `<b style="color:${col}">${ch >= 0 ? "+" : ""}${fmt(ch, dp)}</b></div>`];
  if (P.sr) rows.push(`<div class="row">S/R channels ${P.srVer === "improved" ? "improved (1 ATR wide, 2+ pivots, rejections)" : "10 High/Low 5 1 6 290"} · ${P.srTf === "chart" ? P.tf : P.srTf} <b>${ind?.sr ?? 0} shown</b></div>`);
  if (P.smc) {
    const s = ind?.smc?.structure, lb = ind?.smc?.breaks?.at(-1);
    rows.push(`<div class="row">SMC structures and FVG${P.smcVer === "improved" ? " improved (swings, gaps over 0.1 ATR)" : ""} · ${P.smcTf === "chart" ? P.tf : P.smcTf} `
      + (s ? `<b style="color:${s.dir === 2 ? COL.up : s.dir === 1 ? COL.down : COL.muted}">${s.dir === 2 ? "bullish" : s.dir === 1 ? "bearish" : "forming"}</b>` : "")
      + (lb ? ` · last ${lb.kind} ${lb.d > 0 ? "up" : "down"} at ${fmt(lb.price, dp)}` : "") + `</div>`);
  }
  if (P.ema) rows.push(`<div class="row">EMA 21 <b style="color:${COL.up}">${fmt(ind?.e21, dp)}</b> EMA 240 <b style="color:${COL.down}">${fmt(ind?.e240, dp)}</b></div>`);
  $("tvlegend").innerHTML = rows.join("");
}
function toolbar() {
  $("tfs").innerHTML = TFS.map(([n]) => `<button type="button" data-tf="${n}" aria-pressed="${n === P.tf}">${n}</button>`).join("");
  for (const [id, key] of [["tf-sr", "srTf"], ["tf-smc", "smcTf"]]) {
    $(id).innerHTML = IND_TFS.map(([v, l]) => `<option value="${v}"${P[key] === v ? " selected" : ""}>${l}</option>`).join("");
  }
  for (const [id, key] of [["ver-sr", "srVer"], ["ver-smc", "smcVer"]]) {
    $(id).innerHTML = VERS.map(([v, l]) => `<option value="${v}"${P[key] === v ? " selected" : ""}>${l}</option>`).join("");
  }
  $("on-sr").checked = P.sr; $("on-smc").checked = P.smc; $("on-ema").checked = P.ema; $("on-bot").checked = P.bot;
  const d = S.data, ms = [{ id: "gold", name: "Gold", price: d.price, dp: 2, open: !d.closed }, ...(d.watch || [])];
  $("markets").innerHTML = ms.map((m) => `<button type="button" data-id="${m.id}" aria-pressed="${m.id === P.market}">${m.name}`
    + `<small>${m.price ? Number(m.price).toFixed(m.dp ?? 2) : "–"}${m.open === false ? " · shut" : ""}</small></button>`).join("");
  $("gold-h").textContent = market().name;
  $("goldprice").textContent = P.market === "gold" ? fmt(d.price) : fmt(ms.find((m) => m.id === P.market)?.price, market().dp);
  const m = d.map || {}, read = [];
  if (P.market === "gold") {
    read.push(`Daily trend <b>${m.trend > 0 ? "up" : m.trend < 0 ? "down" : "none"}</b>`);
    if (m.atr_h1) read.push(`Hourly ATR <b>${fmt(m.atr_h1)}</b>`);
    if (d.spread != null) read.push(`Spread <b>${fmt(d.spread)}</b>`);
    const next = (m.news || []).map((e) => ({ ...e, t: Date.parse(e.t) })).filter((e) => e.t > Date.now()).sort((a, b) => a.t - b.t)[0];
    if (next) read.push(`Next release <b>${next.title}</b>, ${new Date(next.t).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Europe/London" })}`);
    read.push("1m and 5m history starts when the Sentinel began sampling every 10 seconds");
  } else {
    read.push("Built from the Sentinel's minute prices since 3 Dec 2026, so each candle's high and low are the minute closes, and history grows from there");
  }
  $("read").innerHTML = read.map((x) => `<span>${x}</span>`).join("");
}
$("tfs").addEventListener("click", (e) => { const t = e.target.closest("button")?.dataset.tf; if (t) { P.tf = t; save(); shown = []; draw(); chart.timeScale().scrollToRealTime(); } });
$("markets").addEventListener("click", (e) => {
  const id = e.target.closest("button")?.dataset.id;
  if (!id || id === P.market) return;
  P.market = id; save(); shown = []; draw(); window.deskRefresh?.();
});
for (const [id, key] of [["on-sr", "sr"], ["on-smc", "smc"], ["on-ema", "ema"], ["on-bot", "bot"]]) $(id).addEventListener("change", (e) => { P[key] = e.target.checked; save(); draw(); });
for (const [id, key] of [["tf-sr", "srTf"], ["tf-smc", "smcTf"], ["ver-sr", "srVer"], ["ver-smc", "smcVer"]]) $(id).addEventListener("change", (e) => { P[key] = e.target.value; save(); draw(); });

// ---------------------------------------------------------------- data from the main script, and live ticks
function ingest() {
  S = window.deskState;
  if (!S?.data) return;
  for (const [t, o, h, l, c] of S.data.g1 || []) g1.set(t, { t, o, h, l, c });
  if (S.data.g1?.length) g1since = S.data.g1[S.data.g1.length - 1][0];
  if (P.market !== "gold" && S.data.mx?.length) {
    const m = (mx[P.market] ||= new Map());
    for (const [t, p] of S.data.mx) m.set(t, p);
    mxsince[P.market] = S.data.mx[S.data.mx.length - 1][0];
  }
  draw();
}
window.addEventListener("deskdata", ingest);
if (window.deskState) ingest();

// A trade selected in the history: its market, a timeframe that fits it, the span it was
// open, and lines at its entry and exit.
let focusLines = [];
window.deskFocus = (mkt, t0, t1, trade) => {
  if (!S?.data) return;
  const known = mkt === "gold" || (S.data.watch || []).some((w) => w.id === mkt);
  const span = Math.max(t1 - t0, MIN);
  P.market = known ? mkt : "gold";
  P.tf = span < 3 * 60 * MIN ? "5m" : span < 24 * 60 * MIN ? "15m" : span < 5 * 24 * 60 * MIN ? "1h" : "4h";
  save(); shown = [];
  draw();
  if (P.market !== "gold") window.deskRefresh?.();
  for (const l of focusLines) series.removePriceLine(l);
  focusLines = [];
  if (trade?.entry != null) focusLines.push(series.createPriceLine({ price: trade.entry, color: COL.text, lineWidth: 1, lineStyle: 1, title: "selected entry", axisLabelVisible: true }));
  if (trade?.exit != null) focusLines.push(series.createPriceLine({ price: trade.exit, color: trade.r > 0 ? COL.up : COL.down, lineWidth: 1, lineStyle: 1, title: `exit ${trade.r > 0 ? "+" : ""}${trade.r.toFixed(2)}R`, axisLabelVisible: true }));
  const pad = span * 0.6 + tfMin("chart") * MIN * 10;
  try { chart.timeScale().setVisibleRange({ from: Math.floor((t0 - pad) / 1000), to: Math.floor((t1 + pad) / 1000) }); } catch (e) { /* outside the history: leave the view */ }
};

async function tick() {
  if (document.hidden || P.market !== "gold" || !window.deskKey || !S) return;
  try {
    const r = await fetch("/desk/tick", { headers: { "x-desk-key": window.deskKey }, cache: "no-store" });
    if (!r.ok) return;
    const q = await r.json();
    if (!(q.price > 0) || Date.now() - q.ts > 15 * MIN) return;
    const t = Math.floor(q.ts / MIN) * MIN, row = g1.get(t);
    if (row) { row.h = Math.max(row.h, q.price); row.l = Math.min(row.l, q.price); row.c = q.price; }
    else g1.set(t, { t, o: q.price, h: q.price, l: q.price, c: q.price });
    S.data.price = q.price;
    draw(true);                    // candles and every indicator, on the forming candle
    $("goldprice").innerHTML = `${fmt(q.price)}${q.bid != null ? ` <small class="muted" style="font-size:13px;font-weight:500">spread ${fmt(q.ask - q.bid)}</small>` : ""}`;
  } catch (e) { /* the next tick tries again */ }
}
setInterval(tick, 3000);
