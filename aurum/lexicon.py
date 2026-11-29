"""The Aurum language: every trade read as a sentence before entry, and what each sentence means.

A reading has five slots, each filled by exactly one word. Every word is a fixed, measurable rule on
what was known at the decision bar. Thresholds were set by meaning (a 2R target, an ATR of
movement), not tuned on outcomes, and they are the same on every market.

  Tide    the higher-timeframe current       with | against | split
  Pulse   the force right now                turning | driving | fading | dead
  Ground  where the trade stands             wall | stretched | cramped | open | fair
  Clock   when it is taken                   news | asia | london | new york | late
  Hand    how it is executed                 tight | late | costly | clean

Each word, two-word phrase and full sentence is given a meaning from the data: average net R, how
often it reaches +1R first, how its trades usually die (the outcome anatomy), and a grade:
  proven     helped or hurt in the discovery years (p < 0.05) and again on validation (t >= 1.5)
  likely     significant in discovery, same direction on validation but not yet significant
  refuted    significant in discovery, opposite on validation
  unproven   no clear effect in discovery
Across markets a word is "universal" when it is proven in the same direction on three or more.
Forward data (after the model freeze) is reported separately and never used to grade.

The slot and word names are placeholders and may be renamed; the definitions are what matter.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SLOTS = {
    "tide": {
        "name": "Tide", "question": "Is the higher-timeframe current with the trade?",
        "words": {
            "with": "Daily trend and 4-hour trend both point the trade's way.",
            "against": "Daily trend and 4-hour trend both point against the trade.",
            "split": "Daily and 4-hour trends disagree.",
        }},
    "pulse": {
        "name": "Pulse", "question": "What is the force right now?",
        "words": {
            "turning": "Hourly structure changed character in the trade's direction within the last 8 bars.",
            "driving": "Price moved at least 1.5 ATR the trade's way over the last 6 hours.",
            "fading": "Price moved at least 1.5 ATR against the trade over the last 6 hours.",
            "dead": "Less than 1.5 ATR of movement either way over the last 6 hours.",
        }},
    "ground": {
        "name": "Ground", "question": "Where does the trade stand?",
        "words": {
            "wall": "A significant opposing level sits less than 0.5 ATR away.",
            "stretched": "Price is more than 2 ATR beyond its 20-hour average in the trade's direction.",
            "cramped": "The next significant opposing level is less than 1.5 ATR away.",
            "open": "At least 3 ATR of room to the next significant opposing level (or none ahead).",
            "fair": "Between 1.5 and 3 ATR of room.",
        }},
    "clock": {
        "name": "Clock", "question": "When is it taken?",
        "words": {
            "news": "Within a high-impact US release window (jobs report, CPI, FOMC).",
            "asia": "Asian session (22:00-07:00 UTC).",
            "london": "London session before New York opens.",
            "new york": "London and New York overlap.",
            "late": "Late New York and the rollover.",
        }},
    "hand": {
        "name": "Hand", "question": "How is it executed?",
        "words": {
            "tight": "The stop sits inside the signal bar's own range, or is under 1 ATR while volatility expands.",
            "late": "Entry is more than 1 ATR beyond the level the setup keyed off.",
            "costly": "Spread and slippage are at least 20% of the risk.",
            "clean": "None of the above: a stop outside the noise, an entry near its level, costs under 20% of risk.",
        }},
}
ORDER = list(SLOTS)
# version 2 (2026-11-29): Ground measured in ATR instead of R, after version 1 showed "open" and "wall"
# were standing in for small and large stops. Version 1's tests stay counted in the ledger.
VERSION = 2
GRADES = ["proven", "likely", "refuted", "unproven"]


def read(D: pd.DataFrame, smc_x: pd.DataFrame | None = None) -> pd.DataFrame:
    """The five words for every candidate. ``smc_x`` holds smc.trade_features for the same rows."""
    W = pd.DataFrame(index=D.index)
    dt, h4 = np.sign(D["rel_d_trend"].fillna(0)), np.sign(D["rel_h4_trend"].fillna(0))
    W["tide"] = np.where((dt > 0) & (h4 > 0), "with", np.where((dt < 0) & (h4 < 0), "against", "split"))
    m6 = D["rel_mom6"].fillna(0)
    turn = (smc_x["smc_choch_with"] == 1).reindex(D.index, fill_value=False) if smc_x is not None else pd.Series(False, index=D.index)
    W["pulse"] = np.select([turn.values, m6 >= 1.5, m6 <= -1.5], ["turning", "driving", "fading"], default="dead")
    # room in ATR, not in R: measured in R it mixed in the stop size (the Hand) and, through it, the Pulse
    room = (D["room_fwd_htf"] if "room_fwd_htf" in D else D["room_fwd"]).fillna(99.0)
    stretch = D["rel_dist_ema20"].fillna(0) > 2.0
    W["ground"] = np.select([room < 0.5, stretch, room < 1.5, room >= 3.0], ["wall", "stretched", "cramped", "open"], default="fair")
    ev = D["event"].fillna("").astype(str) != "" if "event" in D else pd.Series(False, index=D.index)
    ses = D["session"].map({"asia": "asia", "london": "london", "ny_overlap": "new york", "ny_late": "late",
                            "rollover": "late"}).fillna("late")
    W["clock"] = np.where(ev, "news", ses)
    tight = (D.get("arch_A5", 0) == 1) | (D.get("arch_A6", 0) == 1)
    W["hand"] = np.select([tight, D["entry_ext"].fillna(0) > 1.0, D["cost_frac"].fillna(0) >= 0.2],
                          ["tight", "late", "costly"], default="clean")
    return W


def sentence(w: pd.Series | dict) -> str:
    return (f"{w['tide']} tide · {w['pulse']} pulse · {w['ground']} ground · {w['clock']} · {w['hand']} hand")


# ------------------------------------------------------------------ meaning


def _deaths(g: pd.DataFrame, base: pd.Series) -> list[dict]:
    from .opportunity import ANAT_GROUP
    s = g["anatomy"].map(ANAT_GROUP).fillna("never got going").value_counts(normalize=True)
    return [{"death": k, "share": float(v), "lift": float(v / base.get(k, np.nan)) if base.get(k) else None}
            for k, v in s.items()]


def _grade(dv: dict, vv: dict) -> str:
    if dv["n"] >= 100 and dv["p"] < 0.05:
        if vv["delta"] is None or np.sign(vv["delta"]) != np.sign(dv["delta"]):
            return "refuted"
        return "proven" if vv["n"] >= 50 and abs(vv["t"]) >= 1.5 else "likely"
    return "unproven"


def _effect(D: pd.DataFrame, m: pd.Series) -> dict:
    from .stats import welch
    on, off = D.loc[m, "r"].values, D.loc[~m, "r"].values
    t, p = welch(on, off) if len(on) > 10 and len(off) > 10 else (np.nan, np.nan)
    return {"n": int(len(on)), "share": float(m.mean()) if len(m) else 0.0,
            "avg_r": float(on.mean()) if len(on) else None,
            "delta": float(on.mean() - off.mean()) if len(on) and len(off) else None,
            "hit1": float(D.loc[m, "hit1"].mean()) if len(on) and "hit1" in D else None,
            "t": float(t), "p": float(p)}


def meanings(D: pd.DataFrame, W: pd.DataFrame, min_phrase: int = 150) -> dict:
    """Words, two-word phrases and full sentences with their meaning on each design split."""
    from .opportunity import ANAT_GROUP
    sp = {k: D["split"] == k for k in ("discovery", "validation")}
    base = D.loc[sp["discovery"], "anatomy"].map(ANAT_GROUP).fillna("never got going").value_counts(normalize=True)
    words = []
    for slot in ORDER:
        for w in SLOTS[slot]["words"]:
            m = W[slot] == w
            dv, vv = (_effect(D[sp[k]], m[sp[k]]) for k in ("discovery", "validation"))
            words.append({"slot": slot, "word": w, "definition": SLOTS[slot]["words"][w], "discovery": dv,
                          "validation": vv, "grade": _grade(dv, vv), "deaths": _deaths(D[sp["discovery"] & m], base)})
    phrases = []
    for i, a in enumerate(ORDER):
        for b in ORDER[i + 1:]:
            for (wa, wb), _ in W[sp["discovery"]].groupby([a, b]):
                m = (W[a] == wa) & (W[b] == wb)
                if (m & sp["discovery"]).sum() < min_phrase:
                    continue
                dv, vv = (_effect(D[sp[k]], m[sp[k]]) for k in ("discovery", "validation"))
                phrases.append({"slots": [a, b], "words": [wa, wb], "text": f"{wa} {a} · {wb} {b}",
                                "discovery": dv, "validation": vv, "grade": _grade(dv, vv)})
    S = W.apply(sentence, axis=1)
    sentences = []
    for s, g in D[sp["discovery"]].groupby(S[sp["discovery"]]):
        if len(g) < 80:
            continue
        v = D[sp["validation"] & (S == s)]
        sentences.append({"sentence": s, "discovery": {"n": int(len(g)), "avg_r": float(g["r"].mean()), "hit1": float(g["hit1"].mean())},
                          "validation": {"n": int(len(v)), "avg_r": float(v["r"].mean()) if len(v) else None},
                          "deaths": _deaths(g, base)[:3]})
    sentences.sort(key=lambda x: -x["discovery"]["avg_r"])
    return {"words": words, "phrases": phrases, "sentences": sentences,
            "base": {"discovery_avg_r": float(D.loc[sp["discovery"], "r"].mean()),
                     "deaths": {k: float(v) for k, v in base.items()}}}


def run(lab, ledger=None, market: str = "gold") -> dict:
    """The language on one market. ``lab.opp`` holds the labelled candidates."""
    from .ledger import Ledger, hyp_id
    from .stats import jsonable
    from . import smc as SMC
    led = ledger or Ledger()
    D = lab.opp
    X = SMC.trade_features(D, SMC.smc_frame(lab.f)).set_index(D.index)
    W = read(D, X)
    M = meanings(D[D["split"].isin(["discovery", "validation"])], W.loc[D["split"].isin(["discovery", "validation"])])
    for kind, n in (("lexicon_words", len(M["words"])), ("lexicon_phrases", len(M["phrases"]))):
        spec = {"origin": "lexicon", "kind": kind, "slots": {k: list(v["words"]) for k, v in SLOTS.items()}, "version": VERSION}
        if market != "gold":
            spec["market"] = market
        if not led.tested(hyp_id(spec), "discovery"):
            led.append({"hyp_id": hyp_id(spec), "split": "discovery", "origin": "lexicon", "spec": spec, "trials": n,
                        "status": "tested", "description": f"Aurum language: {kind.split('_')[1]} vs net R"
                        + ("" if market == "gold" else f" ({market})")})
    usage = W.apply(sentence, axis=1).value_counts()
    return jsonable({"market": market, "version": VERSION, "slots": SLOTS, **M, "overlap": overlap(W),
                     "n_sentences_seen": int(len(usage)),
                     "coverage_top20": float(usage.head(20).sum() / max(len(W), 1))})


def overlap(W: pd.DataFrame) -> list[dict]:
    """How much any two slots say the same thing (Cramer's V, 0 = independent, 1 = identical).
    A good language keeps its slots apart; a high value means two slots are measuring one idea."""
    out = []
    for i, a in enumerate(ORDER):
        for b in ORDER[i + 1:]:
            ct = pd.crosstab(W[a], W[b]).values.astype(float)
            n = ct.sum()
            e = ct.sum(1, keepdims=True) * ct.sum(0, keepdims=True) / n
            chi2 = ((ct - e) ** 2 / np.where(e > 0, e, 1)).sum()
            k = min(ct.shape) - 1
            out.append({"slots": [a, b], "cramers_v": float(np.sqrt(chi2 / (n * k))) if k > 0 else 0.0})
    return out


def consolidate(by_market: dict) -> list[dict]:
    """Each word across markets: where it is proven, in which direction, and whether it is universal."""
    rows = {}
    for mk, L in by_market.items():
        if not isinstance(L, dict) or L.get("error"):
            continue
        for w in L.get("words", []):
            r = rows.setdefault((w["slot"], w["word"]), {"slot": w["slot"], "word": w["word"], "definition": w["definition"],
                                                         "markets": {}})
            r["markets"][mk] = {"grade": w["grade"], "delta": w["validation"]["delta"], "disc_delta": w["discovery"]["delta"],
                                "share": w["discovery"]["share"]}
    out = []
    for r in rows.values():
        pv = [m for m, x in r["markets"].items() if x["grade"] == "proven"]
        pos = [m for m in pv if (r["markets"][m]["delta"] or 0) > 0]
        neg = [m for m in pv if (r["markets"][m]["delta"] or 0) < 0]
        r["virtue_on"], r["fault_on"] = pos, neg
        r["status"] = ("universal virtue" if len(pos) >= 3 and not neg else "universal fault" if len(neg) >= 3 and not pos
                       else "virtue on " + ", ".join(pos) if pos and not neg else "fault on " + ", ".join(neg) if neg and not pos
                       else "mixed" if pos and neg else "no proven effect")
        out.append(r)
    return sorted(out, key=lambda r: (ORDER.index(r["slot"]), r["word"]))


def reading_notes(w: dict, L: dict | None) -> list[str]:
    """The reading of one trade in words, plus the proven virtues and faults it carries."""
    out = [f"Reading: {sentence(w)}."]
    if not L:
        return out
    graded = {(x["slot"], x["word"]): x for x in L.get("words", [])}
    good, bad = [], []
    for slot in ORDER:
        x = graded.get((slot, w[slot]))
        if x and x["grade"] == "proven":
            d = x["validation"]["delta"] or 0
            death = max(x["deaths"], key=lambda z: z["lift"] or 0)["death"] if x.get("deaths") else None
            (good if d > 0 else bad).append(f"{w[slot]} {slot} ({d:+.2f}R" + (f", tends to die: {death}" if death and d < 0 else "") + ")")
    if good:
        out.append("Virtues: " + "; ".join(good) + ".")
    if bad:
        out.append("Faults: " + "; ".join(bad) + ".")
    return out
