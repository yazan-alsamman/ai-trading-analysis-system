"""Layer A — gold time-of-day windows (independent of v1.2).

Idea: gold has recurring intraday flow patterns (Asia drift, London fix, COMEX open, US afternoon).
Candidate trade: enter at a fixed New York clock time (every 30 min of the trading day) and exit H later,
in the direction of that window's historical drift.

Walk-forward selection, no peeking: for test year Y, window statistics come only from years < Y.
A window is traded in Y if its past drift is strong (|t| ≥ T_MIN) and large (|mean| ≥ M_MIN H1 ATRs).
Execution: market entry at the window's first bar, catastrophe stop 2×H1 ATR, exit at window end or
5 min before a USD high-impact release, whichever is first. Costs: FxPro Raw (v1.2 cost model).
"""
import itertools

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.features import next_news_utc
from tsr.levels import build_levels, htf_atr
from tsr.portfolio import run_portfolio

SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
HOLDS = [60, 120, 240]
cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])
atr = htf_atr(bars, "1h", 24).to_numpy()
o_, c_ = bars.open.to_numpy(), bars.close.to_numpy()
mins, day = lv["mins"].to_numpy(), lv["day"].to_numpy()

# lookup: (day, minute-of-session) → bar position
key = pd.Series(np.arange(len(bars)), index=pd.MultiIndex.from_arrays([day, mins]))
key = key[~key.index.duplicated()]
starts = np.flatnonzero((mins % 30 == 0) & (mins >= 30))
rows = []
for H in HOLDS:
    s = starts[mins[starts] + H <= 22 * 60 + 55]
    end = key.reindex(pd.MultiIndex.from_arrays([day[s], mins[s] + H - 1])).to_numpy()
    ok = ~np.isnan(end)
    s, end = s[ok], end[ok].astype(int)
    rows.append(pd.DataFrame({"j": s, "end": end, "H": H, "slot": mins[s], "day": day[s],
                              "ret_atr": (c_[end] - o_[s]) / atr[s]}))
W = pd.concat(rows, ignore_index=True).dropna(subset=["ret_atr"])
W["year"] = pd.DatetimeIndex(W.day).year


def select(train: pd.DataFrame, t_min: float, m_min: float) -> pd.DataFrame:
    g = train.groupby(["slot", "H"]).ret_atr.agg(["mean", "std", "count"])
    g["t"] = g["mean"] / g["std"] * np.sqrt(g["count"])
    sel = g[(g.t.abs() >= t_min) & (g["mean"].abs() >= m_min)].copy()
    sel["side"] = np.sign(sel["mean"]).astype(int)
    return sel.reset_index()


def run(t_min: float, m_min: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    orders, chosen = [], []
    for Y in range(2019, 2026):
        sel = select(W[W.year < Y], t_min, m_min)
        if sel.empty:
            continue
        chosen.append(sel.assign(test_year=Y))
        cur = W[(W.year == Y) | ((Y == 2025) & (W.year == 2026))].merge(sel[["slot", "H", "side"]], on=["slot", "H"])
        orders.append(cur)
    if not orders:
        return pd.DataFrame(), pd.DataFrame()
    w = pd.concat(orders, ignore_index=True)
    idx = bars.index
    o = pd.DataFrame({"ts": idx[w.j.to_numpy() - 1], "side": w.side.to_numpy(), "entry_type": "market",
                      "sl_dist": 2.0 * atr[w.j.to_numpy()], "tp_r": np.nan,
                      "force_exit_ts": idx[np.minimum(w.end.to_numpy() + 1, len(idx) - 1)],
                      "slot": w.slot.to_numpy(), "H": w.H.to_numpy()})
    nxt = next_news_utc(cal, pd.DatetimeIndex(o.ts) + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = pd.DatetimeIndex(o.force_exit_ts)
    o["force_exit_ts"] = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    t = simulate(bars, o, cost)
    t = t[t.filled].copy()
    t["period"] = np.where(t.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26")
    return t, pd.concat(chosen, ignore_index=True)


def book_stats(t: pd.DataFrame, max_pos: int = 3) -> dict:
    p = run_portfolio(t.assign(p_raw=0.0), bars, cost, max_pos, "any")
    out = {}
    for per, g in p.groupby("period"):
        eq = g.r.cumsum().to_numpy()
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        yrs = 4.0 if per.startswith("OOS") else 3.02
        out[per] = {"trades": len(g), "per_day": len(g) / (yrs * 260), "avg_r": g.r.mean(),
                    "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g)), "R_per_year": g.r.sum() / yrs,
                    "max_dd": dd, "win_rate": (g.r > 0).mean()}
    return out, p


res, keep = [], {}
for t_min, m_min in itertools.product([3.0, 4.0], [0.05, 0.10]):
    t, chosen = run(t_min, m_min)
    if t.empty:
        continue
    st, p = book_stats(t)
    keep[(t_min, m_min)] = (t, chosen, p)
    for per, s in st.items():
        res.append({"t_min": t_min, "mean_min_atr": m_min, "period": per, **s,
                    "independent_trades_avg_r": t[t.period == per].r.mean()})
res = pd.DataFrame(res).pivot_table(index=["t_min", "mean_min_atr"], columns="period",
                                    values=["trades", "per_day", "avg_r", "t", "R_per_year", "max_dd", "win_rate"])
res.columns = [f"{a} {b}" for a, b in res.columns]

# which windows were picked most often (for the most permissive config), shown in New York clock time
t_, chosen_, _ = keep[(3.0, 0.05)]
chosen_["start_NY"] = ((chosen_.slot + 18 * 60) % 1440).map(lambda m: f"{m // 60:02d}:{m % 60:02d}")
freq = chosen_.groupby(["start_NY", "H", "side"]).test_year.agg(["count", "min", "max"]).sort_values("count", ascending=False)
perf = t_.groupby([((t_.slot + 18 * 60) % 1440).map(lambda m: f"{m // 60:02d}:{m % 60:02d}"), "H", "period"]).r.agg(
    ["size", "mean"]).unstack("period")
md = ["# Layer A — gold time-of-day windows (walk-forward selection)\n",
      "## Book results (up to 3 positions)\n", res.round(3).to_markdown(),
      "\n## Windows picked by the walk-forward selection (t ≥ 3, |mean| ≥ 0.05 ATR)\n", freq.head(25).to_markdown(),
      "\n## Realised avg R per picked window\n", perf.round(3).to_markdown()]
(config.REPORTS / "layer_time_of_day.md").write_text("\n".join(md), encoding="utf-8")
pd.to_pickle({k: v[2] for k, v in keep.items()}, config.REPORTS / "layer_time_of_day.pkl")
print("\n".join(md))
