// The Sentinel: the bot's always-on reading of gold between hourly runs.
//
// A Durable Object that wakes itself every minute with its own alarm (no cron
// trigger needed; GET /admin/brain starts it if it has ever stopped). It reads spot gold
// (gold-api.com, free, no key), keeps three days of minute prices in its own
// SQLite storage, builds 15-minute candles from them and runs the SMC structure
// logic of round 43 (research/srsmc_lab.py) on them live. Against the map the
// hourly run publishes (brain.json: hourly S/R channels, structure, open fair
// value gaps, previous day's range, daily trend, the open trade, the news) it
// reacts as things happen:
//
//   approach    price is nearing a level that matters
//   break       price has gone through a level
//   rejection   price traded into a level and was pushed back out
//   structure   a 15-minute BOS or CHoCH has just printed
//   shock       a sudden move against the hourly ATR
//   news        a release is due, and how gold took it
//   trade       the open trade is near or at its stop, target or entry
//
// It also drives the member alerts. state.json is read through the GitHub API
// every minute (ETag, so an unchanged file costs nothing), and every price that
// would make the trade watch post (a fill, stop, partial, target, or a breakout's
// next whole R) is checked against live prices in every market. When one is
// crossed, the trade watch (watch.yml, GH_TOKEN) is started just after that
// 5-minute candle closes, so the member alert follows within a minute or two
// instead of waiting for the next scheduled watch.
//   session     a short read at the London and New York opens
//
// Every event of one minute goes into one post to the BRAIN_WEBHOOK channel.
// The hourly signal run still makes every trade decision; this reads, warns and
// wakes it early.

import { DurableObject } from "cloudflare:workers";
import { candles15, smcStructure } from "./sentinel_logic.js";
import { WATCH, openTrades, quote, wakeLevels } from "./watch.js";
import { POSTED, assess, newObs, settle, summarise, trackObs } from "./reads.js";

const PRICE_URL = "https://api.gold-api.com/price/XAU";                 // fallback: one price, about once a minute
const SQ_URL = "https://forex-data-feed.swissquote.com/public-quotes/bboquotes/instrument/XAU/USD";   // bid and ask, live

// Spot gold now: Swissquote's public bid and ask (its tightest spread profile), else gold-api.
export async function goldQuote() {
  try {
    const r = await fetch(SQ_URL, { headers: { "User-Agent": "lumnfx-sentinel" } });
    const d = await r.json();
    const q = d.map((x) => ({ ts: x.ts, ...x.spreadProfilePrices.reduce((a, b) => (b.ask - b.bid < a.ask - a.bid ? b : a)) }))
      .sort((a, b) => b.ts - a.ts)[0];
    if (q && q.bid > 0 && q.ask >= q.bid) return { price: (q.bid + q.ask) / 2, bid: q.bid, ask: q.ask, ts: q.ts, source: "swissquote" };
  } catch (e) { /* fall back */ }
  const r = await fetch(PRICE_URL, { headers: { "User-Agent": "lumnfx-sentinel" } });
  const d = await r.json();
  return { price: Number(d.price), bid: null, ask: null, ts: Date.parse(d.updatedAt), source: "gold-api" };
}
const MAP_URL = "https://raw.githubusercontent.com/hbw2tm857h-beep/xau/main/brain.json";
const API_FILE = "https://api.github.com/repos/hbw2tm857h-beep/xau/contents/";
const WAKE_AFTER_CLOSE = 45_000;       // Twelve Data has the 5-minute candle by then
const WATCH_DISPATCH = "https://api.github.com/repos/hbw2tm857h-beep/xau/actions/workflows/watch.yml/dispatches";
const MIN = 60_000;
const KEEP_MIN = 3 * 24 * 60;          // minute prices kept
const STALE_MIN = 15;                  // a quote older than this means the market is shut
const MAP_EVERY = 10 * MIN;
const APPROACH_ATR = 0.35, BREAK_ATR = 0.1, REJECT_ATR = 0.15, SHOCK_ATR = 0.8;
const COOLDOWN = { approach: 180, break: 120, rejection: 120, shock: 30, trade: 120 };   // minutes, per level or kind
const QUIET_LOW = 10 * MIN;            // approach notes: at most one post every 10 minutes

const fmt = (x) => Number(x).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const zone = (l) => (l.lo === l.hi ? fmt(l.lo) : `${fmt(l.lo)}-${fmt(l.hi)}`);
const word = (d) => (d > 0 ? "up" : d < 0 ? "down" : "flat");

export class Brain extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec("CREATE TABLE IF NOT EXISTS m1 (t INTEGER PRIMARY KEY, p REAL)");
    // gold's 1-minute candles from the 10-second samples, for the desk chart
    this.sql.exec("CREATE TABLE IF NOT EXISTS g1 (t INTEGER PRIMARY KEY, o REAL, h REAL, l REAL, c REAL)");
    // observations and reads (src/reads.js); done = 1 once settled, u = when last changed
    this.sql.exec("CREATE TABLE IF NOT EXISTS rec (id TEXT PRIMARY KEY, kind TEXT, variant TEXT, done INTEGER, u INTEGER, data TEXT)");
    // minute prices for every other market on the watchlist (src/watch.js)
    this.sql.exec("CREATE TABLE IF NOT EXISTS mx (sym TEXT, t INTEGER, p REAL, PRIMARY KEY (sym, t))");
  }

  // The heartbeat: tick, then book the next minute. A failed tick never stops it.
  // The heartbeat, every 10 seconds: sample gold into the minute's candle (open, high, low,
  // close), and once a minute run the full tick. A failed beat never stops it.
  async alarm() {
    const now = Date.now();
    try {
      let q = null;
      try { q = await goldQuote(); } catch (e) { /* the tick tries again */ }
      if (q && now - q.ts < STALE_MIN * MIN) this.sampleGold(q.price, now);
      const minute = Math.floor(now / MIN) * MIN;
      if (minute > ((await this.ctx.storage.get("lastFull")) || 0)) {
        await this.ctx.storage.put("lastFull", minute);
        await this.tick(now, q);
      }
    } finally { await this.ctx.storage.setAlarm(Date.now() + 10_000); }
  }

  sampleGold(p, now) {
    const minute = Math.floor(now / MIN) * MIN;
    const row = this.sql.exec("SELECT o, h, l FROM g1 WHERE t = ?", minute).toArray()[0];
    if (row) this.sql.exec("UPDATE g1 SET h = ?, l = ?, c = ? WHERE t = ?", Math.max(row.h, p), Math.min(row.l, p), p, minute);
    else this.sql.exec("INSERT INTO g1 (t, o, h, l, c) VALUES (?, ?, ?, ?, ?)", minute, p, p, p, p);
  }

  async fetch(req) {
    const url = req ? new URL(req.url) : null;
    // Any request re-arms a heartbeat that has stopped (it once stayed down for a week while
    // only /export was being called), so the log export and the trade watch both revive it.
    if (!(await this.ctx.storage.getAlarm())) await this.ctx.storage.setAlarm(Date.now() + 1_000);
    // POST /admin/brain/dispatch-test: start the trade watch once, to check GH_TOKEN
    if (url?.pathname === "/admin/brain/dispatch-test" && req.method === "POST") {
      return Response.json({ github_status: await this.dispatch() });
    }
    // /desk-data (reached through /desk/api with the desk key): what the paper desk page draws
    if (url?.pathname === "/desk-data") {
      const q = url.searchParams;
      return Response.json(await this.deskData(Number(q.get("g1since") || 0), q.get("mkt") || "", Number(q.get("mxsince") || 0)));
    }
    // GET /admin/brain/export?since=<ms>: settled observations and reads, for sentinel_log.py
    if (url?.pathname === "/admin/brain/export") {
      const since = Number(url.searchParams.get("since") || 0);
      const rows = this.sql.exec("SELECT kind, u, data FROM rec WHERE done = 1 AND u > ? ORDER BY u LIMIT 2000", since).toArray()
        .map((r) => ({ kind: r.kind, u: r.u, ...JSON.parse(r.data), _hi: undefined, _lo: undefined }));
      return Response.json({ now: Date.now(), rows });
    }
    const st = (await this.ctx.storage.get("st")) || {};
    const rows = this.sql.exec("SELECT COUNT(*) AS n, MAX(t) AS t FROM m1").toArray()[0];
    const open = this.sql.exec("SELECT kind, COUNT(*) AS n FROM rec WHERE done = 0 GROUP BY kind").toArray();
    return Response.json({ minutes_stored: rows.n, last_minute: rows.t && new Date(rows.t).toISOString(), ...st, map: undefined,
                           map_generated: st.map?.generated, levels: st.map?.levels?.length,
                           open: Object.fromEntries(open.map((r) => [r.kind, r.n])), record: summarise(this.closedReads()) });
  }

  priceAt(t) {
    const r = this.sql.exec("SELECT p FROM m1 WHERE t <= ? ORDER BY t DESC LIMIT 1", t).toArray()[0];
    return r ? r.p : null;
  }

  recent(st, key, minutes, now) {
    const t = st.sent[key];
    return t && now - t < minutes * MIN;
  }

  async tick(now = Date.now(), pre = null) {
    const st = (await this.ctx.storage.get("st")) || {};
    st.sent ||= {}; st.lv ||= {}; st.log ||= [];
    const events = [];
    let quote;
    try {
      quote = pre || (await goldQuote());
    } catch (e) {
      st.fail = (st.fail || 0) + 1;
      await this.ctx.storage.put("st", st);
      return;
    }
    const p = Number(quote.price);
    const fresh = now - quote.ts < STALE_MIN * MIN;
    st.spread = quote.ask != null ? +(quote.ask - quote.bid).toFixed(3) : null;
    st.source = quote.source;
    if (!Number.isFinite(p) || !fresh) {
      st.closed = true; st.fail = 0;
      // gold is shut, but crypto trades run through the weekend: keep their alerts live
      const m = Math.floor(now / MIN) * MIN;
      await this.watchAll(st, m, now);
      await this.checkWakes(st, null, now);
      await this.ctx.storage.put("st", st);
      return;
    }
    const reopened = st.closed;
    st.closed = false; st.fail = 0; st.price = p; st.at = new Date(now).toISOString();
    const minute = Math.floor(now / MIN) * MIN;
    const prevRow = this.sql.exec("SELECT t, p FROM m1 WHERE t < ? ORDER BY t DESC LIMIT 1", minute).toArray()[0];
    const prev = prevRow && minute - prevRow.t <= 2 * MIN ? prevRow.p : null;   // the minute before, if there was one
    this.sql.exec("INSERT OR REPLACE INTO m1 (t, p) VALUES (?, ?)", minute, p);
    this.sql.exec("DELETE FROM m1 WHERE t < ?", minute - KEEP_MIN * MIN);
    this.sql.exec("DELETE FROM g1 WHERE t < ?", minute - 7 * 24 * 60 * MIN);

    // the map from the hourly run
    const fresh_map = await this.ghFile(st, "brain.json");
    if (fresh_map) { st.map = fresh_map; st.mapAt = now; }
    else if (!st.map || !st.mapAt || now - st.mapAt > MAP_EVERY) {
      try {
        const r = await fetch(`${MAP_URL}?t=${minute}`, { headers: { "Cache-Control": "no-cache" } });
        if (r.ok) { st.map = await r.json(); st.mapAt = now; }
      } catch (e) { /* keep the last map */ }
    }
    const map = st.map || { levels: [], news: [], atr_h1: 10, trend: 0, structure: {} };
    const atr = map.atr_h1 || 10;

    // 15-minute structure, live
    const rows = this.sql.exec("SELECT t, p FROM m1 WHERE t >= ? ORDER BY t", minute - 2 * 24 * 60 * MIN).toArray();
    const c15 = candles15(rows, now);
    const smc = smcStructure(c15);
    const last = smc[smc.length - 1];
    st.m15 = last ? { dir: last.dir, high: last.high, low: last.low } : null;
    let turn = null;     // a 15-minute BOS or CHoCH on the candle that has just closed
    if (last?.ev && c15.length > 40 && c15[c15.length - 1].t > (st.lastStructT || 0)) {
      st.lastStructT = c15[c15.length - 1].t;
      const e = last.ev;
      turn = { ...e, low: last.low, high: last.high };
      const meaning = e.kind === "CHoCH"
        ? `the first sign of a turn ${word(e.d)} on the 15-minute chart`
        : `the 15-minute move ${word(e.d)} carries on`;
      const withTrend = map.trend && e.d === map.trend ? ", with the daily trend" : map.trend ? ", against the daily trend" : "";
      // the script prints a BOS on every candle of a run, so BOS posts wait two hours
      if (e.kind === "CHoCH" || !this.recent(st, `bos:${e.d}`, 120, now)) {
        if (e.kind === "BOS") st.sent[`bos:${e.d}`] = now;
        events.push({ kind: "structure", pri: 2, text: `15-minute ${e.kind} ${word(e.d)} through ${fmt(e.level)}: ${meaning}${withTrend}.` });
      }
    }
    // a short-term turn: the closed 15-minute candle closes beyond the extreme of the three before it
    const k = c15.length - 1;
    if (!turn && k >= 4 && c15[k].t > (st.lastTurnT || 0)) {
      st.lastTurnT = c15[k].t;
      const prev = c15.slice(k - 3, k), four = c15.slice(k - 3, k + 1);
      if (c15[k].c > Math.max(...prev.map((x) => x.h))) turn = { d: 1, kind: "turn", low: Math.min(...four.map((x) => x.l)), high: c15[k].h };
      else if (c15[k].c < Math.min(...prev.map((x) => x.l))) turn = { d: -1, kind: "turn", low: c15[k].l, high: Math.max(...four.map((x) => x.h)) };
    }

    // costs: how far price jumps minute to minute (by UTC hour and around news), and how far
    // past a level the first minute beyond it lands (an upper bound on a stop order's slippage)
    this.trackCosts(st, map, p, prev, now, atr);

    // levels
    const seen = new Set();
    for (const lv of map.levels || []) {
      seen.add(lv.id);
      const pos = p > lv.hi ? 1 : p < lv.lo ? -1 : 0;
      const m = (st.lv[lv.id] ||= { side: pos, touch: null });
      const dist = pos > 0 ? p - lv.hi : pos < 0 ? lv.lo - p : 0;
      const ctx = this.context(lv, m.side || pos, map);
      if (pos === 0 || (m.touch === null && m.side && pos === m.side && dist < 0.02 * atr)) {
        if (!m.touch) m.touch = { t: now, from: m.side };
        m.last = { t: now, from: m.side };          // kept after a rejection clears m.touch: entry reads use it
      } else if (m.side && pos !== m.side && dist > BREAK_ATR * atr) {
        if (!this.recent(st, `break:${lv.id}`, COOLDOWN.break, now)) {
          st.sent[`break:${lv.id}`] = now;
          events.push({ kind: "break", pri: 2, text: `Broke ${word(pos)} through the ${lv.label} at ${zone(lv)}${ctx.breakNote}.` });
        }
        m.broke = { t: now, d: pos };
        m.side = pos; m.touch = null;
      } else if (m.touch && pos === m.touch.from && dist > REJECT_ATR * atr) {
        if (now - m.touch.t < 45 * MIN && !this.recent(st, `rejection:${lv.id}`, COOLDOWN.rejection, now)) {
          st.sent[`rejection:${lv.id}`] = now;
          events.push({ kind: "rejection", pri: 2,
            text: `Rejected at the ${lv.label} (${zone(lv)}): traded into it and is back ${pos > 0 ? "above" : "below"}${ctx.rejectNote}.` });
        }
        m.touch = null;
      } else if (pos !== 0) {
        if (!m.side) m.side = pos;
        if (m.touch && now - m.touch.t > 45 * MIN) m.touch = null;
        const before = this.priceAt(minute - 5 * MIN);
        const closing = before !== null && Math.abs(before - (pos > 0 ? lv.hi : lv.lo)) > dist;
        if (dist < APPROACH_ATR * atr && closing && !this.recent(st, `approach:${lv.id}`, COOLDOWN.approach, now)) {
          st.sent[`approach:${lv.id}`] = now;
          events.push({ kind: "approach", pri: 1,
            text: `Nearing the ${lv.label} at ${zone(lv)}, ${fmt(dist)} away${ctx.approachNote}.` });
        }
      }
    }
    for (const id of Object.keys(st.lv)) if (!seen.has(id)) delete st.lv[id];

    // proactive entry reads: settle the open ones, follow every observation, then read this turn
    events.push(...this.manageReads(p, now));
    this.trackObservations(p, now);
    if (turn) {
      const { features, plans, skip } = assess({ ...turn, m15: st.m15?.dir }, p, map, st.lv, now, atr);
      const o = newObs(turn, features, plans, skip, now);
      this.putRec(o.id, "obs", null, 0, now, o);
      for (const [v, plan] of Object.entries(plans)) {
        if (!plan || this.sql.exec("SELECT 1 FROM rec WHERE kind = 'read' AND variant = ? AND done = 0", v).toArray().length) continue;
        const r = { id: `read:${v}:${now}`, variant: v, obs: o.id, t: o.t, ...plan };
        this.putRec(r.id, "read", v, 0, now, r);
        if (v === POSTED) events.push({ kind: "read", pri: 3, text: this.readText(r, features, turn, map) });
      }
    }
    if (minute % (60 * MIN) === 0) this.sql.exec("DELETE FROM rec WHERE done = 1 AND u < ?", now - 30 * 24 * 60 * MIN);

    // every other market: prices, and the open trades the hourly run keeps for them
    events.push(...(await this.watchAll(st, minute, now)));

    // the round 47 near miss, followed live: on each live gold trend trade, add half at TP1
    this.shadowAdd(st, map, p, now);

    // sudden moves
    const p5 = this.priceAt(minute - 5 * MIN);
    if (p5 !== null && Math.abs(p - p5) > SHOCK_ATR * atr && !this.recent(st, "shock", COOLDOWN.shock, now)) {
      st.sent.shock = now;
      events.push({ kind: "shock", pri: 3,
        text: `Sudden move: ${p > p5 ? "+" : "-"}${fmt(Math.abs(p - p5))} in 5 minutes, ${(Math.abs(p - p5) / atr).toFixed(1)} times the hourly ATR.` });
    }

    // news
    for (const e of map.news || []) {
      const t = Date.parse(e.t), key = `${e.t}|${e.title}`;
      if (t - now > 0 && t - now <= 15 * MIN && !st.sent[`pre:${key}`]) {
        st.sent[`pre:${key}`] = now;
        const fp = [e.forecast && `forecast ${e.forecast}`, e.previous && `previous ${e.previous}`].filter(Boolean).join(", ");
        events.push({ kind: "news", pri: 2, text: `${e.title} is due in ${Math.round((t - now) / MIN)} minutes${fp ? ` (${fp})` : ""}. Expect a fast move and wider spreads.` });
      }
      if (now - t >= 5 * MIN && now - t <= 30 * MIN && !st.sent[`post:${key}`]) {
        const before = this.priceAt(t - MIN);
        if (before !== null) {
          st.sent[`post:${key}`] = now;
          events.push({ kind: "news", pri: 2, text: `${e.title} is out. Gold has moved ${p >= before ? "+" : "-"}${fmt(Math.abs(p - before))} since (${(Math.abs(p - before) / atr).toFixed(1)} hourly ATRs).` });
        }
      }
    }

    // the member alerts: start the trade watch once a level that makes it post is crossed
    await this.checkWakes(st, p, now);

    // the open trade
    const tr = map.trade;
    if (tr && tr.dir) {
      const pts = [["stop", tr.stop], ["target", tr.target], ...(tr.triggered ? [] : [["entry", tr.entry]])];
      for (const [name, v] of pts) {
        if (v == null) continue;
        const d = Math.abs(p - v);
        // past the level in the direction that settles it: a stop against the trade, a target or an entry for it
        const past = name === "stop" ? (p - v) * tr.dir <= 0 : (p - v) * tr.dir >= 0;
        if (past && !st.sent[`trade:hit:${name}:${v}`]) {
          st.sent[`trade:hit:${name}:${v}`] = now;
          events.push({ kind: "trade", pri: 3,
            text: `The open ${tr.dir > 0 ? "long" : "short"} has reached its ${name} (${fmt(v)}).` });
        } else if (!past && d < 0.25 * atr && !this.recent(st, `trade:near:${name}:${v}`, COOLDOWN.trade, now)) {
          st.sent[`trade:near:${name}:${v}`] = now;
          events.push({ kind: "trade", pri: 2,
            text: `The open ${tr.dir > 0 ? "long" : "short"} is ${fmt(d)} from its ${name} (${fmt(v)}).` });
        }
      }
    }

    // session opens and the market reopening
    const u = new Date(now), hm = u.getUTCHours() * 60 + u.getUTCMinutes(), day = u.toISOString().slice(0, 10);
    for (const [name, at] of [["London", 7 * 60], ["New York", 13 * 60]]) {
      if (hm >= at && hm < at + 5 && st.sent[`session:${name}`] !== day && u.getUTCDay() >= 1 && u.getUTCDay() <= 5) {
        st.sent[`session:${name}`] = day;
        events.push({ kind: "session", pri: 2, text: `${name} open. ${this.read(p, map, st.m15)}` });
      }
    }
    if (reopened) events.push({ kind: "session", pri: 2, text: `Gold is trading again. ${this.read(p, map, st.m15)}` });

    // post
    if (events.length) {
      const urgent = events.some((e) => e.pri >= 2);
      if (urgent || !st.lastPost || now - st.lastPost > QUIET_LOW) {
        await this.post(p, events, map, st.m15);
        st.lastPost = now;
        st.log = [...events.map((e) => ({ t: new Date(now).toISOString(), ...e })), ...st.log].slice(0, 50);
      }
    }
    for (const [k, t] of Object.entries(st.sent)) if (typeof t === "number" && now - t > 2 * 24 * 60 * MIN) delete st.sent[k];
    await this.ctx.storage.put("st", st);
  }

  trackCosts(st, map, p, prev, now, atr) {
    const day = new Date(now).toISOString().slice(0, 10);
    if (st.costDay && st.costDay !== day && st.costs) {
      this.putRec(`cost:${st.costDay}`, "cost", null, 1, now, { id: `cost:${st.costDay}`, day: st.costDay, buckets: st.costs });
      st.costs = {};
    }
    st.costDay = day;
    st.costs ||= {};
    if (prev === null) return;
    const jump = Math.abs(p - prev);
    const nearNews = (map.news || []).some((e) => Math.abs(now - Date.parse(e.t)) <= 10 * MIN);
    for (const key of [`h${String(new Date(now).getUTCHours()).padStart(2, "0")}`, ...(nearNews ? ["news"] : [])]) {
      const b = (st.costs[key] ||= { n: 0, sum: 0, sumsq: 0, max: 0, sum_atr: 0 });
      b.n += 1; b.sum += jump; b.sumsq += jump * jump; b.max = Math.max(b.max, jump); b.sum_atr += jump / atr;
      if (st.spread != null) { b.sn = (b.sn || 0) + 1; b.ssum = (b.ssum || 0) + st.spread; b.smax = Math.max(b.smax || 0, st.spread); }
    }
    const levels = [...(map.levels || []).map((l) => ({ kind: l.kind, label: l.label, lo: l.lo, hi: l.hi }))];
    const tr = map.trade;
    if (tr?.dir) {
      for (const [name, v] of [["trade_entry", tr.triggered ? null : tr.entry], ["trade_stop", tr.stop], ["trade_target", tr.target]]) {
        if (v != null) levels.push({ kind: name, label: name, lo: v, hi: v });
      }
    }
    for (const l of levels) {
      let d = 0, over = 0;
      if (prev <= l.hi && p > l.hi) { d = 1; over = p - l.hi; }
      else if (prev >= l.lo && p < l.lo) { d = -1; over = l.lo - p; }
      if (!d) continue;
      const id = `cross:${now}:${l.kind}:${l.lo}:${d}`;
      this.putRec(id, "cross", null, 1, now, { id, t: new Date(now).toISOString(), level_kind: l.kind, label: l.label,
        level: d > 0 ? l.hi : l.lo, d, prev, price: p, overshoot: +over.toFixed(3), overshoot_atr: +(over / atr).toFixed(4),
        near_news: nearNews });
    }
  }

  // Round 47 P2, followed live and silently: when a live gold trend trade reaches TP1 (1R),
  // a shadow add of half the position at TP1, stop at the trade's entry, target 3R. Its
  // result, in the trade's R, is kept as an "add" record; nothing is posted or traded.
  shadowAdd(st, map, p, now) {
    st.adds ||= {}; st.addsDone ||= {};           // addsDone: trades already handled, so one add each
    for (const [k, t] of Object.entries(st.addsDone)) if (now - t > 30 * 24 * 60 * MIN) delete st.addsDone[k];
    const tr = map.trade;
    const live = tr?.dir && (tr.strategy || "trend") === "trend" && tr.risk > 0;
    const key = live ? `${tr.entry}:${tr.stop}:${tr.dir}` : null;
    if (key && !st.adds[key] && !st.addsDone[key]) st.adds[key] = { d: tr.dir, entry: tr.entry, stop: tr.stop, risk: tr.risk, stage: "wait",
                                               triggered: !!tr.triggered, since: now };
    for (const [k, a] of Object.entries(st.adds)) {
      if (a.stage === "wait") {
        if ((tr && k === key && tr.triggered) || (p - a.entry) * a.d >= 0) a.triggered = true;
        const gone = k !== key;
        if (a.triggered && (p - a.stop) * a.d <= 0) { st.addsDone[k] = now; delete st.adds[k]; continue; }   // stopped before TP1
        if (a.triggered && (p - (a.entry + a.d * a.risk)) * a.d >= 0) {
          Object.assign(a, { stage: "open", px: a.entry + a.d * a.risk, target: a.entry + 3 * a.d * a.risk, opened: now });
        } else if (gone) { st.addsDone[k] = now; delete st.adds[k]; continue; }              // the trade ended first
      }
      if (a.stage === "open" && now > a.opened) {
        const hitStop = (p - a.entry) * a.d <= 0, hitTarget = (p - a.target) * a.d >= 0, old = now - a.opened > 10 * 24 * 60 * MIN;
        if (hitStop || hitTarget || old) {
          const exit = hitStop ? a.entry : hitTarget ? a.target : p;
          const R = +(0.5 * ((exit - a.px) * a.d - 0.35) / a.risk).toFixed(3);
          const id = `add:${k}:${a.opened}`;
          this.putRec(id, "add", null, 1, now, { id, trade: k, d: a.d, entry: a.entry, risk: a.risk, px: a.px, exit,
            how: hitStop ? "stop" : hitTarget ? "target" : "10 days", opened: new Date(a.opened).toISOString(),
            closed: new Date(now).toISOString(), R });
          st.addsDone[k] = now;
          delete st.adds[k];
        }
      }
    }
  }

  async watchAll(st, minute, now) {
    st.watch ||= {}; st.wsent ||= {};
    const qs = await Promise.all(WATCH.map((m) => quote(m)));
    WATCH.forEach((m, i) => {
      const q = qs[i];
      if (!q) return;
      const fresh = now - q.ts < STALE_MIN * MIN;
      st.watch[m.id] = { price: q.price, bid: q.bid, ask: q.ask, ts: q.ts, open: fresh };
      if (fresh) this.sql.exec("INSERT OR REPLACE INTO mx (sym, t, p) VALUES (?, ?, ?)", m.id, minute, q.price);
    });
    if (minute % (60 * MIN) === 0) this.sql.exec("DELETE FROM mx WHERE t < ?", minute - KEEP_MIN * MIN);
    // the hourly run's state, for the open trades in other markets
    let state = await this.ghFile(st, "state.json");
    if (!state && (!st.stateAt || now - st.stateAt > MAP_EVERY)) {
      try {
        const r = await fetch(`https://raw.githubusercontent.com/hbw2tm857h-beep/xau/main/state.json?t=${minute}`);
        if (r.ok) state = await r.json();
      } catch (e) { /* keep the last */ }
    }
    if (state) { st.others = openTrades(state); st.wl = wakeLevels(state); st.stateAt = now; }
    const events = [];
    for (const t of st.others || []) {
      const w = st.watch[t.market];
      if (!w?.open || !t.risk) continue;
      const p = w.price, R = ((p - t.entry) * t.d) / t.risk;
      const levels = [["stop", t.stop], ["target", t.target], ...(t.triggered ? [] : [["entry", t.entry]])];
      for (const [name, v] of levels) {
        if (v == null) continue;
        const past = name === "stop" ? (p - v) * t.d <= 0 : (p - v) * t.d >= 0;
        const near = Math.abs(p - v) < 0.25 * t.risk;
        const k = `${t.market}:${t.entry}:${name}:${past ? "hit" : "near"}`;
        if ((past || near) && !st.wsent[k]) {
          st.wsent[k] = now;
          events.push({ kind: "trade", pri: past ? 3 : 2, text: `${t.name}: the open ${t.d > 0 ? "long" : "short"} `
            + (past ? `has reached its ${name} (${v})` : `is near its ${name} (${v}), now ${+p.toFixed(2)}`) + ` (${R >= 0 ? "+" : ""}${R.toFixed(2)}R).` });
        }
      }
    }
    for (const [k, t] of Object.entries(st.wsent)) if (now - t > 7 * 24 * 60 * MIN) delete st.wsent[k];
    return events;
  }

  async deskData(g1since = 0, mkt = "", mxsince = 0) {
    const st = (await this.ctx.storage.get("st")) || {};
    const now = Date.now();
    const rows = this.sql.exec("SELECT t, p FROM m1 WHERE t >= ? ORDER BY t", now - 3 * 24 * 60 * MIN).toArray();
    const parse = (kind) => this.sql.exec("SELECT done, data FROM rec WHERE kind = ?", kind).toArray()
      .map((r) => ({ ...JSON.parse(r.data), done: !!r.done, _hi: undefined, _lo: undefined }));
    return {
      now, price: st.price ?? null, at: st.at ?? null, closed: !!st.closed,
      candles: candles15(rows, now + 15 * MIN),          // includes the candle still forming
      map: st.map ? { trend: st.map.trend, atr_h1: st.map.atr_h1, structure: st.map.structure, levels: st.map.levels,
                      trade: st.map.trade, news: st.map.news, generated: st.map.generated,
                      m15_recent: st.map.m15_recent || [], h1_recent: st.map.h1_recent || [] } : null,
      m15: st.m15 ?? null,
      g1: this.sql.exec("SELECT t, o, h, l, c FROM g1 WHERE t >= ? ORDER BY t", Math.max(g1since, now - 7 * 24 * 60 * MIN)).toArray()
        .map((r) => [r.t, r.o, r.h, r.l, r.c]),
      reads: parse("read"),
      adds: parse("add"),
      adds_open: Object.values(st.adds || {}).filter((a) => a.stage === "open"),
      spread: st.spread ?? null,
      watch: WATCH.map((m) => ({ ...m, ...(st.watch?.[m.id] || {}) })),
      // the selected market's minute prices since the page last asked
      mx: mkt ? this.sql.exec("SELECT t, p FROM mx WHERE sym = ? AND t >= ? ORDER BY t", mkt, Math.max(mxsince, now - 3 * 24 * 60 * MIN))
        .toArray().map((r) => [r.t, r.p]) : [],
      others: (st.others || []).map((t) => ({ ...t, price: st.watch?.[t.market]?.price ?? null })),
    };
  }

  putRec(id, kind, variant, done, now, data) {
    this.sql.exec("INSERT OR REPLACE INTO rec (id, kind, variant, done, u, data) VALUES (?, ?, ?, ?, ?, ?)",
      id, kind, variant, done, now, JSON.stringify(data));
  }

  closedReads() {
    return this.sql.exec("SELECT data FROM rec WHERE kind = 'read' AND done = 1").toArray().map((r) => JSON.parse(r.data));
  }

  trackObservations(p, now) {
    for (const r of this.sql.exec("SELECT id, data FROM rec WHERE kind = 'obs' AND done = 0").toArray()) {
      const o = JSON.parse(r.data);
      const done = trackObs(o, p, now);
      this.putRec(o.id, "obs", null, done ? 1 : 0, now, o);
    }
  }

  // Unproven reads: each is followed to its stop or target (or 24 hours). Only V1's are posted.
  manageReads(p, now) {
    const out = [];
    for (const row of this.sql.exec("SELECT data FROM rec WHERE kind = 'read' AND done = 0").toArray()) {
      const c = settle(JSON.parse(row.data), p, now);
      if (!c) continue;
      this.putRec(c.id, "read", c.variant, 1, now, c);
      if (c.variant !== POSTED) continue;
      const rec = summarise(this.closedReads())[POSTED];
      const how = c.how === "stop" ? "stopped out" : c.how === "target" ? "reached its target" : "closed after 24 hours";
      out.push({ kind: "read", pri: 3, text: `The ${c.d > 0 ? "long" : "short"} read from ${c.t.slice(11, 16)} UTC ${how}: `
        + `${c.R >= 0 ? "+" : ""}${c.R.toFixed(2)}R. Record: ${rec.n} reads, ${rec.won} won, ${rec.avg_r >= 0 ? "+" : ""}${rec.avg_r.toFixed(2)}R average.` });
    }
    return out;
  }

  readText(r, f, turn, map) {
    const d = r.d;
    const why = [
      map.trend ? `daily trend ${word(map.trend)}` : `hourly structure ${d > 0 ? "bullish" : "bearish"}`,
      ...(map.trend && map.structure?.dir === d ? ["hourly structure agrees"] : []),
      `${f.retest ? "retested the" : "pulled back into the"} ${f.level_label} (${f.level_lo === f.level_hi ? fmt(f.level_lo) : `${fmt(f.level_lo)}-${fmt(f.level_hi)}`})`,
      turn.kind === "turn" ? `then turned ${word(d)} on the 15-minute chart (a close beyond the last three candles)`
        : `then printed a 15-minute ${turn.kind} ${word(d)}`,
      f.next_label ? `room to the ${f.next_label}` : "no level in the way",
    ];
    const rec = summarise(this.closedReads())[POSTED];
    return `**Entry read: ${d > 0 ? "LONG" : "SHORT"} near ${fmt(r.entry)}**, stop ${fmt(r.stop)}, target ${fmt(r.target)} (${r.rr.toFixed(1)}R). `
      + `Why: ${why.join("; ")}. Record so far: ${rec.n ? `${rec.n} reads, ${rec.avg_r >= 0 ? "+" : ""}${rec.avg_r.toFixed(2)}R average` : "none closed yet"} (unproven, tracked).`;
  }

  context(lv, side, map) {
    // what a reaction at this level would mean, given the daily trend
    const t = map.trend || 0, above = side < 0;     // the level is above price when price is below it
    const trendWord = t > 0 ? "up" : "down";
    if (!t) return { approachNote: "", breakNote: "", rejectNote: "" };
    const breakWith = (above && t > 0) || (!above && t < 0);
    return {
      approachNote: breakWith
        ? `. The daily trend is ${trendWord}, so a break here would be with it`
        : `. The daily trend is ${trendWord}, so a rejection here would be with it`,
      breakNote: breakWith ? `, with the daily trend (${trendWord})` : `, against the daily trend (${trendWord})`,
      rejectNote: breakWith ? `, against the daily trend (${trendWord})` : `, with the daily trend (${trendWord})`,
    };
  }

  read(p, map, m15) {
    const lv = map.levels || [];
    const above = lv.filter((l) => l.lo > p).sort((a, b) => a.lo - b.lo)[0];
    const below = lv.filter((l) => l.hi < p).sort((a, b) => b.hi - a.hi)[0];
    const parts = [`Gold ${fmt(p)}.`];
    if (map.trend) parts.push(`Daily trend ${word(map.trend)}.`);
    if (map.structure?.dir) parts.push(`Hourly structure ${map.structure.dir > 0 ? "bullish" : "bearish"} (${fmt(map.structure.low)}-${fmt(map.structure.high)}).`);
    if (m15?.dir) parts.push(`15-minute structure ${m15.dir > 0 ? "bullish" : "bearish"}.`);
    if (above) parts.push(`Next above: ${above.label} ${zone(above)}.`);
    if (below) parts.push(`Next below: ${below.label} ${zone(below)}.`);
    return parts.join(" ");
  }

  async post(p, events, map, m15) {
    if (!this.env.BRAIN_WEBHOOK) return;
    const ctxLine = [map.trend ? `daily trend ${word(map.trend)}` : null,
      map.structure?.dir ? `hourly structure ${map.structure.dir > 0 ? "bullish" : "bearish"}` : null,
      m15?.dir ? `15m structure ${m15.dir > 0 ? "bullish" : "bearish"}` : null].filter(Boolean).join(" · ");
    const body = [`**Gold ${fmt(p)}**`, ...events.sort((a, b) => b.pri - a.pri).map((e) => `• ${e.text}`)];
    if (ctxLine) body.push(`-# ${ctxLine} · Sentinel, live reading, not a trade signal`);
    await fetch(this.env.BRAIN_WEBHOOK, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content: body.join("\n").slice(0, 1900), allowed_mentions: { parse: [] } }),
    }).catch(() => {});
  }

  // A file from the repo through the GitHub API, or null when it is unchanged (ETag) or
  // can't be read. Needs GH_TOKEN; without it the raw-file fallbacks above are used.
  async ghFile(st, path) {
    if (!this.env.GH_TOKEN) return null;
    st.etag ||= {};
    try {
      const r = await fetch(`${API_FILE}${path}?ref=main`, { headers: {
        Authorization: `Bearer ${this.env.GH_TOKEN}`, Accept: "application/vnd.github.raw+json", "User-Agent": "lumnfx-sentinel",
        ...(st.etag[path] ? { "If-None-Match": st.etag[path] } : {}) } });
      if (r.status !== 200) return null;
      const body = await r.json();
      st.etag[path] = r.headers.get("ETag");
      return body;
    } catch (e) {
      return null;
    }
  }

  // Each level in st.wl that live prices have crossed books one start of the trade watch,
  // just after the 5-minute candle that crossed it closes; then starts it when that's due.
  async checkWakes(st, goldPrice, now) {
    st.woke ||= {};
    for (const w of st.wl || []) {
      if (st.woke[w.key]) continue;
      const q = w.market === "gold" ? { price: goldPrice, open: goldPrice != null } : st.watch?.[w.market];
      if (!q?.open || !Number.isFinite(q.price)) continue;
      if ((q.price - w.level) * w.side >= 0) {
        st.woke[w.key] = now;
        const due = Math.floor(now / (5 * MIN)) * 5 * MIN + 5 * MIN + WAKE_AFTER_CLOSE;
        st.wakeAt = st.wakeAt ? Math.min(st.wakeAt, due) : due;
        st.wakeWhy = `${w.key} at ${w.level}`;
      }
    }
    for (const [k, t] of Object.entries(st.woke)) if (now - t > 7 * 24 * 60 * MIN) delete st.woke[k];
    if (st.wakeAt && now >= st.wakeAt) {
      st.wakeAt = null;
      st.lastDispatch = { t: new Date(now).toISOString(), why: st.wakeWhy, status: await this.dispatch() };
    }
  }

  // Starts the trade watch (watch.yml). GitHub answers 204 when it is accepted.
  async dispatch() {
    if (!this.env.GH_TOKEN) return "no GH_TOKEN";
    try {
      const r = await fetch(WATCH_DISPATCH, {
        method: "POST",
        headers: { Authorization: `Bearer ${this.env.GH_TOKEN}`, Accept: "application/vnd.github+json", "User-Agent": "lumnfx-sentinel" },
        body: JSON.stringify({ ref: "main" }),
      });
      return r.status;
    } catch (e) {
      return String(e).slice(0, 80);
    }
  }
}
