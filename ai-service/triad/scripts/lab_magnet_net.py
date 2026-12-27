"""LAB stage add-on: net R (FxPro Raw costs) of the best LAB candidates, 2016–2020 only. Uses data/lab/magnet_lab.parquet."""
import numpy as np, pandas as pd
from lightgbm import LGBMClassifier
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import day_end_utc
from tsr.pipeline import PARAMS
RAW = INSTRUMENTS["XAUUSD"]["cost"]
bars = load_bars("XAUUSD", end="2021-01-01")
E = pd.read_parquet(config.DATA / "lab" / "magnet_lab.parquet").dropna(subset=["hit_SYM"]).reset_index(drop=True)
FE = ["mom_15", "mom_60", "mom_240", "eff_60", "eff_15", "pullback_60", "coil_15_60", "candle_growth", "tv_15_60", "stair_steps_30m",
      "day_move", "day_range", "at_day_extreme", "level_touched_today", "trend_h1", "slope_h4", "vol_regime", "h1_vs_d1", "tod", "dow", "d_atr", "grp", "side"]
idx = bars.index
A = (E.d / E.d_atr).to_numpy()
def net(sel, stop="SYM"):
    g = E[sel]
    a_ = (g.d / g.d_atr).to_numpy()
    e = bars.close.to_numpy()[g.i.to_numpy()]
    s = g.side.to_numpy()
    tpd = g.d.to_numpy() - 0.05 * a_
    sld = g.d.to_numpy() if stop == "SYM" else a_
    o = pd.DataFrame({"ts": idx[g.i.to_numpy()], "side": s, "entry_type": "market", "sl": e - s * sld, "tp": e + s * tpd,
                      "force_exit_ts": day_end_utc(pd.DatetimeIndex(g.day))})
    t = simulate(bars, o, RAW)
    r = pd.Series(np.where(t.filled, t.r, np.nan), index=g.index).dropna()
    d = r.groupby(g.loc[r.index, "day"]).mean()
    return {"n": len(r), "per day": len(r) / E.day.nunique(), "avg net R": r.mean(), "day-t": d.mean() / (d.std() / np.sqrt(len(d))),
            "by year": " ".join(f"{y % 100}:{v:+.3f}" for y, v in r.groupby(g.loc[r.index, "year"]).mean().items())}
rows = []
rows.append({"set": "ALL candidates (SYM)", **net(np.ones(len(E), bool))})
tr = (E.year <= 2018).to_numpy(); te = ~tr
mdl = LGBMClassifier(**PARAMS).fit(E.loc[tr, FE], E.hit_SYM[tr].astype(int))
p = np.full(len(E), np.nan); p[te] = mdl.predict_proba(E.loc[te, FE])[:, 1]
for q in (10, 5, 2):
    thr = np.nanpercentile(p[te], 100 - q)
    rows.append({"set": f"model top {q}% (2019–20 only)", **net(te & (p >= thr))})
trend = (E.slope_h4 > 0.66) & (E.trend_h1 > 1.76)
rows.append({"set": "RULE trend both strong toward level (Q5 & Q5)", **net(trend.to_numpy())})
rows.append({"set": "RULE trend toward level (slope_h4>0 & trend_h1>0)", **net(((E.slope_h4 > 0) & (E.trend_h1 > 0)).to_numpy())})
rows.append({"set": "RULE against trend (slope_h4<0 & trend_h1<0)", **net(((E.slope_h4 < 0) & (E.trend_h1 < 0)).to_numpy())})
T = pd.DataFrame(rows)
md = ["## 4. Net R with FxPro Raw costs (LAB years only; TP just before the level, SL at the same distance)\n", T.round(4).to_markdown(index=False)]
with open(config.REPORTS / "lab_magnet.md", "a", encoding="utf-8") as f:
    f.write("\n\n" + "\n".join(md))
print("\n".join(md))
