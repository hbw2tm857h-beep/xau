#!/usr/bin/env python3
"""
XAU Heikin Ashi trend-ride signals -> Slack, with backtest and scorecard.

ALERT-ONLY. Never places trades.

Strategy (from "How to Trade Gold - Ride Massive Trends", The Moving Average):
  1. Daily chart = direction + support/resistance taken from daily closes.
  2. H1 Heikin Ashi = entries. Long: first bullish HA candle after the colour
     change with NO lower wick and a bigger body than the previous candle.
     Short: the mirror (bearish, no upper wick).
  3. Price must have broken a daily level and not be boxed in mid-range.
  4. Stop-order entry just beyond the signal candle.
  5. Exit only when an opposite-colour HA candle closes.
  6. A no-wick daily candle in your direction supports holding overnight.
Additions to make it automatable (editable in CONFIG): initial stop beyond
the recent swing, "daily trend" = daily HA colour + close vs 50 EMA, daily
levels from pivot closes.

Checks (4H agreement is required; the rest are shown as context and can be
switched to hard filters in CONFIG["filters"] if the backtest supports it):
  session  - London / New York hours
  adx      - trend strength on H1
  h4       - 4-hour Heikin Ashi colour agrees
  h4_cloud - last closed 4-hour candle closed beyond the Ichimoku cloud in the
             trade's direction (research round 4: TradingView indicators)
  atr_band - volatility neither dead nor extreme
  news     - live only: no high-impact US event close by

Modes (env MODE):
  run        hourly check (default)
  test       post a status message
  scorecard  weekly results of live signals (posts only if trades closed)
  backtest   replay ~2.5 years of H1 data, write backtest.md, post summary

Environment: TWELVEDATA_API_KEY, SLACK_WEBHOOK_URL, optional ACCOUNT_SIZE,
ACCOUNT_CCY (USD/GBP/EUR, default USD), RISK_PCT (default 1).
Standard library only.
"""

import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

# --------------------------------------------------------------------------
# CONFIG - edit on GitHub to tune; the next run uses the new values
# --------------------------------------------------------------------------
CONFIG = {
    "symbol": "XAU/USD",
    # Discord shows results in pips: one pip is this much price ($0.10 on gold and Ether, $1 on Bitcoin)
    "pip": 0.1,
    "h1_bars": 5000,              # live: one API call (~10 months of H1)
    "backtest_pages": 3,          # backtest fallback: 3 x 5000 Twelve Data H1 bars
    "history_csv": "data/xauusd_h1.csv",  # backtest uses this 10-year file if present
    # the ledger backfill also reads these, so it can cover 2008-2026
    "history_extra_csv": ["data/xauusd_h1_2008_2015.csv"],

    # Feature ledger: every evaluated hour is written down so a new idea can be
    # tested against what the bot saw, instead of re-derived from raw candles
    "ledger": True,
    "ledger_csv": "data/ledger.csv",
    "outcomes_csv": "data/outcomes.csv",
    "ledger_backfill_csv": "data/ledger_backfill.csv.gz",

    # Daily direction
    "daily_trend_mode": "ha_and_ema",   # "ha", "ha_and_ema" or "off"
    "daily_ema": 50,

    # Daily support/resistance from pivot closes (line-chart style)
    "sr_lookback_days": 180,
    "sr_pivot_strength": 3,
    "sr_merge_atr": 0.5,
    "sr_max_levels": 12,

    # Entry checklist. The video required a daily-level breakout; the 10-year
    # research (research/README.md) found the edge without it, with 4H agreement.
    "require_breakout": False,
    "breakout_bars": 24,
    "require_room": True,
    "min_room_atr": 0.5,          # x daily ATR to the next opposing level
    "first_no_wick_only": True,
    "max_bars_since_flip": 12,
    "min_body_growth": 1.0,
    "wick_tolerance": 0.0,        # $ allowed as "no wick"

    # Levels
    "entry_buffer": 0.30,         # $ beyond the signal candle
    "stop_swing_bars": 5,
    "stop_buffer_atr": 0.2,       # x H1 ATR
    "atr_period": 14,

    # Checks. True = required (filter), False = shown for information only.
    # 4-hour agreement is required: it is what turned the strategy positive.
    "filters": {"session": False, "adx": False, "h4": True, "h4_cloud": True, "atr_band": False,
                "news": False, "stop_width": False},
    "session_start_uk": 7,        # London open
    "session_end_uk": 20,         # end of the busy New York hours
    "adx_period": 14,
    "adx_min": 20,
    "atr_pct_window": 500,        # H1 bars used to rank volatility
    "atr_pct_low": 10,            # below = dead market
    "atr_pct_high": 95,           # above = extreme / news chaos
    "max_stop_atr": 3.0,          # stop wider than this x H1 ATR = too wide
    "news_window_min": 30,

    # Trade management (tested best over 2016-2026: half off at +1R, stop to
    # entry, rest at +2R). exit_mode "ha" = the video's opposite-colour exit.
    "exit_mode": "targets",
    "partial_r": 1.0,
    "partial_frac": 0.5,
    "target_r": 2.0,
    "entry_expiry_bars": 12,      # stop order cancelled if not filled in 12 hours
    "breakeven_at_r": None,       # only used with exit_mode "ha"
    "alert_entry_hit": True,
    # Trade alerts are for confirmed positions: the alert that pings everyone
    # goes out when the order fills, with the entry, stop and take-profits. A
    # setup gets a heads-up (which pings too), and one that expires gets a quiet note.
    "confirmed_only": True,
    "alert_daily_hold": True,     # only used with exit_mode "ha"
    "track_record": "Tested 2008-2026: 715 trades, 60% winners, +0.18R per trade after costs",

    # Second, independent setup (research round 5): inside-day breakout. When a
    # daily candle's range sits inside the previous day's, place a buy-stop at
    # its high and a sell-stop at its low (one cancels the other), stop at the
    # other side, and close at the next daily close. Runs alongside the trend
    # setups with its own alerts and its own line in the scorecard.
    # Loss anatomy (aurum/bot_anatomy.py). Notes only add information to alerts; the two
    # behaviour switches stay off until forward results confirm them (see aurum/README.md).
    "anatomy_notes": True,              # warning-sign line on setup alerts + flags saved in the journal
    "anatomy_progress": False,          # post a "3 hours in" progress note with historical win rates
    "anatomy_skip_h4_conflict": False,  # research candidate: skip 4H setups when H1/4H/daily trends disagree
    "anatomy_model": "aurum/store/bot_anatomy_model.json",
    "inside_day": True,
    "inside_day_risk_mult": 0.5,  # size at half the normal risk: the two together had the best return per drawdown
    "inside_day_track_record": "Tested 2008-2026: 726 trades, 49% winners, +0.10R per trade after costs",

    # Position size (only if ACCOUNT_SIZE secret is set)
    "contract_oz": 100,           # oz per 1.00 lot; override with the CONTRACT_OZ
                                  # secret if your broker differs (the EA prints
                                  # the real figure from the symbol spec on start)
    "default_risk_pct": 1.0,

    # Backtest
    "cost_per_trade": 0.35,       # $ spread + slippage per trade
    "oos_fraction": 0.30,         # last 30% of time = out-of-sample
    "verdict_min_gain_r": 0.10,   # a filter must add this much avg R in both periods
    "verdict_min_trades": 30,     # ...with at least this many test trades

    # Third setup, research round 9 E2: the same trigger read on the 4-hour
    # Heikin Ashi candle instead of the hourly one, daily trend still required.
    # 526 trades 2008-2026 at +0.143R, positive in all four periods, but +0.395
    # correlated with the trend setup, so it starts as a nursery candidate:
    # journalled and in the ledger, never alerted. See research/README.md.
    "h4_trigger": True,
    "h4_entry_buffer": 0.30,
    "h4_stop_buffer": 0.30,
    "h4_swing_bars": 5,            # 4-hour candles behind the stop
    "h4_max_bars_since_flip": 6,   # 4-hour candles
    "h4_expiry_bars": 12,          # H1 bars the stop order stays live
    "h4_partial_r": 1.0,
    "h4_partial_frac": 0.5,
    "h4_target_r": 2.0,

    # Nursery (layer 2): which strategies are traded, which are only watched,
    # and what it takes to move between tiers. See nursery.json.
    "nursery_file": "nursery.json",
    # How setups like the current one did in the past (research/similar_setups.py).
    # Each new-setup alert gets one line from it; a missing file just drops the line.
    "similar_file": "data/similar_setups.json",
    # One Slack channel per strategy. Each route names the GitHub secret that
    # holds that channel's incoming webhook; a route whose secret is not set
    # falls back to SLACK_WEBHOOK_URL, so nothing moves until a webhook exists.
    # "reports" takes everything that is not a trade alert: the weekly
    # scorecard, the nursery gate, status checks, backtests and failure warnings.
    "slack_routes": {
        "trend": "SLACK_WEBHOOK_TREND", "h4_trend": "SLACK_WEBHOOK_TREND",
        "inside_day": "SLACK_WEBHOOK_INSIDE_DAY",
        "btc_trend": "SLACK_WEBHOOK_BTC", "eth_inside_day": "SLACK_WEBHOOK_ETH",
        "us_ibs": "SLACK_WEBHOOK_US_IBS", "ndx_noise": "SLACK_WEBHOOK_NDX",
        "reports": "SLACK_WEBHOOK_REPORTS",
    },
    # The same alerts, mirrored to the LumnFx Discord server. Each route names
    # the GitHub secret holding that channel's Discord webhook; a route with no
    # secret is simply not posted to Discord (no fallback, unlike Slack).
    "discord_routes": {
        "trend": "DISCORD_WEBHOOK_GOLD", "h4_trend": "DISCORD_WEBHOOK_GOLD",
        "inside_day": "DISCORD_WEBHOOK_GOLD",
        "btc_trend": "DISCORD_WEBHOOK_BTC", "eth_inside_day": "DISCORD_WEBHOOK_ETH",
        "us_ibs": "DISCORD_WEBHOOK_US_IBS", "ndx_noise": "DISCORD_WEBHOOK_US_IBS",
        "reports": "DISCORD_WEBHOOK_REPORTS",
        "reversal": "DISCORD_WEBHOOK_REPORTS",      # the watch's reversal reads: staff only
        "candidates": "DISCORD_WEBHOOK_CANDIDATES",
    },
    # Silent candidates post their own cards to a staff-only channel, so their
    # progress can be followed without members ever seeing them.
    "candidate_alerts": True,
    # Alerts ping the market's role instead of @everyone, so members only hear
    # about the markets they picked in onboarding. Routes not listed (reports,
    # candidates) keep their own wording.
    "discord_role_mentions": {
        "trend": "1573546702672236686", "h4_trend": "1573546702672236686", "inside_day": "1573546702672236686",
        "btc_trend": "1573546792585273395", "eth_inside_day": "1573546792585273395",
        "us_ibs": "1573546811111641098", "ndx_noise": "1573546811111641098",
    },
    "discord_username": "LumnFx",
    # Partner servers that get the same member alerts (and fills, stops and targets) as
    # LumnFx's own signal channels. Each route names the GitHub secret holding that
    # server's webhook. Pings use the partner's own roles; a route with no role there
    # posts without any ping, never @everyone. Staff, report and candidate posts stay
    # in LumnFx only.
    "discord_mirrors": [
        {"name": "Safe Printin' VIP", "username": "Safe Printin'",
         # Gold, Bitcoin and Ether trades reach Safe Printin' through its own bot instead
         # (sp_feed.py), as signal cards it tracks itself. US index alerts have no stop
         # loss for a card, so they stay as posts.
         # Reversal reads go to their ┃staff-chat, where the mentors decide on exits.
         "routes": {"us_ibs": "SP_WEBHOOK_MORE", "ndx_noise": "SP_WEBHOOK_MORE", "reversal": "SP_WEBHOOK_STAFF"},
         # their "Crypto & indices alerts" role, which members switch on with /alerts there
         "role_mentions": {"us_ibs": "1582826687794651176", "ndx_noise": "1582826687794651176"}},
    ],
    # None: each webhook's own avatar (the LFX icon, set on the webhook in Discord).
    "discord_avatar_url": None,
    # Research round 19: risk-parity risk per R for each stream (inverse monthly
    # volatility, held out of sample), and the fraction of it suggested on shadow
    # setup alerts until the gate has judged the strategy on live trades.
    "parity_risk_pct": {"trend": 0.98, "inside_day": 1.36, "btc_trend": 1.20,
                        "eth_inside_day": 1.05, "us_ibs": 0.41},
    "shadow_risk_fraction": 0.25,
    # Pre-approved by Bradley (21 Nov 2026): these shadow strategies move to live
    # by themselves once they pass the gate in full (30+ live trades, positive,
    # at least half the tested edge, bootstrap p < gate_alpha), and stay at a
    # quarter of their risk-parity size. Gold's strategies are not on the list.
    "auto_promote": ("btc_trend", "eth_inside_day", "us_ibs"),
    "gate_promote_min_trades": 30,   # live closed trades before promotion is considered
    "gate_demote_min_trades": 30,    # ...and before a live strategy can be demoted
    "gate_trailing": 50,             # recent live trades used to judge a live strategy
    "gate_tolerance": 0.5,           # live avg R must stay above this x the tested edge
    "gate_alpha": 0.05,              # one-sided bootstrap on live trades
    "gate_bootstrap": 2000,
    # Recorded test rows in research/results*.csv. Used only to report how
    # strict a backtest search would have to be; see gate().
    "hypotheses_tested": 1361,          # +63 in round 10, +9 in round 11, +1 re-test on 09:30 candles,
                                        # +9 round 12, +7 round 13, +6 round 14, +1 round 15, +48 round 16, +90 round 17, +5 round 18, +9 round 20,
                                        # +8 round 21, +2 round 22, +7 round 23, +3 round 24, +4 round 25, +5 round 26, +6 round 27, +4 round 28

    # Slack pushes nothing for a webhook message that mentions nobody: most
    # people's per-channel setting is "mentions and keywords only". Set the
    # SLACK_MENTION secret overrides this with "<!here>", a user group such as
    # "<!subteam^S0123|@traders>", or "" for no mention at all. It is prefixed
    # to the trading alerts - setups, entries, take-profits, stops - and to a
    # manual test run, which exists to prove delivery, but never to the weekly
    # scorecard or the nursery gate, so the routine posts stay quiet.
    "slack_mention": "<!channel>",
    # Which events ping everyone. Not "important" ones - the ones where you
    # have to go and touch your platform. A fill or a stop-out needs no
    # action (the broker already did it); a take-profit 1 does, because you
    # close half and move the stop, and an inside-day entry does, because the
    # other side of the pair has to be deleted by hand.
    "mention_events": ["signal", "ib_signal", "h4_signal", "entry", "h4_entry", "ib_entry", "partial", "ib_be",
                       "ib_profit", "ib_close"],
    # Breakout trades held to the daily close: tell members each time the trade
    # reaches another whole R of open profit (1R, 2R, ...), so they can take it
    # or let it run. Information only: the tested rule and the track record
    # still hold to the close.
    "ib_profit_step_r": 1.0,

    "fail_alert_after": 3,
    # The verify step (a minute after each run) flags a run that started later
    # than this many minutes after the hour.
    "verify_late_minutes": 15,
    # GitHub's scheduler often runs hours late or skips runs, so every missed
    # hour is replayed (up to 2 days) and alerts more than 2 hours old say so.
    "max_catchup_bars": 48,
    # A new setup found more than this many hours after its candle closed is
    # not posted: by then the entry may already have run, and acting on it is
    # guesswork. Its trade is still journalled, and its follow-up alerts are
    # dropped too, so nothing refers to a setup you never saw. Alerts for a
    # trade you were told about still post, marked late, because you may be in it.
    "max_setup_age_hours": 1.0,
    "late_alert_hours": 2,

    # Other markets (research round 10). Each runs the same live code with these
    # overrides and its own saved state. Of 21 markets x 3 strategies, only the
    # trend rules on Bitcoin passed, and only with signals taken in gold's
    # trading hours (weekend signals were weak); open trades are still tracked
    # through the weekend. Its nursery tier decides how it is alerted.
    # Nasdaq 100 noise-area momentum (research round 11: Zarattini, Aziz &
    # Barbon, SSRN 4824172), on QQQ's hourly candles from the 09:30 cash open.
    # A nursery candidate: each run replays the rules on the latest complete
    # sessions and journals the closed trades. It never alerts - it acts within
    # the hour, and the scheduler runs hours late - so it only builds the live
    # record the gate needs. 1R = the noise band's width at entry.
    "noise": {
        "enabled": True,
        "symbol": "QQQ", "strategy": "ndx_noise",
        "bars": 400,                 # ~57 sessions; the band needs 14
        "look": 14,
        "cost_bps": 1.0,
    },
    # US stock-index IBS reversion (research rounds 12 and 15). It passed on the S&P 500, Nasdaq 100 and Dow, held on the
    # Russell 2000, and failed outside the US. Each run fetches the daily
    # candles of one ETF in turn (one API call, inside the free plan's
    # per-minute limit), replays the rule and journals closed trades. Daily,
    # so each ETF being checked every few hours is plenty. Its nursery tier
    # decides whether it alerts (shadow: paper alerts, never a size).
    "ibs": {
        "enabled": True,
        "symbols": ["SPY", "QQQ", "DIA", "IWM"], "strategy": "us_ibs",
        "bars": 260,                 # the band needs 25 sessions, the 200-day variant 200
        "cost_bps": 1.0,
    },

    "markets": {
        "btc": {
            "symbol": "BTC/USD",
            "name": "BTC/USD", "ticker": "BTCUSD",
            "cfg": {
                "trend_strategy": "btc_trend",
                "pip": 1.0,
                "all_hours": True,            # keep weekend candles: open trades are tracked through them
                "signal_hours_only": True,    # ...but new setups only in gold's trading hours
                "entry_buffer": 7.5,          # gold's $0.30 scaled by the H1 ATR ratio (~25x, last 12 months)
                "cost_per_trade": 30.0,       # ~5 basis points at $64k
                "inside_day": False,          # failed the realistic test on Bitcoin
                "h4_trigger": False,          # failed on Bitcoin (p=0.012)
                "ledger": False,
                "track_record": "BTC/USD, tested 2017-2026 (rules never tuned on it): 375 trades, "
                                "+0.18R per trade after costs",
            },
        },
        # Research round 16: of 16 more markets x 3 strategies, only the
        # inside-day breakout on Ether passed, and it held on 24/7 data with
        # signals from weekday inside days only (327 trades, +0.23R, p=0.0001).
        # Its nursery tier decides how it is alerted. Trend and 4-hour setups off.
        "eth": {
            "symbol": "ETH/USD",
            "name": "ETH/USD", "ticker": "ETHUSD",
            "cfg": {
                "trend": False,
                "trend_strategy": "eth_trend",
                "pip": 0.1,
                "all_hours": True,            # 24/7: open trades are tracked through the weekend
                "inside_day": True,
                "ib_strategy": "eth_inside_day",
                "ib_weekday_signals": True,   # inside days ending at a weekend are skipped, as tested
                "ib_breakeven_r": 1.0,        # round 51: stop to entry once +1R is touched (p = 0.042)
                "cost_per_trade": 1.4,        # ~8 basis points at $1,800
                "h4_trigger": False,
                "ledger": False,
                "track_record": "ETH/USD, tested 2017-2026 (rules never tuned on it): 327 trades, "
                                "+0.23R per trade after costs",
                "inside_day_track_record": "ETH/USD, tested 2017-2026 (rules never tuned on it): 327 trades, "
                                           "50% winners, +0.23R per trade after costs",
            },
        },
    },
}

NY = ZoneInfo("America/New_York")
UK = ZoneInfo("Europe/London")
UTC = timezone.utc
EPS = 1e-9
H1 = timedelta(hours=1)
EXTRAS = ["session", "adx", "h4", "atr_band"]


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------
def _get_json(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "xau-signals"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def td_time_series(api_key, symbol, n, end_date=None, interval="1h"):
    params = {"symbol": symbol, "interval": interval, "outputsize": n,
              "timezone": "UTC", "order": "ASC", "apikey": api_key}
    if end_date:
        params["end_date"] = end_date.strftime("%Y-%m-%d %H:%M:%S")
    data = _get_json("https://api.twelvedata.com/time_series?" + urllib.parse.urlencode(params))
    if data.get("status") != "ok":
        raise RuntimeError(f"Twelve Data error: {data.get('code')} {data.get('message')}")
    bars = []
    for v in data["values"]:
        t = datetime.strptime(v["datetime"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
        bars.append({"t": t, "o": float(v["open"]), "h": float(v["high"]),
                     "l": float(v["low"]), "c": float(v["close"])})
    bars.sort(key=lambda b: b["t"])
    return bars


def fetch_h1(api_key, symbol, n):
    return td_time_series(api_key, symbol, n)


def fetch_h1_history(api_key, symbol, pages):
    allbars, end = {}, None
    for p in range(pages):
        if p:
            time.sleep(9)  # free plan: 8 requests per minute
        try:
            bars = td_time_series(api_key, symbol, 5000, end)
        except RuntimeError as e:
            if p == 0:
                raise
            print(f"History page {p + 1} stopped: {e}", file=sys.stderr)
            break
        if not bars:
            break
        for b in bars:
            allbars[b["t"]] = b
        end = bars[0]["t"] - H1
    return [allbars[k] for k in sorted(allbars)]


def load_history(cfg):
    """Every history file named in CONFIG, merged and de-duplicated by bar
    time, so the backtest and the ledger backfill both see 2008-2026."""
    merged = {}
    for p in [cfg["history_csv"]] + list(cfg.get("history_extra_csv") or []):
        if os.path.exists(p):
            for b in load_history_csv(p):
                merged[b["t"]] = b
    if not merged:
        raise RuntimeError(f"{cfg['history_csv']} not found: "
                           "run the 'Fetch gold history' workflow first")
    return [merged[k] for k in sorted(merged)]


def load_history_csv(path):
    """10-year H1 file written by the 'Fetch gold history' workflow."""
    import csv
    bars = []
    with open(path) as f:
        for r in csv.DictReader(f):
            t = datetime.strptime(r["time_utc"], "%Y-%m-%d %H:%M").replace(tzinfo=UTC)
            o, h, l, c = float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])
            if h - l <= 0 and o == c:
                continue
            bars.append({"t": t, "o": o, "h": h, "l": l, "c": c})
    return bars


def fetch_usd_rate(api_key, ccy):
    """USD per 1 unit of ccy."""
    if ccy == "USD":
        return 1.0
    data = _get_json("https://api.twelvedata.com/exchange_rate?" +
                     urllib.parse.urlencode({"symbol": f"{ccy}/USD", "apikey": api_key}))
    return float(data["rate"])


def fetch_news():
    """High-impact USD events this week as [(utc datetime, title)], or None."""
    try:
        data = _get_json("https://nfs.faireconomy.media/ff_calendar_thisweek.json", timeout=15)
    except Exception as e:  # noqa: BLE001 - news is optional
        print(f"News feed unavailable: {e}", file=sys.stderr)
        return None
    out = []
    for ev in data:
        if ev.get("country") == "USD" and ev.get("impact") == "High":
            try:
                t = datetime.fromisoformat(ev["date"]).astimezone(UTC)
            except (KeyError, ValueError):
                continue
            out.append((t, ev.get("title", "US event")))
    return out


def market_open(t):
    """Gold trades Sun 18:00 to Fri 17:00 New York time. Some free feeds still
    print flat candles over the weekend; those would distort Heikin Ashi."""
    ny = t.astimezone(NY)
    wd, h = ny.weekday(), ny.hour  # Mon=0 ... Sun=6
    if wd == 5 or (wd == 4 and h >= 17) or (wd == 6 and h < 18):
        return False
    return True


def closed_h1(bars, now):
    """Drop the still-forming candle and any weekend candles."""
    return [b for b in bars if b["t"] + H1 <= now and market_open(b["t"])]


# --------------------------------------------------------------------------
# Candle grouping (OANDA-style: days and H4 blocks roll at 17:00 New York)
# --------------------------------------------------------------------------
def trading_day(t):
    return (t.astimezone(NY) + timedelta(hours=7)).date()


def day_end(k):
    return datetime(k.year, k.month, k.day, 17, tzinfo=NY).astimezone(UTC)


def h4_key(t):
    s = t.astimezone(NY) + timedelta(hours=7)
    return (s.date(), s.hour // 4)


def h4_end(key):
    d, blk = key
    naive = datetime(d.year, d.month, d.day) + timedelta(hours=blk * 4 - 7 + 4)
    return naive.replace(tzinfo=NY).astimezone(UTC)


def aggregate(h1, keyfn, endfn):
    out, cur = [], None
    for b in h1:
        k = keyfn(b["t"])
        if cur is None or cur["k"] != k:
            cur = {"k": k, "end": endfn(k), "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"]}
            out.append(cur)
        else:
            cur["h"] = max(cur["h"], b["h"])
            cur["l"] = min(cur["l"], b["l"])
            cur["c"] = b["c"]
    return out


# --------------------------------------------------------------------------
# Indicators
# --------------------------------------------------------------------------
def ichimoku_cloud_dir(bars):
    """+1 close above the Ichimoku cloud, -1 below, 0 inside (9/26/52, cloud
    shifted 26 bars forward, as on TradingView). Uses closed bars only."""
    n = len(bars)
    out = [0] * n

    def mid(i, p):
        if i < p - 1:
            return None
        seg = bars[i - p + 1:i + 1]
        return (max(b["h"] for b in seg) + min(b["l"] for b in seg)) / 2

    span_a, span_b = [None] * n, [None] * n
    for i in range(n):
        t, k = mid(i, 9), mid(i, 26)
        span_a[i] = (t + k) / 2 if t is not None and k is not None else None
        span_b[i] = mid(i, 52)
    for i in range(25, n):
        a, b = span_a[i - 25], span_b[i - 25]
        if a is None or b is None:
            continue
        c = bars[i]["c"]
        out[i] = 1 if c > max(a, b) else -1 if c < min(a, b) else 0
    return out


def heikin_ashi(bars):
    ha = []
    for i, b in enumerate(bars):
        c = (b["o"] + b["h"] + b["l"] + b["c"]) / 4.0
        o = (b["o"] + b["c"]) / 2.0 if i == 0 else (ha[-1]["o"] + ha[-1]["c"]) / 2.0
        ha.append({"o": o, "c": c, "h": max(b["h"], o, c), "l": min(b["l"], o, c)})
    return ha


def ema_last(values, period):
    if len(values) < period:
        return None
    e = sum(values[:period]) / period
    k = 2.0 / (period + 1)
    for v in values[period:]:
        e = v * k + e * (1 - k)
    return e


def true_ranges(bars):
    tr = [bars[0]["h"] - bars[0]["l"]] if bars else []
    for i in range(1, len(bars)):
        h, l, pc = bars[i]["h"], bars[i]["l"], bars[i - 1]["c"]
        tr.append(max(h - l, abs(h - pc), abs(l - pc)))
    return tr


def atr_series(bars, p):
    tr = true_ranges(bars)
    out, s = [None] * len(bars), 0.0
    for i, v in enumerate(tr):
        s += v
        if i >= p:
            s -= tr[i - p]
        if i >= p:
            out[i] = s / p
    return out


def atr_last(bars, p):
    if len(bars) <= p:
        return None
    return sum(true_ranges(bars)[-p:]) / p


def adx_series(bars, p):
    n = len(bars)
    out = [None] * n
    if n < 2 * p + 2:
        return out
    tr, pdm, mdm = [0.0] * n, [0.0] * n, [0.0] * n
    for i in range(1, n):
        up = bars[i]["h"] - bars[i - 1]["h"]
        dn = bars[i - 1]["l"] - bars[i]["l"]
        pdm[i] = up if up > dn and up > 0 else 0.0
        mdm[i] = dn if dn > up and dn > 0 else 0.0
        h, l, pc = bars[i]["h"], bars[i]["l"], bars[i - 1]["c"]
        tr[i] = max(h - l, abs(h - pc), abs(l - pc))
    a, pp, mm = sum(tr[1:p + 1]), sum(pdm[1:p + 1]), sum(mdm[1:p + 1])
    dxs, adx = [], None
    for i in range(p, n):
        if i > p:
            a = a - a / p + tr[i]
            pp = pp - pp / p + pdm[i]
            mm = mm - mm / p + mdm[i]
        pdi = 100 * pp / a if a else 0.0
        mdi = 100 * mm / a if a else 0.0
        dx = 100 * abs(pdi - mdi) / (pdi + mdi) if pdi + mdi else 0.0
        dxs.append(dx)
        if len(dxs) == p:
            adx = sum(dxs) / p
        elif len(dxs) > p:
            adx = (adx * (p - 1) + dx) / p
        if adx is not None:
            out[i] = adx
    return out


def bull(x):
    return x["c"] > x["o"]


def bear(x):
    return x["c"] < x["o"]


def no_lower_wick(x, tol):
    return min(x["o"], x["c"]) - x["l"] <= tol + EPS


def no_upper_wick(x, tol):
    return x["h"] - max(x["o"], x["c"]) <= tol + EPS


# --------------------------------------------------------------------------
# Daily context
# --------------------------------------------------------------------------
def daily_trend(daily, cfg):
    mode = cfg["daily_trend_mode"]
    if mode == "off" or not daily:
        return 0
    last = heikin_ashi(daily)[-1]
    ha_dir = 1 if bull(last) else (-1 if bear(last) else 0)
    if mode == "ha":
        return ha_dir
    e = ema_last([d["c"] for d in daily], cfg["daily_ema"])
    c = daily[-1]["c"]
    if e is None:
        return 0
    if ha_dir == 1 and c > e:
        return 1
    if ha_dir == -1 and c < e:
        return -1
    return 0


def build_levels(daily, price, cfg):
    closes = [d["c"] for d in daily[-cfg["sr_lookback_days"]:]]
    k = cfg["sr_pivot_strength"]
    a = atr_last(daily, cfg["atr_period"])
    if a is None or len(closes) < 2 * k + 5:
        return []
    cand = []
    for i in range(k, len(closes) - k):
        win = closes[i - k:i] + closes[i + 1:i + k + 1]
        if all(closes[i] > x for x in win) or all(closes[i] < x for x in win):
            cand.append(closes[i])
    if not cand:
        return []
    cand.sort()
    merged, cluster = [], [cand[0]]
    for x in cand[1:]:
        if x - cluster[-1] <= cfg["sr_merge_atr"] * a:
            cluster.append(x)
        else:
            merged.append(sum(cluster) / len(cluster))
            cluster = [x]
    merged.append(sum(cluster) / len(cluster))
    merged.sort(key=lambda L: abs(L - price))
    return sorted(merged[:cfg["sr_max_levels"]])


def nearest_above(levels, p):
    return next((L for L in levels if L > p), None)


def nearest_below(levels, p):
    return next((L for L in reversed(levels) if L < p), None)


# --------------------------------------------------------------------------
# Features: everything the rules need, computed once, no look-ahead
# --------------------------------------------------------------------------
# --------------------------------------------------------------------------
# Loss anatomy: what the lab learned about this bot's losing trades
# --------------------------------------------------------------------------
_ANATOMY = {}


def anatomy_model(cfg):
    path = cfg.get("anatomy_model")
    if path not in _ANATOMY:
        try:
            with open(path) as f:
                _ANATOMY[path] = json.load(f)
        except (OSError, ValueError, TypeError):
            _ANATOMY[path] = None
    return _ANATOMY[path]


def _ema_pair(values, fast, slow):
    a, b = ema_last(values, fast), ema_last(values, slow)
    return None if a is None or b is None else (1 if a > b else (-1 if a < b else 0))


def anatomy_flags(F, i):
    """Warning signs known at the close of H1 bar i (same definitions as the lab's taxonomy).

    tf_conflict (lab mistake T2): the H1 trend (EMA20 vs EMA50), the 4H trend (EMA20 vs EMA50)
    and the daily trend (EMA50 now vs 10 days ago) do not all point the same way.
    """
    h1c = [b["c"] for b in F.h1[max(0, i - 600):i + 1]]
    k4 = F.h4_idx[i]
    h4c = [x["c"] for x in F.h4[max(0, k4 - 300):k4 + 1]] if k4 >= 0 else []
    kd = F.d_idx[i]
    dc = [x["c"] for x in F.daily[max(0, kd - 400):kd + 1]] if kd >= 0 else []
    h1t, h4t = _ema_pair(h1c, 20, 50), _ema_pair(h4c, 20, 50)
    e_now, e_then = ema_last(dc, 50), ema_last(dc[:-10], 50)
    dt = None if e_now is None or e_then is None else (1 if e_now > e_then else (-1 if e_now < e_then else 0))
    if None in (h1t, h4t, dt):
        return None
    return {"tf_conflict": not (h1t == h4t == dt and h1t != 0), "h1": h1t, "h4": h4t, "d1": dt,
            "h4_structure": _h4_structure(F, k4) if k4 >= 0 else 0}


def _h4_structure(F, k4, left=5, right=5):
    """4-hour swing structure known at 4H candle k4: +1 higher highs and lows, -1 lower, 0 mixed (lab definition)."""
    bars = F.h4[max(0, k4 - 400):k4 + 1]
    n = len(bars)
    highs, lows = [], []
    for p in range(left, n - right):
        w = bars[p - left:p + right + 1]
        if bars[p]["h"] >= max(b["h"] for b in w):
            highs.append(bars[p]["h"])
        if bars[p]["l"] <= min(b["l"] for b in w):
            lows.append(bars[p]["l"])
    if len(highs) < 2 or len(lows) < 2:
        return 0
    if highs[-1] > highs[-2] and lows[-1] > lows[-2]:
        return 1
    if highs[-1] < highs[-2] and lows[-1] < lows[-2]:
        return -1
    return 0


def anatomy_note(idea, cfg):
    """One line for the setup alert: the warning signs present and what they have meant historically."""
    a, model = idea.get("anatomy"), anatomy_model(cfg)
    if not a or not model or cfg.get("market_name"):   # the statistics are for gold only
        return None
    s = (model.get("strategies") or {}).get(idea.get("strategy", "trend")) or {}
    d = idea.get("dir")
    signs = []
    if a.get("tf_conflict"):
        fl, cl = s.get("flagged") or {}, s.get("clean") or {}
        signs.append(f"hourly, 4-hour and daily trends disagree ({fl.get('avg_r', 0):+.2f}R on average since 2008, "
                     f"vs {cl.get('avg_r', 0):+.2f}R when they agree)")
    t8 = s.get("h4_structure_against") or {}
    if d and a.get("h4_structure") == -d and t8.get("flagged"):
        signs.append(f"4-hour swing structure points the other way ({t8['flagged'].get('avg_r', 0):+.2f}R on average, "
                     f"vs {t8['clean'].get('avg_r', 0):+.2f}R otherwise)")
    if not signs:
        clean = s.get("clean") or {}
        return (f"-# Anatomy check: no warning signs. Since 2008 this setup made "
                f"{clean.get('avg_r', 0):+.2f}R on average when the timeframes agreed ({clean.get('n', 0)} trades).")
    return ("-# Anatomy check: " + "; ".join(signs) + ". Still a valid setup; size it with that in mind.")


def anatomy_progress(F, i, idea, cfg):
    """'Is it working?' note 3 H1 bars after the fill (fill bar + 2), or None."""
    model = anatomy_model(cfg)
    if not model or not idea or not idea.get("triggered") or not idea.get("entry_time"):
        return None
    fill_close = datetime.fromisoformat(idea["entry_time"])
    due = fill_close + 2 * H1                     # fill bar + 2 bars; fires once, on the first bar at/after it
    if F.close_time(i) < due or (i > 0 and F.close_time(i - 1) >= due):
        return None
    d, e0 = idea["dir"], idea["entry"]
    risk = idea.get("risk") or abs(idea["entry"] - idea["stop"])
    bars = [b for b in F.h1[max(0, i - 6):i + 1] if b["t"] + H1 >= fill_close]
    best = max((b["h"] - e0) if d == 1 else (e0 - b["l"]) for b in bars) / risk
    s = (model.get("strategies") or {}).get(idea.get("strategy", "trend")) or {}
    row = next((x for x in s.get("by_mfe3h", []) if x["lo"] < best <= x["hi"]), None)
    if not row:
        return None
    return (f"## Gold · {side_word(d)} · 3 hours in\nBest so far: *{best:+.2f}R*. Trades at this stage have won "
            f"{row['win']:.0%} of the time since 2008 (average {row['avg_r']:+.2f}R, {row['n']} trades).\n"
            "-# Don't cut it early: the lab found that closing slow starters loses more than it saves.")


class Features:
    def __init__(self, h1, cfg):
        self.h1, self.cfg = h1, cfg
        n = len(h1)
        self.ha = heikin_ashi(h1)
        self.hatr = atr_series(h1, cfg["atr_period"])
        self.adx = adx_series(h1, cfg["adx_period"])
        self.daily = aggregate(h1, trading_day, day_end)
        self.h4 = aggregate(h1, h4_key, h4_end)
        self.h4_ha = heikin_ashi(self.h4)
        self.h4_cloud = ichimoku_cloud_dir(self.h4)
        self.d_idx, self.h4_idx = [-1] * n, [-1] * n
        dj = hj = -1
        for i, b in enumerate(h1):
            close = b["t"] + H1
            while dj + 1 < len(self.daily) and self.daily[dj + 1]["end"] <= close:
                dj += 1
            while hj + 1 < len(self.h4) and self.h4[hj + 1]["end"] <= close:
                hj += 1
            self.d_idx[i], self.h4_idx[i] = dj, hj
        w = cfg["atr_pct_window"]
        self.atr_pct = [None] * n
        for i in range(n):
            x = self.hatr[i]
            if x is None:
                continue
            win = [v for v in self.hatr[max(0, i - w + 1):i + 1] if v is not None]
            if len(win) >= 50:
                self.atr_pct[i] = 100.0 * sum(1 for v in win if v <= x) / len(win)
        self._dctx = {}

    def close_time(self, i):
        return self.h1[i]["t"] + H1

    def daily_ctx(self, i):
        k = self.d_idx[i]
        if k < 0:
            return None
        if k not in self._dctx:
            sub = self.daily[:k + 1]
            self._dctx[k] = {
                "k": k,
                "trend": daily_trend(sub, self.cfg),
                "levels": build_levels(sub, sub[-1]["c"], self.cfg),
                "datr": atr_last(sub, self.cfg["atr_period"]),
                "ha": heikin_ashi(sub)[-1],
                "ema": ema_last([b["c"] for b in sub], self.cfg["daily_ema"]),
            }
        return self._dctx[k]

    def warm(self, i):
        """Enough history for every rule at bar i."""
        return (self.d_idx[i] >= max(60, self.cfg["daily_ema"] + 5) and self.adx[i] is not None
                and self.atr_pct[i] is not None and self.h4_idx[i] >= 1 and i >= 30)


# --------------------------------------------------------------------------
# Setup evaluation
# --------------------------------------------------------------------------
def news_near(news, t, window_min):
    """Closest high-impact event within the window, or None."""
    if not news:
        return None
    best = None
    for et, title in news:
        mins = (et - t).total_seconds() / 60
        if -window_min <= mins <= window_min * 2 and (best is None or abs(mins) < abs(best[2])):
            best = (et, title, mins)
    return best


def evaluate(F, i, d, cfg, news=None):
    """Return a setup dict if closed H1 bar i passes the checklist for direction d."""
    if cfg.get("signal_hours_only") and not market_open(F.h1[i]["t"]):
        return None
    tol = cfg["wick_tolerance"]
    ha, h1 = F.ha, F.h1
    x = ha[i]
    if d == 1 and not (bull(x) and no_lower_wick(x, tol)):
        return None
    if d == -1 and not (bear(x) and no_upper_wick(x, tol)):
        return None

    flip, earlier, since = False, False, 0
    for j in range(i - 1, max(-1, i - 1 - cfg["max_bars_since_flip"]), -1):
        y = ha[j]
        if (d == 1 and bear(y)) or (d == -1 and bull(y)):
            flip, since = True, i - j
            break
        if (d == 1 and bull(y) and no_lower_wick(y, tol)) or (d == -1 and bear(y) and no_upper_wick(y, tol)):
            earlier = True
    if not flip or (cfg["first_no_wick_only"] and earlier):
        return None

    b1 = abs(x["c"] - x["o"])
    b2 = abs(ha[i - 1]["c"] - ha[i - 1]["o"])
    if b1 < b2 * cfg["min_body_growth"]:
        return None

    dc = F.daily_ctx(i)
    if dc is None:
        return None
    if cfg["daily_trend_mode"] != "off" and dc["trend"] != d:
        return None

    close1 = h1[i]["c"]
    prev = [b["c"] for b in h1[max(0, i - cfg["breakout_bars"]):i]]
    broken = None
    if prev:
        lo, hi = min(prev), max(prev)
        for L in dc["levels"]:
            if d == 1 and lo < L < close1:
                broken = L if broken is None else max(broken, L)
            if d == -1 and close1 < L < hi:
                broken = L if broken is None else min(broken, L)
    if cfg["require_breakout"] and broken is None:
        return None

    nxt = nearest_above(dc["levels"], close1) if d == 1 else nearest_below(dc["levels"], close1)
    room = abs(nxt - close1) if nxt is not None else None
    if cfg["require_room"] and nxt is not None and dc["datr"] and room < cfg["min_room_atr"] * dc["datr"]:
        return None

    # levels
    b = h1[i]
    swing = h1[max(0, i - cfg["stop_swing_bars"] + 1):i + 1]
    hatr = F.hatr[i] or 0
    if d == 1:
        entry = b["h"] + cfg["entry_buffer"]
        stop = min(s["l"] for s in swing) - cfg["stop_buffer_atr"] * hatr
    else:
        entry = b["l"] - cfg["entry_buffer"]
        stop = max(s["h"] for s in swing) + cfg["stop_buffer_atr"] * hatr
    risk = abs(entry - stop)
    if risk <= 0:
        return None
    target = nearest_above(dc["levels"], entry) if d == 1 else nearest_below(dc["levels"], entry)

    # quality checks
    t_close = F.close_time(i)
    checks = {}
    hr = t_close.astimezone(UK).hour
    s_ok = cfg["session_start_uk"] <= hr < cfg["session_end_uk"]
    checks["session"] = (s_ok, "London / New York hours" if s_ok else "Outside London / New York hours (quiet Asia session)")
    a = F.adx[i]
    a_ok = a is not None and a >= cfg["adx_min"]
    checks["adx"] = (a_ok, f"Trend strength ADX {a:.0f}: {'trending' if a_ok else 'weak / ranging'}" if a is not None else "ADX not available")
    hk = F.h4_idx[i]
    h4c = F.h4_ha[hk] if hk >= 0 else None
    h4_ok = h4c is not None and (bull(h4c) if d == 1 else bear(h4c))
    col = "green" if h4c is not None and bull(h4c) else "red"
    checks["h4"] = (h4_ok, f"4-hour candles {'agree' if h4_ok else 'disagree'} ({col})")
    cl = F.h4_cloud[hk] if hk >= 0 else 0
    cl_ok = cl == d
    where = "above" if cl == 1 else "below" if cl == -1 else "inside"
    checks["h4_cloud"] = (cl_ok, f"4-hour price is {where} the Ichimoku cloud")
    pct = F.atr_pct[i]
    if pct is None:
        checks["atr_band"] = (False, "Volatility unknown")
    elif pct < cfg["atr_pct_low"]:
        checks["atr_band"] = (False, "Very quiet market (low volatility)")
    elif pct > cfg["atr_pct_high"]:
        checks["atr_band"] = (False, "Unusually volatile market")
    else:
        checks["atr_band"] = (True, "Normal volatility")
    sw_ok = hatr == 0 or risk <= cfg["max_stop_atr"] * hatr
    checks["stop_width"] = (sw_ok, "Stop size normal" if sw_ok else f"Wide stop ({risk / hatr:.1f}x hourly ATR)")
    if news is not None:
        nn = news_near(news, t_close, cfg["news_window_min"])
        if nn:
            et, title, mins = nn
            when = f"in {mins:.0f} min" if mins >= 0 else f"{-mins:.0f} min ago"
            checks["news"] = (False, f"US {title} at <!date^{int(et.timestamp())}^{{time}}|{et.astimezone(UK):%H:%M} UK> ({when}): spreads may jump")
        else:
            checks["news"] = (True, f"No major US news within {cfg['news_window_min']} min")

    for name, required in cfg["filters"].items():
        if required and name in checks and not checks[name][0]:
            return None

    score = sum(1 for n in EXTRAS if checks[n][0])
    grade = "A" if score == 4 else ("B" if score >= 2 else "C")

    return {
        "dir": d, "i": i, "t_close": t_close, "close": close1,
        "entry": entry, "stop": stop, "risk": risk, "target": target,
        "broken": broken, "next": nxt, "room": room, "since": since,
        "body_ratio": b1 / b2 if b2 > 0 else 0.0, "checks": checks,
        "score": score, "grade": grade, "trend": dc["trend"],
    }


# --------------------------------------------------------------------------
# State machine (shared by live and backtest)
# --------------------------------------------------------------------------
def _close_r(idea, price, cost):
    """R for the whole position if the remainder closes at `price`."""
    d, risk = idea["dir"], idea["risk"]
    done = idea.get("done", 0.0)
    return idea.get("booked", 0.0) + (1 - done) * (price - idea["entry"]) * d / risk - cost / risk


def step(F, i, st, cfg, news=None):
    """Advance one closed H1 bar. Returns a list of event dicts.

    Mirrors research/lab.py exactly: on the fill bar only the stop is checked;
    afterwards stop first, then the partial, then the final target (or the
    opposite-colour HA exit in "ha" mode).
    """
    ev = []
    if cfg.get("trend") is False:    # a market that runs only its other setups (e.g. Ether)
        return ev
    b, x = F.h1[i], F.ha[i]
    t_close = F.close_time(i)
    idea = st.get("idea")
    cost = cfg["cost_per_trade"]
    targets = cfg["exit_mode"] == "targets"
    closed = False

    def hit(level, d, side):  # side "favour" = price moved our way to level
        if side == "favour":
            return b["h"] >= level if d == 1 else b["l"] <= level
        return b["l"] <= level if d == 1 else b["h"] >= level

    if idea:
        d = idea["dir"]
        if not idea["triggered"]:
            idea["age"] = idea.get("age", 0) + 1
            if hit(idea["entry"], d, "favour"):
                idea["triggered"] = True
                idea["entry_time"] = t_close.isoformat()
                ev.append({"type": "entry", "idea": dict(idea), "t": t_close})
                if hit(idea["stop"], d, "against"):
                    ev.append({"type": "stop", "idea": dict(idea), "t": t_close,
                               "r": _close_r(idea, idea["stop"], cost), "price": idea["stop"]})
                    st["idea"] = idea = None
            elif (d == 1 and bear(x)) or (d == -1 and bull(x)):
                ev.append({"type": "cancel", "idea": dict(idea), "t": t_close, "why": "flip"})
                st["idea"] = idea = None
            elif idea["age"] >= cfg["entry_expiry_bars"]:
                ev.append({"type": "cancel", "idea": dict(idea), "t": t_close, "why": "expired"})
                st["idea"] = idea = None
        else:
            if hit(idea["stop"], d, "against"):
                ev.append({"type": "stop", "idea": dict(idea), "t": t_close,
                           "r": _close_r(idea, idea["stop"], cost), "price": idea["stop"]})
                st["idea"] = idea = None
                closed = True
            elif targets:
                if cfg["partial_r"] and not idea.get("done") and hit(idea["partial"], d, "favour"):
                    idea["done"] = cfg["partial_frac"]
                    idea["booked"] = cfg["partial_frac"] * cfg["partial_r"]
                    idea["stop"] = idea["entry"]
                    ev.append({"type": "partial", "idea": dict(idea), "t": t_close})
                if hit(idea["target"], d, "favour"):
                    ev.append({"type": "target", "idea": dict(idea), "t": t_close,
                               "r": _close_r(idea, idea["target"], cost), "price": idea["target"]})
                    st["idea"] = idea = None
                    closed = True
            else:
                if cfg["breakeven_at_r"] and not idea.get("be"):
                    lvl = idea["entry"] + d * cfg["breakeven_at_r"] * idea["risk"]
                    if hit(lvl, d, "favour"):
                        idea["stop"], idea["be"] = idea["entry"], True
                        ev.append({"type": "breakeven", "idea": dict(idea), "t": t_close})
                if (d == 1 and bear(x)) or (d == -1 and bull(x)):
                    ev.append({"type": "exit", "idea": dict(idea), "t": t_close,
                               "r": _close_r(idea, b["c"], cost), "price": b["c"]})
                    st["idea"] = idea = None
                    closed = True

    # new signal: only when flat (a pending order may be replaced)
    if not closed and not (idea and idea["triggered"]):
        for d in (1, -1):
            s = evaluate(F, i, d, cfg, news)
            if s:
                replaced = dict(idea) if idea else None
                risk = s["risk"]
                st["idea"] = idea = {
                    "dir": d, "entry": round(s["entry"], 2), "stop": round(s["stop"], 2),
                    "risk": round(risk, 4), "triggered": False, "age": 0,
                    "partial": round(s["entry"] + d * cfg["partial_r"] * risk, 2) if cfg["partial_r"] else None,
                    "target": round(s["entry"] + d * cfg["target_r"] * risk, 2) if cfg["target_r"] else None,
                    "sig_time": s["t_close"].isoformat(),
                    "session": s["checks"]["session"][0], "grade": s["grade"],
                    "strategy": cfg.get("trend_strategy", "trend"),
                }
                ev.append({"type": "signal", "setup": s, "idea": dict(idea), "t": t_close,
                           "replaced": replaced})
                break
    return ev


def daily_hold(F, k, idea, cfg):
    if cfg["exit_mode"] != "ha":
        return None
    if not (cfg["alert_daily_hold"] and idea and idea.get("triggered") and k >= 0):
        return None
    x = heikin_ashi(F.daily[:k + 1])[-1]
    tol = cfg["wick_tolerance"]
    if (idea["dir"] == 1 and bull(x) and no_lower_wick(x, tol)) or \
       (idea["dir"] == -1 and bear(x) and no_upper_wick(x, tol)):
        return {"type": "hold", "idea": dict(idea)}
    return None


# --------------------------------------------------------------------------
# Second setup: inside-day breakout (research/round5_standalone.py)
# --------------------------------------------------------------------------
def is_inside_day(daily, k):
    return k >= 1 and daily[k]["h"] < daily[k - 1]["h"] and daily[k]["l"] > daily[k - 1]["l"]


def ib_step(F, i, st, cfg):
    """Advance the inside-day setup by one closed H1 bar (kept in st["ib"]).

    Matches the research rules: the order is live for the next daily candle
    only; the first side traded fills (at the open if price gaps through); the
    stop is the other side; if one H1 candle touches both sides the stop is
    assumed; whatever is open is closed at that day's close. With
    cfg["ib_breakeven_r"] (Ether, research round 51) the stop moves to the entry
    once a candle after the fill has reached that many R, from the next candle.
    cfg["ib_profit_step_r"] adds an "ib_profit" note each time the open profit
    reaches another multiple of that many R; it changes no trade.
    """
    ev = []
    if not cfg.get("inside_day"):
        return ev
    b, t_close, cost = F.h1[i], F.close_time(i), cfg["cost_per_trade"]
    k = F.d_idx[i]
    new_day = i > 0 and k >= 0 and k != F.d_idx[i - 1]
    if new_day and F.daily[k]["end"] <= b["t"]:
        # the day ended in a gap before this candle (early holiday close): settle it at its last price first
        ev += _ib_day_close(F, k, st, F.h1[i - 1]["c"], t_close, cost, cfg)
    ib = st.get("ib")
    if ib and not ib["triggered"]:
        up, dn = b["h"] >= ib["hi"], b["l"] <= ib["lo"]
        if up or dn:
            d = (1 if up else -1) if up != dn else (1 if b["o"] >= (ib["hi"] + ib["lo"]) / 2 else -1)
            entry = max(b["o"], ib["hi"]) if d == 1 else min(b["o"], ib["lo"])
            stop = ib["lo"] if d == 1 else ib["hi"]
            ib.update(triggered=True, dir=d, entry=round(entry, 2), stop=stop,
                      risk=round(abs(entry - stop), 4), entry_time=t_close.isoformat())
            ev.append({"type": "ib_entry", "idea": dict(ib), "t": t_close})
            if up and dn:
                ev.append({"type": "ib_stop", "idea": dict(ib), "t": t_close,
                           "r": _close_r(ib, stop, cost), "price": stop})
                st["ib"] = ib = None
    elif ib:
        d = ib["dir"]
        if (b["l"] <= ib["stop"]) if d == 1 else (b["h"] >= ib["stop"]):
            ev.append({"type": "ib_stop", "idea": dict(ib), "t": t_close,
                       "r": _close_r(ib, ib["stop"], cost), "price": ib["stop"]})
            st["ib"] = ib = None
        else:
            ev += ib_progress(ib, b, cfg, cost, t_close)

    if new_day and F.daily[k]["end"] > b["t"]:
        ev += _ib_day_close(F, k, st, b["c"], t_close, cost, cfg)  # this candle closed the day
    return ev


def ib_progress(ib, b, cfg, cost, t):
    """The breakeven move and the profit notes for an open inside-day trade
    after candle b (any length). Updates ib in place and returns the events:
    "ib_be" (level = the breakeven R) when the stop moves to entry, and
    "ib_profit" for a new whole step of open profit beyond what was noted."""
    ev = []
    if not ib.get("risk"):
        return ev
    d, be_r, step = ib["dir"], cfg.get("ib_breakeven_r"), cfg.get("ib_profit_step_r")
    fav = ((b["h"] - ib["entry"]) if d == 1 else (ib["entry"] - b["l"])) / ib["risk"]
    now_r = _close_r(ib, b["c"], cost)
    if be_r and not ib.get("be") and fav >= be_r:
        ib.update(stop=ib["entry"], be=True, noted_r=max(ib.get("noted_r", 0), be_r))
        ev.append({"type": "ib_be", "idea": dict(ib), "t": t, "level": be_r, "price": b["c"], "r": now_r})
    lvl = math.floor(fav / step + 1e-9) * step if step else 0
    if step and lvl >= step and lvl > ib.get("noted_r", 0):
        ib["noted_r"] = lvl
        ev.append({"type": "ib_profit", "idea": dict(ib), "t": t, "level": lvl, "price": b["c"], "r": now_r})
    return ev


def _ib_day_close(F, k, st, price, t, cost, cfg=None):
    """Daily candle k has closed: settle the open inside-day trade or cancel the
    unfilled orders, then look for a new inside day. cfg can rename the strategy
    (ib_strategy) and skip inside days that end at a weekend
    (ib_weekday_signals), as the round 16 Ether test did."""
    cfg = cfg or {}
    ev = []
    ib = st.get("ib")
    day_end_iso = F.daily[k]["end"].isoformat()
    if ib and ib["setup_day_end"] != day_end_iso:
        if ib["triggered"]:
            ev.append({"type": "ib_close", "idea": dict(ib), "t": t,
                       "r": _close_r(ib, price, cost), "price": price})
        else:
            ev.append({"type": "ib_cancel", "idea": dict(ib), "t": t})
        st["ib"] = None
    weekend = cfg.get("ib_weekday_signals") and F.daily[k]["end"].astimezone(UTC).weekday() >= 5
    if is_inside_day(F.daily, k) and not weekend:
        cur, prev = F.daily[k], F.daily[k - 1]
        past = [F.daily[j]["h"] - F.daily[j]["l"] for j in range(max(0, k - 14), k)]
        st["ib"] = {"strategy": cfg.get("ib_strategy", "inside_day"), "hi": round(cur["h"], 2), "lo": round(cur["l"], 2),
                    "range_atr": round((cur["h"] - cur["l"]) / (sum(past) / len(past)), 3) if len(past) == 14 else None,
                    "prev_hi": round(prev["h"], 2), "prev_lo": round(prev["l"], 2),
                    "triggered": False, "setup_day_end": day_end_iso, "sig_time": F.daily[k]["end"].isoformat()}
        ev.append({"type": "ib_signal", "idea": dict(st["ib"]), "t": t})
    return ev


# --------------------------------------------------------------------------
# Feature ledger
#
# Every hour the bot evaluates is written down: the features it computed, what
# it decided, and nothing about what happened next. Outcomes go to a separate
# file keyed by the signal time, so the join is always after the fact. That
# makes a new idea a query over stored rows instead of a fresh replay of raw
# candles, and the rows were written before the outcome was known.
#
# "source" says live or backfill. A backfilled row is reconstructed from the
# history file; a live row is what the bot actually saw at the time. Keep them
# apart when judging anything.
# --------------------------------------------------------------------------
LEDGER_COLS = [
    "t_close", "source", "state_before",
    "open", "high", "low", "close",
    "ha_dir", "ha_body", "body_ratio", "lower_wick", "upper_wick", "bars_since_flip",
    "trigger_dir", "d_trend", "d_ha_dir", "d_close_vs_ema_atr",
    "h4_ha_dir", "h4_cloud", "atr_h1", "atr_pct", "adx", "datr",
    "nearest_above", "nearest_below", "room_above_atr", "room_below_atr",
    "hour_uk", "dow", "in_session", "daily_close", "inside_day",
    "setup_dir", "grade", "score", "entry", "stop", "risk", "target", "events",
]

OUTCOME_COLS = ["sig_time", "entry_time", "exit_time", "dir", "grade", "strategy",
                "entry", "exit", "r", "how"]


def _r(v, n=4):
    return "" if v is None else round(v, n)


def trigger_geometry(F, i, cfg):
    """The H1 Heikin Ashi trigger on its own: colour, no wick against the move,
    first one since the flip, body growth. None of the higher-timeframe
    filters. 1, -1 or 0. This is the "something nearly happened" marker, so
    research can count how often the trigger fires against how often the
    filters let it through."""
    tol = cfg["wick_tolerance"]
    ha = F.ha
    if i < 1:
        return 0
    for d in (1, -1):
        x = ha[i]
        if d == 1 and not (bull(x) and no_lower_wick(x, tol)):
            continue
        if d == -1 and not (bear(x) and no_upper_wick(x, tol)):
            continue
        flip, earlier = False, False
        for j in range(i - 1, max(-1, i - 1 - cfg["max_bars_since_flip"]), -1):
            y = ha[j]
            if (d == 1 and bear(y)) or (d == -1 and bull(y)):
                flip = True
                break
            if (d == 1 and bull(y) and no_lower_wick(y, tol)) or (d == -1 and bear(y) and no_upper_wick(y, tol)):
                earlier = True
        if not flip or (cfg["first_no_wick_only"] and earlier):
            continue
        b1 = abs(x["c"] - x["o"])
        b2 = abs(ha[i - 1]["c"] - ha[i - 1]["o"])
        if b1 < b2 * cfg["min_body_growth"]:
            continue
        return d
    return 0


def bars_since_flip(F, i):
    """Bars since the H1 Heikin Ashi colour last differed from this bar's."""
    up = bull(F.ha[i])
    for j in range(i - 1, -1, -1):
        if bull(F.ha[j]) != up:
            return i - j
    return 0


def state_label(st):
    idea = st.get("idea")
    if not idea:
        return "flat"
    return "in_trade" if idea.get("triggered") else "pending"


def ledger_row(F, i, cfg, events=(), state_before="flat", source="live"):
    b, x = F.h1[i], F.ha[i]
    dc = F.daily_ctx(i)
    hk = F.h4_idx[i]
    k = F.d_idx[i]
    h4c = F.h4_ha[hk] if hk >= 0 else None
    close = b["c"]
    levels = dc["levels"] if dc else []
    datr = dc["datr"] if dc else None
    above, below = nearest_above(levels, close), nearest_below(levels, close)
    t_close = F.close_time(i)
    uk = t_close.astimezone(UK)
    body = abs(x["c"] - x["o"])
    prev_body = abs(F.ha[i - 1]["c"] - F.ha[i - 1]["o"]) if i >= 1 else 0.0
    day_rolled = k >= 0 and (i == 0 or F.d_idx[i - 1] != k)
    sig = next((e for e in events if e["type"] == "signal"), None)
    s = sig["setup"] if sig else None
    row = {
        "t_close": t_close.isoformat(),
        "source": source,
        "state_before": state_before,
        "open": _r(b["o"], 2), "high": _r(b["h"], 2), "low": _r(b["l"], 2), "close": _r(close, 2),
        "ha_dir": 1 if bull(x) else (-1 if bear(x) else 0),
        "ha_body": _r(body, 3),
        "body_ratio": _r(body / prev_body, 3) if prev_body > 0 else "",
        "lower_wick": _r(min(x["o"], x["c"]) - x["l"], 3),
        "upper_wick": _r(x["h"] - max(x["o"], x["c"]), 3),
        "bars_since_flip": bars_since_flip(F, i),
        "trigger_dir": trigger_geometry(F, i, cfg),
        "d_trend": dc["trend"] if dc else "",
        "d_ha_dir": (1 if bull(dc["ha"]) else (-1 if bear(dc["ha"]) else 0)) if dc else "",
        "d_close_vs_ema_atr": "",
        "h4_ha_dir": (1 if bull(h4c) else (-1 if bear(h4c) else 0)) if h4c is not None else "",
        "h4_cloud": F.h4_cloud[hk] if hk >= 0 else "",
        "atr_h1": _r(F.hatr[i], 3), "atr_pct": _r(F.atr_pct[i], 1),
        "adx": _r(F.adx[i], 2), "datr": _r(datr, 3),
        "nearest_above": _r(above, 2), "nearest_below": _r(below, 2),
        "room_above_atr": "", "room_below_atr": "",
        "hour_uk": uk.hour, "dow": t_close.weekday(),
        "in_session": 1 if cfg["session_start_uk"] <= uk.hour < cfg["session_end_uk"] else 0,
        "daily_close": _r(F.daily[k]["c"], 2) if k >= 0 else "",
        "inside_day": (1 if is_inside_day(F.daily, k) else 0) if day_rolled else "",
        "setup_dir": s["dir"] if s else 0,
        "grade": s["grade"] if s else "",
        "score": s["score"] if s else "",
        "entry": _r(s["entry"], 2) if s else "",
        "stop": _r(s["stop"], 2) if s else "",
        "risk": _r(s["risk"], 3) if s else "",
        "target": _r(s["target"], 2) if s else "",
        "events": ";".join(e["type"] for e in events),
    }
    if dc and dc.get("ema") and datr and k >= 0:
        row["d_close_vs_ema_atr"] = _r((F.daily[k]["c"] - dc["ema"]) / datr, 3)
    if datr:
        if above is not None:
            row["room_above_atr"] = _r((above - close) / datr, 3)
        if below is not None:
            row["room_below_atr"] = _r((close - below) / datr, 3)
    return row


def _csv_last(path, col):
    """Last value of a column in a csv file, or None."""
    import csv
    if not os.path.exists(path):
        return None
    last = None
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            last = row.get(col)
    return last


def ledger_append(path, rows):
    """Append rows, skipping bars already written. Header on the first write."""
    import csv
    if not rows:
        return 0
    last = _csv_last(path, "t_close")
    rows = [r for r in rows if last is None or r["t_close"] > last]
    if not rows:
        return 0
    if os.path.dirname(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=LEDGER_COLS, extrasaction="ignore", lineterminator="\n")
        if new:
            w.writeheader()
        for r in rows:
            w.writerow(r)
    return len(rows)


def outcomes_append(path, entries):
    """Closed trades as an append-only csv, keyed by sig_time so it joins to
    the ledger's t_close."""
    import csv
    if not entries:
        return 0
    seen = set()
    if os.path.exists(path):
        with open(path, newline="") as f:
            for row in csv.DictReader(f):
                seen.add((row.get("sig_time"), row.get("exit_time"), row.get("how")))
    rows = [e for e in entries
            if (e.get("sig_time"), e.get("exit_time"), e.get("how")) not in seen]
    if not rows:
        return 0
    if os.path.dirname(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=OUTCOME_COLS, extrasaction="ignore", lineterminator="\n")
        if new:
            w.writeheader()
        for r in rows:
            w.writerow(r)
    return len(rows)


def ledger_backfill(cfg, h1, path):
    """Replay the history file through the live state machine and write a
    ledger row for every warm hour. Rows are marked source=backfill."""
    import csv
    import gzip
    import io
    F = Features(h1, cfg)
    st, journal, n = {}, [], 0
    start = next((i for i in range(len(F.h1)) if F.warm(i)), None)
    if start is None:
        raise RuntimeError("Not enough history to backfill the ledger")
    if os.path.dirname(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
    # mtime=0 so re-running on the same data gives a byte-identical file
    # instead of a fresh multi-megabyte blob in git every time
    if path.endswith(".gz"):
        f = io.TextIOWrapper(gzip.GzipFile(path, "wb", compresslevel=9, mtime=0), newline="")
    else:
        f = open(path, "w", newline="")
    with f:
        w = csv.DictWriter(f, fieldnames=LEDGER_COLS, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for i in range(start, len(F.h1)):
            if not F.warm(i):
                continue
            before = state_label(st)
            evs = step(F, i, st, cfg, None) + ib_step(F, i, st, cfg)
            for e in evs:
                if e["type"] in ("exit", "stop", "target", "ib_stop", "ib_close"):
                    journal_add(journal, e)
            w.writerow(ledger_row(F, i, cfg, evs, before, "backfill"))
            n += 1
    return n, journal


# --------------------------------------------------------------------------
# Third setup: the trigger read on the 4-hour candle (round 9 E2)
#
# Identical mechanism to the hourly trend setup, one timeframe up: the first
# 4-hour Heikin Ashi candle of a new colour, no wick against the move, body at
# least as big as the one before, with the daily trend agreeing. Entry and
# management still happen on H1 bars, because that is where fills resolve.
#
# research/round9_entries.py calls these same functions, so the backtest and
# the live bot cannot drift apart.
# --------------------------------------------------------------------------
def h4_setup(F, i, k, d, cfg):
    """A setup on the closed 4-hour candle k, acted on at H1 bar i, or None."""
    ha4, h4 = F.h4_ha, F.h4
    if k < 1 or k >= len(ha4):
        return None
    tol = cfg["wick_tolerance"]
    x = ha4[k]
    if d == 1 and not (bull(x) and no_lower_wick(x, tol)):
        return None
    if d == -1 and not (bear(x) and no_upper_wick(x, tol)):
        return None

    # the first candle of the new colour: an opposite candle must come before
    # any earlier no-wick candle of our own colour
    flip = False
    for j in range(k - 1, max(-1, k - 1 - cfg["h4_max_bars_since_flip"]), -1):
        y = ha4[j]
        if (d == 1 and bear(y)) or (d == -1 and bull(y)):
            flip = True
            break
        nw = (bull(y) and no_lower_wick(y, tol)) if d == 1 else (bear(y) and no_upper_wick(y, tol))
        if nw:
            flip = False
            break
    if not flip:
        return None

    if abs(x["c"] - x["o"]) < abs(ha4[k - 1]["c"] - ha4[k - 1]["o"]):
        return None

    dc = F.daily_ctx(i)
    if dc is None or dc["trend"] != d:
        return None

    sw = h4[max(0, k - cfg["h4_swing_bars"] + 1):k + 1]
    buf, sbuf = cfg["h4_entry_buffer"], cfg["h4_stop_buffer"]
    if d == 1:
        entry = h4[k]["h"] + buf
        stop = min(z["l"] for z in sw) - sbuf
    else:
        entry = h4[k]["l"] - buf
        stop = max(z["h"] for z in sw) + sbuf
    risk = abs(entry - stop)
    if risk <= 0:
        return None
    return {"dir": d, "k": k, "entry": entry, "stop": stop, "risk": risk,
            "t_close": F.close_time(i)}


def h4_step(F, i, st, cfg):
    """Advance the 4-hour setup by one closed H1 bar. State lives in st["h4"].

    Mirrors step(): on the fill bar only the stop is checked; afterwards the
    stop first, then the partial, then the target.
    """
    if not cfg.get("h4_trigger"):
        return []
    ev = []
    b = F.h1[i]
    t_close = F.close_time(i)
    idea = st.get("h4")
    cost = cfg["cost_per_trade"]
    closed = False

    def hit(level, d, side):
        if side == "favour":
            return b["h"] >= level if d == 1 else b["l"] <= level
        return b["l"] <= level if d == 1 else b["h"] >= level

    if idea:
        d = idea["dir"]
        if not idea["triggered"]:
            idea["age"] = idea.get("age", 0) + 1
            if hit(idea["entry"], d, "favour"):
                idea["triggered"] = True
                idea["entry_time"] = t_close.isoformat()
                ev.append({"type": "h4_entry", "idea": dict(idea), "t": t_close})
                if hit(idea["stop"], d, "against"):
                    ev.append({"type": "h4_stop", "idea": dict(idea), "t": t_close,
                               "r": _close_r(idea, idea["stop"], cost), "price": idea["stop"]})
                    st["h4"] = idea = None
                    closed = True
            elif idea["age"] >= cfg["h4_expiry_bars"]:
                ev.append({"type": "h4_cancel", "idea": dict(idea), "t": t_close,
                           "why": "expired"})
                st["h4"] = idea = None
                closed = True
        else:
            if hit(idea["stop"], d, "against"):
                ev.append({"type": "h4_stop", "idea": dict(idea), "t": t_close,
                           "r": _close_r(idea, idea["stop"], cost), "price": idea["stop"]})
                st["h4"] = idea = None
                closed = True
            else:
                if idea.get("partial") and not idea.get("done") and hit(idea["partial"], d, "favour"):
                    idea["done"] = cfg["h4_partial_frac"]
                    idea["booked"] = idea["done"] * cfg["h4_partial_r"]
                    idea["stop"] = idea["entry"]
                    ev.append({"type": "h4_partial", "idea": dict(idea), "t": t_close})
                if idea.get("target") and hit(idea["target"], d, "favour"):
                    ev.append({"type": "h4_target", "idea": dict(idea), "t": t_close,
                               "r": _close_r(idea, idea["target"], cost), "price": idea["target"]})
                    st["h4"] = idea = None
                    closed = True

    # one evaluation per closed 4-hour candle, acted on only when flat. The candle
    # is remembered by its close time: its position k shifts as the live window of
    # candles slides forward, so a stored position missed or repeated candles.
    k = F.h4_idx[i]
    end = F.h4[k]["end"].isoformat() if k >= 0 else None
    new_k = k >= 1 and st.get("h4_last_end") != end
    if new_k and "h4_last_k" in st:      # first run after the fix: start from this candle, don't act on it
        st.pop("h4_last_k")
        new_k = False
    if k >= 1:
        st["h4_last_end"] = end
    if not closed and not st.get("h4") and new_k:
        for d in (1, -1):
            s = h4_setup(F, i, k, d, cfg)
            if not s:
                continue
            risk = s["risk"]
            st["h4"] = {
                "dir": d, "entry": round(s["entry"], 2), "stop": round(s["stop"], 2),
                "risk": round(risk, 4), "triggered": False, "age": 0,
                "partial": round(s["entry"] + d * cfg["h4_partial_r"] * risk, 2),
                "target": round(s["entry"] + d * cfg["h4_target_r"] * risk, 2),
                "sig_time": s["t_close"].isoformat(), "strategy": "h4_trend",
                "grade": None, "session": None,
            }
            ev.append({"type": "h4_signal", "idea": dict(st["h4"]), "t": t_close, "setup": s})
            break
    return ev


# --------------------------------------------------------------------------
# Plain-English Slack messages
# --------------------------------------------------------------------------
def px(v):
    return f"{v:,.2f}" if abs(v) >= 10 else f"{v:,.5f}"   # FX quotes under 10 need pips


def pips_of(dist, cfg):
    """A price distance in pips for this market."""
    return dist / (cfg.get("pip") or 0.1)


def pip_word(v, signed=True):
    n = round(v)
    return (f"{n:+,d}" if signed else f"{abs(n):,d}") + (" pip" if abs(n) == 1 else " pips")


def r_pips(r, idea, cfg):
    """A result in R as pips: R times the trade's risk (its stop distance), so costs
    and any half closed at TP1 are included exactly as in the R figure."""
    risk = (idea or {}).get("risk") or (abs(idea["entry"] - idea["stop"]) if (idea or {}).get("stop") is not None
                                        and idea.get("entry") is not None else None)
    return pip_word(pips_of(r * risk, cfg)) if risk else f"{r:+.2f}R"


def note_peak(x, b):
    """Keep the best price an open trade has reached (x["peak"]), from candle b.
    A candle that also touches the stop is left out: its high and low come in an
    unknown order, so its best price may have come after the stop. Only trades
    already open before b are passed in, so the fill candle never counts either.
    The closing alert shows it, so members see how far a trade got before it
    turned."""
    if not x or not x.get("triggered") or x.get("entry") is None:
        return
    d, stop = x["dir"], x.get("stop")
    if stop is not None and ((b["l"] <= stop) if d == 1 else (b["h"] >= stop)):
        return
    best = b["h"] if d == 1 else b["l"]
    if (best - x.get("peak", x["entry"])) * d > 0:
        x["peak"] = round(best, 2)


def peak_line(idea, cfg):
    """One line on how far a closed trade got, or "" if it never got a pip ahead."""
    pk, entry = idea.get("peak"), idea.get("entry")
    if pk is None or entry is None:
        return ""
    move = pips_of((pk - entry) * idea["dir"], cfg)
    return f"\nAt its best it was *{pip_word(move)}* ({px(pk)})." if round(move) >= 1 else ""


PEAK_FROM = "2026-11-14"   # member alerts went live; older trades aren't backfilled


def backfill_peaks(journal, h1, cfg):
    """Fill in "peak" for this market's member trades closed before the bot kept it,
    from the same hourly candles: the candles after the fill candle up to the close,
    leaving out the closing candle of a stop-out (see note_peak)."""
    names = {cfg.get("trend_strategy", "trend"), cfg.get("ib_strategy", "inside_day")}
    if not cfg.get("market_name"):
        names.add("h4_trend")
    first = h1[0]["t"].isoformat() if h1 else None
    for j in journal:
        if ("peak" in j or j.get("strategy", "trend") not in names or not j.get("entry_time")
                or (j.get("exit_time") or "") < PEAK_FROM or j["entry_time"] < first):
            continue
        t0, t1 = datetime.fromisoformat(j["entry_time"]), datetime.fromisoformat(j["exit_time"])
        bars = [b for b in h1 if b["t"] >= t0 and b["t"] + H1 <= t1]
        if bars and j.get("how") in ("stop", "ib_stop", "h4_stop"):
            bars = bars[:-1]
        if not bars and h1[-1]["t"] + H1 < t1:
            continue   # the candles don't reach the close yet
        d = j["dir"]
        best = max((b["h"] if d == 1 else -b["l"]) for b in bars) * d if bars else j["entry"]
        j["peak"] = round(best, 2) if (best - j["entry"]) * d > 0 else j["entry"]


def side_word(d):
    return "BUY" if d == 1 else "SELL"


def uk_hm(t):
    return t.astimezone(UK).strftime("%H:%M")


def uk_day(t):
    return t.astimezone(UK).strftime("%a %d %b %H:%M")


def late_line(happened, now, what="from"):
    """The :hourglass: line on a late alert: when the setup happened, when the
    alert went out and how late that is, so nobody acts on stale prices."""
    mins = max(0, round((now - happened).total_seconds() / 60))
    lag = f"{mins // 60}h {mins % 60:02d}m" if mins >= 60 else f"{mins}m"
    sent = now.astimezone(UK).strftime("%H:%M") if happened.astimezone(UK).date() == now.astimezone(UK).date() \
        else uk_day(now)
    return f":hourglass: _Late: {what} {uk_day(happened)} UK, posted {sent} UK ({lag} late). Check the price first._"


def lot_size(risk_pts, sizing, cfg):
    """Return (lots, risk_amount_ccy) or None."""
    if not sizing:
        return None
    usd_per_ccy = sizing["usd_rate"]
    risk_ccy = sizing["account"] * sizing["risk_pct"] / 100.0
    risk_usd = risk_ccy * usd_per_ccy
    per_lot = risk_pts * cfg["contract_oz"]
    if per_lot <= 0:
        return None
    lots = int(risk_usd / per_lot * 100) / 100.0
    return lots, risk_ccy


def ccy_sym(c):
    return {"GBP": "£", "USD": "$", "EUR": "€"}.get(c, c + " ")


def fmt_signal(e, cfg, sizing):
    s, idea = e["setup"], e["idea"]
    d = s["dir"]
    green, red = ("green", "red") if d == 1 else ("red", "green")
    icon = ":large_green_circle:" if d == 1 else ":red_circle:"
    wick = "lower" if d == 1 else "upper"
    above = "above" if d == 1 else "below"
    targets = cfg["exit_mode"] == "targets"
    lines = [
        f"{icon} *{side_word(d)} SETUP: Gold (XAUUSD)* | 1H candle closed {uk_hm(s['t_close'])} UK",
        f"_The 1-hour Heikin Ashi candle turned {green} with no {wick} wick, in line with the daily trend "
        "and the 4-hour candles: the strategy's entry trigger._",
    ]
    if e.get("replaced"):
        lines.append(f"_Replaces the earlier {side_word(e['replaced']['dir']).lower()} setup that had not triggered._")
    lines += [
        "",
        "*The plan*",
        f"• *Entry:* only if price trades {above} *{px(s['entry'])}* ({'buy' if d == 1 else 'sell'}-stop order)",
        f"• *Stop:* *{px(s['stop'])}* ({pip_word(pips_of(s['risk'], cfg), False)} from entry)",
    ]
    ls = lot_size(s["risk"], sizing, cfg)
    if ls:
        lots, amt = ls
        sym = ccy_sym(sizing["ccy"])
        if lots >= 0.01:
            lines.append(f"• *Size:* {lots:.2f} lots risks about {sym}{amt:,.0f} ({sizing['risk_pct']:g}% of account)")
        else:
            lines.append(f"• *Size:* stop is too wide for {sizing['risk_pct']:g}% risk at the 0.01 lot minimum")
    if targets:
        if idea.get("partial") is not None:
            pct = int(cfg["partial_frac"] * 100)
            lines.append(f"• *Take profit 1:* close {pct}% at *{px(idea['partial'])}* (+{pip_word(pips_of(cfg['partial_r'] * s['risk'], cfg), False)}), "
                         "then move the stop to entry")
        lines.append(f"• *Take profit 2:* close the rest at *{px(idea['target'])}* (+{pip_word(pips_of(cfg['target_r'] * s['risk'], cfg), False)})")
    else:
        lines.append(f"• *Exit:* when a *{red}* 1-hour Heikin Ashi candle closes")
    lines.append(f"• *Cancelled if:* a {red} candle closes, or {cfg['entry_expiry_bars']} hours pass, "
                 f"before price reaches {px(s['entry'])}")
    lines += ["", "*Why it qualifies*",
              f":white_check_mark: Daily trend is {'up' if d == 1 else 'down'}",
              f":white_check_mark: {s['checks']['h4'][1]}",
              f":white_check_mark: {s['checks']['h4_cloud'][1]}",
              f":white_check_mark: Candle {s['since']} of the new colour, body {s['body_ratio']:.1f}x the previous one"]
    if s["broken"] is not None:
        lines.append(f":white_check_mark: Broke {'above' if d == 1 else 'below'} the daily level {px(s['broken'])}")
    if s["next"] is not None:
        lines.append(f":white_check_mark: Room to the next daily level {px(s['next'])} ({s['room']:.0f} pts away)")
    info = []
    for n in ("session", "adx", "atr_band", "stop_width", "news"):
        if n in s["checks"]:
            ok, txt = s["checks"][n]
            if n == "stop_width" and ok:
                continue
            mark = ":white_check_mark:" if ok else ":warning:"
            info.append(f"{mark} {txt}")
    if info:
        lines += ["", "*Context*"] + info
    lines += ["", f"_{cfg['track_record']}. Prices from Twelve Data: compare with your MT5 chart. "
                  "Rule-based alert, not financial advice._"]
    return "\n".join(lines)


def fmt_ib_event(e, cfg, sizing):
    t, ib = e["type"], e["idea"]
    if t == "ib_signal":
        risk = ib["hi"] - ib["lo"]
        lines = [
            f":package: *INSIDE-DAY SETUP: Gold (XAUUSD)* | daily candle closed {uk_day(e['t'])} UK",
            f"_Today's range ({px(ib['lo'])} to {px(ib['hi'])}) stayed inside yesterday's "
            f"({px(ib['prev_lo'])} to {px(ib['prev_hi'])}). "
            + ("This setup trades the breakout during the next daily candle._" if cfg.get("trend") is False else
               "This second strategy trades the breakout during the next daily candle. It runs separately "
               "from the trend setups._"),
            "",
            "*The plan* (two orders, one cancels the other)",
            f"• *Buy-stop:* *{px(ib['hi'])}*, stop *{px(ib['lo'])}*",
            f"• *Sell-stop:* *{px(ib['lo'])}*, stop *{px(ib['hi'])}*",
            f"• *Risk:* {pip_word(pips_of(risk, cfg), False)} per side",
        ]
        half = dict(sizing, risk_pct=sizing["risk_pct"] * cfg.get("inside_day_risk_mult", 1.0)) if sizing else None
        ls = lot_size(risk, half, cfg)
        if ls:
            lots, amt = ls
            sym = ccy_sym(sizing["ccy"])
            lines.append(f"• *Size:* {lots:.2f} lots risks about {sym}{amt:,.0f} ({half['risk_pct']:g}% of account, "
                         "smaller than the trend setups)"
                         if lots >= 0.01 else
                         f"• *Size:* range too wide for {half['risk_pct']:g}% risk at the 0.01 lot minimum")
        lines += [
            "• *No take-profit:* close the trade at the next daily close (17:00 New York)"
            + (f"; once it's {pip_word(pips_of(cfg['ib_breakeven_r'] * risk, cfg), False)} up we'll tell you to move the stop to entry"
               if cfg.get("ib_breakeven_r") else " whatever happens"),
            "• *Cancelled if:* neither side trades before that close",
            "",
            f"_{cfg['inside_day_track_record']}. Rule-based alert, not financial advice._",
        ]
        return "\n".join(lines)
    if t == "ib_cancel":
        return (f":heavy_minus_sign: *Inside-day setup cancelled: Gold*. Price stayed between {px(ib['lo'])} and "
                f"{px(ib['hi'])} for the whole day. Delete both orders. No trade.")
    sw = side_word(ib["dir"])
    if t == "ib_entry":
        other = "sell" if ib["dir"] == 1 else "buy"
        return (f":dart: *Inside-day entry: Gold {sw}* at {px(ib['entry'])} (candle closing {uk_hm(e['t'])} UK). "
                f"Delete the {other}-stop. Stop {px(ib['stop'])}; close at the daily close (17:00 New York).")
    if t == "ib_be":
        return (f":shield: *Inside-day trade: Gold {sw} has reached {r_pips(e.get('level', 1), ib, cfg)}.* Move your stop to entry "
                f"({px(ib['entry'])}) and let it run to the daily close (the tested rule), or take profit now if "
                f"you're happy. Now about *{r_pips(e.get('r', 0), ib, cfg)}*.")
    if t == "ib_profit":
        return (f":moneybag: *Inside-day trade: Gold {sw} has reached {r_pips(e['level'], ib, cfg)}.* Take profit now if you're "
                f"happy, or move your stop to entry ({px(ib['entry'])}) and let it run to the daily close. "
                f"Now about *{r_pips(e['r'], ib, cfg)}*. _Holding to the close is the tested rule._")
    if t == "ib_stop":
        if ib.get("be"):
            return (f":shield: *Inside-day stopped at entry: Gold {sw}* at {px(e['price'])}. "
                    f"Result *{r_pips(e['r'], ib, cfg)}* after costs.")
        return f":octagonal_sign: *Inside-day stopped out: Gold {sw}* at {px(e['price'])}. Result *{r_pips(e['r'], ib, cfg)}* after costs."
    if t == "ib_close":
        return (f":checkered_flag: *Inside-day trade: close the Gold {sw} now* (daily close, {px(e['price'])}). "
                f"Result from entry {px(ib['entry'])}: *{r_pips(e['r'], ib, cfg)}* after costs.")
    return None


def add_field(text, field):
    """Add a labelled line to a card, above its small-print footnote if it has one."""
    if "\n-# " in text:
        body, foot = text.rsplit("\n-# ", 1)
        return f"{body}\n{field}\n-# {foot}"
    return f"{text}\n{field}"


def card(e, cfg, sizing):
    """Discord alert for confirmed-only mode: a heading, then one labelled line
    per level (Entry, Stop loss, Take profit 1 and 2), then one plain line on
    what to do. Returns None for events with no card."""
    t = e["type"]
    idea = e.get("idea") or {}
    d = idea.get("dir")
    sw = side_word(d) if d else ""
    base = t[3:] if t.startswith("h4_") else t
    tag = "4H " if t.startswith("h4_") else ""
    order = "buy-stop" if d == 1 else "sell-stop"
    other = "sell-stop" if d == 1 else "buy-stop"

    def lots_bit(risk):
        got = lot_size(risk, sizing, cfg) if sizing else None
        return f" · {got[0]:.2f} lots" if got else ""

    def targets():
        out = []
        if idea.get("partial"):
            out.append(f"*Take profit 1:* {px(idea['partial'])} (close half, move your stop to entry)")
        if idea.get("target"):
            out.append(f"*Take profit {2 if idea.get('partial') else ''}:* {px(idea['target'])}".replace(" :", ":"))
        return out

    if base == "signal":
        hours = cfg.get("h4_expiry_bars" if tag else "entry_expiry_bars")
        moves = "rises" if d == 1 else "falls"
        return "\n".join([
            f"## Gold · {tag}{sw} setup",
            f"Place a *{order}* order. It only fills if price {moves} to the entry.",
            f"*Entry:* {px(idea['entry'])}{lots_bit(idea.get('risk', 0))}",
            f"*Stop loss:* {px(idea['stop'])}",
            *targets(),
            f"-# Valid for {hours} hours. We'll post when it fills, or tell you to delete it.",
            *([n] if (cfg.get("anatomy_notes") and (n := anatomy_note(idea, cfg))) else [])])
    if base == "entry":
        return "\n".join([
            f"## Gold · {tag}{sw} filled",
            f"You're in at *{px(idea['entry'])}*.",
            f"*Stop loss:* {px(idea['stop'])}{lots_bit(idea.get('risk', 0))}",
            *targets()])
    if base == "ib_signal":
        hi, lo = idea.get("hi"), idea.get("lo")
        if hi is None or lo is None:
            return None
        return "\n".join([
            "## Gold · breakout setup",
            "The last daily candle stayed inside the one before it. Place both orders:",
            f"*Buy-stop:* {px(hi)}, stop loss {px(lo)}{lots_bit(abs(hi - lo))}",
            f"*Sell-stop:* {px(lo)}, stop loss {px(hi)}",
            "-# When one fills, delete the other. There's no take-profit: the trade closes at the daily close "
            "(usually 22:00 UK)"
            + (f", and the stop moves to entry once it's {pip_word(pips_of(cfg['ib_breakeven_r'] * abs(hi - lo), cfg), False)} up"
               if cfg.get("ib_breakeven_r") else "") + ". Delete both if neither fills by then.",
            *([n] if (cfg.get("anatomy_notes") and (n := anatomy_note(dict(idea, strategy="inside_day"), cfg))) else [])])
    if base == "ib_entry":
        return "\n".join([
            f"## Gold · {sw} filled",
            f"You're in at *{px(idea['entry'])}*. *Delete the {other}.*",
            f"*Stop loss:* {px(idea['stop'])}{lots_bit(abs(idea['entry'] - idea['stop']))}",
            "*Exit:* at the daily close (usually 22:00 UK)"
            + (f". Stop moves to entry once {pip_word(pips_of(cfg['ib_breakeven_r'] * abs(idea['entry'] - idea['stop']), cfg), False)} up" if cfg.get("ib_breakeven_r") else "")])
    if base == "partial":
        pct = int(cfg["partial_frac"] * 100)
        half = "half" if pct == 50 else f"{pct}%"
        return "\n".join([
            f"## Gold · {tag}{sw} · TP1 hit",
            f"*Close {half}* at {px(idea['partial'])} and *move your stop to {px(idea['entry'])}* (your entry).",
            f"The rest runs to take profit 2 at {px(idea['target'])}."])
    if base == "target":
        return f"## Gold · {tag}{sw} · TP2 hit\nTrade closed at {px(e['price'])}: *{r_pips(e['r'], idea, cfg)}*."
    if base in ("ib_be", "ib_profit"):
        tested = ("*Move your stop to entry* and let it run to the daily close (usually 22:00 UK). "
                  "That's the tested rule. Or take profit now if you're happy."
                  if base == "ib_be" else
                  "Your stop should already be at entry. Take profit now if you're happy, or let it run to the "
                  "daily close (usually 22:00 UK)."
                  if idea.get("be") else
                  "Take profit now if you're happy, or *move your stop to entry* and let it run to the daily close "
                  "(usually 22:00 UK).")
        return "\n".join([
            f"## Gold · {sw} · {r_pips(e.get('level', 1), idea, cfg)} reached",
            f"*Entry:* {px(idea['entry'])} · *Now:* about {px(e.get('price'))}, {r_pips(e.get('r', 0), idea, cfg)}",
            tested,
            *([] if base == "ib_be" else ["-# Holding to the daily close is the tested rule: taking profit early "
                                          "made less on average (research round 51)."])])
    if base in ("stop", "ib_stop"):
        if idea.get("done"):
            return (f"## Gold · {tag}{sw} · closed at entry\nThe rest closed at {px(e['price'])} after TP1: "
                    f"*{r_pips(e['r'], idea, cfg)}* in total." + peak_line(idea, cfg))
        if idea.get("be"):
            return (f"## Gold · {sw} · closed at entry\nStopped at your entry, {px(e['price'])}: "
                    f"*{r_pips(e['r'], idea, cfg)}*." + peak_line(idea, cfg))
        return (f"## Gold · {tag}{sw} · stopped out\nTrade closed at {px(e['price'])}: *{r_pips(e['r'], idea, cfg)}*."
                + peak_line(idea, cfg))
    if base == "ib_close":
        return (f"## Gold · {sw} · close now\nThe daily close is here. Close the trade at about "
                f"{px(e['price'])}: *{r_pips(e['r'], idea, cfg)}*." + peak_line(idea, cfg))
    if base == "ib_cancel":
        return "## Gold · breakout setup cancelled\nNeither order filled. *Delete both orders.* No trade."
    if base == "cancel":
        return (f"## Gold · {tag}{sw} setup cancelled\nPrice never reached {px(idea['entry'])}. "
                f"*Delete the {order}.* No trade.")
    return None


def headline(e, cfg, sizing):
    """One compact line with the numbers, put first so the phone's preview is
    enough to act on. Slack shows roughly the first line of a message, and a
    title like "SELL SETUP: Gold" tells you nothing you can trade from."""
    if cfg.get("confirmed_only"):
        c = card(e, cfg, sizing)
        if c is not None:
            return c
    t = e["type"]
    idea = e.get("idea") or {}
    d = idea.get("dir")
    sw = side_word(d) if d else ""
    base = t[3:] if t.startswith("h4_") else t
    tag = "4H " if t.startswith("h4_") else ""

    def lots_bit(risk):
        got = lot_size(risk, sizing, cfg) if sizing else None
        return f" · {got[0]:.2f} lots" if got else ""

    order = "buy-stop" if d == 1 else "sell-stop"
    tps = ""
    if idea.get("partial") and idea.get("target"):
        tps = f" · TP1 {px(idea['partial'])} · TP2 {px(idea['target'])}"
    elif idea.get("target"):
        tps = f" · TP {px(idea['target'])}"
    if base == "ib_signal":
        hi, lo = idea.get("hi"), idea.get("lo")
        if hi is None or lo is None:
            return None
        if cfg.get("confirmed_only"):
            return (f"*Heads up: Gold may break out* · Place a buy-stop at {px(hi)} and a sell-stop at {px(lo)}"
                    f"{lots_bit(abs(hi - lo))}\n"
                    "_Each order's stop is the other order's price. When one fills, delete the other. "
                    "Delete both if neither fills by the daily close._")
        return (f"*{tag}Gold inside day* · Buy-stop {px(hi)} · Sell-stop {px(lo)}{lots_bit(abs(hi - lo))}\n"
                "When one fills, delete the other. Closes at the daily close.")
    if base == "signal":
        hours = cfg.get("h4_expiry_bars" if tag else "entry_expiry_bars")
        if cfg.get("confirmed_only"):
            return (f"*Heads up: Gold may {sw}* · Place a {order} at {px(idea['entry'])} · Stop {px(idea['stop'])}{tps}"
                    f"{lots_bit(idea.get('risk', 0))}\n"
                    f"_The order lasts {hours}h. We'll post when it fills, or tell you to delete it if it doesn't._")
        return (f"*{tag}{sw} Gold* · {order} {px(idea['entry'])} · Stop {px(idea['stop'])}{tps}"
                f"{lots_bit(idea.get('risk', 0))}\nOrder lasts up to {hours}h.")
    if base == "entry":
        return (f"*{tag}{sw} Gold · Filled* · Entry {px(idea['entry'])} · Stop {px(idea['stop'])}{tps}"
                f"{lots_bit(idea.get('risk', 0))}")
    if base == "ib_entry":
        other = "sell-stop" if d == 1 else "buy-stop"
        return (f"*{sw} Gold · Filled* · Entry {px(idea['entry'])} · Stop {px(idea['stop'])} · Exit at the daily close"
                f"{lots_bit(abs(idea['entry'] - idea['stop']))}\n_Delete the {other}._")
    if base == "partial":
        pct = int(cfg["partial_frac"] * 100)
        return (f"*{tag}Gold {sw} · TP1 hit {px(idea['partial'])}*\n"
                f"Close {pct}% and move your stop to entry ({px(idea['entry'])}). The rest runs to TP2 {px(idea['target'])}.")
    if base == "target":
        return f"*{tag}Gold {sw} · TP2 hit {px(e['price'])}* · Closed {r_pips(e['r'], idea, cfg)}"
    if base in ("ib_be", "ib_profit"):
        return (f"*Gold {sw} · {r_pips(e.get('level', 1), idea, cfg)} reached* · Take profit if happy, or move your stop to entry "
                f"({px(idea['entry'])}) and let it run to the daily close")
    if base in ("stop", "ib_stop"):
        if idea.get("done"):
            return f"*{tag}Gold {sw} · Stopped at entry {px(e['price'])}* · Closed {r_pips(e['r'], idea, cfg)} (TP1 banked)"
        if idea.get("be"):
            return f"*Gold {sw} · Stopped at entry {px(e['price'])}* · Closed {r_pips(e['r'], idea, cfg)}"
        return f"*{tag}Gold {sw} · Stopped out {px(e['price'])}* · Closed {r_pips(e['r'], idea, cfg)}"
    if base == "ib_close":
        return f"*Gold {sw} · Close now at {px(e['price'])}* · Daily close reached · About {r_pips(e['r'], idea, cfg)}"
    if base in ("cancel", "ib_cancel"):
        if cfg.get("confirmed_only"):
            if base == "ib_cancel":
                return "*Gold breakout didn't trigger* · Delete both orders · No trade"
            return f"*Gold {sw} didn't trigger* · Delete the {order} at {px(idea['entry'])} · No trade"
        lvl = f" {px(idea['entry'])}" if idea.get("entry") else ""
        return f"*{tag}Gold {sw} cancelled{lvl}* · Delete the pending order"
    if base == "exit":
        return f"*{tag}Gold {sw} · Close now at {px(e['price'])}* · {r_pips(e['r'], idea, cfg)}"
    return None


def fmt_h4_event(e, cfg, sizing):
    """Messages for the 4-hour trigger strategy.

    Only the setup needs its own wording: h4_setup returns the levels, not the
    context checks that fmt_signal reads, so routing h4_signal there would
    raise. The entry, partial, target, stop and cancel messages reuse the trend
    wording, which touches only the idea's own fields.
    """
    t = e["type"]
    tag = ":clock4: _4-hour trigger: a separate strategy from the hourly setups._\n"
    if t != "h4_signal":
        msg = fmt_event(dict(e, type=t[3:]), cfg, sizing)
        return None if msg is None else tag + msg
    idea = e["idea"]
    d = idea["dir"]
    risk = idea["risk"]
    lots = lot_size(risk, sizing, cfg) if sizing else None
    size = (f"\n• *Size:* {lots[0]:.2f} lots ({ccy_sym(sizing['ccy'])}{lots[1]:,.0f} at risk)"
            if lots else "")
    icon = ":large_green_circle:" if d == 1 else ":red_circle:"
    pct = int(cfg["h4_partial_frac"] * 100)
    return (tag + f"{icon} *{side_word(d)} SETUP: Gold (4-hour trigger)*\n"
            f"• *Entry:* {'buy' if d == 1 else 'sell'}-stop at *{px(idea['entry'])}*\n"
            f"• *Stop:* *{px(idea['stop'])}* ({pip_word(pips_of(risk, cfg), False)})" + size + "\n"
            f"• *Take profit 1:* close {pct}% at *{px(idea['partial'])}* "
            f"(+{pip_word(pips_of(cfg['h4_partial_r'] * risk, cfg), False)}), stop to entry\n"
            f"• *Take profit 2:* *{px(idea['target'])}* (+{pip_word(pips_of(cfg['h4_target_r'] * risk, cfg), False)})\n"
            f"• *Cancelled if:* price hasn't reached the entry within "
            f"{cfg['h4_expiry_bars']} hours\n"
            "_Research round 9: 526 trades 2008-2026, +0.14R per trade after costs. "
            "Rule-based alert, not financial advice._")


def fmt_event(e, cfg, sizing):
    t = e["type"]
    if t.startswith("ib_"):
        return fmt_ib_event(e, cfg, sizing)
    if t.startswith("h4_"):
        return fmt_h4_event(e, cfg, sizing)
    if t == "signal":
        return fmt_signal(e, cfg, sizing)
    idea = e["idea"]
    d = idea["dir"]
    sw = side_word(d)
    red = "red" if d == 1 else "green"
    if t == "entry":
        if cfg["exit_mode"] == "targets":
            plan = (f"Stop {px(idea['stop'])} | take profit 1 {px(idea['partial'])} | "
                    f"take profit 2 {px(idea['target'])}")
        else:
            plan = f"Stop {px(idea['stop'])}. Exit on the first *{red}* 1-hour Heikin Ashi close."
        return f":dart: *Entry triggered: Gold {sw}* at {px(idea['entry'])} (candle closing {uk_hm(e['t'])} UK).\n{plan}"
    if t == "partial":
        pct = int(cfg["partial_frac"] * 100)
        return (f":moneybag: *Take profit 1 hit: Gold {sw}* at {px(idea['partial'])}. Close {pct}% ({r_pips(cfg['partial_r'], idea, cfg)} "
                f"on that part) and move the stop to entry {px(idea['entry'])}. The rest is now risk-free and targets "
                f"{px(idea['target'])}.")
    if t == "target":
        return (f":trophy: *Take profit 2 hit: Gold {sw}* at {px(e['price'])}. Trade closed: *{r_pips(e['r'], idea, cfg)}* "
                "after costs.")
    if t == "stop":
        if idea.get("done"):
            return (f":shield: *Gold {sw} closed at entry* {px(e['price'])} after take profit 1. "
                    f"Trade result *{r_pips(e['r'], idea, cfg)}* after costs.")
        return (f":octagonal_sign: *Stopped out: Gold {sw}* at {px(e['price'])}. "
                f"Result *{r_pips(e['r'], idea, cfg)}* after costs.")
    if t == "exit":
        pts = (e["price"] - idea["entry"]) * d
        return (f":checkered_flag: *Exit signal: close the Gold {sw}*. A {red} 1-hour Heikin Ashi candle closed at "
                f"{px(e['price'])} ({uk_hm(e['t'])} UK).\n"
                f"Result from entry {px(idea['entry'])}: *{pts:+.2f} pts ({r_pips(e['r'], idea, cfg)})*")
    if t == "cancel":
        why = (f"the candles turned {red}" if e.get("why") == "flip"
               else f"{cfg['entry_expiry_bars']} hours passed")
        return (f":heavy_minus_sign: *Setup cancelled: Gold {sw}*. {why[0].upper() + why[1:]} before price reached "
                f"{px(idea['entry'])}. No trade.")
    if t == "breakeven":
        return f":shield: *Gold {sw} is {r_pips(cfg['breakeven_at_r'], idea, cfg)}*: strategy moves the stop to entry {px(idea['entry'])}."
    if t == "hold":
        col = "green" if d == 1 else "red"
        wick = "lower" if d == 1 else "upper"
        return (f":calendar: *Hold overnight: Gold {sw}*. Today's daily candle closed {col} with no {wick} wick, "
                "which the strategy reads as strength.")
    return None


# --------------------------------------------------------------------------
# Journal + scorecard
# --------------------------------------------------------------------------
def journal_add(journal, e):
    idea = e["idea"]
    journal.append({
        "sig_time": idea["sig_time"], "entry_time": idea.get("entry_time"),
        "exit_time": e["t"].isoformat(), "dir": idea["dir"], "grade": idea.get("grade"),
        "entry": idea["entry"], "exit": round(e["price"], 2), "r": round(e["r"], 3),
        "how": e["type"], "strategy": idea.get("strategy", "trend"),
        # the stop distance, so the result can be shown in pips (track_record.trade_pips)
        **({"risk": round(idea["risk"], 4)} if idea.get("risk") else {}),
        # the best price it reached while open (note_peak), shown next to the result
        **({"peak": idea["peak"]} if idea.get("peak") is not None else {}),
        **({"anatomy": idea["anatomy"]} if idea.get("anatomy") else {}),
    })


def stats(rs):
    n = len(rs)
    if not n:
        return {"n": 0}
    wins = [r for r in rs if r > 0]
    losses = [r for r in rs if r <= 0]
    eq = peak = dd = 0.0
    streak = worst = 0
    for r in rs:
        eq += r
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
        streak = streak + 1 if r <= 0 else 0
        worst = max(worst, streak)
    gl = -sum(losses)
    return {"n": n, "win": 100.0 * len(wins) / n, "avg": sum(rs) / n, "total": sum(rs),
            "pf": (sum(wins) / gl) if gl > 0 else float("inf"), "dd": dd, "streak": worst,
            "avg_win": sum(wins) / len(wins) if wins else 0.0,
            "avg_loss": sum(losses) / len(losses) if losses else 0.0}


def scorecard(journal, now, nursery=None):
    journal = [j for j in journal if not j.get("pre_tracking")]
    # The headline totals count only trades members were alerted to (live and
    # shadow). Silent candidates are listed per strategy below, but their R is in
    # other units and never reached members, so it stays out of the totals.
    if nursery:
        journal = [j for j in journal if tier_of(nursery, j.get("strategy", "trend")) != "candidate"] + \
                  [dict(j, _cand=True) for j in journal if tier_of(nursery, j.get("strategy", "trend")) == "candidate"]
    shown = [j for j in journal if not j.get("_cand")]
    week = [j for j in shown if datetime.fromisoformat(j["exit_time"]) >= now - timedelta(days=7)]
    if not week:
        return None
    w = stats([j["r"] for j in week])
    a = stats([j["r"] for j in shown])
    best = max(week, key=lambda j: j["r"])
    worst = min(week, key=lambda j: j["r"])
    by = []
    strategies = (nursery or {}).get("strategies", {})
    for key in sorted(strategies):
        d = strategies[key]
        js = [j for j in journal if j.get("strategy", "trend") == key]
        if not js:
            continue
        s = stats([j["r"] for j in js])
        wk = [j["r"] for j in journal if j.get("strategy", "trend") == key
              and datetime.fromisoformat(j["exit_time"]) >= now - timedelta(days=7)]
        bench = f"{d.get('expected_win', 0):.0f}% winners, {d.get('expected_avg_r', 0):+.2f}R"
        tier = d.get("tier", "live")
        by.append(f"• {d.get('label', key)}{'' if tier == 'live' else f' [{tier}]'}: this week "
                  f"{len(wk)} trade{'s' if len(wk) != 1 else ''}, {sum(wk):+.1f}R | "
                  f"all time {s['n']} trades, {s['win']:.0f}% winners, avg {s['avg']:+.2f}R "
                  f"_(backtest: {bench})_")
    return (":bar_chart: *Gold signals: weekly scorecard*\n"
            f"This week: *{w['n']} trade{'s' if w['n'] != 1 else ''}*, {w['win']:.0f}% winners, "
            f"total *{w['total']:+.1f}R* (avg {w['avg']:+.2f}R per trade)\n"
            f"Best {best['r']:+.2f}R ({side_word(best['dir'])}) | worst {worst['r']:+.2f}R ({side_word(worst['dir'])})\n"
            f"All time: {a['n']} trades, {a['win']:.0f}% winners, {a['total']:+.1f}R, "
            f"biggest drop {a['dd']:.1f}R\n"
            + "\n".join(by) + ("\n" if by else "")
            + "_Totals count the trades members were alerted to; [candidate] lines are tracked silently. "
            "Backtest benchmarks are 2008-2026 after costs. R = multiples of the risk on each trade; "
            "results assume every signal was taken at the alert levels._")


# --------------------------------------------------------------------------
# Nursery and gate
#
# A strategy sits in one of three tiers:
#   candidate  tracked silently - journalled and in the ledger, no alerts
#   shadow     alerted, marked as paper, with no position size
#   live       alerted and sized
#
# The gate judges each strategy on its own live trades once a week. It applies
# demotions by itself, because they cut risk, and only ever *proposes*
# promotions, because they add it: raising real size stays a human decision.
# --------------------------------------------------------------------------
TIERS = ("candidate", "shadow", "live")


def default_nursery(cfg):
    return {
        "hypotheses_tested": cfg["hypotheses_tested"],
        "strategies": {
            "trend": {
                "tier": "live", "label": "Trend setups",
                "expected_avg_r": 0.18, "expected_win": 60, "expected_n": 720,
                "note": "Rounds 1-4: Heikin Ashi trend-ride, 4H agreement + Ichimoku cloud",
                "history": [],
            },
            "h4_trend": {
                "tier": "candidate", "label": "4-hour trigger",
                "expected_avg_r": 0.143, "expected_win": 0, "expected_n": 526,
                "note": "Round 9 E2: the trigger on the 4-hour candle. Candidate: "
                        "journalled and in the ledger, never alerted. +0.395 "
                        "correlated with the trend setup, so promotion needs live "
                        "evidence, not the backtest.",
                "history": [],
            },
            "inside_day": {
                "tier": "live", "label": "Inside-day setups",
                "expected_avg_r": 0.10, "expected_win": 49, "expected_n": 722,
                "note": "Round 5: inside-day breakout at half risk",
                "history": [],
            },
            "ndx_noise": {
                "tier": "candidate", "label": "Nasdaq noise-area (tracking)",
                "expected_avg_r": NOISE_EXPECTED_R, "expected_win": NOISE_EXPECTED_WIN,
                "expected_n": NOISE_EXPECTED_N,
                "note": "Round 11: Zarattini, Aziz & Barbon noise-area momentum on the Nasdaq 100, "
                        "re-tested on 09:30 candles (+4.4 bp/trade, p=0.0004). Candidate: journalled, "
                        "never alerted - it needs on-time hourly runs before it can be traded.",
                "history": [],
            },
            "us_ibs": {
                "tier": "shadow", "label": "US index IBS reversion",
                "expected_avg_r": IBS_EXPECTED_R, "expected_win": IBS_EXPECTED_WIN,
                "expected_n": IBS_EXPECTED_N,
                "note": "Round 12 M8: IBS band reversion, long only, on SPY, QQQ, DIA and IWM. Passed on "
                        "the S&P 500, Nasdaq 100 and Dow (p=2.6e-07 pooled over six indices), held on the "
                        "Russell 2000, failed on ten non-US indices in round 15. No stop: the worst "
                        "index trade in 2020 lost 31%. Shadow since 19 Nov 2026: paper alerts, never sized.",
                "history": [],
            },
            "eth_inside_day": {
                "tier": "shadow", "label": "ETH/USD inside-day",
                "expected_avg_r": 0.226, "expected_win": ETH_IB_EXPECTED_WIN, "expected_n": 327,
                "note": "Round 16: the gold inside-day breakout on Ether, never tuned on it. Passed 1 of 48 "
                        "market x strategy tests (p=5.5e-05), and held on 24/7 data with weekday signals "
                        "(p=0.0001, 0/20 shuffles). +0.45 correlated with Bitcoin's inside-day, about 0 with "
                        "the gold setups. Shadow since 19 Nov 2026: paper alerts, no size.",
                "history": [],
            },
            "us_ibs_200": {
                "tier": "candidate", "label": "US index rebounds, 200-day filter (tracking)",
                "expected_avg_r": 0.541, "expected_win": 74, "expected_n": 396,
                "note": "Round 20 A3: the US index rebound rule, only above the 200-day average. Worst run "
                        "of losses 23R against 36R for the base rule, average +0.54R against +0.48R, a third "
                        "fewer trades. Missed the pre-set worst-trade bar, so tracked silently to let live "
                        "trades decide between the two.",
                "history": [],
            },
            # Strategy factory candidates (factory_live.py). Listed here so that a
            # missing nursery.json can never treat them as live.
            **{k: {"tier": "candidate", "label": k, "expected_avg_r": 0.0, "expected_win": 0,
                   "expected_n": 0, "note": "Strategy factory candidate; see nursery.json.", "history": []}
               for k in ("ndx_breakout", "eurusd_orb", "eurjpy_orb", "gbpusd_orb", "wti_orb", "gold_orb")},
            "btc_trend": {
                "tier": "shadow", "label": "BTC/USD trend setups",
                "expected_avg_r": 0.18, "expected_win": 57, "expected_n": 375,
                "note": "Round 10: the gold trend rules on Bitcoin, never tuned on it. Passed 1 of 63 "
                        "market x strategy tests (p=0.0008 with weekday signals). Shadow: alerted as "
                        "paper with no size until live trades back it up.",
                "history": [],
            },
        },
    }


def load_nursery(cfg):
    """The registry, falling back to the defaults so a missing or partial file
    cannot change what the bot trades."""
    base = default_nursery(cfg)
    n = load_json(cfg["nursery_file"], None)
    if not isinstance(n, dict) or not isinstance(n.get("strategies"), dict):
        return base
    n.setdefault("hypotheses_tested", base["hypotheses_tested"])
    for name, d in base["strategies"].items():
        cur = n["strategies"].setdefault(name, d)
        for k, v in d.items():
            cur.setdefault(k, v)
        if cur.get("tier") not in TIERS:
            cur["tier"] = d["tier"]
    return n


def tier_of(nursery, strategy):
    s = nursery["strategies"].get(strategy or "trend")
    t = (s or {}).get("tier", "live")
    return t if t in TIERS else "live"


def alert_tier(nursery, strategy):
    """The tier as alerts treat it. A strategy the gate promoted by itself
    (risk_fraction set) is live, but its alerts keep the quarter-risk line and
    no lot size, exactly as before promotion: lot sizing is written for gold."""
    t = tier_of(nursery, strategy)
    s = nursery["strategies"].get(strategy or "trend") or {}
    return "shadow" if t == "live" and s.get("risk_fraction") else t


def bootstrap_p(rs, b=2000, seed=7):
    """One-sided bootstrap estimate of P(true average R <= 0), by resampling
    the trades. None when there are too few to say anything."""
    import random
    if len(rs) < 5:
        return None
    rnd, n, hits = random.Random(seed), len(rs), 0
    for _ in range(b):
        if sum(rnd.choice(rs) for _ in range(n)) / n <= 0:
            hits += 1
    return hits / b


def upper_bound(rs, z=1.645):
    """One-sided 95% upper bound on the average R of these trades."""
    n = len(rs)
    if n < 2:
        return float("inf")
    m = sum(rs) / n
    sd = (sum((r - m) ** 2 for r in rs) / (n - 1)) ** 0.5
    return m + z * sd / n ** 0.5


def gate(nursery, journal, cfg, now):
    """Judge every strategy on its live trades. Mutates the registry for
    demotions only; returns the Slack message."""
    lines = []
    tested = max(1, int(nursery.get("hypotheses_tested", 1)))
    alpha_search = cfg["gate_alpha"] / tested
    for name, s in sorted(nursery["strategies"].items()):
        tier = tier_of(nursery, name)
        label = s.get("label", name)
        exp = s.get("expected_avg_r")
        rs = [j["r"] for j in journal if j.get("strategy", "trend") == name and not j.get("pre_tracking")]
        if not rs:
            lines.append(f"• *{label}* ({tier}): no closed live trades yet; tested {exp:+.2f}R.")
            continue
        a = stats(rs)
        trail = rs[-cfg["gate_trailing"]:]
        t = stats(trail)
        floor = (exp or 0.0) * cfg["gate_tolerance"]
        head = (f"• *{label}* ({tier}): {a['n']} live trade{'s' if a['n'] != 1 else ''}, "
                f"avg {a['avg']:+.2f}R | last {t['n']} avg {t['avg']:+.2f}R | tested {exp:+.2f}R")
        if tier == "live":
            # Demote only when the recent trades are clearly below the floor: their
            # one-sided 95% upper bound is under it. A plain "average under the
            # floor" test would have demoted gold's trend setups 20 times over
            # 2008-26 from ordinary losing streaks, while they worked (audit, 23 Nov 2026).
            if t["n"] >= cfg["gate_demote_min_trades"] and upper_bound(trail) < floor:
                s["tier"] = "shadow"
                s.pop("risk_fraction", None)
                s.setdefault("history", []).append({
                    "when": now.isoformat(), "from": "live", "to": "shadow",
                    "why": f"last {t['n']} trades avg {t['avg']:+.3f}R, 95% upper bound {upper_bound(trail):+.3f}R, below {floor:+.3f}R"})
                lines.append(head + f"\n   :arrow_down: *Demoted to shadow.* The last {t['n']} trades average "
                             f"{t['avg']:+.2f}R, clearly under half the {exp:+.2f}R it was promoted on "
                             f"(95% upper bound {upper_bound(trail):+.2f}R). Alerts carry on, "
                             "without a size, until it earns its way back.")
            else:
                lines.append(head + " — holding.")
            continue
        p = bootstrap_p(rs, cfg["gate_bootstrap"])          # the same trades as the average it is judged on
        enough = a["n"] >= cfg["gate_promote_min_trades"]
        if enough and a["avg"] > 0 and a["avg"] >= floor and p is not None and p < cfg["gate_alpha"]:
            nxt = "live" if tier == "shadow" else "shadow"
            if nxt == "live" and name in cfg.get("auto_promote", ()):
                frac = cfg.get("shadow_risk_fraction", 0.25)
                s["tier"], s["risk_fraction"] = "live", frac
                s.setdefault("history", []).append({
                    "when": now.isoformat(), "from": "shadow", "to": "live", "risk_fraction": frac,
                    "why": f"passed the gate: {a['n']} live trades avg {a['avg']:+.3f}R, bootstrap p={p:.3f}; "
                           "pre-approved by Bradley 21 Nov 2026"})
                lines.append(head + f"\n   :arrow_up: *Promoted to live* (bootstrap p={p:.3f} < {cfg['gate_alpha']}), "
                             f"pre-approved. Alerts keep the {short_size(name, cfg) or 'quarter'} risk line. "
                             "If it later falls under half its tested edge it is demoted by itself.")
                continue
            lines.append(head + f"\n   :arrow_up: *Ready to promote to {nxt}* (bootstrap p={p:.3f} < "
                         f"{cfg['gate_alpha']}). This one is yours to make: set \"tier\": \"{nxt}\" for "
                         f"`{name}` in `{cfg['nursery_file']}`.")
        else:
            if not enough:
                why = f"{cfg['gate_promote_min_trades'] - a['n']} more closed trades needed"
            elif a["avg"] <= 0:
                why = "live average is not positive"
            elif a["avg"] < floor:
                why = f"live average is under half the tested {exp:+.2f}R"
            else:
                why = f"bootstrap p={p:.3f}, not under {cfg['gate_alpha']}" if p is not None else "too few trades to test"
            lines.append(head + f" — not yet: {why}.")
    return (":seedling: *Nursery gate*\n" + "\n".join(lines)
            + f"\n_Promotion is judged on live trades only, with a one-sided bootstrap at p<{cfg['gate_alpha']}: "
              "the rule was fixed before that data existed, so there is no multiple-testing penalty to pay. "
              f"Choosing a rule out of the {tested:,} recorded backtest searches is the part that does need the "
              f"correction, at p<{alpha_search:.6f} — which is why a candidate has to earn live evidence here "
              "instead of arriving on a backtest alone. Demotions apply themselves; promotions are yours to make, "
              f"except the ones you pre-approved ({', '.join(cfg.get('auto_promote', ())) or 'none'}), "
              "which move to live at a quarter size once they pass._")


# --------------------------------------------------------------------------
# Backtest
# --------------------------------------------------------------------------
BASELINE = "Current rules"


def simulate(F, cfg):
    st, trades, cancels = {}, [], 0
    start = next((i for i in range(len(F.h1)) if F.warm(i)), None)
    if start is None:
        raise RuntimeError("Not enough history to backtest")
    for i in range(start, len(F.h1)):
        for e in step(F, i, st, cfg):
            if e["type"] in ("exit", "stop", "target"):
                idea = e["idea"]
                trades.append({"t": datetime.fromisoformat(idea["sig_time"]), "dir": idea["dir"],
                               "grade": idea["grade"], "session": idea["session"], "r": e["r"],
                               "hours": (e["t"] - datetime.fromisoformat(idea["entry_time"])).total_seconds() / 3600})
            elif e["type"] == "cancel":
                cancels += 1
    return trades, cancels, F.close_time(start)


def simulate_ib(F, cfg):
    """Replay the inside-day setup with the live code (ib_step)."""
    st, trades = {}, []
    start = next((i for i in range(len(F.h1)) if F.warm(i)), None)
    if start is None:
        return trades
    for i in range(start, len(F.h1)):
        for e in ib_step(F, i, st, dict(cfg, inside_day=True)):
            if e["type"] in ("ib_stop", "ib_close"):
                trades.append({"t": datetime.fromisoformat(e["idea"]["sig_time"]), "dir": e["idea"]["dir"],
                               "r": e["r"], "how": e["type"]})
    return trades


def variants(cfg):
    def v(**kw):
        c = json.loads(json.dumps(cfg, default=str))
        c["breakeven_at_r"] = cfg["breakeven_at_r"]
        for k, val in kw.items():
            if k == "filters":
                c["filters"].update(val)
            else:
                c[k] = val
        return c
    return [
        (BASELINE, v()),
        ("Video's original rules", v(filters={"h4": False}, require_breakout=True, exit_mode="ha")),
        ("Without the 4H Ichimoku cloud check", v(filters={"h4_cloud": False})),
        ("+ London/NY hours only", v(filters={"session": True})),
        ("+ ADX trend strength", v(filters={"adx": True})),
        ("+ normal volatility", v(filters={"atr_band": True})),
        ("Exit: single target at +1R", v(partial_r=None, target_r=1.0)),
        ("Exit: video's opposite-colour exit", v(exit_mode="ha")),
    ]


def fmt_stats_row(name, s_is, s_oos):
    def cell(s):
        if s["n"] == 0:
            return "0 | - | - | - | -"
        pf = "inf" if s["pf"] == float("inf") else f"{s['pf']:.2f}"
        return f"{s['n']} | {s['win']:.0f}% | {s['avg']:+.2f} | {s['total']:+.1f} | {pf}"
    return f"| {name} | {cell(s_is)} | {cell(s_oos)} |"


def edge_note(s):
    """Plain-English verdict on whether the baseline has an edge."""
    if not s.get("n"):
        return "No trades."
    if s["n"] < 100:
        size = f"Only {s['n']} trades, so this is an early read, not proof."
    else:
        size = f"{s['n']} trades is a reasonable sample."
    if s["avg"] >= 0.2 and s["pf"] >= 1.5:
        verdict = "*Verdict:* a real edge so far."
    elif s["avg"] >= 0.05:
        verdict = "*Verdict:* a thin edge after costs. Trade it small, or watch it while live results build up."
    elif s["avg"] > -0.05:
        verdict = "*Verdict:* roughly break-even after costs. No proven edge yet."
    else:
        verdict = "*Verdict:* losing after costs. Don't trade it as is."
    return f"{verdict} {size}"


def backtest_report(F, cfg, h1, repo):
    first, last = h1[0]["t"], h1[-1]["t"] + H1
    rows, results = [], {}
    split = None
    for name, c in variants(cfg):
        trades, cancels, t0 = simulate(F, c)
        if split is None:
            split = t0 + (last - t0) * (1 - cfg["oos_fraction"])
        ins = [t["r"] for t in trades if t["t"] < split]
        oos = [t["r"] for t in trades if t["t"] >= split]
        results[name] = (trades, cancels, stats(ins), stats(oos), stats([t["r"] for t in trades]))
        rows.append(fmt_stats_row(name, results[name][2], results[name][3]))

    base_trades, base_cancels, b_is, b_oos, b_all = results[BASELINE]

    def breakdown(key, label_fn, trades):
        out = []
        for val in sorted({key(t) for t in trades}, key=str):
            s = stats([t["r"] for t in trades if key(t) == val])
            out.append(f"| {label_fn(val)} | {s['n']} | {s['win']:.0f}% | {s['avg']:+.2f} | {s['total']:+.1f} |")
        return out

    verdicts = []
    for name, (_, _, s_is, s_oos, _) in results.items():
        if name == BASELINE:
            continue
        if s_is["n"] == 0 or s_oos["n"] == 0:
            verdicts.append(f"- *{name}*: too few trades to judge.")
            continue
        gap = cfg["verdict_min_gain_r"]
        d_is = s_is["avg"] - b_is.get("avg", 0)
        d_oos = s_oos["avg"] - b_oos.get("avg", 0)
        nums = (f"({s_is['avg']:+.2f} / {s_oos['avg']:+.2f} vs {b_is.get('avg', 0):+.2f} / "
                f"{b_oos.get('avg', 0):+.2f}, {s_oos['n']} test trades)")
        if d_is >= gap and d_oos >= gap and s_oos["n"] >= cfg["verdict_min_trades"]:
            verdicts.append(f"- *{name}*: clearly better in both periods {nums}. Worth switching on.")
        elif d_is > 0 and d_oos > 0:
            verdicts.append(f"- *{name}*: slightly better in both periods {nums}, but too small or too few trades "
                            "to rule out luck. Keep watching.")
        elif d_is < 0 and d_oos < 0:
            verdicts.append(f"- *{name}*: worse in both periods {nums}. Leave it off.")
        else:
            verdicts.append(f"- *{name}*: mixed {nums}. No reliable edge.")

    md = [
        "# Backtest: gold Heikin Ashi trend-ride (4H-confirmed, take-profit exits)",
        "",
        f"Generated {datetime.now(UTC):%Y-%m-%d %H:%M} UTC from {len(h1):,} H1 candles "
        f"({first:%d %b %Y} to {last:%d %b %Y}). Costs: ${cfg['cost_per_trade']:.2f} per trade.",
        f"Training period: before {split:%d %b %Y}. Test period (rules never tuned on it): from {split:%d %b %Y}.",
        "",
        "**How to read this.** R is the result in multiples of the risk on each trade: +2R means you made twice what you risked. "
        "Avg R above 0 after costs means the rules made money over the period. Profit factor (PF) is gross wins ÷ gross losses; above 1.3 is decent. "
        "A filter only counts as an improvement if it helps in **both** periods.",
        "",
        "## Results",
        "",
        "| Rules | Trades | Win | Avg R | Total R | PF | Trades | Win | Avg R | Total R | PF |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
        "| | **Earlier 70%** | | | | | **Latest 30%** | | | | |",
    ] + rows + [
        "",
        "## Verdicts",
        "",
    ] + [v.replace("*", "**") for v in verdicts] + [
        "",
        "## Baseline in detail (whole period)",
        "",
        f"- Trades: {b_all.get('n', 0)} (plus {base_cancels} setups cancelled before entry)",
        f"- {edge_note(b_all).replace('*', '**')}",
    ]
    if b_all.get("n"):
        md += [
            f"- Winners: {b_all['win']:.0f}%, average win {b_all['avg_win']:+.2f}R, average loss {b_all['avg_loss']:+.2f}R",
            f"- Total: {b_all['total']:+.1f}R, profit factor {b_all['pf']:.2f}",
            f"- Biggest drop from a peak: {b_all['dd']:.1f}R; longest losing run: {b_all['streak']} trades",
            f"- Average time in a trade: {sum(t['hours'] for t in base_trades) / len(base_trades):.1f} hours",
            "",
            "| Year | Trades | Win | Avg R | Total R |", "|---|---|---|---|---|",
        ] + breakdown(lambda t: t["t"].year, lambda v: str(v), base_trades) + [
            "",
            "Grade is how many of the four context checks passed when the setup appeared "
            "(A = all four, B = two or three, C = fewer). None of them is a filter, so this "
            "table says whether the grade is worth anything.",
            "",
            "| Grade | Trades | Win | Avg R | Total R |", "|---|---|---|---|---|",
        ] + breakdown(lambda t: t["grade"], lambda v: str(v), base_trades) + [
            "",
            "| Direction | Trades | Win | Avg R | Total R |", "|---|---|---|---|---|",
        ] + breakdown(lambda t: t["dir"], lambda v: "Buy" if v == 1 else "Sell", base_trades) + [
            "",
            "| Session | Trades | Win | Avg R | Total R |", "|---|---|---|---|---|",
        ] + breakdown(lambda t: t["session"], lambda v: "London / NY" if v else "Asia / late", base_trades)

    ib_trades = simulate_ib(F, cfg)
    ib_all = stats([t["r"] for t in ib_trades])
    if ib_all.get("n"):
        ib_is = stats([t["r"] for t in ib_trades if t["t"] < split])
        ib_oos = stats([t["r"] for t in ib_trades if t["t"] >= split])
        md += [
            "",
            "## Second setup: inside-day breakout (runs separately)",
            "",
            "After a daily candle that sits inside the previous day's range: buy-stop at its high, sell-stop at its low, "
            "stop at the other side, close at the next daily close. Research round 5.",
            "",
            "| Period | Trades | Win | Avg R | Total R | PF |", "|---|---|---|---|---|---|",
            f"| Earlier 70% | {ib_is.get('n', 0)} | {ib_is.get('win', 0):.0f}% | {ib_is.get('avg', 0):+.2f} | "
            f"{ib_is.get('total', 0):+.1f} | {ib_is.get('pf', 0):.2f} |",
            f"| Latest 30% | {ib_oos.get('n', 0)} | {ib_oos.get('win', 0):.0f}% | {ib_oos.get('avg', 0):+.2f} | "
            f"{ib_oos.get('total', 0):+.1f} | {ib_oos.get('pf', 0):.2f} |",
            f"| Whole period | {ib_all['n']} | {ib_all['win']:.0f}% | {ib_all['avg']:+.2f} | {ib_all['total']:+.1f} | "
            f"{ib_all['pf']:.2f} |",
            "",
            f"- {edge_note(ib_all).replace('*', '**')}",
            f"- Biggest drop from a peak: {ib_all['dd']:.1f}R; longest losing run: {ib_all['streak']} trades",
            "",
            "| Year | Trades | Win | Avg R | Total R |", "|---|---|---|---|---|",
        ] + breakdown(lambda t: t["t"].year, lambda v: str(v), ib_trades)
    md += [
        "",
        "## Caveats",
        "- Backtest prices from Dukascopy (10-year file) or Twelve Data; live alerts use Twelve Data. OANDA can differ slightly.",
        "- Entries assume the stop order fills exactly at its level; if a candle hits both entry and stop, the stop is assumed.",
        "- No news blackout in the backtest (no historical calendar).",
        "- Past results do not guarantee future results. Not financial advice.",
        "",
    ]
    report = "\n".join(md)

    link = f"https://github.com/{repo}/blob/main/backtest.md" if repo else "backtest.md"
    if b_all.get("n"):
        slack = (":test_tube: *Backtest finished: gold Heikin Ashi strategy*\n"
                 f"{first:%b %Y} to {last:%b %Y}, costs included.\n"
                 f"*Current rules:* {b_all['n']} trades, {b_all['win']:.0f}% winners, avg *{b_all['avg']:+.2f}R* per trade, "
                 f"total {b_all['total']:+.1f}R, biggest drop {b_all['dd']:.1f}R.\n"
                 f"Test period only: {b_oos.get('n', 0)} trades, avg {b_oos.get('avg', 0):+.2f}R.\n"
                 f"{edge_note(b_all)}\n"
                 + "\n".join(verdicts)
                 + (f"\n*Inside-day setup (separate):* {ib_all['n']} trades, {ib_all['win']:.0f}% winners, "
                    f"avg *{ib_all['avg']:+.2f}R*, total {ib_all['total']:+.1f}R." if ib_all.get("n") else "")
                 + f"\nFull report: {link}")
    else:
        slack = f":test_tube: Backtest finished but the baseline produced no trades. Report: {link}"
    return report, slack


# --------------------------------------------------------------------------
# Live run
# --------------------------------------------------------------------------
def open_risk(state, cfg, sizing=None, nursery=None, skip=None, prefix="Also open on Gold"):
    """What is actually on the table right now, across strategies.

    Reports CURRENT risk, not the risk the trade opened with: once take-profit
    1 moves the stop to entry the remainder cannot lose, so it counts as zero.
    That is the number worth knowing before taking another setup. A candidate
    strategy is excluded because it is tracked and never traded, and a shadow
    one counts as zero because it carries no size.
    """
    rows = (("idea", "trend", "trend", 1.0),
            ("ib", "inside_day", "inside-day", cfg.get("inside_day_risk_mult", 1.0)),
            ("h4", "h4_trend", "4-hour", 1.0))
    parts, total, pending = [], 0.0, 0
    for key, name, label, mult in rows:
        p = state.get(key)
        if key == skip or not p or not p.get("dir"):
            continue
        tier = tier_of(nursery, name) if nursery else "live"
        if tier == "candidate":
            continue
        if tier == "shadow":
            mult = 0.0
        side = side_word(p["dir"])
        if not p.get("triggered"):
            pending += 1
            parts.append(f"{label} {side} order waiting")
            continue
        risk = p.get("risk") or 0
        rem = 0.0
        if risk:
            rem = (1 - p.get("done", 0.0)) * abs(p["entry"] - p["stop"]) / risk * mult
        total += rem
        parts.append(f"{label} {side}, " + ("no risk left (stop at entry)" if rem < 0.005 else f"{rem:.2f}R at risk"))
    if not parts:
        return None
    pct = ""
    if total and sizing and sizing.get("risk_pct"):
        pct = f", about {total * sizing['risk_pct']:.2f}% of the account"
    tail = f" · {total:.2f}R at risk in total{pct}" if total and len(parts) > 1 else (pct if total else "")
    return f"_{prefix}: {' · '.join(parts)}{tail}_"


def status_message(F, st, cfg, now):
    i = len(F.h1) - 1
    last = F.h1[i]
    dc = F.daily_ctx(i)
    col = "green" if bull(F.ha[i]) else ("red" if bear(F.ha[i]) else "flat")
    trend = {1: "up", -1: "down", 0: "unclear"}[dc["trend"]] if dc else "unknown"
    lv = ", ".join(px(L) for L in (dc["levels"] if dc else [])) or "none"
    a = F.adx[i]
    hk = F.h4_idx[i]
    h4c = "green" if hk >= 0 and bull(F.h4_ha[hk]) else "red"
    pct = F.atr_pct[i]
    idea = st.get("idea")
    if idea:
        idea_txt = (f"{side_word(idea['dir'])} | entry {px(idea['entry'])} | stop {px(idea['stop'])} | "
                    f"{'in the trade' if idea['triggered'] else 'waiting for entry'}")
    else:
        idea_txt = "none"
    ib = st.get("ib")
    if ib:
        ib_txt = (f"{side_word(ib['dir'])} from {px(ib['entry'])}, stop {px(ib['stop'])}" if ib["triggered"]
                  else f"orders at {px(ib['hi'])} / {px(ib['lo'])}, waiting")
    else:
        ib_txt = "none"
    cloud = {1: "above", -1: "below", 0: "inside"}[F.h4_cloud[hk]] if hk >= 0 else "unknown"
    return (":satellite_antenna: *Gold signals: status check*\n"
            f"Last 1H candle: closed {uk_day(last['t'] + H1)} UK at {px(last['c'])}, Heikin Ashi {col}\n"
            f"Daily trend: *{trend}* | 4-hour candles: {h4c}, price {cloud} the cloud | ADX {a:.0f} | "
            f"volatility rank {pct:.0f}%\n"
            f"Daily levels: {lv}\n"
            f"Active trend setup: {idea_txt}\n"
            f"Active inside-day setup: {ib_txt}\n"
            + ((open_risk(st, cfg, prefix="Open on Gold") or "_Open on Gold: nothing_") + "\n")
            + "Data and Slack are working.")


def relabel(msg, cfg):
    """Alerts are written for gold; another market swaps its own name in."""
    name = cfg.get("market_name")
    if not name:
        return msg
    return (msg.replace("Gold (XAUUSD)", f"{name} ({cfg['market_ticker']})")
               .replace("XAUUSD", cfg["market_ticker"]).replace("Gold", name))


def market_cfg(key):
    m = CONFIG["markets"][key]
    cfg = dict(CONFIG, **m["cfg"])
    cfg.update(symbol=m["symbol"], market_name=m["name"], market_ticker=m["ticker"])
    return cfg


# research/round11_noise_30.py check: 2,242 trades 2011-2026 on 09:30 candles at 1 bp
NOISE_EXPECTED_R, NOISE_EXPECTED_WIN, NOISE_EXPECTED_N = 0.074, 44, 2242


def cash_session_bars(bars, now):
    """QQQ-style hourly candles (09:30 ... 15:30 New York), complete sessions
    only: seven candles, the last one closed by `now`."""
    days = {}
    for b in bars:
        x = b["t"].astimezone(NY)
        mins = x.hour * 60 + x.minute
        if x.weekday() < 5 and 570 <= mins < 960:
            days.setdefault(x.date(), []).append(b)
    out = []
    for d in sorted(days):
        gs = sorted(days[d], key=lambda b: b["t"])
        last_close = datetime(d.year, d.month, d.day, 16, 0, tzinfo=NY).astimezone(UTC)
        if len(gs) == 7 and last_close <= now:
            out += gs
    return out


def noise_trades(bars, cost_bps, look=14):
    """Zarattini, Aziz & Barbon's noise area on hourly cash-session candles.
    The band is the session open (or the previous close, whichever is further)
    +/- the average move from the open at that hour over the last `look`
    sessions. An hourly close outside the band enters at the next open; a close
    back inside (or through the other side) exits at the next open; anything
    open is closed at the session's last close. research/round11_noise_30.py
    checks this against the research implementation."""
    sessions = []
    for b in bars:
        k = b["t"].astimezone(NY).date()
        if not sessions or sessions[-1][0] != k:
            sessions.append((k, []))
        sessions[-1][1].append(b)
    out, hist, prev_close = [], [], None
    for _k, sb in sessions:
        o = sb[0]["o"]
        if len(hist) >= look and prev_close:
            up_ref, dn_ref = max(o, prev_close), min(o, prev_close)
            pos = 0
            for h in range(len(sb) - 1):
                vals = [m[h] for m in hist[-look:] if len(m) > h]
                if len(vals) < look // 2:
                    continue
                sig = sum(vals) / len(vals)
                c = sb[h]["c"]
                want = 1 if c > up_ref * (1 + sig) else -1 if c < dn_ref * (1 - sig) else 0
                if pos and want != pos:
                    out.append(dict(cur, exit=sb[h + 1]["o"], t_exit=sb[h + 1]["t"]))
                    pos = 0
                if not pos and want:
                    pos = want
                    cur = {"d": want, "entry": sb[h + 1]["o"], "t": sb[h + 1]["t"], "sigma": sig}
            if pos:
                out.append(dict(cur, exit=sb[-1]["c"], t_exit=sb[-1]["t"] + timedelta(minutes=30)))
        hist.append([abs(x["c"] / o - 1) for x in sb])
        prev_close = sb[-1]["c"]
    for t in out:
        cost = cost_bps * 1e-4 * t["entry"]
        t["r"] = ((t["exit"] - t["entry"]) * t["d"] - cost) / (t["sigma"] * t["entry"])
        t["bps"] = (t["exit"] / t["entry"] - 1) * t["d"] * 1e4 - cost_bps
    return out


def run_noise(state, journal, bars_raw, now, cfg=None):
    """Journal the noise-area trades closed since the last run. Silent: the
    candidate tier never alerts. The first run only sets the starting point."""
    nc = (cfg or CONFIG)["noise"]
    trades = noise_trades(cash_session_bars(bars_raw, now), nc["cost_bps"], nc["look"])
    st = state.setdefault("noise", {})
    if "last_exit" not in st:
        st["last_exit"] = max((t["t_exit"] for t in trades), default=now).isoformat()
        return 0
    new = [t for t in trades if t["t_exit"].isoformat() > st["last_exit"]]
    for t in new:
        journal.append({"sig_time": t["t"].isoformat(), "entry_time": t["t"].isoformat(),
                        "exit_time": t["t_exit"].isoformat(), "dir": t["d"], "grade": None,
                        "entry": round(t["entry"], 2), "exit": round(t["exit"], 2),
                        "r": round(t["r"], 3), "how": "noise_exit", "strategy": nc["strategy"]})
        st["last_exit"] = t["t_exit"].isoformat()
    return len(new)


# research/round12_ibs_live_check.py: S&P 500, Nasdaq 100, Dow and Russell 2000
# cash sessions 2011-2026, 1 bp costs, no financing, R = 25-day average range.
IBS_EXPECTED_R, IBS_EXPECTED_WIN, IBS_EXPECTED_N = 0.478, 72, 616
# research/round16_eth_checks.py, realistic version: 24/7 data, weekday signals, 8 bp
ETH_IB_EXPECTED_WIN = 50


def td_daily(api_key, symbol, n):
    """Daily candles, oldest first. For a US ETF a daily candle is the cash
    session, which is what the IBS research used. Includes today's candle
    while the session is still running; ibs_sessions() drops it."""
    params = {"symbol": symbol, "interval": "1day", "outputsize": n,
              "timezone": "America/New_York", "order": "ASC", "apikey": api_key}
    data = _get_json("https://api.twelvedata.com/time_series?" + urllib.parse.urlencode(params))
    if data.get("status") != "ok":
        raise RuntimeError(f"Twelve Data error: {data.get('code')} {data.get('message')}")
    bars = []
    for v in data["values"]:
        d = datetime.strptime(v["datetime"][:10], "%Y-%m-%d")
        bars.append({"t": d.replace(tzinfo=UTC), "o": float(v["open"]), "h": float(v["high"]),
                     "l": float(v["low"]), "c": float(v["close"])})
    bars.sort(key=lambda b: b["t"])
    return bars


def ibs_sessions(bars, now):
    """Complete sessions only: a candle counts once its 16:00 New York close
    (plus 5 minutes for the feed to settle) has passed."""
    out = []
    for b in bars:
        d = b["t"].date()
        close = datetime(d.year, d.month, d.day, 16, 0, tzinfo=NY).astimezone(UTC)
        if close + timedelta(minutes=5) <= now:
            out.append(dict(b, t_close=close))
    return out


def ibs_trades(days, cost_bps, include_open=False, sma200=False):
    """IBS band reversion (research round 12, M8). Long at the close when the
    close is below the 10-day highest high minus 2.5 x the 25-day average
    range and IBS = (close - low) / (high - low) < 0.3; out at the first close
    above the previous day's high. No stop. 1R = the 25-day average range at
    entry, the rule's own unit. With include_open, a trade still open at the
    last session is returned too, with t_exit None. With sma200, signals are
    only taken when the close is at or above the 200-session average (research
    round 20, A3: the near miss tracked as the us_ibs_200 candidate)."""
    out, i = [], 25
    while i < len(days):
        hi10 = max(d["h"] for d in days[i - 9:i + 1])
        ar = sum(d["h"] - d["l"] for d in days[i - 24:i + 1]) / 25
        c = days[i]
        rng = c["h"] - c["l"]
        trend_ok = not sma200 or (i >= 200 and c["c"] >= sum(d["c"] for d in days[i - 199:i + 1]) / 200)
        if rng > 0 and ar > 0 and trend_ok and c["c"] < hi10 - 2.5 * ar and (c["c"] - c["l"]) / rng < 0.3:
            sig = {"t": c["t_close"], "d": 1, "entry": c["c"], "high": c["h"], "ar": ar,
                   "ibs": (c["c"] - c["l"]) / rng, "depth": (hi10 - c["c"]) / ar}
            j = i + 1
            while j < len(days) and days[j]["c"] <= days[j - 1]["h"]:
                j += 1
            if j >= len(days):
                if include_open:
                    out.append(dict(sig, t_exit=None, exit=None, held=len(days) - 1 - i,
                                    exit_above=days[-1]["h"]))
                break                       # still open: journalled once it closes
            x = days[j]
            cost = cost_bps * 1e-4 * c["c"]
            out.append(dict(sig, t_exit=x["t_close"], exit=x["c"], held=j - i,
                            r=(x["c"] - c["c"] - cost) / ar,
                            bps=(x["c"] / c["c"] - 1) * 1e4 - cost_bps))
            i = j + 1
            continue
        i += 1
    return out


IBS_NAMES = {"SPY": ("S&P 500", "US500"), "QQQ": ("Nasdaq 100", "US100"),
             "DIA": ("Dow", "US30"), "IWM": ("Russell 2000", "US2000")}


def ibs_alert(kind, t, symbol, tier, now, cfg):
    """Slack text for an IBS entry or exit: one line to act on, plus short notes.
    Never sized: the rule has no stop, so there is no risk distance to size from."""
    name, cfd = IBS_NAMES.get(symbol, (symbol, symbol))
    lead = [cfg["slack_mention"]] if cfg.get("slack_mention") else []
    days = f"{t['held']} day{'s' if t['held'] != 1 else ''}" if kind != "entry" else ""
    if not cfg.get("confirmed_only"):
        if kind == "entry":
            lead.append(f"*BUY {name} ({cfd})* · Entry {px(t['entry'])} (the close) · No stop · "
                        f"Exit on a daily close above {px(t['exit_above'])}")
        else:
            lead.append(f"*{name} ({cfd}) · Close your BUY at {px(t['exit'])}* (bought {px(t['entry'])}) · "
                        f"{t['bps'] / 100:+.2f}% in {days}. Not a new sell.")
        lines = [" ".join(lead)]
        if kind == "entry":
            lines.append("_The exit level moves each day to the previous day's high. We'll post when to sell._")
    elif kind == "entry":
        lead.append(f"## {name} ({cfd}) · BUY\n"
                    f"Buy now, near the close at *{px(t['entry'])}*.\n"
                    "*Stop loss:* none. This strategy buys short dips and waits for the bounce.\n"
                    f"*Exit:* we'll post when a daily close finishes above *{px(t['exit_above'])}*.\n"
                    "-# The exit level moves each day to the previous day's high.")
        lines = ["\n".join(lead)]
    else:
        lead.append(f"## {name} ({cfd}) · close your BUY\n"
                    f"Close the buy from {px(t['entry'])} at about *{px(t['exit'])}*: *{t['bps'] / 100:+.2f}%* after {days}.\n"
                    "-# This exits the rebound trade. It is not a new sell.")
        lines = ["\n".join(lead)]
    if tier == "shadow" and kind == "entry":
        sug = short_size(cfg["ibs"]["strategy"], cfg)
        if sug:
            if cfg.get("confirmed_only"):
                lines[0] = add_field(lines[0], f"*Risk:* {sug} of your account per {px(t['ar'])} points")
            else:
                lines.append(f"_Risk {sug} of your account per {px(t['ar'])} points._")
    happened = t["t"] if kind == "entry" else t["t_exit"]
    lag_h = (now - happened).total_seconds() / 3600
    if lag_h > 1:
        lines.append(late_line(happened, now, "the close of"))
    return Msg("\n".join(lines), cfg["ibs"]["strategy"])


# --------------------------------------------------------------------------
# Near-miss candidates (research rounds 11, 13, 32 and 33; round 13's Bitcoin
# IBS dip was left out: in R, with no stop, it averages -0.10R). Ideas that were
# positive in every period of the research but missed its pass mark. They are
# run forward on live prices the bot already fetches, journalled silently as
# candidates and shown only in the staff channel, so live trades decide.
# 1R for the time-based ones is the 25-day average daily range at entry, the
# unit the US index rebounds use.
# --------------------------------------------------------------------------
def utc_days(h1, now):
    """Complete UTC calendar days from hourly candles (Bitcoin trades all week)."""
    days = {}
    for b in h1:
        d = b["t"].date()
        x = days.get(d)
        if x is None:
            days[d] = dict(b, t_close=datetime(d.year, d.month, d.day, tzinfo=UTC) + timedelta(days=1))
        else:
            x["h"], x["l"], x["c"] = max(x["h"], b["h"]), min(x["l"], b["l"]), b["c"]
    return [days[d] for d in sorted(days) if days[d]["t_close"] <= now]


def _avg_range_at(days, t, n=25):
    """The n-day average range of the days that closed before t."""
    past = [d for d in days if d["t_close"] <= t][-n:]
    return sum(d["h"] - d["l"] for d in past) / len(past) if len(past) == n else None


def btc_monday_trades(h1, now, cost_bps=5.0):
    """Round 11 L4 (Concretum): long Bitcoin from Sunday 19:00 New York for 24 hours."""
    idx = {b["t"]: b for b in h1}
    days = utc_days(h1, now)
    out = []
    for b in h1:
        tn = b["t"].astimezone(NY)
        if tn.weekday() == 6 and tn.hour == 19:
            x = idx.get(b["t"] + 23 * H1)
            ar = _avg_range_at(days, b["t"])
            if x and ar and x["t"] + H1 <= now:
                out.append({"t": b["t"], "t_exit": x["t"] + H1, "d": 1, "entry": b["o"], "exit": x["c"],
                            "r": (x["c"] - b["o"] - cost_bps * 1e-4 * b["o"]) / ar})
    return out


def gold_fix_trades(h1, now, cost_bps=1.75):
    """Round 11 L5 (Bell): long gold from the 15:00 London candle's open (the PM
    fix) to the close of the 10:00 London candle next morning (the AM fix)."""
    daily = [dict(d, t_close=d["end"]) for d in aggregate(h1, trading_day, day_end)]
    out, i, n = [], 0, len(h1)
    while i < n:
        t = h1[i]["t"].astimezone(UK)
        if t.hour == 15 and t.weekday() < 5:
            j = i + 1
            while j < n and not (h1[j]["t"].astimezone(UK).hour == 10 and h1[j]["t"] > h1[i]["t"] + 12 * H1):
                j += 1
            ar = _avg_range_at(daily, h1[i]["t"])
            if j < n and h1[j]["t"] - h1[i]["t"] < timedelta(days=4) and ar and h1[j]["t"] + H1 <= now:
                e, x = h1[i]["o"], h1[j]["c"]
                out.append({"t": h1[i]["t"], "t_exit": h1[j]["t"] + H1, "d": 1, "entry": e, "exit": x,
                            "r": (x - e - cost_bps * 1e-4 * e) / ar})
                i = j
        i += 1
    return out


def skipped_trend_trades(h1, cfg, now):
    """Round 32 S2: trend setups the live rules skip because a trade is already
    open (or closes on that candle), each run on its own through step()."""
    F = Features(h1, cfg)
    close = ("exit", "stop", "target")
    st, out = {}, []
    for i in range(len(h1)):
        if not F.warm(i):
            continue
        evs = step(F, i, st, cfg)
        if any(e["type"] == "signal" for e in evs):
            continue
        if not (any(e["type"] in close for e in evs) or (st.get("idea") and st["idea"]["triggered"])):
            continue
        for d in (1, -1):
            sg = evaluate(F, i, d, cfg, None)
            if not sg:
                continue
            risk = sg["risk"]
            idea = {"dir": d, "entry": round(sg["entry"], 2), "stop": round(sg["stop"], 2), "risk": round(risk, 4),
                    "triggered": False, "age": 0,
                    "partial": round(sg["entry"] + d * cfg["partial_r"] * risk, 2) if cfg["partial_r"] else None,
                    "target": round(sg["entry"] + d * cfg["target_r"] * risk, 2) if cfg["target_r"] else None,
                    "sig_time": sg["t_close"].isoformat(), "strategy": "skipped"}
            sst = {"idea": dict(idea)}
            for j in range(i + 1, len(h1)):
                done = False
                for e in step(F, j, sst, cfg):
                    if (e.get("idea") or {}).get("sig_time") != idea["sig_time"]:
                        continue
                    if e["type"] in close:
                        out.append({"t": sg["t_close"], "t_exit": e["t"], "d": d, "entry": idea["entry"],
                                    "exit": e["price"], "r": e["r"]})
                        done = True
                    elif e["type"] == "cancel":
                        done = True
                cur = sst.get("idea")
                if done or not cur or cur.get("sig_time") != idea["sig_time"]:
                    break
            break
    return out


def gold_m15_trades(m15, h1, now, cfg=None):
    """Round 33 F2: the live trend rules with the trigger on 15-minute candles,
    taken only when the last closed 1-hour Heikin Ashi candle agrees. The daily
    and 4-hour context come from the hourly candles (one 15-minute fetch is only
    ~54 days, short of the 60 daily candles the trend needs); they are the same
    candles grouped the same way. signals.H1 is the trigger candle's length in
    the shared code, so it is 15 minutes for this replay only."""
    global H1
    cfg = cfg or CONFIG
    m15 = [b for b in m15 if b["t"] + timedelta(minutes=15) <= now and market_open(b["t"])]
    h1 = closed_h1(h1, now)
    if len(m15) < 200 or len(h1) < 500:
        return []
    saved, H1 = H1, timedelta(minutes=15)
    try:
        F = Features(m15, cfg)
        F.daily = aggregate(h1, trading_day, day_end)
        F.h4 = aggregate(h1, h4_key, h4_end)
        F.h4_ha, F.h4_cloud, F._dctx = heikin_ashi(F.h4), ichimoku_cloud_dir(F.h4), {}
        hh = heikin_ashi(h1)
        h1_end = [b["t"] + timedelta(hours=1) for b in h1]
        dj = hj = k = -1
        last = []
        for i, b in enumerate(m15):
            close = b["t"] + timedelta(minutes=15)
            while dj + 1 < len(F.daily) and F.daily[dj + 1]["end"] <= close:
                dj += 1
            while hj + 1 < len(F.h4) and F.h4[hj + 1]["end"] <= close:
                hj += 1
            while k + 1 < len(h1) and h1_end[k + 1] <= close:
                k += 1
            F.d_idx[i], F.h4_idx[i] = dj, hj
            last.append(k)
        st_, out = {}, []
        for i in range(len(m15)):
            if not F.warm(i):
                continue
            before = dict(st_["idea"]) if st_.get("idea") else None
            for e in step(F, i, st_, cfg):
                if e["type"] == "signal":
                    x = hh[last[i]] if last[i] >= 0 else None
                    d = e["idea"]["dir"]
                    if not x or not ((x["c"] > x["o"]) if d == 1 else (x["c"] < x["o"])):
                        st_["idea"] = before if before and not before.get("triggered") else None
                elif e["type"] in ("exit", "stop", "target"):
                    out.append({"t": datetime.fromisoformat(e["idea"]["sig_time"]), "t_exit": e["t"],
                                "d": e["idea"]["dir"], "entry": e["idea"]["entry"], "exit": e["price"], "r": e["r"]})
        return out
    finally:
        H1 = saved


NEAR_MISS = {   # strategy: (how, market or None for gold, trades function)
    "btc_skipped": ("skipped_close", "btc", lambda h1, now: skipped_trend_trades(h1, market_cfg("btc"), now)),
    "btc_monday": ("time_exit", "btc", btc_monday_trades),
    "gold_fixes": ("time_exit", None, gold_fix_trades),
}


def journal_new(slot, journal, trades, strategy, how, now, symbol=None):
    """Journal trades closed since the last run. The first run only sets the
    starting point, so history is never journalled as if it were live."""
    if "last_exit" not in slot:
        slot["last_exit"] = max((t["t_exit"] for t in trades), default=now).isoformat()
        return 0
    new = sorted((t for t in trades if t["t_exit"].isoformat() > slot["last_exit"]), key=lambda t: t["t_exit"])
    for t in new:
        j = {"sig_time": t["t"].isoformat(), "entry_time": t["t"].isoformat(),
             "exit_time": t["t_exit"].isoformat(), "dir": t.get("d", 1), "grade": None,
             "entry": round(t["entry"], 2), "exit": round(t["exit"], 2),
             "r": round(t["r"], 3), "how": how, "strategy": strategy}
        if symbol:
            j["symbol"] = symbol
        journal.append(j)
        slot["last_exit"] = t["t_exit"].isoformat()
    return len(new)


def run_near_misses(state, journal, now, bars, cfg=None):
    """Track the near-miss candidates on the candles this run already fetched
    (bars: {None: gold hourly, "btc": Bitcoin hourly}). Never alerts members,
    and a failure never stops anything else."""
    cfg = cfg or CONFIG
    if not cfg.get("near_misses", True):
        return
    nst = state.setdefault("near_miss", {})
    if bars.get("m15") and bars.get(None):
        try:
            journal_new(nst.setdefault("gold_m15", {}), journal, gold_m15_trades(bars["m15"], bars[None], now, cfg),
                        "gold_m15", "m15_close", now)
        except Exception as e:  # noqa: BLE001 - tracking must never stop the alerts
            print(f"ERROR (near miss gold_m15): {e}", file=sys.stderr)
    for name, (how, market, fn) in NEAR_MISS.items():
        h1 = bars.get(market)
        if not h1:
            continue
        try:
            if market is None:
                h1 = closed_h1(h1, now)
            else:
                h1 = [b for b in h1 if b["t"] + H1 <= now]
            journal_new(nst.setdefault(name, {}), journal, fn(h1, now), name, how, now)
        except Exception as e:  # noqa: BLE001 - tracking must never stop the alerts
            print(f"ERROR (near miss {name}): {e}", file=sys.stderr)


def gap_fill_trades(sessions):
    """Round 13 N7 (Reddit catalogue #12): after three sessions where session 3's
    low is above session 1's high, session 2's low below session 3's low and its
    high above session 1's high, buy the next open if it gaps below session 3's
    low. Out at the first close at or above session 3's low, or a close below
    entry - 5 x ATR(14). 1R = the 25-day average range."""
    out, i = [], 25
    days = sessions
    tr = [None] + [max(days[k]["h"], days[k - 1]["c"]) - min(days[k]["l"], days[k - 1]["c"]) for k in range(1, len(days))]
    while i < len(days) - 1:
        c1, c2, c3, nx = days[i - 2], days[i - 1], days[i], days[i + 1]
        if c3["l"] > c1["h"] and c2["l"] < c3["l"] and c2["h"] > c1["h"] and nx["o"] < c3["l"]:
            atr = sum(tr[i - 13:i + 1]) / 14
            ar = sum(d["h"] - d["l"] for d in days[i - 24:i + 1]) / 25
            entry, j, x = nx["o"], i + 1, None
            while j < len(days):
                if days[j]["c"] >= c3["l"] or days[j]["c"] < entry - 5 * atr:
                    x = days[j]
                    break
                j += 1
            if x is None:
                break                                # still open
            out.append({"t": nx["t_close"] - timedelta(hours=6, minutes=30), "t_exit": x["t_close"], "d": 1,
                        "entry": entry, "exit": x["c"], "r": (x["c"] - entry - 1e-4 * entry) / ar})
            i = j + 1
            continue
        i += 1
    return out


def journal_ibs_200(state, journal, symbol, sessions, now, ic):
    """The 200-day variant (silent candidate us_ibs_200): journal its closed
    trades so live results can be compared with the base rule. Never alerts."""
    st = state.setdefault("ibs", {}).setdefault(symbol, {})
    closed = [t for t in ibs_trades(sessions, ic["cost_bps"], sma200=True) if t["t_exit"] is not None]
    if "v200_last_exit" not in st:
        st["v200_last_exit"] = max((t["t_exit"] for t in closed), default=now).isoformat()
        return
    for t in [t for t in closed if t["t_exit"].isoformat() > st["v200_last_exit"]]:
        journal.append({"sig_time": t["t"].isoformat(), "entry_time": t["t"].isoformat(),
                        "exit_time": t["t_exit"].isoformat(), "dir": 1, "grade": None,
                        "entry": round(t["entry"], 2), "exit": round(t["exit"], 2),
                        "r": round(t["r"], 3), "how": "ibs_exit", "strategy": "us_ibs_200",
                        "symbol": symbol})
        st["v200_last_exit"] = t["t_exit"].isoformat()


def run_ibs(state, journal, symbol, bars_raw, now, cfg=None, nursery=None):
    """Journal the IBS trades on one US ETF closed since the last run, and
    alert entries and exits unless the strategy is a silent candidate. The
    first run for a symbol only sets the starting point, so history is never
    journalled or alerted as if it were live. Returns Slack messages."""
    cfg = cfg or CONFIG
    ic = cfg["ibs"]
    sessions = ibs_sessions(bars_raw, now)
    trades = ibs_trades(sessions, ic["cost_bps"], include_open=True)
    journal_ibs_200(state, journal, symbol, sessions, now, ic)
    if symbol in ("SPY", "QQQ", "DIA") and cfg.get("near_misses", True):   # round 13 N7's three indices
        try:
            journal_new(state.setdefault("near_miss", {}).setdefault(f"gap_fill_{symbol}", {}), journal,
                        gap_fill_trades(sessions), "us_gap_fill", "gap_exit", now, symbol)
        except Exception as e:  # noqa: BLE001
            print(f"ERROR (gap fill {symbol}): {e}", file=sys.stderr)
    closed = [t for t in trades if t["t_exit"] is not None]
    open_t = trades[-1] if trades and trades[-1]["t_exit"] is None else None
    st = state.setdefault("ibs", {}).setdefault(symbol, {})
    if "last_exit" not in st:
        st["last_exit"] = max((t["t_exit"] for t in closed), default=now).isoformat()
        # a trade already open when tracking starts is never alerted: it is old news
        st["alerted"] = open_t["t"].isoformat() if open_t else ""
        st["start"] = now.isoformat()
        return []
    st.setdefault("start", now.isoformat())   # state saved before "start" existed
    if open_t and open_t["t"] < datetime.fromisoformat(st["start"]) and open_t["t"].isoformat() > st.get("alerted", ""):
        st["alerted"] = open_t["t"].isoformat()   # opened before tracking began: not alerted
    tier = alert_tier(nursery, ic["strategy"]) if nursery else "candidate"
    msgs = []
    start = datetime.fromisoformat(st["start"])
    for t in [t for t in closed if t["t_exit"].isoformat() > st["last_exit"]]:
        j = {"sig_time": t["t"].isoformat(), "entry_time": t["t"].isoformat(),
             "exit_time": t["t_exit"].isoformat(), "dir": 1, "grade": None,
             "entry": round(t["entry"], 2), "exit": round(t["exit"], 2),
             "r": round(t["r"], 3), "how": "ibs_exit", "strategy": ic["strategy"],
             "symbol": symbol}
        if t["t"] < start:
            j["pre_tracking"] = True     # bought before tracking began: members never saw it
        journal.append(j)
        st["last_exit"] = t["t_exit"].isoformat()
        # only exits of entries members were sent; "alerted" also marks a trade that
        # was already open when tracking began, which was never posted
        if tier != "candidate" and st.get("alerted") == t["t"].isoformat() and t["t"] >= start:
            m = ibs_alert("exit", t, symbol, tier, now, cfg)
            m.thread = (f"{symbol}|us_ibs|{t['t'].isoformat()}", "close")
            msgs.append(m)
    if open_t and tier != "candidate" and open_t["t"].isoformat() > st.get("alerted", ""):
        age_h = (now - open_t["t"]).total_seconds() / 3600
        if age_h > cfg.get("max_setup_age_hours", 1e9):
            if st.get("skipped") != open_t["t"].isoformat():
                st["skipped"] = open_t["t"].isoformat()
                name = IBS_NAMES.get(symbol, (symbol,))[0]
                msgs.append(Msg(f":fast_forward: *US index dip on {name} not posted:* the {uk_day(open_t['t'])} UK close "
                                f"was only checked {age_h:.0f}h later, too late to buy at the close. "
                                "The trade is still tracked in the journal.", "reports"))
        else:
            m = ibs_alert("entry", open_t, symbol, tier, now, cfg)
            m.thread = (f"{symbol}|us_ibs|{open_t['t'].isoformat()}", "open")
            msgs.append(m)
            st["alerted"] = open_t["t"].isoformat()
    return msgs


def short_size(strategy, cfg=None):
    """'0.30%': a quarter of the round 19 risk-parity size, for shadow alerts."""
    cfg = cfg or CONFIG
    full = (cfg.get("parity_risk_pct") or {}).get(strategy)
    return f"{full * cfg.get('shadow_risk_fraction', 0.25):.2f}%" if full is not None else ""


_SIMILAR = {}


def similar_bucket(strategy, idea, table):
    """The group a new setup belongs to in data/similar_setups.json. Groups were
    fixed before the table was built and kept coarse so each holds enough trades."""
    s = (table.get("strategies") or {}).get(strategy) or {}
    kind = s.get("kind")
    if kind == "dir_grade":
        return f"{side_word(idea['dir'])}, grade {idea.get('grade')}"
    if kind == "range_atr" and idea.get("range_atr") is not None:
        return "tight inside day" if idea["range_atr"] < s["threshold"] else "wide inside day"
    if kind == "depth":
        return "deep dip" if idea["depth"] >= s["threshold"] else "moderate dip"
    return None


def history_line(strategy, idea, cfg=None):
    """One line: how setups like this one did, next to all setups of the same
    strategy, and whether the difference means anything. None if unknown."""
    cfg = cfg or CONFIG
    path = cfg.get("similar_file")
    if not path:
        return None
    if path not in _SIMILAR:
        _SIMILAR[path] = load_json(path, {})
    table = _SIMILAR[path]
    s = (table.get("strategies") or {}).get(strategy)
    if not s:
        return None
    b = similar_bucket(strategy, idea, table)
    g, a = s["buckets"].get(b), s["all"]
    unit = "bp" if s.get("unit") == "bp" else "R"
    fmt = (lambda v: f"{v:+.0f} bp") if unit == "bp" else (lambda v: f"{v:+.2f}R")
    head = f"all {s['label']}: {a['win']:.0f}% of {a['n']:,} won, avg {fmt(a['avg'])}"
    if not g or g["n"] < 30:
        return f":abacus: _History: {head}._"
    verdict = "No real difference from the rest"
    rest = g.get("rest")
    if rest and rest["n"] > 1:
        # Welch t on the average result: what a trade earns matters more than how often it wins
        se = (g["sd"] ** 2 / g["n"] + rest["sd"] ** 2 / rest["n"]) ** 0.5
        z = (g["avg"] - rest["avg"]) / se if se else 0.0
        if abs(z) >= 1.96:
            verdict = (f"{'Better' if z > 0 else 'Worse'} than the rest at p<0.05, but this is one of "
                       f"{len(s['buckets'])} groups found by looking at the same history, so treat it as a hint")
    return (f":abacus: _History: setups like this ({b}) won {g['win']:.0f}% of {g['n']:,} times, "
            f"avg {fmt(g['avg'])}; {head}. {verdict}._")


def ibs_due(state, now, cfg=None):
    """The ETFs whose daily candle closed today and has not been checked yet.
    All of them come due together in the first run after 16:05 New York, so
    an entry or exit is alerted within minutes of the close, not hours."""
    cfg = cfg or CONFIG
    ny = now.astimezone(NY)
    if ny.weekday() >= 5 or (ny.hour, ny.minute) < (16, 5):
        return []
    today = ny.date().isoformat()
    st = state.get("ibs", {})
    return [s for s in cfg["ibs"]["symbols"] if (st.get(s) or {}).get("checked") != today]


def run_ibs_due(state, journal, now, api_key, nursery, fetch=None, sleep=None):
    """Fetch and replay every ETF that is due. Twelve Data's free plan allows 8
    calls a minute and this run has already used about 4, so with more than
    one ETF due it waits a minute first. A failure never stops the alerts."""
    fetch = fetch or (lambda sym: td_daily(api_key, sym, CONFIG["ibs"]["bars"]))
    sleep = sleep or time.sleep
    ist = state.setdefault("ibs", {})
    due = ibs_due(state, now)
    msgs = []
    if len(due) > 1:
        sleep(61)
    for sym in due:
        try:
            msgs += run_ibs(state, journal, sym, fetch(sym), now, CONFIG, nursery)
            ist.setdefault(sym, {})["checked"] = now.astimezone(NY).date().isoformat()
            ist["fail_count"] = 0
        except Exception as e:  # noqa: BLE001 - tracking must never stop the alerts
            print(f"ERROR (ibs {sym}): {e}", file=sys.stderr)
            ist["fail_count"] = ist.get("fail_count", 0) + 1
            if ist["fail_count"] == CONFIG["fail_alert_after"]:
                msgs.append(f":warning: US index tracking (IBS) failed {ist['fail_count']} times in a row: {e}")
    return msgs


def verify_run(state, now, cfg=None):
    """Run about a minute after each hourly run: did it run on time, process
    the latest candle for each market, check the US ETFs after their close,
    and deliver every Slack post? Returns a list of problems (empty if fine)."""
    cfg = cfg or CONFIG
    lr = state.get("last_run") or {}
    problems = []
    started = datetime.fromisoformat(lr.get("hour_first") or lr["started"]) if lr.get("started") else None
    # The verify step runs straight after its own run. A run started by hand just
    # before the hour has its verify land after it; judge that run by its own hour,
    # not the next one, which hasn't had its run yet (false alarm, 3 Dec 2026 13:58).
    this_run = datetime.fromisoformat(lr["started"]) if lr.get("started") else None
    ref = this_run if this_run and timedelta(0) <= now - this_run < timedelta(minutes=10) else now
    hour = ref.replace(minute=0, second=0, microsecond=0)
    if started is None or started < hour - timedelta(minutes=5):
        problems.append(f"no run has started since {uk_hm(hour)} UK" + (f" (last one {uk_day(started)} UK)" if started else ""))
        run_hour = hour
    else:
        run_hour = started.replace(minute=0, second=0, microsecond=0)
        mins = (started - run_hour).total_seconds() / 60
        if mins > cfg.get("verify_late_minutes", 15):
            problems.append(f"the run started {mins:.0f} minutes after the hour")
    hour = run_hour
    if lr.get("error"):
        problems.append(f"the run failed: {lr['error']}")
    if lr.get("failed"):
        problems.append(f"{len(lr['failed'])} Slack post{'s' if len(lr['failed']) != 1 else ''} not delivered: "
                        + "; ".join(lr["failed"])[:300])
    if lr.get("late"):
        problems.append(f"{lr['late']} alert{'s were' if lr['late'] != 1 else ' was'} posted late")
    if lr.get("skipped"):
        problems.append("late setups were not posted (see the :fast_forward: message)")
    expected = hour - H1                                   # the candle that closed on the hour
    gold_break = expected.astimezone(NY).hour == 17        # gold's daily 17:00-18:00 New York pause
    if market_open(expected) and not gold_break and state.get("last_h1") and \
            datetime.fromisoformat(state["last_h1"]) < expected:
        problems.append(f"gold's {uk_hm(expected)} UK candle was not processed (last: {uk_hm(datetime.fromisoformat(state['last_h1']))} UK)")
    for key, m in (state.get("markets") or {}).items():
        if m.get("last_h1") and datetime.fromisoformat(m["last_h1"]) < expected:
            name = cfg["markets"].get(key, {}).get("name", key)
            problems.append(f"{name}'s {uk_hm(expected)} UK candle was not processed")
    if cfg["ibs"]["enabled"]:
        missing = ibs_due(state, now, cfg)
        if missing:
            problems.append("US ETFs not checked after today's close: " + ", ".join(missing))
    return problems


def run_markets(state, journal, now, api_key, sizing, nursery, fetch=None, fetched=None):
    """Run each extra market on its own state. One market failing never stops
    the others, or the gold alerts that already went out. fetched, if given,
    collects each market's candles for the near-miss trackers."""
    fetch = fetch or (lambda sym: fetch_h1(api_key, sym, CONFIG["h1_bars"]))
    out = []
    for key in CONFIG.get("markets", {}):
        cfg = market_cfg(key)
        st = state.setdefault("markets", {}).setdefault(key, {})
        try:
            bars = fetch(cfg["symbol"])
            if fetched is not None:
                fetched[key] = bars
            out += run_live(st, journal, bars, now, cfg, sizing, None, nursery)
            st["fail_count"] = 0
        except Exception as e:  # noqa: BLE001
            print(f"ERROR ({key}): {e}", file=sys.stderr)
            st["fail_count"] = st.get("fail_count", 0) + 1
            if st["fail_count"] == CONFIG["fail_alert_after"]:
                out.append(f":warning: {cfg['market_name']} signals failed {st['fail_count']} runs in a row: {e}")
    return out


# Fills open a discussion thread in the #trade-talk forum; later events for the
# same trade post into it, and the close ends it.
THREAD_STAGES = {"entry": "open", "ib_entry": "open", "h4_entry": "open",
                 "partial": "follow", "h4_partial": "follow", "ib_be": "follow", "ib_profit": "follow",
                 "target": "close", "stop": "close", "exit": "close", "ib_stop": "close",
                 "ib_close": "close", "h4_target": "close", "h4_stop": "close"}


def post_thread(state, m, url, cfg=None):
    """Mirror a trade alert into its #trade-talk thread, without any ping."""
    cfg = cfg or CONFIG
    key, stage = m.thread
    threads = state.setdefault("threads", {})
    text = "\n".join(l for l in to_discord(m).split("\n") if l.strip() not in ("@everyone", "@here"))
    payload = {"content": text[:1990], "username": cfg.get("discord_username") or "LumnFx",
               "allowed_mentions": {"parse": []}}
    target = url + "?wait=true"
    if stage == "open":
        head = next((l[3:] for l in text.split("\n") if l.startswith("## ")), "Trade")
        payload["thread_name"] = f"{head} · {datetime.now(UTC):%-d %b}"[:100]
        payload["content"] = (text + "\n\nQuestions about this trade go here.")[:1990]
    elif key in threads:
        target += f"&thread_id={threads[key]}"
    else:
        return   # the trade's thread was never opened (e.g. it started before threads existed)
    req = urllib.request.Request(target, data=json.dumps(payload).encode(), headers={
        "Content-Type": "application/json", "User-Agent": "DiscordBot (https://github.com/hbw2tm857h-beep/xau, 1.0)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        made = json.loads(r.read() or b"{}")
    if stage == "open" and made.get("channel_id"):
        threads[key] = made["channel_id"]
    if stage == "close":
        threads.pop(key, None)


CANDIDATE_NOTE = "-# Candidate · tracked only, not posted to members."


def candidate_closes(entries, nursery, cfg=None):
    """Cards for candidate trades closed this run by trackers that have no
    alert events of their own (Nasdaq noise-area, the 200-day US variant)."""
    cfg = cfg or CONFIG
    if not cfg.get("candidate_alerts") or not nursery:
        return []
    out = []
    for j in entries:
        s = j.get("strategy", "trend")
        if s == "h4_trend" or tier_of(nursery, s) != "candidate":
            continue
        label = ((nursery.get("strategies") or {}).get(s) or {}).get("label", s).replace(" (tracking)", "")
        where = f" · {IBS_NAMES.get(j['symbol'], (j['symbol'],))[0]}" if j.get("symbol") else ""
        out.append(Msg(f"## {label}{where} · {side_word(j['dir'])} closed\n"
                       f"Open {px(j['entry'])} · Close {px(j['exit'])}: *{j['r']:+.2f}R*\n{CANDIDATE_NOTE}",
                       "candidates"))
    return out


class Msg(str):
    """A Slack message that knows which strategy it belongs to, so main() can
    post it to that strategy's channel. Behaves as a plain string everywhere else."""

    def __new__(cls, text, route=None):
        m = str.__new__(cls, text)
        m.route = route
        m.thread = None      # (key, "open" | "follow" | "close") for the #trade-talk forum
        return m


def webhook_for(msg, default, cfg=None, env=None):
    """The incoming webhook for a message's channel, or the default one."""
    cfg, env = cfg or CONFIG, os.environ if env is None else env
    route = getattr(msg, "route", None) or "reports"
    name = (cfg.get("slack_routes") or {}).get(route) or (cfg.get("slack_routes") or {}).get("reports")
    return (env.get(name) or "").strip() or default if name else default


def announce_key(e):
    """Identifies one alert for one trade, shared by the hourly run and the watch."""
    idea = e.get("idea") or {}
    key = f"{idea.get('strategy', 'trend')}|{idea.get('sig_time')}|{e['type']}|{idea.get('dir')}"
    return key + (f"|{e['level']:g}" if e.get("level") else "")   # one profit note per level


def event_alert(e, state, cfg, sizing, tier, now, nursery):
    """The member alert for one trade event, or None. Used by the hourly run and
    by the 10-minute watch, so both post exactly the same message."""
    idea = e.get("idea") or {}
    confirmed = cfg.get("confirmed_only")
    if e["type"] in ("entry", "ib_entry", "h4_entry") and not cfg["alert_entry_hit"]:
        return None
    # shadow tier gets no size: it is being watched, not traded
    size_for = sizing if tier == "live" else None
    msg = fmt_event(e, cfg, size_for)
    if msg:
        # first line: mention (so it pushes) then the numbers (so the
        # preview is enough to act on). Notes and detail follow.
        lead = []
        if cfg.get("slack_mention") and e["type"] in cfg["mention_events"]:
            lead.append(cfg["slack_mention"])
        head = headline(e, cfg, size_for)
        if head:
            lead.append(head)
        # Short by design: the first line carries everything needed to
        # act; anything else is one short line that changes what you do.
        # a card starts with a heading, which must begin its own line
        lines = [("\n" if head and head.startswith("## ") else " ").join(lead)] if lead else []
        strategy = (e.get("idea") or {}).get("strategy", "trend")
        if e["type"] in ("signal", "ib_signal", "h4_signal") and not confirmed:
            # what you already hold matters before adding to it
            risk_line = open_risk(state, cfg, sizing, nursery,
                                  skip={"signal": "idea", "ib_signal": "ib", "h4_signal": "h4"}[e["type"]])
            if risk_line:
                lines.append(risk_line)
        if tier == "shadow" and e["type"] in ("signal", "ib_signal"):   # sized when the order is placed
            sug = short_size(strategy, cfg)
            if sug:
                if confirmed:
                    lines[0] = add_field(lines[0], f"*Risk:* {sug} of your account")
                else:
                    lines.append(f"_Risk {sug} of your account._")
        lag_h = (now - e["t"]).total_seconds() / 3600
        if lag_h > cfg["late_alert_hours"]:
            lines.append(late_line(e["t"], now))
        if not head:
            lines.append(msg)   # no compact form for this event: keep the full text
        msg = "\n".join(lines)
        m = Msg(relabel(msg, cfg), (e.get("idea") or {}).get("strategy", "trend"))
        stage = THREAD_STAGES.get(e["type"])
        if stage and idea.get("sig_time"):
            m.thread = (f"{cfg.get('market_name', 'Gold')}|{m.route}|{idea['sig_time']}", stage)
        return m
    return None


def anatomy_tag(F, i, state, evs, cfg):
    """Attach warning signs to new setups (state + event), and optionally drop conflicted 4H setups."""
    out = []
    for e in evs:
        if e["type"] in ("signal", "h4_signal", "ib_signal"):
            a = anatomy_flags(F, i)
            key = {"signal": "idea", "h4_signal": "h4", "ib_signal": "ib"}[e["type"]]
            if a is not None:
                e["idea"]["anatomy"] = a
                if state.get(key) and state[key].get("sig_time") == e["idea"].get("sig_time"):
                    state[key]["anatomy"] = a
            if e["type"] == "h4_signal" and cfg.get("anatomy_skip_h4_conflict") and a and a["tf_conflict"]:
                state[key] = None
                continue
        out.append(e)
    return out


def run_live(state, journal, h1_raw, now, cfg, sizing=None, news_fn=None, nursery=None):
    out = []
    if nursery is None:
        nursery = load_nursery(cfg)
    if cfg.get("all_hours"):
        h1 = [b for b in h1_raw if b["t"] + H1 <= now]   # e.g. Bitcoin: keep the weekend
    else:
        h1 = closed_h1(h1_raw, now)
    if len(h1) < 500:
        raise RuntimeError(f"Only {len(h1)} closed H1 candles returned")
    F = Features(h1, cfg)
    last_t = h1[-1]["t"].isoformat()
    last_k = F.d_idx[-1]
    backfill_peaks(journal, h1, cfg)

    if "last_h1" not in state:
        state["last_h1"] = last_t
        state["last_daily_k_end"] = F.daily[last_k]["end"].isoformat() if last_k >= 0 else None
        return out

    if last_k >= 0 and state.get("last_daily_k_end") != F.daily[last_k]["end"].isoformat():
        e = daily_hold(F, last_k, state.get("idea"), cfg)
        if e and not (state.get("idea") or {}).get("unannounced"):
            out.append(Msg(fmt_event(e, cfg, sizing), cfg.get("trend_strategy", "trend")))
        state["last_daily_k_end"] = F.daily[last_k]["end"].isoformat()

    new_idx = [i for i, b in enumerate(h1) if b["t"].isoformat() > state["last_h1"]]
    dropped = []
    news = None
    led, closed_trades = [], []
    for i in new_idx[-cfg["max_catchup_bars"]:]:
        if not F.warm(i):
            continue
        # fetch news lazily, only when a setup is possible on this bar
        if news is None and news_fn and any(evaluate(F, i, d, dict(cfg, filters={}), None) for d in (1, -1)):
            news = news_fn() or []
        before = state_label(state)
        for key in ("idea", "ib", "h4"):
            note_peak(state.get(key), h1[i])
        evs = (step(F, i, state, cfg, news) + ib_step(F, i, state, cfg)
               + h4_step(F, i, state, cfg))
        if (cfg.get("anatomy_notes") or cfg.get("anatomy_skip_h4_conflict")) and not cfg.get("market_name"):
            evs = anatomy_tag(F, i, state, evs, cfg)
        led.append(ledger_row(F, i, cfg, evs, before, "live"))
        for e in evs:
            if e["type"] in ("exit", "stop", "target", "ib_stop", "ib_close",
                             "h4_stop", "h4_target"):
                journal_add(journal, e)
                closed_trades.append(journal[-1])
            tier = alert_tier(nursery, (e.get("idea") or {}).get("strategy", "trend"))
            if tier == "candidate":
                # tracked in the journal and the ledger, never alerted to members;
                # a card goes to the staff-only candidates channel instead
                head = card(e, cfg, None) if cfg.get("candidate_alerts") else None
                if head:
                    out.append(Msg(relabel(head, cfg) + "\n" + CANDIDATE_NOTE, "candidates"))
                continue
            idea = e.get("idea") or {}
            if announce_key(e) in (state.get("announced") or {}):
                continue   # the 10-minute watch already posted it, on time
            confirmed = cfg.get("confirmed_only")
            if confirmed and e["type"] in ("signal", "ib_signal", "h4_signal") and \
                    (now - e["t"]).total_seconds() / 3600 > cfg.get("max_setup_age_hours", 1e9):
                continue   # a heads-up that arrives late is no use; the fill is still alerted
            first = ("entry", "ib_entry", "h4_entry") if confirmed else ("signal", "ib_signal", "h4_signal")
            if e["type"] in first and \
                    (now - e["t"]).total_seconds() / 3600 > cfg.get("max_setup_age_hours", 1e9):
                key = {"signal": "idea", "ib_signal": "ib", "h4_signal": "h4",
                       "entry": "idea", "ib_entry": "ib", "h4_entry": "h4"}[e["type"]]
                if (state.get(key) or {}).get("sig_time") == idea.get("sig_time"):
                    state[key]["unannounced"] = True
                idea["unannounced"] = True
                dropped.append(f"{side_word(idea['dir']) + ' ' if idea.get('dir') else ''}"
                               f"{'inside-day' if e['type'].startswith('ib_') else 'trend'} "
                               f"{'entry' if confirmed else 'setup'} from {uk_day(e['t'])} UK")
                continue
            if idea.get("unannounced"):
                continue   # a follow-up to a setup that was too late to post
            m = event_alert(e, state, cfg, sizing, tier, now, nursery)
            if m:
                out.append(m)
        if cfg.get("anatomy_progress") and not cfg.get("market_name"):
            for key in ("idea", "h4", "ib"):
                note = anatomy_progress(F, i, state.get(key), cfg)
                if note and not (state.get(key) or {}).get("unannounced"):
                    out.append(Msg(note, (state.get(key) or {}).get("strategy", "trend")))
    if dropped:
        name = cfg.get("market_name", "Gold")
        out.append(Msg(f":fast_forward: *{name}: {len(dropped)} late trade{'s' if len(dropped) != 1 else ''} not posted.* "
                       f"The bot only ran at {uk_day(now)} UK, and a trade more than "
                       f"{cfg.get('max_setup_age_hours'):g}h old isn't safe to "
                       f"{'enter' if cfg.get('confirmed_only') else 'act on'}: "
                       + "; ".join(dropped) + ". The trades are still tracked in the journal.", "reports"))
    skipped = len(new_idx) - cfg["max_catchup_bars"]
    if skipped > 0 and not cfg.get("market_name"):   # gold's warning covers the other markets
        warn = (f":warning: The bot didn't run for {len(new_idx)} hours, so the oldest {skipped} "
                f"hour{'s were' if skipped != 1 else ' was'} not checked for setups.")
        # missed hours can mean missed setups, so this one does ping
        out.append((cfg["slack_mention"] + " " + warn) if cfg.get("slack_mention") else warn)
    if cfg.get("ledger"):
        # the ledger must never stop an alert going out
        try:
            ledger_append(cfg["ledger_csv"], led)
            outcomes_append(cfg["outcomes_csv"], closed_trades)
        except (OSError, ValueError) as e:  # noqa: BLE001
            print(f"ledger write failed: {e}", file=sys.stderr)
    if state.get("announced"):
        live = {f"{x.get('strategy', 'trend')}|{x.get('sig_time')}|" for x in
                (state.get("idea"), state.get("ib"), state.get("h4")) if x}
        state["announced"] = {k: v for k, v in state["announced"].items() if any(k.startswith(p) for p in live)}
    state["last_h1"] = last_t
    return out


# --------------------------------------------------------------------------
# The 10-minute watch
#
# The hourly run decides everything from closed 1-hour candles. Between runs,
# the watch reads 5-minute candles for any market with an open trade or a
# pending order and posts a fill, stop or target as soon as it happens. It
# applies the hourly rules to the part of the hour so far, so anything it
# posts is what the hourly run will record when the hour closes; the hourly
# run then records the trade as usual but doesn't post it again. The watch
# never changes the trade itself, only which alerts have gone out.
# --------------------------------------------------------------------------
def watch_events(st, bars5, cfg, now):
    """Events the hourly rules give for the current hour so far."""
    if not st.get("last_h1"):
        return []
    start = datetime.fromisoformat(st["last_h1"]) + H1          # the hour the hourly run hasn't seen
    bars = [b for b in bars5 if start <= b["t"] < start + H1 and b["t"] + timedelta(minutes=5) <= now]
    if not cfg.get("all_hours"):
        bars = [b for b in bars if market_open(b["t"])]
    if not bars:
        return []
    b = {"o": bars[0]["o"], "h": max(x["h"] for x in bars), "l": min(x["l"] for x in bars), "c": bars[-1]["c"]}
    t = bars[-1]["t"] + timedelta(minutes=5)
    cost = cfg["cost_per_trade"]
    ev = []

    def hit(level, d, side):
        if side == "favour":
            return b["h"] >= level if d == 1 else b["l"] <= level
        return b["l"] <= level if d == 1 else b["h"] >= level

    for key, pre, frac, pr in (("idea", "", cfg.get("partial_frac"), cfg.get("partial_r")),
                               ("h4", "h4_", cfg.get("h4_partial_frac"), cfg.get("h4_partial_r"))):
        idea = dict(st.get(key) or {}) or None
        if not idea or (key == "idea" and cfg["exit_mode"] != "targets"):
            continue
        d = idea["dir"]
        if not idea["triggered"]:                       # as step(): the fill, and a stop on the same candle
            if hit(idea["entry"], d, "favour"):
                idea.update(triggered=True, entry_time=t.isoformat())
                ev.append({"type": pre + "entry", "idea": dict(idea), "t": t})
                if hit(idea["stop"], d, "against"):
                    ev.append({"type": pre + "stop", "idea": dict(idea), "t": t,
                               "r": _close_r(idea, idea["stop"], cost), "price": idea["stop"]})
        elif hit(idea["stop"], d, "against"):           # the stop first, then the partial, then the target
            ev.append({"type": pre + "stop", "idea": dict(idea), "t": t,
                       "r": _close_r(idea, idea["stop"], cost), "price": idea["stop"]})
        else:
            if pr and idea.get("partial") and not idea.get("done") and hit(idea["partial"], d, "favour"):
                idea.update(done=frac, booked=frac * pr, stop=idea["entry"])
                ev.append({"type": pre + "partial", "idea": dict(idea), "t": t})
            if idea.get("target") and hit(idea["target"], d, "favour"):
                ev.append({"type": pre + "target", "idea": dict(idea), "t": t,
                           "r": _close_r(idea, idea["target"], cost), "price": idea["target"]})
    ib = dict(st.get("ib") or {}) or None
    if ib and cfg.get("inside_day"):                   # as ib_step()
        if not ib["triggered"]:
            up, dn = b["h"] >= ib["hi"], b["l"] <= ib["lo"]
            if up or dn:
                d = (1 if up else -1) if up != dn else (1 if b["o"] >= (ib["hi"] + ib["lo"]) / 2 else -1)
                entry = max(b["o"], ib["hi"]) if d == 1 else min(b["o"], ib["lo"])
                stop = ib["lo"] if d == 1 else ib["hi"]
                ib.update(triggered=True, dir=d, entry=round(entry, 2), stop=stop,
                          risk=round(abs(entry - stop), 4), entry_time=t.isoformat())
                ev.append({"type": "ib_entry", "idea": dict(ib), "t": t})
                if up and dn:
                    ev.append({"type": "ib_stop", "idea": dict(ib), "t": t,
                               "r": _close_r(ib, stop, cost), "price": stop})
        elif (b["l"] <= ib["stop"]) if ib["dir"] == 1 else (b["h"] >= ib["stop"]):
            ev.append({"type": "ib_stop", "idea": dict(ib), "t": t,
                       "r": _close_r(ib, ib["stop"], cost), "price": ib["stop"]})
        else:
            # the breakeven and profit notes, posted as soon as a 5-minute candle shows them; the
            # copy is thrown away, so the stop itself still moves on the hourly run, as tested
            ev += ib_progress(ib, b, cfg, cost, t)
    return ev


def watch_market(st, bars5, cfg, now, sizing, nursery):
    """Post what the watch found that hasn't been posted yet."""
    out = []
    events = watch_events(st, bars5, cfg, now)
    for e in events:
        k = announce_key(e)
        if k in (st.get("announced") or {}):
            continue
        idea = e.get("idea") or {}
        tier = alert_tier(nursery, idea.get("strategy", "trend"))
        if tier == "candidate" or idea.get("unannounced"):
            continue                                   # the hourly run handles these as before
        m = event_alert(e, st, cfg, sizing, tier, now, nursery)
        if m:
            out.append(m)
            st.setdefault("announced", {})[k] = now.isoformat()
    if not any(e["type"].endswith(("stop", "target", "close")) for e in events):
        out += reversal_alerts(st, bars5, cfg, now, nursery)
    return out


# The mentors watch open trades and call members out near the best of a move, so every
# watch pass also reads each open, in-profit trade for signs that the move is turning.
# This is a staff read, not a tested rule: it goes to the staff channels only.
REVERSAL = {"min_best_r": 0.5,      # only trades that have been at least this far ahead
            "giveback": 0.4,        # share of the best profit given back that counts as a sign
            "swing_bars": 6,        # a 5-minute close beyond the last 30 minutes' extreme
            "repost_minutes": 60}   # the same level is not posted again within this time
KIND = {"trend": "trend", "h4_trend": "4H trend", "inside_day": "breakout", "btc_trend": "trend",
        "eth_inside_day": "breakout"}


def reversal_read(p, bars5, cfg, now):
    """Signs that an open trade's move is turning, from closed 5-minute candles:
    (signs, close, best) or None when the trade isn't open, has never been
    REVERSAL["min_best_r"] ahead, or is no longer in profit."""
    if not p or not p.get("triggered") or p.get("entry") is None or not p.get("entry_time"):
        return None
    d, entry = p["dir"], p["entry"]
    risk = p.get("risk") or (abs(entry - p["stop"]) if p.get("stop") is not None else None)
    bars = [b for b in bars5 if b["t"] + timedelta(minutes=5) <= now]
    if not cfg.get("all_hours"):
        bars = [b for b in bars if market_open(b["t"])]
    if not risk or len(bars) < 22:
        return None
    since = [b for b in bars if b["t"] >= datetime.fromisoformat(p["entry_time"])]
    best = max([p.get("peak", entry)] + [b["h"] if d == 1 else b["l"] for b in since], key=lambda v: v * d)
    close = bars[-1]["c"]
    best_move, now_move = (best - entry) * d, (close - entry) * d
    if best_move < REVERSAL["min_best_r"] * risk or now_move <= 0:
        return None
    signs = []
    back = (best_move - now_move) / best_move
    if back >= REVERSAL["giveback"]:
        signs.append(f"It has given back {back:.0%} of its best profit.")
    prior = bars[-1 - REVERSAL["swing_bars"]:-1]
    edge = min(b["l"] for b in prior) if d == 1 else max(b["h"] for b in prior)
    if (close - edge) * d < 0:
        signs.append(f"A 5-minute candle closed {'below' if d == 1 else 'above'} the last 30 minutes' "
                     f"{'low' if d == 1 else 'high'} ({px(edge)}).")
    closes = [b["c"] for b in bars]
    fast, slow = ema_last(closes, 9), ema_last(closes, 21)
    if fast is not None and slow is not None and (fast - slow) * d < 0:
        signs.append(f"The fast average (EMA 9) is {'under' if d == 1 else 'over'} the slow one (EMA 21) "
                     "on 5 minutes.")
    for b in bars[-3:]:
        body, rng = abs(b["c"] - b["o"]), b["h"] - b["l"]
        wick = b["h"] - max(b["o"], b["c"]) if d == 1 else min(b["o"], b["c"]) - b["l"]
        tip = b["h"] if d == 1 else b["l"]
        if rng > 0 and wick >= 0.5 * rng and wick >= 2 * body and (best - tip) * d <= 0.1 * best_move:
            signs.append(f"A rejection wick at the top of the move ({px(tip)}).")
            break
    return signs, close, best


def reversal_alerts(st, bars5, cfg, now, nursery):
    """Staff messages for open trades whose reversal risk has risen since the last read."""
    seen = st.setdefault("reversal_watch", {})
    out = []
    for key in ("idea", "ib", "h4"):
        p = st.get(key)
        strategy = (p or {}).get("strategy") or {"idea": "trend", "ib": "inside_day", "h4": "h4_trend"}[key]
        if not p or alert_tier(nursery, strategy) == "candidate" or p.get("unannounced"):
            continue
        read = reversal_read(p, bars5, cfg, now)
        tag = f"{strategy}|{p.get('sig_time')}"
        level = 0 if not read else 2 if len(read[0]) >= 3 else 1 if len(read[0]) == 2 else 0
        last = seen.get(tag) or {}
        if level == 0:
            if last:
                seen[tag] = dict(last, level=0)
            continue
        recent = last.get("t") and now - datetime.fromisoformat(last["t"]) < timedelta(minutes=REVERSAL["repost_minutes"])
        if level <= last.get("level", 0) or (recent and level <= last.get("posted", 0)):
            continue
        signs, close, best = read
        d, entry = p["dir"], p["entry"]
        word = "high" if level == 2 else "rising"
        market = cfg.get("market_name", "Gold")
        out.append(Msg("\n".join([
            f":warning: *Reversal watch · {market} {side_word(d)} {KIND.get(strategy, strategy)}*",
            f"In from {px(entry)} · now about {px(close)} (*{pip_word(pips_of((close - entry) * d, cfg))}*) · "
            f"best {px(best)} (*{pip_word(pips_of((best - entry) * d, cfg))}*)",
            f"Risk of a turn: *{word}* ({len(signs)} of 4 signs)",
            *[f"• {x}" for x in signs],
            "_A read of 5-minute candles for the mentors, not a tested rule. Your call whether to tell "
            "members to take profit._"]), route="reversal"))
        seen[tag] = {"level": level, "posted": level, "t": now.isoformat()}
    open_tags = {f"{(st.get(k) or {}).get('strategy') or {'idea': 'trend', 'ib': 'inside_day', 'h4': 'h4_trend'}[k]}|"
                 f"{(st.get(k) or {}).get('sig_time')}" for k in ("idea", "ib", "h4") if st.get(k)}
    for tag in [t for t in seen if t not in open_tags]:
        del seen[tag]
    return out


def has_open(st):
    return any(st.get(k) for k in ("idea", "ib", "h4"))


def run_watch(state, now, api_key, sizing, nursery, fetch=None):
    """One pass of the watch over gold and the extra markets. A failure is
    printed and skipped: the hourly run still covers everything."""
    fetch = fetch or (lambda sym: td_time_series(api_key, sym, 72, interval="5min"))
    out = []
    for st, cfg in [(state, CONFIG)] + [(state.setdefault("markets", {}).setdefault(k, {}), market_cfg(k))
                                       for k in CONFIG.get("markets", {})]:
        if not has_open(st):
            continue
        try:
            out += watch_market(st, fetch(cfg["symbol"]), cfg, now, sizing, nursery)
        except Exception as e:  # noqa: BLE001
            print(f"watch ({cfg.get('market_name', 'Gold')}): {e}", file=sys.stderr)
    return out


# --------------------------------------------------------------------------
# IO
# --------------------------------------------------------------------------
DISCORD_EMOJI = {
    "abacus": "\U0001F9EE", "arrow_down": "\u2B07\uFE0F", "arrow_up": "\u2B06\uFE0F", "bar_chart": "\U0001F4CA",
    "books": "\U0001F4DA", "calendar": "\U0001F4C5", "checkered_flag": "\U0001F3C1", "clock4": "\U0001F553",
    "dart": "\U0001F3AF", "fast_forward": "\u23E9", "heavy_minus_sign": "\u2796", "hourglass": "\u231B",
    "large_green_circle": "\U0001F7E2", "microscope": "\U0001F52C", "moneybag": "\U0001F4B0",
    "octagonal_sign": "\U0001F6D1", "package": "\U0001F4E6", "red_circle": "\U0001F534",
    "rotating_light": "\U0001F6A8", "satellite_antenna": "\U0001F4E1", "seedling": "\U0001F331",
    "shield": "\U0001F6E1\uFE0F", "test_tube": "\U0001F9EA", "trophy": "\U0001F3C6", "warning": "\u26A0\uFE0F",
    "white_check_mark": "\u2705", "chart_with_downwards_trend": "\U0001F4C9", "scales": "\u2696\uFE0F",
}


def to_discord(text):
    """Slack mrkdwn to Discord markdown: *bold* -> **bold**, <!channel> ->
    @everyone, <url|label> -> [label](url), :emoji: -> the emoji itself
    (Discord does not expand shortcodes in webhook posts)."""
    import re
    # The owner's position sizes and account risk stay private: Discord is for members.
    t = re.sub(r" · [\d.]+ lots", "", text)
    t = re.sub(r", about [\d.]+% of the account", "", t)
    t = "\n".join(line for line in t.split("\n") if "at risk)" not in line)
    t = t.replace("<!channel>", "@everyone").replace("<!here>", "@here")
    t = re.sub(r"<!date\^(\d+)\^\{time\}\|[^>]*>", r"<t:\1:t>", t)   # each reader's own time zone
    t = re.sub(r"<(https?://[^|>]+)\|([^>]+)>", r"[\2](\1)", t)
    t = re.sub(r"<(https?://[^>]+)>", r"\1", t)
    t = re.sub(r"(?<![*A-Za-z0-9])\*([^*\n]+?)\*(?![*A-Za-z0-9])", r"**\1**", t)
    t = re.sub(r":([a-z0-9_]+):", lambda m: DISCORD_EMOJI.get(m.group(1), m.group(0)), t)
    return t


def discord_url_for(msg, cfg=None, env=None):
    """The Discord webhook for a message's route, or None if not set up."""
    cfg, env = cfg or CONFIG, os.environ if env is None else env
    route = getattr(msg, "route", None) or "reports"
    name = (cfg.get("discord_routes") or {}).get(route)
    return (env.get(name) or "").strip() or None if name else None


def mirror_urls_for(msg, cfg=None, env=None):
    """(webhook, role mentions, username) for each partner server that gets this message."""
    cfg, env = cfg or CONFIG, os.environ if env is None else env
    route = getattr(msg, "route", None) or "reports"
    out = []
    for mirror in cfg.get("discord_mirrors") or []:
        name = (mirror.get("routes") or {}).get(route)
        url = (env.get(name) or "").strip() if name else ""
        if url:
            out.append((url, mirror.get("role_mentions") or {}, mirror.get("username")))
    return out


def post_discord(url, text, cfg=None, roles=None, username=None):
    """Post to a Discord webhook, split into 2,000-character pieces. ``roles`` (a partner
    server's route-to-role map) replaces LumnFx's own, and with it a route that has no
    role there pings nobody instead of @everyone. ``username`` posts under the partner's
    own name, with the webhook's own avatar."""
    cfg = cfg or CONFIG
    body = to_discord(text)
    route = getattr(text, "route", None) or ""
    role = ((cfg.get("discord_role_mentions") if roles is None else roles) or {}).get(route)
    if role:
        body = body.replace("@everyone", f"<@&{role}>")
        allowed = {"roles": [role]}
    elif roles is not None:
        body = "\n".join(l.replace("@everyone", "").replace("@here", "").rstrip() for l in body.split("\n")
                          if l.strip() not in ("@everyone", "@here"))
        allowed = {"parse": []}
    else:
        allowed = {"parse": ["everyone"]}
    parts, cur = [], ""
    for line in body.split("\n"):
        if len(cur) + len(line) + 1 > 1900 and cur:
            parts.append(cur); cur = ""
        cur += ("\n" if cur else "") + line
    parts.append(cur)
    for i, part in enumerate(parts):
        payload = {"content": part, "username": username or cfg.get("discord_username") or "LumnFx",
                   "allowed_mentions": allowed}
        if cfg.get("discord_avatar_url") and not username:
            payload["avatar_url"] = cfg["discord_avatar_url"]
        req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={
            "Content-Type": "application/json",
            "User-Agent": "DiscordBot (https://github.com/hbw2tm857h-beep/xau, 1.0)"})
        with urllib.request.urlopen(req, timeout=20) as r:
            if r.status not in (200, 204):
                raise RuntimeError(f"Discord returned HTTP {r.status}")
        if i < len(parts) - 1:
            time.sleep(0.5)


def post_slack(url, text):
    if not url:
        print("[no SLACK_WEBHOOK_URL] " + text)
        return
    body = json.dumps({"text": text, "link_names": 1}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        if r.status != 200:
            raise RuntimeError(f"Slack returned HTTP {r.status}")


def load_json(path, default):
    """A missing file gives the default. A file that exists but can't be parsed
    raises: on 3 Dec 2026 a half-written journal.json was read as an empty
    journal and the next save wiped every closed trade."""
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def _plain(o):
    """numpy numbers (and anything else with .item()) as plain Python values."""
    if hasattr(o, "item"):
        return o.item()
    raise TypeError(f"Object of type {o.__class__.__name__} is not JSON serializable")


def save_json(path, obj):
    """Encode first, then swap the file in whole, so a failure never leaves a
    half-written file behind."""
    text = json.dumps(obj, indent=2, sort_keys=True, default=_plain) + "\n"
    tmp = f"{path}.tmp"
    with open(tmp, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def sizing_from_env(api_key):
    acct = os.environ.get("ACCOUNT_SIZE", "").replace(",", "").strip()
    if not acct:
        return None
    try:
        account = float(acct)
    except ValueError:
        return None
    ccy = (os.environ.get("ACCOUNT_CCY", "") or "USD").strip().upper()

    risk = float(os.environ.get("RISK_PCT", "") or CONFIG["default_risk_pct"])
    # brokers differ: 100 oz a lot is standard, but micro and cent accounts are
    # not. A wrong contract size silently misstates every lot size we post.
    oz = os.environ.get("CONTRACT_OZ", "").strip()
    if oz:
        try:
            if float(oz) > 0:
                CONFIG["contract_oz"] = float(oz)
        except ValueError:
            print(f"CONTRACT_OZ not a number: {oz!r}, using {CONFIG['contract_oz']}", file=sys.stderr)
    try:
        rate = fetch_usd_rate(api_key, ccy)
    except Exception as e:  # noqa: BLE001
        print(f"FX rate unavailable: {e}", file=sys.stderr)
        return None
    return {"account": account, "ccy": ccy, "risk_pct": risk, "usd_rate": rate}


def main():
    api_key = os.environ.get("TWELVEDATA_API_KEY", "")
    webhook = os.environ.get("SLACK_WEBHOOK_URL", "")
    mode = (os.environ.get("MODE", "run") or "run").strip()
    state_path = os.environ.get("STATE_FILE", "state.json")
    journal_path = os.environ.get("JOURNAL_FILE", "journal.json")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "SLACK_MENTION" in os.environ:          # "" switches mentions off
        CONFIG["slack_mention"] = os.environ["SLACK_MENTION"].strip()
    state = load_json(state_path, {})
    journal = load_json(journal_path, [])
    now = datetime.now(UTC)
    msgs = []
    if mode == "verify":
        problems = verify_run(state, now)
        if not problems:
            print("Verified: the last run was on time and every alert went out.")
            return
        text = (":rotating_light: *Signal check failed* "
                + (f"({uk_day(now)} UK)" if now else "") + "\n" + "\n".join(f"\u2022 {p}" for p in problems)
                + "\n_Alerts from this hour may be missing or late. Check your charts directly._")
        if CONFIG.get("slack_mention"):
            text = CONFIG["slack_mention"] + " " + text
        print(text)
        post_slack(webhook_for(Msg(text, "reports"), webhook), text)
        if discord_url_for(Msg(text, "reports")):
            post_discord(discord_url_for(Msg(text, "reports")), text)
        return
    run_record = {"started": now.isoformat(), "mode": mode}
    # GitHub's backup schedule often fires well after the Metronome's on-time
    # run. Remember when this hour's first good run started, so the verify
    # step judges the hour by that run and not by the late backup.
    prev = state.get("last_run") or {}
    if mode == "run" and prev.get("started") and not prev.get("error"):
        first = datetime.fromisoformat(prev.get("hour_first") or prev["started"])
        if first.replace(minute=0, second=0, microsecond=0) == now.replace(minute=0, second=0, microsecond=0):
            run_record["hour_first"] = first.isoformat()

    try:
        if mode == "scorecard":
            # The metronome and the schedule both start Friday's run: post it once.
            # A manual run on another day doesn't count, so Friday's still goes out.
            if now.astimezone(NY).weekday() == 4:
                week = now.astimezone(NY).strftime("%G-W%V")
                if state.get("scorecard_week") == week:
                    print(f"Scorecard for {week} already posted.")
                    return
                state["scorecard_week"] = week
            nursery = load_nursery(CONFIG)
            m = scorecard(journal, now, nursery)
            msgs = [m] if m else []
            msgs.append(gate(nursery, journal, CONFIG, now))
            save_json(CONFIG["nursery_file"], nursery)
        elif mode == "gate":
            nursery = load_nursery(CONFIG)
            msgs = [gate(nursery, journal, CONFIG, now)]
            save_json(CONFIG["nursery_file"], nursery)
        elif mode == "watch":
            if not api_key:
                raise RuntimeError("TWELVEDATA_API_KEY secret is missing")
            if not any(has_open(x) for x in [state] + list((state.get("markets") or {}).values())):
                print("Nothing open to watch.")
                return
            sizing = sizing_from_env(api_key) if os.environ.get("ACCOUNT_SIZE") else None
            msgs = run_watch(state, now, api_key, sizing, load_nursery(CONFIG))
        elif mode == "backfill":
            h1 = closed_h1(load_history(CONFIG), now)
            out_path = CONFIG["ledger_backfill_csv"]
            n, jr = ledger_backfill(CONFIG, h1, out_path)
            msgs = [f":books: *Feature ledger backfilled.* {n:,} hours of features written to `{out_path}` "
                    f"from {len(h1):,} candles, with {len(jr):,} closed trades.\n"
                    "Rows are marked `source=backfill`: they are reconstructed from the history file, "
                    "not what the bot saw live. The hourly run appends live rows to "
                    f"`{CONFIG['ledger_csv']}` from now on."]
        else:
            if not api_key:
                raise RuntimeError("TWELVEDATA_API_KEY secret is missing")
            if mode == "backtest":
                if os.path.exists(CONFIG["history_csv"]):
                    h1 = closed_h1(load_history(CONFIG), now)
                else:
                    h1 = closed_h1(fetch_h1_history(api_key, CONFIG["symbol"], CONFIG["backtest_pages"]), now)
                F = Features(h1, CONFIG)
                report, slack = backtest_report(F, CONFIG, h1, repo)
                with open("backtest.md", "w") as f:
                    f.write(report)
                msgs = [slack]
            else:
                h1_raw = fetch_h1(api_key, CONFIG["symbol"], CONFIG["h1_bars"])
                if mode == "test":
                    h1 = closed_h1(h1_raw, now)
                    m = status_message(Features(h1, CONFIG), state, CONFIG, now)
                    if CONFIG.get("slack_mention"):
                        m = CONFIG["slack_mention"] + " " + m
                    msgs = [m]
                else:
                    sizing = sizing_from_env(api_key) if os.environ.get("ACCOUNT_SIZE") else None
                    nursery = load_nursery(CONFIG)
                    j0 = len(journal)
                    msgs = run_live(state, journal, h1_raw, now, CONFIG, sizing, fetch_news, nursery)
                    fetched = {None: h1_raw}
                    msgs += run_markets(state, journal, now, api_key, sizing, nursery, fetched=fetched)
                    if CONFIG.get("near_misses", True):
                        try:          # one more call a run, for the 15-minute candidate
                            fetched["m15"] = td_time_series(api_key, CONFIG["symbol"], 5000, interval="15min")
                        except Exception as e:  # noqa: BLE001
                            print(f"ERROR (15-minute candles): {e}", file=sys.stderr)
                    run_near_misses(state, journal, now, fetched)
                    if CONFIG["noise"]["enabled"]:
                        nst = state.setdefault("noise", {})
                        try:
                            run_noise(state, journal, fetch_h1(api_key, CONFIG["noise"]["symbol"],
                                                               CONFIG["noise"]["bars"]), now)
                            nst["fail_count"] = 0
                        except Exception as e:  # noqa: BLE001 - tracking must never stop the alerts
                            print(f"ERROR (noise): {e}", file=sys.stderr)
                            nst["fail_count"] = nst.get("fail_count", 0) + 1
                            if nst["fail_count"] == CONFIG["fail_alert_after"]:
                                msgs.append(f":warning: Nasdaq tracking ({CONFIG['noise']['symbol']}) failed "
                                            f"{nst['fail_count']} runs in a row: {e}")
                    if CONFIG["ibs"]["enabled"]:
                        msgs += run_ibs_due(state, journal, now, api_key, nursery)
                    msgs += candidate_closes(journal[j0:], nursery)
        state["fail_count"] = 0
    except Exception as e:  # noqa: BLE001 - report every failure the same way
        print(f"ERROR: {e}", file=sys.stderr)
        state["fail_count"] = state.get("fail_count", 0) + 1
        if mode == "run":
            state["last_run"] = dict(run_record, error=str(e)[:200], failed=[], late=0)
        if mode == "watch":
            print("The watch failed; the hourly run still covers every trade.", file=sys.stderr)
            sys.exit(1)
        if mode != "run" or state["fail_count"] == CONFIG["fail_alert_after"]:
            msgs = [f":warning: Gold signals bot failed ({mode}, {state['fail_count']} in a row): {e}"]
        else:
            msgs = []
        save_json(state_path, state)
        for m in msgs:
            try:
                post_slack(webhook_for(m, webhook), m)
                if discord_url_for(m):
                    post_discord(discord_url_for(m), m)
            except Exception as se:  # noqa: BLE001
                print(f"Slack post failed: {se}", file=sys.stderr)
        sys.exit(1)

    failed = []
    for m in msgs:
        print(m + "\n")
        try:
            post_slack(webhook_for(m, webhook), m)
        except Exception as e:  # noqa: BLE001 - one failed post must not stop the others
            print(f"Slack post failed: {e}", file=sys.stderr)
            failed.append(f"{getattr(m, 'route', None) or 'reports'}: {str(e)[:80]}")
        durl = discord_url_for(m)
        if durl:
            try:
                post_discord(durl, m)
                time.sleep(0.3)
            except Exception as e:  # noqa: BLE001 - Discord must never block Slack
                print(f"Discord post failed: {e}", file=sys.stderr)
                failed.append(f"discord {getattr(m, 'route', None) or 'reports'}: {str(e)[:80]}")
        for murl, mroles, mname in mirror_urls_for(m):
            try:
                post_discord(murl, m, roles=mroles, username=mname)
                time.sleep(0.3)
            except Exception as e:  # noqa: BLE001 - a partner server must never block LumnFx
                print(f"Mirror post failed: {e}", file=sys.stderr)
                failed.append(f"mirror {getattr(m, 'route', None) or 'reports'}: {str(e)[:80]}")
        talk = (os.environ.get("DISCORD_WEBHOOK_TALK") or "").strip()
        if talk and getattr(m, "thread", None):
            try:
                post_thread(state, m, talk)
                time.sleep(0.3)
            except Exception as e:  # noqa: BLE001 - a discussion thread must never block an alert
                print(f"Trade thread post failed: {e}", file=sys.stderr)
    if mode == "run":
        state["last_run"] = dict(run_record, posts=len(msgs), failed=failed,
                                 late=sum(":hourglass:" in m for m in msgs),
                                 skipped=sum(":fast_forward:" in m for m in msgs))
    save_json(state_path, state)
    save_json(journal_path, journal)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
