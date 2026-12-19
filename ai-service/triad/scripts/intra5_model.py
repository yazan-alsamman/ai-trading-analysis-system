"""INTRA-5 step 2 (docs/INTRA5.md): monthly walk-forward LightGBM (TRAIL12 main, EXPANDING secondary), 5/day threshold from
the previous 3 months' OOS scores, v1.2 portfolio (≤ 3 open, one side per minute), placebos P-SIDE / P-PICK. Writes reports/intra5.md."""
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
DROP = {"i", "trig", "cid", "side_", "r", "r_std", "filled", "entry_idx", "exit_idx", "entry_px", "risk", "entry_time", "reason",
        "m", "d", "dow"}
FEAT = [c for c in R.columns if c not in DROP]
print("features", len(FEAT), FEAT, flush=True)
months = pd.period_range("2017-01", "2026-11", freq="M")
tdays = R.groupby("m").d.nunique()


def scores(mode):
    p = np.full(len(R), np.nan)
    for M in months:
        lo = M - 12 if mode == "TRAIL12" else pd.Period("2000-01", "M")
        tr = (R.m >= lo) & (R.m < M); te = (R.m == M)
        if te.sum() == 0 or tr.sum() < 2000:
            continue
        mdl = LGBMClassifier(**PARAMS, random_state=0).fit(R.loc[tr, FEAT], (R.loc[tr, "r"] > 0).astype(int))
        p[te.to_numpy()] = mdl.predict_proba(R.loc[te, FEAT])[:, 1]
    return p


def select(p):
    """threshold for M from the previous 3 months' OOS scores (5 rows / trading day); one side per minute."""
    sel = np.zeros(len(R), bool)
    for k, M in enumerate(months):
        if k < 3:
            continue
        prev = R.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
        if prev.sum() == 0:
            continue
        n_target = 5 * tdays.reindex(months[k - 3:k]).sum()
        q = 1 - min(n_target / prev.sum(), 1)
        thr = np.quantile(p[prev], q)
        sel |= (R.m == M).to_numpy() & (p >= thr)
    return sel


def book(rows):
    """v1.2 portfolio: time order, one side per entry bar (best score), at most 3 open positions."""
    rows = rows.sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")
    taken, openx = [], []
    for r in rows.itertuples():
        openx = [x for x in openx if x >= r.entry_idx]
        if len(openx) >= 3:
            continue
        openx.append(r.exit_idx); taken.append(r.Index)
    return rows.loc[taken]


def stats(B, col="r"):
    out = {}
    for name, lo, hi in (("2017-04..23", "2017-04", "2023-12"), ("2024-26", "2024-01", "2026-12"), ("2025-26", "2025-01", "2026-12")):
        g = B[(B.m >= pd.Period(lo, "M")) & (B.m <= pd.Period(hi, "M"))]
        x = g[col]
        nd = tdays[(tdays.index >= pd.Period(lo, "M")) & (tdays.index <= pd.Period(hi, "M"))].sum()
        out[f"{name} avgR"] = x.mean(); out[f"{name} t"] = x.mean() / (x.std() / np.sqrt(len(x))) if len(x) > 2 else np.nan
        out[f"{name} /day"] = len(x) / max(nd, 1); out[f"{name} totR"] = x.sum()
    return out


res, yrs, books = [], {}, {}
other = R.groupby(["cid"]).apply(lambda g: g.index.to_list() if len(g) == 2 else None)
pair = {}
for lst in other.dropna():
    pair[lst[0]] = lst[1]; pair[lst[1]] = lst[0]
for mode in ("TRAIL12", "EXPANDING"):
    p = scores(mode); R["score"] = p
    s = select(p)
    B = book(R[s])
    books[mode] = B
    eq = B.r.cumsum().to_numpy(); dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
    res.append({"variant": mode, **stats(B), "maxDD": dd, "2025-26 avgR STD cost": B[B.m >= pd.Period("2025-01", "M")].r_std.mean(),
                "with_trigger share": B.with_trigger.mean(), "LEVEL share": B.ctype.mean()})
    yrs[mode] = B.groupby(B.m.dt.year).r.mean()
    print(mode, res[-1]["2025-26 avgR"], res[-1]["2025-26 t"], flush=True)
    if mode == "TRAIL12":
        sel_idx = np.flatnonzero(s)
        ps, pp = [], []
        for seed in range(NSEED):
            rng = np.random.default_rng(seed)
            # P-SIDE: same selected rows, side flipped with prob 0.5 (take the paired opposite-side row)
            flip = rng.random(len(sel_idx)) < 0.5
            idx = [pair.get(i, i) if f else i for i, f in zip(sel_idx, flip)]
            Z = R.loc[idx].copy(); Z["score"] = rng.random(len(Z))
            ps.append(stats(book(Z)))
            # P-PICK: same count per month, random rows of that month
            pick = []
            for M, g in R[s].groupby("m"):
                pool = np.flatnonzero((R.m == M).to_numpy())
                pick += list(rng.choice(pool, size=min(len(g), len(pool)), replace=False))
            Z = R.loc[pick].copy(); Z["score"] = rng.random(len(Z))
            pp.append(stats(book(Z)))
        PS, PP = pd.DataFrame(ps), pd.DataFrame(pp)
        for name, PL in (("P-SIDE", PS), ("P-PICK", PP)):
            res.append({"variant": f"{name} median", **PL.median().to_dict()})
            res.append({"variant": f"{name} q95", **PL.quantile(0.95).to_dict()})
T = pd.DataFrame(res).set_index("variant")
m = T.loc["TRAIL12"]
g1 = m["2025-26 avgR"] > 0 and m["2025-26 t"] >= 2 and m["2025-26 /day"] >= 3
g2 = m["2025-26 avgR"] > T.loc["P-SIDE q95", "2025-26 avgR"] and m["2025-26 avgR"] > T.loc["P-PICK q95", "2025-26 avgR"]
g3 = m["2024-26 avgR"] > 0
verdict = "PASS" if (g1 and g2 and g3) else ("NEAR MISS" if (m["2025-26 avgR"] > 0 and g2 and g3) else "FAIL")
Y = pd.DataFrame(yrs)
BT = books["TRAIL12"]
recent = BT[BT.m >= pd.Period("2025-01", "M")].groupby("m").agg(trades=("r", "size"), R=("r", "sum"), avgR=("r", "mean"))
md = [open("docs/INTRA5.md", encoding="utf-8").read(), "\n# Results\n",
      f"Gates: G1 {g1} · G2 {g2} · G3 {g3} → **{verdict}**\n", T.T.round(3).to_markdown(), "\n## Avg net R by year\n",
      Y.round(3).to_markdown(), "\n## TRAIL12 by month (2025-26)\n", recent.round(3).to_markdown()]
(config.REPORTS / "intra5.md").write_text("\n".join(md), encoding="utf-8")
BT.drop(columns=[c for c in BT.columns if c in FEAT and c not in ("side", "ctype", "with_trigger")]).to_parquet(
    config.DATA / "processed" / "intra5_book_trail12.parquet")
print(T.T.round(3).to_string()); print(Y.round(3).to_string()); print(verdict)
