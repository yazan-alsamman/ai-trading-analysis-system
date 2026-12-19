"""INTRA-F Phase A3 build (docs/INTRA_F.md): 7 new candidate families 2024-01 → 2025-12, both sides, the same features and
$15-stop labels as Phase A2. Writes data/processed/intra_f_a3_rows.parquet and intra_f_a3_fam.parquet."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.engine.features import add_range_arrays, context_features  # noqa: E402
from tsr.features import context_arrays, next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402

STOP = 15.0
P = config.DATA / "processed"
D = load(); bars = D["bars"]; idx = bars.index
b = intra5.base(bars)
A, okm, tday, mins = b["A"], b["okm"], b["day"], b["mins"]
o, h, l, c = (bars[k].to_numpy() for k in ("open", "high", "low", "close"))
N = len(c); pos = np.arange(N)
inwin = (idx >= pd.Timestamp("2024-01-01", tz="UTC")) & (idx < pd.Timestamp("2026-01-01", tz="UTC"))
ok = okm & inwin & np.isfinite(A)
ny = idx.tz_convert("America/New_York"); nyhm = ny.hour * 100 + ny.minute
cal = cal_mod.load_all()
fam = []


def first_per(mask, key, side_val, name):
    ii = np.flatnonzero(mask)
    if len(ii) == 0:
        return
    f = pd.Series(ii).groupby(key[ii]).first().to_numpy()
    fam.extend((i, side_val, name) for i in f)


def cool(cands, side, gap, name):
    for sd in (1, -1):
        last = -10 ** 9
        for i in cands[side == sd]:
            if i - last >= gap:
                fam.append((i, sd, name)); last = i


def running_prev(x, key, fn):
    s = pd.Series(x).groupby(key)
    r = (s.cummax() if fn == "max" else s.cummin()).shift(1).to_numpy().copy()
    first = np.r_[True, key[1:] != key[:-1]]
    r[first] = np.nan
    return r


# 1 PREVBAR (previous H1 candle)
hr = idx.floor("h")
hk = pd.factorize(hr)[0]
hh_ = pd.Series(h).groupby(hk).transform("max").to_numpy(); ll_ = pd.Series(l).groupby(hk).transform("min").to_numpy()
hstart = np.r_[True, hk[1:] != hk[:-1]]
prev_hi = np.full(N, np.nan); prev_lo = np.full(N, np.nan)
starts = np.flatnonzero(hstart)
for a_, b_ in zip(starts[1:], np.r_[starts[2:], N]):
    if hr[a_] - hr[a_ - 1] == pd.Timedelta(hours=1):          # the previous bar belongs to the hour just before
        prev_hi[a_:b_] = hh_[a_ - 1]; prev_lo[a_:b_] = ll_[a_ - 1]
with np.errstate(invalid="ignore"):
    first_per(ok & (c > prev_hi), hk, 1, "PREVBAR"); first_per(ok & (c < prev_lo), hk, -1, "PREVBAR")
# 2 HTFEXT (week / month running extremes)
td = pd.DatetimeIndex(tday)
wk = pd.factorize(td.to_period("W-FRI"))[0]; mo = pd.factorize(td.to_period("M"))[0]
cands, sides = [], []
for key in (wk, mo):
    rh, rl = running_prev(h, key, "max"), running_prev(l, key, "min")
    with np.errstate(invalid="ignore"):
        u, d = np.flatnonzero(ok & (c > rh)), np.flatnonzero(ok & (c < rl))
    cands += [u, d]; sides += [np.ones(len(u), int), -np.ones(len(d), int)]
cc, ss = np.concatenate(cands), np.concatenate(sides); o_ = np.argsort(cc, kind="stable")
cc, ss = cc[o_], ss[o_]
keep = np.r_[True, (cc[1:] != cc[:-1]) | (ss[1:] != ss[:-1])]
cool(cc[keep], ss[keep], 60, "HTFEXT")
# 3 SESSBRK
dk = pd.factorize(td)[0]
for lo_hm, hi_hm, after in ((200, 800, 800), (930, 1030, 1030)):
    m = (nyhm >= lo_hm) & (nyhm < hi_hm)
    rh = pd.Series(np.where(m, h, np.nan)).groupby(dk).transform("max").to_numpy()
    rl = pd.Series(np.where(m, l, np.nan)).groupby(dk).transform("min").to_numpy()
    after_m = ok & (nyhm >= after)
    with np.errstate(invalid="ignore"):
        first_per(after_m & (c > rh), dk, 1, "SESSBRK"); first_per(after_m & (c < rl), dk, -1, "SESSBRK")
# 4 REFPX
day_open = pd.Series(o).groupby(dk).transform("first").to_numpy()
p08 = pd.Series(np.where(nyhm == 759, c, np.nan)).groupby(dk).transform("max").to_numpy().copy(); p08[nyhm < 800] = np.nan
wk_open = pd.Series(o).groupby(wk).transform("first").to_numpy()
close_1654 = pd.Series(np.where(nyhm == 1654, c, np.nan)).groupby(dk).transform("max")
prev_close = pd.Series(dk).map(close_1654.groupby(dk).first().shift(1)).to_numpy()
cp = np.r_[np.nan, c[:-1]]
for ref in (day_open, p08, wk_open, prev_close):
    with np.errstate(invalid="ignore"):
        u = np.flatnonzero(ok & (cp <= ref) & (c > ref)); d = np.flatnonzero(ok & (cp >= ref) & (c < ref))
    cc = np.r_[u, d]; ss = np.r_[np.ones(len(u), int), -np.ones(len(d), int)]; o_ = np.argsort(cc, kind="stable")
    cool(cc[o_], ss[o_], 30, "REFPX")
# 5 SECOND-PUSH
sp = []
hi = lo = np.nan; mn_since_hi = mx_since_lo = np.nan; cur = -1
for i in range(N):
    if dk[i] != cur:
        cur = dk[i]; hi, lo = h[i], l[i]; mn_since_hi, mx_since_lo = l[i], h[i]; continue
    if ok[i] and np.isfinite(A[i]):
        if c[i] > hi and hi - mn_since_hi >= 0.5 * A[i]:
            sp.append((i, 1))
        if c[i] < lo and mx_since_lo - lo >= 0.5 * A[i]:
            sp.append((i, -1))
    if h[i] > hi:
        hi = h[i]; mn_since_hi = l[i]
    else:
        mn_since_hi = min(mn_since_hi, l[i])
    if l[i] < lo:
        lo = l[i]; mx_since_lo = h[i]
    else:
        mx_since_lo = max(mx_since_lo, h[i])
if sp:
    sp = np.array(sp); cool(sp[:, 0], sp[:, 1], 15, "SECOND-PUSH")
# 6 POSTNEWS
ev = cal[(cal.currency == "USD") & (cal.importance >= 3)].ts.dt.tz_convert("UTC").drop_duplicates()
ev = pd.DatetimeIndex(ev)
ev = ev[(ev >= idx[0]) & (ev <= idx[-1])]
for lag in (5, 15):
    j = idx.searchsorted(ev + pd.Timedelta(minutes=lag - 1)); k0 = idx.searchsorted(ev - pd.Timedelta(minutes=1))
    good = (j < N) & (k0 < N)
    j, k0, e_ = j[good], k0[good], ev[good]
    exact = (idx[j] == e_ + pd.Timedelta(minutes=lag - 1)) & (idx[k0] == e_ - pd.Timedelta(minutes=1))
    for jj, kk in zip(j[exact], k0[exact]):
        if ok[jj] and c[jj] != c[kk]:
            fam.append((jj, int(np.sign(c[jj] - c[kk])), "POSTNEWS"))
# 7 MA-TURN (M15)
m15 = bars[["close"]].resample("15min", label="left", closed="left").agg({"close": "last"}).dropna()
e20 = m15.close.ewm(span=20, adjust=False).mean(); e50 = m15.close.ewm(span=50, adjust=False).mean()
slope = np.sign(e20.diff()).to_numpy(); xs = np.sign((e20 - e50)).to_numpy()
flip = np.r_[False, (slope[1:] != slope[:-1]) & (slope[1:] != 0) & (slope[:-1] != 0)]
cross = np.r_[False, (xs[1:] != xs[:-1]) & (xs[1:] != 0) & (xs[:-1] != 0)]
last_m1 = idx.searchsorted(m15.index + pd.Timedelta(minutes=15), side="left") - 1
for jx in np.flatnonzero(flip | cross):
    i = last_m1[jx]
    if 0 <= i < N and ok[i] and idx[i] == m15.index[jx] + pd.Timedelta(minutes=14):
        fam.append((i, int(slope[jx] if flip[jx] else xs[jx]), "MA-TURN"))

FAM = pd.DataFrame(fam, columns=["i", "trig", "family"]).astype({"i": int, "trig": int})
FAM = FAM[(FAM.trig != 0) & (FAM.i < N - 2)].drop_duplicates(["i", "family", "trig"])
print(FAM.family.value_counts().to_dict(), flush=True)
FAM.to_parquet(P / "intra_f_a3_fam.parquet")

# unique minutes × both sides: features + labels (identical to Phase A2)
m5 = bars[["high", "low", "close"]].resample("5min", label="left", closed="left").agg({"high": "max", "low": "min", "close": "last"}).dropna()
pc = m5.close.shift()
tr5 = np.maximum(m5.high - m5.low, np.maximum((m5.high - pc).abs(), (m5.low - pc).abs()))
atr5 = tr5.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
U = np.unique(FAM.i.to_numpy())
R = pd.DataFrame({"i": np.repeat(U, 2), "side": np.tile([1, -1], len(U))})
i = R.i.to_numpy(); s = R.side.to_numpy()
a = add_range_arrays(context_arrays(bars, b["lv"]), bars)
F = context_features(a, i, s)
R = pd.concat([R, F[intra5.CTX].reset_index(drop=True)], axis=1)
k5 = np.searchsorted((m5.index + pd.Timedelta(minutes=5)).asi8, (idx[i] + pd.Timedelta(minutes=1)).asi8, side="right") - 1
R["stop_atr"] = STOP / A[i]
R["noise"] = atr5.to_numpy()[k5] / STOP
low15 = np.array([l[j - 14:j + 1].min() for j in i]); high15 = np.array([h[j - 14:j + 1].max() for j in i])
R["inv"] = np.where(s > 0, c[i] - low15, high15 - c[i]) / STOP
R["mins_open"] = mins[i]
fe = day_end_utc(tday[i])
nxt = next_news_utc(cal, idx[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
t = simulate(bars, pd.DataFrame({"ts": idx[i], "side": s, "entry_type": "market", "sl_dist": STOP, "force_exit_ts": fe}), COST)
for k in ("r", "filled", "entry_idx", "exit_idx", "entry_time"):
    R[k] = t[k].to_numpy()
R = R[R.filled].reset_index(drop=True)
R["exit_time"] = idx[np.minimum(R.exit_idx.to_numpy().astype(int), N - 1)]
R.to_parquet(P / "intra_f_a3_rows.parquet")
print("rows", R.shape, "unique minutes", len(U))
