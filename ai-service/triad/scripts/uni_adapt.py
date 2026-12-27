"""UNI-1A (research_v3/experiments/registered/UNI-1A.md): UNI-1 with the four design choices re-made at the start of every
month on the previous 6 months (primary) / 12 months (info), using only closed out-of-sample trades.
usage: python scripts/uni_adapt.py
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
import uni_book as UB  # noqa: E402
from factory_common import load  # noqa: E402
from tsr import config  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402

P = config.DATA / "processed"
OUT = config.ROOT / "research_v3/experiments/UNI-1A_results.md"
TPLS = ["S05_T1", "S10_T05", "S10_T1", "S10_T2", "S10_N", "S15_T1"]
GRP = ["H1BREAK", "IMPULSE", "PULLBACK", "LEVEL"]
FIRST = pd.Period("2018-05", "M")


def build_long():
    """long table: one row per (group, template, minute, side) with pct >= 0.90, plus overlay R/x."""
    f = P / "uni1a_long.parquet"
    if f.exists():
        return pd.read_parquet(f)
    A = pd.read_parquet(P / "uni_scores_all.parquet")
    A["td"] = (A.entry_time.dt.tz_convert("America/New_York") + pd.Timedelta(hours=6)).dt.date
    U = pd.read_parquet(P / "uni_rows.parquet", columns=["i", "side", "force4h"])
    bars = load()["bars"]
    parts, tops = [], []
    for tpl in TPLS:
        S = A[["group", "i", "side", "entry_idx", "entry_time", "m", "session", "A", "td"]].assign(
            tpl=tpl, p=A[f"p_{tpl}"].to_numpy(), r=A[f"r_{tpl}"].to_numpy(), x=A[f"x_{tpl}"].to_numpy())
        S = UB.percentiles(S)
        S = S[np.isfinite(S.pct) & np.isfinite(S.r)]
        C = S[S.pct >= 0.90].reset_index(drop=True)
        C, ov = UB.overlays(C.drop(columns=["force4h"], errors="ignore"), bars)
        for nm, (r, x) in ov.items():
            C[f"r_{nm}"] = r; C[f"x_{nm}"] = x
        parts.append(C.drop(columns=["force4h"]))
        print("long", tpl, len(C), flush=True)
    L = pd.concat(parts, ignore_index=True); L["M"] = pd.PeriodIndex(L.m, freq="M"); L["m"] = L.m.astype(str)
    L.to_parquet(f)
    return L


def top15(L, A_days):
    """per group+template: daily R of the top 1.5 picks/day (raw score, previous-3-month threshold, one side per minute),
    exactly as UNI-1 step 2 -> used for the monthly template choice. Cached."""
    f = P / "uni1a_top15.parquet"
    if not f.exists():
        import uni_models as UM
        A = pd.read_parquet(P / "uni_scores_all.parquet")
        A["M"] = pd.PeriodIndex(A.m, freq="M")
        A["td"] = (A.entry_time.dt.tz_convert("America/New_York") + pd.Timedelta(hours=6)).dt.date
        cols = {}
        for g in GRP:
            G = A[A.group == g].reset_index(drop=True)
            X = pd.DataFrame({"i": G.i, "m": G.M, "d": G.td})
            for tpl in TPLS:
                B = UM.top_daily(X, G[f"p_{tpl}"].to_numpy(), G[f"r_{tpl}"].to_numpy(float), sorted(G.M.unique())[3:], 1.5)
                cols[f"{g}|{tpl}"] = B.groupby("d").r.sum()
        pd.DataFrame(cols).fillna(0.0).to_parquet(f)
    T = pd.read_parquet(f); T.index = pd.Index([pd.Timestamp(x).date() for x in T.index])
    return {tuple(k.split("|")): T[k].reindex(A_days, fill_value=0.0) for k in T.columns}


def sharpe(d):
    return d.mean() / d.std() * np.sqrt(252) if d.std() > 0 else -np.inf


def run(L, days, look):
    T15 = top15(L, days)
    td_M = pd.Series([pd.Timestamp(d).to_period("M") for d in days], index=days)
    months = pd.period_range(FIRST, L.M.max(), freq="M")
    books, log = [], []
    for M in months:
        lb = days[((td_M >= M - look) & (td_M < M)).to_numpy()]
        if len(lb) < 60:
            continue
        ch = {g: max(TPLS, key=lambda t: sharpe(T15[(g, t)].reindex(lb))) for g in GRP}
        Cm = pd.concat([L[(L.group == g) & (L.tpl == t)] for g, t in ch.items()], ignore_index=True)
        hist = Cm[Cm.M.between(M - look, M - 1)].reset_index(drop=True)
        best, bs = None, -np.inf
        for q in UB.QS:
            for K in UB.KS:
                for mg in UB.MGMT:
                    B = UB.book(hist, {k: (hist[f"r_{k}"].to_numpy(), hist[f"x_{k}"].to_numpy()) for k in UB.MGMT}, q, K, mg)
                    if len(B) / len(lb) < 1.0:
                        continue
                    s = sharpe(UB.daily(B, lb))
                    if s > bs:
                        bs, best = s, (q, K, mg)
        if best is None:
            best = (0.90, 4, "none")
        q, K, mg = best
        cur = Cm[Cm.M == M].reset_index(drop=True)
        B = UB.book(cur, {k: (cur[f"r_{k}"].to_numpy(), cur[f"x_{k}"].to_numpy()) for k in UB.MGMT}, q, K, mg)
        books.append(B.assign(cfg=f"{q}/{K}/{mg}"))
        log.append({"month": str(M), **ch, "q": q, "K": K, "mgmt": mg, "lookback Sharpe": bs, "trades": len(B), "R": B.r.sum()})
    return pd.concat(books, ignore_index=True), pd.DataFrame(log)


def yearly(B, days, tri, S_pool, ref=None):
    rows = []
    for y in range(2018, 2027):
        dy = days[[d.year == y for d in days]]
        if y == 2018:
            dy = dy[[d >= FIRST.start_time.date() for d in dy]]
        By = B[B.td.isin(dy)]; d = UB.daily(By, dy)
        m = UB.metrics(d, By)
        if y >= 2019:
            t = tri[[x.year == y for x in tri.index]]
            m["TRIAD Sharpe"] = UB.metrics(t)["Sharpe"]; m["TRIAD totR"] = t.sum(); m["vol-matched totR"] = d.sum() * t.std() / d.std()
        pl = UB.placebo(S_pool, By, dy, n=100 if y < 2024 else 200)
        m["placebo totR med"] = np.median(pl[:, 0]); m["placebo totR q95"] = np.quantile(pl[:, 0], 0.95)
        rows.append({"year": y, **m})
    return pd.DataFrame(rows)


def verdict(Y):
    ver = []
    for y in (2024, 2025, 2026):
        r = Y.set_index("year").loc[y]
        pm, _ = map(int, r["pos months"].split("/"))
        c = {"1 totR>0 & Sharpe>TRIAD": r.totR > 0 and r.Sharpe > r["TRIAD Sharpe"], "2 top10 <= 60%": r["top10 days % of R"] <= 60,
             "3 pos months": pm >= (7 if y == 2026 else 8), "4 win >= 50%": r["win %"] >= 50, "5 longest DD <= 60d": r["longest DD days"] <= 60}
        ver.append({"year": y, **{k: "ok" if v else "FAIL" for k, v in c.items()}})
    V = pd.DataFrame(ver)
    return V, (V.drop(columns="year") == "ok").all().all()


def main():
    L = build_long()
    days = pd.Index(sorted(L.td.unique()))
    tri = pd.read_parquet(config.ROOT / "research_v3/portfolio/attribution/triad_daily_2019_2026.parquet").TRIAD
    tri.index = pd.Index([pd.Timestamp(x).date() for x in tri.index])
    pool = L.drop_duplicates(["entry_idx"])[["entry_idx", "td", "session", "r_none"]].rename(columns={"r_none": "r"})
    md = ["# UNI-1A results\n", "Spec: research_v3/experiments/registered/UNI-1A.md (registered 2026-12-08 before UNI-1 results).\n",
          "Placebo pool here = candidates with pct >= 0.90 of any template (same session-days, same counts).\n"]
    for look, tag in ((6, "PRIMARY 6-month lookback"), (12, "info 12-month lookback")):
        B, LG = run(L, days, look)
        Y = yearly(B, days, tri, pool)
        V, ok = verdict(Y)
        B.to_parquet(P / f"uni1a_book_{look}m.parquet")
        bs = B.assign(year=[d.year for d in B.td]).groupby(["year", "session"]).r.agg(["size", "sum"]).unstack("session").round(1)
        md += [f"## {tag}\n", Y.round(2).to_markdown(index=False), "\n### By session (trades / R; 0 ASIA, 1 LONDON, 2 NY)\n", bs.to_markdown(),
               "\n### Verdict 2024-2026\n", V.to_markdown(index=False), f"\n**{'PASS' if ok else 'PARTIAL / FAIL'}**\n",
               "\n### Monthly choices\n", LG.round(2).to_markdown(index=False), ""]
        print(tag); print(Y.round(2).to_string()); print(V.to_string()); print(LG.tail(14).to_string(), flush=True)
    OUT.write_text("\n".join(md), encoding="utf-8")


if __name__ == "__main__":
    main()
