"""How far a closed trade got at its best (journal "peak"), shown next to its result."""
from datetime import datetime, timedelta, timezone

import signals as S
import track_record as T

UTC = timezone.utc
T0 = datetime(2026, 12, 16, 10, tzinfo=UTC)


def bar(h, hi, lo):
    return {"t": T0 + timedelta(hours=h), "o": lo, "h": hi, "l": lo, "c": lo}


def test_note_peak_skips_the_stop_candle():
    x = {"triggered": True, "dir": -1, "entry": 100.0, "stop": 110.0}
    S.note_peak(x, bar(0, 104, 95))
    S.note_peak(x, bar(1, 111, 90))          # touches the stop: order unknown, not counted
    assert x["peak"] == 95


def test_backfill_and_track_record_line():
    j = {"strategy": "inside_day", "dir": -1, "entry": 100.0, "exit": 101.0, "how": "ib_close", "r": -0.1,
         "risk": 10.0, "entry_time": T0.isoformat(), "exit_time": (T0 + timedelta(hours=3)).isoformat(),
         "sig_time": T0.isoformat()}
    s = {"strategy": "btc_trend", "dir": -1, "entry": 100.0, "exit": 110.0, "how": "stop", "r": -1.0,
         "risk": 10.0, "entry_time": T0.isoformat(), "exit_time": (T0 + timedelta(hours=3)).isoformat()}
    h1 = [bar(-1, 101, 99), bar(0, 102, 96), bar(1, 101, 93), bar(2, 112, 80)]
    S.backfill_peaks([j], h1, S.CONFIG)
    S.backfill_peaks([s], h1, S.market_cfg("btc"))
    assert j["peak"] == 80                    # the closing candle counts on a daily close
    assert s["peak"] == 93                    # but not on a stop-out
    assert T.peak_text(j) == "+200 pips"
    assert T.peak_text(s) == "+7 pips"
    assert T.peak_text(dict(j, how="target")) is None
    assert T.peak_text(dict(j, peak=100.0)) is None


def test_close_card_shows_the_peak():
    idea = {"dir": -1, "entry": 100.0, "risk": 10.0, "peak": 80.0}
    text = S.card({"type": "ib_close", "idea": idea, "price": 101.0, "r": -0.1}, S.CONFIG, None)
    assert "At its best it was *+200 pips* (80.00)." in text
