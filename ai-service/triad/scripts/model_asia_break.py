"""Model 3 — ASIA RANGE BREAK: will price run ≥ 1.5 × H1 ATR beyond the Asia range by 12:00 New York? (learning tool → rules)

DECISION: once a day at 02:00 NY (close of the 01:59 bar = end of the Asia window 18:00–02:00), 2016–2025.
FEATURES (past-only, direction-free): Asia range in H1 ATR / D1 ATR / vs its 20-day median; volatility state; close position
  inside the range; Asia drift; previous day range and move; room from the range to the nearest outer levels (pdh/pdl/pwh/pwl);
  trend strength (absolute); Asia tick volume vs 20 days; USD high-impact releases between 02:00 and 12:00; weekday.
LABEL: between 02:00 and 12:00 NY, high ≥ Asia high + 1.5 A or low ≤ Asia low − 1.5 A (A = H1 ATR at 02:00).
TRADE for statistics: buy stop Asia high + 0.1 A and sell stop Asia low − 0.1 A (first fill cancels the other, live until 12:00);
  SL = the other side of the Asia range; no TP; closed 5 min before high USD news or at 16:55 NY; Raw costs.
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

dec = np.flatnonzero((mins == 479) & np.isfinite(A) & (D.year <= 2025))
dec = dec[(dec + 1 < len(bars))]
dec = dec[(day[dec + 1] == day[dec]) & (mins[dec + 1] >= 480)]
ash, asl = lv.ash.to_numpy()[dec + 1], lv.asl.to_numpy()[dec + 1]
ok = np.isfinite(ash) & np.isfinite(arr["atr_d1"][dec])
dec, ash, asl = dec[ok], ash[ok], asl[ok]
days = pd.DatetimeIndex(day[dec])
e12 = idx.searchsorted(m2r.ny_time_utc(days, 12), side="left") - 1
a, d1 = A[dec], arr["atr_d1"][dec]
rng_ = ash - asl

# Asia range history per day (for "vs 20-day median") and Asia tick volume
asia_rng = pd.Series(rng_, index=days)
rel20 = (asia_rng / asia_rng.shift(1).rolling(20, min_periods=10).median()).to_numpy()
in_asia = mins < 480
tv = pd.Series(bars.tick_volume.to_numpy("float64")[in_asia]).groupby(day[in_asia]).sum()
tv_rel = (tv / tv.shift(1).rolling(20, min_periods=10).median()).reindex(days).to_numpy()

outer = np.column_stack([arr[k][dec] for k in ("pdh", "pdl", "pwh", "pwl")])
up = np.where(outer > ash[:, None], outer - ash[:, None], np.inf).min(1) / a
dn = np.where(outer < asl[:, None], asl[:, None] - outer, np.inf).min(1) / a
n_news, min_news = m2r.news_window(D.news, idx[dec] + pd.Timedelta(minutes=1), m2r.ny_time_utc(days, 12))

X = pd.DataFrame({
    "dow": arr["dow"][dec], "asia_rng_h1": rng_ / a, "asia_rng_d1": rng_ / d1, "asia_rng_rel20": rel20,
    "h1_vs_d1": a / d1, "m1_vs_h1": arr["atr_m1"][dec] / a, "vol_regime": arr["vol_regime"][dec],
    "pos_in_range": (c[dec] - asl) / np.maximum(rng_, 1e-9), "asia_drift_abs": np.abs(c[dec] - arr["day_open"][dec]) / a,
    "prev_range_d1": (arr["pdh"][dec] - arr["pdl"][dec]) / d1, "prev_move_abs": np.abs(arr["prev_day_ret"][dec]) / d1,
    "room_up": np.clip(up, 0, 10), "room_dn": np.clip(dn, 0, 10), "room_min": np.clip(np.minimum(up, dn), 0, 10),
    "trend_h1_abs": np.abs(c[dec] - arr["ema50_h1"][dec]) / a,
    "slope_h4_abs": np.abs(arr["ema20_h4"][dec] - arr["ema20_h4_prev"][dec]) / a,
    "asia_tickvol_rel20": tv_rel, "news_02_12": n_news, "min_to_news": min_news})

y = np.zeros(len(dec), int)
for k, (i0, i1) in enumerate(zip(dec, e12)):
    if i1 > i0:
        y[k] = int(h[i0 + 1:i1 + 1].max() >= ash[k] + 1.5 * a[k] or l[i0 + 1:i1 + 1].min() <= asl[k] - 1.5 * a[k])

ts = idx[dec]
fe = day_end_utc(days)
nx = next_news_utc(D.cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nx.notna() & (nx < fe)), nx)
legs = [pd.DataFrame({"ts": ts, "side": 1, "entry_type": "stop", "entry_price": ash + 0.1 * a, "expiry_bars": e12 - dec,
                      "sl": asl, "force_exit_ts": fe, "k": np.arange(len(dec))}),
        pd.DataFrame({"ts": ts, "side": -1, "entry_type": "stop", "entry_price": asl - 0.1 * a, "expiry_bars": e12 - dec,
                      "sl": ash, "force_exit_ts": fe, "k": np.arange(len(dec))})]
r = m2r.first_fill(simulate(bars, pd.concat(legs, ignore_index=True), RAW), len(dec))

yr = D.year[dec]
m2r.run("Model 3 — Asia range break (gold; learning tool)", __doc__, X, y, r, D.year[dec], "asia_break",
        days_per_period={"OOS 2019-22": int(((yr >= 2019) & (yr <= 2022)).sum()), "VALID 2023-25": int((yr >= 2023).sum())},
        extra=pd.DataFrame({"i": dec, "ash": ash, "asl": asl}))
