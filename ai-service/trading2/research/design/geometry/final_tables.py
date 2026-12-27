"""Final tables for DESIGN.md: the recommended unit VU = sqrt(ATR(M5,14) x S_H1,20), profile (today's) cost,
DEV, candidates passing the 8% cost floor. Also: what win rate / expectancy a filter delivers if it shifts
the log-odds of winning by D on the trades it selects (payoff sizes held at the population values).
Output: out/final_tables.txt"""
import numpy as np
import pandas as pd
from analyze_grid import summarize
from common import OUT

v = pd.read_parquet(OUT / "grid_profile_vu.parquet")
lines = []
f = v[v.floor_ok == 1]
o = summarize(f)
sel = o.loc[(1.0, slice(None), slice(None))] if False else o.xs(1.0, level="m")
lines.append("== VU, m=1.0 (SL = 1 VU), floor-ok, profile cost\n" +
             sel[["n", "win", "p_tp", "p_sl", "p_to", "to_win", "exp", "aw", "al", "be_p", "need_p", "need_pf", "lift", "bars_res"]].round(3).to_string())
sel = o.xs(1.5, level="m")
lines.append("\n== VU, m=1.5, floor-ok, profile cost\n" +
             sel[["n", "win", "p_to", "exp", "need_p", "lift", "bars_res"]].round(3).to_string())
# logit-shift model
rows = []
for q in (0.5, 0.75, 1.0, 1.5, 2.0):
    r = o.loc[(1.0, q, 120)]
    lo = np.log(r.win / (1 - r.win))
    for D in (0.0, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8):
        p = 1 / (1 + np.exp(-(lo + D)))
        exp = p * r.aw + (1 - p) * r.al
        pf = p * r.aw / ((1 - p) * -r.al)
        rows.append({"q": q, "D_logit": D, "win": p, "exp": exp, "pf": pf})
t = pd.DataFrame(rows)
lines.append("\n== filter as a log-odds shift D on selected trades (SL = 1 VU, h = 120, floor-ok, today's cost)\n" +
             t.pivot(index="D_logit", columns="q", values="win").round(3).to_string() + "\n-- exp (R)\n" +
             t.pivot(index="D_logit", columns="q", values="exp").round(3).to_string() + "\n-- PF\n" +
             t.pivot(index="D_logit", columns="q", values="pf").round(2).to_string())
need = []
for q in (0.5, 0.75, 1.0, 1.5, 2.0):
    r = o.loc[(1.0, q, 120)]
    p = max(r.need_p, r.need_pf)
    need.append({"q": q, "base_win": r.win, "need_win": p,
                 "D_needed": np.log(p / (1 - p)) - np.log(r.win / (1 - r.win))})
lines.append("\n== log-odds lift needed for exp>=+0.10R and PF>=1.3\n" + pd.DataFrame(need).round(3).to_string(index=False))
# by year / hour for the recommended geometry
for q in (0.75, 1.0):
    g = f[(f.m == 1.0) & (f.q == q) & (f.h == 120)]
    y = summarize(g, keys=("year",))[["n", "win", "p_to", "exp", "bars_res"]]
    y["floor_ok_share"] = g.groupby("year").n.sum() / v[(v.m == 1.0) & (v.q == q) & (v.h == 120)].groupby("year").n.sum()
    lines.append(f"\n== by year, SL 1 VU, q={q}, h=120, floor-ok\n" + y.round(3).to_string())
    hh = summarize(g, keys=("hour",))[["n", "win", "p_to", "exp", "bars_res"]]
    lines.append(f"\n== by hour, SL 1 VU, q={q}, h=120, floor-ok\n" + hh.round(3).to_string())
txt = "\n".join(lines)
(OUT / "final_tables.txt").write_text(txt)
print(txt)
