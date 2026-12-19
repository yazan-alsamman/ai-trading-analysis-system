"""Reversal TRADE model (2026-11-25): teach the model the trade, not the reversal. Design and gate fixed before running.

Same candidates as reversal_model.py (M5 candle making a new 4 h high / low, decision k = 0, 1, 2, 3, 6 candles later while the
extreme still stands; all k pooled into one dataset with k as a feature). Same past-only features PLUS the trade's geometry:
stop distance (decision close → extreme + 0.1 × H1 ATR) in ATR and in $.
TRADE: opposite to the move, next M1 open after the decision; SL = extreme + 0.1 × H1 ATR beyond; TP = m × the stop distance
(m = 1.0, 1.5, 2.0 → three models); max 4 h; closed at 16:55 NY / 5 min before high USD news; FxPro Raw costs, M1 simulation.
LABEL = the simulated NET R of that trade (it already contains the stop size, costs and time exits).
MODEL: LightGBM REGRESSOR on net R (v1.2 tree settings), walk-forward by year 2019–2025 (training from 2016).
SELECTION: predicted R in the top 2% of OOS 2019–22 predictions AND > 0; one trade per extreme (the earliest selected k).
CHOICE: the m with the best OOS 2019–22 average is chosen ON OOS ONLY; VALID 2023–25 is then read for that m.
GATE: chosen m net positive in OOS and VALID → one 2026 test (--final).
"""

import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from numba import njit

import tsr.smc as smc
from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.engine.events import Ctx, sweep
from tsr.features import LEVEL_COLS, context_arrays
from tsr.levels import day_end_utc
from tsr.pipeline import PARAMS

RAW = INSTRUMENTS["XAUUSD"]["cost"]
FINAL = "--final" in sys.argv
cal = cal_mod.load_all() if FINAL else cal_mod.load()
bars = load_bars("XAUUSD", allow_lockbox=FINAL)
ctx = Ctx(bars, cal)
arr = context_arrays(bars, ctx.lv)
tf, last = ctx.tf5
last = np.clip(last, 0, None)
o, h, l, c, a5 = (tf[k].to_numpy() for k in ("open", "high", "low", "close", "atr"))
T = len(tf)
tv5 = bars.tick_volume.astype(float).resample("5min", label="left", closed="left").sum().reindex(tf.index).to_numpy()
A1 = arr["atr_h1"][last]
AD = arr["atr_d1"][last]
mins = ctx.mins[last]
year = bars.index[last].year.to_numpy()
day = ctx.day[last]
K = 48
hs, ls = pd.Series(h), pd.Series(l)
prev_hi = hs.shift(1).rolling(K).max().to_numpy()
prev_lo = ls.shift(1).rolling(K).min().to_numpy()
fut_max = hs[::-1].rolling(K, min_periods=1).max()[::-1].shift(-1).to_numpy()
fut_min = ls[::-1].rolling(K, min_periods=1).min()[::-1].shift(-1).to_numpy()
ok = (mins >= 30) & (mins < 1320) & np.isfinite(A1) & np.isfinite(a5) & np.isfinite(AD)
is_top = ok & (h > prev_hi) & ~(l < prev_lo)
is_bot = ok & (l < prev_lo) & ~(h > prev_hi)
lab_top = (h >= fut_max) & (h - fut_min >= 1.5 * A1)
lab_bot = (l <= fut_min) & (fut_max - l >= 1.5 * A1)

# ---- per-bar raw arrays (signed; oriented later)
cs = pd.Series(c)
d_close = cs.diff()
gain = d_close.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
loss = (-d_close).clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
rsi = (100 - 100 / (1 + gain / loss)).to_numpy()
ema20 = cs.ewm(span=20, adjust=False).mean().to_numpy()
body = (c - o) / a5
upw = (h - np.maximum(o, c)) / a5
low_w = (np.minimum(o, c) - l) / a5
rng = (h - l) / a5
up_run = pd.Series((c > o).astype(int)).groupby((c <= o).cumsum()).cumsum().to_numpy()
dn_run = pd.Series((c < o).astype(int)).groupby((c >= o).cumsum()).cumsum().to_numpy()
n_newhi = pd.Series((h > prev_hi).astype(int)).rolling(K).sum().to_numpy()
n_newlo = pd.Series((l < prev_lo).astype(int)).rolling(K).sum().to_numpy()
tv_rel = tv5 / pd.Series(tv5).rolling(12).mean().to_numpy()
core = [x for x in LEVEL_COLS if not x.startswith("rnd")]
lvm = np.column_stack([ctx.lv[col].to_numpy()[last] for col in core])
touch = ((lvm >= l[:, None]) & (lvm <= h[:, None])).any(1)
sw = sweep(ctx)
m1_to_tf = np.full(len(bars), -1)
m1_to_tf[last] = np.arange(T)
sw_flag = np.zeros(T, bool)
tt = m1_to_tf[sw.i.to_numpy()]
sw_flag[tt[tt >= 0]] = True
ev = cal[(cal.currency == "USD") & (cal.importance >= 3)].ts.dt.tz_convert("UTC").dt.tz_localize(None)
nt = np.sort(ev.to_numpy("datetime64[ns]"))
bt = (tf.index + pd.Timedelta(minutes=5)).tz_localize(None).to_numpy("datetime64[ns]")
j = np.searchsorted(nt, bt)
to_news = (nt[np.clip(j, 0, len(nt) - 1)] - bt) / np.timedelta64(1, "m")
since_news = (bt - nt[np.clip(j - 1, 0, len(nt) - 1)]) / np.timedelta64(1, "m")


def features(t_ext, d, dirn):
    """Rows for extremes at t_ext, decided at candle d; dirn +1 = move into a TOP, −1 = into a BOTTOM."""
    s = dirn.astype(float)
    a1, ad = A1[d], AD[d]
    li = last[d]
    f = {}
    for k in range(12):
        q = d - k
        f[f"body_{k}"] = s * body[q]
        f[f"wick_with_{k}"] = np.where(s > 0, upw[q], low_w[q])      # wick on the side of the move (rejection)
        f[f"wick_against_{k}"] = np.where(s > 0, low_w[q], upw[q])
        f[f"range_{k}"] = rng[q]
    ext = np.where(s > 0, h[t_ext], l[t_ext])
    f["pullback_from_ext"] = s * (ext - c[d]) / a1
    f["ext_vs_ema20_m5"] = s * (ext - ema20[t_ext]) / a1
    f["close_vs_ema50_h1"] = s * (c[d] - arr["ema50_h1"][li]) / a1
    f["close_vs_day_open"] = s * (c[d] - arr["day_open"][li]) / ad
    for n in (12, 48, 96):
        f[f"move_{n}"] = s * (c[d] - c[np.maximum(d - n, 0)]) / a1
    f["run_len"] = np.where(s > 0, up_run[t_ext], dn_run[t_ext])
    f["n_new_ext_4h"] = np.where(s > 0, n_newhi[t_ext], n_newlo[t_ext])
    f["rsi_now"] = 50 + s * (rsi[d] - 50)
    f["rsi_ext"] = 50 + s * (rsi[t_ext] - 50)
    prev = np.array([max(0, x - K) for x in t_ext])
    peak_rsi = np.array([(rsi[a:b].max() if dd > 0 else 100 - rsi[a:b].min()) if b > a else np.nan
                         for a, b, dd in zip(prev, t_ext - 3, s)])
    f["rsi_divergence"] = f["rsi_ext"] - peak_rsi
    f["vol_regime"] = arr["vol_regime"][li]
    f["h1_vs_d1"] = a1 / ad
    f["m5_vs_h1"] = a5[d] / a1
    f["range_12"] = (hs.rolling(12).max().to_numpy()[d] - ls.rolling(12).min().to_numpy()[d]) / a1
    f["hour"] = bars.index[li].hour
    f["mins"] = mins[d]
    f["dow"] = arr["dow"][li]
    f["slope_h4"] = s * (arr["ema20_h4"][li] - arr["ema20_h4_prev"][li]) / a1
    pdh, pdl = arr["pdh"][li], arr["pdl"][li]
    pos = (c[d] - pdl) / np.maximum(pdh - pdl, 1e-9)
    f["pos_prev_day"] = np.where(s > 0, pos, 1 - pos)
    dist = np.abs(lvm[t_ext] - ext[:, None]) / a1[:, None]
    f["dist_nearest_level"] = np.nanmin(np.where(np.isfinite(dist), dist, np.inf), axis=1).clip(max=5)
    f["level_touched_at_ext"] = touch[t_ext].astype(int)
    f["sweep_at_ext"] = sw_flag[t_ext].astype(int)
    f["tickvol_rel"] = tv_rel[d]
    f["tickvol_rel_ext"] = tv_rel[t_ext]
    f["min_to_news"] = np.clip(to_news[d], 0, 1440)
    f["min_since_news"] = np.clip(since_news[d], 0, 1440)
    f["k"] = d - t_ext
    return pd.DataFrame(f)


from lightgbm import LGBMRegressor  # noqa: E402

from tsr.features import next_news_utc  # noqa: E402

KS = (0, 1, 2, 3, 6)
from tsr.costs import CostModel  # noqa: E402
ZERO = CostModel(commission_per_lot_side=0.0, spread_mult=0.0, spread_add=0.0, min_spread=0.0, slip_market=0.0, slip_stop=0.0)
MS = (1.0, 1.5, 2.0)
BIG = "--big" in sys.argv          # user follow-up: small stop, BIG target (3R / 4R / 5R), held to 16:55 NY / news (no 4 h cap)
if BIG:
    MS = (3.0, 4.0, 5.0)
TSTOP = 0 if BIG else 240
SUFFIX = "_big" if BIG else ""
LAST_YEAR = 2026 if FINAL else 2025
cands = np.r_[np.flatnonzero(is_top), np.flatnonzero(is_bot)]
dirn_all = np.r_[np.ones(is_top.sum(), int), -np.ones(is_bot.sum(), int)]
keep = (cands >= 120) & (cands < T - K - 13) & (year[cands] <= LAST_YEAR)
cands, dirn_all = cands[keep], dirn_all[keep]

parts = []
for k in KS:
    d = cands + k
    still = np.array([(h[t + 1:t + k + 1].max() < h[t]) if s > 0 else (l[t + 1:t + k + 1].min() > l[t])
                      for t, s in zip(cands, dirn_all)]) if k else np.ones(len(cands), bool)
    t_ext, dd, s = cands[still], d[still], dirn_all[still]
    X = features(t_ext, dd, s)
    ext = np.where(s > 0, h[t_ext], l[t_ext])
    stop = ext + s * 0.1 * A1[t_ext]
    X["stop_atr"] = s * (stop - c[dd]) / A1[t_ext]
    X["stop_usd"] = s * (stop - c[dd])
    X["t_ext"], X["d"], X["dirn"], X["stop"] = t_ext, dd, s, stop
    parts.append(X)
D = pd.concat(parts, ignore_index=True)
D = D[D.stop_atr > 0].reset_index(drop=True)                 # price must still be inside the extreme
d_idx = D.d.to_numpy()
ts = bars.index[last[d_idx]]
fe = day_end_utc(day[d_idx])
nx = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nx.notna() & (nx < fe)), nx)
yr = year[d_idx]
per = np.where(yr < 2019, "train-only", np.where(yr <= 2022, "OOS 2019-22", np.where(yr <= 2025, "VALID 2023-25", "2026")))
FEATS = [x for x in D.columns if x not in ("t_ext", "d", "dirn", "stop")]
REG = dict(n_estimators=400, learning_rate=0.02, num_leaves=15, min_child_samples=300, subsample=0.8, subsample_freq=1,
           colsample_bytree=0.7, reg_lambda=10.0, verbose=-1, random_state=0)
results, chosen = {}, None
rows = []
for m in MS:
    o_ = pd.DataFrame({"ts": ts, "side": -D.dirn.to_numpy(), "entry_type": "market", "sl": D.stop.to_numpy(), "tp_r": m,
                       "time_stop_bars": TSTOP, "force_exit_ts": fe})
    sim = simulate(bars, o_, RAW)
    sim0 = simulate(bars, o_, ZERO)                                   # same trades with no costs at all (mid-like fills)
    ok = sim.filled.to_numpy() & np.isfinite(sim.r.to_numpy())
    y = np.where(ok, sim.r.to_numpy(), np.nan)
    pred = np.full(len(D), np.nan)
    years = range(2019, LAST_YEAR + 1)
    for Y in years:
        tr = (yr < Y) & ok
        te = yr == Y
        if FINAL and Y < 2026:
            continue
        if te.sum() == 0:
            continue
        mdl = LGBMRegressor(**REG).fit(D.loc[tr, FEATS], np.clip(y[tr], -1.5, m + 0.5))
        pred[te] = mdl.predict(D.loc[te, FEATS])
    if FINAL:
        ref_path = config.DATA / "reversal" / f"trade_pred_m{m}{SUFFIX}.parquet"
        ref = pd.read_parquet(ref_path)
        thr = np.quantile(ref.loc[ref.period == "OOS 2019-22", "pred"], 0.98)
    else:
        pd.DataFrame({"pred": pred, "period": per}).to_parquet(config.DATA / "reversal" / f"trade_pred_m{m}{SUFFIX}.parquet")
        thr = np.nanquantile(pred[per == "OOS 2019-22"], 0.98)
    sel = (pred >= max(thr, 0)) & ok & (per != "train-only")
    S = pd.DataFrame({"t_ext": D.t_ext[sel], "d": D.d[sel], "r": y[sel], "per": per[sel], "pred": pred[sel],
                      "r0": sim0.r.to_numpy()[sel], "risk": sim.risk.to_numpy()[sel], "pnl": sim.pnl.to_numpy()[sel],
                      "pnl0": sim0.pnl.to_numpy()[sel],
                      "ts": ts[sel], "k": D.k[sel], "stop_atr": D.stop_atr[sel]})
    S = S.sort_values("d").drop_duplicates("t_ext")
    results[m] = S
    for pn, g in S.groupby("per"):
        dly = g.groupby(pd.DatetimeIndex(g.ts).normalize()).r.sum()
        rows.append({"tp_multiple": m, "period": pn, "trades": len(g), "per_week": len(g) / ({"OOS 2019-22": 208, "VALID 2023-25": 156, "2026": 43}[pn]),
                     "win": (g.r > 0).mean(), "avg_r_net": g.r.mean(), "total_R": g.r.sum(),
                     "t": dly.mean() / dly.std(ddof=1) * np.sqrt(len(dly)) if len(dly) > 2 else np.nan,
                     "median_stop_atr": g.stop_atr.median(), "median_k": g.k.median(),
                     "all_rows_avg_r (no model)": np.nanmean(y[(per == pn) & ok]),
                     "avg_r_NO_COST": g.r0.mean(),
                     "cost_now_$/oz": (g.pnl0 - g.pnl).mean(),
                     "breakeven_cost_$/oz": (g.r0.sum() / (1 / g.risk).sum()),
                     "median_stop_$": g.risk.median()})
R = pd.DataFrame(rows)
if FINAL:
    m_ch = float(sys.argv[sys.argv.index("--final") + 1]) if len(sys.argv) > sys.argv.index("--final") + 1 else 1.5
    g = R[(R.tp_multiple == m_ch) & (R.period == "2026")]
    verdict = bool(len(g) and g.avg_r_net.iloc[0] > 0)
    tag = f"2026 ONE-SHOT (m = {m_ch} chosen on OOS)"
else:
    oos = R[R.period == "OOS 2019-22"].set_index("tp_multiple")
    m_ch = float(oos.avg_r_net.idxmax())
    g = R[R.tp_multiple == m_ch].set_index("period")
    verdict = bool((g.loc[["OOS 2019-22", "VALID 2023-25"], "avg_r_net"] > 0).all())
    tag = f"development (m = {m_ch} chosen on OOS)"
md = [f"# Reversal TRADE model — {tag}\n", __doc__.replace("\n", "  \n"), R.round(3).to_markdown(index=False),
      f"\nChosen TP multiple: {m_ch}. **{'PASS' if verdict else 'FAIL'}**\n"]
(config.REPORTS / (f"reversal_trade_model{SUFFIX}_2026.md" if FINAL else f"reversal_trade_model{SUFFIX}.md")).write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
