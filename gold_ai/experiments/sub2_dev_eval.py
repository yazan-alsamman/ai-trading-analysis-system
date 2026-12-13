"""Full evaluation of the sub-engine v2 book on DEV only (2021-01..2025-06), rebuilt from the saved step-3 scores and
choices exactly as sub_step45 does. Read-only on gold_ai/datasets/unified/; TEST is not touched. Run with SUBV=2."""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

assert os.environ.get("SUBV") == "2", "run with SUBV=2"
from ..settings import REPORTS  # noqa: E402
from .cand_families2 import trend_sign  # noqa: E402
from .cand_lab import load  # noqa: E402
from .sub_step1 import SUB  # noqa: E402
from .sub_step3 import candidates, select  # noqa: E402
from .sub_step45 import DAYS, DEV, daily, sharpe  # noqa: E402
from .unified_book_build import eq_risk  # noqa: E402

OUT = REPORTS / "sub2_dev_eval"


def tstats(r: pd.Series) -> dict:
    w, l = r[r > 0], r[r <= 0]
    return {"trades": len(r), "R/trade": r.mean(), "median_R": r.median(), "win%": 100 * (r > 0).mean(),
            "avg_win": w.mean(), "avg_loss": l.mean(), "PF": w.sum() / -l.sum() if l.sum() < 0 else np.nan,
            "R>=2 %": 100 * (r >= 2).mean(), "total_R": r.sum()}


def dstats(x: pd.Series) -> dict:
    eq = x.cumsum(); mo = x.groupby(x.index.to_period("M")).sum(); tr = x[x != 0]
    return {"Sharpe": sharpe(x), "days+% (traded)": 100 * (tr > 0).mean(), "top10d%": 100 * x.nlargest(10).sum() / x.sum() if x.sum() > 0 else np.nan,
            "maxDD": (eq - eq.cummax()).min(), "maxDD/annvol": (eq - eq.cummax()).min() / (x.std() * np.sqrt(252)),
            "months+": f"{(mo > 0).sum()}/{len(mo)}", "worst_month": mo.min(), "best_month": mo.max(),
            "worst_day": x.min(), "best_day": x.max()}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    b = load(); C = candidates(b); C["t"] = pd.to_datetime(C["t"])
    P = pd.read_parquet(SUB / "step3_scores.parquet")
    G = pd.read_csv(REPORTS / "sub2" / "sub_step4_gate.csv")
    G = G[G["PASS"]]
    h4 = trend_sign(b, "4h"); hour = b.index.hour.to_numpy()
    parts, books = [], {}
    for _, r in G.iterrows():
        e, opt, col = r["engine"], r["option"], r["combo"]
        Ce = C[C["engine"] == e]
        if opt == "no_model":
            d = Ce.sort_values("pos", kind="stable").drop_duplicates("cid").dropna(subset=[col])
        else:
            d = select(C, P[(P["engine"] == e) & (P["combo"] == col)], col, float(opt[1:])).dropna(subset=[col])
            d["t"] = pd.to_datetime(d["t"])
        d = d[(d["t"] >= DEV[0]) & (d["t"] <= DEV[1])]
        assert len(d) == r["DEV_trades"], (e, len(d), r["DEV_trades"])
        books[e] = daily(d, col)
        x = C.loc[d.index, ["pos", "side", "t"]].assign(engine=e, r=d[col].to_numpy(), combo=col, option=opt)
        parts.append(x)
    T = pd.concat(parts, ignore_index=True)
    T["withH4"] = h4[T["pos"].to_numpy()] == T["side"].to_numpy()
    T["hour"] = hour[T["pos"].to_numpy()]
    T["session"] = pd.cut(T["hour"], [-1, 6, 12, 16, 23], labels=["Asia 00-07", "London 07-13", "NY 13-17", "Late 17-24"])
    D = pd.DataFrame(books)
    book = eq_risk(D, {c: pd.Timestamp(DEV[0]) for c in D.columns}).reindex(DAYS).fillna(0.0)
    T.to_parquet(OUT / "trades.parquet")

    # 1. per engine
    E = []
    for e, g in T.groupby("engine"):
        x = D[e]
        E.append({"engine": e, "option": g["option"].iat[0], "combo": g["combo"].iat[0], "per_day": len(g) / len(DAYS),
                  "active_days%": 100 * (x != 0).mean(), **tstats(g["r"]), **dstats(x),
                  "buy%": 100 * (g["side"] == 1).mean(), "R_buy": g.loc[g["side"] == 1, "r"].mean(), "R_sell": g.loc[g["side"] == -1, "r"].mean(),
                  **{f"R_{y}": g.loc[g["t"].dt.year == y, "r"].sum() for y in range(2021, 2026)}})
    E = pd.DataFrame(E).sort_values("Sharpe", ascending=False)
    E.to_csv(OUT / "engines.csv", index=False)

    # 2. book: trades per day
    n = T.groupby("t").size().reindex(DAYS, fill_value=0)
    ne = T.groupby("t")["engine"].nunique().reindex(DAYS, fill_value=0)
    per_day = {"mean": n.mean(), "median": n.median(), "p10": n.quantile(0.1), "p90": n.quantile(0.9), "max": n.max(),
               "days_0%": 100 * (n == 0).mean(), "days_1-3%": 100 * n.between(1, 3).mean(), "days_4-7%": 100 * n.between(4, 7).mean(),
               "days_8-15%": 100 * n.between(8, 15).mean(), "days_16+%": 100 * (n >= 16).mean(), "engines_active_mean": ne.mean()}
    nY = n.groupby(n.index.year).mean()

    # 3. book daily (weighted, as the plan) + pooled trades
    bk = {"weighted book (plan)": dstats(book), "pooled trades": tstats(T["r"])}
    byY = pd.DataFrame({"Sharpe": book.groupby(book.index.year).apply(sharpe), "book_R": book.groupby(book.index.year).sum(),
                        "trades/day": nY, "R/trade": T.groupby(T["t"].dt.year)["r"].mean(),
                        "win%": T.groupby(T["t"].dt.year)["r"].apply(lambda r: 100 * (r > 0).mean())})
    mo = book.groupby(book.index.to_period("M")).sum()
    dow = pd.DataFrame({"book_R": book.groupby(book.index.dayofweek).sum(), "R/trade": T.groupby(T["t"].dt.dayofweek)["r"].mean(),
                        "trades": T.groupby(T["t"].dt.dayofweek).size()})
    side = T.groupby("side")["r"].agg(["size", "mean", "sum"]).assign(share=lambda z: 100 * z["size"] / len(T))
    trend = T.groupby("withH4")["r"].agg(["size", "mean", "sum"]).assign(share=lambda z: 100 * z["size"] / len(T))
    sess = T.groupby("session", observed=True)["r"].agg(["size", "mean", "sum"]).assign(share=lambda z: 100 * z["size"] / len(T))
    fam = T.assign(grp=T["engine"].str.split(":").str[0]).groupby("grp")["r"].agg(["size", "mean", "sum"])
    # trades per day vs result
    dd_ = pd.DataFrame({"n": n, "R": book})
    dd_["n_bucket"] = pd.cut(dd_["n"], [-1, 0, 3, 7, 15, 1000], labels=["0", "1-3", "4-7", "8-15", "16+"])
    nb = dd_.groupby("n_bucket", observed=True)["R"].agg(["size", "mean", "sum"])
    corr = D.corr().where(~np.eye(D.shape[1], dtype=bool)).stack()
    top_pairs = corr[corr.index.get_level_values(0) < corr.index.get_level_values(1)].sort_values(ascending=False).head(8)
    contrib = (D.sum() / D.sum().sum() * 100).sort_values(ascending=False)

    pd.set_option("display.width", 260); pd.set_option("display.max_columns", 40)
    print("== engines (DEV) =="); print(E.drop(columns=[c for c in E.columns if c.startswith("R_20")]).round(3).to_string(index=False))
    print("\n== engines R by year =="); print(E[["engine"] + [f"R_{y}" for y in range(2021, 2026)]].round(1).to_string(index=False))
    print("\n== trades per day (all engines) =="); print({k: round(v, 2) for k, v in per_day.items()})
    print("\n== book =="); print(pd.DataFrame(bk).round(3).to_string())
    print("\n== by year =="); print(byY.round(3).to_string())
    print("\n== months: worst 5 / best 5 =="); print(mo.nsmallest(5).round(2).to_string()); print(mo.nlargest(5).round(2).to_string())
    print("\n== weekday (0=Mon) =="); print(dow.round(3).to_string())
    print("\n== side =="); print(side.round(3).to_string()); print("\n== with H4 trend =="); print(trend.round(3).to_string())
    print("\n== session (UTC hour of entry) =="); print(sess.round(3).to_string())
    print("\n== source group =="); print(fam.round(3).to_string())
    print("\n== trades that day -> book R that day =="); print(nb.round(3).to_string())
    print("\n== share of book raw R by engine (unweighted) =="); print(contrib.round(1).to_string())
    print("\n== most correlated engine pairs =="); print(top_pairs.round(2).to_string())
    pd.DataFrame([per_day]).to_csv(OUT / "per_day.csv", index=False); byY.to_csv(OUT / "by_year.csv")
    mo.to_csv(OUT / "months.csv"); pd.DataFrame(bk).to_csv(OUT / "book.csv")


if __name__ == "__main__":
    main()
