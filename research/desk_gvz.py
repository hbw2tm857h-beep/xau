"""Does the options market's implied range (Cboe GVZ) sharpen today's map? Pre-registered 6 Dec 2026.

Today's map reads the chance that the day's high (low) is already in, and how much further it goes,
from the sixth of the day, the range used so far (in ADR) and where price sits in today's range.
Hypothesis: adding how wide options traders expect today to be helps. For each gold trading day the
previous Cboe GVZ close gives an implied 1-sd daily move, close x GVZ / 100 / sqrt(252); divided by
the 14-day ADR it says whether options expect a wider or narrower day than usual. Grouped into
thirds (cut points from the training days), it is added to the table as a fourth key.

Hourly gold, September 2009 to 2026 (GVZ starts 18 Sep 2009). Built on the first 70% of the days,
scored on the last 30%. Compared with the same table without GVZ on the same rows:
  1. Brier score of the chance the high is already in, and of the low;
  2. pinball (quantile) loss of the 80% room above the high and below the low;
  3. pinball loss of the median further move among days that did break (the halfway line).
GVZ is adopted only if it improves all three by at least 2% on both sides. Cells with fewer than 30
training days fall back to the table without GVZ.
"""
import numpy as np
import pandas as pd

from desk_outlook_alternatives import load
from desk_daymap import sessions


def pinball(y, q, tau):
    d = y - q
    return np.mean(np.maximum(tau * d, (tau - 1) * d))


def main():
    gold = pd.concat([load("../xau/data/xauusd_h1_2008_2015.csv"), load("../xau/data/xauusd_h1.csv")]).drop_duplicates("t").sort_values("t").reset_index(drop=True)
    df, d = sessions(gold, 2)
    g = pd.read_csv("../xau/data/macro/gvz_history.csv")
    g["date"] = pd.to_datetime(g.DATE, format="%m/%d/%Y").astype("datetime64[ns]")
    g = g.sort_values("date")
    dd = d.copy()
    dd["date"] = pd.to_datetime(dd.index).astype("datetime64[ns]")
    dd["prev_c"] = dd.c.shift(1)
    dd = pd.merge_asof(dd.sort_values("date"), g[["date", "GVZ"]].rename(columns={"date": "gdate"}).sort_values("gdate"),
                       left_on="date", right_on="gdate", allow_exact_matches=False, direction="backward")
    dd = dd[dd.gdate >= pd.Timestamp("2009-09-18")].dropna(subset=["GVZ", "adr", "prev_c"])
    dd["ivr"] = dd.prev_c * dd.GVZ / 100 / np.sqrt(252) / dd.adr
    dd = dd.set_index(dd.date.dt.date)
    days = sorted(dd.index)
    cut = days[int(len(days) * 0.7)]
    t1, t2 = dd.loc[[x for x in days if x < cut], "ivr"].quantile([1 / 3, 2 / 3]).values
    dd["gb"] = np.where(dd.ivr <= t1, 0, np.where(dd.ivr <= t2, 1, 2))

    df = df[df.day.isin(dd.index)].copy()
    n = df.day.map(dd.n)
    df["frac"] = df.groupby("day").cumcount() / n
    adr = df.day.map(dd.adr)
    H, L = df.day.map(dd.h), df.day.map(dd.l)
    hs, ls = df.groupby("day").high.cummax(), df.groupby("day").low.cummin()
    z = pd.DataFrame({"day": df.day, "fb": np.minimum((df.frac * 6).astype(int), 5), "ub": np.minimum(((hs - ls) / adr * 4).astype(int), 5),
                      "pb": np.minimum((((df.close - ls) / (hs - ls)).clip(0, 1).fillna(0.5) * 3).astype(int), 2), "gb": df.day.map(dd.gb),
                      "up_in": (H <= hs).astype(int), "dn_in": (L >= ls).astype(int), "rem_up": (H - hs) / adr, "rem_dn": (ls - L) / adr})
    tr, te = z[z.day < cut], z[z.day >= cut]
    base = ["fb", "ub", "pb"]
    full = base + ["gb"]
    print(f"days: train {len([x for x in days if x < cut])}, test {len([x for x in days if x >= cut])}; GVZ/ADR thirds at {t1:.3f}, {t2:.3f}")
    res = {}
    for side, yin, rem in (("high", "up_in", "rem_up"), ("low", "dn_in", "rem_dn")):
        out = {}
        for name, keys in (("without", base), ("with GVZ", full)):
            p_in = tr.groupby(keys)[yin].agg(["mean", "size"])
            q80 = tr.groupby(keys)[rem].quantile(0.8)
            brk = tr[tr[rem] > 0]
            q50 = brk.groupby(keys)[rem].agg(["median", "size"])
            if keys == full:
                pb_ = tr.groupby(base)[yin].mean()
                q80b = tr.groupby(base)[rem].quantile(0.8)
                q50b = brk.groupby(base)[rem].median()
            e = te.join(p_in, on=keys).join(q80.rename("q80"), on=keys)
            e = e.join(q50.rename(columns={"median": "q50", "size": "n50"}), on=keys)
            if keys == full:
                small = e["size"].fillna(0) < 30
                e.loc[small, "mean"] = e.loc[small].join(pb_.rename("pb_"), on=base)["pb_"]
                e.loc[small, "q80"] = e.loc[small].join(q80b.rename("qb"), on=base)["qb"]
                small50 = e["n50"].fillna(0) < 30
                e.loc[small50, "q50"] = e.loc[small50].join(q50b.rename("qb"), on=base)["qb"]
            e = e.dropna(subset=["mean", "q80", "q50"])
            eb = e[e[rem] > 0]
            out[name] = (((e["mean"] - e[yin]) ** 2).mean(), pinball(e[rem].values, e.q80.values, 0.8), pinball(eb[rem].values, eb.q50.values, 0.5), len(e))
        a, b = out["without"], out["with GVZ"]
        gains = [(a[i] - b[i]) / a[i] for i in range(3)]
        res[side] = gains
        print(f"{side}: Brier {a[0]:.4f} -> {b[0]:.4f} ({gains[0]:+.1%}); 80% room loss {a[1]:.4f} -> {b[1]:.4f} ({gains[1]:+.1%}); halfway loss {a[2]:.4f} -> {b[2]:.4f} ({gains[2]:+.1%}); n {a[3]}")
    ok = all(g >= 0.02 for side in res.values() for g in side)
    print("verdict:", "ADOPT" if ok else "do not adopt (needs at least 2% on all three, both sides)")


if __name__ == "__main__":
    main()
