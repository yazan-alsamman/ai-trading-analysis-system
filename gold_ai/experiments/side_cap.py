"""Plan SIDE_CAP_PLAN.md: cap on open same-side trades across the seven engines (each trade 1R)."""
from __future__ import annotations

import heapq

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS, costs
from .book_triad import TS
from .cand_lab import entries_ok, load
from .cand_pool import LAB
from .exit_lab import context, sim_dyn, stops_targets
from .mp_data import OUT
from .mp_eval import take

PLAN = PKG / "plans" / "SIDE_CAP_PLAN.md"
CAPS = (5, 10, 15, 20, None)


def trades(b) -> pd.DataFrame:
    idx = b.index
    c_ = costs(); comm = c_["commission_lot_rt"] / c_["contract_oz"]
    cand = pd.read_parquet(OUT / "cands.parquet"); P = pd.read_parquet(OUT / "preds_notarget.parquet")
    cand["r"], cand["xi"] = P["r"].to_numpy(), P["xi"].to_numpy()
    p, t = P["pred"].to_numpy(), P["thr"].to_numpy()
    M = cand[take(cand, np.nan_to_num(p, nan=-np.inf), np.where(np.isfinite(p), t, np.inf))]
    out = [pd.DataFrame({"eng": "MODEL", "t0": idx[M["m"].to_numpy() + 1], "t1": idx[M["xi"].to_numpy().astype(int)],
                         "side": M["side"].to_numpy(), "r": M["r"].to_numpy()})]
    c = pd.read_parquet(LAB / "r50_retouch_S2T2.parquet", columns=["m", "side"]).drop_duplicates()
    c = c[entries_ok(b, c["m"].to_numpy())].sort_values("m").reset_index(drop=True)
    risks, tg = stops_targets(b, c, context(b), comm)
    o, h, l = (b[x].to_numpy(np.float64) for x in ("open", "high", "low"))
    r, why, mfe, xi = sim_dyn(o, h, l, b["spread_px"].to_numpy(np.float64), idx.as_unit("ns").asi8,
                              b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy(), (c["m"].to_numpy() + 1).astype(np.int64),
                              c["side"].to_numpy().astype(np.int64), risks["atr125"].astype(np.float64),
                              tg["atr125"]["partial"].astype(np.float64), 1, comm)
    c = c.assign(r=r, xi=xi).dropna(subset=["r"])
    key = set(zip(M["m"], M["side"]))
    c = c[[k not in key for k in zip(c["m"], c["side"])]]
    out.append(pd.DataFrame({"eng": "$50", "t0": idx[c["m"].to_numpy() + 1], "t1": idx[c["xi"].to_numpy().astype(int)],
                             "side": c["side"].to_numpy(), "r": c["r"].to_numpy()}))
    z = pd.read_csv(REPORTS / "zones_v2_forward_trades.csv")
    out.append(pd.DataFrame({"eng": "ZONES", "t0": pd.to_datetime(z["t_dec"], utc=True), "t1": pd.to_datetime(z["exit_time"], utc=True),
                             "side": z["side"], "r": z["r"]}))
    bk = pd.read_parquet("research/trials/out/t12_engine_trades.parquet"); lv = bk[bk["src"] == "P1"]
    out.append(pd.DataFrame({"eng": "LEVELS", "t0": pd.to_datetime(lv["entry_time"], utc=True),
                             "t1": pd.to_datetime(lv["exit_time"], utc=True), "side": lv["side"], "r": lv["r"]}))
    i5 = pd.read_parquet(TS + "intra5_cd_tp2_book.parquet")
    e0 = pd.to_datetime(i5["entry_time"], utc=True)
    out.append(pd.DataFrame({"eng": "TREND", "t0": e0, "t1": e0 + pd.to_timedelta(i5["exit_idx_tp2"] - i5["entry_idx"], unit="min"),
                             "side": i5["side"], "r": i5["r_tp2"]}))
    sw = pd.read_parquet(TS + "regime_gate_swarm_books.parquet")
    sw = sw[(sw.stop == "$15") & (sw.stop_atr >= 0.6) & (sw.entry_time < pd.Timestamp("2026-01-01", tz="UTC"))]
    e0 = pd.to_datetime(sw["entry_time"], utc=True)
    out.append(pd.DataFrame({"eng": "SWARM", "t0": e0, "t1": e0 + pd.to_timedelta(sw["exit_idx"] - sw["entry_idx"], unit="min"),
                             "side": sw["side"], "r": sw["r"]}))
    af = pd.read_parquet(TS + "intra_fx_step3_books.parquet"); af = af[af.book.str.startswith("ARM F")]
    e0 = pd.to_datetime(af["entry_time"], utc=True)
    ny = e0.dt.tz_convert("America/New_York")
    t1 = (ny.dt.normalize() + pd.Timedelta(hours=16, minutes=55)).dt.tz_convert("UTC")
    out.append(pd.DataFrame({"eng": "SWARM", "t0": e0, "t1": t1, "side": af["side"], "r": af["r"]}))
    A = pd.concat(out, ignore_index=True).dropna(subset=["side", "r"])
    A["day"] = A["t0"].dt.tz_convert("America/New_York").dt.normalize().dt.tz_localize(None)
    return A.sort_values("t0", kind="stable").reset_index(drop=True)


def apply_cap(A: pd.DataFrame, cap) -> np.ndarray:
    if cap is None:
        return np.ones(len(A), bool)
    keep = np.zeros(len(A), bool)
    open_ = {1: [], -1: []}
    t0 = A["t0"].astype("int64").to_numpy(); t1 = A["t1"].astype("int64").to_numpy(); s = A["side"].to_numpy().astype(int)
    for i in range(len(A)):
        hq = open_[s[i]]
        while hq and hq[0] <= t0[i]:
            heapq.heappop(hq)
        if len(hq) < cap:
            keep[i] = True
            heapq.heappush(hq, t1[i])
    return keep


def stats(x: pd.DataFrame, days) -> dict:
    d = x.groupby("day")["r"].sum().reindex(days, fill_value=0.0); eq = d.cumsum()
    return {"per_day": len(x) / len(days), "R/trade": x["r"].mean(), "total": d.sum(),
            "dSharpe": d.mean() / d.std() * np.sqrt(252), "maxDD": (eq - eq.cummax()).min(),
            "top10%": 100 * d.nlargest(10).sum() / d.sum() if d.sum() > 0 else np.nan, "worst_day": d.min()}


def main() -> None:
    sha = verify(PLAN)
    log_run("SIDE_CAP", "started", plan=sha[:12])
    A = trades(load())
    wins = {"A 2019-2023": ("2019-01-01", "2023-12-31", ["MODEL", "$50", "LEVELS", "TREND"]),
            "B 2025-07..2026-11": ("2025-07-01", "2026-11-05", ["MODEL", "$50", "ZONES", "LEVELS", "TREND", "SWARM"])}
    rows = []
    for wn, (a, z, engs) in wins.items():
        x = A[(A["day"] >= a) & (A["day"] <= z) & A["eng"].isin(engs)].reset_index(drop=True)
        days = pd.bdate_range(a, z)
        print(wn, x.groupby("eng").size().to_dict(), flush=True)
        for cap in CAPS:
            k = apply_cap(x, cap)
            rows.append({"window": wn, "cap": "none" if cap is None else cap, **stats(x[k], days)})
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "side_cap.csv", index=False)
    pd.set_option("display.width", 220)
    print(R.round(3).to_string(index=False))
    log_run("SIDE_CAP", "finished", plan=sha[:12])


if __name__ == "__main__":
    main()
