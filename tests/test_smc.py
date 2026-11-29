"""SMC/ICT rules: causality (no bar sees the future), and the exact definitions of a fair value
gap, a change of character, a sweep and the New York clock."""
import numpy as np
import pandas as pd

from aurum import smc


def _frame(n=400, seed=3):
    rng = np.random.default_rng(seed)
    c = 100 + np.cumsum(rng.normal(0, 1, n))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) + rng.uniform(0, 0.8, n)
    l = np.minimum(o, c) - rng.uniform(0, 0.8, n)
    t = pd.date_range("2024-01-02 00:00", periods=n, freq="h")
    f = pd.DataFrame({"t": t, "tc": t + pd.Timedelta(hours=1), "open": o, "high": h, "low": l, "close": c,
                      "atr": np.full(n, 1.5), "ema200": c})
    # last confirmed swings, known 3 bars late (a simple causal stand-in for structure.py)
    f["sh1"] = pd.Series(h).rolling(7).max().shift(3).values
    f["sl1"] = pd.Series(l).rolling(7).min().shift(3).values
    f["d_prev_high"] = pd.Series(h).rolling(24).max().shift(1).values
    f["d_prev_low"] = pd.Series(l).rolling(24).min().shift(1).values
    f["asia_high"], f["asia_low"] = f["d_prev_high"] - 1, f["d_prev_low"] + 1
    return f


def test_no_bar_sees_the_future():
    f = _frame()
    full = smc.smc_frame(f)
    for k in (120, 250, 399):
        part = smc.smc_frame(f.iloc[:k])
        assert np.array_equal(full.iloc[:k].fillna(-999).values, part.fillna(-999).values)


def test_fair_value_gap_definition():
    f = _frame(30)
    f.loc[20, ["open", "high", "low", "close"]] = [100, 101, 99.5, 100.8]
    f.loc[21, ["open", "high", "low", "close"]] = [100.8, 104, 100.7, 103.8]
    f.loc[22, ["open", "high", "low", "close"]] = [103.8, 105, 101.5, 104.5]   # low 101.5 > high 101 by 0.5 >= 0.15
    S = smc.smc_frame(f)
    assert S.loc[22, "smc_fvg_new"] == 1


def test_change_of_character_needs_a_prior_state():
    f = _frame(300)
    S = smc.smc_frame(f)
    first = np.flatnonzero(S["smc_state"].values != 0)[0]
    assert S["smc_choch"].iloc[: first + 1].eq(0).all()          # the first break sets the state, it is not a CHoCH
    ch = np.flatnonzero(S["smc_choch"].values != 0)
    assert all(S["smc_state"].iloc[i - 1] == -S["smc_choch"].iloc[i] for i in ch)


def test_sweep_closes_back_inside():
    f = _frame(60)
    lvl = f.loc[40, "d_prev_low"]
    f.loc[40, ["low", "close"]] = [lvl - 1, lvl + 0.5]
    f.loc[40, "high"] = max(f.loc[40, "high"], lvl + 0.6)
    S = smc.smc_frame(f)
    assert S.loc[40, "smc_sweep"] in (1, 0)  # 0 only if a high pool was swept on the same bar
    assert S.loc[40, "smc_sweep"] == 1 or (f.loc[40, "high"] > f.loc[40, ["d_prev_high", "asia_high", "sh1"]]).any()


def test_new_york_clock_handles_daylight_saving():
    tc = pd.Series(pd.to_datetime(["2024-01-15 13:00", "2024-07-15 12:00"]))
    hr, _ = smc._ny_hour(tc)
    assert list(hr) == [8.0, 8.0]   # 08:00 in New York in both winter (UTC-5) and summer (UTC-4)


def test_trade_features_are_direction_relative():
    f = _frame()
    S = smc.smc_frame(f)
    i = int(np.flatnonzero(S["smc_state"].values == 1)[0])
    T = pd.DataFrame({"idx": [i, i], "direction": [1, -1]})
    X = smc.trade_features(T, S)
    assert X["smc_with_structure"].tolist() == [1, 0]
    assert abs(X["smc_pd_rel"].iloc[0] + X["smc_pd_rel"].iloc[1] - 1) < 1e-9


def test_lower_timeframe_reads_only_closed_bars():
    rng = np.random.default_rng(5)
    n = 2000
    t = pd.date_range("2024-01-02", periods=n, freq="15min")
    c = 100 + np.cumsum(rng.normal(0, 0.3, n))
    o = np.r_[c[0], c[:-1]]
    m = pd.DataFrame({"t": t, "tc": t + pd.Timedelta(minutes=15), "open": o, "high": np.maximum(o, c) + 0.1,
                      "low": np.minimum(o, c) - 0.1, "close": c})
    g = smc.lower_frame(m)
    g2 = smc.lower_frame(m.iloc[:1200])
    assert np.array_equal(smc.smc_frame(g).iloc[:1200].fillna(-9).values, smc.smc_frame(g2).fillna(-9).values)
    # a decision at 10:00 reads the bar that closed at 10:00, never the one closing at 10:15
    T = pd.DataFrame({"tc": [pd.Timestamp("2024-01-05 10:00")], "direction": [1]}, index=[7])
    j = np.searchsorted(g["tc"].values, T["tc"].values.astype("datetime64[ns]"), side="right") - 1
    assert g["tc"].iloc[j[0]] == pd.Timestamp("2024-01-05 10:00")
    X = smc.lower_features(T, g, smc.smc_frame(g))
    assert list(X.index) == [7]
