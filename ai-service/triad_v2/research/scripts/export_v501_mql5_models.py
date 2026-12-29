"""
Export the 1 brand-new Stage-1 LightGBM head (`V18_3`: `P18_H4Don18_AI` — 44f BIN_d3)
strictly trained on `<= 2025-12-31` under REAL FXPRO 32-pt spreads (`include_live_year=2026`),
verify bit-for-bit parity (`max_abs_err < 1e-9`), and emit `d:\t\mt5\apex_v501_extra_models.mqh`.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

if r"d:\t" not in sys.path:
    sys.path.insert(0, r"d:\t")

import numpy as np

from apex.simulator import simulate_signal_df
from apex_v4.data_v4 import V4_DEV_END, load_v4_data
from apex_v5.costs_v5 import FXPRO_REAL_COSTS
from apex_v5.engines_v5_stage1 import build_stage1_signal_df, generate_stage1_gold_candidates
from apex_v5.features_v5 import build_v5_features
from apex_v5.ml_brain_v3 import extract_brain_v3_matrix, walk_forward_brain_v3
from apex_v4.ml_brain_v2 import emit_flat_mql5_model
from scripts.export_v5_mql5_models import _emit_init_buf, _verify_flat_parity

OUT_MQH = Path(r"d:\t\mt5\apex_v501_extra_models.mqh")
TEST_YRS = [2019, 2020, 2021, 2022, 2023, 2024, 2025]


def main():
    t0 = time.time()
    print(f"=== EXPORTING v5.01 EXTRA MODEL HEAD `V18_3` (H4Don18 44f BIN_d3 | <= {V4_DEV_END}) ===")
    data = load_v4_data(end_date=V4_DEV_END)
    feats = build_v5_features(data)
    raw_s1 = generate_stage1_gold_candidates(data, feats)

    bi, sd, fid = raw_s1["S1_G2b_H4Don18_BO"]
    sdf = build_stage1_signal_df(data, feats, bi, sd, "S1_G2b_H4Don18_BO", sl_h1_mult=1.50, sl_datr_floor=0.35, exit_kind="EOD", fam_id=fid)
    sb = simulate_signal_df(data, sdf, costs=FXPRO_REAL_COSTS)
    Xe = extract_brain_v3_matrix(
        data, feats,
        sb["bar"].to_numpy(np.int64),
        sb["side"].to_numpy(np.int8),
        sb["sl_dist"].to_numpy(np.float64),
        sb["fam_id"].to_numpy(np.int8),
    )
    wf = walk_forward_brain_v3(
        Xe, sb["r_net"].to_numpy(), sb["year"].to_numpy(), sb["ny_day_id"].to_numpy(), sb["side"].to_numpy(),
        test_years=TEST_YRS, half_life_years=2.5, min_child_samples=60, n_estimators=180, min_train_rows=180,
        include_live_year=2026,
    )
    worst = _verify_flat_parity("V18_3", wf.d3_models, Xe.to_numpy(np.float32), True)

    hdr = [
        "//+------------------------------------------------------------------+",
        "//|                                       apex_v501_extra_models.mqh |",
        "//| GOLD APEX v5.01 — Extra Verified Head `V18_3` (H4Don18 44f BIN)  |",
        "//| All 2026+ Boosters Trained STRICTLY on <= 2025-12-31 (0 Leak!)   |",
        f"//| Verified worst max_abs_err = {worst:.3e} vs Python LightGBM!       |",
        "//+------------------------------------------------------------------+",
        "#ifndef __APEX_V501_EXTRA_MODELS_MQH__",
        "#define __APEX_V501_EXTRA_MODELS_MQH__",
        "",
    ]
    yrs = sorted(wf.d3_models.keys())
    hdr.extend(emit_flat_mql5_model("V18_3", wf.d3_models, is_binary=True))
    hdr.append("")
    hdr.extend(_emit_init_buf("V18_3", wf.d3_init_bufs))
    hdr.append("")
    hdr.append("#endif // __APEX_V501_EXTRA_MODELS_MQH__")

    OUT_MQH.write_text("\n".join(hdr) + "\n", encoding="utf-8")
    print(f"[SUCCESS] Wrote {OUT_MQH} ({OUT_MQH.stat().st_size:,} bytes, {len(yrs)} boosters, worst_err={worst:.3e}) in {time.time()-t0:.1f}s!")


if __name__ == "__main__":
    main()
