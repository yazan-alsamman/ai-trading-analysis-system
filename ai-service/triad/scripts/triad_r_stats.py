"""TRIAD average R per trade, measured honestly: trades cluster in days and months, so the uncertainty is computed by
resampling whole DAYS / WEEKS / MONTHS (block bootstrap), not single trades. Book = the TRIAD 2026 book
(reports/account_backtest_2026.md). Writes reports/triad_r_stats.md.
usage: python scripts/triad_r_stats.py"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts"); sys.path.insert(0, "src")
src = open("scripts/account_backtest_2026.py", encoding="utf-8").read().split("def run(")[0]
exec(src)                                                     # T: book, r, w, t_in ...
from tsr import config  # noqa: E402

RNG = np.random.default_rng(7)
NB = 4000
NAME = {"v1.2": "LEVELS", "INTRA-5": "TREND", "INTRA-F": "SWARM"}
WT = {"v1.2": 1.0, "INTRA-5": 0.5, "INTRA-F": 0.25}            # TRIAD 4:2:1 in LEVELS-R units
T["R"] = T.r * T.w
T["td"] = (pd.DatetimeIndex(T.t_in).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=6)).normalize()
T["wk"] = T.td - pd.to_timedelta(T.td.dt.day_of_week, unit="D")
T["mo"] = T.td.dt.to_period("M")


def block_ci(R, key):
    """mean R per trade with blocks = days/weeks/months resampled with replacement."""
    g = pd.DataFrame({"R": R.to_numpy(), "k": key.to_numpy()}).groupby("k").R.agg(["sum", "size"])
    s, n = g["sum"].to_numpy(), g["size"].to_numpy()
    j = RNG.integers(0, len(g), (NB, len(g)))
    m = s[j].sum(1) / n[j].sum(1)
    return np.quantile(m, 0.05), np.quantile(m, 0.95), float((m <= 0).mean())


rows, months = [], []
sets = [(NAME[b], T[T.book == b], "R") for b in ("v1.2", "INTRA-5", "INTRA-F")]
T["U"] = T.R * T.book.map(WT)
sets.append(("TRIAD (4:2:1)", T, "U"))
for nm, g, col in sets:
    R = g[col]
    day = g.groupby("td")[col].sum(); mon = g.groupby("mo")[col].agg(["sum", "size"])
    top10 = day.sort_values(ascending=False).head(10).index
    naive_se = R.std() / np.sqrt(len(R))
    r = {"brain": nm, "trades": len(g), "trading days": len(day), "trades/day": len(g) / len(day),
         "mean R/trade": R.mean(), "median R/trade": R.median(),
         "naive 90% CI": f"{R.mean() - 1.645 * naive_se:+.3f} … {R.mean() + 1.645 * naive_se:+.3f}"}
    for lab, key in (("day", g.td), ("week", g.wk), ("month", g.mo.astype(str))):
        lo, hi, p0 = block_ci(R, key)
        r[f"{lab}-block 90% CI"] = f"{lo:+.3f} … {hi:+.3f}"; r[f"P(≤0) {lab}"] = p0
    r |= {"positive days %": 100 * (day > 0).mean(), "median day R": day.median(),
          "best-10-days share %": 100 * day.loc[top10].sum() / day.sum(),
          "mean R/trade without best 10 days": g[~g.td.isin(top10)][col].mean(),
          "positive months": f"{int((mon['sum'] > 0).sum())}/{len(mon)}", "worst month R": mon["sum"].min(),
          "month R/trade sd": (mon["sum"] / mon["size"]).std()}
    rows.append(r)
    mm = (mon["sum"] / mon["size"]).rename(nm)
    months.append(mm)
S = pd.DataFrame(rows).set_index("brain").T
M = pd.concat(months, axis=1); M.index = M.index.astype(str)
md = ["# TRIAD — average R per trade with day / week / month variability (2026 book)\n",
      "R per trade = net R × weight (LEVELS top-2 % = 2). TRIAD row = the 4:2:1 book in LEVELS-R units. Block CIs resample whole "
      f"days / weeks / months ({NB} draws), so clustered trades are not counted as independent evidence.\n",
      S.to_markdown(), "\n## R per trade by month\n", M.round(3).to_markdown()]
(config.REPORTS / "triad_r_stats.md").write_text("\n".join(md), encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print("\n".join(md))
