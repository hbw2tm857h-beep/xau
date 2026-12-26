"""Keep the #track-record post in Discord up to date.

Reads journal.json and nursery.json after each hourly run and edits the
track-record message in place, so every trade the server was alerted to
appears once it closes. Silent candidates (tracked without alerts) are left
out, because members never saw them. Standard library only.

    python3 track_record.py            # edit the post if anything changed
    python3 track_record.py --dry-run  # print the post instead
"""
import json
import os
import sys
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

GO_LIVE = "2026-11-14"
MESSAGE_ID = "1573401910520586334"     # the post in #track-record, created by its webhook
OPEN_MESSAGE_ID = "1573559130092871782"   # the "Open now" post in the same channel, same webhook
# The same two posts in partner servers' track-record channels, each made by that
# server's own webhook: (secret name, record post, open-now post).
MIRRORS = [("SP_WEBHOOK_TRACK", "1580879580229804083", "1580879581446012991")]   # Safe Printin' VIP
# Partner servers' #announcements webhooks that get the weekly recap and monthly report too.
# Each webhook carries that server's own name and icon, so no username is sent.
ANNOUNCE_MIRRORS = ["SP_WEBHOOK_ANNOUNCEMENTS"]                                   # Safe Printin' VIP
ALERTED = ("live", "shadow")           # tiers whose trades are posted to members
MAX_ROWS = 20                          # keep the post under Discord's 2,000 characters
UA = {"User-Agent": "LumnFx track record", "Content-Type": "application/json"}

MARKET = {"trend": ("Gold", "trend"), "inside_day": ("Gold", "breakout"), "h4_trend": ("Gold", "4H trend"),
          "btc_trend": ("BTC/USD", "trend"), "eth_inside_day": ("ETH/USD", "breakout")}
IBS = {"SPY": "S&P 500", "QQQ": "Nasdaq 100", "DIA": "Dow", "IWM": "Russell 2000"}
# Results are shown in pips: one pip is $0.10 on gold and Ether and $1 on Bitcoin (signals.py CONFIG "pip").
PIP = {"trend": 0.1, "inside_day": 0.1, "h4_trend": 0.1, "btc_trend": 1.0, "eth_inside_day": 0.1}
PIP_NOTE = "-# Pips after costs: $0.10 on gold and Ether, $1 on Bitcoin."
# Stop distance (the trade's risk, in price) of the member trades that closed before the journal
# stored it, read back from state.json's history. Pips = R x risk / pip, so costs and any half
# closed at TP1 count exactly as they do in R. Keyed "signal time|strategy".
RISK_BACKFILL = {
    "2026-11-17T22:00:00+00:00|inside_day": 54.87, "2026-11-18T02:00:00+00:00|trend": 56.4103,
    "2026-11-19T22:00:00+00:00|eth_inside_day": 81.29, "2026-11-20T17:00:00+00:00|btc_trend": 3569.6553,
    "2026-11-20T17:00:00+00:00|trend": 56.2799, "2026-11-25T01:00:00+00:00|btc_trend": 774.2249,
    "2026-11-25T12:00:00+00:00|btc_trend": 1138.7997, "2026-11-24T16:00:00+00:00|trend": 83.1441,
    "2026-11-24T22:00:00+00:00|inside_day": 134.04, "2026-11-30T19:00:00+00:00|btc_trend": 1422.7014,
    "2026-12-02T22:00:00+00:00|eth_inside_day": 50.4, "2026-12-04T03:00:00+00:00|btc_trend": 2880.2806,
    "2026-12-04T22:00:00+00:00|eth_inside_day": 156.24, "2026-12-08T22:00:00+00:00|inside_day": 43.97,
    "2026-12-10T22:00:00+00:00|eth_inside_day": 70.02, "2026-12-14T22:00:00+00:00|btc_trend": 837.1143,
}


def trade_pips(j):
    """The trade's result in pips, or None where pips do not apply (US index trades
    run on ETFs with no stop, so they are shown as a % move instead)."""
    s = j.get("strategy", "trend")
    risk = j.get("risk") or RISK_BACKFILL.get(f"{j.get('sig_time')}|{s}")
    pip = PIP.get(s)
    return j.get("r", 0) * risk / pip if risk and pip else None


def pip_text(v):
    n = round(v)
    return f"{n:+,d} pip" + ("" if abs(n) == 1 else "s")


def move_pct(j):
    """The % move from entry to exit in the trade's direction, for trades with no pips."""
    if j.get("entry") and j.get("exit"):
        return (j["exit"] / j["entry"] - 1) * 100 * (j.get("dir") or 1)
    return None


def result_text(j):
    """One trade's result as members see it: pips, or the % move for an index trade."""
    p = trade_pips(j)
    if p is not None:
        return pip_text(p)
    m = move_pct(j)
    return f"{m:+.2f}%" if m is not None else f"{j.get('r', 0):+.2f}R"


def peak_text(j):
    """How far the trade got at its best, as members see it ("+412 pips"), or None
    when that isn't known, it never got a pip ahead, or it closed at its target."""
    pip, pk = PIP.get(j.get("strategy", "trend")), j.get("peak")
    if not pip or pk is None or j.get("entry") is None or j.get("how") == "target":
        return None
    n = round((pk - j["entry"]) * (j.get("dir") or 1) / pip)
    return pip_text(n) if n >= 1 else None


# Breakout trades have no take profit and the rule holds them to the daily close, but the
# mentors in a partner server watch the move and call members out near its best. There,
# a breakout's result is read at its best (after the same costs), and the rule's own close
# is shown beside it. LumnFx's own posts keep the rule's result. Only trades signalled
# since Safe Printin' started getting these alerts (11 Dec 2026) count, because no
# mentor could have called an exit on an earlier one.
BREAKOUTS = ("inside_day", "eth_inside_day")
BEST_FROM = "2026-12-11"


def best_r(j):
    """A breakout trade's result in R at its best price, after the trade's own costs, or None
    when it isn't a breakout, the best price or stop distance isn't known, or the close was
    already its best."""
    s = j.get("strategy", "trend")
    risk = j.get("risk") or RISK_BACKFILL.get(f"{j.get('sig_time')}|{s}")
    if s not in BREAKOUTS or (j.get("sig_time") or "") < BEST_FROM or j.get("peak") is None or not risk or None in (j.get("entry"), j.get("exit")):
        return None
    d = j.get("dir") or 1
    cost = (j["exit"] - j["entry"]) * d / risk - j.get("r", 0)       # what the costs took off, in R
    r = (j["peak"] - j["entry"]) * d / risk - cost
    return r if r > j.get("r", 0) else None


def at_best(journal):
    """The journal as a partner server reads it: each breakout trade at its best, with the
    rule's own result kept as "rule" for the small print."""
    out = []
    for j in journal:
        r = best_r(j)
        out.append(j if r is None else dict(j, r=r, exit=j["peak"], rule=result_text(j), peak=None))
    return out


def market_totals(rs):
    """Pips per market, biggest first: pips on different markets are different sizes, so they
    are never added together. A market without pips (US indices) is totalled as a % move."""
    by = {}
    for r in rs:
        by.setdefault(r[1], []).append(r)
    parts = []
    for m, xs in sorted(by.items(), key=lambda kv: -sum(x[4] for x in kv[1])):
        if all(x[9] is not None for x in xs):
            parts.append(f"{m} **{pip_text(sum(x[9] for x in xs))}**")
        else:
            parts.append(f"{m} **{sum(x[11] or 0 for x in xs):+.2f}%**")
    return " · ".join(parts)


def how(j):
    h, r = j.get("how"), j.get("r", 0)
    if j.get("rule"):
        return f"best of the move · rule's daily close {j['rule']}"
    if h == "target":
        return "TP2 hit"
    if h in ("stop", "h4_stop"):
        return "TP1, then entry" if r > -0.5 else "stopped out"
    if h == "ib_stop":
        return "stopped at entry" if r > -0.5 else "stopped out"
    if h == "ib_close":
        return "daily close"
    if h == "ibs_exit":
        return "exit signal"
    return "closed"


def price(x):
    return f"{x:,.2f}" if x is not None else "-"


def risk_pct(strategy, nursery):
    """The % of the account the alerts suggest risking per 1R on this strategy,
    with gold's trend trades at 1%: inside-day at half, and a strategy alerted
    on paper (shadow, or auto-promoted at a quarter size) at a quarter of its
    risk-parity size, the figure its alerts show. The % totals use these, so
    they match what following the alerts at the suggested sizes made."""
    import signals as S                      # standard library only, no side effects on import
    cfg = S.CONFIG
    s = (nursery.get("strategies") or {}).get(strategy) or {}
    base = cfg["default_risk_pct"]
    if s.get("tier") == "live" and not s.get("risk_fraction"):
        return base * (cfg.get("inside_day_risk_mult", 1.0) if strategy == "inside_day" else 1.0)
    parity = (cfg.get("parity_risk_pct") or {}).get(strategy)
    return parity * cfg.get("shadow_risk_fraction", 0.25) if parity is not None else base


def pct_line(rs):
    """One sentence on what the trades made at the suggested sizes."""
    pct = sum(r[8] for r in rs)
    return f"That's {pct:+.2f}% of the account at the suggested sizes (1% risk on gold trend trades)."


def rows(journal, nursery):
    tiers = {k: (v.get("tier") if isinstance(v, dict) else v)
             for k, v in (nursery.get("strategies") or nursery).items()}
    out = []
    for j in journal:
        s = j.get("strategy", "trend")
        if tiers.get(s) not in ALERTED or (j.get("exit_time") or "") < GO_LIVE or j.get("pre_tracking"):
            continue
        if s == "us_ibs":
            market, kind = IBS.get(j.get("symbol"), j.get("symbol") or "US index"), "rebound"
        else:
            market, kind = MARKET.get(s, (s, ""))
        side = "BUY" if j.get("dir") == 1 else "SELL"
        out.append((j["exit_time"], market, side, kind, j["r"], how(j), price(j.get("entry")), price(j.get("exit")),
                    j["r"] * risk_pct(s, nursery), trade_pips(j), result_text(j), move_pct(j), peak_text(j)))
    return sorted(out)


def render(rs, n=MAX_ROWS):
    head = f"## Live track record\nEvery trade closed since alerts went live on 14 November 2026.\n"
    if not rs:
        return head + "\nNo closed trades yet.\n\n-# Updated as trades close."
    lines = [f"**{res}** · {m} {sd} {k} · {datetime.fromisoformat(t):%-d %b}\n"
             f"-# Open {o} · {'Best' if h.startswith('best') else 'Close'} {c} · {h}" + (f" · peaked at {pk}" if pk else "")
             for t, m, sd, k, r, h, o, c, _, _, res, _, pk in reversed(rs[-n:])]
    wins = sum(r[4] > 0 for r in rs)
    more = f"\n-# Showing the latest {n} of {len(rs)} trades." if len(rs) > n else ""
    return (head + "\n" + "\n".join(lines) + "\n\n"
            f"**{len(rs)} trade{'s' if len(rs) != 1 else ''}, {wins} winner{'s' if wins != 1 else ''}**\n"
            f"{market_totals(rs)}\n{pct_line(rs)}\n{more}\n{PIP_NOTE} Updated as trades close.").replace("\n\n\n", "\n\n")


MARKET_NAMES = {"btc": "BTC/USD", "eth": "ETH/USD"}


def open_rows(state, nursery):
    """Positions and pending orders members were alerted to, from state.json."""
    tiers = {k: (v.get("tier") if isinstance(v, dict) else v)
             for k, v in (nursery.get("strategies") or nursery).items()}
    books = [("Gold", state)] + [(MARKET_NAMES.get(k, k), m) for k, m in (state.get("markets") or {}).items()]
    out = []
    for market, book in books:
        for key in ("idea", "ib"):
            p = (book or {}).get(key)
            if not p or tiers.get(p.get("strategy", "trend" if key == "idea" else "inside_day")) not in ALERTED:
                continue
            if key == "ib" and not p.get("triggered"):
                out.append(f"**{market} breakout** · orders waiting\n"
                           f"-# Buy-stop {price(p.get('hi'))} · Sell-stop {price(p.get('lo'))}")
                continue
            side = "BUY" if p.get("dir") == 1 else "SELL"
            if not p.get("triggered"):
                out.append(f"**{market} {side}** · order waiting at {price(p.get('entry'))}\n"
                           f"-# Stop loss {price(p.get('stop'))}")
                continue
            if key == "ib":
                out.append(f"**{market} {side}** · in from {price(p.get('entry'))}\n"
                           f"-# Stop loss {price(p.get('stop'))} · Exit at the daily close")
                continue
            stage = "TP1 hit, stop at entry" if p.get("done") else f"TP1 {price(p.get('partial'))}"
            out.append(f"**{market} {side}** · in from {price(p.get('entry'))}\n"
                       f"-# Stop loss {price(p.get('stop'))} · {stage} · TP2 {price(p.get('target'))}")
    return out


def last_check(state):
    """The footer line: when the hourly check last ran cleanly, in UK time."""
    lr = state.get("last_run") or {}
    if not lr.get("started") or lr.get("error") or lr.get("failed"):
        return "-# Updated every hour."
    t = datetime.fromisoformat(lr["started"]).astimezone(ZoneInfo("Europe/London"))
    return f"-# Markets checked every hour · last check {t:%-d %b %H:%M} UK"


def render_open(rows_, footer="-# Updated every hour."):
    body = "\n".join(rows_) if rows_ else "No open trades right now."
    return f"## Open now\nTrades and orders running at the moment.\n\n{body}\n\n{footer}"


def edit(hook, mid, text):
    url = f"{hook}/messages/{mid}"
    current = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20))["content"]
    if current == text:
        return False
    body = json.dumps({"content": text, "allowed_mentions": {"parse": []}}).encode()
    urllib.request.urlopen(urllib.request.Request(url, data=body, headers=UA, method="PATCH"), timeout=20)
    return True


def fit(rs):
    """The track-record post with as many rows as fit Discord's 2,000 characters."""
    n = MAX_ROWS
    text = render(rs, n)
    while len(text) > 1990 and n > 1:
        n -= 1
        text = render(rs, n)
    return text


def main():
    journal = json.load(open(os.environ.get("JOURNAL_FILE", "journal.json")))
    nursery = json.load(open(os.environ.get("NURSERY_FILE", "nursery.json")))
    text = fit(rows(journal, nursery))
    state = json.load(open(os.environ.get("STATE_FILE", "state.json")))
    board = render_open(open_rows(state, nursery), last_check(state))
    if "--dry-run" in sys.argv:
        print(text + "\n\n" + board)
        return
    hook = os.environ.get("DISCORD_WEBHOOK_TRACK", "").strip()
    if not hook:
        print("DISCORD_WEBHOOK_TRACK is not set; nothing posted.")
        return
    print("Track record updated." if edit(hook, MESSAGE_ID, text) else "Track record already up to date.")
    if OPEN_MESSAGE_ID:
        print("Open trades updated." if edit(hook, OPEN_MESSAGE_ID, board) else "Open trades already up to date.")
    # In a partner's server the posts carry that server's own name (set when first posted),
    # and breakout trades are read at their best (at_best).
    mtext = fit(rows(at_best(journal), nursery))
    for secret, rec_id, open_id in MIRRORS:
        mhook = os.environ.get(secret, "").strip()
        if not mhook:
            continue
        try:
            edit(mhook, rec_id, mtext)
            edit(mhook, open_id, board)
            print(f"{secret}: track record mirrored.")
        except Exception as e:  # noqa: BLE001 - a partner server must never stop LumnFx's own post
            print(f"{secret}: mirror failed: {e}", file=sys.stderr)


def announce(text, agent, mirror_text=None):
    """Post an #announcements message: LumnFx's own server, then each partner server
    (``mirror_text`` there, if given). A partner failing never stops LumnFx's post or
    the other partners."""
    posts = [("DISCORD_WEBHOOK_ANNOUNCEMENTS", {"username": "LumnFx"}, text)] + \
        [(m, {}, mirror_text or text) for m in ANNOUNCE_MIRRORS]
    for secret, extra, text in posts:
        hook = os.environ.get(secret, "").strip()
        if not hook:
            print(f"{secret} is not set; nothing posted there.")
            continue
        body = json.dumps({"content": text[:2000], "allowed_mentions": {"parse": []}, **extra}).encode()
        try:
            urllib.request.urlopen(urllib.request.Request(hook, data=body, method="POST", headers={
                "Content-Type": "application/json", "User-Agent": agent}), timeout=20)
            print(f"{secret}: posted.")
        except Exception as e:  # noqa: BLE001
            if secret == "DISCORD_WEBHOOK_ANNOUNCEMENTS":
                raise
            print(f"{secret}: not posted ({e}).")

if __name__ == "__main__":
    main()
