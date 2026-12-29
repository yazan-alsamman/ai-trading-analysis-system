"""
GOLD APEX v5 — AI Brain v3 (44 Broker-Invariant Stationary Features + Multi-Depth Consensus Ensemble).

Extends AI Brain v2 (`36f` broker-invariant) with 8 brand-new strictly-causal context features:
  36: down_up_vol_ratio   — Asymmetric downside vs upside realized volatility ratio (crash vs grind!)
  37: m15_sqz_len         — Consecutive M15 Bollinger-in-Keltner squeeze bars (compression energy)
  38: box_comp_ratio      — 4-hour M15 box width / H1 ATR24 (tight coil vs stretched)
  39: ca_rates_60         — Broad 6-FX US Real-Rates / USD shock * (-side)
  40: ca_rates_breadth_60 — 6-FX USD directional consensus breadth * (-side)
  41: ca_safehaven_60     — Pure JPY+CHF vs Risk-FX Safe-Haven factor * side
  42: morn_vwap_frac      — Morning VWAP persistence (morn_vwap_frac - 0.5) * side
  43: morn_eff            — Intraday directional efficiency (clean trend vs chop!)

Plus Multi-Depth Disagreement-Penalized Consensus Ensemble:
  - Head 1: Conservative shallow Binary Classifier (`max_depth=2, num_leaves=4`)
  - Head 2: Standard Binary Classifier (`max_depth=3, num_leaves=8`)
  - Head 3: Huber Regressor (`max_depth=3, num_leaves=8`) trained directly on FxPro 32-pt net R!
  - Consensus score = `mean(pct_d2, pct_d3, pct_reg) - 0.50 * std(pct_d2, pct_d3, pct_reg)`
  - Every head uses fresh strictly-OOS inner-75/25 year-matched calibration buffers (zero year-rollover drift!).
"""
from __future__ import annotations

from dataclasses import dataclass

import lightgbm as lgb
import numpy as np
import pandas as pd

from apex.ml_core import compute_concurrency_weights
from apex_v4.data_v4 import ApexV4Data
from apex_v4.features_v4 import BRAIN_V2_FEATS, extract_brain_v2_matrix
from apex_v4.ml_brain_v2 import _causal_recency_weights, _score_causal_stream

BRAIN_V3_EXTRA_FEATS: list[str] = [
    "down_up_vol_ratio",
    "m15_sqz_len",
    "box_comp_ratio",
    "ca_rates_60",
    "ca_rates_breadth_60",
    "ca_safehaven_60",
    "morn_vwap_frac",
    "morn_eff",
]

BRAIN_V3_FEATS: list[str] = list(BRAIN_V2_FEATS) + BRAIN_V3_EXTRA_FEATS  # 44 total broker-invariant features!


def extract_brain_v3_matrix(
    data: ApexV4Data,
    feats: dict[str, np.ndarray],
    bi: np.ndarray,
    sd: np.ndarray,
    sl_dist: np.ndarray,
    fam_id: np.ndarray | None = None,
) -> pd.DataFrame:
    """Extract canonical 44-feature strictly-causal, broker-invariant AI Brain v3 matrix."""
    X = extract_brain_v2_matrix(data, feats, bi, sd, sl_dist, fam_id).copy()
    s_f = sd.astype(np.float64)
    ah1 = feats["h1_atr24"][bi]
    bhi = feats["v5_m15_prev_box_hi"][bi]
    blo = feats["v5_m15_prev_box_lo"][bi]

    with np.errstate(divide="ignore", invalid="ignore"):
        X["down_up_vol_ratio"] = feats["v5_down_up_vol"][bi]
        X["m15_sqz_len"] = feats["v5_m15_prev_sqz"][bi].astype(np.float64)
        X["box_comp_ratio"] = (bhi - blo) / np.maximum(ah1, 1e-6)
        X["ca_rates_60"] = -feats["v5_rates_r60"][bi] * s_f
        X["ca_rates_breadth_60"] = -feats["v5_rates_breadth_r60"][bi] * s_f
        X["ca_safehaven_60"] = feats["v5_safehaven_r60"][bi] * s_f
        X["morn_vwap_frac"] = (feats["v5_morn_vwap_frac"][bi] - 0.5) * s_f
        X["morn_eff"] = feats["v5_morn_eff"][bi]

    return X[BRAIN_V3_FEATS]


@dataclass
class BrainV3WFResult:
    pct_bin_d2: np.ndarray
    pct_bin_d3: np.ndarray
    pct_reg_d3: np.ndarray
    pct_dual: np.ndarray
    pct_cons: np.ndarray        # Multi-depth consensus penalized by disagreement!
    pct_cons_bal: np.ndarray    # Side-balanced (per-side percentile) consensus check!
    raw_bin_d2: np.ndarray
    raw_bin_d3: np.ndarray
    raw_reg_d3: np.ndarray
    d2_models: dict[int, lgb.Booster]
    d3_models: dict[int, lgb.Booster]
    reg_models: dict[int, lgb.Booster]
    d2_init_bufs: dict[int, list[float]]
    d3_init_bufs: dict[int, list[float]]
    reg_init_bufs: dict[int, list[float]]


def _score_per_side_causal(
    te_idx: np.ndarray,
    day_ids: np.ndarray,
    sides: np.ndarray,
    preds: np.ndarray,
    init_l: list[float],
    init_s: list[float],
    buf_cap: int = 400,
) -> np.ndarray:
    """Strictly causal side-separated daily-updated percentile (prevents bull drift from starving Shorts!)."""
    out = np.full(len(te_idx), np.nan, dtype=np.float64)
    l_mask = sides[te_idx] == 1
    s_mask = sides[te_idx] == -1
    if l_mask.any():
        pl, _ = _score_causal_stream(te_idx[l_mask], day_ids, preds[l_mask], init_l, buf_cap, 100)
        out[l_mask] = pl
    if s_mask.any():
        ps, _ = _score_causal_stream(te_idx[s_mask], day_ids, preds[s_mask], init_s, buf_cap, 100)
        out[s_mask] = ps
    return out


def walk_forward_brain_v3(
    X: pd.DataFrame,
    r_net: np.ndarray,
    years: np.ndarray,
    day_ids: np.ndarray,
    sides: np.ndarray,
    test_years: list[int] = [2019, 2020, 2021, 2022, 2023, 2024, 2025],
    half_life_years: float = 2.5,
    min_child_samples: int = 80,
    n_estimators: int = 180,
    min_train_rows: int = 220,
    cal_buf_size: int = 800,
    disagree_penalty: float = 0.50,
    include_live_year: int | None = None,
) -> BrainV3WFResult:
    """
    Strictly Causal Purged Expanding Walk-Forward for AI Brain v3:
      - Trains 3 diverse heads on FxPro 32-pt net R (`BIN_d2`, `BIN_d3`, `HUBER_d3`)
      - Uses fresh strictly-OOS inner-75/25 calibration buffer per test year (ZERO Huber drift!)
      - Computes both pooled and side-balanced Multi-Depth Disagreement-Penalized Consensus!
    """
    n = len(X)
    X_np = X.to_numpy(dtype=np.float32)
    feat_names = list(X.columns)

    y_bin = (r_net > 0.0).astype(np.float64)
    y_reg = np.clip(r_net, -1.5, 3.0).astype(np.float64)
    w_conc = compute_concurrency_weights(day_ids, sides)
    hl_days = half_life_years * 252.0 if half_life_years > 0.0 else 0.0

    raw_d2 = np.full(n, np.nan, dtype=np.float64)
    raw_d3 = np.full(n, np.nan, dtype=np.float64)
    raw_rg = np.full(n, np.nan, dtype=np.float64)
    pct_d2 = np.full(n, np.nan, dtype=np.float64)
    pct_d3 = np.full(n, np.nan, dtype=np.float64)
    pct_rg = np.full(n, np.nan, dtype=np.float64)
    pct_dual = np.full(n, np.nan, dtype=np.float64)
    pct_cons = np.full(n, np.nan, dtype=np.float64)
    pct_cons_bal = np.full(n, np.nan, dtype=np.float64)

    d2_models: dict[int, lgb.Booster] = {}
    d3_models: dict[int, lgb.Booster] = {}
    reg_models: dict[int, lgb.Booster] = {}
    d2_init_bufs: dict[int, list[float]] = {}
    d3_init_bufs: dict[int, list[float]] = {}
    reg_init_bufs: dict[int, list[float]] = {}

    run_years = list(test_years)
    if include_live_year is not None and include_live_year not in run_years:
        run_years.append(include_live_year)

    p_d2_base = dict(
        objective="binary", boosting_type="gbdt",
        max_depth=2, num_leaves=4, learning_rate=0.03,
        min_child_samples=max(min_child_samples, 50),
        subsample=0.75, subsample_freq=1, colsample_bytree=0.70,
        reg_alpha=3.0, reg_lambda=12.0, n_jobs=-1, verbose=-1,
    )
    p_d3_base = dict(
        objective="binary", boosting_type="gbdt",
        max_depth=3, num_leaves=7, learning_rate=0.025,
        min_child_samples=min_child_samples,
        subsample=0.75, subsample_freq=1, colsample_bytree=0.65,
        reg_alpha=2.0, reg_lambda=10.0, n_jobs=-1, verbose=-1,
    )
    p_rg_base = dict(
        objective="huber", alpha=1.25, boosting_type="gbdt",
        max_depth=3, num_leaves=7, learning_rate=0.025,
        min_child_samples=min_child_samples,
        subsample=0.75, subsample_freq=1, colsample_bytree=0.65,
        reg_alpha=2.0, reg_lambda=10.0, n_jobs=-1, verbose=-1,
    )

    for ty in run_years:
        te_idx = np.where((years == ty) & np.isfinite(r_net))[0]
        is_future_live = (len(te_idx) == 0) and (include_live_year is not None) and (ty == include_live_year)
        if len(te_idx) == 0 and not is_future_live:
            continue
        if not is_future_live:
            first_d = int(day_ids[te_idx].min())
            pool = np.where((years < ty) & (day_ids <= first_d - 3) & np.isfinite(r_net))[0]
        else:
            first_d = int(day_ids[years < ty].max()) + 3
            pool = np.where((years < ty) & np.isfinite(r_net))[0]
        if len(pool) < min_train_rows:
            continue

        w_rec = _causal_recency_weights(day_ids[pool], first_d, hl_days)
        w_pool = w_conc[pool] * w_rec
        w_pool = w_pool / max(float(w_pool.mean()), 1e-12)

        p2 = dict(p_d2_base, random_state=21 + int(ty))
        p3 = dict(p_d3_base, random_state=42 + int(ty))
        pr = dict(p_rg_base, random_state=142 + int(ty))

        m_d2 = lgb.train(p2, lgb.Dataset(X_np[pool], label=y_bin[pool], weight=w_pool, feature_name=feat_names), num_boost_round=n_estimators)
        m_d3 = lgb.train(p3, lgb.Dataset(X_np[pool], label=y_bin[pool], weight=w_pool, feature_name=feat_names), num_boost_round=n_estimators)
        m_rg = lgb.train(pr, lgb.Dataset(X_np[pool], label=y_reg[pool], weight=w_pool, feature_name=feat_names), num_boost_round=n_estimators)
        d2_models[ty] = m_d2; d3_models[ty] = m_d3; reg_models[ty] = m_rg

        # Fresh strictly-OOS inner-75/25 calibration buffer matched to year `ty`!
        ud = np.unique(day_ids[pool])
        sp = int(len(ud) * 0.75)
        tr_in = pool[day_ids[pool] <= ud[max(sp - 3, 1)]]
        va_in = pool[day_ids[pool] >= ud[sp]]
        if len(tr_in) < 120 or len(va_in) < 35:
            continue

        ref_in = int(day_ids[va_in].min())
        w_in = w_conc[tr_in] * _causal_recency_weights(day_ids[tr_in], ref_in, hl_days)
        w_in = w_in / max(float(w_in.mean()), 1e-12)
        m2_in = lgb.train(p2, lgb.Dataset(X_np[tr_in], label=y_bin[tr_in], weight=w_in, feature_name=feat_names), num_boost_round=n_estimators)
        m3_in = lgb.train(p3, lgb.Dataset(X_np[tr_in], label=y_bin[tr_in], weight=w_in, feature_name=feat_names), num_boost_round=n_estimators)
        mr_in = lgb.train(pr, lgb.Dataset(X_np[tr_in], label=y_reg[tr_in], weight=w_in, feature_name=feat_names), num_boost_round=n_estimators)

        v2 = m2_in.predict(X_np[va_in])
        v3 = m3_in.predict(X_np[va_in])
        vr = mr_in.predict(X_np[va_in])
        vs = sides[va_in]

        i2 = [float(x) for x in v2[-cal_buf_size:]]
        i3 = [float(x) for x in v3[-cal_buf_size:]]
        ir = [float(x) for x in vr[-cal_buf_size:]]
        d2_init_bufs[ty] = list(i2); d3_init_bufs[ty] = list(i3); reg_init_bufs[ty] = list(ir)

        if is_future_live:
            continue

        p_2 = m_d2.predict(X_np[te_idx])
        p_3 = m_d3.predict(X_np[te_idx])
        p_r = m_rg.predict(X_np[te_idx])
        raw_d2[te_idx] = p_2; raw_d3[te_idx] = p_3; raw_rg[te_idx] = p_r

        c2, _ = _score_causal_stream(te_idx, day_ids, p_2, i2, cal_buf_size, m_d2.num_trees())
        c3, _ = _score_causal_stream(te_idx, day_ids, p_3, i3, cal_buf_size, m_d3.num_trees())
        cr, _ = _score_causal_stream(te_idx, day_ids, p_r, ir, cal_buf_size, m_rg.num_trees())
        pct_d2[te_idx] = c2
        pct_d3[te_idx] = c3
        pct_rg[te_idx] = cr
        pct_dual[te_idx] = 0.50 * c3 + 0.50 * cr

        # Multi-Depth Disagreement-Penalized Consensus!
        mu = (c2 + c3 + cr) / 3.0
        sd_m = np.sqrt(((c2 - mu) ** 2 + (c3 - mu) ** 2 + (cr - mu) ** 2) / 3.0)
        pct_cons[te_idx] = np.clip(mu - disagree_penalty * sd_m, 0.0, 1.0)

        # Side-Balanced Consensus (separate Long/Short calibration buffers so bull drift never starves Shorts!)
        b2 = _score_per_side_causal(te_idx, day_ids, sides, p_2, [float(x) for x in v2[vs == 1][-400:]], [float(x) for x in v2[vs == -1][-400:]])
        b3 = _score_per_side_causal(te_idx, day_ids, sides, p_3, [float(x) for x in v3[vs == 1][-400:]], [float(x) for x in v3[vs == -1][-400:]])
        br = _score_per_side_causal(te_idx, day_ids, sides, p_r, [float(x) for x in vr[vs == 1][-400:]], [float(x) for x in vr[vs == -1][-400:]])
        mu_b = (b2 + b3 + br) / 3.0
        sd_b = np.sqrt(((b2 - mu_b) ** 2 + (b3 - mu_b) ** 2 + (br - mu_b) ** 2) / 3.0)
        pct_cons_bal[te_idx] = np.clip(mu_b - disagree_penalty * sd_b, 0.0, 1.0)

    return BrainV3WFResult(
        pct_bin_d2=pct_d2, pct_bin_d3=pct_d3, pct_reg_d3=pct_rg,
        pct_dual=pct_dual, pct_cons=pct_cons, pct_cons_bal=pct_cons_bal,
        raw_bin_d2=raw_d2, raw_bin_d3=raw_d3, raw_reg_d3=raw_rg,
        d2_models=d2_models, d3_models=d3_models, reg_models=reg_models,
        d2_init_bufs=d2_init_bufs, d3_init_bufs=d3_init_bufs, reg_init_bufs=reg_init_bufs,
    )


def within_year_placebo_pvalue(
    r_net: np.ndarray,
    years: np.ndarray,
    selected_mask: np.ndarray,
    n_perm: int = 250,
    seed: int = 777,
) -> float:
    """
    Honest within-year stratified permutation test:
    Measures probability that randomly picking the EXACT same number of trades per year
    achieves >= the AI-selected Average R! Strict p < 0.05 required to prove real AI skill!
    """
    rng = np.random.default_rng(seed)
    valid = np.isfinite(r_net)
    sel = valid & selected_mask
    if sel.sum() < 20:
        return 1.0
    obs_avg = float(r_net[sel].mean())

    uy = np.unique(years[sel])
    yr_pools = []
    for y in uy:
        pool_r = r_net[valid & (years == y)]
        k = int((sel & (years == y)).sum())
        if k > 0 and len(pool_r) >= k:
            yr_pools.append((pool_r, k))
    if not yr_pools:
        return 1.0

    tot_k = sum(k for _, k in yr_pools)
    beats = 0
    for _ in range(n_perm):
        s_r = 0.0
        for pool_r, k in yr_pools:
            idx = rng.choice(len(pool_r), size=k, replace=False)
            s_r += float(pool_r[idx].sum())
        if (s_r / tot_k) >= obs_avg:
            beats += 1
    return float((beats + 1) / (n_perm + 1))
