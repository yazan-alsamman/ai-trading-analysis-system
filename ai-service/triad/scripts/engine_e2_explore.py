"""Engine E2 — EXPLORATORY threshold sweep, requested by the user AFTER seeing E2 (2026-11-24).
⚠ DATA SNOOPING: these cut-offs are chosen after looking at OOS and VALID. Nothing here is a validated result;
any cut-off picked from this table needs the 2026 one-shot and the forward demo to count.

Same rows, features, labels, 3-seed walk-forward scores and book rules as scripts/engine_e2.py (engine at 0.5R next to
frozen v1.2, overlaps/opposites dropped, ≤3 positions, ≤4/day, top fifth of the selected at 2×). Only the cut-off
changes: the engine row score's OOS percentile (top 0.25% … top 5% of rows).
Caches rows + scores in data/engine/e2_rows.parquet and the v1.2 book in data/engine/e2_v12.parquet.
"""
import numpy as np
import pandas as pd

import tsr.pipeline as pl
from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.daily import build_daily
from tsr.data import load_bars
from tsr.engine.events import Ctx, all_events
from tsr.engine.features import add_range_arrays, row_features
from tsr.engine.label import template_a
from tsr.engine.points import FAMILY_CODE, cooldown, event_rows
from tsr.features import context_arrays
from sklearn.linear_model import Ridge

OUT = config.DATA / "engine"
cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
RAW = gi["cost"]
bars = load_bars("XAUUSD")
ctx = Ctx(bars, cal, gi["round_step"])
rows_f, v12_f = OUT / "e2_rows.parquet", OUT / "e2_v12.parquet"

if rows_f.exists() and v12_f.exists():
    t = pd.read_parquet(rows_f)
    v12 = pd.read_parquet(v12_f)
else:
    arr = add_range_arrays(context_arrays(bars, ctx.lv), bars)
    D = build_daily(bars, ctx.lv, arr, cal)
    h_, l_ = bars.high.to_numpy(), bars.low.to_numpy()
    D["y"] = np.log(np.array([(h_[i + 1:x + 1].max() - l_[i + 1:x + 1].min()) for i, x in zip(D.i, D.x)]) / D.atr_d1)
    VF = [c for c in D.columns if c not in ("day", "i", "x", "ts", "move_atr", "dir_up", "trend_day", "atr_d1", "atr_h1", "y")]
    D["year"] = D.ts.dt.year
    vol_fc = pd.Series(np.nan, index=pd.to_datetime(D.day))
    for Y in range(2018, 2027):
        tr, te = (D.year < Y).to_numpy(), (D.year == Y).to_numpy()
        if tr.sum() < 300 or te.sum() == 0:
            continue
        Xv = D[VF].astype(float)
        med = Xv[tr].median()
        mu, sd = Xv[tr].fillna(med).mean(), Xv[tr].fillna(med).std().replace(0, 1)
        r = Ridge(alpha=10).fit((Xv[tr].fillna(med) - mu) / sd, D.y[tr])
        vol_fc.iloc[np.flatnonzero(te)] = r.predict((Xv[te].fillna(med) - mu) / sd)
    ev = cooldown(all_events(ctx), bars.index)
    rows = event_rows(ev, ctx.day)
    X = row_features(arr, rows)
    ii = rows.i.to_numpy()
    X["vol_fc_day"] = np.where(ctx.mins[ii] >= 480, vol_fc.reindex(pd.to_datetime(ctx.day[ii])).to_numpy(), np.nan)
    t = template_a(bars, cal, RAW, ii, rows.side.to_numpy(), ctx.atr_h1, ctx.day)
    k = t.filled.to_numpy()
    t, X, rows = t[k].reset_index(drop=True), X[k].reset_index(drop=True), rows[k].reset_index(drop=True)
    ps = []
    for s in (0, 1, 2):
        pl.PARAMS["random_state"] = s
        ps.append(pl.walk_forward(t, X)[0])
    pl.PARAMS.pop("random_state", None)
    t["p"] = np.mean(ps, axis=0)
    t["row_family"] = rows.row_family.to_numpy()
    keep = ["sig_i", "side", "entry_idx", "exit_idx", "entry_time", "exit_time", "r", "period", "p", "row_family", "reason"]
    t = t[keep]
    t.to_parquet(rows_f)
    t12, X12 = pl.build_trades(bars, cal, RAW, gi["round_step"], k=1.5)
    p12, _ = pl.walk_forward(t12, X12)
    ref12 = p12[(t12.period == "OOS 2019-22").to_numpy() & np.isfinite(p12)]
    v12 = pl.apply_v12(t12, p12, ref12, bars, RAW)
    v12 = v12[v12.period != "train-only"].reset_index(drop=True)[["entry_idx", "exit_idx", "side", "r", "w", "pnl",
                                                                   "period", "entry_time"]]
    v12.to_parquet(v12_f)


def engine_book(t, thr, thr2):
    c = t[(t.p >= thr) & (t.period != "train-only")].sort_values(["entry_idx", "p"], ascending=[True, False])
    c = c.drop_duplicates(["entry_idx", "side"])
    v_e, v_x, v_s = v12.entry_idx.to_numpy(), v12.exit_idx.to_numpy(), v12.side.to_numpy()
    v_key = set(zip(v_e, v_s))
    open_e, taken, per_day = [], [], {}
    for r in c.itertuples():
        e = r.entry_idx
        if (e, r.side) in v_key:
            continue
        m = (v_e <= e) & (v_x >= e)
        if (v_s[m] != r.side).any():
            continue
        open_e = [p for p in open_e if p[1] >= e]
        if len(open_e) >= 3 or any(p[2] != r.side for p in open_e):
            continue
        d = bars.index[e].normalize()
        if per_day.get(d, 0) >= 4:
            continue
        per_day[d] = per_day.get(d, 0) + 1
        open_e.append((e, r.exit_idx, r.side))
        taken.append(r.Index)
    b = t.loc[taken].copy()
    b["w"] = np.where(b.p >= thr2, 2.0, 1.0) * 0.5
    b["pnl"] = b.w * b.r
    return b


def stats(tr):
    out = {}
    for per, g in tr.groupby("period"):
        daily = g.groupby(g.entry_time.dt.normalize()).pnl.sum().sort_index()
        eq = daily.cumsum().to_numpy()
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        out[per] = {"trades": len(g), "R": g.pnl.sum(), "dd": dd, "rdd": g.pnl.sum() / abs(dd) if dd < 0 else np.inf,
                    "rpr": g.pnl.sum() / g.w.sum(), "flat": g.r.mean(),
                    "t": (lambda d: d.mean() / d.std(ddof=1) * np.sqrt(len(d)))(g.groupby(g.entry_time.dt.normalize()).r.sum())}
    return out


DAYS = {"OOS 2019-22": 4 * 258, "VALID 2023-26": 3 * 258}
base = stats(v12)
oos_p = t.loc[t.period == "OOS 2019-22", "p"].to_numpy()
rows_out, fam_out = [], []
for top in (5.0, 2.5, 1.5, 1.0, 0.75, 0.5, 0.25):
    thr = np.quantile(oos_p, 1 - top / 100)
    sel = t[(t.period == "OOS 2019-22") & (t.p >= thr)].groupby(["entry_idx", "side"]).p.max()
    thr2 = np.quantile(sel, 0.8)
    eng = engine_book(t, thr, thr2)
    se = stats(eng)
    sc = stats(pd.concat([v12, eng[v12.columns.intersection(eng.columns)]]))
    dv = v12.groupby(v12.entry_time.dt.normalize()).pnl.sum()
    de = eng.groupby(eng.entry_time.dt.normalize()).pnl.sum()
    both = pd.concat([dv, de], axis=1).fillna(0)
    for per in ("OOS 2019-22", "VALID 2023-26"):
        msk = (both.index < pd.Timestamp("2023-01-01", tz="UTC")) == (per == "OOS 2019-22")
        rows_out.append({"top_%_of_rows": top, "period": per, "engine_trades": se[per]["trades"],
                         "engine_per_day": se[per]["trades"] / DAYS[per], "engine_flat_avg_r": se[per]["flat"],
                         "engine_R_per_risk": se[per]["rpr"], "engine_day_t": se[per]["t"],
                         "corr_with_v1.2": both[msk].corr().iloc[0, 1],
                         "v1.2_ret_dd": base[per]["rdd"], "combined_ret_dd": sc[per]["rdd"],
                         "v1.2_total_R": base[per]["R"], "combined_total_R": sc[per]["R"],
                         "combined_max_dd": sc[per]["dd"]})
    inv = {v: k for k, v in FAMILY_CODE.items()}
    fam_out.append(eng.assign(family=eng.row_family.map(inv), top=top).groupby(["top", "period", "family"])
                   .r.agg(["size", "mean"]).reset_index())
R = pd.DataFrame(rows_out)
F = pd.concat(fam_out)
md = ["# Engine — EXPLORATORY threshold sweep (⚠ data snooping, chosen after seeing E2)\n", __doc__.replace("\n", "  \n"),
      R.round(3).to_markdown(index=False),
      "\n## Engine trades by family of the selected row, top 1% and top 0.5%\n",
      F[F.top.isin([1.0, 0.5])].round(3).to_markdown(index=False)]
(config.REPORTS / "engine_e2_explore.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
