"""The Aurum language: every candidate gets exactly one known word per slot, words follow their
written definitions, and the cross-market verdict needs three markets to call a word universal."""
import numpy as np
import pandas as pd

from aurum import lexicon as LX


def _cands(n=400, seed=1):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({
        "rel_d_trend": rng.choice([-1.0, 1.0], n), "rel_h4_trend": rng.choice([-1.0, 1.0], n),
        "rel_mom6": rng.normal(0, 2, n), "room_in_r_htf": rng.exponential(1.0, n), "rel_dist_ema20": rng.normal(0, 1.5, n),
        "event": rng.choice(["", "", "", "CPI"], n), "session": rng.choice(["asia", "london", "ny_overlap", "ny_late", "rollover"], n),
        "arch_A5": rng.integers(0, 2, n), "arch_A6": 0, "entry_ext": rng.normal(0.4, 0.7, n), "cost_frac": rng.uniform(0, 0.3, n)})


def test_one_known_word_per_slot():
    W = LX.read(_cands())
    for slot, spec in LX.SLOTS.items():
        assert W[slot].isin(list(spec["words"])).all(), slot


def test_words_follow_their_definitions():
    D = _cands()
    X = pd.DataFrame({"smc_choch_with": 0}, index=D.index)
    W = LX.read(D, X)
    both_with = (D["rel_d_trend"] > 0) & (D["rel_h4_trend"] > 0)
    assert (W.loc[both_with, "tide"] == "with").all()
    assert (W.loc[D["rel_mom6"] >= 1.5, "pulse"] == "driving").all()
    assert (W.loc[D["room_in_r_htf"] < 0.5, "ground"] == "wall").all()
    assert (W.loc[D["event"] != "", "clock"] == "news").all()
    assert (W.loc[D["arch_A5"] == 1, "hand"] == "tight").all()
    X.iloc[:5] = 1
    assert (LX.read(D, X)["pulse"].iloc[:5] == "turning").all()   # a fresh turn outranks raw momentum


def test_universal_needs_three_markets():
    def L(grade, d):
        return {"words": [{"slot": "hand", "word": "tight", "definition": "", "grade": grade,
                           "validation": {"delta": d}, "discovery": {"delta": d, "share": 0.5}}]}
    two = LX.consolidate({"a": L("proven", -0.1), "b": L("proven", -0.1), "c": L("likely", -0.1)})
    three = LX.consolidate({"a": L("proven", -0.1), "b": L("proven", -0.1), "c": L("proven", -0.1)})
    mixed = LX.consolidate({"a": L("proven", -0.1), "b": L("proven", 0.1)})
    assert two[0]["status"] == "fault on a, b" and three[0]["status"] == "universal fault" and mixed[0]["status"] == "mixed"
