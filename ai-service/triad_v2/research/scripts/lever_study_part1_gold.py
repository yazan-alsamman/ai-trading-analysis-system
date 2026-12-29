"""
GOLD APEX v5 — Comprehensive 7-Lever Trade-Count & Return Benchmark (Part 1: GOLD Levers #1–#6 & #7a).

Strictly locked to `<= 2025-12-31` (FULL 2026 stays 100% UNSEEN for MT5 blind verification!).
Evaluated under REAL FXPRO SPREADS (`FXPRO_REAL_COSTS`: 32 pts & `FXPRO_STRESS_COSTS`: 40 pts).
Zero edits to any `.mq5` / `.ex5` production files — pure scientific evaluation!

Tests EVERY SINGLE LEVER discussed with the user:
  - Baselines: `V5_17P` (with P13_Squeeze), `V5_16P_Conf15` (16 real-tick winners), `V5_16P_Conf0`
  - Lever #1: Tiered AI Relaxation (`-0.10 Flat`, `-0.15 @ 0.5x`, `-0.20 @ 0.5x`, `Smart Selective @ 0.6x`)
              + Per-Engine Marginal Slice EV Audit!
  - Lever #2: Faster Slot Turnover (`Cooldown 15m + MaxDay 4`, `EOD -> 2R TP`, `EOD -> PART_1R`)
  - Lever #3: Soft Portfolio Governor (`SoftDecay 15m`, `Cap3 15m`, `NoClusterCap`)
  - Lever #4: True M1 Bar-Level Risk-Free Breakeven Pyramiding (`max_conc 1->2` ONLY after trade #1 hits >= +1R & moves SL to BE!)
              vs Naive `max_conc=2` (unprotected stacking)
  - Lever #5: Conviction Sizing Spread (`0.55/1.00/1.60x`) & Targeted Risk (`0.50%`, `0.55%`)
  - Lever #6: Relaxing Physical Gates (`VG28 -> VG18 / OFF`, `CHOP -> OFF`) + Re-enabling 4 OFF v4 pillars
  - Lever #7a: Adding Symmetric Short Mirror `P02_InstBO_S` (Vol-Surge Downward Crash Breakout!)
  - Combos: Best clean synergies combining winning levers!
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

if r"d:\t" not in sys.path:
    sys.path.insert(0, r"d:\t")

import numpy as np
import pandas as pd
from numba import njit

from apex.config import BASE_COSTS
from apex.pillars import enforce_hard_stop_floor, filter_causal_engine_trades
from apex.pillars.p2_global_macro import run_p2_global_macro
from apex.pillars.p3_xasset_bo_silver import run_p3a_inst_bo, run_p3c_macro_conf_bo
from apex.pillars.p4_trend_dip import run_p4_trend_dip
from apex.pillars.p5_round50 import generate_p5_r50_candidates
from apex.pillars.p6_macd import run_p6_macd_arms
from apex.simulator import (
    EXIT_MODE_FIXED,
    EXIT_MODE_PARTIAL,
    EXIT_MODE_TRAIL,
    simulate_signal_df,
)
from apex_v4.data_v4 import V4_DEV_END, load_v4_data
from apex_v4.engines_v4 import build_v4_signal_df, generate_all_v4_raw_candidates
from apex_v4.features_v4 import extract_brain_v2_matrix
from apex_v4.ml_brain_v2 import walk_forward_dual_head
from apex_v5.costs_v5 import FXPRO_REAL_COSTS, FXPRO_STRESS_COSTS
from apex_v5.engines_v5 import build_v5_signal_df, generate_all_v5_raw_candidates
from apex_v5.engines_v5_batch2 import build_batch2_signal_df, generate_v5_batch2_candidates
from apex_v5.features_v5 import build_v5_features
from apex_v5.ml_brain_v3 import extract_brain_v3_matrix, walk_forward_brain_v3

OUT_DIR = Path(r"d:\t\reports\apex\v5\lever_study")
CACHE_DIR = OUT_DIR / "pool_cache"
TEST_YRS = [2019, 2020, 2021, 2022, 2023, 2024, 2025]


# ==============================================================================
# 1. TRUE M1 BAR-LEVEL BREAKEVEN PYRAMIDING SIMULATOR (NUMBA — ZERO LOOKAHEAD!)
# ==============================================================================
@njit(cache=True)
def _first_bar_reaching_r(
    high_p: np.ndarray,
    low_p: np.ndarray,
    spread_usd: np.ndarray,
    entry_idx: int,
    exit_idx: int,
    entry_px: float,
    side: int,
    sl_dist: float,
    trig_r: float,
    slip_usd: float,
) -> int:
    """Return earliest closed bar j in [entry_idx, exit_idx] where MFE >= trig_r * sl_dist, else -1."""
    target_usd = trig_r * sl_dist
    for j in range(entry_idx, exit_idx + 1):
        if side == 1:
            fav = (high_p[j] - slip_usd) - entry_px
        else:
            fav = entry_px - (low_p[j] + spread_usd[j] + slip_usd)
        if fav >= target_usd:
            return j
    return -1


@njit(cache=True)
def _resim_from_be(
    open_p: np.ndarray,
    high_p: np.ndarray,
    low_p: np.ndarray,
    spread_usd: np.ndarray,
    be_start_idx: int,
    orig_exit_idx: int,
    orig_r_net: float,
    entry_px: float,
    side: int,
    sl_dist: float,
    slip_usd: float,
    comm_oz: float,
) -> tuple[int, float]:
    """
    Once trade #1's stop is moved to Breakeven at bar `be_start_idx` (when trade #2 opens),
    check if BE stop is hit before `orig_exit_idx`. If hit, trade #1 exits at BE (~0R net - slip).
    If never hit, trade #1 keeps its original exit & r_net!
    """
    # Conservative BE level at entry_px (plus spread/comm offset so net ~ 0.0R)
    for j in range(be_start_idx, orig_exit_idx + 1):
        if side == 1:
            if low_p[j] <= entry_px:
                fill = min(open_p[j], entry_px) - slip_usd
                r_be = (fill - entry_px - comm_oz) / sl_dist
                return j, r_be
        else:
            if high_p[j] + spread_usd[j] >= entry_px:
                fill = max(open_p[j] + spread_usd[j], entry_px) + slip_usd
                r_be = (entry_px - fill - comm_oz) / sl_dist
                return j, r_be
    return orig_exit_idx, orig_r_net


def filter_be_pyramiding(
    df: pd.DataFrame,
    open_p: np.ndarray,
    high_p: np.ndarray,
    low_p: np.ndarray,
    spread_base: np.ndarray,
    spread_stress: np.ndarray,
    slip_base: float,
    comm_oz: float,
    slip_stress: float,
    max_per_day: int = 3,
    cooldown_min: int = 20,
    be_trig_r: float = 1.0,
) -> pd.DataFrame:
    """
    Strictly causal Risk-Free BE Pyramiding filter on a single pillar:
      - Normal `max_concurrent=1` unless open trade #1 has ALREADY reached `>= be_trig_r` (+1.0R)
        STRICTLY BEFORE signal #2's entry bar (`be_bar < eidx_2`)!
      - When trade #2 enters, trade #1's stop is tightened to Breakeven (`0R`) from `eidx_2` onward,
        and trade #1's `r_net` & `r_stress` & `exit_idx` are truthfully re-simulated if snap-back hits BE!
    """
    if len(df) == 0:
        return df.copy()
    d = df.sort_values("entry_utc_s").reset_index(drop=True).copy()
    n = len(d)
    eidx = d["entry_idx"].to_numpy(np.int64)
    xidx = d["exit_idx"].to_numpy(np.int64).copy()
    eutc = d["entry_utc_s"].to_numpy(np.int64)
    xutc = d["exit_utc_s"].to_numpy(np.int64).copy()
    epx = d["entry_px"].to_numpy(np.float64)
    sld = d["sl_dist"].to_numpy(np.float64)
    sides = d["side"].to_numpy(np.int8)
    ndays = d["ny_day_id"].to_numpy(np.int64)
    r_net = d["r_net"].to_numpy(np.float64).copy()
    r_str = d["r_stress"].to_numpy(np.float64).copy()

    # Precompute earliest bar each trade reaches +1.0R
    be_bar = np.full(n, -1, dtype=np.int64)
    for i in range(n):
        be_bar[i] = _first_bar_reaching_r(
            high_p, low_p, spread_base, int(eidx[i]), int(xidx[i]),
            float(epx[i]), int(sides[i]), float(sld[i]), be_trig_r, slip_base,
        )

    keep = np.zeros(n, dtype=np.bool_)
    open_rows: list[int] = []
    cur_day = -1
    day_cnt = 0
    last_en = -10**18
    cd_s = cooldown_min * 60

    for i in range(n):
        t = int(eutc[i])
        dy = int(ndays[i])
        # Retire already closed trades (using possibly tightened xidx)
        open_rows = [k for k in open_rows if int(xidx[k]) > int(eidx[i]) and int(xutc[k]) > t]
        if dy != cur_day:
            cur_day = dy
            day_cnt = 0
        if day_cnt >= max_per_day:
            continue
        if (t - last_en) < cd_s:
            continue

        if len(open_rows) == 0:
            keep[i] = True
            open_rows.append(i)
            day_cnt += 1
            last_en = t
        elif len(open_rows) == 1:
            k0 = open_rows[0]
            # Allow Risk-Free Pyramid ONLY if trade #1 is same direction & ALREADY reached +1.0R BEFORE bar eidx[i]!
            if sides[k0] == sides[i] and be_bar[k0] >= 0 and be_bar[k0] < eidx[i]:
                # Tighten trade #1's stop to BE from bar eidx[i] onward (honest snap-back simulation!)
                nx_b, nr_b = _resim_from_be(
                    open_p, high_p, low_p, spread_base, int(eidx[i]), int(xidx[k0]),
                    float(r_net[k0]), float(epx[k0]), int(sides[k0]), float(sld[k0]),
                    slip_base, comm_oz,
                )
                nx_s, nr_s = _resim_from_be(
                    open_p, high_p, low_p, spread_stress, int(eidx[i]), int(xidx[k0]),
                    float(r_str[k0]), float(epx[k0]), int(sides[k0]), float(sld[k0]),
                    slip_stress, comm_oz,
                )
                r_net[k0] = nr_b
                r_str[k0] = nr_s
                if nx_b < xidx[k0]:
                    xidx[k0] = nx_b
                keep[i] = True
                open_rows.append(i)
                day_cnt += 1
                last_en = t

    d["r_net"] = r_net
    d["r_stress"] = r_str
    d["exit_idx"] = xidx
    return d.loc[keep].reset_index(drop=True)


# ==============================================================================
# 2. SYMMETRIC SHORT MIRROR FOR P02_InstBO_L -> P02_InstBO_S (LEVER #7a)
# ==============================================================================
@njit(cache=True)
def _gen_inst_bo_short(
    close_p: np.ndarray,
    srv_mod: np.ndarray,
    datr: np.ndarray,
    m15_don_l20: np.ndarray,
    chop60: np.ndarray,
    vol_ratio: np.ndarray,
    ret_5d: np.ndarray,
    m15_closed: np.ndarray,
):
    """Strict mirror of E1a_InstBO_L for downward volatility-surge crash breakouts."""
    n = len(close_p)
    sig = np.zeros(n, dtype=np.int8)
    sl = np.zeros(n, dtype=np.float64)
    for i in range(60, n):
        if m15_closed[i] == 0:
            continue
        sm = int(srv_mod[i])
        if sm < 525 or sm > 1140:
            continue
        da = datr[i]; dl = m15_don_l20[i - 1]; eff = chop60[i]; vr = vol_ratio[i]; r5 = ret_5d[i]
        if np.isnan(da) or np.isnan(dl) or np.isnan(eff) or np.isnan(vr) or np.isnan(r5) or da <= 1e-9:
            continue
        if eff >= 0.35 and vr >= 1.25 and close_p[i] < dl and r5 < 0.0:
            sig[i] = -1
            sl[i] = 0.45 * da
    return sig, sl


def run_p3a_inst_bo_short(data, feats, costs) -> pd.DataFrame:
    sig, sl = _gen_inst_bo_short(
        feats["close"], feats["srv_mod"], feats["daily_atr14"],
        feats["m15_don_l20"], feats["choppiness_60m"], feats["vol_ratio_15_240"],
        feats["ret_5d"], feats["m15_closed"],
    )
    bi = np.flatnonzero(sig != 0).astype(np.int64)
    if len(bi) == 0:
        return pd.DataFrame()
    sl_adj = enforce_hard_stop_floor(
        sl[bi], feats["daily_atr14"][bi], feats["h1_atr24"][bi], feats["spread_pts"][bi],
        costs=BASE_COSTS, min_datr_mult=0.45, min_h1_mult=1.0,
    )
    sig_df = pd.DataFrame({
        "_rid": np.arange(len(bi), dtype=np.int64),
        "bar": bi,
        "side": sig[bi].astype(np.int8),
        "sl_dist": sl_adj,
        "tp_dist": np.zeros(len(bi), dtype=np.float64),
        "exit_mode": np.full(len(bi), EXIT_MODE_TRAIL, dtype=np.int8),
        "force_exit_s": np.zeros(len(bi), dtype=np.int64),
        "trail_trig_r": np.full(len(bi), 1.0, dtype=np.float64),
        "trail_off_r": np.full(len(bi), 0.75, dtype=np.float64),
        "pillar": "P02s_InstBO_S",
        "ny_day_id": feats["ny_day_id"][bi],
        "datr": feats["daily_atr14"][bi],
        "datr_bps": feats["daily_atr14"][bi] / np.maximum(feats["close"][bi], 1.0) * 10000.0,
        "ny_mins": feats["ny_mins"][bi],
        "morn_eff": feats["v5_morn_eff"][bi],
    })
    return simulate_signal_df(data, sig_df, costs=costs)


# ==============================================================================
# 3. GENERALIZED SHARED-ACCOUNT PORTFOLIO GOVERNOR (SUPPORTS ALL 7 LEVERS!)
# ==============================================================================
def _tier_conviction(p: np.ndarray, thr: float, mode: str, marginal_mult: float = 0.50) -> np.ndarray:
    """
    Supports:
      - 'tier3':      standard v4/v5 (0.70 / 1.00 / 1.30) above thr, plus marginal_mult if p < thr!
      - 'wide':       Lever #5 (0.55 / 1.00 / 1.60) above thr, plus marginal_mult if p < thr!
      - 'flat':       1.0 everywhere (or marginal_mult if p < thr)
    """
    out = np.ones(len(p), dtype=np.float64)
    if thr <= 0.0:
        return out
    span = max(1.0 - thr, 1e-6)
    rel = (p - thr) / span
    if mode == "wide":
        lo_m, md_m, hi_m = 0.55, 1.00, 1.60
    elif mode == "flat":
        lo_m, md_m, hi_m = 1.00, 1.00, 1.00
    else:
        lo_m, md_m, hi_m = 0.70, 1.00, 1.30

    for i in range(len(p)):
        if p[i] < thr - 1e-9:
            out[i] = marginal_mult
        elif rel[i] >= 0.6667:
            out[i] = hi_m
        elif rel[i] >= 0.3333:
            out[i] = md_m
        else:
            out[i] = lo_m
    return out


def run_governor(
    pillar_trades: dict[str, pd.DataFrame],
    all_days: pd.DatetimeIndex,
    start_date: str,
    end_date: str,
    r_col: str = "r_net",
    risk_pct: float = 0.0040,
    max_daily_loss: float = 0.030,
    max_net_dir: float = 0.035,
    max_tpd: int = 18,
    cluster_mode: str = "cap2",      # 'cap2', 'cap3', 'soft_decay', 'none'
    cluster_win_min: int = 30,
    conviction_mode: str = "tier3",  # 'tier3', 'wide', 'flat'
    marginal_mult: float = 0.50,
    conflict_block_min: int = 15,
    pillar_priority: list[str] | None = None,
) -> dict[str, Any]:
    days = all_days[(all_days >= start_date) & (all_days <= end_date)]
    prio_map = {p: idx for idx, p in enumerate(pillar_priority or list(pillar_trades.keys()))}

    parts = []
    for pname, df in pillar_trades.items():
        if df is None or len(df) == 0:
            continue
        td = pd.to_datetime(df["ny_date"])
        sub = df[(td >= start_date) & (td <= end_date)].copy()
        if len(sub) == 0:
            continue
        sub["pillar"] = pname
        sub["_prio"] = prio_map.get(pname, 99)
        orig_thr = float(sub["orig_thresh"].iloc[0]) if "orig_thresh" in sub.columns else float(sub["thresh"].iloc[0])
        p_arr = sub["p_score"].to_numpy(dtype=np.float64) if "p_score" in sub.columns else np.ones(len(sub))
        sub["conv_mult"] = _tier_conviction(p_arr, orig_thr, conviction_mode, marginal_mult=marginal_mult)
        parts.append(sub)

    if not parts:
        return dict(n=0, tr_d=0.0, wr=0.0, pf=0.0, sh=0.0, cagr=0.0, dd=0.0, calmar=0.0, rf=0.0, net_usd=0.0, tot_r=0.0, avgr=0.0)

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
    day_eq = 100_000.0
    cur_d = None
    day_real_pct = 0.0
    day_cnt = 0
    cl_win_s = cluster_win_min * 60
    cb_s = conflict_block_min * 60

    def settle(now_s: int):
        nonlocal open_pos, eq_comp, day_real_pct
        st = []
        for en_s, ex_s, sd_, rf_, pf_, pu_, pd_ in open_pos:
            if ex_s <= now_s:
                eq_comp += pu_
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
            open_pos = []
            cur_d = dy; day_eq = eq_comp; day_real_pct = 0.0; day_cnt = 0

        if day_real_pct <= -max_daily_loss:
            continue
        if day_cnt >= max_tpd:
            continue

        if cb_s > 0:
            if any((ps == -sd) and ((t - en_s) <= cb_s) for (en_s, _, ps, _, _, _, _) in open_pos):
                continue

        recent = [(et, es) for (et, es) in recent if (t - et) <= cl_win_s]
        n_cl = sum(1 for (et, es) in recent if es == sd)

        wt = float(cmults[i])
        if cluster_mode == "cap2":
            if n_cl >= 2: continue
        elif cluster_mode == "cap3":
            if n_cl >= 3: continue
        elif cluster_mode == "soft_decay":
            if n_cl == 1: wt *= 0.80
            elif n_cl == 2: wt *= 0.55
            elif n_cl == 3: wt *= 0.35
            elif n_cl >= 4: continue
        elif cluster_mode == "none":
            pass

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

    return dict(
        n=len(acc), tr_d=len(acc) / max(len(days), 1),
        wr=float((warr > 0).mean()) * 100.0 if len(warr) else 0.0,
        pf=pf, sh=sh, cagr=cagr, dd=dd_pct, calmar=calmar, rf=rf_val,
        net_usd=net_usd, tot_r=float(daily_r.sum()), avgr=float(warr.mean()) if len(warr) else 0.0,
        daily_r=daily_r,
    )


# ==============================================================================
# 4. BUILD & CACHE FULL UNFILTERED OOS SCORED POOL (1x ~90s, THEN INSTANT!)
# ==============================================================================
def _attach_stress_and_meta(sb: pd.DataFrame, ss: pd.DataFrame, feats: dict[str, np.ndarray]) -> pd.DataFrame:
    out = sb.copy()
    if "_rid" in out.columns and "_rid" in ss.columns:
        smap = ss.drop_duplicates("_rid").set_index("_rid")["r_net"]
        out["r_stress"] = out["_rid"].map(smap).fillna(out["r_net"] - 0.04)
    else:
        smap = ss.drop_duplicates("bar").set_index("bar")["r_net"]
        out["r_stress"] = out["bar"].map(smap).fillna(out["r_net"] - 0.04)
    bi = out["bar"].to_numpy(np.int64)
    out["datr"] = feats["daily_atr14"][bi]
    out["datr_bps"] = feats["daily_atr14"][bi] / np.maximum(feats["close"][bi], 1.0) * 10000.0
    out["ny_mins"] = feats["ny_mins"][bi]
    out["morn_eff"] = feats["v5_morn_eff"][bi]
    return out


def build_or_load_scored_pool(data, feats) -> dict[str, pd.DataFrame]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    done_flag = CACHE_DIR / "_ALL_BUILT_v1.ok"
    if done_flag.exists():
        pool = {}
        for pq in sorted(CACHE_DIR.glob("*.parquet")):
            pool[pq.stem] = pd.read_parquet(pq)
        print(f"Loaded {len(pool)} cached unfiltered OOS engine streams from {CACHE_DIR}")
        return pool

    print("Building & caching unfiltered OOS scored streams for ALL 17 + 4 OFF + InstBO_S + Fast-Exit variants...")
    raw_v4 = generate_all_v4_raw_candidates(data, feats)
    raw_v5 = generate_all_v5_raw_candidates(data, feats)
    raw_b2 = generate_v5_batch2_candidates(data, feats)
    pool: dict[str, pd.DataFrame] = {}

    def save(key: str, df: pd.DataFrame):
        df = df[df["year"] >= 2020].copy().reset_index(drop=True)
        pool[key] = df
        df.to_parquet(CACHE_DIR / f"{key}.parquet", index=False)
        print(f"  [CACHED {key:24s}] rows={len(df):5d}")

    # --- P01 GlobalMacro (Rule) ---
    p1 = _attach_stress_and_meta(run_p2_global_macro(data, feats, costs=FXPRO_REAL_COSTS),
                                 run_p2_global_macro(data, feats, costs=FXPRO_STRESS_COSTS), feats)
    p1["p_score"] = 1.0; p1["orig_thresh"] = 0.0; p1["thresh"] = 0.0
    save("P01_GlobalMacro", p1)

    # --- P02 InstBO Long (Rule) + P02s InstBO Short (Lever #7a!) ---
    p2 = _attach_stress_and_meta(run_p3a_inst_bo(data, feats, costs=FXPRO_REAL_COSTS),
                                 run_p3a_inst_bo(data, feats, costs=FXPRO_STRESS_COSTS), feats)
    p2["p_score"] = 1.0; p2["orig_thresh"] = 0.0; p2["thresh"] = 0.0
    save("P02_InstBO_L", p2)

    p2s = _attach_stress_and_meta(run_p3a_inst_bo_short(data, feats, costs=FXPRO_REAL_COSTS),
                                  run_p3a_inst_bo_short(data, feats, costs=FXPRO_STRESS_COSTS), feats)
    p2s["p_score"] = 1.0; p2s["orig_thresh"] = 0.0; p2s["thresh"] = 0.0
    save("P02s_InstBO_S", p2s)

    # --- P03 Round50 AI (22f BIN, orig thr 0.60) ---
    p5_sig, p5_X22 = generate_p5_r50_candidates(data, feats)
    p5_sig = p5_sig.copy(); p5_sig["_rid"] = np.arange(len(p5_sig), dtype=np.int64)
    p5 = _attach_stress_and_meta(simulate_signal_df(data, p5_sig, costs=FXPRO_REAL_COSTS),
                                 simulate_signal_df(data, p5_sig, costs=FXPRO_STRESS_COSTS), feats)
    X_p5 = p5_X22.iloc[p5["_rid"].to_numpy()].reset_index(drop=True)
    wf_p5 = walk_forward_dual_head(
        X_p5, p5["r_net"].to_numpy(), p5["year"].to_numpy(), p5["ny_day_id"].to_numpy(), p5["side"].to_numpy(),
        test_years=[2020, 2021, 2022, 2023, 2024, 2025], half_life_years=0.0,
        max_depth=3, num_leaves=8, min_child_samples=150, n_estimators=200,
    )
    p5["p_score"] = wf_p5.pct_cls; p5["orig_thresh"] = 0.60; p5["thresh"] = 0.60
    save("P03_Round50_AI", p5[np.isfinite(p5["p_score"])])

    # --- P04 MACD MetaAI (36f REG, orig thr 0.30) ---
    p6 = _attach_stress_and_meta(run_p6_macd_arms(data, feats, costs=FXPRO_REAL_COSTS)["vol_macro"],
                                 run_p6_macd_arms(data, feats, costs=FXPRO_STRESS_COSTS)["vol_macro"], feats)
    X_p6 = extract_brain_v2_matrix(data, feats, p6["bar"].to_numpy(np.int64), p6["side"].to_numpy(np.int8), p6["sl_dist"].to_numpy(np.float64))
    wf_p6 = walk_forward_dual_head(
        X_p6, p6["r_net"].to_numpy(), p6["year"].to_numpy(), p6["ny_day_id"].to_numpy(), p6["side"].to_numpy(),
        test_years=[2020, 2021, 2022, 2023, 2024, 2025], half_life_years=2.5,
        max_depth=3, num_leaves=6, min_child_samples=60, n_estimators=150, min_train_rows=180,
    )
    p6["p_score"] = wf_p6.pct_reg; p6["orig_thresh"] = 0.30; p6["thresh"] = 0.30
    save("P04_MACD_MetaAI", p6[np.isfinite(p6["p_score"])])

    # --- Helper for v4 pillars (also saves Fast-Exit TP20 & PART_1R clones for EOD pillars!) ---
    def do_v4(key: str, ename: str, sl_h1: float, sl_df: float, ek: str, mcs: int, head: str, thr: float, save_fast_exits: bool = False):
        bi, sd, fid = raw_v4[ename]
        sdf = build_v4_signal_df(data, feats, bi, sd, ename, sl_h1_mult=sl_h1, sl_datr_floor=sl_df, exit_kind=ek, fam_id=fid, costs=FXPRO_REAL_COSTS)
        df = _attach_stress_and_meta(simulate_signal_df(data, sdf, costs=FXPRO_REAL_COSTS),
                                     simulate_signal_df(data, sdf, costs=FXPRO_STRESS_COSTS), feats)
        if head == "RULE":
            sc = np.ones(len(df), dtype=np.float64)
        else:
            Xe = extract_brain_v2_matrix(data, feats, df["bar"].to_numpy(np.int64), df["side"].to_numpy(np.int8), df["sl_dist"].to_numpy(np.float64), df["fam_id"].to_numpy(np.int8))
            wf = walk_forward_dual_head(
                Xe, df["r_net"].to_numpy(), df["year"].to_numpy(), df["ny_day_id"].to_numpy(), df["side"].to_numpy(),
                test_years=TEST_YRS, half_life_years=2.5, max_depth=3, num_leaves=8, min_child_samples=mcs, n_estimators=200, min_train_rows=250,
            )
            sc = wf.pct_dual if head == "DUAL" else (wf.pct_reg if head == "REG" else wf.pct_cls)
        df["p_score"] = sc; df["orig_thresh"] = thr; df["thresh"] = thr
        save(key, df[np.isfinite(df["p_score"])])

        if save_fast_exits:
            smap_score = df.set_index("_rid")["p_score"]
            for alt_ek, alt_suf in (("TP_20R", "TP20"), ("PART_1R", "PART1R")):
                sdf_a = build_v4_signal_df(data, feats, bi, sd, ename, sl_h1_mult=sl_h1, sl_datr_floor=sl_df, exit_kind=alt_ek, fam_id=fid, costs=FXPRO_REAL_COSTS)
                dfa = _attach_stress_and_meta(simulate_signal_df(data, sdf_a, costs=FXPRO_REAL_COSTS),
                                              simulate_signal_df(data, sdf_a, costs=FXPRO_STRESS_COSTS), feats)
                dfa["p_score"] = dfa["_rid"].map(smap_score)
                dfa["orig_thresh"] = thr; dfa["thresh"] = thr
                save(f"{key}__{alt_suf}", dfa[np.isfinite(dfa["p_score"])])

    do_v4("P05_StructLvl",   "R1_StructLevels_v2", 1.50, 0.35, "EOD",     150, "DUAL", 0.80, save_fast_exits=True)
    do_v4("P06_Ext10d_Trail","R5_Extreme10d",      1.50, 0.40, "PART_1R",  80, "RULE", 0.00)
    do_v4("P07_AsiaSGE_AI",  "N1_AsiaShanghai",    1.25, 0.35, "TP_16R",   80, "REG",  0.70)
    do_v4("P08_DipH4_AI",    "R4_DipH4_Comb",      1.25, 0.35, "EOD",     150, "DUAL", 0.80, save_fast_exits=True)
    do_v4("P09_Swarm_AI",    "R2_SwarmConsensus",  1.25, 0.35, "EOD",     150, "BIN",  0.80, save_fast_exits=True)

    # --- 4 OFF v4 Pillars (for Lever #6c!) ---
    p3c = _attach_stress_and_meta(run_p3c_macro_conf_bo(data, feats, costs=FXPRO_REAL_COSTS),
                                  run_p3c_macro_conf_bo(data, feats, costs=FXPRO_STRESS_COSTS), feats)
    p3c["p_score"] = 1.0; p3c["orig_thresh"] = 0.0; p3c["thresh"] = 0.0
    save("OFF_P3c_MacroConfBO", p3c)

    p4d = _attach_stress_and_meta(run_p4_trend_dip(data, feats, costs=FXPRO_REAL_COSTS),
                                  run_p4_trend_dip(data, feats, costs=FXPRO_STRESS_COSTS), feats)
    p4d["p_score"] = 1.0; p4d["orig_thresh"] = 0.0; p4d["thresh"] = 0.0
    save("OFF_P4_TrendDip", p4d)

    do_v4("OFF_P8_FixPM",    "R7_FixPM_London",    1.25, 0.35, "EOD",      80, "RULE", 0.00)
    do_v4("OFF_P10_TSMOM",   "R8_TSMOM_NY",        1.25, 0.35, "EOD",      80, "REG",  0.70)

    # --- v5 Batch-1 & Batch-2 Champions (EXACT v5 Brain v3 specs!) ---
    def do_v5(key: str, raw_src: dict, ename: str, sl_h1: float, ek: str, mcs: int, head: str, thr: float, use_44f: bool, is_b2: bool = False, save_fast_exits: bool = False):
        bi, sd, fid = raw_src[ename]
        b_fn = build_batch2_signal_df if is_b2 else build_v5_signal_df
        sdf = b_fn(data, feats, bi, sd, ename, sl_h1_mult=sl_h1, sl_datr_floor=0.35, exit_kind=ek, fam_id=fid).copy()
        sdf["_rid"] = np.arange(len(sdf), dtype=np.int64)
        df = _attach_stress_and_meta(simulate_signal_df(data, sdf, costs=FXPRO_REAL_COSTS),
                                     simulate_signal_df(data, sdf, costs=FXPRO_STRESS_COSTS), feats)
        if head == "RULE":
            sc = np.ones(len(df), dtype=np.float64)
        else:
            ext_fn = extract_brain_v3_matrix if use_44f else extract_brain_v2_matrix
            Xe = ext_fn(data, feats, df["bar"].to_numpy(np.int64), df["side"].to_numpy(np.int8), df["sl_dist"].to_numpy(np.float64), df["fam_id"].to_numpy(np.int8))
            wf = walk_forward_brain_v3(
                Xe, df["r_net"].to_numpy(), df["year"].to_numpy(), df["ny_day_id"].to_numpy(), df["side"].to_numpy(),
                test_years=TEST_YRS, half_life_years=2.5, min_child_samples=mcs, n_estimators=180, min_train_rows=180,
            )
            sc = {"CONS": wf.pct_cons, "DUAL": wf.pct_dual, "BIN": wf.pct_bin_d3, "REG": wf.pct_reg_d3}[head]
        df["p_score"] = sc; df["orig_thresh"] = thr; df["thresh"] = thr
        save(key, df[np.isfinite(df["p_score"])])

        if save_fast_exits:
            smap_score = df.set_index("_rid")["p_score"]
            for alt_ek, alt_suf in (("TP_20R", "TP20"), ("PARTIAL_1R", "PART1R")):
                sdf_a = b_fn(data, feats, bi, sd, ename, sl_h1_mult=sl_h1, sl_datr_floor=0.35, exit_kind=alt_ek, fam_id=fid).copy()
                sdf_a["_rid"] = np.arange(len(sdf_a), dtype=np.int64)
                dfa = _attach_stress_and_meta(simulate_signal_df(data, sdf_a, costs=FXPRO_REAL_COSTS),
                                              simulate_signal_df(data, sdf_a, costs=FXPRO_STRESS_COSTS), feats)
                dfa["p_score"] = dfa["_rid"].map(smap_score)
                dfa["orig_thresh"] = thr; dfa["thresh"] = thr
                save(f"{key}__{alt_suf}", dfa[np.isfinite(dfa["p_score"])])

    do_v5("P10_Round100_AI",   raw_v5, "V5_E1_Round100Gamma", 1.25, "TP_20R",     50, "CONS", 0.60, False)
    do_v5("P11_NarrowAsia_AI", raw_v5, "V5_B2_NarrowAsiaLon", 1.25, "EOD",        60, "BIN",  0.75, True, save_fast_exits=True)
    do_v5("P12_VolSpike_AI",   raw_v5, "V5_E2_VolSpikeBoth",  1.25, "TP_16R",    100, "DUAL", 0.75, True)
    do_v5("P13_Squeeze_AI",    raw_v5, "V5_B1_SqueezeRelease",1.25, "TP_20R",    120, "BIN",  0.75, True)
    do_v5("P14_H1Keltner_AI",  raw_b2, "V5_F4_H1_Keltner",    1.50, "EOD",        80, "BIN",  0.70, True, is_b2=True, save_fast_exits=True)
    do_v5("P15_VWAPRec_AI",    raw_b2, "V5_F5_VWAP_Reclaim",  1.25, "EOD",       110, "CONS", 0.70, True, is_b2=True, save_fast_exits=True)
    do_v5("P16_Turtle5d_AI",   raw_b2, "V5_F6a_Turtle5d_BO",  1.50, "PARTIAL_1R", 50, "REG",  0.60, True, is_b2=True)
    do_v5("P17_Turtle20d",     raw_b2, "V5_F6b_Turtle20d_BO", 1.50, "PARTIAL_1R", 50, "RULE", 0.00, True, is_b2=True)

    done_flag.write_text("ok", encoding="utf-8")
    return pool


# ==============================================================================
# 5. ENGINE SPEC TABLE & FILTER HELPER
# ==============================================================================
# (key, orig_thr, vg28, chop, max_conc, max_day, cd_min, is_eod, is_trend_pyr)
ENGINE_SPECS = [
    ("P01_GlobalMacro",   0.00, False, False, 1, 1, 30, False, False),
    ("P02_InstBO_L",      0.00, False, False, 1, 2, 30, False, True),
    ("P03_Round50_AI",    0.60, False, False, 2, 3, 15, False, True),
    ("P04_MACD_MetaAI",   0.30, False, False, 1, 2, 30, False, False),
    ("P05_StructLvl",     0.80, False, False, 2, 3, 15, True,  True),
    ("P06_Ext10d_Trail",  0.00, False, False, 1, 2, 30, False, True),
    ("P07_AsiaSGE_AI",    0.70, True,  False, 1, 2, 45, False, False),
    ("P08_DipH4_AI",      0.80, False, False, 1, 3, 30, True,  False),
    ("P09_Swarm_AI",      0.80, True,  False, 1, 3, 30, True,  False),
    ("P10_Round100_AI",   0.60, False, True,  1, 2, 30, False, True),
    ("P11_NarrowAsia_AI", 0.75, True,  False, 1, 2, 30, True,  False),
    ("P12_VolSpike_AI",   0.75, True,  True,  1, 2, 30, False, False),
    ("P13_Squeeze_AI",    0.75, True,  True,  1, 2, 30, False, False),
    ("P14_H1Keltner_AI",  0.70, False, True,  1, 2, 30, True,  True),
    ("P15_VWAPRec_AI",    0.70, True,  False, 1, 2, 30, True,  True),
    ("P16_Turtle5d_AI",   0.60, False, True,  1, 2, 30, False, True),
    ("P17_Turtle20d",     0.00, False, True,  1, 2, 30, False, True),
]
CLEAN_16_KEYS = [s[0] for s in ENGINE_SPECS if s[0] != "P13_Squeeze_AI"]


def apply_engine_gates(
    df: pd.DataFrame,
    thr: float,
    use_vg: str = "vg28",    # 'vg28', 'vg18', 'off'
    use_chop: bool = True,
    orig_vg: bool = False,
    orig_chop: bool = False,
) -> pd.DataFrame:
    m = np.ones(len(df), dtype=bool)
    if thr > 0.0:
        m &= (df["p_score"].to_numpy(np.float64) >= thr)
    if orig_vg and use_vg != "off":
        if use_vg == "vg28":
            m &= ((df["datr"] >= 28.0) & (df["datr_bps"] >= 120.0)).to_numpy()
        elif use_vg == "vg18":
            m &= ((df["datr"] >= 18.0) & (df["datr_bps"] >= 80.0)).to_numpy()
    if orig_chop and use_chop:
        nm = df["ny_mins"].to_numpy()
        ef = df["morn_eff"].to_numpy(np.float64)
        m &= np.where((nm >= 540) & np.isfinite(ef), ef >= 0.25, True)
    return df.loc[m].copy()


def build_book(
    pool: dict[str, pd.DataFrame],
    data,
    keys: list[str],
    feats: dict[str, np.ndarray] | None = None,
    relax_delta: float = 0.0,
    relax_only_keys: set[str] | None = None,
    cd_override: int | None = None,
    max_day_boost: int = 0,
    eod_alt_suffix: str | None = None,
    use_vg: str = "vg28",
    use_chop: bool = True,
    pyramid_mode: str = "none",  # 'none', 'be_all', 'be_trend', 'naive_mc2'
    extra_keys: list[tuple[str, int, int, int]] | None = None,
) -> dict[str, pd.DataFrame]:
    spec_map = {s[0]: s for s in ENGINE_SPECS}
    op = data.df["open"].to_numpy(np.float64)
    hp = data.df["high"].to_numpy(np.float64)
    lp = data.df["low"].to_numpy(np.float64)
    raw_sp_pts = feats["spread_pts"] if (feats is not None and "spread_pts" in feats) else np.zeros(len(op), dtype=np.float64)
    sp_base = np.maximum(raw_sp_pts, FXPRO_REAL_COSTS.min_spread_pts) * 0.01
    sp_str = np.maximum(raw_sp_pts, FXPRO_STRESS_COSTS.min_spread_pts) * 0.01
    book: dict[str, pd.DataFrame] = {}

    for k in keys:
        _, orig_thr, orig_vg, orig_chop, mc, mpd, cd, is_eod, is_tr = spec_map[k]
        src_k = f"{k}__{eod_alt_suffix}" if (eod_alt_suffix and is_eod and f"{k}__{eod_alt_suffix}" in pool) else k
        raw = pool[src_k]
        eff_thr = orig_thr
        if orig_thr > 0.0 and relax_delta > 0.0:
            if relax_only_keys is None or k in relax_only_keys:
                eff_thr = max(0.15, orig_thr - relax_delta)
        sub = apply_engine_gates(raw, eff_thr, use_vg=use_vg, use_chop=use_chop, orig_vg=orig_vg, orig_chop=orig_chop)
        eff_cd = min(cd, cd_override) if cd_override is not None else cd
        eff_mpd = mpd + max_day_boost

        if pyramid_mode == "be_all" or (pyramid_mode == "be_trend" and is_tr):
            book[k] = filter_be_pyramiding(
                sub, op, hp, lp, sp_base, sp_str,
                FXPRO_REAL_COSTS.slippage_per_side_usd, FXPRO_REAL_COSTS.commission_per_lot_rt / 100.0,
                FXPRO_STRESS_COSTS.slippage_per_side_usd,
                max_per_day=eff_mpd + 1, cooldown_min=min(eff_cd, 20), be_trig_r=1.0,
            )
        elif pyramid_mode == "naive_mc2":
            book[k] = filter_causal_engine_trades(sub, max_concurrent=max(mc, 2), max_per_day=eff_mpd + 1, cooldown_min=min(eff_cd, 20))
        else:
            book[k] = filter_causal_engine_trades(sub, max_concurrent=mc, max_per_day=eff_mpd, cooldown_min=eff_cd)

    if extra_keys:
        for ek, mc, mpd, cd in extra_keys:
            raw = pool[ek]
            if ek == "OFF_P10_TSMOM":
                sub = raw[(raw["p_score"] >= 0.70) & (raw["datr"] >= 28.0) & (raw["datr_bps"] >= 120.0)].copy()
            elif ek == "OFF_P8_FixPM":
                sub = raw[(raw["datr"] >= 28.0) & (raw["datr_bps"] >= 120.0)].copy()
            else:
                sub = raw.copy()
            book[ek] = filter_causal_engine_trades(sub, max_concurrent=mc, max_per_day=mpd, cooldown_min=cd)

    return book


def main():
    t0 = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print("=== GOLD APEX v5: 7-LEVER SCIENTIFIC BENCHMARK (STRICT <= 2025-12-31 | 32-pt & 40-pt FXPRO) ===")
    data = load_v4_data(end_date=V4_DEV_END)
    feats = build_v5_features(data)
    all_days = pd.DatetimeIndex(sorted(pd.to_datetime(pd.unique(data.ny_date))))
    pool = build_or_load_scored_pool(data, feats)

    # ==========================================================================
    # DIAGNOSTIC A: PER-ENGINE MARGINAL AI SLICE EV AUDIT (LEVER #1)
    # ==========================================================================
    print("\n=== DIAGNOSTIC 1: PER-ENGINE MARGINAL AI SLICE EV ([thr - 0.15, thr) at 32-pt & 40-pt) ===")
    print(f"{'Engine':20s} | {'Core N6':>7s} {'Core AvgR':>9s} {'Core PF':>7s} | {'Marg N6':>7s} {'Marg 32R':>9s} {'Marg 40R':>9s} {'Marg24 R':>9s} | {'Pass?'}")
    print("-" * 102)
    smart_relax_keys: set[str] = set()
    for k, orig_thr, orig_vg, orig_chop, mc, mpd, cd, _, _ in ENGINE_SPECS:
        if orig_thr <= 0.0 or k == "P13_Squeeze_AI":
            continue
        raw = pool[k]
        # Core slice
        core = apply_engine_gates(raw, orig_thr, "vg28", True, orig_vg, orig_chop)
        core = filter_causal_engine_trades(core, max_concurrent=mc, max_per_day=mpd, cooldown_min=cd)
        # Marginal slice ONLY: [orig_thr - 0.15, orig_thr)
        lo_t = max(0.15, orig_thr - 0.15)
        marg_raw = apply_engine_gates(raw, lo_t, "vg28", True, orig_vg, orig_chop)
        marg_raw = marg_raw[marg_raw["p_score"] < orig_thr].copy()
        marg = filter_causal_engine_trades(marg_raw, max_concurrent=mc, max_per_day=mpd, cooldown_min=cd)
        c_r = core["r_net"].to_numpy()
        c_pf = float(c_r[c_r > 0].sum() / max(-c_r[c_r < 0].sum(), 1e-12)) if len(c_r) else 0.0
        m32 = float(marg["r_net"].mean()) if len(marg) else 0.0
        m40 = float(marg["r_stress"].mean()) if len(marg) else 0.0
        m24_df = marg[marg["year"] >= 2024]
        m24 = float(m24_df["r_net"].mean()) if len(m24_df) else 0.0
        ok = (len(marg) >= 40) and (m32 > 0.03) and (m40 > 0.01) and (m24 > 0.02)
        if ok:
            smart_relax_keys.add(k)
        print(f"{k:20s} | {len(core):7d} {float(c_r.mean()):+9.4f} {c_pf:7.3f} | {len(marg):7d} {m32:+9.4f} {m40:+9.4f} {m24:+9.4f} | {'YES' if ok else 'NO'}")
    print(f"Smart-Selective Relax Winners ({len(smart_relax_keys)}): {sorted(smart_relax_keys)}")

    # Diagnostic B: Standalone P02_InstBO_S (Lever #7a)
    p2s_df = filter_causal_engine_trades(pool["P02s_InstBO_S"], max_concurrent=1, max_per_day=2, cooldown_min=30)
    r6 = p2s_df["r_net"].to_numpy(); s6 = p2s_df["r_stress"].to_numpy()
    r24 = p2s_df[p2s_df["year"] >= 2024]["r_net"].to_numpy()
    pf6 = float(r6[r6 > 0].sum() / max(-r6[r6 < 0].sum(), 1e-12)) if len(r6) else 0.0
    pf6s = float(s6[s6 > 0].sum() / max(-s6[s6 < 0].sum(), 1e-12)) if len(s6) else 0.0
    pf24 = float(r24[r24 > 0].sum() / max(-r24[r24 < 0].sum(), 1e-12)) if len(r24) else 0.0
    print(f"\n=== DIAGNOSTIC 2: STANDALONE P02_InstBO_S (Crash Short Mirror) ===")
    print(f"  6-Yr (2020-2025): N={len(r6):4d} | WR={(r6>0).mean()*100:.1f}% | PF32={pf6:.3f} | PF40={pf6s:.3f} | AvgR={r6.mean():+.4f}")
    print(f"  2-Yr (2024-2025): N={len(r24):4d} | WR={(r24>0).mean()*100 if len(r24) else 0:.1f}% | PF32={pf24:.3f} | AvgR={r24.mean() if len(r24) else 0:+.4f}")

    # ==========================================================================
    # MAIN 7-LEVER HEAD-TO-HEAD BENCHMARK TABLE
    # ==========================================================================
    hdr = (
        f"{'Experiment / Lever':28s} | "
        f"{'Tr24':>4s} {'PF24 /St40':>11s} {'Sh24':>4s} {'CAGR24':>7s} {'DD24':>7s} {'Cal24':>5s} | "
        f"{'Tr6y':>4s} {'PF6y /St40':>11s} {'Sh6y':>4s} {'CAG6y':>6s} {'DD6y':>7s} {'Net6y$':>9s} {'RF6y':>5s}"
    )
    print("\n" + "=" * len(hdr))
    print("FULL 7-LEVER HEAD-TO-HEAD BENCHMARK (FXPRO 32-pt & 40-pt STRESS | STRICT <= 2025-12-31)")
    print("=" * len(hdr))
    print(hdr)
    print("-" * len(hdr))

    results = []

    def run_exp(label: str, book: dict[str, pd.DataFrame], **gkw):
        m24 = run_governor(book, all_days, "2024-01-01", "2025-12-31", r_col="r_net", **gkw)
        s24 = run_governor(book, all_days, "2024-01-01", "2025-12-31", r_col="r_stress", **gkw)
        m6  = run_governor(book, all_days, "2020-01-01", "2025-12-31", r_col="r_net", **gkw)
        s6  = run_governor(book, all_days, "2020-01-01", "2025-12-31", r_col="r_stress", **gkw)
        print(
            f"{label:28s} | "
            f"{m24['tr_d']:4.2f} {m24['pf']:5.3f}/{s24['pf']:5.3f} {m24['sh']:4.2f} {m24['cagr']:+6.1f}% {m24['dd']:+6.2f}% {m24['calmar']:5.2f} | "
            f"{m6['tr_d']:4.2f} {m6['pf']:5.3f}/{s6['pf']:5.3f} {m6['sh']:4.2f} {m6['cagr']:+5.1f}% {m6['dd']:+6.2f}% {m6['net_usd']:+9.0f} {m6['rf']:5.1f}"
        )
        results.append(dict(
            label=label,
            tr24=m24["tr_d"], pf24=m24["pf"], pf24_st=s24["pf"], sh24=m24["sh"], cagr24=m24["cagr"], dd24=m24["dd"], cal24=m24["calmar"],
            tr6=m6["tr_d"], pf6=m6["pf"], pf6_st=s6["pf"], sh6=m6["sh"], cagr6=m6["cagr"], dd6=m6["dd"], net6=m6["net_usd"], rf6=m6["rf"],
        ))

    # --- BASELINES ---
    b17 = build_book(pool, data, [s[0] for s in ENGINE_SPECS])
    b16 = build_book(pool, data, CLEAN_16_KEYS)
    run_exp("B0_V5_17P (current v5.00)",   b17, risk_pct=0.0040, conflict_block_min=15)
    run_exp("B1_V5_16P_Conf15 (no P13)",   b16, risk_pct=0.0040, conflict_block_min=15)
    run_exp("B2_V5_16P_Conf0  (CLEAN)",    b16, risk_pct=0.0040, conflict_block_min=0)
    print("-" * len(hdr))

    # --- LEVER #1: TIERED AI RELAXATION ---
    l1a = build_book(pool, data, CLEAN_16_KEYS, relax_delta=0.10)
    l1b = build_book(pool, data, CLEAN_16_KEYS, relax_delta=0.15)
    l1c = build_book(pool, data, CLEAN_16_KEYS, relax_delta=0.20)
    l1d = build_book(pool, data, CLEAN_16_KEYS, relax_delta=0.15, relax_only_keys=smart_relax_keys)
    run_exp("L1a_AI_Relax10_Normal",       l1a, risk_pct=0.0040, conflict_block_min=0, marginal_mult=0.70)
    run_exp("L1b_AI_Relax15_Tier05",       l1b, risk_pct=0.0040, conflict_block_min=0, marginal_mult=0.50)
    run_exp("L1c_AI_Relax20_Tier05",       l1c, risk_pct=0.0040, conflict_block_min=0, marginal_mult=0.50)
    run_exp("L1d_AI_SmartSel15_Tier06",    l1d, risk_pct=0.0040, conflict_block_min=0, marginal_mult=0.60)
    print("-" * len(hdr))

    # --- LEVER #2: FASTER SLOT TURNOVER ---
    l2a = build_book(pool, data, CLEAN_16_KEYS, cd_override=15, max_day_boost=2)
    l2b = build_book(pool, data, CLEAN_16_KEYS, cd_override=15, max_day_boost=2, eod_alt_suffix="TP20")
    l2c = build_book(pool, data, CLEAN_16_KEYS, cd_override=15, max_day_boost=2, eod_alt_suffix="PART1R")
    run_exp("L2a_FastCD15_MaxDay+2",       l2a, risk_pct=0.0040, conflict_block_min=0)
    run_exp("L2b_EOD_to_TP20_FastCD",      l2b, risk_pct=0.0040, conflict_block_min=0)
    run_exp("L2c_EOD_to_PART1R_FastCD",    l2c, risk_pct=0.0040, conflict_block_min=0)
    print("-" * len(hdr))

    # --- LEVER #3: SOFT PORTFOLIO GOVERNOR ---
    run_exp("L3a_SoftDecay_15m_Dir4.5",    b16, risk_pct=0.0040, conflict_block_min=0, cluster_mode="soft_decay", cluster_win_min=15, max_net_dir=0.045, max_tpd=25)
    run_exp("L3b_Cap3_15m_Dir4.5",         b16, risk_pct=0.0040, conflict_block_min=0, cluster_mode="cap3",       cluster_win_min=15, max_net_dir=0.045, max_tpd=25)
    run_exp("L3c_NoClusterCap_Dir5.0",     b16, risk_pct=0.0040, conflict_block_min=0, cluster_mode="none",       cluster_win_min=15, max_net_dir=0.050, max_tpd=30)
    print("-" * len(hdr))

    # --- LEVER #4: RISK-FREE BREAKEVEN PYRAMIDING (TRUE M1 BAR REPLAY!) ---
    l4a = build_book(pool, data, CLEAN_16_KEYS, feats=feats, pyramid_mode="be_all")
    l4b = build_book(pool, data, CLEAN_16_KEYS, feats=feats, pyramid_mode="be_trend")
    l4c = build_book(pool, data, CLEAN_16_KEYS, feats=feats, pyramid_mode="naive_mc2")
    run_exp("L4a_BE_Pyramid_All16",        l4a, risk_pct=0.0040, conflict_block_min=0, max_net_dir=0.045, max_tpd=25)
    run_exp("L4b_BE_Pyramid_TrendOnly",    l4b, risk_pct=0.0040, conflict_block_min=0, max_net_dir=0.045, max_tpd=25)
    run_exp("L4c_Naive_MaxConc2_NO_BE",    l4c, risk_pct=0.0040, conflict_block_min=0, max_net_dir=0.045, max_tpd=25)
    print("-" * len(hdr))

    # --- LEVER #5: CONVICTION SIZING & TARGET RISK ---
    run_exp("L5a_WideConv_055_160",        b16, risk_pct=0.0040, conflict_block_min=0, conviction_mode="wide")
    run_exp("L5b_Risk050_Dir4.2",          b16, risk_pct=0.0050, conflict_block_min=0, max_net_dir=0.042, max_daily_loss=0.035)
    run_exp("L5c_Risk055_WideConv",        b16, risk_pct=0.0055, conflict_block_min=0, conviction_mode="wide", max_net_dir=0.045, max_daily_loss=0.040)
    print("-" * len(hdr))

    # --- LEVER #6: RELAXING PHYSICAL GATES & RE-ENABLING 4 OFF v4 PILLARS ---
    l6a = build_book(pool, data, CLEAN_16_KEYS, use_vg="vg18", use_chop=False)
    l6b = build_book(pool, data, CLEAN_16_KEYS, use_vg="off",  use_chop=False)
    l6c = build_book(pool, data, CLEAN_16_KEYS, extra_keys=[
        ("OFF_P3c_MacroConfBO", 1, 2, 30),
        ("OFF_P4_TrendDip",     1, 2, 30),
        ("OFF_P8_FixPM",        1, 1, 60),
        ("OFF_P10_TSMOM",       1, 2, 30),
    ])
    run_exp("L6a_RelaxVG18_NoCHOP",        l6a, risk_pct=0.0040, conflict_block_min=0)
    run_exp("L6b_RemoveAll_VG_CHOP",       l6b, risk_pct=0.0040, conflict_block_min=0)
    run_exp("L6c_Add_4_OFF_v4_Pillars",    l6c, risk_pct=0.0040, conflict_block_min=0)
    print("-" * len(hdr))

    # --- LEVER #7a: ADDING SYMMETRIC CRASH SHORT MIRROR P02_InstBO_S ---
    l7a = build_book(pool, data, CLEAN_16_KEYS, extra_keys=[("P02s_InstBO_S", 1, 2, 30)])
    run_exp("L7a_Add_P02_InstBO_Short",    l7a, risk_pct=0.0040, conflict_block_min=0)
    print("-" * len(hdr))

    # --- CLEAN SYNERGY COMBOS ---
    combo_a = build_book(pool, data, CLEAN_16_KEYS, relax_delta=0.15, relax_only_keys=smart_relax_keys)
    run_exp("COMBO_A (L1d+L3a_Soft+L5a)",  combo_a, risk_pct=0.0040, conflict_block_min=0, marginal_mult=0.60,
            cluster_mode="soft_decay", cluster_win_min=15, conviction_mode="wide", max_net_dir=0.045, max_tpd=25)
    run_exp("COMBO_B (L1d+L3a+Risk045)",   combo_a, risk_pct=0.0045, conflict_block_min=0, marginal_mult=0.60,
            cluster_mode="soft_decay", cluster_win_min=15, conviction_mode="tier3", max_net_dir=0.045, max_tpd=25)

    res_df = pd.DataFrame(results)
    res_df.to_csv(OUT_DIR / "part1_gold_7levers.csv", index=False)
    print(f"\nSaved {OUT_DIR / 'part1_gold_7levers.csv'} in {time.time() - t0:.1f}s!")


if __name__ == "__main__":
    main()
