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
V2B_DROP = {"T_SWARM:TIMEGRID", "MODEL:rsi_dip_trend", "LEVELS:break_ASIA", "T_SWARM:DAYEXT", "T_TREND:all"}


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
    D = pd.DataFrame({e: daily(d, c) for e, (d, c) in sel.items()}); D.to_parquet(SUB / "test_engine_daily.parquet")
    ref = reference(b)
    variants = {"v2": (engines, s)}
    if V2:                                                   # SUBENGINE_PLAN_V2_AMEND2: v2b, s chosen on DEV only
        verify(PLAN.parent / "SUBENGINE_PLAN_V2_AMEND2.md")
        eb = [e for e in engines if e not in V2B_DROP]
        bk = eq_risk(D[eb], {c: pd.Timestamp("2021-01-01") for c in eb})
        cmp_days = pd.bdate_range("2021-07-01", "2025-06-30")
        shs = {sv: sharpe(combine2(ref, bk.reindex(ref.index), sv).reindex(cmp_days).fillna(0.0)) for sv in (0.1, 0.2, 0.3, 0.5)}
        s_b = min(sv for sv, v in shs.items() if v >= max(shs.values()) - 0.05)
        print("v2b engines", len(eb), "| s chosen on DEV (2021-07..2025-06):", s_b, {k: round(v, 3) for k, v in shs.items()}, flush=True)
        variants["v2b"] = (eb, s_b)
    pd.set_option("display.width", 240)
    print(G.round(3).to_string(index=False))
    tabs = []
    for vname, (eng, sv) in variants.items():
        book = eq_risk(D[eng], {c: pd.Timestamp("2021-01-01") for c in eng})
        comb = combine2(ref, book.reindex(ref.index), sv)
        luck_b, luck_c = [], []
        for sd in SEEDS:
            Dr = {e: (daily(random_inside(pools[e], sel[e][0], sel[e][1], sd + 100 * engines.index(e)), sel[e][1]) if e in pools else D[e])
                  for e in eng}
            br = eq_risk(pd.DataFrame(Dr), {c: pd.Timestamp("2021-01-01") for c in eng})
            luck_b.append(stats(br)["TEST_sharpe"]); luck_c.append(stats(combine2(ref, br.reindex(ref.index), sv))["TEST_sharpe"])
        tot = sum(len(sel[e][0][sel[e][0]["t"] >= TEST[0]]) for e in eng)
        rr = pd.concat([sel[e][0].loc[sel[e][0]["t"] >= TEST[0], sel[e][1]] for e in eng])
        B = pd.DataFrame([{"book": "REFERENCE", **stats(ref)},
                          {"book": f"{vname} BOOK ({len(eng)})", **stats(book), "trades": tot, "per_day": round(tot / len(pd.bdate_range(*TEST)), 1),
                           "R_per_trade": rr.mean()},
                          {"book": f"REF + {vname} s={sv}", **stats(comb)},
                          {"book": "luck median: random book", "TEST_sharpe": np.median(luck_b)},
                          {"book": "luck median: REF + random book", "TEST_sharpe": np.median(luck_c)}])
        print("\n==", vname); print(B.round(3).to_string(index=False))
        bt = stats(book)["TEST_sharpe"]; ct = stats(comb)["TEST_sharpe"]
        print(f"book beats {sum(bt > v for v in luck_b)}/20 random books; REF+book beats {sum(ct > v for v in luck_c)}/20")
        x = book[book.index >= TEST[0]]; r = ref.reindex(x.index)
        print("corr(book, REF) TEST:", round(x.corr(r), 3))
        for h, (a_, z_) in {"2025-07..2025-12": ("2025-07-01", "2025-12-31"), "2026-01..2026-11": ("2026-01-01", TEST[1])}.items():
            print(h, "book", round(sharpe(book[a_:z_]), 3), "| REF", round(sharpe(ref[a_:z_]), 3), "| REF+book", round(sharpe(comb[a_:z_]), 3))
        tabs.append(B.assign(variant=vname))
    G.to_csv(REPORTS / "sub_test_engines.csv", index=False); pd.concat(tabs).to_csv(REPORTS / "sub_test_book.csv", index=False)
    log_run("SUB_TEST", "finished", plan=sha[:12], variants=",".join(variants))

if __name__ == "__main__":
    main()
