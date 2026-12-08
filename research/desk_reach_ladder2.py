"""Today's reach ladder, round 2 (8 Dec 2026): sharper chances, and when.

Bradley asked to advance the forecast: sharper chances, when a level is usually reached,
magnets and alerts, and targets and stops. This file covers the first two; both are judged on
the last 30% of each market's days with everything fitted on the first 70%.

1. Sharper chances. The ladder's chance comes from a table of (sixth of the day, range used,
   position in today's range). Three more readings are added as adjustments on the log-odds
   of the table's chance, fitted per market and level by logistic regression with the table's
   log-odds as an offset:
     * trend: the side's agreement with the daily trend (last completed day's close against
       the 50-day EMA of daily closes): +1 with, -1 against;
     * volatility: the 14-day average daily range against its 100-day median, in three
       buckets (under 0.85, 0.85-1.15, over 1.15);
     * weekday: Monday and Friday.
   Pre-stated: the adjustments are used for a market if, on its held-out days, they lower the
   Brier score (pooled over the 8 levels) and the calibration gap stays at most 5 points on
   average and 10 at worst (bins with 100+ pairs).

2. When. For each market, level and sixth of the day: among training
   reads where the level was reached, the median number of hours from the read to the first
   touch. Judged by how often, on held-out reads that reached the level, the touch came by
   that time (50% is calibrated; pre-stated band 40-60%).

Results (8 Dec 2026, held out):
  * Sharper chances pass in 10 of 13 markets (not ETH, DAX, WTI), but the gain is small (Brier
    0.1204 to 0.1195 on gold). The one sizeable effect is Mondays: beyond-range moves are less
    likely (about -0.3 to -0.55 on the log-odds; a 50% level becomes about 38%). Trend and
    volatility move the chances by a few points. Used in the desk.
  * Timing: half-way times were a little late (55-63% of touches came by them); 11 of 13 within
    the band. Left out of the desk at Bradley's request.

Writes research/desk_reach_ladder2.json. Run: PYTHONPATH=. python research/desk_reach_ladder2.py
"""
import json
import math
import os
import sys

import numpy as np
import pandas as pd


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))
from engine.lab import harness as H  # noqa: E402
from desk_reach_lock import frame  # noqa: E402
from desk_reach_markets import KEYS, SHIFT, load  # noqa: E402
from desk_reach_ladder import STEPS, ladder, reach_cols  # noqa: E402

LEVELS = [f"u{k}" for k in range(4)] + [f"d{k}" for k in range(4)]


def readings(z, raw, shift_h):
    """Trend, volatility bucket, weekday per day (known before the day starts) and hours to the
    first touch of each level after each read."""
    df = raw.copy()
    df["day"] = (df.t + pd.Timedelta(hours=shift_h)).dt.date
    d = df.groupby("day").agg(c=("close", "last"), h=("high", "max"), l=("low", "min"))
    ema = d.c.ewm(span=50, adjust=False).mean()
    trend = np.sign(d.c - ema).shift(1)                         # last completed day
    rng = d.h - d.l
    adr = rng.rolling(14).mean().shift(1)
    vr = adr / rng.rolling(100).median().shift(1)
    vol = pd.cut(vr, [0, 0.85, 1.15, np.inf], labels=[0, 1, 2]).astype(float)
    wd = pd.Series(pd.to_datetime(pd.Index(d.index)).weekday, index=d.index)
    z = z.copy()
    z["trend"], z["vol"], z["wd"] = z.day.map(trend), z.day.map(vol), z.day.map(wd)
    return z




def features(z, side):
    up = side == "u"
    with_t = np.where(z.trend.values == (1 if up else -1), 1.0, np.where(z.trend.values == (-1 if up else 1), -1.0, 0.0))
    X = np.column_stack([with_t, (z.vol.values == 0).astype(float), (z.vol.values == 2).astype(float),
                         (z.wd.values == 0).astype(float), (z.wd.values == 4).astype(float)])
    return X


def logit(p):
    p = np.clip(p, 0.005, 0.995)
    return np.log(p / (1 - p))


def calib(pred, obs):
    b = np.minimum((pred * 10).astype(int), 9)
    rows = [(int((b == k).sum()), float(pred[b == k].mean()), float(obs[b == k].mean())) for k in range(10) if (b == k).sum()]
    w = np.array([n for n, _, _ in rows])
    g = np.array([abs(p - o) for _, p, o in rows])
    return float((g * w).sum() / w.sum()), float(max([abs(p - o) for n, p, o in rows if n >= 100] or [0]))


def main():
    out = {}
    print(f"{'market':8s} {'brier base':>10s} {'adjusted':>9s} {'gap':>6s} {'worst':>6s}  sharper?   by-time hit (50% target)")
    for m in H.MARKETS:
        raw = load(m)
        z = reach_cols(frame(raw, SHIFT[m]))
        z = readings(z, raw, SHIFT[m])
        z["read"] = z.fb != z.groupby("day").fb.shift(1)
        # hours to first touch for every read and level, from the read's close to the end of the day
        z = z.reset_index(drop=True)
        ttouch = {c: np.full(len(z), np.nan) for c in LEVELS}
        for _, g in z.groupby("day", sort=False):
            ii = g.index.to_numpy()
            hi, lo, t = g.high.to_numpy(), g.low.to_numpy(), g.t.to_numpy()
            for j, i in enumerate(ii):
                if not z.at[i, "read"]:
                    continue
                for k, x in enumerate(STEPS):
                    yu = z.at[i, "hs"] + x * z.at[i, "adr"]
                    yd = z.at[i, "ls"] - x * z.at[i, "adr"]
                    hu = np.flatnonzero(hi[j + 1:] > yu)
                    hd = np.flatnonzero(lo[j + 1:] < yd)
                    if len(hu):
                        ttouch[f"u{k}"][i] = (t[j + 1 + hu[0]] - t[j]) / np.timedelta64(1, "h")
                    if len(hd):
                        ttouch[f"d{k}"][i] = (t[j + 1 + hd[0]] - t[j]) / np.timedelta64(1, "h")
        R = z[z.read].dropna(subset=["trend", "vol", "wd"])
        tr, te = R[~R.test], R[R.test]
        base = ladder(tr)
        coefs, pb_all, pa_all, ob_all = {}, [], [], []
        for c in LEVELS:
            pt = tr.join(base[[c]].rename(columns={c: "pbase"}), on=KEYS).pbase.to_numpy()
            pe = te.join(base[[c]].rename(columns={c: "pbase"}), on=KEYS).pbase.to_numpy()
            Xt, Xe = features(tr, c[0]), features(te, c[0])
            # logistic regression with the table's log-odds as an offset: fit on the residual by
            # adding the offset as a fixed column with coefficient 1 (refit trick: weights via sklearn)
            off_t, off_e = logit(pt), logit(pe)
            yt = tr[c].to_numpy()
            # simple Newton steps with offset (5 coefficients + intercept)
            A = np.column_stack([np.ones(len(Xt)), Xt])
            b = np.zeros(A.shape[1])
            for _ in range(25):
                eta = off_t + A @ b
                p = 1 / (1 + np.exp(-eta))
                W = p * (1 - p)
                g = A.T @ (yt - p) - 1.0 * b                    # ridge 1.0
                Hs = (A * W[:, None]).T @ A + np.eye(len(b))
                b = b + np.linalg.solve(Hs, g)
            coefs[c] = [round(float(v), 4) for v in b]
            Ae = np.column_stack([np.ones(len(Xe)), Xe])
            pa = 1 / (1 + np.exp(-(off_e + Ae @ b)))
            pb_all.append(pe), pa_all.append(pa), ob_all.append(te[c].to_numpy())
        pb_, pa_, ob_ = (np.concatenate(x) for x in (pb_all, pa_all, ob_all))
        bb, ba = float(((pb_ - ob_) ** 2).mean()), float(((pa_ - ob_) ** 2).mean())
        gap, worst = calib(pa_, ob_)
        sharper = ba < bb and gap <= 0.05 and worst <= 0.10
        # when: median hours to touch among training reads that reached, by level and sixth
        Rt = z[z.read & ~z.test]
        Re = z[z.read & z.test]
        med, hit_by = {}, []
        for c in LEVELS:
            hrs_t = pd.Series(ttouch[c][Rt.index], index=Rt.index)
            mt = hrs_t.groupby(Rt.fb).median()
            med[c] = [round(float(mt.get(s, np.nan)), 2) if not math.isnan(mt.get(s, np.nan)) else None for s in range(6)]
            hrs_e = pd.Series(ttouch[c][Re.index], index=Re.index).dropna()
            lim = Re.loc[hrs_e.index].fb.map(mt)
            hit_by.append(((hrs_e <= lim).to_numpy(), lim.notna().to_numpy()))
        hb = np.concatenate([a[m_] for a, m_ in hit_by])
        when_ok = 0.40 <= hb.mean() <= 0.60
        out[m] = {"brier_base": round(bb, 4), "brier_adjusted": round(ba, 4), "adjusted_gap": round(gap, 4), "adjusted_worst": round(worst, 4),
                  "sharper": bool(sharper), "coefs": coefs, "coef_order": ["intercept", "with_trend", "vol_low", "vol_high", "monday", "friday"],
                  "median_hours": med, "held_out_hit_by_median": round(float(hb.mean()), 3), "when_ok": bool(when_ok)}
        print(f"{m:8s} {bb:10.4f} {ba:9.4f} {gap:6.3f} {worst:6.3f}  {'yes' if sharper else 'no ':3s}       {hb.mean():.1%} {'ok' if when_ok else 'off'}", flush=True)
    with open(os.path.join(ROOT, "research", "desk_reach_ladder2.json"), "w") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
