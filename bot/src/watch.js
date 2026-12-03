// The Sentinel's watchlist: every market the bot trades or tracks besides gold.
// Free public quotes, read once a minute: Swissquote for metals and FX (bid and
// ask), Coinbase for crypto (bid and ask), Yahoo for US index funds, the Nasdaq
// 100 and WTI crude (last price; Yahoo marks when the market is shut).

export const WATCH = [
  { id: "xagusd", name: "Silver", src: "sq", sym: "XAG/USD", dp: 3 },
  { id: "eurusd", name: "EUR/USD", src: "sq", sym: "EUR/USD", dp: 5 },
  { id: "gbpusd", name: "GBP/USD", src: "sq", sym: "GBP/USD", dp: 5 },
  { id: "eurjpy", name: "EUR/JPY", src: "sq", sym: "EUR/JPY", dp: 3 },
  { id: "usdjpy", name: "USD/JPY", src: "sq", sym: "USD/JPY", dp: 3 },
  { id: "btc", name: "Bitcoin", src: "cb", sym: "BTC-USD", dp: 2 },
  { id: "eth", name: "Ether", src: "cb", sym: "ETH-USD", dp: 2 },
  { id: "spy", name: "S&P 500 (SPY)", src: "yh", sym: "SPY", dp: 2 },
  { id: "qqq", name: "Nasdaq 100 (QQQ)", src: "yh", sym: "QQQ", dp: 2 },
  { id: "dia", name: "Dow (DIA)", src: "yh", sym: "DIA", dp: 2 },
  { id: "iwm", name: "Russell 2000 (IWM)", src: "yh", sym: "IWM", dp: 2 },
  { id: "ndx", name: "Nasdaq 100 index", src: "yh", sym: "^NDX", dp: 2 },
  { id: "wti", name: "WTI crude", src: "yh", sym: "CL=F", dp: 2 },
];

const UA = { "User-Agent": "Mozilla/5.0 (lumnfx-sentinel)" };

// One market's quote now: { price, bid, ask, ts } or null.
export async function quote(m) {
  try {
    if (m.src === "sq") {
      const d = await (await fetch(`https://forex-data-feed.swissquote.com/public-quotes/bboquotes/instrument/${m.sym}`, { headers: UA })).json();
      const q = d.map((x) => ({ ts: x.ts, ...x.spreadProfilePrices.reduce((a, b) => (b.ask - b.bid < a.ask - a.bid ? b : a)) }))
        .sort((a, b) => b.ts - a.ts)[0];
      return q && q.bid > 0 ? { price: (q.bid + q.ask) / 2, bid: q.bid, ask: q.ask, ts: q.ts } : null;
    }
    if (m.src === "cb") {
      const d = await (await fetch(`https://api.exchange.coinbase.com/products/${m.sym}/ticker`, { headers: UA })).json();
      const bid = Number(d.bid), ask = Number(d.ask);
      return bid > 0 ? { price: (bid + ask) / 2, bid, ask, ts: Date.parse(d.time) } : null;
    }
    if (m.src === "yh") {
      const d = await (await fetch(`https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(m.sym)}?interval=1m&range=1d`, { headers: UA })).json();
      const meta = d.chart.result[0].meta;
      return meta.regularMarketPrice > 0 ? { price: meta.regularMarketPrice, bid: null, ask: null, ts: meta.regularMarketTime * 1000 } : null;
    }
  } catch (e) { /* a market that fails this minute is tried again next minute */ }
  return null;
}

// Open trades the hourly run keeps in state.json for the markets it watches besides gold.
export function openTrades(state) {
  const out = [];
  const names = { btc: "Bitcoin", eth: "Ether" };
  for (const [id, mk] of Object.entries(state?.markets || {})) {
    for (const [slot, label] of [["idea", "trend"], ["ib", "inside day"]]) {
      const x = mk?.[slot];
      if (!x || !x.dir || x.stop == null || x.entry == null) continue;
      const risk = x.risk || Math.abs(x.entry - x.stop);
      out.push({ market: id, name: `${names[id] || id} ${label}`, strategy: x.strategy || `${id}_${slot}`, d: x.dir,
                 entry: x.entry, stop: x.stop, target: x.target ?? null, triggered: !!x.triggered, risk });
    }
  }
  return out;
}

// Every price that would make the trade watch (watch.yml) post a member alert, for each
// trade and pending order in state.json, gold included: a fill, a stop, a partial or
// target, and on an inside-day trade the next whole R of profit (the breakeven and
// profit notes). The 4-hour candidate is left out: the watch never posts for it.
export function wakeLevels(state) {
  const out = [];
  const books = [["gold", state], ...Object.entries(state?.markets || {})];
  for (const [market, bk] of books) {
    for (const slot of ["idea", "ib"]) {
      const x = bk?.[slot];
      if (!x) continue;
      const tag = `${market}:${slot}:${x.sig_time || ""}`;
      if (slot === "ib" && !x.triggered) {
        if (x.hi != null) out.push({ market, key: `${tag}:buy`, level: x.hi, side: 1 });
        if (x.lo != null) out.push({ market, key: `${tag}:sell`, level: x.lo, side: -1 });
        continue;
      }
      if (!x.dir || x.entry == null) continue;
      const d = x.dir;
      if (!x.triggered) out.push({ market, key: `${tag}:entry`, level: x.entry, side: d });
      else {
        if (x.stop != null) out.push({ market, key: `${tag}:stop:${x.stop}`, level: x.stop, side: -d });
        if (x.partial != null && !x.done) out.push({ market, key: `${tag}:partial`, level: x.partial, side: d });
        if (x.target != null) out.push({ market, key: `${tag}:target`, level: x.target, side: d });
        const risk = x.risk || Math.abs(x.entry - x.stop);
        if (slot === "ib" && risk > 0) {
          const next = Math.floor(x.noted_r || 0) + 1;
          out.push({ market, key: `${tag}:r${next}`, level: x.entry + d * next * risk, side: d });
        }
      }
    }
  }
  return out;
}
