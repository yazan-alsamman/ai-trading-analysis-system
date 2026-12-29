"""
GOLD APEX v5.07 (2027) — Annual Retrain Exporter & Bit-Exact Parity Verifier (21 Heads!).

Trains ALL walk-forward AI heads strictly OOS for `2020..2026` AND trains the new live
`2027` boosters on the COMPLETE verified `2016-01-11 .. 2026-12-29` dataset (GOLD + ALL 7 live
cross-assets + updated USD High-Impact Calendar through `2027-03-31`)!

Guarantees:
  - ZERO modification to existing `v5.06` production files (`apex_v5_models.mqh`, `GOLD_APEX_v5_06_LIVE_EA.*`).
  - Every `2020..2026` booster is trained strictly `< year` (so MT5 Strategy Tester 2026 stays 100% blind OOS!).
  - Every `2027` booster is trained on full `<= 2026-12-29` history (absorbing 2026's `$3,600-$4,600` regime!).
  - Asserts bit-exact MQL5 flat-tree vs Python LightGBM parity (`max_abs_err < 1e-9`) across ALL 21 heads x 8 yrs!
  - Emits:
      1. `d:\t\mt5\apex_v507_2027_models.mqh` (single unified header including V18_3 + 2027 calendar!)
      2. `d:\t\mt5\GOLD_APEX_v5_07_2027_LIVE_EA.mq5` (cloned from proven `v5.06` Champion architecture)
      3. `d:\t\reports\apex\v5\v507_2027_bundle\` (19 live `2027` LightGBM `.txt` models + `manifest.json`
         ready for `ai-service` / `/admin/apex` Challenger promotion!)
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

if r"d:\t" not in sys.path:
    sys.path.insert(0, r"d:\t")

import lightgbm as lgb
import numpy as np
import pandas as pd

from apex.config import BASE_COSTS
from apex.pillars.p5_round50 import generate_p5_r50_candidates
from apex.pillars.p6_macd import run_p6_macd_arms
from apex.simulator import simulate_signal_df
from apex_v4.data_v4 import load_v4_data
from apex_v4.engines_v4 import build_v4_signal_df, generate_all_v4_raw_candidates
from apex_v4.features_v4 import extract_brain_v2_matrix
from apex_v4.ml_brain_v2 import emit_flat_mql5_model, walk_forward_dual_head
from apex_v5.costs_v5 import FXPRO_REAL_COSTS
from apex_v5.engines_v5 import build_v5_signal_df, generate_all_v5_raw_candidates
from apex_v5.engines_v5_batch2 import build_batch2_signal_df, generate_v5_batch2_candidates
from apex_v5.engines_v5_stage1 import build_stage1_signal_df, generate_stage1_gold_candidates
from apex_v5.features_v5 import build_v5_features
from apex_v5.ml_brain_v3 import extract_brain_v3_matrix, walk_forward_brain_v3
from scripts.export_v5_mql5_models import _emit_init_buf, _verify_flat_parity

OUT_MQH = Path(r"d:\t\mt5\apex_v507_2027_models.mqh")
SRC_EA = Path(r"d:\t\mt5\GOLD_APEX_v5_06_LIVE_EA.mq5")
OUT_EA = Path(r"d:\t\mt5\GOLD_APEX_v5_07_2027_LIVE_EA.mq5")
BUNDLE_DIR = Path(r"d:\t\reports\apex\v5\v507_2027_bundle")
CAL_PQ = Path(r"d:\t\data\cross\calendar.parquet")

TEST_YRS = [2020, 2021, 2022, 2023, 2024, 2025, 2026]
LIVE_YEAR = 2027

# Live 19 heads used by ai-service / apex_core (excludes disabled P13 V13_3 & disabled P18 V18_3)
ACTIVE_19_HEADS = {
    "P5", "P6", "P7C", "P7R", "P11", "P12C", "P12R", "P13",
    "V10_2", "V10_3", "V10_R", "V11_3", "V12_3", "V12_R",
    "V14_3", "V15_2", "V15_3", "V15_R", "V16_R",
}


def main() -> None:
    t0 = time.time()
    print("=== EXPORTING GOLD APEX v5.07 (2027) — 21 HEADS (2020..2026 OOS + 2027 LIVE <= 2026-12-29) ===")
    data = load_v4_data(end_date=None)
    cutoff_str = str(data.df["ts"].iloc[-1])
    print(f"  Loaded full dataset through: {cutoff_str} ({len(data.df):,} M1 bars)")
    feats = build_v5_features(data)

    raw_v4 = generate_all_v4_raw_candidates(data, feats)
    raw_v5 = generate_all_v5_raw_candidates(data, feats)
    raw_b2 = generate_v5_batch2_candidates(data, feats)
    raw_s1 = generate_stage1_gold_candidates(data, feats)

    exported: list[tuple[str, dict[int, lgb.Booster], dict[int, list[float]], bool]] = []
    worst_all = 0.0

    # --- PART A: Proven v4.01 AI Heads (8 heads) ---
    print("\n--- Part A: v4.01 AI Heads (8 heads) ---")
    p5_sig, p5_X22 = generate_p5_r50_candidates(data, feats)
    p5_sig = p5_sig.copy(); p5_sig["_rid"] = np.arange(len(p5_sig), dtype=np.int64)
    p5_sb = simulate_signal_df(data, p5_sig, costs=BASE_COSTS)
    X_p5 = p5_X22.iloc[p5_sb["_rid"].to_numpy()].reset_index(drop=True)
    wf_p5 = walk_forward_dual_head(
        X_p5, p5_sb["r_net"].to_numpy(), p5_sb["year"].to_numpy(), p5_sb["ny_day_id"].to_numpy(), p5_sb["side"].to_numpy(),
        test_years=TEST_YRS, half_life_years=0.0, max_depth=3, num_leaves=8, min_child_samples=150, n_estimators=200,
        include_live_year=LIVE_YEAR,
    )
    worst_all = max(worst_all, _verify_flat_parity("P5", wf_p5.cls_models, X_p5.to_numpy(np.float32), True))
    exported.append(("P5", wf_p5.cls_models, wf_p5.cls_init_bufs, True))

    p6_b = run_p6_macd_arms(data, feats, costs=BASE_COSTS)["vol_macro"]
    X_p6 = extract_brain_v2_matrix(data, feats, p6_b["bar"].to_numpy(np.int64), p6_b["side"].to_numpy(np.int8), p6_b["sl_dist"].to_numpy(np.float64))
    wf_p6 = walk_forward_dual_head(
        X_p6, p6_b["r_net"].to_numpy(), p6_b["year"].to_numpy(), p6_b["ny_day_id"].to_numpy(), p6_b["side"].to_numpy(),
        test_years=TEST_YRS, half_life_years=2.5, max_depth=3, num_leaves=6, min_child_samples=60, n_estimators=150, min_train_rows=180,
        include_live_year=LIVE_YEAR,
    )
    worst_all = max(worst_all, _verify_flat_parity("P6", wf_p6.reg_models, X_p6.to_numpy(np.float32), False))
    exported.append(("P6", wf_p6.reg_models, wf_p6.reg_init_bufs, False))

    def train_v4_eng(ename: str, sl_h1: float, ek: str, mcs: int):
        bi, sd, fid = raw_v4[ename]
        sdf = build_v4_signal_df(data, feats, bi, sd, ename, sl_h1_mult=sl_h1, sl_datr_floor=0.35, exit_kind=ek, fam_id=fid)
        sb = simulate_signal_df(data, sdf, costs=BASE_COSTS)
        Xe = extract_brain_v2_matrix(data, feats, sb["bar"].to_numpy(np.int64), sb["side"].to_numpy(np.int8), sb["sl_dist"].to_numpy(np.float64), sb["fam_id"].to_numpy(np.int8))
        wf = walk_forward_dual_head(
            Xe, sb["r_net"].to_numpy(), sb["year"].to_numpy(), sb["ny_day_id"].to_numpy(), sb["side"].to_numpy(),
            test_years=TEST_YRS, half_life_years=2.5, max_depth=3, num_leaves=8, min_child_samples=mcs, n_estimators=200, min_train_rows=250,
            include_live_year=LIVE_YEAR,
        )
        return wf, Xe.to_numpy(np.float32)

    wf_p7, X_p7 = train_v4_eng("R1_StructLevels_v2", 1.50, "EOD", 150)
    worst_all = max(worst_all, _verify_flat_parity("P7C", wf_p7.cls_models, X_p7, True))
    worst_all = max(worst_all, _verify_flat_parity("P7R", wf_p7.reg_models, X_p7, False))
    exported.append(("P7C", wf_p7.cls_models, wf_p7.cls_init_bufs, True))
    exported.append(("P7R", wf_p7.reg_models, wf_p7.reg_init_bufs, False))

    wf_p11, X_p11 = train_v4_eng("N1_AsiaShanghai", 1.25, "TP_16R", 80)
    worst_all = max(worst_all, _verify_flat_parity("P11", wf_p11.reg_models, X_p11, False))
    exported.append(("P11", wf_p11.reg_models, wf_p11.reg_init_bufs, False))

    wf_p12, X_p12 = train_v4_eng("R4_DipH4_Comb", 1.25, "EOD", 150)
    worst_all = max(worst_all, _verify_flat_parity("P12C", wf_p12.cls_models, X_p12, True))
    worst_all = max(worst_all, _verify_flat_parity("P12R", wf_p12.reg_models, X_p12, False))
    exported.append(("P12C", wf_p12.cls_models, wf_p12.cls_init_bufs, True))
    exported.append(("P12R", wf_p12.reg_models, wf_p12.reg_init_bufs, False))

    wf_p13, X_p13 = train_v4_eng("R2_SwarmConsensus", 1.25, "EOD", 150)
    worst_all = max(worst_all, _verify_flat_parity("P13", wf_p13.cls_models, X_p13, True))
    exported.append(("P13", wf_p13.cls_models, wf_p13.cls_init_bufs, True))

    # --- PART B: v5 AI Heads (12 heads + V18_3 = 13 heads) ---
    print("\n--- Part B: v5 AI Heads (13 heads, trained on FXPRO 32-pt!) ---")

    def train_v5_eng(raw_src: dict, ename: str, sl_h1: float, ek: str, mcs: int, use_44f: bool, kind: str = "v5"):
        bi, sd, fid = raw_src[ename]
        if kind == "b2":
            sdf = build_batch2_signal_df(data, feats, bi, sd, ename, sl_h1_mult=sl_h1, sl_datr_floor=0.35, exit_kind=ek, fam_id=fid)
        elif kind == "s1":
            sdf = build_stage1_signal_df(data, feats, bi, sd, ename, sl_h1_mult=sl_h1, sl_datr_floor=0.35, exit_kind=ek, fam_id=fid)
        else:
            sdf = build_v5_signal_df(data, feats, bi, sd, ename, sl_h1_mult=sl_h1, sl_datr_floor=0.35, exit_kind=ek, fam_id=fid)
        sb = simulate_signal_df(data, sdf, costs=FXPRO_REAL_COSTS)
        ext_fn = extract_brain_v3_matrix if use_44f else extract_brain_v2_matrix
        Xe = ext_fn(data, feats, sb["bar"].to_numpy(np.int64), sb["side"].to_numpy(np.int8), sb["sl_dist"].to_numpy(np.float64), sb["fam_id"].to_numpy(np.int8))
        wf = walk_forward_brain_v3(
            Xe, sb["r_net"].to_numpy(), sb["year"].to_numpy(), sb["ny_day_id"].to_numpy(), sb["side"].to_numpy(),
            test_years=TEST_YRS, half_life_years=2.5, min_child_samples=mcs, n_estimators=180, min_train_rows=180,
            include_live_year=LIVE_YEAR,
        )
        return wf, Xe.to_numpy(np.float32)

    wf10, X10 = train_v5_eng(raw_v5, "V5_E1_Round100Gamma", 1.25, "TP_20R", 50, False, "v5")
    for suf, md, bf, isb in (("V10_2", wf10.d2_models, wf10.d2_init_bufs, True),
                             ("V10_3", wf10.d3_models, wf10.d3_init_bufs, True),
                             ("V10_R", wf10.reg_models, wf10.reg_init_bufs, False)):
        worst_all = max(worst_all, _verify_flat_parity(suf, md, X10, isb))
        exported.append((suf, md, bf, isb))

    wf11, X11 = train_v5_eng(raw_v5, "V5_B2_NarrowAsiaLon", 1.25, "EOD", 60, True, "v5")
    worst_all = max(worst_all, _verify_flat_parity("V11_3", wf11.d3_models, X11, True))
    exported.append(("V11_3", wf11.d3_models, wf11.d3_init_bufs, True))

    wf12, X12 = train_v5_eng(raw_v5, "V5_E2_VolSpikeBoth", 1.25, "TP_16R", 100, True, "v5")
    worst_all = max(worst_all, _verify_flat_parity("V12_3", wf12.d3_models, X12, True))
    worst_all = max(worst_all, _verify_flat_parity("V12_R", wf12.reg_models, X12, False))
    exported.append(("V12_3", wf12.d3_models, wf12.d3_init_bufs, True))
    exported.append(("V12_R", wf12.reg_models, wf12.reg_init_bufs, False))

    wf13, X13 = train_v5_eng(raw_v5, "V5_B1_SqueezeRelease", 1.25, "TP_20R", 120, True, "v5")
    worst_all = max(worst_all, _verify_flat_parity("V13_3", wf13.d3_models, X13, True))
    exported.append(("V13_3", wf13.d3_models, wf13.d3_init_bufs, True))

    wf14, X14 = train_v5_eng(raw_b2, "V5_F4_H1_Keltner", 1.50, "EOD", 80, True, "b2")
    worst_all = max(worst_all, _verify_flat_parity("V14_3", wf14.d3_models, X14, True))
    exported.append(("V14_3", wf14.d3_models, wf14.d3_init_bufs, True))

    wf15, X15 = train_v5_eng(raw_b2, "V5_F5_VWAP_Reclaim", 1.25, "EOD", 110, True, "b2")
    for suf, md, bf, isb in (("V15_2", wf15.d2_models, wf15.d2_init_bufs, True),
                             ("V15_3", wf15.d3_models, wf15.d3_init_bufs, True),
                             ("V15_R", wf15.reg_models, wf15.reg_init_bufs, False)):
        worst_all = max(worst_all, _verify_flat_parity(suf, md, X15, isb))
        exported.append((suf, md, bf, isb))

    wf16, X16 = train_v5_eng(raw_b2, "V5_F6a_Turtle5d_BO", 1.50, "PARTIAL_1R", 50, True, "b2")
    worst_all = max(worst_all, _verify_flat_parity("V16_R", wf16.reg_models, X16, False))
    exported.append(("V16_R", wf16.reg_models, wf16.reg_init_bufs, False))

    wf18, X18 = train_v5_eng(raw_s1, "S1_G2b_H4Don18_BO", 1.50, "EOD", 60, True, "s1")
    worst_all = max(worst_all, _verify_flat_parity("V18_3", wf18.d3_models, X18, True))
    exported.append(("V18_3", wf18.d3_models, wf18.d3_init_bufs, True))

    # --- EMIT UNIFIED HEADER `apex_v507_2027_models.mqh` ---
    hdr = [
        "//+------------------------------------------------------------------+",
        "//|                                     apex_v507_2027_models.mqh    |",
        "//| GOLD APEX v5.07 (2027) — 21 Native MQL5 LightGBM Heads (Zero DLL)|",
        "//| 2020..2026 Strictly Walk-Forward OOS | 2027 Trained <=2026-12-29 |",
        f"//| Verified worst max_abs_err = {worst_all:.3e} vs Python LightGBM!       |",
        "//+------------------------------------------------------------------+",
        "#ifndef __APEX_V507_2027_MODELS_MQH__",
        "#define __APEX_V507_2027_MODELS_MQH__",
        "",
        "double EvalFlatTreeLinear(const int &roots[], const int &nfeat[], const int &nleft[],",
        "                          const int &nright[], const double &nval[], const double &f[]) {",
        "   double s = 0.0;",
        "   int nt = ArraySize(roots);",
        "   for(int t = 0; t < nt; t++) {",
        "      int node = roots[t];",
        "      while(true) {",
        "         int fi = nfeat[node];",
        "         if(fi == -1) { s += nval[node]; break; }",
        "         int idx; bool def_l;",
        "         if(fi >= 0) { idx = fi; def_l = true; }",
        "         else        { idx = -fi - 2; def_l = false; }",
        "         double v = f[idx];",
        "         bool go_l = (!MathIsValidNumber(v)) ? def_l : (v <= nval[node]);",
        "         node = go_l ? nleft[node] : nright[node];",
        "      }",
        "   }",
        "   return s;",
        "}",
        "",
        "double EvalFlatTreeBinary(const int &roots[], const int &nfeat[], const int &nleft[],",
        "                          const int &nright[], const double &nval[], const double &f[]) {",
        "   double s = EvalFlatTreeLinear(roots, nfeat, nleft, nright, nval, f);",
        "   if(s >= 0.0) return 1.0 / (1.0 + MathExp(-s));",
        "   double es = MathExp(s);",
        "   return es / (1.0 + es);",
        "}",
        "",
    ]

    for pref, mdls, bufs, is_bin in exported:
        hdr.extend(emit_flat_mql5_model(pref, mdls, is_binary=is_bin))
        hdr.append("")
        hdr.extend(_emit_init_buf(pref, bufs))
        hdr.append("")

    # Embed FULL USD High-Impact UTC Calendar (2018 -> 2027-03-31!)
    cal = pd.read_parquet(CAL_PQ)
    usd_hi = cal[(cal["currency"] == "USD") & (cal["importance"] >= 3)]
    ts_utc = pd.to_datetime(usd_hi["ts_utc"], utc=True)
    ts_s = ((ts_utc - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta("1s")).to_numpy(np.int64)
    uts = sorted(set(int(x) for x in ts_s if x >= 1514764800))  # >= 2018-01-01
    hdr.append(f"// === Historical + 2027-Q1 USD High-Impact News UTC Timestamps ({len(uts)} events) ===")
    hdr.append("const long g_usd_hi_utc[] = {")
    for k in range(0, len(uts), 24):
        chunk = ",".join(str(x) for x in uts[k : k + 24])
        hdr.append("   " + chunk + ("," if k + 24 < len(uts) else ""))
    hdr.append("};")
    hdr.append("#endif // __APEX_V507_2027_MODELS_MQH__")

    OUT_MQH.write_text("\n".join(hdr) + "\n", encoding="utf-8")
    mb = OUT_MQH.stat().st_size / (1024.0 * 1024.0)
    print(f"\n[MQH OK] Wrote {OUT_MQH} ({mb:.2f} MB, {len(exported)} heads, {len(uts)} news events, worst_err={worst_all:.3e})")

    # --- EMIT ISOLATED `GOLD_APEX_v5_07_2027_LIVE_EA.mq5` (leaves v5.06 untouched!) ---
    ea_src = SRC_EA.read_text(encoding="utf-8")
    ea_new = (
        ea_src
        .replace('#property version   "5.06"', '#property version   "5.07"')
        .replace(
            '#property copyright "GOLD APEX v5.06 LIVE — Track-1+2+4 VPS Production Champion (17P Core + T2-3 + GV Persistence + Slippage + Push)"',
            '#property copyright "GOLD APEX v5.07 (2027) LIVE — Annual Retrain through 2026-12-29 (17P Core + T2-3 + GV Persistence + 2027 Calendar)"',
        )
        .replace('#include "apex_v5_models.mqh"\r\n#include "apex_v501_extra_models.mqh"', '#include "apex_v507_2027_models.mqh"')
        .replace('#include "apex_v5_models.mqh"\n#include "apex_v501_extra_models.mqh"', '#include "apex_v507_2027_models.mqh"')
        .replace("GAPX506_", "GAPX507_")
        .replace("GOLD APEX v5.06 LIVE", "GOLD APEX v5.07 (2027) LIVE")
        .replace("GOLD_APEX_v5.06 LIVE", "GOLD_APEX_v5.07 (2027) LIVE")
    )
    assert '#include "apex_v507_2027_models.mqh"' in ea_new, "Failed to swap model header include!"
    assert "GAPX507_" in ea_new, "Failed to isolate VPS GlobalVariable prefix!"
    OUT_EA.write_text(ea_new, encoding="utf-8")
    print(f"[EA  OK] Wrote {OUT_EA} ({OUT_EA.stat().st_size:,} bytes)")

    # --- EXPORT 19 LIVE 2027 LIGHTGBM `.txt` MODELS + `manifest.json` FOR PLATFORM CHALLENGER PROMOTION ---
    BUNDLE_DIR.mkdir(parents=True, exist_ok=True)
    manifest_heads = {}
    for pref, mdls, bufs, is_bin in exported:
        if pref not in ACTIVE_19_HEADS:
            continue
        mdl_27 = mdls[LIVE_YEAR]
        txt_path = BUNDLE_DIR / f"{pref}.txt"
        mdl_27.save_model(str(txt_path))
        manifest_heads[pref] = {
            "file": txt_path.name,
            "is_binary": is_bin,
            "num_trees": int(mdl_27.num_trees()),
            "num_features": int(mdl_27.num_feature()),
            "init_buf": [round(float(v), 8) for v in sorted(bufs[LIVE_YEAR])],
        }
    manifest = {
        "model_version": "v5.07.0",
        "training_cutoff": cutoff_str,
        "live_year": LIVE_YEAR,
        "parity_max_abs_err": float(worst_all),
        "news_events_count": len(uts),
        "heads": manifest_heads,
    }
    (BUNDLE_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[BUNDLE OK] Exported {len(manifest_heads)} live 2027 boosters -> {BUNDLE_DIR}")
    print(f"\n=== ALL DONE in {time.time() - t0:.1f}s! ===")


if __name__ == "__main__":
    main()
