"""Live tracking for round 42's ICT models on 5-minute gold (research/ICT.md,
"What goes into the bot"). Bradley asked for The Inner Circle Trader's teachings
to be applied to the bot for testing, so each family's pre-registered pick is
tracked silently, whether or not it passed its backtest.

Each run builds 5-minute gold and silver candles for the last HISTORY_DAYS: the
committed research files (data/ict, research/ict_fetch_m5.py) up to their last
candle, then Dukascopy's 1-minute datafeed (dukascopy_feed.minutes) grouped to 5
minutes. It replays every model with the research code itself
(research/ict_lab.py), so the live record measures exactly the rules that were
tested. Trades that closed since the last run are journalled under their own
strategy names; the nursery's candidate tier keeps them out of every member
channel, and each close is posted as a card to the staff channel
#candidate-tracking.

A trade still open, or an order that could still fill, stops that model's list
there: one trade at a time means it decides whether later ones happen.

Run by .github/workflows/factory.yml after the factory candidates. Environment:
DISCORD_WEBHOOK_CANDIDATES, DISCORD_WEBHOOK_REPORTS, optional FEED_CACHE.
"""
import csv
import glob
import gzip
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))
import dukascopy_feed as D  # noqa: E402
import factory_live as FL  # noqa: E402
import ict_lab as L  # noqa: E402
import signals as S  # noqa: E402

UTC = timezone.utc
HISTORY_DAYS = 10    # the plain variants need only the previous day and the Asia range;
                     # raise to 200 if a chosen variant uses the daily trend or the 20-day range

# strategy: (family builder, exit rule). Until the 5-minute round has chosen a variant
# per family (research/ICT.md, amendment 3), each family runs in its plainest form:
# no context filter and ICT's own stop management.
CANDIDATES = {
    "ict_2022": (lambda C, X: L.fam_model2022(C, "none", False), "ict"),
    "ict_silver_bullet": (lambda C, X: L.fam_silver_bullet(C, "none"), "ict"),
    "ict_ote": (lambda C, X: L.fam_ote(C, "none", False), "own"),
    "ict_unicorn": (lambda C, X: L.fam_unicorn(C, "none"), "ict"),
    "ict_smt": (lambda C, X: L.fam_smt(C, X, "none"), "ict"),
    "ict_macro": (lambda C, X: L.fam_macro(C, "none"), "ict"),
    "ict_judas": (lambda C, X: L.fam_judas(C, "none", False), "ict"),
}


def files_m5(sym, start):
    """The committed 5-minute research candles from `start` on."""
    rows = {}
    for p in sorted(glob.glob(os.path.join(ROOT, "data", "ict", f"{sym}_m5_*.csv.gz"))):
        if int(p[-11:-7]) < start.year:
            continue
        with gzip.open(p, "rt") as f:
            for r in csv.DictReader(f):
                t = datetime.strptime(r["time_utc"], "%Y-%m-%d %H:%M").replace(tzinfo=UTC)
                if t >= start:
                    rows[t] = (t, float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"]))
    return rows


def candles(sym, now, cache=None):
    """5-minute candles for the last HISTORY_DAYS, closed candles only."""
    start = now - timedelta(days=HISTORY_DAYS)
    rows = files_m5(sym, start)
    since = max(rows) if rows else start
    m5 = {}
    for t, o, h, l, c in D.minutes(sym, since, now=now, cache=cache):
        k = t.replace(minute=t.minute - t.minute % 5)
        if k not in m5:
            m5[k] = [k, o, h, l, c]
        else:
            x = m5[k]
            x[2], x[3], x[4] = max(x[2], h), min(x[3], l), c
    for k, x in m5.items():
        if k + L.M5 <= now and k >= since:
            rows[k] = tuple(x)
    if not rows:
        raise RuntimeError("no candles")
    return [rows[t] for t in sorted(rows)]


def ctx(rows):
    a = np.array([r[1:] for r in rows], dtype=float)
    return L.Ctx(L.from_rows([r[0] for r in rows], a))


def settled(C, X, name):
    build, exit_rule = CANDIDATES[name]
    out = []
    for t in L.simulate(C, build(C, X), exit_rule, live=True):
        cost_px = L.COST
        exit_px = t["entry"] + t["d"] * (t["r"] * t["risk"] + cost_px)
        out.append({"t": t["t_fill"], "t_exit": t["t_exit"] + L.M5, "d": t["d"], "entry": t["entry"],
                    "exit": exit_px, "r": t["r"]})
    return out


def main():
    now = datetime.now(UTC)
    cache = os.environ.get("FEED_CACHE") or None
    state = S.load_json("state.json", {})
    journal = S.load_json("journal.json", [])
    nursery = S.load_nursery(S.CONFIG)
    st = state.setdefault("ict", {})
    new, failed = [], []
    try:
        gold = candles("xauusd", now, cache)
        silver = candles("xagusd", now, cache)
        if now - gold[-1][0] > timedelta(days=4):
            raise RuntimeError(f"the latest candle is from {gold[-1][0]:%d %b %H:%M} UTC")
        C, X = ctx(gold), ctx(silver)
        st["last_candle"] = gold[-1][0].isoformat()
        for name in CANDIDATES:
            slot = st.setdefault(name, {})
            new += FL.journal_new(slot, journal, settled(C, X, name), name, now)
        st["fail_count"] = 0
    except Exception as e:  # noqa: BLE001 - reported after repeated failures
        print(f"ERROR (ict): {e}", file=sys.stderr)
        st["fail_count"] = st.get("fail_count", 0) + 1
        if st["fail_count"] == S.CONFIG["fail_alert_after"]:
            failed.append(str(e)[:160])
    st["last_run"] = now.isoformat()
    S.save_json("state.json", state)
    S.save_json("journal.json", journal)
    msgs = S.candidate_closes(new, nursery)
    if failed:
        msgs.append(S.Msg(":warning: ICT candidate tracking failed "
                          f"{S.CONFIG['fail_alert_after']} runs in a row: " + "; ".join(failed), "reports"))
    FL.post(msgs)


def fetch_only():
    """Download the candles into FEED_CACHE and nothing else (outside the signals lock)."""
    now, cache = datetime.now(UTC), os.environ.get("FEED_CACHE") or None
    for sym in ("xauusd", "xagusd"):
        try:
            rows = candles(sym, now, cache)
            print(f"ict {sym}: {len(rows)} candles, last {rows[-1][0]:%Y-%m-%d %H:%M} UTC")
        except Exception as e:  # noqa: BLE001 - the tracking run reports failures
            print(f"ERROR (ict {sym}): {e}", file=sys.stderr)


if __name__ == "__main__":
    fetch_only() if sys.argv[1:] == ["--fetch"] else main()
