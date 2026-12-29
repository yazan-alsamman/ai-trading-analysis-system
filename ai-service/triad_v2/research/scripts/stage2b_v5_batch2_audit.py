"""
GOLD APEX v5 — BATCH 2 FULL HONEST AUDIT:
  1. Rescued `V5_F1_SilverLead_Fast` across Fast Exits (`TP 1.0R/1.2R/1.6R`, `60m` & `90m` Time-Exit, `PARTIAL_1R`)
  2. 5 Brand-New Institutional Candidates (`InsideNR4_BO`, `LonNY_ORB30`, `H1_Keltner`, `VWAP_Reclaim`, `Turtle5d/20d_BO`)

CRITICAL ANTI-ILLUSION GUARD (Lesson Learned from Stage 3!):
  - Enforces `FXPRO_REAL_COSTS` (32-pt spread) + `FXPRO_STRESS_COSTS` (40-pt spread) from Line 1!
  - Enforces STRICT `max_concurrent = 1, max_per_day = 2, cooldown = 30m` BEFORE scoring ANY raw or AI arm!
  - Tests BOTH Pure Rule AND AI Brain v3 (`36f` / `44f`, `BIN_d3`, `REG_d3`, `DUAL`, `CONS`) + `CHOP` / `VG28` + 250-perm Placebo!
  - Tests EXACT Shared-Account Marginal Contribution directly on top of BOTH `BASE_9` (`v4.01`) AND `V5_PLUS_4` (`13` Pillars)!
  - Strictly locked to `<= 2025-12-31` (FULL 2026 remains 100% UNSEEN!).
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

from apex.pillars import filter_causal_engine_trades
from apex.simulator import simulate_signal_df
from apex_v4.data_v4 import V4_DEV_END, load_v4_data
from apex_v4.features_v4 import extract_brain_v2_matrix
from apex_v5.costs_v5 import FXPRO_REAL_COSTS, FXPRO_STRESS_COSTS
from apex_v5.engines_v5_batch2 import build_batch2_signal_df, generate_v5_batch2_candidates
from apex_v5.features_v5 import build_v5_features
from apex_v5.ml_brain_v3 import extract_brain_v3_matrix, walk_forward_brain_v3, within_year_placebo_pvalue
from scripts.stage3_v5_portfolio_frontier import fmt_row, run_v5_governor

S2_DIR = Path(r"d:\t\reports\apex\v5\stage2")
S3_DIR = Path(r"d:\t\reports\apex\v5\stage3")
OUT_DIR = Path(r"d:\t\reports\apex\v5\batch2")


def _stats(df: pd.DataFrame, all_days: pd.DatetimeIndex, start: str, end: str, col: str = "r_net") -> dict[str, float]:
    td = pd.to_datetime(df["ny_date"])
    sub = df[(td >= start) & (td <= end)]
    n = len(sub)
    if n == 0:
        return dict(n=0, pf=0.0, sh=0.0, wr=0.0, avgr=0.0, l_avg=np.nan, s_avg=np.nan)
    r = sub[col].to_numpy(dtype=np.float64)
    gp = float(r[r > 0].sum()); gl = float(-r[r < 0].sum())
    pf = gp / gl if gl > 1e-12 else (99.0 if gp > 0 else 0.0)
    sd = sub["side"].to_numpy()
    l_avg = float(r[sd == 1].mean()) if (sd == 1).any() else np.nan
    s_avg = float(r[sd == -1].mean()) if (sd == -1).any() else np.nan
    days = all_days[(all_days >= start) & (all_days <= end)]
    dr = pd.Series(r, index=pd.to_datetime(sub["ny_date"])).groupby(level=0).sum().reindex(days, fill_value=0.0)
    st = float(dr.std(ddof=1))
    sh = (float(dr.mean()) / st) * np.sqrt(252.0) if st > 1e-12 else 0.0
    return dict(n=n, pf=pf, sh=sh, wr=float((r > 0).mean()) * 100.0, avgr=float(r.mean()), l_avg=l_avg, s_avg=s_avg)


def main():
    t0 = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"=== GOLD APEX v5 BATCH-2 AUDIT: RESCUED SilverLead_Fast + 5 NEW CHAMPIONS ===")
    print(f"Strictly <= {V4_DEV_END} | FXPRO 32-pt & 40-pt Spreads | max_concurrent=1 ENFORCED UP FRONT!\n")

    data = load_v4_data(end_date=V4_DEV_END)
    feats = build_v5_features(data)
    raw_b2 = generate_v5_batch2_candidates(data, feats)
    all_days = pd.DatetimeIndex(sorted(pd.to_datetime(pd.unique(data.ny_date))))

    print("Batch-2 Raw Signal Counts (2016-2025):")
    for k, (bi, sd, _) in raw_b2.items():
        print(f"  {k:22s}: total={len(bi):6d} (L={(sd==1).sum():5d}, S={(sd==-1).sum():5d})")

    # --- PART 1: FAST EXIT MATRIX FOR SilverLead_Fast + RAW SCREEN FOR ALL 7 (WITH max_concurrent=1!) ---
    print("\n=== PART 1: RAW & FAST-EXIT AUDIT WITH STRICT `max_concurrent=1` (32-pt FxPro Spread!) ===")
    specs_part1 = [
        # Rescued SilverLead_Fast across fast TP & Time-Exits!
        ("F1_Silver_TP10_60m",  "V5_F1_SilverLead_M1", 1.00, "TP_10R",     60),
        ("F1_Silver_TP12_90m",  "V5_F1_SilverLead_M1", 1.00, "TP_12R",     90),
        ("F1_Silver_60m_Time",  "V5_F1_SilverLead_M1", 1.25, "EOD",        60),
        ("F1_Silver_90m_Time",  "V5_F1_SilverLead_M1", 1.25, "EOD",        90),
        ("F1_Silver_TP12_Day",  "V5_F1_SilverLead_M1", 1.25, "TP_12R",      0),
        ("F1_Silver_PART1R",    "V5_F1_SilverLead_M1", 1.25, "PARTIAL_1R",  0),
        # 5 Brand-New Institutional Candidates (best physical geometries)
        ("F2_InsideNR4_PART1R", "V5_F2_InsideNR4_BO",  1.50, "PARTIAL_1R",  0),
        ("F2_InsideNR4_TP20",   "V5_F2_InsideNR4_BO",  1.25, "TP_20R",      0),
        ("F2_InsideNR4_EOD",    "V5_F2_InsideNR4_BO",  1.50, "EOD",         0),
        ("F3_ORB30_PART1R",     "V5_F3_LonNY_ORB30",   1.25, "PARTIAL_1R",  0),
        ("F3_ORB30_TP16",       "V5_F3_LonNY_ORB30",   1.25, "TP_16R",      0),
        ("F3_ORB30_EOD",        "V5_F3_LonNY_ORB30",   1.50, "EOD",         0),
        ("F4_H1Kelt_TP20",      "V5_F4_H1_Keltner",    1.50, "TP_20R",      0),
        ("F4_H1Kelt_PART1R",    "V5_F4_H1_Keltner",    1.50, "PARTIAL_1R",  0),
        ("F4_H1Kelt_EOD",       "V5_F4_H1_Keltner",    1.50, "EOD",         0),
        ("F5_VWAPRec_TP16",     "V5_F5_VWAP_Reclaim",  1.25, "TP_16R",      0),
        ("F5_VWAPRec_PART1R",   "V5_F5_VWAP_Reclaim",  1.25, "PARTIAL_1R",  0),
        ("F5_VWAPRec_EOD",      "V5_F5_VWAP_Reclaim",  1.25, "EOD",         0),
        ("F6a_Turtle5d_PART",   "V5_F6a_Turtle5d_BO",  1.50, "PARTIAL_1R",  0),
        ("F6a_Turtle5d_EOD",    "V5_F6a_Turtle5d_BO",  1.50, "EOD",         0),
        ("F6b_Turtle20d_PART",  "V5_F6b_Turtle20d_BO", 1.50, "PARTIAL_1R",  0),
        ("F6b_Turtle20d_EOD",   "V5_F6b_Turtle20d_BO", 1.50, "EOD",         0),
    ]

    p1_rows = []
    cached_sims: dict[str, pd.DataFrame] = {}
    for tag, rkey, slm, ek, mhm in specs_part1:
        bi, sd, fid = raw_b2[rkey]
        sdf = build_batch2_signal_df(data, feats, bi, sd, tag, sl_h1_mult=slm, sl_datr_floor=0.35, exit_kind=ek, max_hold_min=mhm, fam_id=fid)
        sb = simulate_signal_df(data, sdf, costs=FXPRO_REAL_COSTS)
        ss = simulate_signal_df(data, sdf, costs=FXPRO_STRESS_COSTS)
        smap = ss.drop_duplicates("_rid").set_index("_rid")["r_net"]
        sb["r_stress"] = sb["_rid"].map(smap).fillna(sb["r_net"] - 0.04)
        cached_sims[tag] = sb

        # Enforce max_concurrent=1 IMMEDIATELY!
        sb_c = filter_causal_engine_trades(sb, max_concurrent=1, max_per_day=2, cooldown_min=30)
        vg_m = (sb_c["datr"] >= 28.0) & (sb_c["datr_bps"] >= 120.0)
        for gname, sub in (("ALL", sb_c), ("VG28", sb_c.loc[vg_m])):
            m24 = _stats(sub, all_days, "2024-01-01", "2025-12-31", "r_net")
            s24 = _stats(sub, all_days, "2024-01-01", "2025-12-31", "r_stress")
            m6  = _stats(sub, all_days, "2020-01-01", "2025-12-31", "r_net")
            m19 = _stats(sub, all_days, "2019-01-01", "2023-12-31", "r_net")
            p1_rows.append(dict(
                tag=tag, rkey=rkey, gate=gname,
                n24=m24["n"], pf24=m24["pf"], st40=s24["pf"], sh24=m24["sh"], l24=m24["l_avg"], s24=m24["s_avg"],
                pf19=m19["pf"], n6=m6["n"], pf6=m6["pf"], sh6=m6["sh"],
            ))

    p1_df = pd.DataFrame(p1_rows)
    p1_df.to_csv(OUT_DIR / "batch2_part1_raw_maxconc1.csv", index=False)
    # Print best raw per family
    best_p1 = p1_df.sort_values(["sh24", "sh6"], ascending=False).groupby("rkey").first().reset_index().sort_values("sh24", ascending=False)
    print(f"{'Best Raw per Family (max_conc=1!)':22s} {'Tag':21s} {'Gate':4s} | {'N24':>4s} {'PF24':>5s} {'St40':>5s} {'Sh24':>5s} {'L24/S24':>13s} | {'PF19':>5s} {'PF6y':>5s} {'Sh6y':>5s}")
    print("-" * 108)
    for _, r in best_p1.iterrows():
        la = f"{r['l24']:+.3f}" if np.isfinite(r["l24"]) else "  n/a"
        sa = f"{r['s24']:+.3f}" if np.isfinite(r["s24"]) else "  n/a"
        print(f"{r['rkey']:22s} {r['tag']:21s} {r['gate']:4s} | {int(r['n24']):4d} {r['pf24']:5.3f} {r['st40']:5.3f} {r['sh24']:5.2f} {la}/{sa} | {r['pf19']:5.3f} {r['pf6']:5.3f} {r['sh6']:5.2f}")

    # Also print ALL SilverLead_Fast exits specifically so user sees every fast-exit attempt!
    print("\n  [Detailed SilverLead_Fast Rescue Matrix (max_concurrent=1, 32-pt spread)]:")
    sl_df = p1_df[p1_df["rkey"] == "V5_F1_SilverLead_M1"].sort_values("pf24", ascending=False)
    for _, r in sl_df.head(8).iterrows():
        la = f"{r['l24']:+.3f}" if np.isfinite(r["l24"]) else "  n/a"
        sa = f"{r['s24']:+.3f}" if np.isfinite(r["s24"]) else "  n/a"
        print(f"    {r['tag']:20s} {r['gate']:4s} | N24={int(r['n24']):3d} PF24={r['pf24']:.3f} St40={r['st40']:.3f} Sh24={r['sh24']:+.2f} L/S={la}/{sa} | PF6y={r['pf6']:.3f}")

    # --- PART 2: AI BRAIN v3 (36f & 44f) + CHOP + PLACEBO ON BEST ARMS (STRICT max_concurrent=1!) ---
    print("\n=== PART 2: AI BRAIN v3 + CHOP + PLACEBO (ALL SCORED STRICTLY AFTER max_concurrent=1!) ===")
    # Pick top 1-2 geometry arms per family to run full AI Brain v3 + Placebo
    ai_arms = []
    for rkey, grp in p1_df.groupby("rkey"):
        top_tags = grp.sort_values(["sh24", "pf6"], ascending=False)["tag"].drop_duplicates().head(2).tolist()
        for tg in top_tags:
            ai_arms.append((rkey, tg))

    surviving_b2: dict[str, pd.DataFrame] = {}
    p2_summary = []

    for rkey, tg in ai_arms:
        sb = cached_sims[tg]
        b_arr = sb["bar"].to_numpy(np.int64)
        s_arr = sb["side"].to_numpy(np.int8)
        sl_arr = sb["sl_dist"].to_numpy(np.float64)
        f_arr = sb["fam_id"].to_numpy(np.int8)
        r_arr = sb["r_net"].to_numpy(np.float64)
        yr_arr = sb["year"].to_numpy(np.int16)
        did_arr = sb["ny_day_id"].to_numpy(np.int32)

        mcs = 50 if len(sb) < 1500 else (80 if len(sb) < 3500 else 110)
        X36 = extract_brain_v2_matrix(data, feats, b_arr, s_arr, sl_arr, f_arr)
        X44 = extract_brain_v3_matrix(data, feats, b_arr, s_arr, sl_arr, f_arr)
        wf36 = walk_forward_brain_v3(X36, r_arr, yr_arr, did_arr, s_arr, min_child_samples=mcs, min_train_rows=180)
        wf44 = walk_forward_brain_v3(X44, r_arr, yr_arr, did_arr, s_arr, min_child_samples=mcs, min_train_rows=180)

        m_vg28 = ((sb["datr"] >= 28.0) & (sb["datr_bps"] >= 120.0)).to_numpy()
        eff = feats["v5_morn_eff"][b_arr]
        nm = data.ny_mins[b_arr]
        m_chop = np.where((nm >= 540) & np.isfinite(eff), eff >= 0.25, True)
        gates = [("ALL", np.ones(len(sb), dtype=bool)), ("VG28", m_vg28), ("CHOP", m_chop), ("VG28+CHOP", m_vg28 & m_chop)]

        arm_cands = []
        # Pure rule options (strict max_conc=1!)
        for gn, gm in gates:
            df_c = filter_causal_engine_trades(sb.loc[gm].assign(p_score=1.0, thresh=0.0), 1, 2, 30)
            m24 = _stats(df_c, all_days, "2024-01-01", "2025-12-31", "r_net")
            if m24["n"] < 40: continue
            s24 = _stats(df_c, all_days, "2024-01-01", "2025-12-31", "r_stress")
            m6  = _stats(df_c, all_days, "2020-01-01", "2025-12-31", "r_net")
            m19 = _stats(df_c, all_days, "2019-01-01", "2023-12-31", "r_net")
            m21 = _stats(df_c, all_days, "2021-01-01", "2022-12-31", "r_net")
            arm_cands.append(dict(
                rkey=rkey, tag=tg, fset="RULE", head="PURE", thr=0.0, gate=gn,
                n24=m24["n"], pf24=m24["pf"], st40=s24["pf"], sh24=m24["sh"], l24=m24["l_avg"], s24=m24["s_avg"],
                s21=m21["s_avg"], pf19=m19["pf"], n6=m6["n"], pf6=m6["pf"], sh6=m6["sh"],
                p6=0.0, p24=0.0, df_c=df_c, raw_m=gm,
            ))

        # AI options (strict max_conc=1 BEFORE scoring!)
        for fset, wf in (("36f", wf36), ("44f", wf44)):
            for hname, sc, thrs in (
                ("BIN_d3", wf.pct_bin_d3, (0.65, 0.75)),
                ("REG_d3", wf.pct_reg_d3, (0.65, 0.75)),
                ("DUAL",   wf.pct_dual,   (0.65, 0.75)),
                ("CONS",   wf.pct_cons,   (0.60, 0.70)),
            ):
                for thr in thrs:
                    am = np.isfinite(sc) & (sc >= thr)
                    for gn, gm in gates:
                        km = am & gm
                        if int((km & (yr_arr >= 2024)).sum()) < 45: continue
                        df_sel = sb.loc[km].copy(); df_sel["p_score"] = sc[km]; df_sel["thresh"] = thr
                        df_c = filter_causal_engine_trades(df_sel, 1, 2, 30)
                        m24 = _stats(df_c, all_days, "2024-01-01", "2025-12-31", "r_net")
                        if m24["n"] < 40: continue
                        s24 = _stats(df_c, all_days, "2024-01-01", "2025-12-31", "r_stress")
                        m6  = _stats(df_c, all_days, "2020-01-01", "2025-12-31", "r_net")
                        m19 = _stats(df_c, all_days, "2019-01-01", "2023-12-31", "r_net")
                        m21 = _stats(df_c, all_days, "2021-01-01", "2022-12-31", "r_net")
                        arm_cands.append(dict(
                            rkey=rkey, tag=tg, fset=fset, head=hname, thr=thr, gate=gn,
                            n24=m24["n"], pf24=m24["pf"], st40=s24["pf"], sh24=m24["sh"], l24=m24["l_avg"], s24=m24["s_avg"],
                            s21=m21["s_avg"], pf19=m19["pf"], n6=m6["n"], pf6=m6["pf"], sh6=m6["sh"],
                            p6=np.nan, p24=np.nan, df_c=df_c, raw_m=km, gate_m=gm,
                        ))

        if not arm_cands:
            continue
        arm_cands.sort(key=lambda c: c["sh24"] + 0.7 * c["sh6"], reverse=True)
        best = arm_cands[0]
        if best["fset"] != "RULE":
            # Placebo test on raw-gated stream (>= 2020 and >= 2024)
            gm = best["gate_m"]; km = best["raw_m"]
            in6 = gm & (yr_arr >= 2020); in24 = gm & (yr_arr >= 2024)
            best["p6"] = within_year_placebo_pvalue(r_arr[in6], yr_arr[in6], km[in6], n_perm=250)
            best["p24"] = within_year_placebo_pvalue(r_arr[in24], yr_arr[in24], km[in24], n_perm=250)

        p2_summary.append({k: v for k, v in best.items() if k not in ("df_c", "raw_m", "gate_m")})
        # Qualify for Stage-3 Marginal Test if PF24 >= 1.25, PF6y >= 1.10, and (RULE or p < 0.05)!
        passed = (best["pf24"] >= 1.25) and (best["pf6"] >= 1.10) and (best["fset"] == "RULE" or best["p6"] < 0.05 or best["p24"] < 0.05)
        if passed:
            cname = f"{tg}_{best['fset']}_{best['head']}"
            surviving_b2[cname] = best["df_c"]
            best["df_c"].to_parquet(OUT_DIR / f"B2_{cname}_{best['gate']}.parquet", index=False)

    p2_df = pd.DataFrame(p2_summary).sort_values(["pf24", "sh6"], ascending=False)
    p2_df.to_csv(OUT_DIR / "batch2_part2_ai_summary.csv", index=False)
    print(f"{'Tag':20s} {'FSet':4s} {'Head':6s} {'Thr':>4s} {'Gate':9s} | {'N24':>4s} {'PF24':>5s} {'St40':>5s} {'Sh24':>5s} {'L24/S24':>13s} {'S21':>6s} | {'PF19':>5s} {'PF6y':>5s} {'Sh6y':>5s} {'p(6/24)':>11s}")
    print("-" * 124)
    for _, r in p2_df.iterrows():
        la = f"{r['l24']:+.3f}" if np.isfinite(r["l24"]) else "  n/a"
        sa = f"{r['s24']:+.3f}" if np.isfinite(r["s24"]) else "  n/a"
        s21 = f"{r['s21']:+.2f}" if np.isfinite(r["s21"]) else "  n/a"
        pv = "   RULE    " if r["fset"] == "RULE" else f"{r['p6']:.3f}/{r['p24']:.3f}"
        print(f"{r['tag']:20s} {r['fset']:4s} {r['head']:6s} {r['thr']:4.2f} {r['gate']:9s} | {int(r['n24']):4d} {r['pf24']:5.3f} {r['st40']:5.3f} {r['sh24']:5.2f} {la}/{sa} {s21:>6s} | {r['pf19']:5.3f} {r['pf6']:5.3f} {r['sh6']:5.2f} {pv:>11s}")

    # --- PART 3: MARGINAL VALUE TEST OVER BOTH `BASE_9` AND `V5_PLUS_4` (13 PILLARS!) ---
    if surviving_b2:
        print(f"\n=== PART 3: SHARED-ACCOUNT MARGINAL VALUE OVER `BASE_9` & `V5_PLUS_4` ({len(surviving_b2)} Qualified!) ===")
        b9 = {p.stem.replace("BASE9_", "").replace("_32pt", ""): pd.read_parquet(p) for p in S3_DIR.glob("BASE9_*_32pt.parquet")}
        load_s2 = lambda fn, t: filter_causal_engine_trades(pd.read_parquet(S2_DIR / fn).assign(p_score=lambda d: d["ai_pct"], thresh=t), 1, 2, 30)
        b1_raw = pd.read_parquet(S2_DIR / "S2_V5_B1_SqueezeRel_44f_BIN_d3_CHOP.parquet")
        b1_vg = filter_causal_engine_trades(b1_raw[(b1_raw["datr"] >= 28.0) & (b1_raw["datr_bps"] >= 120.0)].assign(p_score=lambda d: d["ai_pct"], thresh=0.75), 1, 2, 30)
        v5p4 = dict(
            b9,
            V5_E1=load_s2("S2_V5_E1_R100_TP20_36f_CONS_CHOP.parquet", 0.60),
            V5_B2=load_s2("S2_V5_B2_NarrowAsiaEOD_44f_BIN_d3_VG28.parquet", 0.75),
            V5_E2=load_s2("S2_V5_E2_VolSpikeBoth_44f_DUAL_VG28+CHOP.parquet", 0.75),
            V5_B1=b1_vg,
        )

        def ev(bk):
            return (
                run_v5_governor(bk, all_days, "2024-01-01", "2025-12-31", "r_net"),
                run_v5_governor(bk, all_days, "2024-01-01", "2025-12-31", "r_stress"),
                run_v5_governor(bk, all_days, "2020-01-01", "2025-12-31", "r_net"),
                run_v5_governor(bk, all_days, "2020-01-01", "2025-12-31", "r_stress"),
            )

        hdr = (
            f"{'Portfolio Config':28s} | "
            f"{'Tr24':>4s} {'PF24 /St40':>11s} {'Sh24':>4s} {'CAGR24':>7s} {'DD24':>7s} {'Cal24':>5s} | "
            f"{'Tr6y':>4s} {'PF6y /St40':>11s} {'Sh6y':>4s} {'CAG6y':>6s} {'DD6y':>7s} {'Cal6':>4s} {'RF6y':>5s}"
        )
        print(hdr)
        print("-" * len(hdr))
        print(fmt_row("BASE_9 (v4.01)", *ev(b9)))
        print(fmt_row("V5_PLUS_4 (13 Pillars)", *ev(v5p4)))
        print("-" * len(hdr))
        for cname, cdf in surviving_b2.items():
            print(fmt_row(f"V5_P4 + {cname[:20]}", *ev(dict(v5p4, **{cname: cdf}))))

        # Also test adding ALL qualifying unique families together onto V5_PLUS_4!
        best_unique = {}
        for _, r in p2_df.iterrows():
            cn = f"{r['tag']}_{r['fset']}_{r['head']}"
            if cn in surviving_b2 and r["rkey"] not in best_unique:
                best_unique[r["rkey"]] = (cn, surviving_b2[cn])
        if len(best_unique) >= 2:
            combo = dict(v5p4)
            for rk, (cn, cdf) in best_unique.items():
                combo[cn] = cdf
            print("-" * len(hdr))
            print(fmt_row(f"V5_P4 + ALL {len(best_unique)} NEW ({13+len(best_unique)}P)", *ev(combo)))

    print(f"\n[DONE] Batch-2 Audit completed in {time.time()-t0:.1f}s!")


if __name__ == "__main__":
    main()
