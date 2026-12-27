"""SETTING_BOOK_PLAN: one entry per setting (side, 30 min, 0.5 ATR) when K distinct families have confirmed it,
optional 2nd entry at K+2, same-side open-risk cap. Universe = REF trades + ADAPT trades. Choice on DEV."""
from __future__ import annotations

import heapq

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import REPORTS
from .cand_lab import load
from .cand_redundancy import _cluster
from .dd_brake import add_exits
from .sub_step1 import SUB, V2
from .sub_step3 import options
from .trend_filter import trades
from .unified_scorecard import reference
from .unified_stage0 import DS, TRIAD_COST, run_sim

PLAN = "gold_ai/plans/SETTING_BOOK_PLAN.md"
WINS = {"DEV": ("2021-07-01", "2025-06-30"), "2023-01..2025-06": ("2023-01-01", "2025-06-30"),
        "TEST(info)": ("2025-07-01", "2026-11-05"), "ALL": ("2021-07-01", "2026-11-05")}
DAYS = pd.bdate_range("2021-07-01", "2026-11-05")
FAM = {"T_LEVELS": "LEVELS"}


def adapt_exits(b, X: pd.DataFrame) -> tuple[np.ndarray, float]:
    S = pd.read_parquet(SUB / "sim.parquet", columns=["pos", "side", "engine", "sl_dist", "force"]).dropna(subset=["engine"])
    S = S.drop_duplicates(["engine", "pos", "side"]).set_index(["engine", "pos", "side"])
    opt0 = {e: c[0] for e, c in options().items()}
    combo = np.where(X["opt"] == "no_model", X["eng"].map(opt0), X["opt"].str.split("|").str[-1])
    k = pd.MultiIndex.from_arrays([X["eng"], X["pos"], X["side"]]); M = S.reindex(k)
    A = pd.read_parquet(DS / "raw_cands" / "triad_bar_specs.parquet")["A"].reindex(b.index).to_numpy()
    a_sig = A[np.clip(X["pos"].to_numpy() - 1, 0, len(A) - 1)]
    xi = np.full(len(X), -1, dtype=np.int64); rr = np.full(len(X), np.nan)
    for c in np.unique(combo):
        m = combo == c; s, t = c.split("_")
        sl = M["sl_dist"].to_numpy()[m] if s == "src" else (0.75 if s == "A075" else 1.25) * a_sig[m]
        tp = np.full(m.sum(), np.nan if t == "none" else float(t[2:]))
        D = pd.DataFrame({"pos": X["pos"].to_numpy()[m], "side": X["side"].to_numpy()[m], "sl_dist": sl, "force": M["force"].to_numpy()[m]})
        r, x, *_ = run_sim(b, D, TRIAD_COST, tp); xi[m] = x; rr[m] = r
    match = float(np.mean(np.abs(rr - X["r"].to_numpy()) < 1e-6))
    return xi, match


def card(x: pd.Series, n: pd.Series, a, z) -> dict:
    x = x[a:z]; n = n[a:z]; vol = x.std() * np.sqrt(252); eq = x.cumsum(); top = x.nlargest(10); mo = x.groupby(x.index.to_period("M")).sum()
    return {"sharpe": x.mean() / x.std() * np.sqrt(252), "sharpe_ex_top10": x.drop(top.index).mean() / x.std() * np.sqrt(252),
            "top10%": 100 * top.sum() / x.sum() if x.sum() > 0 else np.nan, "win_days%": 100 * (x[x != 0] > 0).mean(),
            "win_months%": 100 * (mo > 0).mean(), "maxDD/vol": (eq - eq.cummax()).min() / vol, "worst_day/vol_d": x.min() / x.std(),
            "trades/day": n.mean()}


def build(U: pd.DataFrame, K: int, second: str, cap) -> pd.DataFrame:
    e1 = U["first_fam"] & (U["dist"] == K); e2 = U["first_fam"] & (U["dist"] == K + 2)
    E = U[e1 | (e2 if second != "none" else False)].copy()
    E["w"] = np.where(E["dist"] == K, 1.0, 2.0 if second == "w2" else 1.0)
    E = E.sort_values(["pos", "side", "ord"], kind="stable")
    w = E["w"].to_numpy().copy(); pos = E["pos"].to_numpy(); xx = E["x"].to_numpy(); sd = E["side"].to_numpy()
    heaps = {-1: [], 1: []}; openr = {-1: 0.0, 1: 0.0}; peak = 0.0
    for i in range(len(E)):
        h = heaps[sd[i]]
        while h and h[0][0] <= pos[i]:
            openr[sd[i]] -= heapq.heappop(h)[1]
        if cap is not None:
            room = cap - openr[sd[i]]
            w[i] = 0.0 if room < 0.25 else min(w[i], room)
        if w[i] > 0:
            heapq.heappush(h, (xx[i], w[i])); openr[sd[i]] += w[i]; peak = max(peak, openr[sd[i]])
    E["w"] = w; E.attrs["peak"] = peak
    return E[E["w"] > 0]


def daily(E: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    return ((E["w"] * E["r"]).groupby(E["t"]).sum().reindex(DAYS, fill_value=0.0),
            E.groupby("t").size().reindex(DAYS, fill_value=0))


def main() -> None:
    assert V2, "run with SUBV=2"
    sha = verify(PLAN); log_run("SETTING_BOOK", "started", plan=sha[:12])
    b = load(); T, _ = add_exits(b, trades(b))
    R = pd.concat([d.assign(fam=FAM.get(n, n), src=0, eng=n) for n, d in T.items()], ignore_index=True)[["pos", "side", "r", "t", "x", "fam", "src", "eng"]]
    X = pd.read_parquet(SUB / "adapt_trades_diag.parquet")
    xi, match = adapt_exits(b, X); print(f"ADAPT re-simulated R matches saved R: {100 * match:.2f}%", flush=True); assert match >= 0.99
    A = X.assign(x=np.maximum(xi, X["pos"].to_numpy()), src=1)[["pos", "side", "r", "t", "x", "fam", "src", "eng"]]
    U = pd.concat([R, A], ignore_index=True); U["t"] = pd.to_datetime(U["t"])
    U = U[(U["t"] >= DAYS[0]) & (U["t"] <= DAYS[-1])]
    U = U.sort_values(["side", "pos", "src", "fam"], kind="stable").reset_index(drop=True); U["ord"] = np.arange(len(U))
    ns = b.index.as_unit("ns").asi8; o = b["open"].to_numpy(); atr = b["atr"].to_numpy(); p = U["pos"].to_numpy()
    cid = np.empty(len(U), np.int64)
    for s in (-1, 1):
        i = np.flatnonzero(U["side"].to_numpy() == s)
        cid[i] = _cluster(ns[p[i]], o[p[i]], atr[p[i]], np.zeros(len(i), np.int64), 30 * 60 * 10**9, 0.5) + (0 if s < 0 else 10**9)
    U["cid"] = cid
    U["first_fam"] = ~U.duplicated(["cid", "fam"]); U["dist"] = U.groupby("cid")["first_fam"].cumsum()
    print(f"universe {len(U)} trades, {U['cid'].nunique()} settings, {len(U) / len(DAYS):.1f} trades/day", flush=True)
    rows, books = [], {}
    for K in (2, 3):
        for second in ("none", "w1", "w2"):
            for cap in (None, 3, 5):
                E = build(U, K, second, cap); bk, n = daily(E); name = f"K{K} | 2nd {second} | cap {cap}"; books[name] = (E, bk, n)
                for wn, (a, z) in WINS.items():
                    Ew = E[(E["t"] >= a) & (E["t"] <= z)]
                    rows.append({"variant": name, "K": K, "second": second, "cap": "none" if cap is None else cap, "window": wn,
                                 **card(bk, n, a, z), "R/trade": Ew["r"].mean(), "peak_open_same_side": E.attrs["peak"]})
    O = pd.DataFrame(rows)
    ref = reference(b).reindex(DAYS, fill_value=0.0); ad = X.groupby("t")["wr"].sum().reindex(DAYS, fill_value=0.0)
    base = []
    for nm, (s, cnt) in {"REF book (as is)": (ref, pd.Series(np.nan, index=DAYS)),
                         "ADAPT book (as is)": (ad, X.groupby("t").size().reindex(DAYS, fill_value=0))}.items():
        for wn, (a, z) in WINS.items():
            base.append({"variant": nm, "window": wn, **card(s, cnt, a, z)})
    O = pd.concat([O, pd.DataFrame(base)], ignore_index=True); O.to_csv(REPORTS / "setting_book.csv", index=False)
    pd.set_option("display.width", 260)
    cols = ["variant", "sharpe", "sharpe_ex_top10", "top10%", "win_months%", "maxDD/vol", "trades/day", "R/trade", "peak_open_same_side"]
    for wn in WINS:
        print(f"\n=== {wn}\n", O[O["window"] == wn][cols].round(3).to_string(index=False))
    dev = O[(O["window"] == "DEV") & O["K"].notna()].reset_index(drop=True)
    inr = dev[(dev["trades/day"] >= 3) & (dev["trades/day"] <= 10)]
    ok = inr[inr["top10%"] <= 90]
    rule = "trades 3-10 & top10<=90"
    if ok.empty:
        ok = inr; rule = "trades 3-10 (top10 condition dropped)"
    if ok.empty:
        dist = np.minimum((dev["trades/day"] - 3).abs(), (dev["trades/day"] - 10).abs()); ok = dev[dist == dist.min()]; rule = "closest to 3-10"
    best = ok["sharpe"].max(); near = ok[ok["sharpe"] >= best - 0.05].copy()
    near["o2"] = near["second"].map({"none": 0, "w1": 1, "w2": 2}); near["oc"] = near["cap"].map(lambda c: 0 if c == "none" else 1)
    chosen = near.sort_values(["o2", "oc", "K"], ascending=[True, True, False]).iloc[0]["variant"]
    print(f"\nrule used: {rule}; eligible {len(ok)}; CHOSEN: {chosen}")
    print(O[O["variant"].isin([chosen, "REF book (as is)", "ADAPT book (as is)"])][["window"] + cols].round(3).to_string(index=False))
    E, bk, n = books[chosen]
    rng = np.random.default_rng(0); G = {t: g["r"].to_numpy() for t, g in U.groupby("t")}
    luck = {wn: [] for wn in ("DEV", "TEST(info)")}
    for _ in range(20):
        rb = pd.Series({t: rng.choice(G[t], size=min(int(k), len(G[t])), replace=False).sum() if k and t in G else 0.0
                        for t, k in n.items()}).reindex(DAYS, fill_value=0.0)
        for wn in luck:
            a, z = WINS[wn]; x = rb[a:z]; luck[wn].append(x.mean() / x.std() * np.sqrt(252))
    for wn, v in luck.items():
        a, z = WINS[wn]; x = bk[a:z]; s = x.mean() / x.std() * np.sqrt(252)
        print(f"luck {wn}: chosen {s:.2f} vs random same count median {np.median(v):.2f} (range {min(v):.2f}..{max(v):.2f}); random beats chosen {sum(np.array(v) >= s)}/20")
    fam = E[(E["t"] >= "2021-07-01")].groupby("fam").agg(n=("r", "size"), R=("r", "mean")).assign(share=lambda d: (100 * d["n"] / d["n"].sum()).round(1))
    print("\nchosen entries by family (whole period):\n", fam.round(3).to_string())
    print("entries from REF / ADAPT %:", (100 * E["src"].value_counts(normalize=True)).round(1).to_dict())
    E.to_parquet(SUB / "setting_book_chosen.parquet")
    log_run("SETTING_BOOK", "finished", plan=sha[:12], chosen=chosen)


if __name__ == "__main__":
    main()
