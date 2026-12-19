"""FLOW-T steps 2-3 (docs/FLOW_T.md): candidates, honest labels, 6-month walk-forward 3-seed regression, placebos, gates.
Writes data/processed/flow_t_rows.parquet and reports/flow_t.md."""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod, config, intra5  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.engine.features import add_range_arrays, context_features  # noqa: E402
from tsr.features import context_arrays, next_news_utc  # noqa: E402
from tsr.levels import build_levels, day_end_utc  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
Dall = load(); bars_all = Dall["bars"]
F = pd.read_parquet(P / "flow_t_minute.parquet")
start = F.index.min().floor("D") - pd.Timedelta(days=60)                  # warm-up for context features
bars = bars_all[(bars_all.index >= start) & (bars_all.index <= F.index.max())]
idx = bars.index
lv = build_levels(bars, 25.0)
a = add_range_arrays(context_arrays(bars, lv), bars)
A = a["atr_h1"]; mins = lv["mins"].to_numpy(); day = lv["day"].to_numpy()
F = F.reindex(idx)
has = F.n.notna().to_numpy()
n = F.n.fillna(0).to_numpy(); up = F.up.fillna(0).to_numpy(); dn = F.dn.fillna(0).to_numpy()
path = F.path.fillna(0).to_numpy(); net = (F.b1 - F.b0).fillna(0).to_numpy()
S = lambda x, k: pd.Series(x).rolling(k, min_periods=1).sum().to_numpy()  # noqa: E731
n60 = pd.Series(n).shift(1).rolling(60, min_periods=20).mean().to_numpy()
burst = n / np.maximum(n60, 1); burst5 = S(n, 5) / np.maximum(5 * n60, 1)
imb = lambda u, d_: (u - d_) / np.maximum(u + d_, 1)  # noqa: E731
imb1, imb5, imb15 = imb(up, dn), imb(S(up, 5), S(dn, 5)), imb(S(up, 15), S(dn, 15))
eff1 = np.abs(net) / np.maximum(path, 1e-9); eff5 = np.abs(S(net, 5)) / np.maximum(S(path, 5), 1e-9)
late = imb(F.up_late.fillna(0).to_numpy(), F.dn_late.fillna(0).to_numpy()) - imb(F.up_early.fillna(0).to_numpy(), F.dn_early.fillna(0).to_numpy())
runr = F.run.fillna(0).to_numpy() / np.maximum(up + dn, 1)
spr_med = pd.Series(F.spr_mean.to_numpy()).shift(1).rolling(60, min_periods=20).median().to_numpy()
spr_rel = F.spr_mean.to_numpy() / spr_med; sprmax_rel = F.spr_max.to_numpy() / spr_med
okm = (mins >= 30) & (mins < 22 * 60 - 10) & np.isfinite(A) & has & (idx >= F.dropna().index.min()) & np.isfinite(n60)
cand = okm & ((burst >= 2.0) | (np.abs(imb5) >= 0.25))
I, last = [], -10
for i in np.flatnonzero(cand):
    if i - last >= 5:
        I.append(i); last = i
I = np.array(I)
print("candidates", len(I), "per day", round(len(I) / len(np.unique(day[I])), 1), flush=True)
R = pd.concat([pd.DataFrame({"i": I, "side": 1}), pd.DataFrame({"i": I, "side": -1})]).sort_values(["i", "side"]).reset_index(drop=True)
i_, s_ = R.i.to_numpy(), R.side.to_numpy()
flow = {"burst": burst, "burst5": burst5, "imb1": imb1, "imb5": imb5, "imb15": imb15, "eff1": eff1, "eff5": eff5, "late": late,
        "runr": runr, "spr_rel": spr_rel, "sprmax_rel": sprmax_rel}
for k, v in flow.items():
    R[k] = v[i_] * (s_ if k in ("imb1", "imb5", "imb15", "late") else 1)
C = context_features(a, i_, s_)
R = pd.concat([R, C[intra5.CTX].reset_index(drop=True)], axis=1)
FEAT = ["side"] + list(flow) + intra5.CTX
cal = cal_mod.load_all()
fe = day_end_utc(day[i_]); nxt = next_news_utc(cal, idx[i_] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
o = pd.DataFrame({"ts": idx[i_], "side": s_, "entry_type": "market", "sl_dist": 0.5 * A[i_], "tp_r": 1.0, "time_stop_bars": 30,
                  "force_exit_ts": fe})
t = simulate(bars, o, COST)
for k in ("r", "filled", "entry_idx", "exit_idx", "entry_time", "exit_time", "reason"):
    R[k] = t[k].to_numpy()
R = R[R.filled].reset_index(drop=True)
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
R.to_parquet(P / "flow_t_rows.parquet")
print("raw avg R both sides", round(R.r.mean(), 4), " by month:", R.groupby("m").r.mean().round(3).to_dict(), flush=True)

months = pd.period_range(R.m.min(), R.m.max(), freq="M"); tdays = R.groupby("m").d.nunique()
p = np.zeros((3, len(R))) * np.nan
for sd in range(3):
    for M in months:
        st = M.start_time.tz_localize("UTC")
        tr = ((R.m >= M - 6) & (R.m < M) & (R.exit_time < st)).to_numpy(); te = (R.m == M).to_numpy()
        if R.m[tr].nunique() < 6 or te.sum() == 0:
            continue
        p[sd, te] = LGBMRegressor(**PARAMS, random_state=sd).fit(R.loc[tr, FEAT], R.r[tr].clip(-1.2, 1.2)).predict(R.loc[te, FEAT])
    print("seed", sd, flush=True)
pE = np.nanmean(p, axis=0)
sel = np.zeros(len(R), bool)
for k, M in enumerate(months):
    prev = R.m.isin(months[max(k - 2, 0):k]).to_numpy() & np.isfinite(pE)
    cur = (R.m == M).to_numpy() & np.isfinite(pE)
    if k < 2 or prev.sum() == 0 or cur.sum() == 0 or (~np.isfinite(pE[R.m.isin(months[k - 2:k]).to_numpy()])).any():
        continue
    nd = int(tdays.reindex(months[k - 2:k]).sum())
    sel |= cur & (pE >= np.quantile(pE[prev], 1 - min(5 * nd / prev.sum(), 1.0)))
B = R[sel].assign(s=pE[sel]).sort_values(["entry_idx", "s"], ascending=[True, False]).drop_duplicates("entry_idx")
T0 = B.m.min(); print("first test month", T0, "trades", len(B), flush=True)
mid = months[list(months).index(T0) + (len(months) - list(months).index(T0)) // 2]


def st(g):
    x = g.r
    return {"n": len(x), "/day": len(x) / max(g.d.nunique(), 1), "R": x.mean(), "t": x.mean() / (x.std() / np.sqrt(len(x))),
            "win%": 100 * (x > 0).mean(), "totR": x.sum()}


rows = [{"part": "test (all)", **st(B)}, {"part": f"1st half (< {mid})", **st(B[B.m < mid])}, {"part": f"2nd half (>= {mid})", **st(B[B.m >= mid])}]
pair = {}
for ii, g in R.groupby("i"):
    if len(g) == 2:
        a_, b_ = g.index; pair[a_] = b_; pair[b_] = a_
ps, pp = [], []
for seed in range(20):
    rng = np.random.default_rng(seed)
    ix = B.index.to_numpy(); fl = rng.random(len(ix)) < .5
    ps.append(R.loc[[pair.get(q, q) if f else q for q, f in zip(ix, fl)]].r.mean())
    pick = []
    for M, g in B.groupby("m"):
        pool = np.flatnonzero((R.m == M).to_numpy()); pick += list(rng.choice(pool, size=min(len(g), len(pool)), replace=False))
    pp.append(R.loc[pick].r.mean())
days = pd.Index(sorted(R[R.m >= T0].d.unique()))
s = B.groupby("d").r.sum().reindex(days, fill_value=0.0)
i5 = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"].reindex(days, fill_value=0.0)
v12 = pd.read_parquet(P / "v12_daily_R.parquet")["v12_R"].reindex(days, fill_value=0.0)
c_i5, c_v = np.corrcoef(s, i5)[0, 1], np.corrcoef(s, v12)[0, 1]


def book(x):
    eq = x.cumsum(); dd = (eq - eq.cummax()).min()
    return {"totR": x.sum(), "maxDD": dd, "ret/DD": x.sum() / abs(dd) if dd < 0 else np.nan, "Sharpe(d)": x.mean() / x.std() * np.sqrt(252)}


PF = pd.DataFrame([{"book": "FLOW-T alone (1R)", **book(s)}, {"book": "v1.2 + INTRA-5 0.5 (current)", **book(v12 + 0.5 * i5)},
                   {"book": "+ FLOW-T 0.5", **book(v12 + 0.5 * i5 + 0.5 * s)}])
T = pd.DataFrame(rows)
G = {"G1 R>0 & t>=2": T.R[0] > 0 and T.t[0] >= 2,
     "G2 > both placebo q95": T.R[0] > np.quantile(ps, .95) and T.R[0] > np.quantile(pp, .95),
     "G3 both halves positive": T.R[1] > 0 and T.R[2] > 0,
     "G4 corr <= 0.10 (INTRA-5 and v1.2)": c_i5 <= 0.10 and c_v <= 0.10,
     "G5 portfolio ret/DD up": PF["ret/DD"][2] > PF["ret/DD"][1]}
by_m = B.groupby("m").r.agg(["size", "sum", "mean"])
md = [open("docs/FLOW_T.md", encoding="utf-8").read(), "\n# Results (one run)\n", T.round(3).to_markdown(index=False),
      f"\nPlacebos: P-SIDE median {np.median(ps):+.3f} q95 {np.quantile(ps, .95):+.3f}; P-PICK median {np.median(pp):+.3f} q95 {np.quantile(pp, .95):+.3f}",
      f"\nDaily corr (test period): INTRA-5 TP2 {c_i5:+.3f}, v1.2 {c_v:+.3f}\n", PF.round(3).to_markdown(index=False),
      "\n## By month\n", by_m.round(3).to_markdown(), "\n## Gates\n" + "\n".join(f"- {k}: {'PASS' if v else 'FAIL'}" for k, v in G.items()),
      f"\n**Verdict: {'PASS' if all(G.values()) else 'FAIL'}**"]
(config.REPORTS / "flow_t.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
