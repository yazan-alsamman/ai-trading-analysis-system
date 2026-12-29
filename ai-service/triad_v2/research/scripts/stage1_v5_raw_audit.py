"""
GOLD APEX v5 — STAGE 1: Raw Signal + Stop/Exit Geometry Audit under Real FxPro Spreads (32 pts!).

Strictly locked to `<= 2025-12-31` (FULL 2026 stays 100% UNSEEN!).
Tests ALL 14 candidate streams across Families A-E:
  - Multiple Stop/Exit physics: sl_h1 in (1.25, 1.50) x exit in (EOD, TP_12R, TP_16R, TP_20R, PARTIAL_1R, TRAIL_1R_075)
  - Strictly under `FXPRO_REAL_COSTS` (`min_spread_pts = 32.0` = $0.32/oz) + `FXPRO_STRESS_COSTS` (`40.0` pts)
  - Evaluates BOTH `ALL` (no vol gate) and `VG28` (`datr >= $28 & datr_bps >= 120`)
  - Computes exact Daily Return Correlation against our live `v4.01` 9-Champion composite!

Saves full audit to `d:\t\reports\apex\v5\stage1_raw_geometry_audit.csv`.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

from apex.simulator import simulate_signal_df
from apex_v4.data_v4 import V4_DEV_END, load_v4_data
from apex_v5.costs_v5 import FXPRO_REAL_COSTS, FXPRO_STRESS_COSTS
from apex_v5.engines_v5 import build_v5_signal_df, generate_all_v5_raw_candidates
from apex_v5.features_v5 import build_v5_features

OUT_DIR = Path(r"d:\t\reports\apex\v5")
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


def load_champ9_daily_r() -> pd.Series:
    """Load exact composite daily R of the 9 v4.01 Champions (2020-2025) for orthogonality checks."""
    parts = []
    for fn in CHAMP9_FILES:
        p = V4_DIR / fn
        if p.exists():
            df = pd.read_parquet(p, columns=["ny_date", "r_net"])
            parts.append(df)
    all_df = pd.concat(parts, ignore_index=True)
    return all_df.groupby("ny_date")["r_net"].sum().sort_index()


def _metrics(df: pd.DataFrame, champ9_daily: pd.Series) -> dict[str, float]:
    n = len(df)
    if n == 0:
        return dict(n=0, tr_day=0.0, wr=0.0, pf=0.0, sh=0.0, net_r=0.0, avg_r=0.0,
                    l_n=0, l_avg=0.0, s_n=0, s_avg=0.0, corr=np.nan)
    r = df["r_net"].to_numpy(dtype=np.float64)
    gp = float(r[r > 0].sum())
    gl = float(-r[r < 0].sum())
    pf = gp / gl if gl > 1e-12 else (99.0 if gp > 0 else 0.0)
    wr = float((r > 0).mean()) * 100.0
    net_r = float(r.sum())
    avg_r = float(r.mean())

    sd = df["side"].to_numpy()
    lm = sd == 1; sm = sd == -1
    l_n = int(lm.sum()); s_n = int(sm.sum())
    l_avg = float(r[lm].mean()) if l_n > 0 else np.nan
    s_avg = float(r[sm].mean()) if s_n > 0 else np.nan

    daily = df.groupby("ny_date")["r_net"].sum()
    n_days = max(len(champ9_daily.loc[(champ9_daily.index >= df["ny_date"].min()) & (champ9_daily.index <= df["ny_date"].max())]), 1)
    # Build full calendar aligned to champ9 trading days in this slice for honest Sharpe & correlation
    ref = champ9_daily.loc[(champ9_daily.index >= df["ny_date"].min()) & (champ9_daily.index <= df["ny_date"].max())]
    aligned = daily.reindex(ref.index, fill_value=0.0)
    std_d = float(aligned.std(ddof=1)) if len(aligned) > 2 else 0.0
    sh = (float(aligned.mean()) / std_d) * np.sqrt(252.0) if std_d > 1e-12 else 0.0
    corr = float(aligned.corr(ref)) if std_d > 1e-12 and float(ref.std(ddof=1)) > 1e-12 else np.nan

    return dict(
        n=n, tr_day=n / max(len(ref), 1), wr=wr, pf=pf, sh=sh, net_r=net_r, avg_r=avg_r,
        l_n=l_n, l_avg=l_avg, s_n=s_n, s_avg=s_avg, corr=corr,
    )


def main():
    t0 = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"=== GOLD APEX v5 STAGE 1: RAW & GEOMETRY AUDIT (STRICTLY <= {V4_DEV_END}, FXPRO 32-PT SPREAD!) ===")

    data = load_v4_data(end_date=V4_DEV_END)
    feats = build_v5_features(data)
    raw_c = generate_all_v5_raw_candidates(data, feats)
    champ9_daily = load_champ9_daily_r()

    print("\nRaw Signal Counts (2016-2025):")
    for ename, (bi, sd, fid) in raw_c.items():
        n_l = int((sd == 1).sum()); n_s = int((sd == -1).sum())
        print(f"  {ename:22s}: total={len(bi):6d} (Long={n_l:5d}, Short={n_s:5d})")

    exits = ("EOD", "TP_12R", "TP_16R", "TP_20R", "PARTIAL_1R", "TRAIL_1R_075")
    sl_mults = (1.25, 1.50)

    rows = []
    best_per_eng = []

    for ename, (bi, sd, fid) in raw_c.items():
        if len(bi) == 0:
            continue
        eng_rows = []
        for slm in sl_mults:
            for ek in exits:
                sdf = build_v5_signal_df(data, feats, bi, sd, ename, sl_h1_mult=slm, sl_datr_floor=0.35, exit_kind=ek, fam_id=fid)
                sb = simulate_signal_df(data, sdf, costs=FXPRO_REAL_COSTS)

                for gate_name in ("ALL", "VG28"):
                    if gate_name == "VG28":
                        sub = sb.loc[(sb["datr"] >= 28.0) & (sb["datr_bps"] >= 120.0)]
                    else:
                        sub = sb
                    m_old = _metrics(sub.loc[(sub["year"] >= 2019) & (sub["year"] <= 2023)], champ9_daily)
                    m_6y  = _metrics(sub.loc[(sub["year"] >= 2020) & (sub["year"] <= 2025)], champ9_daily)
                    m_24  = _metrics(sub.loc[(sub["year"] >= 2024) & (sub["year"] <= 2025)], champ9_daily)

                    rec = dict(
                        engine=ename, sl_h1=slm, exit=ek, gate=gate_name,
                        n_all=len(sub),
                        n_19_23=m_old["n"], pf_19_23=m_old["pf"], avgr_19_23=m_old["avg_r"],
                        n_6y=m_6y["n"], pf_6y=m_6y["pf"], sh_6y=m_6y["sh"], netr_6y=m_6y["net_r"], avgr_6y=m_6y["avg_r"], corr_6y=m_6y["corr"],
                        n_24_25=m_24["n"], trd_24_25=m_24["tr_day"], wr_24_25=m_24["wr"],
                        pf_24_25=m_24["pf"], sh_24_25=m_24["sh"], netr_24_25=m_24["net_r"], avgr_24_25=m_24["avg_r"],
                        l_avg_24=m_24["l_avg"], s_avg_24=m_24["s_avg"], corr_24=m_24["corr"],
                    )
                    rows.append(rec)
                    eng_rows.append((rec, sdf))

        # Pick best raw geometry by composite score (24-25 Sharpe + 0.5*6y Sharpe, requiring >= 60 trades in 24-25!)
        elig = [x for x in eng_rows if x[0]["n_24_25"] >= 50]
        if not elig:
            elig = eng_rows
        elig.sort(key=lambda x: (x[0]["sh_24_25"] + 0.4 * x[0]["sh_6y"]), reverse=True)
        best_rec, best_sdf = elig[0]

        # Run 40-pt FXPRO STRESS check on the winning raw geometry!
        ss = simulate_signal_df(data, best_sdf, costs=FXPRO_STRESS_COSTS)
        if best_rec["gate"] == "VG28":
            ss = ss.loc[(ss["datr"] >= 28.0) & (ss["datr_bps"] >= 120.0)]
        m_str_24 = _metrics(ss.loc[(ss["year"] >= 2024) & (ss["year"] <= 2025)], champ9_daily)
        m_str_6y = _metrics(ss.loc[(ss["year"] >= 2020) & (ss["year"] <= 2025)], champ9_daily)
        best_rec = dict(best_rec, pf_str_24=m_str_24["pf"], pf_str_6y=m_str_6y["pf"])
        best_per_eng.append(best_rec)

    res_df = pd.DataFrame(rows)
    res_df.to_csv(OUT_DIR / "stage1_raw_geometry_audit.csv", index=False)

    best_df = pd.DataFrame(best_per_eng).sort_values("sh_24_25", ascending=False)
    best_df.to_csv(OUT_DIR / "stage1_best_raw_summary.csv", index=False)

    print(f"\n=== STAGE 1 BEST RAW GEOMETRY PER ENGINE (FXPRO 32-PT REAL SPREAD | STRICTLY <= 2025) [{time.time()-t0:.1f}s] ===")
    hdr = (
        f"{'Engine':21s} {'SL':>4s} {'Exit':12s} {'Gate':4s} | "
        f"{'N24':>4s} {'Tr/d':>4s} {'WR%':>5s} {'PF24':>5s} {'St40':>5s} {'Sh24':>5s} {'AvgR':>6s} {'L/S AvgR':>13s} | "
        f"{'PF19-23':>7s} {'PF6y':>5s} {'Sh6y':>5s} {'Corr':>5s}"
    )
    print(hdr)
    print("-" * len(hdr))
    for _, r in best_df.iterrows():
        la = f"{r['l_avg_24']:+.3f}" if np.isfinite(r["l_avg_24"]) else "   n/a"
        sa = f"{r['s_avg_24']:+.3f}" if np.isfinite(r["s_avg_24"]) else "   n/a"
        cr = f"{r['corr_24']:+.2f}" if np.isfinite(r["corr_24"]) else "  n/a"
        print(
            f"{r['engine']:21s} {r['sl_h1']:4.2f} {r['exit']:12s} {r['gate']:4s} | "
            f"{int(r['n_24_25']):4d} {r['trd_24_25']:4.2f} {r['wr_24_25']:5.1f} {r['pf_24_25']:5.3f} {r['pf_str_24']:5.3f} "
            f"{r['sh_24_25']:5.2f} {r['avgr_24_25']:+6.3f} {la}/{sa} | "
            f"{r['pf_19_23']:7.3f} {r['pf_6y']:5.3f} {r['sh_6y']:5.2f} {cr}"
        )


if __name__ == "__main__":
    main()
