"""Tests for Aurum across markets: split isolation, per-market data handling, gold's identifiers
left unchanged, and one holdout per market."""
import gzip

import numpy as np
import pandas as pd

from aurum import config as C
from aurum import markets as MK
from aurum import opportunity as O
from aurum import fingerprints as FP
from aurum import tracking as TK
from aurum.ledger import Ledger

from test_opportunity import _synthetic


def test_market_context_swaps_and_restores_splits():
    before = dict(C.SPLITS)
    m = MK.MARKETS["btc"]
    with MK.market_context(m):
        assert C.SPLITS["discovery"] == m.splits["discovery"]
        assert O.SPLITS is C.SPLITS  # modules share the same dict, so they all see the swap
    assert C.SPLITS == before
    try:
        with MK.market_context(m):
            raise RuntimeError
    except RuntimeError:
        pass
    assert C.SPLITS == before


def _bars(path, start="2024-01-05 18:00", n=72):
    t = pd.date_range(start, periods=n, freq="h")
    px = 100 + np.arange(n) * 0.1
    df = pd.DataFrame({"time_utc": t.strftime("%Y-%m-%d %H:%M"), "open": px, "high": px + 0.5, "low": px - 0.5, "close": px})
    df.loc[3, ["high", "low"]] = df.loc[3, "open"]  # one flat filler bar
    with gzip.open(path, "wt") as fh:
        df.to_csv(fh, index=False)


def test_crypto_keeps_weekends_indices_do_not(tmp_path, monkeypatch):
    monkeypatch.setattr(MK, "MDATA", tmp_path)
    _bars(tmp_path / "btcusd_h1.csv.gz")
    _bars(tmp_path / "usa500idxusd_h1.csv.gz")
    b = MK.load_h1(MK.MARKETS["btc"])
    s = MK.load_h1(MK.MARKETS["spx"])
    assert (b["t"].dt.dayofweek == 5).any()
    assert not (s["t"].dt.dayofweek == 5).any()
    assert len(b) == 71  # the flat bar is dropped
    assert (b["tc"] - b["t"]).eq(pd.Timedelta(hours=1)).all()


def test_empty_features_are_dropped_and_context_is_used():
    d = O.prepare(_synthetic())
    d["vol_rel"] = np.nan
    d["ctx_weekend"] = 0
    F = O.feature_list(d)
    assert "vol_rel" not in F and "ctx_weekend" in F


def test_gold_spec_unchanged_other_markets_tagged():
    spec = {"origin": "opportunity", "kind": "quality_model"}
    assert O._mspec(spec, "gold") == spec
    assert O._mspec(spec, "btc")["market"] == "btc"


def test_each_market_has_its_own_holdout(tmp_path):
    led = Ledger(tmp_path / "ledger.jsonl")
    d = _synthetic()
    d["split"] = "holdout"
    d["decile"] = np.tile(np.arange(1, 11), len(d) // 10 + 1)[: len(d)]
    for k in ("r", "hit1", "hit2", "r_setup"):
        d[f"{k}_pred"] = d["rel_mom6"] * 0.01 if k.startswith("r") else 0.4
    d["exec_q"], d["cost_r"], d["win"] = 0.0, 0.05, (d["r"] > 0).astype(int)
    gold = O._holdout_once(led, "Qa", {"kind": "quality_model"}, {"passed": True}, d)
    btc = O._holdout_once(led, "Qa", {"kind": "quality_model", "market": "btc"}, {"passed": True}, d)
    btc2 = O._holdout_once(led, "Qb", {"kind": "quality_model", "market": "btc"}, {"passed": True}, d)
    assert gold["status"] == "opened_now" and btc["status"] == "opened_now"
    assert btc2["status"] == "already_opened"


def test_per_market_store_paths():
    assert FP.shapes_path("gold") == FP.SHAPES
    assert TK.paths("gold") == (TK.FROZEN, TK.LOG)
    assert "markets/eth" in str(TK.paths("eth")[1])
