"""The lens atlas: features see only the past, and the cell scans count what they should."""
import numpy as np
import pandas as pd

from aurum import atlas_lenses as A


def _frame(n=1500, seed=0):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.002, n)))
    o = np.concatenate([[c[0]], c[:-1]])
    h = np.maximum(o, c) * (1 + rng.uniform(0, 0.002, n))
    l = np.minimum(o, c) * (1 - rng.uniform(0, 0.002, n))
    t = pd.date_range("2010-01-04", periods=n, freq="h")
    return pd.DataFrame({"t": t, "tc": t + pd.Timedelta(hours=1), "open": o, "high": h, "low": l, "close": c})


def test_features_do_not_look_ahead():
    f = _frame()
    kin = np.zeros(len(f))
    base = A.features(f, "H1", kin)[A.FEATURES]
    g = f.copy()
    g.loc[1200:, ["open", "high", "low", "close"]] *= 1.5   # change only the future
    moved = A.features(g, "H1", kin)[A.FEATURES]
    before = base.iloc[:1200]
    assert np.allclose(before.values, moved.iloc[:1200].values, equal_nan=True)


def test_every_feature_is_computed():
    X = A.features(_frame(), "H1", np.zeros(1500))
    assert set(A.FEATURES) <= set(X.columns)
    assert X[A.FEATURES].iloc[400:].notna().any().sum() >= len(A.FEATURES) - 4   # crowd, alone, VIX need context


def test_bins_are_equal_count():
    X = pd.DataFrame({"a": np.arange(1000.0), "b": np.r_[np.zeros(500), np.ones(500)]})
    Q = A.bins(X, 5)
    assert np.bincount(Q[:, 0]).tolist() == [200] * 5
    assert len(set(Q[:, 1])) == 2


def test_decile_means_find_a_one_sided_effect():
    rng = np.random.default_rng(2)
    x = rng.normal(size=5000)
    y = np.where(x > np.quantile(x, 0.9), 1.0, 0.0)   # only the top decile pays
    X = pd.DataFrame({fe: x for fe in A.FEATURES})
    Y = pd.DataFrame({t: y for t in A.CELL_TARGETS})
    D = A.decile_means(A.bins(X, 10), Y)
    assert D[0, 0, 9] == 1.0 and np.nanmax(D[0, 0, :9]) == 0.0


def test_pair_means_find_a_joint_cell():
    rng = np.random.default_rng(3)
    n = 20000
    X = pd.DataFrame({fe: rng.normal(size=n) for fe in A.FEATURES})
    a, b = X[A.FEATURES[0]].values, X[A.FEATURES[1]].values
    y = np.where((a > np.quantile(a, 0.8)) & (b < np.quantile(b, 0.2)), 1.0, 0.0)
    Y = pd.DataFrame({t: y for t in A.PAIR_TARGETS})
    P = A.pair_means(A.bins(X, 5), Y)
    assert P[0, 0, 4 * 5 + 0] == 1.0 and np.nansum(P[0, 0]) == 1.0


def test_fear_takes_one_trade_at_a_time():
    from aurum import fear
    sig = np.zeros(100, bool)
    sig[[5, 6, 20, 31, 60]] = True
    R = np.ones(100)
    took = fear.take(sig, R, np.ones(100, bool))
    assert took.tolist() == [5, 31, 60]   # 6 and 20 fall inside the 24-bar hold after 5


def test_energy_weights_and_split_labels():
    from aurum import energy
    w = energy.weights(pd.Series([0.1, 0.5, 0.9]))
    assert w.tolist() == [0.5, 1.0, 1.5]
    T = pd.DataFrame({"sig_time": ["2010-05-03 10:00", "2019-02-01 10:00", "2023-01-02 10:00"], "r": [1, 2, 3]})
    E = pd.DataFrame({"ratio": [1.0], "age": [0.1], "ratio_rank": [0.4], "age_rank": [0.6]},
                     index=pd.DatetimeIndex(["2010-05-03 09:00"]))
    J = energy.join(T, E)
    assert J["split"].tolist() == ["discovery", "validation", "holdout"]
    assert J["ratio"].iloc[0] == 1.0   # the bar closed an hour before the signal is used
