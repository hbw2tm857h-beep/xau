"""Live tracking for round 43's Support/Resistance Channels and SMC Structures
setups on gold (research/SRSMC.md, "What goes into the bot"). Bradley asked for
the two TradingView indicators to be implemented in the bot's logic, so each
family's pre-registered pick on each timeframe (research/srsmc_results.json) is
tracked silently, whether or not it passed its backtest.

Each run reads the last TD_BARS 15-minute gold candles from Twelve Data, the
bot's own price feed (one request an hour), builds hourly candles from the
completed hours, and replays every pick with the research code itself
(research/srsmc_lab.py), so the live record measures exactly the rules that were
tested. Trades that closed since the last run are journalled under their own
strategy names; the nursery's candidate tier keeps them out of every member
channel, and each close is posted as a card to the staff channel
#candidate-tracking.

Run hourly by .github/workflows/srsmc-live.yml. Environment:
TWELVEDATA_API_KEY, DISCORD_WEBHOOK_CANDIDATES, DISCORD_WEBHOOK_REPORTS.
"""
import json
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
import srsmc_lab as R  # noqa: E402

UTC = timezone.utc
TD_BARS = 5000       # about 52 trading days of 15-minute candles, 1,250 hourly: the channels
                     # need 300 candles before they form
BAR = {"m15": timedelta(minutes=15), "h1": timedelta(hours=1)}


def candidates() -> dict:
    """strategy name: (timeframe, builder, exit rule), one per family and timeframe,
    as picked by the round (research/srsmc_results.json)."""
    with open(os.path.join(ROOT, "research", "srsmc_results.json")) as f:
        res = json.load(f)
    by_name = {name: (build, ex) for _, name, build, ex in R.variants()}
    out = {}
    for tf, fr in res["frames"].items():
        for fam, p in fr["picks"].items():
            if p.get("pick"):
                build, ex = by_name[p["pick"]]
                out[f"srsmc_{tf}_{fam.lower()}"] = (tf, build, ex)
    return out


def frames(now) -> dict:
    """Closed 15-minute candles from Twelve Data and the completed hours built from them."""
    key = os.environ.get("TWELVEDATA_API_KEY", "")
    if not key:
        raise RuntimeError("TWELVEDATA_API_KEY is missing")
    bars = S.td_time_series(key, "XAU/USD", TD_BARS, interval="15min")
    rows = [b for b in bars if b["t"] + BAR["m15"] <= now]
    if not rows:
        raise RuntimeError("no candles")
    if now - rows[-1]["t"] > timedelta(days=4):
        raise RuntimeError(f"the latest candle is from {rows[-1]['t']:%d %b %H:%M} UTC")
    m15 = L.from_rows([b["t"] for b in rows], np.array([[b["o"], b["h"], b["l"], b["c"]] for b in rows], dtype=float))
    h1 = R.resample_h1(m15)
    while h1["t"] and h1["t"][-1] + BAR["h1"] > now:     # the hour still forming
        h1 = {k: v[:-1] for k, v in h1.items()}
    return {"m15": R.Frame(m15), "h1": R.Frame(h1)}


def settled(F, tf, build, exit_rule):
    out = []
    for t in L.simulate(F.C, build(F), exit_rule, live=True, flat=False, min_risk=R.BUF):
        exit_px = t["entry"] + t["d"] * (t["r"] * t["risk"] + L.COST)
        out.append({"t": t["t_fill"], "t_exit": t["t_exit"] + BAR[tf], "d": t["d"], "entry": t["entry"],
                    "exit": exit_px, "r": t["r"]})
    return out


def main():
    now = datetime.now(UTC)
    state = S.load_json("state.json", {})
    journal = S.load_json("journal.json", [])
    nursery = S.load_nursery(S.CONFIG)
    st = state.setdefault("srsmc", {})
    new, failed = [], []
    try:
        Fs = frames(now)
        st["last_candle"] = Fs["m15"].C.B["t"][-1].isoformat()
        for name, (tf, build, ex) in candidates().items():
            slot = st.setdefault(name, {})
            new += FL.journal_new(slot, journal, settled(Fs[tf], tf, build, ex), name, now)
        st["fail_count"] = 0
    except Exception as e:  # noqa: BLE001 - reported after repeated failures
        print(f"ERROR (srsmc): {e}", file=sys.stderr)
        st["fail_count"] = st.get("fail_count", 0) + 1
        if st["fail_count"] == S.CONFIG["fail_alert_after"]:
            failed.append(str(e)[:160])
    st["last_run"] = now.isoformat()
    S.save_json("state.json", state)
    S.save_json("journal.json", journal)
    msgs = S.candidate_closes(new, nursery)
    if failed:
        msgs.append(S.Msg(":warning: S/R channel and SMC candidate tracking failed "
                          f"{S.CONFIG['fail_alert_after']} runs in a row: " + "; ".join(failed), "reports"))
    FL.post(msgs)


if __name__ == "__main__":
    main()
