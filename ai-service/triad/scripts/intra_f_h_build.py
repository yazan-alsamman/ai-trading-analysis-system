"""INTRA-F Phase H build: the A2/E build (identical code) for 2016-01 → 2026-11-27, plus the 0.9 × H1 ATR stop label (r_atr).
($15 stop, no target). Writes data/processed/intra_f_h_rows.parquet (unique minute × side) and intra_f_h_fam.parquet."""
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
from tsr.setups import level_events  # noqa: E402

STOP = 15.0
P = config.DATA / "processed"
D = load(); bars = D["bars"]; idx = bars.index
b = intra5.base(bars)
A, okm, tday, mins = b["A"], b["okm"], b["day"], b["mins"]
o, h, l, c = (bars[k].to_numpy() for k in ("open", "high", "low", "close"))
N = len(c); pos = np.arange(N)
inwin = (idx >= pd.Timestamp("2016-01-01", tz="UTC")) & (idx < pd.Timestamp("2026-11-27", tz="UTC"))
ok = okm & inwin & np.isfinite(A)
ny = idx.tz_convert("America/New_York")
m15 = np.r_[np.full(15, np.nan), c[15:] - c[:-15]]


def cool(cands, side, gap):
    out = []
    for sd in (1, -1):
        last = -10 ** 9
        for i in cands[side == sd]:
            if i - last >= gap:
                out.append((i, sd)); last = i
    return out


fam = []
# PULLBACK (INTRA-5 definition)
C0 = intra5.candidates(bars, b)
pb = C0[C0.ctype == 0]
pb = pb[ok[pb.i.to_numpy()]]
fam += [(i, t, "PULLBACK") for i, t in zip(pb.i, pb.trig)]
# LEVEL (v1.2 first close-through breaks) with level price
ev = level_events(bars, b["lv"]); ev = ev[ev.kind.str.startswith("break")]
ev = ev[ok[ev.i.to_numpy()]]
lv_side = np.where(ev.kind == "break_up", 1, -1)
fam += [(i, t, "LEVEL") for i, t in zip(ev.i, lv_side)]
# TIMEGRID
tg = np.flatnonzero(ok & (ny.minute % 15 == 14) & np.isfinite(m15))
fam += [(i, int(np.sign(m15[i]) or 1), "TIMEGRID") for i in tg]
# DAYEXT
newday = np.r_[True, tday[1:] != tday[:-1]]
run_hi = pd.Series(h).groupby(tday).cummax().shift(1).to_numpy().copy(); run_lo = pd.Series(l).groupby(tday).cummin().shift(1).to_numpy().copy()
run_hi[newday] = np.nan; run_lo[newday] = np.nan
with np.errstate(invalid="ignore"):
    up, dn = ok & (c > run_hi), ok & (c < run_lo)
cand = np.r_[np.flatnonzero(up), np.flatnonzero(dn)]; sd = np.r_[np.ones(up.sum(), int), -np.ones(dn.sum(), int)]
o_ = np.argsort(cand, kind="stable")
fam += [(i, s, "DAYEXT") for i, s in cool(cand[o_], sd[o_], 15)]
# SESSION
hm = ny.hour * 100 + ny.minute
se = np.flatnonzero(ok & np.isin(hm, [314, 844, 944]) & np.isfinite(m15))
fam += [(i, int(np.sign(m15[i]) or 1), "SESSION") for i in se]
# COMPRESS
H, L = pd.Series(h), pd.Series(l)
hi60 = H.shift(1).rolling(60).max().to_numpy(); lo60 = L.shift(1).rolling(60).min().to_numpy()
with np.errstate(invalid="ignore"):
    tight = (hi60 - lo60) <= 0.6 * A
    up, dn = ok & tight & (c > hi60), ok & tight & (c < lo60)
cand = np.r_[np.flatnonzero(up), np.flatnonzero(dn)]; sd = np.r_[np.ones(up.sum(), int), -np.ones(dn.sum(), int)]
o_ = np.argsort(cand, kind="stable")
fam += [(i, s, "COMPRESS") for i, s in cool(cand[o_], sd[o_], 60)]
# IMPULSE (completed M5 bar)
m5 = bars[["open", "high", "low", "close"]].resample("5min", label="left", closed="left").agg(
    {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
pc = m5.close.shift()
tr5 = np.maximum(m5.high - m5.low, np.maximum((m5.high - pc).abs(), (m5.low - pc).abs()))
atr5 = tr5.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
rng5, body5 = (m5.high - m5.low).to_numpy(), (m5.close - m5.open).to_numpy()
imp = (rng5 >= 1.5 * atr5.shift(1).to_numpy()) & (np.abs(body5) >= 0.6 * rng5)
last_m1 = idx.searchsorted(m5.index + pd.Timedelta(minutes=5), side="left") - 1
okk = imp & (last_m1 >= 0) & (last_m1 < N)
for j in np.flatnonzero(okk):
    i = last_m1[j]
    if ok[i] and idx[i] == m5.index[j] + pd.Timedelta(minutes=4):
        fam.append((i, int(np.sign(body5[j])), "IMPULSE"))
# NEAR-INV
lvl = ev.level.to_numpy() if "level" in ev else None
near_l = np.abs(c[ev.i.to_numpy()] - lvl) <= 10.0
fam += [(i, t, "NEAR-INV") for i, t in zip(ev.i.to_numpy()[near_l], lv_side[near_l])]
pbi, pbt = pb.i.to_numpy(), pb.trig.to_numpy()
ext = np.array([l[j - 4:j + 1].min() if t > 0 else h[j - 4:j + 1].max() for j, t in zip(pbi, pbt)])
near_p = np.abs(c[pbi] - ext) <= 12.0
fam += [(i, t, "NEAR-INV") for i, t in zip(pbi[near_p], pbt[near_p])]

FAM = pd.DataFrame(fam, columns=["i", "trig", "family"]).drop_duplicates(["i", "family", "trig"])
FAM = FAM[FAM.i < N - 2]
print(FAM.family.value_counts().to_dict(), flush=True)
FAM.to_parquet(P / "intra_f_h_fam.parquet")

# unique minutes × both sides: features + labels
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
cal = cal_mod.load_all()
fe = day_end_utc(tday[i])
nxt = next_news_utc(cal, idx[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
t = simulate(bars, pd.DataFrame({"ts": idx[i], "side": s, "entry_type": "market", "sl_dist": STOP, "force_exit_ts": fe}), COST)
for k in ("r", "filled", "entry_idx", "exit_idx", "entry_time"):
    R[k] = t[k].to_numpy()
t2 = simulate(bars, pd.DataFrame({"ts": idx[i], "side": s, "entry_type": "market", "sl_dist": 0.9 * A[i], "force_exit_ts": fe}), COST)
R["r_atr"] = t2.r.to_numpy(); R["exit_idx_atr"] = t2.exit_idx.to_numpy(); R["filled_atr"] = t2.filled.to_numpy()
R = R[R.filled & R.filled_atr].reset_index(drop=True)
R["exit_time"] = idx[np.minimum(np.maximum(R.exit_idx.to_numpy(), R.exit_idx_atr.to_numpy()).astype(int), N - 1)]
R.to_parquet(P / "intra_f_h_rows.parquet")
print("rows", R.shape, "unique minutes", len(U))
