"""SWING-D step 1 (docs/SWING_D.md): decision rows (both sides), features, honest multi-day labels with swap.
Writes data/processed/swing_d_rows.parquet."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config  # noqa: E402
from tsr.backtest import apply_swap, simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import context_arrays  # noqa: E402
from tsr.levels import build_levels, day_end_utc  # noqa: E402

D = load(); bars = D["bars"]; idx = bars.index
lv = build_levels(bars, 25.0)
a = context_arrays(bars, lv)
mins, day = lv["mins"].to_numpy(), lv["day"].to_numpy()
o, h, l, c = (bars[k].to_numpy() for k in ("open", "high", "low", "close"))
atr_d = a["atr_d1"]

# ---- completed-day table (trading day = 18:00 NY → 17:00 NY)
g = bars.groupby(day)
Dd = pd.DataFrame({"o": g.open.first(), "h": g.high.max(), "l": g.low.min(), "c": g.close.last()})
sess = np.select([mins < 480, mins < 840], [0, 1], 2)                 # Asia 18-02, London 02-08, NY 08-17 (NY clock)
for k, nm in enumerate(("asia", "ldn", "ny")):
    m = sess == k
    gs = pd.DataFrame({"d": day[m], "o": o[m], "c": c[m]}).groupby("d")
    Dd[f"mv_{nm}"] = gs.c.last() - gs.o.first()
Dd = Dd.fillna({"mv_asia": 0, "mv_ldn": 0, "mv_ny": 0})
pc = Dd.c.shift()
tr = np.maximum(Dd.h - Dd.l, np.maximum((Dd.h - pc).abs(), (Dd.l - pc).abs()))
Dd["atr"] = tr.ewm(alpha=1 / 14, adjust=False, min_periods=5).mean()
Dd["atr5_20"] = tr.rolling(5).mean() / tr.rolling(20).mean()
rng = Dd.h - Dd.l
Dd["clv"] = (Dd.c - Dd.l) / rng.replace(0, np.nan)
Dd["rng_atr"] = rng / Dd.atr
Dd["inside"] = ((Dd.h <= Dd.h.shift()) & (Dd.l >= Dd.l.shift())).astype(int)
Dd["nr4"] = (rng <= rng.rolling(4).min()).astype(int); Dd["nr7"] = (rng <= rng.rolling(7).min()).astype(int)
for k in (1, 3, 5, 10, 20):
    Dd[f"ret{k}"] = (Dd.c - Dd.c.shift(k)) / Dd.atr
Dd["hi20"] = (Dd.h.rolling(20).max() - Dd.c) / Dd.atr; Dd["lo20"] = (Dd.c - Dd.l.rolling(20).min()) / Dd.atr
up = (Dd.c > Dd.o).astype(int)
Dd["streak"] = up.groupby((up != up.shift()).cumsum()).cumcount().add(1) * np.where(up > 0, 1, -1)
mv = (Dd.c - Dd.o).abs().replace(0, np.nan)
for nm in ("asia", "ldn", "ny"):
    Dd[f"share_{nm}"] = Dd[f"mv_{nm}"] / mv * np.sign(Dd.c - Dd.o)   # signed share of the day's move made in that session
PREV = Dd.shift(1)                                                     # only COMPLETED days are known at a decision

# ---- decision points: six per day, close of the minute before 22,02,06,10,14,16 NY
DEC = (239, 479, 719, 959, 1199, 1319)
ok = np.isin(mins, DEC) & np.isfinite(atr_d) & (atr_d > 0)
I = np.flatnonzero(ok)
days_sorted = np.array(sorted(pd.unique(day)))
pos = np.searchsorted(days_sorted, day[I])
keep = pos + 2 < len(days_sorted)
I, pos = I[keep], pos[keep]
exit_day = days_sorted[pos + 2]
fe = day_end_utc(pd.DatetimeIndex(exit_day), minutes_before=10)        # 16:50 NY of the 2nd trading day after
fe = fe[: len(I)]
# partial current-day state at the decision bar
dopen = a["day_open"][I]; dhi = a["day_high"][I]; dlo = a["day_low"][I]
R = pd.DataFrame({"i": I, "dec_min": mins[I], "dow": a["dow"][I]})
P = PREV.reindex(day[I]).reset_index(drop=True)
R = pd.concat([R, P.drop(columns=["o", "h", "l", "c", "mv_asia", "mv_ldn", "mv_ny"]).add_prefix("pd_")], axis=1)
R["cur_move"] = (c[I] - dopen) / atr_d[I]
R["cur_rng"] = (dhi - dlo) / atr_d[I]
R["cur_clv"] = (c[I] - dlo) / np.maximum(dhi - dlo, 1e-9)
R["to_pwh"] = (a["pwh"][I] - c[I]) / atr_d[I]; R["to_pwl"] = (c[I] - a["pwl"][I]) / atr_d[I]
R["trend_h4"] = (c[I] - a["ema20_h4"][I]) / atr_d[I]
R["vol_regime"] = a["vol_regime"][I]
R["h1_d1"] = a["atr_h1"][I] / atr_d[I]
R["exit_ts"] = fe
R = pd.concat([R.assign(side=1), R.assign(side=-1)]).sort_values(["i", "side"], kind="stable").reset_index(drop=True)
SIGNED = [col for col in R.columns if col.startswith(("pd_ret", "pd_clv", "pd_share", "pd_streak")) or col in ("cur_move", "cur_clv", "trend_h4")]
for col in SIGNED:                                     # make directional features side-relative
    if col in ("pd_clv", "cur_clv"):
        R[col] = np.where(R.side > 0, R[col], 1 - R[col])
    else:
        R[col] = R[col] * R.side
R["to_hi20"] = np.where(R.side > 0, R.pd_hi20, R.pd_lo20); R["to_lo20"] = np.where(R.side > 0, R.pd_lo20, R.pd_hi20)
R["to_wk_ahead"] = np.where(R.side > 0, R.to_pwh, R.to_pwl); R["to_wk_behind"] = np.where(R.side > 0, R.to_pwl, R.to_pwh)
R = R.drop(columns=["pd_hi20", "pd_lo20", "to_pwh", "to_pwl", "pd_atr"])
# ---- labels
ordr = pd.DataFrame({"ts": idx[R.i.to_numpy()], "side": R.side.to_numpy(), "entry_type": "market", "sl_dist": atr_d[R.i.to_numpy()],
                     "tp_r": np.nan, "time_stop_bars": 0, "force_exit_ts": R.exit_ts})
for name, tp in (("r", np.nan), ("r_tp2", 2.0)):
    o_ = ordr.assign(tp_r=tp)
    t = simulate(bars, o_, COST)
    ok_ = t.filled.to_numpy()
    t2 = apply_swap(t[ok_], -6.3, 1.6)
    col = np.full(len(R), np.nan); col[ok_] = t2.r.to_numpy()
    R[name] = col
    if name == "r":
        for k_ in ("filled", "entry_idx", "exit_idx", "entry_time", "exit_time", "risk"):
            R[k_] = t[k_].to_numpy()
R = R[R.filled & R.r.notna()].reset_index(drop=True)
R.to_parquet(config.DATA / "processed" / "swing_d_rows.parquet")
y = R.entry_time.dt.year
print(R.shape, "rows/yr ~", int(len(R) / y.nunique()))
print("raw avg R by year (all rows, both sides avg = cost+swap drag):"); print(R.groupby(y).r.mean().round(3).to_string())
print("long-only avg R by year:"); print(R[R.side > 0].groupby(y[R.side > 0]).r.mean().round(3).to_string())
print("median stop $ 2025-26:", R[R.entry_time >= "2025-01-01"].risk.median().round(1))
