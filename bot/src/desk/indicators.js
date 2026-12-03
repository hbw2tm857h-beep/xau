// The desk chart's indicators: the two TradingView scripts Bradley runs on his
// chart (LonesomeTheBlue's Support Resistance Channels, LudoGH68's SMC
// Structures and FVG, both MPL 2.0) and the EMAs from his layout. Ported from
// research/srsmc_lab.py, which follows the Pine line by line, and checked
// against it on 3,000 real candles (identical channels, breaks and gaps).
// Served to the desk page at /desk/indicators.js. Candles: [{ t, o, h, l, c }].

export function ema(c, n) {
  const out = new Array(c.length).fill(null), k = 2 / (n + 1);
  let e = null;
  c.forEach((x, i) => { e = e === null ? x.c : e + k * (x.c - e); if (i >= n - 1) out[i] = e; });
  return out;
}

function pivots(src, prd, high) {
  const n = src.length, out = new Array(n).fill(NaN);
  for (let i = 2 * prd; i < n; i++) {
    const k = i - prd, v = src[k];
    let ok = true;
    for (let j = k - prd; j < k && ok; j++) ok = high ? src[j] < v : src[j] > v;
    for (let j = k + 1; j <= i && ok; j++) ok = high ? src[j] <= v : src[j] >= v;
    if (ok) out[i] = v;
  }
  return out;
}

// Support Resistance Channels with its default inputs. Returns the channels shown
// at the last candle, strongest first: [{ top, bottom }].
export function srChannels(c, { prd = 10, widthPct = 5, minStrength = 1, maxnumsr = 5, loopback = 290 } = {}) {
  const n = c.length, h = c.map((x) => x.h), l = c.map((x) => x.l);
  if (n < 300) return [];
  const ph = pivots(h, prd, true), pl = pivots(l, prd, false);
  const vals = [], locs = [];
  let sr = new Array(20).fill(0);
  for (let i = 0; i < n; i++) {
    const isPh = !Number.isNaN(ph[i]) && ph[i] !== 0, isPl = !Number.isNaN(pl[i]) && pl[i] !== 0;
    if (!isPh && !isPl) continue;
    vals.unshift(isPh ? ph[i] : pl[i]); locs.unshift(i);
    for (let x = vals.length - 1; x >= 0; x--) { if (i - locs[x] > loopback) { vals.pop(); locs.pop(); continue; } break; }
    let cw = NaN;
    if (i >= 299) {
      let hi = -Infinity, lo = Infinity;
      for (let j = i - 299; j <= i; j++) { hi = Math.max(hi, h[j]); lo = Math.min(lo, l[j]); }
      cw = (hi - lo) * widthPct / 100;
    }
    const sup = [];
    for (let x = 0; x < vals.length; x++) {
      let lo = vals[x], hi = vals[x], num = 0;
      for (const cpp of vals) {
        const w = cpp <= hi ? hi - cpp : cpp - lo;
        if (w <= cw) { if (cpp <= hi) lo = Math.min(lo, cpp); else hi = Math.max(hi, cpp); num += 20; }
      }
      sup.push(num, hi, lo);
    }
    const j0 = Math.max(0, i - loopback);
    for (let x = 0; x < vals.length; x++) {
      const hh = sup[x * 3 + 1], ll = sup[x * 3 + 2];
      let s = 0;
      for (let j = j0; j <= i; j++) if ((h[j] <= hh && h[j] >= ll) || (l[j] <= hh && l[j] >= ll)) s++;
      sup[x * 3] += s;
    }
    sr = new Array(20).fill(0);
    const stren = new Array(10).fill(0);
    let src = 0;
    for (let x = 0; x < vals.length; x++) {
      let stv = -1, stl = -1;
      for (let y = 0; y < vals.length; y++) if (sup[y * 3] > stv && sup[y * 3] >= minStrength * 20) { stv = sup[y * 3]; stl = y; }
      if (stl < 0) continue;
      const hh = sup[stl * 3 + 1], ll = sup[stl * 3 + 2];
      sr[src * 2] = hh; sr[src * 2 + 1] = ll; stren[src] = sup[stl * 3];
      for (let y = 0; y < vals.length; y++) {
        const a = sup[y * 3 + 1], b = sup[y * 3 + 2];
        if ((a <= hh && a >= ll) || (b <= hh && b >= ll)) sup[y * 3] = -1;
      }
      if (++src >= 10) break;
    }
    for (let x = 0; x < 9; x++) for (let y = x + 1; y < 10; y++) if (stren[y] > stren[x]) {
      stren[y] = stren[x];
      [sr[y * 2], sr[x * 2]] = [sr[x * 2], sr[y * 2]];
      [sr[y * 2 + 1], sr[x * 2 + 1]] = [sr[x * 2 + 1], sr[y * 2 + 1]];
    }
  }
  const out = [];
  for (let x = 0; x <= Math.min(9, maxnumsr); x++) if (sr[x * 2] !== 0) out.push({ top: sr[x * 2], bottom: sr[x * 2 + 1] });
  return out;
}

// SMC Structures and FVG with its default inputs. Returns what the script draws at
// the last candle: the last `history` breaks as segments, the current structure, its
// Fibonacci levels and the gaps still drawn (at most `keep` + 1).
export function smc(c, { lookback = 10, history = 10, keep = 5, fibs = [0.786, 0.705, 0.618, 0.5, 0.382] } = {}) {
  const n = c.length, h = c.map((x) => x.h), l = c.map((x) => x.l), cl = c.map((x) => x.c);
  const at = (a, k) => (k >= 0 ? a[k] : NaN);
  const ext = (a, i, span, high) => { let b = i; for (let k = i; k > i - span && k >= 0; k--) if (high ? a[k] > a[b] : a[k] < a[b]) b = k; return b - i; };
  const breaks = [], gaps = [];
  let live = [];
  let sH = 0, sL = 0, hs = 0, ls = 0, dir = 0, idxH = 0, idxL = 0;
  for (let i = 0; i < n; i++) {
    if (i >= 3) {
      if (h[i - 3] < l[i - 1]) { gaps.push({ d: 1, bottom: h[i - 3], top: l[i - 1], from: i - 2, at: i - 1, gone: null, touched: null }); live.push(gaps.length - 1); }
      if (l[i - 3] > h[i - 1]) { gaps.push({ d: -1, bottom: h[i - 1], top: l[i - 3], from: i - 2, at: i - 1, gone: null, touched: null }); live.push(gaps.length - 1); }
      while (live.length > keep + 1) gaps[live.shift()].gone = i;
    }
    for (const k of [...live]) {
      const g = gaps[k];
      if (g.d === 1) {
        if (l[i] <= g.bottom) { g.gone = i; g.touched ??= i; live = live.filter((x) => x !== k); } else if (l[i] < g.top) g.touched ??= i;
      } else if (h[i] >= g.top) { g.gone = i; g.touched ??= i; live = live.filter((x) => x !== k); } else if (h[i] > g.bottom) g.touched ??= i;
    }
    if (i === 0) { sH = h[0]; sL = l[0]; }
    const span = i > lookback ? lookback : i + 1;
    const maxBar = ext(h, i, span, true), minBar = ext(l, i, span, false);
    for (let k = 0; k < lookback; k++) {
      if (at(h, i - k - 1) > at(h, i - k - 2) && at(h, i - k) <= at(h, i - k - 1) && -(k + 1) >= maxBar) idxH = -(k + 1);
      if (at(l, i - k - 1) < at(l, i - k - 2) && at(l, i - k) >= at(l, i - k - 1) && -(k + 1) >= minBar) idxL = -(k + 1);
    }
    if (idxH === 0) idxH = maxBar;
    if (idxL === 0) idxL = minBar;
    const old3 = i >= 3;
    const lowBroken = (old3 && cl[i] < sL && cl[i - 1] >= sL && cl[i - 2] >= sL && cl[i - 3] >= sL && i - 3 > ls) || (dir === 1 && cl[i] < sL);
    const highBroken = (old3 && cl[i] > sH && cl[i - 1] <= sH && cl[i - 2] <= sH && cl[i - 3] <= sH && i - 3 > hs) || (dir === 2 && cl[i] > sH);
    if (lowBroken) {
      breaks.push({ d: -1, kind: dir === 1 ? "BOS" : "CHoCH", price: sL, from: ls, to: i });
      dir = 1; hs = i + idxH; ls = i; sH = h[hs]; sL = l[i];
    } else if (highBroken) {
      breaks.push({ d: 1, kind: dir === 2 ? "BOS" : "CHoCH", price: sH, from: hs, to: i });
      dir = 2; hs = i; ls = i + idxL; sH = h[i]; sL = l[ls];
    } else if (h[i] > sH && (dir === 0 || dir === 2)) { if (hs >= i - 3) { sH = h[i]; hs = i; } }
    else if (l[i] < sL && (dir === 0 || dir === 1)) { if (ls >= i - 3) { sL = l[i]; ls = i; } }
  }
  const range = Math.abs(sH - sL);
  return {
    breaks: breaks.slice(-history),
    allBreaks: breaks,
    structure: { dir, high: sH, low: sL, hs, ls },
    fibs: fibs.map((f) => ({ f, price: dir === 1 ? sH - (range - range * f) : sL + (range - range * f), from: dir === 1 ? hs : ls })),
    gaps: live.map((k) => gaps[k]),
    allGaps: gaps,
  };
}

// ---------------------------------------------------------------- improved versions (research/srsmc_v2.py, round 49)
// The same two indicators with the faults found in porting them fixed: channels
// sized by ATR, needing two pivots, scored on recent rejections; structure from
// confirmed swings (one break per swing), extending with the move; gaps read on
// time with a 0.1 ATR minimum. Matches research/srsmc_v2.py.

function atr(c, n) {
  const out = new Array(c.length).fill(NaN);
  let sum = 0;
  const tr = c.map((x, i) => {
    const pc = i ? c[i - 1].c : c[0].c;
    return Math.max(x.h - x.l, Math.abs(x.h - pc), Math.abs(x.l - pc));
  });
  for (let i = 0; i < c.length; i++) {
    sum += tr[i];
    if (i >= n) sum -= tr[i - n];
    if (i >= n) out[i] = sum / n;
  }
  return out;
}

export function srChannelsV2(c, { prd = 10, loopback = 290, shown = 6, widthAtr = 1.0, minPivots = 2, halfLife = 100, rejectPts = 10 } = {}) {
  const n = c.length, h = c.map((x) => x.h), l = c.map((x) => x.l), cl = c.map((x) => x.c);
  const ph = pivots(h, prd, true), pl = pivots(l, prd, false), a50 = atr(c, 50);
  const vals = [], locs = [];
  let chans = [];
  for (let i = 0; i < n; i++) {
    const isPh = !Number.isNaN(ph[i]), isPl = !Number.isNaN(pl[i]);
    if (!(isPh || isPl) || !Number.isFinite(a50[i])) continue;
    vals.unshift(isPh ? ph[i] : pl[i]); locs.unshift(i);
    while (locs.length && i - locs[locs.length - 1] > loopback) { vals.pop(); locs.pop(); }
    const cw = widthAtr * a50[i], j0 = Math.max(1, i - loopback);
    const cand = [];
    for (let x = 0; x < vals.length; x++) {
      let lo = vals[x], hi = vals[x], num = 0;
      for (const cpp of vals) {
        const w = cpp <= hi ? hi - cpp : cpp - lo;
        if (w <= cw) { lo = Math.min(lo, cpp); hi = Math.max(hi, cpp); num++; }
      }
      if (num < minPivots) continue;
      let s = 0;
      for (let j = j0; j <= i; j++) {
        const above = cl[j - 1] > hi && l[j] <= hi && cl[j] > hi, below = cl[j - 1] < lo && h[j] >= lo && cl[j] < lo;
        if (above || below) s += 0.5 ** ((i - j) / halfLife);
      }
      cand.push([20 * num + rejectPts * s, hi, lo]);
    }
    chans = [];
    let pool = cand;
    while (pool.length && chans.length < 10) {
      const best = pool.reduce((a, b) => (b[0] > a[0] ? b : a));
      const [, hh, ll] = best;
      chans.push({ top: hh, bottom: ll });
      pool = pool.filter((z) => !((z[1] <= hh && z[1] >= ll) || (z[2] <= hh && z[2] >= ll)));
    }
  }
  return chans.slice(0, shown);
}

export function smcV2(c, { k = 3, keep = 5, minGapAtr = 0.1, history = 10, fibs = [0.786, 0.705, 0.618, 0.5, 0.382] } = {}) {
  const n = c.length, h = c.map((x) => x.h), l = c.map((x) => x.l), cl = c.map((x) => x.c), a14 = atr(c, 14);
  const breaks = [], gaps = [];
  let live = [], swH = null, swL = null, dir = 0, sH = NaN, sL = NaN, hs = 0, ls = 0;
  const maxOf = (a, i0, i1) => { let m = -Infinity; for (let j = i0; j <= i1; j++) m = Math.max(m, a[j]); return m; };
  const minOf = (a, i0, i1) => { let m = Infinity; for (let j = i0; j <= i1; j++) m = Math.min(m, a[j]); return m; };
  for (let i = 0; i < n; i++) {
    if (i >= 2 && Number.isFinite(a14[i])) {
      if (l[i] - h[i - 2] >= minGapAtr * a14[i]) { gaps.push({ d: 1, bottom: h[i - 2], top: l[i], from: i - 2, at: i, gone: null, touched: null }); live.push(gaps.length - 1); }
      else if (l[i - 2] - h[i] >= minGapAtr * a14[i]) { gaps.push({ d: -1, bottom: h[i], top: l[i - 2], from: i - 2, at: i, gone: null, touched: null }); live.push(gaps.length - 1); }
      while (live.length > keep + 1) gaps[live.shift()].gone = i;
    }
    for (const gi of [...live]) {
      const g = gaps[gi];
      if (g.at === i) continue;
      if (g.d === 1) {
        if (l[i] <= g.bottom) { g.gone = i; g.touched ??= i; live = live.filter((x) => x !== gi); } else if (l[i] < g.top && g.touched === null) g.touched = i;
      } else if (h[i] >= g.top) { g.gone = i; g.touched ??= i; live = live.filter((x) => x !== gi); } else if (h[i] > g.bottom && g.touched === null) g.touched = i;
    }
    if (i >= 2 * k) {
      const p = i - k;
      if (h[p] > maxOf(h, p - k, p - 1) && h[p] >= maxOf(h, p + 1, i)) swH = { price: h[p], at: p, broken: false };
      if (l[p] < minOf(l, p - k, p - 1) && l[p] <= minOf(l, p + 1, i)) swL = { price: l[p], at: p, broken: false };
    }
    if (swH && !swH.broken && cl[i] > swH.price) {
      swH.broken = true;
      breaks.push({ d: 1, kind: dir === 2 ? "BOS" : "CHoCH", price: swH.price, from: swH.at, to: i });
      dir = 2;
      ls = swH.at; for (let j = swH.at; j <= i; j++) if (l[j] < l[ls]) ls = j;
      sL = l[ls]; hs = i; sH = h[i];
    } else if (swL && !swL.broken && cl[i] < swL.price) {
      swL.broken = true;
      breaks.push({ d: -1, kind: dir === 1 ? "BOS" : "CHoCH", price: swL.price, from: swL.at, to: i });
      dir = 1;
      hs = swL.at; for (let j = swL.at; j <= i; j++) if (h[j] > h[hs]) hs = j;
      sH = h[hs]; ls = i; sL = l[i];
    } else if (dir === 2 && h[i] > sH) { sH = h[i]; hs = i; }
    else if (dir === 1 && l[i] < sL) { sL = l[i]; ls = i; }
  }
  const range = Math.abs(sH - sL);
  return {
    breaks: breaks.slice(-history), allBreaks: breaks,
    structure: { dir, high: sH, low: sL, hs, ls },
    fibs: dir ? fibs.map((f) => ({ f, price: dir === 1 ? sH - (range - range * f) : sL + (range - range * f), from: dir === 1 ? hs : ls })) : [],
    gaps: live.map((x) => gaps[x]), allGaps: gaps,
  };
}
