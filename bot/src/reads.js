// The Sentinel's entry reads, its silent rule variants and its observation log
// (research/SENTINEL.md). Pure functions, so they can be tested in Node.
//
// Every 15-minute turn (a BOS, a CHoCH or a close beyond the last three candles)
// becomes an observation with its full context, whether or not any rule takes
// it, and the Sentinel follows what price does for 24 hours afterwards. Five
// pre-registered variants of the entry read each keep their own record; only
// V1, the read already posted, reaches the channel.

const MIN = 60_000;

export const VARIANTS = {
  v1_pullback: "pullback or retest at a level, then any 15-minute turn (posted)",
  v2_pullback_choch: "as V1, but only a 15-minute CHoCH confirms",
  v3_retest: "as V1, but only retests of a level broken the trade's way in the last 8 hours",
  v4_hourly_agrees: "as V1, and the hourly structure agrees with the trade",
  v5_no_level: "control: any 15-minute turn with the trend, no level, stop beyond the turn, 2R",
};
export const POSTED = "v1_pullback";
export const COST = 0.35;              // dollars a trade, as in every gold test
export const LIFE = 24 * 60 * MIN;     // a read still open after 24 hours closes at the price then
const HORIZONS = [["1h", 60], ["4h", 240], ["24h", 1440]];

export function session(now) {
  const h = new Date(now).getUTCHours();
  return h < 7 ? "asia" : h < 13 ? "london" : h < 21 ? "new_york" : "late";
}

// Everything known at the turn, and the plan each variant would trade (null when it passes).
export function assess(turn, p, map, lvState, now, atr) {
  const d = turn.d;
  const levels = map.levels || [];
  const bias = map.trend || map.structure?.dir || 0;
  const touched = levels.filter((lv) => {
    const m = lvState[lv.id];
    if (!m?.last || now - m.last.t > 90 * MIN || m.last.from !== d) return false;
    return d > 0 ? lv.hi < p + 0.05 * atr : lv.lo > p - 0.05 * atr;
  }).sort((a, b) => (d > 0 ? b.hi - a.hi : a.lo - b.lo));
  const lv = touched[0] || null;
  const broke = lv && lvState[lv.id]?.broke;
  const retest = !!(broke && now - broke.t < 8 * 60 * MIN && broke.d === d);
  const next = levels.filter((x) => (d > 0 ? x.lo > p : x.hi < p)).sort((a, b) => (d > 0 ? a.lo - b.lo : b.hi - a.hi))[0] || null;
  const nextPx = next ? (d > 0 ? next.lo : next.hi) : null;
  const news = (map.news || []).map((e) => Date.parse(e.t));
  const ahead = news.filter((t) => t >= now).sort((a, b) => a - b)[0];
  const behind = news.filter((t) => t < now).sort((a, b) => b - a)[0];
  const features = {
    d, turn: turn.kind, price: p, atr, session: session(now), trend: map.trend || 0,
    hourly_structure: map.structure?.dir || 0, m15_structure: turn.m15 ?? 0,
    level_kind: lv?.kind || null, level_label: lv?.label || null, level_lo: lv?.lo ?? null, level_hi: lv?.hi ?? null,
    level_dist_atr: lv ? +(((d > 0 ? p - lv.hi : lv.lo - p)) / atr).toFixed(3) : null, retest,
    room_atr: nextPx === null ? null : +(((nextPx - p) * d) / atr).toFixed(3), next_label: next?.label || null,
    news_ahead_min: ahead ? Math.round((ahead - now) / MIN) : null,
    news_since_min: behind ? Math.round((now - behind) / MIN) : null,
  };

  const plans = {};
  let skip = null;
  const withLevel = () => {
    if (bias !== d) return [null, "against the trend"];
    if (!lv) return [null, "no level touched from the trade's side"];
    const stop = d > 0 ? Math.min(lv.lo, turn.low) - 0.1 * atr : Math.max(lv.hi, turn.high) + 0.1 * atr;
    const risk = (p - stop) * d;
    if (!(risk >= 0.2 * atr && risk <= 1.5 * atr)) return [null, "stop too near or too far"];
    const room = nextPx === null ? Infinity : ((nextPx - p) * d) / risk;
    if (room < 1.5) return [null, "under 1.5R of room"];
    const rr = Math.min(2, room);
    return [{ d, entry: p, stop, risk, target: p + d * rr * risk, rr }, null];
  };
  const [base, why] = withLevel();
  skip = why;
  plans.v1_pullback = base;
  plans.v2_pullback_choch = base && turn.kind === "CHoCH" ? base : null;
  plans.v3_retest = base && retest ? base : null;
  plans.v4_hourly_agrees = base && map.structure?.dir === d ? base : null;
  if (bias === d) {
    const stop = d > 0 ? turn.low - 0.1 * atr : turn.high + 0.1 * atr;
    const risk = (p - stop) * d;
    plans.v5_no_level = risk >= 0.2 * atr && risk <= 1.5 * atr ? { d, entry: p, stop, risk, target: p + 2 * d * risk, rr: 2 } : null;
  } else plans.v5_no_level = null;
  return { features, plans, skip };
}

// A new observation: the turn, its context, and which variants took it.
export function newObs(turn, features, plans, skip, now) {
  return {
    id: `obs:${now}:${turn.d}`, t: new Date(now).toISOString(), ...features,
    taken: Object.keys(plans).filter((k) => plans[k]), skip,
    mfe: {}, mae: {}, _hi: features.price, _lo: features.price,
  };
}

// Follows an observation's favourable and adverse excursion (in ATRs). Returns true when done.
export function trackObs(o, p, now) {
  o._hi = Math.max(o._hi, p); o._lo = Math.min(o._lo, p);
  const age = now - Date.parse(o.t);
  const fav = (o.d > 0 ? o._hi - o.price : o.price - o._lo) / o.atr;
  const adv = (o.d > 0 ? o.price - o._lo : o._hi - o.price) / o.atr;
  for (const [name, m] of HORIZONS) {
    if (age <= m * MIN) { o.mfe[name] = +fav.toFixed(3); o.mae[name] = +adv.toFixed(3); }
  }
  return age > 1440 * MIN;
}

// Closes a read on stop, target or age. Returns the closed read or null.
export function settle(r, p, now) {
  const hitStop = (p - r.stop) * r.d <= 0, hitTarget = (p - r.target) * r.d >= 0, expired = now - Date.parse(r.t) > LIFE;
  if (!hitStop && !hitTarget && !expired) return null;
  const exit = hitStop ? r.stop : hitTarget ? r.target : p;
  return { ...r, exit, how: hitStop ? "stop" : hitTarget ? "target" : "24h", closed: new Date(now).toISOString(),
           R: +(((exit - r.entry) * r.d - COST) / r.risk).toFixed(3) };
}

export function summarise(rows) {
  const out = {};
  for (const v of Object.keys(VARIANTS)) {
    const rs = rows.filter((r) => r.variant === v).map((r) => r.R);
    out[v] = { n: rs.length, won: rs.filter((x) => x > 0).length,
               avg_r: rs.length ? +(rs.reduce((a, b) => a + b, 0) / rs.length).toFixed(3) : null };
  }
  return out;
}
