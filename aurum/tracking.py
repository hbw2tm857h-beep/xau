"""Continuous intelligence: every new candidate becomes a forward observation.

A version of the quality model is frozen with the time it was frozen. From then on, each new
candidate (lab setups and the bot's own signals) gets a prediction record in
store/opportunity_predictions.jsonl before its outcome exists, with the reasons. Once its 48-hour
window has passed, an outcome record is appended: what happened, its anatomy, whether its path
matched any known shape, and whether the predicted anatomy was right. The file is append-only.

Nothing here changes live signals. Forward results only feed the research gates.
"""
from __future__ import annotations

import json
import pickle
import time

import numpy as np
import pandas as pd

from .config import STORE, CACHE, SPLITS, DESIGN_SPLITS
from .stats import jsonable
from . import opportunity as O
from . import lexicon as LX


def _words(lab, X: pd.DataFrame) -> list[dict] | None:
    """The language's five words for each row (None for candidate sets without the inputs)."""
    try:
        from . import smc as SMC
        if "idx" not in X or "rel_d_trend" not in X:
            return None
        W = LX.read(X, SMC.trade_features(X, SMC.smc_frame(lab.f)).set_index(X.index))
        return W.to_dict("records")
    except Exception:  # noqa: BLE001 - a reading is extra; it must never stop tracking
        return None

FROZEN = STORE / "opportunity_frozen.json"
LOG = STORE / "opportunity_predictions.jsonl"


def paths(market: str = "gold"):
    """Gold's frozen record and log stay where they were; each other market has its own."""
    if market == "gold":
        return FROZEN, LOG
    d = STORE / "markets" / market
    d.mkdir(parents=True, exist_ok=True)
    return d / "opportunity_frozen.json", d / "opportunity_predictions.jsonl"

TIER = [(10, "prioritise"), (8, "qualifies"), (4, "neutral"), (1, "reject")]


def tier(decile) -> str:
    if decile is None or (isinstance(decile, float) and np.isnan(decile)):
        return "unscored"
    return next(name for lo, name in TIER if decile >= lo)


def frozen_version(data_end: str, market: str = "gold") -> dict:
    """The frozen record for the current model id, created the first time this id is seen.
    The first version is frozen at the start of the forward split; a later version is frozen at
    the data end when it first runs, so it is only ever scored on data it never saw."""
    frozen, _ = paths(market)
    allv = json.loads(frozen.read_text()) if frozen.exists() else []
    mid = O.model_id()
    for v in allv:
        if v["model_id"] == mid:
            return v
    at = SPLITS["forward"][0] if not allv else data_end
    v = {"model_id": mid, "frozen_at": at, "frozen_on": time.strftime("%Y-%m-%d"), "spec": O.MODEL_SPEC}
    frozen.write_text(json.dumps(allv + [v], indent=1))
    return v


def _models(D: pd.DataFrame, v: dict, market: str = "gold") -> dict:
    p = CACHE / f"opp_frozen_{'' if market == 'gold' else market + '_'}{v['model_id']}.pkl"
    if p.exists():
        return pickle.loads(p.read_bytes())
    d = O.prepare(D[D["split"] != "archive"])
    M = O.fit_models(d, pd.Timestamp(v["frozen_at"]))
    p.write_bytes(pickle.dumps(M))
    return M


def _read(market: str = "gold") -> list[dict]:
    _, log = paths(market)
    return [json.loads(x) for x in log.read_text().splitlines() if x.strip()] if log.exists() else []


def compat_table(D: pd.DataFrame) -> pd.DataFrame:
    """Setup x direction x daily regime expectancy on discovery (prior to everything it explains)."""
    d = D[D["split"] == "discovery"]
    base = d.groupby(["setup", "direction"])["r"].mean().rename("base")
    g = d.groupby(["setup", "direction", "regime_trend"])["r"].agg(["mean", "size"]).join(base)
    return g[g["size"] >= 40]


def reasons(row: pd.Series, tax: dict, arch: dict, compat: pd.DataFrame) -> list[str]:
    """Plain reasons for a quality estimate: what the model expects, the replicated warning signs
    present, and how this setup has done in this regime."""
    out = [f"{tier(row.get('decile_pred')).capitalize()} (decile {int(row['decile_pred'])}): "
           f"expected {row['r_pred']:+.2f}R net, {row['hit1_pred']:.0%} chance of +1R before -1R, "
           f"{row['hit2_pred']:.0%} of +2R first."]
    out.append(f"Expected heat {row['mae48_pred']:.2f}R, expected best excursion {row['mfe48_pred']:.2f}R; "
               f"{row['inv_pred']:.0%} chance of being invalidated within 2 hours.")
    out.append(f"Setup quality {row['r_setup_pred']:+.2f}R, execution adds {row['exec_q_pred']:+.2f}R.")
    for fid, t in tax.items():
        if row.get(f"flag_{fid}") == 1 and t.get("replicated"):
            out.append(f"Warning sign {fid} {t['name']}: {t['verdict']} ({t['delta_r']:+.2f}R in discovery).")
    for aid, a in arch.items():
        if row.get(f"arch_{aid}") == 1 and "replicated" in a.get("verdict", ""):
            out.append(f"Archetype {aid} {a['name']}: {a['verdict']}.")
    k = (row["setup"], row["direction"], row["regime_trend"])
    if k in compat.index:
        c = compat.loc[k]
        out.append(f"This setup in a {row['regime_trend']} regime: {c['mean']:+.2f}R (n {int(c['size'])}) "
                   f"vs {c['base']:+.2f}R in all regimes.")
    if isinstance(row.get("anat_pred"), str):
        out.append(f"Most likely outcome shape: {row['anat_pred']} ({row['anat_conf_pred']:.0%}).")
    return out


def track(lab, D: pd.DataFrame, opp_report: dict, taxonomy_rows: list[dict], market: str = "gold",
          lexicon: dict | None = None) -> dict:
    """Log predictions for new forward candidates and outcomes for finished ones."""
    from .fingerprints import match_shape, PATH_COLS
    data_end = pd.Timestamp(lab.f["tc"].max())
    v = frozen_version(str(data_end), market)
    M = _models(D, v, market)
    if not M:
        return {"status": "no_model"}
    tax = {r["id"]: r for r in taxonomy_rows}
    arch = {a["id"]: a for a in opp_report.get("archetypes", [])}
    compat = compat_table(D)
    sets = {"lab": D}
    bot = getattr(lab, "opp_bot", {}).get("base") if getattr(lab, "opp_bot", None) else None
    if bot is not None:
        sets["bot"] = bot.assign(tc=bot["sig_time"])
    logged = _read(market)
    seen = {(r["kind"], r["model_id"], r["trade_id"]) for r in logged}
    n_pred = n_out = 0
    with open(paths(market)[1], "a") as fh:
        for src, X in sets.items():
            fw = X[X["tc"] > pd.Timestamp(v["frozen_at"])]
            if not len(fw):
                continue
            P = O.predict(M, O.prepare(fw)).add_suffix("_pred")
            # the frozen model's estimate replaces any walk-forward estimate already on the row
            fw = fw.drop(columns=[c for c in P.columns if c in fw]).join(P)
            done = (fw["fill_time"] + pd.Timedelta(hours=O.HORIZON_H)) <= data_end
            shape_j, unknown = match_shape(fw[PATH_COLS].fillna(0).values.astype(float), market=market)
            words = _words(lab, fw)
            for i, (_, r) in enumerate(fw.iterrows()):
                base = {"model_id": v["model_id"], "trade_id": r["trade_id"], "source": src}
                if ("prediction", v["model_id"], r["trade_id"]) not in seen:
                    fh.write(json.dumps(jsonable({
                        "kind": "prediction", **base, "logged": time.strftime("%Y-%m-%dT%H:%M"),
                        # True when the 48-hour window had already passed at logging time: the model
                        # was still frozen before the decision, but the record was written afterwards.
                        "backfilled": bool(done.iloc[i]),
                        "decision_time": str(r["tc"]), "setup": r["setup"], "direction": int(r["direction"]),
                        "tier": tier(r["decile_pred"]), "decile": int(r["decile_pred"]),
                        "pred": {k: float(r[f"{k}_pred"]) for k in ("r", "hit1", "hit2", "ft", "inv", "mfe48", "mae48", "r_setup", "exec_q")},
                        "anat_pred": r.get("anat_pred"),
                        "reading": words[i] if words else None,
                        "reasons": reasons(r, tax, arch, compat) + (LX.reading_notes(words[i], lexicon) if words else [])}),
                        default=str) + "\n")
                    n_pred += 1
                if done.iloc[i] and ("outcome", v["model_id"], r["trade_id"]) not in seen:
                    truth = O.ANAT_GROUP.get(r["anatomy"], "never got going")
                    fh.write(json.dumps(jsonable({
                        "kind": "outcome", **base, "logged": time.strftime("%Y-%m-%dT%H:%M"),
                        "r": float(r["r"]), "hit1": int(r["hit1"]), "hit2": int(r["hit2"]), "inv": int(r["inv"]),
                        "anatomy": r["anatomy"], "anatomy_name": O.ANATOMY_NAME.get(r["anatomy"]),
                        "anat_group": truth, "anat_correct": bool(r.get("anat_pred") == truth),
                        "path_shape": int(shape_j[i]), "unknown_pattern": bool(unknown[i])}), default=str) + "\n")
                    n_out += 1
    s = summary(v["model_id"], market)
    s.update({"frozen": v, "new_predictions": n_pred, "new_outcomes": n_out, "data_end": str(data_end)})
    return s


def summary(model_id: str | None = None, market: str = "gold") -> dict:
    recs = _read(market)
    mid = model_id or (recs[-1]["model_id"] if recs else None)
    pr = {r["trade_id"]: r for r in recs if r["kind"] == "prediction" and r["model_id"] == mid}
    oc = {r["trade_id"]: r for r in recs if r["kind"] == "outcome" and r["model_id"] == mid}
    rows = [{**pr[k], "outcome": oc.get(k)} for k in pr]
    res = [x for x in rows if x["outcome"]]
    out = {"model_id": mid, "predictions": len(rows), "resolved": len(res), "open": len(rows) - len(res),
           "backfilled": sum(1 for x in rows if x.get("backfilled")),
           "by_source": pd.Series([x["source"] for x in rows]).value_counts().to_dict() if rows else {}}
    if res:
        p1 = np.array([x["pred"]["hit1"] for x in res]); y1 = np.array([x["outcome"]["hit1"] for x in res])
        out["brier_hit1"] = float(np.mean((p1 - y1) ** 2))
        out["brier_hit1_base"] = float(np.mean((y1.mean() - y1) ** 2))
        out["pred_hit1_mean"], out["obs_hit1_mean"] = float(p1.mean()), float(y1.mean())
        out["anatomy_accuracy"] = float(np.mean([x["outcome"]["anat_correct"] for x in res]))
        out["unknown_patterns"] = int(sum(x["outcome"]["unknown_pattern"] for x in res))
        by = {}
        for x in res:
            by.setdefault(x["tier"], []).append(x["outcome"]["r"])
        out["by_tier"] = {k: {"n": len(v), "avg_r": float(np.mean(v))} for k, v in by.items()}
        out["recent"] = sorted(res, key=lambda x: x["decision_time"])[-12:]
    out["open_list"] = sorted([x for x in rows if not x["outcome"]], key=lambda x: x["decision_time"])[-12:]
    return jsonable(out)
