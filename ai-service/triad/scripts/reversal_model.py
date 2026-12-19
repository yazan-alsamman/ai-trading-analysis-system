"""Learn what precedes a STRONG reversal (user idea, 2026-11-25). Design and gates agreed before running.

Timeframe M5, decisions at candle closes. Gold dev data 2016 → 2025 (2016–18 train only).
CANDIDATE: an M5 candle that makes a new 4-hour high (above the previous 48 highs) → possible TOP (or new 4 h low → BOTTOM).
LABEL v2 (uses the future — it is the answer), measured FROM THE DECISION CLOSE so nothing already realised counts:
  within the next 48 candles price moves 1.0 × H1 ATR the other way from the decision close BEFORE it trades back
  beyond the extreme + 0.1 × H1 ATR. (v1 measured the drop from the extreme itself, which counted moves that had already
  happened by the decision — the model learned "the pullback is already there"; see scripts/reversal_model_v1_flawed.py.)
WAIT k candles (k = 0, 1, 2, 3, 6, 12): the decision is taken k candles after the extreme, only if the extreme has not been
  exceeded meanwhile. Features use bars up to the decision candle only.
FEATURES (oriented so +1 = the direction of the move INTO the extreme): last 12 M5 candles (body, upper / lower wick, range in
  M5 ATR); extension (vs EMA20 M5, EMA50 H1, day open), moves over 1 / 4 / 8 h, run length, how many new 4 h extremes in the
  last 4 h, pullback from the extreme so far, RSI(14) now / at the extreme / divergence vs the previous 4 h peak, volatility
  ratios, time of day, H4 slope, position in the previous day, distance to the nearest v1.2 level, level touched at the
  extreme, SMC sweep at the extreme, tick-volume ratio, minutes to / since USD high news.
MODEL: LightGBM (v1.2 parameters), walk-forward by year (train < Y), one model per k.
GATES: (1) top 2% of scores (OOS 2019–22 percentiles) has a reversal rate ≥ 2 × the base rate in OOS and VALID;
(2) at the best k CHOSEN ON OOS ONLY, the trades are net positive in OOS and VALID.
TRADE (= the label): opposite to the move, next M1 open after the decision candle; SL = extreme ± 0.1 × H1 ATR;
  TP = decision close ∓ 1.0 × H1 ATR; max 4 h; closed at 16:55 NY / 5 min before high USD news; FxPro Raw costs.
"""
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
cal = cal_mod.load()
bars = load_bars("XAUUSD")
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


@njit(cache=True)
def _lab(h, l, c, t_ext, d, s, a1, K):
    out = np.zeros(len(d), np.int64)
    for r in range(len(d)):
        ext = h[t_ext[r]] if s[r] > 0 else l[t_ext[r]]
        stop = ext + s[r] * 0.1 * a1[r]
        tgt = c[d[r]] - s[r] * 1.0 * a1[r]
        for j in range(d[r] + 1, min(d[r] + 1 + K, len(h))):
            adverse = h[j] >= stop if s[r] > 0 else l[j] <= stop
            fav = l[j] <= tgt if s[r] > 0 else h[j] >= tgt
            if adverse:
                break
            if fav:
                out[r] = 1
                break
    return out


def label_v2(t_ext, d, s):
    return _lab(h, l, c, t_ext.astype(np.int64), d.astype(np.int64), s.astype(np.int64), A1[t_ext], K)


def oos_label(y):
    return np.where(y < 2019, "train-only", np.where(y <= 2022, "OOS 2019-22", "VALID 2023-25"))


cands = np.r_[np.flatnonzero(is_top), np.flatnonzero(is_bot)]
dirn_all = np.r_[np.ones(is_top.sum(), int), -np.ones(is_bot.sum(), int)]
label_all = np.r_[lab_top[is_top], lab_bot[is_bot]]
keep = (cands >= 120) & (cands < T - K - 13) & (year[cands] <= 2025)
cands, dirn_all, label_all = cands[keep], dirn_all[keep], label_all[keep]
v12 = pd.read_parquet(config.DATA / "engine" / "e2_v12.parquet")
dv = v12.groupby(v12.entry_time.dt.normalize()).pnl.sum()

rows, trade_rows, imp_rows = [], [], []
best = None
for k in (0, 1, 2, 3, 6, 12):
    d = cands + k
    if k:
        still = np.array([(h[t + 1:t + k + 1].max() < h[t]) if s > 0 else (l[t + 1:t + k + 1].min() > l[t])
                          for t, s in zip(cands, dirn_all)])
    else:
        still = np.ones(len(cands), bool)
    t_ext, dd, s = cands[still], d[still], dirn_all[still]
    y = label_v2(t_ext, dd, s)
    X = features(t_ext, dd, s)
    yr = year[dd]
    per = oos_label(yr)
    p = np.full(len(X), np.nan)
    for Y in range(2019, 2026):
        tr, te = yr < Y, yr == Y
        m = LGBMClassifier(**PARAMS, random_state=0).fit(X[tr], y[tr])
        p[te] = m.predict_proba(X[te])[:, 1]
        if Y == 2025:
            imp_rows.append(pd.Series(m.booster_.feature_importance("gain"), index=X.columns, name=f"k={k}"))
    ref = np.sort(p[per == "OOS 2019-22"])
    pct = 100 * (1 - np.searchsorted(ref, p, side="right") / len(ref))
    (config.DATA / "reversal").mkdir(exist_ok=True)
    pd.DataFrame({"k": k, "t_ext": t_ext, "d": dd, "dirn": s, "p": p, "pct": pct, "period": per, "label": y,
                  "ext": np.where(s > 0, h[t_ext], l[t_ext]), "atr_h1": A1[t_ext], "close_d": c[dd],
                  "m1_i": last[dd], "ts": bars.index[last[dd]]}).to_parquet(config.DATA / "reversal" / f"scores_k{k}.parquet")
    for pername in ("OOS 2019-22", "VALID 2023-25"):
        pm = per == pername
        base = y[pm].mean()
        row = {"wait_k_candles": k, "period": pername, "candidates": int(pm.sum()), "base_rate": base}
        for top in (1, 2, 5):
            sel = pm & (pct <= top)
            row[f"rate_top{top}%"] = y[sel].mean()
            row[f"lift_top{top}%"] = y[sel].mean() / base
        rows.append(row)
    # trades for the top 2%
    sel = (pct <= 2) & (per != "train-only")
    te_, dd_, s_ = t_ext[sel], dd[sel], s[sel]
    ext = np.where(s_ > 0, h[te_], l[te_])
    a1 = A1[te_]
    ts = bars.index[last[dd_]]
    fe = day_end_utc(day[dd_])
    from tsr.features import next_news_utc  # noqa: E402
    nx = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nx.notna() & (nx < fe)), nx)
    od = pd.DataFrame({"ts": ts, "side": -s_, "entry_type": "market", "sl": ext + s_ * 0.1 * a1,
                       "tp": c[dd_] - s_ * 1.0 * a1, "time_stop_bars": 240, "force_exit_ts": fe, "period": per[sel]})
    tr_ = simulate(bars, od, RAW)
    tr_ = tr_[tr_.filled & (tr_.sl0 * 0 == 0)]
    tr_ = tr_[(-tr_.side) * (tr_.sl0 - tr_.entry_px) > 0]          # stop still beyond the entry
    for pername, g in tr_.groupby("period"):
        de = g.groupby(g.entry_time.dt.normalize()).r.sum()
        cor = pd.concat([dv, de], axis=1, sort=True).fillna(0).corr().iloc[0, 1]
        trade_rows.append({"wait_k_candles": k, "period": pername, "trades": len(g),
                           "per_week": len(g) / ({"OOS 2019-22": 4, "VALID 2023-25": 3}[pername] * 52),
                           "win": (g.r > 0).mean(), "tp_hit": (g.reason == "tp").mean(), "avg_r_net": g.r.mean(),
                           "avg_r_gross": g.r_gross.mean(), "median_risk_$": g.risk.median(),
                           "median_tp_R": ((g.tp0 - g.entry_px).abs() / g.risk).median(), "corr_v1.2": cor})

R = pd.DataFrame(rows)
TR = pd.DataFrame(trade_rows)
oos = TR[TR.period == "OOS 2019-22"].set_index("wait_k_candles")
best_k = int(oos.avg_r_net.idxmax())
gate1 = bool((R.set_index(["wait_k_candles", "period"])["lift_top2%"] >= 2).groupby(level=0).all().any())
val = TR[(TR.period == "VALID 2023-25") & (TR.wait_k_candles == best_k)].avg_r_net.iloc[0]
gate2 = bool(oos.loc[best_k, "avg_r_net"] > 0 and val > 0)
IMP = pd.concat(imp_rows, axis=1)
IMP = (IMP / IMP.sum()).round(3)
top_feats = IMP.mean(1).sort_values(ascending=False).head(15)
md = ["# What precedes a strong reversal? (gold M5, walk-forward 2019–2025)\n", __doc__.replace("\n", "  \n"),
      "## 1. Precision of the model (share of candidates that really became a strong reversal)\n",
      R.round(4).to_markdown(index=False),
      "\n## 2. Trades from the top 2% (opposite to the move, SL beyond the extreme, TP 1.5 × H1 ATR from it)\n",
      TR.round(3).to_markdown(index=False),
      f"\nBest wait chosen on OOS only: k = {best_k} candles.  \n"
      f"Gate 1 (top-2% lift ≥ 2 in both periods for some k): **{'PASS' if gate1 else 'FAIL'}**.  \n"
      f"Gate 2 (k = {best_k} trades net positive in OOS and VALID): **{'PASS' if gate2 else 'FAIL'}**.\n",
      "## 3. What the model looks at (share of split gain, 2025 models, mean over k)\n",
      top_feats.to_frame("importance").to_markdown()]
(config.REPORTS / "reversal_model.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
