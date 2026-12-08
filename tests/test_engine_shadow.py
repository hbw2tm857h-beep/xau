"""Shadow mode tests. The candles here are synthetic (MOCK random walks), used only to check
the plumbing: no entry before SHADOW_START, open trades marked, only past VIX used."""
import numpy as np
import pandas as pd

from engine.lab import harness as H
from engine.shadow import run as S


def _mock_h1(n=1500, end="2026-12-20 00:00", seed=1):
    rng = np.random.default_rng(seed)
    idx = pd.date_range(end=end, periods=n, freq="1h")
    c = 2000 + np.cumsum(rng.normal(0, 2, n))
    o = np.r_[c[0], c[:-1]]
    hi = np.maximum(o, c) + rng.uniform(0.1, 2, n)
    lo = np.minimum(o, c) - rng.uniform(0.1, 2, n)
    return pd.DataFrame({"open": o, "high": hi, "low": lo, "close": c}, index=idx)


def test_no_entries_before_shadow_start():
    df = H.frame(_mock_h1(), "1h")
    s = S.signal("trend", df, pd.DatetimeIndex([]))
    assert not s[df.index < S.SHADOW_START].any()
    assert s[df.index >= S.SHADOW_START].any()


def test_last_trade_open_when_time_exit_not_reached():
    df = H.frame(_mock_h1(), "1h")
    side = np.zeros(len(df))
    side[-5] = 1
    T = H.simulate(df, side, "XAUUSD", stop_atr=50.0, target_r=None, max_bars=48)
    assert list(T.status) == ["open"]


def test_vix_used_only_after_day_roll():
    raw = pd.DataFrame({"DATE": [d.strftime("%m/%d/%Y") for d in pd.bdate_range("2026-10-01", "2026-12-18")]})
    raw["CLOSE"] = 15.0
    raw.loc[raw.index[-3], "CLOSE"] = 30.0            # a spike on one date
    spike_date = pd.to_datetime(raw.DATE.iloc[-3], format="%m/%d/%Y")
    V = S.R3.vix({"VIX": raw, "VIX3M": raw})
    t = V.index[V.spike.fillna(False).to_numpy()]
    assert list(t) == [spike_date + pd.Timedelta(hours=22)]
    df = H.frame(_mock_h1(), "4h")
    s = S.signal("spike", df, t)
    first = df.index[s == 1][0]
    assert first >= spike_date + pd.Timedelta(hours=22)
