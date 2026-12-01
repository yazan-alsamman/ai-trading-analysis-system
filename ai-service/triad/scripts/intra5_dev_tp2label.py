"""INTRA-5 DEV 1 — TP2-LABEL (docs/INTRA5_DEV_TP2LABEL.md, pre-registered). Research only; the live stack is not touched.
Writes data/processed/intra5_dev_tp2_r.npy, intra5_dev_{ctrl,tp2l}_s{0,1,2}.npy, reports/intra5_dev_tp2label.md."""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
R = pd.read_parquet(P / "intra5_rows.parquet")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
months = pd.period_range("2017-01", "2026-11", freq="M"); tdays = R.groupby("m").d.nunique()
X = R[intra5.FEAT]

# ---- 1. TP2 net R for every row (same orders as scripts/intra5_build.py, plus tp_r = 2)
f_tp2 = P / "intra5_dev_tp2_r.npy"
D = load(); bars = D["bars"]; idx = bars.index
assert (idx[R.entry_idx.to_numpy()] == pd.DatetimeIndex(R.entry_time)).all(), "bars do not match the rows"
R["exit_time"] = idx[np.minimum(R.exit_idx.to_numpy(), len(idx) - 1)]
if f_tp2.exists():
    r2 = np.load(f_tp2)
else:
    cal = cal_mod.load_all()
    si = R.i.to_numpy(); ts = idx[si]
    fe = day_end_utc(D["day"][si])
    nxt = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    o = pd.DataFrame({"ts": ts, "side": R.side.to_numpy(), "entry_type": "market", "sl_dist": R.risk.to_numpy(),
                      "tp_r": 2.0, "time_stop_bars": 0, "force_exit_ts": fe})
    t = simulate(bars, o, COST)
    assert (t.entry_idx.to_numpy() == R.entry_idx.to_numpy()).all()
    r2 = t.r.to_numpy(); np.save(f_tp2, r2)
print("TP2 R mean all rows", np.nanmean(r2).round(4), " no-target", R.r.mean().round(4), flush=True)
R["r2"] = r2

# ---- 2. walk-forward models (training rows must exit before the test month)
def scores(label, tag, seed):
    f = P / f"intra5_dev_{tag}_s{seed}.npy"
    if f.exists():
        return np.load(f)
    p = np.full(len(R), np.nan)
    y = R[label].clip(-1.2, 4.0)
    for M in months:
        start = M.start_time.tz_localize("UTC")
        tr = ((R.m >= M - 12) & (R.m < M) & (R.exit_time < start)).to_numpy(); te = (R.m == M).to_numpy()
        if te.sum() == 0 or tr.sum() < 2000:
            continue
        p[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X[tr], y[tr]).predict(X[te])
    np.save(f, p); print(tag, "seed", seed, flush=True)
    return p


SC = {"REF": np.load(P / "intra5_scores_regens.npy"),
      "CTRL": np.nanmean(np.vstack([scores("r", "ctrl", s) for s in range(3)]), axis=0),
      "TP2L": np.nanmean(np.vstack([scores("r2", "tp2l", s) for s in range(3)]), axis=0)}


def book(p):
    sel = np.zeros(len(R), bool)
    for k, M in enumerate(months):
        if k < 3:
            continue
        prev = R.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
        sel |= (R.m == M).to_numpy() & (p >= intra5.threshold(p[prev], int(tdays.reindex(months[k - 3:k]).sum())))
    return R[sel].assign(score=p[sel]).sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")


WIN = (("2017-23", "2017-04", "2023-12"), ("2024→end", "2024-01", "2026-11"), ("2025→end", "2025-01", "2026-11"))
ALLD = pd.Index(sorted(R.d.unique()))


def daily(B, lo, hi):
    g = B[(B.m >= pd.Period(lo, "M")) & (B.m <= pd.Period(hi, "M"))]
    days = pd.Index(sorted(R[(R.m >= pd.Period(lo, "M")) & (R.m <= pd.Period(hi, "M"))].d.unique()))
    return g, g.r2.groupby(g.d).sum().reindex(days, fill_value=0.0)


def metrics(B, lo, hi):
    g, day = daily(B, lo, hi); eq = day.cumsum(); dd = (eq - eq.cummax()).min()
    return {"R/trade": g.r2.mean(), "t": g.r2.mean() / (g.r2.std() / np.sqrt(len(g))), "/day": len(g) / len(day),
            "totR": day.sum(), "Sharpe(d)": day.mean() / day.std() * np.sqrt(252), "maxDD": dd, "ret/DD": day.sum() / abs(dd),
            "worst day": day.min()}


books = {k: book(p) for k, p in SC.items()}
rows = [{"variant": k, "window": w, **metrics(B, lo, hi)} for k, B in books.items() for w, lo, hi in WIN]
T = pd.DataFrame(rows).set_index(["variant", "window"])
# placebos on the TP2L book
pair = {}
for cid, g in R.groupby("cid"):
    if len(g) == 2:
        a, b = g.index; pair[a] = b; pair[b] = a
B = books["TP2L"]; pl = {w: {"P-SIDE": [], "P-PICK": []} for w, _, _ in WIN}
for seed in range(20):
    rng = np.random.default_rng(seed)
    ix = B.index.to_numpy(); flip = rng.random(len(ix)) < .5
    ZS = R.loc[[pair.get(i, i) if f else i for i, f in zip(ix, flip)]]
    pick = []
    for M, g in B.groupby("m"):
        pool = np.flatnonzero((R.m == M).to_numpy()); pick += list(rng.choice(pool, size=min(len(g), len(pool)), replace=False))
    ZP = R.iloc[pick]
    for w, lo, hi in WIN:
        for nm, Z in (("P-SIDE", ZS), ("P-PICK", ZP)):
            pl[w][nm].append(Z[(Z.m >= pd.Period(lo, "M")) & (Z.m <= pd.Period(hi, "M"))].r2.mean())
PL = pd.DataFrame([{"window": w, "placebo": nm, "median": np.median(v), "q95": np.quantile(v, .95)}
                   for w, d in pl.items() for nm, v in d.items()])
# gate vs REF
t_, ref = T.loc["TP2L"], T.loc["REF"]
q95 = PL.groupby("window").q95.max()
G = {"1 Sharpe > REF (2024→end, 2025→end)": all(t_.loc[w, "Sharpe(d)"] > ref.loc[w, "Sharpe(d)"] for w in ("2024→end", "2025→end")),
     "2 ret/DD ≥ REF (2024→end, 2025→end)": all(t_.loc[w, "ret/DD"] >= ref.loc[w, "ret/DD"] for w in ("2024→end", "2025→end")),
     "3 2017-23 R ≥ REF − 0.01": t_.loc["2017-23", "R/trade"] >= ref.loc["2017-23", "R/trade"] - 0.01,
     "4 R > both placebo q95 (2024→end, 2025→end) and t ≥ 2 (2025→end)":
         all(t_.loc[w, "R/trade"] > q95[w] for w in ("2024→end", "2025→end")) and t_.loc["2025→end", "t"] >= 2}
Y = pd.DataFrame({k: b.groupby(b.m.dt.year).r2.mean() for k, b in books.items()})
Yn = pd.DataFrame({k: b.groupby(b.m.dt.year).size() for k, b in books.items()})
ov = len(set(books["TP2L"].index) & set(books["REF"].index)) / len(books["TP2L"])
corr = {}
for w, lo, hi in WIN:
    corr[w] = np.corrcoef(daily(books["REF"], lo, hi)[1], daily(books["TP2L"], lo, hi)[1])[0, 1]
hit = {k: (b[b.m >= pd.Period("2024-01", "M")].r2 > 1.9).mean() for k, b in books.items()}
md = [open("docs/INTRA5_DEV_TP2LABEL.md", encoding="utf-8").read(), "\n# Results (one run, 2026-11-28)\n",
      f"TP2 R, all rows: mean {np.nanmean(r2):+.4f} (no-target {R.r.mean():+.4f}).\n",
      "## Books, evaluated with the TP2 exit\n", T.round(3).to_markdown(),
      "\n## Placebos on the TP2L book (20 seeds)\n", PL.round(3).to_markdown(index=False),
      "\n## Gate (TP2L vs REF)\n", "\n".join(f"- {k}: {'PASS' if v else 'FAIL'}" for k, v in G.items()),
      f"\n**Verdict: {'PASS → candidate (user decision)' if all(G.values()) else 'FAIL'}**\n",
      "## R per trade by year (TP2 exit)\n", Y.round(3).to_markdown(), "\n## Trades by year\n", Yn.to_markdown(),
      f"\nShare of TP2L picks that are also REF picks: {ov:.2f}. Daily corr REF vs TP2L: "
      + ", ".join(f"{w} {c:.2f}" for w, c in corr.items()),
      "\nShare of 2024→end trades that hit the 2R target: " + ", ".join(f"{k} {v:.3f}" for k, v in hit.items())]
(config.REPORTS / "intra5_dev_tp2label.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
sys.stdout.reconfigure(encoding="utf-8")
print("\n".join(md[1:]))
