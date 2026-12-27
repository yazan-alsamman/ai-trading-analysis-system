"""Compact pivot tables (rows m = SL in ATR units, cols q = TP/SL) from the grid files.
Output: out/grid_report.txt"""
import numpy as np
import pandas as pd

from analyze_grid import summarize
from common import OUT

pd.set_option("display.width", 250)
lines = []


def pivot(o, col, h, fmt="{:.3f}"):
    p = o.xs(h, level="h")[col].unstack("q")
    return p.map(lambda x: fmt.format(x))


def block(title, g, cols=("win", "exp", "need_p", "lift", "p_to", "bars_res", "amb"), hs=(60, 120, 240)):
    o = summarize(g)
    lines.append(f"\n##### {title}  (n per cell ~ {int(o.n.median()):,})")
    for h in hs:
        for col in cols:
            lines.append(f"\n-- {col}, h={h}\n" + pivot(o, col, h).to_string())
    return o


def main():
    rec = pd.read_parquet(OUT / "grid_recorded_atr_m15_14.parquet")
    pro = pd.read_parquet(OUT / "grid_profile_atr_m15_14.parquet")
    zer = pd.read_parquet(OUT / "grid_zero_atr_m15_14.parquet")
    block("ZERO cost (gross), DEV 2016-2023, all candidates", zer, cols=("win", "p_tp", "p_to", "exp", "bars_res", "amb"))
    block("RECORDED cost, DEV 2016-2023, all candidates", rec, cols=("win", "exp", "need_p", "lift"), hs=(120,))
    block("PROFILE (today's) cost, DEV 2016-2023, all candidates", pro, cols=("win", "exp", "need_p", "need_pf", "lift", "ratio"), hs=(120,))
    block("PROFILE cost, DEV, only SL >= 8% cost floor", pro[pro.floor_ok == 1], cols=("n", "win", "exp", "need_p", "lift", "ratio"), hs=(60, 120, 240))
    block("PROFILE cost, DEV 2020-2023, only SL >= 8% cost floor", pro[(pro.floor_ok == 1) & (pro.year >= 2020)],
          cols=("n", "win", "exp", "be_p", "need_p", "lift"), hs=(120,))
    # by-year stability of the gross base rate for the main candidates
    for m, q in ((1.0, 1.0), (1.5, 1.0), (1.0, 0.75), (1.5, 0.75), (2.0, 0.75)):
        gz = zer[(zer.m == m) & (zer.q == q) & (zer.h == 120)]
        gp = pro[(pro.m == m) & (pro.q == q) & (pro.h == 120)]
        y = pd.DataFrame({"gross_win": gz.groupby("year").n_win.sum() / gz.groupby("year").n.sum(),
                          "gross_to": gz.groupby("year").n_to.sum() / gz.groupby("year").n.sum(),
                          "profile_win": gp.groupby("year").n_win.sum() / gp.groupby("year").n.sum(),
                          "profile_exp": gp.groupby("year").sum_r.sum() / gp.groupby("year").n.sum(),
                          "floor_ok_share": gp[gp.floor_ok == 1].groupby("year").n.sum() / gp.groupby("year").n.sum()})
        lines.append(f"\n-- by year, m={m} q={q} h=120\n" + y.round(3).to_string())
        hh = pd.DataFrame({"gross_win": gz.groupby("hour").n_win.sum() / gz.groupby("hour").n.sum(),
                           "gross_to": gz.groupby("hour").n_to.sum() / gz.groupby("hour").n.sum(),
                           "profile_exp": gp.groupby("hour").sum_r.sum() / gp.groupby("hour").n.sum()})
        lines.append(f"\n-- by hour, m={m} q={q} h=120\n" + hh.round(3).to_string())
    txt = "\n".join(lines)
    (OUT / "grid_report.txt").write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
