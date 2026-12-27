"""Descriptive check (not a trial): is trial 10's within-cell selection a separate skill, or a second-order trend bet?
Selection strength inside cells (side x session) by side and period, 2019-2026H1, from the frozen out-of-sample predictions
(p12) in t10_rows.parquet. Cell = side x NY session. Excess = R of top-decile predictions minus the cell's mean R, measured
inside each (cell, year) so that the cell / year level is removed. CONTROL = the model on random minutes (reference)."""
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
pd.set_option("display.width", 250)
R = pd.read_parquet("research/trials/out/t10_rows.parquet",
                    columns=["i", "family", "side", "with_trigger", "r", "p12", "cost_r", "entry_time", "day"])
R = R[np.isfinite(R.p12) & (R.day >= "2019-01-01") & (R.day < "2026-07-01")].copy()
h = pd.DatetimeIndex(R.entry_time).tz_convert("America/New_York").hour
R["sess"] = np.select([(h >= 18) | (h < 3), h < 8], ["Asia", "London"], "NY")
R["y"] = R.day.dt.year
R["per"] = np.where(R.y <= 2023, "A 2019-23", "B 2024-26")
R["ctrl"] = R.family == "CONTROL"
# minute level as the book sees it: score of (minute, side) = max over real families
M = R[~R.ctrl].groupby(["i", "side"]).agg(p=("p12", "max"), r=("r", "first"), sess=("sess", "first"), y=("y", "first"),
                                          per=("per", "first"), cost=("cost_r", "first")).reset_index()
C = R[R.ctrl].rename(columns={"p12": "p", "cost_r": "cost"})


def excess(d, top=0.9):
    """top-decile R minus cell mean, ranks taken inside (side, sess, y)."""
    d = d.copy(); d["q"] = d.groupby(["side", "sess", "y"]).p.rank(pct=True)
    d["cm"] = d.groupby(["side", "sess", "y"]).r.transform("mean")
    t = d[d.q >= top]
    return pd.Series({"n": len(d), "cell mean R": d.r.mean(), "top10% R": t.r.mean(), "excess top10%": (t.r - t.cm).mean(),
                      "excess top2%": (d[d.q >= 0.98].r - d[d.q >= 0.98].cm).mean(),
                      "excess bottom10%": (d[d.q <= 0.1].r - d[d.q <= 0.1].cm).mean(),
                      "rank corr (in cell)": np.nanmean([spearmanr(g.p, g.r).correlation for _, g in d.groupby(["side", "sess", "y"]) if len(g) > 200]),
                      "median cost_r": d.cost.median()})


out = {}
for (per, sd), g in M.groupby(["per", "side"]):
    out[("REAL", per, "long" if sd > 0 else "short")] = excess(g)
for (per, sd), g in C.groupby(["per", "side"]):
    out[("CONTROL", per, "long" if sd > 0 else "short")] = excess(g)
print("=== within-cell selection by side and period (minute level)")
print(pd.DataFrame(out).round(3).to_string())

print("\n=== excess top10% by year and side (REAL | CONTROL), and the cell mean R that year")
rows = []
for y, g in M.groupby("y"):
    for sd in (1, -1):
        a = excess(g[g.side == sd]); c = excess(C[(C.y == y) & (C.side == sd)])
        rows.append({"y": y, "side": "long" if sd > 0 else "short", "cell mean R": a["cell mean R"], "REAL excess": a["excess top10%"],
                     "REAL rank corr": a["rank corr (in cell)"], "CONTROL excess": c["excess top10%"]})
print(pd.DataFrame(rows).set_index(["y", "side"]).round(3).unstack().to_string())

print("\n=== by session x side x period: excess top10% (REAL)")
rows = []
for (per, sd, s), g in M.groupby(["per", "side", "sess"]):
    a = excess(g); rows.append({"per": per, "side": "long" if sd > 0 else "short", "sess": s, "cell mean": a["cell mean R"],
                                "top10% R": a["top10% R"], "excess": a["excess top10%"]})
print(pd.DataFrame(rows).set_index(["per", "sess", "side"]).round(3).unstack().to_string())

print("\n=== is the short-side excess just 'pick the shorts that go WITH the day trend'? excess by family x side x period")
F = R[~R.ctrl].rename(columns={"p12": "p", "cost_r": "cost"})
rows = []
for (f, per, sd), g in F.groupby(["family", "per", "side"]):
    a = excess(g); rows.append({"family": f, "per": per, "side": "long" if sd > 0 else "short", "excess": a["excess top10%"]})
print(pd.DataFrame(rows).set_index(["family", "per", "side"]).excess.unstack([1, 2]).round(3).to_string())
