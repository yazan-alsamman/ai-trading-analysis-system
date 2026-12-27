"""More / different levels for v1.2 (user idea 2026-11-25). Pre-registered before running.

PIPELINE = v1.2 exactly (break of a level known before the bar → next open, SL 1.5 × H1 ATR, no TP, out 5 min before USD high
news or 16:55 NY; v1.2 features + group code; walk-forward LightGBM 2019–2025 trained from 2016; top 5% of the config's own
OOS 2019–22 scores trade, top 2% at 2R; ≤ 3 open positions). Only the SET OF LEVELS changes. As in v1.2, levels of different
groups that coincide give separate rows (confluence → stacked positions; this stacking is part of validated v1.2).
Every config is run with 3 model seeds (seed 0 = LightGBM default = v1.2); gates use the 3-seed MEAN.
NEW LEVEL FAMILIES (all causal: value known before the bar opens)
  SHIFT6 / SHIFT12 / SHIFT18  the $25 round grid shifted by $6.25 / $12.50 / $18.75 (fixed, "arbitrary but stable")
  RND10   $10 grid without the $25 multiples        PM     previous calendar month high / low
  LDN     London 02:00–07:00 NY high / low, live from 07:00   ORB   NY opening range 09:30–10:00 high / low, live from 10:00
  PDCO    previous day close and today's open       PIVD   daily pivot P, R1, S1 (previous day H/L/C)
  PIVW    weekly pivot P, R1, S1                    SWH1   last confirmed H1 swing high / low (3 bars each side)
  VWAP    today's VWAP up to the previous bar (tick-volume weighted)
STAGE A (level identity): A-SHIFTxx = BASE with ROUND replaced by one shifted grid; A-SHIFTALL = BASE + the three shifted grids.
  Reading (not a gate): if a shifted grid replacing ROUND gives ≥ 90% of BASE total R in both periods, round-number identity
  does not matter and the level is a timing trigger.
STAGE B (additions): BASE + one family. PASS if, in BOTH OOS 2019–22 and VALID 2023–25: total R ≥ BASE × 1.10, R per unit risk
  ≥ BASE − 0.02, and max drawdown no worse than BASE × 1.20. Families that pass are then re-checked with 3 model seeds
  (mean must still pass), combined, and the combination gets ONE 2026 test (`--final`): train on all dev data, thresholds from the
  walk-forward OOS 2019–2025 scores (as the v1.2 lockbox test); PASS if 2026 total R > BASE's 2026 total R with drawdown no
  worse than BASE × 1.20.
usage: python scripts/levels_expand.py [config ...] [--seeds 3] | --final FAM1,FAM2
"""
import sys
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars
from tsr.levels import _prev_period_hl, build_levels
from tsr.pipeline import PARAMS, apply_v12, trades_from_events
from tsr.setups import LEVEL_GROUPS

FINAL = "--final" in sys.argv
bars = load_bars("XAUUSD", allow_lockbox=FINAL)
cal = cal_mod.load_all() if FINAL else cal_mod.load()
lv = build_levels(bars, 25.0)
idx = bars.index
c, o, h, l = (bars[k].to_numpy() for k in ("close", "open", "high", "low"))
pc = bars.close.shift().to_numpy()
day, mins = lv["day"], lv["mins"].to_numpy()
dkey = day.to_numpy()


def grid(step, off):
    up = np.ceil((pc - off) / step) * step + off
    dn = np.floor((pc - off) / step) * step + off
    return np.where(up == pc, up + step, up), np.where(dn == pc, dn - step, dn)


def window_hl(m0, m1, live_from):
    m = (mins >= m0) & (mins < m1)
    g = bars[m].groupby(dkey[m]).agg(hh=("high", "max"), ll=("low", "min"))
    act = mins >= live_from
    return (np.where(act, g.hh.reindex(dkey).to_numpy(), np.nan), np.where(act, g.ll.reindex(dkey).to_numpy(), np.nan))


EXTRA = {}
for off, name in ((6.25, "SHIFT6"), (12.5, "SHIFT12"), (18.75, "SHIFT18")):
    EXTRA[name] = dict(zip((f"{name}_up", f"{name}_dn"), grid(25.0, off)))
u10, d10 = grid(10.0, 0.0)
EXTRA["RND10"] = {"r10_up": np.where(u10 % 25 == 0, np.nan, u10), "r10_dn": np.where(d10 % 25 == 0, np.nan, d10)}
month = pd.Series(day.dt.to_period("M").astype(str).to_numpy(), index=idx)
EXTRA["PM"] = dict(zip(("pmh", "pml"), _prev_period_hl(bars, month)))
EXTRA["LDN"] = dict(zip(("ldnh", "ldnl"), window_hl(480, 780, 780)))
EXTRA["ORB"] = dict(zip(("orbh", "orbl"), window_hl(930, 960, 960)))
dly = bars.groupby(dkey).agg(o=("open", "first"), h=("high", "max"), l=("low", "min"), c=("close", "last"))
prev = dly.shift(1)
EXTRA["PDCO"] = {"pdc": prev.c.reindex(dkey).to_numpy(), "dop": dly.o.reindex(dkey).to_numpy()}
P = (prev.h + prev.l + prev.c) / 3
EXTRA["PIVD"] = {"pivd_p": P.reindex(dkey).to_numpy(), "pivd_r1": (2 * P - prev.l).reindex(dkey).to_numpy(),
                 "pivd_s1": (2 * P - prev.h).reindex(dkey).to_numpy()}
wk = lv["week"].to_numpy()
wly = bars.groupby(wk).agg(h=("high", "max"), l=("low", "min"), c=("close", "last")).shift(1)
PW = (wly.h + wly.l + wly.c) / 3
EXTRA["PIVW"] = {"pivw_p": PW.reindex(wk).to_numpy(), "pivw_r1": (2 * PW - wly.l).reindex(wk).to_numpy(),
                 "pivw_s1": (2 * PW - wly.h).reindex(wk).to_numpy()}
h1 = bars.resample("1h", label="left", closed="left").agg({"high": "max", "low": "min"}).dropna()
hh, ll = h1.high, h1.low
is_sh = hh == hh.rolling(7, center=True).max()
is_sl = ll == ll.rolling(7, center=True).min()
known = h1.index + pd.Timedelta(hours=4)            # bar k is confirmed when bar k+3 closes
sh = pd.Series(np.where(is_sh, hh, np.nan), index=known).dropna()
sl = pd.Series(np.where(is_sl, ll, np.nan), index=known).dropna()
EXTRA["SWH1"] = {"swh": sh[~sh.index.duplicated()].reindex(idx, method="ffill").to_numpy(),
                 "swl": sl[~sl.index.duplicated()].reindex(idx, method="ffill").to_numpy()}
tp_ = (bars.high + bars.low + bars.close) / 3 * bars.tick_volume
cum_pv = tp_.groupby(dkey).cumsum()
cum_v = bars.tick_volume.astype(float).groupby(dkey).cumsum()
EXTRA["VWAP"] = {"vwap": (cum_pv / cum_v).groupby(dkey).shift(1).to_numpy()}

BASE_GROUPS = {g: {col: lv[col].to_numpy() for col in cols} for g, cols in LEVEL_GROUPS.items()}
ALL_CODES = {g: n for n, g in enumerate(list(LEVEL_GROUPS) + list(EXTRA))}


def events(groups: dict) -> pd.DataFrame:
    ok = (mins >= 30) & (mins < 22 * 60)
    rows = []
    for g, cols in groups.items():
        for col, L in cols.items():
            for kind, mask in (("break_up", (pc < L) & (c > L)), ("break_down", (pc > L) & (c < L))):
                i = np.flatnonzero(mask & ok)
                i = i[i > 0]
                if len(i):
                    rows.append(pd.DataFrame({"i": i, "group": g, "level_col": col, "level": L[i], "kind": kind}))
    ev = pd.concat(rows, ignore_index=True)
    ev["day"] = dkey[ev.i.to_numpy()]
    ev["order"] = ev.group.map(list(groups).index)
    ev = ev.sort_values(["i", "order"]).drop_duplicates(["day", "level_col", "kind", "level"], keep="first")
    return ev.drop(columns=["order", "day"]).reset_index(drop=True)


def config_groups(name: str) -> dict:
    if name == "BASE":
        return dict(BASE_GROUPS)
    if name.startswith("A-SHIFT") and name != "A-SHIFTALL":
        g = {k: v for k, v in BASE_GROUPS.items() if k != "ROUND"}
        g[name[2:]] = EXTRA[name[2:]]
        return g
    if name == "A-SHIFTALL":
        return {**BASE_GROUPS, **{k: EXTRA[k] for k in ("SHIFT6", "SHIFT12", "SHIFT18")}}
    fams = name.replace("B-", "").split("+")
    return {**BASE_GROUPS, **{f: EXTRA[f] for f in fams}}


def wf(t, X, seed):
    year = t.entry_time.dt.year.clip(upper=2025).to_numpy()
    y = (t.r > 0).astype(int).to_numpy()
    p = np.full(len(t), np.nan)
    for Y in range(2019, 2026):
        tr, te = year < Y, year == Y
        if te.any():
            p[te] = LGBMClassifier(**PARAMS, random_state=seed or None).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
    return p


def stats(d):
    out = {}
    for per, m in (("OOS", d.entry_time < pd.Timestamp("2023-01-01", tz="UTC")),
                   ("VALID", (d.entry_time >= pd.Timestamp("2023-01-01", tz="UTC")) & (d.entry_time < pd.Timestamp("2026-01-01", tz="UTC"))),
                   ("2026", d.entry_time >= pd.Timestamp(config.LOCKBOX_START))):
        g = d[m]
        eq = np.cumsum(g.pnl.to_numpy())
        out[f"{per} trades"] = len(g)
        out[f"{per} total R"] = g.pnl.sum()
        out[f"{per} R/risk"] = g.pnl.sum() / max(g.w.sum(), 1e-9)
        out[f"{per} maxDD"] = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min() if len(eq) else 0.0
    return out


def run(name, seed=0):
    t0 = time.time()
    ev = events(config_groups(name))
    t, X = trades_from_events(bars, cal, COST, ev, lv=lv, group_code=ALL_CODES)
    if FINAL:
        dev = (t.entry_time < pd.Timestamp(config.LOCKBOX_START)).to_numpy()
        p = np.full(len(t), np.nan)
        p_wf = wf(t[dev].reset_index(drop=True), X[dev].reset_index(drop=True), seed)
        ref = p_wf[np.isfinite(p_wf)]
        mdl = LGBMClassifier(**PARAMS, random_state=seed or None).fit(X[dev], (t.r[dev] > 0).astype(int))
        p[~dev] = mdl.predict_proba(X[~dev])[:, 1]
        d = apply_v12(t[~dev].reset_index(drop=True), p[~dev], ref, bars, COST)
    else:
        p = wf(t, X, seed)
        ref = p[(t.entry_time >= pd.Timestamp("2019-01-01", tz="UTC")) & (t.entry_time < pd.Timestamp("2023-01-01", tz="UTC"))]
        d = apply_v12(t, p, ref, bars, COST)
    row = {"config": name, "seed": seed, "events/day": len(ev) / len(np.unique(dkey)),
           **stats(d), "minutes": (time.time() - t0) / 60}
    if "group" not in d:
        d = d.merge(t[["entry_idx", "side", "group"]].drop_duplicates(["entry_idx", "side"]), on=["entry_idx", "side"], how="left")
    return row, d


if __name__ == "__main__":
    seeds = int(sys.argv[sys.argv.index("--seeds") + 1]) if "--seeds" in sys.argv else 1
    if FINAL:
        fams = sys.argv[sys.argv.index("--final") + 1]
        names = ["BASE", "B-" + fams]
    else:
        names = [a for a in sys.argv[1:] if not a.startswith("--") and not a.isdigit()] or ["BASE"]
    out = config.REPORTS / ("levels_expand_2026.csv" if FINAL else "levels_expand.csv")
    prev_rows = pd.read_csv(out) if out.exists() and not FINAL else pd.DataFrame()
    for n in names:
        for s in range(seeds):
            row, d = run(n, s)
            if "group" in d:
                gsum = d.groupby("group").pnl.sum().round(1).to_dict()
                row["R by group"] = str(gsum)
            print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in row.items()}, flush=True)
            prev_rows = pd.concat([prev_rows, pd.DataFrame([row])], ignore_index=True)
            prev_rows.to_csv(out, index=False)
