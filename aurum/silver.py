"""Silver: the pre-registered hypotheses in aurum/SILVER_PLAN.md (S1-S4), on silver's own data.

S5 (Aurum's market layer, the language and SMC on silver) runs through ``markets.run_market("xag")``.

Every hypothesis is judged on the plan's fixed gate: discovery average net R > 0 with t >= 2 and at
least 60 trades; validation average net R > 0 with t >= 1.5 and at least 30 trades; then the holdout
once, and only when the silver data reaches the end of the holdout. Every variant is a ledger trial.
Results are net of silver's own costs (markets.MARKETS["xag"]) and re-checked at 1.5x costs.

Interpretations the plan left open, fixed here before any run:
* S2 "silver has moved less than half as far, the same direction": silver's 3-hour move in gold's
  direction, in its own ATR, is below half of gold's move (silver flat or against counts as lagging).
  One silver trade at a time; signals while a trade is open are skipped.
* S3 days are New York trading days (17:00 New York roll). The stop is checked on the day's range
  before the z-score exit, which is taken at the day's close.
* S4 Asia range is 00:00-07:00 UTC, the London window 07:00-12:00 UTC, the New York close 21:00 UTC.
  "Gold confirms" means gold's hourly bar that closes at the same time also closes beyond gold's own
  Asia range the same way. One trade a day, the first break.
"""
from __future__ import annotations

import json
from pathlib import Path as FPath

import numpy as np
import pandas as pd

from . import data as D
from . import markets as MK
from .config import DATA, STORE
from .features import atr as _atr
from .simulator import Path, simulate
from .stats import summarise, jsonable

XAG = MK.MARKETS["xag"]
SPL = XAG.splits
OUT = STORE / "silver.json"
GATE = dict(min_disc=60, min_val=30, t_disc=2.0, t_val=1.5)


# ------------------------------------------------------------------ data

def load_silver() -> pd.DataFrame:
    """Silver hourly bars: the full Dukascopy download if present, otherwise the older research file."""
    full = DATA / "markets" / XAG.file
    df = pd.read_csv(full if full.exists() else DATA / "xagusd_h1.csv")
    df["t"] = pd.to_datetime(df["time_utc"])
    df = D.clean(df, 60)
    df["atr"] = _atr(df, 14).values
    return df


def load_gold() -> pd.DataFrame:
    g = D.load_h1(extend=True)[["t", "tc", "open", "high", "low", "close"]].copy()
    g["atr"] = _atr(g, 14).values
    return g


def split_of(t: pd.Series) -> np.ndarray:
    out = np.full(len(t), "", dtype=object)
    for name in ("discovery", "validation", "holdout"):
        a, b = SPL[name]
        out[(t >= pd.Timestamp(a)) & (t <= pd.Timestamp(b))] = name
    return out


def holdout_complete(s: pd.DataFrame) -> bool:
    return s["t"].max() >= pd.Timestamp(SPL["holdout"][1]) - pd.Timedelta(days=3)


# ------------------------------------------------------------------ the gate

def judge(led, spec: dict, desc: str, trades: pd.DataFrame, trials: int, holdout_ok: bool) -> dict:
    """Discovery, then validation, then the holdout once, for one variant. Logs to the ledger."""
    from .ledger import hyp_id
    st = {}
    for sp in ("discovery", "validation", "holdout"):
        r = trades.loc[trades["split"] == sp, "r"].values if len(trades) else np.array([])
        r15 = trades.loc[trades["split"] == sp, "r_stress"].values if len(trades) else np.array([])
        s = summarise(r)
        st[sp] = {"n": s["n"], "avg_r": s["avg_r"], "t": s["t"], "win": s["win"], "pf": s["pf"],
                  "avg_r_1p5x": float(np.mean(r15)) if len(r15) else np.nan}
    dv, vv = st["discovery"], st["validation"]
    pd_ = dv["n"] >= GATE["min_disc"] and (dv["avg_r"] or 0) > 0 and dv["t"] >= GATE["t_disc"] and dv["avg_r_1p5x"] > 0
    pv = pd_ and vv["n"] >= GATE["min_val"] and (vv["avg_r"] or 0) > 0 and vv["t"] >= GATE["t_val"] and vv["avg_r_1p5x"] > 0
    hid = hyp_id(spec)
    if not led.tested(hid, "discovery"):
        led.append({"hyp_id": hid, "split": "discovery", "origin": "silver", "spec": spec, "trials": trials, "description": desc,
                    "status": "passed_discovery" if pd_ else "rejected_discovery", "stats": dv})
    if pd_ and not led.tested(hid, "validation"):
        led.append({"hyp_id": hid, "split": "validation", "origin": "silver", "spec": spec, "description": desc,
                    "status": "passed_validation" if pv else "failed_validation", "stats": vv})
    opened = [x for x in led.records() if x.get("hyp_id") == hid and x.get("split") == "holdout"]
    if opened:
        hs = "opened before: " + opened[0].get("status", "")
    elif pv and not holdout_ok:
        hs = "waiting for data"            # opened once, so only on data that reaches the holdout's end
        st["holdout"] = {"n": st["holdout"]["n"]}
    elif pv:
        hv = st["holdout"]
        hs = ("validated" if (hv["avg_r"] or 0) > 0 and hv["t"] >= 2 else "weak_holdout" if (hv["avg_r"] or 0) > 0
              else "contradicted_holdout")
        led.append({"hyp_id": hid, "split": "holdout", "origin": "silver", "spec": spec,
                    "description": desc + ", holdout opened once", "status": hs, "stats": hv})
    else:
        hs = "sealed"
        st["holdout"] = {"n": st["holdout"]["n"]}
    return {**st, "holdout_status": hs,
            "verdict": "passed validation" if pv else "passed discovery only" if pd_ else "rejected in discovery"}


def _stress(res: dict) -> float:
    """R at 1.5x costs: the extra half of the cost the trade already paid."""
    return res["r"] - 0.5 * res.get("cost_r", 0.0)


# ------------------------------------------------------------------ S2: gold leads, silver follows

def s2_trades(s: pd.DataFrame, g: pd.DataFrame, path: Path, k: float) -> pd.DataFrame:
    j = s[["t", "tc", "close", "atr"]].merge(g[["t", "close", "atr"]], on="t", suffixes=("", "_g"))
    gm = (j["close_g"] - j["close_g"].shift(3)) / j["atr_g"]
    sm = (j["close"] - j["close"].shift(3)) / j["atr"]
    d = np.sign(gm)
    sig = (gm.abs() >= k) & (d * sm < 0.5 * gm.abs()) & j["atr"].gt(0)
    rows, busy_until = [], pd.Timestamp.min
    for i in np.flatnonzero(sig.values):
        tc = j["tc"].iat[i]
        if tc < busy_until:
            continue
        di, a = int(d.iat[i]), float(j["atr"].iat[i])
        stop = j["close"].iat[i] - di * 1.5 * a
        res = simulate(path, path.start_index(tc), di, stop, None, 24 * 60, a, costs=XAG.costs, target_r=2.0)
        if not res["filled"]:
            continue
        busy_until = res["exit_time"]
        rows.append({"t": tc, "direction": di, "r": res["r"], "r_stress": _stress(res), "exit_reason": res["exit_reason"]})
    T = pd.DataFrame(rows)
    if len(T):
        T["split"] = split_of(T["t"])
    return T


# ------------------------------------------------------------------ S3: gold/silver ratio extremes

def daily(df: pd.DataFrame) -> pd.DataFrame:
    """New York trading days (17:00 New York roll), labelled by the day they close."""
    ny = df["tc"].dt.tz_localize("UTC").dt.tz_convert("America/New_York")
    day = (ny + pd.Timedelta(hours=7)).dt.date
    out = df.assign(day=day).groupby("day").agg(open=("open", "first"), high=("high", "max"), low=("low", "min"),
                                               close=("close", "last"), t_first=("t", "first"), tc_last=("tc", "last"))
    out.index = pd.to_datetime(out.index)
    return out


def s3_trades(s: pd.DataFrame, g: pd.DataFrame, z_in: float) -> pd.DataFrame:
    sd, gd = daily(s), daily(g)
    j = sd.join(gd[["close"]].rename(columns={"close": "gclose"}), how="inner")
    ratio = j["gclose"] / j["close"]
    z = (ratio - ratio.rolling(60).mean()) / ratio.rolling(60).std()
    tr = pd.concat([j["high"] - j["low"], (j["high"] - j["close"].shift()).abs(), (j["low"] - j["close"].shift()).abs()], axis=1).max(axis=1)
    datr = tr.rolling(14).mean()
    hatr = s.set_index("t")["atr"]
    rows, i, n = [], 61, len(j)
    while i < n - 1:
        d = 0
        if z.iat[i] > z_in and ratio.iat[i] < ratio.iat[i - 1]:
            d = 1                    # silver cheap against gold and turning: buy silver
        elif z.iat[i] < -z_in and ratio.iat[i] > ratio.iat[i - 1]:
            d = -1
        if not d or not datr.iat[i] > 0:
            i += 1
            continue
        e = i + 1
        mid = j["open"].iat[e]
        ha = float(hatr.asof(j["t_first"].iat[e]))
        c = XAG.costs
        entry = mid + d * (c.spread(mid) / 2 + c.slippage(ha))
        risk = 2 * datr.iat[i]
        stop = mid - d * risk
        x, how = None, "time"
        for k in range(e, min(e + 20, n)):
            if (d > 0 and j["low"].iat[k] <= stop) or (d < 0 and j["high"].iat[k] >= stop):
                op = j["open"].iat[k]
                x, how = ((min(stop, op) if d > 0 else max(stop, op)) - d * c.slippage(ha)), "stop"
                break
            if np.sign(z.iat[k]) != np.sign(z.iat[i]):
                x, how = j["close"].iat[k], "z_exit"
                break
        else:
            k = min(e + 19, n - 1)
            x = j["close"].iat[k]
        exit_px = x - d * c.spread(x) / 2
        r = d * (exit_px - entry) / risk
        gross = d * (x - mid) / risk
        rows.append({"t": j["t_first"].iat[e], "direction": d, "r": r, "r_stress": r - 0.5 * (gross - r), "exit_reason": how})
        i = k + 1
    T = pd.DataFrame(rows)
    if len(T):
        T["split"] = split_of(T["t"])
    return T


# ------------------------------------------------------------------ S4: breakouts gold confirms

def _asia(df: pd.DataFrame) -> pd.DataFrame:
    h = df["t"].dt.hour
    a = df[h < 7].groupby(df["t"].dt.date).agg(ah=("high", "max"), al=("low", "min"), nb=("high", "size"))
    return a[a["nb"] >= 5]


def s4_trades(s: pd.DataFrame, g: pd.DataFrame, path: Path, arm: str) -> pd.DataFrame:
    sa, ga = _asia(s), _asia(g)
    gb = g.set_index("tc")
    rows = []
    for day, w in s[(s["t"].dt.hour >= 7) & (s["t"].dt.hour < 12)].groupby(s["t"].dt.date):
        if day not in sa.index or day not in ga.index:
            continue
        ah, al = sa.at[day, "ah"], sa.at[day, "al"]
        brk = w[(w["close"] > ah) | (w["close"] < al)]
        if not len(brk):
            continue
        b = brk.iloc[0]
        d = 1 if b["close"] > ah else -1
        gbar = gb.loc[b["tc"]] if b["tc"] in gb.index else None
        if gbar is None:
            continue
        gcon = (gbar["close"] > ga.at[day, "ah"]) if d > 0 else (gbar["close"] < ga.at[day, "al"])
        if (arm == "confirmed") != bool(gcon):
            continue
        a = float(b["atr"])
        stop = al if d > 0 else ah
        if abs(b["close"] - stop) > 2 * a:
            stop = b["close"] - d * 2 * a
        ny_close = pd.Timestamp(day) + pd.Timedelta(hours=21)
        mins = int((ny_close - b["tc"]) / pd.Timedelta(minutes=1))
        res = simulate(path, path.start_index(b["tc"]), d, stop, None, mins, a, costs=XAG.costs, target_r=2.0)
        if not res["filled"]:
            continue
        rows.append({"t": b["tc"], "direction": d, "r": res["r"], "r_stress": _stress(res), "exit_reason": res["exit_reason"]})
    T = pd.DataFrame(rows)
    if len(T):
        T["split"] = split_of(T["t"])
    return T


# ------------------------------------------------------------------ S1: the bot's gold rules, unchanged

def s1_trades(s: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """The bot's own strategy code (signals.py) on silver bars, its parameters unchanged, then silver's
    costs per trade: the full spread once plus slippage of 3% of an hourly ATR on entry and exit."""
    from .bot_anatomy import replay
    tmp = STORE / "cache" / "xagusd_h1_plain.csv"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    s.assign(time_utc=s["t"].dt.strftime("%Y-%m-%d %H:%M"))[["time_utc", "open", "high", "low", "close"]].to_csv(tmp, index=False)
    T, _ = replay(overrides={"history_csv": str(tmp), "history_extra_csv": [], "cost_per_trade": 0.0})
    a = pd.merge_asof(T[["sig_time"]].reset_index().sort_values("sig_time"), s[["tc", "atr"]].rename(columns={"tc": "sig_time"}),
                      on="sig_time", direction="backward").set_index("index")["atr"].reindex(T.index)
    cost = XAG.costs.spread_bps / 1e4 * T["entry"] + 2 * XAG.costs.slip_atr * a.values
    T["r_gross"] = T["r"]
    T["r"] = T["r_gross"] - cost / T["risk"]
    T["r_stress"] = T["r_gross"] - 1.5 * cost / T["risk"]
    T["t"] = T["sig_time"]
    T["exit_reason"] = T["how"]
    T["split"] = split_of(T["t"])
    return {k: v.reset_index(drop=True) for k, v in T.groupby("strategy")}


# ------------------------------------------------------------------ run

def run(ledger=None, only: list[str] | None = None) -> dict:
    from .ledger import Ledger
    led = ledger or Ledger()
    s, g = load_silver(), load_gold()
    path = Path.build(s, None)
    ok = holdout_complete(s)
    out = {"data_end": str(s["t"].max()), "holdout_data_complete": ok, "hypotheses": {}}

    def put(h, name, spec, desc, T, trials):
        r = judge(led, {"origin": "silver", "hyp": h, **spec, "version": 1}, desc, T, trials, ok)
        r["exits"] = T["exit_reason"].value_counts().to_dict() if len(T) else {}
        out["hypotheses"].setdefault(h, {})[name] = r

    if not only or "S2" in only:
        for k in (1.0, 1.5, 2.0):
            put("S2", f"gold {k} ATR", {"gold_move_atr": k}, f"S2 gold leads silver, gold 3h move >= {k} ATR", s2_trades(s, g, path, k), 3)
    if not only or "S3" in only:
        for z in (1.5, 2.0, 2.5):
            put("S3", f"z {z}", {"z": z}, f"S3 gold/silver ratio 60-day z beyond {z}, turning", s3_trades(s, g, z), 3)
    if not only or "S4" in only:
        for arm in ("confirmed", "unconfirmed"):
            put("S4", arm, {"arm": arm}, f"S4 silver London breakout of the Asia range, gold {arm}", s4_trades(s, g, path, arm), 2)
    if not only or "S1" in only:
        for strat, T in s1_trades(s).items():
            put("S1", strat, {"strategy": strat}, f"S1 the bot's {strat} rules on silver, unchanged", T, 3)
    OUT.write_text(json.dumps(jsonable(out), indent=1, default=str))
    return out


def table(out: dict) -> pd.DataFrame:
    rows = []
    for h, arms in out["hypotheses"].items():
        for name, r in arms.items():
            rows.append({"hyp": h, "variant": name,
                         **{f"{sp[:4]}_{k}": r[sp].get(k) for sp in ("discovery", "validation") for k in ("n", "avg_r", "t")},
                         "disc_1p5x": r["discovery"].get("avg_r_1p5x"), "verdict": r["verdict"], "holdout": r["holdout_status"]})
    return pd.DataFrame(rows)
