"""Full detail of the reference (BOOK5 + TRIAD, unified_scorecard.reference) on several windows.
Book level = the real weighted book (monthly equal risk). Trade level = each trade at its book weight ("book R") and at 1R.
Information only; nothing is chosen. Main window = TEST 2025-07-01 .. 2026-11-05 (the only one with the full REF)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .book_triad import END
from .cand_lab import load
import sys

from .sub_agree_checks import ref_book
from .sub_step1 import REPORTS
from .trend_filter import OURS, TRI, trades
from .unified_scorecard import reference

WINS = {"TEST 2025-07..2026-11": ("2025-07-01", "2026-11-05"), "2025-01..2026-11": ("2025-01-01", "2026-11-05"),
        "2024-01..2026-11": ("2024-01-01", "2026-11-05"), "DEV 2021-07..2025-06": ("2021-07-01", "2025-06-30"),
        "2019-2023": ("2019-01-01", "2023-12-31")}


def eq_w(D: pd.DataFrame, start: dict, names: list[str], first: str) -> pd.DataFrame:
    """new_engine_screen.equal_risk, returning the weights."""
    days = D.index; W = pd.DataFrame(1.0, index=days, columns=names)
    for M in pd.period_range(first, days[-1].to_period("M"), freq="M"):
        a, z = M.start_time - pd.DateOffset(months=12), M.start_time; sd = {}
        for n in names:
            h = (days >= max(a, start[n])) & (days < z); sd[n] = D.loc[h, n].std() if h.sum() >= 120 else np.nan
        if not any(np.isnan(x) or x == 0 for x in sd.values()):
            inv = {n: 1 / sd[n] for n in names}; s = sum(inv.values())
            W.loc[(days >= M.start_time) & (days <= M.end_time), names] = [len(names) * inv[n] / s for n in names]
    return W


def eff_weights(T: dict, ref: pd.Series) -> pd.DataFrame:
    """Per engine and day: the weight one unit of its R has in reference()."""
    days = pd.bdate_range("2018-01-01", END)
    start = {"MODEL": pd.Timestamp("2018-01-01"), "$50": pd.Timestamp("2018-01-01"), "LEVELS": pd.Timestamp("2019-01-01"),
             "COMP": pd.Timestamp("2016-01-01"), "ZONES": T["ZONES"]["t"].min()}
    D = pd.DataFrame({n: d.groupby("t")["r"].sum().reindex(days, fill_value=0.0) for n, d in T.items()})
    w5 = eq_w(D, start, OURS, "2024-01"); b5 = (w5 * D[OURS]).sum(1)
    tri = (D[list(TRI)] * pd.Series(TRI)).sum(1); tri[tri.index < "2025-01-01"] = 0.0
    wB = eq_w(pd.DataFrame({"BOOK5": b5, "TRIAD": tri}), {"BOOK5": pd.Timestamp("2024-01-01"), "TRIAD": pd.Timestamp("2025-01-01")},
              ["BOOK5", "TRIAD"], "2024-01")
    A4 = ["MODEL", "$50", "LEVELS", "COMP"]; wa = eq_w(D, start, A4, "2019-01"); oA = (wa * D[A4]).sum(1)
    wA = eq_w(pd.DataFrame({"OURS": oA, "TRIAD": D["T_LEVELS"] + 0.5 * D["T_TREND"]}),
              {"OURS": pd.Timestamp("2019-01-01"), "TRIAD": pd.Timestamp("2019-01-01")}, ["OURS", "TRIAD"], "2019-01")
    E = pd.DataFrame(0.0, index=days, columns=list(T))
    a = days < "2024-01-01"
    for n in A4:
        E.loc[a, n] = (wA["OURS"] * wa[n])[a]
    E.loc[a, "T_LEVELS"] = wA["TRIAD"][a]; E.loc[a, "T_TREND"] = 0.5 * wA["TRIAD"][a]
    bb = ~a; tri_on = days >= "2025-01-01"
    for n in OURS:
        E.loc[bb, n] = (wB["BOOK5"] * w5[n])[bb]
    for n, k in TRI.items():
        E.loc[bb & tri_on, n] = (wB["TRIAD"] * k)[bb & tri_on]
    chk = (E * D).sum(1)
    assert np.allclose(chk.reindex(ref.index).to_numpy(), ref.to_numpy(), atol=1e-9), "weights do not reproduce reference()"
    return E


def dd_info(x: pd.Series):
    eq = x.cumsum(); d = eq - eq.cummax(); end = d.idxmin(); start = eq[:end].idxmax()
    rec = eq[end:][eq[end:] >= eq[start]]
    under = (d < 0); runs = under.groupby((~under).cumsum()).sum()
    return d.min(), start, end, (rec.index[0] if len(rec) else None), int(runs.max()), 100 * under.mean()


def book_card(x: pd.Series) -> dict:
    vol = x.std() * np.sqrt(252); m, s, e, rec, longest, uw = dd_info(x); mo = x.groupby(x.index.to_period("M")).sum()
    top = x.nlargest(10); act = x[x != 0]
    return {"Sharpe": x.mean() / x.std() * np.sqrt(252), "Sharpe w/o best 10 days": x.drop(top.index).mean() / x.std() * np.sqrt(252),
            "total book R": x.sum(), "mean per day": x.mean(), "annual vol": vol, "maxDD (book R)": m, "maxDD / annual vol": m / vol,
            "maxDD from": str(s.date()), "maxDD to": str(e.date()), "recovered on": str(rec.date()) if rec is not None else "not yet",
            "total / maxDD": x.sum() / -m, "longest under water (days)": longest, "days under water %": uw,
            "best 10 days % of total": 100 * top.sum() / x.sum(), "best 20 days %": 100 * x.nlargest(20).sum() / x.sum(),
            "best day": x.max(), "worst day": x.min(), "worst 10 days % of total": 100 * x.nsmallest(10).sum() / x.sum(),
            "winning days %": 100 * (act > 0).mean(), "avg winning day": act[act > 0].mean(), "avg losing day": act[act < 0].mean(),
            "winning months": f"{int((mo > 0).sum())}/{len(mo)}", "best month": mo.max(), "worst month": mo.min(),
            "worst month / annual vol": mo.min() / vol, "skew": x.skew()}


def trade_card(R: pd.DataFrame, days) -> dict:
    n = R.groupby("t").size().reindex(days, fill_value=0); w = R["r"] > 0
    return {"trades": len(R), "trades/day mean": n.mean(), "trades/day median": n.median(), "trades/day p90": n.quantile(0.9),
            "trades/day max": n.max(), "days with 0 trades %": 100 * (n == 0).mean(),
            "R/trade (1R each)": R["r"].mean(), "total R (1R each)": R["r"].sum(), "win rate %": 100 * w.mean(),
            "avg win (R)": R.loc[w, "r"].mean(), "avg loss (R)": R.loc[~w, "r"].mean(),
            "profit factor": R.loc[w, "r"].sum() / -R.loc[~w, "r"].sum(), "book R/trade (weighted)": R["br"].mean(),
            "buys %": 100 * (R["side"] == 1).mean(), "R/trade buys": R.loc[R["side"] == 1, "r"].mean(),
            "R/trade sells": R.loc[R["side"] == -1, "r"].mean(), "against H4 trend %": 100 * R["against"].mean()}


def main() -> None:
    b = load(); T = trades(b); SUN = len(sys.argv) > 1 and sys.argv[1] == "sunday"; tag = "_sun" if SUN else ""
    if SUN:                                                      # weekend-dated TRIAD trades -> next Monday (reference() drops them)
        for n, d in T.items():
            wk = d["t"].dt.dayofweek; moved = int((wk >= 5).sum())
            d["t"] = d["t"] + pd.to_timedelta(np.where(wk >= 5, 7 - wk, 0), unit="D"); print(n, "moved to Monday:", moved)
        ref = ref_book(T)
    else:
        ref = reference(b)
    E = eff_weights(T, ref)
    R = pd.concat([d.assign(src=n) for n, d in T.items()], ignore_index=True)
    R["w"] = E.stack().reindex(pd.MultiIndex.from_arrays([R["t"], R["src"]])).to_numpy()
    R = R[R["w"].notna() & (R["w"] > 0)].reset_index(drop=True); R["br"] = R["r"] * R["w"]     # trades the book really holds
    pd.set_option("display.width", 250); pd.set_option("display.max_rows", 200)
    BK, TR = {}, {}
    for wn, (a, z) in WINS.items():
        x = ref[a:z]; days = x.index; g = R[(R["t"] >= a) & (R["t"] <= z)]
        BK[wn] = book_card(x); TR[wn] = trade_card(g, days)
    BK = pd.DataFrame(BK); TR = pd.DataFrame(TR)
    print("=== BOOK LEVEL ==="); print(BK.to_string()); print("\n=== TRADE LEVEL ==="); print(TR.to_string())
    a, z = WINS["TEST 2025-07..2026-11"]; x = ref[a:z]; g = R[(R["t"] >= a) & (R["t"] <= z)]; days = x.index
    eng = g.groupby("src").agg(trades=("r", "size"), per_day=("r", lambda s: len(s) / len(days)), R_trade=("r", "mean"),
                               total_R_1R=("r", "sum"), win=("r", lambda s: 100 * (s > 0).mean()), avg_weight=("w", "mean"),
                               book_R=("br", "sum"), buys=("side", lambda s: 100 * (s == 1).mean()))
    eng["share_of_book_%"] = 100 * eng["book_R"] / g["br"].sum()
    eng["engine_sharpe"] = [(lambda d: d.mean() / d.std() * np.sqrt(252))(g[g["src"] == n].groupby("t")["r"].sum().reindex(days, fill_value=0.0)) for n in eng.index]
    print("\n=== TEST by engine ==="); print(eng.sort_values("book_R", ascending=False).round(3).to_string())
    Wm = E[a:z].groupby(E[a:z].index.to_period("M")).first()[list(T)]
    print("\n=== monthly weights (TEST) ==="); print(Wm.round(2).to_string())
    mo = pd.DataFrame({"book R": x.groupby(x.index.to_period("M")).sum(), "trades": g.groupby(g["t"].dt.to_period("M")).size(),
                       "R/trade 1R": g.groupby(g["t"].dt.to_period("M"))["r"].mean(),
                       "Sharpe": x.groupby(x.index.to_period("M")).apply(lambda s: s.mean() / s.std() * np.sqrt(252))})
    print("\n=== monthly (TEST) ==="); print(mo.round(3).to_string())
    q = x.groupby(x.index.to_period("Q")).apply(lambda s: s.mean() / s.std() * np.sqrt(252))
    print("\n=== quarterly Sharpe (TEST) ==="); print(q.round(2).to_string())
    top = x.nlargest(10); bot = x.nsmallest(10)
    print("\n=== best 10 days (TEST) ==="); print(pd.DataFrame({"book R": top, "% of total": 100 * top / x.sum(),
                                                             "trades": g.groupby("t").size().reindex(top.index)}).round(2).to_string())
    print("\n=== worst 10 days (TEST) ==="); print(pd.DataFrame({"book R": bot, "trades": g.groupby("t").size().reindex(bot.index)}).round(2).to_string())
    h = pd.Series(b.index[np.minimum(g["pos"].to_numpy(), len(b) - 1)].hour, index=g.index)
    ses = pd.cut(h, [-1, 6, 12, 16, 20, 24], labels=["Asia 0-7", "London 7-13", "NY open 13-17", "NY late 17-21", "21-24"])
    print("\n=== by session UTC (TEST) ==="); print(g.groupby(ses, observed=True).agg(trades=("r", "size"), R_1R=("r", "mean"), book_R=("br", "sum")).round(3).to_string())
    y = ref["2019-01-01":END]; ys = y.groupby(y.index.year).apply(lambda s: pd.Series(book_card(s))).unstack()
    print("\n=== by year (book; composition differs before 2025) ==="); print(ys[["Sharpe", "total book R", "maxDD (book R)", "best 10 days % of total", "winning days %", "winning months"]].to_string())
    BK.to_csv(REPORTS / f"ref_detail_book{tag}.csv"); TR.to_csv(REPORTS / f"ref_detail_trades{tag}.csv"); eng.to_csv(REPORTS / f"ref_detail_engines_test{tag}.csv")
    mo.to_csv(REPORTS / f"ref_detail_monthly_test{tag}.csv"); ys.to_csv(REPORTS / f"ref_detail_years{tag}.csv")


if __name__ == "__main__":
    main()
