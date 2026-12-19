"""INTRA-REV step 2a (docs/INTRA_REV.md): candidates, features, honest labels. Writes data/processed/intra_rev_rows.parquet."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW  # noqa: E402
from tsr.engine.features import add_range_arrays, context_features  # noqa: E402
from tsr.features import context_arrays, next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402
from tsr.setups import level_events  # noqa: E402

D = load(); bars = D["bars"]; idx = bars.index
b = intra5.base(bars)
A, okm, tday = b["A"], b["okm"], b["day"]
c, h, l, o = (bars[k].to_numpy() for k in ("close", "high", "low", "open"))
N = len(c)
# trading-day running aggregates (18:00 NY roll, b["day"])
cs = pd.Series(c)
grp = pd.Series(tday)
twap = (cs.groupby(tday).cumsum() / (cs.groupby(tday).cumcount() + 1)).to_numpy()
dhigh = pd.Series(h).groupby(tday).cummax().to_numpy()
dlow = pd.Series(l).groupby(tday).cummin().to_numpy()
dopen = pd.Series(o).groupby(tday).transform("first").to_numpy()
sgn = np.sign(c - twap)
newday = np.r_[True, tday[1:] != tday[:-1]]
chg = np.r_[0, (sgn[1:] != sgn[:-1])].astype(int); chg[newday] = 0
twap_cross = pd.Series(chg).groupby(tday).cumsum().to_numpy()
pos = np.arange(N)
is_hi = h >= dhigh; is_lo = l <= dlow
last_hi = pd.Series(np.where(is_hi, pos, np.nan)).groupby(tday).ffill().to_numpy()
last_lo = pd.Series(np.where(is_lo, pos, np.nan)).groupby(tday).ffill().to_numpy()
m5 = np.r_[np.full(5, np.nan), c[5:] - c[:-5]]

cands = []
# 0 FAILBRK: re-close back inside within 15 min of a v1.2 first break
ev = level_events(bars, b["lv"])
ev = ev[ev.kind.str.startswith("break")]
fail_mark = np.zeros(N, int)
for i0, lv_, up in zip(ev.i.to_numpy(), ev.level.to_numpy(), (ev.kind == "break_up").to_numpy()):
    for j in range(i0 + 1, min(i0 + 16, N)):
        if (up and c[j] < lv_) or ((not up) and c[j] > lv_):
            if tday[j] == tday[i0]:
                fail_mark[j] += 1
                if okm[j]:
                    cands.append((j, -1 if up else 1, 0))
            break
failed_so_far = pd.Series(fail_mark).groupby(tday).cumsum().to_numpy()
# 1 STRETCH and 2 EXTREJ with a 30-min cool-down per side
with np.errstate(invalid="ignore"):
    dev = c - twap
    st_up = okm & (dev >= 1.0 * A) & (m5 < 0)          # stretched above, turning down → fade = sell
    st_dn = okm & (dev <= -1.0 * A) & (m5 > 0)
    rj_hi = okm & (pos - last_hi <= 15) & (dhigh - c >= 0.4 * A)   # rejected a fresh high → sell
    rj_lo = okm & (pos - last_lo <= 15) & (c - dlow >= 0.4 * A)
for fam, side, mask in ((1, -1, st_up), (1, 1, st_dn), (2, -1, rj_hi), (2, 1, rj_lo)):
    last = -10 ** 9
    for i in np.flatnonzero(mask):
        if i - last >= 30:
            cands.append((i, side, fam)); last = i
C = pd.DataFrame(cands, columns=["i", "trig", "family"]).sort_values(["i", "family"], kind="stable").reset_index(drop=True)
C["cid"] = np.arange(len(C))
print("candidates", len(C), C.family.value_counts().to_dict(), flush=True)
R = pd.concat([C.assign(side=1), C.assign(side=-1)]).sort_values(["cid", "side"], kind="stable").reset_index(drop=True)
R["with_trigger"] = (R.side == R.trig).astype(int)
i = R.i.to_numpy(); s = R.side.to_numpy().astype(float)
a = add_range_arrays(context_arrays(bars, b["lv"]), bars)
F = context_features(a, i, R.side.to_numpy())
R = pd.concat([R, F[intra5.CTX].reset_index(drop=True)], axis=1)
R["dev_twap"] = s * (c[i] - twap[i]) / A[i]
R["to_high"] = (dhigh[i] - c[i]) / A[i]
R["to_low"] = (c[i] - dlow[i]) / A[i]
R["trend_so_far"] = np.abs(c[i] - dopen[i]) / np.maximum(dhigh[i] - dlow[i], 1e-9)
R["twap_cross"] = twap_cross[i]
R["failed_so_far"] = failed_so_far[i]
R["min_since_high"] = pos[i] - last_hi[i]
R["min_since_low"] = pos[i] - last_lo[i]
# labels: stop 0.75 A, TP 1R, time stop 90, 16:55 NY / news exit
cal = cal_mod.load_all()
ts = idx[i]
fe = day_end_utc(tday[i])
nxt = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
od = pd.DataFrame({"ts": ts, "side": R.side.to_numpy(), "entry_type": "market", "sl_dist": 0.75 * A[i], "tp_r": 1.0,
                   "time_stop_bars": 90, "force_exit_ts": fe})
t = simulate(bars, od, GOLD_FXPRO_RAW)
for k in ("r", "filled", "entry_idx", "exit_idx", "entry_time", "reason", "risk"):
    R[k] = t[k].to_numpy()
R = R[R.filled].reset_index(drop=True)
R.to_parquet(config.DATA / "processed" / "intra_rev_rows.parquet")
y = R.entry_time.dt.year
print(R.shape, "raw R with_trigger by year:")
print(R[R.with_trigger == 1].groupby(y[R.with_trigger == 1]).r.mean().round(3).to_string())
print(R.reason.value_counts(normalize=True).round(2).to_string())
