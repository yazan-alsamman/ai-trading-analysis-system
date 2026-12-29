"""
GOLD APEX v5.04 — Track 1 Engineering Audit (Strictly <= 2025-12-31, ZERO 2026 Peeking!)

Audits 3 pure engineering upgrades discovered from MT5 real-tick telemetry on v5.03:
  1. Soft-SL Taper (smooth risk scaling across 0.95% -> 1.60%) vs Hard Skip Cap (0.95% / 1.60% / OFF).
  2. Closed-Balance / Day-Start Balance Peak DD Shield vs MT5 Floating-Equity Peak DD Shield
     (explicitly modeling floating MFE spikes to explain why v5.03 throttled 60% of 7y trades!).
  3. Fate of P18_H4Don18_AI (Full Numba re-sim: EOD vs TP1.6 / TP2.0 / TP2.5 / PART1R vs P18 OFF)
     plus marginal portfolio audit of P05_StructLvl.
  4. Combined Track-1 Champion Matrix (Compounded & Fixed $100K, 2024-2025, 2020-2025, and Year-by-Year).
"""
from __future__ import annotations

import math
import sys
import time
from pathlib import Path

if r"d:\t" not in sys.path:
    sys.path.insert(0, r"d:\t")

import numpy as np
import pandas as pd

from apex.simulator import (
    EXIT_MODE_FIXED,
    EXIT_MODE_PARTIAL,
    simulate_signals_numba,
)
from apex_v4.data_v4 import V4_DEV_END, load_v4_data
from apex_v5.costs_v5 import FXPRO_REAL_COSTS, FXPRO_STRESS_COSTS
from apex_v5.features_v5 import build_v5_features
from scripts.audit_improvements_b_and_c import CACHE_DIR, S1_DIR
from scripts.lever_study_part1_gold import CLEAN_16_KEYS, build_book


def calc_lr_corr(y: np.ndarray) -> float:
    n = len(y)
    if n < 3:
        return 0.0
    x = np.arange(n, dtype=np.float64)
    xm = x - x.mean()
    ym = y - y.mean()
    denom = math.sqrt(float((xm * xm).sum() * (ym * ym).sum()))
    return float((xm * ym).sum() / denom) if denom > 1e-12 else 0.0


def compute_causal_rp25(book: dict[str, pd.DataFrame]) -> dict[tuple[int, str], float]:
    wf = {}
    for yr in range(2020, 2026):
        n_map = {k: max(int((d["year"] < yr).sum()), 30) for k, d in book.items()}
        raw = {k: 1.0 / (n_map[k] ** 0.25) for k in book}
        tw_m = sum(n_map[k] * raw[k] for k in book) / max(sum(n_map.values()), 1)
        clipped = {k: float(np.clip(raw[k] / tw_m, 0.72, 1.35)) for k in book}
        tw_m2 = sum(n_map[k] * clipped[k] for k in book) / max(sum(n_map.values()), 1)
        for k in book:
            wf[(yr, k)] = clipped[k] / tw_m2
    return wf


def sl_taper_mult(sl_pct: float, mode: str) -> float:
    if mode == "hard_095":
        return 1.0 if sl_pct <= 0.95 else 0.0
    if mode == "hard_125":
        return 1.0 if sl_pct <= 1.25 else 0.0
    if mode == "hard_160":
        return 1.0 if sl_pct <= 1.60 else 0.0
    if mode == "hard_off":
        return 1.0
    if mode == "soft_095_160_55":
        if sl_pct <= 0.95: return 1.0
        if sl_pct <= 1.60: return 0.55
        return 0.0
    if mode == "soft_095_160_65":
        if sl_pct <= 0.95: return 1.0
        if sl_pct <= 1.60: return 0.65
        return 0.0
    if mode == "lin_095_160":
        if sl_pct <= 0.95: return 1.0
        if sl_pct > 1.60: return 0.0
        frac = (sl_pct - 0.95) / (1.60 - 0.95)
        return 1.0 - 0.55 * frac  # 1.00 -> 0.45 linearly
    if mode == "soft_2step_220":
        if sl_pct <= 0.95: return 1.0
        if sl_pct <= 1.60: return 0.60
        if sl_pct <= 2.20: return 0.35
        return 0.0
    raise ValueError(mode)


def run_gov_track1(
    pillar_trades: dict[str, pd.DataFrame],
    all_days: pd.DatetimeIndex,
    start_date: str,
    end_date: str,
    yearly_pillar_weights: dict[tuple[int, str], float],
    r_col: str = "r_net",
    risk_pct: float = 0.0045,
    max_dir_pct: float = 0.045,
    daily_loss_cap: float = 0.030,
    sl_mode: str = "hard_095",
    shield_mode: str = "closed_bal",  # "off", "float_eq", "closed_bal", "day_bal"
    dd_trig: float = 0.05,
    dd_mult: float = 0.70,
    dd_recov_ratio: float = 0.50,
    compounded: bool = True,
) -> dict:
    days = all_days[(all_days >= start_date) & (all_days <= end_date)]
    parts = []
    for pname, df in pillar_trades.items():
        if df is None or len(df) == 0:
            continue
        td = pd.to_datetime(df["ny_date"])
        sub = df[(td >= start_date) & (td <= end_date)].copy()
        if len(sub) == 0:
            continue
        sub["pillar"] = pname
        orig_thr = float(sub["orig_thresh"].iloc[0]) if "orig_thresh" in sub.columns else 0.0
        p_arr = sub["p_score"].to_numpy(np.float64) if "p_score" in sub.columns else np.ones(len(sub))
        cm = np.ones(len(sub), dtype=np.float64)
        if orig_thr > 0.0:
            span = max(1.0 - orig_thr, 1e-6)
            rel = (p_arr - orig_thr) / span
            cm = np.where(
                p_arr < orig_thr - 1e-9, 0.60,
                np.where(rel >= 0.6667, 1.30, np.where(rel >= 0.3333, 1.00, 0.70)),
            )
        yrs = sub["year"].to_numpy(np.int32)
        pw = np.array([yearly_pillar_weights.get((int(y), pname), 1.0) for y in yrs], dtype=np.float64)
        sub["conv_mult"] = cm * pw
        parts.append(sub)

    all_c = pd.concat(parts, ignore_index=True).sort_values(["entry_utc_s", "pillar"]).reset_index(drop=True)
    eutc = all_c["entry_utc_s"].to_numpy(np.int64)
    xutc = all_c["exit_utc_s"].to_numpy(np.int64)
    sides = all_c["side"].to_numpy(np.int8)
    rnets = all_c[r_col].to_numpy(np.float64)
    mfe_arr = all_c["mfe_r"].to_numpy(np.float64) if "mfe_r" in all_c.columns else np.maximum(rnets, 0.0)
    sl_pcts = all_c["sl_pct"].to_numpy(np.float64)
    cmults = all_c["conv_mult"].to_numpy(np.float64)
    ndays = pd.to_datetime(all_c["ny_date"]).to_numpy()

    init_bal = 100_000.0
    open_pos = []  # (en_s, ex_s, sd, rf, pf, pu, pd, mfe_usd)
    recent = []
    keep_i = []; keep_w = []; keep_usd = []
    bal = init_bal
    bal_peak = init_bal
    day_bal_peak = init_bal
    day_bal_hist = [init_bal]
    float_peak = init_bal
    throttled = False
    day_eq = init_bal
    cur_d = None
    day_real_pct = 0.0
    day_cnt = 0
    shield_cnt = 0
    taper_cnt = 0
    blk_sl_cnt = 0

    def update_shield_from_metric(cur_val: float, pk_val: float):
        nonlocal throttled
        if shield_mode == "off" or dd_trig <= 0.0 or pk_val <= 1.0:
            throttled = False
            return
        cur_dd = (pk_val - cur_val) / pk_val
        if cur_dd >= dd_trig:
            throttled = True
        elif throttled and cur_dd <= dd_recov_ratio * dd_trig:
            throttled = False

    def settle(now_s: int):
        nonlocal open_pos, bal, bal_peak, float_peak, day_real_pct
        st = []
        # Conservative floating peak check for trades that were open before settling:
        # In MT5 OnTick, peak equity sees unrealized MFE of open winners before they close/retrace!
        if shield_mode == "float_eq" and open_pos:
            # Approximate contemporaneous intrabar floating peak using 65% of combined open MFE (correlated wave)
            float_hi = bal + 0.65 * sum(p[7] for p in open_pos)
            if float_hi > float_peak:
                float_peak = float_hi
        for p in open_pos:
            en_s, ex_s, sd_, rf_, pf_, pu_, pd_, mfe_u = p
            if ex_s <= now_s:
                bal += pu_
                if bal > bal_peak:
                    bal_peak = bal
                if bal > float_peak:
                    float_peak = bal
                if shield_mode == "closed_bal":
                    update_shield_from_metric(bal, bal_peak)
                elif shield_mode == "float_eq":
                    update_shield_from_metric(bal, float_peak)
                if cur_d is not None and pd_ == cur_d:
                    day_real_pct += pf_
            else:
                st.append(p)
        open_pos = st

    for i in range(len(all_c)):
        t = int(eutc[i]); ext = int(xutc[i]); sd = int(sides[i]); rv = float(rnets[i]); dy = ndays[i]
        settle(t)
        if cur_d is None or dy != cur_d:
            if shield_mode == "float_eq" and open_pos:
                float_hi = bal + 0.65 * sum(p[7] for p in open_pos)
                if float_hi > float_peak:
                    float_peak = float_hi
            for p in open_pos:
                bal += p[5]
                if bal > bal_peak: bal_peak = bal
                if bal > float_peak: float_peak = bal
            open_pos = []
            cur_d = dy
            day_bal_hist.append(bal)
            if bal > day_bal_peak:
                day_bal_peak = bal
            if shield_mode == "day_bal":
                update_shield_from_metric(bal, day_bal_peak)
            elif shield_mode.startswith("roll_bal_"):
                win_d = int(shield_mode.split("_")[-1])
                rpk = max(day_bal_hist[-win_d:])
                update_shield_from_metric(bal, rpk)
            elif shield_mode == "closed_bal":
                update_shield_from_metric(bal, bal_peak)
            elif shield_mode == "float_eq":
                update_shield_from_metric(bal, float_peak)
            day_eq = bal if compounded else init_bal
            day_real_pct = 0.0
            day_cnt = 0

        if day_real_pct <= -daily_loss_cap or day_cnt >= 25:
            continue

        # Soft-SL Taper or Hard Cap
        sl_m = sl_taper_mult(float(sl_pcts[i]), sl_mode)
        if sl_m <= 0.0:
            blk_sl_cnt += 1
            continue

        recent = [(et, es) for (et, es) in recent if (t - et) <= 900]
        n_cl = sum(1 for (et, es) in recent if es == sd)
        wt = float(cmults[i]) * sl_m
        if throttled:
            wt *= dd_mult
        if n_cl == 1: wt *= 0.80
        elif n_cl == 2: wt *= 0.55
        elif n_cl == 3: wt *= 0.35
        elif n_cl >= 4: continue

        rf = risk_pct * wt
        net_dir = sum(p[2] * p[3] for p in open_pos)
        if abs(net_dir + sd * rf) > max_dir_pct + 1e-9:
            continue

        pf_ = rf * rv
        pu_ = day_eq * rf * rv
        mfe_u = day_eq * rf * max(float(mfe_arr[i]), 0.0)
        open_pos.append((t, ext, sd, rf, pf_, pu_, dy, mfe_u))
        recent.append((t, sd))
        day_cnt += 1
        if throttled:
            shield_cnt += 1
        if sl_m < 0.999:
            taper_cnt += 1
        keep_i.append(i); keep_w.append(wt); keep_usd.append(pu_)

    for p in open_pos:
        bal += p[5]

    acc = all_c.iloc[keep_i].copy().reset_index(drop=True)
    usd = np.asarray(keep_usd, dtype=np.float64)
    w_arr = np.asarray(keep_w, dtype=np.float64)
    wr_arr = acc[r_col].to_numpy(np.float64) * w_arr

    order_ex = np.argsort(acc["exit_utc_s"].to_numpy(np.int64))
    bal_tr = init_bal + np.cumsum(usd[order_ex])
    lr_tr = calc_lr_corr(bal_tr)

    acc_dt = pd.to_datetime(acc["ny_date"])
    daily_usd = pd.Series(usd, index=acc_dt).groupby(level=0).sum().reindex(days, fill_value=0.0)
    eq_d = init_bal + daily_usd.cumsum()
    prev_eq = eq_d.shift(1).fillna(init_bal)
    d_ret = (daily_usd / prev_eq) if compounded else (daily_usd / init_bal)
    std_d = float(d_ret.std(ddof=1))
    sharpe = float(d_ret.mean() / std_d * math.sqrt(252.0)) if std_d > 1e-12 else 0.0

    peak_tr = np.maximum.accumulate(np.insert(bal_tr, 0, init_bal))[1:]
    dd_usd_arr = peak_tr - bal_tr
    max_dd_usd = float(dd_usd_arr.max()) if len(dd_usd_arr) else 0.0
    rel_dd_pct = float((dd_usd_arr / np.maximum(peak_tr, 1.0)).max() * 100.0) if len(dd_usd_arr) else 0.0
    net_usd = float(bal_tr[-1] - init_bal) if len(bal_tr) else 0.0

    gp = float(usd[usd > 0].sum()); gl = float(-usd[usd < 0].sum())
    pf_usd = gp / gl if gl > 1e-9 else 99.0
    gp_r = float(wr_arr[wr_arr > 0].sum()); gl_r = float(-wr_arr[wr_arr < 0].sum())
    pf_r = gp_r / gl_r if gl_r > 1e-9 else 99.0
    rf_mt5 = net_usd / max_dd_usd if max_dd_usd > 1e-9 else 99.0

    n_yrs = max(len(days) / 252.0, 1e-9)
    ann_ret = ((eq_d.iloc[-1] / init_bal) ** (1.0 / n_yrs) - 1.0) * 100.0 if compounded else (net_usd / init_bal * 100.0 / n_yrs)
    calmar = ann_ret / rel_dd_pct if rel_dd_pct > 1e-9 else 0.0
    wr_pct = float((usd > 0).mean() * 100.0) if len(usd) else 0.0

    return dict(
        n=len(usd), tr_d=len(usd) / max(len(days), 1),
        net_usd=net_usd, ann_ret=ann_ret, pf_usd=pf_usd, pf_r=pf_r,
        sh=sharpe, lr=lr_tr, rf=rf_mt5, rel_dd=rel_dd_pct, dd_usd=max_dd_usd,
        calmar=calmar, wr=wr_pct, shield_pct=shield_cnt / max(len(usd), 1) * 100.0,
        taper_cnt=taper_cnt, blk_sl=blk_sl_cnt,
    )


def resim_p18_variants(p18_df: pd.DataFrame, data, feats) -> dict[str, pd.DataFrame]:
    op = data.df["open"].to_numpy(np.float64)
    hp = data.df["high"].to_numpy(np.float64)
    lp = data.df["low"].to_numpy(np.float64)
    cp = data.df["close"].to_numpy(np.float64)
    sp_pts = feats["spread_pts"]
    sp_base = np.maximum(sp_pts * 0.01 * FXPRO_REAL_COSTS.spread_multiplier, FXPRO_REAL_COSTS.min_spread_pts * 0.01)
    sp_stress = np.maximum(sp_pts * 0.01 * FXPRO_STRESS_COSTS.spread_multiplier, FXPRO_STRESS_COSTS.min_spread_pts * 0.01)
    comm_oz = FXPRO_REAL_COSTS.commission_per_lot_rt / 100.0
    slip_b = FXPRO_REAL_COSTS.slippage_per_side_usd
    slip_s = FXPRO_STRESS_COSTS.slippage_per_side_usd

    out = {"EOD_orig": p18_df.copy()}
    bi = p18_df["bar"].to_numpy(np.int64)
    sd = p18_df["side"].to_numpy(np.int8)
    sl = p18_df["sl_dist"].to_numpy(np.float64)
    fe = p18_df["force_exit_s"].to_numpy(np.int64)

    specs = [
        ("TP16", EXIT_MODE_FIXED, sl * 1.60, np.zeros(len(sl)), np.zeros(len(sl))),
        ("TP20", EXIT_MODE_FIXED, sl * 2.00, np.zeros(len(sl)), np.zeros(len(sl))),
        ("TP25", EXIT_MODE_FIXED, sl * 2.50, np.zeros(len(sl)), np.zeros(len(sl))),
        ("PART1R", EXIT_MODE_PARTIAL, sl * 1.00, np.ones(len(sl)), np.ones(len(sl))),
    ]
    for name, em_val, tp_arr, tt_arr, to_arr in specs:
        em_arr = np.full(len(sl), em_val, dtype=np.int8)
        ei_b, xi_b, epx_b, _, rn_b, _, mfe_b, cr_b, _ = simulate_signals_numba(
            op, hp, lp, cp, sp_base, data.utc_s, data.force_flat_mask,
            bi, sd, sl, tp_arr, em_arr, fe, tt_arr, to_arr, slip_b, comm_oz,
        )
        _, _, _, _, rn_s, _, _, _, _ = simulate_signals_numba(
            op, hp, lp, cp, sp_stress, data.utc_s, data.force_flat_mask,
            bi, sd, sl, tp_arr, em_arr, fe, tt_arr, to_arr, slip_s, comm_oz,
        )
        ok = (ei_b >= 0) & (xi_b >= 0) & np.isfinite(rn_b)
        d = p18_df.loc[ok].copy().reset_index(drop=True)
        d["tp_dist"] = tp_arr[ok]
        d["exit_mode"] = em_val
        d["entry_idx"] = ei_b[ok]
        d["exit_idx"] = xi_b[ok]
        d["entry_utc_s"] = data.utc_s[ei_b[ok]]
        d["exit_utc_s"] = data.utc_s[xi_b[ok]]
        d["entry_px"] = epx_b[ok]
        d["r_net"] = rn_b[ok]
        d["r_stress"] = np.where(np.isfinite(rn_s[ok]), rn_s[ok], rn_b[ok] - 0.05)
        d["mfe_r"] = mfe_b[ok]
        d["cost_r"] = cr_b[ok]
        out[name] = d
    return out


def main():
    t0 = time.time()
    data = load_v4_data(end_date=V4_DEV_END)
    feats = build_v5_features(data)
    all_days = pd.DatetimeIndex(sorted(pd.to_datetime(pd.unique(data.ny_date))))
    pool = {pq.stem: pd.read_parquet(pq) for pq in sorted(CACHE_DIR.glob("*.parquet"))}
    cp = data.df["close"].to_numpy(np.float64)
    sp_raw = feats["spread_pts"]
    sp_roll20 = pd.Series(sp_raw).shift(1).rolling(28800, min_periods=1440).mean().bfill().to_numpy(np.float64)

    b18_raw = build_book(
        pool, data, CLEAN_16_KEYS, feats=feats, cd_override=15, max_day_boost=2,
        relax_delta=0.15, relax_only_keys={"P03_Round50_AI", "P07_AsiaSGE_AI"}, pyramid_mode="be_all",
    )
    for pk, ev in {
        "P05_StructLvl": "TP20", "P08_DipH4_AI": "TP20", "P09_Swarm_AI": "TP20",
        "P11_NarrowAsia_AI": "PART1R", "P15_VWAPRec_AI": "PART1R",
    }.items():
        b18_raw[pk] = build_book(
            pool, data, [pk], feats=feats, cd_override=15, max_day_boost=2,
            eod_alt_suffix=ev, pyramid_mode="be_all",
        )[pk]
    for spq in sorted(S1_DIR.glob("SURV_*.parquet")):
        b18_raw[spq.stem] = pd.read_parquet(spq)

    # Apply ONLY v5.03 spread guard (Rel <= 1.75x & Raw <= 75pt), keep ALL SL widths for Soft-SL Taper testing!
    b18 = {}
    for k, df in b18_raw.items():
        d = df.copy()
        bi = d["bar"].to_numpy(np.int64)
        d["sl_pct"] = d["sl_dist"].to_numpy(np.float64) / cp[bi] * 100.0
        d["sp_raw"] = sp_raw[bi]
        d["sp_rel"] = sp_raw[bi] / np.maximum(sp_roll20[bi], 10.0)
        b18[k] = d[(d["sp_rel"] <= 1.75) & (d["sp_raw"] <= 75.0)].copy().reset_index(drop=True)

    wf_18 = compute_causal_rp25(b18)

    # =========================================================================
    # PART 1: SL% BUCKET ANATOMY + SOFT-SL TAPER BENCHMARK
    # =========================================================================
    print("=" * 140)
    print("PART 1A: SL% BUCKET ANATOMY (2020-2025, 2024-2025, AND 2020 COVID PANIC PROXY)")
    print("=" * 140)
    all_tr = pd.concat(b18.values(), ignore_index=True)
    bins = [(0.0, 0.70), (0.70, 0.95), (0.95, 1.30), (1.30, 1.60), (1.60, 99.0)]
    for lbl, sub_all in [
        ("2020-2025 (6y)", all_tr[(all_tr["year"] >= 2020) & (all_tr["year"] <= 2025)]),
        ("2024-2025 (2y)", all_tr[(all_tr["year"] >= 2024) & (all_tr["year"] <= 2025)]),
        ("2020 ONLY (COVID High-Vol Proxy)", all_tr[all_tr["year"] == 2020]),
    ]:
        print(f"\n--- {lbl} ---")
        for lo, hi in bins:
            s = sub_all[(sub_all["sl_pct"] > lo) & (sub_all["sl_pct"] <= hi)]
            r = s["r_net"].to_numpy(np.float64)
            n = len(r)
            if n == 0:
                print(f"  SL% ({lo:4.2f}..{hi:4.2f}]: N=   0")
                continue
            gp = r[r > 0].sum(); gl = -r[r < 0].sum()
            pf = gp / gl if gl > 1e-9 else 99.0
            print(f"  SL% ({lo:4.2f}..{hi:4.2f}]: N={n:4d} ({n/len(sub_all)*100:5.1f}%) | WR={(r>0).mean()*100:5.1f}% | AvgR={r.mean():+6.3f} | PF={pf:5.3f} | TotR={r.sum():+7.1f}")

    print("\n" + "=" * 148)
    print("PART 1B: SOFT-SL TAPER vs HARD SKIP CAP (Shield=ClosedBal 5%->0.70x, Risk=0.45%, COMP)")
    print("=" * 148)
    hdr1 = (
        f"{'SL Policy':34s} | {'N24':>4s} {'PF24 /St40':>11s} {'Sh24':>4s} {'CAG24':>7s} {'DD24':>6s} {'Cal24':>5s} {'LR24':>5s} | "
        f"{'N6y':>4s} {'PF6y /St40':>11s} {'Sh6y':>4s} {'DD6y':>6s} {'Net6y$':>9s} {'RF6y':>5s} {'Tap6y':>5s} {'Blk6y':>5s}"
    )
    print(hdr1); print("-" * len(hdr1))
    for lbl, sm in [
        ("T0: Hard Cap <= 0.95% (v5.03)", "hard_095"),
        ("T1: Hard Cap <= 1.25%", "hard_125"),
        ("T2: Hard Cap <= 1.60%", "hard_160"),
        ("T3: Hard Cap OFF (No limit)", "hard_off"),
        ("T4: Soft Taper 0.95..1.60 @ 0.55x", "soft_095_160_55"),
        ("T5: Soft Taper 0.95..1.60 @ 0.65x", "soft_095_160_65"),
        ("T6: Linear Taper 1.0->0.45 (0.95-1.6)", "lin_095_160"),
        ("T7: 2-Step (0.95-1.6@0.6,1.6-2.2@0.35)", "soft_2step_220"),
    ]:
        m24 = run_gov_track1(b18, all_days, "2024-01-01", "2025-12-31", wf_18, sl_mode=sm, shield_mode="closed_bal")
        s24 = run_gov_track1(b18, all_days, "2024-01-01", "2025-12-31", wf_18, r_col="r_stress", sl_mode=sm, shield_mode="closed_bal")
        m6 = run_gov_track1(b18, all_days, "2020-01-01", "2025-12-31", wf_18, sl_mode=sm, shield_mode="closed_bal")
        s6 = run_gov_track1(b18, all_days, "2020-01-01", "2025-12-31", wf_18, r_col="r_stress", sl_mode=sm, shield_mode="closed_bal")
        print(
            f"{lbl:34s} | {m24['n']:4d} {m24['pf_r']:5.3f}/{s24['pf_r']:5.3f} {m24['sh']:4.2f} {m24['ann_ret']:+6.1f}% {m24['rel_dd']:5.2f}% {m24['calmar']:5.2f} {m24['lr']:5.3f} | "
            f"{m6['n']:4d} {m6['pf_r']:5.3f}/{s6['pf_r']:5.3f} {m6['sh']:4.2f} {m6['rel_dd']:5.2f}% {m6['net_usd']:+9.0f} {m6['rf']:5.1f} {m6['taper_cnt']:5d} {m6['blk_sl']:5d}"
        )

    # =========================================================================
    # PART 2: CLOSED-BALANCE vs FLOATING-EQUITY DD SHIELD
    # =========================================================================
    print("\n" + "=" * 152)
    print("PART 2: CLOSED-BALANCE / DAY-START SHIELD vs FLOATING-EQUITY SHIELD (SL=lin_095_160, Risk=0.45%)")
    print("=" * 152)
    hdr2 = (
        f"{'DD Shield Policy':38s} | {'Shld24%':>7s} {'CAG24':>7s} {'DD24':>6s} {'Cal24':>5s} {'Sh24':>4s} {'PF24':>5s} | "
        f"{'Shld6y%':>7s} {'CAG6y':>6s} {'DD6y':>6s} {'Net6y$':>10s} {'RF6y':>5s} {'Sh6y':>4s} {'LR6y':>5s}"
    )
    print(hdr2); print("-" * len(hdr2))
    shield_cfgs = [
        ("S0: Floating-Eq 5.0%->0.70x (v5.03!)", "float_eq", 0.05, 0.70, 0.50, 0.0045),
        ("S1: NO Shield (0.45% flat)", "off", 0.00, 1.00, 0.50, 0.0045),
        ("S2: NO Shield (0.40% flat — WIN-1)", "off", 0.00, 1.00, 0.50, 0.0040),
        ("S3: Closed-Bal 5.0%->0.70x (rec 0.5x)", "closed_bal", 0.05, 0.70, 0.50, 0.0045),
        ("S4: Closed-Bal 6.0%->0.70x (rec 0.5x)", "closed_bal", 0.06, 0.70, 0.50, 0.0045),
        ("S5: Closed-Bal 7.0%->0.70x (rec 0.5x)", "closed_bal", 0.07, 0.70, 0.50, 0.0045),
        ("S6: Closed-Bal 6.0%->0.75x (rec 0.5x)", "closed_bal", 0.06, 0.75, 0.50, 0.0045),
        ("S7: Closed-Bal 6.0%->0.70x (rec 0.65x)", "closed_bal", 0.06, 0.70, 0.65, 0.0045),
        ("S8: Day-Start Bal 5.0%->0.70x", "day_bal", 0.05, 0.70, 0.50, 0.0045),
        ("S9: Day-Start Bal 6.0%->0.70x", "day_bal", 0.06, 0.70, 0.50, 0.0045),
        ("S10: Day-Start Bal 7.0%->0.70x", "day_bal", 0.07, 0.70, 0.50, 0.0045),
        ("S11: Day-Start Bal 6.0%->0.70x @0.50%", "day_bal", 0.06, 0.70, 0.50, 0.0050),
        ("S12: Rolling 40d Bal 5.0%->0.70x", "roll_bal_40", 0.05, 0.70, 0.50, 0.0045),
        ("S13: Rolling 60d Bal 5.0%->0.70x", "roll_bal_60", 0.05, 0.70, 0.50, 0.0045),
        ("S14: Rolling 60d Bal 6.0%->0.70x", "roll_bal_60", 0.06, 0.70, 0.50, 0.0045),
        ("S15: Rolling 90d Bal 5.0%->0.70x", "roll_bal_90", 0.05, 0.70, 0.50, 0.0045),
        ("S16: Rolling 60d Bal 5.0%->0.70x@0.5", "roll_bal_60", 0.05, 0.70, 0.50, 0.0050),
    ]
    for lbl, shm, trig, mult, rec, rk in shield_cfgs:
        m24 = run_gov_track1(b18, all_days, "2024-01-01", "2025-12-31", wf_18, risk_pct=rk, sl_mode="lin_095_160", shield_mode=shm, dd_trig=trig, dd_mult=mult, dd_recov_ratio=rec)
        m6 = run_gov_track1(b18, all_days, "2020-01-01", "2025-12-31", wf_18, risk_pct=rk, sl_mode="lin_095_160", shield_mode=shm, dd_trig=trig, dd_mult=mult, dd_recov_ratio=rec)
        print(
            f"{lbl:38s} | {m24['shield_pct']:6.1f}% {m24['ann_ret']:+6.1f}% {m24['rel_dd']:5.2f}% {m24['calmar']:5.2f} {m24['sh']:4.2f} {m24['pf_r']:5.3f} | "
            f"{m6['shield_pct']:6.1f}% {m6['ann_ret']:+5.1f}% {m6['rel_dd']:5.2f}% {m6['net_usd']:+10.0f} {m6['rf']:5.1f} {m6['sh']:4.2f} {m6['lr']:5.3f}"
        )

    # =========================================================================
    # PART 3: P18_H4Don18_AI NUMBA EXIT RE-SIMULATION & P18/P05 PORTFOLIO AUDIT
    # =========================================================================
    p18_key = "SURV_S1_G2b_H4Don18_BO_EOD_BIN60_CHOP"
    p18_vars = resim_p18_variants(b18[p18_key], data, feats)

    print("\n" + "=" * 130)
    print("PART 3A: STANDALONE P18_H4Don18_AI — FULL BAR-BY-BAR NUMBA EXIT RE-SIMULATION (32pt & 40pt Stress)")
    print("=" * 130)
    for vname, dfv in p18_vars.items():
        d6 = dfv[(dfv["year"] >= 2020) & (dfv["year"] <= 2025)]
        d24 = dfv[(dfv["year"] >= 2024) & (dfv["year"] <= 2025)]
        def _st(d, col="r_net"):
            r = d[col].to_numpy(np.float64)
            gp = r[r > 0].sum(); gl = -r[r < 0].sum()
            pf = gp / gl if gl > 1e-9 else 99.0
            sd = r.std(ddof=1) if len(r) > 1 else 0.0
            ts = r.mean() / (sd / math.sqrt(len(r))) if sd > 1e-12 else 0.0
            return len(r), (r > 0).mean() * 100.0, r.mean(), pf, ts
        n6, wr6, mu6, pf6, t6 = _st(d6)
        n24, wr24, mu24, pf24, t24 = _st(d24)
        _, _, _, st24, _ = _st(d24, "r_stress")
        print(f"  P18 [{vname:8s}] | 6y: N={n6:3d} WR={wr6:5.1f}% AvgR={mu6:+6.3f} PF={pf6:5.3f} t={t6:+5.2f} | 24-25: N={n24:3d} WR={wr24:5.1f}% AvgR={mu24:+6.3f} PF={pf24:5.3f} St40={st24:5.3f} t={t24:+5.2f}")

    print("\n" + "=" * 144)
    print("PART 3B: PORTFOLIO MARGINAL IMPACT OF P18 & P05 (SL=lin_095_160, Shield=DayBal 6%->0.70x, Risk=0.45%)")
    print("=" * 144)
    print(hdr1); print("-" * len(hdr1))
    p_tests = [
        ("18P: P18 = EOD (Current)", b18),
        ("18P: P18 = TP 2.0R", {**b18, p18_key: p18_vars["TP20"]}),
        ("18P: P18 = PART 1R + Trail", {**b18, p18_key: p18_vars["PART1R"]}),
        ("17P: P18 = OFF (Pure 17 Champs)", {k: v for k, v in b18.items() if k != p18_key}),
        ("17P: P05 = OFF (Keep P18 EOD)", {k: v for k, v in b18.items() if k != "P05_StructLvl"}),
        ("16P: P18 = OFF AND P05 = OFF", {k: v for k, v in b18.items() if k not in {p18_key, "P05_StructLvl"}}),
    ]
    for lbl, bk_ in p_tests:
        wf_ = compute_causal_rp25(bk_)
        m24 = run_gov_track1(bk_, all_days, "2024-01-01", "2025-12-31", wf_, sl_mode="lin_095_160", shield_mode="day_bal", dd_trig=0.06, dd_mult=0.70)
        s24 = run_gov_track1(bk_, all_days, "2024-01-01", "2025-12-31", wf_, r_col="r_stress", sl_mode="lin_095_160", shield_mode="day_bal", dd_trig=0.06, dd_mult=0.70)
        m6 = run_gov_track1(bk_, all_days, "2020-01-01", "2025-12-31", wf_, sl_mode="lin_095_160", shield_mode="day_bal", dd_trig=0.06, dd_mult=0.70)
        s6 = run_gov_track1(bk_, all_days, "2020-01-01", "2025-12-31", wf_, r_col="r_stress", sl_mode="lin_095_160", shield_mode="day_bal", dd_trig=0.06, dd_mult=0.70)
        print(
            f"{lbl:34s} | {m24['n']:4d} {m24['pf_r']:5.3f}/{s24['pf_r']:5.3f} {m24['sh']:4.2f} {m24['ann_ret']:+6.1f}% {m24['rel_dd']:5.2f}% {m24['calmar']:5.2f} {m24['lr']:5.3f} | "
            f"{m6['n']:4d} {m6['pf_r']:5.3f}/{s6['pf_r']:5.3f} {m6['sh']:4.2f} {m6['rel_dd']:5.2f}% {m6['net_usd']:+9.0f} {m6['rf']:5.1f} {m6['taper_cnt']:5d} {m6['blk_sl']:5d}"
        )

    # =========================================================================
    # PART 4: COMBINED TRACK-1 CHAMPIONS vs CURRENT v5.03 (YEAR-BY-YEAR)
    # =========================================================================
    b17 = {k: v for k, v in b18.items() if k != p18_key}
    wf_17 = compute_causal_rp25(b17)
    b18_p18p = {**b18, p18_key: p18_vars["PART1R"]}
    wf_18p = compute_causal_rp25(b18_p18p)

    print("\n" + "=" * 150)
    print("PART 4: TRACK-1 COMBINED CANDIDATES vs CURRENT v5.03 (BOTH COMPOUNDED AND FIXED $100K)")
    print("=" * 150)
    cands = [
        ("BASE v5.03 (FloatSh5 + Hard0.95)", b18, wf_18, dict(sl_mode="hard_095", shield_mode="float_eq", dd_trig=0.05, dd_mult=0.70, risk_pct=0.0045)),
        ("BASE v5.03 (FloatSh5 + Hard1.60)", b18, wf_18, dict(sl_mode="hard_160", shield_mode="float_eq", dd_trig=0.05, dd_mult=0.70, risk_pct=0.0045)),
        ("T1-A: 18P + Roll60d5% + Soft0.65x", b18, wf_18, dict(sl_mode="soft_095_160_65", shield_mode="roll_bal_60", dd_trig=0.05, dd_mult=0.70, risk_pct=0.0045)),
        ("T1-B: 17P(P18off) + Roll60d5%+S0.65", b17, wf_17, dict(sl_mode="soft_095_160_65", shield_mode="roll_bal_60", dd_trig=0.05, dd_mult=0.70, risk_pct=0.0045)),
        ("T1-C: 18P(P18part) + Roll60d5%+S0.65", b18_p18p, wf_18p, dict(sl_mode="soft_095_160_65", shield_mode="roll_bal_60", dd_trig=0.05, dd_mult=0.70, risk_pct=0.0045)),
        ("T1-D: 17P(P18off) + DayBal6% + S0.65", b17, wf_17, dict(sl_mode="soft_095_160_65", shield_mode="day_bal", dd_trig=0.06, dd_mult=0.70, risk_pct=0.0045)),
        ("T1-E: 17P(P18off) + NoSh(0.45)+S0.65", b17, wf_17, dict(sl_mode="soft_095_160_65", shield_mode="off", dd_trig=0.0, dd_mult=1.0, risk_pct=0.0045)),
    ]
    for mode_lbl, is_comp in [("COMPOUNDED", True), ("FIXED $100,000", False)]:
        print(f"\n--- {mode_lbl} ---")
        print(hdr2); print("-" * len(hdr2))
        for lbl, bk_, wf_, kw in cands:
            m24 = run_gov_track1(bk_, all_days, "2024-01-01", "2025-12-31", wf_, compounded=is_comp, **kw)
            m6 = run_gov_track1(bk_, all_days, "2020-01-01", "2025-12-31", wf_, compounded=is_comp, **kw)
            print(
                f"{lbl:38s} | {m24['shield_pct']:6.1f}% {m24['ann_ret']:+6.1f}% {m24['rel_dd']:5.2f}% {m24['calmar']:5.2f} {m24['sh']:4.2f} {m24['pf_r']:5.3f} | "
                f"{m6['shield_pct']:6.1f}% {m6['ann_ret']:+5.1f}% {m6['rel_dd']:5.2f}% {m6['net_usd']:+10.0f} {m6['rf']:5.1f} {m6['sh']:4.2f} {m6['lr']:5.3f}"
            )

    print(f"\nCompleted Track 1 Audit in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
