"""
TRIAD v2 (GOLD APEX v5.06 Core) — Frozen Phase 2 Proof-of-Edge & Phase 3 Family Simplification Suite.

Reproducibly runs every frozen test specified in:
  - ai-service/triad_v2/docs/PHASE2_PROOF_OF_EDGE_PLAN.md
  - ai-service/triad_v2/docs/PHASE3_FAMILY_SIMPLIFICATION_PLAN.md

Writes complete audited CSV evidence tables directly to:
  - ai-service/triad_v2/reports/

Strict zero-leakage discipline:
  - DEV Walk-Forward: 2020-01-01 -> 2025-12-31 (every year Y scored strictly by models trained <= Y-1)
  - Blind OOS 2026:   2026-01-01 -> 2026-12-29 (models & RP25 weights & calibration frozen <= 2025-12-31)
  - Phase 3 selections frozen strictly on DEV (2020-2025), then evaluated ONCE on blind 2026.
"""
from __future__ import annotations

import math
import os
import sys
import time
from pathlib import Path

# Locate d:\t research codebase and repo reports destination
RESEARCH_ROOT = Path(os.environ.get("TRIAD_V2_DATA_ROOT", r"d:\t"))
if str(RESEARCH_ROOT) not in sys.path:
    sys.path.insert(0, str(RESEARCH_ROOT))

SCRATCH_ROOT = Path(
    r"C:\Users\LENOVO\.gemini\antigravity\brain\c1db8814-31ed-40a8-ac9c-c3d9b58674fa\scratch"
)
if str(SCRATCH_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRATCH_ROOT))

REPORTS_DIR = Path(__file__).resolve().parents[1] / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)
BOOK_TRADES_PATH = SCRATCH_ROOT / "book_v11_trades.csv"

import numpy as np
import pandas as pd

from apex.config import BASE_COSTS
from apex.pillars.p2_global_macro import run_p2_global_macro
from apex.pillars.p3_xasset_bo_silver import run_p3a_inst_bo
from apex.pillars.p5_round50 import generate_p5_r50_candidates
from apex.pillars.p6_macd import run_p6_macd_arms
from apex.simulator import simulate_signal_df
from apex_v4.data_v4 import load_v4_data
from apex_v4.engines_v4 import build_v4_signal_df, generate_all_v4_raw_candidates
from apex_v4.features_v4 import extract_brain_v2_matrix
from apex_v4.ml_brain_v2 import walk_forward_dual_head
from apex_v5.costs_v5 import FXPRO_REAL_COSTS, FXPRO_STRESS_COSTS
from apex_v5.engines_v5 import build_v5_signal_df, generate_all_v5_raw_candidates
from apex_v5.engines_v5_batch2 import build_batch2_signal_df, generate_v5_batch2_candidates
from apex_v5.engines_v5_stage1 import build_stage1_signal_df, generate_stage1_gold_candidates
from apex_v5.features_v5 import build_v5_features
from apex_v5.ml_brain_v3 import extract_brain_v3_matrix, walk_forward_brain_v3
from scripts.audit_improvements_b_and_c import CACHE_DIR, S1_DIR
from scripts.audit_track1_engineering import calc_lr_corr, compute_causal_rp25, sl_taper_mult
from scripts.audit_track2_payoff import (
    OPT_EXITS,
    SMART_RELAX_KEYS,
    filter_be_pyramiding_multi,
    sim_general_exit_numba,
)
from scripts.lever_study_part1_gold import (
    CLEAN_16_KEYS,
    ENGINE_SPECS,
    _attach_stress_and_meta,
    apply_engine_gates,
)
from v6_research_sprint1 import get_v506_exit_spec

RULE_5 = {"P01_GlobalMacro", "P02_InstBO_L", "P06_Ext10d_Trail", "P17_Turtle20d", "P19_H1Squeeze"}

PILLAR_TO_FAMILY: dict[str, str] = {
    # F1: Level & Channel Breakouts
    "P05_StructLvl": "F1_BREAKOUT",
    "P06_Ext10d_Trail": "F1_BREAKOUT",
    "P16_Turtle5d_AI": "F1_BREAKOUT",
    "P17_Turtle20d": "F1_BREAKOUT",
    # F2: Psychological Round Magnets
    "P03_Round50_AI": "F2_MAGNET",
    "P10_Round100_AI": "F2_MAGNET",
    # F3: Asia / Session Liquidity
    "P07_AsiaSGE_AI": "F3_ASIA",
    "P11_NarrowAsia_AI": "F3_ASIA",
    # F4: Trend Pullback & Macro Flow
    "P01_GlobalMacro": "F4_FLOW",
    "P02_InstBO_L": "F4_FLOW",
    "P04_MACD_MetaAI": "F4_FLOW",
    "P08_DipH4_AI": "F4_FLOW",
    "P09_Swarm_AI": "F4_FLOW",
    "P15_VWAPRec_AI": "F4_FLOW",
    # F5: Volatility Expansion & Squeeze
    "P12_VolSpike_AI": "F5_VOL",
    "P14_H1Keltner_AI": "F5_VOL",
    "P19_H1Squeeze": "F5_VOL",
}

ALL_17 = sorted(PILLAR_TO_FAMILY.keys())


def pf_from_r(arr: np.ndarray) -> float:
    if len(arr) == 0:
        return 0.0
    gp = float(arr[arr > 0].sum())
    gl = float(-arr[arr < 0].sum())
    return gp / gl if gl > 1e-12 else (99.0 if gp > 0 else 0.0)


def tstat_from_r(arr: np.ndarray) -> float:
    if len(arr) < 2:
        return 0.0
    sd = float(arr.std(ddof=1))
    return float(arr.mean() / (sd / math.sqrt(len(arr)))) if sd > 1e-12 else 0.0


def simulate_three_costs(
    sub: pd.DataFrame,
    pname: str,
    data,
    op: np.ndarray,
    hp: np.ndarray,
    lp: np.ndarray,
    cp: np.ndarray,
    sp_027: np.ndarray,
    sp_real: np.ndarray,
    sp_040: np.ndarray,
    sp_raw: np.ndarray,
    sp_roll20: np.ndarray,
    max_d: int,
    cd_m: int,
    apply_spread_gate: bool = True,
) -> pd.DataFrame:
    """Simulate a pillar DataFrame identically at $0.27 fixed, FxPro Real 32pt, and $0.40 stress."""
    if len(sub) == 0:
        return sub.copy()
    bi = sub["bar"].to_numpy(np.int64)
    sd = sub["side"].to_numpy(np.int8)
    sld = sub["sl_dist"].to_numpy(np.float64)
    fe = sub["force_exit_s"].to_numpy(np.int64)
    mc_, pf_, tp1_, tr_ = get_v506_exit_spec(pname, sub)

    comm_oz = FXPRO_REAL_COSTS.commission_per_lot_rt / 100.0  # $0.07/oz
    # Cost 1: Exact $0.27/oz total RT (spread=$0.20 + comm=$0.07, slip=0.00) -> Yazan's 0.27 spec
    ei_27, xi_27, epx_27, rn_27, mfe_27 = sim_general_exit_numba(
        op, hp, lp, cp, sp_027, data.utc_s, data.force_flat_mask,
        bi, sd, sld, fe, mc_, pf_, tp1_, tr_, 0.0, comm_oz,
    )
    # Cost 2: FxPro Live Real (min 25pt spread + $0.07 comm + $0.04/side slip)
    ei_b, xi_b, epx_b, rn_b, mfe_b = sim_general_exit_numba(
        op, hp, lp, cp, sp_real, data.utc_s, data.force_flat_mask,
        bi, sd, sld, fe, mc_, pf_, tp1_, tr_, FXPRO_REAL_COSTS.slippage_per_side_usd, comm_oz,
    )
    # Cost 3: Severe Stress $0.40/oz floor (min 40pt spread + $0.07 comm + $0.08/side slip)
    _, _, _, rn_s, _ = sim_general_exit_numba(
        op, hp, lp, cp, sp_040, data.utc_s, data.force_flat_mask,
        bi, sd, sld, fe, mc_, pf_, tp1_, tr_, FXPRO_STRESS_COSTS.slippage_per_side_usd, comm_oz,
    )

    ok = (ei_b >= 0) & (xi_b >= 0) & np.isfinite(rn_b) & np.isfinite(rn_27)
    d = sub.loc[ok].copy().reset_index(drop=True)
    d["entry_idx"] = ei_b[ok]
    d["exit_idx"] = xi_b[ok]
    d["entry_utc_s"] = data.utc_s[ei_b[ok]]
    d["exit_utc_s"] = data.utc_s[xi_b[ok]]
    d["entry_px"] = epx_b[ok]
    d["r_027"] = rn_27[ok]
    d["r_net"] = rn_b[ok]
    d["r_040"] = np.where(np.isfinite(rn_s[ok]), rn_s[ok], rn_b[ok] - 0.05)
    d["r_stress"] = d["r_040"]
    d["mfe_r"] = mfe_b[ok]
    d["exit_mode_code"] = mc_
    d["exit_pfrac"] = pf_
    d["exit_tp1_r"] = tp1_
    d["exit_trail_r"] = tr_

    # Preserve r_027 across BE pyramiding filter
    d = filter_be_pyramiding_multi(d, data, sp_real, sp_040, max_d, cd_m, max_conc_pyr=2)
    bi2 = d["bar"].to_numpy(np.int64)
    d["sl_pct"] = d["sl_dist"].to_numpy(np.float64) / cp[bi2] * 100.0
    d["sp_raw"] = sp_raw[bi2]
    d["sp_rel"] = sp_raw[bi2] / np.maximum(sp_roll20[bi2], 10.0)
    if apply_spread_gate:
        d = d[(d["sp_rel"] <= 1.75) & (d["sp_raw"] <= 75.0)].copy().reset_index(drop=True)
    return d


def build_full_2020_2026_books(
    data, feats, op, hp, lp, cp, sp_raw, sp_roll20, sp_027, sp_real, sp_040
) -> tuple[dict[str, pd.DataFrame], dict[str, pd.DataFrame], dict[tuple[int, str], float]]:
    """Return (filtered_book_2020_2026, raw_unfiltered_book_2020_2026, causal_rp25_weights)."""
    spec_map = {s[0]: s for s in ENGINE_SPECS}
    pool_dev = {pq.stem: pd.read_parquet(pq) for pq in sorted(CACHE_DIR.glob("*.parquet"))}
    dev_s1_p19 = pd.read_parquet(S1_DIR / "SURV_S1_G3_H1Squeeze_EOD_RULE_VG+CH.parquet")

    # 1. Causal RP25 weights strictly from DEV <= 2025
    dev_counts: dict[str, pd.DataFrame] = {}
    for k in CLEAN_16_KEYS:
        _, orig_thr, orig_vg, orig_chop, _, _, _, is_eod, _ = spec_map[k]
        ev = OPT_EXITS.get(k)
        src_k = f"{k}__{ev}" if (ev and is_eod and f"{k}__{ev}" in pool_dev) else k
        eff_thr = max(0.15, orig_thr - 0.15) if (orig_thr > 0.0 and k in SMART_RELAX_KEYS) else orig_thr
        dev_counts[k] = apply_engine_gates(
            pool_dev[src_k], eff_thr, use_vg="vg28", use_chop=True, orig_vg=orig_vg, orig_chop=orig_chop
        )
    dev_counts["P19_H1Squeeze"] = dev_s1_p19
    wf_rp25 = compute_causal_rp25(dev_counts)
    # Freeze 2026 weights strictly from <= 2025 counts (zero 2026 peeking)
    for k in ALL_17:
        wf_rp25[(2026, k)] = wf_rp25.get((2025, k), 1.0)

    # 2. Build blind 2026 scored raw DataFrames (models trained strictly <= 2025-12-31)
    raw_v4 = generate_all_v4_raw_candidates(data, feats)
    raw_v5 = generate_all_v5_raw_candidates(data, feats)
    raw_b2 = generate_v5_batch2_candidates(data, feats)
    raw_s1 = generate_stage1_gold_candidates(data, feats)

    raw_2026: dict[str, pd.DataFrame] = {}

    def _only26(df: pd.DataFrame) -> pd.DataFrame:
        return df[df["year"] == 2026].copy().reset_index(drop=True)

    p1 = _attach_stress_and_meta(
        run_p2_global_macro(data, feats, costs=FXPRO_REAL_COSTS),
        run_p2_global_macro(data, feats, costs=FXPRO_STRESS_COSTS),
        feats,
    )
    p1["p_score"] = 1.0; p1["orig_thresh"] = 0.0
    raw_2026["P01_GlobalMacro"] = _only26(p1)

    p2 = _attach_stress_and_meta(
        run_p3a_inst_bo(data, feats, costs=FXPRO_REAL_COSTS),
        run_p3a_inst_bo(data, feats, costs=FXPRO_STRESS_COSTS),
        feats,
    )
    p2["p_score"] = 1.0; p2["orig_thresh"] = 0.0
    raw_2026["P02_InstBO_L"] = _only26(p2)

    p5_sig, p5_X22 = generate_p5_r50_candidates(data, feats)
    p5_sig = p5_sig.copy(); p5_sig["_rid"] = np.arange(len(p5_sig), dtype=np.int64)
    p5_tr = simulate_signal_df(data, p5_sig, costs=BASE_COSTS)
    X_p5 = p5_X22.iloc[p5_tr["_rid"].to_numpy()].reset_index(drop=True)
    wf_p5 = walk_forward_dual_head(
        X_p5, p5_tr["r_net"].to_numpy(), pd.to_datetime(p5_tr["ny_date"]).dt.year.to_numpy(np.int32),
        p5_tr["ny_day_id"].to_numpy(), p5_tr["side"].to_numpy(),
        test_years=[2026], half_life_years=0.0, max_depth=3, num_leaves=8, min_child_samples=150, n_estimators=200,
    )
    p5_df = _attach_stress_and_meta(
        simulate_signal_df(data, p5_sig, costs=FXPRO_REAL_COSTS),
        simulate_signal_df(data, p5_sig, costs=FXPRO_STRESS_COSTS),
        feats,
    )
    p5_df["p_score"] = p5_df["_rid"].map(pd.Series(wf_p5.pct_cls, index=p5_tr["_rid"].to_numpy()))
    p5_df["orig_thresh"] = 0.60
    raw_2026["P03_Round50_AI"] = _only26(p5_df[np.isfinite(p5_df["p_score"])])

    p6_tr = run_p6_macd_arms(data, feats, costs=BASE_COSTS)["vol_macro"]
    X_p6 = extract_brain_v2_matrix(
        data, feats, p6_tr["bar"].to_numpy(np.int64), p6_tr["side"].to_numpy(np.int8), p6_tr["sl_dist"].to_numpy(np.float64)
    )
    wf_p6 = walk_forward_dual_head(
        X_p6, p6_tr["r_net"].to_numpy(), pd.to_datetime(p6_tr["ny_date"]).dt.year.to_numpy(np.int32),
        p6_tr["ny_day_id"].to_numpy(), p6_tr["side"].to_numpy(),
        test_years=[2026], half_life_years=2.5, max_depth=3, num_leaves=6, min_child_samples=60, n_estimators=150, min_train_rows=180,
    )
    p6_df = _attach_stress_and_meta(
        run_p6_macd_arms(data, feats, costs=FXPRO_REAL_COSTS)["vol_macro"],
        run_p6_macd_arms(data, feats, costs=FXPRO_STRESS_COSTS)["vol_macro"],
        feats,
    )
    p6_map = dict(zip(zip(p6_tr["bar"].to_numpy(np.int64), p6_tr["side"].to_numpy(np.int8)), wf_p6.pct_reg))
    p6_df["p_score"] = [p6_map.get((int(b), int(s)), np.nan) for b, s in zip(p6_df["bar"], p6_df["side"])]
    p6_df["orig_thresh"] = 0.30
    raw_2026["P04_MACD_MetaAI"] = _only26(p6_df[np.isfinite(p6_df["p_score"])])

    def do_v4(key, ename, sl_h1, sl_df, train_ek, exec_ek, mcs, head, thr):
        bi, sd, fid = raw_v4[ename]
        sdf_t = build_v4_signal_df(data, feats, bi, sd, ename, sl_h1_mult=sl_h1, sl_datr_floor=sl_df, exit_kind=train_ek, fam_id=fid, costs=BASE_COSTS).copy()
        sdf_t["_rid"] = np.arange(len(sdf_t), dtype=np.int64)
        df_t = simulate_signal_df(data, sdf_t, costs=BASE_COSTS)

        sdf_e = build_v4_signal_df(data, feats, bi, sd, ename, sl_h1_mult=sl_h1, sl_datr_floor=sl_df, exit_kind=exec_ek, fam_id=fid, costs=FXPRO_REAL_COSTS).copy()
        sdf_e["_rid"] = np.arange(len(sdf_e), dtype=np.int64)
        df_e = _attach_stress_and_meta(
            simulate_signal_df(data, sdf_e, costs=FXPRO_REAL_COSTS),
            simulate_signal_df(data, sdf_e, costs=FXPRO_STRESS_COSTS),
            feats,
        )
        if head == "RULE":
            df_e["p_score"] = 1.0
        else:
            Xe = extract_brain_v2_matrix(data, feats, df_t["bar"].to_numpy(np.int64), df_t["side"].to_numpy(np.int8), df_t["sl_dist"].to_numpy(np.float64), df_t["fam_id"].to_numpy(np.int8))
            wf = walk_forward_dual_head(
                Xe, df_t["r_net"].to_numpy(), pd.to_datetime(df_t["ny_date"]).dt.year.to_numpy(np.int32),
                df_t["ny_day_id"].to_numpy(), df_t["side"].to_numpy(),
                test_years=[2026], half_life_years=2.5, max_depth=3, num_leaves=8, min_child_samples=mcs, n_estimators=200, min_train_rows=250,
            )
            sc = wf.pct_dual if head == "DUAL" else (wf.pct_reg if head == "REG" else wf.pct_cls)
            df_e["p_score"] = df_e["_rid"].map(pd.Series(sc, index=df_t["_rid"].to_numpy()))
        df_e["orig_thresh"] = thr
        raw_2026[key] = _only26(df_e[np.isfinite(df_e["p_score"])])

    do_v4("P05_StructLvl",    "R1_StructLevels_v2", 1.50, 0.35, "EOD",     "TP_20R", 150, "DUAL", 0.80)
    do_v4("P06_Ext10d_Trail", "R5_Extreme10d",      1.50, 0.40, "PART_1R", "PART_1R", 80, "RULE", 0.00)
    do_v4("P07_AsiaSGE_AI",   "N1_AsiaShanghai",    1.25, 0.35, "TP_16R",  "TP_16R",  80, "REG",  0.70)
    do_v4("P08_DipH4_AI",     "R4_DipH4_Comb",      1.25, 0.35, "EOD",     "TP_20R", 150, "DUAL", 0.80)
    do_v4("P09_Swarm_AI",     "R2_SwarmConsensus",  1.25, 0.35, "EOD",     "TP_20R", 150, "BIN",  0.80)

    def do_v5(key, raw_src, ename, sl_h1, train_ek, exec_ek, mcs, head, thr, use_44f, is_b2=False):
        bi, sd, fid = raw_src[ename]
        bfn = build_batch2_signal_df if is_b2 else build_v5_signal_df
        sdf_t = bfn(data, feats, bi, sd, ename, sl_h1_mult=sl_h1, sl_datr_floor=0.35, exit_kind=train_ek, fam_id=fid).copy()
        sdf_t["_rid"] = np.arange(len(sdf_t), dtype=np.int64)
        df_t = simulate_signal_df(data, sdf_t, costs=FXPRO_REAL_COSTS)

        sdf_e = bfn(data, feats, bi, sd, ename, sl_h1_mult=sl_h1, sl_datr_floor=0.35, exit_kind=exec_ek, fam_id=fid).copy()
        sdf_e["_rid"] = np.arange(len(sdf_e), dtype=np.int64)
        df_e = _attach_stress_and_meta(
            simulate_signal_df(data, sdf_e, costs=FXPRO_REAL_COSTS),
            simulate_signal_df(data, sdf_e, costs=FXPRO_STRESS_COSTS),
            feats,
        )
        if head == "RULE":
            df_e["p_score"] = 1.0
        else:
            efn = extract_brain_v3_matrix if use_44f else extract_brain_v2_matrix
            Xe = efn(data, feats, df_t["bar"].to_numpy(np.int64), df_t["side"].to_numpy(np.int8), df_t["sl_dist"].to_numpy(np.float64), df_t["fam_id"].to_numpy(np.int8))
            wf = walk_forward_brain_v3(
                Xe, df_t["r_net"].to_numpy(), pd.to_datetime(df_t["ny_date"]).dt.year.to_numpy(np.int32),
                df_t["ny_day_id"].to_numpy(), df_t["side"].to_numpy(),
                test_years=[2026], half_life_years=2.5, min_child_samples=mcs, n_estimators=180, min_train_rows=180,
            )
            sc = {"CONS": wf.pct_cons, "DUAL": wf.pct_dual, "BIN": wf.pct_bin_d3, "REG": wf.pct_reg_d3}[head]
            df_e["p_score"] = df_e["_rid"].map(pd.Series(sc, index=df_t["_rid"].to_numpy()))
        df_e["orig_thresh"] = thr
        raw_2026[key] = _only26(df_e[np.isfinite(df_e["p_score"])])

    do_v5("P10_Round100_AI",   raw_v5, "V5_E1_Round100Gamma", 1.25, "TP_20R",     "TP_20R",     50,  "CONS", 0.60, False, False)
    do_v5("P11_NarrowAsia_AI", raw_v5, "V5_B2_NarrowAsiaLon", 1.25, "EOD",        "PARTIAL_1R", 60,  "BIN",  0.75, True,  False)
    do_v5("P12_VolSpike_AI",   raw_v5, "V5_E2_VolSpikeBoth",  1.25, "TP_16R",     "TP_16R",    100,  "DUAL", 0.75, True,  False)
    do_v5("P14_H1Keltner_AI",  raw_b2, "V5_F4_H1_Keltner",    1.50, "EOD",        "EOD",        80,  "BIN",  0.65, True,  True)
    do_v5("P15_VWAPRec_AI",    raw_b2, "V5_F5_VWAP_Reclaim",  1.25, "EOD",        "PARTIAL_1R",110,  "CONS", 0.70, True,  True)
    do_v5("P16_Turtle5d_AI",   raw_b2, "V5_F6a_Turtle5d_BO",  1.50, "PARTIAL_1R", "PARTIAL_1R", 50,  "REG",  0.65, True,  True)
    do_v5("P17_Turtle20d",     raw_b2, "V5_F6b_Turtle20d_BO", 1.50, "PARTIAL_1R", "PARTIAL_1R", 50,  "RULE", 0.00, True,  True)

    bi19, sd19, fid19 = raw_s1["S1_G3_H1Squeeze"]
    sdf19 = build_stage1_signal_df(data, feats, bi19, sd19, "S1_G3_H1Squeeze", sl_h1_mult=1.50, sl_datr_floor=0.35, exit_kind="EOD", fam_id=fid19)
    df19 = _attach_stress_and_meta(
        simulate_signal_df(data, sdf19, costs=FXPRO_REAL_COSTS),
        simulate_signal_df(data, sdf19, costs=FXPRO_STRESS_COSTS),
        feats,
    )
    df19["p_score"] = 1.0; df19["orig_thresh"] = 0.0
    raw_2026["P19_H1Squeeze"] = _only26(df19)

    # 3. Combine DEV (2020..2025) + Blind 2026 and simulate BOTH Filtered (TRIAD v2) AND Raw (No AI)
    filtered_book: dict[str, pd.DataFrame] = {}
    unfiltered_book: dict[str, pd.DataFrame] = {}

    for pname in ALL_17:
        if pname == "P19_H1Squeeze":
            dev_raw = dev_s1_p19[(dev_s1_p19["year"] >= 2020) & (dev_s1_p19["year"] <= 2025)].copy()
            if "p_score" not in dev_raw.columns:
                dev_raw["p_score"] = 1.0
            if "orig_thresh" not in dev_raw.columns:
                dev_raw["orig_thresh"] = 0.0
            r26_gated = apply_engine_gates(
                raw_2026[pname], 0.0, use_vg="vg28", use_chop=True, orig_vg=True, orig_chop=True
            )
            comb_f = pd.concat([dev_raw, r26_gated], ignore_index=True)
            sim_f = simulate_three_costs(
                comb_f, pname, data, op, hp, lp, cp, sp_027, sp_real, sp_040, sp_raw, sp_roll20, 4, 15
            )
            filtered_book[pname] = sim_f
            unfiltered_book[pname] = sim_f
            continue

        _, orig_thr, orig_vg, orig_chop, mc, mpd, cd, is_eod, _ = spec_map[pname]
        ev = OPT_EXITS.get(pname)
        src_k = f"{pname}__{ev}" if (ev and is_eod and f"{pname}__{ev}" in pool_dev) else pname
        dev_src = pool_dev[src_k]
        dev_src = dev_src[(dev_src["year"] >= 2020) & (dev_src["year"] <= 2025)].copy()
        dev_src["orig_thresh"] = orig_thr
        r26_src = raw_2026[pname].copy()
        r26_src["orig_thresh"] = orig_thr

        eff_thr = max(0.15, orig_thr - 0.15) if (orig_thr > 0.0 and pname in SMART_RELAX_KEYS) else orig_thr
        max_d, cd_m = mpd + 3, min(cd, 15)

        # AI-Filtered TRIAD v2
        dev_f = apply_engine_gates(dev_src, eff_thr, use_vg="vg28", use_chop=True, orig_vg=orig_vg, orig_chop=orig_chop)
        r26_f = apply_engine_gates(r26_src, eff_thr, use_vg="vg28", use_chop=True, orig_vg=orig_vg, orig_chop=orig_chop)
        comb_f = pd.concat([dev_f, r26_f], ignore_index=True)
        filtered_book[pname] = simulate_three_costs(
            comb_f, pname, data, op, hp, lp, cp, sp_027, sp_real, sp_040, sp_raw, sp_roll20, max_d, cd_m
        )

        # Raw Rule WITHOUT AI Filter (threshold=0.0, keeping identical VG28/CHOP/spread/exit rules!)
        if pname in RULE_5:
            unfiltered_book[pname] = filtered_book[pname]
        else:
            dev_u = apply_engine_gates(dev_src, 0.0, use_vg="vg28", use_chop=True, orig_vg=orig_vg, orig_chop=orig_chop)
            r26_u = apply_engine_gates(r26_src, 0.0, use_vg="vg28", use_chop=True, orig_vg=orig_vg, orig_chop=orig_chop)
            comb_u = pd.concat([dev_u, r26_u], ignore_index=True)
            unfiltered_book[pname] = simulate_three_costs(
                comb_u, pname, data, op, hp, lp, cp, sp_027, sp_real, sp_040, sp_raw, sp_roll20, max_d, cd_m
            )

    return filtered_book, unfiltered_book, wf_rp25


def run_governor(
    book: dict[str, pd.DataFrame],
    all_days: pd.DatetimeIndex,
    wf_rp25: dict[tuple[int, str], float],
    start_date: str,
    end_date: str,
    *,
    r_col: str = "r_net",
    include_pillars: set[str] | None = None,
    family_max_conc: int = 0,       # 0 = off, 1 = max 1 same-side open/family, 2 = max 2
    family_2nd_mult: float = 1.0,   # multiplier for 2nd same-side open slot in same family
    family_weights: dict[str, float] | None = None,
    init_bal: float = 100_000.0,
    risk_pct: float = 0.0045,
    max_dir_pct: float = 0.045,
    daily_loss_cap: float = 0.030,
) -> dict:
    """Governed TRIAD v2 portfolio simulation supporting Phase-2 and Phase-3 family risk controls."""
    days = all_days[(all_days >= start_date) & (all_days <= end_date)]
    active_set = include_pillars if include_pillars is not None else set(book.keys())
    parts = []
    for pname, df in book.items():
        if pname not in active_set or df is None or len(df) == 0:
            continue
        td = pd.to_datetime(df["ny_date"])
        sub = df[(td >= start_date) & (td <= end_date)].copy()
        if len(sub) == 0:
            continue
        sub["pillar"] = pname
        sub["family"] = PILLAR_TO_FAMILY[pname]
        orig_thr = float(sub["orig_thresh"].iloc[0]) if "orig_thresh" in sub.columns else 0.0
        p_arr = sub["p_score"].to_numpy(np.float64)
        cm = np.ones(len(sub), dtype=np.float64)
        if orig_thr > 0.0:
            span = max(1.0 - orig_thr, 1e-6)
            rel = (p_arr - orig_thr) / span
            cm = np.where(
                p_arr < orig_thr - 1e-9, 0.60,
                np.where(rel >= 0.6667, 1.30, np.where(rel >= 0.3333, 1.00, 0.70)),
            )
        yrs = sub["year"].to_numpy(np.int32)
        if family_weights is not None:
            pw = np.full(len(sub), float(family_weights.get(PILLAR_TO_FAMILY[pname], 1.0)), dtype=np.float64)
        else:
            pw = np.array([wf_rp25.get((int(y), pname), 1.0) for y in yrs], dtype=np.float64)
        sub["conv_mult"] = cm * pw
        parts.append(sub)

    if not parts:
        return {"n": 0, "wr": 0.0, "pf": 0.0, "sr": 0.0, "dd": 0.0, "calmar": 0.0, "wmo": 0.0, "end_eq": init_bal, "tot_ret_pct": 0.0, "daily_ret": pd.Series(dtype=float), "daily_r_norm": pd.Series(dtype=float), "tot_r": 0.0}

    all_c = pd.concat(parts, ignore_index=True).sort_values(["entry_utc_s", "pillar"]).reset_index(drop=True)
    eutc = all_c["entry_utc_s"].to_numpy(np.int64)
    xutc = all_c["exit_utc_s"].to_numpy(np.int64)
    sides = all_c["side"].to_numpy(np.int8)
    rnets = all_c[r_col].to_numpy(np.float64)
    sl_pcts = all_c["sl_pct"].to_numpy(np.float64)
    cmults = all_c["conv_mult"].to_numpy(np.float64)
    ndays = pd.to_datetime(all_c["ny_date"]).to_numpy()
    fams = all_c["family"].to_numpy()

    open_pos = []  # (en_s, ex_s, sd, rf, pf, pu, dy, fam)
    recent = []
    bal = init_bal
    day_bal_hist = [init_bal]
    throttled = False
    day_eq = init_bal
    cur_d = None
    day_real_pct = 0.0
    day_cnt = 0
    tr_pnls = []
    tr_r_weighted = []
    day_pnl_map: dict[pd.Timestamp, float] = {}
    day_r_map: dict[pd.Timestamp, float] = {}

    def settle(now_s: int):
        nonlocal open_pos, bal, day_real_pct
        st = []
        for p in open_pos:
            if p[1] <= now_s:
                bal += p[5]
                day_pnl_map[p[6]] = day_pnl_map.get(p[6], 0.0) + p[5]
                day_r_map[p[6]] = day_r_map.get(p[6], 0.0) + (p[4] / risk_pct)
                if cur_d is not None and p[6] == cur_d:
                    day_real_pct += p[4]
            else:
                st.append(p)
        open_pos = st

    for i in range(len(all_c)):
        t = int(eutc[i]); ext = int(xutc[i]); sd = int(sides[i]); rv = float(rnets[i])
        dy = pd.Timestamp(ndays[i]); fm = str(fams[i])
        settle(t)
        if cur_d is None or dy != cur_d:
            for p in open_pos:
                bal += p[5]
                day_pnl_map[p[6]] = day_pnl_map.get(p[6], 0.0) + p[5]
                day_r_map[p[6]] = day_r_map.get(p[6], 0.0) + (p[4] / risk_pct)
            open_pos = []
            cur_d = dy
            day_bal_hist.append(bal)
            pk = max(day_bal_hist[-60:])
            dd_c = (pk - bal) / max(pk, 1.0)
            if dd_c >= 0.05:
                throttled = True
            elif throttled and dd_c <= 0.025:
                throttled = False
            day_eq = bal
            day_real_pct = 0.0
            day_cnt = 0

        if day_real_pct <= -daily_loss_cap or day_cnt >= 25:
            continue
        sl_m = sl_taper_mult(float(sl_pcts[i]), "soft_095_160_65")
        if sl_m <= 0.0:
            continue

        # Phase 3 Family-Level Concurrency & Overlap Guard
        fam_mult = 1.0
        if family_max_conc > 0:
            fam_open = sum(1 for p in open_pos if p[7] == fm and p[2] == sd)
            if fam_open >= family_max_conc:
                continue
            if fam_open == 1:
                fam_mult = family_2nd_mult

        recent = [(et, es) for (et, es) in recent if (t - et) <= 900]
        n_cl = sum(1 for (et, es) in recent if es == sd)
        wt = float(cmults[i]) * sl_m * fam_mult * (0.70 if throttled else 1.0)
        if n_cl == 1: wt *= 0.80
        elif n_cl == 2: wt *= 0.55
        elif n_cl == 3: wt *= 0.35
        elif n_cl >= 4: continue

        rf = risk_pct * wt
        if abs(sum(p[2] * p[3] for p in open_pos) + sd * rf) > max_dir_pct + 1e-9:
            continue
        pf_ = rf * rv
        pu_ = day_eq * pf_
        open_pos.append((t, ext, sd, rf, pf_, pu_, dy, fm))
        recent.append((t, sd))
        day_cnt += 1
        tr_pnls.append(pu_)
        tr_r_weighted.append(pf_ / risk_pct)
    settle(10**18)

    eq = init_bal; pk = init_bal; max_dd = 0.0
    d_rets = []; d_rs = []; eq_c = []
    mo_pnls: dict[tuple[int, int], float] = {}
    for d in days:
        pnl_d = day_pnl_map.get(d, 0.0)
        d_rets.append(pnl_d / max(eq, 1.0))
        d_rs.append(day_r_map.get(d, 0.0))
        eq += pnl_d; eq_c.append(eq)
        if eq > pk: pk = eq
        dd = (pk - eq) / max(pk, 1.0)
        if dd > max_dd: max_dd = dd
        mk = (d.year, d.month)
        mo_pnls[mk] = mo_pnls.get(mk, 0.0) + pnl_d

    dr = np.array(d_rets, dtype=np.float64)
    sr = float((dr.mean() / dr.std(ddof=1)) * math.sqrt(252.0)) if len(dr) > 5 and dr.std(ddof=1) > 1e-12 else 0.0
    dn = dr[dr < 0]
    dsd = math.sqrt(float(np.mean(dn ** 2))) if len(dn) > 0 else 0.0
    sortino = float((dr.mean() / dsd) * math.sqrt(252.0)) if dsd > 1e-12 else 0.0
    yrs = max(len(days) / 252.0, 0.25)
    cagr = ((max(eq, 1.0) / init_bal) ** (1.0 / yrs) - 1.0) * 100.0
    calmar = cagr / max(max_dd * 100.0, 0.01)
    pnls = np.array(tr_pnls, dtype=np.float64)
    r_w = np.array(tr_r_weighted, dtype=np.float64)
    pf = pf_from_r(r_w)
    wr = float((r_w > 0).mean() * 100.0) if len(r_w) else 0.0
    wmo = float(sum(1 for v in mo_pnls.values() if v > 0) / max(len(mo_pnls), 1) * 100.0)
    return {
        "n": len(pnls),
        "wr": round(wr, 2),
        "pf": round(pf, 3),
        "sr": round(sr, 3),
        "sortino": round(sortino, 3),
        "dd": round(max_dd * 100.0, 2),
        "cagr": round(cagr, 2),
        "calmar": round(calmar, 2),
        "wmo": round(wmo, 1),
        "lr": round(calc_lr_corr(np.array(eq_c, dtype=np.float64)), 4),
        "end_eq": round(eq, 2),
        "tot_ret_pct": round((eq / init_bal - 1.0) * 100.0, 2),
        "tot_r": round(float(r_w.sum()), 2) if len(r_w) else 0.0,
        "daily_ret": pd.Series(d_rets, index=days),
        "daily_r_norm": pd.Series(d_rs, index=days),
    }


def eval_daily_series(dr: pd.Series, label: str) -> dict:
    """Standardized fixed-notional & compounded stats on an aligned daily return series."""
    arr = dr.to_numpy(np.float64)
    n = len(arr)
    yrs = max(n / 252.0, 1e-6)
    mu = float(arr.mean()); sd = float(arr.std(ddof=1)) if n > 1 else 0.0
    sr = (mu / sd) * math.sqrt(252.0) if sd > 1e-12 else 0.0
    dn = arr[arr < 0]
    dsd = math.sqrt(float(np.mean(dn ** 2))) if len(dn) > 0 else 0.0
    so = (mu / dsd) * math.sqrt(252.0) if dsd > 1e-12 else 0.0

    cum = np.cumsum(arr)
    pk = np.maximum.accumulate(np.maximum(0.0, cum))
    mdd = float((pk - cum).max()) * 100.0
    tot = float(cum[-1] * 100.0)
    ann = tot / yrs
    cal = ann / mdd if mdd > 1e-9 else 0.0
    gp = float(arr[arr > 0].sum()); gl = float(-arr[arr < 0].sum())
    day_pf = gp / gl if gl > 1e-12 else 99.0

    # Without Top-10 best days
    if n > 10:
        top10_idx = np.argsort(arr)[-10:]
        mask = np.ones(n, dtype=bool); mask[top10_idx] = False
        arr_no10 = arr[mask]
        tot_no10 = float(arr_no10.sum() * 100.0)
        gp10 = float(arr_no10[arr_no10 > 0].sum()); gl10 = float(-arr_no10[arr_no10 < 0].sum())
        pf_no10 = gp10 / gl10 if gl10 > 1e-12 else 99.0
        top10_share = (float(arr[top10_idx].sum()) / max(float(arr.sum()), 1e-9)) * 100.0 if arr.sum() > 0 else 999.0
    else:
        tot_no10, pf_no10, top10_share = tot, day_pf, 0.0

    mo = dr.resample("ME").sum()
    mo_a = mo[mo != 0]
    wmo = float((mo_a > 0).mean() * 100.0) if len(mo_a) else 0.0
    return {
        "System": label,
        "Days": n,
        "TotRet%": round(tot, 2),
        "AnnRet%": round(ann, 2),
        "AnnVol%": round(sd * math.sqrt(252.0) * 100.0, 2),
        "Sharpe": round(sr, 3),
        "Sortino": round(so, 3),
        "MaxDD%": round(mdd, 2),
        "Calmar": round(cal, 2),
        "DayPF": round(day_pf, 3),
        "WinMo%": round(wmo, 1),
        "NoTop10_TotRet%": round(tot_no10, 2),
        "NoTop10_DayPF": round(pf_no10, 3),
        "Top10_Share%": round(top10_share, 1),
    }


def run_matched_hour_random_baseline(
    book: dict[str, pd.DataFrame],
    data,
    op: np.ndarray,
    hp: np.ndarray,
    lp: np.ndarray,
    cp: np.ndarray,
    sp_027: np.ndarray,
    sp_040: np.ndarray,
    year_lo: int,
    year_hi: int,
    n_seeds: int = 200,
) -> pd.DataFrame:
    """Test 2C: 200-seed matched-hour random entry baseline per pillar and pooled portfolio."""
    rng = np.random.default_rng(20261229)
    yrs_bar = pd.to_datetime(data.ny_date).year.to_numpy(np.int32)
    utc_hr = ((data.utc_s // 3600) % 24).astype(np.int32)
    in_win = (yrs_bar >= year_lo) & (yrs_bar <= year_hi) & (~data.force_flat_mask)
    # Pre-index valid bars by UTC hour
    bars_by_hr: dict[int, np.ndarray] = {}
    for h in range(24):
        bars_by_hr[h] = np.flatnonzero(in_win & (utc_hr == h))

    comm_oz = FXPRO_REAL_COSTS.commission_per_lot_rt / 100.0
    rows = []
    pooled_obs_27 = []
    pooled_obs_40 = []
    pooled_rand_27 = np.zeros(n_seeds, dtype=np.float64)
    pooled_rand_40 = np.zeros(n_seeds, dtype=np.float64)
    pooled_n = 0

    for pname in ALL_17:
        df = book[pname]
        sub = df[(df["year"] >= year_lo) & (df["year"] <= year_hi)].reset_index(drop=True)
        n = len(sub)
        if n == 0:
            continue
        obs_27 = sub["r_027"].to_numpy(np.float64)
        obs_40 = sub["r_040"].to_numpy(np.float64)
        pooled_obs_27.append(obs_27)
        pooled_obs_40.append(obs_40)
        pooled_n += n

        hrs = ((sub["entry_utc_s"].to_numpy(np.int64) // 3600) % 24).astype(np.int32)
        sides = sub["side"].to_numpy(np.int8)
        slds = sub["sl_dist"].to_numpy(np.float64)
        mc_ = int(sub["exit_mode_code"].iloc[0])
        pf_ = float(sub["exit_pfrac"].iloc[0])
        tp1_ = float(sub["exit_tp1_r"].iloc[0])
        tr_ = float(sub["exit_trail_r"].iloc[0])

        # Vectorize all n_seeds * n draws into one fast Numba call per pillar!
        total_draws = n_seeds * n
        r_bars = np.empty(total_draws, dtype=np.int64)
        r_sides = np.tile(sides, n_seeds)
        r_slds = np.tile(slds, n_seeds)
        r_fe = np.zeros(total_draws, dtype=np.int64)
        for h_val in np.unique(hrs):
            pos = np.flatnonzero(hrs == h_val)
            pool_h = bars_by_hr[int(h_val)]
            if len(pool_h) == 0:
                pool_h = np.flatnonzero(in_win)
            sampled = rng.choice(pool_h, size=(n_seeds, len(pos)), replace=True)
            for s_i in range(n_seeds):
                r_bars[s_i * n + pos] = sampled[s_i]

        _, _, _, rn27, _ = sim_general_exit_numba(
            op, hp, lp, cp, sp_027, data.utc_s, data.force_flat_mask,
            r_bars, r_sides, r_slds, r_fe, mc_, pf_, tp1_, tr_, 0.0, comm_oz,
        )
        _, _, _, rn40, _ = sim_general_exit_numba(
            op, hp, lp, cp, sp_040, data.utc_s, data.force_flat_mask,
            r_bars, r_sides, r_slds, r_fe, mc_, pf_, tp1_, tr_, FXPRO_STRESS_COSTS.slippage_per_side_usd, comm_oz,
        )
        m27 = np.nan_to_num(rn27.reshape(n_seeds, n), nan=0.0)
        m40 = np.nan_to_num(rn40.reshape(n_seeds, n), nan=0.0)
        seed_means_27 = m27.mean(axis=1)
        seed_means_40 = m40.mean(axis=1)
        pooled_rand_27 += m27.sum(axis=1)
        pooled_rand_40 += m40.sum(axis=1)

        obs_m27 = float(obs_27.mean()); obs_m40 = float(obs_40.mean())
        p27 = float((np.sum(seed_means_27 >= obs_m27) + 1) / (n_seeds + 1))
        p40 = float((np.sum(seed_means_40 >= obs_m40) + 1) / (n_seeds + 1))
        rows.append({
            "window": f"{year_lo}-{year_hi}",
            "pillar": pname,
            "type": "RULE" if pname in RULE_5 else "AI",
            "n": n,
            "obs_avg_r_027": round(obs_m27, 4),
            "rand_mean_027": round(float(seed_means_27.mean()), 4),
            "rand_p95_027": round(float(np.percentile(seed_means_27, 95)), 4),
            "excess_027": round(obs_m27 - float(seed_means_27.mean()), 4),
            "p_val_027": round(p27, 4),
            "obs_avg_r_040": round(obs_m40, 4),
            "rand_mean_040": round(float(seed_means_40.mean()), 4),
            "rand_p95_040": round(float(np.percentile(seed_means_40, 95)), 4),
            "excess_040": round(obs_m40 - float(seed_means_40.mean()), 4),
            "p_val_040": round(p40, 4),
        })

    # Pooled portfolio row
    p_obs_27 = np.concatenate(pooled_obs_27)
    p_obs_40 = np.concatenate(pooled_obs_40)
    p_rm27 = pooled_rand_27 / max(pooled_n, 1)
    p_rm40 = pooled_rand_40 / max(pooled_n, 1)
    rows.append({
        "window": f"{year_lo}-{year_hi}",
        "pillar": "POOLED_17P",
        "type": "ALL",
        "n": pooled_n,
        "obs_avg_r_027": round(float(p_obs_27.mean()), 4),
        "rand_mean_027": round(float(p_rm27.mean()), 4),
        "rand_p95_027": round(float(np.percentile(p_rm27, 95)), 4),
        "excess_027": round(float(p_obs_27.mean() - p_rm27.mean()), 4),
        "p_val_027": round(float((np.sum(p_rm27 >= p_obs_27.mean()) + 1) / (n_seeds + 1)), 4),
        "obs_avg_r_040": round(float(p_obs_40.mean()), 4),
        "rand_mean_040": round(float(p_rm40.mean()), 4),
        "rand_p95_040": round(float(np.percentile(p_rm40, 95)), 4),
        "excess_040": round(float(p_obs_40.mean() - p_rm40.mean()), 4),
        "p_val_040": round(float((np.sum(p_rm40 >= p_obs_40.mean()) + 1) / (n_seeds + 1)), 4),
    })
    return pd.DataFrame(rows)


def main() -> None:
    t0 = time.time()
    print("=" * 120)
    print("  TRIAD v2 (GOLD APEX v5.06 Core) — PHASE 2 PROOF-OF-EDGE + PHASE 3 FAMILY SIMPLIFICATION SUITE")
    print("=" * 120)

    data = load_v4_data(end_date=None)
    feats = build_v5_features(data)
    all_days = pd.DatetimeIndex(sorted(pd.to_datetime(pd.unique(data.ny_date))))
    op = data.df["open"].to_numpy(np.float64)
    hp = data.df["high"].to_numpy(np.float64)
    lp = data.df["low"].to_numpy(np.float64)
    cp = data.df["close"].to_numpy(np.float64)
    sp_raw = feats["spread_pts"]
    sp_roll20 = pd.Series(sp_raw).shift(1).rolling(28800, min_periods=1440).mean().bfill().to_numpy(np.float64)
    sp_027 = np.full(len(cp), 0.20, dtype=np.float64)  # + $0.07 comm = EXACT $0.27/oz RT
    sp_real = np.maximum(sp_raw * 0.01 * FXPRO_REAL_COSTS.spread_multiplier, FXPRO_REAL_COSTS.min_spread_pts * 0.01)
    sp_040 = np.maximum(sp_raw * 0.01 * FXPRO_STRESS_COSTS.spread_multiplier, FXPRO_STRESS_COSTS.min_spread_pts * 0.01)

    print("[1/6] Building strictly causal 2020-2025 WF + blind 2026 books (Filtered & Raw No-AI)...")
    book_f, book_u, wf_rp25 = build_full_2020_2026_books(
        data, feats, op, hp, lp, cp, sp_raw, sp_roll20, sp_027, sp_real, sp_040
    )

    # =============================================================================================
    # TEST 2A & 2B: PER-PILLAR & PORTFOLIO AT $0.27, REAL32, $0.40 + WITHOUT TOP-10 BEST DAYS
    # =============================================================================================
    print("\n[2/6] Running Test 2A (Per-Pillar & Portfolio @ $0.27 / Real32 / $0.40) & Test 2B (No Top-10 Days)...")
    p_rows = []
    for win_lbl, y0, y1 in [("DEV_2020_2025", 2020, 2025), ("OOS_2026", 2026, 2026)]:
        for pname in ALL_17:
            d = book_f[pname]
            sub = d[(d["year"] >= y0) & (d["year"] <= y1)]
            n = len(sub)
            r27 = sub["r_027"].to_numpy(np.float64) if n else np.array([])
            r32 = sub["r_net"].to_numpy(np.float64) if n else np.array([])
            r40 = sub["r_040"].to_numpy(np.float64) if n else np.array([])
            p_rows.append({
                "window": win_lbl, "pillar": pname, "family": PILLAR_TO_FAMILY[pname],
                "type": "RULE" if pname in RULE_5 else "AI", "n": n,
                "wr_027": round(float((r27 > 0).mean() * 100.0), 1) if n else 0.0,
                "avg_r_027": round(float(r27.mean()), 4) if n else 0.0,
                "tot_r_027": round(float(r27.sum()), 2) if n else 0.0,
                "pf_027": round(pf_from_r(r27), 3),
                "pf_real32": round(pf_from_r(r32), 3),
                "avg_r_040": round(float(r40.mean()), 4) if n else 0.0,
                "tot_r_040": round(float(r40.sum()), 2) if n else 0.0,
                "pf_040": round(pf_from_r(r40), 3),
                "tstat_027": round(tstat_from_r(r27), 2),
                "tstat_040": round(tstat_from_r(r40), 2),
            })
    df_p2a = pd.DataFrame(p_rows)
    df_p2a.to_csv(REPORTS_DIR / "phase2_per_pillar_costs.csv", index=False)

    port_rows = []
    no10_rows = []
    gov_cache: dict[tuple[str, str], dict] = {}
    for win_lbl, d0, d1 in [("DEV_2020_2025", "2020-01-01", "2025-12-31"), ("OOS_2026", "2026-01-01", "2026-12-29")]:
        for cost_lbl, r_col in [("COST_027", "r_027"), ("FXPRO_REAL32", "r_net"), ("STRESS_040", "r_040")]:
            g = run_governor(book_f, all_days, wf_rp25, d0, d1, r_col=r_col)
            gov_cache[(win_lbl, cost_lbl)] = g
            port_rows.append({
                "window": win_lbl, "cost": cost_lbl, "trades": g["n"], "wr_pct": g["wr"],
                "pf": g["pf"], "sharpe": g["sr"], "sortino": g["sortino"], "max_dd_pct": g["dd"],
                "cagr_pct": g["cagr"], "calmar": g["calmar"], "win_mo_pct": g["wmo"],
                "lr_corr": g["lr"], "tot_r": g["tot_r"], "tot_ret_pct": g["tot_ret_pct"], "end_eq": g["end_eq"],
            })
            # Test 2B: Without Top-10 best days
            dr = g["daily_ret"]
            ev_all = eval_daily_series(dr, f"{win_lbl}_{cost_lbl}")
            no10_rows.append({
                "window": win_lbl, "cost": cost_lbl, "days": ev_all["Days"],
                "all_days_ret_pct": ev_all["TotRet%"], "all_days_day_pf": ev_all["DayPF"],
                "no_top10_ret_pct": ev_all["NoTop10_TotRet%"], "no_top10_day_pf": ev_all["NoTop10_DayPF"],
                "top10_share_pct": ev_all["Top10_Share%"],
                "pass_no_top10": bool(ev_all["NoTop10_TotRet%"] > 0 and ev_all["NoTop10_DayPF"] > 1.05),
            })
    df_port = pd.DataFrame(port_rows)
    df_no10 = pd.DataFrame(no10_rows)
    df_port.to_csv(REPORTS_DIR / "phase2_portfolio_summary.csv", index=False)
    df_no10.to_csv(REPORTS_DIR / "phase2_no_top10_days.csv", index=False)
    print("\n--- TEST 2A: TRIAD v2 GOVERNED PORTFOLIO ($0.27 / Real32 / $0.40) ---")
    print(df_port.to_string(index=False))
    print("\n--- TEST 2B: WITHOUT TOP-10 BEST DAYS ---")
    print(df_no10.to_string(index=False))

    # =============================================================================================
    # TEST 2C: 200-SEED MATCHED-HOUR RANDOM ENTRY BASELINE
    # =============================================================================================
    print("\n[3/6] Running Test 2C (200-seed Matched-Hour Random Entry Baseline on 2020-2025 & 2026)...")
    df_rand_dev = run_matched_hour_random_baseline(book_f, data, op, hp, lp, cp, sp_027, sp_040, 2020, 2025, n_seeds=200)
    df_rand_26 = run_matched_hour_random_baseline(book_f, data, op, hp, lp, cp, sp_027, sp_040, 2026, 2026, n_seeds=200)
    df_rand = pd.concat([df_rand_dev, df_rand_26], ignore_index=True)
    df_rand.to_csv(REPORTS_DIR / "phase2_random_baseline.csv", index=False)
    print("\n--- TEST 2C: POOLED & SUMMARY vs 200-SEED RANDOM ENTRY ---")
    print(df_rand[df_rand["pillar"] == "POOLED_17P"].to_string(index=False))

    # =============================================================================================
    # TEST 2D: AI FILTER ABLATION (SAME RULE WITH LIGHTGBM vs WITHOUT LIGHTGBM)
    # =============================================================================================
    print("\n[4/6] Running Test 2D (AI Filter Ablation: 12 AI Pillars With vs Without LightGBM)...")
    ai_12 = [p for p in ALL_17 if p not in RULE_5]
    ab_rows = []
    for win_lbl, y0, y1 in [("DEV_2020_2025", 2020, 2025), ("OOS_2026", 2026, 2026)]:
        pool_ai_27, pool_raw_27, pool_ai_40, pool_raw_40 = [], [], [], []
        for pname in ai_12:
            df_a = book_f[pname]; df_a = df_a[(df_a["year"] >= y0) & (df_a["year"] <= y1)]
            df_r = book_u[pname]; df_r = df_r[(df_r["year"] >= y0) & (df_r["year"] <= y1)]
            ra27 = df_a["r_027"].to_numpy(np.float64); rr27 = df_r["r_027"].to_numpy(np.float64)
            ra40 = df_a["r_040"].to_numpy(np.float64); rr40 = df_r["r_040"].to_numpy(np.float64)
            if len(ra27): pool_ai_27.append(ra27); pool_ai_40.append(ra40)
            if len(rr27): pool_raw_27.append(rr27); pool_raw_40.append(rr40)
            ab_rows.append({
                "window": win_lbl, "pillar": pname,
                "n_raw": len(rr27), "n_ai": len(ra27),
                "keep_pct": round(len(ra27) / max(len(rr27), 1) * 100.0, 1),
                "raw_avg_r_027": round(float(rr27.mean()), 4) if len(rr27) else 0.0,
                "ai_avg_r_027": round(float(ra27.mean()), 4) if len(ra27) else 0.0,
                "delta_r_027": round(float(ra27.mean() - rr27.mean()), 4) if (len(ra27) and len(rr27)) else 0.0,
                "raw_pf_027": round(pf_from_r(rr27), 3), "ai_pf_027": round(pf_from_r(ra27), 3),
                "raw_pf_040": round(pf_from_r(rr40), 3), "ai_pf_040": round(pf_from_r(ra40), 3),
            })
        pa27 = np.concatenate(pool_ai_27); pr27 = np.concatenate(pool_raw_27)
        pa40 = np.concatenate(pool_ai_40); pr40 = np.concatenate(pool_raw_40)
        ab_rows.append({
            "window": win_lbl, "pillar": "POOLED_12_AI",
            "n_raw": len(pr27), "n_ai": len(pa27),
            "keep_pct": round(len(pa27) / max(len(pr27), 1) * 100.0, 1),
            "raw_avg_r_027": round(float(pr27.mean()), 4),
            "ai_avg_r_027": round(float(pa27.mean()), 4),
            "delta_r_027": round(float(pa27.mean() - pr27.mean()), 4),
            "raw_pf_027": round(pf_from_r(pr27), 3), "ai_pf_027": round(pf_from_r(pa27), 3),
            "raw_pf_040": round(pf_from_r(pr40), 3), "ai_pf_040": round(pf_from_r(pa40), 3),
        })
    df_ab = pd.DataFrame(ab_rows)
    df_ab.to_csv(REPORTS_DIR / "phase2_ai_ablation.csv", index=False)
    print("\n--- TEST 2D: AI FILTER ABLATION (POOLED 12 AI PILLARS) ---")
    print(df_ab[df_ab["pillar"] == "POOLED_12_AI"].to_string(index=False))

    # =============================================================================================
    # TEST 2E: HEAD-TO-HEAD SAME-DAYS SAME-COST (TRIAD v2 vs BOOK v1.1 vs TRIAD v1)
    # =============================================================================================
    print("\n[5/6] Running Test 2E (Head-to-Head Same-Days Same-Cost: TRIAD v2 vs BOOK v1.1 vs TRIAD v1)...")
    bt = pd.read_csv(BOOK_TRADES_PATH)
    bt["t"] = pd.to_datetime(bt["t"]).dt.normalize()
    # Native $0.27/oz cost: r_fix * weight
    bt["w_027"] = bt["r_fix"] * bt["weight"]
    # Exact $0.40/oz stress re-pricing: r_fix already deducts $0.27/oz -> deduct extra $0.13/oz (= u * 0.13 / risk)
    bt["w_040"] = (bt["r_fix"] - bt["u"] * (0.13 / bt["risk"])) * bt["weight"]

    TRIAD1 = {"T_LEVELS", "T_TREND", "T_SWARM"}
    BOOK5 = {"MODEL", "$50", "ZONES", "LEVELS", "COMP"}

    # Full 2020-2026 governed TRIAD v2 daily series at $0.27 and $0.40
    tv2_27_full = run_governor(book_f, all_days, wf_rp25, "2020-01-01", "2026-12-29", r_col="r_027")["daily_ret"]
    tv2_40_full = run_governor(book_f, all_days, wf_rp25, "2020-01-01", "2026-12-29", r_col="r_040")["daily_ret"]
    tv2_27_full.index = pd.to_datetime(tv2_27_full.index).normalize()
    tv2_40_full.index = pd.to_datetime(tv2_40_full.index).normalize()

    b5_27 = bt[bt["engine"].isin(BOOK5)].groupby("t")["w_027"].sum()
    t1_27 = bt[bt["engine"].isin(TRIAD1)].groupby("t")["w_027"].sum()
    bv_27 = bt.groupby("t")["w_027"].sum()
    b5_40 = bt[bt["engine"].isin(BOOK5)].groupby("t")["w_040"].sum()
    t1_40 = bt[bt["engine"].isin(TRIAD1)].groupby("t")["w_040"].sum()
    bv_40 = bt.groupby("t")["w_040"].sum()

    # Exact shared calendar where ALL 3 systems have full coverage (2020-01-01 -> 2026-11-25)
    b_max_dt = bt["t"].max()
    shared = tv2_27_full.index[(tv2_27_full.index >= pd.Timestamp("2020-01-01")) & (tv2_27_full.index <= b_max_dt)]

    # Scale BOOK v1.1 / Book5 / TRIAD v1 to equalized ~10% MaxDD / 0.10% per book_R risk unit
    # (note: Sharpe, Sortino, Calmar, DayPF, WinMo%, Top10 share are 100% scale-invariant!)
    S_27 = pd.DataFrame({
        "TRIAD_v2": tv2_27_full.reindex(shared).fillna(0.0),
        "BOOK_v1_1_Full": bv_27.reindex(shared).fillna(0.0) * 0.0010,
        "BOOK5_Only": b5_27.reindex(shared).fillna(0.0) * 0.0012,
        "TRIAD_v1_Only": t1_27.reindex(shared).fillna(0.0) * 0.0016,
    }, index=shared)
    S_40 = pd.DataFrame({
        "TRIAD_v2": tv2_40_full.reindex(shared).fillna(0.0),
        "BOOK_v1_1_Full": bv_40.reindex(shared).fillna(0.0) * 0.0010,
        "BOOK5_Only": b5_40.reindex(shared).fillna(0.0) * 0.0012,
        "TRIAD_v1_Only": t1_40.reindex(shared).fillna(0.0) * 0.0016,
    }, index=shared)

    h2h_rows = []
    for c_lbl, df_s in [("COST_027", S_27), ("STRESS_040", S_40)]:
        for w_lbl, d0, d1 in [
            ("2020_2022", "2020-01-01", "2022-12-31"),
            ("2023_2025", "2023-01-01", "2025-12-31"),
            ("2020_2025_DEV", "2020-01-01", "2025-12-31"),
            ("2026_OOS", "2026-01-01", str(b_max_dt.date())),
            ("FULL_2020_2026", "2020-01-01", str(b_max_dt.date())),
        ]:
            sub_s = df_s.loc[d0:d1]
            for col in df_s.columns:
                r = eval_daily_series(sub_s[col], col)
                r["Window"] = w_lbl
                r["Cost"] = c_lbl
                h2h_rows.append(r)
    df_h2h = pd.DataFrame(h2h_rows)
    df_h2h.to_csv(REPORTS_DIR / "phase2_head_to_head_triad_book.csv", index=False)
    corr_h2h = S_27.corr().round(4)
    corr_h2h.to_csv(REPORTS_DIR / "phase2_head_to_head_corr.csv")
    print("\n--- TEST 2E: HEAD-TO-HEAD SAME DAYS @ $0.27 & $0.40 (2020-2025 & 2026 OOS) ---")
    print(df_h2h[df_h2h["Window"].isin(["2020_2025_DEV", "2026_OOS"])][
        ["Cost", "Window", "System", "Sharpe", "MaxDD%", "Calmar", "DayPF", "WinMo%", "NoTop10_TotRet%"]
    ].to_string(index=False))
    print("\n--- HEAD-TO-HEAD DAILY CORRELATION (2020-2026) ---")
    print(corr_h2h.to_string())

    # =============================================================================================
    # PHASE 3: FAMILY SIMPLIFICATION, LOO MARGINAL CONTRIBUTION & NY-OPEN $50 AUDIT
    # =============================================================================================
    print("\n[6/6] Running Phase 3 (DEV 2020-2025 LOO + Family Caps + Pruned Core + NY-Open $50 -> Once on 2026)...")

    # Exp 3A: Leave-One-Out strictly on DEV 2020-2025 (Real32 + $0.27)
    base_dev_32 = run_governor(book_f, all_days, wf_rp25, "2020-01-01", "2025-12-31", r_col="r_net")
    loo_rows = []
    # Also compute pillar-level daily R correlation matrix on DEV
    pil_daily = {}
    for p in ALL_17:
        d = book_f[p]
        d = d[(d["year"] >= 2020) & (d["year"] <= 2025)]
        pil_daily[p] = d.groupby(pd.to_datetime(d["ny_date"]).dt.normalize())["r_net"].sum().reindex(
            all_days[(all_days >= "2020-01-01") & (all_days <= "2025-12-31")]
        ).fillna(0.0)
    df_pil_d = pd.DataFrame(pil_daily)
    pil_corr = df_pil_d.corr()

    # Family daily R correlation matrix
    fam_daily = {}
    for fam_id in sorted(set(PILLAR_TO_FAMILY.values())):
        members = [p for p, f in PILLAR_TO_FAMILY.items() if f == fam_id]
        fam_daily[fam_id] = df_pil_d[members].sum(axis=1)
    pd.DataFrame(fam_daily).corr().round(4).to_csv(REPORTS_DIR / "phase3_family_corr.csv")

    for p in ALL_17:
        subset = set(ALL_17) - {p}
        g_wo = run_governor(book_f, all_days, wf_rp25, "2020-01-01", "2025-12-31", r_col="r_net", include_pillars=subset)
        fam = PILLAR_TO_FAMILY[p]
        siblings = [q for q in ALL_17 if q != p and PILLAR_TO_FAMILY[q] == fam]
        max_sib_corr = float(max((pil_corr.loc[p, q] for q in siblings), default=0.0))
        # Positive delta means INCLUDING pillar p HELPS the portfolio!
        loo_rows.append({
            "pillar": p,
            "family": fam,
            "type": "RULE" if p in RULE_5 else "AI",
            "max_intra_fam_corr": round(max_sib_corr, 3),
            "dev_n": int(((book_f[p]["year"] >= 2020) & (book_f[p]["year"] <= 2025)).sum()),
            "delta_sharpe_when_kept": round(base_dev_32["sr"] - g_wo["sr"], 4),
            "delta_calmar_when_kept": round(base_dev_32["calmar"] - g_wo["calmar"], 3),
            "delta_dd_when_kept": round(base_dev_32["dd"] - g_wo["dd"], 3),
            "delta_ret_pct_when_kept": round(base_dev_32["tot_ret_pct"] - g_wo["tot_ret_pct"], 2),
            "wo_sharpe": g_wo["sr"],
            "wo_dd": g_wo["dd"],
            "wo_calmar": g_wo["calmar"],
        })
    df_loo = pd.DataFrame(loo_rows).sort_values("delta_sharpe_when_kept")
    df_loo.to_csv(REPORTS_DIR / "phase3_loo_dev.csv", index=False)
    print("\n--- EXP 3A: LEAVE-ONE-OUT MARGINAL CONTRIBUTION (DEV 2020-2025) ---")
    print(df_loo.to_string(index=False))

    # Select DEV-frozen pruned set STRICTLY from DEV LOO (drop pillars where keeping HURTS Sharpe on DEV!)
    drop_dev = set(df_loo[df_loo["delta_sharpe_when_kept"] < 0.0]["pillar"].tolist())
    pruned_set = set(ALL_17) - drop_dev
    print(f"\n[Phase 3 DEV Rule] Pillars with negative marginal Sharpe on DEV 2020-2025: {sorted(drop_dev)} -> Kept {len(pruned_set)}/17")

    # Compute causal DEV family risk-parity weights (inverse sqrt of DEV family trade count)
    fam_cnt_dev = {}
    for fam_id in sorted(set(PILLAR_TO_FAMILY.values())):
        members = [p for p, f in PILLAR_TO_FAMILY.items() if f == fam_id]
        fam_cnt_dev[fam_id] = sum(int(((book_f[p]["year"] >= 2020) & (book_f[p]["year"] <= 2025)).sum()) for p in members)
    raw_fw = {f: 1.0 / (max(c, 50) ** 0.35) for f, c in fam_cnt_dev.items()}
    mean_fw = sum(fam_cnt_dev[f] * raw_fw[f] for f in raw_fw) / max(sum(fam_cnt_dev.values()), 1)
    fam_eq_wt = {f: float(np.clip(w / mean_fw, 0.70, 1.35)) for f, w in raw_fw.items()}

    # Exp 3B & 3C: Evaluate frozen candidates on DEV 2020-2025 AND ONCE on blind 2026 OOS
    candidates = [
        ("1. FULL_17P_BASE (v5.06)",            set(ALL_17), 0, 1.0, None),
        ("2. FULL_17P + CAP_FAM_1",             set(ALL_17), 1, 1.0, None),
        ("3. FULL_17P + CAP_FAM_2 (2nd=0.5x)",  set(ALL_17), 2, 0.5, None),
        ("4. FULL_17P + FAM_EQ_WT",             set(ALL_17), 0, 1.0, fam_eq_wt),
        ("5. FULL_17P + CAP_FAM_2 + FAM_EQ_WT", set(ALL_17), 2, 0.5, fam_eq_wt),
        (f"6. PRUNED_{len(pruned_set)}P_DEV (No Neg-LOO)", pruned_set, 0, 1.0, None),
        (f"7. PRUNED_{len(pruned_set)}P + CAP_FAM_1",      pruned_set, 1, 1.0, None),
        (f"8. PRUNED_{len(pruned_set)}P + CAP_FAM_2",      pruned_set, 2, 0.5, None),
    ]
    c_rows = []
    for name, pset, fcap, f2m, fwt in candidates:
        for win_lbl, d0, d1 in [("DEV_2020_2025", "2020-01-01", "2025-12-31"), ("OOS_2026", "2026-01-01", "2026-12-29")]:
            g32 = run_governor(book_f, all_days, wf_rp25, d0, d1, r_col="r_net", include_pillars=pset, family_max_conc=fcap, family_2nd_mult=f2m, family_weights=fwt)
            g40 = run_governor(book_f, all_days, wf_rp25, d0, d1, r_col="r_040", include_pillars=pset, family_max_conc=fcap, family_2nd_mult=f2m, family_weights=fwt)
            c_rows.append({
                "candidate": name, "window": win_lbl, "pillars": len(pset), "fam_cap": fcap,
                "trades": g32["n"], "pf_real32": g32["pf"], "pf_040": g40["pf"],
                "sr_real32": g32["sr"], "sr_040": g40["sr"], "max_dd_pct": g32["dd"],
                "calmar": g32["calmar"], "win_mo_pct": g32["wmo"],
                "tot_ret_pct": g32["tot_ret_pct"], "end_eq": g32["end_eq"],
            })
    df_p3 = pd.DataFrame(c_rows)
    df_p3.to_csv(REPORTS_DIR / "phase3_family_candidates_dev_and_2026.csv", index=False)
    print("\n--- EXP 3B/3C: FAMILY SIMPLIFICATION CANDIDATES (DEV 2020-2025 vs BLIND OOS 2026) ---")
    print(df_p3.to_string(index=False))

    # Exp 3D: Focused Audit of $50 Round-Number Magnet at NY Open (08:00-11:00 NY -> ny_mins in [840, 1020))
    ny_rows = []
    for src_lbl, src_bk in [("P03_Round50_AI_Filtered", book_f), ("P03_Round50_Raw_NoAI", book_u)]:
        df50 = src_bk["P03_Round50_AI"].copy()
        # NY session clock: ny_mins=0 is 18:00 NY -> 08:00 NY = 840m, 11:00 NY = 1020m
        ny_m = feats["ny_mins"][df50["bar"].to_numpy(np.int64)]
        df50["is_ny_open"] = (ny_m >= 840) & (ny_m < 1020)
        for win_lbl, y0, y1 in [("DEV_2020_2025", 2020, 2025), ("OOS_2026", 2026, 2026)]:
            sub = df50[(df50["year"] >= y0) & (df50["year"] <= y1)]
            for seg_lbl, mask in [("NY_OPEN_08_11", sub["is_ny_open"]), ("REST_OF_DAY", ~sub["is_ny_open"]), ("ALL_HOURS", pd.Series(True, index=sub.index))]:
                s = sub[mask]
                r27 = s["r_027"].to_numpy(np.float64); r40 = s["r_040"].to_numpy(np.float64)
                ny_rows.append({
                    "source": src_lbl, "window": win_lbl, "session": seg_lbl, "n": len(s),
                    "wr_027": round(float((r27 > 0).mean() * 100.0), 1) if len(s) else 0.0,
                    "avg_r_027": round(float(r27.mean()), 4) if len(s) else 0.0,
                    "tot_r_027": round(float(r27.sum()), 2) if len(s) else 0.0,
                    "pf_027": round(pf_from_r(r27), 3),
                    "avg_r_040": round(float(r40.mean()), 4) if len(s) else 0.0,
                    "pf_040": round(pf_from_r(r40), 3),
                    "tstat_027": round(tstat_from_r(r27), 2),
                })
    df_ny50 = pd.DataFrame(ny_rows)
    df_ny50.to_csv(REPORTS_DIR / "phase3_round50_ny_open.csv", index=False)
    print("\n--- EXP 3D: $50 ROUND-NUMBER MAGNET @ NY OPEN (08:00-11:00 NY) ---")
    print(df_ny50.to_string(index=False))

    print(f"\n[DONE] Phase 2 & Phase 3 complete in {time.time() - t0:.1f}s -> CSVs saved to {REPORTS_DIR}")


if __name__ == "__main__":
    main()
