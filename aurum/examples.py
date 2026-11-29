"""Concrete historical examples, shown the way the decision looked at the time.

Each example carries only what was knowable at the decision bar (the snapshot, the model's
estimate from the walk-forward model live that year, the reasons and the closest earlier
look-alikes), and keeps the outcome in a separate block so a viewer can judge first and
reveal afterwards. Examples come from the validation split only.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .discovery import NUMERIC_FEATURES
from .config import EMBARGO_HOURS
from . import opportunity as O
from .tracking import reasons, compat_table, tier

SNAPSHOT = [("session", "session"), ("regime_trend", "daily regime"), ("regime_vol", "volatility"),
            ("regime_char", "market"), ("stop_atr", "stop (ATR)"), ("rel_mom6", "6h move with trade (ATR)"),
            ("rel_mom24", "24h move with trade (ATR)"), ("adx", "ADX"), ("room_in_r", "room to next level (R)"),
            ("rel_mtf_votes", "timeframes agreeing"), ("rel_dist_ema20", "distance from EMA20 (ATR)")]


def lookalikes(D: pd.DataFrame, row: pd.Series, k: int = 5) -> list[dict]:
    """The k nearest earlier candidates of the same family and direction, on the standardised
    decision-time features. Only candidates that had closed (plus the embargo) before this
    decision are eligible, so a look-alike's outcome was known at the time."""
    feats = [c for c in NUMERIC_FEATURES if c in D]
    pool = D[(D["family"] == row["family"]) & (D["direction"] == row["direction"]) &
             (D["exit_time"] < row["tc"] - pd.Timedelta(hours=EMBARGO_HOURS)) & (D["split"] != "archive")]
    if len(pool) < k:
        return []
    disc = D[D["split"] == "discovery"]
    mu, sd = disc[feats].mean(), disc[feats].std().replace(0, 1)
    Z = ((pool[feats] - mu) / sd).fillna(0).clip(-4, 4).values
    z = ((row[feats].astype(float) - mu) / sd).fillna(0).clip(-4, 4).values
    dist = np.linalg.norm(Z - z, axis=1)
    j = np.argsort(dist)[:k]
    out = []
    for i in j:
        p = pool.iloc[i]
        out.append({"trade_id": p["trade_id"], "date": str(p["tc"])[:16], "setup": p["setup"], "r": float(p["r"]),
                    "anatomy": O.ANATOMY_NAME.get(p["anatomy"], p["anatomy"]), "distance": float(dist[i])})
    return out


def build(lab, D: pd.DataFrame, taxonomy_rows: list[dict], opp_report: dict, per_quadrant: int = 3,
          seed: int = 11) -> list[dict]:
    v = D[(D["split"] == "validation") & D["decile"].notna()]
    tax = {r["id"]: r for r in taxonomy_rows}
    arch = {a["id"]: a for a in opp_report.get("archetypes", [])}
    compat = compat_table(D)
    f = lab.f
    tc = f["tc"].values
    out = []
    for q in O.QUADRANTS:
        g = v[v["quadrant"] == q]
        if not len(g):
            continue
        for _, row in g.sample(min(per_quadrant, len(g)), random_state=seed).iterrows():
            a = int(row["idx"])
            e = int(np.searchsorted(tc, np.datetime64(row["exit_time"]), side="left"))
            before = f.iloc[max(0, a - 47): a + 1]
            after = f.iloc[a + 1: min(len(f), max(e, a + 1) + 6)]
            bars = lambda w: [[str(t)[:16], round(o, 2), round(h, 2), round(l, 2), round(c, 2)]  # noqa: E731
                              for t, o, h, l, c in zip(w["t"], w["open"], w["high"], w["low"], w["close"])]
            snap = {lab_: (row[c] if isinstance(row[c], str) else round(float(row[c]), 2)) for c, lab_ in SNAPSHOT if c in row}
            flags = [f"{fid} {t.get('name', '')}".strip() for fid, t in tax.items() if row.get(f"flag_{fid}") == 1]
            archs = [f"{aid} {a_['name']}" for aid, a_ in arch.items() if row.get(f"arch_{aid}") == 1]
            out.append({
                "trade_id": row["trade_id"], "quadrant": q, "quadrant_label": O.QUADRANTS[q],
                "decision_time": str(row["tc"])[:16], "setup": row["setup"], "family": row["family"],
                "direction": int(row["direction"]), "entry": round(float(row["plan_entry"]), 2),
                "stop": round(float(row["stop"]), 2),
                "target": round(float(row["plan_entry"] + row["direction"] * 2 * abs(row["plan_entry"] - row["stop"])), 2),
                "snapshot": snap, "flags": flags, "archetypes": archs,
                "tier": tier(row["decile"]), "decile": int(row["decile"]),
                "pred": {k: float(row[f"{k}_pred"]) for k in ("r", "hit1", "hit2", "inv", "mae48", "mfe48")},
                "reasons": reasons(row.rename({"decile": "decile_pred", "exec_q": "exec_q_pred",
                                               "anat_conf": "anat_conf_pred"}), tax, arch, compat),
                "lookalikes": lookalikes(D, row),
                "outcome": {"r": float(row["r"]), "anatomy": O.ANATOMY_NAME.get(row["anatomy"], row["anatomy"]),
                            "hit1": int(row["hit1"]), "hit2": int(row["hit2"]),
                            "mfe": float(row["mfe48"]), "mae": float(row["mae48"]), "exit": row["exit_reason"],
                            "exit_time": str(row["exit_time"])[:16]},
                "bars_before": bars(before), "bars_after": bars(after),
            })
    return out
