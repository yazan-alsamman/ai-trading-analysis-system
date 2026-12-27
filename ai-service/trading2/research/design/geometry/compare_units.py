"""Compare ATR(M15,14) and VU = sqrt(ATR(M5,14) x S_H1,20) as the stop unit, profile cost, h=120, q=1:
per-hour and per-year time-out share and win rate. Output: out/compare_units.txt"""
import pandas as pd
from common import OUT
from analyze_grid import summarize

a = pd.read_parquet(OUT / "grid_profile_atr_m15_14.parquet")
v = pd.read_parquet(OUT / "grid_profile_vu.parquet")
lines = []
for (ma, mv) in ((1.0, 1.0), (1.5, 1.5)):
    for q in (0.75, 1.0):
        ga = a[(a.m == ma) & (a.q == q) & (a.h == 120)]
        gv = v[(v.m == mv) & (v.q == q) & (v.h == 120)]
        for key in ("hour", "year"):
            sa, sv = summarize(ga, keys=(key,)), summarize(gv, keys=(key,))
            t = pd.DataFrame({"atr_p_to": sa.p_to, "vu_p_to": sv.p_to, "atr_win": sa.win, "vu_win": sv.win,
                              "atr_exp": sa.exp, "vu_exp": sv.exp, "atr_bars": sa.bars_res, "vu_bars": sv.bars_res})
            sd = t.std()
            lines.append(f"\n-- m={ma} q={q} by {key}\n{t.round(3).to_string()}\nstd across {key}s:\n{sd.round(4).to_string()}")
        fa, fv = summarize(ga[ga.floor_ok == 1]), summarize(gv[gv.floor_ok == 1])
        lines.append(f"\nfloor_ok: atr n={int(fa.n.iloc[0])} win={fa.win.iloc[0]:.3f} exp={fa.exp.iloc[0]:.3f} need={fa.need_p.iloc[0]:.3f}"
                     f" | vu n={int(fv.n.iloc[0])} win={fv.win.iloc[0]:.3f} exp={fv.exp.iloc[0]:.3f} need={fv.need_p.iloc[0]:.3f}")
txt = "\n".join(lines)
(OUT / "compare_units.txt").write_text(txt)
print(txt)
