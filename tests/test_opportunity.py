"""Tests for the opportunity intelligence layer: labels, anatomy, causality, walk-forward
embargo, the one-time holdout rule, trial counting and the Discord payload limits."""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from aurum import opportunity as O
from aurum import tracking as TK
from aurum.simulator import Path as SimPath
from aurum.ledger import Ledger

ROOT = Path(__file__).resolve().parent.parent


def _path(highs, lows, closes, start="2020-01-06 00:00", minutes=15, news=None):
    n = len(highs)
    t = pd.date_range(start, periods=n, freq=f"{minutes}min").values
    o = np.r_[closes[0], closes[:-1]]
    return SimPath(t, np.asarray(o, float), np.asarray(highs, float), np.asarray(lows, float), np.asarray(closes, float),
                   np.full(n, minutes), np.zeros(n, bool) if news is None else np.asarray(news, bool), np.zeros(n, bool))


def _trade(direction=1, mid=100.0, risk=1.0, setup="pullback_ema", ref=100.0):
    return pd.DataFrame({"trade_id": ["X"], "fill_idx": [0], "entry_mid": [mid], "risk": [risk], "direction": [direction],
                         "fill_time": [pd.Timestamp("2020-01-06 00:00")], "ref_level": [ref], "setup": [setup]})


def test_hit1_before_stop():
    p = _path([100.5, 101.2, 102.3, 102], [99.5, 100.2, 101, 101], [100.2, 101, 102, 101.5])
    L = O.path_labels(_trade(), p)
    assert L.loc[0, "hit1"] == 1 and L.loc[0, "hit2"] == 1 and L.loc[0, "ft"] == 1 and L.loc[0, "inv"] == 0


def test_same_bar_tie_counts_as_loss():
    p = _path([101.5, 100], [98.5, 99], [100, 99.5])
    L = O.path_labels(_trade(), p)
    assert L.loc[0, "hit1"] == 0 and L.loc[0, "inv"] == 1


def test_short_side_mirrors_long():
    p = _path([100.2, 99.5, 98.5], [99.4, 98.8, 97.8], [99.5, 99, 98])
    L = O.path_labels(_trade(direction=-1), p)
    assert L.loc[0, "hit1"] == 1 and L.loc[0, "hit2"] == 1


def test_mfe_stops_counting_after_the_stop():
    # stopped on bar 1, then a big rally that the trade never saw
    p = _path([100.3, 100, 105], [99.7, 98.8, 100], [100, 99, 104.5])
    L = O.path_labels(_trade(), p)
    assert L.loc[0, "mfe48"] < 0.5 and L.loc[0, "hit1"] == 0


def test_false_break_only_for_breakout_setups():
    closes = np.r_[np.full(4, 100.5), np.full(4, 99.5), np.full(8, 100.0)]   # back below the level in hour 2
    p = _path(closes + 0.1, closes - 0.1, closes)
    assert O.path_labels(_trade(setup="breakout", ref=100.0), p).loc[0, "false_break"] == 1
    assert O.path_labels(_trade(setup="pullback_ema", ref=100.0), p).loc[0, "false_break"] == 0


def test_anatomy_priority():
    base = dict(r_gross=-1.0, exit_reason="stop", stop_news=0, false_break=0, post_hit_target=False, inv=0)
    rows = [
        dict(base, r=1.9, mfe_r=2.0, mae_r=0.2),                          # W1
        dict(base, r=-1.05, mfe_r=0.1, mae_r=1.0, stop_news=1),           # F1 beats everything
        dict(base, r=-1.05, mfe_r=1.2, mae_r=1.0),                        # F6
        dict(base, r=-1.05, mfe_r=0.1, mae_r=1.0, inv=1),                 # F5
        dict(base, r=-1.05, mfe_r=0.2, mae_r=1.0),                        # F8
        dict(base, r=-0.3, mfe_r=0.2, mae_r=0.6, exit_reason="time"),     # F9
    ]
    a = O.anatomy(pd.DataFrame(rows)).tolist()
    assert a == ["W1", "F1", "F6", "F5", "F8", "F9"]


def test_archetypes_use_only_past_bars():
    n = 400
    f = pd.DataFrame({"regime_char": np.where(np.arange(n) % 150 < 75, "trending", "ranging")})
    T = pd.DataFrame({"idx": [200, 300, 399], "family": "continuation", "range_atr": 1.0, "body_frac": 0.6,
                      "opp_touches": 1, "room_fwd": 2.0, "stop_atr": 1.2, "atr_ratio": 1.0, "rel_mom6": 0.0,
                      "event": "", "close": 2000.0, "atr": 5.0, "plan_entry": 2000.0, "stop": 1994.0,
                      "ref_level": 1999.0, "direction": 1})
    full = O.add_archetypes(T, f)
    for k, i in enumerate(T["idx"]):
        cut = O.add_archetypes(T.iloc[[k]].reset_index(drop=True), f.iloc[: i + 1])
        assert cut.loc[0, "arch_A1"] == full.loc[k, "arch_A1"]
        assert cut.loc[0, "arch_A2"] == full.loc[k, "arch_A2"]


def _synthetic(n=7000, seed=0):
    rng = np.random.default_rng(seed)
    tc = pd.date_range("2008-01-01", "2016-12-31", periods=n)
    d = pd.DataFrame({"trade_id": [f"T{i}" for i in range(n)], "tc": tc, "exit_time": tc + pd.Timedelta(hours=30), "year": tc.year, "split": "discovery",
                      "direction": rng.choice([-1, 1], n), "hour": tc.hour, "dow": tc.day_of_week,
                      "family": "continuation", "session": "london", "regime_trend": "bull", "regime_vol": "midvol",
                      "regime_char": "trending"})
    from aurum.discovery import NUMERIC_FEATURES
    for c in NUMERIC_FEATURES:
        d[c] = rng.normal(size=n)
    signal = d["rel_mom6"]
    d["r"] = np.where(rng.random(n) < 0.4 + 0.05 * np.tanh(signal), 1.8, -1.05)
    d["hit1"] = (d["r"] > 0).astype(int); d["hit2"] = d["hit1"]; d["ft"] = d["hit1"]; d["inv"] = 1 - d["hit1"]
    d["mfe48"] = rng.random(n) * 2; d["mae48"] = rng.random(n)
    d["anatomy"] = np.where(d["r"] > 0, "W1", "F8")
    return d


def test_fit_models_respects_the_embargo():
    d = O.prepare(_synthetic())
    end = pd.Timestamp("2015-01-01")
    M = O.fit_models(d, end)
    assert M["n_train"] == int((d["exit_time"] < end - pd.Timedelta(hours=72)).sum())
    assert len(M["cuts"]) == 9 and np.all(np.diff(M["cuts"]) >= 0)
    P = O.predict(M, d[d["year"] == 2015])
    assert P["hit1"].between(0, 1).all() and P["decile"].between(1, 10).all()
    assert set(P["anat"]).issubset({"worked", "never got going"})


def test_walk_forward_never_trains_on_its_own_year():
    d = _synthetic()
    seen = []
    orig = O.fit_models

    def spy(dd, end):
        seen.append((end, dd.loc[dd["exit_time"] < end - pd.Timedelta(hours=72), "exit_time"].max()))
        return orig(dd, end)
    O.fit_models = spy
    try:
        O.walk_forward(d, first_year=2014, verbose=False)
    finally:
        O.fit_models = orig
    assert seen and all(last < end for end, last in seen)


def test_gate_requires_every_check():
    ok = {"top_minus_rest": 0.1, "top_minus_rest_t": 3, "top30": {"avg_r": 0.02}, "spearman_decile": 0.9,
          "calibration": {"hit1": {"ece": 0.01}}}
    assert O.gate(ok, {"top_minus_rest": 0.05})["passed"]
    assert not O.gate(dict(ok, top30={"avg_r": -0.01}), {"top_minus_rest": 0.05})["passed"]
    assert not O.gate(ok, {"top_minus_rest": -0.01})["passed"]


def test_holdout_opens_once_per_family(tmp_path):
    led = Ledger(tmp_path / "ledger.jsonl")
    d = _synthetic()
    d["split"] = "holdout"
    d["decile"] = np.tile(np.arange(1, 11), len(d) // 10 + 1)[: len(d)]
    for k in ("r", "hit1", "hit2", "r_setup"):
        d[f"{k}_pred"] = d["rel_mom6"] * 0.01 if k.startswith("r") else 0.4
    d["exec_q"] = 0.0
    d["cost_r"] = 0.05
    d["win"] = (d["r"] > 0).astype(int)
    first = O._holdout_once(led, "Qa", {"kind": "quality_model"}, {"passed": True}, d)
    second = O._holdout_once(led, "Qb", {"kind": "quality_model"}, {"passed": True}, d)
    assert first["status"] == "opened_now"
    assert second["status"] == "already_opened" and second["opened_by"] == "Qa"
    assert O._holdout_once(Ledger(tmp_path / "x.jsonl"), "Qc", {}, {"passed": False}, d)["status"] == "sealed"


def test_ledger_counts_block_trials(tmp_path):
    led = Ledger(tmp_path / "l.jsonl")
    led.append({"hyp_id": "A", "split": "discovery"})
    led.append({"hyp_id": "B", "split": "discovery", "trials": 250})
    led.append({"hyp_id": "B", "split": "validation"})
    assert led.n_trials(include_legacy=False) == 251


def test_tiers():
    assert [TK.tier(d) for d in (10, 9, 8, 7, 4, 3, 1)] == ["prioritise", "qualifies", "qualifies", "neutral",
                                                         "neutral", "reject", "reject"]


def test_discord_views_fit_discord_limits_and_match_the_worker():
    from aurum import discord_view as DV
    p = ROOT / "lab_output" / "lab_results.json"
    R = json.loads(p.read_text()) if p.exists() else {}
    V = DV.views(R, {})
    for k, e in V.items():
        assert len(e["description"]) <= 4096 and DV._size(e) <= 6000, k
        for f in e.get("fields", []):
            assert len(f["value"]) <= 1024 and len(f["name"]) <= 256, k
    js = (ROOT / "bot" / "src" / "index.js").read_text()
    block = js[js.index("const AURUM_VIEWS"): js.index("].map(")]
    worker = re.findall(r'\["(\w+)", "', block)
    assert worker == [k for k, _, _ in DV.ORDER]
    assert set(worker) - {"example"} <= set(V)
    assert all(k in V for k, _, _ in DV.order(R) if k != "example") and len(DV.order(R)) <= 25
