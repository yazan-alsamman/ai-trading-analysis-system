"""Plan BOOK_NT_R50_PLAN.md: portfolio of the no-target pools model and raw round-$50 retouch trades."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS, costs
from .cand_lab import entries_ok, load
from .cand_pool import LAB
from .exit_lab import context, sim_dyn, stops_targets
from .mp_data import OUT
from .mp_eval import take

PLAN = PKG / "plans" / "BOOK_NT_R50_PLAN.md"


def r50_trades(b, comm) -> dict[str, pd.DataFrame]:
    c = pd.read_parquet(LAB / "r50_retouch_S2T2.parquet", columns=["m", "side"]).drop_duplicates()
    c = c[entries_ok(b, c["m"].to_numpy())].sort_values("m").reset_index(drop=True)
    risks, tg = stops_targets(b, c, context(b), comm)
    o, h, l = (b[x].to_numpy(np.float64) for x in ("open", "high", "low"))
    args = (o, h, l, b["spread_px"].to_numpy(np.float64), b.index.as_unit("ns").asi8,
            b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy(), (c["m"].to_numpy() + 1).astype(np.int64),
            c["side"].to_numpy().astype(np.int64), risks["atr125"].astype(np.float64))
    out = {}
    for name, td, part in (("partial", tg["atr125"]["partial"], 1), ("none", np.full(len(c), np.nan), 0)):
        r, why, mfe, xi = sim_dyn(*args, td.astype(np.float64), part, comm)
        out[name] = c.assign(r=r, t=pd.to_datetime(b["tday"].to_numpy()[c["m"].to_numpy() + 1])).dropna(subset=["r"])
    return out


def summ(q: pd.DataFrame, days: pd.DatetimeIndex, w: float = 1.0) -> tuple[dict, pd.Series]:
    d = (q.groupby("t")["r"].sum() * w).reindex(days, fill_value=0.0)
    traded = d[d != 0]
    eq = d.cumsum()
    mo = d.groupby(d.index.to_period("M")).sum()
    yr = (q.groupby(q["t"].dt.year)["r"].sum() * w).round(1).to_dict()
    return ({"trades": len(q), "per_day": len(q) / len(days), "R/trade": q["r"].mean(), "total_R": d.sum(),
             "dSharpe": d.mean() / d.std() * np.sqrt(252), "days+%": 100 * (traded > 0).mean(),
             "top10%": 100 * d.nlargest(10).sum() / d.sum() if d.sum() > 0 else np.nan,
             "maxDD": (eq - eq.cummax()).min(), "months+": f"{(mo > 0).sum()}/{len(mo)}", "R_by_year": yr}, d)


def main() -> None:
    sha = verify(PLAN)
    log_run("BOOK_NT_R50", "started", plan=sha[:12])
    c_ = costs()
    comm = c_["commission_lot_rt"] / c_["contract_oz"]
    b = load()
    cand = pd.read_parquet(OUT / "cands.parquet")
    P = pd.read_parquet(OUT / "preds_notarget.parquet")
    cand["r"], cand["xi"] = P["r"].to_numpy(), P["xi"].to_numpy()
    cand["t"] = pd.to_datetime(cand["tday"])
    p, t = P["pred"].to_numpy(), P["thr"].to_numpy()
    model = cand[take(cand, np.nan_to_num(p, nan=-np.inf), np.where(np.isfinite(p), t, np.inf))][["m", "side", "r", "t"]]
    r50 = r50_trades(b, comm)
    rows = []
    for wn, (a, z) in {"2024-26": ("2024-01-01", "2026-12-31"), "2018-23": ("2018-01-01", "2023-12-31")}.items():
        days = pd.DatetimeIndex(sorted(cand.loc[(cand["t"] >= a) & (cand["t"] <= z), "t"].unique()))
        f = lambda x: x[(x["t"] >= a) & (x["t"] <= z)]                       # noqa: E731
        M = f(model)
        keyM = set(zip(M["m"], M["side"]))
        sM, dM = summ(M, days)
        rows.append({"book": "MODEL no target", "window": wn, **sM})
        for ex in ("partial", "none"):
            R5 = f(r50[ex])
            R5u = R5[[k not in keyM for k in zip(R5["m"], R5["side"])]]
            s5, d5 = summ(R5u, days)
            rows.append({"book": f"$50 raw ({ex})", "window": wn, **s5, "corr_with_model": dM.corr(d5)})
            for w in ((1.0, 2.0) if ex == "partial" else (1.0,)):
                both = pd.concat([M.assign(wt=1.0), R5u.assign(wt=w)])
                d = (dM + d5 * w)
                traded = d[d != 0]; eq = d.cumsum(); mo = d.groupby(d.index.to_period("M")).sum()
                rows.append({"book": f"PORTFOLIO model + $50 {ex} x{w:g}", "window": wn, "trades": len(both),
                             "per_day": len(both) / len(days), "R/trade": (both["r"] * both["wt"]).sum() / both["wt"].sum(),
                             "total_R": d.sum(), "dSharpe": d.mean() / d.std() * np.sqrt(252),
                             "days+%": 100 * (traded > 0).mean(),
                             "top10%": 100 * d.nlargest(10).sum() / d.sum() if d.sum() > 0 else np.nan,
                             "maxDD": (eq - eq.cummax()).min(), "months+": f"{(mo > 0).sum()}/{len(mo)}",
                             "R_by_year": d.groupby(d.index.year).sum().round(1).to_dict()})
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "book_nt_r50.csv", index=False)
    pd.set_option("display.width", 260); pd.set_option("display.max_colwidth", 80)
    print(R.drop(columns=["R_by_year"]).round(3).to_string(index=False))
    for _, x in R.iterrows():
        print(x["window"], x["book"], x["R_by_year"])
    log_run("BOOK_NT_R50", "finished", plan=sha[:12])


if __name__ == "__main__":
    main()
