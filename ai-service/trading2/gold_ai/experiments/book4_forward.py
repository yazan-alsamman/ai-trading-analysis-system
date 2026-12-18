"""LOCKED four-engine portfolio BOOK4 v1 (owner decision 2026-12-12). Spec: gold_ai/plans/BOOK4_LOCKED.md.

Refuses to run if the spec or any fingerprinted code/data file changed (gold_ai/plans/BOOK4_LOCK.json).
Then: builds the four engines' daily R, the monthly equal-risk weights, the weighted book, the health flags,
checks the reference result, and prints the weights for the next month.

Run:            python -m gold_ai.experiments.book4_forward
Make the lock:  python -m gold_ai.experiments.book4_forward --make-lock   (once; never rewritten)
"""
from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

from ..registry import freeze, log_run, sha256_file, verify
from ..settings import PKG, REPORTS, ROOT
from . import book4
from .cand_lab import load

SPEC = PKG / "plans" / "BOOK4_LOCKED.md"
LOCK = PKG / "plans" / "BOOK4_LOCK.json"
ENG = ["MODEL", "$50", "ZONES", "LEVELS"]
E = "gold_ai/experiments/"
CODE = [E + f for f in (
    "book4_forward.py", "book4.py", "book_nt_r50.py", "mp_data.py", "mp_features.py", "mp_train.py", "mp_eval.py",
    "mp_notarget.py", "exit_lab.py", "cand_lab.py", "cand_pool.py", "cand_families.py", "cand_families2.py",
    "cand_families3.py", "cand_families4.py", "cand_new.py", "range_build.py",
    "zones_forward.py", "zones_build.py", "zones_model.py", "zones_trend.py")] + [
    "gold_ai/data/bars.py", "gold_ai/data/calendar.py", "gold_ai/labeling/sampler.py", "gold_ai/periods.py",
    "gold_ai/settings.py", "gold_ai/config/costs.yaml", "gold_ai/config/news.yaml", "gold_ai/config/periods.yaml",
    "gold_ai/plans/ZONES_V2_LOCKED.md", "gold_ai/plans/ZONES_V2_LOCK.json"]
CODE += sorted(str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / "research" / "engine").rglob("*.py"))
DATA = ["gold_ai/datasets/model_pools/cands.parquet", "gold_ai/datasets/model_pools/preds_notarget.parquet",
        "gold_ai/datasets/cand_lab/r50_retouch_S2T2.parquet", "gold_ai/reports/zones_v2_forward_trades.csv",
        "research/trials/out/t12_engine_trades.parquet"]
REF = {"window": ("2024-07-01", "2026-11-30"), "dSharpe": 1.705, "total_R": 299.18, "maxDD": -72.28}
PORT_REVIEW = 1.5 * REF["maxDD"]


def fingerprints() -> dict:
    return {p: sha256_file(ROOT / p) for p in CODE + DATA}


def make_lock() -> None:
    if LOCK.exists():
        raise FileExistsError(f"{LOCK} exists: the lock is never rewritten; a changed portfolio needs a new version")
    LOCK.write_text(json.dumps({"engine": "BOOK4_v1_gold", "locked": "2026-12-12", "files": fingerprints()}, indent=1),
                    encoding="utf-8")
    print("lock written; spec frozen:", freeze(SPEC)[:12], "| lock frozen:", freeze(LOCK)[:12])


def check_lock() -> None:
    verify(SPEC); verify(LOCK)
    want = json.loads(LOCK.read_text(encoding="utf-8"))["files"]
    bad = [p for p, h in fingerprints().items() if want.get(p) != h]
    if bad:
        raise RuntimeError(f"locked portfolio changed, refusing to run: {bad}")


def weights(D: pd.DataFrame, start: dict, last: pd.Period) -> pd.DataFrame:
    days = D.index
    rows = {}
    for M in pd.period_range("2024-01", last, freq="M"):
        a, z = M.start_time - pd.DateOffset(months=12), M.start_time
        sd = {}
        for n in ENG:
            h = (days >= max(a, start[n])) & (days < z)
            sd[n] = D.loc[h, n].std() if h.sum() >= 120 else np.nan
        if any(np.isnan(v) for v in sd.values()):
            rows[M] = {n: 1.0 for n in ENG}
        else:
            inv = {n: 1 / sd[n] for n in ENG}; s = sum(inv.values())
            rows[M] = {n: 4 * inv[n] / s for n in ENG}
    return pd.DataFrame(rows).T


def dd(x: pd.Series) -> pd.Series:
    eq = x.cumsum()
    return eq - eq.cummax()


def run(make: bool) -> None:
    if make:
        make_lock()
    check_lock()
    book4.LEVELS_END = pd.Timestamp("2026-11-30")
    b = load()
    En = book4.engines(b)
    days = pd.DatetimeIndex(sorted(pd.to_datetime(b["tday"].unique())))
    days = days[days >= "2023-01-01"]
    D = pd.DataFrame({n: En[n].groupby("t")["r"].sum().reindex(days, fill_value=0.0) for n in ENG})
    T = pd.DataFrame({n: En[n].groupby("t")["r"].agg(["size", "sum"]).reindex(days, fill_value=0)["size"] for n in ENG})
    start = {n: En[n]["t"].min() for n in ENG}
    last = days[-1].to_period("M")
    Wm = weights(D, start, last + 1)
    W = pd.DataFrame({n: days.to_period("M").map(Wm[n]).astype(float) for n in ENG}, index=days)
    port = (W * D).sum(1)
    k = days >= "2024-01-01"
    worst = {n: dd(D.loc[(days >= "2024-01-01") & (days <= "2026-11-30"), n]).min() for n in ENG}
    pdd = dd(port[k]).reindex(days)
    edd = {n: dd(D.loc[k, n]).reindex(days) for n in ENG}
    mo = []
    for M in pd.period_range("2024-01", last, freq="M"):
        m = days.to_period("M") == M
        six = (days.to_period("M") > M - 6) & (days.to_period("M") <= M)
        row = {"month": str(M), "book_R": port[m].sum(), "book_DD": pdd[m].min()}
        for n in ENG:
            n6 = T.loc[six, n].sum()
            r6 = D.loc[six, n].sum() / n6 if n6 else np.nan
            row[f"{n}_w"] = Wm.loc[M, n]; row[f"{n}_R"] = D.loc[m, n].sum(); row[f"{n}_R6/trade"] = r6
            e_dd = edd[n][m].min()
            row[f"{n}_flag"] = ("REVIEW" if e_dd < 1.5 * worst[n] else "WARN" if (r6 == r6 and r6 < 0) else "OK")
        row["book_flag"] = "REVIEW" if row["book_DD"] < PORT_REVIEW else "OK"
        mo.append(row)
    mo = pd.DataFrame(mo)
    mo.to_csv(REPORTS / "book4_forward_months.csv", index=False)
    a, z = REF["window"]
    w = port[(days >= a) & (days <= z)]
    got = {"dSharpe": w.mean() / w.std() * np.sqrt(252), "total_R": w.sum(), "maxDD": dd(w).min()}
    ok = all(abs(got[x] - REF[x]) < 0.01 * max(1, abs(REF[x])) for x in got)
    pd.set_option("display.width", 260)
    print(mo[["month", "book_R", "book_DD", "book_flag"] + [f"{n}_flag" for n in ENG]].round(1).tail(12).to_string(index=False))
    print("reference", REF, "| reproduced", {x: round(v, 3) for x, v in got.items()}, "|", "OK" if ok else "MISMATCH")
    print("weights for", str(last + 1), {n: round(Wm.loc[last + 1, n], 3) for n in ENG})
    log_run("BOOK4_LOCKED_run", "ok" if ok else "mismatch", through=str(days[-1].date()), **{x: float(v) for x, v in got.items()})
    if not ok:
        raise RuntimeError("the locked portfolio does not reproduce its reference result")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--make-lock", action="store_true")
    run(ap.parse_args().make_lock)
