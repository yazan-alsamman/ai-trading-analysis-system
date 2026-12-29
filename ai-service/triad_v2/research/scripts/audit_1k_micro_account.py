"""
GOLD APEX v5.03 — TRUE $1,000 Standard Account (100 oz/lot, Min Lot 0.01) Engineering Benchmark!

Models EVERY real-world constraint of a $1,000 Standard FxPro GOLD account:
  1. Exact 0.01-lot quantization (`lots = floor(risk$ / (sl_dist * 100) / 0.01) * 0.01`, floor = 0.01)
  2. TRUE Single-Trade Max Risk Guard (`0.01 * 100 * sl_dist <= MaxSingleRiskPct * Equity`) + Hard MaxSL% / MaxSL$
  3. TRUE Open Net Directional Risk (`sum(actual_lot_risk$)` — fixes the v5.03 small-account clamp bug!)
  4. Honest NO-Partial-Close reality when `lots == 0.01` (simulated via exact 100% BE+1R-Trail when `vol == 0.01`!)
  5. Smart $1K DD Shield: when Equity DD >= trig%, reduces max open dir risk & cluster cap EVEN at 0.01 lot!
  6. Auto-Graduation: once $1,000 compounds past ~$12k-$15k, seamlessly transitions into full v5.03 WIN-3!

Tested strictly `<= 2025-12-31` on THREE realistic $1,000 launch scenarios:
  - Scenario 1: Launch $1,000 on `2025-01-01` (Hardest! Gold $2,625 -> $4,350, biggest dollar stops!)
  - Scenario 2: Launch $1,000 on `2024-01-01` (2-Year Modern 2024-2025!)
  - Scenario 3: Launch $1,000 on `2020-01-01` (6-Year Full Survival 2020-2025!)
"""
from __future__ import annotations

import sys
import time

if r"d:\t" not in sys.path:
    sys.path.insert(0, r"d:\t")

import numpy as np
import pandas as pd

from apex.simulator import EXIT_MODE_PARTIAL, EXIT_MODE_TRAIL, simulate_signals_numba
from apex_v4.data_v4 import V4_DEV_END, load_v4_data
from apex_v5.costs_v5 import FXPRO_REAL_COSTS, FXPRO_STRESS_COSTS
from apex_v5.features_v5 import build_v5_features
from scripts.audit_post2023_tighter_sl import (
    compute_rp25_weights,
    load_raw_18_candidates,
    resim_book,
)


def attach_no_partial_r(book: dict[str, pd.DataFrame], data, op, hp, lp, cp, sp_base, sp_stress):
    """
    For any trade whose exit_mode == EXIT_MODE_PARTIAL, compute its EXACT r_net_001 when `lots == 0.01`
    (cannot close 50% partial -> moves SL to BE at +1R & trails 1.0R behind best price = EXIT_MODE_TRAIL 1.0/1.0!).
    """
    comm_oz = FXPRO_REAL_COSTS.commission_per_lot_rt / 100.0
    slip_b = FXPRO_REAL_COSTS.slippage_per_side_usd
    slip_s = FXPRO_STRESS_COSTS.slippage_per_side_usd
    out = {}
    for k, df in book.items():
        d = df.copy()
        em = d["exit_mode"].to_numpy(np.int8)
        if np.any(em == EXIT_MODE_PARTIAL):
            bi = d["bar"].to_numpy(np.int64)
            sd = d["side"].to_numpy(np.int8)
            sl = d["sl_dist"].to_numpy(np.float64)
            tp0 = np.zeros_like(sl)
            em_tr = np.where(em == EXIT_MODE_PARTIAL, EXIT_MODE_TRAIL, em).astype(np.int8)
            tt = np.where(em == EXIT_MODE_PARTIAL, 1.0, d["trail_trig_r"].to_numpy(np.float64))
            to = np.where(em == EXIT_MODE_PARTIAL, 1.0, d["trail_off_r"].to_numpy(np.float64))
            fe = d["force_exit_s"].to_numpy(np.int64)
            _, _, _, _, rn_b, _, _, _, _ = simulate_signals_numba(
                op, hp, lp, cp, sp_base, data.utc_s, data.force_flat_mask,
                bi, sd, sl, tp0, em_tr, fe, tt, to, slip_b, comm_oz,
            )
            _, _, _, _, rn_s, _, _, _, _ = simulate_signals_numba(
                op, hp, lp, cp, sp_stress, data.utc_s, data.force_flat_mask,
                bi, sd, sl, tp0, em_tr, fe, tt, to, slip_s, comm_oz,
            )
            d["r_net_001"] = np.where((em == EXIT_MODE_PARTIAL) & np.isfinite(rn_b), rn_b, d["r_net"].to_numpy())
            d["r_str_001"] = np.where((em == EXIT_MODE_PARTIAL) & np.isfinite(rn_s), rn_s, d["r_stress"].to_numpy())
        else:
            d["r_net_001"] = d["r_net"].to_numpy()
            d["r_str_001"] = d["r_stress"].to_numpy()
        out[k] = d
    return out


def run_1k_exact_sim(
    pillar_trades: dict[str, pd.DataFrame],
    all_days: pd.DatetimeIndex,
    cp: np.ndarray,
    start_date: str,
    end_date: str,
    yearly_pillar_weights: dict[tuple[int, str], float],
    init_eq: float = 1000.0,
    target_risk_pct: float = 0.010,     # Target risk % (e.g. 1.0% or 0.75% or 0.45%)
    max_single_risk_pct: float = 0.025, # Hard cap on actual 0.01-lot risk % of equity (e.g. 2.5% = $25 on $1k!)
    max_sl_pct_price: float = 0.65,     # Hard Max SL as % of Gold price (0.65% = $26@$4k, $32.5@$5k!)
    max_sl_usd_hard: float = 28.0,      # Absolute USD SL cap while equity < $3,000 (0 = disable)
    daily_loss_pct: float = 0.060,      # Daily realized loss stop (e.g. 6% = $60 on $1k)
    max_net_dir_pct: float = 0.060,     # TRUE actual open net directional risk % (e.g. 6% = max ~3x 0.01 lots!)
    cluster_cap_micro: int = 2,         # Max same-side trades in 15m when lots == 0.01 (1 or 2)
    dd_shield_trig: float = 0.10,       # Soft DD shield trigger % (e.g. 10%)
    dd_shield_mult: float = 0.65,       # Risk / exposure mult during DD shield
    r_mode: str = "base",               # "base" or "stress"
) -> dict:
    days = all_days[(all_days >= start_date) & (all_days <= end_date)]
    parts = []
    for pname, df in pillar_trades.items():
        if df is None or len(df) == 0: continue
        td = pd.to_datetime(df["ny_date"])
        sub = df[(td >= start_date) & (td <= end_date)].copy()
        if len(sub) == 0: continue
        sub["pillar"] = pname
        orig_thr = float(sub["orig_thresh"].iloc[0]) if "orig_thresh" in sub.columns else 0.0
        p_arr = sub["p_score"].to_numpy(np.float64) if "p_score" in sub.columns else np.ones(len(sub))
        cm = np.ones(len(sub), dtype=np.float64)
        if orig_thr > 0.0:
            span = max(1.0 - orig_thr, 1e-6)
            rel = (p_arr - orig_thr) / span
            cm = np.where(p_arr < orig_thr - 1e-9, 0.60, np.where(rel >= 0.6667, 1.30, np.where(rel >= 0.3333, 1.00, 0.70)))
        yrs = sub["year"].to_numpy(np.int32)
        pw = np.array([yearly_pillar_weights.get((int(y), pname), 1.0) for y in yrs], dtype=np.float64)
        sub["conv_mult"] = cm * pw
        parts.append(sub)

    all_c = pd.concat(parts, ignore_index=True).sort_values(["entry_utc_s", "pillar"]).reset_index(drop=True)
    eutc = all_c["entry_utc_s"].to_numpy(np.int64)
    xutc = all_c["exit_utc_s"].to_numpy(np.int64)
    bars = all_c["bar"].to_numpy(np.int64)
    sides = all_c["side"].to_numpy(np.int8)
    slds = all_c["sl_dist"].to_numpy(np.float64)
    rn_full = all_c["r_net" if r_mode == "base" else "r_stress"].to_numpy(np.float64)
    rn_001  = all_c["r_net_001" if r_mode == "base" else "r_str_001"].to_numpy(np.float64)
    cmults = all_c["conv_mult"].to_numpy(np.float64)
    ndays = pd.to_datetime(all_c["ny_date"]).to_numpy()

    open_pos = []  # (en_s, ex_s, sd, actual_risk_usd, pnl_usd, dy)
    recent = []
    eq = init_eq; eq_peak = init_eq; throttled = False
    day_eq = init_eq; cur_d = None; day_real_usd = 0.0; day_cnt = 0
    pnls = []; day_list = []; max_sl_seen = 0.0; max_risk_pct_seen = 0.0; n_001 = 0; min_eq = init_eq

    def settle(now_s: int):
        nonlocal open_pos, eq, eq_peak, throttled, day_real_usd, min_eq
        st = []
        for en_s, ex_s, sd_, r_u, p_u, pd_ in open_pos:
            if ex_s <= now_s:
                eq += p_u
                if eq < min_eq: min_eq = eq
                if eq > eq_peak: eq_peak = eq
                if dd_shield_trig > 0.0 and eq_peak > 1.0:
                    cur_dd = (eq_peak - eq) / eq_peak
                    if cur_dd >= dd_shield_trig: throttled = True
                    elif throttled and cur_dd <= 0.5 * dd_shield_trig: throttled = False
                if cur_d is not None and pd_ == cur_d: day_real_usd += p_u
            else:
                st.append((en_s, ex_s, sd_, r_u, p_u, pd_))
        open_pos = st

    for i in range(len(all_c)):
        t = int(eutc[i]); ext = int(xutc[i]); sd = int(sides[i]); sld = float(slds[i]); dy = ndays[i]
        settle(t)
        if cur_d is None or dy != cur_d:
            for _, _, _, _, p_u, _ in open_pos:
                eq += p_u
                if eq < min_eq: min_eq = eq
                if eq > eq_peak: eq_peak = eq
            open_pos = []
            cur_d = dy; day_eq = eq; day_real_usd = 0.0; day_cnt = 0
        if day_eq <= 100.0: break  # busted
        if day_real_usd <= -daily_loss_pct * day_eq or day_cnt >= 20: continue

        # Hard SL% price cap & Small-account hard USD SL cap (only needed while equity < $4,000!)
        px = float(cp[bars[i]])
        if max_sl_pct_price > 0.0 and (sld / px * 100.0) > max_sl_pct_price: continue
        if max_sl_usd_hard > 0.0 and day_eq < 4000.0 and sld > max_sl_usd_hard: continue

        recent = [(et, es) for (et, es) in recent if (t - et) <= 900]
        n_cl = sum(1 for (et, es) in recent if es == sd)

        # Compute exact lot size with 0.01 quantization!
        wt = float(cmults[i])
        if throttled: wt *= dd_shield_mult
        if n_cl == 1: wt *= 0.80
        elif n_cl == 2: wt *= 0.55
        elif n_cl == 3: wt *= 0.35
        elif n_cl >= 4: continue

        # Adaptive target risk: smoothly graduates down to 0.45% once equity >= $15,000!
        eff_target_r = target_risk_pct
        if day_eq >= 15000.0:
            eff_target_r = min(target_risk_pct, 0.0045)
        elif day_eq > 3000.0:
            # Smooth linear graduation from target_risk_pct -> 0.45% between $3k and $15k
            frac = (day_eq - 3000.0) / 12000.0
            eff_target_r = target_risk_pct + frac * (min(target_risk_pct, 0.0045) - target_risk_pct)

        raw_lots = (day_eq * eff_target_r * wt) / (sld * 100.0)
        lots = max(0.01, np.floor(raw_lots / 0.01) * 0.01)

        # Micro-account cluster guard when stuck at 0.01 lot!
        eff_cl_cap = cluster_cap_micro
        if throttled and lots <= 0.0101:
            eff_cl_cap = 1
        if lots <= 0.0101 and n_cl >= eff_cl_cap:
            continue

        # TRUE actual trade dollar risk & % of equity!
        act_risk_usd = lots * 100.0 * sld
        act_risk_pct = act_risk_usd / day_eq
        # NEVER allow a single trade to exceed max_single_risk_pct (blocks $47 stops on $1k!)
        eff_max_sr = max_single_risk_pct * (0.80 if throttled else 1.0)
        if act_risk_pct > eff_max_sr + 1e-9:
            continue

        # TRUE open net directional risk check (using ACTUAL dollar risks!)
        eff_max_dir = max_net_dir_pct * (dd_shield_mult if (throttled and lots <= 0.0101) else 1.0)
        net_open_usd = sum(ps * pr for (_, _, ps, pr, _, _) in open_pos)
        if abs(net_open_usd + sd * act_risk_usd) / day_eq > eff_max_dir + 1e-9:
            continue

        # Use HONEST no-partial R when lots == 0.01, full R when lots >= 0.02!
        rv = float(rn_001[i]) if lots < 0.019 else float(rn_full[i])
        p_u = act_risk_usd * rv
        open_pos.append((t, ext, sd, act_risk_usd, p_u, dy))
        recent.append((t, sd)); day_cnt += 1
        pnls.append(p_u); day_list.append(dy)
        if sld > max_sl_seen: max_sl_seen = sld
        if act_risk_pct * 100.0 > max_risk_pct_seen: max_risk_pct_seen = act_risk_pct * 100.0
        if lots < 0.019: n_001 += 1

    for _, _, _, _, p_u, _ in open_pos: eq += p_u
    if not pnls:
        return dict(n=0, tr_d=0.0, pf=0.0, sh=0.0, dd=0.0, final_eq=init_eq, net_pct=0.0, max_sl=0.0, max_rk=0.0, pct001=0.0, min_eq=init_eq)
    p_arr = np.asarray(pnls, dtype=np.float64)
    pf = float(p_arr[p_arr > 0].sum() / max(-p_arr[p_arr < 0].sum(), 1e-12))
    daily_usd = pd.Series(p_arr, index=pd.to_datetime(day_list)).groupby(level=0).sum().reindex(days, fill_value=0.0)
    eq_ser = init_eq + daily_usd.cumsum()
    dd_pct = float(((eq_ser - eq_ser.cummax()) / eq_ser.cummax()).min() * 100.0)
    # Daily return % for Sharpe
    prev_eq = eq_ser.shift(1).fillna(init_eq)
    dret = daily_usd / np.maximum(prev_eq, 1.0)
    sh = float(dret.mean() / max(dret.std(ddof=1), 1e-12) * np.sqrt(252.0))
    return dict(
        n=len(p_arr), tr_d=len(p_arr)/max(len(days),1), pf=pf, sh=sh, dd=dd_pct,
        final_eq=float(eq_ser.iloc[-1]), net_pct=(float(eq_ser.iloc[-1])/init_eq - 1.0)*100.0,
        max_sl=max_sl_seen, max_rk=max_risk_pct_seen, pct001=n_001/len(p_arr)*100.0, min_eq=min_eq,
    )


def main():
    t0 = time.time()
    print("=== GOLD APEX v5.03 — TRUE $1,000 STANDARD ACCOUNT (0.01 LOT) BENCHMARK | <= 2025-12-31 ===")
    data = load_v4_data(end_date=V4_DEV_END)
    feats = build_v5_features(data)
    all_days = pd.DatetimeIndex(sorted(pd.to_datetime(pd.unique(data.ny_date))))
    op = data.df["open"].to_numpy(np.float64); hp = data.df["high"].to_numpy(np.float64)
    lp = data.df["low"].to_numpy(np.float64);  cp = data.df["close"].to_numpy(np.float64)
    h1_atr = feats["h1_atr24"]; sp_raw = feats["spread_pts"]
    sp_roll20 = pd.Series(sp_raw).shift(1).rolling(28800, min_periods=1440).mean().bfill().to_numpy(np.float64)
    sp_base = np.maximum(sp_raw, FXPRO_REAL_COSTS.min_spread_pts) * 0.01
    sp_stress = np.maximum(sp_raw, FXPRO_STRESS_COSTS.min_spread_pts) * 0.01

    raw_18 = load_raw_18_candidates(data, feats)
    bk_base = resim_book(raw_18, data, feats, op, hp, lp, cp, sp_raw, sp_roll20, sp_base, sp_stress, h1_atr,
                         mode="baseline", max_sl_skip_pct=0.95)
    wf_rp25 = compute_rp25_weights(bk_base)
    bk_1k = attach_no_partial_r(bk_base, data, op, hp, lp, cp, sp_base, sp_stress)

    configs = [
        # (name, kwargs)
        ("RAW v5.03 on $1K (Unadapted DANGER!)", dict(target_risk_pct=0.0045, max_single_risk_pct=0.99, max_sl_pct_price=0.95, max_sl_usd_hard=0.0,  daily_loss_pct=0.03, max_net_dir_pct=0.20, cluster_cap_micro=4, dd_shield_trig=0.05)),
        ("1K-A: Conservative (SL<=2.0%/$20, Dir<=6%, DL6%)", dict(target_risk_pct=0.0080, max_single_risk_pct=0.020, max_sl_pct_price=0.70, max_sl_usd_hard=22.0, daily_loss_pct=0.06, max_net_dir_pct=0.06, cluster_cap_micro=1, dd_shield_trig=0.10)),
        ("1K-B: Balanced   (SL<=2.5%/$25, Dir<=7.5%, DL7%)", dict(target_risk_pct=0.0090, max_single_risk_pct=0.025, max_sl_pct_price=0.70, max_sl_usd_hard=26.0, daily_loss_pct=0.07, max_net_dir_pct=0.075, cluster_cap_micro=2, dd_shield_trig=0.10)),
        ("1K-C: Balanced-C1(SL<=2.5%/$25, Dir<=6.5%, Cl=1)", dict(target_risk_pct=0.0090, max_single_risk_pct=0.025, max_sl_pct_price=0.70, max_sl_usd_hard=26.0, daily_loss_pct=0.07, max_net_dir_pct=0.065, cluster_cap_micro=1, dd_shield_trig=0.10)),
        ("1K-D: Growth     (SL<=2.8%/$28, Dir<=8.5%, DL8%)", dict(target_risk_pct=0.0100, max_single_risk_pct=0.028, max_sl_pct_price=0.75, max_sl_usd_hard=28.0, daily_loss_pct=0.08, max_net_dir_pct=0.085, cluster_cap_micro=2, dd_shield_trig=0.12)),
        ("1K-E: Ultra-Tight(SL<=2.5%/$25, SL%<=0.62%, Cl=1)", dict(target_risk_pct=0.0085, max_single_risk_pct=0.025, max_sl_pct_price=0.62, max_sl_usd_hard=25.0, daily_loss_pct=0.07, max_net_dir_pct=0.065, cluster_cap_micro=1, dd_shield_trig=0.10)),
        ("1K-F: Growth-C1  (SL<=3.0%/$30, Dir<=7.5%, Cl=1)", dict(target_risk_pct=0.0100, max_single_risk_pct=0.030, max_sl_pct_price=0.70, max_sl_usd_hard=30.0, daily_loss_pct=0.08, max_net_dir_pct=0.075, cluster_cap_micro=1, dd_shield_trig=0.12)),
    ]

    for sc_name, s0, s1 in [
        ("LAUNCH $1,000 ON 2025-01-01 (1-Yr Hardest High-Price Test: Gold $2,625 -> $4,350)", "2025-01-01", "2025-12-31"),
        ("LAUNCH $1,000 ON 2024-01-01 (2-Yr Modern Test: 2024-2025)", "2024-01-01", "2025-12-31"),
        ("LAUNCH $1,000 ON 2020-01-01 (6-Yr Full Survival Test: 2020-2025)", "2020-01-01", "2025-12-31"),
    ]:
        print(f"\n=== {sc_name} ===")
        hdr = f"{'Config':49s} | {'Tr/d':>4s} {'PF /St40':>11s} {'Sh':>4s} {'MaxDD%':>7s} {'MinEq$':>7s} {'FinalEq$':>10s} {'MaxSL$':>6s} {'MaxRk%':>6s}"
        print(hdr)
        print("-" * len(hdr))
        for nm, kw in configs:
            m = run_1k_exact_sim(bk_1k, all_days, cp, s0, s1, wf_rp25, r_mode="base", **kw)
            ms = run_1k_exact_sim(bk_1k, all_days, cp, s0, s1, wf_rp25, r_mode="stress", **kw)
            print(
                f"{nm:49s} | {m['tr_d']:4.2f} {m['pf']:5.3f}/{ms['pf']:5.3f} {m['sh']:4.2f} "
                f"{m['dd']:+6.1f}% ${m['min_eq']:6.0f} ${m['final_eq']:9.0f} ${m['max_sl']:5.1f} {m['max_rk']:5.2f}%"
            )

    print(f"\n$1,000 Micro-Account Exact Simulation finished in {time.time() - t0:.1f}s!")


if __name__ == "__main__":
    main()
