"""Silver study: the fixed gate, and the holdout staying shut until the data reaches its end."""
import numpy as np
import pandas as pd

from aurum import silver as SV


class Mem:
    def __init__(self):
        self.r = []

    def tested(self, h, sp):
        return any(x["hyp_id"] == h and x["split"] == sp for x in self.r)

    def append(self, rec):
        self.r.append(rec)

    def records(self):
        return self.r


def _trades(mean, n_disc=200, n_val=80, n_hold=60, seed=0):
    rng = np.random.default_rng(seed)
    t = list(pd.date_range("2009-01-05", periods=n_disc, freq="7D")) + \
        list(pd.date_range("2018-02-01", periods=n_val, freq="7D")) + \
        list(pd.date_range("2022-02-01", periods=n_hold, freq="7D"))
    r = rng.normal(mean, 1.0, len(t))
    T = pd.DataFrame({"t": t, "r": r, "r_stress": r - 0.02, "exit_reason": "time"})
    T["split"] = SV.split_of(T["t"])
    return T


def test_split_of_uses_silver_years():
    s = SV.split_of(pd.Series(pd.to_datetime(["2008-06-01", "2019-01-01", "2023-01-01", "2007-01-01"])))
    assert list(s) == ["discovery", "validation", "holdout", ""]


def test_strong_edge_passes_but_holdout_waits_for_data():
    led = Mem()
    out = SV.judge(led, {"origin": "silver", "hyp": "T"}, "test", _trades(0.4), 1, holdout_ok=False)
    assert out["verdict"] == "passed validation"
    assert out["holdout_status"] == "waiting for data"
    assert not any(x["split"] == "holdout" for x in led.r)


def test_no_edge_is_rejected_and_holdout_sealed():
    led = Mem()
    out = SV.judge(led, {"origin": "silver", "hyp": "T0"}, "test", _trades(-0.05, seed=1), 1, holdout_ok=True)
    assert out["verdict"] == "rejected in discovery"
    assert out["holdout_status"] == "sealed"
    assert [x["split"] for x in led.r] == ["discovery"]
