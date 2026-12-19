"""Model 5 — DAY HIGH/LOW DONE: is the day's high (or low) already in, i.e. no new extreme before 16:55 NY?

DECISIONS: every 30 minutes 10:00–14:00 NY (M30 closes), two rows each: "high done?" and "low done?", 2016–2025.
FEATURES (oriented to the extreme being asked about): time, weekday, distance from close to that extreme, minutes since it was
  printed, day range vs D1 ATR, day move toward the extreme, H1 trend / H4 slope toward it, the extreme vs previous day high/low,
  volatility state, last-60-min range, USD high-impact releases left today and minutes to the next one, Asia range share.
LABEL: from the next bar to 16:55 NY price does NOT exceed that extreme (high row: no higher high; low row: no lower low).
TRADE for statistics: fade at the next open (sell for the high row, buy for the low row); SL = the extreme ± 0.1 A but at least
  0.5 A from the decision close; no TP; closed 5 min before high USD news or at 16:55 NY; Raw costs.
"""
import numpy as np
import pandas as pd

from tsr import m2r
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.features import next_news_utc
from tsr.levels import day_end_utc

RAW = INSTRUMENTS["XAUUSD"]["cost"]
D = m2r.load()
bars, lv, arr, idx = D.bars, D.lv, D.arr, D.idx
mins, day = arr["mins"], lv["day"].to_numpy()
h, l, c, A = arr["high"], arr["low"], arr["close"], arr["atr_h1"]
N = len(bars)

# bar index at which the running day high / low was last set
pos = np.arange(N, dtype=float)
t_hi = pd.Series(np.where(h >= arr["day_high"], pos, np.nan)).groupby(day).ffill().to_numpy()
t_lo = pd.Series(np.where(l <= arr["day_low"], pos, np.nan)).groupby(day).ffill().to_numpy()
r60 = (pd.Series(h).rolling(60).max() - pd.Series(l).rolling(60).min()).to_numpy()

d0 = np.flatnonzero((mins >= 959) & (mins <= 1199) & ((mins + 1) % 30 == 0) & np.isfinite(A) & np.isfinite(arr["atr_d1"])
                    & (D.year <= 2025))
end_i = idx.searchsorted(day_end_utc(pd.DatetimeIndex(day[d0])), side="left") - 1
d0, end_i = d0[end_i > d0 + 10], end_i[end_i > d0 + 10]
dec, ends = np.repeat(d0, 2), np.repeat(end_i, 2)
side = np.tile([1, -1], len(d0))          # +1 = question about the day HIGH, −1 = about the day LOW
s = side.astype(float)
a, d1 = A[dec], arr["atr_d1"][dec]
ext = np.where(side > 0, arr["day_high"][dec], arr["day_low"][dec])
t_ext = np.where(side > 0, t_hi[dec], t_lo[dec])
days = pd.DatetimeIndex(day[dec])
n_left, min_news = m2r.news_window(D.news, idx[dec] + pd.Timedelta(minutes=1), day_end_utc(days))
X = pd.DataFrame({
    "side": side, "mins": mins[dec], "dow": arr["dow"][dec],
    "dist_to_ext": s * (ext - c[dec]) / a, "min_since_ext": dec - t_ext,
    "day_range_d1": (arr["day_high"][dec] - arr["day_low"][dec]) / d1,
    "move_toward_ext": s * (c[dec] - arr["day_open"][dec]) / d1,
    "trend_h1_toward": s * (c[dec] - arr["ema50_h1"][dec]) / a,
    "slope_h4_toward": s * (arr["ema20_h4"][dec] - arr["ema20_h4_prev"][dec]) / a,
    "ext_vs_prev_day": np.where(side > 0, ext - arr["pdh"][dec], arr["pdl"][dec] - ext) / a,
    "h1_vs_d1": a / d1, "m1_vs_h1": arr["atr_m1"][dec] / a, "vol_regime": arr["vol_regime"][dec],
    "rng60": r60[dec] / a, "news_left_today": n_left, "min_to_news": min_news,
    "asia_share": (arr["ash"][dec] - arr["asl"][dec]) / np.maximum(arr["day_high"][dec] - arr["day_low"][dec], 1e-9)})

y = np.zeros(len(dec), int)
for k, (i0, i1) in enumerate(zip(dec, ends)):
    y[k] = int(h[i0 + 1:i1 + 1].max() <= ext[k]) if side[k] > 0 else int(l[i0 + 1:i1 + 1].min() >= ext[k])

ts = idx[dec]
fe = day_end_utc(days)
nx = next_news_utc(D.cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nx.notna() & (nx < fe)), nx)
sl = np.where(side > 0, np.maximum(ext + 0.1 * a, c[dec] + 0.5 * a), np.minimum(ext - 0.1 * a, c[dec] - 0.5 * a))
orders = pd.DataFrame({"ts": ts, "side": -side, "entry_type": "market", "sl": sl, "force_exit_ts": fe,
                       "k": np.arange(len(dec))})
r = m2r.first_fill(simulate(bars, orders, RAW), len(dec))

yr = D.year[dec]
m2r.run("Model 5 — Is the day's high/low already in? (gold; learning tool)", __doc__, X, y, r, yr, "day_extreme_done",
        days_per_period={"OOS 2019-22": int(((yr >= 2019) & (yr <= 2022)).sum() / 18),
                         "VALID 2023-25": int((yr >= 2023).sum() / 18)},
        extra=pd.DataFrame({"i": dec}))
