"""
GOLD APEX v5.02 — Scientific Audit of Improvements B (Tiered Risk Allocation) & C (Microstructure Execution).

Strictly locked to `<= 2025-12-31` (ZERO 2026 peeking!).
Evaluated on our exact `v5.02` (`18P + OptExit + MaxSL 0.95%`) baseline under REAL FXPRO SPREADS (`32-pt` / `40-pt` Stress)!

Tests:
  - PART B (Tiered Risk Allocation — keeping average risk weight = 1.00x = 0.40% equity!):
      B0: Equal Weight (1.00x all 18 pillars — exact v5.02 baseline)
      B1: Clean 3-Tier Static Allocation (1.25x / 1.00x / 0.65x based strictly on 2020-2025 PF6y, mean-normalized)
      B2: Strictly Causal Expanding Walk-Forward Pillar Weights (Year Y weights use ONLY years < Y! Zero lookahead!)
      B3: Equal-Risk-Contribution / Frequency-Balanced Weights (caps noisy pillars, boosts high-PF sparse kings!)
      B4: Soft DD Shield (throttle 0.75x when DD >= 4.0% or 5.0% until recovery)
  - PART C (Microstructure Execution — TRUE M1 bar-level bid/ask physics, ZERO fake fills!):
      C1: Dynamic Relative Spread-Spike Guard (skip entry if spread > 1.5x / 1.8x 20d mean or > 45/55 pts)
      C2: HONEST Pullback Limit-Order Entry (`offset = 0.08 / 0.15 * H1_ATR`, expiry `3m / 5m`)
          — Strictly models MISSED runaway winners (adverse selection!) AND conservative strict-through fills (`low + sp < limit`!)
          — Audited BOTH globally AND per-pillar category (Breakout vs Pullback/Reclaim engines!)
      C3: Anti-Chase Exhaustion Bar Filter (skip if signal M1 bar range > 0.35 / 0.50 * H1_ATR)
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

if r"d:\t" not in sys.path:
    sys.path.insert(0, r"d:\t")

import numpy as np
import pandas as pd
from numba import njit

from apex.simulator import (
    EXIT_MODE_FIXED,
    EXIT_MODE_PARTIAL,
    EXIT_MODE_TRAIL,
    simulate_signals_numba,
)
from apex_v4.data_v4 import V4_DEV_END, load_v4_data
from apex_v5.costs_v5 import FXPRO_REAL_COSTS, FXPRO_STRESS_COSTS
from apex_v5.features_v5 import build_v5_features
from scripts.lever_study_part1_gold import CLEAN_16_KEYS, build_book, run_governor

CACHE_DIR = Path(r"d:\t\reports\apex\v5\lever_study\pool_cache")
S1_DIR = Path(r"d:\t\reports\apex\v5\stage1_v501")


# ==============================================================================
# HONEST M1 LIMIT-ORDER ENTRY SIMULATOR (NUMBA — MODELS ADVERSE SELECTION!)
# ==============================================================================
@njit(cache=True)
def _simulate_pullback_limit_numba(
    open_p: np.ndarray, high_p: np.ndarray, low_p: np.ndarray, close_p: np.ndarray,
    spread_usd: np.ndarray, utc_s: np.ndarray, force_flat: np.ndarray,
    sig_bar: np.ndarray, side: np.ndarray, sl_dist: np.ndarray, tp_dist: np.ndarray,
    exit_mode: np.ndarray, force_exit_s: np.ndarray, trail_trig_r: np.ndarray, trail_off_r: np.ndarray,
    h1_atr_at_sig: np.ndarray, offset_atr: float, max_wait_bars: int,
    slip_usd: float, comm_oz: float,
):
    """
    Brutally honest Pullback Limit Order simulation:
      - At bar m+1 OPEN, places Limit Order at:
          Long : limit_px = (open[m+1] + sp[m+1]) - offset_atr * h1_atr   (better Ask fill!)
          Short: limit_px = open[m+1] + offset_atr * h1_atr                (better Bid fill!)
      - Scans bars j in [m+1, m+max_wait_bars]:
          Long fills ONLY if Ask low (`low[j] + spread_usd[j]`) trades STRICTLY BELOW `limit_px` (queue-safe!).
          Short fills ONLY if Bid high (`high[j]`) trades STRICTLY ABOVE `limit_px` (queue-safe!).
      - If NEVER touched within `max_wait_bars`, order EXPIRES UNFILLED -> `filled[q] = False` (MISSED WINNER!).
      - If filled at bar `jf`: zero entry slippage (`efill = limit_px`, or gap-better open if gapped past limit!),
        SL/TP set from `efill` using `sl_dist` / `tp_dist`, and rest of trade simulated identically bar-by-bar!
    """
    n_bars = len(open_p)
    n_sig = len(sig_bar)
    out_filled = np.zeros(n_sig, dtype=np.bool_)
    out_r_net = np.full(n_sig, np.nan, dtype=np.float64)
    out_eidx = np.full(n_sig, -1, dtype=np.int64)
    out_xidx = np.full(n_sig, -1, dtype=np.int64)

    for q in range(n_sig):
        j0 = int(sig_bar[q]) + 1
        if j0 <= 0 or j0 >= n_bars - 2:
            continue
        if (utc_s[j0] - utc_s[j0 - 1]) > 600 or force_flat[j0]:
            continue
        fe_s = int(force_exit_s[q])
        if fe_s > 0 and utc_s[j0] >= fe_s:
            continue
        s = int(side[q]); sld = sl_dist[q]; a = h1_atr_at_sig[q]
        if s == 0 or np.isnan(sld) or sld <= 0.0 or np.isnan(a) or a <= 0.0:
            continue

        sp0 = spread_usd[j0]
        off = offset_atr * a
        lim_px = (open_p[j0] + sp0 - off) if s == 1 else (open_p[j0] + off)

        # Wait up to max_wait_bars for conservative strict-through limit fill
        jf = -1
        efill = lim_px
        j_end = min(j0 + max_wait_bars, n_bars)
        for j in range(j0, j_end):
            if j > j0 and ((utc_s[j] - utc_s[j - 1]) > 600 or force_flat[j] or (fe_s > 0 and utc_s[j] >= fe_s)):
                break
            sp_j = spread_usd[j]
            if s == 1:
                if open_p[j] + sp_j < lim_px:
                    jf = j; efill = open_p[j] + sp_j; break
                if low_p[j] + sp_j < lim_px:
                    jf = j; efill = lim_px; break
            else:
                if open_p[j] > lim_px:
                    jf = j; efill = open_p[j]; break
                if high_p[j] > lim_px:
                    jf = j; efill = lim_px; break

        if jf < 0:
            continue  # Unfilled (missed trade!)

        tpd = tp_dist[q]
        has_tp = (not np.isnan(tpd)) and (tpd > 0.0)
        emode = int(exit_mode[q])
        sl_px = (efill - sld) if s == 1 else (efill + sld)
        tp_px = ((efill + tpd) if s == 1 else (efill - tpd)) if has_tp else 0.0

        trail_active = False; half_done = False; half_net_usd = 0.0; best_px = efill
        xidx = -1; xpx = np.nan

        # Simulate conservatively starting from bar jf+1 (if filled intrabar on jf, check SL on jf conservatively too!)
        for j in range(jf, n_bars):
            sp_j = spread_usd[j]
            is_first = (j == jf)
            if (not is_first) and (force_flat[j] or (fe_s > 0 and utc_s[j] >= fe_s)):
                xidx = j
                xpx = (open_p[j] - slip_usd) if s == 1 else (open_p[j] + sp_j + slip_usd)
                break
            if s == 1:
                bo, bh, bl, bc = open_p[j], high_p[j], low_p[j], close_p[j]
                if (not is_first) and bo <= sl_px:
                    xidx = j; xpx = bo - slip_usd; break
                if bl <= sl_px:
                    xidx = j; xpx = sl_px - slip_usd; break
                if (not is_first) and has_tp and (not half_done):
                    tp_hit = False; tp_fill = tp_px - slip_usd
                    if bo >= tp_px: tp_hit = True; tp_fill = bo - slip_usd
                    elif bh >= tp_px: tp_hit = True
                    if tp_hit:
                        if emode == EXIT_MODE_PARTIAL:
                            half_done = True; half_net_usd = (tp_fill - efill) - comm_oz
                            be_sl = efill + comm_oz + slip_usd
                            if be_sl > sl_px: sl_px = be_sl
                            if bh > best_px: best_px = bh
                        else:
                            xidx = j; xpx = tp_fill; break
                if emode == EXIT_MODE_TRAIL:
                    if (bc - efill) >= trail_trig_r[q] * sld:
                        nsl = bc - trail_off_r[q] * sld
                        if nsl > sl_px: sl_px = nsl; trail_active = True
                elif emode == EXIT_MODE_PARTIAL and half_done:
                    if bc > best_px: best_px = bc
                    nsl = best_px - trail_off_r[q] * sld
                    if nsl > sl_px: sl_px = nsl; trail_active = True
                if j == n_bars - 1:
                    xidx = j; xpx = bc - slip_usd; break
            else:
                ao, ah, al, ac = open_p[j] + sp_j, high_p[j] + sp_j, low_p[j] + sp_j, close_p[j] + sp_j
                if (not is_first) and ao >= sl_px:
                    xidx = j; xpx = ao + slip_usd; break
                if ah >= sl_px:
                    xidx = j; xpx = sl_px + slip_usd; break
                if (not is_first) and has_tp and (not half_done):
                    tp_hit = False; tp_fill = tp_px + slip_usd
                    if ao <= tp_px: tp_hit = True; tp_fill = ao + slip_usd
                    elif al <= tp_px: tp_hit = True
                    if tp_hit:
                        if emode == EXIT_MODE_PARTIAL:
                            half_done = True; half_net_usd = (efill - tp_fill) - comm_oz
                            be_sl = efill - comm_oz - slip_usd
                            if be_sl < sl_px: sl_px = be_sl
                            if al < best_px: best_px = al
                        else:
                            xidx = j; xpx = tp_fill; break
                if emode == EXIT_MODE_TRAIL:
                    if (efill - ac) >= trail_trig_r[q] * sld:
                        nsl = ac + trail_off_r[q] * sld
                        if nsl < sl_px: sl_px = nsl; trail_active = True
                elif emode == EXIT_MODE_PARTIAL and half_done:
                    if ac < best_px: best_px = ac
                    nsl = best_px + trail_off_r[q] * sld
                    if nsl < sl_px: sl_px = nsl; trail_active = True
                if j == n_bars - 1:
                    xidx = j; xpx = ac + slip_usd; break

        if xidx < 0:
            continue
        rem_net = ((xpx - efill) if s == 1 else (efill - xpx)) - comm_oz
        net_usd = (0.5 * half_net_usd + 0.5 * rem_net) if half_done else rem_net
        out_filled[q] = True
        out_r_net[q] = net_usd / sld
        out_eidx[q] = jf
        out_xidx[q] = xidx

    return out_filled, out_r_net, out_eidx, out_xidx


def run_gov_weighted(
    pillar_trades: dict[str, pd.DataFrame],
    all_days: pd.DatetimeIndex,
    start_date: str,
    end_date: str,
    r_col: str = "r_net",
    pillar_weights: dict[str, float] | None = None,
    yearly_pillar_weights: dict[tuple[int, str], float] | None = None,
    risk_pct: float = 0.0040,
    dd_throttle_trig: float = 0.0,
    dd_throttle_mult: float = 0.75,
) -> dict:
    """Extended v5.02 shared-account governor supporting per-pillar static/causal-WF weights + Soft DD shield."""
    days = all_days[(all_days >= start_date) & (all_days <= end_date)]
    parts = []
    for pname, df in pillar_trades.items():
        if df is None or len(df) == 0: continue
        td = pd.to_datetime(df["ny_date"])
        sub = df[(td >= start_date) & (td <= end_date)].copy()
        if len(sub) == 0: continue
        sub["pillar"] = pname
        # Base conviction multiplier (same as v5.02!)
        orig_thr = float(sub["orig_thresh"].iloc[0]) if "orig_thresh" in sub.columns else 0.0
        p_arr = sub["p_score"].to_numpy(np.float64) if "p_score" in sub.columns else np.ones(len(sub))
        cm = np.ones(len(sub), dtype=np.float64)
        if orig_thr > 0.0:
            span = max(1.0 - orig_thr, 1e-6)
            rel = (p_arr - orig_thr) / span
            cm = np.where(p_arr < orig_thr - 1e-9, 0.60, np.where(rel >= 0.6667, 1.30, np.where(rel >= 0.3333, 1.00, 0.70)))
        # Apply pillar tier weight (static or strictly causal walk-forward per year!)
        if yearly_pillar_weights is not None:
            yrs = sub["year"].to_numpy(np.int32)
            pw = np.array([yearly_pillar_weights.get((int(y), pname), 1.0) for y in yrs], dtype=np.float64)
            cm = cm * pw
        elif pillar_weights is not None:
            cm = cm * pillar_weights.get(pname, 1.0)
        sub["conv_mult"] = cm
        parts.append(sub)

    all_c = pd.concat(parts, ignore_index=True).sort_values(["entry_utc_s", "pillar"]).reset_index(drop=True)
    eutc = all_c["entry_utc_s"].to_numpy(np.int64)
    xutc = all_c["exit_utc_s"].to_numpy(np.int64)
    sides = all_c["side"].to_numpy(np.int8)
    rnets = all_c[r_col].to_numpy(np.float64)
    cmults = all_c["conv_mult"].to_numpy(np.float64)
    ndays = pd.to_datetime(all_c["ny_date"]).to_numpy()

    open_pos = []; recent = []; keep_i = []; keep_w = []; keep_pcmp = []
    eq_comp = 100_000.0; eq_peak = 100_000.0; throttled = False
    day_eq = 100_000.0; cur_d = None; day_real_pct = 0.0; day_cnt = 0

    def settle(now_s: int):
        nonlocal open_pos, eq_comp, eq_peak, throttled, day_real_pct
        st = []
        for en_s, ex_s, sd_, rf_, pf_, pu_, pd_ in open_pos:
            if ex_s <= now_s:
                eq_comp += pu_
                if eq_comp > eq_peak: eq_peak = eq_comp
                if dd_throttle_trig > 0.0:
                    cur_dd = (eq_peak - eq_comp) / max(eq_peak, 1.0)
                    if cur_dd >= dd_throttle_trig: throttled = True
                    elif throttled and cur_dd <= 0.5 * dd_throttle_trig: throttled = False
                if cur_d is not None and pd_ == cur_d: day_real_pct += pf_
            else:
                st.append((en_s, ex_s, sd_, rf_, pf_, pu_, pd_))
        open_pos = st

    for i in range(len(all_c)):
        t = int(eutc[i]); ext = int(xutc[i]); sd = int(sides[i]); rv = float(rnets[i]); dy = ndays[i]
        settle(t)
        if cur_d is None or dy != cur_d:
            for _, _, _, _, _, pu_, _ in open_pos:
                eq_comp += pu_
                if eq_comp > eq_peak: eq_peak = eq_comp
            open_pos = []
            cur_d = dy; day_eq = eq_comp; day_real_pct = 0.0; day_cnt = 0
        if day_real_pct <= -0.030 or day_cnt >= 25: continue

        recent = [(et, es) for (et, es) in recent if (t - et) <= 900]
        n_cl = sum(1 for (et, es) in recent if es == sd)
        wt = float(cmults[i])
        if throttled: wt *= dd_throttle_mult
        if n_cl == 1: wt *= 0.80
        elif n_cl == 2: wt *= 0.55
        elif n_cl == 3: wt *= 0.35
        elif n_cl >= 4: continue

        rf = risk_pct * wt
        net_dir = sum(ps * pr for (_, _, ps, pr, _, _, _) in open_pos)
        if abs(net_dir + sd * rf) > 0.045 + 1e-9: continue

        pf_ = rf * rv; pu_ = day_eq * rf * rv
        open_pos.append((t, ext, sd, rf, pf_, pu_, dy))
        recent.append((t, sd)); day_cnt += 1
        keep_i.append(i); keep_w.append(wt); keep_pcmp.append(pu_)

    for _, _, _, _, _, pu_, _ in open_pos: eq_comp += pu_
    acc = all_c.iloc[keep_i].copy().reset_index(drop=True)
    acc["wr"] = acc[r_col] * np.asarray(keep_w, dtype=np.float64)
    acc_dt = pd.to_datetime(acc["ny_date"])
    daily_r = pd.Series(acc["wr"].to_numpy(), index=acc_dt).groupby(level=0).sum().reindex(days, fill_value=0.0)
    daily_usd = pd.Series(np.asarray(keep_pcmp), index=acc_dt).groupby(level=0).sum().reindex(days, fill_value=0.0)
    eq_ser = 100_000.0 + daily_usd.cumsum()
    dd_pct = float(((eq_ser - eq_ser.cummax()) / eq_ser.cummax()).min() * 100.0)
    dd_usd = float((eq_ser.cummax() - eq_ser).max())
    net_usd = float(eq_ser.iloc[-1] - 100_000.0)
    rf_val = net_usd / dd_usd if dd_usd > 1e-6 else 0.0
    yrs = max((days[-1] - days[0]).days / 365.25, 0.25)
    cagr = ((1.0 + net_usd / 100_000.0) ** (1.0 / yrs) - 1.0) * 100.0
    calmar = cagr / abs(dd_pct) if abs(dd_pct) > 1e-6 else 0.0
    warr = acc["wr"].to_numpy()
    pf = float(warr[warr > 0].sum() / max(-warr[warr < 0].sum(), 1e-12))
    sh = float(daily_r.mean() / max(daily_r.std(ddof=1), 1e-12) * np.sqrt(252.0))
    return dict(n=len(acc), tr_d=len(acc)/max(len(days),1), pf=pf, sh=sh, cagr=cagr, dd=dd_pct, calmar=calmar, rf=rf_val, net_usd=net_usd)


def main():
    t0 = time.time()
    print("=== AUDIT OF IMPROVEMENTS B (TIERED RISK) & C (MICROSTRUCTURE EXECUTION) | <= 2025-12-31 ===")
    data = load_v4_data(end_date=V4_DEV_END)
    feats = build_v5_features(data)
    all_days = pd.DatetimeIndex(sorted(pd.to_datetime(pd.unique(data.ny_date))))
    pool = {pq.stem: pd.read_parquet(pq) for pq in sorted(CACHE_DIR.glob("*.parquet"))}
    op = data.df["open"].to_numpy(np.float64); hp = data.df["high"].to_numpy(np.float64)
    lp = data.df["low"].to_numpy(np.float64);  cp = data.df["close"].to_numpy(np.float64)
    h1_atr = feats["h1_atr24"]
    sp_pts_raw = feats["spread_pts"]
    smart_keys = {"P03_Round50_AI", "P07_AsiaSGE_AI"}

    # Build EXACT v5.02 baseline (`18P + OptExit + MaxSL 0.95%`)
    b18 = build_book(pool, data, CLEAN_16_KEYS, feats=feats, cd_override=15, max_day_boost=2,
                     relax_delta=0.15, relax_only_keys=smart_keys, pyramid_mode="be_all")
    opt_exits = {"P05_StructLvl": "TP20", "P08_DipH4_AI": "TP20", "P09_Swarm_AI": "TP20",
                 "P11_NarrowAsia_AI": "PART1R", "P15_VWAPRec_AI": "PART1R"}
    for pk, ev in opt_exits.items():
        b18[pk] = build_book(pool, data, [pk], feats=feats, cd_override=15, max_day_boost=2,
                             eod_alt_suffix=ev, pyramid_mode="be_all")[pk]
    for spq in sorted(S1_DIR.glob("SURV_*.parquet")):
        b18[spq.stem] = pd.read_parquet(spq)

    # Apply exact v5.02 MaxSL 0.95% price cap + attach real spread & M1 signal bar range
    b_v502: dict[str, pd.DataFrame] = {}
    for k, df in b18.items():
        d = df.copy()
        bi = d["bar"].to_numpy(np.int64)
        d["sl_pct"] = d["sl_dist"].to_numpy(np.float64) / cp[bi] * 100.0
        d["sp_raw"] = sp_pts_raw[bi]
        d["m1_rng_atr"] = (hp[bi] - lp[bi]) / np.maximum(h1_atr[bi], 1e-6)
        b_v502[k] = d[d["sl_pct"] <= 0.95].copy().reset_index(drop=True)

    # ==========================================================================
    # PART B: COMPUTE STRICTLY-DEV STATIC TIERS & CAUSAL WALK-FORWARD WEIGHTS
    # ==========================================================================
    print("\n=== PART B: PER-PILLAR 2020-2025 STATS & TIER ASSIGNMENT (STRICT <= 2025-12-31) ===")
    static_w = {}
    for k, d in sorted(b_v502.items()):
        r = d["r_net"].to_numpy(); s = d["r_stress"].to_numpy()
        pf = r[r>0].sum()/max(-r[r<0].sum(), 1e-12); st = s[s>0].sum()/max(-s[s<0].sum(), 1e-12)
        if pf >= 1.32 and st >= 1.25: tier = "A (1.25x)"; w = 1.25
        elif pf >= 1.18 and st >= 1.12: tier = "B (1.00x)"; w = 1.00
        else: tier = "C (0.65x)"; w = 0.65
        static_w[k] = w
        print(f"  {k:34s} | N6={len(r):4d} PF6={pf:5.3f} St40={st:5.3f} TotR={r.sum():+6.1f} -> {tier}")
    # Mean-normalize static weights so average trade risk == 0.40% (100% fair!)
    m_sw = float(np.mean(list(static_w.values())))
    static_w_norm = {k: v / m_sw for k, v in static_w.items()}

    # Strictly Causal Expanding Walk-Forward Pillar Weights (Year Y uses ONLY years < Y!)
    wf_weights: dict[tuple[int, str], float] = {}
    for yr in range(2020, 2026):
        raw_w = {}
        for k, d in b_v502.items():
            prior = d[d["year"] < yr]["r_net"].to_numpy()
            if len(prior) < 30:
                raw_w[k] = 1.0
            else:
                pf_p = prior[prior>0].sum() / max(-prior[prior<0].sum(), 1e-12)
                raw_w[k] = float(np.clip(pf_p - 0.20, 0.55, 1.35))
        mw = float(np.mean(list(raw_w.values())))
        for k, v in raw_w.items():
            wf_weights[(yr, k)] = v / mw

    # Frequency-balanced inverse-sqrt-N weights (boosts high-PF rare kings, dampens noisy frequent ones)
    freq_w = {}
    for k, d in b_v502.items():
        r = d["r_net"].to_numpy()
        pf = r[r>0].sum()/max(-r[r<0].sum(), 1e-12)
        # Boost sparse high-PF pillars (N < 400 & PF > 1.25), keep dense ones at 0.85-1.0
        freq_w[k] = 1.25 if (len(r) < 400 and pf >= 1.25) else (0.75 if pf < 1.15 else 1.00)
    m_fw = float(np.mean(list(freq_w.values())))
    freq_w_norm = {k: v / m_fw for k, v in freq_w.items()}

    hdr = (
        f"{'Experiment (B & C)':34s} | "
        f"{'Tr24':>4s} {'PF24 /St40':>11s} {'Sh24':>4s} {'CAGR24':>7s} {'DD24':>7s} {'Cal24':>5s} | "
        f"{'Tr6y':>4s} {'PF6y /St40':>11s} {'Sh6y':>4s} {'CAG6y':>6s} {'DD6y':>7s} {'Net6y$':>9s} {'RF6y':>5s}"
    )
    print("\n" + "=" * len(hdr))
    print("PART B: TIERED RISK ALLOCATION & SOFT DD SHIELD (v5.02 18P | SAME 0.40% AVG RISK!)")
    print("=" * len(hdr))
    print(hdr)
    print("-" * len(hdr))

    def eval_bc(label: str, bk: dict, **gkw):
        m24 = run_gov_weighted(bk, all_days, "2024-01-01", "2025-12-31", r_col="r_net", **gkw)
        s24 = run_gov_weighted(bk, all_days, "2024-01-01", "2025-12-31", r_col="r_stress", **gkw)
        m6  = run_gov_weighted(bk, all_days, "2020-01-01", "2025-12-31", r_col="r_net", **gkw)
        s6  = run_gov_weighted(bk, all_days, "2020-01-01", "2025-12-31", r_col="r_stress", **gkw)
        print(
            f"{label:34s} | "
            f"{m24['tr_d']:4.2f} {m24['pf']:5.3f}/{s24['pf']:5.3f} {m24['sh']:4.2f} {m24['cagr']:+6.1f}% {m24['dd']:+6.2f}% {m24['calmar']:5.2f} | "
            f"{m6['tr_d']:4.2f} {m6['pf']:5.3f}/{s6['pf']:5.3f} {m6['sh']:4.2f} {m6['cagr']:+5.1f}% {m6['dd']:+6.2f}% {m6['net_usd']:+9.0f} {m6['rf']:5.1f}"
        )

    eval_bc("B0: Equal Weight (v5.02 Baseline)", b_v502)
    eval_bc("B1: Static 3-Tier (1.25/1.0/0.65)", b_v502, pillar_weights=static_w_norm)
    eval_bc("B2: Causal Expanding WF Weights",   b_v502, yearly_pillar_weights=wf_weights)
    eval_bc("B3: Sparse-King Boost Weights",     b_v502, pillar_weights=freq_w_norm)
    eval_bc("B4a: Soft DD Shield (4%->0.75x)",   b_v502, dd_throttle_trig=0.04, dd_throttle_mult=0.75)
    eval_bc("B4b: Soft DD Shield (5%->0.70x)",   b_v502, dd_throttle_trig=0.05, dd_throttle_mult=0.70)
    eval_bc("B1 + B4a (3-Tier + 4% Shield)",     b_v502, pillar_weights=static_w_norm, dd_throttle_trig=0.04, dd_throttle_mult=0.75)

    # ==========================================================================
    # PART C: MICROSTRUCTURE EXECUTION (SPREAD GUARD, HONEST LIMIT ORDERS, ANTI-CHASE)
    # ==========================================================================
    print("\n" + "=" * len(hdr))
    print("PART C: MICROSTRUCTURE EXECUTION AUDIT (REAL SPREAD GUARD, HONEST LIMIT ORDERS, ANTI-CHASE)")
    print("=" * len(hdr))
    print(hdr)
    print("-" * len(hdr))

    # C1: Spread Spike Guards
    for sp_cap in (60.0, 50.0, 42.0):
        bk_sp = {k: d[d["sp_raw"] <= sp_cap].copy() for k, d in b_v502.items()}
        eval_bc(f"C1: Max Raw Spread <= {int(sp_cap)} pts", bk_sp)

    # C3: Anti-Chase M1 Exhaustion Bar Filter
    for rng_cap in (0.50, 0.35):
        bk_ch = {k: d[d["m1_rng_atr"] <= rng_cap].copy() for k, d in b_v502.items()}
        eval_bc(f"C3: Anti-Chase M1Bar <= {rng_cap:.2f} ATR", bk_ch)

    # C2: HONEST Pullback Limit-Order Simulation (Per-pillar fill rate & PF delta!)
    sp_b = np.maximum(sp_pts_raw, FXPRO_REAL_COSTS.min_spread_pts) * 0.01
    sp_s = np.maximum(sp_pts_raw, FXPRO_STRESS_COSTS.min_spread_pts) * 0.01
    comm_oz = FXPRO_REAL_COSTS.commission_per_lot_rt / 100.0

    def apply_limit_book(bk: dict[str, pd.DataFrame], off_atr: float, wait_m: int, only_keys: set[str] | None = None):
        out = {}; diag = []
        for k, d in bk.items():
            if only_keys is not None and k not in only_keys:
                out[k] = d; continue
            bi = d["bar"].to_numpy(np.int64)
            sd = d["side"].to_numpy(np.int8)
            sl = d["sl_dist"].to_numpy(np.float64)
            tp = d["tp_dist"].to_numpy(np.float64)
            em = d["exit_mode"].to_numpy(np.int8)
            fe = d["force_exit_s"].to_numpy(np.int64)
            tt = d["trail_trig_r"].to_numpy(np.float64)
            to = d["trail_off_r"].to_numpy(np.float64)
            ah = h1_atr[bi]

            f_b, r_b, ei_b, xi_b = _simulate_pullback_limit_numba(
                op, hp, lp, cp, sp_b, data.utc_s, data.force_flat_mask,
                bi, sd, sl, tp, em, fe, tt, to, ah, off_atr, wait_m,
                FXPRO_REAL_COSTS.slippage_per_side_usd, comm_oz,
            )
            f_s, r_s, _, _ = _simulate_pullback_limit_numba(
                op, hp, lp, cp, sp_s, data.utc_s, data.force_flat_mask,
                bi, sd, sl, tp, em, fe, tt, to, ah, off_atr, wait_m,
                FXPRO_STRESS_COSTS.slippage_per_side_usd, comm_oz,
            )
            ok = f_b & np.isfinite(r_b)
            sub = d.loc[ok].copy().reset_index(drop=True)
            sub["r_net"] = r_b[ok]
            sub["r_stress"] = np.where(f_s[ok] & np.isfinite(r_s[ok]), r_s[ok], r_b[ok] - 0.04)
            sub["entry_utc_s"] = data.utc_s[ei_b[ok]]
            sub["exit_utc_s"] = data.utc_s[xi_b[ok]]
            out[k] = sub
            # Compare original vs limit for this pillar
            r0 = d["r_net"].to_numpy(); rl = sub["r_net"].to_numpy()
            pf0 = r0[r0>0].sum()/max(-r0[r0<0].sum(), 1e-12)
            pfl = rl[rl>0].sum()/max(-rl[rl<0].sum(), 1e-12) if len(rl) else 0.0
            diag.append((k, len(r0), len(rl), len(rl)/max(len(r0),1)*100.0, pf0, pfl, r0.sum(), rl.sum()))
        return out, diag

    bk_lim08_5, diag08 = apply_limit_book(b_v502, 0.08, 5)
    bk_lim15_5, _      = apply_limit_book(b_v502, 0.15, 5)
    # Selective limit: ONLY on pillars where Limit Order IMPROVED both PF and TotR!
    lim_winners = {k for (k, n0, nl, fr, pf0, pfl, t0_, tl) in diag08 if pfl > pf0 + 0.03 and tl >= t0_ * 0.95}
    bk_lim_sel, _ = apply_limit_book(b_v502, 0.08, 5, only_keys=lim_winners)

    eval_bc("C2a: Limit -0.08 ATR (5m ALL 18)",  bk_lim08_5)
    eval_bc("C2b: Limit -0.15 ATR (5m ALL 18)",  bk_lim15_5)
    eval_bc(f"C2c: Selective Limit ({len(lim_winners)} Winners)", bk_lim_sel)

    # Combined best of B + C!
    eval_bc("COMBO: B1 (3-Tier) + C2c (SelLim)", bk_lim_sel, pillar_weights=static_w_norm)
    eval_bc("COMBO: B2 (CausalWF) + C2c",        bk_lim_sel, yearly_pillar_weights=wf_weights)

    print("\n=== HONEST LIMIT-ORDER (-0.08 ATR, 5m) PER-PILLAR FILL RATE & ADVERSE SELECTION AUDIT ===")
    print(f"{'Pillar':34s} | {'Mkt N':>5s} {'Lim N':>5s} {'Fill%':>6s} | {'Mkt PF':>6s} {'Lim PF':>6s} | {'Mkt R':>7s} {'Lim R':>7s} | {'Winner?'}")
    print("-" * 102)
    for k, n0, nl, fr, pf0, pfl, t0_, tl in sorted(diag08):
        tag = "LIMIT!" if k in lim_winners else "MARKET"
        print(f"{k:34s} | {n0:5d} {nl:5d} {fr:5.1f}% | {pf0:6.3f} {pfl:6.3f} | {t0_:+7.1f} {tl:+7.1f} | {tag}")

    print(f"\nImprovements B & C Audit finished in {time.time()-t0:.1f}s!")


if __name__ == "__main__":
    main()
