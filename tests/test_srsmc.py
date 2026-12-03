"""Round 43's ports of the two TradingView indicators on hand-built candles
(research/srsmc_lab.py)."""
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "research"))
import ict_lab as L  # noqa: E402
import srsmc_lab as S  # noqa: E402

UTC = timezone.utc


def frame(ohlc):
    """Hourly candles from Monday 6 Jan 2025 00:00 UTC, skipping nothing (the
    weekend filter is applied by from_rows, so stay within one week)."""
    t0 = datetime(2025, 1, 6, tzinfo=UTC)
    ts = [t0 + timedelta(hours=k) for k in range(len(ohlc))]
    return L.from_rows(ts, np.array(ohlc, dtype=float))


def test_pivots_need_strictly_lower_left_and_lower_or_equal_right():
    a = np.array([1, 2, 5, 2, 1, 1, 5, 5, 1], dtype=float)
    ph = S.pivots(a, 2, True)
    assert ph[4] == 5          # the 5 at index 2, known two candles later
    assert ph[8] == 5          # index 6: an equal high on its right is allowed
    a2 = np.array([1, 2, 5, 5, 1, 1], dtype=float)
    assert np.isnan(S.pivots(a2, 2, True)[5])   # index 3: an equal high on its left is not


def test_structure_choch_then_bos_and_reanchor():
    rows = []
    for k in range(12):                       # a quiet range 99-101
        rows.append((100, 101, 99, 100))
    rows.append((100, 100.5, 98, 98.5))       # a low at 98, but the close 98.5 does not break 99 yet
    rows += [(98.5, 99.5, 98.4, 99)] * 3
    rows.append((99, 99.2, 97, 97.5))         # close below 98 after three closes above: CHoCH down
    rows += [(97.5, 97.8, 96, 96.5)]          # next close below the new structure low: BOS down
    rows += [(96.5, 97, 96.2, 96.8)] * 4
    B = frame(rows)
    m = S.smc_structure(B)
    ch = np.flatnonzero(m["choch"])
    bs = np.flatnonzero(m["bos"])
    assert m["choch"][ch[0]] == -1
    assert len(bs) and bs[0] > ch[0] and m["bos"][bs[0]] == -1
    assert m["dir"][-1] == 1


def test_fvg_detected_and_mitigated_as_the_script_does():
    rows = [(100, 100.5, 99.5, 100)] * 5
    rows += [(100, 101, 99.8, 100.9), (101, 104, 100.9, 103.8), (103.8, 105, 102, 104.5)]   # gap 101-102
    rows += [(104.5, 105, 104, 104.6), (104.6, 104.8, 101.5, 102)]   # trades into the gap, not through it
    B = frame(rows)
    g = [x for x in S.smc_structure(B)["fvgs"] if x[0] == 1 and x[3] == 7]
    assert g and g[0][1] == 101 and g[0][2] == 102   # high of candle 5 to low of candle 7
    assert g[0][5] == 9 and g[0][4] is None          # traded into on candle 9, still drawn


def test_sr_break_alert_needs_close_outside_every_channel():
    rows = []
    for k in range(700):                      # oscillate 95-105 so pivots cluster at the edges
        p = 100 + 5 * np.sin(k / 6)
        rows.append((p, p + 0.3, p - 0.3, p))
    rows += [(105, 112, 104.9, 111.5)]        # breaks clear of the top channel
    B = frame(rows)
    sr = S.sr_channels(B)
    tops = [t for t, b in sr["channels"][-1]]
    assert tops and max(tops) < 111.5
    assert sr["res_broken"][-1] and not sr["sup_broken"][-1]


def test_market_order_fills_at_the_next_open():
    rows = [(100, 100.5, 99.5, 100)] * 30 + [(100, 101, 99.9, 100.5)] + [(101, 101.5, 100.8, 101.2)] * 3 \
        + [(101.2, 106, 101, 105.5)]
    B = frame(rows)
    C = L.Ctx(B)
    od = L.Order(30, 1, S.INF, 99, None, 31)
    tr = L.simulate(C, [od], "2r", flat=False)
    assert tr and tr[0]["entry"] == 101 and tr[0]["r"] > 1.8
