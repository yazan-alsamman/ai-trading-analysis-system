"""SUBENGINE_PLAN TEST (2025-07-01 .. 2026-11-05), run once with everything fixed from DEV:
the 18 engines that passed the gate, their combo / option, monthly retrains in TEST, equal-risk book, REF + book at s (step 5),
luck check: model engines replaced by random-inside picks (same monthly counts), 20 seeds."""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from .cand_lab import load
from .sub_step1 import PLAN, REPORTS, SUB, V2
from .sub_step3 import AMEND1, candidates, fit_predict
from .sub_step45 import AMEND2, combine2, random_inside, sharpe
from .unified_book_build import eq_risk
from .unified_scorecard import reference
from .unified_stage0 import DEST

TEST = ("2025-07-01", "2026-11-05")
ALL = pd.bdate_range("2021-01-01", TEST[1])
SEEDS = range(20)


def select(d: pd.DataFrame, col: str, q: float, months) -> pd.DataFrame:
    d = d.copy(); d["M"] = d["t"].dt.to_period("M"); sel = []
    for M in months:
        h = d[(d["M"] >= M - 12) & (d["M"] < M)]["score"]
        if len(h) < 50:
            continue
        cur = d[d["M"] == M]
        sel.append(cur[cur["score"] >= h.quantile(1 - q)].sort_values("score", ascending=False).drop_duplicates("cid"))
    return pd.concat(sel) if sel else d.iloc[:0]


def daily(d: pd.DataFrame, col: str) -> pd.Series:
    return d.groupby("t")[col].sum().reindex(ALL, fill_value=0.0)


def stats(x: pd.Series, n_trades=None, r=None) -> dict:
    x = x[(x.index >= TEST[0]) & (x.index <= TEST[1])]
    mo = x.groupby(x.index.to_period("M")).sum(); eq = x.cumsum(); vol = x.std() * np.sqrt(252)
    out = {"TEST_sharpe": sharpe(x), "win_days%": 100 * (x[x != 0] > 0).mean(), "win_months%": 100 * (mo > 0).mean(),
           "maxDD/vol": (eq - eq.cummax()).min() / vol if vol else np.nan,
           "top10_days%": 100 * x.nlargest(10).sum() / x.sum() if x.sum() > 0 else np.nan}
    if n_trades is not None:
        out |= {"trades": n_trades, "per_day": round(n_trades / len(x), 2), "R_per_trade": r}
    return out


def main() -> None:
    sha = verify(PLAN); (V2 or verify(AMEND1)); verify(AMEND2)
    log_run("SUB_TEST", "started", plan=sha[:12])
    b = load(); C = candidates(b); C["t"] = pd.to_datetime(C["t"])
    F = pd.read_parquet(DEST / "features.parquet")
    force_t = b.index[np.minimum(C["force"].to_numpy(), len(b) - 1)]
    P = pd.read_parquet(SUB / "step3_scores.parquet")
    CH = pd.read_csv(SUB / "step3_choice.csv").set_index("engine")
    s5 = pd.read_csv(SUB / "step5_choice.csv", index_col=0).iloc[:, 0]
    engines = s5["engines"].split(","); s = float(s5["s"])
    cuts = pd.date_range("2025-07-01", "2026-11-01", freq="MS")
    months_all = pd.period_range("2021-01", "2026-11", freq="M")
    sel, pools, rows = {}, {}, []
    for e in engines:
        opt, col = CH.loc[e, "option"], CH.loc[e, "combo"]
        m = (C["engine"] == e).to_numpy(); Ce = C[m].copy()
        if opt == "no_model":
            d = Ce.sort_values("pos", kind="stable").drop_duplicates("cid").dropna(subset=[col])
        else:
            t0 = time.time()
            X = F.iloc[Ce["tid"].to_numpy()].reset_index(drop=True)
            w = 1.0 / Ce["cid"].map(Ce["cid"].value_counts()).to_numpy(); y = Ce[col].to_numpy()
            tt = Ce["t"]; ft = force_t[m]
            sc = pd.Series(np.nan, index=Ce.index)
            old = P[(P["engine"] == e) & (P["combo"] == col)]
            sc.loc[old["row"].to_numpy()] = old["score"].to_numpy()          # DEV quarterly scores (history + DEV)
            for Cu in cuts:
                tr = (tt < Cu).to_numpy() & (ft < Cu.tz_localize("UTC")) & np.isfinite(y)
                te = ((tt >= Cu) & (tt < Cu + pd.DateOffset(months=1))).to_numpy()
                if te.sum() == 0 or tr.sum() < 500:
                    continue
                sc.iloc[np.flatnonzero(te)] = fit_predict(X[tr], y[tr], w[tr], X[te])
            Ce["score"] = sc.to_numpy()
            d = select(Ce.dropna(subset=["score"]), col, float(opt[1:]), months_all).dropna(subset=[col])
            pools[e] = Ce
            print(e, "monthly retrains done", f"{time.time() - t0:.0f}s", flush=True)
        d = d[(d["t"] >= "2021-01-01") & (d["t"] <= TEST[1])]
        sel[e] = (d, col)
        dt = d[d["t"] >= TEST[0]]
        rows.append({"engine": e, "option": opt, "combo": col, **stats(daily(d, col), len(dt), dt[col].mean())})
    G = pd.DataFrame(rows).sort_values("TEST_sharpe", ascending=False)
    D = pd.DataFrame({e: daily(d, c) for e, (d, c) in sel.items()})
    book = eq_risk(D, {c: pd.Timestamp("2021-01-01") for c in D.columns})
    ref = reference(b)
    comb = combine2(ref, book.reindex(ref.index), s)
    # luck: model engines replaced by random-inside picks with the same monthly counts
    luck_b, luck_c = [], []
    for sd in SEEDS:
        Dr = {}
        for e, (d, c) in sel.items():
            Dr[e] = daily(random_inside(pools[e], d, c, sd + 100 * engines.index(e)), c) if e in pools else daily(d, c)
        br = eq_risk(pd.DataFrame(Dr), {c: pd.Timestamp("2021-01-01") for c in D.columns})
        luck_b.append(stats(br)["TEST_sharpe"]); luck_c.append(stats(combine2(ref, br.reindex(ref.index), s))["TEST_sharpe"])
    pd.set_option("display.width", 240)
    print(G.round(3).to_string(index=False))
    tot = sum(len(d[d["t"] >= TEST[0]]) for d, _ in sel.values())
    B = pd.DataFrame([{"book": "REFERENCE", **stats(ref)},
                      {"book": "SUB-ENGINE BOOK", **stats(book), "trades": tot},
                      {"book": f"REF + book s={s}", **stats(comb)},
                      {"book": "luck median: book random-inside", "TEST_sharpe": np.median(luck_b)},
                      {"book": "luck median: REF + random book", "TEST_sharpe": np.median(luck_c)}])
    print(B.round(3).to_string(index=False))
    bt = stats(book)["TEST_sharpe"]; ct = stats(comb)["TEST_sharpe"]
    print(f"book beats {sum(bt > v for v in luck_b)}/20 random books; REF+book beats {sum(ct > v for v in luck_c)}/20")
    x = book[(book.index >= TEST[0])]; r = ref[(ref.index >= TEST[0]) & (ref.index <= TEST[1])]
    print("corr(book, REF) TEST:", round(x.corr(r.reindex(x.index)), 3))
    for h, (a, z) in {"2025-07..2025-12": ("2025-07-01", "2025-12-31"), "2026-01..2026-11": ("2026-01-01", TEST[1])}.items():
        print(h, "book", round(sharpe(book[a:z]), 3), "| REF", round(sharpe(ref[a:z]), 3), "| REF+book", round(sharpe(comb[a:z]), 3))
    G.to_csv(REPORTS / "sub_test_engines.csv", index=False); B.to_csv(REPORTS / "sub_test_book.csv", index=False)
    log_run("SUB_TEST", "finished", plan=sha[:12], book_sharpe=round(float(bt), 3), comb_sharpe=round(float(ct), 3))


if __name__ == "__main__":
    main()
