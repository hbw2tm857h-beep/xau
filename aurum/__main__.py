"""Command line:  python -m aurum <command>

  run         full research run (+ experiments, + dashboard)       [--budget N] [--rebuild] [--trades my.csv]
  experiment  run N more experiments from the queue                 [--budget N]
  audit       look-ahead / leakage audit of features and setups
  dashboard   rebuild the dashboard from the last run
  template    print the personal-trades CSV template
  update      download new candles from Dukascopy (complete UTC days)
  ingest      read your trade files in aurum/inbox/ (broker exports, CSV, manual, screenshots queue)  [--tz HOURS]
  personal    ingest + personal edge report only (fast)
  history     rebuild aurum/HISTORY.json (the project explained, creation to now)
  cycle       one autonomous research cycle: update -> experiments -> forward test -> log  [--budget N] [--no-fetch]
  lexicon     the Aurum language (Tide, Pulse, Ground, Clock, Hand) on every market
  smc         the SMC/ICT study for gold and every other market (also part of the weekly cycle)
  opportunity opportunity intelligence only: quality model, fingerprints, bot near misses, forward tracking,
              then the same layer for every other traded market (BTC, ETH, US indices)  [--no-fetch]
  discord     rebuild the Discord views (aurum/store/discord.json + charts)  [--post cycle|track]
"""
from __future__ import annotations

import argparse
import json


def main():
    ap = argparse.ArgumentParser(prog="aurum")
    ap.add_argument("command", choices=["run", "experiment", "audit", "dashboard", "template", "update", "cycle", "history", "ingest", "personal",
                                        "opportunity", "discord", "smc", "lexicon"])
    ap.add_argument("--budget", type=int, default=60)
    ap.add_argument("--rebuild", action="store_true")
    ap.add_argument("--trades", default=None)
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--tz", type=float, default=None, help="ingest: force the broker clock offset (hours ahead of UTC)")
    ap.add_argument("--skip-if-recent", type=float, default=0.0,
                    help="cycle: do nothing if the last cycle finished less than this many hours ago")
    ap.add_argument("--post", choices=["cycle", "track"], default=None,
                    help="discord: post a report to the AURUM_DISCORD_WEBHOOK channel")
    a = ap.parse_args()
    if a.command == "run":
        from .pipeline import run
        run(a.budget, a.rebuild, a.trades)
    elif a.command == "experiment":
        from .pipeline import run
        run(a.budget, False, a.trades)
    elif a.command == "audit":
        from .config import STORE
        from . import data as D
        from .validation import truncation_audit, setup_truncation_audit
        h1 = D.load_h1()
        fa = truncation_audit(h1)
        sa = setup_truncation_audit(h1)
        bad = fa[fa["mismatches"] > 0]
        out = {"feature_columns_checked": int(len(fa)), "feature_checks": int(fa["checks"].sum()),
               "feature_mismatches": int(fa["mismatches"].sum()), "mismatched_columns": bad["column"].tolist(),
               **sa}
        (STORE / "leakage_audit.json").write_text(json.dumps(out, indent=1))
        print(json.dumps(out, indent=1))
    elif a.command == "dashboard":
        from .pipeline import Lab
        from .config import OUTPUT
        from .dashboard import build
        R = json.loads((OUTPUT / "lab_results.json").read_text())
        build(R, Lab())
    elif a.command == "update":
        from .updater import update
        update()
    elif a.command == "cycle":
        from .cycle import run_cycle, hours_since_last
        h = hours_since_last()
        if a.skip_if_recent and h is not None and h < a.skip_if_recent:
            print(f"[cycle] last cycle {h:.1f}h ago (< {a.skip_if_recent}h): skipping, results are current")
        else:
            run_cycle(a.budget, fetch=not a.no_fetch, user_trades=a.trades)
    elif a.command == "history":
        from .history import write
        print(f"wrote {write()}")
    elif a.command == "ingest":
        from .ingest import ingest
        ingest(tz_offset=a.tz)
    elif a.command == "personal":
        from .ingest import ingest
        from .pipeline import Lab
        from .config import OUTPUT, STORE
        from . import personal as PS
        ingest(tz_offset=a.tz)
        R = json.loads((OUTPUT / "lab_results.json").read_text())
        rep = PS.run(Lab(), R, label="owner")
        (STORE / "personal" / "report.json").write_text(json.dumps(rep, default=str))
        print(json.dumps({k: rep.get(k) for k in ("status", "n", "date_range", "r_basis")}, default=str))
        if rep.get("status") == "ok":
            print("Directional verdict:", rep["directional"]["verdict"])
    elif a.command == "lexicon":
        from .config import OUTPUT
        from .pipeline import Lab
        from .stats import jsonable
        from . import markets as MK, opportunity as OP, lexicon as LX
        p = OUTPUT / "lab_results.json"
        R = json.loads(p.read_text()) if p.exists() else {}
        lab = Lab()
        lab.opp = OP.build(lab)
        R["lexicon"] = {"gold": LX.run(lab)}
        frames: dict = {}
        for k in MK.ORDER[1:]:
            mlab = MK.MarketLab(k, frames)
            frames[k] = mlab.f
            m = MK.MARKETS[k]
            with MK.market_context(m):
                mlab.opp = OP.build(mlab, first_year=m.first_year)
                R["lexicon"][k] = LX.run(mlab, market=k)
        R["lexicon_all"] = LX.consolidate(R["lexicon"])
        p.write_text(json.dumps(jsonable(R), default=str))
        from .discord_view import build as dbuild
        dbuild(R)
    elif a.command == "smc":
        from .config import OUTPUT
        from .pipeline import Lab, opportunity_block
        from .stats import jsonable
        from . import markets as MK, opportunity as OP, smc as SMC
        p = OUTPUT / "lab_results.json"
        R = json.loads(p.read_text()) if p.exists() else {}
        lab = Lab()
        lab.opp = OP.build(lab)
        from .frame import load_m15_cached
        R["smc"] = {"gold": SMC.run(lab, lower=load_m15_cached())}
        frames: dict = {}
        for k in MK.ORDER[1:]:
            mlab = MK.MarketLab(k, frames)
            frames[k] = mlab.f
            m = MK.MARKETS[k]
            with MK.market_context(m):
                mlab.opp = OP.build(mlab, first_year=m.first_year)
                R["smc"][k] = MK._smc(mlab, None, k)
        p.write_text(json.dumps(jsonable(R), default=str))
        from .discord_view import build as dbuild
        dbuild(R)
    elif a.command == "opportunity":
        from .config import OUTPUT
        from .pipeline import Lab, opportunity_block
        from .stats import jsonable
        grew = False
        if not a.no_fetch:
            from .updater import update
            grew = update().get("bars_added", 0) > 0
        p = OUTPUT / "lab_results.json"
        R = json.loads(p.read_text()) if p.exists() else {}
        R.update(opportunity_block(Lab(rebuild=grew or a.rebuild), R))  # tracking reads R["lexicon"] for readings
        from . import markets as MK
        if not a.no_fetch:
            MK.update_all()
        R["markets"] = MK.run_all(R)
        OUTPUT.mkdir(exist_ok=True)
        p.write_text(json.dumps(jsonable(R), default=str))
        from .discord_view import build as dbuild
        dbuild(R)
    elif a.command == "discord":
        from .config import OUTPUT
        from .discord_view import build as dbuild, post
        R = json.loads((OUTPUT / "lab_results.json").read_text())
        views = dbuild(R)
        if a.post:
            post(views, a.post)
    elif a.command == "template":
        from .ingest import MANUAL_TEMPLATE
        print(MANUAL_TEMPLATE)


if __name__ == "__main__":
    main()
