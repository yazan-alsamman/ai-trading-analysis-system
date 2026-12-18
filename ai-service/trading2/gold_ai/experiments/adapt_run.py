"""ADAPT_PLAN walk-forward: every quarter from 2021-07, each of the 47 engines re-picks its option (no_model / q x combo)
by trailing-12-month daily Sharpe and is on if that Sharpe > 0 with >= 30 trades; monthly equal-risk book over engines on."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from .cand_lab import load
from .sub_step1 import REPORTS, SUB, V2
from .sub_step3 import QS, QS_BIG_V2, candidates, options
from .sub_step45 import sharpe
from .sub_test import TEST, V2B_DROP, select
from .unified_book_build import eq_risk

PLAN = "gold_ai/plans/ADAPT_PLAN.md"
DAYS = pd.bdate_range("2020-01-01", TEST[1])
WINS = {"2021-07..2025-06": ("2021-07-01", "2025-06-30"), "TEST 2025-07..2026-11": TEST, "ALL 2021-07..2026-11": ("2021-07-01", TEST[1])}


def card(x: pd.Series, n: pd.Series, a, z) -> dict:
    x = x[a:z]; top = x.nlargest(10); mo = x.groupby(x.index.to_period("M")).sum(); eq = x.cumsum(); vol = x.std() * np.sqrt(252)
    return {"sharpe": sharpe(x), "sharpe_ex_top10": x.drop(top.index).mean() / x.std() * np.sqrt(252), "top10%": 100 * top.sum() / x.sum(),
            "win_months%": 100 * (mo > 0).mean(), "maxDD/vol": (eq - eq.cummax()).min() / vol, "trades/day": n[a:z].mean()}


def main() -> None:
    sha = verify(PLAN); log_run("ADAPT_RUN", "started", plan=sha[:12])
    b = load(); C = candidates(b); C["t"] = pd.to_datetime(C["t"])
    P = pd.concat([pd.read_parquet(SUB / "step3_scores.parquet")[["row", "engine", "combo", "score"]],
                   pd.read_parquet(SUB / "adapt_test_scores.parquet")[["row", "engine", "combo", "score"]]], ignore_index=True)
    months = pd.period_range("2020-01", "2026-11", freq="M"); opts = options()
    R, N = {}, {}                                                     # (engine, option) -> daily R / daily trade count
    for e, combos in sorted(opts.items()):
        Ce = C[C["engine"] == e]
        raw = Ce.sort_values("pos", kind="stable").drop_duplicates("cid").dropna(subset=[combos[0]])
        cand = [("no_model", combos[0], raw)]
        for q in (QS_BIG_V2 if (V2 and len(combos) > 1) else QS):
            for c in combos:
                Pe = P[(P["engine"] == e) & (P["combo"] == c)].drop_duplicates("row", keep="last")
                d = Ce.loc[Ce.index.intersection(Pe["row"])].copy(); d["score"] = Pe.set_index("row").loc[d.index, "score"].to_numpy()
                cand.append((f"q{q:g}|{c}", c, select(d.dropna(subset=["score"]), c, q, months).dropna(subset=[c])))
        for rank, (name, c, d) in enumerate(cand):
            R[(e, rank, name)] = d.groupby("t")[c].sum().reindex(DAYS, fill_value=0.0)
            N[(e, rank, name)] = d.groupby("t").size().reindex(DAYS, fill_value=0)
        print(e, len(cand), "options", flush=True)
    keys = list(R); RD = pd.DataFrame(R); ND = pd.DataFrame(N); RD.columns = ND.columns = pd.MultiIndex.from_tuples(keys)
    quarters = pd.date_range("2021-07-01", "2026-10-01", freq="QS"); live = pd.DataFrame(0.0, index=DAYS, columns=sorted(opts))
    hyp = live.copy(); cnt = live.copy(); on = pd.DataFrame(False, index=DAYS, columns=sorted(opts)); log = []
    for Q in quarters:
        a, z = Q - pd.DateOffset(months=12), Q; nxt = Q + pd.DateOffset(months=3); cur = (DAYS >= Q) & (DAYS < nxt)
        for e in sorted(opts):
            cols = [k for k in keys if k[0] == e]
            sh = {k: sharpe(RD.loc[(DAYS >= a) & (DAYS < z), k]) for k in cols}
            sh = {k: (v if np.isfinite(v) else -np.inf) for k, v in sh.items()}
            best = max(sh.values()); k = sorted([k for k, v in sh.items() if v >= best - 0.05], key=lambda k: k[1])[0]
            ntr = int(ND.loc[(DAYS >= a) & (DAYS < z), k].sum()); is_on = best > 0 and ntr >= 30
            hyp.loc[cur, e] = RD.loc[cur, k].to_numpy()
            if is_on:
                live.loc[cur, e] = RD.loc[cur, k].to_numpy(); cnt.loc[cur, e] = ND.loc[cur, k].to_numpy(); on.loc[cur, e] = True
            log.append({"quarter": str(Q.date()), "engine": e, "option": k[2], "trail_sharpe": best, "trail_trades": ntr, "on": is_on})
    # monthly equal risk over engines that are on, vol from the chosen option's hypothetical series (history: RD of that option)
    book = pd.Series(0.0, index=DAYS); per = DAYS.to_period("M")
    L = pd.DataFrame(log)
    for M in pd.period_range("2021-07", "2026-11", freq="M"):
        cur = per == M; qs = str(pd.Timestamp(M.start_time).to_period("Q").start_time.date())
        ch = L[(L["quarter"] == qs) & L["on"]]
        if ch.empty:
            continue
        w = {}
        for _, r in ch.iterrows():
            k = next(k for k in keys if k[0] == r["engine"] and k[2] == r["option"])
            h = RD.loc[(DAYS >= M.start_time - pd.DateOffset(months=12)) & (DAYS < M.start_time), k]
            sd = h.std(ddof=1)
            if len(h) >= 120 and sd > 0:
                w[r["engine"]] = 1 / sd
        if w:
            s = sum(w.values()); book[cur] = sum(len(w) * v / s * live.loc[cur, e] for e, v in w.items())
    ntr = cnt.sum(1)
    # fixed v2b book as run in TEST
    eng = [e for e in pd.read_csv(SUB / "step5_choice.csv", index_col=0).iloc[:, 0]["engines"].split(",") if e not in V2B_DROP]
    D = pd.read_parquet(SUB / "test_engine_daily.parquet")[eng]; fixed = eq_risk(D, {c: pd.Timestamp("2021-01-01") for c in D})
    fx_n = pd.Series(np.nan, index=fixed.index)
    rows = []
    for w_, (a, z) in WINS.items():
        rows.append({"book": "v2b FIXED (26)", "period": w_, **card(fixed, fx_n, a, z)})
        rows.append({"book": "ADAPTIVE (47, quarterly)", "period": w_, **card(book, ntr, a, z)})
    O = pd.DataFrame(rows); pd.set_option("display.width", 240); print(O.round(3).to_string(index=False))
    act = L.groupby("quarter")["on"].sum(); print("\nengines on per quarter: mean", round(act.mean(), 1), "min", act.min(), "max", act.max())
    print(act.to_string())
    cg = L.sort_values(["engine", "quarter"]).groupby("engine")["option"].apply(lambda s: int((s != s.shift()).sum() - 1))
    print("\noption changes per engine (median):", cg.median(), "| engines never on:", list(L.groupby("engine")["on"].sum().loc[lambda s: s == 0].index))
    for y in range(2021, 2027):
        x = book[str(y)]; x = x[x.index >= "2021-07-01"]; print(y, "adaptive Sharpe", round(sharpe(x), 2))
    O.to_csv(REPORTS / "adapt_compare.csv", index=False); L.to_csv(REPORTS / "adapt_choices.csv", index=False)
    log_run("ADAPT_RUN", "finished", plan=sha[:12])


if __name__ == "__main__":
    main()
