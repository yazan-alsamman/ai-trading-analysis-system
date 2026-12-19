"""TRIAD P4 part 1 (docs/TRIAD_P4.md): DIRML proxy book vs TRIAD 2026 daily P&L. Descriptive. Writes reports/triad_p4.md."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts"); sys.path.insert(0, "src")
src = open("scripts/account_backtest_2026.py", encoding="utf-8").read().split("def run(")[0]
exec(src)                                              # T, START, END
from tsr import config  # noqa: E402

LAB = str(config.ROOT.parent / "lab" / "results" / "dirml_final_2026_preds.parquet")  # ai-service/lab
RNG = np.random.default_rng(20261130)


def tday(ts_utc):
    return (pd.DatetimeIndex(ts_utc).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=6)).normalize()


# TRIAD daily (LEVELS-R units, 4:2:1)
W = {"v1.2": 1.0, "INTRA-5": 0.5, "INTRA-F": 0.25}
T["u"] = T.r * T.w * T.book.map(W); T["td"] = tday(T.t_in)
tri = T.groupby("td").u.sum()
days = pd.DatetimeIndex(sorted(set(tri.index)))

# DIRML proxy
P = pd.read_parquet(LAB)
P = P[np.isfinite(P.y2) & np.isfinite(P.pred_f1)]
P["t"] = pd.to_datetime(P.t0, utc=True)
P = P[(P.t >= START) & (P.t < END)]
sel = P[P.pred_f1.abs() > 3 * P.cost_r].copy()
sel["side"] = np.sign(sel.pred_f1)
sel["R"] = (sel.side * sel.y2 - sel.cost_r) / 6.0
sel["td"] = tday(sel.t)
rows, md = [], ["# TRIAD P4 part 1 — DIRML proxy vs TRIAD (2026, descriptive)\n",
                "Pre-registration: docs/TRIAD_P4.md. 2026 DIRML forecasts were read once by the lab before; this is probation evidence, "
                "not a clean test. TRIAD daily in LEVELS-R units (4:2:1).\n"]
top20 = tri.sort_values(ascending=False).head(20).index
for nm, g in (("ALL", sel), ("GOLD", sel[sel.market == "XAUUSD"]), ("INDICES", sel[sel.market != "XAUUSD"])):
    d = g.groupby("td").R.sum()
    allD = d.index.union(days)
    d_ = d.reindex(allD, fill_value=0.0); t_ = tri.reindex(allD, fill_value=0.0)
    # placebo
    gross = (g.y2 / 6.0).to_numpy(); cost = (g.cost_r / 6.0).to_numpy()
    plc = np.array([(RNG.choice([-1.0, 1.0], len(g)) * gross - cost).sum() for _ in range(200)])
    # combined at 1/4 of TRIAD vol
    k = 0.25 * t_.std() / d_.std() if d_.std() > 0 else 0
    def rdd(s):  # noqa: E306
        eq = s.cumsum(); dd = (eq - eq.cummax()).min(); return eq.iloc[-1] / abs(dd) if dd < 0 else np.nan
    non = ~allD.isin(top20); lose = t_ < 0
    r = {"set": nm, "trades": len(g), "/day": len(g) / len(allD), "R/trade": g.R.mean(), "t": g.R.mean() / g.R.std() * np.sqrt(len(g)),
         "total R": g.R.sum(), "placebo q95": np.quantile(plc, 0.95), "daily corr TRIAD": d_.corr(t_),
         "R on TRIAD top-20 days": d_[~non].sum(), "R on other days": d_[non].sum(), "R on TRIAD losing days": d_[lose].sum(),
         "TRIAD ret/DD": rdd(t_), "combined ret/DD": rdd(t_ + k * d_), "weight k": k}
    r["CANDIDATE"] = bool(r["total R"] > r["placebo q95"] and r["daily corr TRIAD"] <= 0.10 and r["R on other days"] > 0
                          and r["combined ret/DD"] > r["TRIAD ret/DD"])
    rows.append(r)
R = pd.DataFrame(rows)
mk = sel.groupby("market").R.agg(["size", "mean", "sum"]).round(3)
md += [R.round(3).to_markdown(index=False), "\n### By market\n", mk.to_markdown()]
(config.REPORTS / "triad_p4.md").write_text("\n".join(md), encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print("\n".join(md))

# robustness (added after the first run, labelled): day-clustered t and cost x2
rob = []
for nm, g in (("ALL", sel), ("GOLD", sel[sel.market == "XAUUSD"]), ("INDICES", sel[sel.market != "XAUUSD"])):
    d = g.groupby("td").R.sum(); d2 = (g.R - g.cost_r / 6.0).groupby(g.td).sum()
    rob.append({"set": nm, "days": len(d), "day-clustered t": d.mean() / d.std() * np.sqrt(len(d)),
                "R/trade cost x2": (g.R - g.cost_r / 6.0).mean(), "total R cost x2": (g.R - g.cost_r / 6.0).sum(),
                "day t cost x2": d2.mean() / d2.std() * np.sqrt(len(d2)), "positive months": f"{(g.groupby(g.t.dt.month).R.sum() > 0).sum()}/{g.t.dt.month.nunique()}"})
md += ["\n### Robustness (added after the first run)\n", pd.DataFrame(rob).round(3).to_markdown(index=False)]
(config.REPORTS / "triad_p4.md").write_text("\n".join(md), encoding="utf-8")
print(pd.DataFrame(rob).round(3).to_string())
