"""Sequential position rules for overlapping signals (one account, decisions in time order)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .costs import CostModel


def run_portfolio(t: pd.DataFrame, bars: pd.DataFrame, cost: CostModel, max_pos: int = 3,
                  direction: str = "any") -> pd.DataFrame:
    """t: simulated filled trades with p_raw. Same-bar signals are taken highest-probability first.
    direction: any | same (skip signals against open positions) | flip (close opposite positions first)."""
    o_ = bars["open"].to_numpy()
    spr = cost.effective_spread(bars["spread"])
    comm = 2 * cost.commission_per_unit_side
    t = t.sort_values(["entry_idx", "p_raw"], ascending=[True, False])
    open_pos: list[dict] = []
    done: list[dict] = []
    for row in t.itertuples():
        e = row.entry_idx
        still = []
        for p in open_pos:
            (done if p["exit_idx"] < e else still).append(p)
        open_pos = still
        opposite = any(p["side"] != row.side for p in open_pos)
        if direction == "same" and opposite:
            continue
        if direction == "flip" and opposite:
            for p in open_pos:
                px = o_[e] - cost.slip_market if p["side"] > 0 else o_[e] + spr[e] + cost.slip_market
                p.update(r=(p["side"] * (px - p["entry_px"]) - comm) / p["risk"], exit_idx=e, flipped=True)
                done.append(p)
            open_pos = []
        if len(open_pos) >= max_pos:
            continue
        open_pos.append({"entry_idx": e, "exit_idx": row.exit_idx, "side": row.side, "entry_px": row.entry_px,
                         "risk": row.risk, "r": row.r, "period": row.period, "entry_time": row.entry_time,
                         "reason": row.reason, "mfe_r": row.mfe_r, "flipped": False})
    done += open_pos
    return pd.DataFrame(done).sort_values("entry_idx").reset_index(drop=True)


def period_stats(d: pd.DataFrame) -> dict:
    r = d.r.to_numpy()
    if len(r) == 0:
        return {"trades": 0}
    eq = np.cumsum(r)
    dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
    return {"trades": len(r), "win_rate": (r > 0).mean(), "avg_r": r.mean(),
            "t_stat": r.mean() / r.std(ddof=1) * np.sqrt(len(r)), "total_r": r.sum(), "max_dd_r": dd,
            "ret_over_dd": r.sum() / abs(dd) if dd < 0 else np.inf}
