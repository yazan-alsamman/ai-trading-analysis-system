"""Layer B — gold impulse candles (independent of v1.2: no price levels involved).

Event: an M5 candle whose range is ≥ X × the median M5 range of the previous day and whose body is ≥ 60% of
its range (a decisive one-way candle). Two opposite hypotheses are tested:
  CONT — enter in the candle's direction (momentum after a shock)
  REV  — enter against it (exhaustion / overshoot)
Entry: market at the first M1 bar after the M5 candle closes. Stop k × H1 ATR, no TP, exit after H minutes,
5 min before a USD high-impact release, or 16:55 NY. Costs: FxPro Raw. Candles within 15 minutes after a
USD high-impact release are tagged (news shocks behave differently).
Configs are judged on OOS 2019–22 with VALID 2023–26 alongside.
"""
import itertools

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.features import news_features, next_news_utc
from tsr.levels import build_levels, day_end_utc, htf_atr

SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])
atr = htf_atr(bars, "1h", 24).to_numpy()

m5 = bars.resample("5min", label="left", closed="left").agg(
    {"open": "first", "high": "max", "low": "min", "close": "last", "tick_volume": "sum"}).dropna()
rng = m5.high - m5.low
base = rng.rolling(288, min_periods=100).median().shift(1)          # previous ~day of M5 candles
body = (m5.close - m5.open).abs()
last_m1 = bars.index.searchsorted(m5.index + pd.Timedelta(minutes=5)) - 1   # last M1 bar inside the candle
ok_pos = (last_m1 >= 0) & (last_m1 < len(bars) - 1)
ev_all = pd.DataFrame({"i": last_m1, "ratio": (rng / base).to_numpy(), "body_frac": (body / rng).to_numpy(),
                       "dir": np.sign(m5.close - m5.open).to_numpy()}, index=m5.index)[ok_pos]
ev_all = ev_all[(ev_all.body_frac >= 0.6) & (ev_all.dir != 0)].dropna()
mins = lv["mins"].to_numpy()[ev_all.i.to_numpy()]
ev_all = ev_all[(mins >= 30) & (mins < 22 * 60)]
ev_all["after_news"] = (news_features(cal, bars.index[ev_all.i.to_numpy()], np.ones(len(ev_all)))
                        .news_mins_since.to_numpy() <= 15)

rows = []
for X, mode, k, H in itertools.product([3.0, 4.0, 6.0], ["CONT", "REV"], [1.0, 2.0], [30, 60, 120, 240]):
    e = ev_all[ev_all.ratio >= X]
    e = e[~e.index.floor("30min").duplicated()]                   # at most one event per 30 minutes
    side = (e.dir * (1 if mode == "CONT" else -1)).astype(int).to_numpy()
    si = e.i.to_numpy()
    day = lv["day"].to_numpy()[si]
    o = pd.DataFrame({"ts": bars.index[si], "side": side, "entry_type": "market", "sl_dist": k * atr[si],
                      "tp_r": np.nan, "time_stop_bars": H, "force_exit_ts": day_end_utc(day)})
    nxt = next_news_utc(cal, pd.DatetimeIndex(o.ts) + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = pd.DatetimeIndex(o.force_exit_ts)
    o["force_exit_ts"] = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    t = simulate(bars, o, cost)
    t["after_news"] = e.after_news.to_numpy()
    t = t[t.filled & (t.entry_time >= pd.Timestamp("2019-01-01", tz="UTC"))]
    spr = cost.effective_spread(bars.spread.to_numpy()[t.entry_idx.to_numpy()])
    t = t.assign(cost_r=(spr + cost.slip_market * 2 + 2 * cost.commission_per_unit_side) / t.risk,
                 period=np.where(t.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26"))
    for subset, g0 in [("all", t), ("non-news", t[~t.after_news]), ("after news", t[t.after_news])]:
        for per, g in g0.groupby("period"):
            rows.append({"X": X, "mode": mode, "stop_k": k, "hold_min": H, "subset": subset, "period": per,
                         "trades": len(g), "per_day": len(g) / (1040 if per.startswith("OOS") else 790),
                         "avg_r": g.r.mean(), "gross_r": (g.r + g.cost_r).mean(),
                         "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g)) if len(g) > 2 else np.nan})
res = pd.DataFrame(rows)
w = res.pivot_table(index=["mode", "X", "stop_k", "hold_min", "subset"], columns="period",
                    values=["trades", "per_day", "avg_r", "gross_r", "t"])
w.columns = [f"{a} {b}" for a, b in w.columns]
w["both_positive"] = (w["avg_r OOS 2019-22"] > 0) & (w["avg_r VALID 2023-26"] > 0)
fam = res.groupby(["mode", "subset", "period"]).agg(configs=("avg_r", "size"), mean_avg_r=("avg_r", "mean"),
                                                   mean_gross=("gross_r", "mean"),
                                                   share_pos=("avg_r", lambda x: (x > 0).mean())).unstack("period")
md = ["# Layer B — gold impulse candles\n",
      "## Family summary (mean over configs)\n", fam.round(3).to_markdown(),
      "\n## Configs positive in both periods\n", w[w.both_positive].round(3).to_markdown(),
      "\n## All configs\n", w.round(3).to_markdown()]
(config.REPORTS / "layer_impulse.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[:5]))
