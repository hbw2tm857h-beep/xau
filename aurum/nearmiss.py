"""The live bot through the opportunity lens: its own signals, and the setups it turned down.

1. bot signals   every trade signals.py would have taken (its own code, replayed), scored by the
                 walk-forward quality model that was live in that year. Question: would the
                 quality estimate have told the bot's better trades from its worse ones?
2. near misses   the same replay with one entry filter switched off at a time. A trade that
                 appears only in the relaxed replay is a near miss: a setup the bot rejected for
                 exactly one reason. Question: are the filters rejecting good opportunities,
                 and could the quality estimate rescue any of them?

Only discovery and validation results are shown. signals.py and its CONFIG are never modified;
each relaxed replay runs on a copy of the configuration.
"""
from __future__ import annotations

import hashlib
import pickle

import numpy as np
import pandas as pd

from .config import CACHE, ROOT, DESIGN_SPLITS, SPLITS
from .stats import summarise, welch, jsonable
from . import opportunity as O


def _relaxations(S) -> dict[str, tuple[str, dict]]:
    f = dict(S.CONFIG["filters"])
    return {
        "h4": ("4-hour trend agreement", {"filters": {**f, "h4": False}}),
        "h4_cloud": ("4-hour cloud agreement", {"filters": {**f, "h4_cloud": False}}),
        "room": ("room to the next daily level", {"require_room": False}),
        "first_candle": ("first candle after the flip only", {"first_no_wick_only": False}),
        "flip_age": ("signal within 12 hours of the trend flip", {"max_bars_since_flip": 24, "h4_max_bars_since_flip": 12}),
    }


def _key(T: pd.DataFrame) -> pd.Series:
    return T["strategy"] + "|" + T["direction"].astype(str) + "|" + T["sig_time"].astype(str)


def prepare_bot(B: pd.DataFrame, lab) -> pd.DataFrame:
    """Bring replayed bot trades (bot_anatomy.attach_context output) to the lab's candidate schema."""
    B = B.copy()
    B["plan_entry"], B["stop"] = B["entry"], B["stop_px"]
    B["fill_idx"] = [lab.path.start_index(t - pd.Timedelta(hours=1)) for t in B["entry_time"]]
    B["fill_idx"] = B["fill_idx"].clip(upper=len(lab.path.t) - 1)
    B["fill_time"] = pd.to_datetime(lab.path.t[B["fill_idx"].values])
    B["entry_mid"] = B["entry"]
    L = O.path_labels(B, lab.path)
    B = pd.concat([B.reset_index(drop=True), L.drop(columns=["trade_id"]).reset_index(drop=True)], axis=1)
    B = O.add_archetypes(B, lab.f)
    B["anatomy"] = O.anatomy(B)
    return B


def _replays(lab) -> dict[str, pd.DataFrame]:
    from .bot_anatomy import replay, attach_context, _signals
    S = _signals()
    h = hashlib.sha1((ROOT / "signals.py").read_bytes()).hexdigest()[:10]
    p = CACHE / f"nearmiss_{h}_{str(lab.f['tc'].max())[:10]}.pkl"
    if p.exists():
        return pickle.loads(p.read_bytes())
    out = {}
    T, _ = replay()
    out["base"] = prepare_bot(attach_context(T, lab.f, lab.path), lab)
    base_keys = set(_key(out["base"]))
    for k, (_, ov) in _relaxations(S).items():
        R, _ = replay(overrides=ov)
        R = R[~_key(R).isin(base_keys)]
        if len(R):
            out[k] = prepare_bot(attach_context(R, lab.f, lab.path), lab)
        print(f"[near-miss] {k}: {len(R)} setups rejected by this filter alone")
    p.write_bytes(pickle.dumps(out))
    return out


def _tiers(g: pd.DataFrame) -> list[dict]:
    out = []
    for name, m in (("top 30%", g["decile"] >= 8), ("middle", g["decile"].between(4, 7)), ("bottom 30%", g["decile"] <= 3)):
        x = g.loc[m, "r"].values
        out.append({"tier": name, "n": int(len(x)), "avg_r": float(x.mean()) if len(x) else None,
                    "win": float((x > 0).mean()) if len(x) else None})
    return out


def run(lab) -> dict:
    models = getattr(lab, "opp_models", None)
    if not models:
        return {"status": "no_models"}
    S = __import__("aurum.bot_anatomy", fromlist=["_signals"])._signals()
    reps = _replays(lab)
    names = _relaxations(S)
    scored = {}
    for k, B in reps.items():
        P = O.score_with(models, B)
        scored[k] = B.join(P[["r", "hit1", "hit2", "decile", "exec_q", "r_setup", "anat"]].add_suffix("_pred"))
        scored[k]["decile"] = scored[k]["decile_pred"]
    base = scored["base"]
    d = base[base["split"].isin(DESIGN_SPLITS) & base["decile"].notna()]
    bot = {"n": int(len(d)), "all": summarise(d["r"].values), "by_tier": _tiers(d),
           "by_strategy": [{"strategy": s, "n": int(len(g)), "tiers": _tiers(g)} for s, g in d.groupby("strategy")],
           "anatomy": d["anatomy"].map(O.ANATOMY_NAME).value_counts(normalize=True).round(4).to_dict(),
           "top_minus_rest_t": float(welch(d.loc[d["decile"] >= 8, "r"], d.loc[d["decile"] < 8, "r"])[0])}
    near = []
    for k, B in scored.items():
        if k == "base":
            continue
        g = B[B["split"].isin(DESIGN_SPLITS) & B["decile"].notna()]
        if not len(g):
            continue
        top = g[g["decile"] >= 8]
        near.append({"filter": k, "name": names[k][0], "n": int(len(g)), "all": summarise(g["r"].values),
                     "bot_avg_r": bot["all"]["avg_r"], "by_tier": _tiers(g),
                     "rescued_n": int(len(top)), "rescued_avg_r": float(top["r"].mean()) if len(top) else None,
                     "strong_share": float(g["hit2"].mean()),
                     "verdict": ("filter rejects worse trades" if g["r"].mean() < bot["all"]["avg_r"] - 0.03 else
                                 "filter rejects trades as good as the ones it keeps" if g["r"].mean() >= bot["all"]["avg_r"] else
                                 "small cost, small benefit")})
    fwd = base[base["sig_time"] >= pd.Timestamp(SPLITS["forward"][0])]
    lab.opp_bot = scored
    return jsonable({"bot": bot, "near_misses": near, "forward_bot_signals": int(len(fwd)),
                     "note": "Bot R uses signals.py's own management (half at +1R, rest at +2R) and its $0.35 cost."})
