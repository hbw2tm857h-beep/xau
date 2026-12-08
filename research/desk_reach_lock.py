"""Today's reach, locked (8 Dec 2026).

Bradley's critique of PR #183: the reach box changes direction far too often. It is
re-read on every candle from the live close's third of today's range, so price
crossing a third of the range, a new sixth of the day, or a new quarter of ADR used
can flip the side.

Candidate: make one call per day and hold it. The table is read only on the first
candle of each sixth of the day; the first time the likelier side's chance of a new
high (low) reaches a threshold, the side, the edge (today's high or low at that
moment), the median stop and the 80% cap are frozen until the day ends.

Table built on the first 70% of days, scored on the last 30% (hourly gold and
bitcoin, the same data as desk_daymap.py). Reported per threshold: share of days
with a call, how often the called side broke after the call, the average stated
chance (calibration), how often the frozen 80% cap held, and, for comparison, how
many times the current per-candle reading changed side on an average day.
"""
import numpy as np
import pandas as pd

from desk_outlook_alternatives import load
from desk_daymap import sessions


def frame(df, shift_h):
    df2, d = sessions(df, shift_h)
    df2 = df2[df2.day.isin(d.index)].copy()
    df2["frac"] = df2.groupby("day").cumcount() / df2.day.map(d.n)
    df2["adr"] = df2.day.map(d.adr)
    df2["H"], df2["L"] = df2.day.map(d.h), df2.day.map(d.l)
    df2["hs"], df2["ls"] = df2.groupby("day").high.cummax(), df2.groupby("day").low.cummin()
    df2["fb"] = np.minimum((df2.frac * 6).astype(int), 5)
    df2["ub"] = np.minimum(((df2.hs - df2.ls) / df2.adr * 4).astype(int), 5)
    df2["pb"] = np.minimum((((df2.close - df2.ls) / (df2.hs - df2.ls)).clip(0, 1).fillna(0.5) * 3).astype(int), 2)
    df2["up_in"] = (df2.H <= df2.hs).astype(int)
    df2["dn_in"] = (df2.L >= df2.ls).astype(int)
    df2["rem_up"] = (df2.H - df2.hs) / df2.adr
    df2["rem_dn"] = (df2.ls - df2.L) / df2.adr
    days = sorted(d.index)
    df2["test"] = df2.day >= days[int(len(days) * 0.7)]
    return df2


def run(frames, thresholds=(0.5, 0.6, 0.65, 0.7, 0.75, 0.8)):
    z = pd.concat([frame(df, sh).assign(m=name) for name, df, sh in frames])
    keys = ["fb", "ub", "pb"]
    tr = z[~z.test]
    t = tr.groupby(keys).agg(p_up=("up_in", "mean"), p_dn=("dn_in", "mean"),
                             u80=("rem_up", lambda x: x.quantile(0.8)), d80=("rem_dn", lambda x: x.quantile(0.8)))
    te = z[z.test].join(t, on=keys).dropna(subset=["p_up"]).copy()
    te["pu"], te["pd"] = 1 - te.p_up, 1 - te.p_dn
    te["side"] = np.where(te.pu >= te.pd, 1, -1)
    te["p"] = np.where(te.side == 1, te.pu, te.pd)
    # the current method: side on every candle where p >= 0.5, count changes per day
    cur = te[te.p >= 0.5]
    flips = cur.groupby(["m", "day"]).side.apply(lambda s: int((s.diff().fillna(0) != 0).sum()))
    for m in flips.index.get_level_values(0).unique():
        f = flips.loc[m]
        print(f"{m}: current box changes side {f.mean():.2f} times a day on hourly candles (days with 2+ changes {(f >= 2).mean():.0%})")
    # the locked rule: read only on the first candle of each sixth
    first = te[te.fb != te.groupby(["m", "day"]).fb.shift(1)]
    for m in te.m.unique():
        fm = first[first.m == m]
        ndays = fm.day.nunique()
        print(f"\n{m} locked call ({ndays} held-out days)")
        print("  threshold  days called  side broke  stated  cap held  median sixth")
        for thr in thresholds:
            c = fm[fm.p >= thr].groupby("day").head(1)
            hit = np.where(c.side == 1, c.up_in == 0, c.dn_in == 0)
            cap = np.where(c.side == 1, c.rem_up <= c.u80, c.rem_dn <= c.d80)
            print(f"  {thr:>9.2f}  {len(c) / ndays:>11.0%}  {hit.mean():>10.1%}  {c.p.mean():>6.1%}  {cap.mean():>8.1%}  {c.fb.median():>12.0f}")


if __name__ == "__main__":
    gold = pd.concat([load("../xau/data/xauusd_h1_2008_2015.csv"), load("../xau/data/xauusd_h1.csv")]).drop_duplicates("t").sort_values("t").reset_index(drop=True)
    btc = load("../xau/data/markets/btcusd_h1.csv.gz")
    run([("gold", gold, 2), ("bitcoin", btc, 0)])


def run_margin(frames, margins=(0.2, 0.3, 0.4, 0.5), floors=(0.6, 0.7)):
    """Follow-up: a call worth making says one side is likely to break AND the other side is
    likely already done. Gate on the likelier side's chance and on its lead over the other
    side, read on the first candle of each sixth from the second sixth on. Also reported:
    how often the other side broke after the call (the call was then only half right)."""
    z = pd.concat([frame(df, sh).assign(m=name) for name, df, sh in frames])
    keys = ["fb", "ub", "pb"]
    t = z[~z.test].groupby(keys).agg(p_up=("up_in", "mean"), p_dn=("dn_in", "mean"),
                                     u80=("rem_up", lambda x: x.quantile(0.8)), d80=("rem_dn", lambda x: x.quantile(0.8)))
    te = z[z.test].join(t, on=keys).dropna(subset=["p_up"]).copy()
    te["pu"], te["pd"] = 1 - te.p_up, 1 - te.p_dn
    te["side"] = np.where(te.pu >= te.pd, 1, -1)
    te["p"] = np.where(te.side == 1, te.pu, te.pd)
    te["q"] = np.where(te.side == 1, te.pd, te.pu)
    first = te[(te.fb != te.groupby(["m", "day"]).fb.shift(1)) & (te.fb >= 1)]
    for m in te.m.unique():
        fm = first[first.m == m]
        ndays = te[te.m == m].day.nunique()
        print(f"\n{m} locked call with a lead ({ndays} held-out days)")
        print("  floor  lead  days called  side broke  stated  other broke  stated  cap held  sixth")
        for fl in floors:
            for mg in margins:
                c = fm[(fm.p >= fl) & (fm.p - fm.q >= mg)].groupby("day").head(1)
                if len(c) == 0:
                    continue
                hit = np.where(c.side == 1, c.up_in == 0, c.dn_in == 0)
                oth = np.where(c.side == 1, c.dn_in == 0, c.up_in == 0)
                cap = np.where(c.side == 1, c.rem_up <= c.u80, c.rem_dn <= c.d80)
                print(f"  {fl:>5.2f}  {mg:>4.2f}  {len(c) / ndays:>11.0%}  {hit.mean():>10.1%}  {c.p.mean():>6.1%}  {oth.mean():>11.1%}  {c.q.mean():>6.1%}  {cap.mean():>8.1%}  {c.fb.mean():>5.1f}")


if __name__ == "__main__":
    run_margin([("gold", gold, 2), ("bitcoin", btc, 0)])
