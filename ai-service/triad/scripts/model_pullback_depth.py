"""Model 4 — PULLBACK DEPTH: after a strong impulse, will price pull back ≥ 0.5 × H1 ATR before extending another 0.5 ATR?

EVENT: impulse = within the last 60 minutes price rose ≥ 1.5 A from the 60-min low AND this bar printed the highest high of the
  last 4 hours (mirror for down). One event per side per 60 minutes; bar close ≥ extreme − 0.25 A; 19:00–15:00 NY; 2016–2025.
FEATURES (oriented to the impulse side): impulse size and speed, share of bars closing with the impulse, time, weekday,
  volatility state, day move / H1 trend / H4 slope in the impulse direction, extreme vs previous day high/low, room to the next
  level ahead and behind, minutes since / to USD high-impact news, tick volume and spread ratios, distance of close from extreme.
LABEL: within 120 minutes (before 16:55 NY) price touches extreme − 0.5 A before it touches extreme + 0.5 A (same bar → pullback).
TRADE for statistics: limit order in the impulse direction at extreme − 0.5 A (live 120 min), SL 1.5 A from entry, no TP,
  closed 5 min before high USD news or at 16:55 NY; Raw costs.
"""
import numpy as np
import pandas as pd

from tsr import m2r
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.features import LEVEL_COLS, next_news_utc
from tsr.levels import day_end_utc

RAW = INSTRUMENTS["XAUUSD"]["cost"]
D = m2r.load()
bars, lv, arr, idx = D.bars, D.lv, D.arr, D.idx
mins, day = arr["mins"], lv["day"].to_numpy()
h, l, c, o, A = arr["high"], arr["low"], arr["close"], arr["open"], arr["atr_h1"]
hs, ls = pd.Series(h), pd.Series(l)
lo60, hi60 = ls.rolling(60).min().to_numpy(), hs.rolling(60).max().to_numpy()
hi240, lo240 = hs.rolling(240).max().to_numpy(), ls.rolling(240).min().to_numpy()
base = np.isfinite(A) & (mins >= 60) & (mins <= 1260) & (D.year <= 2025) & np.isfinite(arr["atr_d1"])
cand_up = base & (h >= hi240) & (c - lo60 >= 1.5 * A) & (c >= h - 0.25 * A)
cand_dn = base & (l <= lo240) & (hi60 - c >= 1.5 * A) & (c <= l + 0.25 * A)

ev_i, ev_s = [], []
for s, cand in ((1, cand_up), (-1, cand_dn)):
    last = -10**9
    for i in np.flatnonzero(cand):
        if i - last >= 60:
            ev_i.append(i); ev_s.append(s); last = i
order = np.argsort(np.array(ev_i), kind="stable")
dec, side = np.array(ev_i)[order], np.array(ev_s)[order]
end_i = idx.searchsorted(day_end_utc(pd.DatetimeIndex(day[dec])), side="left") - 1
keep = end_i > dec + 10
dec, side, end_i = dec[keep], side[keep], end_i[keep]
H = np.minimum(dec + 120, end_i)
a, d1, s = A[dec], arr["atr_d1"][dec], side.astype(float)
ext = np.where(side > 0, h[dec], l[dec])
low_ref = np.where(side > 0, lo60[dec], hi60[dec])

# impulse speed: minutes since the 60-min opposite extreme; consistency: share of bars closing with the impulse
since = np.empty(len(dec))
cons = np.empty(len(dec))
for k, i in enumerate(dec):
    w_l = l[i - 59:i + 1] if side[k] > 0 else -h[i - 59:i + 1]
    since[k] = 59 - int(np.argmin(w_l))
    cons[k] = np.mean(np.sign(c[i - 59:i + 1] - o[i - 59:i + 1]) == side[k])

lvm = np.column_stack([arr[col][dec] for col in LEVEL_COLS])
d_ahead = s[:, None] * (lvm - ext[:, None]) / a[:, None]
bt = (idx[dec] + pd.Timedelta(minutes=1)).tz_localize(None).to_numpy("datetime64[ns]")
j = np.searchsorted(D.news, bt)
nt = D.news
X = pd.DataFrame({
    "side": side, "mins": mins[dec], "dow": arr["dow"][dec],
    "impulse_atr": s * (ext - low_ref) / a, "impulse_minutes": since, "impulse_consistency": cons,
    "h1_vs_d1": a / d1, "m1_vs_h1": arr["atr_m1"][dec] / a, "vol_regime": arr["vol_regime"][dec],
    "day_move_dir": s * (c[dec] - arr["day_open"][dec]) / d1,
    "day_range_d1": (arr["day_high"][dec] - arr["day_low"][dec]) / d1,
    "trend_h1_dir": s * (c[dec] - arr["ema50_h1"][dec]) / a,
    "slope_h4_dir": s * (arr["ema20_h4"][dec] - arr["ema20_h4_prev"][dec]) / a,
    "beyond_prev_day": np.where(side > 0, ext - arr["pdh"][dec], arr["pdl"][dec] - ext) / a,
    "level_ahead": np.clip(np.nanmin(np.where(d_ahead > 0, d_ahead, np.inf), 1), 0, 5),
    "level_behind": np.clip(np.nanmin(np.where(d_ahead < 0, -d_ahead, np.inf), 1), 0, 5),
    "min_since_news": np.clip((bt - nt[np.clip(j - 1, 0, len(nt) - 1)]) / np.timedelta64(1, "m"), 0, 1440),
    "min_to_news": np.clip((nt[np.clip(j, 0, len(nt) - 1)] - bt) / np.timedelta64(1, "m"), 0, 1440),
    "tickvol_rel": arr["tickvol_rel"][dec], "spread_rel": arr["spread_rel"][dec],
    "close_off_ext": s * (ext - c[dec]) / a})

y = np.zeros(len(dec), int)
for k, (i0, i1) in enumerate(zip(dec, H)):
    if i1 <= i0:
        continue
    if side[k] > 0:
        pb, ex = l[i0 + 1:i1 + 1] <= ext[k] - 0.5 * a[k], h[i0 + 1:i1 + 1] >= ext[k] + 0.5 * a[k]
    else:
        pb, ex = h[i0 + 1:i1 + 1] >= ext[k] + 0.5 * a[k], l[i0 + 1:i1 + 1] <= ext[k] - 0.5 * a[k]
    if pb.any():
        y[k] = int(not ex.any() or np.argmax(pb) <= np.argmax(ex))

ts = idx[dec]
fe = day_end_utc(pd.DatetimeIndex(day[dec]))
nx = next_news_utc(D.cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nx.notna() & (nx < fe)), nx)
entry = ext - s * 0.5 * a
orders = pd.DataFrame({"ts": ts, "side": side, "entry_type": "limit", "entry_price": entry, "expiry_bars": 120,
                       "sl": entry - s * 1.5 * a, "force_exit_ts": fe, "k": np.arange(len(dec))})
r = m2r.first_fill(simulate(bars, orders, RAW), len(dec))

yr = D.year[dec]
m2r.run("Model 4 — Pullback depth after an impulse (gold; learning tool)", __doc__, X, y, r, yr, "pullback_depth",
        extra=pd.DataFrame({"i": dec, "ext": ext}))
