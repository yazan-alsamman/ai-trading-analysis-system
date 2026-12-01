"""v1.2 on a $10,000 account, 2025-01-01 → end of data (2026-11-05), at different risk levels. (user 2026-11-26)

Trades: 2025 → 2026-01-09 = walk-forward v1.2 (each year scored by a model trained only on earlier years); 2026-01-10 → = the
official lockbox trades (reports/lockbox_v12_trades.csv). Net of FxPro Raw costs. v1.2 weights kept (top 2% = 2R).
Sizing: risk = pct × equity at entry (COMPOUND) or × $10,000 (FIXED); lots = floor to 0.01 (100 oz per lot), a trade whose
minimum 0.01 lot would risk more than 1.5× the target is skipped (small account limit). Up to 3 positions open, as v1.2.
Range: 1,000 bootstrap paths resampling whole trading days of the same period (keeps same-day clustering).
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars
from tsr.pipeline import apply_v12, build_trades, walk_forward

bars = load_bars("XAUUSD")
t, X = build_trades(bars, cal_mod.load(), COST, 25.0, k=1.5)
p, _ = walk_forward(t, X)
d = apply_v12(t, p, p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)], bars, COST)
d = d[d.entry_time >= pd.Timestamp("2025-01-01", tz="UTC")]
idx = bars.index
d = d.assign(exit_time=idx[np.minimum(d.exit_idx.to_numpy(), len(idx) - 1)])[["entry_time", "exit_time", "risk", "r", "w"]]
lb = pd.read_csv(config.REPORTS / "lockbox_v12_trades.csv", parse_dates=["entry_time"])
lbars = load_bars("XAUUSD", allow_lockbox=True)
lb["exit_time"] = lbars.index[np.minimum(lb.exit_idx.to_numpy(), len(lbars) - 1)]
T = pd.concat([d, lb[["entry_time", "exit_time", "risk", "r", "w"]]], ignore_index=True).sort_values("entry_time").reset_index(drop=True)
T["entry_time"] = pd.to_datetime(T.entry_time, utc=True)
T["exit_time"] = pd.to_datetime(T.exit_time, utc=True)
print(f"trades {len(T)} ({T.entry_time.min():%Y-%m-%d} → {T.exit_time.max():%Y-%m-%d}), total {(T.w * T.r).sum():+.1f}R, "
      f"median stop ${T.risk.median():.1f}")


def run(tr, pct, compound=True, start=10_000.0):
    """returns final equity, max DD %, worst day $, skipped trades, equity curve (by exit)"""
    ent = tr.entry_time.dt.tz_convert(None).to_numpy("datetime64[ns]")
    ext = tr.exit_time.dt.tz_convert(None).to_numpy("datetime64[ns]")
    risk, r, w = tr.risk.to_numpy(), tr.r.to_numpy(), tr.w.to_numpy()
    order = np.argsort(ent, kind="stable")
    pnl = np.zeros(len(tr))
    skipped = 0
    for k in order:
        eq = start + pnl[ext <= ent[k]].sum() if compound else start
        target = pct / 100 * eq * w[k]
        per_lot = risk[k] * 100
        lots = np.floor(target / per_lot / 0.01 + 1e-9) * 0.01
        if lots < 0.01:
            if per_lot * 0.01 <= 1.5 * target:
                lots = 0.01
            else:
                skipped += 1
                continue
        pnl[k] = lots * per_lot * r[k]
    s_ = pd.Series(pnl, index=pd.DatetimeIndex(ext)).sort_index()
    curve = start + s_.cumsum()
    peak = np.maximum.accumulate(np.r_[start, curve.to_numpy()])[1:]
    dd = ((curve.to_numpy() - peak) / peak).min()
    worst = s_.groupby(s_.index.date).sum().min()
    return curve.iloc[-1], dd, worst, skipped, curve


PCTS = [0.25, 0.5, 1.0, 1.5, 2.0, 3.0]
rows = []
curves = {}
for pct in PCTS:
    for comp in (False, True):
        f, dd, w, sk, cv = run(T, pct, comp)
        rows.append({"risk per trade": f"{pct}%", "sizing": "compound" if comp else "fixed",
                     "final $": f, "profit %": 100 * (f / 10_000 - 1), "max DD %": 100 * dd, "worst day $": w, "skipped": sk})
        if comp:
            curves[pct] = cv
R = pd.DataFrame(rows)

# bootstrap over trading days
T["d"] = T.entry_time.dt.tz_convert("America/New_York").dt.date
days = sorted(T.d.unique())
all_days = pd.bdate_range(T.entry_time.min().date(), T.exit_time.max().date())
by_day = {dd: g for dd, g in T.groupby("d")}
rng = np.random.default_rng(0)
B = []
for b in range(1000):
    pick = rng.choice(len(all_days), len(all_days), replace=True)
    parts = []
    for n, j in enumerate(pick):
        g = by_day.get(all_days[j].date())
        if g is not None:
            off = pd.Timestamp(all_days[n]).tz_localize("UTC") - pd.Timestamp(all_days[j]).tz_localize("UTC")
            parts.append(g.assign(entry_time=g.entry_time + off, exit_time=g.exit_time + off))
    B.append(pd.concat(parts, ignore_index=True).sort_values("entry_time"))
brows = []
for pct in PCTS:
    res = np.array([run(bt, pct, True)[:2] for bt in B])
    fe, dd = res[:, 0], res[:, 1]
    brows.append({"risk per trade": f"{pct}%", "final $ p5": np.percentile(fe, 5), "p25": np.percentile(fe, 25),
                  "median": np.median(fe), "p75": np.percentile(fe, 75), "p95": np.percentile(fe, 95),
                  "chance of a loss %": 100 * (fe < 10_000).mean(), "max DD % median": 100 * np.median(dd),
                  "max DD % worst 5%": 100 * np.percentile(dd, 5)})
BR = pd.DataFrame(brows)
mon = pd.DataFrame({f"{p}%": c.resample("ME").last() for p, c in curves.items()}).ffill()
mon.index = mon.index.strftime("%Y-%m")
md = [__doc__.replace("\n", "  \n"), f"Trades: {len(T)}, total {(T.w * T.r).sum():+.1f}R (weights included).\n",
      "## Actual path\n", R.round(1).to_markdown(index=False),
      "\n## Range of outcomes (1,000 bootstrap paths of the same period, compound)\n", BR.round(1).to_markdown(index=False),
      "\n## Month-end equity, compound ($)\n", mon.round(0).to_markdown()]
(config.REPORTS / "v12_account_sim.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
