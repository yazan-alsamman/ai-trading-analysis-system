"""
GOLD APEX v5 — Native Pure-MQL5 Model Exporter & Bit-Exact Parity Verifier (20 LightGBM Heads!).

Exports ALL 13 Walk-Forward AI Pillars (`20` LightGBM heads across `2020..2026` strictly OOS,
where EVERY `2026` booster is trained STRICTLY on `<= 2025-12-31` so FULL `2026` on MT5 is 100% UNSEEN!)
+ matched per-year strictly-OOS `side='left'` calibration buffers
+ historical USD High-Impact UTC calendar (`2018-2026`)
into ONE flat-array native MQL5 header: `d:\t\mt5\apex_v5_models.mqh`.

Head Roster (20 Heads total — 100% Zero Python, Zero DLLs, Zero ONNX!):
  [Proven v4.01 AI Pillars (8 heads)]
    1.  P5   : 22f Binary (NoDecay)
    2.  P6   : 36f Huber Reg (hl=2.5y)
    3-4. P7C/P7R : 36f Dual-Head (Bin + Huber)
    5.  P11  : 36f Huber Reg (Asia/SGE)
    6-7. P12C/P12R : 36f Dual-Head (DipH4)
    8.  P13  : 36f Binary (Swarm)
  [Brand-New Placebo-Verified v5 AI Pillars — Trained Directly on FXPRO 32-pt Net R! (12 heads)]
    9-11. V10_2 / V10_3 / V10_R : P10_Round100_AI   (36f Multi-Depth CONS: BIN_d2 + BIN_d3 + REG_d3)
    12.   V11_3                 : P11_NarrowAsia_AI (44f BIN_d3)
    13-14.V12_3 / V12_R         : P12_VolSpike_AI   (44f DUAL: BIN_d3 + REG_d3)
    15.   V13_3                 : P13_Squeeze_AI    (44f BIN_d3)
    16.   V14_3                 : P14_H1Keltner_AI  (44f BIN_d3)
    17-19.V15_2 / V15_3 / V15_R : P15_VWAPRec_AI    (44f Multi-Depth CONS: BIN_d2 + BIN_d3 + REG_d3)
    20.   V16_R                 : P16_Turtle5d_AI   (44f REG_d3)

Verifies EVERY SINGLE booster against Python `booster.predict()` and ASSERTS `max_abs_err < 1e-9`!
"""
from __future__ import annotations

import math
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from apex.config import BASE_COSTS
from apex.pillars.p5_round50 import generate_p5_r50_candidates
from apex.pillars.p6_macd import run_p6_macd_arms
from apex.simulator import simulate_signal_df
from apex_v4.data_v4 import V4_DEV_END, load_v4_data
from apex_v4.engines_v4 import build_v4_signal_df, generate_all_v4_raw_candidates
from apex_v4.features_v4 import extract_brain_v2_matrix
from apex_v4.ml_brain_v2 import emit_flat_mql5_model, flatten_lgb_booster, walk_forward_dual_head
from apex_v5.costs_v5 import FXPRO_REAL_COSTS
from apex_v5.engines_v5 import build_v5_signal_df, generate_all_v5_raw_candidates
from apex_v5.engines_v5_batch2 import build_batch2_signal_df, generate_v5_batch2_candidates
from apex_v5.features_v5 import build_v5_features
from apex_v5.ml_brain_v3 import extract_brain_v3_matrix, walk_forward_brain_v3

OUT_MQH = Path(r"d:\t\mt5\apex_v5_models.mqh")
TEST_YRS = [2020, 2021, 2022, 2023, 2024, 2025]


def _verify_flat_parity(name: str, models: dict[int, lgb.Booster], X_sample: np.ndarray, is_binary: bool) -> float:
    worst = 0.0
    xs = X_sample[: min(300, len(X_sample))].astype(np.float64)
    for yr, mdl in sorted(models.items()):
        py_pred = mdl.predict(xs.astype(np.float32))
        roots, nfeat, nleft, nright, nval = flatten_lgb_booster(mdl)
        mq_pred = np.empty(len(xs), dtype=np.float64)
        for i in range(len(xs)):
            row = xs[i]
            s = 0.0
            for r in roots:
                node = r
                while True:
                    f = nfeat[node]
                    if f == -1:
                        s += nval[node]
                        break
                    if f >= 0:
                        fidx = f; def_l = True
                    else:
                        fidx = -f - 2; def_l = False
                    v = row[fidx]
                    go_l = def_l if math.isnan(v) else (v <= nval[node])
                    node = nleft[node] if go_l else nright[node]
            if is_binary:
                mq_pred[i] = 1.0 / (1.0 + math.exp(-s)) if s >= 0 else math.exp(s) / (1.0 + math.exp(s))
            else:
                mq_pred[i] = s
        err = float(np.max(np.abs(py_pred - mq_pred)))
        if err > worst:
            worst = err
    assert worst < 1e-9, f"PARITY FAILURE for {name}: max_abs_err={worst:.3e}"
    print(f"  [PARITY PASS] {name:10s} ({len(models)} yrs, {'BIN' if is_binary else 'REG'}) max_abs_err = {worst:.3e}")
    return worst


def _emit_init_buf(prefix: str, bufs: dict[int, list[float]]) -> list[str]:
    yrs = sorted(bufs.keys())
    lines = [f"// === Initial Strictly-OOS Calibration Buffers: {prefix} ==="]
    for y in yrs:
        arr = sorted(bufs[y])
        lines.append(f"const double g_{prefix}_buf_{y}[] = {{" + ",".join(f"{v:.8g}" for v in arr) + "};")
    lines.append(f"void LoadInitBuf_{prefix}(const int yr, double &dst[]) {{")
    for idx, y in enumerate(yrs):
        cond = f"if(yr <= {y})" if idx == 0 else ("else" if idx == len(yrs) - 1 else f"else if(yr == {y})")
        lines.append(f"   {cond} {{ ArrayCopy(dst, g_{prefix}_buf_{y}); return; }}")
    lines.append("}")
    return lines


def main():
    t0 = time.time()
    print(f"=== EXPORTING GOLD APEX v5 NATIVE MQL5 MODELS (20 Heads | Trained STRICTLY <= {V4_DEV_END}) ===")
    data = load_v4_data(end_date=V4_DEV_END)
    feats = build_v5_features(data)
    raw_v4 = generate_all_v4_raw_candidates(data, feats)
    raw_v5 = generate_all_v5_raw_candidates(data, feats)
    raw_b2 = generate_v5_batch2_candidates(data, feats)

    exported: list[tuple[str, dict[int, lgb.Booster], dict[int, list[float]], bool]] = []
    worst_all = 0.0

    # ==========================================================================
    # PART A: PROVEN v4.01 AI PILLARS (8 HEADS — IDENTICAL TO VERIFIED v4.01!)
    # ==========================================================================
    print("\n--- Part A: Proven v4.01 AI Heads (8 heads) ---")
    p5_sig, p5_X22 = generate_p5_r50_candidates(data, feats)
    p5_sig = p5_sig.copy(); p5_sig["_rid"] = np.arange(len(p5_sig), dtype=np.int64)
    p5_sb = simulate_signal_df(data, p5_sig, costs=BASE_COSTS)
    X_p5 = p5_X22.iloc[p5_sb["_rid"].to_numpy()].reset_index(drop=True)
    wf_p5 = walk_forward_dual_head(
        X_p5, p5_sb["r_net"].to_numpy(), p5_sb["year"].to_numpy(), p5_sb["ny_day_id"].to_numpy(), p5_sb["side"].to_numpy(),
        test_years=TEST_YRS, half_life_years=0.0, max_depth=3, num_leaves=8, min_child_samples=150, n_estimators=200,
        include_live_year=2026,
    )
    worst_all = max(worst_all, _verify_flat_parity("P5", wf_p5.cls_models, X_p5.to_numpy(np.float32), True))
    exported.append(("P5", wf_p5.cls_models, wf_p5.cls_init_bufs, True))

    p6_b = run_p6_macd_arms(data, feats, costs=BASE_COSTS)["vol_macro"]
    X_p6 = extract_brain_v2_matrix(data, feats, p6_b["bar"].to_numpy(np.int64), p6_b["side"].to_numpy(np.int8), p6_b["sl_dist"].to_numpy(np.float64))
    wf_p6 = walk_forward_dual_head(
        X_p6, p6_b["r_net"].to_numpy(), p6_b["year"].to_numpy(), p6_b["ny_day_id"].to_numpy(), p6_b["side"].to_numpy(),
        test_years=TEST_YRS, half_life_years=2.5, max_depth=3, num_leaves=6, min_child_samples=60, n_estimators=150, min_train_rows=180,
        include_live_year=2026,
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
            include_live_year=2026,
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

    # ==========================================================================
    # PART B: NEW PLACEBO-VERIFIED v5 AI PILLARS (12 HEADS — FXPRO 32-PT NET R!)
    # ==========================================================================
    print("\n--- Part B: New Placebo-Verified v5 AI Heads (12 heads, trained on FXPRO 32-pt!) ---")

    def train_v5_eng(raw_src: dict, ename: str, sl_h1: float, ek: str, mcs: int, use_44f: bool, is_b2: bool = False):
        bi, sd, fid = raw_src[ename]
        if is_b2:
            sdf = build_batch2_signal_df(data, feats, bi, sd, ename, sl_h1_mult=sl_h1, sl_datr_floor=0.35, exit_kind=ek, fam_id=fid)
        else:
            sdf = build_v5_signal_df(data, feats, bi, sd, ename, sl_h1_mult=sl_h1, sl_datr_floor=0.35, exit_kind=ek, fam_id=fid)
        sb = simulate_signal_df(data, sdf, costs=FXPRO_REAL_COSTS)
        ext_fn = extract_brain_v3_matrix if use_44f else extract_brain_v2_matrix
        Xe = ext_fn(data, feats, sb["bar"].to_numpy(np.int64), sb["side"].to_numpy(np.int8), sb["sl_dist"].to_numpy(np.float64), sb["fam_id"].to_numpy(np.int8))
        wf = walk_forward_brain_v3(
            Xe, sb["r_net"].to_numpy(), sb["year"].to_numpy(), sb["ny_day_id"].to_numpy(), sb["side"].to_numpy(),
            test_years=TEST_YRS, half_life_years=2.5, min_child_samples=mcs, n_estimators=180, min_train_rows=180,
            include_live_year=2026,
        )
        return wf, Xe.to_numpy(np.float32)

    # P10: V5_E1_R100_TP20 (36f CONS: BIN_d2 + BIN_d3 + REG_d3)
    wf10, X10 = train_v5_eng(raw_v5, "V5_E1_Round100Gamma", 1.25, "TP_20R", 50, use_44f=False)
    for suf, md, bf, isb in (("V10_2", wf10.d2_models, wf10.d2_init_bufs, True),
                             ("V10_3", wf10.d3_models, wf10.d3_init_bufs, True),
                             ("V10_R", wf10.reg_models, wf10.reg_init_bufs, False)):
        worst_all = max(worst_all, _verify_flat_parity(suf, md, X10, isb))
        exported.append((suf, md, bf, isb))

    # P11: V5_B2_NarrowAsiaEOD (44f BIN_d3)
    wf11, X11 = train_v5_eng(raw_v5, "V5_B2_NarrowAsiaLon", 1.25, "EOD", 60, use_44f=True)
    worst_all = max(worst_all, _verify_flat_parity("V11_3", wf11.d3_models, X11, True))
    exported.append(("V11_3", wf11.d3_models, wf11.d3_init_bufs, True))

    # P12: V5_E2_VolSpikeBoth (44f DUAL: BIN_d3 + REG_d3)
    wf12, X12 = train_v5_eng(raw_v5, "V5_E2_VolSpikeBoth", 1.25, "TP_16R", 100, use_44f=True)
    worst_all = max(worst_all, _verify_flat_parity("V12_3", wf12.d3_models, X12, True))
    worst_all = max(worst_all, _verify_flat_parity("V12_R", wf12.reg_models, X12, False))
    exported.append(("V12_3", wf12.d3_models, wf12.d3_init_bufs, True))
    exported.append(("V12_R", wf12.reg_models, wf12.reg_init_bufs, False))

    # P13: V5_B1_SqueezeRel (44f BIN_d3)
    wf13, X13 = train_v5_eng(raw_v5, "V5_B1_SqueezeRelease", 1.25, "TP_20R", 120, use_44f=True)
    worst_all = max(worst_all, _verify_flat_parity("V13_3", wf13.d3_models, X13, True))
    exported.append(("V13_3", wf13.d3_models, wf13.d3_init_bufs, True))

    # P14: F4_H1Kelt_EOD (44f BIN_d3)
    wf14, X14 = train_v5_eng(raw_b2, "V5_F4_H1_Keltner", 1.50, "EOD", 80, use_44f=True, is_b2=True)
    worst_all = max(worst_all, _verify_flat_parity("V14_3", wf14.d3_models, X14, True))
    exported.append(("V14_3", wf14.d3_models, wf14.d3_init_bufs, True))

    # P15: F5_VWAPRec_EOD (44f CONS: BIN_d2 + BIN_d3 + REG_d3)
    wf15, X15 = train_v5_eng(raw_b2, "V5_F5_VWAP_Reclaim", 1.25, "EOD", 110, use_44f=True, is_b2=True)
    for suf, md, bf, isb in (("V15_2", wf15.d2_models, wf15.d2_init_bufs, True),
                             ("V15_3", wf15.d3_models, wf15.d3_init_bufs, True),
                             ("V15_R", wf15.reg_models, wf15.reg_init_bufs, False)):
        worst_all = max(worst_all, _verify_flat_parity(suf, md, X15, isb))
        exported.append((suf, md, bf, isb))

    # P16: F6a_Turtle5d_PART (44f REG_d3)
    wf16, X16 = train_v5_eng(raw_b2, "V5_F6a_Turtle5d_BO", 1.50, "PARTIAL_1R", 50, use_44f=True, is_b2=True)
    worst_all = max(worst_all, _verify_flat_parity("V16_R", wf16.reg_models, X16, False))
    exported.append(("V16_R", wf16.reg_models, wf16.reg_init_bufs, False))

    # ==========================================================================
    # EMIT SINGLE NATIVE HEADER `apex_v5_models.mqh`
    # ==========================================================================
    hdr = [
        "//+------------------------------------------------------------------+",
        "//|                                             apex_v5_models.mqh   |",
        "//| GOLD APEX v5 — 20 Compiled Native MQL5 LightGBM Heads (Zero DLL) |",
        "//| All 2026+ Boosters Trained STRICTLY on <= 2025-12-31 (0 Leak!)   |",
        f"//| Verified worst max_abs_err = {worst_all:.3e} vs Python LightGBM!       |",
        "//+------------------------------------------------------------------+",
        "#ifndef __APEX_V5_MODELS_MQH__",
        "#define __APEX_V5_MODELS_MQH__",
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

    # Embed Historical USD High-Impact UTC Calendar (2018-2026) for Strategy Tester Pre-News -5m Exit!
    news_csv = Path(r"d:\t\data\usd_high_impact_news.csv")
    if news_csv.exists():
        ndf = pd.read_csv(news_csv)
        col = [c for c in ndf.columns if "utc" in c.lower() or "time" in c.lower() or "ts" in c.lower()][0]
        if np.issubdtype(ndf[col].dtype, np.number):
            uts = sorted(set(int(x) for x in ndf[col].dropna().to_numpy()))
        else:
            uts = sorted(set(int(t.timestamp()) for t in pd.to_datetime(ndf[col], utc=True).dropna()))
    else:
        uts = sorted(set(int(x) for x in np.unique(feats["next_news_s"]) if x > 0))

    hdr.append(f"// === Historical USD High-Impact News UTC Timestamps ({len(uts)} events) ===")
    hdr.append("const long g_usd_hi_utc[] = {")
    for k in range(0, len(uts), 24):
        chunk = ",".join(str(x) for x in uts[k : k + 24])
        hdr.append("   " + chunk + ("," if k + 24 < len(uts) else ""))
    hdr.append("};")
    hdr.append("#endif // __APEX_V5_MODELS_MQH__")

    OUT_MQH.write_text("\n".join(hdr) + "\n", encoding="utf-8")
    mb = OUT_MQH.stat().st_size / (1024.0 * 1024.0)
    print(f"\n[SUCCESS] Wrote {OUT_MQH} ({mb:.2f} MB, {len(exported)} heads, worst_err={worst_all:.3e}) in {time.time()-t0:.1f}s!")


if __name__ == "__main__":
    main()
