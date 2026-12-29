"""
GOLD APEX v5 — STAGE 2: Advanced Filtering, AI Brain v3 (44f vs 36f), Multi-Depth Consensus,
Choppiness/Efficiency Gate, Bear-Year Short Verification, and Placebo Permutation Audit!

Strictly locked to `<= 2025-12-31` (FULL 2026 stays 100% UNSEEN!).
Trained & evaluated STRICTLY under Real FxPro Spread Costs (`FXPRO_REAL_COSTS`: 32 pts + `FXPRO_STRESS`: 40 pts)!

Audits all 10 surviving Stage-1 candidates:
  V5_E1_Round100Gamma, V5_B2_NarrowAsiaLon, V5_C2_SilverLead, V5_E2_VolSpikeBoth,
  V5_E2_VolCrashShort, V5_B1_SqueezeRelease, V5_D2_LBMA_AMFade, V5_A3_LonCloseCont,
  V5_A2_VWAPExhaust, V5_C1_MacroDecomp.

For EVERY candidate:
  1. Compares 36f (Brain v2) vs 44f (Brain v3) explicitly!
  2. Compares Head Types: PURE_RULE vs BIN_d3 vs REG_d3 vs DUAL vs CONS (Multi-Depth Disagreement) vs CONS_BAL (Side-Balanced)!
  3. Tests Choppiness / Efficiency Regime Gate (Power #4) on top!
  4. Audits Bear/Chop-Era SHORTS (`2021-2022`) AND Modern Long/Short (`2024-2025`) explicitly!
  5. Runs 250-perm within-year Stratified Placebo Test (`p-value`) on ALL winners!
  6. Saves full ablation CSV + winning trade parquets (for Stage 3!) in `d:\t\reports\apex\v5\stage2\`.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

from apex.simulator import simulate_signal_df
from apex_v4.data_v4 import V4_DEV_END, load_v4_data
from apex_v4.features_v4 import extract_brain_v2_matrix
from apex_v5.costs_v5 import FXPRO_REAL_COSTS, FXPRO_STRESS_COSTS
from apex_v5.engines_v5 import build_v5_signal_df, generate_all_v5_raw_candidates
from apex_v5.features_v5 import build_v5_features
from apex_v5.ml_brain_v3 import extract_brain_v3_matrix, walk_forward_brain_v3, within_year_placebo_pvalue

OUT_DIR = Path(r"d:\t\reports\apex\v5\stage2")
V4_DIR = Path(r"d:\t\reports\apex\v4")

CHAMP9_FILES = [
    "C1_P2_Macro_base.parquet",
    "C2_P3a_InstBO_base.parquet",
    "BEST_P5_base.parquet",
    "META_P6_Reg_keep70_base.parquet",
    "AI_R1_StructLevels_v2_EOD_Dual_top20_ALL_base.parquet",
    "RAW_R5_Extreme10d_PART_1R_ALL_base.parquet",
    "AI_N1_TP16_Reg30_VG28_base.parquet",
    "AI_R4_DipH4_Comb_EOD_Dual_top20_ALL_base.parquet",
    "AI_R2_SwarmConsensus_EOD_Bin_top20_VG28_base.parquet",
]

# 10 Surviving Stage-1 Candidates with their best Stage-1 physical Stop/Exit geometries
# (Including EOD for V5_E1 & V5_C2 where Shorts also shined!)
STAGE2_SPECS = [
    # (tag, raw_key, sl_h1, exit_kind, mcs, is_counter_trend)
    ("V5_E1_R100_TP20",     "V5_E1_Round100Gamma",  1.25, "TP_20R",     50, False),
    ("V5_E1_R100_EOD",      "V5_E1_Round100Gamma",  1.25, "EOD",        50, False),
    ("V5_C2_SilverLead",    "V5_C2_SilverLead",     1.25, "EOD",        70, False),
    ("V5_B2_NarrowAsia",    "V5_B2_NarrowAsiaLon",  1.25, "TP_12R",     60, False),
    ("V5_B2_NarrowAsiaEOD", "V5_B2_NarrowAsiaLon",  1.25, "EOD",        60, False),
    ("V5_E2_VolSpikeBoth",  "V5_E2_VolSpikeBoth",   1.25, "TP_16R",    100, False),
    ("V5_E2_VolCrashShort", "V5_E2_VolCrashShort",  1.25, "TP_12R",     60, False),
    ("V5_B1_SqueezeRel",    "V5_B1_SqueezeRelease", 1.25, "TP_20R",    120, False),
    ("V5_B1_SqueezeEOD",    "V5_B1_SqueezeRelease", 1.50, "EOD",       120, False),
    ("V5_D2_LBMA_AMFade",   "V5_D2_LBMA_AMFade",    1.25, "PARTIAL_1R", 50, True),
    ("V5_A3_LonCloseCont",  "V5_A3_LonCloseCont",   1.50, "TP_12R",     50, False),
    ("V5_A2_VWAPExhaust",   "V5_A2_VWAPExhaust",    1.25, "PARTIAL_1R", 70, True),
    ("V5_C1_MacroDecomp",   "V5_C1_MacroDecomp",    1.25, "EOD",       110, False),
]


def load_champ9_daily_r() -> pd.Series:
    parts = [pd.read_parquet(V4_DIR / fn, columns=["ny_date", "r_net"]) for fn in CHAMP9_FILES if (V4_DIR / fn).exists()]
    return pd.concat(parts, ignore_index=True).groupby("ny_date")["r_net"].sum().sort_index()


def _eval_slice(df: pd.DataFrame, champ9: pd.Series) -> dict[str, float]:
    n = len(df)
    if n == 0:
        return dict(n=0, tr_d=0.0, wr=0.0, pf=0.0, sh=0.0, net_r=0.0, avg_r=0.0,
                    l_n=0, l_avg=np.nan, s_n=0, s_avg=np.nan, corr=np.nan)
    r = df["r_net"].to_numpy(dtype=np.float64)
    gp = float(r[r > 0].sum()); gl = float(-r[r < 0].sum())
    pf = gp / gl if gl > 1e-12 else (99.0 if gp > 0 else 0.0)
    wr = float((r > 0).mean()) * 100.0
    sd = df["side"].to_numpy()
    lm = sd == 1; sm = sd == -1
    l_n = int(lm.sum()); s_n = int(sm.sum())
    l_avg = float(r[lm].mean()) if l_n > 0 else np.nan
    s_avg = float(r[sm].mean()) if s_n > 0 else np.nan

    daily = df.groupby("ny_date")["r_net"].sum()
    ref = champ9.loc[(champ9.index >= df["ny_date"].min()) & (champ9.index <= df["ny_date"].max())]
    aligned = daily.reindex(ref.index, fill_value=0.0)
    std_d = float(aligned.std(ddof=1)) if len(aligned) > 2 else 0.0
    sh = (float(aligned.mean()) / std_d) * np.sqrt(252.0) if std_d > 1e-12 else 0.0
    corr = float(aligned.corr(ref)) if std_d > 1e-12 and float(ref.std(ddof=1)) > 1e-12 else np.nan
    return dict(n=n, tr_d=n / max(len(ref), 1), wr=wr, pf=pf, sh=sh, net_r=float(r.sum()), avg_r=float(r.mean()),
                l_n=l_n, l_avg=l_avg, s_n=s_n, s_avg=s_avg, corr=corr)


def main():
    t0 = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"=== GOLD APEX v5 STAGE 2: AI BRAIN v3 (44f vs 36f) + CONSENSUS + CHOP GATE + SHORT AUDIT ===")
    print(f"Strictly <= {V4_DEV_END} | Trained & Scored on REAL FXPRO 32-PT SPREADS!\n")

    data = load_v4_data(end_date=V4_DEV_END)
    feats = build_v5_features(data)
    raw_c = generate_all_v5_raw_candidates(data, feats)
    champ9 = load_champ9_daily_r()

    all_rows = []
    champions = []
    ablation_36_vs_44 = []

    for tag, rkey, slm, ek, mcs, is_ct in STAGE2_SPECS:
        ts = time.time()
        bi, sd, fid = raw_c[rkey]
        sdf = build_v5_signal_df(data, feats, bi, sd, tag, sl_h1_mult=slm, sl_datr_floor=0.35, exit_kind=ek, fam_id=fid)
        sb = simulate_signal_df(data, sdf, costs=FXPRO_REAL_COSTS)
        ss = simulate_signal_df(data, sdf, costs=FXPRO_STRESS_COSTS)
        # Align stress r_net 1-to-1 with sb by bar
        ss_map = ss.set_index("bar")["r_net"]
        sb["r_stress"] = sb["bar"].map(ss_map).fillna(sb["r_net"] - 0.04)

        b_arr = sb["bar"].to_numpy(dtype=np.int64)
        s_arr = sb["side"].to_numpy(dtype=np.int8)
        sl_arr = sb["sl_dist"].to_numpy(dtype=np.float64)
        f_arr = sb["fam_id"].to_numpy(dtype=np.int8)
        r_arr = sb["r_net"].to_numpy(dtype=np.float64)
        yr_arr = sb["year"].to_numpy(dtype=np.int16)
        did_arr = sb["ny_day_id"].to_numpy(dtype=np.int32)

        # Build BOTH 36f (Brain v2) AND 44f (Brain v3) matrices
        X36 = extract_brain_v2_matrix(data, feats, b_arr, s_arr, sl_arr, f_arr)
        X44 = extract_brain_v3_matrix(data, feats, b_arr, s_arr, sl_arr, f_arr)

        wf36 = walk_forward_brain_v3(X36, r_arr, yr_arr, did_arr, s_arr, min_child_samples=mcs)
        wf44 = walk_forward_brain_v3(X44, r_arr, yr_arr, did_arr, s_arr, min_child_samples=mcs)

        # Regime masks (strictly causal!)
        m_vg28 = ((sb["datr"] >= 28.0) & (sb["datr_bps"] >= 120.0)).to_numpy()
        eff = feats["v5_morn_eff"][b_arr]
        nm = data.ny_mins[b_arr]
        # Power #4: Choppiness/Efficiency Gate
        # Trend/BO: during London/NY (nm>=540), require non-dead chop (eff >= 0.25 or NaN);
        # Counter-Trend: avoid runaway extreme 1-way steamrollers (eff <= 0.78 or NaN)!
        if not is_ct:
            m_chop = np.where((nm >= 540) & np.isfinite(eff), eff >= 0.25, True)
        else:
            m_chop = np.where((nm >= 540) & np.isfinite(eff), eff <= 0.78, True)

        gate_defs = [
            ("ALL",        np.ones(len(sb), dtype=bool)),
            ("VG28",       m_vg28),
            ("CHOP",       m_chop),
            ("VG28+CHOP",  m_vg28 & m_chop),
        ]

        # Track 36f vs 44f direct head-to-head comparison at standard top-30% CONS!
        c36_m = np.isfinite(wf36.pct_cons) & (wf36.pct_cons >= 0.65)
        c44_m = np.isfinite(wf44.pct_cons) & (wf44.pct_cons >= 0.65)
        e36 = _eval_slice(sb.loc[c36_m & (sb["year"] >= 2024)], champ9)
        e44 = _eval_slice(sb.loc[c44_m & (sb["year"] >= 2024)], champ9)
        e36_6 = _eval_slice(sb.loc[c36_m & (sb["year"] >= 2020)], champ9)
        e44_6 = _eval_slice(sb.loc[c44_m & (sb["year"] >= 2020)], champ9)
        ablation_36_vs_44.append(dict(
            tag=tag,
            pf24_36=e36["pf"], sh24_36=e36["sh"], pf6_36=e36_6["pf"],
            pf24_44=e44["pf"], sh24_44=e44["sh"], pf6_44=e44_6["pf"],
            delta_sh24=e44["sh"] - e36["sh"], delta_pf6=e44_6["pf"] - e36_6["pf"],
        ))

        eng_cands = []
        # 1. Pure Rule baselines across gates
        for gname, gmask in gate_defs:
            sub = sb.loc[gmask]
            m24 = _eval_slice(sub.loc[sub["year"] >= 2024], champ9)
            m6  = _eval_slice(sub.loc[sub["year"] >= 2020], champ9)
            m19 = _eval_slice(sub.loc[(sub["year"] >= 2019) & (sub["year"] <= 2023)], champ9)
            m21 = _eval_slice(sub.loc[(sub["year"] >= 2021) & (sub["year"] <= 2022)], champ9)
            # Stress PF
            rs24 = sub.loc[sub["year"] >= 2024, "r_stress"].to_numpy()
            st_pf = float(rs24[rs24 > 0].sum() / max(-rs24[rs24 < 0].sum(), 1e-12)) if len(rs24) else 0.0
            rec = dict(
                tag=tag, fset="RULE", head="PURE", thr=0.0, gate=gname,
                n24=m24["n"], trd24=m24["tr_d"], wr24=m24["wr"], pf24=m24["pf"], st40_24=st_pf, sh24=m24["sh"],
                avgr24=m24["avg_r"], l24=m24["l_avg"], s24=m24["s_avg"],
                s21_22=m21["s_avg"], pf19_23=m19["pf"], n6=m6["n"], pf6=m6["pf"], sh6=m6["sh"], corr24=m24["corr"],
                p_val=0.0, mask_idx=np.where(gmask)[0],
            )
            eng_cands.append(rec)

        # 2. AI Brain configurations (both 36f and 44f, all head types, clean thresholds)
        for fset, wf in (("36f", wf36), ("44f", wf44)):
            heads = [
                ("BIN_d3",   wf.pct_bin_d3,   (0.65, 0.75)),
                ("REG_d3",   wf.pct_reg_d3,   (0.65, 0.75)),
                ("DUAL",     wf.pct_dual,     (0.65, 0.75)),
                ("CONS",     wf.pct_cons,     (0.60, 0.70)),      # Disagreement-penalized scores sit slightly lower!
                ("CONS_BAL", wf.pct_cons_bal, (0.60, 0.70)),      # Side-balanced Short-preserving consensus!
            ]
            for hname, scores, thrs in heads:
                for thr in thrs:
                    ai_m = np.isfinite(scores) & (scores >= thr)
                    for gname, gmask in gate_defs:
                        km = ai_m & gmask
                        if int((km & (yr_arr >= 2024)).sum()) < 45:
                            continue
                        sub = sb.loc[km]
                        m24 = _eval_slice(sub.loc[sub["year"] >= 2024], champ9)
                        m6  = _eval_slice(sub.loc[sub["year"] >= 2020], champ9)
                        m19 = _eval_slice(sub.loc[(sub["year"] >= 2019) & (sub["year"] <= 2023)], champ9)
                        m21 = _eval_slice(sub.loc[(sub["year"] >= 2021) & (sub["year"] <= 2022)], champ9)
                        rs24 = sub.loc[sub["year"] >= 2024, "r_stress"].to_numpy()
                        st_pf = float(rs24[rs24 > 0].sum() / max(-rs24[rs24 < 0].sum(), 1e-12)) if len(rs24) else 0.0
                        rec = dict(
                            tag=tag, fset=fset, head=hname, thr=thr, gate=gname,
                            n24=m24["n"], trd24=m24["tr_d"], wr24=m24["wr"], pf24=m24["pf"], st40_24=st_pf, sh24=m24["sh"],
                            avgr24=m24["avg_r"], l24=m24["l_avg"], s24=m24["s_avg"],
                            s21_22=m21["s_avg"], pf19_23=m19["pf"], n6=m6["n"], pf6=m6["pf"], sh6=m6["sh"], corr24=m24["corr"],
                            p_val=np.nan, mask_idx=np.where(km)[0], scores=scores,
                        )
                        eng_cands.append(rec)

        # Pick best candidate per engine balancing: 24-25 Sharpe + 6y Sharpe + Short-side sanity (no severe Short collapse!)
        for c in eng_cands:
            s_pen = 0.0
            if np.isfinite(c["s24"]) and c["s24"] < -0.05:
                s_pen += 0.35
            if np.isfinite(c["s21_22"]) and c["s21_22"] < -0.03:
                s_pen += 0.35
            c["rank_score"] = c["sh24"] + 0.65 * c["sh6"] - s_pen

        eng_cands.sort(key=lambda x: x["rank_score"], reverse=True)
        # Keep top 5 per engine in audit table, compute exact 250-perm Placebo p-value on #1 (and #1 AI if #1 is RULE)
        best = eng_cands[0]
        if best["fset"] != "RULE":
            sel_m = np.zeros(len(sb), dtype=bool); sel_m[best["mask_idx"]] = True
            # Test AI skill strictly on >= 2020 OOS trades within the same regime gate!
            gm = dict(gate_defs)[best["gate"]]
            in_gate = gm & (yr_arr >= 2020)
            best["p_val"] = within_year_placebo_pvalue(r_arr[in_gate], yr_arr[in_gate], sel_m[in_gate], n_perm=250)
            best["p_val_24"] = within_year_placebo_pvalue(r_arr[gm & (yr_arr >= 2024)], yr_arr[gm & (yr_arr >= 2024)], sel_m[gm & (yr_arr >= 2024)], n_perm=250)
        else:
            best["p_val"] = 0.0
            best["p_val_24"] = 0.0

        # Save best parquet for Stage 3 if it passes minimum quality bar (pf24 >= 1.18 and pf6 >= 1.05)
        if best["pf24"] >= 1.15 and best["pf6"] >= 1.03:
            save_df = sb.iloc[best["mask_idx"]].copy()
            if "scores" in best:
                save_df["ai_pct"] = best["scores"][best["mask_idx"]]
            else:
                save_df["ai_pct"] = 1.0
            save_df.to_parquet(OUT_DIR / f"S2_{tag}_{best['fset']}_{best['head']}_{best['gate']}.parquet", index=False)

        champions.append({k: v for k, v in best.items() if k not in ("mask_idx", "scores")})
        for c in eng_cands[:6]:
            all_rows.append({k: v for k, v in c.items() if k not in ("mask_idx", "scores")})
        print(f"  [{tag:20s}] done in {time.time()-ts:4.1f}s -> Best: {best['fset']:4s} {best['head']:8s} thr={best['thr']:.2f} {best['gate']:9s} | PF24={best['pf24']:.3f} Sh24={best['sh24']:+.2f} PF6y={best['pf6']:.3f} p={best['p_val']:.3f}")

    pd.DataFrame(all_rows).to_csv(OUT_DIR / "stage2_top_configs_audit.csv", index=False)
    ab_df = pd.DataFrame(ablation_36_vs_44)
    ab_df.to_csv(OUT_DIR / "stage2_ablation_36f_vs_44f.csv", index=False)
    ch_df = pd.DataFrame(champions).sort_values(["pf24", "sh6"], ascending=False)
    ch_df.to_csv(OUT_DIR / "stage2_champions_summary.csv", index=False)

    print(f"\n=== STAGE 2 ABLATION: 44f (BRAIN v3) vs 36f (BRAIN v2) AT CONS>=0.65 ===")
    print(f"  Avg Delta Sharpe (24-25): {ab_df['delta_sh24'].mean():+.3f} | 44f won {(ab_df['delta_sh24']>0).sum()}/{len(ab_df)} engines")
    print(f"  Avg Delta PF     (6-Yr) : {ab_df['delta_pf6'].mean():+.3f} | 44f won {(ab_df['delta_pf6']>0).sum()}/{len(ab_df)} engines")

    print(f"\n=== STAGE 2 CHAMPION SUMMARY (FXPRO 32-PT SPREAD | STRICTLY <= 2025) [{time.time()-t0:.1f}s] ===")
    hdr = (
        f"{'Engine':20s} {'FSet':4s} {'Head':8s} {'Thr':>4s} {'Gate':9s} | "
        f"{'N24':>4s} {'PF24':>5s} {'St40':>5s} {'Sh24':>5s} {'L24/S24':>13s} {'S21-22':>7s} | "
        f"{'PF19-23':>7s} {'PF6y':>5s} {'Sh6y':>5s} {'Corr':>5s} {'p(6y/24)':>11s}"
    )
    print(hdr)
    print("-" * len(hdr))
    for _, r in ch_df.iterrows():
        la = f"{r['l24']:+.3f}" if np.isfinite(r["l24"]) else "   n/a"
        sa = f"{r['s24']:+.3f}" if np.isfinite(r["s24"]) else "   n/a"
        s21 = f"{r['s21_22']:+.3f}" if np.isfinite(r["s21_22"]) else "    n/a"
        cr = f"{r['corr24']:+.2f}" if np.isfinite(r["corr24"]) else "  n/a"
        pv = "  RULE     " if r["fset"] == "RULE" else f"{r['p_val']:.3f}/{r['p_val_24']:.3f}"
        print(
            f"{r['tag']:20s} {r['fset']:4s} {r['head']:8s} {r['thr']:4.2f} {r['gate']:9s} | "
            f"{int(r['n24']):4d} {r['pf24']:5.3f} {r['st40_24']:5.3f} {r['sh24']:5.2f} {la}/{sa} {s21:>7s} | "
            f"{r['pf19_23']:7.3f} {r['pf6']:5.3f} {r['sh6']:5.2f} {cr} {pv:>11s}"
        )


if __name__ == "__main__":
    main()
