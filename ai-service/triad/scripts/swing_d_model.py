"""SWING-D step 2 (docs/SWING_D.md): monthly walk-forward (24-month window, training rows must EXIT before the test month),
3-seed regression, 1 trade/day threshold, placebos, correlation and portfolio gates. Writes reports/swing_d.md."""
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

from tsr import calendar as cal_mod, config
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.pipeline import PARAMS

P = config.DATA / "processed"
R = pd.read_parquet(P / "swing_d_rows.parquet")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
R["xd"] = R.exit_time.dt.tz_convert("America/New_York").dt.date
FEAT = [c for c in R.columns if c not in ("i", "exit_ts", "r", "r_tp2", "filled", "entry_idx", "exit_idx", "entry_time", "exit_time",
                                          "risk", "m", "d", "xd")]
PR = {**PARAMS, "min_child_samples": 100}
months = pd.period_range("2016-03", "2026-11", freq="M"); tdays = R.groupby("m").d.nunique()


def wf(seed):
    f = P / f"swing_d_scores_s{seed}.npy"
    if f.exists():
        return np.load(f)
    p = np.full(len(R), np.nan)
    for M in months:
        start = M.start_time.tz_localize("UTC")
        tr = ((R.m >= M - 24) & (R.exit_time < start)).to_numpy(); te = (R.m == M).to_numpy()
        if te.sum() == 0 or (R.m[tr].nunique() < 22):
            continue
        p[te] = LGBMRegressor(**PR, random_state=seed).fit(R.loc[tr, FEAT], R.r[tr].clip(-1.2, 4.0)).predict(R.loc[te, FEAT])
    np.save(f, p); print("seed", seed, flush=True)
    return p


p = np.nanmean(np.vstack([wf(0), wf(1), wf(2)]), axis=0)
sel = np.zeros(len(R), bool)
for k, M in enumerate(months):
    prev = R.m.isin(months[max(k - 3, 0):k]).to_numpy() & np.isfinite(p)
    if k < 3 or prev.sum() == 0 or not np.isfinite(p[(R.m == M).to_numpy()]).any():
        continue
    nd = int(tdays.reindex(months[k - 3:k]).sum())
    sel |= (R.m == M).to_numpy() & (p >= np.quantile(p[prev], 1 - min(1.0 * nd / prev.sum(), 1.0)))
B = R[sel].assign(s=p[sel]).sort_values(["i", "s"], ascending=[True, False]).drop_duplicates("i")
first = B.m.min(); print("first test month", first, "trades", len(B))

# daily series (P&L booked on the exit date)
I5 = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]
vf = P / "v12_daily_R.parquet"
if vf.exists():
    V12 = pd.read_parquet(vf)["v12_R"]
else:
    from tsr.data import load_bars
    from tsr.pipeline import apply_v12, build_trades, walk_forward
    bars = load_bars("XAUUSD")
    t, X = build_trades(bars, cal_mod.load(), COST, 25.0, k=1.5)
    pv, _ = walk_forward(t, X)
    dv = apply_v12(t, pv, pv[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(pv)], bars, COST)
    dv = dv[dv.entry_time < "2026-01-01"][["entry_time", "pnl"]]
    lb = pd.read_csv(config.REPORTS / "lockbox_v12_trades.csv", parse_dates=["entry_time"])[["entry_time", "pnl"]]
    Vv = pd.concat([dv, lb]); Vv["entry_time"] = pd.to_datetime(Vv.entry_time, utc=True)
    V12 = Vv.groupby(Vv.entry_time.dt.tz_convert("America/New_York").dt.date).pnl.sum().rename("v12_R")
    V12.to_frame().to_parquet(vf)
alldays = pd.Index(sorted(set(R.d) | set(R.xd)))


def daily(Bk, col="r"):
    return Bk.groupby("xd")[col].sum().reindex(alldays, fill_value=0.0)


def stats(Bk, lo, hi, col="r"):
    g = Bk[(Bk.d >= pd.Timestamp(lo).date()) & (Bk.d <= pd.Timestamp(hi).date())]
    days = alldays[(alldays >= pd.Timestamp(lo).date()) & (alldays <= pd.Timestamp(hi).date())]
    dd_ = daily(g, col).reindex(days, fill_value=0.0); eq = dd_.cumsum(); dd = (eq - eq.cummax()).min()
    x = g[col]
    return {"R": x.mean(), "t": x.mean() / (x.std() / np.sqrt(len(x))), "n": len(g), "/day": len(g) / max(len(set(g.d)), 1),
            "totR": x.sum(), "Sharpe(d)": dd_.mean() / dd_.std() * np.sqrt(252), "maxDD": dd, "ret/DD": x.sum() / abs(dd) if dd < 0 else np.nan,
            "long%": 100 * (g.side > 0).mean()}


END = str(R.d.max())
rows = []
for per, lo, hi in (("2018-23", "2018-04-01", "2023-12-31"), ("2024-end", "2024-01-01", END), ("2025-end", "2025-01-01", END)):
    rows.append({"book": "SWING-D main (no target)", "period": per, **stats(B, lo, hi)})
    rows.append({"book": "SWING-D TP2", "period": per, **stats(B, lo, hi, "r_tp2")})
pair = {}
for i_, g in R.groupby("i"):
    if len(g) == 2:
        a_, b_ = g.index; pair[a_] = b_; pair[b_] = a_
ps, pp = [], []
for seed in range(20):
    rng = np.random.default_rng(seed)
    idx = B.index.to_numpy(); flip = rng.random(len(idx)) < .5
    Z = R.loc[[pair.get(i, i) if f else i for i, f in zip(idx, flip)]]; ps.append(Z[Z.d >= pd.Timestamp("2024-01-01").date()].r.mean())
    pick = []
    for M, g in B.groupby("m"):
        pool = np.flatnonzero((R.m == M).to_numpy()); pick += list(rng.choice(pool, size=min(len(g), len(pool)), replace=False))
    Z = R.loc[pick]; pp.append(Z[Z.d >= pd.Timestamp("2024-01-01").date()].r.mean())
T = pd.DataFrame(rows)
# correlation and portfolio, 2024 → end
days = alldays[(alldays >= pd.Timestamp("2024-01-01").date()) & (alldays <= pd.Timestamp(END).date())]
s = daily(B).reindex(days, fill_value=0.0); i5 = I5.reindex(days, fill_value=0.0); v = V12.reindex(days, fill_value=0.0)
c_i5, c_v = np.corrcoef(s, i5)[0, 1], np.corrcoef(s, v)[0, 1]


def book(x):
    eq = x.cumsum(); dd = (eq - eq.cummax()).min()
    return {"totR": x.sum(), "maxDD": dd, "ret/DD": x.sum() / abs(dd), "Sharpe(d)": x.mean() / x.std() * np.sqrt(252)}


PF = pd.DataFrame([{"portfolio": "v1.2 + INTRA-5 0.5 (current)", **book(v + 0.5 * i5)},
                   {"portfolio": "+ SWING-D 0.5", **book(v + 0.5 * i5 + 0.5 * s)},
                   {"portfolio": "+ SWING-D 1.0", **book(v + 0.5 * i5 + s)}])
Y = B.groupby(B.entry_time.dt.year).agg(n=("r", "size"), R=("r", "mean"), R_tp2=("r_tp2", "mean"), long_pct=("side", lambda x: 100 * (x > 0).mean()))
m24 = T[(T.book.str.startswith("SWING-D main")) & (T.period == "2024-end")].iloc[0]
m18 = T[(T.book.str.startswith("SWING-D main")) & (T.period == "2018-23")].iloc[0]
G = {"G1 R>0 & t>=2 (2024-end)": m24.R > 0 and m24.t >= 2,
     "G2 > both placebo q95": m24.R > np.quantile(ps, .95) and m24.R > np.quantile(pp, .95),
     "G3 2018-23 >= -0.03": m18.R >= -0.03,
     "G4 corr <= 0.10 with INTRA-5 and v1.2": c_i5 <= 0.10 and c_v <= 0.10,
     "G5 3-book ret/DD > current": PF["ret/DD"].iloc[1] > PF["ret/DD"].iloc[0]}
md = [open("docs/SWING_D.md", encoding="utf-8").read(), "\n# Results (one run)\n", T.round(3).to_markdown(index=False),
      f"\nPlacebos 2024-end: P-SIDE median {np.median(ps):+.3f} q95 {np.quantile(ps, .95):+.3f}; P-PICK median {np.median(pp):+.3f} q95 {np.quantile(pp, .95):+.3f}",
      f"\nDaily corr 2024-end: with INTRA-5 TP2 {c_i5:+.3f}, with v1.2 {c_v:+.3f}\n", PF.round(3).to_markdown(index=False),
      "\n## By year\n", Y.round(3).to_markdown(), "\n## Gates\n" + "\n".join(f"- {k}: {'PASS' if v_ else 'FAIL'}" for k, v_ in G.items()),
      f"\n**Verdict: {'PASS' if all(G.values()) else 'FAIL'}**"]
(config.REPORTS / "swing_d.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[1:]))
