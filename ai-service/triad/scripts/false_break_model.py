"""False breaks filtered by a model — the mirror of v1.2 (user idea, 2026-11-24). Rules and gates fixed before running.

FB1  every FALSE BREAK of v1.2's levels on M1: the candle trades through the level (wick) and CLOSES BACK on the side it
     came from (prev close below, high above, close below → SELL; mirror → BUY). First per (day, level, side).
     Features = v1.2's features; exits = v1.2's (stop 1.5 × H1 ATR, no TP, before news / 16:55 NY).
FB2  the Key Level Rejection setups (M15 close back after a wick through morning levels; reports/key_level_rejection.md),
     with their own exits; features = engine context features + setup facts (level strength, RSI divergence,
     H4 trend against, stop size, target sizes).
Model: LightGBM (v1.2 parameters), walk-forward by year, 3-seed average score. Selection = top 5% of OOS 2019–22
scores, top 2% at 2× (v1.2's rule). Book at 0.5R next to frozen v1.2: signals opposite an open v1.2 position or on
v1.2's own minute are dropped, ≤ 3 positions.
GATES (E2's): combined (v1.2 + book) return ÷ max DD > v1.2 alone in OOS AND VALID; the book positive in both;
day-clustered t ≥ 2 in OOS.
"""
import numpy as np
import pandas as pd

import tsr.pipeline as pl
from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.engine.events import Ctx
from tsr.engine.features import add_range_arrays, context_features
from tsr.engine.label import template_a
from tsr.features import LEVEL_COLS, context_arrays, event_features
from tsr.setups import LEVEL_GROUPS

cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
RAW = gi["cost"]
bars = load_bars("XAUUSD")
ctx = Ctx(bars, cal, gi["round_step"])
arr = add_range_arrays(context_arrays(bars, ctx.lv), bars)
v12 = pd.read_parquet(config.DATA / "engine" / "e2_v12.parquet")
h, l, c = ctx.h, ctx.l, ctx.c
cp = np.r_[np.nan, c[:-1]]


def wf3(t, X):
    ps = []
    for s in (0, 1, 2):
        pl.PARAMS["random_state"] = s
        ps.append(pl.walk_forward(t, X)[0])
    pl.PARAMS.pop("random_state", None)
    return np.mean(ps, axis=0)


def book(t):
    ref = np.sort(t.loc[t.period == "OOS 2019-22", "p"].dropna().to_numpy())
    pct = 100 * (1 - np.searchsorted(ref, t.p.to_numpy(), side="right") / len(ref))
    c_ = t[(pct <= 5) & (t.period != "train-only")].assign(w=lambda x: 0.5 * np.where(pct[x.index] <= 2, 2.0, 1.0))
    c_ = c_.sort_values(["entry_idx", "p"], ascending=[True, False]).drop_duplicates(["entry_idx", "side"])
    v_e, v_x, v_s = v12.entry_idx.to_numpy(), v12.exit_idx.to_numpy(), v12.side.to_numpy()
    vkey = set(zip(v_e, v_s))
    open_, keep = [], []
    for r in c_.itertuples():
        e = r.entry_idx
        if (e, r.side) in vkey or (v_s[(v_e <= e) & (v_x >= e)] != r.side).any():
            continue
        open_ = [p for p in open_ if p[1] >= e]
        if len(open_) >= 3 or any(p[2] != r.side for p in open_):
            continue
        open_.append((e, r.exit_idx, r.side))
        keep.append(r.Index)
    b = c_.loc[keep].copy()
    b["pnl"] = b.w * b.r
    return b


def curve(tr):
    out = {}
    for per, g in tr.groupby("period"):
        dly = g.groupby(g.entry_time.dt.normalize()).pnl.sum().sort_index()
        eq = dly.cumsum().to_numpy()
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        out[per] = (g.pnl.sum(), dd, g.pnl.sum() / abs(dd) if dd < 0 else np.inf)
    return out


def judge(name, b):
    base, comb = curve(v12), curve(pd.concat([v12[["entry_time", "period", "pnl"]], b[["entry_time", "period", "pnl"]]]))
    rows = []
    for per in ("OOS 2019-22", "VALID 2023-26"):
        g = b[b.period == per]
        dly = g.groupby(g.entry_time.dt.normalize()).r.sum()
        dv = v12[v12.period == per].groupby(v12.entry_time.dt.normalize()).pnl.sum()
        both = pd.concat([dv, g.groupby(g.entry_time.dt.normalize()).pnl.sum()], axis=1, sort=True).fillna(0)
        rows.append({"book": name, "period": per, "trades": len(g),
                     "per_week": len(g) / ({"OOS 2019-22": 4, "VALID 2023-26": 3}[per] * 52),
                     "win": (g.r > 0).mean(), "flat_avg_r": g.r.mean(),
                     "day_t": dly.mean() / dly.std(ddof=1) * np.sqrt(len(dly)) if len(dly) > 2 else np.nan,
                     "corr_with_v1.2": both.corr().iloc[0, 1],
                     "v1.2_ret_dd": base[per][2], "combined_ret_dd": comb[per][2],
                     "v1.2_total_R": base[per][0], "combined_total_R": comb[per][0]})
    return rows


# ---------------- FB1
ev = []
for g, cols in LEVEL_GROUPS.items():
    for col in cols:
        L = ctx.lv[col].to_numpy()
        dn = (cp < L) & (h > L) & (c < L)
        up = (cp > L) & (l < L) & (c > L)
        for side, m in ((-1, dn), (1, up)):
            i = np.flatnonzero(m & (ctx.mins >= 30) & (ctx.mins < 1320))
            ev.append(pd.DataFrame({"i": i, "side": side, "level": L[i], "col": col, "group": g}))
ev = pd.concat(ev, ignore_index=True)
ev["day"] = ctx.day[ev.i.to_numpy()]
ev = ev.sort_values("i", kind="stable").drop_duplicates(["day", "col", "level", "side"]).reset_index(drop=True)
ev["bb"] = ev.groupby("day").cumcount()
gcode = {g: n for n, g in enumerate(LEVEL_GROUPS)}
X1 = event_features(arr, ev.i.to_numpy(), ev.side.to_numpy(), ev.level.to_numpy(), ev.group.map(gcode).to_numpy(),
                    ev.bb.to_numpy())
t1 = template_a(bars, cal, RAW, ev.i.to_numpy(), ev.side.to_numpy(), ctx.atr_h1, ctx.day)
k = t1.filled.to_numpy()
t1, X1 = t1[k].reset_index(drop=True), X1[k].reset_index(drop=True)
t1["p"] = wf3(t1, X1)
raw1 = t1[t1.period != "train-only"].groupby("period").r.mean()
b1 = book(t1)
rows = judge("FB1 false breaks of v1.2 levels + model", b1)

# ---------------- FB2
S = pd.read_parquet(config.DATA / "engine" / "klr_setups.parquet")
ii = S.i.to_numpy()
X2 = context_features(arr, ii, S.side.to_numpy())
X2["strength"] = S.strength.to_numpy()
X2["div"] = S["div"].astype(int).to_numpy()
X2["against_h4"] = S.against_h4.astype(int).to_numpy()
X2["stop_atr"] = np.abs(c[ii] - S.sl.to_numpy()) / ctx.atr_h1[ii]
X2["tp_r"] = S.tp_r.to_numpy()
X2["partial_r"] = S.partial_r.to_numpy()
t2 = simulate(bars, S[["ts", "side", "entry_type", "sl", "partial_r", "partial_frac", "tp_r", "force_exit_ts"]], RAW)
t2["period"] = np.where(t2.entry_time < pd.Timestamp("2019-01-01", tz="UTC"), "train-only",
                        np.where(t2.entry_time < pd.Timestamp("2023-01-01", tz="UTC"), "OOS 2019-22", "VALID 2023-26"))
k = t2.filled.to_numpy()
t2, X2 = t2[k].reset_index(drop=True), X2[k].reset_index(drop=True)
t2["p"] = wf3(t2, X2)
raw2 = t2[t2.period != "train-only"].groupby("period").r.mean()
b2 = book(t2)
rows += judge("FB2 Key Level Rejection setups + model", b2)

R = pd.DataFrame(rows)
gates = {}
for name in R.book.unique():
    g = R[R.book == name].set_index("period")
    gates[name] = bool((g.combined_ret_dd > g["v1.2_ret_dd"]).all() and (g.flat_avg_r > 0).all()
                       and g.loc["OOS 2019-22", "day_t"] >= 2)
md = ["# False breaks + model (mirror of v1.2)\n", __doc__.replace("\n", "  \n"),
      f"Rows: FB1 {len(t1):,} false breaks (unfiltered avg net R: {raw1.round(3).to_dict()}); "
      f"FB2 {len(t2):,} setups (unfiltered: {raw2.round(3).to_dict()}).\n",
      R.round(3).to_markdown(index=False), "\n## Gates (all must pass)\n",
      "\n".join(f"- {k}: **{'PASS' if v else 'FAIL'}**" for k, v in gates.items())]
(config.REPORTS / "false_break_model.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
