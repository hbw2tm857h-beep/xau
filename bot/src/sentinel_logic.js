// Pure logic for the Sentinel (brain.js), kept apart so it can be tested in Node.

const MIN = 60_000;

// ---------------------------------------------------------------- SMC structure (port of srsmc_lab.smc_structure)
export function smcStructure(c, lookback = 10) {
  const n = c.length, h = c.map((x) => x.h), l = c.map((x) => x.l), cl = c.map((x) => x.c);
  const at = (a, k) => (k >= 0 ? a[k] : NaN);
  const ext = (a, i, span, high) => {
    let best = i;
    for (let k = i; k > i - span && k >= 0; k--) if (high ? a[k] > a[best] : a[k] < a[best]) best = k;
    return best - i;
  };
  const out = [];
  let sH = 0, sL = 0, hs = 0, ls = 0, dir = 0, idxH = 0, idxL = 0;
  for (let i = 0; i < n; i++) {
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
    let ev = null;
    if (lowBroken) {
      ev = { d: -1, kind: dir === 1 ? "BOS" : "CHoCH", level: sL };
      dir = 1; hs = i + idxH; ls = i; sH = h[hs]; sL = l[i];
    } else if (highBroken) {
      ev = { d: 1, kind: dir === 2 ? "BOS" : "CHoCH", level: sH };
      dir = 2; hs = i; ls = i + idxL; sH = h[i]; sL = l[ls];
    } else {
      if (h[i] > sH && (dir === 0 || dir === 2)) { if (hs >= i - 3) { sH = h[i]; hs = i; } }
      else if (l[i] < sL && (dir === 0 || dir === 1)) { if (ls >= i - 3) { sL = l[i]; ls = i; } }
    }
    out.push({ ev, dir: dir === 2 ? 1 : dir === 1 ? -1 : 0, high: sH, low: sL });
  }
  return out;
}

// 15-minute candles from minute prices; only buckets that have closed
export function candles15(rows, now) {
  const out = [];
  for (const { t, p } of rows) {
    const b = Math.floor(t / (15 * MIN)) * 15 * MIN;
    if (b + 15 * MIN > now) break;
    const last = out[out.length - 1];
    if (last && last.t === b) { last.h = Math.max(last.h, p); last.l = Math.min(last.l, p); last.c = p; }
    else out.push({ t: b, o: p, h: p, l: p, c: p });
  }
  return out;
}
