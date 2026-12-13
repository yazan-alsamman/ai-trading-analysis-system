"""SUBENGINE_PLAN steps 4-5 on DEV only: entry gate per engine (incl. random-inside luck check, 20 seeds), equal-risk book
of the engines that pass, and the risk share s next to the reference (AMEND6 rule, chosen on DEV)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import REPORTS
from .cand_lab import load
from .sub_step1 import PLAN, SUB
from .sub_step2 import FOLDS, fold_sharpes
from .sub_step3 import AMEND1, candidates, select

AMEND2 = PLAN.parent / "SUBENGINE_PLAN_AMEND2.md"
CMP = ("2021-07-01", "2025-06-30")
from .unified_amend6 import combine
from .unified_book_build import eq_risk
from .unified_scorecard import reference

DEV = ("2021-01-01", "2025-06-30")
DAYS = pd.bdate_range(*DEV)
SEEDS = range(20)


def daily(d: pd.DataFrame, col: str) -> pd.Series:
    return d.groupby("t")[col].sum().reindex(DAYS, fill_value=0.0)


def sharpe(x: pd.Series) -> float:
    return x.mean() / x.std() * np.sqrt(252) if x.std() > 0 else np.nan


def random_inside(Ce: pd.DataFrame, real: pd.DataFrame, col: str, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    n = real.groupby(real["t"].dt.to_period("M")).size()
    pool = Ce.dropna(subset=[col]).sample(frac=1.0, random_state=int(rng.integers(1 << 31))).drop_duplicates("cid")
    pm = pool["t"].dt.to_period("M"); out = []
    for M, k in n.items():
        g = pool[pm == M]
        out.append(g.sample(n=min(k, len(g)), random_state=int(rng.integers(1 << 31))))
    return pd.concat(out) if out else pool.iloc[:0]


def combine2(ref: pd.Series, bk: pd.Series, s: float) -> pd.Series:
    """AMEND6 rule with NaN-aware windows (AMEND2): each side divided by its trailing 12-month daily std (>= 120 present days)."""
    days = ref.index; per = days.to_period("M"); out = pd.Series(np.nan, index=days)
    for M in pd.period_range("2019-01", days[-1].to_period("M"), freq="M"):
        cur = per == M; h = (days >= M.start_time - pd.DateOffset(months=12)) & (days < M.start_time)
        a, z = ref[h].dropna(), bk[h].dropna()
        if len(a) >= 120 and len(z) >= 120 and a.std() > 0 and z.std() > 0:
            out[cur] = (1 - s) * ref[cur] / a.std() + s * bk[cur].fillna(0.0) / z.std()
    return out


def main() -> None:
    sha = verify(PLAN); sa = verify(AMEND1); verify(AMEND2)
    b = load(); C = candidates(b); C["t"] = pd.to_datetime(C["t"])
    P = pd.read_parquet(SUB / "step3_scores.parquet")
    CH = pd.read_csv(SUB / "step3_choice.csv")
    rows, books = [], {}
    for _, r in CH.iterrows():
        e, opt, col = r["engine"], r["option"], r["combo"]
        Ce = C[C["engine"] == e]
        if opt == "no_model":
            d = Ce.sort_values("pos", kind="stable").drop_duplicates("cid").dropna(subset=[col])
        else:
            d = select(C, P[(P["engine"] == e) & (P["combo"] == col)], col, float(opt[1:])).dropna(subset=[col])
            d["t"] = pd.to_datetime(d["t"])
        d = d[(d["t"] >= DEV[0]) & (d["t"] <= DEV[1])]
        x = daily(d, col); fs = fold_sharpes(d, col)
        if opt == "no_model":
            luck_ok, beats = True, "auto"
        else:
            rs = [fold_sharpes(random_inside(Ce[(Ce["t"] >= DEV[0]) & (Ce["t"] <= DEV[1])], d, col, s), col) for s in SEEDS]
            med = {f: np.nanmedian([z[f] for z in rs]) for f in FOLDS}
            k = sum(fs[f] > med[f] for f in FOLDS if np.isfinite(fs[f])); luck_ok, beats = k >= 3, f"{k}/5"
        pos = sum(v > 0 for v in fs.values() if np.isfinite(v))
        ok = (sharpe(x) > 0) and pos >= 3 and len(d) >= 200 and luck_ok
        rows.append({"engine": e, "option": opt, "combo": col, "DEV_sharpe": sharpe(x), "pos_folds": pos, "DEV_trades": len(d),
                     "per_day": round(len(d) / len(DAYS), 2), "R_per_trade": d[col].mean(), "beats_random_folds": beats, "PASS": ok})
        if ok:
            books[e] = x
    G = pd.DataFrame(rows).sort_values("DEV_sharpe", ascending=False)
    pd.set_option("display.width", 240)
    print(G.round(3).to_string(index=False))
    D = pd.DataFrame(books)
    print("engines in the book:", list(D.columns))
    print("max |corr| between book engines:", round(float((D.corr().abs() - np.eye(D.shape[1])).max().max()), 3))
    book = eq_risk(D, {c: pd.Timestamp(DEV[0]) for c in D.columns})
    D.to_parquet(SUB / "step4_engine_daily.parquet")
    ref_full = reference(b)
    book_full = book.reindex(ref_full.index)                     # NaN before 2021-01 (AMEND2)
    cmp_days = pd.bdate_range(*CMP)
    out = {"REFERENCE": ref_full, "SUB-ENGINE BOOK": book_full}
    sh = {}
    for s in (0.1, 0.2, 0.3, 0.5):
        out[f"REF + book s={s}"] = combine2(ref_full, book_full, s)
    out = {k: v.reindex(cmp_days).fillna(0.0) for k, v in out.items()}
    for s in (0.1, 0.2, 0.3, 0.5):
        sh[s] = sharpe(out[f"REF + book s={s}"])
    best = max(sh.values()); s_ch = min(s for s, v in sh.items() if v >= best - 0.05)
    print("corr(book, REF) 2021-07..2025-06:", round(out["SUB-ENGINE BOOK"].corr(out["REFERENCE"]), 3), "| chosen s:", s_ch)
    tab = []
    for name, x in out.items():
        yr = {str(y): sharpe(x[x.index.year == y]) for y in range(2021, 2026)}
        mo = x.groupby(x.index.to_period("M")).sum(); eq = x.cumsum()
        tab.append({"book": name, "sharpe_2021H2_2025H1": sharpe(x), **yr, "win_months%": 100 * (mo > 0).mean(),
                    "maxDD/vol": (eq - eq.cummax()).min() / (x.std() * np.sqrt(252)),
                    "top10_days%": 100 * x.nlargest(10).sum() / x.sum() if x.sum() > 0 else np.nan})
    Tb = pd.DataFrame(tab); print(Tb.round(3).to_string(index=False))
    G.to_csv(REPORTS / "sub_step4_gate.csv", index=False); Tb.to_csv(REPORTS / "sub_step5_book_dev.csv", index=False)
    pd.Series({"s": s_ch, "engines": ",".join(D.columns)}).to_csv(SUB / "step5_choice.csv")
    log_run("SUB_STEP45", "finished", plan=sha[:12], amend1=sa[:12], engines=int(D.shape[1]), s=s_ch)


if __name__ == "__main__":
    main()
