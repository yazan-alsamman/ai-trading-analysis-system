"""ONE-SHOT 2026 test of reversal model v3 (H1, 2-ATR target, wait k = 3 — chosen on OOS 2019–22).
Model trained on all candidates up to 2025-12-31; threshold = top 10% of the OOS 2019–22 walk-forward scores
(data/reversal/h1_scores_k3.parquet). Same features, label, trade and costs as scripts/reversal_h1.py. Run once.
PASS (fixed before running): 2026 trades net positive AND v1.2 + layer (0.5R) return ÷ max DD above v1.2 alone in 2026.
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
cal = cal_mod.load_all()
bars = load_bars("XAUUSD", allow_lockbox=True)   # gold lockbox already spent; this model never saw 2026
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
keepc = (cands >= 40) & (cands < T - 30)
cands, dirn = cands[keepc], dirn[keepc]


def curve(d):
    out = {}
    for per, g_ in d.groupby("period"):
        dly = g_.groupby(g_.entry_time.dt.normalize()).pnl.sum().sort_index()
        eq = dly.cumsum().to_numpy()
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        out[per] = (g_.pnl.sum(), dd, g_.pnl.sum() / abs(dd) if dd < 0 else np.inf)
    return out



k = 3
d = cands + k
still = np.array([(h[t + 1:t + k + 1].max() < h[t]) if s_ > 0 else (l[t + 1:t + k + 1].min() > l[t]) for t, s_ in zip(cands, dirn)])
still &= (mins[d] <= 1200) & (dayk[d] == dayk[cands]) & (de_i[d] < len(idx) - 1)
t_ext, dd, s = cands[still], d[still], dirn[still]
ext = np.where(s > 0, h[t_ext], l[t_ext])
a = A[t_ext]
y = label(M1h, M1l, last[dd].astype(np.int64), de_i[dd].astype(np.int64), ext, 0.1 * a, c[dd] - s * 2.0 * a, s)
X = features(t_ext, dd, s)
yr = year[dd]
tr, te = yr <= 2025, yr == 2026
m = LGBMClassifier(**PARAMS, random_state=0).fit(X[tr], y[tr])
p = m.predict_proba(X[te])[:, 1]
old = pd.read_parquet(config.DATA / "reversal" / "h1_scores_k3.parquet")
thr = np.quantile(old.loc[old.period == "OOS 2019-22", "p"], 0.90)
sel = p >= thr
yy = y[te]
ts = idx[last[dd[te][sel]]]
fe = day_end_utc(dayk[dd[te][sel]])
nx = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nx.notna() & (nx < fe)), nx)
se, ee, aa, cc = s[te][sel], ext[te][sel], a[te][sel], c[dd[te][sel]]
od = pd.DataFrame({"ts": ts, "side": -se, "entry_type": "market", "sl": ee + se * 0.1 * aa, "tp": cc - se * 2.0 * aa, "force_exit_ts": fe})
tt = simulate(bars, od, RAW)
tt = tt[tt.filled & (tt.side * (tt.entry_px - tt.sl0) > 0)].copy()
tt["pnl"] = 0.5 * tt.r
v = pd.read_csv(config.REPORTS / "lockbox_v12_trades.csv", parse_dates=["entry_time"])
def rdd(dfr):
    dly = dfr.groupby(dfr.entry_time.dt.normalize()).pnl.sum().sort_index()
    eq = dly.cumsum().to_numpy(); dd_ = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
    return dfr.pnl.sum(), dd_, dfr.pnl.sum() / abs(dd_)
b0, b1 = rdd(v), rdd(pd.concat([v[["entry_time", "pnl"]], tt[["entry_time", "pnl"]]]))
dly = tt.groupby(tt.entry_time.dt.normalize()).r.sum()
dv = v.groupby(v.entry_time.dt.normalize()).pnl.sum()
cor = pd.concat([dv, tt.groupby(tt.entry_time.dt.normalize()).pnl.sum()], axis=1, sort=True).fillna(0).corr().iloc[0, 1]
passed = tt.r.mean() > 0 and b1[2] > b0[2]
res = {"2026 candidates": int(te.sum()), "base hit rate": yy.mean(), "selected (top 10%)": int(sel.sum()),
       "hit rate of selected": yy[sel].mean(), "lift": yy[sel].mean() / yy.mean(), "trades": len(tt), "win": (tt.r > 0).mean(),
       "avg_r_net": tt.r.mean(), "total_R (1R units)": tt.r.sum(), "day_t": dly.mean() / dly.std(ddof=1) * np.sqrt(len(dly)),
       "corr with v1.2": cor, "v1.2 2026: total / maxDD / ret÷DD": f"{b0[0]:.1f} / {b0[1]:.1f} / {b0[2]:.2f}",
       "v1.2 + layer 0.5R: total / maxDD / ret÷DD": f"{b1[0]:.1f} / {b1[1]:.1f} / {b1[2]:.2f}"}
monthly = tt.groupby(tt.entry_time.dt.strftime("%Y-%m")).r.agg(["size", "sum", "mean"]).round(2)
NL = "\n"
md = ["# Reversal model v3 - ONE-SHOT 2026 test (2026-01-10 to 2026-11-05)" + NL, __doc__.replace(NL, "  " + NL),
      pd.Series(res).to_frame("value").to_markdown(), NL + "**" + ("PASS" if passed else "FAIL") + "**" + NL,
      "## By month" + NL, monthly.to_markdown()]
(config.REPORTS / "reversal_h1_2026.md").write_text(NL.join(md), encoding="utf-8")
print(NL.join(md[2:]))
