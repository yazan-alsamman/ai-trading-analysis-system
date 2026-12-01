"""Layer B step 2 — impulse continuation + walk-forward model (same method that made v1.2 work).

Events: M5 candles with range ≥ 3× the previous day's median M5 range and body ≥ 60% of range (at most one
per 30 minutes), traded in the candle's direction. Exits: stop 2×H1 ATR, no TP, time exit H (240 minutes
or end of day), 5 min before USD high news, 16:55 NY.
Model: LightGBM walk-forward (train < Y, score Y), features = v1.2 context features + impulse descriptors.
Selection: top X% by OOS 2019–22 score percentiles; book with up to 3 positions.
Also: daily-PnL correlation with v1.2 (independence check).
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.features import news_features
from tsr.levels import build_levels
from tsr.pipeline import trades_from_events, walk_forward
from tsr.portfolio import run_portfolio

cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])

m5 = bars.resample("5min", label="left", closed="left").agg(
    {"open": "first", "high": "max", "low": "min", "close": "last", "tick_volume": "sum"}).dropna()
rng = m5.high - m5.low
base = rng.rolling(288, min_periods=100).median().shift(1)
last_m1 = bars.index.searchsorted(m5.index + pd.Timedelta(minutes=5)) - 1
e = pd.DataFrame({"i": last_m1, "ratio": (rng / base).to_numpy(), "body_frac": ((m5.close - m5.open).abs() / rng).to_numpy(),
                  "dir": np.sign(m5.close - m5.open).to_numpy(), "m5_open": m5.open.to_numpy(),
                  "m5_tv_rel": (m5.tick_volume / m5.tick_volume.rolling(288, min_periods=100).median().shift(1)).to_numpy()},
                 index=m5.index)
e = e[(e.i >= 0) & (e.i < len(bars) - 1) & (e.ratio >= 3.0) & (e.body_frac >= 0.6) & (e.dir != 0)].dropna()
e = e[~e.index.floor("30min").duplicated()]
nf = news_features(cal, bars.index[e.i.to_numpy()], e.dir.to_numpy())
e["news_mins_since"] = nf.news_mins_since.to_numpy()
e["news_mins_to"] = nf.news_mins_to.to_numpy()
ev = pd.DataFrame({"i": e.i.to_numpy(), "kind": np.where(e.dir > 0, "break_up", "break_down"), "level": e.m5_open.to_numpy(),
                   "group": "IMPULSE", "level_col": "IMPULSE", "ratio": e.ratio.to_numpy(), "body_frac": e.body_frac.to_numpy(),
                   "m5_tv_rel": e.m5_tv_rel.to_numpy(), "news_mins_since": e.news_mins_since.to_numpy(),
                   "news_mins_to": e.news_mins_to.to_numpy()})
EXTRA = ["ratio", "body_frac", "m5_tv_rel", "news_mins_since", "news_mins_to"]

v12 = pd.read_pickle(config.REPORTS / "gold_orb_news.pkl")["v12"]
v12_daily = v12.groupby(v12.entry_time.dt.date).pnl.sum()

rows, corr = [], {}
for hold_name, ts_bars in [("240 min", 240), ("to day end", 0)]:
    t, X = trades_from_events(bars, cal, cost, ev, lv=lv, k=2.0, time_stop=ts_bars)
    X = pd.concat([X, t[EXTRA].reset_index(drop=True)], axis=1)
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
            dd_ = d.groupby(d.entry_time.dt.date).r.sum()
            both = pd.concat([dd_.rename("layer"), v12_daily.rename("v12")], axis=1).fillna(0)
            corr[hold_name] = both.corr().iloc[0, 1]
        for per, g in d[d.period != "train-only"].groupby("period"):
            eq = g.r.cumsum().to_numpy()
            mdd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
            yrs = 4.0 if per.startswith("OOS") else 3.02
            rows.append({"hold": hold_name, "top": f"{top}%", "period": per, "trades": len(g), "per_day": len(g) / (yrs * 260),
                         "avg_r": g.r.mean(), "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g)),
                         "R_per_year": g.r.sum() / yrs, "max_dd": mdd, "win_rate": (g.r > 0).mean()})
res = pd.DataFrame(rows).pivot_table(index=["hold", "top"], columns="period", sort=False,
                                     values=["trades", "per_day", "avg_r", "t", "R_per_year", "max_dd", "win_rate"])
res.columns = [f"{a} {b}" for a, b in res.columns]
md = ["# Layer B step 2 — impulse continuation + walk-forward model\n",
      f"Events (ratio ≥ 3, one per 30 min): {len(ev):,}.\n",
      res.round(3).to_markdown(),
      "\n## Daily-PnL correlation with v1.2 (top 10%)\n", pd.Series(corr).round(3).to_frame("corr").to_markdown()]
(config.REPORTS / "layer_impulse_model.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
