"""TRIAD FAMILY QUOTA (user 2026-12-08): one system over all candidate families, a specialised model per family, and a fixed
quota per family instead of a global top-K per brain. Research only; the live stack is not touched.

Families
  T1 template (TREND: 1 x H1 ATR stop, TP 2R, outcome = intra5_dev_tp2_r): TREND-PULLBACK (ctype 0), TREND-LEVEL (ctype 1).
     NEW: one C+D model per family (3 LightGBM regressions on no-target net R clipped [-1.2, 4], trailing 12 months, monthly).
  T2 template (SWARM: $15 stop, no target, outcome = F15 net R): DAYEXT, LEVEL, IMPULSE, COMPRESS, PULLBACK, PREVBAR
     (one model per family with arm F features, exactly as the live SWARM; per-family scores kept instead of only the best).
  LEVELS v1.2: unchanged, all its signals (daily R from data/processed/v12_daily_R.parquet) -> its share is always kept.
Selection (primary Q-EQUAL): per family, monthly threshold = quantile of that family's previous 3 months' scores giving K_f rows
per trading day; K_f = 2.5 for each T1 family (TREND total 5/day) and 7/6 for each T2 family (SWARM total 7/day).
One trade per entry minute over the whole system: the selected row with the highest percentile inside its own family's previous
3 months' scores. Weights as TRIAD 4:2:1 in LEVELS-R units: LEVELS x1, T1 trades x0.5, T2 trades x0.25.
BASE = TRIAD today: LEVELS + 0.5 x TREND C+D TP2 book + 0.25 x SWARM arm F book (REG rebuild, parity checked before).
Info only: Q-SHARE (K_f = the family's share of today's book over the previous 3 months, same totals).
Registered rule (written before running): Q-EQUAL replaces TRIAD only if its daily Sharpe AND ret/DD beat BASE in BOTH
2025 (04-12) and 2026 (to 11-05). 2025-26 have been seen before, so a PASS would be probation only.
Writes reports/triad_family_quota.md; caches per-family scores in data/processed/triad_fq_*.parquet.
"""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
SCORED = pd.period_range("2025-01", "2026-11", freq="M"); TRADED = pd.period_range("2025-04", "2026-11", freq="M")
END = pd.Timestamp("2026-11-06", tz="UTC")
SIX = ["DAYEXT", "LEVEL", "IMPULSE", "COMPRESS", "PULLBACK", "PREVBAR"]
WIN = {"2025 (04-12)": ("2025-04-01", "2025-12-31"), "2026": ("2026-01-01", "2026-11-05")}


def ny_day(t):
    return t.dt.tz_convert("America/New_York").dt.date


# ---------- T1: TREND per-family models ----------
def trend_scores():
    f = P / "triad_fq_trend.parquet"
    if f.exists():
        return pd.read_parquet(f)
    R = pd.read_parquet(P / "intra5_rows.parquet")
    R["r_tp2"] = np.load(P / "intra5_dev_tp2_r.npy")
    R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
    out = []
    for c, fam in ((0, "T-PULLBACK"), (1, "T-LEVEL")):
        X = R[R.ctype == c].reset_index(drop=True)
        ps = []
        for seed in (0, 1, 2):
            q = np.full(len(X), np.nan)
            for M in SCORED:
                tr = ((X.m >= M - 12) & (X.m < M)).to_numpy(); te = (X.m == M).to_numpy()
                if te.sum() == 0 or tr.sum() < 2000:
                    continue
                q[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X.loc[tr, intra5.FEAT], X.r[tr].clip(-1.2, 4.0)).predict(X.loc[te, intra5.FEAT])
            ps.append(q)
        X["p"] = np.nanmean(np.vstack(ps), axis=0)
        out.append(X.loc[np.isfinite(X.p), ["i", "side", "entry_idx", "entry_time", "m", "r_tp2", "p"]].rename(columns={"r_tp2": "r"}).assign(fam=fam, tpl="T1"))
        print("trend", fam, "done", flush=True)
    T = pd.concat(out, ignore_index=True); T.to_parquet(f)
    return T


# ---------- T2: SWARM per-family models (arm F pipeline) ----------
def swarm_scores():
    f = P / "triad_fq_swarm.parquet"
    if f.exists():
        return pd.read_parquet(f)
    src = open("scripts/intraf_winloss_label.py", encoding="utf-8").read().split("def top7")[0]
    ns = {"__name__": "fq"}; exec(compile(src, "intraf_winloss_label", "exec"), ns)
    R0, FAM, score = ns["R0"], ns["FAM"], ns["score"]
    out = []
    for fam in SIX:
        g = FAM[FAM.family == fam].drop_duplicates("i", keep="first")
        X = R0.merge(g[["i", "trig"]], on="i"); X["with_trigger"] = (X.side == X.trig).astype(int); X = X.reset_index(drop=True)
        X["p"] = score(X, "REG")
        out.append(X.loc[np.isfinite(X.p), ["i", "side", "entry_idx", "entry_time", "m", "r", "p"]].assign(fam=fam, tpl="T2"))
        print("swarm", fam, "done", flush=True)
    S = pd.concat(out, ignore_index=True); S.to_parquet(f)
    return S


A = pd.concat([trend_scores(), swarm_scores()], ignore_index=True)
A = A[A.entry_time < END].reset_index(drop=True)
A["d"] = ny_day(A.entry_time)
tdays = A.groupby("m").d.nunique()
FAMS = list(A.fam.unique())

# BASE books
I5 = pd.read_parquet(P / "intra5_cd_tp2_book.parquet").rename(columns={"r_tp2": "r"})
I5 = I5[(I5.entry_time >= "2025-04-01") & (I5.entry_time < END)].copy(); I5["d"] = ny_day(I5.entry_time)
SW = pd.read_parquet(P / "intraf_winloss_books.parquet"); SW = SW[(SW.book == "REG") & (SW.entry_time < END)].copy()
SW["d"] = ny_day(SW.entry_time)
V12 = pd.read_parquet(P / "v12_daily_R.parquet")["v12_R"]

# family of each BASE trade (for Q-SHARE): TREND by ctype, SWARM by its best family
rows5 = pd.read_parquet(P / "intra5_rows.parquet", columns=["i", "side", "ctype"]).drop_duplicates(["i", "side"])
I5 = I5.merge(rows5, on=["i", "side"], how="left"); I5["fam"] = np.where(I5.ctype == 0, "T-PULLBACK", "T-LEVEL")
best = A[A.tpl == "T2"].sort_values("p", ascending=False).drop_duplicates(["i", "side"])[["i", "side", "fam"]]
SW = SW.merge(best, on=["i", "side"], how="left")
share_src = pd.concat([I5[["m", "fam"]], SW[["m", "fam"]]])


def quota(M, fam, mode):
    tot = 5.0 if fam.startswith("T-") else 7.0
    if mode == "EQUAL":
        return tot / (2 if fam.startswith("T-") else 6)
    prevm = [M - 3, M - 2, M - 1]
    g = share_src[share_src.m.isin(prevm)]
    g = g[g.fam.str.startswith("T-")] if fam.startswith("T-") else g[~g.fam.str.startswith("T-")]
    return tot * (g.fam == fam).mean() if len(g) else tot / (2 if fam.startswith("T-") else 6)


def book(mode):
    sel = []
    for fam in FAMS:
        X = A[A.fam == fam]
        for M in TRADED:
            prev = X.p[X.m.isin([M - 3, M - 2, M - 1])].to_numpy()
            cur = X[X.m == M]
            if len(prev) == 0 or len(cur) == 0:
                continue
            nd = int(tdays.reindex([M - 3, M - 2, M - 1]).fillna(0).sum())
            k = quota(M, fam, mode)
            if k <= 0:
                continue
            thr = np.quantile(prev, 1 - min(k * nd / len(prev), 1.0))
            c = cur[cur.p >= thr].copy()
            c["pct"] = np.searchsorted(np.sort(prev), c.p.to_numpy()) / len(prev)
            sel.append(c)
    B = pd.concat(sel).sort_values(["entry_idx", "pct"], ascending=[True, False]).drop_duplicates("entry_idx")
    B["w"] = np.where(B.tpl == "T1", 0.5, 0.25)
    return B


def daily(parts, days):
    out = pd.Series(0.0, index=days)
    for s in parts:
        out = out.add(s.reindex(days, fill_value=0.0), fill_value=0.0)
    return out


def metrics(day):
    eq = day.cumsum(); dd = (eq - eq.cummax()).min()
    return {"totR": day.sum(), "Sharpe": day.mean() / day.std() * np.sqrt(252), "maxDD": dd, "ret/DD": day.sum() / abs(dd),
            "worst day": day.min(), "pos days %": (day > 0).mean() * 100}


books = {"Q-EQUAL": book("EQUAL"), "Q-SHARE (info)": book("SHARE")}
rows, mix = [], []
for w, (a, b) in WIN.items():
    lo, hi = pd.Timestamp(a).date(), pd.Timestamp(b).date()
    days = pd.Index(sorted(d for d in A.d.unique() if lo <= d <= hi))
    v = V12.copy(); v.index = pd.Index([pd.Timestamp(x).date() for x in v.index]); v = v[(v.index >= lo) & (v.index <= hi)]
    i5 = I5[(I5.d >= lo) & (I5.d <= hi)]; sw = SW[(SW.d >= lo) & (SW.d <= hi)]
    base = daily([v, 0.5 * i5.groupby("d").r.sum(), 0.25 * sw.groupby("d").r.sum()], days)
    rows.append({"system": "BASE (TRIAD)", "window": w, "T1 trades": len(i5), "T2 trades": len(sw), **metrics(base), "corr BASE": 1.0})
    for k, B in books.items():
        g = B[(B.d >= lo) & (B.d <= hi)]
        x = daily([v, (g.r * g.w).groupby(g.d).sum()], days)
        rows.append({"system": k, "window": w, "T1 trades": int((g.tpl == "T1").sum()), "T2 trades": int((g.tpl == "T2").sum()),
                     **metrics(x), "corr BASE": x.corr(base)})
        if k == "Q-EQUAL":
            mix.append(g.groupby("fam").r.agg(["size", "mean", "sum"]).assign(window=w))
T = pd.DataFrame(rows)
ok = all(T[(T.system == "Q-EQUAL") & (T.window == w)][c].iloc[0] > T[(T.system == "BASE (TRIAD)") & (T.window == w)][c].iloc[0]
         for w in WIN for c in ("Sharpe", "ret/DD"))
out = [__doc__.replace("\n", "  \n"), "", T.round(3).to_markdown(index=False), "",
       "## Q-EQUAL by family (R per trade, unweighted)", "", pd.concat(mix).round(3).to_markdown(), "",
       f"## Verdict\n\n- Q-EQUAL: **{'PASS (probation)' if ok else 'FAIL'}**", ""]
(config.ROOT / "reports" / "triad_family_quota.md").write_text("\n".join(out), encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")
print("\n".join(out[2:]))
