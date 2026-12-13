"""Volume profile readings for Lumn Desk (13 Dec 2026).

Bradley asked for our own, improved version of the volume profile on Lumn Desk. Round 9 Dec
(desk_famous.py) already found that the previous day's TPO point of control is not a magnet,
so a plain copy of TradingView's profile would add lines that tell the reader nothing. This
study asks which profile anchor, and which of its levels, carry information worth showing.

Profiles are built from hourly candles with real (tick) volume: each candle's volume is spread
evenly over the 40 rows its high-low range covers, the same way the Pine script builds it.
Point of control (POC) = fullest row; value area = rows around the POC holding 70% of the
volume (VAH/VAL its edges); high-volume nodes (HVN) = other local peaks of the smoothed
profile at least 60% of the POC; low-volume nodes (LVN) = local troughs at most 40% of the
smaller neighbouring peak.

Anchors (each profile is finished before the day it is used in, no look-ahead):
  D  the previous day
  W  the previous week (Monday-Friday)
  S  the structure leg: from the last confirmed 10-candle swing pivot (at least 12 candles
     old) up to the start of the day

Readings, each scored against a baseline that already knows distance:
  1 Reaction: the first touch today of a level from outside it. Hit = price moves 0.2 ADR
    back to the side it came from before 0.2 ADR through. Baseline = the same test on ghost
    levels drawn uniformly inside the same profile's range. HVN/POC should hold more than
    ghosts, LVN less.
  2 The 80% rule (Market Profile): the day opens outside the value area and an hourly close
    comes back inside. Hit = the far edge of value trades before the day's extreme outside.
    Baseline = distance ratio d_stop / (d_stop + d_target).
  3 Acceptance: the first hourly close today outside value. Hit = price runs another 0.3 ADR
    beyond before getting back to the POC. Baseline = distance ratio.
Every reading is also run with time instead of volume (TPO) to see whether volume adds anything.

Pre-stated bar: a reading counts if its edge over the baseline is at least 3 points with the
same sign in the build years (to 2018) and the held-out years (2019-2022) on at least 4 of the
6 markets, and the pooled held-out edge is at least 3 points with z >= 2. The anchor is chosen
on the build years only. 2023 onwards stays sealed. Candles touching both outcomes are dropped.

Run: PYTHONPATH=. ~/dev/xau/.venv/bin/python research/desk_vprofile.py
Writes research/desk_vprofile.json.
"""
import json
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEALED, VAL = pd.Timestamp("2023-01-01"), 2019
ROWS = 40
MKT = {
    "XAUUSD": (["data/xauusd_h1_2008_2015.csv", "data/xauusd_h1.csv"], "data/volume/xauusd_h1_vol.csv.gz", 2),
    "ETHUSD": (["data/markets/ethusd_h1.csv.gz"], "data/volume/ethusd_h1_vol.csv.gz", 0),
    "US30": (["data/markets/usa30idxusd_h1.csv.gz"], "data/volume/usa30idxusd_h1_vol.csv.gz", 2),
    "SPX500": (["data/markets/usa500idxusd_h1.csv.gz"], "data/volume/usa500idxusd_h1_vol.csv.gz", 2),
    "NAS100": (["data/markets/usatechidxusd_h1.csv.gz"], "data/volume/usatechidxusd_h1_vol.csv.gz", 2),
    "RUT": (["data/markets/ussc2000idxusd_h1.csv.gz"], "data/volume/ussc2000idxusd_h1_vol.csv.gz", 2),
}
RNG = np.random.default_rng(7)


def load(m):
    px, vol, shift = MKT[m]
    df = pd.concat([pd.read_csv(os.path.join(ROOT, p)) for p in px])
    df["t"] = pd.to_datetime(df.iloc[:, 0])
    df = df.drop_duplicates("t").set_index("t").sort_index()[["open", "high", "low", "close"]]
    v = pd.read_csv(os.path.join(ROOT, vol))
    v["t"] = pd.to_datetime(v.time_utc)
    df = df.join(v.drop_duplicates("t").set_index("t").volume, how="inner")
    df = df[(df.index < SEALED) & (df.volume > 0) & (df.high > df.low)]
    df["day"] = (df.index + pd.Timedelta(hours=shift)).normalize()
    df["wk"] = (df.day - pd.to_timedelta(df.day.dt.weekday, unit="D"))
    return df


def profile(h, l, v):
    """Rows, POC, VAH, VAL, HVNs, LVNs from candle arrays."""
    top, bot = h.max(), l.min()
    step = (top - bot) / ROWS
    if step <= 0:
        return None
    edges = bot + step * np.arange(ROWS + 1)
    rows = np.zeros(ROWS)
    for hi, lo, vo in zip(h, l, v):
        a = int(min((lo - bot) // step, ROWS - 1))
        b = int(min((hi - bot) // step, ROWS - 1))
        rows[a:b + 1] += vo / (b - a + 1)
    poc = int(rows.argmax())
    lo_i = hi_i = poc
    tot, acc = rows.sum(), rows[poc]
    while acc < 0.7 * tot:
        up = rows[hi_i + 1] if hi_i + 1 < ROWS else -1
        dn = rows[lo_i - 1] if lo_i > 0 else -1
        if up >= dn:
            hi_i += 1
            acc += up
        else:
            lo_i -= 1
            acc += dn
    mid = lambda i: edges[i] + step / 2  # noqa: E731
    sm = np.convolve(rows, np.ones(3) / 3, mode="same")
    hvn, lvn = [], []
    for i in range(2, ROWS - 2):
        if sm[i] >= sm[i - 1] and sm[i] >= sm[i + 1] and sm[i] >= 0.6 * sm.max() and abs(i - poc) > 2:
            hvn.append(mid(i))
        if sm[i] <= sm[i - 1] and sm[i] <= sm[i + 1]:
            lpk, rpk = sm[:i].max(), sm[i + 1:].max()
            if sm[i] <= 0.4 * min(lpk, rpk):
                lvn.append(mid(i))
    return dict(poc=mid(poc), vah=edges[hi_i + 1], val=edges[lo_i], hvn=hvn, lvn=lvn, top=top, bot=bot)


def race(hh, ll, start, up, dn):
    """1 if `up` trades before `dn` from candle index `start`, 0 if the other way, None if
    neither or both in one candle."""
    for i in range(start, len(hh)):
        a, b = hh[i] >= up, ll[i] <= dn
        if a and b:
            return None
        if a:
            return 1
        if b:
            return 0
    return None


def reaction(hh, ll, o, lvl, d):
    """First touch of `lvl` today from the side the day opened on; 1 = it held."""
    if abs(o - lvl) < 0.25 * d:
        return None
    above = o > lvl
    for i in range(len(hh)):
        if ll[i] <= lvl <= hh[i]:
            # held = price gets back d on the side it came from before d through
            r = race(hh, ll, i + 1, lvl + d, lvl - d)
            if r is None:
                return None
            return r if above else 1 - r
    return None


def run(m, use_volume=True):
    df = load(m)
    vcol = df.volume.values if use_volume else np.ones(len(df))
    H, L, C, O = df.high.values, df.low.values, df.close.values, df.open.values
    days = df.groupby("day").indices
    keys = sorted(days)
    dhi = np.array([H[days[k]].max() for k in keys])
    dlo = np.array([L[days[k]].min() for k in keys])
    adr = pd.Series(dhi - dlo).rolling(14).mean().shift(1).values
    weeks = df.groupby("wk").indices
    # 10-candle swing pivots, confirmed 10 candles later
    n = 10
    ph = pd.Series(H).rolling(2 * n + 1, center=True).max().values == H
    pl = pd.Series(L).rolling(2 * n + 1, center=True).min().values == L
    piv = np.where(ph | pl)[0]
    out = []
    for j in range(15, len(keys)):
        k, idx = keys[j], days[keys[j]]
        if len(idx) < 18 or np.isnan(adr[j]):
            continue
        d0 = idx[0]
        prev = days[keys[j - 1]]
        wk = df.wk.iloc[d0]
        pw = [w for w in weeks if w < wk]
        anchors = {"D": prev}
        if pw:
            anchors["W"] = weeks[pw[-1]]
        ok = piv[piv + n <= d0 - 12]
        if len(ok):
            s = ok[-1]
            if d0 - s <= 500:
                anchors["S"] = np.arange(s, d0)
        hh, ll = H[idx], L[idx]
        o = O[d0]
        yr = k.year
        for an, ii in anchors.items():
            p = profile(H[ii], L[ii], vcol[ii])
            if p is None:
                continue
            row = dict(yr=yr, an=an)
            d = 0.2 * adr[j]
            for name in ("poc", "vah", "val"):
                row[name] = reaction(hh, ll, o, p[name], d)
            row["hvn"] = [reaction(hh, ll, o, x, d) for x in p["hvn"]]
            row["lvn"] = [reaction(hh, ll, o, x, d) for x in p["lvn"]]
            gh = RNG.uniform(p["bot"], p["top"], 3)
            row["ghost"] = [reaction(hh, ll, o, x, d) for x in gh]
            # 80% rule: open outside value, an hourly close back inside
            if o > p["vah"] or o < p["val"]:
                above = o > p["vah"]
                for i in range(len(idx) - 1):
                    if p["val"] < C[idx[i]] < p["vah"]:
                        ext = hh[:i + 1].max() if above else ll[:i + 1].min()
                        tgt = p["val"] if above else p["vah"]
                        c = C[idx[i]]
                        dt, ds = abs(c - tgt), abs(ext - c)
                        if dt > 0 and ds > 0:
                            r = race(hh, ll, i + 1, max(tgt, ext), min(tgt, ext))
                            if r is not None:
                                hit = (1 - r) if above else r
                                row["r80"] = (hit, ds / (ds + dt))
                        break
            # acceptance: first hourly close outside value
            elif p["val"] <= o <= p["vah"]:
                for i in range(len(idx) - 1):
                    c = C[idx[i]]
                    if c > p["vah"] or c < p["val"]:
                        up = c > p["vah"]
                        tgt = c + 0.3 * adr[j] if up else c - 0.3 * adr[j]
                        dt, ds = 0.3 * adr[j], abs(c - p["poc"])
                        r = race(hh, ll, i + 1, max(tgt, p["poc"]), min(tgt, p["poc"]))
                        if r is not None:
                            hit = r if up else 1 - r
                            row["acc"] = (hit, ds / (ds + dt))
                        break
            out.append(row)
    return out


def score(rows, an, key):
    """(rate, baseline, n) per split for one reading."""
    res = {}
    for split, f in (("build", lambda y: y < VAL), ("held", lambda y: y >= VAL)):
        rs = [r for r in rows if r["an"] == an and f(r["yr"])]
        if key in ("r80", "acc"):
            ev = [r[key] for r in rs if key in r]
            if not ev:
                res[split] = None
                continue
            y = np.array([e[0] for e in ev], float)
            b = np.array([e[1] for e in ev], float)
            res[split] = dict(rate=y.mean(), base=b.mean(), n=len(y))
        else:
            if key in ("hvn", "lvn"):
                y = [x for r in rs for x in r[key] if x is not None]
            else:
                y = [r[key] for r in rs if r[key] is not None]
            g = [x for r in rs for x in r["ghost"] if x is not None]
            if not y or not g:
                res[split] = None
                continue
            res[split] = dict(rate=float(np.mean(y)), base=float(np.mean(g)), n=len(y))
    return res


def main():
    keys = ["poc", "vah", "val", "hvn", "lvn", "r80", "acc"]
    report = {}
    for mode in ("volume", "tpo"):
        report[mode] = {}
        for m in MKT:
            rows = run(m, mode == "volume")
            report[mode][m] = {an: {k: score(rows, an, k) for k in keys} for an in "DWS"}
            print(mode, m, "days", len(rows) // 3, flush=True)
    # verdicts
    verdict = {}
    for mode in report:
        for an in "DWS":
            for k in keys:
                eb, eh, ns, pooled = [], [], [], []
                for m in MKT:
                    s = report[mode][m][an][k]
                    if s["build"] is None or s["held"] is None:
                        continue
                    eb.append(s["build"]["rate"] - s["build"]["base"])
                    eh.append(s["held"]["rate"] - s["held"]["base"])
                    pooled.append((s["held"]["rate"], s["held"]["base"], s["held"]["n"]))
                if not pooled:
                    continue
                eb, eh = np.array(eb), np.array(eh)
                sign = 1 if np.median(eb) >= 0 else -1
                agree = int(np.sum((sign * eb >= 0.03) & (sign * eh >= 0.03)))
                n = sum(p[2] for p in pooled)
                rate = sum(p[0] * p[2] for p in pooled) / n
                base = sum(p[1] * p[2] for p in pooled) / n
                z = (rate - base) / np.sqrt(max(base * (1 - base), 1e-9) / n)
                passed = agree >= 4 and sign * (rate - base) >= 0.03 and sign * z >= 2
                verdict[f"{mode}/{an}/{k}"] = dict(
                    build_edge_med=round(float(np.median(eb)) * 100, 1),
                    held_edge_med=round(float(np.median(eh)) * 100, 1),
                    markets_agree=agree, held_rate=round(rate * 100, 1), held_base=round(base * 100, 1),
                    held_n=n, z=round(float(z), 2), passed=bool(passed))
    for k, v in verdict.items():
        print(k, v)
    with open(os.path.join(ROOT, "research", "desk_vprofile.json"), "w") as f:
        json.dump(dict(verdict=verdict, detail=report), f, indent=1, default=float)


if __name__ == "__main__":
    main()
