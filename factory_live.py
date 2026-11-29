"""Live tracking for the strategy factory's nursery candidates (research/FACTORY.md,
step 2). Bradley approved them as silent candidates on 27 Nov 2026.

Each run downloads recent hourly bid candles from Dukascopy, the source the
research used, and replays each candidate with the research harness itself
(research/factory.py: entries, filters, exits, costs, one trade at a time), so
the live record measures exactly the rules that were tested. Closed trades
since the last run are journalled with their strategy name, the nursery tier
keeps them out of every member channel, and each close is posted as a card to
the staff channel #candidate-tracking.

The replay starts HISTORY_DAYS back: the committed research files up to their
last candle, then Dukascopy's datafeed (dukascopy_feed.py). The filters need
252 completed daily candles before a trade counts, and EMA and Heikin Ashi
values started that far back match the ones computed from 2008
(research/factory_live_check.py).

A trade still open at the end of the data is not journalled. A later trade is
not journalled either while an earlier signal of the same rule is still open,
because the rule takes one trade at a time and the open one decides whether
the later one happens. Both are journalled when the data settles them.

Run by .github/workflows/factory.yml. Environment: DISCORD_WEBHOOK_CANDIDATES,
DISCORD_WEBHOOK_REPORTS (failure warnings), optional FEED_CACHE (directory that
keeps downloaded files between runs).
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))
import dukascopy_feed as D  # noqa: E402
import factory as F  # noqa: E402
import signals as S  # noqa: E402

UTC = timezone.utc
HISTORY_DAYS = 450
H1 = timedelta(hours=1)

# strategy: (Dukascopy instrument, rule as research/factory.py writes it, cost multiple).
# The five first-hour range rules are charged 1.5 times the research costs, the
# level they held at in batch 2 part A, because spreads are wider at the London open.
CANDIDATES = {
    "ndx_breakout": ("usatechidxusd", {"market": "Nasdaq 100", "v": ["breakout", "H1", 55, ""], "dirs": "long",
                                       "f": ["F3"], "x": "X8"}, 1.0),
    "eurusd_orb": ("eurusd", {"market": "EURUSD", "v": ["orb", "H1", 0, ""], "dirs": "short",
                              "f": [], "x": "X5"}, 1.5),
    "eurjpy_orb": ("eurjpy", {"market": "EURJPY", "v": ["orb", "H1", 0, ""], "dirs": "short",
                              "f": ["F2"], "x": "X5"}, 1.5),
    "gbpusd_orb": ("gbpusd", {"market": "GBPUSD", "v": ["orb", "H1", 0, ""], "dirs": "long",
                              "f": [], "x": "X6"}, 1.5),
    "wti_orb": ("lightcmdusd", {"market": "WTI", "v": ["orb", "H1", 0, ""], "dirs": "both",
                                "f": ["F2"], "x": "X8"}, 1.5),
    "gold_orb": ("xauusd", {"market": "Gold", "v": ["orb", "H1", 0, ""], "dirs": "short",
                            "f": [], "x": "X8"}, 1.5),
}


def market(name, rows):
    """A research Market built from downloaded candles instead of the data files,
    keeping the research loader's rules: closed-market hours and flat candles out."""
    keep = [r for r in rows if S.market_open(r[0]) and not (r[2] - r[3] <= 0 and r[1] == r[4])]
    a = np.array([r[1:] for r in keep], dtype=float)
    saved = F.load
    F.load = lambda _name: ([r[0] for r in keep], a[:, 0], a[:, 1], a[:, 2], a[:, 3])
    try:
        return F.Market(name)
    finally:
        F.load = saved


def candles(name, inst, now, cache=None):
    """The last HISTORY_DAYS of hourly candles: the research data files (the same
    Dukascopy candles, committed up to the last history download), then
    Dukascopy's datafeed from the day those files end. Downloading only the
    days after the files keeps each run to a handful of requests; Dukascopy
    answers slowly and refuses bursts."""
    start = now - timedelta(days=HISTORY_DAYS)
    ts, o, h, l, c = F.load(name)
    rows = {t: (t, o[k], h[k], l[k], c[k]) for k, t in enumerate(ts) if t >= start}
    since = max(ts[-1], start) if ts else start
    for r in D.hourly(inst, since, now=now, cache=cache):
        rows[r[0]] = r
    if not rows:
        raise RuntimeError("no candles")
    return [rows[t] for t in sorted(rows)]


def settled_trades(m, spec, cost_mult=1.0):
    """The rule's closed trades as dicts (t, t_exit, d, entry, exit, r), leaving
    out any trade that an earlier, still-open signal could yet cancel."""
    m.bps = F.MARKETS[spec["market"]][1] * cost_mult
    ev, take, R, xi = F.rule_trades(m, spec, {})
    i, d, en, sp, fill, _a = ev
    ok, flags = F.filter_flags(m, ev)
    ds = spec["dirs"]
    want = ok & (d == 1 if ds == "long" else (d == -1 if ds == "short" else True))
    for fn in spec["f"]:
        want &= flags[fn]
    risk = np.abs(en - sp)
    pending = np.nonzero(want & np.isnan(R) & (risk > 0))[0]
    cutoff = m.n
    for p in pending:
        # skipped anyway if a settled trade that started earlier was still open then
        # (the same test as research/factory.py one_at_a_time)
        if any(i[q] <= i[p] and (i[p] < xi[q] or (i[p] == xi[q] and fill[p])) for q in take):
            continue
        cutoff = min(cutoff, int(i[p]))
    out = []
    for q in take:
        if i[q] >= cutoff:
            continue
        t_in = m.ts[i[q]] if fill[q] else m.ts[i[q]] + H1
        cost_px = m.bps * 1e-4 * en[q]
        exit_px = en[q] + d[q] * (R[q] * risk[q] + cost_px)
        out.append({"t": t_in, "t_exit": m.ts[xi[q]] + H1, "d": int(d[q]), "entry": float(en[q]),
                    "exit": float(exit_px), "r": float(R[q])})
    return out


def journal_new(slot, journal, trades, strategy, now):
    """Journal trades closed since the last run, like signals.journal_new but
    with prices kept to five significant figures (FX quotes). The first run only
    sets the starting point, so history is never journalled as if it were live."""
    if "last_exit" not in slot:
        slot["last_exit"] = max((t["t_exit"] for t in trades), default=now).isoformat()
        return []
    new = sorted((t for t in trades if t["t_exit"].isoformat() > slot["last_exit"]), key=lambda t: t["t_exit"])
    out = []
    for t in new:
        j = {"sig_time": t["t"].isoformat(), "entry_time": t["t"].isoformat(),
             "exit_time": t["t_exit"].isoformat(), "dir": t["d"], "grade": None,
             "entry": float(f"{t['entry']:.6g}"), "exit": float(f"{t['exit']:.6g}"),
             "r": round(t["r"], 3), "how": "factory_exit", "strategy": strategy}
        journal.append(j)
        out.append(j)
        slot["last_exit"] = t["t_exit"].isoformat()
    return out


def post(msgs):
    for m in msgs:
        print(m + "\n")
        url = S.discord_url_for(m)
        if not url:
            continue
        try:
            S.post_discord(url, m)
        except Exception as e:  # noqa: BLE001 - one failed post must not stop the others
            print(f"Discord post failed: {e}", file=sys.stderr)


def main():
    now = datetime.now(UTC)
    cache = os.environ.get("FEED_CACHE") or None
    state = S.load_json("state.json", {})
    journal = S.load_json("journal.json", [])
    nursery = S.load_nursery(S.CONFIG)
    fst = state.setdefault("factory", {})
    new, failed = [], []
    for name, (inst, spec, mult) in CANDIDATES.items():
        slot = fst.setdefault(name, {})
        try:
            rows = candles(spec["market"], inst, now, cache)
            slot["last_candle"] = rows[-1][0].isoformat()
            if now - rows[-1][0] > timedelta(days=4):
                raise RuntimeError(f"the latest candle is from {rows[-1][0]:%d %b %H:%M} UTC")
            new += journal_new(slot, journal, settled_trades(market(spec["market"], rows), spec, mult), name, now)
            slot["fail_count"] = 0
        except Exception as e:  # noqa: BLE001 - one market failing must not stop the others
            print(f"ERROR ({name}): {e}", file=sys.stderr)
            slot["fail_count"] = slot.get("fail_count", 0) + 1
            if slot["fail_count"] == S.CONFIG["fail_alert_after"]:
                failed.append(f"{name}: {str(e)[:120]}")
    fst["last_run"] = now.isoformat()
    S.save_json("state.json", state)
    S.save_json("journal.json", journal)
    msgs = S.candidate_closes(new, nursery)
    if failed:
        msgs.append(S.Msg(":warning: Factory candidate tracking failed "
                          f"{S.CONFIG['fail_alert_after']} runs in a row: " + "; ".join(failed), "reports"))
    post(msgs)


def fetch_only():
    """Download the candles into FEED_CACHE and nothing else. The workflow runs
    this outside the signals lock, so slow downloads never hold up the alerts."""
    now, cache = datetime.now(UTC), os.environ.get("FEED_CACHE") or None
    for name, (inst, spec, _mult) in CANDIDATES.items():
        try:
            rows = candles(spec["market"], inst, now, cache)
            print(f"{name}: {len(rows)} candles, last {rows[-1][0]:%Y-%m-%d %H:%M} UTC")
        except Exception as e:  # noqa: BLE001 - the tracking run reports failures
            print(f"ERROR ({name}): {e}", file=sys.stderr)


if __name__ == "__main__":
    fetch_only() if sys.argv[1:] == ["--fetch"] else main()
