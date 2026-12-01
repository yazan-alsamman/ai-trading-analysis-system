"""Parity: the live path (45-day buffer ending at the signal bar, src/tsr/intra5.py) vs the research rows (full history).
Checks candidate presence, feature values and live-model scores on random candidate minutes."""
import pickle, sys
import numpy as np, pandas as pd
sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402  (same bars as the research build)
from tsr import calendar as cal_mod, config, intra5  # noqa: E402
D = load(); bars = D["bars"]; cal = cal_mod.load_all()
R = pd.read_parquet(config.DATA / "processed" / "intra5_rows.parquet")
assert [c for c in R.columns if c in intra5.FEAT] == [c for c in intra5.FEAT], "feature order differs"
art = pickle.load(open(config.ROOT / "models" / "intra5_live.pkl", "rb"))
rng = np.random.default_rng(3)
pool = R[(R.entry_time >= "2025-06-01")].i.unique()
test = rng.choice(pool, 120, replace=False)
miss, diffs, sd = 0, [], []
for i in test:
    lo = bars.index.searchsorted(bars.index[i] - pd.Timedelta(days=120))
    buf = bars.iloc[lo:i + 1]
    b = intra5.base(buf)
    C = intra5.candidates(buf, b, start_i=len(buf) - 1)
    ref = R[R.i == i]
    if C.empty:
        miss += 1; continue
    L = intra5.rows(buf, b, C, cal)
    for side in (1, -1):
        a_ = L[L.side == side][intra5.FEAT].iloc[0]; r_ = ref[ref.side == side][intra5.FEAT].iloc[0]
        diffs.append((a_ - r_).abs())
        sd.append(abs(art["model"].predict_proba(a_.to_frame().T.astype(float))[0, 1] - art["model"].predict_proba(r_.to_frame().T.astype(float))[0, 1]))
Df = pd.DataFrame(diffs)
print("minutes tested", len(test), " candidate missing in live:", miss)
print("max |diff| per feature:"); print(Df.max().round(5).to_string())
print("score |diff|: median %.5f  95%% %.5f  max %.5f" % (np.median(sd), np.quantile(sd, .95), max(sd)))
nov = R[(R.entry_time >= "2026-11-01")]
s = art["model"].predict_proba(nov[intra5.FEAT])[:, 1]
sel = nov[s >= art["thr"]].drop_duplicates("i")
print("Nov 2026 with the live model: selected minutes", len(sel), "per trading day", round(len(sel) / nov.entry_time.dt.date.nunique(), 2))
p_res = np.load(config.DATA / "processed" / "intra5_scores_trail12.npy")
m = (R.entry_time >= "2026-11-01").to_numpy()
print("Nov 2026 research TRAIL12 vs live model score corr:", np.corrcoef(p_res[m], s)[0, 1].round(4))
months = pd.period_range("2026-08", "2026-10", freq="M")
mm = R.entry_time.dt.tz_convert(None).dt.to_period("M")
prev = mm.isin(months).to_numpy() & np.isfinite(p_res)
nd = R[prev].entry_time.dt.date.nunique()
thr_res = intra5.threshold(p_res[prev], nd)
print("threshold research %.4f vs live %.4f" % (thr_res, art["thr"]))
print("research selected minutes Nov:", R[m & (p_res >= thr_res)].i.nunique())
