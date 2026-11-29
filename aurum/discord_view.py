"""Aurum in Discord: the research dashboard as a set of embeds.

``build(R)`` turns the latest results into aurum/store/discord.json (one ready-made embed per
view, plus concrete examples) and PNG charts in aurum/store/discord/. The LumnFx Discord app's
``/aurum`` command reads that file from GitHub and shows any view, with a menu to move between
them, so nothing has to run on a server for the views to stay current.

``post(views, kind)`` sends a report to the staff-only channel behind the AURUM_DISCORD_WEBHOOK
secret: the full picture after a research cycle, or a short forward-tracking update after the
daily run (only when something new happened). Research results are never posted to public
channels.
"""
from __future__ import annotations

import json
import os
import time
import urllib.request

import numpy as np

from .config import STORE

OUT = STORE / "discord.json"
IMG = STORE / "discord"
REPO_RAW = "https://raw.githubusercontent.com/hbw2tm857h-beep/xau/{branch}/aurum/store/discord/{name}?v={v}"
PETROL, MINT, AMBER, RED = 0x008A6C, 0x4FD1A8, 0xE0A03A, 0xEB6263

ORDER = [
    ("overview", "Overview", "Where the research stands"),
    ("quality", "Quality deciles", "Does a higher estimate mean a better trade?"),
    ("calibration", "Calibration", "Are the probabilities honest?"),
    ("anatomy", "Failure anatomy", "How opportunities fail and succeed"),
    ("causes", "Poor vs strong", "What poor and strong opportunities have in common"),
    ("fingerprints", "Fingerprints", "Conditions that flip or only matter in context"),
    ("quadrants", "Good/bad x won/lost", "Good trades that lost, bad trades that won"),
    ("rejection", "Rejections", "What the quality filter would turn down"),
    ("bot", "The bot's signals", "signals.py through the quality lens, and its near misses"),
    ("sides", "Long vs short", "Direction and regime"),
    ("hypotheses", "Hypotheses", "What passed, what failed"),
    ("forward", "Forward test", "Live predictions and outcomes"),
    ("limits", "Evidence and limits", "How strong the evidence is"),
    ("example", "Example", "A past decision as it looked at the time"),
    ("markets", "All markets", "Every traded market, each on its own model"),
    ("smc", "SMC / ICT", "Smart-money concepts tested as exact rules"),
    ("lexicon", "The language", "Tide, Pulse, Ground, Clock, Hand: what each word means"),
]
MARKET_NAMES = {"btc": "Bitcoin", "eth": "Ether", "spx": "S&P 500", "ndx": "Nasdaq 100", "dji": "Dow", "rut": "Russell 2000"}


def order(R: dict) -> list:
    """The fixed views, then one view per market that has results."""
    return ORDER + [(f"mk_{k}", v.get("name") or MARKET_NAMES.get(k, k), "Opportunity model for this market")
                    for k, v in (R.get("markets") or {}).items()]


def sg(x, d: int = 2) -> str:
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{d}f}"


def pc(x, d: int = 0) -> str:
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{100 * x:.{d}f}%"


def _clip(s: str, n: int) -> str:
    return s if len(s) <= n else s[: n - 2] + " …"


def _embed(title: str, desc: str, fields: list | None = None, color: int = PETROL, image: str | None = None,
           footer: str | None = None) -> dict:
    e = {"title": _clip(title, 250), "description": _clip(desc, 3900), "color": color}
    if fields:
        e["fields"] = [{"name": _clip(n, 250), "value": _clip(v, 1000) or "-", "inline": il} for n, v, il in fields[:20]]
    if image:
        e["image"] = {"url": image}
    if footer:
        e["footer"] = {"text": _clip(footer, 2000)}
    return e


def _size(e: dict) -> int:
    return len(e.get("title", "")) + len(e.get("description", "")) + len((e.get("footer") or {}).get("text", "")) + \
        sum(len(f["name"]) + len(f["value"]) for f in e.get("fields", []))


# ------------------------------------------------------------------ charts


def charts(R: dict) -> dict[str, str]:
    """PNG charts (light text on Discord's dark theme). Returns name -> file name."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return {}
    IMG.mkdir(parents=True, exist_ok=True)
    op = R.get("opportunity") or {}
    ev = (op.get("evaluation") or {}).get("validation") or {}
    out = {}
    plt.rcParams.update({"figure.facecolor": "#2b2d31", "axes.facecolor": "#2b2d31", "axes.edgecolor": "#6d6f78",
                         "text.color": "#dbdee1", "axes.labelcolor": "#dbdee1", "xtick.color": "#b5bac1",
                         "ytick.color": "#b5bac1", "font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
    dec = ev.get("deciles") or []
    if dec:
        fig, ax = plt.subplots(figsize=(8, 3.8), dpi=110)
        x = [d["decile"] for d in dec]
        y = [d["avg_r"] for d in dec]
        ax.bar(x, y, color=["#4fd1a8" if v > 0 else ("#008a6c" if k >= 8 else "#6d6f78") for k, v in zip(x, y)])
        ax.plot(x, [d["pred_r"] for d in dec], "o-", color="#e0a03a", lw=1.5, ms=4, label="predicted")
        ax.axhline(0, color="#b5bac1", lw=0.8)
        ax.set_xticks(x)
        ax.set_xlabel("quality decile (1 = poorest, 10 = best), validation 2018-21")
        ax.set_ylabel("average net R")
        ax.legend(frameon=False, loc="upper left")
        fig.tight_layout(); fig.savefig(IMG / "deciles.png"); plt.close(fig)
        out["deciles"] = "deciles.png"
    cal = (ev.get("calibration") or {}).get("hit1", {}).get("curve") or []
    if cal:
        fig, ax = plt.subplots(figsize=(5, 4.2), dpi=110)
        ax.plot([0, 1], [0, 1], color="#6d6f78", lw=1, ls="--")
        ax.plot([c["pred"] for c in cal], [c["obs"] for c in cal], "o-", color="#4fd1a8")
        lo = min(min(c["pred"] for c in cal), min(c["obs"] for c in cal)) - 0.03
        hi = max(max(c["pred"] for c in cal), max(c["obs"] for c in cal)) + 0.03
        ax.set_xlim(lo, hi); ax.set_ylim(lo, hi)
        ax.set_xlabel("predicted chance of +1R before -1R"); ax.set_ylabel("what happened")
        fig.tight_layout(); fig.savefig(IMG / "calibration.png"); plt.close(fig)
        out["calibration"] = "calibration.png"
    an = op.get("anatomy") or []
    if an:
        fig, ax = plt.subplots(figsize=(8, 4.4), dpi=110)
        names = [a["name"] for a in an][::-1]
        shares = [a["share"] for a in an][::-1]
        ax.barh(names, shares, color=["#4fd1a8" if a["id"].startswith("W") else "#eb6263" for a in an][::-1])
        ax.set_xlabel("share of all candidates (2008-21)")
        fig.tight_layout(); fig.savefig(IMG / "anatomy.png"); plt.close(fig)
        out["anatomy"] = "anatomy.png"
    return out


# ------------------------------------------------------------------ views


def views(R: dict, img: dict[str, str]) -> dict[str, dict]:
    op = R.get("opportunity") or {}
    ev = op.get("evaluation") or {}
    va, di = ev.get("validation") or {}, ev.get("discovery") or {}
    g = op.get("gate") or {}
    fp = R.get("fingerprints") or {}
    nm = R.get("nearmiss") or {}
    tk = R.get("tracking") or {}
    ex = R.get("experiments") or {}
    V: dict[str, dict] = {}
    err = [k for k in ("opportunity", "fingerprints", "nearmiss", "tracking") if (R.get(k) or {}).get("error")]

    # overview
    passed = g.get("passed")
    checks = g.get("checks") or {}
    names = {"top_minus_rest": "Best 30% ahead by 0.05R+", "top_minus_rest_t": "Significant (t ≥ 2)",
             "top_net_positive": "Best 30% profitable after costs", "monotonic": "Deciles in order",
             "calibrated": "Probabilities honest", "discovery_same_sign": "Same in 2011-17"}
    gate_txt = "\n".join(f"{'✅' if v else '❌'} {names.get(k, k)}" for k, v in checks.items())
    ho = op.get("holdout") or {}
    desc = (f"**Quality model {op.get('model_id', '?')}** ranks every candidate before its outcome is known.\n"
            f"Validation (2018-21, never used to fit): best 30% **{sg((va.get('top30') or {}).get('avg_r'))}R**, "
            f"all candidates **{sg((va.get('all') or {}).get('avg_r'))}R**, poorest 30% **{sg((va.get('bottom30') or {}).get('avg_r'))}R** a trade after costs.\n"
            f"Gate: **{'passed' if passed else 'not passed'}**. Holdout: {ho.get('status', 'sealed')}.")
    fields = [("Gate checks", gate_txt or "not run", True),
              ("Universe", f"{(op.get('universe') or {}).get('candidates', 0):,} candidates, {(op.get('universe') or {}).get('setups', 0)} setups x 2 sides", True),
              ("Forward test", f"{tk.get('predictions', 0)} predictions, {tk.get('resolved', 0)} resolved", True),
              ("Trials counted", f"{ex.get('n_trials_total', 0):,}", True)]
    if err:
        fields.append(("Errors in the last run", ", ".join(err), False))
    V["overview"] = _embed("Aurum: market opportunity intelligence", desc, fields,
                           color=MINT if passed else AMBER, footer=f"Updated {R.get('generated', '')} UTC · research only, no orders")

    # quality deciles
    rows = ["dec   n     avg R   +1R first  pred R"]
    for d in va.get("deciles") or []:
        rows.append(f"{d['decile']:>3} {d['n']:>5} {d['avg_r']:+8.3f}   {d['hit1']:6.1%}   {d['pred_r']:+.3f}")
    desc = (f"Every candidate is scored by a model trained only on earlier years. Higher deciles should do better.\n"
            f"```\n" + "\n".join(rows) + "\n```"
            f"Rank agreement (Spearman): **{sg(va.get('spearman_decile'))}** · best 30% vs rest **{sg(va.get('top_minus_rest'))}R** "
            f"(t {sg(va.get('top_minus_rest_t'), 1)}) · discovery years (2011-17): {sg(di.get('top_minus_rest'))}R (t {sg(di.get('top_minus_rest_t'), 1)})")
    nb = va.get("neighbourhood") or {}
    cs = va.get("cost_stress") or {}
    fields = [("Selection size (avg R)", "\n".join(f"{k}: {sg(v['avg_r'])}R (n {v['n']})" for k, v in nb.items()), True),
              ("Cost stress, best 30%", "\n".join(f"costs {k}: {sg(v['top_avg_r'])}R (all {sg(v['all_avg_r'])}R)" for k, v in cs.items()), True)]
    se = va.get("setup_vs_execution") or {}
    if se:
        fields.append(("Setup vs execution", f"Setup quality spread {sg(se.get('setup_spread'))}R; execution spread {sg(se.get('execution_spread'))}R "
                       "(best minus worst third).", False))
    V["quality"] = _embed("Quality deciles (validation)", desc, fields,
                          image=img.get("deciles"))

    # calibration
    c1 = (va.get("calibration") or {}).get("hit1") or {}
    c2 = (va.get("calibration") or {}).get("hit2") or {}
    ap = va.get("anatomy_prediction") or {}
    desc = (f"When the model says 40%, does it happen about 40% of the time?\n"
            f"+1R before -1R: calibration error **{pc(c1.get('ece'), 1)}**, Brier {c1.get('brier', 0):.4f} vs {c1.get('brier_base', 0):.4f} for a flat guess.\n"
            f"+2R before -1R: calibration error **{pc(c2.get('ece'), 1)}**, Brier {c2.get('brier', 0):.4f} vs {c2.get('brier_base', 0):.4f}.\n"
            f"Outcome shape guessed right **{pc(ap.get('accuracy'))}** of the time (always guessing '{ap.get('majority_class', '?')}': {pc(ap.get('majority_baseline'))}).")
    V["calibration"] = _embed("Calibration (validation)", desc, image=img.get("calibration"))

    # anatomy
    lines = []
    for a in op.get("anatomy") or []:
        lines.append(f"**{a['id']} {a['name']}** {pc(a['share'], 1)} · {sg(a['avg_r'])}R · in best 30%: {pc(a['share_top30'])}")
    defs = "\n".join(f"{d['id']}: {d['definition']}" for d in (op.get("anatomy_defs") or []))
    V["anatomy"] = _embed("How opportunities fail and succeed (2008-21)", "\n".join(lines), [("Definitions", defs, False)],
                          image=img.get("anatomy"))

    # causes: poor vs strong
    poor, strong = [], []
    for t in R.get("taxonomy") or []:
        if t.get("phase") == "ex_ante" and t.get("replicated"):
            (poor if (t.get("delta_r") or 0) < 0 else strong).append(f"{t['id']} {t.get('name', '')}: {sg(t.get('delta_r'))}R")
    for a in op.get("archetypes") or []:
        if "replicated" in a.get("verdict", "") and "did not" not in a["verdict"]:
            (poor if a["discovery"]["delta_r"] < 0 else strong).append(f"{a['id']} {a['name']}: {sg(a['discovery']['delta_r'])}R / {sg(a['validation']['delta_r'])}R")
    for s in (fp.get("discovered_states") or {}).get("rows") or []:
        if s.get("replicated"):
            (poor if s["disc_lift"] < 0 else strong).append(f"State {s['cluster']}: {s['description']} ({sg(s['disc_lift'])}R / {sg(s['valid_lift'])}R)")
    V["causes"] = _embed("What poor and strong opportunities share",
                         "Only effects that held in both discovery (2008-17) and validation (2018-21) are listed. "
                         "R figures are the difference against candidates without the condition.",
                         [("Poor opportunities", "\n".join(poor[:14]) or "none replicated", False),
                          ("Strong opportunities", "\n".join(strong[:14]) or "none replicated", False)])

    # fingerprints
    cf = fp.get("context_flips") or {}
    flips = [r for r in cf.get("rows") or [] if r.get("replicated")][:8]
    fl = "\n".join(f"{r['name']} — {r['kind']} when {r['context']} = {r['value']}: {sg(r['delta'])}R here vs {sg(r['overall_delta'])}R overall "
                   f"(validation {sg(r['valid_delta'])}R)" for r in flips) or "none replicated"
    ct_fields = []
    for c in (fp.get("contrasts") or {}).get("contrasts") or []:
        rep = [l for l in c["leaves"] if l["replicated"]][:3]
        txt = "\n".join(f"{'▲' if l['disc_lift'] > 0 else '▼'} {l['rule']} ({pc(l['disc_rate'])} vs {pc(c['base_disc'])}; validation {pc(l['valid_rate'])} vs {pc(c['base_valid'])})" for l in rep)
        ct_fields.append((f"{c['title']} ({c['replicated']} rules held)", txt or "no rule held up in validation", False))
    V["fingerprints"] = _embed("Fingerprints: conditions that change meaning in context",
                               f"Context cells tested: {cf.get('cells', 0)} (about {int(cf.get('expected_false_p05', 0))} would look significant by luck). "
                               f"Held up in validation: **{cf.get('replicated', 0)}**.\n" + fl, ct_fields)

    # quadrants
    qf = []
    for q in op.get("quadrants") or []:
        top = ", ".join(f"{x['name']} {pc(x['share'])}" for x in q["anatomy"][:3])
        qf.append((f"{q['label']} (n {q['n']:,})", f"avg {sg(q['avg_r'])}R · heat {q['mae']:.2f}R · best excursion {q['mfe']:.2f}R\n{top}", False))
    V["quadrants"] = _embed("Good and bad opportunities, winners and losers",
                            "Good = best 30% by the model's estimate before entry; poor = bottom 30%. A loss does not make a signal bad.", qf)

    # rejection
    desc = (f"If the poorest 30% were turned down (validation):\n"
            f"Rejected candidates averaged **{sg((va.get('bottom30') or {}).get('avg_r'))}R**.\n"
            f"Strong opportunities (+2R before -1R) wrongly rejected: **{pc(va.get('false_rejection_rate'))}** (a coin would reject 30%).\n"
            f"Strong opportunities kept in the best 30%: **{pc(va.get('recall_strong_top30'))}**.\n"
            f"Precision in the best 30%: {pc(va.get('precision_top_hit1'))} reach +1R first, against {pc(va.get('base_hit1'))} for all.")
    V["rejection"] = _embed("False-signal rejection", desc)

    # bot
    b = nm.get("bot") or {}
    tiers = "\n".join(f"{t['tier']}: {t['n']} trades, {sg(t['avg_r'])}R, {pc(t['win'])} won" for t in b.get("by_tier") or [])
    nf = [(f"Without '{n['name']}'", f"{n['n']} extra setups at {sg((n['all'] or {}).get('avg_r'))}R vs the bot's {sg(n['bot_avg_r'])}R · "
           f"best-30% of them: {n['rescued_n']} at {sg(n.get('rescued_avg_r'))}R\n{n['verdict']}", False) for n in nm.get("near_misses") or []]
    V["bot"] = _embed("The bot's own signals, by quality estimate (2008-21)",
                      f"{b.get('n', 0)} replayed signals.py trades scored by the model live in their year. "
                      f"Best 30% vs rest: t {sg(b.get('top_minus_rest_t'), 1)}.\n{tiers}\n-# {nm.get('note', '')}", nf)

    # sides
    dr = "\n".join(f"{'Long ' if d['direction'] > 0 else 'Short'}: all {sg(d['all_avg_r'])}R (n {d['n']:,}) · best 30% {sg(d['top_avg_r'])}R (n {d['top_n']:,})" for d in va.get("direction") or [])
    rg = "\n".join(f"{r['regime']:<7} {'L' if r['direction'] > 0 else 'S'}  all {sg(r['all_avg_r'])}  best {sg(r['top_avg_r'])}  poorest {sg(r['bottom_avg_r'])}"
                   for r in va.get("regime_direction") or [])
    V["sides"] = _embed("Long vs short, by daily regime (validation)", dr + f"\n```\n{rg}\n```")

    # hypotheses
    st = ex.get("status_counts") or {}
    hl = "\n".join(f"{k.replace('_', ' ')}: {v}" for k, v in sorted(st.items(), key=lambda x: -x[1]))
    disc = [d for d in R.get("discoveries") or [] if d.get("status") in ("validated", "weak_holdout", "passed_validation")][:6]
    dl = "\n".join(f"{d.get('status')}: {_clip(d.get('definition') or '', 140)}" for d in disc) or "none"
    V["hypotheses"] = _embed("Hypotheses: passed, weak, failed",
                             f"{ex.get('n_hypotheses', 0):,} hypotheses tested, {ex.get('n_trials_total', 0):,} trials counted for the multiple-testing correction.\n"
                             f"Opportunity model gate: **{'passed' if passed else 'failed'}** (pre-registered, not adjusted after the result).",
                             [("Status of every hypothesis", hl or "none", True), ("Strongest surviving", dl, False)])

    # forward
    by = "\n".join(f"{k}: {v['n']} resolved, {sg(v['avg_r'])}R" for k, v in (tk.get("by_tier") or {}).items()) or "none resolved yet"
    rec = "\n".join(f"{x['decision_time'][:16]} {x['setup']} {'L' if x['direction'] > 0 else 'S'} {x['tier']} → {sg(x['outcome']['r'])}R {x['outcome']['anatomy_name']}"
                    + (" ⚠ new pattern" if x["outcome"]["unknown_pattern"] else "") for x in (tk.get("recent") or [])[-8:]) or "none yet"
    op_ = "\n".join(f"{x['decision_time'][:16]} {x['setup']} {'L' if x['direction'] > 0 else 'S'} {x['tier']} ({sg(x['pred']['r'])}R expected)"
                    for x in (tk.get("open_list") or [])[-8:]) or "none"
    desc = (f"Model {tk.get('model_id', '?')} frozen at {(tk.get('frozen') or {}).get('frozen_at', '?')}; every candidate after that is predicted before its outcome exists.\n"
            f"Predictions **{tk.get('predictions', 0)}**, resolved **{tk.get('resolved', 0)}**, waiting {tk.get('open', 0)}."
            + (f" {tk['backfilled']} were logged after their window had closed (first run); the model was frozen before them all." if tk.get("backfilled") else ""))
    if tk.get("resolved"):
        desc += (f"\nCalibration so far: predicted {pc(tk.get('pred_hit1_mean'))} reach +1R first, {pc(tk.get('obs_hit1_mean'))} did "
                 f"(Brier {tk.get('brier_hit1', 0):.3f} vs {tk.get('brier_hit1_base', 0):.3f}). Outcome shape right {pc(tk.get('anatomy_accuracy'))}. "
                 f"Unknown path patterns: {tk.get('unknown_patterns', 0)}.")
    V["forward"] = _embed("Forward test", desc, [("By tier", by, True), ("Latest outcomes", rec, False), ("Waiting", op_, False)])

    # limits
    lim = [
        "The candidates are mechanical stand-ins for discretionary setups; the model rates market states, not a person's judgement.",
        "Costs are modelled (spread floor $0.20 or 0.8 bp, slippage 2% of ATR, x3 in news), not taken from a broker's history.",
        "The holdout (2022-26) was already seen by earlier research rounds, so it is out of sample for this model, not untouched.",
        "Volume is Dukascopy tick count. There is no centralised spot volume.",
        f"Most candidates lose after costs (validation average {sg((va.get('all') or {}).get('avg_r'))}R). Ranking them is easier than finding a profitable subset.",
    ]
    V.update(market_views(R))
    V["smc"] = smc_view(R)
    V["lexicon"] = lexicon_view(R)
    V["limits"] = _embed("Evidence strength and open limitations", "\n".join(f"• {x}" for x in lim),
                         [("Evidence grade", "Validated = passed validation and holdout. Weak = positive but not significant on holdout. "
                           "Contradicted = reversed on holdout. Untested = waiting for forward data.", False)])
    return V


def _mrow(name: str, op: dict, tk: dict) -> str:
    va = (op.get("evaluation") or {}).get("validation") or {}
    g = (op.get("gate") or {}).get("passed")
    return (f"{name[:12]:<12} {'pass' if g else 'fail':<4} {sg((va.get('top30') or {}).get('avg_r')):>6} "
            f"{sg((va.get('all') or {}).get('avg_r')):>6} {sg(va.get('top_minus_rest_t'), 1):>5} {tk.get('predictions', 0):>5}")


def market_views(R: dict) -> dict[str, dict]:
    """A summary across markets and one view per market. Each market's model is trained on that
    market alone; nothing is carried over from gold."""
    M = R.get("markets") or {}
    if not M:
        return {"markets": _embed("All markets", "No market results yet. They are built by `python -m aurum opportunity`.")}
    rows = ["market       gate  top30    all     t  fwd"]
    rows.append(_mrow("Gold", R.get("opportunity") or {}, R.get("tracking") or {}))
    for k, r in M.items():
        op = r.get("opportunity") or {}
        rows.append(_mrow(r.get("name") or k, op, r.get("tracking") or {}) if not op.get("error") else f"{(r.get('name') or k)[:12]:<12} error")
    V = {"markets": _embed(
        "All markets",
        "Each market has its own candidates, costs, years and quality model, trained only on that market. "
        "Average net R a trade on each market's validation years; top30 = the model's best 30%.\n```\n" + "\n".join(rows) + "\n```",
        [("Pick a market", "Use the menu below to open one market's view.", False)])}
    for k, r in M.items():
        op, tk = r.get("opportunity") or {}, r.get("tracking") or {}
        name = r.get("name") or k
        if op.get("error"):
            V[f"mk_{k}"] = _embed(name, f"The last run failed: {op['error']}", color=RED)
            continue
        va = (op.get("evaluation") or {}).get("validation") or {}
        g = op.get("gate") or {}
        sp = r.get("splits") or {}
        dec = ["dec   n     avg R  +1R first"] + [f"{d['decile']:>3} {d['n']:>5} {d['avg_r']:+8.3f}  {d['hit1']:6.1%}"
                                                  for d in va.get("deciles") or []]
        an = sorted(op.get("anatomy") or [], key=lambda a: -a["share"])[:4]
        arch = [f"{a['id']} {a['name']}: {a['verdict']}" for a in op.get("archetypes") or [] if "replicated" in a.get("verdict", "")]
        ho = op.get("holdout") or {}
        desc = (f"Validation {str((sp.get('validation') or ['?'])[0])[:4]}-{str((sp.get('validation') or ['', '?'])[1])[:4]}: "
                f"best 30% **{sg((va.get('top30') or {}).get('avg_r'))}R**, all **{sg((va.get('all') or {}).get('avg_r'))}R**, "
                f"poorest 30% **{sg((va.get('bottom30') or {}).get('avg_r'))}R** a trade after costs. "
                f"Gate **{'passed' if g.get('passed') else 'not passed'}**, holdout {ho.get('status', 'sealed')}"
                + (f" ({ho['verdict']})" if ho.get("verdict") else "") + ".\n```\n" + "\n".join(dec) + "\n```")
        fields = [("Gate checks", "\n".join(f"{'✅' if v else '❌'} {c.replace('_', ' ')}" for c, v in (g.get("checks") or {}).items()) or "not run", True),
                  ("How trades ended", "\n".join(f"{a['name']}: {pc(a['share'])}" for a in an) or "n/a", True),
                  ("Replicated archetypes", "\n".join(arch) or "none", False),
                  ("Forward test", f"{tk.get('predictions', 0)} predictions, {tk.get('resolved', 0)} resolved", True),
                  ("Costs assumed", r.get("cost_note") or "n/a", True)]
        V[f"mk_{k}"] = _embed(f"{name}: opportunity model", desc, fields, color=MINT if g.get("passed") else AMBER,
                              footer=f"{(op.get('universe') or {}).get('candidates', 0):,} candidates · own model, nothing carried over from gold")
    return V


def smc_view(R: dict) -> dict:
    """What survived when order blocks, fair value gaps, liquidity sweeps, kill zones and the rest
    were written as exact rules and tested on each market's own data."""
    S = {k: v for k, v in (R.get("smc") or {}).items() if isinstance(v, dict) and not v.get("error")}
    if not S:
        return _embed("SMC / ICT", "The SMC/ICT study has not run yet. It runs with the weekly cycle, or `python -m aurum smc`.")
    rows = ["market      help hurt setups fades repairs model"]
    fields = []
    for k, v in S.items():
        name = "Gold" if k == "gold" else MARKET_NAMES.get(k, k)
        conds = v.get("conditions") or []
        helps = [c for c in conds if c["verdict"] == "helps (replicated)"]
        hurts = [c for c in conds if c["verdict"] == "hurts (replicated)"]
        ok = [x for x in v.get("setups") or [] if x["verdict"] == "passed validation"]
        fo = [x for x in v.get("fades") or [] if x["verdict"] == "passed validation"]
        rp_all = [x for k2 in ("confirmed", "remedies", "inside") for x in (v.get("repairs") or {}).get(k2, [])]
        rp = [x for x in rp_all if x["verdict"] == "passed validation"]
        rows.append(f"{name[:11]:<11} {len(helps):>4} {len(hurts):>4} {len(ok):>3}/{len(v.get('setups') or []):<3}"
                    f"{len(fo):>3}/{len(v.get('fades') or []):<3}{len(rp):>3}/{len(rp_all):<4}"
                    f"{'better' if (v.get('model') or {}).get('adopt') else 'no gain'}")
        tf = lambda x: " [M15]" if x.get("timeframe") == "M15" else ""  # noqa: E731
        lines = [f"✅ {c['name']}{tf(c)}" + ("" if c["family"] == "all" else f" ({c['family'].replace('_', ' ')})")
                 + f": {sg(c['validation']['delta_r'])}R" for c in helps[:4]]
        lines += [f"❌ {c['name']}{tf(c)}" + ("" if c["family"] == "all" else f" ({c['family'].replace('_', ' ')})")
                  + f": {sg(c['validation']['delta_r'])}R" for c in hurts[:4]]
        lines += [f"🎯 setup {x['setup'].replace('_', ' ')}{tf(x)} {'long' if x['direction'] > 0 else 'short'}: "
                  f"{sg(x['validation']['avg_r'])}R, holdout {x.get('holdout_status')}" for x in ok[:3]]
        lines += [f"🔁 fade {x['name'][:60]}{tf(x)}: {sg(x['validation']['avg_r'])}R, holdout {x.get('holdout_status')}" for x in fo[:2]]
        lines += [f"🔧 {x['name'][:50]}{tf(x)} repaired ({(x.get('confirm') or x.get('remedy_text') or x.get('rule') or '')[:60]}): "
                  f"{sg(x['validation']['avg_r'])}R, holdout {x.get('holdout_status')}" for x in rp[:2]]
        if lines:
            fields.append((name, "\n".join(lines), False))
    desc = ("Each concept is written as an exact rule using only closed bars, then tested like everything else: "
            "discovery years, validation years, holdout opened once, every variant counted. "
            "helps/hurts = conditions whose effect on net R replicated; setups = SMC setups that passed validation; "
            "fades = conditions that hurt, traded the other way, that passed validation; "
            "repairs = conditions that hurt, made to work with a confirmation, a different execution or a sub-group; "
            "model = whether adding the SMC features improved the quality model.\n```\n" + "\n".join(rows) + "\n```")
    return _embed("SMC / ICT concepts, tested", desc, fields[:8] or [("Result", "Nothing replicated on any market.", False)],
                  footer="Read on hourly bars and, where history exists, on 15-minute bars")


def lexicon_view(R: dict) -> dict:
    """The Aurum language: each word's verdict across markets, and the strongest phrases on gold."""
    C = R.get("lexicon_all") or []
    if not C:
        return _embed("The language", "Not built yet. It runs with the weekly cycle, or `python -m aurum lexicon`.")
    slots = {"tide": "Tide", "pulse": "Pulse", "ground": "Ground", "clock": "Clock", "hand": "Hand"}
    fields = []
    for k, name in slots.items():
        lines = []
        for r in [x for x in C if x["slot"] == k]:
            st = r["status"]
            mark = "✅" if "virtue" in st else "❌" if "fault" in st else "⚖️" if st == "mixed" else "·"
            lines.append(f"{mark} **{r['word']}**: {st}")
        fields.append((name, "\n".join(lines) or "-", True))
    G = (R.get("lexicon") or {}).get("gold") or {}
    ph = [x for x in G.get("phrases", []) if x["grade"] == "proven"]
    ph.sort(key=lambda x: -(x["validation"]["delta"] or 0))
    top = [f"+ {x['text']}: {sg(x['validation']['avg_r'])}R" for x in ph[:4]]
    bot = [f"- {x['text']}: {sg(x['validation']['avg_r'])}R" for x in ph[::-1][:4]]
    if top or bot:
        fields.append(("Strongest phrases on gold (validation)", "\n".join(top + bot), False))
    desc = ("Every trade is read before entry as five words: **Tide** (higher-timeframe current), **Pulse** (force now), "
            "**Ground** (room and stretch), **Clock** (when) and **Hand** (execution). Each word is an exact rule; its "
            "meaning comes from the data on each market. A word is universal when it is proven the same way on three or "
            "more markets. Forward predictions now carry their reading.")
    return _embed("The language: Tide · Pulse · Ground · Clock · Hand", desc, fields, footer="Names are placeholders; definitions are fixed")


def example_embed(x: dict) -> dict:
    side = "Long" if x["direction"] > 0 else "Short"
    snap = "\n".join(f"{k}: {v}" for k, v in x["snapshot"].items())
    look = "\n".join(f"{l['date']} {l['setup']} → {sg(l['r'])}R, {l['anatomy']}" for l in x["lookalikes"]) or "none"
    o = x["outcome"]
    reveal = f"||{sg(o['r'])}R · {o['anatomy']} · best {o['mfe']:.2f}R, worst {o['mae']:.2f}R · exit {o['exit']} at {o['exit_time']}||"
    return _embed(f"{side} {x['setup'].replace('_', ' ')} · {x['decision_time']} UTC",
                  f"Entry {x['entry']}, stop {x['stop']}, 2R target {x['target']}.\n"
                  + "\n".join(f"• {r}" for r in x["reasons"]),
                  [("What the chart showed", snap, True),
                   ("Warning signs present", "\n".join(x["flags"] + x["archetypes"]) or "none", True),
                   ("Closest earlier look-alikes", look, False),
                   ("What happened (tap to reveal)", reveal, False)],
                  footer=f"{x['trade_id']} · validation example · group: {x['quadrant_label']}")


def build(R: dict) -> dict:
    img_files = charts(R)
    branch = os.environ.get("AURUM_DISCORD_BRANCH", "main")
    v = time.strftime("%Y%m%d%H%M")
    img = {k: REPO_RAW.format(branch=branch, name=f, v=v) for k, f in img_files.items()}
    V = views(R, img)
    for k, e in V.items():
        assert _size(e) <= 6000, f"embed {k} too large"
    ex = [example_embed(x) for x in (R.get("opp_examples") or []) if isinstance(x, dict)]
    tk = R.get("tracking") or {}
    new = (f"{tk['new_outcomes']} outcomes resolved, {tk.get('new_predictions', 0)} new predictions"
           if tk.get("new_outcomes") else None)
    payload = {"generated": R.get("generated") or time.strftime("%Y-%m-%d %H:%M"), "order": order(R), "views": V,
               "examples": ex, "track_new": new}
    OUT.write_text(json.dumps(payload, separators=(",", ":"), default=str))
    print(f"[discord] {OUT} ({len(V)} views, {len(ex)} examples, {len(img)} charts)")
    return payload


def _send(url: str, body: dict) -> int:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "aurum-research (github actions)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status


def post(payload: dict, kind: str) -> None:
    url = os.environ.get("AURUM_DISCORD_WEBHOOK")
    if not url:
        print("[discord] AURUM_DISCORD_WEBHOOK not set: nothing posted")
        return
    V = payload["views"]
    if kind == "cycle":
        batch = [V["overview"], V["quality"], V["anatomy"], V["forward"]]
        while sum(_size(e) for e in batch) > 5800 and len(batch) > 1:
            batch.pop()
        body = {"username": "Aurum", "content": "Weekly research cycle finished. Use `/aurum` to open any view.",
                "embeds": batch, "allowed_mentions": {"parse": []}}
    else:
        f = V["forward"]
        new = payload.get("track_new")
        if not new:
            print("[discord] no new forward outcomes: nothing posted")
            return
        body = {"username": "Aurum", "content": f"Forward tracker: {new} new.", "embeds": [f], "allowed_mentions": {"parse": []}}
    print(f"[discord] posted ({_send(url, body)})")
