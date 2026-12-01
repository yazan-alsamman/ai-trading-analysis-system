"""INTRA-NQ step 1 (docs/INTRA_NQ.md): NAS100 candidate rows (both sides), features, honest labels (no target and TP 2R).
Reuses tsr.intra5 candidates/rows with an NQ base (pct round grid). Writes data/processed/intra_nq_rows.parquet."""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config, intra5
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import build_levels, htf_atr

COST = INSTRUMENTS["NAS100"]["cost"]
bars = load_bars("NAS100", allow_lockbox=True)
bars = bars[~bars.index.duplicated()].sort_index()
cal = cal_mod.load_all()
lv = build_levels(bars, INSTRUMENTS["NAS100"]["round_step"])
A = htf_atr(bars, "1h", 24).to_numpy()
mins, day = lv["mins"].to_numpy(), lv["day"].to_numpy()
b = {"lv": lv, "A": A, "mins": mins, "day": day, "okm": (mins >= 30) & (mins < 22 * 60 - 10) & np.isfinite(A)}
C = intra5.candidates(bars, b)
print("bars", len(bars), "candidates", len(C), "pullback", int((C.ctype == 0).sum()), "level", int((C.ctype == 1).sum()), flush=True)
R = intra5.rows(bars, b, C, cal)
o = pd.DataFrame({"ts": bars.index[R.i.to_numpy()], "side": R.side.to_numpy(), "entry_type": "market", "sl_dist": R.sl_dist.to_numpy(),
                  "tp_r": np.nan, "time_stop_bars": 0, "force_exit_ts": R.force_exit})
t = simulate(bars, o, COST)
for k in ("filled", "entry_idx", "exit_idx", "entry_px", "risk", "entry_time", "reason", "r"):
    R[k] = t[k].to_numpy()
o["tp_r"] = 2.0
R["r_tp2"] = simulate(bars, o, COST).r.to_numpy()
R = R[R.filled & (R.force_exit <= bars.index[-1])].reset_index(drop=True)
R.to_parquet(config.DATA / "processed" / "intra_nq_rows.parquet")
y = R.entry_time.dt.year
print(R.shape, "per day:", round(R.cid.nunique() / pd.Series(day).nunique(), 1))
print("cost/stop median by year:"); print((COST.effective_spread(bars["spread"])[R.i.to_numpy()] / R.sl_dist).groupby(y).median().round(3).to_string())
print("raw trigger-side R by year:"); print(R[R.with_trigger == 1].groupby(y[R.with_trigger == 1]).r.mean().round(3).to_string())
