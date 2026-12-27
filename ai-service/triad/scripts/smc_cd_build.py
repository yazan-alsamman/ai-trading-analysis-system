"""SMC-CD step 1 (docs/SMC_CD.md): SMC event candidates, features, honest labels (INTRA-5 C+D TP2 template).
Writes data/processed/smc_cd_rows.parquet."""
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
from tsr.smc import resample, structure_events, sweep_events  # noqa: E402

D = load(); bars = D["bars"]; idx = bars.index
b = intra5.base(bars)
A, okm, tday = b["A"], b["okm"], b["day"]
c = bars.close.to_numpy()
parts = []
tfs = {r: resample(bars[["open", "high", "low", "close"]], r) for r in ("5min", "15min")}


def to_m1(tf, t):
    return idx.searchsorted(pd.DatetimeIndex(tf.close_time.to_numpy()[t]), side="left") - 1


def add(fam, tf, ev, pen_col=None):
    if ev.empty:
        return
    t = ev.t.to_numpy()
    i = to_m1(tf, t)
    parts.append(pd.DataFrame({"i": i, "trig": ev.side.to_numpy().astype(int), "family": fam,
                               "level": ev.level.to_numpy(), "pen": ev[pen_col].to_numpy() if pen_col else 0.0,
                               "swing_age": t - ev.swing_bar.to_numpy(),
                               "tfatr_h1": tf.atr.to_numpy()[t] / np.where(i >= 0, A[np.clip(i, 0, None)], np.nan)}))


tf5, tf15 = tfs["5min"], tfs["15min"]
add(0, tf5, sweep_events(tf5, 2, reclaim=0, min_pen=0.1, max_pen=1.0), "pen_atr"); print("SWEEP", flush=True)
add(1, tf15, sweep_events(tf15, 2, reclaim=0, min_pen=0.1, max_pen=1.0, equal_tol=0.15), "pen_atr"); print("SWEEP_EQ", flush=True)
s15 = structure_events(tf15, 5, "wick", 1.0); add(2, tf15, s15[s15.kind == "BOS"]); print("BOS_DISP", flush=True)
s5 = structure_events(tf5, 3, "close", 0.0); add(3, tf5, s5[s5.kind == "CHoCH"]); print("CHOCH", flush=True)
C = pd.concat(parts)
C = C[(C.i >= 0) & (C.i < len(c) - 2)]
C = C[okm[C.i.to_numpy()]].sort_values(["i", "family"], kind="stable").reset_index(drop=True)
C["cid"] = np.arange(len(C))
print("candidates", len(C), C.family.value_counts().sort_index().to_dict(), flush=True)

R = pd.concat([C.assign(side=1), C.assign(side=-1)]).sort_values(["cid", "side"], kind="stable").reset_index(drop=True)
R["with_trigger"] = (R.side == R.trig).astype(int)
i = R.i.to_numpy(); s = R.side.to_numpy().astype(float)
a = add_range_arrays(context_arrays(bars, b["lv"]), bars)
F = context_features(a, i, R.side.to_numpy())
R = pd.concat([R, F[intra5.CTX].reset_index(drop=True)], axis=1)
R["dist_level"] = s * (c[i] - R.level.to_numpy()) / A[i]
cal = cal_mod.load_all()
ts = idx[i]
fe = day_end_utc(tday[i])
nxt = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
t = simulate(bars, pd.DataFrame({"ts": ts, "side": R.side.to_numpy(), "entry_type": "market", "sl_dist": A[i], "tp_r": 2.0,
                                 "force_exit_ts": fe}), GOLD_FXPRO_RAW)
for k in ("r", "filled", "entry_idx", "exit_idx", "entry_time", "reason", "risk"):
    R[k] = t[k].to_numpy()
R = R[R.filled].reset_index(drop=True)
R["exit_time"] = idx[np.minimum(R.exit_idx.to_numpy().astype(int), len(idx) - 1)]
R.to_parquet(config.DATA / "processed" / "smc_cd_rows.parquet")
print(R.shape, "candidates/day", round(len(C) / pd.Series(tday[C.i.to_numpy()]).nunique(), 1))
