"""How good does the ICT entry model look WITH hindsight vs honestly?

Same sequence as reports/ict_combo.md: sweep → CHoCH → FVG → limit entry (FVG midpoint), stop beyond the sweep extreme
(+0.1 ATR, min 0.25 ATR), target 2R, valid 1h, exits 5 min before USD high news / 16:55 NY, FxPro Raw costs.
Gold M5, 2019 → 2026-01-09.

Two kinds of cheating:
 A. PEEK k bars: swing points are "known" k bars earlier than an honest trader could know them.
    (peek 2 = known at their own bar: the sweep candle itself then becomes the newest swing and the sweep vanishes.)
 B. FINISHED-CHART filter (what a person sees scrolling back): keep only the honest setups whose sweep extreme turned
    out to be the highest high / lowest low of the K M5 bars on BOTH sides — the "obvious" turning points on a chart.
    That uses up to K future bars. K = 6 (30 min), 12 (1 h), 48 (4 h), 288 (1 day).
"""
import numpy as np
import pandas as pd

import tsr.smc as smc
from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.features import next_news_utc
from tsr.ict import sequence, session_sweeps
from tsr.levels import build_levels, day_end_utc, htf_atr

START = pd.Timestamp("2019-01-01", tz="UTC")
cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])
atr = htf_atr(bars, "1h", 24).to_numpy()
day, mins = lv["day"].to_numpy(), lv["mins"].to_numpy()
tf = smc.resample(bars, "5min")
last_m1 = bars.index.searchsorted(pd.DatetimeIndex(tf.close_time), side="left") - 1
H, L = tf.high, tf.low


def run(src):
    sw = {"SWING": lambda: smc.sweep_events(tf, 2, reclaim=0),
          "EQUAL": lambda: smc.sweep_events(tf, 2, 0, 0.1, 1.0, 0.15),
          "SESSION": lambda: session_sweeps(tf, lv, bars.index)}[src]()
    s = sequence(tf, sw, n=2, window=36)
    si = last_m1[s.t_choch.to_numpy()]
    side = s.side.to_numpy()
    a = atr[si]
    px = (s.fvg_top + s.fvg_bot).to_numpy() / 2
    sl = s.extreme.to_numpy() - side * 0.1 * a
    min_sl = px - side * 0.25 * a
    sl = np.where(side * (min_sl - sl) < 0, min_sl, sl)
    o = pd.DataFrame({"ts": bars.index[si], "side": side, "entry_type": "limit", "entry_price": px, "expiry_bars": 60,
                      "sl": sl, "tp_r": 2.0, "force_exit_ts": day_end_utc(day[si])})
    nxt = next_news_utc(cal, pd.DatetimeIndex(o.ts) + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = pd.DatetimeIndex(o.force_exit_ts)
    o["force_exit_ts"] = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    keep = (mins[si] >= 30) & (mins[si] < 22 * 60) & np.isfinite(a) & (bars.index[si] >= START)
    t = simulate(bars, o[keep].reset_index(drop=True), cost)
    t["t_sweep"] = s.t_sweep.to_numpy()[keep]
    t["extreme"] = s.extreme.to_numpy()[keep]
    return t


def stats(t, label, src):
    f = t[t.filled]
    return {"version": label, "liquidity": src, "setups": len(t), "filled_trades": len(f),
            "winning_trades": int((f.r > 0).sum()), "win_rate": (f.r > 0).mean() if len(f) else np.nan,
            "hit_TP_2R": (f.reason == "tp").mean() if len(f) else np.nan,
            "avg_r_net": f.r.mean() if len(f) else np.nan, "total_R": f.r.sum()}


rows = []
for peek in (0, 1, 2):
    smc.HINDSIGHT = peek
    for src in ("SWING", "EQUAL", "SESSION"):
        t = run(src)
        label = "HONEST" if peek == 0 else f"PEEK {peek} bar(s)"
        rows.append(stats(t, label, src))
        if peek == 0:
            for K in (6, 12, 48, 288):
                hi = H.rolling(2 * K + 1, center=True, min_periods=1).max().to_numpy()
                lo = L.rolling(2 * K + 1, center=True, min_periods=1).min().to_numpy()
                ts_ = t.t_sweep.to_numpy()
                turn = np.where(t.side.to_numpy() < 0, t.extreme.to_numpy() >= hi[ts_], t.extreme.to_numpy() <= lo[ts_])
                rows.append(stats(t[turn], f"FINISHED-CHART ±{K * 5} min", src))
smc.HINDSIGHT = 0
res = pd.DataFrame(rows)
md = ["# ICT entry model: hindsight vs honest (gold M5, 2019 → 2026-01-09)\n",
      __doc__.split("\n\n", 1)[1].replace("\n", "  \n"),
      res.round(3).to_markdown(index=False)]
(config.REPORTS / "ict_hindsight.md").write_text("\n".join(md), encoding="utf-8")
print(res.round(3).to_string())
