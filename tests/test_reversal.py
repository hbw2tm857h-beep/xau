"""The trade watch's reversal read: staff messages when an open, in-profit trade shows signs of turning."""
from datetime import datetime, timedelta, timezone

import signals as S

UTC = timezone.utc
T0 = datetime(2026, 12, 16, 10, tzinfo=UTC)          # a Wednesday, gold open
NURSERY = {"strategies": {"inside_day": {"tier": "live"}}}


def bars(closes, wick_last=False):
    out = []
    for i, c in enumerate(closes):
        o = closes[i - 1] if i else c
        out.append({"t": T0 + timedelta(minutes=5 * i), "o": o, "h": max(o, c) + 0.2, "l": min(o, c) - 0.2, "c": c})
    if wick_last:
        b = out[-1]
        b["h"] = max(closes) + 0.2
    return out


def trade(**kw):
    return dict({"strategy": "inside_day", "sig_time": "2026-12-15T22:00:00+00:00", "triggered": True, "dir": 1,
                 "entry": 100.0, "stop": 90.0, "risk": 10.0, "entry_time": T0.isoformat()}, **kw)


def run(closes, st=None, now=None):
    st = st if st is not None else {"ib": trade()}
    b = bars(closes)
    return S.reversal_alerts(st, b, S.CONFIG, now or b[-1]["t"] + timedelta(minutes=5), NURSERY), st


UP_THEN_DOWN = [100 + i for i in range(20)] + [118.5 - 0.5 * i for i in range(18)]     # best 119.2, now 110


def test_a_turning_winner_is_posted_to_staff_only():
    msgs, st = run(UP_THEN_DOWN)
    assert len(msgs) == 1 and msgs[0].route == "reversal"
    assert "Reversal watch · Gold BUY breakout" in msgs[0]
    assert "Risk of a turn: *high*" in msgs[0] and "given back" in msgs[0]
    assert S.CONFIG["discord_routes"]["reversal"] == "DISCORD_WEBHOOK_REPORTS"
    sp = S.mirror_urls_for(msgs[0], env={"SP_WEBHOOK_STAFF": "https://x"})
    assert [u for u, _, _ in sp] == ["https://x"]


def test_the_same_read_is_not_posted_twice():
    msgs, st = run(UP_THEN_DOWN)
    again, _ = run(UP_THEN_DOWN, st)
    assert msgs and not again


def test_a_steady_winner_and_a_losing_trade_are_left_alone():
    assert run([100 + i for i in range(25)])[0] == []                       # still rising
    assert run([100 - i * 0.3 for i in range(25)])[0] == []                 # never ahead, the stop handles it
    pending = {"ib": trade(triggered=False)}
    assert run(UP_THEN_DOWN, pending)[0] == []


def test_closed_trades_are_forgotten():
    _, st = run(UP_THEN_DOWN)
    assert st["reversal_watch"]
    del st["ib"]
    run(UP_THEN_DOWN, st)
    assert st["reversal_watch"] == {}


def test_a_rejection_wick_at_the_top_counts():
    b = bars([100 + i for i in range(24)])
    top = b[-1]
    top.update(o=123.0, c=123.1, h=126.0, l=122.9)            # long upper wick at the high, small body
    st = {"ib": trade()}
    signs, _, _ = S.reversal_read(st["ib"], b, S.CONFIG, top["t"] + timedelta(minutes=5))
    assert any("rejection wick" in x for x in signs)
