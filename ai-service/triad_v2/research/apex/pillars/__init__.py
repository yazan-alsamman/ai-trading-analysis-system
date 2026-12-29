"""
Layer 2 — Clean-Room Pillars (`P1` through `P6`) for GOLD APEX v2.

Shared causal helpers:
  - `enforce_hard_stop_floor`: guarantees SL >= max(min_sl_datr*DATR, min_sl_h1*H1_ATR, base_cost/0.05)
  - `filter_causal_engine_trades`: strictly causal per-engine concurrency, daily cap, and cooldown enforcement
  - `summarize_trades`: Dual-Regime (2019-22, 2023-26-01, Full 7Yr) summary under BASE & STRESS
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from apex.config import ApexCostConfig, BASE_COSTS, DEFAULT_RISK, NEW_END, NEW_START, OLD_END, OLD_START


def enforce_hard_stop_floor(
    raw_sl: np.ndarray,
    datr: np.ndarray,
    h1_atr: np.ndarray,
    spread_pts: np.ndarray,
    costs: ApexCostConfig = BASE_COSTS,
    min_datr_mult: float = DEFAULT_RISK.min_sl_datr,
    min_h1_mult: float = DEFAULT_RISK.min_sl_h1_atr,
    max_cost_share: float = DEFAULT_RISK.max_cost_share_of_sl,
) -> np.ndarray:
    """Apply the universal Hard Stop Floor so friction NEVER exceeds 5% of 1R."""
    sp_usd = np.maximum(spread_pts * costs.spread_multiplier, costs.min_spread_pts) * costs.point_value
    est_cost = sp_usd + 2.0 * costs.slippage_per_side_usd + costs.comm_oz
    cost_floor = est_cost / max_cost_share
    datr_floor = np.where(np.isfinite(datr), min_datr_mult * datr, 0.0)
    h1_floor = np.where(np.isfinite(h1_atr), min_h1_mult * h1_atr, 0.0)
    return np.maximum.reduce([raw_sl, datr_floor, h1_floor, cost_floor])


def filter_causal_engine_trades(
    trades_df: pd.DataFrame,
    max_concurrent: int = 1,
    max_per_day: int = 99,
    cooldown_min: int = 0,
    per_side_cooldown: bool = False,
) -> pd.DataFrame:
    """
    Strictly causal chronological per-engine position limiter.
    At candidate entry bar `entry_idx`, checks ONLY trades whose `exit_idx >= entry_idx`
    (still open) and prior accepted entries on the same NY trading day / within cooldown.
    """
    if len(trades_df) == 0:
        return trades_df.copy()

    df = trades_df.sort_values(["entry_idx", "side"]).reset_index(drop=True)
    eidx = df["entry_idx"].to_numpy(dtype=np.int64)
    xidx = df["exit_idx"].to_numpy(dtype=np.int64)
    eutc = df["entry_utc_s"].to_numpy(dtype=np.int64)
    sides = df["side"].to_numpy(dtype=np.int8)
    ndays = df["ny_date"].to_numpy()

    keep = np.zeros(len(df), dtype=np.bool_)
    open_exits: list[int] = []
    cur_day = None
    day_cnt = 0
    last_entry_any = -10**18
    last_entry_side = {1: -10**18, -1: -10**18}
    cd_s = int(cooldown_min) * 60

    for i in range(len(df)):
        ei = int(eidx[i])
        eu = int(eutc[i])
        sd = int(sides[i])
        dy = ndays[i]

        if cur_day is None or dy != cur_day:
            cur_day = dy
            day_cnt = 0

        # Prune positions already closed strictly before entry bar ei
        if open_exits:
            open_exits = [x for x in open_exits if x >= ei]

        if len(open_exits) >= max_concurrent:
            continue
        if day_cnt >= max_per_day:
            continue
        if cd_s > 0:
            ref_t = last_entry_side[sd] if per_side_cooldown else last_entry_any
            if eu - ref_t < cd_s:
                continue

        keep[i] = True
        open_exits.append(int(xidx[i]))
        day_cnt += 1
        last_entry_any = eu
        last_entry_side[sd] = eu

    return df.loc[keep].reset_index(drop=True)


def compute_window_metrics(
    trades_df: pd.DataFrame,
    all_trading_days: pd.DatetimeIndex,
    start: str,
    end: str,
    weight_col: str | None = None,
) -> dict[str, float]:
    """Compute rigorous trade & daily metrics over [start, end] inclusive."""
    days = all_trading_days[(all_trading_days >= start) & (all_trading_days <= end)]
    n_days = max(len(days), 1)
    if len(trades_df) == 0:
        return {
            "n": 0, "tr_day": 0.0, "avg_r": 0.0, "tot_r": 0.0, "wr": 0.0,
            "pf": 0.0, "sharpe": 0.0, "maxdd_r": 0.0, "long_r": 0.0, "short_r": 0.0,
        }

    t_dates = pd.to_datetime(trades_df["ny_date"])
    sub = trades_df[(t_dates >= start) & (t_dates <= end)]
    n = len(sub)
    if n == 0:
        return {
            "n": 0, "tr_day": 0.0, "avg_r": 0.0, "tot_r": 0.0, "wr": 0.0,
            "pf": 0.0, "sharpe": 0.0, "maxdd_r": 0.0, "long_r": 0.0, "short_r": 0.0,
        }

    r = sub["r_net"].to_numpy(dtype=np.float64)
    w = sub[weight_col].to_numpy(dtype=np.float64) if (weight_col and weight_col in sub) else np.ones(n, dtype=np.float64)
    wr_arr = r * w

    gp = wr_arr[wr_arr > 0].sum()
    gl = -wr_arr[wr_arr < 0].sum()
    pf = float(gp / gl) if gl > 1e-12 else (99.0 if gp > 0 else 0.0)

    daily = pd.Series(wr_arr, index=pd.to_datetime(sub["ny_date"])).groupby(level=0).sum().reindex(days, fill_value=0.0)
    d_std = float(daily.std(ddof=1))
    sharpe = float(daily.mean() / d_std * np.sqrt(252.0)) if d_std > 1e-12 else 0.0
    eq = daily.cumsum()
    maxdd_r = float((eq - eq.cummax()).min())

    lo = sub[sub["side"] > 0]["r_net"]
    sh = sub[sub["side"] < 0]["r_net"]

    return {
        "n": int(n),
        "tr_day": round(n / n_days, 3),
        "avg_r": round(float(wr_arr.sum() / w.sum()), 4),
        "tot_r": round(float(wr_arr.sum()), 2),
        "wr": round(float((r > 0).mean() * 100.0), 1),
        "pf": round(pf, 3),
        "sharpe": round(sharpe, 3),
        "maxdd_r": round(maxdd_r, 2),
        "long_r": round(float(lo.mean()), 4) if len(lo) else 0.0,
        "short_r": round(float(sh.mean()), 4) if len(sh) else 0.0,
    }


def dual_regime_summary(
    trades_base: pd.DataFrame,
    trades_stress: pd.DataFrame,
    all_trading_days: pd.DatetimeIndex,
    weight_col: str | None = None,
) -> dict[str, dict[str, float]]:
    """Compute full Dual-Regime (2019-22, 2023-26-01, Full 7Yr) BASE & STRESS summary."""
    return {
        "old_base": compute_window_metrics(trades_base, all_trading_days, OLD_START, OLD_END, weight_col),
        "new_base": compute_window_metrics(trades_base, all_trading_days, NEW_START, NEW_END, weight_col),
        "all_base": compute_window_metrics(trades_base, all_trading_days, OLD_START, NEW_END, weight_col),
        "old_stress": compute_window_metrics(trades_stress, all_trading_days, OLD_START, OLD_END, weight_col),
        "new_stress": compute_window_metrics(trades_stress, all_trading_days, NEW_START, NEW_END, weight_col),
        "all_stress": compute_window_metrics(trades_stress, all_trading_days, OLD_START, NEW_END, weight_col),
    }
