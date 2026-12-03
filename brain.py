"""The map the live Sentinel watches between hourly runs (bot/src/brain.js).

The hourly signal run decides trades on closed candles. Between those runs the
Sentinel, a Cloudflare Durable Object, reads spot gold every minute and reacts
the moment price does something that matters. What matters is written here,
once an hour, into brain.json:

* the daily trend the live strategy trades with, and the hourly ATR;
* the hourly Support/Resistance channels and the SMC structure (round 43's ports,
  research/srsmc_lab.py), with the fair value gaps still open;
* the previous day's high and low;
* the open or pending gold trade from state.json;
* the economic releases due in the next two days (calendar.json).

Two Twelve Data requests a run: the hourly candles for the map, and the last
three days of 15-minute candles for the paper desk's chart (bot/src/desk.html). Run by .github/workflows/signals.yml after the
signal check. Environment: TWELVEDATA_API_KEY.
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "research"))
import ict_lab as L  # noqa: E402
import signals as S  # noqa: E402
import srsmc_lab as R  # noqa: E402

UTC = timezone.utc
H1_BARS = 3000       # about four months: the daily trend needs 51 completed days


def r2(x):
    return None if x is None or not np.isfinite(x) else round(float(x), 2)


def recent_m15(bars, now):
    """[time in ms, open, high, low, close] for closed 15-minute candles. The desk chart also gets the
    last 1,500 hourly candles (h1_recent, from the map's own request), enough for 4-hour channels."""
    return [[int(b["t"].timestamp() * 1000), round(b["o"], 2), round(b["h"], 2), round(b["l"], 2), round(b["c"], 2)]
            for b in bars if b["t"] + timedelta(minutes=15) <= now]


def build(bars, state, calendar, now):
    keep = [b for b in bars if b["t"] + timedelta(hours=1) <= now]
    B = L.from_rows([b["t"] for b in keep], np.array([[b["o"], b["h"], b["l"], b["c"]] for b in keep], dtype=float))
    F = R.Frame(B)
    C, i = F.C, F.C.n - 1
    price = float(B["c"][i])
    atr = float(np.nanmean(C.atr[-24:]))
    levels = []
    for top, bottom in F.sr["channels"][i]:
        side = "resistance" if bottom > price else "support" if top < price else "support/resistance"
        levels.append({"id": f"ch:{r2(bottom)}-{r2(top)}", "kind": "channel", "lo": r2(bottom), "hi": r2(top),
                       "label": f"hourly {side} channel"})
    for name, v in (("previous day high", C.pdh[i]), ("previous day low", C.pdl[i])):
        if np.isfinite(v):
            levels.append({"id": f"pd:{name}:{r2(v)}", "kind": "day", "lo": r2(v), "hi": r2(v), "label": name})
    s = F.smc
    d = int(s["dir"][i])
    levels.append({"id": f"sh:{r2(s['s_high'][i])}", "kind": "structure", "lo": r2(s["s_high"][i]),
                   "hi": r2(s["s_high"][i]), "label": "hourly structure high"})
    levels.append({"id": f"sl:{r2(s['s_low'][i])}", "kind": "structure", "lo": r2(s["s_low"][i]),
                   "hi": r2(s["s_low"][i]), "label": "hourly structure low"})
    for gd, bottom, top, at, gone, touched in s["fvgs"]:
        if gone is None and at >= i - 120:
            levels.append({"id": f"fvg:{r2(bottom)}-{r2(top)}", "kind": "fvg", "lo": r2(bottom), "hi": r2(top),
                           "label": f"{'bullish' if gd == 1 else 'bearish'} hourly fair value gap"
                                    + (" (partly filled)" if touched is not None else "")})
    idea = (state or {}).get("idea")
    trade = None
    if idea:
        trade = {k: idea.get(k) for k in ("dir", "entry", "stop", "target", "triggered", "risk", "strategy")}
    news = [e for e in calendar or []
            if now - timedelta(hours=1) <= datetime.fromisoformat(e["t"]) <= now + timedelta(days=2)]
    return {
        "generated": now.isoformat(),
        "last_candle": B["t"][i].isoformat(),
        "price": r2(price),
        "atr_h1": r2(atr),
        "trend": int(C.htf[i]),
        "structure": {"dir": {1: -1, 2: 1}.get(d, 0), "high": r2(s["s_high"][i]), "low": r2(s["s_low"][i])},
        "levels": levels,
        "trade": trade,
        "news": news,
    }


def main():
    key = os.environ.get("TWELVEDATA_API_KEY", "")
    if not key:
        sys.exit("TWELVEDATA_API_KEY is missing")
    now = datetime.now(UTC)
    bars = S.td_time_series(key, "XAU/USD", H1_BARS, interval="1h")
    out = build(bars, S.load_json("state.json", {}), S.load_json("calendar.json", []), now)
    try:
        out["m15_recent"] = recent_m15(S.td_time_series(key, "XAU/USD", 300, interval="15min"), now)
        out["h1_recent"] = [[int(b["t"].timestamp() * 1000), round(b["o"], 2), round(b["h"], 2), round(b["l"], 2), round(b["c"], 2)]
                            for b in bars[-1500:] if b["t"] + timedelta(hours=1) <= now]
    except Exception as e:  # noqa: BLE001 - the chart falls back to the Sentinel's own candles
        print(f"15-minute candles not fetched: {e}", file=sys.stderr)
    with open(os.path.join(ROOT, "brain.json"), "w") as f:
        json.dump(out, f, indent=1)
    print(f"brain.json: {len(out['levels'])} levels, trend {out['trend']}, structure {out['structure']}")


if __name__ == "__main__":
    main()
