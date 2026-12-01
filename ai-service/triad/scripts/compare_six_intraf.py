"""Compare the user's six demo strategies (old project, FxPro) with INTRA-F-6 FIX + arm F, 2025-04 → 2026-11-05.
Daily P&L in % of the account with the real sizes: six BASE (0.5 / 0.25) and ERC (2026-11-26 demo), INTRA-F 0.0625% (Phase F).
Writes reports/compare_six_intraf.md."""
import numpy as np
import pandas as pd

from tsr import config

P = config.DATA / "processed"
SIX = pd.read_parquet(P / "six_fxpro_trades.parquet")
SIX["d"] = SIX.entry_time.dt.tz_convert("America/New_York").dt.date
W = {"BASE": {"LVL4H": .5, "PIVOT": .5, "PIVW": .25, "ASIA": .25, "PWHL": .25, "ROUND": .25},
     "ERC": {"LVL4H": .25, "PIVOT": .155, "PIVW": .284, "ASIA": .233, "PWHL": .627, "ROUND": .392}}
A25 = pd.read_parquet(P / "intra_fx_armf_books.parquet"); A26 = pd.read_parquet(P / "intra_fx_step3_books.parquet")
AF = pd.concat([A25[A25.book.str.startswith("ARM F")], A26[A26.book.str.startswith("ARM F")]])
V12 = pd.read_parquet(P / "v12_daily_R.parquet")["v12_R"]
rows = pd.read_parquet(P / "intra_f_e2m_rows.parquet", columns=["entry_time"])
END = pd.Timestamp("2026-11-05").date()
DATES = sorted(d for d in set(rows.entry_time.dt.tz_convert("America/New_York").dt.date) | set(SIX.d)
               if pd.Timestamp("2025-04-01").date() <= d <= END)
WIN = {"2025-04→12": (pd.Timestamp("2025-04-01").date(), pd.Timestamp("2025-12-31").date()),
       "2026-01→11-05": (pd.Timestamp("2026-01-01").date(), END), "all 19 months": (pd.Timestamp("2025-04-01").date(), END)}


def six_pct(w):
    return (SIX.net_slip * SIX.strategy.map(w)).groupby(SIX.d).sum().reindex(DATES, fill_value=0.0)


books = {"SIX (BASE sizes, 2.0% if all six)": six_pct(W["BASE"]), "SIX (ERC demo sizes)": six_pct(W["ERC"]),
         "INTRA-F-6 FIX + arm F @0.0625%": 0.0625 * AF.groupby("d").r.sum().reindex(DATES, fill_value=0.0),
         "v1.2 @0.25%": 0.25 * V12.reindex(DATES, fill_value=0.0)}
books["INTRA-F @0.0625% + v1.2 @0.25% (Phase F)"] = books["INTRA-F-6 FIX + arm F @0.0625%"] + books["v1.2 @0.25%"]
books["SIX ERC + INTRA-F + v1.2"] = books["SIX (ERC demo sizes)"] + books["INTRA-F @0.0625% + v1.2 @0.25% (Phase F)"]
cnt = {"SIX (BASE sizes, 2.0% if all six)": SIX, "SIX (ERC demo sizes)": SIX, "INTRA-F-6 FIX + arm F @0.0625%": AF}
rt = {"SIX (BASE sizes, 2.0% if all six)": SIX.net_slip, "SIX (ERC demo sizes)": SIX.net_slip, "INTRA-F-6 FIX + arm F @0.0625%": AF.r}


def stats(x):
    eq = x.cumsum(); mdd = (eq - eq.cummax()).min()
    return {"return %": x.sum(), "Sharpe": x.mean() / x.std() * np.sqrt(252) if x.std() > 0 else np.nan, "max DD %": mdd,
            "ret/DD": x.sum() / abs(mdd) if mdd < 0 else np.nan, "worst day %": x.min(),
            "losing months": int((pd.Series(x.values, index=pd.to_datetime(x.index)).resample("ME").sum() < 0).sum())}


out = []
for wn, (a, b) in WIN.items():
    for nm, x in books.items():
        z = x[[(a <= d <= b) for d in x.index]]
        r = {"window": wn, "book": nm, **stats(z)}
        if nm in cnt:
            t = cnt[nm]; m = (t.d >= a) & (t.d <= b)
            r["trades/day"] = m.sum() / len(z); r["R/trade"] = rt[nm][m].mean()
        out.append(r)
T = pd.DataFrame(out)
D = pd.DataFrame({k: books[k] for k in ["SIX (ERC demo sizes)", "INTRA-F-6 FIX + arm F @0.0625%", "v1.2 @0.25%"]})
corr = D.corr().round(3)
by = SIX[SIX.d >= pd.Timestamp("2025-04-01").date()]
per = by.assign(y=pd.to_datetime(by.d).dt.year).groupby(["strategy", "y"]).net_slip.agg(["size", "mean", "sum"]).round(3).unstack("y")
hist = SIX.assign(y=pd.to_datetime(SIX.d).dt.year).groupby("y").net_slip.agg(["size", "mean", "sum"]).round(3)
md = ["# The user's six demo strategies vs INTRA-F-6 FIX + arm F (FxPro, 2025-04 → 2026-11-05)\n",
      "Daily P&L in % of the account at the real sizes (no compounding). Six: old project gold_live.five_trades with ROUND, net with "
      "the $0.10 stop slip, M8 management. INTRA-F: research books (arm F; 2026 = the one test). Both are backtests on FxPro bars.\n",
      T.round(3).to_markdown(index=False), "\n## Daily correlation (all 19 months)\n", corr.to_markdown(),
      "\n## The six, per strategy (net R with slip)\n", per.to_markdown(), "\n## The six by year since 2016 (all six, net R)\n", hist.to_markdown()]
(config.REPORTS / "compare_six_intraf.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
