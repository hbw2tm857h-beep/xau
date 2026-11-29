"""Smart-money (SMC) and ICT concepts, written as exact rules a trader could apply at a bar's close.

Discretionary traders describe these ideas loosely; here each one is pinned down so it can be
tested like any other claim. Everything in ``smc_frame`` uses only bars that had closed by the
decision bar (swing points need three later bars before they are known, as in structure.py).

Concepts and their definitions (H1 bars; + means bullish, - bearish)
* Market structure: the state turns bullish when a close breaks the last confirmed swing high and
  bearish when a close breaks the last confirmed swing low. A break in the direction of the state
  is a break of structure (BOS); a break against it is a change of character (CHoCH).
* Fair value gap (FVG): a three-bar imbalance. Bullish when bar i's low is above bar i-2's high
  by at least 0.1 ATR; the gap is (high[i-2], low[i]). It is filled once price trades through
  its far edge. Bearish is the mirror.
* Order block (OB): on a bullish BOS or CHoCH, the last bearish candle within the ten bars before
  the break; its zone is that candle's low to high. It is spent once a close goes beyond its far
  edge, and "first touch" is the first bar after formation that trades into it.
* Liquidity: the previous day's high and low, today's Asia range (22:00-07:00 UTC), the last
  confirmed swing high and low, and equal highs/lows. A sweep trades through one of them and
  closes back inside.
* Premium/discount: where the close sits in the dealing range between the last swing low (0)
  and swing high (1). Optimal trade entry (OTE) is the 62-79% retracement: 0.21-0.38 for a long
  and 0.62-0.79 for a short.
* Time: New York local time (so daylight saving is handled). Kill zones are London 02:00-05:00,
  New York AM 07:00-10:00 and New York PM 13:30-16:00. Silver bullet windows are 03:00-04:00,
  10:00-11:00 and 14:00-15:00. The ICT day opens at New York midnight.
* Judas swing: during the London kill zone, price sweeps one side of the Asia range and closes
  back inside it; the move is read as the false start of the day.
* Power of three: a long taken below the day's opening price (or a short above it) is buying
  the manipulation leg rather than chasing the distribution leg.

The same concepts also define five setups (``SMC_SETUPS``), kept apart from the lab's original
eighteen so the existing candidate universe and its models do not change.

Limitation: ICT traders often work on 1-15 minute charts. The lab's decision frame is hourly, so
these are the hourly versions of the ideas.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_FVG_ATR = 0.10
OB_LOOKBACK = 10
SWEEP_RECENT = 8      # bars a sweep or CHoCH stays "recent"
KILL_ZONES = {1: (2.0, 5.0), 2: (7.0, 10.0), 3: (13.5, 16.0)}   # london, ny_am, ny_pm (NY time)
SILVER_BULLET = [(3.0, 4.0), (10.0, 11.0), (14.0, 15.0)]


def _ny_hour(tc: pd.Series) -> np.ndarray:
    t = pd.to_datetime(tc)
    t = t.dt.tz_localize("UTC") if t.dt.tz is None else t
    ny = t.dt.tz_convert("America/New_York")
    return (ny.dt.hour + ny.dt.minute / 60).values, ny.dt.normalize().dt.tz_localize(None).values


def smc_frame(f: pd.DataFrame) -> pd.DataFrame:
    """Bar-level SMC/ICT state at the close of every H1 bar (causal)."""
    o, h, l, c = (f[k].values.astype(float) for k in ("open", "high", "low", "close"))
    atr = f["atr"].values.astype(float)
    sh, sl = f["sh1"].values.astype(float), f["sl1"].values.astype(float)
    n = len(f)
    state = np.zeros(n); bos = np.zeros(n); choch = np.zeros(n)
    choch_dir = np.zeros(n); choch_age = np.full(n, np.nan)
    in_fvg = np.zeros(n); fvg_new = np.zeros(n)
    bull_fvg_dist = np.full(n, np.nan); bear_fvg_dist = np.full(n, np.nan)
    in_ob = np.zeros(n); bull_ob_dist = np.full(n, np.nan); bear_ob_dist = np.full(n, np.nan)
    bull_fvgs: list[list] = []   # [bottom, top, formed_at]
    bear_fvgs: list[list] = []   # [bottom, top, formed_at]
    bull_ob = bear_ob = None     # [low, high, formed_at, touched]
    st, last_choch_i, last_choch_d = 0, -10**9, 0
    for i in range(n):
        # ---- structure: breaks of the last confirmed swing (known at bar i)
        up = not np.isnan(sh[i]) and c[i] > sh[i] and (i == 0 or c[i - 1] <= sh[i])
        dn = not np.isnan(sl[i]) and c[i] < sl[i] and (i == 0 or c[i - 1] >= sl[i])
        brk = 1 if up else (-1 if dn else 0)
        if brk:
            if st == brk:
                bos[i] = brk
            else:
                if st != 0:
                    choch[i] = brk
                    last_choch_i, last_choch_d = i, brk
                st = brk
            # order block: last opposite candle in the bars before the break
            for k in range(i - 1, max(i - 1 - OB_LOOKBACK, -1), -1):
                if (brk > 0 and c[k] < o[k]) or (brk < 0 and c[k] > o[k]):
                    ob = [l[k], h[k], i, False]
                    if brk > 0:
                        bull_ob = ob
                    else:
                        bear_ob = ob
                    break
        state[i] = st
        if i - last_choch_i <= SWEEP_RECENT:
            choch_dir[i], choch_age[i] = last_choch_d, i - last_choch_i

        # ---- order blocks: first touch, then spent on a close beyond the far edge
        if bull_ob is not None and i > bull_ob[2]:
            if c[i] < bull_ob[0]:
                bull_ob = None
            elif l[i] <= bull_ob[1] and not bull_ob[3]:
                in_ob[i] = 1; bull_ob[3] = True
        if bear_ob is not None and i > bear_ob[2]:
            if c[i] > bear_ob[1]:
                bear_ob = None
            elif h[i] >= bear_ob[0] and not bear_ob[3]:
                in_ob[i] = -1 if in_ob[i] == 0 else 0; bear_ob[3] = True
        if bull_ob is not None and atr[i] > 0:
            bull_ob_dist[i] = (c[i] - bull_ob[1]) / atr[i]
        if bear_ob is not None and atr[i] > 0:
            bear_ob_dist[i] = (bear_ob[0] - c[i]) / atr[i]

        # ---- fair value gaps: trade into an older unfilled gap, then drop filled ones
        touched_bull = any(l[i] <= top and i > at for bot, top, at in bull_fvgs)
        touched_bear = any(h[i] >= bot and i > at for bot, top, at in bear_fvgs)
        bull_fvgs = [g for g in bull_fvgs if l[i] > g[0]][-20:]
        bear_fvgs = [g for g in bear_fvgs if h[i] < g[1]][-20:]
        if touched_bull and c[i] > min((g[0] for g in bull_fvgs), default=np.inf):
            in_fvg[i] = 1
        if touched_bear and c[i] < max((g[1] for g in bear_fvgs), default=-np.inf):
            in_fvg[i] = -1 if in_fvg[i] == 0 else 0
        if i >= 2 and atr[i] > 0:
            if l[i] - h[i - 2] >= MIN_FVG_ATR * atr[i]:
                bull_fvgs.append([h[i - 2], l[i], i]); fvg_new[i] = 1
            elif l[i - 2] - h[i] >= MIN_FVG_ATR * atr[i]:
                bear_fvgs.append([h[i], l[i - 2], i]); fvg_new[i] = -1
            below = [c[i] - g[1] for g in bull_fvgs if g[2] < i and c[i] >= g[1]]
            above = [g[0] - c[i] for g in bear_fvgs if g[2] < i and c[i] <= g[0]]
            bull_fvg_dist[i] = min(below) / atr[i] if below else np.nan
            bear_fvg_dist[i] = min(above) / atr[i] if above else np.nan

    out = pd.DataFrame(index=f.index)
    out["smc_state"], out["smc_bos"], out["smc_choch"] = state, bos, choch
    out["smc_choch_dir"], out["smc_choch_age"] = choch_dir, choch_age
    out["smc_in_fvg"], out["smc_fvg_new"] = in_fvg, fvg_new
    out["smc_bull_fvg_dist"], out["smc_bear_fvg_dist"] = bull_fvg_dist, bear_fvg_dist
    out["smc_in_ob"], out["smc_bull_ob_dist"], out["smc_bear_ob_dist"] = in_ob, bull_ob_dist, bear_ob_dist

    # ---- premium / discount in the swing dealing range
    rng = sh - sl
    # beyond 0..1 means price has left the range (a break not yet followed by a new swing)
    out["smc_pd"] = np.clip(np.where(rng > 0, (c - sl) / np.where(rng > 0, rng, 1), np.nan), -1.0, 2.0)

    # ---- liquidity sweeps: through a pool, close back inside (+1 = sell-side swept, bullish)
    pools_hi = [f[k].values for k in ("d_prev_high", "asia_high", "sh1") if k in f]
    pools_lo = [f[k].values for k in ("d_prev_low", "asia_low", "sl1") if k in f]
    sw_hi = np.zeros(n, bool); sw_lo = np.zeros(n, bool)
    for p in pools_hi:
        sw_hi |= np.nan_to_num((h > p) & (c < p), nan=0).astype(bool)
    for p in pools_lo:
        sw_lo |= np.nan_to_num((l < p) & (c > p), nan=0).astype(bool)
    sweep = np.where(sw_lo & ~sw_hi, 1, np.where(sw_hi & ~sw_lo, -1, 0))
    out["smc_sweep"] = sweep
    s = pd.Series(np.where(sweep != 0, np.arange(n), np.nan)).ffill().values
    age = np.arange(n) - s
    out["smc_sweep_recent"] = np.where(age <= SWEEP_RECENT, sweep[np.nan_to_num(s, nan=0).astype(int)], 0)
    out["smc_sweep_age"] = np.where(age <= SWEEP_RECENT, age, np.nan)
    if "eq_highs" in f:
        out["smc_eq_hi"], out["smc_eq_lo"] = f["eq_highs"].astype(float).values, f["eq_lows"].astype(float).values

    # ---- time in New York, kill zones, silver bullet, ICT day open, Judas swing
    hr, day = _ny_hour(f["tc"])
    kz = np.zeros(n, int)
    for code, (a, b) in KILL_ZONES.items():
        kz[(hr > a) & (hr <= b)] = code
    out["smc_kz"] = kz
    out["smc_silver_bullet"] = np.any([(hr > a) & (hr <= b) for a, b in SILVER_BULLET], axis=0).astype(int)
    d_open = pd.Series(o).groupby(day).transform("first").values
    out["smc_vs_dopen"] = (c - d_open) / np.where(atr > 0, atr, np.nan)
    judas = np.zeros(n)
    if "asia_high" in f:
        ah, al = f["asia_high"].values, f["asia_low"].values
        london = kz == 1
        judas[london & (l < al) & (c > al)] = 1
        judas[london & (h > ah) & (c < ah)] = -1
    out["smc_judas"] = judas
    return out




def trade_features(T: pd.DataFrame, S: pd.DataFrame) -> pd.DataFrame:
    """Direction-relative SMC features for each candidate, read at its decision bar."""
    x = S.loc[T["idx"].values].reset_index(drop=True)
    d = T["direction"].values
    pd_rel = np.where(d > 0, x["smc_pd"], 1 - x["smc_pd"])
    out = pd.DataFrame(index=T.index)
    v = lambda col: x[col].values  # noqa: E731
    out["smc_with_structure"] = (v("smc_state") == d).astype(int)
    out["smc_choch_with"] = (v("smc_choch_dir") == d).astype(int)
    out["smc_choch_against"] = (v("smc_choch_dir") == -d).astype(int)
    out["smc_in_fvg_with"] = (v("smc_in_fvg") == d).astype(int)
    out["smc_in_ob_with"] = (v("smc_in_ob") == d).astype(int)
    out["smc_fvg_dist_with"] = np.where(d > 0, v("smc_bull_fvg_dist"), v("smc_bear_fvg_dist"))
    out["smc_ob_dist_with"] = np.where(d > 0, v("smc_bull_ob_dist"), v("smc_bear_ob_dist"))
    out["smc_pd_rel"] = pd_rel                          # 0 = deep discount for a long, deep premium for a short
    out["smc_discount"] = (pd_rel < 0.5).astype(int)
    out["smc_ote"] = ((pd_rel >= 0.21) & (pd_rel <= 0.38)).astype(int)
    out["smc_sweep_with"] = (v("smc_sweep_recent") == d).astype(int)
    out["smc_sweep_against"] = (v("smc_sweep_recent") == -d).astype(int)
    out["smc_kz"] = v("smc_kz")
    out["smc_silver_bullet"] = v("smc_silver_bullet")
    out["smc_judas_with"] = (v("smc_judas") == d).astype(int)
    out["smc_dopen_rel"] = v("smc_vs_dopen") * d    # negative = entering on the manipulation side of the open
    out["smc_po3"] = (out["smc_dopen_rel"] < 0).astype(int)
    if "smc_eq_hi" in x:
        out["smc_liq_ahead"] = np.where(d > 0, v("smc_eq_hi"), v("smc_eq_lo")).astype(int)
    return out


SMC_FEATURES = ["smc_with_structure", "smc_choch_with", "smc_choch_against", "smc_in_fvg_with", "smc_in_ob_with",
                "smc_fvg_dist_with", "smc_ob_dist_with", "smc_pd_rel", "smc_discount", "smc_ote", "smc_sweep_with",
                "smc_sweep_against", "smc_kz", "smc_silver_bullet", "smc_judas_with", "smc_dopen_rel", "smc_po3",
                "smc_liq_ahead"]

# binary conditions tested one at a time (each is a trial)
SMC_CONDITIONS = {
    "smc_with_structure": "Trade in the direction of H1 market structure",
    "smc_choch_with": "A change of character in the trade's direction in the last 8 bars",
    "smc_choch_against": "A change of character against the trade in the last 8 bars",
    "smc_in_fvg_with": "Price is trading into an unfilled fair value gap on the trade's side",
    "smc_in_ob_with": "First touch of an unspent order block on the trade's side",
    "smc_discount": "Long in discount / short in premium",
    "smc_ote": "Entry in the optimal trade entry zone (62-79% retracement)",
    "smc_sweep_with": "Liquidity on the other side was swept in the last 8 bars",
    "smc_sweep_against": "Liquidity on the trade's side was swept in the last 8 bars",
    "smc_silver_bullet": "Decision inside a silver bullet window",
    "smc_judas_with": "A Judas swing at the London open in the trade's favour",
    "smc_po3": "Power of three: entering on the manipulation side of the day's open",
    "smc_liq_ahead": "Equal highs (lows) ahead of a long (short) as a target",
    "kz_london": "Decision in the London kill zone",
    "kz_ny_am": "Decision in the New York AM kill zone",
    "kz_ny_pm": "Decision in the New York PM kill zone",
}


def conditions(X: pd.DataFrame) -> pd.DataFrame:
    """The binary conditions in SMC_CONDITIONS for a frame of trade features."""
    C = X[[k for k in SMC_CONDITIONS if k in X]].copy()
    for code, name in ((1, "kz_london"), (2, "kz_ny_am"), (3, "kz_ny_pm")):
        C[name] = (X["smc_kz"] == code).astype(int)
    return C


# ------------------------------------------------------------------ setups


def _setup_masks(f: pd.DataFrame, S: pd.DataFrame) -> dict:
    """(long mask, short mask, reference level) for each SMC setup."""
    c, h, l = f["close"].values, f["high"].values, f["low"].values
    st, ch = S["smc_state"].values, S["smc_choch"].values
    sw_rec = S["smc_sweep_recent"].values
    fvg, ob, pdv = S["smc_in_fvg"].values, S["smc_in_ob"].values, S["smc_pd"].values
    sb, jd = S["smc_silver_bullet"].values, S["smc_judas"].values
    sh, sl = f["sh1"].values, f["sl1"].values
    lo2 = pd.Series(l).rolling(SWEEP_RECENT).min().values
    hi2 = pd.Series(h).rolling(SWEEP_RECENT).max().values
    m = {}
    # 1. liquidity sweep followed by a change of character the other way
    m["choch_after_sweep"] = ((ch == 1) & (sw_rec == 1), (ch == -1) & (sw_rec == -1), np.where(ch > 0, lo2, hi2))
    # 2. retrace into a fair value gap with structure
    m["fvg_retrace"] = ((fvg == 1) & (st == 1) & (pdv < 0.5), (fvg == -1) & (st == -1) & (pdv > 0.5), np.where(fvg > 0, sl, sh))
    # 3. first touch of an order block in discount (premium) with structure
    m["ob_retest"] = ((ob == 1) & (st == 1) & (pdv < 0.5), (ob == -1) & (st == -1) & (pdv > 0.5), np.where(ob > 0, sl, sh))
    # 4. silver bullet: fair value gap entry inside the window, with structure
    m["silver_bullet"] = ((sb == 1) & (fvg == 1) & (st == 1), (sb == 1) & (fvg == -1) & (st == -1), np.where(fvg > 0, sl, sh))
    # 5. Judas swing: London sweeps one side of the Asia range and closes back inside
    m["judas_swing"] = ((jd == 1), (jd == -1), np.where(jd > 0, lo2, hi2))
    # 6-8. the ICT model as taught: liquidity swept, then a change of character the other way within
    # 8 bars, then the first retrace (within 12 bars of the CHoCH) into a fair value gap, the OTE zone
    # or an order block. The stop goes beyond the sweep's extreme.
    for name, hit_l, hit_s in (("sweep_choch_fvg", fvg == 1, fvg == -1),
                               ("sweep_choch_ote", (pdv >= 0.21) & (pdv <= 0.38), (pdv >= 0.62) & (pdv <= 0.79)),
                               ("sweep_choch_ob", ob == 1, ob == -1)):
        L, Sx, ref = _sequence(S, l, h, hit_l, hit_s)
        m[name] = (L, Sx, ref)
    return m


def _sequence(S: pd.DataFrame, l: np.ndarray, h: np.ndarray, hit_l: np.ndarray, hit_s: np.ndarray):
    """First bar after a sweep-then-CHoCH sequence where ``hit`` is true (long and short)."""
    n = len(S)
    sw, ch = S["smc_sweep"].values, S["smc_choch"].values
    L, Sx, ref = np.zeros(n, bool), np.zeros(n, bool), np.full(n, np.nan)
    for d, hit, out in ((1, hit_l, L), (-1, hit_s, Sx)):
        last_sw, last_ch, used = -10**9, -10**9, -1
        for i in range(n):
            if sw[i] == d:
                last_sw = i
            if ch[i] == d:
                last_ch = i
            if (hit[i] and last_ch > used and 1 <= i - last_ch <= 12 and 0 <= last_ch - last_sw <= 8):
                out[i] = True
                used = last_ch                      # one entry per sequence
                ext = l[last_sw:i + 1].min() if d > 0 else h[last_sw:i + 1].max()
                ref[i] = ext
    return L, Sx, ref


SMC_SETUPS = {
    "choch_after_sweep": ("reversal", "Liquidity is swept, then structure changes character: the sweep was the turn."),
    "fvg_retrace": ("continuation", "In a trend, price returns to fill a fair value gap from the discount side, then continues."),
    "ob_retest": ("continuation", "The first return to the order block that started a break of structure holds."),
    "silver_bullet": ("continuation", "A fair value gap entry inside a silver bullet hour runs with the day's structure."),
    "judas_swing": ("reversal", "The London open's run on the Asia range is a false start; trade back the other way."),
    "sweep_choch_fvg": ("reversal", "The ICT model: liquidity swept, structure changes character, enter on the first retrace into the fair value gap."),
    "sweep_choch_ote": ("reversal", "The ICT model: liquidity swept, structure changes character, enter in the optimal trade entry zone."),
    "sweep_choch_ob": ("reversal", "The ICT model: liquidity swept, structure changes character, enter at the order block."),
}


def smc_decisions(f: pd.DataFrame, S: pd.DataFrame, td=None) -> pd.DataFrame:
    """Candidate decisions for the SMC setups, with the stop beyond the swept or structural level."""
    from .config import DEFAULT
    td = td or DEFAULT.trade
    a, c = f["atr"].values, f["close"].values
    valid = ~np.isnan(a) & ~np.isnan(f["ema200"].values)
    rows = []
    for name, (L, Sm, ref) in _setup_masks(f, S).items():
        for d, mask in ((1, L), (-1, Sm)):
            idx = np.flatnonzero(np.nan_to_num(mask.astype(float)).astype(bool) & valid)
            if td.cooldown_bars > 0 and len(idx):
                keep, last = [], -10**9
                for i in idx:
                    if i - last > td.cooldown_bars:
                        keep.append(i); last = i
                idx = np.array(keep, dtype=int)
            if not len(idx):
                continue
            lvl = ref[idx]
            stop = lvl - d * td.stop_buffer_atr * a[idx]
            # the level must be on the stop side of the entry; otherwise use the minimum stop
            bad = np.isnan(stop) | (d * (c[idx] - stop) <= 0)
            stop = np.where(bad, c[idx] - d * td.min_stop_atr * a[idx], stop)
            dist = np.abs(c[idx] - stop) / a[idx]
            stop = np.where(dist < td.min_stop_atr, c[idx] - d * td.min_stop_atr * a[idx], stop)
            ok = dist <= td.max_stop_atr
            idx, stop, lvl = idx[ok], stop[ok], lvl[ok]
            risk = np.abs(c[idx] - stop)
            rows.append(pd.DataFrame({"idx": idx, "setup": name, "family": SMC_SETUPS[name][0], "direction": d,
                                      "ref_level": lvl, "plan_entry": c[idx], "stop": stop,
                                      "target": c[idx] + d * td.target_r * risk, "stop_atr": risk / a[idx]}))
    if not rows:
        return pd.DataFrame(columns=["idx", "setup", "family", "direction", "ref_level", "plan_entry", "stop", "target", "stop_atr"])
    return pd.concat(rows, ignore_index=True).sort_values(["idx", "setup"]).reset_index(drop=True)


# ------------------------------------------------------------------ the study

GATE = {
    "description": "Pre-registered 2026-11-29 before any SMC/ICT result was seen. Discovery and validation are each "
                   "market's own splits; the holdout is opened at most once per market and setup, and only for a "
                   "setup that passed validation.",
    "condition": "on vs off, net R, per family and pooled: discovery Welch p < 0.05 with at least 100 trades on; "
                 "validation the same sign with t >= 1.5 and at least 50 trades on = replicated",
    "setup": "discovery average net R > 0 with t >= 2 and n >= 60; validation average net R > 0 with t >= 1.5 and n >= 30",
    "model": "the quality model refitted with the SMC features is adopted only if, on validation, best 30% minus the "
             "rest improves by at least 0.02R, the best 30% average improves, and the discovery years agree in sign",
}
FAMILIES = ["all", "continuation", "reversal", "mean_reversion"]


def _t1(r: np.ndarray) -> float:
    return float(r.mean() / (r.std(ddof=1) / np.sqrt(len(r)))) if len(r) > 2 and r.std(ddof=1) > 0 else float("nan")


def condition_table(D: pd.DataFrame, X: pd.DataFrame) -> list[dict]:
    from .stats import welch
    C = conditions(X)
    rows = []
    for k in C:
        for fam in FAMILIES:
            rec = {"id": k, "name": SMC_CONDITIONS[k], "family": fam}
            for sp in ("discovery", "validation"):
                m = (D["split"] == sp) & ((D["family"] == fam) if fam != "all" else True)
                on, off = D.loc[m & (C[k] == 1), "r"].values, D.loc[m & (C[k] == 0), "r"].values
                t, p = welch(on, off) if len(on) > 10 and len(off) > 10 else (np.nan, np.nan)
                rec[sp] = {"n": int(len(on)), "share": float(len(on) / max(m.sum(), 1)),
                           "avg_r": float(on.mean()) if len(on) else None,
                           "delta_r": float(on.mean() - off.mean()) if len(on) and len(off) else None,
                           "t": float(t), "p": float(p)}
            dv, vv = rec["discovery"], rec["validation"]
            if dv["n"] >= 100 and dv["p"] < 0.05:
                same = vv["delta_r"] is not None and np.sign(vv["delta_r"]) == np.sign(dv["delta_r"])
                ok = same and vv["n"] >= 50 and abs(vv["t"]) >= 1.5
                rec["verdict"] = ("helps (replicated)" if dv["delta_r"] > 0 else "hurts (replicated)") if ok else "did not replicate"
            else:
                rec["verdict"] = "no measurable effect"
            rows.append(rec)
    return rows


def _split_stats(r: np.ndarray, win: np.ndarray) -> dict:
    return {"n": int(len(r)), "avg_r": float(r.mean()) if len(r) else None, "t": _t1(r),
            "win": float(win.mean()) if len(r) else None, "total_r": float(r.sum())}


def setup_table(T: pd.DataFrame, led, market: str, tf: str = "H1") -> list[dict]:
    from .ledger import hyp_id
    rows = []
    for (s, d), g in T.groupby(["setup", "direction"]):
        rec = {"setup": s, "direction": int(d), "family": SMC_SETUPS[s][0], "claim": SMC_SETUPS[s][1], "timeframe": tf}
        for sp in ("discovery", "validation", "holdout"):
            x = g[g["split"] == sp]
            rec[sp] = _split_stats(x["r"].values, x["win"].values)
        dv, vv = rec["discovery"], rec["validation"]
        passed_disc = dv["n"] >= 60 and (dv["avg_r"] or 0) > 0 and dv["t"] >= 2
        passed_val = passed_disc and vv["n"] >= 30 and (vv["avg_r"] or 0) > 0 and vv["t"] >= 1.5
        spec = {"origin": "smc", "kind": "smc_setup", "setup": s, "direction": int(d), "version": 1, "gate": GATE["setup"]}
        if market != "gold":
            spec["market"] = market
        if tf != "H1":
            spec["timeframe"] = tf
        hid = hyp_id(spec)
        desc = (f"SMC setup {s} {'long' if d > 0 else 'short'}" + ("" if tf == "H1" else f" on {tf}")
                + ("" if market == "gold" else f" ({market})"))
        if not led.tested(hid, "discovery"):
            led.append({"hyp_id": hid, "split": "discovery", "origin": "smc", "spec": spec, "trials": 1, "description": desc,
                        "status": "passed_discovery" if passed_disc else "rejected_discovery",
                        "stats": {"n": dv["n"], "avg_r": dv["avg_r"], "t": dv["t"]}})
        if passed_disc and not led.tested(hid, "validation"):
            led.append({"hyp_id": hid, "split": "validation", "origin": "smc", "spec": spec, "description": desc,
                        "status": "passed_validation" if passed_val else "failed_validation",
                        "stats": {"n": vv["n"], "avg_r": vv["avg_r"], "t": vv["t"]}})
        opened = [r for r in led.records() if r.get("hyp_id") == hid and r.get("split") == "holdout"]
        if opened:
            rec["holdout_status"] = "opened before: " + opened[0].get("status", "")
        elif passed_val:
            hv = rec["holdout"]
            st = ("validated" if (hv["avg_r"] or 0) > 0 and hv["t"] >= 2 else "weak_holdout" if (hv["avg_r"] or 0) > 0
                  else "contradicted_holdout")
            led.append({"hyp_id": hid, "split": "holdout", "origin": "smc", "spec": spec, "description": desc + ", holdout opened once",
                        "status": st, "stats": {"n": hv["n"], "avg_r": hv["avg_r"], "t": hv["t"]}})
            rec["holdout_status"] = st
        else:
            rec["holdout_status"] = "sealed"
            rec["holdout"] = {"n": rec["holdout"]["n"]}   # results stay unseen unless validation passed
        rec["verdict"] = ("passed validation" if passed_val else "passed discovery only" if passed_disc else "rejected in discovery")
        rows.append(rec)
    return rows


def fade_table(lab, D: pd.DataFrame, masks: dict, conds: list[dict], led, market: str, cfg) -> list[dict]:
    """Trade the other way where a condition hurt.

    A cell is faded only if the condition hurt in the discovery years (p < 0.05); validation is not
    used to choose it. Each faded candidate becomes a full opposite trade with its own structural
    stop, 2R target and costs, simulated on the price path, and is judged like an SMC setup:
    positive net R with t >= 2 in discovery and t >= 1.5 in validation, then the holdout once."""
    from .ledger import hyp_id
    from .setups import structural_stop
    from .trades import simulate_decisions
    f = lab.f
    a, c = f["atr"].values, f["close"].values
    td = cfg.trade
    rows = []
    for cell in conds:
        dv = cell["discovery"]
        if not (dv["n"] >= 100 and dv["p"] < 0.05 and (dv["delta_r"] or 0) < 0):
            continue
        m = masks[(cell["timeframe"], cell["id"])] == 1
        if cell["family"] != "all":
            m &= D["family"] == cell["family"]
        g = D[m]
        parts = []
        for setup, x in g.groupby("setup"):
            idx = x["idx"].values.astype(int)
            d = -x["direction"].values.astype(int)
            stop = structural_stop(f, idx, d, setup, td)
            dist = np.abs(c[idx] - stop) / a[idx]
            stop = np.where(dist < td.min_stop_atr, c[idx] - d * td.min_stop_atr * a[idx], stop)
            ok = (dist <= td.max_stop_atr) & (d * (c[idx] - stop) > 0)
            risk = np.abs(c[idx] - stop)
            parts.append(pd.DataFrame({"idx": idx[ok], "setup": "fade", "family": "fade", "direction": d[ok],
                                       "ref_level": np.nan, "plan_entry": c[idx][ok], "stop": stop[ok],
                                       "target": (c[idx] + d * td.target_r * risk)[ok], "stop_atr": (risk / a[idx])[ok]}))
        if not parts:
            continue
        dec = pd.concat(parts).drop_duplicates(["idx", "direction"]).sort_values("idx").reset_index(drop=True)
        T = simulate_decisions(dec, f, lab.path, cfg=cfg, post=False)
        rec = {"condition": cell["id"], "name": cell["name"], "family": cell["family"], "timeframe": cell["timeframe"]}
        for sp in ("discovery", "validation", "holdout"):
            x = T[T["split"] == sp]
            rec[sp] = _split_stats(x["r"].values, x["win"].values)
        dv2, vv = rec["discovery"], rec["validation"]
        pd_ = dv2["n"] >= 60 and (dv2["avg_r"] or 0) > 0 and dv2["t"] >= 2
        pv = pd_ and vv["n"] >= 30 and (vv["avg_r"] or 0) > 0 and vv["t"] >= 1.5
        spec = {"origin": "smc", "kind": "smc_fade", "condition": cell["id"], "family": cell["family"],
                "timeframe": cell["timeframe"], "version": 1}
        if market != "gold":
            spec["market"] = market
        hid = hyp_id(spec)
        desc = f"Fade {cell['id']} ({cell['family']}, {cell['timeframe']})" + ("" if market == "gold" else f" ({market})")
        if not led.tested(hid, "discovery"):
            led.append({"hyp_id": hid, "split": "discovery", "origin": "smc", "spec": spec, "trials": 1, "description": desc,
                        "status": "passed_discovery" if pd_ else "rejected_discovery",
                        "stats": {"n": dv2["n"], "avg_r": dv2["avg_r"], "t": dv2["t"]}})
        if pd_ and not led.tested(hid, "validation"):
            led.append({"hyp_id": hid, "split": "validation", "origin": "smc", "spec": spec, "description": desc,
                        "status": "passed_validation" if pv else "failed_validation",
                        "stats": {"n": vv["n"], "avg_r": vv["avg_r"], "t": vv["t"]}})
        opened = [r for r in led.records() if r.get("hyp_id") == hid and r.get("split") == "holdout"]
        if opened:
            rec["holdout_status"] = "opened before: " + opened[0].get("status", "")
        elif pv:
            hv = rec["holdout"]
            st = ("validated" if (hv["avg_r"] or 0) > 0 and hv["t"] >= 2 else "weak_holdout" if (hv["avg_r"] or 0) > 0
                  else "contradicted_holdout")
            led.append({"hyp_id": hid, "split": "holdout", "origin": "smc", "spec": spec, "description": desc + ", holdout opened once",
                        "status": st, "stats": {"n": hv["n"], "avg_r": hv["avg_r"], "t": hv["t"]}})
            rec["holdout_status"] = st
        else:
            rec["holdout_status"] = "sealed"
            rec["holdout"] = {"n": rec["holdout"]["n"]}
        rec["verdict"] = "passed validation" if pv else "passed discovery only" if pd_ else "rejected in discovery"
        rows.append(rec)
    return rows


# ------------------------------------------------------------------ repairs (round 7b)

CONFIRMATIONS = [("H1", "smc_choch_with"), ("H1", "smc_with_structure"), ("H1", "smc_sweep_with"),
                 ("M15", "smc_choch_with"), ("M15", "smc_with_structure"), ("M15", "smc_sweep_with")]
INSIDE_FEATURES = ["stop_atr", "rel_mom6", "room_in_r", "rel_dist_ema20", "rel_pos20", "fwd_wick", "hour"]


def _harmful(conds: list[dict]) -> list[dict]:
    """Cells where the condition hurt in the discovery years (validation not used to choose them)."""
    return [c for c in conds if c["discovery"]["n"] >= 100 and c["discovery"]["p"] < 0.05 and (c["discovery"]["delta_r"] or 0) < 0]


def _judge(led, spec: dict, desc: str, r: dict, trials: int, min_disc: int = 60, min_val: int = 30) -> dict:
    """Discovery -> validation -> holdout (once) for one repair. ``r`` maps split -> net R array."""
    from .ledger import hyp_id
    st = {sp: _split_stats(np.asarray(r.get(sp, [])), np.asarray(r.get(sp, [])) > 0) for sp in ("discovery", "validation", "holdout")}
    dv, vv = st["discovery"], st["validation"]
    pd_ = dv["n"] >= min_disc and (dv["avg_r"] or 0) > 0 and dv["t"] >= 2
    pv = pd_ and vv["n"] >= min_val and (vv["avg_r"] or 0) > 0 and vv["t"] >= 1.5
    hid = hyp_id(spec)
    if not led.tested(hid, "discovery"):
        led.append({"hyp_id": hid, "split": "discovery", "origin": "smc", "spec": spec, "trials": trials, "description": desc,
                    "status": "passed_discovery" if pd_ else "rejected_discovery",
                    "stats": {"n": dv["n"], "avg_r": dv["avg_r"], "t": dv["t"]}})
    if pd_ and not led.tested(hid, "validation"):
        led.append({"hyp_id": hid, "split": "validation", "origin": "smc", "spec": spec, "description": desc,
                    "status": "passed_validation" if pv else "failed_validation",
                    "stats": {"n": vv["n"], "avg_r": vv["avg_r"], "t": vv["t"]}})
    opened = [x for x in led.records() if x.get("hyp_id") == hid and x.get("split") == "holdout"]
    if opened:
        hs = "opened before: " + opened[0].get("status", "")
    elif pv:
        hv = st["holdout"]
        hs = ("validated" if (hv["avg_r"] or 0) > 0 and hv["t"] >= 2 else "weak_holdout" if (hv["avg_r"] or 0) > 0
              else "contradicted_holdout")
        led.append({"hyp_id": hid, "split": "holdout", "origin": "smc", "spec": spec, "description": desc + ", holdout opened once",
                    "status": hs, "stats": {"n": hv["n"], "avg_r": hv["avg_r"], "t": hv["t"]}})
    else:
        hs = "sealed"
        st["holdout"] = {"n": st["holdout"]["n"]}
    return {**st, "holdout_status": hs,
            "verdict": "passed validation" if pv else "passed discovery only" if pd_ else "rejected in discovery"}


def _cell_mask(D: pd.DataFrame, masks: dict, cell: dict) -> pd.Series:
    m = masks[(cell["timeframe"], cell["id"])] == 1
    if cell["family"] != "all":
        m &= D["family"] == cell["family"]
    return m


def _by_split(D: pd.DataFrame, m, col: str = "r") -> dict:
    return {sp: D.loc[m & (D["split"] == sp), col].values for sp in ("discovery", "validation", "holdout")}


def _mtag(spec: dict, market: str) -> dict:
    if market != "gold":
        spec["market"] = market
    return spec


def confirmation_table(D, masks, conds, led, market) -> list[dict]:
    """Keep the condition that hurt, but only when a confirming condition is also present
    (the ICT idea that discount, a gap or the day's open only count after structure turns)."""
    rows = []
    for cell in _harmful(conds):
        base = _cell_mask(D, masks, cell)
        for tf, cid in CONFIRMATIONS:
            if (tf, cid) not in masks or (tf, cid) == (cell["timeframe"], cell["id"]):
                continue
            m = base & (masks[(tf, cid)] == 1)
            spec = _mtag({"origin": "smc", "kind": "smc_confirmed", "condition": cell["id"], "family": cell["family"],
                          "timeframe": cell["timeframe"], "confirm": f"{tf}:{cid}", "version": 1}, market)
            desc = f"{cell['id']} ({cell['family']}, {cell['timeframe']}) only with {tf} {cid}" + ("" if market == "gold" else f" ({market})")
            j = _judge(led, spec, desc, _by_split(D, m), trials=1)
            rows.append({"condition": cell["id"], "name": cell["name"], "family": cell["family"], "timeframe": cell["timeframe"],
                         "confirm": f"{tf} {SMC_CONDITIONS[cid]}", "unconfirmed_disc": cell["discovery"]["avg_r"], **j})
    return rows


def remedy_table(D, masks, conds, led, market, rm: pd.DataFrame) -> list[dict]:
    """Same trades, different execution: the best of 160 entry x stop x exit fixes is chosen on the
    discovery years only, then checked on validation. Every fix tried counts as a trial."""
    from .remedies import REMEDIES, describe
    cols = [x for x in REMEDIES if x not in ("skip", "opposite")]
    R = D[["trade_id", "split"]].merge(rm[["trade_id"] + cols], on="trade_id", how="left").set_index(D.index)
    rows = []
    for cell in _harmful(conds):
        m = _cell_mask(D, masks, cell) & R[cols[0]].notna()
        disc = R.loc[m & (R["split"] == "discovery"), cols]
        if len(disc) < 100:
            continue
        best = disc.mean().idxmax()
        spec = _mtag({"origin": "smc", "kind": "smc_remedy", "condition": cell["id"], "family": cell["family"],
                      "timeframe": cell["timeframe"], "version": 1}, market)
        desc = f"Best execution fix for {cell['id']} ({cell['family']}, {cell['timeframe']}): {best}" + ("" if market == "gold" else f" ({market})")
        j = _judge(led, {**spec, "remedy": best}, desc, _by_split(R, m, best), trials=len(cols))
        rows.append({"condition": cell["id"], "name": cell["name"], "family": cell["family"], "timeframe": cell["timeframe"],
                     "remedy": best, "remedy_text": describe(best), "as_taken_disc": float(R.loc[m & (R["split"] == "discovery"), "mkt|1x|t2r"].mean()),
                     **j})
    return rows


def inside_table(D, masks, conds, X, led, market) -> list[dict]:
    """Winners vs losers inside a harmful bucket: a depth-2 tree fitted on the discovery years finds
    the sub-groups that still did well; each is checked on validation."""
    from sklearn.tree import DecisionTreeRegressor
    Z = pd.concat([D[[c for c in INSIDE_FEATURES if c in D]], X], axis=1)
    Z = Z.loc[:, ~Z.columns.duplicated()].astype(float).fillna(-9)
    rows = []
    for cell in [c for c in _harmful(conds) if c["family"] == "all"]:
        m = _cell_mask(D, masks, cell)
        dsc = m & (D["split"] == "discovery")
        if dsc.sum() < 400:
            continue
        tree = DecisionTreeRegressor(max_depth=2, min_samples_leaf=max(150, int(0.05 * dsc.sum())), random_state=0)
        tree.fit(Z[dsc], D.loc[dsc, "r"].clip(-1.5, 2.5))
        leaf = pd.Series(tree.apply(Z[m]), index=D.index[m])
        for lf in sorted(leaf.unique()):
            lm = pd.Series(False, index=D.index)
            lm[leaf.index[leaf == lf]] = True
            rule = _leaf_rule(tree, lf, list(Z.columns))
            spec = _mtag({"origin": "smc", "kind": "smc_inside", "condition": cell["id"], "timeframe": cell["timeframe"],
                          "rule": rule, "version": 1}, market)
            desc = f"Inside {cell['id']} ({cell['timeframe']}): {rule}" + ("" if market == "gold" else f" ({market})")
            j = _judge(led, spec, desc, _by_split(D, lm), trials=1)
            rows.append({"condition": cell["id"], "name": cell["name"], "timeframe": cell["timeframe"], "rule": rule, **j})
    return rows


def _leaf_rule(tree, leaf: int, names: list[str]) -> str:
    t = tree.tree_
    parent = {}
    for i in range(t.node_count):
        for ch, side in ((t.children_left[i], "<="), (t.children_right[i], ">")):
            if ch != -1:
                parent[ch] = (i, side)
    parts, node = [], leaf
    while node in parent:
        p, side = parent[node]
        parts.append(f"{names[t.feature[p]]} {side} {t.threshold[p]:.3g}")
        node = p
    return " and ".join(reversed(parts)) or "all"


def model_comparison(D: pd.DataFrame, X: pd.DataFrame, first_year: int) -> dict:
    """Walk-forward refit of the quality model with the SMC features added; validation compared."""
    from . import opportunity as O
    P, _ = O.walk_forward(D.join(X.add_prefix("ctx_")), first_year=first_year, verbose=False)
    P = P.drop(columns=["year"]).rename(columns={k: k + "_pred" for k in O.TARGETS})
    D2 = D.drop(columns=[c for c in P.columns if c in D and c != "trade_id"]).merge(P, on="trade_id", how="left")
    out = {}
    for name, d in (("without", D), ("with", D2)):
        sc = d[d["decile"].notna()]
        out[name] = {}
        for sp in ("discovery", "validation"):
            ev = O.evaluate(sc[sc["split"] == sp])
            out[name][sp] = {k: ev.get(k) for k in ("n", "top_minus_rest", "top_minus_rest_t", "spearman_decile")}
            out[name][sp]["top30"] = (ev.get("top30") or {}).get("avg_r")
            out[name][sp]["ece_hit1"] = ((ev.get("calibration") or {}).get("hit1") or {}).get("ece")
    a, b = out["without"]["validation"], out["with"]["validation"]
    da, db = out["without"]["discovery"], out["with"]["discovery"]
    gain = (b["top_minus_rest"] or 0) - (a["top_minus_rest"] or 0)
    dgain = (db["top_minus_rest"] or 0) - (da["top_minus_rest"] or 0)
    out["gain_validation"], out["gain_discovery"] = gain, dgain
    out["adopt"] = bool(gain >= 0.02 and (b["top30"] or -9) > (a["top30"] or -9) and np.sign(dgain) == np.sign(gain))
    return out


def run(lab, ledger=None, market: str = "gold", first_year: int = 2011, cfg=None,
        lower: pd.DataFrame | None = None, lower_path=None) -> dict:
    """The SMC/ICT study for one market. ``lab.opp`` must already hold the labelled candidates.
    With ``lower`` (15-minute bars) the concepts are also read on M15: as conditions on the existing
    candidates and as M15 setups simulated on the 15-minute path (``lower_path``; by default the
    lab's own path, which for gold is already 15-minute)."""
    import time
    from .config import DEFAULT, DESIGN_SPLITS
    from .ledger import Ledger, hyp_id
    from .trades import simulate_decisions
    from .stats import jsonable
    led = ledger or Ledger()
    cfg = cfg or DEFAULT
    t0 = time.time()
    S = smc_frame(lab.f)
    D = lab.opp
    X = trade_features(D, S).set_index(D.index)
    dd = D[D["split"].isin(DESIGN_SPLITS)]
    conds = condition_table(dd, X.loc[dd.index])
    masks = {("H1", k): v for k, v in conditions(X).items()}
    for c in conds:
        c["timeframe"] = "H1"
    cspec = {"origin": "smc", "kind": "smc_conditions", "ids": list(SMC_CONDITIONS), "families": FAMILIES, "version": 1}
    if market != "gold":
        cspec["market"] = market
    if not led.tested(hyp_id(cspec), "discovery"):
        led.append({"hyp_id": hyp_id(cspec), "split": "discovery", "origin": "smc", "spec": cspec, "trials": len(conds),
                    "status": "tested", "description": "SMC/ICT conditions vs net R on existing candidates"
                    + ("" if market == "gold" else f" ({market})")})
    dec = smc_decisions(lab.f, S, cfg.trade)
    T = simulate_decisions(dec, lab.f, lab.path, cfg=cfg) if len(dec) else pd.DataFrame()
    setups = setup_table(T, led, market) if len(T) else []
    Xm = X
    if lower is not None and len(lower):
        g = lower_frame(lower)
        S15 = smc_frame(g)
        X15 = lower_features(D, g, S15)
        c15 = condition_table(dd, X15.loc[dd.index])
        masks.update({("M15", k): v for k, v in conditions(X15).items()})
        for c in c15:
            c["timeframe"] = "M15"
        conds += c15
        lspec = {**cspec, "kind": "smc_conditions_m15"}
        if not led.tested(hyp_id(lspec), "discovery"):
            led.append({"hyp_id": hyp_id(lspec), "split": "discovery", "origin": "smc", "spec": lspec, "trials": len(c15),
                        "status": "tested", "description": "SMC/ICT conditions read on 15-minute bars vs net R"
                        + ("" if market == "gold" else f" ({market})")})
        T15 = lower_trades(g, S15, lab.f, lower_path or lab.path, cfg)
        setups += setup_table(T15, led, market, tf="M15") if len(T15) else []
        Xm = X.join(X15.add_prefix("m15_"))
    fades = fade_table(lab, D, masks, conds, led, market, cfg)
    repairs = {"confirmed": confirmation_table(D, masks, conds, led, market),
               "inside": inside_table(D, masks, conds, Xm, led, market)}
    rm = getattr(lab, "rm", None)
    if rm is None:
        # other markets: run the execution fixes only on the trades inside a harmful cell
        from .remedies import run_remedies
        hm = np.zeros(len(D), bool)
        for cell in _harmful(conds):
            hm |= _cell_mask(D, masks, cell).values
        sub = D[hm]
        rm = run_remedies(sub, lab.f, lab.path, pd.DataFrame({"trade_id": sub["trade_id"], "opposite": 0.0}),
                          costs=cfg.costs) if len(sub) else pd.DataFrame(columns=["trade_id"])
    repairs["remedies"] = remedy_table(D, masks, conds, led, market, rm) if len(rm) else []
    model = model_comparison(D, Xm, first_year)
    mspec = {"origin": "smc", "kind": "smc_quality_model", "version": 1, "gate": GATE["model"]}
    if Xm is not X:
        mspec["timeframes"] = ["H1", "M15"]
    if market != "gold":
        mspec["market"] = market
    if not led.tested(hyp_id(mspec), "validation"):
        led.append({"hyp_id": hyp_id(mspec), "split": "validation", "origin": "smc", "spec": mspec, "trials": 1,
                    "status": "passed_validation" if model["adopt"] else "failed_validation",
                    "description": "Quality model with SMC/ICT features vs without" + ("" if market == "gold" else f" ({market})"),
                    "stats": {"avg_r": model["gain_validation"]}})
    rep = [c for c in conds if "replicated" in c["verdict"]]
    print(f"[smc {market}] {len(conds)} conditions ({len(rep)} replicated), {len(setups)} setup sides, "
          f"model gain {model['gain_validation']:+.3f}R in {time.time() - t0:.0f}s")
    return jsonable({"market": market, "gate": GATE, "timeframes": ["H1"] + (["M15"] if Xm is not X else []), "conditions": conds, "setups": setups, "fades": fades, "repairs": repairs, "model": model,
                     "share_on": {k: float(v.mean()) for k, v in conditions(X).items()},
                     "n_trials": len(conds) + len(setups) + len(fades) + len(repairs["confirmed"])
                     + len(repairs["inside"]) + 160 * len(repairs["remedies"]) + 1})


# ------------------------------------------------------------------ the same concepts on 15-minute bars

LOWER_COOLDOWN = 4    # 15-minute bars: the same setup and side cannot re-fire within the hour


def lower_frame(m: pd.DataFrame) -> pd.DataFrame:
    """Intraday bars (M15) with everything ``smc_frame`` reads: ATR, confirmed swings and equal
    highs/lows on this timeframe, the previous day's range and today's Asia range. Causal."""
    from .features import atr as _atr
    from .structure import add_structure
    g = m[["t", "tc", "open", "high", "low", "close"]].sort_values("t").reset_index(drop=True).copy()
    g["atr"] = _atr(g, 14).values
    g["ema200"] = g["close"].ewm(span=200, adjust=False).mean()
    g = add_structure(g, left=3, right=3)
    day = g["t"].dt.floor("D")
    dh, dl = g.groupby(day)["high"].max(), g.groupby(day)["low"].min()
    g["d_prev_high"] = day.map(dh.shift(1)).values
    g["d_prev_low"] = day.map(dl.shift(1)).values
    hour = g["t"].dt.hour
    sday = (g["t"] + pd.Timedelta(hours=2)).dt.floor("D")
    in_asia = (hour >= 22) | (hour < 7)
    g["asia_high"] = g["high"].where(in_asia).groupby(sday).cummax().groupby(sday).ffill().where(~in_asia)
    g["asia_low"] = g["low"].where(in_asia).groupby(sday).cummin().groupby(sday).ffill().where(~in_asia)
    return g


def lower_features(T: pd.DataFrame, g: pd.DataFrame, S: pd.DataFrame) -> pd.DataFrame:
    """SMC state of the last 15-minute bar closed at each candidate's decision time."""
    j = np.searchsorted(g["tc"].values, T["tc"].values.astype("datetime64[ns]"), side="right") - 1
    ok = j >= 0
    idx = pd.DataFrame({"idx": np.where(ok, j, 0), "direction": T["direction"].values})
    X = trade_features(idx, S)
    X.loc[~ok] = np.nan
    return X.set_index(T.index)


def lower_trades(g: pd.DataFrame, S: pd.DataFrame, f: pd.DataFrame, path, cfg) -> pd.DataFrame:
    """The SMC setups on 15-minute bars, entered at the next bar's open after the signal bar's
    close and simulated on the 15-minute path. Slippage and the minimum stop use the hourly ATR
    of the last closed hourly bar, so costs match the hourly study."""
    from dataclasses import replace
    from .frame import split_of
    from .simulator import simulate
    td = replace(cfg.trade, cooldown_bars=LOWER_COOLDOWN)
    dec = smc_decisions(g, S, td)
    if not len(dec):
        return pd.DataFrame()
    dec = dec[g["tc"].values[dec["idx"].values] >= path.t[0]].reset_index(drop=True)
    tc = g["tc"].values[dec["idx"].values]
    starts = path.index_at_or_after(tc)
    hj = np.searchsorted(f["tc"].values, tc, side="right") - 1
    h_atr = f["atr"].values[np.clip(hj, 0, None)]
    out = []
    for k, row in enumerate(dec.itertuples(index=False)):
        out.append(simulate(path, int(starts[k]), int(row.direction), float(row.stop), float(row.target),
                            cfg.trade.max_hours * 60, float(h_atr[k]), costs=cfg.costs, target_r=cfg.trade.target_r))
    T = pd.concat([dec, pd.DataFrame(out)], axis=1)
    T["tc"] = pd.to_datetime(tc)
    T = T[T["filled"] == True].reset_index(drop=True)  # noqa: E712
    T["win"] = (T["r"] > 0).astype(int)
    T["split"] = split_of(T["tc"]).values
    T["timeframe"] = "M15"
    return T
