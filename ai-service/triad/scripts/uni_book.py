"""UNI-1 stages 4-7 (research_v3/experiments/registered/UNI-1.md): comparative percentile, session budget book, DEV grid,
yearly report with the user's operational criteria, TRIAD comparison, same-pool random placebo.
usage: python scripts/uni_book.py
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402

P = config.DATA / "processed"
OUT = config.ROOT / "research_v3/experiments/UNI-1_results.md"
SK = {"S05": 0.5, "S10": 1.0, "S15": 1.5}
TM = {"T05": 0.5, "T1": 1.0, "T2": 2.0, "N": np.nan}
QS, KS, MGMT = (0.90, 0.95, 0.98), (2, 3, 4), {"none": np.nan, "BE0.5": 0.5, "BE1": 1.0}
MAXOPEN = 6
SESS = {0: "ASIA", 1: "LONDON", 2: "NY"}
DEV = (pd.Timestamp("2018-01-01").date(), pd.Timestamp("2021-12-31").date())


def percentiles(S):
    """percentile of each score vs the same group+session scores of the previous 3 months."""
    S = S.copy(); S["M"] = pd.PeriodIndex(S.m, freq="M"); S["pct"] = np.nan
    for (g, se), G in S.groupby(["group", "session"]):
        for M, cur in G.groupby("M"):
            prev = np.sort(G.p[G.M.isin([M - 3, M - 2, M - 1])].dropna().to_numpy())
            if len(prev) < 200:
                continue
            S.loc[cur.index, "pct"] = np.searchsorted(prev, cur.p.to_numpy(), side="right") / len(prev)
    return S


def overlays(C, bars):
    """re-simulate candidate trades with breakeven management (same stop, target, 4 h / day-end / news exit)."""
    U = pd.read_parquet(P / "uni_rows.parquet", columns=["i", "side", "force4h"])
    C = C.merge(U, on=["i", "side"], how="left")
    sk = C.tpl.str.split("_").str[0].map(SK).to_numpy(); tm = C.tpl.str.split("_").str[1].map(TM).to_numpy()
    out = {"none": (C.r.to_numpy(), C.x.to_numpy())}
    for nm, be in MGMT.items():
        if nm == "none":
            continue
        o = pd.DataFrame({"ts": bars.index[C.i.to_numpy()], "side": C.side.to_numpy(), "entry_type": "market",
                          "sl_dist": sk * C.A.to_numpy(), "tp_r": tm, "force_exit_ts": C.force4h,
                          "be_trigger_r": be, "be_offset_r": 0.05})
        t = simulate(bars, o, COST)
        out[nm] = (t.r.to_numpy(), t.exit_idx.to_numpy())
    return C, out


def book(C, ov, q, K, mg):
    r, x = ov[mg]
    m = (C.pct.to_numpy() >= q) & np.isfinite(r)
    Z = C[m].assign(r=r[m], x=x[m]).sort_values(["entry_idx", "pct"], ascending=[True, False]).drop_duplicates("entry_idx")
    keep = np.zeros(len(Z), bool); open_x = []; cnt = {}
    for k, (e, xx, td, se) in enumerate(zip(Z.entry_idx.to_numpy(), Z.x.to_numpy(), Z.td.to_numpy(), Z.session.to_numpy())):
        open_x = [v for v in open_x if v > e]
        key = (td, se)
        if len(open_x) >= MAXOPEN or cnt.get(key, 0) >= K:
            continue
        keep[k] = True; open_x.append(xx); cnt[key] = cnt.get(key, 0) + 1
    return Z[keep]


def daily(B, days):
    return B.groupby("td").r.sum().reindex(days, fill_value=0.0)


def metrics(d, B=None):
    eq = d.cumsum(); dd = eq - eq.cummax()
    under = (dd < 0).astype(int).to_numpy(); longest = run = 0
    for u in under:
        run = run + 1 if u else 0; longest = max(longest, run)
    tot = d.sum(); top10 = d.sort_values(ascending=False).head(10).sum()
    mo = d.groupby([pd.Timestamp(x).to_period("M") for x in d.index]).sum()
    wk = d.groupby([pd.Timestamp(x).to_period("W") for x in d.index]).sum()
    out = {"totR": tot, "Sharpe": d.mean() / d.std() * np.sqrt(252) if d.std() > 0 else np.nan, "maxDD": dd.min(),
           "longest DD days": longest, "pos days %": (d[d != 0] > 0).mean() * 100, "pos weeks %": (wk > 0).mean() * 100,
           "pos months": f"{int((mo > 0).sum())}/{len(mo)}", "top10 days % of R": top10 / tot * 100 if tot > 0 else np.nan,
           "worst day": d.min()}
    if B is not None:
        out = {"trades": len(B), "/day": len(B) / max(len(d), 1), "win %": (B.r > 0).mean() * 100, "R/trade": B.r.mean(), **out}
    return out


def placebo(C, B, days, n=200, seed=20261208):
    """same session-days, same number of trades, random candidates (one row per minute) of the same pool."""
    rng = np.random.default_rng(seed)
    # fix 2026-12-08: shuffle first so the kept side per minute is random (before: always the long row)
    pool = C.sample(frac=1.0, random_state=seed).drop_duplicates("entry_idx")[["td", "session", "r"]].dropna().reset_index(drop=True)
    need = B.groupby(["td", "session"]).size()
    pool = pool.merge(need.rename("n").reset_index(), on=["td", "session"])
    key = pool.groupby(["td", "session"]).ngroup().to_numpy()
    res = []
    for _ in range(n):
        u = rng.random(len(pool))
        rk = pd.Series(u).groupby(key).rank(method="first").to_numpy()
        g = pool[rk <= pool.n.to_numpy()]
        d = g.groupby("td").r.sum().reindex(days, fill_value=0.0)
        res.append((d.sum(), d.mean() / d.std() * np.sqrt(252)))
    return np.array(res)


def main():
    S = pd.read_parquet(P / "uni_scores.parquet")
    S = percentiles(S)
    S["td"] = (S.entry_time.dt.tz_convert("America/New_York") + pd.Timedelta(hours=6)).dt.date
    C = S[np.isfinite(S.pct) & (S.pct >= min(QS))].reset_index(drop=True)
    bars = load()["bars"]
    C, ov = overlays(C, bars)
    alldays = pd.Index(sorted(S.td[np.isfinite(S.pct)].unique()))
    devdays = alldays[(alldays >= DEV[0]) & (alldays <= DEV[1])]

    grid = []
    for q in QS:
        for K in KS:
            for mg in MGMT:
                B = book(C, ov, q, K, mg); Bd = B[B.td.isin(devdays)]
                grid.append({"q": q, "K": K, "mgmt": mg, **metrics(daily(Bd, devdays), Bd)})
    G = pd.DataFrame(grid)
    elig = G[G["/day"] >= 1.0]
    best = elig.loc[elig.Sharpe.idxmax()]
    q, K, mg = best.q, int(best.K), best.mgmt
    print("DEV grid"); print(G.round(3).to_string())
    print("CHOSEN", q, K, mg, flush=True)

    B = book(C, ov, q, K, mg)
    tri = pd.read_parquet(config.ROOT / "research_v3/portfolio/attribution/triad_daily_2019_2026.parquet").TRIAD
    tri.index = pd.Index([pd.Timestamp(x).date() for x in tri.index])
    rows, trows, bys = [], [], []
    for y in range(2017, 2027):
        days = alldays[[d.year == y for d in alldays]]
        if len(days) == 0:
            continue
        By = B[B.td.isin(days)]; d = daily(By, days)
        m = metrics(d, By)
        if y >= 2019:
            t = tri[[x.year == y for x in tri.index]]
            mt = metrics(t); trows.append({"year": y, **mt})
            m["TRIAD Sharpe"] = mt["Sharpe"]; m["TRIAD totR"] = mt["totR"]
            m["vol-matched totR"] = d.sum() * t.std() / d.std()
        pl = placebo(C if False else S[np.isfinite(S.pct)], By, days, n=100 if y < 2024 else 200)
        m["placebo totR med"] = np.median(pl[:, 0]); m["placebo totR q95"] = np.quantile(pl[:, 0], 0.95)
        rows.append({"year": y, **m})
        for se, nm in SESS.items():
            g = By[By.session == se]; bys.append({"year": y, "session": nm, "trades": len(g), "win %": (g.r > 0).mean() * 100, "R": g.r.sum()})
        print(y, "done", flush=True)
    Y = pd.DataFrame(rows); T = pd.DataFrame(trows); BS = pd.DataFrame(bys)
    BG = B.assign(year=[d.year for d in B.td]).groupby(["year", "group"]).r.agg(["size", "mean", "sum"]).round(3).unstack("group")

    # registered verdict
    ver = []
    for y in (2024, 2025, 2026):
        r = Y.set_index("year").loc[y]
        pm, nm_ = map(int, r["pos months"].split("/"))
        checks = {"1 totR>0 & Sharpe>TRIAD": r.totR > 0 and r.Sharpe > r["TRIAD Sharpe"],
                  "2 top10 <= 60%": r["top10 days % of R"] <= 60,
                  "3 pos months": pm >= (7 if y == 2026 else 8),
                  "4 win >= 50%": r["win %"] >= 50,
                  "5 longest DD <= 60d": r["longest DD days"] <= 60}
        ver.append({"year": y, **{k: "ok" if v else "FAIL" for k, v in checks.items()}})
    V = pd.DataFrame(ver)
    allok = (V.drop(columns="year") == "ok").all().all()
    B.to_parquet(P / "uni_book.parquet")
    md = ["# UNI-1 results\n", "Spec: research_v3/experiments/registered/UNI-1.md (registered 2026-12-08 before scoring).\n",
          f"## DEV grid (2018-2021) — chosen q={q}, K={K}/session/day, management={mg}\n", G.round(3).to_markdown(index=False),
          "\n## Engine by year (R = each trade's own template R, 1 unit risk per trade)\n", Y.round(2).to_markdown(index=False),
          "\n## TRIAD by year (daily TRIAD column, v1.2 R units)\n", T.round(2).to_markdown(index=False),
          "\n## By session\n", BS.round(2).to_markdown(index=False), "\n## By model group (trades / mean R / total R)\n", BG.to_markdown(),
          "\n## Registered verdict (2024, 2025, 2026)\n", V.to_markdown(index=False), f"\n**{'PASS' if allok else 'PARTIAL / FAIL'}**\n"]
    OUT.write_text("\n".join(md), encoding="utf-8")
    pd.set_option("display.width", 320); pd.set_option("display.max_columns", 40)
    print(Y.round(2).to_string()); print(T.round(2).to_string()); print(BS.round(2).to_string()); print(V.to_string())


if __name__ == "__main__":
    main()
