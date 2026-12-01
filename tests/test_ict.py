"""Round 42's ICT rules on a hand-built day (research/ict_lab.py)."""
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "research"))
import ict_lab as L  # noqa: E402

UTC = timezone.utc


def day(london):
    """Sunday 18:00 New York to Tuesday 16:00, 5-minute candles. Monday ranges
    98-102; Tuesday's Asia range (01:00-05:00 UTC) is 99.5-100.5; from 07:00 UTC
    (02:00 New York) the candles in `london` follow, then a flat close at 101."""
    t = datetime(2025, 1, 12, 23, 0, tzinfo=UTC)
    rows = []

    def add(o, h, l, c):
        rows.append((t, (o, h, l, c)))

    while t < datetime(2025, 1, 13, 22, 0, tzinfo=UTC):           # Monday's trading day
        k = len(rows)
        add(100, 100 + (2 if k == 100 else 0.2), 100 - (2 if k == 150 else 0.2), 100)
        t += L.M5
    t = datetime(2025, 1, 13, 23, 0, tzinfo=UTC)                     # Tuesday's opens 18:00 New York
    while t < datetime(2025, 1, 14, 7, 0, tzinfo=UTC):
        asia = datetime(2025, 1, 14, 1, 0, tzinfo=UTC) <= t < datetime(2025, 1, 14, 5, 0, tzinfo=UTC)
        k = len(rows)
        if asia and k % 10 == 0:
            add(100, 100.5, 99.5, 100)
        else:
            add(100, 100.2, 99.8, 100)
        t += L.M5
    for o, h, l, c in london:
        add(o, h, l, c)
        t += L.M5
    while t < datetime(2025, 1, 14, 21, 0, tzinfo=UTC):
        add(101, 101.1, 100.9, 101)
        t += L.M5
    ts = [r[0] for r in rows]
    return L.from_rows(ts, np.array([r[1] for r in rows], dtype=float))


BASE = [(100, 100.2, 99.8, 100),        # 07:00
        (100, 100.3, 99.9, 100.1),      # 07:05 swing high 100.3
        (100.1, 100.1, 99.7, 99.8),     # 07:10
        (99.8, 99.8, 99.3, 99.4),       # 07:15 runs the Asia low (sweep)
        (99.4, 99.6, 99.35, 99.55),     # 07:20
        (99.55, 100.2, 99.5, 100.15),   # 07:25
        (100.15, 100.6, 99.9, 100.55)]  # 07:30 closes above 100.3, gap 99.6-99.9 (shift)


def test_model2022_long_after_asia_sweep():
    B = day(BASE + [(100.5, 100.6, 99.85, 100.0),    # 07:35 back into the gap: fills at 99.9
                    (100.0, 101.6, 99.95, 101.5)])   # 07:40 reaches 2R (101.5)
    C = L.Ctx(B)
    orders = L.fam_model2022(C, "none", False)
    assert len(orders) == 1
    od = orders[0]
    assert od.d == 1
    assert abs(od.entry - 99.9) < 1e-9 and abs(od.stop - 99.1) < 1e-9
    tr = L.simulate(C, orders, "ict")
    assert len(tr) == 1
    assert abs(tr[0]["r"] - (2 - 0.35 / 0.8)) < 1e-9


def test_no_fill_when_price_never_returns():
    B = day(BASE + [(100.55, 101.0, 100.5, 100.9)])
    C = L.Ctx(B)
    assert L.simulate(C, L.fam_model2022(C, "none", False), "ict") == []


def test_live_mode_stops_at_an_unsettled_trade():
    B = day(BASE + [(100.5, 100.6, 99.85, 100.0)])
    # cut the data just after the fill: the trade is still open
    n = next(i for i, t in enumerate(B["t"]) if t == datetime(2025, 1, 14, 7, 40, tzinfo=UTC))
    cut = {k: v[:n] for k, v in B.items()}
    C = L.Ctx(cut)
    assert L.simulate(C, L.fam_model2022(C, "none", False), "ict", live=True) == []


def test_daily_bias_rules():
    C = L.Ctx(day(BASE))

    def bias(dh, dl, dc):
        C.dh, C.dl, C.dc = np.array(dh, float), np.array(dl, float), np.array(dc, float)
        return C._daily_bias()[2]
    assert bias([10, 12, 0], [5, 6, 0], [7, 11.5, 0]) == 1     # closed above the earlier day's high
    assert bias([10, 9, 0], [5, 6, 0], [7, 8, 0]) == 0         # inside day
    assert bias([10, 11, 0], [5, 6, 0], [7, 9, 0]) == -1       # ran above and closed back inside
    assert bias([10, 11, 0], [5, 4, 0], [7, 9, 0]) == 0        # outside day


def test_new_york_hours_follow_daylight_saving():
    C = L.Ctx(day(BASE))
    i = next(i for i, t in enumerate(C.B["t"]) if t == datetime(2025, 1, 14, 7, 0, tzinfo=UTC))
    assert C.hr[i] == 2.0 and C.in_win(i, L.LONDON_KZ)


def test_ict_stop_management_moves_to_breakeven_at_three_quarters():
    # fill at 99.9, risk 0.8, target 101.5: 75% of the way is 101.1; then back to entry
    B = day(BASE + [(100.5, 100.6, 99.85, 100.0),
                    (100.0, 101.2, 99.95, 101.0),
                    (101.0, 101.0, 99.0, 99.2)])
    C = L.Ctx(B)
    tr = L.simulate(C, L.fam_model2022(C, "none", False), "ict")
    assert len(tr) == 1 and abs(tr[0]["r"] - (0 - 0.35 / 0.8)) < 1e-9


def test_ict_stop_management_trims_a_quarter_at_half_way():
    # 50% of the way is 100.7: the stop moves from 99.1 to 99.3, then is hit
    B = day(BASE + [(100.5, 100.6, 99.85, 100.0),
                    (100.0, 100.8, 99.95, 100.6),
                    (100.6, 100.6, 99.0, 99.2)])
    C = L.Ctx(B)
    tr = L.simulate(C, L.fam_model2022(C, "none", False), "ict")
    assert len(tr) == 1 and abs(tr[0]["r"] - (-0.75 - 0.35 / 0.8)) < 1e-9
