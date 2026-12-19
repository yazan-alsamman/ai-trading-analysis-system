"""Reversal model v3 — bigger reversals on H1 with a 2-ATR target (2026-11-25). Design and gates fixed before running.

CANDIDATE: an H1 candle (closing between 30 min after the 18:00 NY open and 14:00 NY) that makes a new 24-hour high
  (above the previous 24 H1 highs) → possible TOP; mirror for a new 24 h low.
WAIT k = 0, 1, 2, 3 H1 candles; only if the extreme has not been exceeded meanwhile and the decision is before 14:00 NY.
LABEL (from the decision close; uses the future): before 16:55 NY the same trading day, price moves 2 × H1 ATR the other
  way from the decision close BEFORE it trades beyond the extreme + 0.1 × H1 ATR (checked on M1 highs / lows).
FEATURES (oriented: +1 = direction of the move into the extreme): last 12 H1 and 6 H4 candles (body / wicks / range in ATR),
  extension vs EMA20 H1, EMA50 H1, EMA20 H4, day open, previous-day position; moves over 4 / 12 / 24 h; run length; RSI(14) H1
  now / at the extreme / divergence; volatility ratios; time; H4 slope; nearest v1.2 level distance + touch at the extreme;
  SMC sweep inside the extreme hour; tick-volume ratio; minutes to / since USD high news; pullback from the extreme so far;
  the M5 reversal-model ingredients are not reused (independent model).
MODEL: LightGBM (v1.2 parameters), walk-forward by year 2019–2025 (training from 2016), one model per k.
TRADE (= the label): opposite to the move, next M1 open; SL extreme ± 0.1 ATR; TP decision close ∓ 2 ATR; closed at 16:55 NY or
  5 min before high USD news; FxPro Raw costs. Traded selection: top 10% of OOS 2019–22 scores (top 5% / 20% reported).
GATES: G1 top-10% hit rate ≥ 1.5 × base in OOS and VALID. G2 at the best k chosen on OOS: trades net positive in OOS and VALID
  AND v1.2 + layer (0.5R) return ÷ max DD above v1.2 alone in both. Only if both pass → one-shot 2026 test.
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
from tsr.features import LEVEL_COLS, context_arrays, next_news_utc
from tsr.levels import day_end_utc
from tsr.pipeline import PARAMS

RAW = INSTRUMENTS["XAUUSD"]["cost"]
cal = cal_mod.load()
bars = load_bars("XAUUSD")
idx = bars.index
ctx = Ctx(bars, cal)
arr = context_arrays(bars, ctx.lv)
H1 = smc.resample(bars, "1h")
H1 = H1[H1.close_time <= idx[-1] + pd.Timedelta(minutes=1)]
last = np.clip(idx.searchsorted(pd.DatetimeIndex(H1.close_time), side="left") - 1, 0, None)
o, h, l, c = (H1[k].to_numpy() for k in ("open", "high", "low", "close"))
A = arr["atr_h1"][last]
AD = arr["atr_d1"][last]
mins = ctx.mins[last]
year = idx[last].year.to_numpy()
dayk = ctx.day[last]
T = len(H1)
K = 24
hs, ls, cs = pd.Series(h), pd.Series(l), pd.Series(c)
prev_hi = hs.shift(1).rolling(K).max().to_numpy()
prev_lo = ls.shift(1).rolling(K).min().to_numpy()
ok = (mins >= 30) & (mins <= 1200) & np.isfinite(A) & np.isfinite(AD)
is_top = ok & (h > prev_hi) & ~(l < prev_lo)
is_bot = ok & (l < prev_lo) & ~(h > prev_hi)
# M1 index of 16:55 NY of each H1 bar's trading day
de = day_end_utc(dayk)
de_i = idx.searchsorted(de, side="left") - 1
M1h, M1l = bars.high.to_numpy(), bars.low.to_numpy()


@njit(cache=True)
def label(h1m, l1m, start, end, ext, stop_off, tgt, s):
    out = np.zeros(len(start), np.int64)
    for r in range(len(start)):
        stop = ext[r] + s[r] * stop_off[r]
        for j in range(start[r] + 1, end[r] + 1):
            if (s[r] > 0 and h1m[j] >= stop) or (s[r] < 0 and l1m[j] <= stop):
                break
            if (s[r] > 0 and l1m[j] <= tgt[r]) or (s[r] < 0 and h1m[j] >= tgt[r]):
                out[r] = 1
                break
    return out


# per-bar arrays
d_c = cs.diff()
g = d_c.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
lo_ = (-d_c).clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
rsi = (100 - 100 / (1 + g / lo_)).to_numpy()
ema20 = cs.ewm(span=20, adjust=False).mean().to_numpy()
H4 = smc.resample(bars, "4h")
H4 = H4[H4.close_time <= idx[-1] + pd.Timedelta(minutes=1)]
h4_pos = np.searchsorted(H4.close_time.to_numpy(), H1.close_time.to_numpy(), side="right") - 1   # last closed H4
up_run = pd.Series((c > o).astype(int)).groupby((c <= o).cumsum()).cumsum().to_numpy()
dn_run = pd.Series((c < o).astype(int)).groupby((c >= o).cumsum()).cumsum().to_numpy()
tv = bars.tick_volume.astype(float).resample("1h", label="left", closed="left").sum().reindex(H1.index).to_numpy()
tv_rel = tv / pd.Series(tv).rolling(24).mean().to_numpy()
core = [x for x in LEVEL_COLS if not x.startswith("rnd")]
lvm = np.column_stack([ctx.lv[col].to_numpy()[last] for col in core])
touch = ((lvm >= l[:, None]) & (lvm <= h[:, None])).any(1)
sw = sweep(ctx)
sw_h = np.zeros(T, bool)
hpos = np.searchsorted(H1.index.to_numpy(), idx[sw.i.to_numpy()].to_numpy(), side="right") - 1
sw_h[hpos[(hpos >= 0) & (hpos < T)]] = True
ev = cal[(cal.currency == "USD") & (cal.importance >= 3)].ts.dt.tz_convert("UTC").dt.tz_localize(None)
nt = np.sort(ev.to_numpy("datetime64[ns]"))
bt = pd.DatetimeIndex(H1.close_time).tz_localize(None).to_numpy("datetime64[ns]")
jn = np.searchsorted(nt, bt)
to_news = (nt[np.clip(jn, 0, len(nt) - 1)] - bt) / np.timedelta64(1, "m")
since_news = (bt - nt[np.clip(jn - 1, 0, len(nt) - 1)]) / np.timedelta64(1, "m")
h4o, h4h, h4l, h4c = (H4[k].to_numpy() for k in ("open", "high", "low", "close"))


def features(t_ext, d, s):
    s = s.astype(float)
    a, ad = A[d], AD[d]
    li = last[d]
    f = {}
    for k in range(12):
        q = d - k
        f[f"h1_body_{k}"] = s * (c[q] - o[q]) / a
        f[f"h1_wick_with_{k}"] = np.where(s > 0, h[q] - np.maximum(o[q], c[q]), np.minimum(o[q], c[q]) - l[q]) / a
        f[f"h1_wick_against_{k}"] = np.where(s > 0, np.minimum(o[q], c[q]) - l[q], h[q] - np.maximum(o[q], c[q])) / a
        f[f"h1_range_{k}"] = (h[q] - l[q]) / a
    hp = h4_pos[d]
    for k in range(6):
        q = np.clip(hp - k, 0, None)
        f[f"h4_body_{k}"] = s * (h4c[q] - h4o[q]) / a
        f[f"h4_wick_with_{k}"] = np.where(s > 0, h4h[q] - np.maximum(h4o[q], h4c[q]), np.minimum(h4o[q], h4c[q]) - h4l[q]) / a
        f[f"h4_range_{k}"] = (h4h[q] - h4l[q]) / a
    ext = np.where(s > 0, h[t_ext], l[t_ext])
    f["pullback"] = s * (ext - c[d]) / a
    f["ext_vs_ema20_h1"] = s * (ext - ema20[t_ext]) / a
    f["close_vs_ema50_h1"] = s * (c[d] - arr["ema50_h1"][li]) / a
    f["close_vs_ema20_h4"] = s * (c[d] - arr["ema20_h4"][li]) / ad
    f["close_vs_day_open"] = s * (c[d] - arr["day_open"][li]) / ad
    for n in (4, 12, 24):
        f[f"move_{n}h"] = s * (c[d] - c[np.maximum(d - n, 0)]) / a
    f["run_len"] = np.where(s > 0, up_run[t_ext], dn_run[t_ext])
    f["rsi_now"] = 50 + s * (rsi[d] - 50)
    f["rsi_ext"] = 50 + s * (rsi[t_ext] - 50)
    prev = np.maximum(t_ext - K, 0)
    pk = np.array([(rsi[a_:b_].max() if ss > 0 else 100 - rsi[a_:b_].min()) if b_ > a_ else np.nan
                   for a_, b_, ss in zip(prev, t_ext - 2, s)])
    f["rsi_div"] = f["rsi_ext"] - pk
    f["vol_regime"] = arr["vol_regime"][li]
    f["h1_vs_d1"] = a / ad
    f["hour"] = idx[li].hour
    f["mins"] = mins[d]
    f["dow"] = arr["dow"][li]
    f["slope_h4"] = s * (arr["ema20_h4"][li] - arr["ema20_h4_prev"][li]) / a
    pdh, pdl = arr["pdh"][li], arr["pdl"][li]
    pos = (c[d] - pdl) / np.maximum(pdh - pdl, 1e-9)
    f["pos_prev_day"] = np.where(s > 0, pos, 1 - pos)
    dist = np.abs(lvm[t_ext] - ext[:, None]) / a[:, None]
    f["dist_level"] = np.nanmin(np.where(np.isfinite(dist), dist, np.inf), axis=1).clip(max=5)
    f["level_touch"] = touch[t_ext].astype(int)
    f["sweep_in_ext_hour"] = sw_h[t_ext].astype(int)
    f["tickvol_rel"] = tv_rel[d]
    f["tickvol_rel_ext"] = tv_rel[t_ext]
    f["min_to_news"] = np.clip(to_news[d], 0, 1440)
    f["min_since_news"] = np.clip(since_news[d], 0, 1440)
    return pd.DataFrame(f)


cands = np.r_[np.flatnonzero(is_top), np.flatnonzero(is_bot)]
dirn = np.r_[np.ones(is_top.sum(), int), -np.ones(is_bot.sum(), int)]
keepc = (cands >= 40) & (cands < T - 30) & (year[cands] <= 2025)
cands, dirn = cands[keepc], dirn[keepc]
v12 = pd.read_parquet(config.DATA / "engine" / "e2_v12.parquet")


def curve(d):
    out = {}
    for per, g_ in d.groupby("period"):
        dly = g_.groupby(g_.entry_time.dt.normalize()).pnl.sum().sort_index()
        eq = dly.cumsum().to_numpy()
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        out[per] = (g_.pnl.sum(), dd, g_.pnl.sum() / abs(dd) if dd < 0 else np.inf)
    return out


base_c = curve(v12)
rows, trows, imps = [], [], []
for k in (0, 1, 2, 3):
    d = cands + k
    still = np.array([(h[t + 1:t + k + 1].max() < h[t]) if s_ > 0 else (l[t + 1:t + k + 1].min() > l[t])
                      for t, s_ in zip(cands, dirn)]) if k else np.ones(len(cands), bool)
    still &= (mins[d] <= 1200) & (dayk[d] == dayk[cands])
    t_ext, dd, s = cands[still], d[still], dirn[still]
    ext = np.where(s > 0, h[t_ext], l[t_ext])
    a = A[t_ext]
    y = label(M1h, M1l, last[dd].astype(np.int64), de_i[dd].astype(np.int64), ext, 0.1 * a, c[dd] - s * 2.0 * a, s)
    X = features(t_ext, dd, s)
    yr = year[dd]
    per = np.where(yr < 2019, "train-only", np.where(yr <= 2022, "OOS 2019-22", "VALID 2023-26"))
    p = np.full(len(X), np.nan)
    for Y in range(2019, 2026):
        tr, te = yr < Y, yr == Y
        if te.sum() == 0:
            continue
        m = LGBMClassifier(**PARAMS, random_state=0).fit(X[tr], y[tr])
        p[te] = m.predict_proba(X[te])[:, 1]
        if Y == 2025:
            imps.append(pd.Series(m.booster_.feature_importance("gain"), index=X.columns, name=f"k={k}"))
    ref = np.sort(p[per == "OOS 2019-22"])
    pct = 100 * (1 - np.searchsorted(ref, p, side="right") / len(ref))
    for pn in ("OOS 2019-22", "VALID 2023-26"):
        pm = per == pn
        b = y[pm].mean()
        row = {"wait_k_h1": k, "period": pn, "candidates": int(pm.sum()), "base_rate": b}
        for top in (5, 10, 20):
            sl_ = pm & (pct <= top)
            row[f"hit_top{top}%"] = y[sl_].mean()
            row[f"lift_top{top}%"] = y[sl_].mean() / b
        rows.append(row)
    sel = (pct <= 10) & (per != "train-only")
    ts = idx[last[dd[sel]]]
    fe = day_end_utc(dayk[dd[sel]])
    nx = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nx.notna() & (nx < fe)), nx)
    od = pd.DataFrame({"ts": ts, "side": -s[sel], "entry_type": "market", "sl": ext[sel] + s[sel] * 0.1 * a[sel],
                       "tp": c[dd[sel]] - s[sel] * 2.0 * a[sel], "force_exit_ts": fe})
    tt = simulate(bars, od, RAW)
    tt["period"] = per[sel]
    tt = tt[tt.filled & (tt.side * (tt.entry_px - tt.sl0) > 0)].copy()
    tt["pnl"] = 0.5 * tt.r
    comb = curve(pd.concat([v12[["entry_time", "period", "pnl"]], tt[["entry_time", "period", "pnl"]]]))
    for pn in ("OOS 2019-22", "VALID 2023-26"):
        g_ = tt[tt.period == pn]
        dly = g_.groupby(g_.entry_time.dt.normalize()).r.sum()
        de_ = g_.groupby(g_.entry_time.dt.normalize()).pnl.sum()
        dv = v12[v12.period == pn].groupby(v12.entry_time.dt.normalize()).pnl.sum()
        trows.append({"wait_k_h1": k, "period": pn, "trades": len(g_), "per_week": len(g_) / ((4 if pn.startswith("OOS") else 3) * 52),
                      "win": (g_.r > 0).mean(), "tp_hit": (g_.reason == "tp").mean(), "avg_r_net": g_.r.mean(),
                      "day_t": dly.mean() / dly.std(ddof=1) * np.sqrt(len(dly)) if len(dly) > 2 else np.nan,
                      "median_tp_R": ((g_.tp0 - g_.entry_px).abs() / g_.risk).median(),
                      "corr_v1.2": pd.concat([dv, de_], axis=1, sort=True).fillna(0).corr().iloc[0, 1],
                      "v1.2_ret_dd": base_c[pn][2], "combined_ret_dd": comb.get(pn, (0, 0, np.nan))[2],
                      "added_R": comb.get(pn, (0,))[0] - base_c[pn][0]})
    pd.DataFrame({"t_ext": t_ext, "d": dd, "dirn": s, "p": p, "pct": pct, "period": per, "label": y}).to_parquet(
        config.DATA / "reversal" / f"h1_scores_k{k}.parquet")
R = pd.DataFrame(rows)
TR = pd.DataFrame(trows)
g1 = bool((R.set_index(["wait_k_h1", "period"])["lift_top10%"] >= 1.5).groupby(level=0).all().any())
oos = TR[TR.period == "OOS 2019-22"].set_index("wait_k_h1")
bk = int(oos.avg_r_net.idxmax())
both = TR[TR.wait_k_h1 == bk].set_index("period")
g2 = bool(((both.avg_r_net > 0) & (both.combined_ret_dd > both["v1.2_ret_dd"])).all())
IMP = pd.concat(imps, axis=1)
IMP = (IMP / IMP.sum()).mean(1).sort_values(ascending=False).head(15)
md = ["# Reversal model v3 — H1, 2-ATR target (gold, walk-forward 2019–2025)\n", __doc__.replace("\n", "  \n"),
      "## Hit rate (share of candidates that reached 2 ATR before the extreme broke)\n", R.round(4).to_markdown(index=False),
      "\n## Trades (top 10%, 0.5R next to v1.2)\n", TR.round(3).to_markdown(index=False),
      f"\nBest k on OOS: {bk}. G1 (lift ≥ 1.5 both periods, some k): **{'PASS' if g1 else 'FAIL'}**. "
      f"G2 (k={bk} positive in both and improves v1.2's ret÷DD in both): **{'PASS' if g2 else 'FAIL'}**.\n",
      "## Most used features\n", IMP.round(3).to_frame("share_of_gain").to_markdown()]
(config.REPORTS / "reversal_h1.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
