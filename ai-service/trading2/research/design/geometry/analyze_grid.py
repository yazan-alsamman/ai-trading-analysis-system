"""Summaries of the grid files written by study_grid.py.

For each geometry (m, q, h):
  win      = share of trades with net R > 0 (the user's metric)
  p_tp, p_sl, p_to = share closed at TP / SL / time barrier
  exp      = mean net R;  aw / al = mean R of winners / losers
  be_p     = break-even win rate  = -al / (aw - al)
  need_p   = win rate needed for exp = +0.10R  = (0.10 - al) / (aw - al)
  need_pf  = win rate needed for PF = 1.3     = 1.3|al| / (aw + 1.3|al|)
  lift     = max(need_p, need_pf) - win   (precision gain the filter must deliver, in points)
  ratio    = max(need_p, need_pf) / win
  bars_res = mean minutes to resolution of TP/SL exits;  amb = share closed by a same-bar SL/TP tie
(aw, al held at the population values: a filter that changes which trades win but not the payoff sizes.)
Usage: python analyze_grid.py <file stem> [floor_only 0|1] [years e.g. 2020-2023]
"""
import sys

import numpy as np
import pandas as pd

from common import OUT


def summarize(g: pd.DataFrame, keys=("m", "q", "h")) -> pd.DataFrame:
    s = g.groupby(list(keys))[["n", "n_win", "n_tp", "n_sl", "n_to", "n_to_win", "sum_r", "sum_r_win",
                               "sum_bars_res", "n_amb", "sum_r_to"]].sum()
    o = pd.DataFrame(index=s.index)
    o["n"] = s.n
    o["win"] = s.n_win / s.n
    o["p_tp"] = s.n_tp / s.n
    o["p_sl"] = s.n_sl / s.n
    o["p_to"] = s.n_to / s.n
    o["to_win"] = s.n_to_win / s.n_to.replace(0, np.nan)
    o["exp"] = s.sum_r / s.n
    aw = s.sum_r_win / s.n_win
    al = (s.sum_r - s.sum_r_win) / (s.n - s.n_win)
    o["aw"], o["al"] = aw, al
    o["be_p"] = -al / (aw - al)
    o["need_p"] = (0.10 - al) / (aw - al)
    o["need_pf"] = 1.3 * -al / (aw + 1.3 * -al)
    need = np.maximum(o.need_p, o.need_pf)
    o["lift"] = need - o.win
    o["ratio"] = need / o.win
    o["bars_res"] = s.sum_bars_res / (s.n - s.n_to)
    o["amb"] = s.n_amb / s.n
    o["amb_of_sl"] = s.n_amb / s.n_sl
    return o


def main(stem, floor_only="0", years=None):
    g = pd.read_parquet(OUT / f"{stem}.parquet")
    if floor_only == "1":
        g = g[g.floor_ok == 1]
    if years:
        a, b = map(int, years.split("-"))
        g = g[(g.year >= a) & (g.year <= b)]
    o = summarize(g)
    pd.set_option("display.width", 250)
    print(o.round(3).to_string())
    return o


if __name__ == "__main__":
    main(*sys.argv[1:])
