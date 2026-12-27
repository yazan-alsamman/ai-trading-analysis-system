"""Layer D — volatility squeeze → expansion.

On M15 bars: squeeze = Bollinger(20, 2σ) width < Keltner(20, 1.5×ATR15) width. When a squeeze has lasted
≥ L bars, its box is the high/low of those bars. Event: the first M1 close beyond the box within 3 hours after
the squeeze ends, traded in the break direction. Exits: stop k × H1 ATR, no TP, time exit H or end of day,
5 min before USD high news / 16:55 NY. Raw grid, then the walk-forward model on the larger pool, then the
v1.2-style book (up to 3 positions). Both periods shown; overlap with v1.2 daily PnL reported.
"""
import itertools

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import build_levels
from tsr.pipeline import trades_from_events, walk_forward
from tsr.portfolio import run_portfolio

cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])

m15 = bars.resample("15min", label="left", closed="left").agg(
    {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
sma = m15.close.rolling(20).mean()
sd = m15.close.rolling(20).std()
pc = m15.close.shift()
tr = np.maximum(m15.high - m15.low, np.maximum((m15.high - pc).abs(), (m15.low - pc).abs()))
atr15 = tr.ewm(alpha=1 / 20, adjust=False).mean()
squeeze = (4 * sd) < (2 * 1.5 * atr15)
run_id = (squeeze != squeeze.shift()).cumsum()


def events(L: int) -> pd.DataFrame:
    """Causal: at each M1 bar only COMPLETED M15 bars are known. A squeeze run 'arms' a box once it has ≥ L
    completed bars; the box is the running high/low of the run's completed bars. The box stays armed for
    180 minutes after the run's last completed squeeze bar. Event = the first M1 close beyond the armed box
    (one event per run), whether or not the run later continues."""
    f = pd.DataFrame({"sq": squeeze, "run": run_id, "hi": m15.high, "lo": m15.low, "atr15": atr15})
    f["runlen"] = np.where(f.sq, f.groupby("run").cumcount() + 1, 0)
    f["box_hi"] = np.where(f.sq, f.groupby("run").hi.cummax(), np.nan)
    f["box_lo"] = np.where(f.sq, f.groupby("run").lo.cummin(), np.nan)
    f["width_rel"] = (f.box_hi - f.box_lo) / f.atr15
    f.loc[f.runlen < L, ["box_hi", "box_lo"]] = np.nan
    f["done_at"] = f.index + pd.Timedelta(minutes=15)  # completion time of each M15 bar
    armed = f[["box_hi", "box_lo", "runlen", "width_rel"]].copy()
    armed["run"] = np.where(f.box_hi.notna(), f.run, np.nan)
    armed["armed_at"] = np.where(f.box_hi.notna(), f.done_at, pd.NaT)
    armed = armed.ffill()                                        # carry the last armed box forward...
    age = (f.done_at - pd.to_datetime(armed.armed_at, utc=True)).dt.total_seconds() / 60
    armed.loc[~(age <= 180), ["box_hi", "box_lo", "run"]] = np.nan  # ...for at most 180 minutes
    # map each M1 bar to the last M15 bar completed at or before its open
    k = np.searchsorted(f.done_at.to_numpy(), bars.index.to_numpy(), side="right") - 1
    valid = k >= 0
    kk = np.where(valid, k, 0)
    hi, lo, run = (armed[c_].to_numpy()[kk] for c_ in ("box_hi", "box_lo", "run"))
    c = bars.close.to_numpy()
    up = valid & (c > hi)
    dn = valid & (c < lo)
    hit = np.flatnonzero(up | dn)
    ev = pd.DataFrame({"i": hit, "run": run[hit], "kind": np.where(up[hit], "break_up", "break_down"),
                       "level": np.where(up[hit], hi[hit], lo[hit]),
                       "box_bars": armed.runlen.to_numpy()[kk][hit], "box_width_rel": armed.width_rel.to_numpy()[kk][hit]})
    ev = ev.drop_duplicates("run", keep="first").drop(columns="run").reset_index(drop=True)
    ev["group"], ev["level_col"] = "SQUEEZE", "SQUEEZE"
    return ev


v12 = pd.read_pickle(config.REPORTS / "gold_orb_news.pkl")["v12"]
v12_daily = v12.groupby(v12.entry_time.dt.date).pnl.sum()
raw, keep = [], {}
for L, k, H in itertools.product([4, 8], [1.0, 1.5], [120, 0]):
    ev = events(L)
    t, X = trades_from_events(bars, cal, cost, ev, lv=lv, k=k, time_stop=H)
    spr = cost.effective_spread(bars.spread.to_numpy()[t.entry_idx.to_numpy()])
    t["cost_r"] = (spr + cost.slip_market + cost.slip_stop + 2 * cost.commission_per_unit_side) / t.risk
    keep[(L, k, H)] = (t, pd.concat([X, t[["box_bars", "box_width_rel"]].reset_index(drop=True)], axis=1))
    for per, g in t[t.period != "train-only"].groupby("period"):
        raw.append({"min_squeeze_bars": L, "stop_k": k, "hold": H or "day end", "period": per, "trades": len(g),
                    "per_day": len(g) / (1040 if per.startswith("OOS") else 790), "avg_r": g.r.mean(),
                    "gross_r": (g.r + g.cost_r).mean(), "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g))})
raw = pd.DataFrame(raw).pivot_table(index=["min_squeeze_bars", "stop_k", "hold"], columns="period",
                                    values=["trades", "per_day", "avg_r", "gross_r", "t"])
raw.columns = [f"{a} {b}" for a, b in raw.columns]

mrows, corr = [], {}
for key in [(4, 1.5, 0), (4, 1.5, 120)]:
    t, X = keep[key]
    p, _ = walk_forward(t, X)
    oos = (t.period == "OOS 2019-22").to_numpy()
    ref = np.sort(p[oos & np.isfinite(p)])
    for top in (100, 20, 10, 5):
        tt = t.assign(p_raw=p).dropna(subset=["p_raw"])
        if top < 100:
            pct = 100 * (1 - np.searchsorted(ref, tt.p_raw.to_numpy(), side="right") / len(ref))
            tt = tt[pct <= top]
        d = run_portfolio(tt, bars, cost, 3, "any")
        if top == 10:
            both = pd.concat([d.groupby(d.entry_time.dt.date).r.sum().rename("layer"), v12_daily.rename("v12")],
                             axis=1).fillna(0)
            corr[str(key)] = both.corr().iloc[0, 1]
        for per, g in d[d.period != "train-only"].groupby("period"):
            eq = g.r.cumsum().to_numpy()
            mdd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
            yrs = 4.0 if per.startswith("OOS") else 3.02
            mrows.append({"cfg": str(key), "top": f"{top}%", "period": per, "trades": len(g),
                          "per_day": len(g) / (yrs * 260), "avg_r": g.r.mean(),
                          "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g)), "R_year": g.r.sum() / yrs, "max_dd": mdd})
mod = pd.DataFrame(mrows).pivot_table(index=["cfg", "top"], columns="period", sort=False,
                                      values=["trades", "per_day", "avg_r", "t", "R_year", "max_dd"])
mod.columns = [f"{a} {b}" for a, b in mod.columns]
md = ["# Layer D — volatility squeeze → expansion\n", "## Raw grid\n", raw.round(3).to_markdown(),
      "\n## Walk-forward model + book (up to 3 positions)\n", mod.round(3).to_markdown(),
      "\n## Daily-PnL correlation with v1.2 (top 10%)\n", pd.Series(corr).round(3).to_frame("corr").to_markdown()]
(config.REPORTS / "layer_d_squeeze.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
