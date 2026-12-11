"""Send the member trades to the Safe Printin' VIP bot after each run.

Builds the full list of trades members are alerted to (live and shadow tiers) from
state.json, plus those closed in the last ten days from journal.json, and posts it to
the Safe Printin' bot's /admin/feed. The bot compares the list with its own trade log
and posts whatever is new or changed (new signal cards, fills, TP1, stop moves,
closes, cancelled orders) under its own name, so its buttons, /open, /stats, /mystats
and track record cover these trades. Sending the whole list every time makes it safe
to repeat: nothing is posted twice, and a missed run is caught up by the next one.
Standard library only.

    python3 sp_feed.py            # send (needs SP_FEED_URL and SP_ADMIN_KEY)
    python3 sp_feed.py --dry-run  # print the list instead
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

from track_record import ALERTED, how

MARKET = {"trend": "gold", "inside_day": "gold", "btc_trend": "btc", "eth_inside_day": "eth"}
SYMBOL = {"gold": "XAUUSD", "btc": "BTCUSD", "eth": "ETHUSD"}
BOOKS = {"btc": "btc", "eth": "eth"}       # state["markets"] key: market
DAYS_CLOSED = 10
IB_NOTE = "Breakout trade: no take profit, it closes at the end of the day unless the stop is hit first."
PAIR_NOTE = "One of two breakout orders: when one fills, the other is cancelled."


def tiers_of(nursery):
    return {k: (v.get("tier") if isinstance(v, dict) else v)
            for k, v in (nursery.get("strategies") or nursery).items()}


def fid(strategy, sig_time, d):
    return f"{strategy}:{sig_time}:{d}"


def open_items(state, tiers):
    books = [("gold", state)] + [(BOOKS[k], b) for k, b in (state.get("markets") or {}).items() if k in BOOKS]
    out = []
    for market, book in books:
        for key in ("idea", "ib"):
            p = (book or {}).get(key)
            if not p:
                continue
            s = p.get("strategy", "trend" if key == "idea" else "inside_day")
            if tiers.get(s) not in ALERTED or MARKET.get(s) != market:
                continue
            base = {"market": market, "symbol": SYMBOL[market], "order": "stop", "opened": p.get("sig_time")}
            if key == "ib" and not p.get("triggered"):
                for d, entry, stop in ((1, p["hi"], p["lo"]), (-1, p["lo"], p["hi"])):
                    out.append(dict(base, id=fid(s, p["sig_time"], d), side=d, entry=entry, stop=stop, stop0=stop,
                                    status="pending", note=f"{PAIR_NOTE} {IB_NOTE}"))
                continue
            d = p["dir"]
            item = dict(base, id=fid(s, p["sig_time"], d), side=d, entry=p["entry"], stop=p["stop"],
                        status="open" if p.get("triggered") else "pending")
            if key == "ib":
                item.update(stop0=p["hi"] if d == -1 else p["lo"], note=IB_NOTE)
            else:
                item.update(stop0=p["entry"] - d * p["risk"] if p.get("risk") else p["stop"],
                            tp1=p.get("partial"), tp2=p.get("target"), tp1_hit=bool(p.get("done")))
            if item["status"] == "open" and abs(item["stop"] - item["entry"]) < 1e-9 and key == "ib":
                item["note_move"] = "Move your stop to entry: this trade can't lose now."
            out.append(item)
    return out


def closed_items(journal, tiers, now):
    since = (now - timedelta(days=DAYS_CLOSED)).isoformat()
    out = []
    for j in journal:
        s = j.get("strategy", "trend")
        if s not in MARKET or tiers.get(s) not in ALERTED or j.get("pre_tracking") or (j.get("exit_time") or "") < since:
            continue
        out.append({"id": fid(s, j.get("sig_time"), j.get("dir")), "market": MARKET[s], "side": j.get("dir"),
                    "status": "closed", "exit": j.get("exit"), "r": round(j.get("r", 0), 2), "how": how(j)})
    return out


def items(state, journal, nursery, now=None):
    tiers = tiers_of(nursery)
    now = now or datetime.now(timezone.utc)
    live = open_items(state, tiers)
    ids = {x["id"] for x in live}
    return live + [x for x in closed_items(journal, tiers, now) if x["id"] not in ids]


def main():
    state = json.load(open(os.environ.get("STATE_FILE", "state.json")))
    journal = json.load(open(os.environ.get("JOURNAL_FILE", "journal.json")))
    nursery = json.load(open(os.environ.get("NURSERY_FILE", "nursery.json")))
    trades = items(state, journal, nursery)
    if "--dry-run" in sys.argv:
        print(json.dumps(trades, indent=1))
        return
    url, key = os.environ.get("SP_FEED_URL", "").strip(), os.environ.get("SP_ADMIN_KEY", "").strip()
    if not url or not key:
        print("SP_FEED_URL or SP_ADMIN_KEY is not set; nothing sent.")
        return
    req = urllib.request.Request(url, data=json.dumps({"trades": trades}).encode(), method="POST", headers={
        "Content-Type": "application/json", "x-admin-key": key, "User-Agent": "LumnFx feed"})
    with urllib.request.urlopen(req, timeout=60) as r:
        out = json.loads(r.read() or b"{}")
    print(f"Safe Printin' feed: {len(trades)} trades sent; {'; '.join(out.get('done') or []) or 'nothing new'}")


if __name__ == "__main__":
    main()
