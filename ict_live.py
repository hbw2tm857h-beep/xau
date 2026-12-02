"""Live tracking for round 42's ICT models on 5-minute gold (research/ICT.md,
"What goes into the bot"). Bradley asked for The Inner Circle Trader's teachings
to be applied to the bot for testing, so each family's pre-registered pick is
tracked silently, whether or not it passed its backtest.

Each run reads the last TD_BARS 5-minute gold and silver candles from Twelve Data,
the bot's own price feed (two requests an hour). Dukascopy, the research source,
throttles GitHub's runners too hard to serve them (research/ICT.md, amendment 4).
It replays every model with the research code itself
(research/ict_lab.py), so the live record measures exactly the rules that were
tested. Trades that closed since the last run are journalled under their own
strategy names; the nursery's candidate tier keeps them out of every member
channel, and each close is posted as a card to the staff channel
#candidate-tracking.

A trade still open, or an order that could still fill, stops that model's list
there: one trade at a time means it decides whether later ones happen.

Run by .github/workflows/factory.yml after the factory candidates. Environment:
TWELVEDATA_API_KEY, DISCORD_WEBHOOK_CANDIDATES, DISCORD_WEBHOOK_REPORTS.
"""
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))
import factory_live as FL  # noqa: E402
import ict_lab as L  # noqa: E402
import signals as S  # noqa: E402

UTC = timezone.utc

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


TD_SYMBOLS = {"xauusd": "XAU/USD", "xagusd": "XAG/USD"}
TD_BARS = 3000       # about 10 trading days of 5-minute candles: the plain variants need
                     # only the previous day and the Asia range


def candles(sym, now):
    """Closed 5-minute candles from Twelve Data, the bot's own price feed."""
    key = os.environ.get("TWELVEDATA_API_KEY", "")
    if not key:
        raise RuntimeError("TWELVEDATA_API_KEY is missing")
    bars = S.td_time_series(key, TD_SYMBOLS[sym], TD_BARS, interval="5min")
    rows = [(b["t"], b["o"], b["h"], b["l"], b["c"]) for b in bars if b["t"] + L.M5 <= now]
    if not rows:
        raise RuntimeError("no candles")
    return rows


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
    state = S.load_json("state.json", {})
    journal = S.load_json("journal.json", [])
    nursery = S.load_nursery(S.CONFIG)
    st = state.setdefault("ict", {})
    new, failed = [], []
    try:
        gold = candles("xauusd", now)
        try:
            silver = candles("xagusd", now)
        except Exception as e:  # noqa: BLE001 - only SMT needs silver
            print(f"ERROR (ict silver): {e}", file=sys.stderr)
            silver = None
        if now - gold[-1][0] > timedelta(days=4):
            raise RuntimeError(f"the latest candle is from {gold[-1][0]:%d %b %H:%M} UTC")
        C, X = ctx(gold), (ctx(silver) if silver else None)
        st["last_candle"] = gold[-1][0].isoformat()
        for name in CANDIDATES:
            if name == "ict_smt" and X is None:
                continue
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


if __name__ == "__main__":
    main()
