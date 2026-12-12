"""Plan BOOK5_PLAN.md: BOOK4's four engines + raw composite_macd (S2_T2_HEOD) as a fifth, monthly equal-risk weights."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from . import book4
from .book4_weight import stats
from .cand_lab import load
from .cand_pool import LAB, POOL_EXIT
from .mp_data import OUT
from .mp_eval import take
from .new_engine_screen import equal_risk

PLAN = PKG / "plans" / "BOOK5_PLAN.md"


def main() -> None:
    sha = verify(PLAN)
    log_run("BOOK5", "started", plan=sha[:12])
    book4.LEVELS_END = pd.Timestamp("2026-11-30")
    b = load(); E = book4.engines(b)
    cand = pd.read_parquet(OUT / "cands.parquet"); P = pd.read_parquet(OUT / "preds_notarget.parquet")
    p, t = P["pred"].to_numpy(), P["thr"].to_numpy()
    M = cand[take(cand, np.nan_to_num(p, nan=-np.inf), np.where(np.isfinite(p), t, np.inf))]
    keyM = set(zip(M["m"], M["side"]))
    c = pd.read_parquet(LAB / "n_composite_macd.parquet", columns=["m", "side", "tday", "exit", "r"])
    c = c[c["exit"] == POOL_EXIT]
    n0 = len(c)
    c = c[[k not in keyM for k in zip(c["m"], c["side"])]]
    print(f"COMP trades {n0}, after removing the model's own: {len(c)}", flush=True)
    E["COMP"] = pd.DataFrame({"r": c["r"].to_numpy(), "t": pd.to_datetime(c["tday"]).to_numpy()})
    days = pd.DatetimeIndex(sorted(pd.to_datetime(b["tday"].unique())))
    days = days[(days >= "2018-01-01") & (days <= "2026-11-30")]
    names = ["MODEL", "$50", "ZONES", "LEVELS", "COMP"]
    D = pd.DataFrame({n: E[n].groupby("t")["r"].sum().reindex(days, fill_value=0.0) for n in names})
    N = pd.DataFrame({n: E[n].groupby("t")["r"].size().reindex(days, fill_value=0) for n in names})
    start = {n: E[n]["t"].min() for n in names}
    rows = []
    k = (days >= "2024-07-01")
    for nm, ns in (("BOOK4", names[:4]), ("BOOK5", names)):
        s = equal_risk(D, start, ns, "2024-01")
        rows.append({"window": "2024-07..2026-11", "book": nm, **stats(s[k], N.loc[k, ns].sum(1).mean())})
    old = ["MODEL", "$50", "LEVELS"]
    k = (days >= "2019-01-01") & (days <= "2023-12-31")
    for nm, ns in (("old 3", old), ("old 3 + COMP", old + ["COMP"])):
        s = equal_risk(D, start | {"LEVELS": pd.Timestamp("2019-01-01")}, ns, "2019-01")
        rows.append({"window": "2019..2023", "book": nm, **stats(s[k], N.loc[k, ns].sum(1).mean())})
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "book5.csv", index=False)
    pd.set_option("display.width", 240)
    print(R.drop(columns=["R_by_year"]).round(3).to_string(index=False))
    for _, x in R.iterrows():
        print(x["window"], x["book"], x["R_by_year"])
    kk = days >= "2024-07-01"
    print("COMP daily corr (2024-07..):", D.loc[kk].corr()["COMP"].round(2).to_dict())
    sd = {}
    for Mo in pd.period_range("2024-07", "2026-11", freq="M"):
        a, z = Mo.start_time - pd.DateOffset(months=12), Mo.start_time
        v = {n: D.loc[(days >= max(a, start[n])) & (days < z), n].std() for n in names}
        inv = {n: 1 / v[n] for n in names}; s_ = sum(inv.values())
        sd[str(Mo)] = round(5 * inv["COMP"] / s_, 2)
    print("COMP weight by month:", sd)
    log_run("BOOK5", "finished", plan=sha[:12])


if __name__ == "__main__":
    main()
