"""
GOLD APEX v5 — STAGE 3: Shared-Account Marginal-Value Portfolio Frontier & Power #5 Meta-Gate Audit.

Strictly locked to `<= 2025-12-31` (FULL 2026 stays 100% UNSEEN for Stage 4 MT5 blind exam!).
100% Apples-to-Apples under REAL FXPRO SPREADS (`FXPRO_REAL_COSTS`: 32 pts & `FXPRO_STRESS_COSTS`: 40 pts):
  1. Rebuilds the EXACT `v4.01` 9-Champion Baseline (`P2, P3a, P5, P6, P7, P9, P11, P12, P13`)
     under `32-pt` & `40-pt` FxPro costs with exact `v4.01` features (`sl_bps`) and zero-drift buffers.
  2. Loads all Stage 2 Placebo-verified `v5` winners (strict per-pillar concurrency/day/cooldown caps!).
  3. Computes exact One-by-One Marginal Contribution (`ΔTr/d, ΔPF, ΔSharpe, ΔCAGR, ΔMaxDD, ΔCalmar, ΔRF`)
     over `v4.01` 9 Champions on BOTH `2024-2025` and `2020-2025` (`32-pt` & `40-pt`).
  4. Runs Greedy Forward Portfolio Frontier + Pairwise Daily Return Correlation Audit.
  5. Tests Power #5 (`Portfolio Meta-Gate`: Anti-Whipsaw Conflict Block + Soft Drawdown Throttle)
     and prints full 6-year yearly breakdown + Top-10-Day profit concentration check!
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from apex.pillars import filter_causal_engine_trades
from apex.pillars.p2_global_macro import run_p2_global_macro
from apex.pillars.p3_xasset_bo_silver import run_p3a_inst_bo
from apex.pillars.p5_round50 import generate_p5_r50_candidates
from apex.pillars.p6_macd import run_p6_macd_arms
from apex.simulator import simulate_signal_df
from apex_v4.data_v4 import V4_DEV_END, load_v4_data
from apex_v4.engines_v4 import build_v4_signal_df, generate_all_v4_raw_candidates
from apex_v4.features_v4 import build_v4_features, extract_brain_v2_matrix
from apex_v4.ml_brain_v2 import conviction_multiplier, walk_forward_dual_head
from apex_v5.costs_v5 import FXPRO_REAL_COSTS, FXPRO_STRESS_COSTS

S2_DIR = Path(r"d:\t\reports\apex\v5\stage2")
OUT_DIR = Path(r"d:\t\reports\apex\v5\stage3")


def run_v5_governor(
    pillar_trades: dict[str, pd.DataFrame],
    all_days: pd.DatetimeIndex,
    start_date: str,
    end_date: str,
    r_col: str = "r_net",
    risk_pct: float = 0.0045,
    max_daily_loss: float = 0.030,
    max_net_dir: float = 0.030,
    max_tpd: int = 16,
    cluster_mode: str = "cap2",
    conviction_mode: str = "tier3",
    conflict_block_min: int = 0,       # Power #5A: block opposite-side entry if another trade opened within N min
    dd_throttle_trig: float = 0.0,     # Power #5B: e.g. 0.04 -> scale risk 0.75x when DD >= 4% until DD < 2%
    dd_throttle_mult: float = 0.75,
    pillar_priority: list[str] | None = None,
) -> dict[str, Any]:
    """Chronological Shared-Account Risk Governor matching MT5 v4.01/v5 + optional Power #5 Meta-Gates."""
    days = all_days[(all_days >= start_date) & (all_days <= end_date)]
    prio_map = {p: idx for idx, p in enumerate(pillar_priority or list(pillar_trades.keys()))}

    parts = []
    for pname, df in pillar_trades.items():
        if df is None or len(df) == 0:
            continue
        sub = df.copy()
        td = pd.to_datetime(sub["ny_date"])
        sub = sub[(td >= start_date) & (td <= end_date)].copy()
        if len(sub) == 0:
            continue
        sub["pillar"] = pname
        sub["_prio"] = prio_map.get(pname, 99)
        if conviction_mode != "flat" and "p_score" in sub.columns and "thresh" in sub.columns:
            p_arr = sub["p_score"].to_numpy(dtype=np.float64)
            t_val = float(sub["thresh"].iloc[0])
            sub["conv_mult"] = conviction_multiplier(p_arr, t_val, mode=conviction_mode) if t_val > 0.0 else 1.0
        else:
            sub["conv_mult"] = 1.0
        parts.append(sub)

    if not parts:
        return dict(n=0, tr_d=0.0, wr=0.0, pf=0.0, sh=0.0, cagr=0.0, dd=0.0, calmar=0.0, rf=0.0, tot_r=0.0, avgr=0.0, top10_keep=0.0)

    all_c = pd.concat(parts, ignore_index=True)
    all_c = all_c.sort_values(["entry_utc_s", "_prio", "pillar"]).reset_index(drop=True)

    eutc = all_c["entry_utc_s"].to_numpy(dtype=np.int64)
    xutc = all_c["exit_utc_s"].to_numpy(dtype=np.int64)
    sides = all_c["side"].to_numpy(dtype=np.int8)
    rnets = all_c[r_col].to_numpy(dtype=np.float64)
    cmults = all_c["conv_mult"].to_numpy(dtype=np.float64)
    ndays = pd.to_datetime(all_c["ny_date"]).to_numpy()

    open_pos: list[tuple[int, int, int, float, float, float, Any]] = []
    recent: list[tuple[int, int]] = []
    keep_i, keep_w, keep_pcmp = [], [], []

    eq_comp = 100_000.0
    eq_peak = 100_000.0
    throttled = False
    day_eq = 100_000.0
    cur_d = None
    day_real_pct = 0.0
    day_cnt = 0

    def settle(now_s: int):
        nonlocal open_pos, eq_comp, eq_peak, throttled, day_real_pct
        st = []
        for en_s, ex_s, sd_, rf_, pf_, pu_, pd_ in open_pos:
            if ex_s <= now_s:
                eq_comp += pu_
                if eq_comp > eq_peak:
                    eq_peak = eq_comp
                if dd_throttle_trig > 0.0:
                    cur_dd = (eq_peak - eq_comp) / max(eq_peak, 1.0)
                    if cur_dd >= dd_throttle_trig:
                        throttled = True
                    elif throttled and cur_dd <= 0.5 * dd_throttle_trig:
                        throttled = False
                if cur_d is not None and pd_ == cur_d:
                    day_real_pct += pf_
            else:
                st.append((en_s, ex_s, sd_, rf_, pf_, pu_, pd_))
        open_pos = st

    for i in range(len(all_c)):
        t = int(eutc[i]); ext = int(xutc[i]); sd = int(sides[i]); rv = float(rnets[i]); dy = ndays[i]
        settle(t)
        if cur_d is None or dy != cur_d:
            for _, _, _, _, _, pu_, _ in open_pos:
                eq_comp += pu_
                if eq_comp > eq_peak:
                    eq_peak = eq_comp
            open_pos = []
            cur_d = dy; day_eq = eq_comp; day_real_pct = 0.0; day_cnt = 0

        if day_real_pct <= -max_daily_loss:
            continue
        if day_cnt >= max_tpd:
            continue

        # Power #5A: Anti-Whipsaw Conflict Block (block opposing entry if opposite open trade entered within N min)
        if conflict_block_min > 0:
            cb_s = conflict_block_min * 60
            if any((ps == -sd) and ((t - en_s) <= cb_s) for (en_s, _, ps, _, _, _, _) in open_pos):
                continue

        recent = [(et, es) for (et, es) in recent if (t - et) <= 1800]
        n_cl = sum(1 for (et, es) in recent if es == sd)

        wt = float(cmults[i])
        if throttled:
            wt *= dd_throttle_mult

        if cluster_mode == "cap1":
            if n_cl >= 1: continue
        elif cluster_mode == "merge135":
            if n_cl >= 2: continue
            if n_cl == 1: wt *= 0.35
        else:
            if n_cl >= 2: continue

        rf = risk_pct * wt
        net_dir = sum(ps * pr for (_, _, ps, pr, _, _, _) in open_pos)
        if abs(net_dir + sd * rf) > max_net_dir + 1e-9:
            continue

        pf_ = rf * rv
        pu_ = day_eq * rf * rv
        open_pos.append((t, ext, sd, rf, pf_, pu_, dy))
        recent.append((t, sd))
        day_cnt += 1
        keep_i.append(i); keep_w.append(wt); keep_pcmp.append(pu_)

    for _, _, _, _, _, pu_, _ in open_pos:
        eq_comp += pu_

    acc = all_c.iloc[keep_i].copy().reset_index(drop=True)
    acc["weight"] = np.asarray(keep_w, dtype=np.float64)
    acc["wr"] = acc[r_col] * acc["weight"]
    acc["pnl_usd"] = np.asarray(keep_pcmp, dtype=np.float64)
    acc_dt = pd.to_datetime(acc["ny_date"])

    daily_r = pd.Series(acc["wr"].to_numpy(), index=acc_dt).groupby(level=0).sum().reindex(days, fill_value=0.0)
    daily_usd = pd.Series(acc["pnl_usd"].to_numpy(), index=acc_dt).groupby(level=0).sum().reindex(days, fill_value=0.0)
    eq_ser = 100_000.0 + daily_usd.cumsum()
    dd_pct = float(((eq_ser - eq_ser.cummax()) / eq_ser.cummax()).min() * 100.0)
    dd_usd = float((eq_ser.cummax() - eq_ser).max())
    net_usd = float(eq_ser.iloc[-1] - 100_000.0)
    rf_val = net_usd / dd_usd if dd_usd > 1e-6 else 0.0

    yrs = max((days[-1] - days[0]).days / 365.25, 0.25)
    tot_ret = net_usd / 100_000.0
    cagr = ((1.0 + tot_ret) ** (1.0 / yrs) - 1.0) * 100.0 if tot_ret > -0.99 else -100.0
    calmar = cagr / abs(dd_pct) if abs(dd_pct) > 1e-6 else 0.0

    warr = acc["wr"].to_numpy()
    gp = float(warr[warr > 0].sum()); gl = float(-warr[warr < 0].sum())
    pf = gp / gl if gl > 1e-12 else 0.0
    std_d = float(daily_r.std(ddof=1))
    sh = (float(daily_r.mean()) / std_d) * np.sqrt(252.0) if std_d > 1e-12 else 0.0

    # Profit concentration (what % of total R remains after removing the single top 10 best days!)
    tot_r = float(daily_r.sum())
    top10_sum = float(daily_r.nlargest(10).sum())
    top10_keep = ((tot_r - top10_sum) / tot_r * 100.0) if tot_r > 1e-6 else 0.0

    # Yearly net R breakdown
    yr_r = daily_r.groupby(daily_r.index.year).sum().to_dict()

    return dict(
        n=len(acc), tr_d=len(acc) / max(len(days), 1),
        wr=float((warr > 0).mean()) * 100.0 if len(warr) else 0.0,
        pf=pf, sh=sh, cagr=cagr, dd=dd_pct, calmar=calmar, rf=rf_val,
        net_usd=net_usd, tot_r=tot_r, avgr=float(warr.mean()) if len(warr) else 0.0,
        top10_keep=top10_keep, yr_r=yr_r, acc=acc, daily_r=daily_r,
    )


def build_v401_9champ_32pt(data, feats) -> dict[str, pd.DataFrame]:
    """Rebuild EXACT v4.01 9 Champions strictly under FXPRO_REAL_COSTS (32-pt) + Stress (40-pt)!"""
    print("Rebuilding exact v4.01 9-Champion baseline under REAL FXPRO 32-pt & 40-pt spreads...")
    raw_v4 = generate_all_v4_raw_candidates(data, feats)
    champ9: dict[str, pd.DataFrame] = {}

    def attach_stress(sb: pd.DataFrame, ss: pd.DataFrame) -> pd.DataFrame:
        out = sb.copy()
        if "_rid" in out.columns and "_rid" in ss.columns:
            smap = ss.drop_duplicates("_rid").set_index("_rid")["r_net"]
            out["r_stress"] = out["_rid"].map(smap).fillna(out["r_net"] - 0.04)
        else:
            smap = ss.drop_duplicates("bar").set_index("bar")["r_net"]
            out["r_stress"] = out["bar"].map(smap).fillna(out["r_net"] - 0.04)
        return out

    # 1. P2_GlobalMacro (Native 1.6R TP)
    p2_b = run_p2_global_macro(data, feats, costs=FXPRO_REAL_COSTS)
    p2_s = run_p2_global_macro(data, feats, costs=FXPRO_STRESS_COSTS)
    p2 = attach_stress(p2_b, p2_s); p2["p_score"] = 1.0; p2["thresh"] = 0.0
    champ9["P2_GlobalMacro"] = filter_causal_engine_trades(p2, max_concurrent=1, max_per_day=1, cooldown_min=30)

    # 2. P3a_InstBO_L
    p3_b = run_p3a_inst_bo(data, feats, costs=FXPRO_REAL_COSTS)
    p3_s = run_p3a_inst_bo(data, feats, costs=FXPRO_STRESS_COSTS)
    p3 = attach_stress(p3_b, p3_s); p3["p_score"] = 1.0; p3["thresh"] = 0.0
    champ9["P3a_InstBO_L"] = filter_causal_engine_trades(p3, max_concurrent=1, max_per_day=2, cooldown_min=30)

    # 3. P5_Round50_AI (22f Binary, no decay, >= 0.60)
    p5_sig, p5_X22 = generate_p5_r50_candidates(data, feats)
    p5_sig = p5_sig.copy(); p5_sig["_rid"] = np.arange(len(p5_sig), dtype=np.int64)
    p5_b = simulate_signal_df(data, p5_sig, costs=FXPRO_REAL_COSTS)
    p5_s = simulate_signal_df(data, p5_sig, costs=FXPRO_STRESS_COSTS)
    p5 = attach_stress(p5_b, p5_s)
    X_p5 = p5_X22.iloc[p5["_rid"].to_numpy()].reset_index(drop=True)
    wf_p5 = walk_forward_dual_head(
        X_p5, p5["r_net"].to_numpy(), p5["year"].to_numpy(), p5["ny_day_id"].to_numpy(), p5["side"].to_numpy(),
        test_years=[2020, 2021, 2022, 2023, 2024, 2025], half_life_years=0.0,
        max_depth=3, num_leaves=8, min_child_samples=150, n_estimators=200,
    )
    m5 = np.isfinite(wf_p5.pct_cls) & (wf_p5.pct_cls >= 0.60)
    p5_f = p5.loc[m5].copy(); p5_f["p_score"] = wf_p5.pct_cls[m5]; p5_f["thresh"] = 0.60
    champ9["P5_Round50_AI"] = filter_causal_engine_trades(p5_f, max_concurrent=2, max_per_day=3, cooldown_min=15)

    # 4. P6_MACD_MetaAI (36f Huber Reg, hl=2.5y, keep 70% >= 0.30)
    p6_b = run_p6_macd_arms(data, feats, costs=FXPRO_REAL_COSTS)["vol_macro"]
    p6_s = run_p6_macd_arms(data, feats, costs=FXPRO_STRESS_COSTS)["vol_macro"]
    p6 = attach_stress(p6_b, p6_s)
    X_p6 = extract_brain_v2_matrix(data, feats, p6["bar"].to_numpy(np.int64), p6["side"].to_numpy(np.int8), p6["sl_dist"].to_numpy(np.float64))
    wf_p6 = walk_forward_dual_head(
        X_p6, p6["r_net"].to_numpy(), p6["year"].to_numpy(), p6["ny_day_id"].to_numpy(), p6["side"].to_numpy(),
        test_years=[2020, 2021, 2022, 2023, 2024, 2025], half_life_years=2.5,
        max_depth=3, num_leaves=6, min_child_samples=60, n_estimators=150, min_train_rows=180,
    )
    m6 = np.isfinite(wf_p6.pct_reg) & (wf_p6.pct_reg >= 0.30)
    p6_f = p6.loc[m6].copy(); p6_f["p_score"] = wf_p6.pct_reg[m6]; p6_f["thresh"] = 0.30
    champ9["P6_MACD_MetaAI"] = filter_causal_engine_trades(p6_f, max_concurrent=1, max_per_day=2, cooldown_min=30)

    # Helper for v4 pillars (P7, P9, P11, P12, P13)
    def build_v4_pil(ename: str, sl_h1: float, sl_df: float, ek: str, mcs: int, head: str, thr: float, vg28: bool, mc: int, mpd: int, cd: int):
        bi, sd, fid = raw_v4[ename]
        sdf = build_v4_signal_df(data, feats, bi, sd, ename, sl_h1_mult=sl_h1, sl_datr_floor=sl_df, exit_kind=ek, fam_id=fid, costs=FXPRO_REAL_COSTS)
        sb = simulate_signal_df(data, sdf, costs=FXPRO_REAL_COSTS)
        ss = simulate_signal_df(data, sdf, costs=FXPRO_STRESS_COSTS)
        df = attach_stress(sb, ss)
        if head == "RULE":
            m = np.ones(len(df), dtype=bool)
            sc = np.ones(len(df), dtype=np.float64)
        else:
            Xe = extract_brain_v2_matrix(data, feats, df["bar"].to_numpy(np.int64), df["side"].to_numpy(np.int8), df["sl_dist"].to_numpy(np.float64), df["fam_id"].to_numpy(np.int8))
            wf = walk_forward_dual_head(
                Xe, df["r_net"].to_numpy(), df["year"].to_numpy(), df["ny_day_id"].to_numpy(), df["side"].to_numpy(),
                test_years=[2019, 2020, 2021, 2022, 2023, 2024, 2025], half_life_years=2.5,
                max_depth=3, num_leaves=8, min_child_samples=mcs, n_estimators=200, min_train_rows=250,
            )
            sc = wf.pct_dual if head == "DUAL" else (wf.pct_reg if head == "REG" else wf.pct_cls)
            m = np.isfinite(sc) & (sc >= thr)
        if vg28:
            m = m & ((df["datr"] >= 28.0) & (df["datr_bps"] >= 120.0)).to_numpy()
        out = df.loc[m].copy(); out["p_score"] = sc[m]; out["thresh"] = thr
        return filter_causal_engine_trades(out, max_concurrent=mc, max_per_day=mpd, cooldown_min=cd)

    champ9["P7_StructLvl_AI"] = build_v4_pil("R1_StructLevels_v2", 1.50, 0.35, "EOD",     150, "DUAL", 0.80, False, 2, 3, 15)
    champ9["P9_Ext10d_Trail"] = build_v4_pil("R5_Extreme10d",      1.50, 0.40, "PART_1R",  80, "RULE", 0.00, False, 1, 2, 30)
    champ9["P11_AsiaSGE_AI"]  = build_v4_pil("N1_AsiaShanghai",    1.25, 0.35, "TP_16R",   80, "REG",  0.70, True,  1, 2, 45)
    champ9["P12_DipH4_AI"]    = build_v4_pil("R4_DipH4_Comb",      1.25, 0.35, "EOD",     150, "DUAL", 0.80, False, 1, 3, 30)
    champ9["P13_Swarm_AI"]    = build_v4_pil("R2_SwarmConsensus",  1.25, 0.35, "EOD",     150, "BIN",  0.80, True,  1, 3, 30)

    for k, df in champ9.items():
        d24 = df[df["year"] >= 2024]["r_net"]
        pf24 = float(d24[d24 > 0].sum() / max(-d24[d24 < 0].sum(), 1e-12)) if len(d24) else 0.0
        d6 = df[df["year"] >= 2020]["r_net"]
        pf6 = float(d6[d6 > 0].sum() / max(-d6[d6 < 0].sum(), 1e-12)) if len(d6) else 0.0
        print(f"  [BASE {k:16s}] N6y={len(d6):4d} PF6y={pf6:.3f} | N24={len(d24):3d} PF24={pf24:.3f}")
    return champ9


def load_v5_candidates() -> dict[str, pd.DataFrame]:
    """Load Stage-2 Placebo-verified v5 winners and apply strict causal per-pillar concurrency/day/cooldown caps."""
    specs = [
        ("V5_E1_R100_TP20",     "S2_V5_E1_R100_TP20_36f_CONS_CHOP.parquet",           0.60, 1, 2, 30),
        ("V5_E2_VolSpikeBoth",  "S2_V5_E2_VolSpikeBoth_44f_DUAL_VG28+CHOP.parquet",   0.75, 1, 2, 30),
        ("V5_E2_VolCrashShort", "S2_V5_E2_VolCrashShort_44f_BIN_d3_CHOP.parquet",     0.75, 1, 2, 30),
        ("V5_B1_SqueezeRel",    "S2_V5_B1_SqueezeRel_44f_BIN_d3_CHOP.parquet",        0.75, 1, 2, 30),
        ("V5_B2_NarrowAsiaEOD", "S2_V5_B2_NarrowAsiaEOD_44f_BIN_d3_VG28.parquet",     0.75, 1, 2, 30),
        ("V5_C2_SilverLead",    "S2_V5_C2_SilverLead_RULE_PURE_VG28+CHOP.parquet",    0.00, 1, 2, 30),
        ("V5_C1_MacroDecomp",   "S2_V5_C1_MacroDecomp_44f_CONS_ALL.parquet",          0.70, 1, 2, 45),
    ]
    cands: dict[str, pd.DataFrame] = {}
    print("\nLoading Stage-2 Placebo-verified v5 candidates (strict per-pillar caps):")
    for name, fn, thr, mc, mpd, cd in specs:
        df = pd.read_parquet(S2_DIR / fn)
        df["p_score"] = df["ai_pct"].astype(np.float64) if "ai_pct" in df.columns else 1.0
        df["thresh"] = float(thr)
        df = filter_causal_engine_trades(df, max_concurrent=mc, max_per_day=mpd, cooldown_min=cd)
        cands[name] = df
        d24 = df[df["year"] >= 2024]["r_net"]
        pf24 = float(d24[d24 > 0].sum() / max(-d24[d24 < 0].sum(), 1e-12)) if len(d24) else 0.0
        d6 = df[df["year"] >= 2020]["r_net"]
        pf6 = float(d6[d6 > 0].sum() / max(-d6[d6 < 0].sum(), 1e-12)) if len(d6) else 0.0
        print(f"  [CAND {name:20s}] N6y={len(d6):4d} PF6y={pf6:.3f} | N24={len(d24):3d} PF24={pf24:.3f}")
    return cands


def fmt_row(label: str, m24: dict, s24: dict, m6: dict, s6: dict) -> str:
    return (
        f"{label:28s} | "
        f"{m24['tr_d']:4.2f} {m24['pf']:5.3f}/{s24['pf']:5.3f} {m24['sh']:4.2f} {m24['cagr']:+6.1f}% {m24['dd']:+6.2f}% {m24['calmar']:5.2f} | "
        f"{m6['tr_d']:4.2f} {m6['pf']:5.3f}/{s6['pf']:5.3f} {m6['sh']:4.2f} {m6['cagr']:+5.1f}% {m6['dd']:+6.2f}% {m6['calmar']:4.2f} {m6['rf']:5.1f}"
    )


def main():
    t0 = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"=== GOLD APEX v5 STAGE 3: SHARED-ACCOUNT PORTFOLIO FRONTIER (REAL FXPRO 32-PT / 40-PT!) ===")
    data = load_v4_data(end_date=V4_DEV_END)
    feats = build_v4_features(data)
    all_days = pd.DatetimeIndex(sorted(pd.to_datetime(pd.unique(data.ny_date))))

    champ9 = build_v401_9champ_32pt(data, feats)
    cands = load_v5_candidates()

    # Save exact 32-pt baseline parquets for reproducibility
    for k, df in champ9.items():
        df.to_parquet(OUT_DIR / f"BASE9_{k}_32pt.parquet", index=False)

    def eval_book(book: dict[str, pd.DataFrame], **kw):
        m24 = run_v5_governor(book, all_days, "2024-01-01", "2025-12-31", r_col="r_net", **kw)
        s24 = run_v5_governor(book, all_days, "2024-01-01", "2025-12-31", r_col="r_stress", **kw)
        m6  = run_v5_governor(book, all_days, "2020-01-01", "2025-12-31", r_col="r_net", **kw)
        s6  = run_v5_governor(book, all_days, "2020-01-01", "2025-12-31", r_col="r_stress", **kw)
        return m24, s24, m6, s6

    hdr = (
        f"{'Portfolio Config':28s} | "
        f"{'Tr24':>4s} {'PF24 /St40':>11s} {'Sh24':>4s} {'CAGR24':>7s} {'DD24':>7s} {'Cal24':>5s} | "
        f"{'Tr6y':>4s} {'PF6y /St40':>11s} {'Sh6y':>4s} {'CAG6y':>6s} {'DD6y':>7s} {'Cal6':>4s} {'RF6y':>5s}"
    )

    # 1. Baseline & One-by-One Marginal Contribution
    print("\n=== PART 1: ONE-BY-ONE MARGINAL CONTRIBUTION OVER v4.01 9 CHAMPIONS (Risk=0.45%, tier3, 32-pt) ===")
    print(hdr)
    print("-" * len(hdr))
    b24, bs24, b6, bs6 = eval_book(champ9)
    print(fmt_row("BASE_9 (v4.01 exact)", b24, bs24, b6, bs6))

    champ8 = {k: v for k, v in champ9.items() if k != "P2_GlobalMacro"}
    e8_24, e8_s24, e8_6, e8_s6 = eval_book(champ8)
    print(fmt_row("BASE_8 (without P2)", e8_24, e8_s24, e8_6, e8_s6))
    print("-" * len(hdr))

    marg_rows = []
    for cname, cdf in cands.items():
        book = dict(champ9); book[cname] = cdf
        m24, s24, m6, s6 = eval_book(book)
        print(fmt_row(f"+ {cname}", m24, s24, m6, s6))
        marg_rows.append(dict(
            cand=cname,
            d_tr24=m24["tr_d"] - b24["tr_d"],
            d_pf24=m24["pf"] - b24["pf"],
            d_sh24=m24["sh"] - b24["sh"],
            d_cagr24=m24["cagr"] - b24["cagr"],
            d_dd24=m24["dd"] - b24["dd"],
            d_cal24=m24["calmar"] - b24["calmar"],
            d_pf6=m6["pf"] - b6["pf"],
            d_sh6=m6["sh"] - b6["sh"],
            d_cal6=m6["calmar"] - b6["calmar"],
            d_rf6=m6["rf"] - b6["rf"],
            score=(m24["sh"] - b24["sh"]) + 0.8 * (m6["sh"] - b6["sh"]) + 0.1 * (m6["calmar"] - b6["calmar"]),
        ))
    marg_df = pd.DataFrame(marg_rows).sort_values("score", ascending=False)
    marg_df.to_csv(OUT_DIR / "stage3_marginal_contributions.csv", index=False)

    # 2. Portfolio Frontier Combinations (avoiding double-counting E2_Both + E2_Short together!)
    print("\n=== PART 2: CUMULATIVE PORTFOLIO FRONTIER (GREEDY ORDER + CLEAN COMBINATIONS) ===")
    print(hdr)
    print("-" * len(hdr))
    # Ranked unique engines (excluding duplicate E2_Short when E2_Both is included)
    ranked_unique = [c for c in marg_df["cand"].tolist() if c != "V5_E2_VolCrashShort"]
    tiers = [
        ("BASE_9 (v4.01)",                   list(champ9.keys())),
        ("V5_PLUS_2 (" + "+".join(x[3:5] for x in ranked_unique[:2]) + ")", list(champ9.keys()) + ranked_unique[:2]),
        ("V5_PLUS_3 (" + "+".join(x[3:5] for x in ranked_unique[:3]) + ")", list(champ9.keys()) + ranked_unique[:3]),
        ("V5_PLUS_4 (" + "+".join(x[3:5] for x in ranked_unique[:4]) + ")", list(champ9.keys()) + ranked_unique[:4]),
        ("V5_PLUS_5 (" + "+".join(x[3:5] for x in ranked_unique[:5]) + ")", list(champ9.keys()) + ranked_unique[:5]),
        ("V5_ALL_6 (15 Pillars)",            list(champ9.keys()) + ranked_unique[:6]),
        ("V5_ALL_6_NO_P2 (14 Pil)",          list(champ8.keys()) + ranked_unique[:6]),
        ("V5_PLUS_4_NO_P2 (12 Pil)",         list(champ8.keys()) + ranked_unique[:4]),
        ("V5_ALL_6_ShortOnlyE2",             list(champ9.keys()) + [x if x != "V5_E2_VolSpikeBoth" else "V5_E2_VolCrashShort" for x in ranked_unique[:6]]),
    ]
    all_pool = {**champ9, **cands}
    tier_results = {}
    tier_csv = []
    for tname, plist in tiers:
        bk = {k: all_pool[k] for k in plist}
        m24, s24, m6, s6 = eval_book(bk)
        print(fmt_row(tname, m24, s24, m6, s6))
        tier_results[tname] = (bk, m24, s24, m6, s6)
        tier_csv.append(dict(
            tier=tname, n_pil=len(plist),
            tr24=m24["tr_d"], pf24=m24["pf"], st24=s24["pf"], sh24=m24["sh"], cagr24=m24["cagr"], dd24=m24["dd"], cal24=m24["calmar"],
            tr6=m6["tr_d"], pf6=m6["pf"], st6=s6["pf"], sh6=m6["sh"], cagr6=m6["cagr"], dd6=m6["dd"], cal6=m6["calmar"], rf6=m6["rf"],
            top10_keep_6y=m6["top10_keep"], top10_keep_24=m24["top10_keep"],
        ))
    pd.DataFrame(tier_csv).to_csv(OUT_DIR / "stage3_portfolio_frontier.csv", index=False)

    # Pick top candidate tier by 6y Sharpe + 24-25 Sharpe for Power #5 Meta-Gate & Correlation Audit!
    best_tname = max(
        [t[0] for t in tiers if t[0] != "BASE_9 (v4.01)"],
        key=lambda tn: tier_results[tn][3]["sh"] + 0.8 * tier_results[tn][1]["sh"],
    )
    best_bk, bm24, bs24_b, bm6, bs6_b = tier_results[best_tname]

    # 3. Power #5 Portfolio Meta-Gate Ablation on Best Tier
    print(f"\n=== PART 3: POWER #5 PORTFOLIO META-GATE ABLATION ON `{best_tname}` ===")
    print(hdr)
    print("-" * len(hdr))
    mg_tests = [
        ("Standard Governor (0.45%)",     dict(risk_pct=0.0045, conflict_block_min=0,  dd_throttle_trig=0.0)),
        ("+ Conflict Block 15m",          dict(risk_pct=0.0045, conflict_block_min=15, dd_throttle_trig=0.0)),
        ("+ Conflict Block 30m",          dict(risk_pct=0.0045, conflict_block_min=30, dd_throttle_trig=0.0)),
        ("+ Soft DD Throttle 4% (0.75x)", dict(risk_pct=0.0045, conflict_block_min=0,  dd_throttle_trig=0.04, dd_throttle_mult=0.75)),
        ("+ Soft DD Throttle 5% (0.75x)", dict(risk_pct=0.0045, conflict_block_min=0,  dd_throttle_trig=0.05, dd_throttle_mult=0.75)),
        ("+ Conflict 30m + DD Throt 4%",  dict(risk_pct=0.0045, conflict_block_min=30, dd_throttle_trig=0.04, dd_throttle_mult=0.75)),
        ("Lower Risk 0.40% (DD Cap)",     dict(risk_pct=0.0040, conflict_block_min=0,  dd_throttle_trig=0.0)),
        ("Higher NetDir Cap 3.5% (0.45%)",dict(risk_pct=0.0045, max_net_dir=0.035,     conflict_block_min=0, dd_throttle_trig=0.0)),
    ]
    for mlabel, mkw in mg_tests:
        m24, s24, m6, s6 = eval_book(best_bk, **mkw)
        print(fmt_row(mlabel, m24, s24, m6, s6))

    # 4. Yearly Breakdown, Concentration & Pairwise Correlation Audit on Best Tier
    print(f"\n=== PART 4: YEARLY BREAKDOWN & PROFIT CONCENTRATION (`{best_tname}` vs `BASE_9`) ===")
    print("  Year | BASE_9 Net R | V5 Best Net R | Delta R")
    for yr in (2020, 2021, 2022, 2023, 2024, 2025):
        r0 = b6["yr_r"].get(yr, 0.0)
        r1 = bm6["yr_r"].get(yr, 0.0)
        print(f"  {yr} | {r0:+12.1f} | {r1:+13.1f} | {r1-r0:+7.1f}")
    print(f"  6-Yr Profit Kept After Removing Top-10 Days: BASE_9={b6['top10_keep']:.1f}% | V5 Best={bm6['top10_keep']:.1f}%")
    print(f"  24-25 Profit Kept After Removing Top-10 Days: BASE_9={b24['top10_keep']:.1f}% | V5 Best={bm24['top10_keep']:.1f}%")
    print(f"  6-Yr AvgR/Trade: BASE_9={b6['avgr']:+.3f}R ({b6['n']} tr) | V5 Best={bm6['avgr']:+.3f}R ({bm6['n']} tr)")
    print(f"  24-25 AvgR/Trade: BASE_9={b24['avgr']:+.3f}R ({b24['n']} tr) | V5 Best={bm24['avgr']:+.3f}R ({bm24['n']} tr)")

    # Pairwise daily correlation matrix across all pillars in best_bk (2020-2025)
    acc = bm6["acc"]
    piv = acc.pivot_table(index="ny_date", columns="pillar", values="wr", aggfunc="sum", fill_value=0.0)
    cmat = piv.corr()
    cmat.to_csv(OUT_DIR / "stage3_pairwise_corr_matrix.csv")
    vals = cmat.to_numpy()
    off_diag = vals[~np.eye(len(vals), dtype=bool)]
    print(f"\n  Pairwise Daily Correlation across {len(cmat)} Pillars ({len(off_diag)//2} pairs): "
          f"min={off_diag.min():+.2f}, median={np.median(off_diag):+.2f}, max={off_diag.max():+.2f}")
    # Print max correlation of each NEW v5 pillar vs any existing pillar
    print("  Max Pairwise Correlation of Each New v5 Pillar:")
    for npil in [k for k in cmat.columns if k.startswith("V5_")]:
        others = cmat.loc[npil].drop(npil)
        mx_k = others.idxmax(); mx_v = others.max()
        print(f"    {npil:22s}: max_corr={mx_v:+.2f} (with {mx_k})")

    print(f"\n[DONE] Stage 3 completed in {time.time()-t0:.1f}s!")


if __name__ == "__main__":
    main()
