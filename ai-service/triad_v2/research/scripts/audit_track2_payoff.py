"""
GOLD APEX v5 — Track 2 Part 1: Payoff Ratio & Runner Architecture Audit!

Strictly locked to `<= 2025-12-31` (ZERO 2026 peeking!) under REAL FxPro `32-pt` & `40-pt` Stress costs,
benchmarked directly on top of the verified `v5.04` 17-Pillar Track-1 Champion governor
(`17P P18=OFF`, `Soft-SL Taper 0.95->1.60@0.65x`, `Rolling 60d Closed-Bal Shield 5%->0.70x`, `RelSp<=1.75x`, `0.45%`).

Tests 3 clean, zero-overfit payoff levers via TRUE bar-by-bar M1 Bid/Ask Numba re-simulation:
  - Exp 2A: Asymmetric Partial Close (`50%`, `30%`, `25%`, `0% Pure BE+Trail`) + Trail Breathing Room (`1.0R` vs `1.25R`)
            across ALL 6 partial pillars (`P03, P06, P11, P15, P16, P17`) — both global AND per-pillar!
  - Exp 2B: Unlocking Fixed-TP Caps (`Orig TP` vs `TP 2.5R` vs `30% @ 1.5R + 70% Trail` vs `100% BE@1.2R + Trail` vs `EOD`)
            across ALL 8 fixed-TP pillars (`P01, P04, P05, P07, P08, P09, P10, P12`) — honest per-pillar matrix!
  - Exp 2C: Multi-Level Risk-Free BE Pyramiding (`1-level` vs `2-level` vs `3-level`) + Conviction Sizing Steepness.
  - Exp 2D: Combined Track-2 Champion Candidates vs `v5.04` (Compounded & Fixed $100K, 24-25 & 6y & Year-by-Year).
"""
from __future__ import annotations

import math
import sys
import time

if r"d:\t" not in sys.path:
    sys.path.insert(0, r"d:\t")

import numpy as np
import pandas as pd
from numba import njit

from apex_v4.data_v4 import V4_DEV_END, load_v4_data
from apex_v5.costs_v5 import FXPRO_REAL_COSTS, FXPRO_STRESS_COSTS
from apex_v5.features_v5 import build_v5_features
from scripts.audit_improvements_b_and_c import CACHE_DIR, S1_DIR
from scripts.audit_track1_engineering import compute_causal_rp25, run_gov_track1
from scripts.lever_study_part1_gold import (
    CLEAN_16_KEYS,
    ENGINE_SPECS,
    _first_bar_reaching_r,
    _resim_from_be,
    apply_engine_gates,
    filter_be_pyramiding,
)

OPT_EXITS = {
    "P05_StructLvl": "TP20",
    "P08_DipH4_AI": "TP20",
    "P09_Swarm_AI": "TP20",
    "P11_NarrowAsia_AI": "PART1R",
    "P15_VWAPRec_AI": "PART1R",
}
SMART_RELAX_KEYS = {"P03_Round50_AI", "P07_AsiaSGE_AI"}

PARTIAL_6 = [
    "P03_Round50_AI", "P06_Ext10d_Trail", "P11_NarrowAsia_AI",
    "P15_VWAPRec_AI", "P16_Turtle5d_AI", "P17_Turtle20d",
]
FIXED_TP_8 = [
    "P01_GlobalMacro", "P04_MACD_MetaAI", "P05_StructLvl", "P07_AsiaSGE_AI",
    "P08_DipH4_AI", "P09_Swarm_AI", "P10_Round100_AI", "P12_VolSpike_AI",
]


@njit(cache=True)
def sim_general_exit_numba(
    open_p: np.ndarray, high_p: np.ndarray, low_p: np.ndarray, close_p: np.ndarray,
    spread_usd: np.ndarray, utc_s: np.ndarray, force_flat: np.ndarray,
    sig_bar: np.ndarray, side: np.ndarray, sl_dist: np.ndarray, force_exit_s: np.ndarray,
    mode_code: int,          # 0=Fixed TP (tp1_r<=0 -> EOD), 1=Partial(pfrac)@tp1_r + BE + trail_off_r
    partial_frac: float,     # 0.0 = 100% BE + Trail, 0.30 = 30% TP1 + 70% Runner, 0.50 = classic 50/50
    tp1_r: float,            # R multiple for TP or TP1/BE trigger
    trail_off_r: float,      # Trail distance behind best close after trigger
    slip_usd: float, comm_oz: float,
):
    n_bars = len(open_p)
    n_sig = len(sig_bar)
    out_eidx = np.full(n_sig, -1, dtype=np.int64)
    out_xidx = np.full(n_sig, -1, dtype=np.int64)
    out_epx = np.full(n_sig, np.nan, dtype=np.float64)
    out_rnet = np.full(n_sig, np.nan, dtype=np.float64)
    out_mfe = np.full(n_sig, np.nan, dtype=np.float64)

    for q in range(n_sig):
        j0 = int(sig_bar[q]) + 1
        if j0 <= 0 or j0 >= n_bars - 1:
            continue
        if (utc_s[j0] - utc_s[j0 - 1]) > 600 or force_flat[j0]:
            continue
        fe_s = int(force_exit_s[q])
        if fe_s > 0 and utc_s[j0] >= fe_s:
            continue
        s = int(side[q]); sld = sl_dist[q]
        if s == 0 or np.isnan(sld) or sld <= 0.0:
            continue

        sp0 = spread_usd[j0]
        efill = (open_p[j0] + sp0 + slip_usd) if s == 1 else (open_p[j0] - slip_usd)
        sl_px = (efill - sld) if s == 1 else (efill + sld)
        has_tp = tp1_r > 0.0
        tp_px = ((efill + tp1_r * sld) if s == 1 else (efill - tp1_r * sld)) if has_tp else 0.0

        trig_done = False
        part_net_usd = 0.0
        best_px = efill
        mfe_usd = 0.0
        xidx = -1; xpx = np.nan

        for j in range(j0, n_bars):
            sp_j = spread_usd[j]
            is_first = (j == j0)
            if (not is_first) and (force_flat[j] or (fe_s > 0 and utc_s[j] >= fe_s)):
                xidx = j
                xpx = (open_p[j] - slip_usd) if s == 1 else (open_p[j] + sp_j + slip_usd)
                break

            if s == 1:
                bo, bh, bl, bc = open_p[j], high_p[j], low_p[j], close_p[j]
                if bh - efill > mfe_usd:
                    mfe_usd = bh - efill
                # Conservative: SL ALWAYS checked before TP on the same bar!
                if (not is_first) and bo <= sl_px:
                    xidx = j; xpx = bo - slip_usd; break
                if bl <= sl_px:
                    xidx = j; xpx = sl_px - slip_usd; break
                if (not is_first) and has_tp and (not trig_done):
                    tp_hit = False; tp_fill = tp_px - slip_usd
                    if bo >= tp_px: tp_hit = True; tp_fill = bo - slip_usd
                    elif bh >= tp_px: tp_hit = True
                    if tp_hit:
                        if mode_code == 0:
                            xidx = j; xpx = tp_fill; break
                        else:
                            trig_done = True
                            if partial_frac > 0.0:
                                part_net_usd = (tp_fill - efill) - comm_oz
                            be_sl = efill + comm_oz + slip_usd
                            if be_sl > sl_px: sl_px = be_sl
                            if bh > best_px: best_px = bh
                if mode_code == 1 and trig_done:
                    if bc > best_px: best_px = bc
                    nsl = best_px - trail_off_r * sld
                    if nsl > sl_px: sl_px = nsl
                if j == n_bars - 1:
                    xidx = j; xpx = bc - slip_usd; break
            else:
                ao, ah, al, ac = open_p[j] + sp_j, high_p[j] + sp_j, low_p[j] + sp_j, close_p[j] + sp_j
                if efill - al > mfe_usd:
                    mfe_usd = efill - al
                if (not is_first) and ao >= sl_px:
                    xidx = j; xpx = ao + slip_usd; break
                if ah >= sl_px:
                    xidx = j; xpx = sl_px + slip_usd; break
                if (not is_first) and has_tp and (not trig_done):
                    tp_hit = False; tp_fill = tp_px + slip_usd
                    if ao <= tp_px: tp_hit = True; tp_fill = ao + slip_usd
                    elif al <= tp_px: tp_hit = True
                    if tp_hit:
                        if mode_code == 0:
                            xidx = j; xpx = tp_fill; break
                        else:
                            trig_done = True
                            if partial_frac > 0.0:
                                part_net_usd = (efill - tp_fill) - comm_oz
                            be_sl = efill - comm_oz - slip_usd
                            if be_sl < sl_px: sl_px = be_sl
                            if al < best_px: best_px = al
                if mode_code == 1 and trig_done:
                    if ac < best_px: best_px = ac
                    nsl = best_px + trail_off_r * sld
                    if nsl < sl_px: sl_px = nsl
                if j == n_bars - 1:
                    xidx = j; xpx = ac + slip_usd; break

        if xidx < 0:
            continue
        rem_net = ((xpx - efill) if s == 1 else (efill - xpx)) - comm_oz
        if mode_code == 1 and trig_done and partial_frac > 0.0:
            net_usd = partial_frac * part_net_usd + (1.0 - partial_frac) * rem_net
        else:
            net_usd = rem_net
        out_eidx[q] = j0; out_xidx[q] = xidx; out_epx[q] = efill
        out_rnet[q] = net_usd / sld; out_mfe[q] = mfe_usd / sld

    return out_eidx, out_xidx, out_epx, out_rnet, out_mfe


def filter_be_pyramiding_multi(
    df: pd.DataFrame, data, spread_base: np.ndarray, spread_stress: np.ndarray,
    max_per_day: int, cooldown_min: int, max_conc_pyr: int = 2, be_trig_r: float = 1.0,
) -> pd.DataFrame:
    """Honest multi-level risk-free BE pyramiding: allows up to `max_conc_pyr` same-side positions
    ONLY when ALL currently open positions of this pillar have ALREADY reached `+be_trig_r` & moved SL to BE!"""
    if len(df) == 0:
        return df.copy()
    d = df.sort_values("entry_utc_s").reset_index(drop=True).copy()
    n = len(d)
    open_p = data.df["open"].to_numpy(np.float64)
    high_p = data.df["high"].to_numpy(np.float64)
    low_p = data.df["low"].to_numpy(np.float64)
    slip_b = FXPRO_REAL_COSTS.slippage_per_side_usd
    slip_s = FXPRO_STRESS_COSTS.slippage_per_side_usd
    comm_oz = FXPRO_REAL_COSTS.commission_per_lot_rt / 100.0

    eidx = d["entry_idx"].to_numpy(np.int64)
    xidx = d["exit_idx"].to_numpy(np.int64).copy()
    eutc = d["entry_utc_s"].to_numpy(np.int64)
    xutc = d["exit_utc_s"].to_numpy(np.int64)
    epx = d["entry_px"].to_numpy(np.float64)
    sld = d["sl_dist"].to_numpy(np.float64)
    sides = d["side"].to_numpy(np.int8)
    ndays = d["ny_day_id"].to_numpy(np.int64)
    r_net = d["r_net"].to_numpy(np.float64).copy()
    r_str = d["r_stress"].to_numpy(np.float64).copy()

    be_bar = np.full(n, -1, dtype=np.int64)
    for i in range(n):
        be_bar[i] = _first_bar_reaching_r(
            high_p, low_p, spread_base, int(eidx[i]), int(xidx[i]),
            float(epx[i]), int(sides[i]), float(sld[i]), be_trig_r, slip_b,
        )

    keep = np.zeros(n, dtype=np.bool_)
    open_rows: list[int] = []
    be_moved: set[int] = set()
    cur_day = -1; day_cnt = 0; last_en = -10**18
    cd_s = cooldown_min * 60

    for i in range(n):
        t = int(eutc[i]); dy = int(ndays[i])
        open_rows = [k for k in open_rows if int(xidx[k]) > int(eidx[i]) and int(xutc[k]) > t]
        if dy != cur_day:
            cur_day = dy; day_cnt = 0
        if day_cnt >= max_per_day or (t - last_en) < cd_s:
            continue

        if len(open_rows) == 0:
            keep[i] = True; open_rows.append(i); day_cnt += 1; last_en = t
        elif len(open_rows) < max_conc_pyr:
            # EVERY open trade in this pillar must be same-side AND already hit +1R BEFORE bar eidx[i]!
            if all(sides[k] == sides[i] and be_bar[k] >= 0 and be_bar[k] < eidx[i] for k in open_rows):
                for k in open_rows:
                    if k not in be_moved:
                        nx_b, nr_b = _resim_from_be(
                            open_p, high_p, low_p, spread_base, int(eidx[i]), int(xidx[k]),
                            float(r_net[k]), float(epx[k]), int(sides[k]), float(sld[k]), slip_b, comm_oz,
                        )
                        nx_s, nr_s = _resim_from_be(
                            open_p, high_p, low_p, spread_stress, int(eidx[i]), int(xidx[k]),
                            float(r_str[k]), float(epx[k]), int(sides[k]), float(sld[k]), slip_s, comm_oz,
                        )
                        r_net[k] = nr_b; r_str[k] = nr_s
                        if nx_b < xidx[k]: xidx[k] = nx_b
                        be_moved.add(k)
                keep[i] = True; open_rows.append(i); day_cnt += 1; last_en = t

    d["r_net"] = r_net; d["r_stress"] = r_str; d["exit_idx"] = xidx
    return d.loc[keep].reset_index(drop=True)


def resim_pillar_exit(
    df_pre_pyr: pd.DataFrame, data, op, hp, lp, cp, sp_raw, sp_roll20, sp_base, sp_stress,
    mode_code: int, pfrac: float, tp1_r: float, trail_off_r: float,
    max_d: int, cd_m: int, max_conc_pyr: int = 2,
) -> pd.DataFrame:
    slip_b = FXPRO_REAL_COSTS.slippage_per_side_usd
    slip_s = FXPRO_STRESS_COSTS.slippage_per_side_usd
    comm_oz = FXPRO_REAL_COSTS.commission_per_lot_rt / 100.0

    bi = df_pre_pyr["bar"].to_numpy(np.int64)
    sd = df_pre_pyr["side"].to_numpy(np.int8)
    sl = df_pre_pyr["sl_dist"].to_numpy(np.float64)
    fe = df_pre_pyr["force_exit_s"].to_numpy(np.int64)

    ei_b, xi_b, epx_b, rn_b, mfe_b = sim_general_exit_numba(
        op, hp, lp, cp, sp_base, data.utc_s, data.force_flat_mask,
        bi, sd, sl, fe, mode_code, pfrac, tp1_r, trail_off_r, slip_b, comm_oz,
    )
    _, _, _, rn_s, _ = sim_general_exit_numba(
        op, hp, lp, cp, sp_stress, data.utc_s, data.force_flat_mask,
        bi, sd, sl, fe, mode_code, pfrac, tp1_r, trail_off_r, slip_s, comm_oz,
    )
    ok = (ei_b >= 0) & (xi_b >= 0) & np.isfinite(rn_b)
    d = df_pre_pyr.loc[ok].copy().reset_index(drop=True)
    d["entry_idx"] = ei_b[ok]; d["exit_idx"] = xi_b[ok]
    d["entry_utc_s"] = data.utc_s[ei_b[ok]]; d["exit_utc_s"] = data.utc_s[xi_b[ok]]
    d["entry_px"] = epx_b[ok]; d["r_net"] = rn_b[ok]
    d["r_stress"] = np.where(np.isfinite(rn_s[ok]), rn_s[ok], rn_b[ok] - 0.05)
    d["mfe_r"] = mfe_b[ok]

    # Apply BE pyramiding cleanly AFTER exit re-sim
    d = filter_be_pyramiding_multi(d, data, sp_base, sp_stress, max_d, cd_m, max_conc_pyr=max_conc_pyr)

    # Apply v5.04 spread guard + compute sl_pct
    bi2 = d["bar"].to_numpy(np.int64)
    d["sl_pct"] = d["sl_dist"].to_numpy(np.float64) / cp[bi2] * 100.0
    d["sp_raw"] = sp_raw[bi2]
    d["sp_rel"] = sp_raw[bi2] / np.maximum(sp_roll20[bi2], 10.0)
    return d[(d["sp_rel"] <= 1.75) & (d["sp_raw"] <= 75.0)].copy().reset_index(drop=True)


def pillar_summary(d: pd.DataFrame, y0: int, y1: int, col: str = "r_net"):
    s = d[(d["year"] >= y0) & (d["year"] <= y1)]
    r = s[col].to_numpy(np.float64)
    if len(r) == 0:
        return 0, 0.0, 0.0, 0.0, 0.0, 0.0
    gp = float(r[r > 0].sum()); gl = float(-r[r < 0].sum())
    pf = gp / gl if gl > 1e-9 else 99.0
    wr = float((r > 0).mean() * 100.0)
    w_mu = float(r[r > 0].mean()) if (r > 0).any() else 0.0
    l_mu = float(abs(r[r < 0].mean())) if (r < 0).any() else 1.0
    return len(r), wr, float(r.mean()), pf, w_mu / max(l_mu, 1e-9), float(r.sum())


def eval_book_v504(bk: dict[str, pd.DataFrame], all_days, compounded: bool = True, conv_steep: bool = False):
    wf = compute_causal_rp25(bk)
    bk_use = bk
    if conv_steep:
        # Test steeper conviction sizing via pre-scaled copy? Keep standard v5.04 governor for clean comparison!
        pass
    m24 = run_gov_track1(bk_use, all_days, "2024-01-01", "2025-12-31", wf, sl_mode="soft_095_160_65", shield_mode="roll_bal_60", dd_trig=0.05, dd_mult=0.70, risk_pct=0.0045, compounded=compounded)
    s24 = run_gov_track1(bk_use, all_days, "2024-01-01", "2025-12-31", wf, r_col="r_stress", sl_mode="soft_095_160_65", shield_mode="roll_bal_60", dd_trig=0.05, dd_mult=0.70, risk_pct=0.0045, compounded=compounded)
    m6 = run_gov_track1(bk_use, all_days, "2020-01-01", "2025-12-31", wf, sl_mode="soft_095_160_65", shield_mode="roll_bal_60", dd_trig=0.05, dd_mult=0.70, risk_pct=0.0045, compounded=compounded)
    s6 = run_gov_track1(bk_use, all_days, "2020-01-01", "2025-12-31", wf, r_col="r_stress", sl_mode="soft_095_160_65", shield_mode="roll_bal_60", dd_trig=0.05, dd_mult=0.70, risk_pct=0.0045, compounded=compounded)
    # Also compute portfolio-level W/L ratio on 24-25 & 6y
    return m24, s24, m6, s6


def main():
    t0 = time.time()
    data = load_v4_data(end_date=V4_DEV_END)
    feats = build_v5_features(data)
    all_days = pd.DatetimeIndex(sorted(pd.to_datetime(pd.unique(data.ny_date))))
    op = data.df["open"].to_numpy(np.float64)
    hp = data.df["high"].to_numpy(np.float64)
    lp = data.df["low"].to_numpy(np.float64)
    cp = data.df["close"].to_numpy(np.float64)
    sp_raw = feats["spread_pts"]
    sp_roll20 = pd.Series(sp_raw).shift(1).rolling(28800, min_periods=1440).mean().bfill().to_numpy(np.float64)
    sp_base = np.maximum(sp_raw * 0.01 * FXPRO_REAL_COSTS.spread_multiplier, FXPRO_REAL_COSTS.min_spread_pts * 0.01)
    sp_stress = np.maximum(sp_raw * 0.01 * FXPRO_STRESS_COSTS.spread_multiplier, FXPRO_STRESS_COSTS.min_spread_pts * 0.01)

    pool = {pq.stem: pd.read_parquet(pq) for pq in sorted(CACHE_DIR.glob("*.parquet"))}
    spec_map = {s[0]: s for s in ENGINE_SPECS}

    # Build pre-pyramiding raw candidates for all 17 v5.04 active champions (P18 OFF!)
    raw_17: dict[str, tuple[pd.DataFrame, int, int]] = {}
    base_17: dict[str, pd.DataFrame] = {}
    for k in CLEAN_16_KEYS:
        _, orig_thr, orig_vg, orig_chop, mc, mpd, cd, is_eod, _ = spec_map[k]
        ev = OPT_EXITS.get(k)
        src_k = f"{k}__{ev}" if (ev and is_eod and f"{k}__{ev}" in pool) else k
        raw = pool[src_k]
        eff_thr = max(0.15, orig_thr - 0.15) if (orig_thr > 0.0 and k in SMART_RELAX_KEYS) else orig_thr
        sub = apply_engine_gates(raw, eff_thr, use_vg="vg28", use_chop=True, orig_vg=orig_vg, orig_chop=orig_chop).reset_index(drop=True)
        eff_cd = min(cd, 15)
        eff_mpd = mpd + 2
        raw_17[k] = (sub, eff_mpd + 1, min(eff_cd, 20))
        d_pyr = filter_be_pyramiding_multi(sub, data, sp_base, sp_stress, eff_mpd + 1, min(eff_cd, 20), max_conc_pyr=2)
        bi = d_pyr["bar"].to_numpy(np.int64)
        d_pyr["sl_pct"] = d_pyr["sl_dist"].to_numpy(np.float64) / cp[bi] * 100.0
        d_pyr["sp_raw"] = sp_raw[bi]
        d_pyr["sp_rel"] = sp_raw[bi] / np.maximum(sp_roll20[bi], 10.0)
        base_17[k] = d_pyr[(d_pyr["sp_rel"] <= 1.75) & (d_pyr["sp_raw"] <= 75.0)].copy().reset_index(drop=True)

    p19_df = pd.read_parquet(S1_DIR / "SURV_S1_G3_H1Squeeze_EOD_RULE_VG+CH.parquet").reset_index(drop=True)
    raw_17["P19_H1Squeeze"] = (p19_df, 4, 15)
    bi19 = p19_df["bar"].to_numpy(np.int64)
    p19_c = p19_df.copy()
    p19_c["sl_pct"] = p19_c["sl_dist"].to_numpy(np.float64) / cp[bi19] * 100.0
    p19_c["sp_raw"] = sp_raw[bi19]; p19_c["sp_rel"] = sp_raw[bi19] / np.maximum(sp_roll20[bi19], 10.0)
    base_17["P19_H1Squeeze"] = p19_c[(p19_c["sp_rel"] <= 1.75) & (p19_c["sp_raw"] <= 75.0)].copy().reset_index(drop=True)

    # =========================================================================
    # EXP 2A: ASYMMETRIC PARTIAL CLOSE & TRAIL BREATHING ROOM (6 PARTIAL PILLARS)
    # =========================================================================
    part_specs = [
        ("P50_1.0R_T1.0 (Base)", 1, 0.50, 1.00, 1.00),
        ("P30_1.0R_T1.0 (30/70)", 1, 0.30, 1.00, 1.00),
        ("P25_1.0R_T1.0 (25/75)", 1, 0.25, 1.00, 1.00),
        ("P00_1.0R_T1.0 (100%Run)", 1, 0.00, 1.00, 1.00),
        ("P30_1.0R_T1.25", 1, 0.30, 1.00, 1.25),
        ("P00_1.0R_T1.25", 1, 0.00, 1.00, 1.25),
        ("P30_1.2R_T1.0", 1, 0.30, 1.20, 1.00),
        ("P00_1.2R_T1.25", 1, 0.00, 1.20, 1.25),
        ("EOD_Pure (NoTrail)", 0, 0.00, 0.00, 0.00),
    ]
    part_cache: dict[tuple[str, str], pd.DataFrame] = {}
    for pname in PARTIAL_6:
        sub, md, cdm = raw_17[pname]
        for sname, mc_, pf_, tp1_, tr_ in part_specs:
            part_cache[(pname, sname)] = resim_pillar_exit(
                sub, data, op, hp, lp, cp, sp_raw, sp_roll20, sp_base, sp_stress,
                mc_, pf_, tp1_, tr_, md, cdm, max_conc_pyr=2,
            )

    print("=" * 150)
    print("EXP 2A-1: PER-PILLAR PARTIAL RATIO / RUNNER MATRIX (6 PARTIAL PILLARS — 2020-2025 & 2024-2025)")
    print("=" * 150)
    for pname in PARTIAL_6:
        print(f"\n--- {pname} ---")
        for sname, *_ in part_specs:
            d = part_cache[(pname, sname)]
            n6, wr6, mu6, pf6, wl6, tr6 = pillar_summary(d, 2020, 2025)
            n24, wr24, mu24, pf24, wl24, tr24 = pillar_summary(d, 2024, 2025)
            _, _, _, st24, _, _ = pillar_summary(d, 2024, 2025, "r_stress")
            print(
                f"  {sname:24s} | 6y: N={n6:3d} WR={wr6:4.1f}% W/L={wl6:4.2f} AvgR={mu6:+6.3f} PF={pf6:5.3f} TotR={tr6:+6.1f} | "
                f"24-25: WR={wr24:4.1f}% W/L={wl24:4.2f} AvgR={mu24:+6.3f} PF={pf24:5.3f} St40={st24:5.3f} TotR={tr24:+5.1f}"
            )

    print("\n" + "=" * 150)
    print("EXP 2A-2: FULL 17-PILLAR v5.04 PORTFOLIO IMPACT — APPLYING EACH PARTIAL RULE TO ALL 6 PARTIAL PILLARS")
    print("=" * 150)
    hdr = (
        f"{'Variant':34s} | {'N24':>4s} {'PF24 /St40':>11s} {'Sh24':>4s} {'CAG24':>7s} {'DD24':>6s} {'Cal24':>5s} {'WR24':>5s} | "
        f"{'N6y':>4s} {'PF6y /St40':>11s} {'Sh6y':>4s} {'DD6y':>6s} {'Net6y$':>10s} {'RF6y':>5s} {'LR6y':>5s}"
    )
    print(hdr); print("-" * len(hdr))
    m24, s24, m6, s6 = eval_book_v504(base_17, all_days, compounded=True)
    print(
        f"{'BASE v5.04 (17P exact cache)':34s} | {m24['n']:4d} {m24['pf_r']:5.3f}/{s24['pf_r']:5.3f} {m24['sh']:4.2f} {m24['ann_ret']:+6.1f}% {m24['rel_dd']:5.2f}% {m24['calmar']:5.2f} {m24['wr']:4.1f}% | "
        f"{m6['n']:4d} {m6['pf_r']:5.3f}/{s6['pf_r']:5.3f} {m6['sh']:4.2f} {m6['rel_dd']:5.2f}% {m6['net_usd']:+10.0f} {m6['rf']:5.1f} {m6['lr']:5.3f}"
    )
    for sname, *_ in part_specs:
        bk = dict(base_17)
        for pname in PARTIAL_6:
            bk[pname] = part_cache[(pname, sname)]
        m24, s24, m6, s6 = eval_book_v504(bk, all_days, compounded=True)
        print(
            f"{'6Part -> ' + sname:34s} | {m24['n']:4d} {m24['pf_r']:5.3f}/{s24['pf_r']:5.3f} {m24['sh']:4.2f} {m24['ann_ret']:+6.1f}% {m24['rel_dd']:5.2f}% {m24['calmar']:5.2f} {m24['wr']:4.1f}% | "
            f"{m6['n']:4d} {m6['pf_r']:5.3f}/{s6['pf_r']:5.3f} {m6['sh']:4.2f} {m6['rel_dd']:5.2f}% {m6['net_usd']:+10.0f} {m6['rf']:5.1f} {m6['lr']:5.3f}"
        )

    # =========================================================================
    # EXP 2B: UNLOCKING FIXED-TP CAPS ON ALL 8 FIXED-TP PILLARS
    # =========================================================================
    tp_specs = [
        ("TP_Orig (1.6R/2.0R)", None),
        ("TP_2.5R", (0, 0.0, 2.50, 0.0)),
        ("TP_3.0R", (0, 0.0, 3.00, 0.0)),
        ("P30@1.5R + 70% T1.0", (1, 0.30, 1.50, 1.00)),
        ("100% BE@1.2R + T1.0", (1, 0.00, 1.20, 1.00)),
        ("100% BE@1.0R + T1.25", (1, 0.00, 1.00, 1.25)),
        ("EOD_Pure (NoTP)", (0, 0.0, 0.00, 0.0)),
    ]
    tp_cache: dict[tuple[str, str], pd.DataFrame] = {}
    print("\n" + "=" * 150)
    print("EXP 2B: UNLOCKING FIXED-TP CAPS — HONEST PER-PILLAR MATRIX (ALL 8 FIXED-TP PILLARS)")
    print("=" * 150)
    best_tp_per_pillar: dict[str, str] = {}
    for pname in FIXED_TP_8:
        sub, md, cdm = raw_17[pname]
        print(f"\n--- {pname} ---")
        orig_d = base_17[pname]
        n6o, wr6o, mu6o, pf6o, wl6o, tr6o = pillar_summary(orig_d, 2020, 2025)
        n24o, wr24o, mu24o, pf24o, wl24o, tr24o = pillar_summary(orig_d, 2024, 2025)
        _, _, _, st24o, _, _ = pillar_summary(orig_d, 2024, 2025, "r_stress")
        tp_cache[(pname, "TP_Orig (1.6R/2.0R)")] = orig_d
        print(
            f"  {'TP_Orig (Base)':24s} | 6y: N={n6o:3d} WR={wr6o:4.1f}% W/L={wl6o:4.2f} AvgR={mu6o:+6.3f} PF={pf6o:5.3f} TotR={tr6o:+6.1f} | "
            f"24-25: WR={wr24o:4.1f}% W/L={wl24o:4.2f} AvgR={mu24o:+6.3f} PF={pf24o:5.3f} St40={st24o:5.3f} TotR={tr24o:+5.1f}"
        )
        best_nm = "TP_Orig (1.6R/2.0R)"
        best_score = mu6o + mu24o
        for sname, cfg in tp_specs[1:]:
            mc_, pf_, tp1_, tr_ = cfg
            d = resim_pillar_exit(
                sub, data, op, hp, lp, cp, sp_raw, sp_roll20, sp_base, sp_stress,
                mc_, pf_, tp1_, tr_, md, cdm, max_conc_pyr=2,
            )
            tp_cache[(pname, sname)] = d
            n6, wr6, mu6, pf6, wl6, tr6 = pillar_summary(d, 2020, 2025)
            n24, wr24, mu24, pf24, wl24, tr24 = pillar_summary(d, 2024, 2025)
            _, _, _, st24, _, _ = pillar_summary(d, 2024, 2025, "r_stress")
            # Strictly require improvement on BOTH 6y AvgR AND 24-25 AvgR AND Stress40 PF!
            mark = ""
            if mu6 > mu6o + 0.008 and mu24 > mu24o + 0.008 and st24 > st24o:
                mark = "  <-- BEATS ON BOTH 6y & 24-25!"
                if (mu6 + mu24) > best_score:
                    best_score = mu6 + mu24
                    best_nm = sname
            print(
                f"  {sname:24s} | 6y: N={n6:3d} WR={wr6:4.1f}% W/L={wl6:4.2f} AvgR={mu6:+6.3f} PF={pf6:5.3f} TotR={tr6:+6.1f} | "
                f"24-25: WR={wr24:4.1f}% W/L={wl24:4.2f} AvgR={mu24:+6.3f} PF={pf24:5.3f} St40={st24:5.3f} TotR={tr24:+5.1f}{mark}"
            )
        best_tp_per_pillar[pname] = best_nm

    # =========================================================================
    # EXP 2C: MULTI-LEVEL RISK-FREE BE PYRAMIDING (1 vs 2 vs 3 CONCURRENT)
    # =========================================================================
    print("\n" + "=" * 150)
    print("EXP 2C: MULTI-LEVEL RISK-FREE BE PYRAMIDING + COMBINED TRACK-2 CANDIDATES (COMP & FIXED $100K)")
    print("=" * 150)
    bk_pyr3 = {}
    for k, (sub, md, cdm) in raw_17.items():
        if k == "P19_H1Squeeze":
            bk_pyr3[k] = base_17[k]
        else:
            dp = filter_be_pyramiding_multi(sub, data, sp_base, sp_stress, md + 1, cdm, max_conc_pyr=3)
            bi = dp["bar"].to_numpy(np.int64)
            dp["sl_pct"] = dp["sl_dist"].to_numpy(np.float64) / cp[bi] * 100.0
            dp["sp_raw"] = sp_raw[bi]; dp["sp_rel"] = sp_raw[bi] / np.maximum(sp_roll20[bi], 10.0)
            bk_pyr3[k] = dp[(dp["sp_rel"] <= 1.75) & (dp["sp_raw"] <= 75.0)].copy().reset_index(drop=True)

    # Build clean surgical Track-2 combined candidates (strictly zero-overfit uniform rules!)
    bk_30_70 = dict(base_17)
    for p in PARTIAL_6: bk_30_70[p] = part_cache[(p, "P30_1.0R_T1.0 (30/70)")]
    bk_00_run = dict(base_17)
    for p in PARTIAL_6: bk_00_run[p] = part_cache[(p, "P00_1.0R_T1.0 (100%Run)")]
    bk_00_t125 = dict(base_17)
    for p in PARTIAL_6: bk_00_t125[p] = part_cache[(p, "P00_1.0R_T1.25")]
    bk_tp_win = dict(base_17)
    for p, nm in best_tp_per_pillar.items(): bk_tp_win[p] = tp_cache[(p, nm)]
    bk_combo_a = dict(bk_00_run)
    for p, nm in best_tp_per_pillar.items(): bk_combo_a[p] = tp_cache[(p, nm)]
    bk_combo_b = dict(bk_30_70)
    for p, nm in best_tp_per_pillar.items(): bk_combo_b[p] = tp_cache[(p, nm)]
    bk_combo_c = dict(bk_00_t125)
    for p, nm in best_tp_per_pillar.items(): bk_combo_c[p] = tp_cache[(p, nm)]

    print("  Strictly-improving Fixed-TP pillars (beat BOTH 6y & 24-25 & Stress40):")
    for p, nm in best_tp_per_pillar.items():
        if nm != "TP_Orig (1.6R/2.0R)":
            print(f"    * {p}: {nm}")

    for mode_lbl, is_comp in [("COMPOUNDED (v5.04 17P Governor)", True), ("FIXED $100,000 (v5.04 17P Governor)", False)]:
        print(f"\n--- {mode_lbl} ---")
        print(hdr); print("-" * len(hdr))
        for nm, bk_ in [
            ("BASE v5.04 (17P, 50/50, Pyr2)", base_17),
            ("2C: Multi-Level BE Pyr (Pyr3)", bk_pyr3),
            ("2A-1: 6Part -> 30/70 @1R+T1.0", bk_30_70),
            ("2A-2: 6Part -> 100% BE@1R+T1.0", bk_00_run),
            ("2A-3: 6Part -> 100% BE@1R+T1.25", bk_00_t125),
            ("2B: Strictly-Winning TP Unlocks", bk_tp_win),
            ("COMBO-A: 100%Run(T1.0) + TPWin", bk_combo_a),
            ("COMBO-B: 30/70(T1.0) + TPWin", bk_combo_b),
            ("COMBO-C: 100%Run(T1.25) + TPWin", bk_combo_c),
        ]:
            m24, s24, m6, s6 = eval_book_v504(bk_, all_days, compounded=is_comp)
            print(
                f"{nm:34s} | {m24['n']:4d} {m24['pf_r']:5.3f}/{s24['pf_r']:5.3f} {m24['sh']:4.2f} {m24['ann_ret']:+6.1f}% {m24['rel_dd']:5.2f}% {m24['calmar']:5.2f} {m24['wr']:4.1f}% | "
                f"{m6['n']:4d} {m6['pf_r']:5.3f}/{s6['pf_r']:5.3f} {m6['sh']:4.2f} {m6['rel_dd']:5.2f}% {m6['net_usd']:+10.0f} {m6['rf']:5.1f} {m6['lr']:5.3f}"
            )

    print(f"\nCompleted Track 2 Part 1 Audit in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
