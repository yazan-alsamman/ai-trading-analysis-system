"""INTRA-5 standalone, position cap variants (user 2026-11-27: judge it on its own, let it open as many trades as it wants).
POST-HOC variant of docs/INTRA5.md: same TRAIL12 model, same 5/day threshold, same template. Only the book changes:
max open positions 3 (the pre-registered book) / 5 / unlimited; still one side per entry minute (the higher score).
Placebos P-SIDE / P-PICK (20 seeds) re-run under each cap. Writes reports/intra5_nocap.md."""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

sys.path.insert(0, "scripts")
from tsr import config  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

NSEED = 20
R = pd.read_parquet(config.DATA / "processed" / "intra5_rows.parquet")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
DROP = {"i", "trig", "cid", "r", "r_std", "filled", "entry_idx", "exit_idx", "entry_px", "risk", "entry_time", "reason", "m", "d", "dow"}
FEAT = [c for c in R.columns if c not in DROP]
months = pd.period_range("2017-01", "2026-11", freq="M")
tdays = R.groupby("m").d.nunique()
SC = config.DATA / "processed" / "intra5_scores_trail12.npy"
if SC.exists():
    p = np.load(SC)
else:
    p = np.full(len(R), np.nan)
    for M in months:
        tr = (R.m >= M - 12) & (R.m < M); te = R.m == M
        if te.sum() == 0 or tr.sum() < 2000:
            continue
        mdl = LGBMClassifier(**PARAMS, random_state=0).fit(R.loc[tr, FEAT], (R.loc[tr, "r"] > 0).astype(int))
        p[te.to_numpy()] = mdl.predict_proba(R.loc[te, FEAT])[:, 1]
    np.save(SC, p)
R["score"] = p
sel = np.zeros(len(R), bool)
for k, M in enumerate(months):
    if k < 3:
        continue
    prev = R.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
    q = 1 - min(5 * tdays.reindex(months[k - 3:k]).sum() / prev.sum(), 1)
    sel |= (R.m == M).to_numpy() & (p >= np.quantile(p[prev], q))


def book(rows, cap):
    rows = rows.sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")
    taken, openx, peak = [], [], []
    for r in rows.itertuples():
        openx = [x for x in openx if x >= r.entry_idx]
        if cap and len(openx) >= cap:
            continue
        openx.append(r.exit_idx); taken.append(r.Index); peak.append(len(openx))
    B = rows.loc[taken].copy(); B["n_open"] = peak
    return B


def stats(B, lo="2025-01", hi="2026-12"):
    g = B[(B.m >= pd.Period(lo, "M")) & (B.m <= pd.Period(hi, "M"))]
    nd = tdays[(tdays.index >= pd.Period(lo, "M")) & (tdays.index <= pd.Period(hi, "M"))].sum()
    x = g.r
    day = g.groupby("d").r.sum()
    eq = day.cumsum(); dd = (eq - eq.cummax()).min()
    return {"avgR": x.mean(), "t": x.mean() / (x.std() / np.sqrt(len(x))), "/day": len(x) / nd, "totR": x.sum(), "maxDD (daily)": dd,
            "ret/DD": x.sum() / abs(dd) if dd < 0 else np.nan, "worst day R": day.min(), "best day R": day.max(),
            "losing days %": 100 * (day < 0).mean(), "max open": g.n_open.max() if "n_open" in g else np.nan,
            "avg open at entry": g.n_open.mean() if "n_open" in g else np.nan}


pair = {}
for cid, g in R.groupby("cid"):
    if len(g) == 2:
        a, b = g.index; pair[a] = b; pair[b] = a
sel_idx = np.flatnonzero(sel)
rows, yrs = [], {}
for cap in (3, 5, 0):
    lab = f"max {cap}" if cap else "unlimited"
    B = book(R[sel], cap)
    for per, lo, hi in (("2025-26", "2025-01", "2026-12"), ("2024-26", "2024-01", "2026-12"), ("2017-04..23", "2017-04", "2023-12")):
        rows.append({"book": lab, "period": per, **stats(B, lo, hi)})
    rows.append({"book": lab, "period": "2025-26 STD cost", **stats(B.assign(r=B.r_std))})
    yrs[lab] = B.groupby(B.m.dt.year).agg(n=("r", "size"), avgR=("r", "mean"), totR=("r", "sum"))
    ps, pp = [], []
    for seed in range(NSEED):
        rng = np.random.default_rng(seed)
        flip = rng.random(len(sel_idx)) < 0.5
        Z = R.loc[[pair.get(i, i) if f else i for i, f in zip(sel_idx, flip)]].copy(); Z["score"] = rng.random(len(Z))
        ps.append(stats(book(Z, cap)))
        pick = []
        for M, g in R[sel].groupby("m"):
            pool = np.flatnonzero((R.m == M).to_numpy())
            pick += list(rng.choice(pool, size=min(len(g), len(pool)), replace=False))
        Z = R.loc[pick].copy(); Z["score"] = rng.random(len(Z))
        pp.append(stats(book(Z, cap)))
    for name, PL in (("P-SIDE", pd.DataFrame(ps)), ("P-PICK", pd.DataFrame(pp))):
        rows.append({"book": lab, "period": f"2025-26 {name} median", **PL.median().to_dict()})
        rows.append({"book": lab, "period": f"2025-26 {name} q95", **PL.quantile(0.95).to_dict()})
    print(lab, flush=True)
T = pd.DataFrame(rows)
Y = pd.concat(yrs, axis=1)
md = [__doc__.replace("\n", "  \n"), "## Results\n", T.round(3).to_markdown(index=False), "\n## By year\n", Y.round(3).to_markdown()]
(config.REPORTS / "intra5_nocap.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print(T.round(3).to_string(index=False)); print(Y.round(3).to_string())
