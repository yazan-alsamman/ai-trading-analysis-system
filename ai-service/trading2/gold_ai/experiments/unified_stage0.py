"""UNIFIED_ENGINE_PLAN stage 0: one trade table with per-trade stop, forced exit, E0 R under ONE cost model (TRIAD's), and
no-target MFE/MAE. One simulator for every family, same rules as TRIAD's tsr.backtest._simulate (market entry at the bar
open, stop measured from the fill, stop checked before target inside a bar, gap rule, forced exit at the open of the force
bar, commission per round trip).
Parity: the simulator under each project's OWN cost must reproduce the source R where the exit is plain
(TREND no-TP rows, SWARM 0.9 ATR, LEVELS, MODEL no-target, ZONES)."""
from __future__ import annotations

import numba
import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS, costs
from .book_nt_r50 import r50_trades
from .cand_lab import entries_ok, load
from .cand_pool import LAB, POOL_EXIT
from .mp_data import OUT

PLAN = PKG / "plans" / "UNIFIED_ENGINE_PLAN.md"
DS = PKG / "datasets"; TS = "D:/trading_senior/data/processed/"
DEST = DS / "unified"
TRIAD_COST = dict(spread_add=0.05, min_spread=0.08, slip_mkt=0.02, slip_stop=0.05, comm=0.07)


def our_cost() -> dict:
    c = costs()
    return dict(spread_add=c["safety_pts"] * c["point"], min_spread=0.0, slip_mkt=0.0, slip_stop=0.0,
                comm=c["commission_lot_rt"] / c["contract_oz"])


@numba.njit(cache=True)
def sim(o, h, l, c, raw, ei, side, sl_dist, tp_r, force, spread_add, min_spread, slip_mkt, slip_stop, comm):
    n = len(o); m = len(ei)
    r = np.full(m, np.nan); xi = np.full(m, -1, np.int64); why = np.zeros(m, np.int8)
    mfe = np.full(m, np.nan); mae = np.full(m, np.nan)
    for k in range(m):
        i0 = ei[k]; s = side[k]; fi = force[k]
        if i0 < 0 or i0 >= n or (fi >= 0 and i0 >= fi):
            continue
        sp0 = max(raw[i0] + spread_add, min_spread)
        fill = o[i0] + sp0 + slip_mkt if s > 0 else o[i0] - slip_mkt
        sl = fill - s * sl_dist[k]; risk = sl_dist[k]
        if not (risk > 0):
            continue
        has_tp = not np.isnan(tp_r[k]); tp = fill + s * tp_r[k] * risk if has_tp else np.nan
        hi = 0.0; lo = 0.0; done = False; xpx = np.nan; x = n - 1; w = 7
        i = i0
        while i < n:
            sp = max(raw[i] + spread_add, min_spread)
            first = i == i0
            if not first and fi >= 0 and i >= fi:
                xpx = o[i] - slip_mkt if s > 0 else o[i] + sp + slip_mkt; x = i; w = 6; done = True; break
            if s > 0:
                adv = l[i]; fav = h[i]; op = o[i]
            else:
                adv = h[i] + sp; fav = l[i] + sp; op = o[i] + sp
            hi = max(hi, s * (fav - fill)); lo = min(lo, s * (adv - fill))
            if not first:
                if s * (op - sl) <= 0:
                    xpx = op - s * slip_stop; x = i; w = 1; done = True; break
                if has_tp and s * (op - tp) >= 0:
                    xpx = tp; x = i; w = 2; done = True; break
            if s * (adv - sl) <= 0:
                xpx = sl - s * slip_stop; x = i; w = 1; done = True; break
            if has_tp and s * (fav - tp) >= 0:
                xpx = tp; x = i; w = 2; done = True; break
            i += 1
        if not done:
            x = n - 1; sp = max(raw[x] + spread_add, min_spread); xpx = c[x] if s > 0 else c[x] + sp
        r[k] = (s * (xpx - fill) - comm) / risk; xi[k] = x; why[k] = w; mfe[k] = hi / risk; mae[k] = lo / risk
    return r, xi, why, mfe, mae


def sources(b) -> pd.DataFrame:
    """One row per source trade: pos (entry bar), side, family, r_src (source R, own cost), sl_dist, force (bar index),
    tp_e0 (E0 target in R or NaN), cost_src ('ours' / 'triad'), plain (parity-testable)."""
    idx = b.index; atr = b["atr"].to_numpy(); n = len(b)
    flat = idx.searchsorted(pd.DatetimeIndex(b["flat_utc"]), side="left")
    ex = lambda t: idx.get_indexer(pd.DatetimeIndex(pd.to_datetime(t, utc=True)))
    spec = pd.read_parquet(DS / "raw_cands" / "triad_bar_specs.parquet")
    sA = spec["A"].reindex(idx).to_numpy()
    sF = idx.searchsorted(pd.DatetimeIndex(spec["force_exit_ts"].reindex(idx)), side="left")
    P = []
    c = pd.read_parquet(OUT / "cands.parquet", columns=["m", "side", "family", "risk"])
    pr = pd.read_parquet(OUT / "preds_notarget.parquet", columns=["r"])
    p = c["m"].to_numpy() + 1
    P.append(pd.DataFrame({"pos": p, "side": c["side"], "family": "MODEL:" + c["family"], "r_src": pr["r"].to_numpy(),
                           "sl_dist": c["risk"].to_numpy(), "force": flat[p], "tp_e0": np.nan, "cost_src": "ours", "plain": True}))
    cs = costs(); r5 = r50_trades(b, cs["commission_lot_rt"] / cs["contract_oz"])["partial"]
    p = r5["m"].to_numpy() + 1
    P.append(pd.DataFrame({"pos": p, "side": r5["side"].to_numpy(), "family": "$50:r50_retouch", "r_src": r5["r"].to_numpy(),
                           "sl_dist": 1.25 * atr[r5["m"].to_numpy()], "force": flat[p], "tp_e0": np.nan, "cost_src": "ours", "plain": False}))
    z = pd.read_parquet(DS / "zones_v2" / "trades.parquet", columns=["j", "side", "r", "kind", "risk", "tgt", "fill"])
    p = z["j"].to_numpy()
    P.append(pd.DataFrame({"pos": p, "side": z["side"], "family": "ZONES:zone_" + z["kind"], "r_src": z["r"],
                           "sl_dist": z["risk"], "force": flat[p], "tp_e0": (z["side"] * (z["tgt"] - z["fill"]) / z["risk"]).to_numpy(),
                           "cost_src": "ours", "plain": True}))
    k = pd.read_parquet(LAB / "n_composite_macd.parquet", columns=["m", "side", "exit", "r"]); k = k[k["exit"] == POOL_EXIT]
    p = k["m"].to_numpy() + 1
    P.append(pd.DataFrame({"pos": p, "side": k["side"].to_numpy(), "family": "COMP:composite_macd", "r_src": k["r"].to_numpy(),
                           "sl_dist": 2.0 * atr[k["m"].to_numpy()], "force": flat[p], "tp_e0": np.nan, "cost_src": "ours", "plain": False}))
    lv = pd.read_parquet(DS / "raw_cands" / "levels.parquet", columns=["entry_time", "side", "r", "group", "risk", "force_exit_ts", "filled"])
    lv = lv[lv["filled"].astype(bool)]
    P.append(pd.DataFrame({"pos": ex(lv["entry_time"]), "side": lv["side"].to_numpy(), "family": "LEVELS:break_" + lv["group"].astype(str),
                           "r_src": lv["r"].to_numpy(), "sl_dist": lv["risk"].to_numpy(),
                           "force": idx.searchsorted(pd.DatetimeIndex(pd.to_datetime(lv["force_exit_ts"], utc=True)), side="left"),
                           "tp_e0": np.nan, "cost_src": "triad", "plain": True}))
    i5 = pd.read_parquet(TS + "intra5_rows.parquet", columns=["entry_time", "side", "r", "risk"])
    p = ex(i5["entry_time"]); q = np.maximum(p - 1, 0)
    P.append(pd.DataFrame({"pos": p, "side": i5["side"].to_numpy(), "family": "T_TREND:all", "r_src": i5["r"].to_numpy(),
                           "sl_dist": i5["risk"].to_numpy(), "force": sF[q], "tp_e0": 2.0, "cost_src": "triad", "plain": True}))
    rows = pd.read_parquet(TS + "intra_f_h_rows.parquet", columns=["i", "side", "r_atr", "filled_atr", "entry_time"])
    rows = rows[rows["filled_atr"].astype(bool)]
    fam = pd.read_parquet(TS + "intra_f_h_fam.parquet", columns=["i", "family"]).drop_duplicates()
    sw = rows.merge(fam, on="i"); p = ex(sw["entry_time"]); q = np.maximum(p - 1, 0)
    P.append(pd.DataFrame({"pos": p, "side": sw["side"].to_numpy(), "family": "T_SWARM:" + sw["family"].astype(str),
                           "r_src": sw["r_atr"].to_numpy(), "sl_dist": 0.9 * sA[q], "force": sF[q], "tp_e0": np.nan,
                           "cost_src": "triad", "plain": True}))
    S = pd.concat(P, ignore_index=True)
    S = S[(S["pos"] >= 1) & (S["pos"] < n - 1) & S["r_src"].notna() & (S["sl_dist"] > 0)].reset_index(drop=True)
    S["eligible"] = entries_ok(b, S["pos"].to_numpy() - 1)
    return S


def run_sim(b, S: pd.DataFrame, cost: dict, tp: np.ndarray):
    o, h, l, c = (b[x].to_numpy(np.float64) for x in ("open", "high", "low", "close"))
    raw = b["spread"].to_numpy(np.float64) * costs()["point"]
    return sim(o, h, l, c, raw, S["pos"].to_numpy().astype(np.int64), S["side"].to_numpy().astype(np.int64),
               S["sl_dist"].to_numpy(np.float64), tp.astype(np.float64), S["force"].to_numpy().astype(np.int64),
               cost["spread_add"], cost["min_spread"], cost["slip_mkt"], cost["slip_stop"], cost["comm"])


def main() -> None:
    sha = verify(PLAN); log_run("UNIFIED_STAGE0", "started", plan=sha[:12])
    b = load(); S = sources(b)
    eng = S["family"].str.split(":").str[0]
    # parity: own cost, the source's own exit (TREND rows had no target)
    tp_par = np.where(eng == "T_TREND", np.nan, S["tp_e0"].to_numpy())
    own = np.where(S["cost_src"] == "ours", 0, 1)
    r_own = np.full(len(S), np.nan)
    for flag, cost in ((0, our_cost()), (1, TRIAD_COST)):
        k = own == flag
        r_own[k] = run_sim(b, S[k], cost, tp_par[k])[0]
    S["r_par"] = r_own
    par = []
    for e, g in S.assign(eng=eng).groupby("eng"):
        d = (g["r_par"] - g["r_src"]).abs()
        par.append({"engine": e, "plain": bool(g["plain"].iloc[0]), "rows": len(g), "median_abs": d.median(), "p95_abs": d.quantile(.95),
                    "share_abs<0.01": (d < 0.01).mean(), "mean_src": g["r_src"].mean(), "mean_sim": g["r_par"].mean()})
    PAR = pd.DataFrame(par)
    pd.set_option("display.width", 220)
    print(PAR.round(4).to_string(index=False), flush=True)
    # E0 under TRIAD cost; no-target MFE/MAE under TRIAD cost
    r0, x0, w0, _, _ = run_sim(b, S, TRIAD_COST, S["tp_e0"].to_numpy())
    _, xf, wf, mfe, mae = run_sim(b, S, TRIAD_COST, np.full(len(S), np.nan))
    S["r_e0"] = r0; S["x_e0"] = x0; S["why_e0"] = w0; S["mfe"] = mfe; S["mae"] = mae; S["x_free"] = xf
    # sources whose exit the simulator does not replicate ($50 partial, COMP S2_T2_HEOD): source R minus the cost difference
    keep = ~S["plain"].to_numpy()
    o_sp = b["spread_px"].to_numpy(); raw = b["spread"].to_numpy() * costs()["point"]
    pp = S["pos"].to_numpy()
    diff = (np.maximum(raw[pp] + 0.05, 0.08) + 0.07 + 0.04 - (o_sp[pp] + 0.07)) / S["sl_dist"].to_numpy()
    S.loc[keep, "r_e0"] = S.loc[keep, "r_src"].to_numpy() - diff[keep]
    S["t"] = pd.to_datetime(b["tday"].to_numpy()[pp])
    DEST.mkdir(parents=True, exist_ok=True)
    S.to_parquet(DEST / "stage0_source_rows.parquet")
    PAR.to_csv(REPORTS / "unified_stage0_parity.csv", index=False)
    print("E0 R mean by engine (TRIAD cost) 2019-23 / 2024-26:")
    S["period"] = np.where(S["t"] < "2024-01-01", "2016-23", "2024-26")
    print(S.assign(eng=eng).groupby(["eng", "period"])[["r_src", "r_e0"]].mean().round(4).to_string(), flush=True)
    log_run("UNIFIED_STAGE0", "finished", plan=sha[:12], rows=int(len(S)))


if __name__ == "__main__":
    main()
