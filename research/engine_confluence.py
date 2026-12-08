"""Engine round 2: the whole Lumn Desk as a confluence system (pre-registered in
research/ENGINE_CONFLUENCE.md). Writes research/engine_confluence_results.json and
research/engine_confluence_trades.csv.gz (every simulated trade with its readings)."""
import json
import math
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))
from engine.features.desk import desk, confluence, resample  # noqa: E402
from engine_strong_scalp import _first_hit  # noqa: E402

COST = {"XAUUSD": 0.46, "BTCUSD": 20.0, "NAS100": 2.8, "US30": 3.5, "EURUSD": 0.00008}
M1_FILE = {m: f"data/m1/{m.lower()}.csv.gz" for m in COST}
H1_FILES = {"XAUUSD": ["data/xauusd_h1_2008_2015.csv", "data/xauusd_h1.csv"], "BTCUSD": ["data/markets/btcusd_h1.csv.gz"],
            "NAS100": ["data/markets/usatechidxusd_h1.csv.gz"], "US30": ["data/markets/usa30idxusd_h1.csv.gz"],
            "EURUSD": ["data/eurusd_h1.csv"]}
CELLS = 50
FEATURES = ["ltf", "htf", "side", "zone", "mom", "vol", "ses", "e21", "e240", "st", "flow", "disp", "h4"]
RAW = ["zone_pos", "mom_strong", "mom_exhausted", "vol_compress", "vol_expand", "disp_dir", "in_channel"]


def read(paths):
    frames = []
    for p in paths:
        df = pd.read_csv(os.path.join(ROOT, p))
        tcol = [c for c in df.columns if c.lower() in ("t", "time", "time_utc", "datetime", "date", "timestamp")][0]
        df["t"] = pd.to_datetime(df[tcol], utc=True).dt.tz_localize(None)
        frames.append(df[["t", "open", "high", "low", "close"]])
    df = pd.concat(frames).drop_duplicates("t").sort_values("t").set_index("t")
    return df[df.high > df.low]


def simulate(sig: pd.DataFrame, R: pd.DataFrame, V: pd.DataFrame, path: pd.DataFrame, step: pd.Timedelta,
             trigger: str, cost: float, max_bars: int) -> pd.DataFrame:
    o, h, l, c = (sig[x].to_numpy(float) for x in ("open", "high", "low", "close"))
    po, ph, pl, pc = (path[x].to_numpy(float) for x in ("open", "high", "low", "close"))
    pstep = path.index[1] - path.index[0]
    start_at = np.searchsorted(path.index.values, (sig.index + step).values)   # first path candle after the signal close
    d, sL, sH, atr = R["dir"].to_numpy(), R["sL"].to_numpy(), R["sH"].to_numpy(), R["atr"].to_numpy()
    brk = (R["bos"] | R["choch"]).to_numpy()
    bias = V["bias"].to_numpy()
    zb = (R.in_gap_bull | R.in_ifvg_bull | R.in_ob_bull).to_numpy()
    zs = (R.in_gap_bear | R.in_ifvg_bear | R.in_ob_bear).to_numpy()
    max_path = int(max_bars * step / pstep)
    rows, busy_until = [], -1
    for i in range(len(sig)):
        if i <= busy_until or bias[i] == 0 or not np.isfinite(atr[i]):
            continue
        s = int(bias[i])
        if trigger == "T1":
            ok = brk[i] and d[i] == (2 if s == 1 else 1)
        else:
            ok = d[i] == (2 if s == 1 else 1) and (zb[i] if s == 1 else zs[i]) and ((c[i] > o[i]) if s == 1 else (c[i] < o[i]))
        if not ok:
            continue
        e = c[i]
        stop = (sL[i] - 0.1 * atr[i]) if s == 1 else (sH[i] + 0.1 * atr[i])
        risk = (e - stop) * s
        if not np.isfinite(risk) or risk <= 0:
            continue
        tgt = e + s * 2 * risk
        j0 = start_at[i]
        px, j = None, j0
        for j in range(j0, min(j0 + max_path, len(path))):
            hit, p_stop = _first_hit(po[j], ph[j], pl[j], s, stop, tgt)
            if hit == "both":
                px = p_stop * stop + (1 - p_stop) * tgt
            elif hit == "stop":
                px = stop if ((po[j] > stop) if s == 1 else (po[j] < stop)) else po[j]
            elif hit == "target":
                px = tgt
            if px is not None:
                break
        if px is None:
            if j0 >= len(path):
                continue
            j = min(j0 + max_path, len(path)) - 1
            px = pc[j]
        r = ((px - e) * s - cost) / risk
        rows.append({"t": sig.index[i], "trade_side": s, "r": r, "r_gross": (px - e) * s / risk, "risk": risk,
                     **{f: bool(V[f].iat[i]) for f in FEATURES}, "desk7": int(V.desk7.iat[i]), "ext13": int(V.ext13.iat[i]),
                     **{f: float(R[f].iat[i]) for f in RAW}})
        # one trade at a time: busy until the exit candle's signal-chart index
        exit_time = path.index[j]
        busy_until = int(np.searchsorted(sig.index.values, np.datetime64(exit_time), side="right")) - 1
    return pd.DataFrame(rows)


def tstat(r):
    r = np.asarray(r, float)
    if len(r) < 2 or r.std(ddof=1) == 0:
        return None, None
    t = r.mean() / (r.std(ddof=1) / math.sqrt(len(r)))
    return float(t), float(0.5 * math.erfc(t / math.sqrt(2)))


def spearman(x, y):
    from scipy.stats import spearmanr
    if len(x) < 10:
        return None, None
    rho, p = spearmanr(x, y)
    return float(rho), float(p / 2 if rho > 0 else 1 - p / 2)


def judge(T, cut, mid, min_hold):
    D, H = T[T.t < cut], T[T.t >= cut]
    out = {"n_disc": len(D), "n_hold": len(H), "avg_disc": round(float(D.r.mean()), 4) if len(D) else None,
           "avg_hold": round(float(H.r.mean()), 4) if len(H) else None,
           "avg_hold_gross": round(float(H.r_gross.mean()), 4) if len(H) else None}
    rho, prho = spearman(H.desk7, H.r) if len(H) else (None, None)
    out["H1_rho"], out["H1_p"], out["H1_pass"] = rho, prho, bool(rho is not None and rho > 0 and prho < 0.05 / CELLS)
    for name, col, thr in (("H2", "desk7", 6), ("H3", "ext13", 10)):
        d, h = D[D[col] >= thr], H[H[col] >= thr]
        h1, h2 = h[h.t < mid], h[h.t >= mid]
        t, p = tstat(h.r) if len(h) else (None, None)
        ok = (len(h) >= min_hold and len(d) and d.r.mean() > 0 and h.r.mean() > 0 and len(h1) and len(h2)
              and h1.r.mean() > 0 and h2.r.mean() > 0 and p is not None and p < 0.05 / CELLS)
        out[name] = {"n_disc": len(d), "avg_disc": round(float(d.r.mean()), 4) if len(d) else None, "n_hold": len(h),
                     "avg_hold": round(float(h.r.mean()), 4) if len(h) else None, "p": p, "pass": bool(ok)}
    out["by_desk7_hold"] = {int(k): [int(len(g)), round(float(g.r.mean()), 3)] for k, g in H.groupby("desk7")} if len(H) else {}
    return out


def run():
    results, all_trades = [], []
    for market in COST:
        jobs = []
        if os.path.exists(os.path.join(ROOT, M1_FILE[market])):
            m1 = read([M1_FILE[market]])
            day = resample(m1, "1D", offset="22h")
            for tf, rule in (("1min", None), ("5min", "5min"), ("15min", "15min"), ("1h", "1h")):
                jobs.append((tf, m1 if rule is None else resample(m1, rule), m1, day, 60))
        else:
            print(market, "no 1-minute data yet", flush=True)
        if all(os.path.exists(os.path.join(ROOT, p)) for p in H1_FILES[market]):
            h1 = read(H1_FILES[market])
            jobs.append(("4h", resample(h1, "4h"), h1, resample(h1, "1D", offset="22h"), 30))
        for tf, sig, path, day, mb in jobs:
            R = desk(sig, tf, day)
            V = confluence(R)
            step = pd.Timedelta(tf.replace("min", "min"))
            t0, t1 = sig.index[0], sig.index[-1]
            cut = t0 + (t1 - t0) * 0.6
            mid = cut + (t1 - cut) / 2
            for trig in ("T1", "T2"):
                T = simulate(sig, R, V, path, step, trig, COST[market], mb)
                if T.empty:
                    results.append({"market": market, "tf": tf, "trigger": trig, "n": 0})
                    continue
                T["market"], T["tf"], T["trigger"], T["hold"] = market, tf, trig, T.t >= cut
                all_trades.append(T)
                res = {"market": market, "tf": tf, "trigger": trig, "span": [str(t0), str(t1)],
                       **judge(T, cut, mid, 60 if tf == "4h" else 100)}
                results.append(res)
                print(f"{market:7s} {tf:5s} {trig} disc {res['n_disc']:5d} {res['avg_disc']} | hold {res['n_hold']:5d} "
                      f"{res['avg_hold']} (gross {res['avg_hold_gross']}) | rho {res['H1_rho'] if res['H1_rho'] is None else round(res['H1_rho'], 3)} "
                      f"| desk7>=6 {res['H2']['n_hold']} {res['H2']['avg_hold']} | ext13>=10 {res['H3']['n_hold']} {res['H3']['avg_hold']} "
                      f"{'H1' if res['H1_pass'] else ''}{' H2' if res['H2']['pass'] else ''}{' H3' if res['H3']['pass'] else ''}", flush=True)
    if all_trades:
        A = pd.concat(all_trades)
        A.to_csv(os.path.join(ROOT, "research", "engine_confluence_trades.csv.gz"), index=False)
        results.append({"H4": model_test(A)})
    with open(os.path.join(ROOT, "research", "engine_confluence_results.json"), "w") as f:
        json.dump(results, f, indent=1, default=str)
    return results


def model_test(A: pd.DataFrame) -> dict:
    try:
        from lightgbm import LGBMRegressor as M
        kw = {"n_estimators": 300, "learning_rate": 0.03, "num_leaves": 15, "min_child_samples": 50, "verbose": -1}
        name = "LightGBM"
    except Exception:
        from sklearn.ensemble import HistGradientBoostingRegressor as M
        kw = {"max_iter": 300, "learning_rate": 0.03, "min_samples_leaf": 50}
        name = "HistGradientBoosting"
    out = {"model": name}
    horizon = {"1min": "scalp", "5min": "scalp", "15min": "intraday", "1h": "intraday", "4h": "swing"}
    A = A.copy()
    A["horizon"] = A.tf.map(horizon)
    X_cols = FEATURES + RAW + ["desk7", "ext13", "trade_side"]
    rng = np.random.default_rng(0)
    for hz, g in A.groupby("horizon"):
        tr, te = g[~g.hold], g[g.hold]
        if len(tr) < 500 or len(te) < 200:
            out[hz] = {"skipped": f"too few trades ({len(tr)} train, {len(te)} test)"}
            continue
        X = lambda d: pd.concat([d[X_cols].astype(float), pd.get_dummies(d.market).astype(float), pd.get_dummies(d.tf).astype(float)], axis=1)
        Xtr, Xte = X(tr), X(te).reindex(columns=X(tr).columns, fill_value=0.0)
        m = M(**kw).fit(Xtr.fillna(-1), tr.r.clip(-3, 3))
        pred = m.predict(Xte.fillna(-1))
        k = max(1, int(0.2 * len(te)))
        top_m = te.r.to_numpy()[np.argsort(-pred)[:k]]
        top_b = te.r.to_numpy()[np.argsort(-(te.ext13.to_numpy() + rng.random(len(te)) * 1e-3))[:k]]
        diff = top_m.mean() - top_b.mean()
        boots = [rng.choice(top_m, k).mean() - rng.choice(top_b, k).mean() for _ in range(2000)]
        p = float((np.array(boots) <= 0).mean())
        out[hz] = {"n_test": len(te), "top20_model": round(float(top_m.mean()), 4), "top20_ext13": round(float(top_b.mean()), 4),
                   "all_test": round(float(te.r.mean()), 4), "p": p, "pass": bool(diff > 0 and p < 0.05)}
    return out


if __name__ == "__main__":
    for r in run()[-1:]:
        print(json.dumps(r, indent=1, default=str))
