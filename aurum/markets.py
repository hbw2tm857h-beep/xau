"""Aurum for every market LumnFx trades, each read in its own context.

Gold has the full lab (M15 replay, counterfactuals, the experiment engine). The other traded
markets get the opportunity-intelligence layer on their own data: their own candidate universe
(the same 18 setup archetypes on that market's hourly chart), their own cost model, their own
chronological splits, their own quality model, anatomy, fingerprints and forward test. Nothing is
transferred from gold: a market's model is trained only on that market.

Context per market
* every market: its own hourly/4-hour/daily structure and regimes, US macro (VIX, broad dollar,
  real yields, lagged a day) and the FOMC/CPI/jobs-report windows;
* crypto: weekend trading is kept (gold's weekend filter is not applied), plus a weekend flag;
  ETH also sees Bitcoin's 20-day trend relative to the trade;
* US indices: whether the US cash session is open at the decision bar.

Data: Dukascopy hourly CFD bars in data/markets/, extended daily by ``update``. Index CFDs trade
nearly round the clock, so their bars differ from the cash-hours ETF bars the live bot reads
(SPY, QQQ, DIA, IWM); results here describe the CFD.

Costs are assumptions, documented per market and stress-tested at 1.5x and 2x like gold's.
"""
from __future__ import annotations

import contextlib
import gzip
import io
import lzma
import struct
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd

from . import config as C
from .config import CostModel, LabConfig, TradeDefaults, DATA, CACHE, STORE

MDATA = DATA / "markets"


@dataclass
class Market:
    key: str
    name: str
    file: str
    duka: str
    group: str                       # crypto | index
    costs: CostModel
    splits: dict
    first_year: int                  # first walk-forward test year
    cost_note: str = ""
    trade: TradeDefaults = field(default_factory=TradeDefaults)


def _splits(disc: tuple, valid: tuple, hold_start: str) -> dict:
    return {"archive": ("1900-01-01", "1900-01-02"), "discovery": disc, "validation": valid,
            "holdout": (hold_start, C.SPLITS["holdout"][1]), "forward": C.SPLITS["forward"]}


IDX = dict(group="index", splits=_splits(("2012-01-01", "2018-12-31 23:59"), ("2019-01-01", "2021-12-31 23:59"), "2022-01-01"),
           first_year=2014)
MARKETS: dict[str, Market] = {
    "btc": Market("btc", "Bitcoin", "btcusd_h1.csv.gz", "BTCUSD", "crypto",
                  CostModel(spread_min=0.0, spread_bps=4.0, slip_atr=0.03, news_mult=2.0, rollover_mult=1.0),
                  _splits(("2018-01-01", "2021-12-31 23:59"), ("2022-01-01", "2023-12-31 23:59"), "2024-01-01"), 2020,
                  "spread 4 bp, slippage 3% of an hourly ATR, x2 in US news windows"),
    "eth": Market("eth", "Ether", "ethusd_h1.csv.gz", "ETHUSD", "crypto",
                  CostModel(spread_min=0.0, spread_bps=6.0, slip_atr=0.03, news_mult=2.0, rollover_mult=1.0),
                  _splits(("2018-06-01", "2021-12-31 23:59"), ("2022-01-01", "2023-12-31 23:59"), "2024-01-01"), 2020,
                  "spread 6 bp, slippage 3% of an hourly ATR, x2 in US news windows"),
    "spx": Market("spx", "S&P 500", "usa500idxusd_h1.csv.gz", "USA500IDXUSD", costs=CostModel(spread_min=0.0, spread_bps=0.8, slip_atr=0.02),
                  cost_note="spread 0.8 bp (about 0.5 points), slippage 2% of an hourly ATR, x3 in news", **IDX),
    "ndx": Market("ndx", "Nasdaq 100", "usatechidxusd_h1.csv.gz", "USATECHIDXUSD", costs=CostModel(spread_min=0.0, spread_bps=0.8, slip_atr=0.02),
                  cost_note="spread 0.8 bp (about 1.5 points), slippage 2% of an hourly ATR, x3 in news", **IDX),
    "dji": Market("dji", "Dow", "usa30idxusd_h1.csv.gz", "USA30IDXUSD", "index",
                  CostModel(spread_min=0.0, spread_bps=0.8, slip_atr=0.02),
                  _splits(("2014-01-01", "2018-12-31 23:59"), ("2019-01-01", "2021-12-31 23:59"), "2022-01-01"), 2016,
                  "spread 0.8 bp (about 3 points), slippage 2% of an hourly ATR, x3 in news"),
    "rut": Market("rut", "Russell 2000", "ussc2000idxusd_h1.csv.gz", "USSC2000IDXUSD", "index",
                  CostModel(spread_min=0.0, spread_bps=1.5, slip_atr=0.02),
                  _splits(("2019-01-01", "2022-06-30 23:59"), ("2022-07-01", "2023-12-31 23:59"), "2024-01-01"), 2021,
                  "spread 1.5 bp (about 0.35 points), slippage 2% of an hourly ATR, x3 in news"),
    # Silver: gold's split years, so the two metals are judged on the same history.
    "xag": Market("xag", "Silver", "xagusd_h1.csv.gz", "XAGUSD", "metal",
                  CostModel(spread_min=0.0, spread_bps=8.0, slip_atr=0.03, news_mult=2.0, rollover_mult=1.5),
                  _splits(("2008-01-01", "2017-12-31 23:59"), ("2018-01-01", "2021-12-31 23:59"), "2022-01-01"), 2011,
                  "spread 8 bp (about 2.5 cents at $30), slippage 3% of an hourly ATR, x2 in news, x1.5 at rollover"),
}
ORDER = ["gold", "xag", "btc", "eth", "spx", "ndx", "dji", "rut"]
NAMES = {"gold": "Gold", **{k: m.name for k, m in MARKETS.items()}}


@contextlib.contextmanager
def market_context(m: Market):
    """Swap the shared split table to this market's splits for the duration of the block.
    Every module imports the same SPLITS dict, so mutating it in place reaches them all."""
    saved = dict(C.SPLITS)
    C.SPLITS.clear()
    C.SPLITS.update(m.splits)
    try:
        yield
    finally:
        C.SPLITS.clear()
        C.SPLITS.update(saved)


def load_h1(m: Market) -> pd.DataFrame:
    df = pd.read_csv(MDATA / m.file)
    df["t"] = pd.to_datetime(df["time_utc"])
    df = df.sort_values("t").drop_duplicates("t", keep="last")
    df = df[df["high"] != df["low"]]                      # flat filler bars: market closed
    if m.group != "crypto":
        dow = df["t"].dt.dayofweek
        df = df[(dow < 5) | ((dow == 6) & (df["t"].dt.hour >= 21))]
    df = df.reset_index(drop=True)
    df["tc"] = df["t"] + pd.Timedelta(minutes=60)
    df["volume"] = np.nan
    return df[["t", "tc", "open", "high", "low", "close", "volume"]]


def add_context(T: pd.DataFrame, m: Market, frames: dict) -> pd.DataFrame:
    """Market-specific decision-time context (columns prefixed ctx_, picked up by the quality model)."""
    T = T.copy()
    if m.group == "crypto":
        T["ctx_weekend"] = (T["tc"].dt.dayofweek >= 5).astype(int)
        if m.key == "eth" and "btc" in frames:
            b = frames["btc"][["tc", "d_mom20"]].sort_values("tc")
            j = pd.merge_asof(T[["tc"]].reset_index().sort_values("tc"), b, on="tc", direction="backward")
            T["ctx_btc_trend_rel"] = j.set_index("index")["d_mom20"].reindex(T.index).values * T["direction"].values
    elif m.group == "index":
        h = T["tc"].dt.hour + T["tc"].dt.minute / 60
        T["ctx_cash_open"] = ((h > 13.5) & (h <= 20.0) & (T["tc"].dt.dayofweek < 5)).astype(int)
    return T


class MarketLab:
    """The minimum of Lab that the opportunity layer needs, built for one market."""

    def __init__(self, key: str, frames: dict | None = None, rebuild: bool = False, verbose: bool = True):
        import pickle
        from .frame import build_frame
        from .simulator import Path
        from .setups import generate_decisions
        from .trades import simulate_decisions
        from .taxonomy import flag_trades
        self.market = key
        self.m = m = MARKETS[key]
        h1 = load_h1(m)
        CACHE.mkdir(parents=True, exist_ok=True)
        p = CACHE / f"market_{key}_{str(h1['tc'].max())[:13].replace(' ', '_')}.pkl"
        with market_context(m):
            if p.exists() and not rebuild:
                self.f, self.trades = pickle.loads(p.read_bytes())
            else:
                t0 = time.time()
                self.f = build_frame(h1, verbose=False)
                path = Path.build(self.f, None)
                cfg = LabConfig(costs=m.costs, trade=m.trade)
                T = simulate_decisions(generate_decisions(self.f), self.f, path, cfg=cfg)
                fl = flag_trades(T, None)
                T = pd.concat([T, fl.add_prefix("flag_").set_index(T.index)], axis=1)
                self.trades = T
                p.write_bytes(pickle.dumps((self.f, self.trades)))
                if verbose:
                    print(f"[{key}] {len(self.f):,} hourly bars, {len(T):,} candidates in {time.time() - t0:.0f}s")
            self.path = Path.build(self.f, None)
        self.trades = add_context(self.trades, m, frames or {})


# ------------------------------------------------------------------ data updates

URL = "https://datafeed.dukascopy.com/datafeed/{inst}/{y}/{m:02d}/{d:02d}/BID_candles_min_1.bi5"


def _fetch_day_h1(inst: str, day: date) -> pd.DataFrame | None:
    from .updater import _get
    b = _get(URL.format(inst=inst, y=day.year, m=day.month - 1, d=day.day))
    if b is None:
        return None
    if not b:
        return pd.DataFrame(columns=["t", "o", "h", "l", "c"])
    raw = lzma.decompress(b)
    rows = [struct.unpack(">5if", raw[i:i + 24]) for i in range(0, len(raw) - 23, 24)]
    x = pd.DataFrame(rows, columns=["s", "o", "c", "l", "h", "v"])
    x = x[x["v"] > 0]
    if not len(x):
        return pd.DataFrame(columns=["t", "o", "h", "l", "c"])
    x["t"] = pd.Timestamp(day) + pd.to_timedelta(x["s"], unit="s")
    g = x.groupby(x["t"].dt.floor("h"))
    return pd.DataFrame({"o": g["o"].first(), "h": g["h"].max(), "l": g["l"].min(), "c": g["c"].last()}).reset_index()


def update_market(m: Market, until: date | None = None, max_days: int = 60, verbose: bool = True) -> dict:
    """Append complete UTC days after the file's last bar. The price scale of the raw feed is
    calibrated against the last stored day, so the appended bars match the file exactly."""
    p = MDATA / m.file
    old = pd.read_csv(p)
    last = pd.Timestamp(old["time_utc"].iloc[-1])
    until = until or (datetime.now(timezone.utc).date() - timedelta(days=1))
    days = [last.date() + timedelta(days=i) for i in range((until - last.date()).days + 1)][:max_days]
    got, failed = [], []
    for d in days:
        x = _fetch_day_h1(m.duka, d)
        if x is None:
            failed.append(str(d)); continue
        if len(x):
            got.append(x)
        time.sleep(0.3)
    if not got:
        return {"market": m.key, "bars_added": 0, "failed_days": failed}
    new = pd.concat(got, ignore_index=True)
    ref = old.assign(t=pd.to_datetime(old["time_utc"])).set_index("t")["close"]
    both = new.set_index("t")["c"].reindex(ref.index).dropna()
    scale = None
    for s in (1, 10, 100, 1000, 10000, 100000):
        if len(both) and np.allclose(both / s, ref.reindex(both.index), rtol=2e-4):
            scale = s
            break
    if scale is None:
        # no overlap to calibrate on: pick the scale that puts the first new close nearest the last stored close
        c0, r0 = float(new["c"].iloc[0]), float(old["close"].iloc[-1])
        scale = min((1, 10, 100, 1000, 10000, 100000), key=lambda s: abs(np.log((c0 / s) / r0)))
    add = pd.DataFrame({"time_utc": new["t"].dt.strftime("%Y-%m-%d %H:%M"), "open": new["o"] / scale,
                        "high": new["h"] / scale, "low": new["l"] / scale, "close": new["c"] / scale})
    merged = pd.concat([old, add], ignore_index=True).drop_duplicates("time_utc", keep="last").sort_values("time_utc")
    n_added = len(merged) - len(old)
    buf = io.StringIO()
    merged.to_csv(buf, index=False)
    with gzip.open(p, "wt") as fh:
        fh.write(buf.getvalue())
    if verbose:
        print(f"[update {m.key}] +{n_added} bars to {merged['time_utc'].iloc[-1]} (scale {scale}, {len(failed)} failed days)")
    return {"market": m.key, "bars_added": int(n_added), "failed_days": failed, "last_bar": merged["time_utc"].iloc[-1]}


def _fetch_day(inst: str, day: date, freq: str = "h") -> pd.DataFrame | None:
    """One UTC day of Dukascopy minute candles, aggregated to ``freq`` (None on a failed request)."""
    from .updater import _get
    b = _get(URL.format(inst=inst, y=day.year, m=day.month - 1, d=day.day))
    if b is None:
        return None
    if not b:
        return pd.DataFrame(columns=["t", "o", "h", "l", "c"])
    raw = lzma.decompress(b)
    rows = [struct.unpack(">5if", raw[i:i + 24]) for i in range(0, len(raw) - 23, 24)]
    x = pd.DataFrame(rows, columns=["s", "o", "c", "l", "h", "v"])
    x = x[x["v"] > 0]
    if not len(x):
        return pd.DataFrame(columns=["t", "o", "h", "l", "c"])
    x["t"] = pd.Timestamp(day) + pd.to_timedelta(x["s"], unit="s")
    g = x.groupby(x["t"].dt.floor(freq))
    return pd.DataFrame({"o": g["o"].first(), "h": g["h"].max(), "l": g["l"].min(), "c": g["c"].last()}).reset_index()


def lower_file(m: Market):
    return MDATA / m.file.replace("_h1.", "_m15.")


def _scale(new: pd.DataFrame, m: Market) -> int | None:
    """Price scale of the raw feed, calibrated so the :45 bar's close equals the hourly close."""
    h1 = pd.read_csv(MDATA / m.file)
    ref = h1.assign(t=pd.to_datetime(h1["time_utc"])).set_index("t")["close"]
    q = new[new["t"].dt.minute == 45].assign(t=lambda x: x["t"].dt.floor("h")).set_index("t")["c"]
    both = q.reindex(ref.index).dropna()
    for sc in (1, 10, 100, 1000, 10000, 100000):
        if len(both) and np.median(np.abs(both / sc / ref.reindex(both.index) - 1)) < 2e-4:
            return sc
    return None


def fetch_lower(m: Market, start: str | None = None, until: date | None = None, workers: int = 1,
                chunk_days: int = 20, pause: float = 0.5, verbose: bool = True) -> dict:
    """Download (or extend) 15-minute bars for a market, from its discovery start or the day after
    the last stored bar. Saves after every ``chunk_days`` so an interrupted download resumes where
    it stopped; failed days are retried once at the end. Dukascopy throttles bursts, so the
    default is one request at a time."""
    from concurrent.futures import ThreadPoolExecutor
    p = lower_file(m)
    until = until or (datetime.now(timezone.utc).date() - timedelta(days=1))
    old = pd.read_csv(p) if p.exists() else None
    cursor = (pd.Timestamp(old["time_utc"].iloc[-1]).date() + timedelta(days=1) if old is not None
              else pd.Timestamp(start or m.splits["discovery"][0]).date())
    n0 = 0 if old is None else len(old)
    state = {"scale": None, "failed": []}

    def get(d):
        x = _fetch_day(m.duka, d, "15min")
        time.sleep(pause)
        return x

    def save(days):
        with ThreadPoolExecutor(workers) as ex:
            res = list(ex.map(get, days))
        bad = [d for d, x in zip(days, res) if x is None]
        got = [x for x in res if x is not None and len(x)]
        if got:
            new = pd.concat(got, ignore_index=True).sort_values("t")
            state["scale"] = state["scale"] or _scale(new, m)
            if state["scale"] is None:
                raise ValueError("price scale could not be calibrated against the hourly file")
            sc = state["scale"]
            add = pd.DataFrame({"time_utc": new["t"].dt.strftime("%Y-%m-%d %H:%M"), "open": new["o"] / sc,
                                "high": new["h"] / sc, "low": new["l"] / sc, "close": new["c"] / sc})
            cur = pd.read_csv(p) if p.exists() else None
            merged = add if cur is None else pd.concat([cur, add], ignore_index=True)
            merged = merged.drop_duplicates("time_utc", keep="last").sort_values("time_utc")
            buf = io.StringIO()
            merged.to_csv(buf, index=False)
            with gzip.open(p, "wt") as fh:
                fh.write(buf.getvalue())
        return bad

    while cursor <= until:
        days = [cursor + timedelta(days=i) for i in range(min(chunk_days, (until - cursor).days + 1))]
        try:
            state["failed"] += save(days)
        except ValueError as e:
            return {"market": m.key, "error": str(e)}
        cursor = days[-1] + timedelta(days=1)
        if verbose:
            print(f"[m15 {m.key}] through {days[-1]} ({len(state['failed'])} failed days)", flush=True)
    retry = state["failed"]
    state["failed"] = save(retry) if retry else []
    n1 = len(pd.read_csv(p)) if p.exists() else 0
    return {"market": m.key, "bars_added": int(n1 - n0), "failed_days": [str(d) for d in state["failed"]]}


def fetch_full(m: Market, start: str, until: date | None = None, workers: int = 3, chunk_days: int = 30,
               pause: float = 0.2, plausible: tuple = (3.0, 200.0), verbose: bool = True) -> dict:
    """First download of a new market: hourly and 15-minute files built from the same minute data,
    resuming from whatever is already saved. With nothing to calibrate against, the raw feed's
    price scale is the one that puts prices in the ``plausible`` range (silver: $3-200)."""
    from concurrent.futures import ThreadPoolExecutor
    until = until or (datetime.now(timezone.utc).date() - timedelta(days=1))
    out = {"h": MDATA / m.file, "15min": lower_file(m)}
    cur = None
    if out["h"].exists():
        cur = pd.Timestamp(pd.read_csv(out["h"])["time_utc"].iloc[-1]).date() + timedelta(days=1)
    cursor = cur or pd.Timestamp(start).date()
    scale, failed = None, []

    def get(d):
        x = _fetch_day(m.duka, d, "1min")
        time.sleep(pause)
        return x

    while cursor <= until:
        days = [cursor + timedelta(days=i) for i in range(min(chunk_days, (until - cursor).days + 1))]
        with ThreadPoolExecutor(workers) as ex:
            res = list(ex.map(get, days))
        failed += [str(d) for d, x in zip(days, res) if x is None]
        got = [x for x in res if x is not None and len(x)]
        if got:
            mins = pd.concat(got, ignore_index=True).sort_values("t")
            if scale is None:
                c0 = float(mins["c"].iloc[0])
                scale = next((sc for sc in (1, 10, 100, 1000, 10000, 100000) if plausible[0] <= c0 / sc <= plausible[1]), None)
                if scale is None:
                    return {"market": m.key, "error": f"no scale puts {c0} in {plausible}"}
            for freq, p in out.items():
                g = mins.groupby(mins["t"].dt.floor(freq))
                add = pd.DataFrame({"time_utc": g["t"].first().index.strftime("%Y-%m-%d %H:%M"),
                                    "open": g["o"].first().values / scale, "high": g["h"].max().values / scale,
                                    "low": g["l"].min().values / scale, "close": g["c"].last().values / scale})
                old = pd.read_csv(p) if p.exists() else None
                merged = add if old is None else pd.concat([old, add], ignore_index=True)
                merged = merged.drop_duplicates("time_utc", keep="last").sort_values("time_utc")
                buf = io.StringIO()
                merged.to_csv(buf, index=False)
                with gzip.open(p, "wt") as fh:
                    fh.write(buf.getvalue())
        cursor = days[-1] + timedelta(days=1)
        if verbose:
            print(f"[full {m.key}] through {days[-1]} ({len(failed)} failed days)", flush=True)
    return {"market": m.key, "failed_days": failed, "scale": scale}


def load_lower(m: Market) -> pd.DataFrame | None:
    p = lower_file(m)
    if not p.exists():
        return None
    df = pd.read_csv(p)
    df["t"] = pd.to_datetime(df["time_utc"])
    df = df[df["high"] != df["low"]].sort_values("t").drop_duplicates("t", keep="last").reset_index(drop=True)
    df["tc"] = df["t"] + pd.Timedelta(minutes=15)
    return df[["t", "tc", "open", "high", "low", "close"]]


def update_all(verbose: bool = True, max_behind_days: int = 60, budget_s: float = 1800) -> list[dict]:
    """Daily top-up of every market after gold. A market whose stored history ends more than
    ``max_behind_days`` ago still needs its first download (aurum-history.yml), so it is skipped
    here: a backfill inside the daily tracker runs past the job's timeout and nothing is saved.
    Once ``budget_s`` seconds have gone, the remaining markets wait for the next run."""
    out, t0 = [], time.time()
    today = datetime.now(timezone.utc).date()
    for k in ORDER[1:]:
        if time.time() - t0 > budget_s:
            out.append({"market": k, "skipped": "time budget used"})
            continue
        try:
            last = pd.Timestamp(pd.read_csv(MDATA / MARKETS[k].file)["time_utc"].iloc[-1]).date()
            if (today - last).days > max_behind_days:
                out.append({"market": k, "skipped": f"history ends {last}: run aurum-history.yml"})
                print(f"[update {k}] skipped: history ends {last}, run the Aurum market history workflow")
                continue
            out.append(update_market(MARKETS[k], verbose=verbose))
            if lower_file(MARKETS[k]).exists():
                out.append(fetch_lower(MARKETS[k], verbose=verbose))
        except Exception as e:  # noqa: BLE001 - one market's feed must not stop the others
            out.append({"market": k, "error": str(e)})
            print(f"[update {k}] failed: {e}")
    return out


# ------------------------------------------------------------------ orchestration


def run_market(key: str, frames: dict, R_gold: dict, ledger=None, smc: bool = False) -> dict:
    from . import opportunity as OP, fingerprints as FP, tracking as TK, examples as EX, smc as SMC, lexicon as LX
    from .ledger import Ledger
    from .stats import jsonable
    led = ledger or Ledger()
    lab = MarketLab(key, frames)
    frames[key] = lab.f
    out = {"market": key, "name": MARKETS[key].name, "cost_note": MARKETS[key].cost_note,
           "splits": {k: v for k, v in MARKETS[key].splits.items() if k != "archive"}}
    with market_context(MARKETS[key]):
        steps = [
            ("opportunity", lambda: OP.run(lab, led, first_year=MARKETS[key].first_year)),
            ("fingerprints", lambda: FP.run(lab.opp, led, market=key)),
            # gold's warning-sign verdicts are not carried over: reasons cite only this market's own findings
            ("tracking", lambda: TK.track(lab, lab.opp, out.get("opportunity", {}), [], market=key,
                                          lexicon=(R_gold.get("lexicon") or {}).get(key))),
            ("examples", lambda: EX.build(lab, lab.opp, [], out.get("opportunity", {}), per_quadrant=2)),
        ]
        if smc:  # the SMC/ICT study refits the quality model, so it runs with the weekly cycle only
            m = MARKETS[key]
            steps.append(("smc", lambda: _smc(lab, led, key)))
            steps.append(("lexicon", lambda: LX.run(lab, led, market=key)))
        for name, fn in steps:
            t0 = time.time()
            try:
                out[name] = jsonable(fn())
                print(f"[{key}:{name}] done in {time.time() - t0:.0f}s")
            except Exception as e:  # noqa: BLE001
                import traceback
                out[name] = {"error": f"{type(e).__name__}: {e}"}
                print(f"[{key}:{name}] failed: {e}")
                traceback.print_exc()
    return out


def _smc(lab, led, key: str) -> dict:
    """The SMC/ICT study for one market, on hourly bars and on 15-minute bars when they exist."""
    from . import smc as SMC
    from .simulator import Path
    m = MARKETS[key]
    low = load_lower(m)
    # only a complete history is used: a download still in progress would leave the later years out
    if low is not None and low["tc"].max() < lab.f["tc"].max() - pd.Timedelta(days=7):
        print(f"[smc {key}] 15-minute history ends {low['tc'].max()}: hourly only until it is complete")
        low = None
    lp = Path.build(lab.f, low) if low is not None else None
    return SMC.run(lab, led, market=key, first_year=m.first_year, cfg=LabConfig(costs=m.costs, trade=m.trade),
                   lower=low, lower_path=lp)


def run_all(R_gold: dict, ledger=None, only: list[str] | None = None, smc: bool = False) -> dict:
    frames: dict = {}
    res = {}
    for k in (only or ORDER[1:]):
        res[k] = run_market(k, frames, R_gold, ledger, smc=smc)
    return res


def split_smc(markets: dict) -> dict:
    """Move each market's SMC study out of the market results (it is kept under R["smc"])."""
    return {k: v.pop("smc") for k, v in markets.items() if isinstance(v, dict) and "smc" in v}
