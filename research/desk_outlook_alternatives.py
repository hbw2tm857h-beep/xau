"""Which forecast overlay for Lumn Desk holds up on data it has not seen?

Pre-registered 6 Dec 2026, before any result was looked at. Bradley wants the
desk to show the path of least resistance without guesswork, as accurately as
possible. The outlook cone (direction from where the readings lean) scored a
coin flip on BTC (51% on 15m, 49% on 3m). Three candidates are compared here
on hourly gold 2016-2026 and hourly bitcoin, each built on the first 70% of
the history and scored on the last 30%:

A. Direction of the next 10 candles from the trend lean (price against the
   200 EMA and the 50 EMA, both sides agreeing or not): the cone's kind of
   call, as the baseline. Score: share of correct directions.
B. Liquidity race: while both the previous day's high and low are untouched,
   which is reached first. Probability from the distance ratio alone
   (d_down / (d_up + d_down), no fitting), and from bins of that ratio fitted
   on the first 70%. Score: accuracy of "the nearer one first", Brier score
   against always saying 50%, and calibration by bin.
C. Expected range: how far price travels up and down over the next 10 candles,
   in ATR, as the training 10th to 90th percentile of each excursion. Score:
   how often the real excursion stays inside (80% is perfectly calibrated).

A candidate is accurate if its held-out score clearly beats its naive
baseline (A, B) or its coverage lands within 3 points of nominal (C).
"""
import gzip
import numpy as np
import pandas as pd

H = 10


def load(path):
    df = pd.read_csv(path, compression="gzip" if path.endswith(".gz") else None)
    tcol = [c for c in df.columns if "time" in c.lower()][0]
    df["t"] = pd.to_datetime(df[tcol])
    df = df[["t", "open", "high", "low", "close"]].dropna().sort_values("t").reset_index(drop=True)
    df = df[(df.high > df.low)].reset_index(drop=True)  # drop flat filler candles
    return df


def atr(df, n=14):
    pc = df.close.shift()
    tr = np.maximum(df.high - df.low, np.maximum((df.high - pc).abs(), (df.low - pc).abs()))
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def study(name, df, day_shift_h):
    out = {}
    df = df.copy()
    df["atr"] = atr(df)
    n = len(df)
    cut = int(n * 0.7)
    c = df.close.values
    hi = df.high.values
    lo = df.low.values
    a = df.atr.values

    # A. direction from trend lean
    e200 = df.close.ewm(span=200, adjust=False).mean().values
    e50 = df.close.ewm(span=50, adjust=False).mean().values
    lean = np.sign(c - e200) + np.sign(c - e50)
    fwd = np.full(n, np.nan)
    fwd[:-H] = c[H:] - c[:-H]
    ok = ~np.isnan(fwd) & (np.arange(n) > 200)
    tr_idx = ok & (np.arange(n) < cut)
    te_idx = ok & (np.arange(n) >= cut)
    call = {}
    for v in (-2, -1, 0, 1, 2):
        m = tr_idx & (lean == v)
        call[v] = np.sign(np.median(fwd[m])) if m.sum() > 30 else 0
    pred = np.array([call[v] for v in lean])
    m = te_idx & (pred != 0) & (fwd != 0)
    out["A_direction_right"] = float((np.sign(fwd[m]) == pred[m]).mean())
    out["A_n"] = int(m.sum())

    # B. race between the previous day's high and low
    day = (df.t + pd.Timedelta(hours=day_shift_h)).dt.date
    df["day"] = day
    g = df.groupby("day")
    dh = g.high.max()
    dl = g.low.min()
    days = list(dh.index)
    prev_h = dict(zip(days[1:], dh.values[:-1]))
    prev_l = dict(zip(days[1:], dl.values[:-1]))
    rows = []
    run_hi = run_lo = None
    cur = None
    for i in range(n - 1):
        d = df.day.iat[i]
        if d != cur:
            cur, run_hi, run_lo = d, hi[i], lo[i]
        else:
            run_hi, run_lo = max(run_hi, hi[i]), min(run_lo, lo[i])
        if d not in prev_h:
            continue
        ph, pl = prev_h[d], prev_l[d]
        if not (run_hi < ph and run_lo > pl):
            continue  # one side already taken today
        dup, ddn = ph - c[i], c[i] - pl
        if dup <= 0 or ddn <= 0:
            continue
        # which is reached first, looking ahead up to 5 days
        first = None
        for j in range(i + 1, min(n, i + 120)):
            up, dn = hi[j] >= ph, lo[j] <= pl
            if up and dn:
                first = None
                break
            if up:
                first = 1
                break
            if dn:
                first = 0
                break
        if first is None:
            continue
        rows.append((i, ddn / (dup + ddn), first))
    r = pd.DataFrame(rows, columns=["i", "p_up", "up_first"])
    trn = r[r.i < cut]
    tst = r[r.i >= cut]
    out["B_n_test"] = len(tst)
    out["B_nearer_first"] = float(((tst.p_up > 0.5) == (tst.up_first == 1)).mean())
    out["B_brier_ratio"] = float(((tst.p_up - tst.up_first) ** 2).mean())
    out["B_brier_coin"] = 0.25
    bins = np.linspace(0, 1, 11)
    trn_rate = trn.groupby(pd.cut(trn.p_up, bins)).up_first.mean()
    p_fit = pd.cut(tst.p_up, bins).map(trn_rate).astype(float).fillna(0.5)
    out["B_brier_fitted"] = float(((p_fit - tst.up_first) ** 2).mean())
    cal = tst.groupby(pd.cut(tst.p_up, [0, .2, .4, .6, .8, 1])).agg(predicted=("p_up", "mean"), actual=("up_first", "mean"), n=("up_first", "size"))
    out["B_calibration"] = cal.round(3).to_dict("index")

    # C. expected range over the next 10 candles
    up_ex = np.full(n, np.nan)
    dn_ex = np.full(n, np.nan)
    for i in range(n - H):
        up_ex[i] = (hi[i + 1:i + 1 + H].max() - c[i]) / a[i]
        dn_ex[i] = (c[i] - lo[i + 1:i + 1 + H].min()) / a[i]
    ok = ~np.isnan(up_ex) & (a > 0) & (np.arange(n) > 50)
    trm = ok & (np.arange(n) < cut)
    tem = ok & (np.arange(n) >= cut)
    u90 = np.quantile(up_ex[trm], 0.9)
    d90 = np.quantile(dn_ex[trm], 0.9)
    out["C_up90_atr"] = round(float(u90), 2)
    out["C_dn90_atr"] = round(float(d90), 2)
    out["C_up_coverage_90"] = float((up_ex[tem] <= u90).mean())
    out["C_dn_coverage_90"] = float((dn_ex[tem] <= d90).mean())
    u50 = np.quantile(up_ex[trm], 0.5)
    out["C_up_coverage_50"] = float((up_ex[tem] <= u50).mean())
    print(name)
    for k, v in out.items():
        print(f"  {k}: {v}")
    return out


if __name__ == "__main__":
    gold = pd.concat([load("../xau/data/xauusd_h1_2008_2015.csv"), load("../xau/data/xauusd_h1.csv")]).drop_duplicates("t").sort_values("t").reset_index(drop=True)
    study("gold H1 2008-2026", gold, 2)
    btc = load("../xau/data/markets/btcusd_h1.csv.gz")
    study("bitcoin H1", btc, 0)
