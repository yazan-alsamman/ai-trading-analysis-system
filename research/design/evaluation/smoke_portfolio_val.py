"""Smoke run of the portfolio simulator on real VAL bars (2024-01..2025-06).

Candidates: the proxy set of evidence_clustering.py (LightGBM y_bar side, the
~5.5/day most confident decisions of VAL; the quantile is taken inside VAL, so
this is a MECHANICAL test of the caps and of the run time, not a strategy
result). Stop and target 0.15 daily ATR from the decision close, market entry
at the next bar, max 60 bars. Compares SPEC section 9 defaults with no caps.
HOLDOUT is never loaded past 2025-06-30.

Run: python research/design/evaluation/smoke_portfolio_val.py
"""
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))
from engine.config import PERIODS, Costs  # noqa: E402
from engine.data import Arrays, load_market  # noqa: E402
from engine.sim import Manage  # noqa: E402
from portfolio import RiskSettings, simulate_portfolio  # noqa: E402
import report as rp  # noqa: E402


def main():
    costs = Costs()
    m = load_market(costs, end=PERIODS["VAL"][1])
    arr = Arrays.from_frame(m)
    o = pd.read_parquet(HERE.parents[2] / "research/output/ml_oos.parquet")
    o = o[(o["target"] == "y_bar") & (o["fold"] == "VAL") & o["y_bar"].notna()].copy()
    p = o["p_lgb"].to_numpy()
    o["side"] = np.where(p >= 0.5, 1, -1)
    o["p_win"] = np.maximum(p, 1 - p)
    nd = o["t"].dt.normalize().nunique()
    o = o[o["p_win"] >= o["p_win"].quantile(1 - 5.5 * nd / len(o))]
    pos = o["pos"].to_numpy()
    assert (m.index[pos] < PERIODS["HOLDOUT"][0]).all()
    close, atr = m["close"].to_numpy()[pos], m["atr_d"].to_numpy()[pos]
    side = o["side"].to_numpy()
    c = pd.DataFrame({"event_id": np.arange(len(o)), "pos": pos, "side": side, "entry_kind": "market",
                      "sl": close - side * 0.15 * atr, "tp": close + side * 0.15 * atr, "max_bars": 60,
                      "atr_ref": atr, "p_win": o["p_win"].to_numpy(), "grade": "B", "selected": True, "setup": "proxy"})
    days = pd.DatetimeIndex(m.index[m.index >= PERIODS["VAL"][0]].normalize().unique())
    manage = Manage(flat_minute=23 * 60 + 45)
    out = []
    for name, risk in (("SPEC9 defaults", RiskSettings()),
                       ("SPEC9 without the DD halt", RiskSettings(max_drawdown=1e9)),
                       ("no caps", RiskSettings(max_positions=999, max_open_risk=1e9, max_daily_loss=1e9,
                                                max_drawdown=1e9, scale_in_rule="none", hedge_policy="allow"))):
        t0 = time.time()
        res = simulate_portfolio(arr, c, manage, costs, risk)
        tr = res["trades"]
        st = rp.trade_stats(tr)
        out.append(f"--- {name}: {len(c)} selected candidates -> {len(tr)} trades in {time.time() - t0:.1f}s; "
                   f"final balance {res['final_balance']:,.0f}; halted {res['halted']}")
        out.append("blocked: " + str(res["blocked"]["reason"].value_counts().to_dict()))
        out.append(f"win% {st['win%']:.1f}  exp_r {st['exp_r']:.3f}  pf {st['pf']:.2f}  max_dd_r {st['max_dd_r']:.1f}")
        out.append("trades/day: " + str({k: round(v, 2) for k, v in rp.daily_stats(tr, days).items()
                                         if k in ("trades/day", "zero_trade_days%", "tpd_p90", "tpd_max")}))
    txt = "\n".join(out)
    (HERE / "smoke_portfolio_val.txt").write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
