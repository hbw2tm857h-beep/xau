"""Can the desk's forecast carry real information? Pre-registered 6 Dec 2026.

Bradley's critique: the 10-candle range bracket rides along with live price and
has no forecasting substance. Two candidates with a forecast that is fixed in
time and conditional on what has happened so far, built on the first 70% of
the history and scored on the last 30% (hourly gold 2008-2026, hourly bitcoin):

1. Session map. At each hour of the trading day, given how far the session has
   already gone above its open and below it (in units of the 14-day average
   daily range, ADR) and the share of the day elapsed, forecast where the
   day's final high and low land: the 10th to 90th percentile of the remaining
   extension beyond the current high (and low), from training days in the same
   hour bucket and the same "range already used" bucket. Scored on coverage
   (80% nominal) and on width against the unconditional band built from the
   open alone (narrower at the same coverage = more information).

2. Race with the readings. Does adding the trend lean (price against the 50
   and 200 EMAs, the last 10-hour return) to the distance ratio improve the
   chance that the previous day's high is reached before its low? Logistic
   model fitted on training; scored by Brier against distance alone.

A candidate is worth drawing if its held-out coverage is within 3 points of
nominal and it is clearly narrower (1) or has a lower Brier (2).
"""
import numpy as np
import pandas as pd

from desk_outlook_alternatives import load


def sessions(df, shift_h):
    df = df.copy()
    df["day"] = (df.t + pd.Timedelta(hours=shift_h)).dt.date
    g = df.groupby("day")
    d = pd.DataFrame({"o": g.open.first(), "h": g.high.max(), "l": g.low.min(), "c": g.close.last(), "n": g.size()})
    d = d[d.n >= 18]
    d["adr"] = (d.h - d.l).rolling(14).mean().shift(1)
    return df, d.dropna()


def session_map(name, df, shift_h):
    df, d = sessions(df, shift_h)
    df = df[df.day.isin(d.index)].copy()
    df["k"] = df.groupby("day").cumcount()
    df["nday"] = df.day.map(d.n)
    df["frac"] = df.k / df.nday
    df["o"] = df.day.map(d.o)
    df["adr"] = df.day.map(d.adr)
    df["H"] = df.day.map(d.h)
    df["L"] = df.day.map(d.l)
    df["hi_sofar"] = df.groupby("day").high.cummax()
    df["lo_sofar"] = df.groupby("day").low.cummin()
    df["used"] = (df.hi_sofar - df.lo_sofar) / df.adr
    df["rem_up"] = (df.H - df.hi_sofar) / df.adr
    df["rem_dn"] = (df.lo_sofar - df.L) / df.adr
    df["fb"] = np.minimum((df.frac * 6).astype(int), 5)
    df["ub"] = np.minimum((df.used * 4).astype(int), 5)
    days = sorted(d.index)
    cut = days[int(len(days) * 0.7)]
    tr = df[df.day < cut]
    te = df[df.day >= cut]
    q = tr.groupby(["fb", "ub"]).agg(u10=("rem_up", lambda x: x.quantile(0.1)), u90=("rem_up", lambda x: x.quantile(0.9)),
                                     d10=("rem_dn", lambda x: x.quantile(0.1)), d90=("rem_dn", lambda x: x.quantile(0.9)), n=("rem_up", "size"))
    te = te.join(q, on=["fb", "ub"])
    te = te.dropna(subset=["u90"])
    # conditional: final high inside [hi_sofar + u10*adr, hi_sofar + u90*adr]
    hi_in = (te.rem_up >= te.u10) & (te.rem_up <= te.u90)
    lo_in = (te.rem_dn >= te.d10) & (te.rem_dn <= te.d90)
    width_c = ((te.u90 - te.u10) + (te.d90 - te.d10)).mean()
    # unconditional from the open: final high in [o + a*adr, o + b*adr]
    tr_d = d[d.index < cut]
    te_d = d[d.index >= cut]
    uo = ((tr_d.h - tr_d.o) / tr_d.adr).quantile([0.1, 0.9]).values
    do = ((tr_d.o - tr_d.l) / tr_d.adr).quantile([0.1, 0.9]).values
    u_cov = (((te_d.h - te_d.o) / te_d.adr).between(*uo)).mean()
    d_cov = (((te_d.o - te_d.l) / te_d.adr).between(*do)).mean()
    by_frac = te.assign(w=(te.u90 - te.u10) + (te.d90 - te.d10), hin=hi_in, lin=lo_in).groupby("fb").agg(width_adr=("w", "mean"), high_cov=("hin", "mean"), low_cov=("lin", "mean"), n=("w", "size"))
    print(name, "session map")
    print(f"  conditional: high inside 80% band {hi_in.mean():.3f}, low inside {lo_in.mean():.3f}, mean total width {width_c:.2f} ADR")
    print(f"  from the open only: high inside {u_cov:.3f}, low inside {d_cov:.3f}, total width {(uo[1]-uo[0]) + (do[1]-do[0]):.2f} ADR")
    print("  by share of the day elapsed (0 = first sixth):")
    print(by_frac.round(3).to_string())


def race_with_readings(name, df, shift_h):
    df = df.copy().reset_index(drop=True)
    c, hi, lo = df.close.values, df.high.values, df.low.values
    e50 = df.close.ewm(span=50, adjust=False).mean().values
    e200 = df.close.ewm(span=200, adjust=False).mean().values
    r10 = np.r_[np.full(10, np.nan), c[10:] / c[:-10] - 1]
    df["day"] = (df.t + pd.Timedelta(hours=shift_h)).dt.date
    g = df.groupby("day")
    dh, dl = g.high.max(), g.low.min()
    days = list(dh.index)
    ph = dict(zip(days[1:], dh.values[:-1]))
    pl = dict(zip(days[1:], dl.values[:-1]))
    rows = []
    cur = None
    n = len(df)
    for i in range(250, n - 1):
        dd = df.day.iat[i]
        if dd != cur:
            cur, rh, rl = dd, hi[i], lo[i]
        else:
            rh, rl = max(rh, hi[i]), min(rl, lo[i])
        if dd not in ph or not (rh < ph[dd] and rl > pl[dd]):
            continue
        du, dn = ph[dd] - c[i], c[i] - pl[dd]
        if du <= 0 or dn <= 0:
            continue
        first = None
        for j in range(i + 1, min(n, i + 120)):
            u, v = hi[j] >= ph[dd], lo[j] <= pl[dd]
            if u and v:
                break
            if u:
                first = 1
                break
            if v:
                first = 0
                break
        if first is None:
            continue
        p = dn / (du + dn)
        rows.append((i, p, np.sign(c[i] - e50[i]), np.sign(c[i] - e200[i]), np.sign(r10[i]), first))
    r = pd.DataFrame(rows, columns=["i", "p", "s50", "s200", "r10", "y"])
    cut = int(n * 0.7)
    tr, te = r[r.i < cut], r[r.i >= cut]

    def X(z):
        lp = np.log(np.clip(z.p, 1e-3, 1 - 1e-3) / (1 - np.clip(z.p, 1e-3, 1 - 1e-3)))
        return np.c_[np.ones(len(z)), lp, z.s50, z.s200, z.r10]

    w = np.zeros(5)
    Xt, yt = X(tr), tr.y.values
    for _ in range(3000):
        pr = 1 / (1 + np.exp(-Xt @ w))
        w -= 0.5 * Xt.T @ (pr - yt) / len(yt)
    pt = 1 / (1 + np.exp(-X(te) @ w))
    b_dist = ((te.p - te.y) ** 2).mean()
    b_model = ((pt - te.y) ** 2).mean()
    print(name, "race with readings")
    print(f"  Brier distance only {b_dist:.4f}, distance + readings {b_model:.4f}, weights {np.round(w, 3)}")


if __name__ == "__main__":
    gold = pd.concat([load("../xau/data/xauusd_h1_2008_2015.csv"), load("../xau/data/xauusd_h1.csv")]).drop_duplicates("t").sort_values("t").reset_index(drop=True)
    btc = load("../xau/data/markets/btcusd_h1.csv.gz")
    session_map("gold", gold, 2)
    session_map("bitcoin", btc, 0)
    race_with_readings("gold", gold, 2)
    race_with_readings("bitcoin", btc, 0)


def already_in(name, df, shift_h):
    """Follow-up (same day, after the session map's band over-covered because the day's
    extreme is often already in): is "the chance today's high (low) is already in" a
    calibrated number, and does a one-sided 80% limit on the remaining extension hold?"""
    df, d = sessions(df, shift_h)
    df = df[df.day.isin(d.index)].copy()
    df["k"] = df.groupby("day").cumcount()
    df["frac"] = df.k / df.day.map(d.n)
    df["adr"] = df.day.map(d.adr)
    H, L = df.day.map(d.h), df.day.map(d.l)
    hs, ls = df.groupby("day").high.cummax(), df.groupby("day").low.cummin()
    df["used"] = (hs - ls) / df.adr
    df["up_in"] = (H <= hs).astype(int)
    df["dn_in"] = (L >= ls).astype(int)
    df["rem_up"] = (H - hs) / df.adr
    df["rem_dn"] = (ls - L) / df.adr
    df["pos"] = ((df.close - ls) / (hs - ls)).clip(0, 1).fillna(0.5)
    df["fb"] = np.minimum((df.frac * 6).astype(int), 5)
    df["ub"] = np.minimum((df.used * 4).astype(int), 5)
    df["pb"] = np.minimum((df.pos * 3).astype(int), 2)
    days = sorted(d.index)
    cut = days[int(len(days) * 0.7)]
    tr, te = df[df.day < cut], df[df.day >= cut]
    keys = ["fb", "ub", "pb"]
    q = tr.groupby(keys).agg(p_up=("up_in", "mean"), p_dn=("dn_in", "mean"), u80=("rem_up", lambda x: x.quantile(0.8)), d80=("rem_dn", lambda x: x.quantile(0.8)))
    te = te.join(q, on=keys).dropna(subset=["p_up"])
    print(name, "already in")
    for side, p, y in (("high", "p_up", "up_in"), ("low", "p_dn", "dn_in")):
        b = pd.cut(te[p], [0, .2, .4, .6, .8, 1.0001], include_lowest=True)
        cal = te.groupby(b, observed=True).agg(predicted=(p, "mean"), happened=(y, "mean"), n=(y, "size"))
        brier = ((te[p] - te[y]) ** 2).mean()
        base = ((tr[y].mean() - te[y]) ** 2).mean()
        print(f"  {side}: Brier {brier:.4f} vs one overall rate {base:.4f}")
        print(cal.round(3).to_string())
    print(f"  one-sided 80% limit: high stayed under {(te.rem_up <= te.u80).mean():.3f}, low stayed above {(te.rem_dn <= te.d80).mean():.3f}")


if __name__ == "__main__":
    already_in("gold", gold, 2)
    already_in("bitcoin", btc, 0)


def build_table(frames):
    """The table the desk embeds: for each (sixth of the day, range used in quarters of ADR
    capped at 5, position in today's range in thirds) the share of days whose high (low) was
    already in, and the 80th percentile of the remaining extension in ADR. Also checks that a
    table built on one market holds on the other."""
    rows = []
    for name, df, sh in frames:
        df2, d = sessions(df, sh)
        df2 = df2[df2.day.isin(d.index)].copy()
        df2["frac"] = df2.groupby("day").cumcount() / df2.day.map(d.n)
        adr = df2.day.map(d.adr)
        H, L = df2.day.map(d.h), df2.day.map(d.l)
        hs, ls = df2.groupby("day").high.cummax(), df2.groupby("day").low.cummin()
        z = pd.DataFrame({"m": name, "fb": np.minimum((df2.frac * 6).astype(int), 5), "ub": np.minimum(((hs - ls) / adr * 4).astype(int), 5),
                          "pb": np.minimum((((df2.close - ls) / (hs - ls)).clip(0, 1).fillna(0.5) * 3).astype(int), 2),
                          "up_in": (H <= hs).astype(int), "dn_in": (L >= ls).astype(int), "rem_up": (H - hs) / adr, "rem_dn": (ls - L) / adr})
        rows.append(z)
    z = pd.concat(rows)
    keys = ["fb", "ub", "pb"]
    g, b = z[z.m == "gold"], z[z.m == "bitcoin"]
    tg = g.groupby(keys).agg(p=("up_in", "mean"))
    bb = b.join(tg, on=keys).dropna()
    print(f"gold table on bitcoin: Brier high {((bb.p - bb.up_in) ** 2).mean():.4f}")
    t = z.groupby(keys).agg(p_up=("up_in", "mean"), p_dn=("dn_in", "mean"), u80=("rem_up", lambda x: x.quantile(0.8)), d80=("rem_dn", lambda x: x.quantile(0.8)), n=("up_in", "size"))
    full = pd.MultiIndex.from_product([range(6), range(6), range(3)], names=keys)
    t = t.reindex(full)
    print("cells with fewer than 30 days:", int((t.n.fillna(0) < 30).sum()))
    t = t.fillna({"p_up": 0.5, "p_dn": 0.5, "u80": t.u80.median(), "d80": t.d80.median()})
    for col in ("p_up", "p_dn", "u80", "d80"):
        print(col, ", ".join(f"{v:.3f}" for v in t[col].values))


if __name__ == "__main__":
    build_table([("gold", gold, 2), ("bitcoin", btc, 0)])


def median_stop(frames):
    """Follow-up (6 Dec): where price most typically stops once today's high (low) does break.
    For each cell of the table, the median of the remaining extension among the days whose high
    (low) was not yet in, in ADR. Half of those days stopped short of it. Checked on the last 30%."""
    rows = []
    for name, df, sh in frames:
        df2, d = sessions(df, sh)
        df2 = df2[df2.day.isin(d.index)].copy()
        df2["frac"] = df2.groupby("day").cumcount() / df2.day.map(d.n)
        adr = df2.day.map(d.adr)
        H, L = df2.day.map(d.h), df2.day.map(d.l)
        hs, ls = df2.groupby("day").high.cummax(), df2.groupby("day").low.cummin()
        days = sorted(d.index)
        cut = days[int(len(days) * 0.7)]
        rows.append(pd.DataFrame({"m": name, "test": df2.day >= cut, "fb": np.minimum((df2.frac * 6).astype(int), 5), "ub": np.minimum(((hs - ls) / adr * 4).astype(int), 5),
                                  "pb": np.minimum((((df2.close - ls) / (hs - ls)).clip(0, 1).fillna(0.5) * 3).astype(int), 2),
                                  "rem_up": (H - hs) / adr, "rem_dn": (ls - L) / adr}))
    z = pd.concat(rows)
    keys = ["fb", "ub", "pb"]
    up, dn = z[z.rem_up > 0], z[z.rem_dn > 0]
    tu = up[~up.test].groupby(keys).rem_up.median()
    td = dn[~dn.test].groupby(keys).rem_dn.median()
    eu = up[up.test].join(tu.rename("m50"), on=keys).dropna()
    ed = dn[dn.test].join(td.rename("m50"), on=keys).dropna()
    print(f"held out: breakout days stopping short of the median line, high {(eu.rem_up <= eu.m50).mean():.3f}, low {(ed.rem_dn <= ed.m50).mean():.3f} (0.5 is calibrated)")
    full = pd.MultiIndex.from_product([range(6), range(3 * 0 + 6), range(3)], names=keys)
    fu = up.groupby(keys).rem_up.median().reindex(full)
    fd = dn.groupby(keys).rem_dn.median().reindex(full)
    fu, fd = fu.fillna(fu.median()), fd.fillna(fd.median())
    print("u50", ", ".join(f"{v:.3f}" for v in fu.values))
    print("d50", ", ".join(f"{v:.3f}" for v in fd.values))


if __name__ == "__main__":
    median_stop([("gold", gold, 2), ("bitcoin", btc, 0)])
