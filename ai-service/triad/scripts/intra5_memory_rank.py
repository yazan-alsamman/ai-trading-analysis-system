"""TREND model memory + in-day ranking test (docs/INTRA5_MEMORY_RANK.md). Research only; live stack untouched.
Caches scores in data/processed/intra5_mr_<variant>_s<seed>.npy; writes reports/intra5_memory_rank.md.
    .venv\\Scripts\\python.exe scripts\\intra5_memory_rank.py
"""
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMRanker, LGBMRegressor

from tsr import config, intra5
from tsr.pipeline import PARAMS

P = config.DATA / "processed"
R = pd.read_parquet(P / "intra5_rows.parquet")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
R["r2"] = np.load(P / "intra5_dev_tp2_r.npy")
X = R[intra5.FEAT]
Y = R.r.clip(-1.2, 4.0).to_numpy()
REL = np.digitize(Y, [0.0, 1.0, 2.0, 3.0], right=True)          # ≤0→0, (0,1]→1, (1,2]→2, (2,3]→3, >3→4
months = pd.period_range("2017-01", "2026-11", freq="M")
tdays = R.groupby("m").d.nunique()
mi = (R.m.dt.year * 12 + R.m.dt.month).to_numpy()

VARS = {"REF": (12, None, False), "W6": (6, None, False), "W24": (24, None, False),
        "HL3": (24, 3.0, False), "HL6": (24, 6.0, False), "RANK": (12, None, True)}


def scores(name, seed):
    f = P / f"intra5_mr_{name}_s{seed}.npy"
    if f.exists():
        return np.load(f)
    win, hl, rank = VARS[name]
    p = np.full(len(R), np.nan); t0 = time.time()
    for M in months:
        tr = ((R.m >= M - win) & (R.m < M)).to_numpy(); te = (R.m == M).to_numpy()
        if te.sum() == 0 or tr.sum() < 2000:
            continue
        if rank:
            idx = np.flatnonzero(tr)
            idx = idx[np.argsort(R.d.to_numpy()[idx], kind="stable")]
            grp = pd.Series(R.d.to_numpy()[idx]).groupby(R.d.to_numpy()[idx], sort=False).size().to_numpy()
            mdl = LGBMRanker(**PARAMS, objective="lambdarank", random_state=seed).fit(X.iloc[idx], REL[idx], group=grp)
        else:
            w = None
            if hl:
                age = (M.year * 12 + M.month) - mi[tr]
                w = 0.5 ** (age / hl)
            mdl = LGBMRegressor(**PARAMS, random_state=seed).fit(X[tr], Y[tr], sample_weight=w)
        p[te] = mdl.predict(X[te])
    np.save(f, p); print(f"{name} seed {seed} done {time.time() - t0:.0f}s", flush=True)
    return p


def book(p):
    sel = np.zeros(len(R), bool)
    for k, M in enumerate(months):
        if k < 3:
            continue
        prev = R.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
        nd = int(tdays.reindex(months[k - 3:k]).fillna(0).sum())
        if prev.sum() == 0:
            continue
        sel |= (R.m == M).to_numpy() & (p >= intra5.threshold(p[prev], nd))
    B = R[sel & (R.m >= pd.Period("2017-04", "M")).to_numpy()].assign(score=p[sel & (R.m >= pd.Period("2017-04", "M")).to_numpy()])
    return B.sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")


ALLD = pd.Index(sorted(R.d.unique()))


def metrics(B, lo, hi):
    lo_, hi_ = pd.Timestamp(lo).date(), pd.Timestamp(hi).date()
    days = ALLD[(ALLD >= lo_) & (ALLD <= hi_)]
    g = B[(B.d >= lo_) & (B.d <= hi_)]
    day = g.r2.groupby(g.d).sum().reindex(days, fill_value=0.0); eq = day.cumsum(); dd = (eq - eq.cummax()).min()
    return {"trades": len(g), "/day": len(g) / len(days), "R/trade": g.r2.mean(), "totR": day.sum(),
            "Sharpe": day.mean() / day.std() * np.sqrt(252), "maxDD": dd, "ret/DD": day.sum() / abs(dd)}


WIN = {"2017-23": ("2017-04-01", "2023-12-31"), "2024->end": ("2024-01-01", "2026-12-31"),
       "2025->end": ("2025-01-01", "2026-12-31")}
S = {k: np.nanmean(np.vstack([scores(k, s) for s in (0, 1, 2)]), axis=0) for k in VARS}

stored = np.load(P / "intra5_scores_regens.npy"); ok = np.isfinite(stored) & np.isfinite(S["REF"])
ref_book = pd.read_parquet(P / "intra5_cd_tp2_book.parquet")
books = {k: book(v) for k, v in S.items()}
par = (f"Parity REF vs stored scores: corr {np.corrcoef(stored[ok], S['REF'][ok])[0, 1]:.4f}, max |diff| "
       f"{np.abs(stored[ok] - S['REF'][ok]).max():.4f}; REF book {len(books['REF'])} trades vs stored TP2 book {len(ref_book)}.")
print(par)

T = pd.DataFrame([{"variant": k, "window": w, **metrics(B, *WIN[w])} for k, B in books.items() for w in WIN])
Yr = pd.DataFrame([{"variant": k, "year": y, **metrics(B, f"{y}-01-01", f"{y}-12-31")} for k, B in books.items()
                   for y in range(2017, 2027)])
base = T[T.variant == "REF"].set_index("window")
verdict = []
for k in VARS:
    if k == "REF":
        continue
    s = T[T.variant == k].set_index("window")
    ok2 = all(s.loc[w, "ret/DD"] > base.loc[w, "ret/DD"] and s.loc[w, "Sharpe"] > base.loc[w, "Sharpe"] for w in ("2017-23", "2024->end"))
    common = len(set(books[k].index) & set(books["REF"].index)) / max(len(books[k]), 1)
    verdict.append(f"- {k}: {'PASS' if ok2 else 'FAIL'} (picks shared with REF {common:.0%})")
fmt = {"/day": "{:.2f}", "R/trade": "{:+.3f}", "totR": "{:+.0f}", "Sharpe": "{:.2f}", "maxDD": "{:.0f}", "ret/DD": "{:.2f}"}


def md(df):
    d = df.copy()
    for c, f in fmt.items():
        d[c] = d[c].map(f.format)
    return d.to_markdown(index=False)


out = ["# TREND: model memory and in-day ranking (docs/INTRA5_MEMORY_RANK.md)", "",
       "TP2 net R, 5/day threshold from the previous 3 months, one side per minute, no cap, 3-seed mean. Registered: replace REF "
       "only if ret/DD AND Sharpe beat it in BOTH 2017-23 and 2024->end.", "", par, "", md(T), "", "## Verdict", "", *verdict, "",
       "## Sharpe by year", "", Yr.pivot(index="year", columns="variant", values="Sharpe").round(2).to_markdown(), "",
       "## R/trade by year", "", Yr.pivot(index="year", columns="variant", values="R/trade").round(3).to_markdown(), ""]
(config.ROOT / "reports" / "intra5_memory_rank.md").write_text("\n".join(out), encoding="utf-8")
print(md(T)); print("\n".join(verdict))
