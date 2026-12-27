"""DIRML proxy on TRIAD's no-trade days (2026, descriptive; user 2026-12-01: focus on quiet days). Reuses triad_p4.py's books.
Writes reports/dirml_quiet_days.md. Research only."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts"); sys.path.insert(0, "src")
exec(open("scripts/account_backtest_2026.py", encoding="utf-8").read().split("def run(")[0])   # T, START, END
from tsr import config  # noqa: E402

LAB = r"C:/Users/LENOVO/Desktop/ai-trading-analysis-system/ai-service/lab/results/dirml_final_2026_preds.parquet"


def tday(ts):
    return (pd.DatetimeIndex(ts).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=6)).normalize()


T["td"] = tday(T.t_in)
W = {"v1.2": 1.0, "INTRA-5": 0.5, "INTRA-F": 0.25}; T["u"] = T.r * T.w * T.book.map(W)
P = pd.read_parquet(LAB); P = P[np.isfinite(P.y2) & np.isfinite(P.pred_f1)]
P["t"] = pd.to_datetime(P.t0, utc=True); P = P[(P.t >= START) & (P.t < END)]
S = P[P.pred_f1.abs() > 3 * P.cost_r].copy()
S["R"] = (np.sign(S.pred_f1) * S.y2 - S.cost_r) / 6.0; S["td"] = tday(S.t)
days = pd.DatetimeIndex(sorted(set(S.td) | set(T.td)))
days = days[days.dayofweek < 5]
cnt = T.groupby(["td", "book"]).size().unstack(fill_value=0).reindex(days, fill_value=0)
tri = T.groupby("td").u.sum().reindex(days, fill_value=0.0)
masks = {"TREND 0 trades": cnt["INTRA-5"] == 0, "SWARM 0 trades": cnt["INTRA-F"] == 0,
         "TREND+SWARM both 0": (cnt["INTRA-5"] == 0) & (cnt["INTRA-F"] == 0),
         "TRIAD all 0": cnt.sum(axis=1) == 0, "TRIAD losing day": tri < 0, "all other days (TREND traded)": cnt["INTRA-5"] > 0}
rows = []
for nm, g in (("ALL", S), ("GOLD", S[S.market == "XAUUSD"]), ("INDICES", S[S.market != "XAUUSD"])):
    d = g.groupby("td").R.sum().reindex(days, fill_value=0.0); n = g.groupby("td").size().reindex(days, fill_value=0)
    for mk, m in masks.items():
        x = d[m.to_numpy()]
        rows.append({"set": nm, "days": mk, "n days": int(m.sum()), "trades": int(n[m.to_numpy()].sum()),
                     "R/trade": x.sum() / max(n[m.to_numpy()].sum(), 1), "total R": x.sum(), "R/day": x.mean(),
                     "day t": x.mean() / x.std() * np.sqrt(len(x)) if x.std() > 0 else np.nan,
                     "positive days": (x > 0).mean()})
R = pd.DataFrame(rows)
out = ["# DIRML proxy on TRIAD's no-trade days (2026, descriptive)", "",
       "Same DIRML proxy book as reports/triad_p4.md (|pred| > 3 × cost, 1-hour trades, R = /6). 2026 was read by the lab once before → "
       "not a clean test. Days = trading days (18:00 NY start), Mon–Fri.", "", R.round(3).to_markdown(index=False), ""]
(config.REPORTS / "dirml_quiet_days.md").write_text("\n".join(out), encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8", errors="replace"); print("\n".join(out))
