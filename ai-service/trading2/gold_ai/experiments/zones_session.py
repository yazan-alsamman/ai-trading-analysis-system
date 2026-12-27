"""Session check on the best zones v2 setup (model W6 pred > 0.1 + H1 trend, base exits).
Shows each session in each period, then the setup with one session removed.
Run: python -m gold_ai.experiments.zones_session -> gold_ai/reports/zones_v2_session.txt
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import REPORTS
from .zones_build import DATASETS
from .zones_detail import stats
from .zones_model import take

SESS = [-1, 2, 7, 11, 16, 24]
NAMES = ["Asia 00-03", "London 03-08", "NY am 08-12", "NY pm 12-17", "Evening 17-24"]
PERIODS = {"2018-2023": ("2018-01", "2023-12"), "2024-2025H1": ("2024-01", "2025-06"),
           "2025H2-2026/11": ("2025-07", "2026-11"), "last12m": ("2025-11", "2026-11")}


def main() -> None:
    tr = pd.read_parquet(DATASETS / "zones_v2" / "manage.parquet")
    tr["session"] = pd.cut(pd.to_datetime(tr.t_dec).dt.tz_convert("America/New_York").dt.hour, SESS, labels=NAMES)
    base = ((tr.pred_w6 > 0.1) & (tr.side * tr.slope_h1 > 0)).to_numpy()
    allday = pd.DatetimeIndex(sorted(tr["tday"].unique()))
    lines = []
    k_all = tr[take(tr, base)]
    rows = []
    for pn, (a, z) in PERIODS.items():
        k = k_all[(k_all.month >= pd.Period(a)) & (k_all.month <= pd.Period(z))]
        g = k.groupby("session", observed=True)["r"].agg(n="size", R_trade="mean", total="sum")
        g["period"] = pn
        rows.append(g.reset_index())
    S = pd.concat(rows).pivot(index="session", columns="period", values=["R_trade", "n"])
    lines.append("Each session (setup: W6 thr0.1 + H1 trend, base)\n" + S.round(3).to_string() + "\n")
    no_model = tr[take(tr, (tr.side * tr.slope_h1 > 0).to_numpy())]
    g = no_model.groupby([no_model.month.dt.year, "session"], observed=True)["r"].mean().unstack()
    lines.append("No model + H1 trend, R/trade by year and session\n" + g.round(3).to_string() + "\n")
    res = []
    for drop in [None] + NAMES:
        pick = base & (tr.session != drop).to_numpy() if drop else base
        kk = tr[take(tr, pick)]
        for pn, (a, z) in PERIODS.items():
            k = kk[(kk.month >= pd.Period(a)) & (kk.month <= pd.Period(z))]
            days = allday[(allday >= pd.Period(a).start_time) & (allday <= pd.Period(z).end_time)]
            st = stats(k, days)
            d = k.groupby("tday")["r"].sum().reindex(days, fill_value=0.0)
            st["sharpe"] = d.mean() / d.std() * np.sqrt(252)
            res.append({"removed": drop or "(none)", "period": pn, **st})
    R = pd.DataFrame(res)
    cols = ["removed", "period", "trades", "R_trade", "total_R", "sharpe", "pos_days", "R_without_top10", "max_dd"]
    lines.append(R[cols].round(3).to_string())
    txt = "\n".join(lines)
    (REPORTS / "zones_v2_session.txt").write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
