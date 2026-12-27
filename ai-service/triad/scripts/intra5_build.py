"""INTRA-5 step 1 (docs/INTRA5.md): candidate rows (both sides), features and honest labels. Writes data/processed/intra5_rows.parquet."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW, CostModel  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.engine.features import add_range_arrays, context_features  # noqa: E402
from tsr.features import context_arrays, next_news_utc  # noqa: E402
from tsr.levels import build_levels, day_end_utc, htf_atr  # noqa: E402
from tsr.setups import level_events  # noqa: E402

END = pd.Timestamp("2026-11-26 08:00", tz="UTC")
STD = CostModel(commission_per_lot_side=0.0, spread_add=0.22)
b1 = load_bars("XAUUSD", allow_lockbox=True)
b2 = pd.read_parquet(config.DATA / "raw" / "bots" / "gold_m1_2026oct_nov.parquet")
b2 = b2[b2.index > b1.index[-1]]
bars = pd.concat([b1, b2[b1.columns.intersection(b2.columns)]]).sort_index()
bars = bars[~bars.index.duplicated()]
bars = bars[bars.index <= END]
cal = cal_mod.load_all()
lv = build_levels(bars, 25.0)
A = htf_atr(bars, "1h", 24).to_numpy()
mins = lv["mins"].to_numpy(); day = lv["day"].to_numpy()
c = bars.close.to_numpy()
okm = (mins >= 30) & (mins < 22 * 60 - 10) & np.isfinite(A)
print("bars", len(bars), flush=True)

# PULLBACK candidates with a 15-min cool-down per side
m60 = np.r_[np.full(60, np.nan), c[60:] - c[:-60]]
m15 = np.r_[np.full(15, np.nan), c[15:] - c[:-15]]
m5 = np.r_[np.full(5, np.nan), c[5:] - c[:-5]]
up = okm & (m60 >= 0.3 * A) & (m15 > 0) & (m5 < 0)
dn = okm & (m60 <= -0.3 * A) & (m15 < 0) & (m5 > 0)
pb = []
for side, mask in ((1, up), (-1, dn)):
    last = -10 ** 9
    for i in np.flatnonzero(mask):
        if i - last >= 15:
            pb.append((i, side)); last = i
P = pd.DataFrame(pb, columns=["i", "trig"]).assign(ctype=0, lgroup=-1, bbefore=-1)
# LEVEL candidates: v1.2 breaks
ev = level_events(bars, lv)
ev = ev[ev.kind.str.startswith("break")].copy()
ev = ev[okm[ev.i.to_numpy()]]
ev["day"] = day[ev.i.to_numpy()]
ev = ev.sort_values("i")
ev["bbefore"] = ev.groupby("day").cumcount()
GC = {"PD": 0, "PW": 1, "ASIA": 2, "H4": 3, "ROUND": 4}
L = pd.DataFrame({"i": ev.i.to_numpy(), "trig": np.where(ev.kind == "break_up", 1, -1), "ctype": 1,
                  "lgroup": ev.group.map(GC).fillna(-1).to_numpy(), "bbefore": ev.bbefore.to_numpy()})
C = pd.concat([P, L]).sort_values(["i", "ctype"]).reset_index(drop=True)
C["cid"] = np.arange(len(C))
print("candidates", len(C), "PULLBACK", len(P), "LEVEL", len(L), flush=True)
R = pd.concat([C.assign(side=1), C.assign(side=-1)]).sort_values(["cid", "side"]).reset_index(drop=True)
R["with_trigger"] = (R.side == R.trig).astype(int)

# honest labels: market next open, stop 1 x H1 ATR, no TP, 16:55 NY / 5 min before USD high news
ts = bars.index[R.i.to_numpy()]
fe = day_end_utc(day[R.i.to_numpy()])
nxt = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
o = pd.DataFrame({"ts": ts, "side": R.side.to_numpy(), "entry_type": "market", "sl_dist": 1.0 * A[R.i.to_numpy()],
                  "tp_r": np.nan, "time_stop_bars": 0, "force_exit_ts": fe})
for name, cm in (("", GOLD_FXPRO_RAW), ("_std", STD)):
    t = simulate(bars, o, cm)
    R["r" + name] = t.r.to_numpy()
    if name == "":
        for k in ("filled", "entry_idx", "exit_idx", "entry_px", "risk", "entry_time", "reason"):
            R[k] = t[k].to_numpy()
print("simulated", flush=True)
a = add_range_arrays(context_arrays(bars, lv), bars)
F = context_features(a, R.i.to_numpy(), R.side.to_numpy())
R = pd.concat([R.reset_index(drop=True), F.drop(columns=["side"]).reset_index(drop=True)], axis=1)
R = R[R.filled].reset_index(drop=True)
R.to_parquet(config.DATA / "processed" / "intra5_rows.parquet")
print(R.shape, "per day candidates:", round(R.cid.nunique() / pd.Series(day).nunique(), 1))
print("raw net R by year, with_trigger side:")
y = R.entry_time.dt.year
print(R[R.with_trigger == 1].groupby(y[R.with_trigger == 1]).r.mean().round(3).to_string())
