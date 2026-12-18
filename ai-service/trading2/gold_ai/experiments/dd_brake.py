"""DD_BRAKE_PLAN: daily realized-loss brake (X * sigma) x weak-engine pause (L, f) on the reference (BOOK5 + TRIAD).
Choice on DEV 2021-07..2025-06 by the frozen rule; TEST is info only."""
from __future__ import annotations

import heapq

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import REPORTS
from .book_triad import END, TS
from .cand_lab import load
from .raw_traits2 import at
from .trend_filter import OURS, TRI, trades
from .unified_scorecard import reference
from .unified_stage0 import DEST

PLAN = "gold_ai/plans/DD_BRAKE_PLAN.md"
WINS = {"DEV": ("2021-07-01", "2025-06-30"), "A 2019-23": ("2019-01-01", "2023-12-31"),
        "TEST(info)": ("2025-07-01", "2026-11-05"), "ALL 2021-07..2026-11": ("2021-07-01", "2026-11-05")}
XS = [None, 3.0, 2.0, 1.5, 1.0]                                   # simplest first (tie-break order)
PS = [None, (60, 0.5), (60, 0.0), (20, 0.5), (20, 0.0)]
PREFIX = {"MODEL": "MODEL", "$50": "$50", "ZONES": "ZONES", "LEVELS": "LEVELS", "COMP": "COMP",
          "T_LEVELS": "LEVELS", "T_TREND": "T_TREND", "T_SWARM": "T_SWARM"}


# ---------------------------------------------------------------- exit bars
def source_exits(b) -> dict[str, pd.DataFrame]:
    """(pos, side, r) -> exit pos, from each source that stores its exit."""
    from .trend_filter import REPORTS as TFR
    out = {}
    z = pd.read_csv(TFR / "zones_v2_forward_trades.csv")
    out["ZONES"] = pd.DataFrame({"pos": at(b.index, z["t_dec"]) + 1, "side": z["side"], "r": z["r"], "x": at(b.index, z["exit_time"])})
    lv = pd.read_parquet("research/trials/out/t12_engine_trades.parquet"); lv = lv[lv["src"] == "P1"]
    out["LEVELS"] = pd.DataFrame({"pos": at(b.index, lv["entry_time"]), "side": lv["side"].to_numpy(), "r": lv["r"].to_numpy(),
                                  "x": at(b.index, lv["exit_time"])})
    tl = pd.read_parquet(TS + "newinfo1_levels_BASE.parquet"); p = at(b.index, tl["t"])
    out["T_LEVELS"] = pd.DataFrame({"pos": p, "side": tl["side"].to_numpy(), "r": (tl["r"] * tl["u"]).to_numpy(), "x": p + (tl["x"] - tl["e"]).to_numpy()})
    i5 = pd.read_parquet(TS + "intra5_cd_tp2_book.parquet"); p = at(b.index, i5["entry_time"])
    out["T_TREND"] = pd.DataFrame({"pos": p, "side": i5["side"].to_numpy(), "r": i5["r_tp2"].to_numpy(),
                                   "x": p + (i5["exit_idx_tp2"] - i5["entry_idx"]).to_numpy()})
    sw = pd.read_parquet(TS + "regime_gate_swarm_books.parquet"); p = at(b.index, sw["entry_time"])
    out["T_SWARM"] = pd.DataFrame({"pos": p, "side": sw["side"].to_numpy(), "r": sw["r"].to_numpy(), "x": p + (sw["exit_idx"] - sw["entry_idx"]).to_numpy()})
    return {n: d.groupby(["pos", "side", "r"])["x"].median() for n, d in out.items()}


def add_exits(b, T: dict) -> tuple[dict, pd.DataFrame]:
    src = source_exits(b)
    U = pd.read_parquet(DEST / "trades.parquet", columns=["pos", "side", "family", "x_e0"])
    U["pre"] = U["family"].str.split(":").str[0]
    u_pre = U.groupby(["pre", "pos", "side"])["x_e0"].median(); u_any = U.groupby(["pos", "side"])["x_e0"].median()
    rows = []
    for n, d in T.items():
        x = np.full(len(d), np.nan); how = np.full(len(d), "", dtype=object)
        if n in src:
            v = src[n].reindex(pd.MultiIndex.from_arrays([d["pos"], d["side"], d["r"]])).to_numpy(); m = np.isfinite(v)
            x[m] = v[m]; how[m] = "source"
        k = ~np.isfinite(x)
        if k.any():
            v = u_pre.reindex(pd.MultiIndex.from_arrays([np.full(k.sum(), PREFIX[n]), d["pos"].to_numpy()[k], d["side"].to_numpy()[k]])).to_numpy()
            xx = x[k]; hh = how[k]; m = np.isfinite(v); xx[m] = v[m]; hh[m] = "unified+prefix"; x[k] = xx; how[k] = hh
        k = ~np.isfinite(x)
        if k.any():
            v = u_any.reindex(pd.MultiIndex.from_arrays([d["pos"].to_numpy()[k], d["side"].to_numpy()[k]])).to_numpy()
            xx = x[k]; hh = how[k]; m = np.isfinite(v); xx[m] = v[m]; hh[m] = "unified any"; x[k] = xx; how[k] = hh
        k = ~np.isfinite(x)
        hold = np.nanmedian(x[~k] - d["pos"].to_numpy()[~k]) if (~k).any() else 240.0
        x[k] = d["pos"].to_numpy()[k] + hold; how[k] = "engine median hold"
        x = np.maximum(x, d["pos"].to_numpy())
        T[n] = d.assign(x=x.astype(np.int64))
        vc = pd.Series(how).value_counts(normalize=True) * 100
        rows.append({"engine": n, **vc.round(1).to_dict(), "median hold bars": float(np.median(x - d["pos"].to_numpy()))})
    return T, pd.DataFrame(rows).fillna(0)


# ---------------------------------------------------------------- weights (exact copy of reference())
def eqw(D: pd.DataFrame, start: dict, names: list[str], first: str) -> pd.DataFrame:
    days = D.index; W = pd.DataFrame(1.0, index=days, columns=names)
    for M in pd.period_range(first, days[-1].to_period("M"), freq="M"):
        a, z = M.start_time - pd.DateOffset(months=12), M.start_time; sd = {}
        for n in names:
            h = (days >= max(a, start[n])) & (days < z)
            sd[n] = D.loc[h, n].std() if h.sum() >= 120 else np.nan
        if not any(np.isnan(x) or x == 0 for x in sd.values()):
            inv = {n: 1 / sd[n] for n in names}; s = sum(inv.values())
            W.loc[(days >= M.start_time) & (days <= M.end_time), names] = [len(names) * inv[n] / s for n in names]
    return W


def eff_weights(T: dict, days) -> tuple[pd.DataFrame, pd.DataFrame]:
    start = {"MODEL": pd.Timestamp("2018-01-01"), "$50": pd.Timestamp("2018-01-01"), "LEVELS": pd.Timestamp("2019-01-01"),
             "COMP": pd.Timestamp("2016-01-01"), "ZONES": T["ZONES"]["t"].min()}
    D = pd.DataFrame({n: d.groupby("t")["r"].sum().reindex(days, fill_value=0.0) for n, d in T.items()})
    E = pd.DataFrame(0.0, index=days, columns=D.columns)
    Wo = eqw(D, start, OURS, "2024-01"); b5 = (Wo * D[OURS]).sum(1)
    tri = (D[list(TRI)] * pd.Series(TRI)).sum(1); tri[tri.index < "2025-01-01"] = 0.0
    Wb = eqw(pd.DataFrame({"BOOK5": b5, "TRIAD": tri}), {"BOOK5": pd.Timestamp("2024-01-01"), "TRIAD": pd.Timestamp("2025-01-01")}, ["BOOK5", "TRIAD"], "2024-01")
    EB = E.copy()
    for n in OURS:
        EB[n] = Wb["BOOK5"] * Wo[n]
    for n, v in TRI.items():
        EB[n] = Wb["TRIAD"] * v * (days >= "2025-01-01")
    A4 = ["MODEL", "$50", "LEVELS", "COMP"]
    Wa = eqw(D, start, A4, "2019-01"); oA = (Wa * D[A4]).sum(1)
    Wa2 = eqw(pd.DataFrame({"OURS": oA, "TRIAD": D["T_LEVELS"] + 0.5 * D["T_TREND"]}),
              {"OURS": pd.Timestamp("2019-01-01"), "TRIAD": pd.Timestamp("2019-01-01")}, ["OURS", "TRIAD"], "2019-01")
    EA = E.copy()
    for n in A4:
        EA[n] = Wa2["OURS"] * Wa[n]
    EA["T_LEVELS"] = Wa2["TRIAD"] * 1.0; EA["T_TREND"] = Wa2["TRIAD"] * 0.5
    W = EA.where(np.broadcast_to(np.asarray(days < "2024-01-01")[:, None], EA.shape), EB)
    return W, D


# ---------------------------------------------------------------- brake
def run_brake(U: pd.DataFrame, w: np.ndarray, thr_day: pd.Series | None) -> np.ndarray:
    """U sorted by (t, pos); returns kept mask. thr_day: day -> threshold (book units, positive) or None (no brake)."""
    keep = w != 0
    if thr_day is None:
        return keep
    t = U["t"].to_numpy(); pos = U["pos"].to_numpy(); x = U["x"].to_numpy(); wr = w * U["r"].to_numpy()
    th = thr_day.reindex(pd.DatetimeIndex(t)).to_numpy()
    bounds = np.flatnonzero(np.r_[True, t[1:] != t[:-1], True])
    for s, e in zip(bounds[:-1], bounds[1:]):
        lim = th[s]
        if not np.isfinite(lim):
            continue
        heap = []; real = 0.0; stopped = False; i = s
        while i < e:
            j = i
            while j < e and pos[j] == pos[i]:
                j += 1
            while heap and heap[0][0] < pos[i]:
                real += heapq.heappop(heap)[1]
            if stopped or real <= -lim:
                stopped = True; keep[i:j] = False
            else:
                for k in range(i, j):
                    if keep[k]:
                        heapq.heappush(heap, (x[k], wr[k]))
            i = j
    return keep


def card(x: pd.Series, n: pd.Series, a, z) -> dict:
    x = x[a:z]; n = n[a:z]; vol = x.std() * np.sqrt(252); eq = x.cumsum(); dd = (eq - eq.cummax()).min()
    top = x.nlargest(10); mo = x.groupby(x.index.to_period("M")).sum()
    return {"sharpe": x.mean() / x.std() * np.sqrt(252), "sharpe_ex_top10": x.drop(top.index).mean() / x.std() * np.sqrt(252),
            "top10%": 100 * top.sum() / x.sum() if x.sum() > 0 else np.nan, "win_days%": 100 * (x[x != 0] > 0).mean(),
            "win_months%": 100 * (mo > 0).mean(), "maxDD": dd, "maxDD/vol": dd / vol, "worst_day": x.min(), "trades/day": n.mean()}


def name(X, P) -> str:
    return f"X {'off' if X is None else X} | P {'off' if P is None else f'L{P[0]} f{P[1]}'}"


def main() -> None:
    sha = verify(PLAN); log_run("DD_BRAKE", "started", plan=sha[:12])
    b = load(); T = trades(b); days = pd.bdate_range("2018-01-01", END)
    T, cov = add_exits(b, T); pd.set_option("display.width", 240)
    print("exit source coverage (% of trades):\n", cov.round(1).to_string(index=False), flush=True)
    W, D = eff_weights(T, days)
    ref = reference(b); diff = float(((W * D).sum(1) - ref.reindex(days)).abs().max())
    print("weights reproduce reference(): max abs diff", diff, flush=True); assert diff < 1e-9
    sig = {}
    for M in pd.period_range("2018-01", days[-1].to_period("M"), freq="M"):
        h = ref[(ref.index >= M.start_time - pd.DateOffset(months=12)) & (ref.index < M.start_time)]
        sig[M] = h.std() if len(h) >= 120 else np.nan
    sigma = pd.Series([sig[d.to_period("M")] for d in days], index=days)
    U = pd.concat([d.assign(eng=n) for n, d in T.items()], ignore_index=True)
    U = U[U["t"].isin(days)].sort_values(["t", "pos"], kind="stable").reset_index(drop=True)
    w0 = np.zeros(len(U))
    for n in T:
        m = (U["eng"] == n).to_numpy(); w0[m] = W[n].reindex(U.loc[m, "t"]).to_numpy()
    pause = {}
    for P in PS[1:]:
        L, f = P; fac = np.ones(len(U))
        for n in T:
            bad = D[n].shift(1).rolling(L, min_periods=L).sum() < 0
            m = (U["eng"] == n).to_numpy(); fac[m] = np.where(bad.reindex(U.loc[m, "t"]).to_numpy(), f, 1.0)
        pause[P] = fac
    rows, keeps = [], {}
    for X in XS:
        for P in PS:
            w = w0 * (pause[P] if P is not None else 1.0)
            keep = run_brake(U, w, None if X is None else X * sigma)
            ww = np.where(keep, w, 0.0); keeps[(X, P)] = (keep, w)
            bk = pd.Series(ww * U["r"].to_numpy()).groupby(U["t"].to_numpy()).sum().reindex(days, fill_value=0.0)
            nt = pd.Series((ww != 0).astype(int)).groupby(U["t"].to_numpy()).sum().reindex(days, fill_value=0)
            if X is None and P is None:
                assert float((bk - ref.reindex(days)).abs().max()) < 1e-9
            live = w0 != 0
            for wn, (a, z) in WINS.items():
                k = live & (U["t"] >= a).to_numpy() & (U["t"] <= z).to_numpy()
                rows.append({"variant": name(X, P), "X": X, "P": str(P), "window": wn, **card(bk, nt, a, z),
                             "skipped%": 100 * (k & ~keep).sum() / max(1, k.sum())})
        print("done X", X, flush=True)
    O = pd.DataFrame(rows); O.to_csv(REPORTS / "dd_brake.csv", index=False)
    dev = O[O["window"] == "DEV"].reset_index(drop=True); base = dev.iloc[0]
    print("\nDEV grid:\n", dev.drop(columns=["window", "X", "P"]).round(3).to_string(index=False))
    ok = dev[(dev["sharpe"] >= base["sharpe"] - 0.05) & (dev["top10%"] <= base["top10%"] + 3) & (dev["win_months%"] >= base["win_months%"] - 5)]
    best = ok["maxDD/vol"].abs().min()
    near = ok[ok["maxDD/vol"].abs() <= best + 0.02].copy()
    near["xr"] = near["X"].map(lambda v: XS.index(None if pd.isna(v) else v)); near["pr"] = near["P"].map(lambda v: [str(p) for p in PS].index(v))
    pick = near.sort_values(["xr", "pr"]).iloc[0]
    improved = abs(pick["maxDD/vol"]) <= 0.9 * abs(base["maxDD/vol"])
    chosen = pick["variant"] if improved else base["variant"]
    print(f"\neligible {len(ok)}/25; best |maxDD/vol| {best:.3f} vs base {abs(base['maxDD/vol']):.3f}; pick {pick['variant']}; "
          f"improves >=10%: {improved} -> CHOSEN: {chosen}")
    show = O[O["variant"].isin([base["variant"], chosen, pick["variant"]])].drop_duplicates(["variant", "window"])
    print("\nchosen vs base, all windows:\n", show.drop(columns=["X", "P"]).round(3).to_string(index=False))
    if chosen != base["variant"]:
        X = next(x for x in XS if name(x, None).split(" |")[0] == chosen.split(" |")[0])
        P = next(p for p in PS if name(None, p).split("| ")[1] == chosen.split("| ")[1])
        keep, w = keeps[(X, P)]; live = w != 0
        for wn in ("DEV", "TEST(info)"):
            a, z = WINS[wn]; k = (U["t"] >= a).to_numpy() & (U["t"] <= z).to_numpy()
            sk = live & ~keep & k
            print(f"{wn}: brake days {U.loc[sk, 't'].nunique()}, skipped trades {sk.sum()}, their mean R if taken {U.loc[sk, 'r'].mean():+.3f} "
                  f"(kept {U.loc[live & keep & k, 'r'].mean():+.3f})")
    log_run("DD_BRAKE", "finished", plan=sha[:12], chosen=chosen)


if __name__ == "__main__":
    main()
