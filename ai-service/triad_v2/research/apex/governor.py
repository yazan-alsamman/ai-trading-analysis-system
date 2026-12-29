"""
Layer 3 — Chronological Portfolio Risk Governor for GOLD APEX v2.

Strictly causal, event-driven shared-account replay across surviving pillars.
Matches the live MQL5 `GOLD_APEX_EA.mq5` execution governor 1-to-1:
  1. Hard `-3.0%` account-wide daily realized loss stop (no new trades for the rest of the day).
  2. 30-Minute Same-Direction Anti-Cluster Cap (`cap2`, `merge135`, or `cap1`).
  3. Hard `2.5%` Net Directional Open Risk Cap (protects against hidden correlation pile-ups).
  4. Hard Daily Portfolio Trade Cap (`<= 6` trades/day by default).
  5. Flat `0.50%` base risk per trade (both Fixed-Capital and Compounded `$100k` accounting).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from apex.config import ApexRiskConfig, DEFAULT_RISK


@dataclass
class GovernorResult:
    trades: pd.DataFrame
    daily_r: pd.Series
    daily_pct_fixed: pd.Series
    daily_pct_comp: pd.Series
    pillar_daily_r: pd.DataFrame
    stats: dict[str, Any]


def run_portfolio_governor(
    pillar_trades: dict[str, pd.DataFrame],
    all_trading_days: pd.DatetimeIndex,
    start_date: str,
    end_date: str,
    risk: ApexRiskConfig = DEFAULT_RISK,
    cluster_mode: str = "cap2",      # "cap2" (<=2 full legs), "merge135" (1.0 + 0.35), "cap1" (<=1 leg)
    pillar_priority: list[str] | None = None,
    max_trades_per_day: int | None = None,
) -> GovernorResult:
    """Replay all surviving pillar trades chronologically through the shared Risk Governor."""
    days = all_trading_days[(all_trading_days >= start_date) & (all_trading_days <= end_date)]
    max_tpd = risk.max_trades_per_day_total if max_trades_per_day is None else max_trades_per_day

    prio_map = {p: idx for idx, p in enumerate(pillar_priority or list(pillar_trades.keys()))}
    parts = []
    for pname, df in pillar_trades.items():
        if df is None or len(df) == 0:
            continue
        sub = df.copy()
        td = pd.to_datetime(sub["ny_date"])
        sub = sub[(td >= start_date) & (td <= end_date)].copy()
        if len(sub) == 0:
            continue
        sub["pillar"] = pname
        sub["_prio"] = prio_map.get(pname, 99)
        parts.append(sub)

    if not parts:
        empty_s = pd.Series(0.0, index=days)
        return GovernorResult(pd.DataFrame(), empty_s, empty_s, empty_s, pd.DataFrame(index=days), {})

    all_cands = pd.concat(parts, ignore_index=True)
    all_cands = all_cands.sort_values(["entry_utc_s", "_prio", "pillar"]).reset_index(drop=True)

    eutc = all_cands["entry_utc_s"].to_numpy(dtype=np.int64)
    xutc = all_cands["exit_utc_s"].to_numpy(dtype=np.int64)
    sides = all_cands["side"].to_numpy(dtype=np.int8)
    rnets = all_cands["r_net"].to_numpy(dtype=np.float64)
    ndays = pd.to_datetime(all_cands["ny_date"]).to_numpy()

    # Event-driven chronological replay
    keep_idx: list[int] = []
    keep_wt: list[float] = []
    keep_pnl_fix: list[float] = []
    keep_pnl_cmp: list[float] = []

    # Open trades: list of (exit_utc_s, side, risk_frac_fixed, pnl_frac_fixed, pnl_usd_comp, ny_date)
    open_pos: list[tuple[int, int, float, float, float, Any]] = []
    recent_entries: list[tuple[int, int]] = []  # (entry_utc_s, side) within cluster window

    eq_comp = risk.initial_capital
    day_start_eq = risk.initial_capital
    cur_day = None
    day_realized_pct = 0.0
    day_cnt = 0
    blocked_daily = 0
    blocked_cluster = 0
    blocked_netdir = 0
    blocked_tpd = 0

    cl_win_s = risk.cluster_window_min * 60

    def settle_closed(now_s: int):
        nonlocal open_pos, eq_comp, day_realized_pct
        still_open = []
        for ex_s, sd, r_frac, p_fix, p_usd, p_day in open_pos:
            if ex_s <= now_s:
                eq_comp += p_usd
                if cur_day is not None and p_day == cur_day:
                    day_realized_pct += p_fix
            else:
                still_open.append((ex_s, sd, r_frac, p_fix, p_usd, p_day))
        open_pos = still_open

    for i in range(len(all_cands)):
        t = int(eutc[i])
        ex_t = int(xutc[i])
        sd = int(sides[i])
        rv = float(rnets[i])
        dy = ndays[i]

        # 1. Settle all trades that closed at or before t
        settle_closed(t)

        # 2. Roll day state cleanly
        if cur_day is None or dy != cur_day:
            # Settle any residual prior-day trades before starting new day
            for _, _, _, _, p_usd, _ in open_pos:
                eq_comp += p_usd
            open_pos = []
            cur_day = dy
            day_start_eq = eq_comp
            day_realized_pct = 0.0
            day_cnt = 0

        # 3. Hard Daily Loss Stop (-3.0%)
        if day_realized_pct <= -risk.max_daily_loss_pct:
            blocked_daily += 1
            continue

        # 4. Hard Daily Trade Cap
        if day_cnt >= max_tpd:
            blocked_tpd += 1
            continue

        # 5. 30-Minute Same-Direction Anti-Cluster Check
        recent_entries = [(et, es) for (et, es) in recent_entries if (t - et) <= cl_win_s]
        n_cl = sum(1 for (et, es) in recent_entries if es == sd)

        wt = 1.0
        if cluster_mode == "cap1":
            if n_cl >= 1:
                blocked_cluster += 1
                continue
        elif cluster_mode == "merge135":
            if n_cl >= 2:
                blocked_cluster += 1
                continue
            elif n_cl == 1:
                wt = 0.35
        else:  # "cap2"
            if n_cl >= risk.max_cluster_legs:
                blocked_cluster += 1
                continue

        # 6. Net Open Directional Risk Cap (<= 2.5%)
        r_frac = risk.risk_per_trade_pct * wt
        net_dir = sum(p_sd * p_rf for (_, p_sd, p_rf, _, _, _) in open_pos)
        if abs(net_dir + sd * r_frac) > risk.max_net_dir_risk_pct + 1e-9:
            blocked_netdir += 1
            continue

        # Accept trade!
        p_fix = r_frac * rv
        # Compounded sizing based on current day_start_eq (MT5 standard clean intraday sizing!)
        p_usd = day_start_eq * r_frac * rv
        open_pos.append((ex_t, sd, r_frac, p_fix, p_usd, dy))
        recent_entries.append((t, sd))
        day_cnt += 1

        keep_idx.append(i)
        keep_wt.append(wt)
        keep_pnl_fix.append(p_fix)
        keep_pnl_cmp.append(p_usd)

    # Settle final open trades
    for _, _, _, _, p_usd, _ in open_pos:
        eq_comp += p_usd

    acc = all_cands.iloc[keep_idx].copy().reset_index(drop=True)
    acc["weight"] = np.asarray(keep_wt, dtype=np.float64)
    acc["wr"] = acc["r_net"] * acc["weight"]
    acc["pnl_pct_fixed"] = np.asarray(keep_pnl_fix, dtype=np.float64)
    acc["pnl_usd_comp"] = np.asarray(keep_pnl_cmp, dtype=np.float64)

    # Build daily series
    acc_dt = pd.to_datetime(acc["ny_date"])
    daily_r = pd.Series(acc["wr"].to_numpy(), index=acc_dt).groupby(level=0).sum().reindex(days, fill_value=0.0)
    daily_pct_fix = pd.Series(acc["pnl_pct_fixed"].to_numpy(), index=acc_dt).groupby(level=0).sum().reindex(days, fill_value=0.0)
    daily_usd_cmp = pd.Series(acc["pnl_usd_comp"].to_numpy(), index=acc_dt).groupby(level=0).sum().reindex(days, fill_value=0.0)

    # Exact compounded equity curve
    eq_c_ser = risk.initial_capital + daily_usd_cmp.cumsum()
    prev_eq = eq_c_ser.shift(1, fill_value=risk.initial_capital)
    daily_pct_cmp = daily_usd_cmp / prev_eq

    # Per-pillar daily R matrix (for correlation audit)
    piv = acc.pivot_table(index=acc_dt, columns="pillar", values="wr", aggfunc="sum").reindex(days, fill_value=0.0).fillna(0.0)

    # Compute comprehensive statistics
    n_days = max(len(days), 1)
    n_tr = len(acc)
    wr_arr = acc["wr"].to_numpy(dtype=np.float64)
    wt_arr = acc["weight"].to_numpy(dtype=np.float64)
    gp = wr_arr[wr_arr > 0].sum()
    gl = -wr_arr[wr_arr < 0].sum()
    pf = float(gp / gl) if gl > 1e-12 else (99.0 if gp > 0 else 0.0)

    d_std = float(daily_r.std(ddof=1))
    sharpe = float(daily_r.mean() / d_std * np.sqrt(252.0)) if d_std > 1e-12 else 0.0

    # Fixed % DD
    eq_fix = 1.0 + daily_pct_fix.cumsum()
    dd_fix = float((eq_fix - eq_fix.cummax()).min() * 100.0)

    # Compounded % DD & CAGR
    dd_cmp = float(((eq_c_ser - eq_c_ser.cummax()) / eq_c_ser.cummax()).min() * 100.0)
    years_span = max((days[-1] - days[0]).days / 365.25, 0.25)
    tot_ret_cmp = float(eq_c_ser.iloc[-1] / risk.initial_capital - 1.0)
    cagr = float((1.0 + tot_ret_cmp) ** (1.0 / years_span) - 1.0) * 100.0 if tot_ret_cmp > -0.99 else -100.0
    calmar = float(cagr / abs(dd_cmp)) if abs(dd_cmp) > 1e-6 else 0.0

    yr_r = daily_r.groupby(daily_r.index.year).sum()
    mo_r = daily_r.groupby(daily_r.index.to_period("M")).sum()
    lo = acc[acc["side"] > 0]["r_net"]
    sh = acc[acc["side"] < 0]["r_net"]

    # Max trades in any 30-min same-side cluster (verification!)
    max_cl_obs = 0
    if len(acc) > 0:
        for sd_v in (1, -1):
            ts_s = acc.loc[acc["side"] == sd_v, "entry_utc_s"].to_numpy()
            j0 = 0
            for j1 in range(len(ts_s)):
                while ts_s[j1] - ts_s[j0] > cl_win_s:
                    j0 += 1
                if (j1 - j0 + 1) > max_cl_obs:
                    max_cl_obs = j1 - j0 + 1

    stats = {
        "n_trades": int(n_tr),
        "tr_per_day": round(n_tr / n_days, 3),
        "avg_r": round(float(wr_arr.sum() / wt_arr.sum()), 4) if wt_arr.sum() > 0 else 0.0,
        "tot_r": round(float(wr_arr.sum()), 2),
        "win_rate_pct": round(float((acc["r_net"] > 0).mean() * 100.0), 1) if n_tr else 0.0,
        "pf": round(pf, 3),
        "sharpe": round(sharpe, 3),
        "fix_ret_pct": round(float(daily_pct_fix.sum() * 100.0), 2),
        "fix_maxdd_pct": round(dd_fix, 2),
        "cmp_ret_pct": round(tot_ret_cmp * 100.0, 2),
        "cmp_cagr_pct": round(cagr, 2),
        "cmp_maxdd_pct": round(dd_cmp, 2),
        "calmar": round(calmar, 2),
        "worst_day_pct": round(float(daily_pct_fix.min() * 100.0), 2),
        "best_day_pct": round(float(daily_pct_fix.max() * 100.0), 2),
        "win_years": f"{int((yr_r > 0).sum())}/{len(yr_r)}",
        "win_months": f"{int((mo_r > 0).sum())}/{len(mo_r)}",
        "yearly_r": {int(k): round(float(v), 1) for k, v in yr_r.items()},
        "long_r": round(float(lo.mean()), 4) if len(lo) else 0.0,
        "short_r": round(float(sh.mean()), 4) if len(sh) else 0.0,
        "max_30m_cluster": int(max_cl_obs),
        "blocked": {
            "daily_stop": blocked_daily,
            "cluster": blocked_cluster,
            "net_dir": blocked_netdir,
            "daily_cap": blocked_tpd,
        },
    }
    return GovernorResult(acc, daily_r, daily_pct_fix, daily_pct_cmp, piv, stats)
