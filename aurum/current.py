"""The Current (aurum/CURRENT_PLAN.md, Part B): information beyond the chart, tested as standalone
signals of direction on its own horizon.

Every value is used only after it was public: COT after Friday's release, FRED a day after its date,
GLD holdings and CBOE closes after the New York close, a release hour once that hour has closed.
Trades enter at the next open, exit after a fixed hold, never overlap within a test and market, and
are measured in the market's ATR after the sweep's per-market costs.

    python -m aurum current
"""
from __future__ import annotations

import io
import json
import re
import urllib.request
import zipfile
from datetime import datetime

import numpy as np
import pandas as pd

from . import data as D
from . import sweep as SW
from .config import DATA, STORE, SPLITS
from .stats import jsonable

OUT = STORE / "current.json"
CACHE = STORE / "cache"
MACRO = DATA / "macro"
GLD_URL = "https://api.spdrgoldshares.com/api/v1/historical-archive?product=gld&exchange=NYSE&lang=en"
VIX3M_URL = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX3M_History.csv"
COT_URL = "https://publicreporting.cftc.gov/resource/72hh-3qpy.json"
UA = {"User-Agent": "Mozilla/5.0"}

COT = {"xauusd": "088691", "xagusd": "084691", "coppercmdusd": "085692", "lightcmdusd": "067651",
       "gascmdusd": "023651", "cocoacmdusd": "073732", "coffeecmdusx": "083731", "sugarcmdusd": "080732",
       "cottoncmdusx": "033661", "soybeancmdusx": "005602", "ojuicecmdusx": "040701"}
SOFTS = ["cocoacmdusd", "coffeecmdusx", "sugarcmdusd", "cottoncmdusx", "soybeancmdusx", "ojuicecmdusx"]
INDICES = ["usa500idxusd", "usatechidxusd", "usa30idxusd", "ussc2000idxusd"]
YEN = ["audjpy", "nzdjpy", "cadjpy", "eurjpy", "gbpjpy", "chfjpy"]
USD_MAJORS = {"eurusd": -1, "gbpusd": -1, "audusd": -1, "nzdusd": -1, "usdcad": 1, "usdchf": 1, "usdjpy": 1}
GATE = dict(disc_n=60, val_n=30, val_t=2.0, q=0.05, share=0.6, hold_t=2.0)


# ------------------------------------------------------------------ sources

def _get(url: str, timeout: int = 60) -> bytes:
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()


def fred(series: str) -> pd.Series:
    df = pd.read_csv(MACRO / f"{series}.csv")
    df.columns = ["date", "v"]
    df["date"] = pd.to_datetime(df["date"])
    df["v"] = pd.to_numeric(df["v"], errors="coerce")
    return df.dropna().set_index("date")["v"]


def gld() -> pd.Series:
    """GLD tonnes held, daily. Cached in store/cache (gitignored): the archive's terms bar redistribution."""
    p = CACHE / "gld_tonnes.csv"
    if not p.exists():
        z = zipfile.ZipFile(io.BytesIO(_get(GLD_URL)))
        ss = [re.sub(r"<[^>]+>", "", s) for s in re.findall(r"<si>(.*?)</si>", z.read("xl/sharedStrings.xml").decode(), re.S)]
        rows = []
        for r in re.findall(r"<row[^>]*>(.*?)</row>", z.read("xl/worksheets/sheet2.xml").decode(), re.S):
            rows.append([ss[int(v)] if 't="s"' in a else v for a, v in re.findall(r"<c ([^>]*)>(?:<f>.*?</f>)?<v>(.*?)</v>", r)])
        head = rows[0]
        di, ti = head.index("Date"), head.index("Tonnes of Gold")
        out = []
        for c in rows[1:]:
            try:
                out.append((datetime.strptime(c[di], "%d-%b-%Y"), float(c[ti])))
            except (ValueError, IndexError):
                continue
        CACHE.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(out, columns=["date", "tonnes"]).to_csv(p, index=False)
    df = pd.read_csv(p, parse_dates=["date"])
    return df.drop_duplicates("date").set_index("date")["tonnes"].sort_index()


def vix3m() -> pd.Series:
    p = CACHE / "vix3m.csv"
    if not p.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        p.write_bytes(_get(VIX3M_URL))
    df = pd.read_csv(p)
    df.columns = [c.strip().upper() for c in df.columns]
    return pd.Series(df["CLOSE"].values, index=pd.to_datetime(df["DATE"])).sort_index()


def cot() -> pd.DataFrame:
    """Managed money net long as a share of open interest, per market, by report date (CFTC open data)."""
    p = MACRO / "cot_disagg_mm.csv"
    if not p.exists():
        codes = ",".join(f"'{c}'" for c in COT.values())
        q = (f"{COT_URL}?$limit=50000&$select=report_date_as_yyyy_mm_dd,cftc_contract_market_code,open_interest_all,"
             f"m_money_positions_long_all,m_money_positions_short_all&$where=cftc_contract_market_code%20in({codes})")
        rows = json.loads(_get(q.replace(" ", "%20"), 120))
        df = pd.DataFrame(rows)
        df.columns = ["date", "code", "oi", "mm_long", "mm_short"]
        df.to_csv(p, index=False)
    df = pd.read_csv(p, dtype={"code": str})
    df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None).dt.normalize()
    df["code"] = df["code"].str.zfill(6)
    for c in ("oi", "mm_long", "mm_short"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["net"] = (df["mm_long"] - df["mm_short"]) / df["oi"]
    inv = {v: k for k, v in COT.items()}
    df["market"] = df["code"].map(inv)
    return df.dropna(subset=["market", "net"]).sort_values("date")


def funding() -> pd.Series:
    d = json.loads((MACRO / "funding_btcusdt.json").read_text())
    s = pd.Series([x[1] for x in d], index=pd.to_datetime([x[0] for x in d], unit="ms"))
    return s.sort_index()


# ------------------------------------------------------------------ prices

def daily_bars(h1: dict[str, pd.DataFrame], names) -> dict[str, pd.DataFrame]:
    out = {}
    for k in names:
        if k not in h1:
            continue
        d = SW.resample(h1[k], "D")
        d["label"] = (d["t"].dt.tz_localize("UTC").dt.tz_convert("America/New_York") + pd.Timedelta(hours=7)).dt.normalize().dt.tz_localize(None)
        d["atr"] = SW._atr(d["high"].values, d["low"].values, d["close"].values)
        out[k] = d.reset_index(drop=True)
    return out


def extreme(x: pd.Series, window: int, lo: float, hi: float) -> pd.Series:
    """+1 above the trailing `hi` quantile, -1 below `lo`, from past values only (the current one excluded)."""
    past = x.shift(1).rolling(window, min_periods=window // 2)
    up, dn = past.quantile(hi), past.quantile(lo)
    return pd.Series(np.where(x >= up, 1, np.where(x <= dn, -1, 0)), index=x.index).where(up.notna(), 0)


def trades_daily(bars: pd.DataFrame, name: str, sig: pd.Series, hold: int) -> pd.DataFrame:
    """sig: direction (+1/-1/0) indexed by the date the information became public. Entry at the open of the
    first daily bar labelled after that date; exit at the close of the hold-th bar; no overlap."""
    sig = sig[sig != 0].sort_index()
    lab = bars["label"].values
    rows, free = [], 0
    for when, d in sig.items():
        i = int(np.searchsorted(lab, np.datetime64(when), side="right"))
        if i < max(free, 15) or i + hold - 1 >= len(bars):
            continue
        a = bars["atr"].iat[i - 1]
        if not a > 0:
            continue
        e, x = bars["open"].iat[i], bars["close"].iat[i + hold - 1]
        c = SW.cost(name, np.array([e]), np.array([a * np.sqrt(60 / 1440)]))[0]
        rows.append({"market": name, "t": bars["tc"].iat[i], "d": int(d), "r": d * (x - e) / a - c / a, "cost": c / a})
        free = i + hold
    return pd.DataFrame(rows)


def trades_events(h1: pd.DataFrame, name: str, hold: int, min_move: float = 2.0) -> pd.DataFrame:
    """After an FOMC, CPI or jobs release hour that moved at least `min_move` hourly ATR: trade its direction
    from the next hour's open for `hold` hours."""
    ev = D.event_windows()
    rel = ev["start"] + pd.Timedelta(hours=1)
    t = h1["t"].values
    a = SW._atr(h1["high"].values, h1["low"].values, h1["close"].values)
    rows, free = [], 0
    for r in rel:
        i = int(np.searchsorted(t, np.datetime64(r.floor("h")), side="left"))
        if i >= len(h1) or h1["t"].iat[i] != r.floor("h") or i < max(free, 20) or i + hold >= len(h1):
            continue
        atr = a[i - 1]
        mv = (h1["close"].iat[i] - h1["open"].iat[i]) / atr if atr > 0 else 0
        if abs(mv) < min_move:
            continue
        d = int(np.sign(mv))
        e, x = h1["open"].iat[i + 1], h1["close"].iat[i + hold]
        c = SW.cost(name, np.array([e]), np.array([atr]))[0]
        rows.append({"market": name, "t": h1["tc"].iat[i], "d": d, "r": d * (x - e) / atr - c / atr, "cost": c / atr})
        free = i + hold + 1
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ the 29 tests

def build_tests() -> dict[str, pd.DataFrame]:
    h1 = SW.load_h1_all()
    need = ["xauusd", "xagusd", "coppercmdusd", "lightcmdusd", "gascmdusd", "usdcad", "btcusd", *SOFTS, *INDICES, *YEN, *USD_MAJORS]
    B = daily_bars(h1, need)
    T: dict[str, pd.DataFrame] = {}
    bd = pd.offsets.BDay(1)

    # Flow: GLD tonnes, public after the New York close of the date
    g = gld()
    T["F1"] = trades_daily(B["xauusd"], "xauusd", extreme(g.diff(5), 756, 0.2, 0.8), 5)
    T["F2"] = trades_daily(B["xauusd"], "xauusd", extreme(g.diff(20), 756, 0.2, 0.8), 20)

    # Crowd: managed money, public Friday after the Tuesday report
    C = cot()
    groups = [("C1", "C2", ["xauusd"]), ("C3", "C4", ["xagusd"]), ("C5", "C6", ["coppercmdusd"]),
              ("C7", "C8", ["lightcmdusd"]), ("C9", "C10", ["gascmdusd"]), ("C11", "C12", SOFTS)]
    for a_id, b_id, ms in groups:
        ta, tb = [], []
        for m in ms:
            s = C[C["market"] == m].set_index("date")["net"]
            s.index = s.index + pd.Timedelta(days=3)               # released on Friday
            if m in B:
                ta.append(trades_daily(B[m], m, extreme(s.diff(), 156, 0.2, 0.8), 5))
                tb.append(trades_daily(B[m], m, -extreme(s, 156, 0.1, 0.9), 20))
        T[a_id] = pd.concat(ta, ignore_index=True) if ta else pd.DataFrame()
        T[b_id] = pd.concat(tb, ignore_index=True) if tb else pd.DataFrame()

    # Rates and the dollar: FRED, public the next business day
    def lag(s):
        s = s.copy()
        s.index = s.index + bd
        return s
    T["R1"] = trades_daily(B["xauusd"], "xauusd", -extreme(lag(fred("DFII10").diff(5)), 756, 0.2, 0.8), 5)
    T["R2"] = trades_daily(B["xauusd"], "xauusd", -extreme(lag(fred("DTWEXBGS").pct_change(5)), 756, 0.2, 0.8), 5)
    T["R3"] = trades_daily(B["xauusd"], "xauusd", extreme(lag(fred("T10YIE").diff(5)), 756, 0.2, 0.8), 5)
    y2 = extreme(lag(fred("DGS2").diff(5)), 756, 0.2, 0.8)
    T["R4"] = trades_daily(B["usdjpy"], "usdjpy", y2, 5)
    T["R5"] = pd.concat([trades_daily(B[m], m, y2 * s, 5) for m, s in USD_MAJORS.items() if m in B], ignore_index=True)

    # Fear: CBOE closes, public after the close
    vix = fred("VIXCLS")
    spike = (vix.pct_change(5) >= 0.25).astype(int)
    T["V1"] = pd.concat([trades_daily(B[m], m, spike, 5) for m in INDICES if m in B], ignore_index=True)
    v3 = vix3m().reindex(vix.index).ffill()
    inv = (vix > v3).astype(int)
    T["V2"] = pd.concat([trades_daily(B[m], m, inv, 10) for m in INDICES if m in B], ignore_index=True)
    gvz = fred("GVZCLS")
    gd = B["xauusd"].set_index("label")["close"]
    g5 = np.sign(gd.diff(5)).reindex(gvz.index).ffill()
    T["V3"] = trades_daily(B["xauusd"], "xauusd", (-g5 * (gvz.pct_change(5) >= 0.25)).fillna(0).astype(int), 5)
    T["V4"] = pd.concat([trades_daily(B[m], m, -spike, 5) for m in YEN if m in B], ignore_index=True)

    # News: release hour's own move
    T["E1"] = trades_events(h1["xauusd"], "xauusd", 24)
    T["E2"] = trades_events(h1["xauusd"], "xauusd", 72)
    T["E3"] = pd.concat([trades_events(h1[m], m, 24).assign(r=lambda x: x["r"]) for m in USD_MAJORS if m in h1], ignore_index=True)
    T["E4"] = pd.concat([trades_events(h1[m], m, 24) for m in INDICES if m in h1], ignore_index=True)

    # Cross-asset
    oil = B["lightcmdusd"].set_index("label")["close"].pct_change(5)
    T["X1"] = trades_daily(B["usdcad"], "usdcad", -extreme(oil, 756, 0.2, 0.8), 5)
    f = funding().resample("D").mean().rolling(3).mean()
    T["X2"] = trades_daily(B["btcusd"], "btcusd", -extreme(f, 365, 0.1, 0.9), 3)
    return T


# ------------------------------------------------------------------ judging

def _stats(T: pd.DataFrame) -> dict:
    if not len(T):
        return {"n": 0, "avg_r": np.nan, "t": np.nan, "p": 1.0, "avg_r_1p5x": np.nan}
    wk = ((T["t"] - pd.Timestamp("2007-01-01")) // pd.Timedelta(days=7)).values
    u, cl = np.unique(wk, return_inverse=True)
    S = np.bincount(cl, weights=T["r"].values)[None, :]
    N = np.bincount(cl).astype(float)[None, :]
    Cs = np.bincount(cl, weights=T["cost"].values)[None, :]
    n, m, m15, t, p, _ = SW.phrase_stats(S, Cs, N)
    return {"n": int(n[0]), "avg_r": float(m[0]), "t": float(t[0]), "p": float(p[0]), "avg_r_1p5x": float(m15[0])}


def split(T: pd.DataFrame, name: str) -> pd.DataFrame:
    if not len(T):
        return T
    a, b = (pd.Timestamp(x) for x in SPLITS[name])
    return T[(T["t"] >= a) & (T["t"] <= b)]


def share_positive(T: pd.DataFrame) -> float:
    g = T.groupby("market")["r"].agg(["mean", "size"])
    g = g[g["size"] >= 5]
    return float((g["mean"] > 0).mean()) if len(g) else np.nan


def run(ledger=None) -> dict:
    from .ledger import Ledger, hyp_id
    led = ledger or Ledger()
    T = build_tests()
    rows = {}
    for k, X in T.items():
        dsc, val = split(X, "discovery"), split(X, "validation")
        rows[k] = {"disc": _stats(dsc), "val": _stats(val), "markets": int(X["market"].nunique()) if len(X) else 0,
                   "disc_share": share_positive(dsc) if len(dsc) else np.nan, "val_share": share_positive(val) if len(val) else np.nan,
                   "val_years": {int(y): float(v) for y, v in val.groupby(val["t"].dt.year)["r"].mean().items()} if len(val) else {}}
    keys = list(rows)
    p = np.array([rows[k]["disc"]["p"] if rows[k]["disc"]["n"] >= GATE["disc_n"] else 1.0 for k in keys])
    rej = SW.bh(np.nan_to_num(p, nan=1.0), GATE["q"])
    out = {"tests": {}, "gate": GATE}
    for k, bh_ok in zip(keys, rej):
        r = rows[k]
        dv, vv = r["disc"], r["val"]
        pooled = r["markets"] > 1
        if dv["n"] < GATE["disc_n"]:
            verdict = "too little history"
            pd_ = False
        else:
            pd_ = bool(bh_ok and dv["avg_r"] > 0 and dv["avg_r_1p5x"] > 0 and (not pooled or r["disc_share"] >= GATE["share"]))
            verdict = "passed discovery" if pd_ else "rejected in discovery"
        ny = sum(1 for v in r["val_years"].values() if v > 0)
        need_years = 3 if vv["n"] >= 40 else 2
        pv = pd_ and vv["n"] >= GATE["val_n"] and vv["avg_r"] > 0 and vv["t"] >= GATE["val_t"] and ny >= need_years \
            and (not pooled or r["val_share"] >= GATE["share"])
        spec = {"origin": "current", "test": k, "version": 1}
        hid = hyp_id(spec)
        if not led.tested(hid, "discovery"):
            led.append({"hyp_id": hid, "split": "discovery", "origin": "current", "spec": spec, "trials": 1,
                        "description": f"Current {k}", "status": "passed_discovery" if pd_ else "rejected_discovery", "stats": dv})
        if pd_ and not led.tested(hid, "validation"):
            led.append({"hyp_id": hid, "split": "validation", "origin": "current", "spec": spec, "description": f"Current {k}",
                        "status": "passed_validation" if pv else "failed_validation", "stats": vv})
        hold = None
        if pv:
            prior = [x for x in led.records() if x.get("hyp_id") == hid and x.get("split") == "holdout"]
            if prior:
                hold = {"status": "opened before: " + prior[0].get("status", "")}
            else:
                hold = _stats(split(T[k], "holdout"))
                hold["status"] = "proven" if hold["avg_r"] > 0 and hold["t"] >= GATE["hold_t"] else "weak" if hold["avg_r"] > 0 else "contradicted"
                led.append({"hyp_id": hid, "split": "holdout", "origin": "current", "spec": spec,
                            "description": f"Current {k}, holdout opened once", "status": hold["status"], "stats": hold})
            verdict = hold["status"]
        elif pd_:
            verdict = "failed validation"
        out["tests"][k] = {**r, "bh": bool(bh_ok), "verdict": verdict, "holdout": hold}
    OUT.write_text(json.dumps(jsonable(out), indent=1, default=str))
    return out


def table(out: dict) -> pd.DataFrame:
    return pd.DataFrame([{"test": k, "mk": v["markets"], "d_n": v["disc"]["n"], "d_R": v["disc"]["avg_r"], "d_t": v["disc"]["t"],
                          "d_p": v["disc"]["p"], "d_share": v["disc_share"], "v_n": v["val"]["n"], "v_R": v["val"]["avg_r"],
                          "v_t": v["val"]["t"], "verdict": v["verdict"]} for k, v in out["tests"].items()])
