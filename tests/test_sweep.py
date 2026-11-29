"""The sweep's building blocks: phrase keys, cluster-robust statistics and the BH correction."""
import numpy as np

from aurum import sweep as SW


def test_phrase_key_round_trip():
    W = np.array([[0, 3, 4, 1, 0, 1, 2, 5, 3, 2]], np.int8)
    combo = (1, 2, 7)
    key, K = SW.key_of(W, combo)
    assert K == 4 * 5 * 6
    assert SW.describe(combo, int(key[0])) == "pulse=dead + ground=open + day=weekend"
    assert SW.mask_of(W, combo, int(key[0]))[0]


def test_cluster_t_matches_simple_t_when_clusters_are_single_trades():
    rng = np.random.default_rng(0)
    r = rng.normal(0.1, 1.0, 4000)
    cl = np.arange(4000)
    S, C, N = SW.cluster_sums(np.zeros(4000, np.int64), 1, cl, 4000, r, np.zeros(4000))
    n, m, _, t, _, _ = SW.phrase_stats(S, C, N)
    simple = r.mean() / (r.std(ddof=1) / np.sqrt(len(r)))
    assert abs(t[0] - simple) < 0.05


def test_bh_controls_false_discoveries():
    rng = np.random.default_rng(1)
    p = np.concatenate([rng.uniform(size=10000), np.full(5, 1e-9)])
    rej = SW.bh(p, 0.01)
    assert rej[-5:].all() and rej[:-5].sum() <= 5
