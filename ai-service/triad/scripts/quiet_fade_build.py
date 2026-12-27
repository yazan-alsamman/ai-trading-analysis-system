"""QUIET-FADE step 2a (docs/QUIET_FADE.md): candidates on forecast-quiet days, features, honest labels.
Writes data/processed/quiet_fade_rows.parquet."""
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

P = config.DATA / "processed"
D = load(); bars = D["bars"]; idx = bars.index
b = intra5.base(bars)
A, tday, mins = b["A"], b["day"], b["mins"]
c, h, l, o = (bars[k].to_numpy() for k in ("close", "high", "low", "open"))
N = len(c); pos = np.arange(N)

F = pd.read_parquet(P / "quiet_fade_forecast.parquet")
F["E"] = np.exp(F.pred) * F.atr_d1
Q = F[(F.pred_q <= 2) & F.E.notna()].set_index("day")
dser = pd.Series(tday)
E = dser.map(Q.E).to_numpy(dtype=float)                  # NaN on non-quiet days
predb = dser.map(Q.pred).to_numpy(dtype=float)
quiet = np.isfinite(E)
win = quiet & (mins >= 480) & (mins < 1370) & np.isfinite(A)   # 02:00 → 16:50 NY candidate window

# running aggregates
cs = pd.Series(c)
twap = (cs.groupby(tday).cumsum() / (cs.groupby(tday).cumcount() + 1)).to_numpy()
w02 = quiet & (mins >= 480) & (mins < 1375)
key02 = np.where(w02, pd.factorize(tday)[0], -1)


def run_agg(mask, key):
    """running high/low, position of last high/low, first open, inside groups where mask holds."""
    hh = np.full(N, np.nan); ll = np.full(N, np.nan); lh = np.full(N, np.nan); lo_ = np.full(N, np.nan)
    op = np.full(N, np.nan); start = np.full(N, np.nan)
    ii = np.flatnonzero(mask)
    s = pd.DataFrame({"k": key[ii], "h": h[ii], "l": l[ii], "o": o[ii], "p": ii})
    g = s.groupby("k")
    hh[ii] = g.h.cummax().to_numpy(); ll[ii] = g.l.cummin().to_numpy()
    op[ii] = g.o.transform("first").to_numpy(); start[ii] = g.p.transform("first").to_numpy()
    ish = s.h.to_numpy() >= hh[ii]; isl = s.l.to_numpy() <= ll[ii]
    lh[ii] = pd.Series(np.where(ish, ii, np.nan)).groupby(s.k.to_numpy()).ffill().to_numpy()
    lo_[ii] = pd.Series(np.where(isl, ii, np.nan)).groupby(s.k.to_numpy()).ffill().to_numpy()
    return hh, ll, lh, lo_, op, start


hi02, lo02, _, _, op02, st02 = run_agg(w02, key02)
sg = np.sign(c - twap)
cr = np.zeros(N, int)
cr[1:] = (w02[1:] & w02[:-1] & (sg[1:] != sg[:-1]) & (sg[1:] != 0) & (key02[1:] == key02[:-1])).astype(int)
cross02 = np.zeros(N); ii = np.flatnonzero(w02)
cross02[ii] = pd.Series(cr[ii]).groupby(key02[ii]).cumsum().to_numpy()

SESS = {"LDN": (480, 1020), "NY": (840, 1375)}
sess = {}
for nm, (a0, a1) in SESS.items():
    m = quiet & (mins >= a0) & (mins < a1)
    k = np.where(m, pd.factorize(tday)[0], -1)
    sess[nm] = (m, a0) + run_agg(m, k)

m5 = np.r_[np.full(5, np.nan), c[5:] - c[:-5]]
cands = []
with np.errstate(invalid="ignore"):
    dev = c - twap
    for side, mask in ((-1, win & (dev >= 0.30 * E) & (m5 < 0)), (1, win & (dev <= -0.30 * E) & (m5 > 0))):
        last = -10 ** 9
        for i in np.flatnonzero(mask):
            if i - last >= 30:
                cands.append((i, side, 0)); last = i
    for nm, (m, a0, hh, ll, lh, lo_, op, st) in sess.items():
        ok = win & m & (mins >= a0 + 15)
        for side, mask in ((-1, ok & (pos - lh <= 15) & (hh - c >= 0.10 * E)), (1, ok & (pos - lo_ <= 15) & (c - ll >= 0.10 * E))):
            last = -10 ** 9
            for i in np.flatnonzero(mask):
                if i - last >= 30:
                    cands.append((i, side, 1)); last = i
# PDFAIL: first close-through of PDH / PDL in the window per day, re-close inside within 15 min
arr = context_arrays(bars, b["lv"])
pdh, pdl = arr["pdh"], arr["pdl"]
for lvl, up in ((pdh, True), (pdl, False)):
    with np.errstate(invalid="ignore"):
        thr = (c > lvl) & (np.r_[np.nan, c[:-1]] <= lvl) if up else (c < lvl) & (np.r_[np.nan, c[:-1]] >= lvl)
    first = pd.Series(np.flatnonzero(thr & w02)).groupby(tday[np.flatnonzero(thr & w02)]).first()
    for k0 in first.to_numpy():
        for j in range(k0 + 1, min(k0 + 16, N)):
            if tday[j] != tday[k0]:
                break
            if (up and c[j] < lvl[j]) or ((not up) and c[j] > lvl[j]):
                if win[j]:
                    cands.append((j, -1 if up else 1, 2))
                break
C = pd.DataFrame(cands, columns=["i", "trig", "family"]).sort_values(["i", "family"], kind="stable").reset_index(drop=True)
C["cid"] = np.arange(len(C))
print("candidates", len(C), C.family.value_counts().to_dict(), "quiet days", int(Q.shape[0]), flush=True)

R = pd.concat([C.assign(side=1), C.assign(side=-1)]).sort_values(["cid", "side"], kind="stable").reset_index(drop=True)
R["with_trigger"] = (R.side == R.trig).astype(int)
i = R.i.to_numpy(); s = R.side.to_numpy().astype(float)
a = add_range_arrays(arr, bars)
Fx = context_features(a, i, R.side.to_numpy())
R = pd.concat([R, Fx[intra5.CTX].reset_index(drop=True)], axis=1)
Ei = E[i]
R["pred"] = predb[i]
R["E_h1"] = Ei / A[i]
R["dev_twap_E"] = s * (c[i] - twap[i]) / Ei
R["used_E"] = (hi02[i] - lo02[i]) / Ei
in_ny = mins[i] >= 840
shh = np.where(in_ny, sess["NY"][2][i], sess["LDN"][2][i]); sll = np.where(in_ny, sess["NY"][3][i], sess["LDN"][3][i])
slh = np.where(in_ny, sess["NY"][4][i], sess["LDN"][4][i]); sllo = np.where(in_ny, sess["NY"][5][i], sess["LDN"][5][i])
R["to_sess_high_E"] = (shh - c[i]) / Ei
R["to_sess_low_E"] = (c[i] - sll) / Ei
R["min_since_sess_high"] = i - slh
R["min_since_sess_low"] = i - sllo
R["trend02"] = np.abs(c[i] - op02[i]) / np.maximum(hi02[i] - lo02[i], 1e-9)
R["cross02"] = cross02[i]
R["min_since_02"] = mins[i] - 480
R["day"] = tday[i]
cal = cal_mod.load_all()
ts = idx[i]
fe = day_end_utc(tday[i])
nxt = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
od = pd.DataFrame({"ts": ts, "side": R.side.to_numpy(), "entry_type": "market", "sl_dist": 0.20 * Ei, "tp_r": 1.0,
                   "time_stop_bars": 90, "force_exit_ts": fe})
t = simulate(bars, od, GOLD_FXPRO_RAW)
for k in ("r", "filled", "entry_idx", "exit_idx", "entry_time", "reason", "risk"):
    R[k] = t[k].to_numpy()
R = R[R.filled].reset_index(drop=True)
R["exit_time"] = idx[np.minimum(R.exit_idx.to_numpy().astype(int), N - 1)]
R.to_parquet(P / "quiet_fade_rows.parquet")
print(R.shape, "candidates/quiet day", round(len(C) / Q.shape[0], 2))
print(R.reason.value_counts(normalize=True).round(2).to_string())
