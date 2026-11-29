"""Energy on the bot's own trades (aurum/ENERGY_PLAN.md): does the one reliable non-directional reading
from the lens atlas improve the live gold strategies, as a filter (N1, N2) or as sizing (N3)?

    python -c "from aurum import energy; energy.run()"            # discovery and validation
    python -c "from aurum import energy; energy.run(judge=True)"  # opens the holdout for tests that passed
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .bot_anatomy import replay
from .config import STORE
from .stats import jsonable

OUT = STORE / "energy_results.json"
RANK_BARS = 2000
T_DISC, T_VAL = 2.13, 1.5
SPLITS = {"discovery": ("2008-01-01", "2017-12-31 23:59"), "validation": ("2018-01-01", "2021-12-31 23:59"),
          "holdout": ("2022-01-01", "2026-11-23 23:59")}


def readings(F) -> pd.DataFrame:
    """Energy ratio and compression age per H1 bar, each ranked against its trailing 2,000 bars.
    Indexed by the bar's close time (UTC, naive), so a signal sees only bars closed by then."""
    t = pd.DatetimeIndex([pd.Timestamp(b["t"]) for b in F.h1])
    t = (t.tz_convert(None) if t.tz is not None else t) + pd.Timedelta(hours=1)
    a = pd.Series(np.asarray(F.hatr, dtype=float), index=t)
    ratio = a / a.rolling(100).mean()
    amin = a.rolling(100).min()
    at_low = (a <= amin).astype(int)
    age = at_low.groupby(at_low.cumsum()).cumcount() / 100.0
    age[amin.isna()] = np.nan
    rk = lambda s: s.rolling(RANK_BARS, min_periods=500).rank(pct=True)  # noqa: E731
    return pd.DataFrame({"ratio": ratio, "age": age, "ratio_rank": rk(ratio), "age_rank": rk(age)}).sort_index()


def join(T: pd.DataFrame, E: pd.DataFrame) -> pd.DataFrame:
    T = T.copy()
    T["sig_time"] = pd.to_datetime(T["sig_time"])
    T = T.sort_values("sig_time")
    J = pd.merge_asof(T, E, left_on="sig_time", right_index=True, direction="backward")
    J["split"] = None
    for name, (a, b) in SPLITS.items():
        J.loc[(J["sig_time"] >= a) & (J["sig_time"] <= b), "split"] = name
    return J


def welch(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    d = a.mean() - b.mean()
    se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return float(d), float(d / se) if se > 0 else float("nan")


def weights(rank: pd.Series) -> pd.Series:
    return pd.Series(np.select([rank < 1 / 3, rank < 2 / 3], [0.5, 1.0], 1.5), index=rank.index)


def group_test(J: pd.DataFrame, col: str) -> dict:
    fav = J[col] > 0.5
    d, t = welch(J.loc[fav, "r"].values, J.loc[~fav, "r"].values)
    by = {s: {"favoured": round(float(g.loc[g[col] > 0.5, "r"].mean()), 3), "n_fav": int((g[col] > 0.5).sum()),
              "rest": round(float(g.loc[g[col] <= 0.5, "r"].mean()), 3), "n_rest": int((g[col] <= 0.5).sum())}
          for s, g in J.groupby("strategy")}
    return {"favoured": float(J.loc[fav, "r"].mean()), "rest": float(J.loc[~fav, "r"].mean()),
            "n_fav": int(fav.sum()), "n_rest": int((~fav).sum()), "diff": d, "t": t, "by_strategy": by}


def sizing_test(J: pd.DataFrame) -> dict:
    w = weights(J["ratio_rank"])
    w = w / w.mean()
    m = J.assign(wr=w * J["r"]).groupby(J["exit_time"].dt.to_period("M"))[["r", "wr"]].sum()
    diff = m["wr"] - m["r"]
    t = diff.mean() / (diff.std(ddof=1) / np.sqrt(len(diff))) if len(diff) > 2 else np.nan
    sharpe = lambda x: float(x.mean() / x.std(ddof=1) * np.sqrt(12)) if x.std(ddof=1) > 0 else np.nan  # noqa: E731
    return {"months": len(m), "diff": float(diff.mean()), "t": float(t), "sharpe_plain": sharpe(m["r"]),
            "sharpe_weighted": sharpe(m["wr"]), "trades": len(J)}


def run(judge: bool = False, ledger=None) -> dict:
    from .ledger import Ledger, hyp_id
    led = ledger or Ledger()
    T, F = replay()
    J = join(T, readings(F)).dropna(subset=["ratio_rank", "age_rank"])
    out = {"plan": "aurum/ENERGY_PLAN.md", "trades": len(J), "results": {}, "verdicts": {}}
    tests = {"N1": lambda g: group_test(g, "ratio_rank"), "N2": lambda g: group_test(g, "age_rank"), "N3": sizing_test}
    for k, fn in tests.items():
        r = {s: fn(J[J["split"] == s]) for s in ("discovery", "validation")}
        d, v = r["discovery"], r["validation"]
        enough = k == "N3" or (d["n_fav"] >= 100 and d["n_rest"] >= 100)
        passed = enough and d["diff"] > 0 and d["t"] >= T_DISC and v["diff"] > 0 and v["t"] >= T_VAL
        verdict = "passed validation" if passed else "rejected"
        if passed and judge:
            h = fn(J[J["split"] == "holdout"])
            r["holdout"] = h
            verdict = "pass" if h["diff"] > 0 else "fail on holdout"
        out["results"][k], out["verdicts"][k] = r, verdict
        spec = {"origin": "energy", "test": k, "version": 1}
        hid = hyp_id(spec)
        if not led.tested(hid, "discovery"):
            led.append({"hyp_id": hid, "split": "discovery", "origin": "energy", "spec": spec, "trials": 1,
                        "description": f"Energy {k} on the bot's trades", "status": "passed_discovery" if (enough and d["diff"] > 0 and
                        d["t"] >= T_DISC) else "rejected_discovery", "stats": {x: y for x, y in d.items() if x != "by_strategy"}})
    OUT.write_text(json.dumps(jsonable(out), indent=1, default=str))
    return out
