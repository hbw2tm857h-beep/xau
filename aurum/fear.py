"""The fear rebound (aurum/FEAR_PLAN.md): the one structure the lens atlas found that pays after costs.
On daily bars, buy a market that has fallen hard over 100 days while options traders are afraid (the VIX
in the top fifth of its year), with the atlas's test trade (stop 1.5 ATR, target 2R, out after 24 days).

Every threshold is trailing, so each signal uses only what was known at that day's close. One position
per market at a time: after an entry the market is skipped for 24 bars, the longest the trade can last.

    python -c "from aurum import fear; fear.run()"            # discovery and validation only
    python -c "from aurum import fear; fear.run(judge=True)"  # opens the holdout, once
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import sweep as SW
from .config import STORE
from .current import fred
from .stats import jsonable

OUT = STORE / "fear_results.json"
HOLD = 24
RANK_DAYS, RANK_MIN = 1000, 250
TESTS = {
    "F1": "100-day fall in the bottom fifth of the market's own trailing range, VIX in its top fifth: long",
    "F2": "Distance below the 250-day high in the bottom fifth, VIX in its top fifth: long",
}
CONTROLS = {
    "C1": "F1's days, short instead (the inverse: should lose if the rebound is real)",
    "C2": "F1's 100-day fall alone, any VIX: long (does fear add anything?)",
}


def vix_rank() -> pd.Series:
    v = fred("VIXCLS")
    r = v.rolling(250, min_periods=120).rank(pct=True)
    r.index = r.index.astype("datetime64[ns]")
    return r.sort_index()


def trailing_rank(x: np.ndarray) -> np.ndarray:
    return pd.Series(x).rolling(RANK_DAYS, min_periods=RANK_MIN).rank(pct=True).values


def signals(f: pd.DataFrame, vr: pd.Series) -> dict[str, np.ndarray]:
    o, h, l, c = (f[k].values.astype(float) for k in ("open", "high", "low", "close"))
    a = SW._atr(h, l, c)
    sh = lambda x, k: np.concatenate([np.full(k, np.nan), x[:-k]])  # noqa: E731
    fall = trailing_rank((c - sh(c, 100)) / a)
    below = trailing_rank((c - pd.Series(h).rolling(250, min_periods=50).max().values) / a)
    key = pd.DataFrame({"tc": f["tc"].values.astype("datetime64[ns]")})
    key["day"] = key["tc"].dt.normalize() - pd.Timedelta(days=1)       # the previous US close at the latest
    j = pd.merge_asof(key.reset_index().sort_values("day"), vr.rename("v").to_frame(), left_on="day",
                      right_index=True).sort_values("index")
    fear = j["v"].values >= 0.8
    low = fall <= 0.2
    return {"F1": low & fear, "F2": (below <= 0.2) & fear, "C1": low & fear, "C2": low}


def take(sig: np.ndarray, R: np.ndarray, ok: np.ndarray) -> np.ndarray:
    """Indices of trades taken: a signal on a good bar with a known result, then 24 bars of no new trade."""
    out, nxt = [], -1
    for i in np.flatnonzero(sig & ok & np.isfinite(R)):
        if i >= nxt:
            out.append(i)
            nxt = i + HOLD + 1
    return np.array(out, dtype=int)


def trades(splits=("discovery", "validation")) -> pd.DataFrame:
    h1 = SW.load_h1_all()
    frames = {k: SW.resample(f, "D") for k, f in h1.items()}
    frames = {k: f for k, f in frames.items() if len(f) > 600}
    vr = vix_rank()
    rows = []
    for k, f in frames.items():
        B = SW.base_frame(f, "D")
        RL, RS = SW.probes(B, 1, k, "D")[0], SW.probes(B, -1, k, "D")[0]
        ok = SW.quality(B)
        sp = SW.split_code(f["tc"].values)
        names = {0: "discovery", 1: "validation", 2: "holdout"}
        allowed = np.isin(sp, [i for i, n in names.items() if n in splits])
        for test, sig in signals(f, vr).items():
            R = RS if test == "C1" else RL
            for i in take(sig & allowed, R, ok):
                rows.append({"test": test, "market": k, "group": SW.group(k), "split": names[int(sp[i])],
                             "time": f["tc"].iloc[i], "r": float(R[i])})
    return pd.DataFrame(rows)


def judge_one(t: pd.DataFrame) -> dict:
    """Mean net R with a t clustered by calendar month (crises hit every market in the same month)."""
    if len(t) < 2:
        return {"trades": len(t)}
    m = t.groupby(t["time"].dt.to_period("M"))["r"].agg(["sum", "count"])
    mean = t["r"].mean()
    resid = m["sum"] - mean * m["count"]
    se = np.sqrt((resid ** 2).sum() * len(m) / max(len(m) - 1, 1)) / len(t)
    g = t.groupby("group")["r"].agg(["mean", "count"])
    g = g[g["count"] >= 10]
    return {"trades": len(t), "months": len(m), "mean_r": mean, "t_month": mean / se if se > 0 else np.nan,
            "win": float((t["r"] > 0).mean()), "groups_positive": int((g["mean"] > 0).sum()), "groups": len(g),
            "by_group": g.round(3).to_dict("index"),
            "by_year": t.groupby(t["time"].dt.year)["r"].agg(["mean", "count"]).round(3).to_dict("index")}


def run(judge: bool = False) -> dict:
    splits = ("discovery", "validation", "holdout") if judge else ("discovery", "validation")
    T = trades(splits)
    out = {"tests": TESTS, "controls": CONTROLS, "results": {}}
    for test in list(TESTS) + list(CONTROLS):
        for s in splits:
            out["results"][f"{test} {s}"] = judge_one(T[(T["test"] == test) & (T["split"] == s)])
    if judge:
        for test in TESTS:
            h, v = out["results"][f"{test} holdout"], out["results"][f"{test} validation"]
            out["results"][f"{test} verdict"] = "pass" if (
                h.get("mean_r", -1) > 0 and h.get("t_month", 0) >= 2.24 and v.get("mean_r", -1) > 0
                and h.get("groups", 0) > 0 and h["groups_positive"] >= 0.6 * h["groups"]) else "fail"
    OUT.write_text(json.dumps(jsonable(out), indent=1, default=str))
    record(out)
    return out


def record(out: dict, ledger=None) -> None:
    from .ledger import Ledger, hyp_id
    led = ledger or Ledger()
    for test in TESTS:
        d = out["results"].get(f"{test} discovery", {})
        spec = {"origin": "fear", "test": test, "version": 1}
        hid = hyp_id(spec)
        if not led.tested(hid, "discovery"):
            led.append({"hyp_id": hid, "split": "discovery", "origin": "fear", "spec": spec, "trials": 1,
                        "description": f"Fear rebound {test}", "status": "rejected_discovery",
                        "stats": {k: v for k, v in d.items() if k in ("trades", "mean_r", "t_month")}})
