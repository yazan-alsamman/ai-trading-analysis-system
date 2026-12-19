"""FORWARD runners, stage 4: ADAPT (47 engines, quarterly option choice, monthly XGB scores, monthly equal risk).

History (trading days <= hist_end) is never rebuilt: the saved universe tables (unified/trades.parquet,
features.parquet, sub2/sim.parquet), the saved scores and the quarterly choices (sub2 adapt_choices.csv) are used as
they are. New days are built here with the same code:
  sources  - MODEL candidates + no-target R (fwd_model), $50 retouch, ZONES v2 raw trades, COMP, and trading_senior's
             raw LEVELS / T_TREND / T_SWARM rows + bar specs (research/forward/fwd_ts_sources.py, run first)
  stage 0  - unified_stage0 simulator (TRIAD cost) -> r_e0, x_e0; unified_stage0_table.build_table
  features - unified_stage2.build on history + new rows (all causal); sub_step2 stop/target combos
  scores   - for each option chosen in the quarter: XGB (sub_step3.fit_predict) trained on every row closed before
             the month (adapt_scores), scored on the month
  book     - sub_test.select (top q of the previous 12 months' scores, one per opportunity), monthly weights
             1/sd of the option's daily R over the previous 12 months (adapt_run / adapt_diag)

Run (check, no FORWARD): SUBV=2 python -m gold_ai.experiments.fwd_adapt check
  needs D:/forward_sandbox/runs/src_check (fwd_ts_sources.py check)
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("SUBV", "2")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from ..settings import REPORTS as GREPORTS, costs  # noqa: E402
from . import fwd_model as FM  # noqa: E402
from .cand_lab import entries_ok  # noqa: E402
from .exit_lab import context, sim_dyn, stops_targets  # noqa: E402
from .fwd_data import load_bars  # noqa: E402
from .sub_step1 import REPORTS, SUB, V2  # noqa: E402
from .sub_step2 import cname, combos  # noqa: E402
from .sub_step3 import fit_predict, options  # noqa: E402
from .sub_test import select  # noqa: E402
from .unified_stage0 import DEST, DS, TRIAD_COST, run_sim  # noqa: E402
from .unified_stage0_table import build_table  # noqa: E402
from .unified_stage2 import build as build_features, opportunity  # noqa: E402
from .zones_build import CONFIGS, build as zones_build  # noqa: E402

assert V2, "SUBV=2"
RUNS = Path("D:/forward_sandbox/runs")


def r50_partial(b: pd.DataFrame, c: pd.DataFrame) -> pd.DataFrame:
    """book_nt_r50.r50_trades(...)['partial'] with the candidate list given (it reads the saved list)."""
    cs = costs(); comm = cs["commission_lot_rt"] / cs["contract_oz"]
    c = c[entries_ok(b, c["m"].to_numpy())].sort_values("m").reset_index(drop=True)
    risks, tg = stops_targets(b, c, context(b), comm)
    o, h, l = (b[x].to_numpy(np.float64) for x in ("open", "high", "low"))
    r, why, mfe, xi = sim_dyn(o, h, l, b["spread_px"].to_numpy(np.float64), b.index.as_unit("ns").asi8,
                              b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy(), (c["m"].to_numpy() + 1).astype(np.int64),
                              c["side"].to_numpy().astype(np.int64), risks["atr125"].astype(np.float64),
                              tg["atr125"]["partial"].astype(np.float64), 1, comm)
    return c.assign(r=r).dropna(subset=["r"])


def specs(b: pd.DataFrame, src: Path) -> pd.DataFrame:
    old = pd.read_parquet(DS / "raw_cands" / "triad_bar_specs.parquet")
    new = pd.read_parquet(src / "src_specs.parquet")
    return pd.concat([old[old.index < new.index.min()], new]).reindex(b.index)


def sources_new(b: pd.DataFrame, hist_end: str, src: Path, fm: dict) -> pd.DataFrame:
    """unified_stage0.sources for the new days (tday > hist_end), same order of sources."""
    idx = b.index; atr = b["atr"].to_numpy(); n = len(b)
    flat = idx.searchsorted(pd.DatetimeIndex(b["flat_utc"]), side="left")
    ex = lambda t: idx.get_indexer(pd.DatetimeIndex(pd.to_datetime(t, utc=True)))      # noqa: E731
    sp = specs(b, src); sA = sp["A"].to_numpy()
    sF = idx.searchsorted(pd.DatetimeIndex(sp["force_exit_ts"]), side="left")
    P = []
    c, pr = fm["cands"], fm["P"]
    p = c["m"].to_numpy() + 1
    P.append(pd.DataFrame({"pos": p, "side": c["side"], "family": "MODEL:" + c["family"], "r_src": pr["r"].to_numpy(),
                           "sl_dist": c["risk"].to_numpy(), "force": flat[p], "tp_e0": np.nan, "cost_src": "ours", "plain": True}))
    r5 = r50_partial(b, fm["families"]["r50_retouch"][["m", "side"]].drop_duplicates())
    p = r5["m"].to_numpy() + 1
    P.append(pd.DataFrame({"pos": p, "side": r5["side"].to_numpy(), "family": "$50:r50_retouch", "r_src": r5["r"].to_numpy(),
                           "sl_dist": 1.25 * atr[r5["m"].to_numpy()], "force": flat[p], "tp_e0": np.nan, "cost_src": "ours", "plain": False}))
    z, _ = zones_build(CONFIGS["v2"], "GOLD", bars=b.drop(columns=["atr"]).copy())
    p = z["j"].to_numpy()
    P.append(pd.DataFrame({"pos": p, "side": z["side"], "family": "ZONES:zone_" + z["kind"], "r_src": z["r"],
                           "sl_dist": z["risk"], "force": flat[p], "tp_e0": (z["side"] * (z["tgt"] - z["fill"]) / z["risk"]).to_numpy(),
                           "cost_src": "ours", "plain": True}))
    k = fm["families"]["composite_macd"]
    p = k["m"].to_numpy() + 1
    P.append(pd.DataFrame({"pos": p, "side": k["side"].to_numpy(), "family": "COMP:composite_macd", "r_src": k["r"].to_numpy(),
                           "sl_dist": 2.0 * atr[k["m"].to_numpy()], "force": flat[p], "tp_e0": np.nan, "cost_src": "ours", "plain": False}))
    lv = pd.read_parquet(src / "src_levels.parquet"); lv = lv[lv["filled"].astype(bool)]
    P.append(pd.DataFrame({"pos": ex(lv["entry_time"]), "side": lv["side"].to_numpy(), "family": "LEVELS:break_" + lv["group"].astype(str),
                           "r_src": lv["r"].to_numpy(), "sl_dist": lv["risk"].to_numpy(),
                           "force": idx.searchsorted(pd.DatetimeIndex(pd.to_datetime(lv["force_exit_ts"], utc=True)), side="left"),
                           "tp_e0": np.nan, "cost_src": "triad", "plain": True}))
    i5 = pd.read_parquet(src / "src_t_trend.parquet")
    p = ex(i5["entry_time"]); q = np.maximum(p - 1, 0)
    P.append(pd.DataFrame({"pos": p, "side": i5["side"].to_numpy(), "family": "T_TREND:all", "r_src": i5["r"].to_numpy(),
                           "sl_dist": i5["risk"].to_numpy(), "force": sF[q], "tp_e0": 2.0, "cost_src": "triad", "plain": True}))
    rows = pd.read_parquet(src / "src_t_swarm_rows.parquet")
    rows = rows[rows["filled_atr"].astype(bool)][["i", "side", "r_atr", "filled_atr", "entry_time"]]
    fam = pd.read_parquet(src / "src_t_swarm_fam.parquet")[["i", "family"]].drop_duplicates()
    sw = rows.merge(fam, on="i"); p = ex(sw["entry_time"]); q = np.maximum(p - 1, 0)
    P.append(pd.DataFrame({"pos": p, "side": sw["side"].to_numpy(), "family": "T_SWARM:" + sw["family"].astype(str),
                           "r_src": sw["r_atr"].to_numpy(), "sl_dist": 0.9 * sA[q], "force": sF[q], "tp_e0": np.nan,
                           "cost_src": "triad", "plain": True}))
    S = pd.concat(P, ignore_index=True)
    S = S[(S["pos"] >= 1) & (S["pos"] < n - 1) & S["r_src"].notna() & (S["sl_dist"] > 0)].reset_index(drop=True)
    S = S[pd.to_datetime(b["tday"].to_numpy()[S["pos"].to_numpy()]) > pd.Timestamp(hist_end)].reset_index(drop=True)
    S["eligible"] = entries_ok(b, S["pos"].to_numpy() - 1)
    # stage-0 labels (unified_stage0.main, without the parity column)
    r0, x0, w0, _, _ = run_sim(b, S, TRIAD_COST, S["tp_e0"].to_numpy())
    _, xf, wf, mfe, mae = run_sim(b, S, TRIAD_COST, np.full(len(S), np.nan))
    S["r_par"] = np.nan
    S["r_e0"] = r0; S["x_e0"] = x0; S["why_e0"] = w0; S["mfe"] = mfe; S["mae"] = mae; S["x_free"] = xf
    keep = ~S["plain"].to_numpy().astype(bool)
    o_sp = b["spread_px"].to_numpy(); raw = b["spread"].to_numpy() * costs()["point"]; pp = S["pos"].to_numpy()
    diff = (np.maximum(raw[pp] + 0.05, 0.08) + 0.07 + 0.04 - (o_sp[pp] + 0.07)) / S["sl_dist"].to_numpy()
    S.loc[keep, "r_e0"] = S.loc[keep, "r_src"].to_numpy() - diff[keep]
    S["t"] = pd.to_datetime(b["tday"].to_numpy()[pp])
    return S


def universe(b: pd.DataFrame, hist_end: str, S: pd.DataFrame, src: Path):
    """trades (history + new), features, candidate table C with combos; history parts are the saved files."""
    cls = pd.read_csv(DEST / "family_class.csv").set_index("family")["class"]
    Tn = build_table(S[S["eligible"]].copy())
    Tn["class"] = Tn["family"].map(cls)
    assert Tn["class"].notna().all(), Tn.loc[Tn["class"].isna(), "family"].unique()
    Tn = Tn.sort_values(["pos", "side"], kind="stable").reset_index(drop=True)
    Th = pd.read_parquet(DEST / "trades.parquet")
    Th = Th[pd.to_datetime(Th["t"]) <= pd.Timestamp(hist_end)]
    T = pd.concat([Th, Tn[Th.columns]], ignore_index=True)
    X = build_features(b, T)
    T["tid"] = np.arange(len(T))
    T["cid"] = opportunity(b, T)["cid"].to_numpy()
    T["engine"] = T["family"].map(pd.read_csv(SUB / "engines.csv").set_index("family")["engine"])
    C = T.sort_values(["pos", "side"], kind="stable").drop_duplicates(["engine", "pos", "side"]).reset_index(drop=True)
    Sm = pd.read_parquet(SUB / "sim.parquet"); Sm = Sm[pd.to_datetime(Sm["t"]) <= pd.Timestamp(hist_end)]
    nh = len(Sm)
    assert (Sm[["pos", "side"]].to_numpy() == C[["pos", "side"]].to_numpy()[:nh]).all(), "history candidate table moved"
    Cn = C.iloc[nh:].copy()
    A = specs(b, src)["A"].to_numpy(); a_sig = A[np.clip(Cn["pos"].to_numpy() - 1, 0, len(A) - 1)]
    stop = {"src": Cn["sl_dist"].to_numpy(), "A075": 0.75 * a_sig, "A125": 1.25 * a_sig}
    for s, t in combos():
        Sx = Cn[["pos", "side", "force"]].assign(sl_dist=stop[s])
        Cn[cname(s, t)] = run_sim(b, Sx, TRIAD_COST, np.full(len(Cn), np.nan if t is None else t))[0]
    cols = [c for c in Sm.columns if c.startswith(("src_", "A075_", "A125_"))]
    C = pd.concat([C.iloc[:nh].assign(**{c: Sm[c].to_numpy() for c in cols}), Cn], ignore_index=True)
    C["t"] = pd.to_datetime(C["t"])
    return T, X, C, nh


def book(b, C: pd.DataFrame, X: pd.DataFrame, nh: int, months, days: pd.DatetimeIndex, out: Path) -> tuple[pd.DataFrame, dict]:
    """Scores for the chosen options in `months` (new rows only), selection, monthly weights -> trades."""
    L = pd.read_csv(REPORTS / "adapt_choices.csv"); L["quarter"] = pd.to_datetime(L["quarter"])
    P0 = pd.concat([pd.read_parquet(SUB / "step3_scores.parquet")[["row", "engine", "combo", "score"]],
                    pd.read_parquet(SUB / "adapt_test_scores.parquet")[["row", "engine", "combo", "score"]]], ignore_index=True)
    P0 = P0[P0["row"] < nh]
    force_t = b.index[np.minimum(C["force"].to_numpy(), len(b) - 1)]
    chosen = L[L["on"] & L["quarter"].isin({pd.Timestamp(M.start_time).to_period("Q").start_time for M in months})]
    newP, chk = [], {}
    for (e, opt) in sorted(set(zip(chosen["engine"], chosen["option"]))):
        if opt == "no_model":
            continue
        col = opt.split("|")[1]
        m = (C["engine"] == e).to_numpy(); Ce = C[m]
        Xe = X.iloc[Ce["tid"].to_numpy()].reset_index(drop=True)
        w = 1.0 / Ce["cid"].map(Ce["cid"].value_counts()).to_numpy(); y = Ce[col].to_numpy(); tt = Ce["t"]; ft = force_t[m]
        for M in months:
            Cu = M.start_time
            tr = (tt < Cu).to_numpy() & (ft < Cu.tz_localize("UTC")) & np.isfinite(y)
            te = ((tt >= Cu) & (tt < Cu + pd.DateOffset(months=1))).to_numpy()
            if te.sum() == 0 or tr.sum() < 500:
                continue
            s = fit_predict(Xe[tr], y[tr], w[tr], Xe[te]); rows = Ce.index.to_numpy()[te]
            old = rows < nh
            if old.any():                                   # history rows of this month: must equal the saved scores
                sv = P0[(P0["engine"] == e) & (P0["combo"] == col)].drop_duplicates("row", keep="last").set_index("row")["score"]
                chk[(e, col, str(M))] = float(np.nanmax(np.abs(sv.reindex(rows[old]).to_numpy() - s[old])))
            newP.append(pd.DataFrame({"row": rows[~old], "engine": e, "combo": col, "score": s[~old]}))
        print(e, opt, "scored", flush=True)
    P = pd.concat([P0] + newP, ignore_index=True)
    P.to_parquet(out / "adapt_scores_all.parquet")
    allm = pd.period_range("2020-01", max(months), freq="M"); TR, RD = {}, {}
    for (e, opt) in sorted(set(zip(chosen["engine"], chosen["option"]))):
        Ce = C[C["engine"] == e]
        if opt == "no_model":
            col = options()[e][0]
            d = Ce.sort_values("pos", kind="stable").drop_duplicates("cid").dropna(subset=[col])
        else:
            q, col = float(opt.split("|")[0][1:]), opt.split("|")[1]
            Pe = P[(P["engine"] == e) & (P["combo"] == col)].drop_duplicates("row", keep="last")
            d = Ce.loc[Ce.index.intersection(Pe["row"])].copy(); d["score"] = Pe.set_index("row").loc[d.index, "score"].to_numpy()
            d = select(d.dropna(subset=["score"]), col, q, allm).dropna(subset=[col])
        TR[(e, opt)] = d.assign(r=d[col], opt=opt, eng=e)[["pos", "side", "t", "cid", "r", "opt", "eng"]]
        RD[(e, opt)] = d.groupby("t")[col].sum().reindex(days, fill_value=0.0)
    parts = []
    for M in months:
        Q = pd.Timestamp(M.start_time).to_period("Q").start_time
        ch = L[(L["quarter"] == Q) & L["on"]]; w = {}
        for _, r in ch.iterrows():
            h = RD[(r["engine"], r["option"])]; h = h[(h.index >= M.start_time - pd.DateOffset(months=12)) & (h.index < M.start_time)]
            if len(h) >= 120 and h.std(ddof=1) > 0:
                w[r["engine"]] = (1 / h.std(ddof=1), r["option"])
        s = sum(v[0] for v in w.values())
        for e, (v, opt) in w.items():
            d = TR[(e, opt)]; d = d[(d["t"] >= M.start_time) & (d["t"] <= M.end_time)]
            parts.append(d.assign(w=len(w) * v / s, n_on=len(w)))
    Xb = pd.concat(parts, ignore_index=True).sort_values(["side", "pos"], kind="stable").reset_index(drop=True)
    Xb["wr"] = Xb["w"] * Xb["r"]; Xb["fam"] = Xb["eng"].str.split(":").str[0]
    return Xb, chk


def run(b: pd.DataFrame, hist_end: str, src: Path, tag: str, days: pd.DatetimeIndex, fm: dict | None = None) -> dict:
    """fm: fwd_model.run output for the same bars and hist_end (built here, without monthly models, if not given)."""
    out = RUNS / tag; out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    if fm is None:
        fm = FM.run(b, [], hist_end); print(f"MODEL sources ({time.time() - t0:.0f}s)", flush=True)
    S = sources_new(b, hist_end, src, fm); S.to_parquet(out / "adapt_sources_new.parquet")
    print(f"sources {len(S)} ({time.time() - t0:.0f}s)", flush=True)
    T, X, C, nh = universe(b, hist_end, S, src); print(f"universe: trades {len(T)}, candidates {len(C)} (new {len(C) - nh}) ({time.time() - t0:.0f}s)", flush=True)
    newt = C["t"].iloc[nh:]
    months = sorted(set(newt.dt.to_period("M")))
    Xb, chk = book(b, C, X, nh, months, days, out)
    Xb.to_parquet(out / "adapt_trades.parquet")
    print(f"book ({time.time() - t0:.0f}s)", flush=True)
    return {"S": S, "T": T, "X": X, "C": C, "nh": nh, "trades": Xb, "chk": chk}


def check() -> None:
    L = []; say = lambda s: (print(s, flush=True), L.append(s))     # noqa: E731
    hist_end = "2026-10-05"
    b = load_bars()
    R = run(b, hist_end, RUNS / "src_check", "adapt_check", pd.bdate_range("2020-01-01", "2026-11-05"))
    S0 = pd.read_parquet(DEST / "stage0_source_rows.parquet"); S0 = S0[pd.to_datetime(S0["t"]) > pd.Timestamp(hist_end)]
    k = ["family", "pos", "side"]
    a = S0.assign(_n=S0.groupby(k).cumcount()); z = R["S"].assign(_n=R["S"].groupby(k).cumcount())
    m = a.merge(z, on=k + ["_n"], how="outer", indicator=True, suffixes=("", "_2")); v = m["_merge"].value_counts().to_dict()
    bt = m[m["_merge"] == "both"]
    say(f"[1] stage-0 source rows 2026-10-06..11-05: saved {len(a)} new {len(z)} | {v} | max |dr_e0| {np.nanmax(np.abs(bt.r_e0 - bt.r_e0_2)):.1e}")
    if v.get("left_only", 0) or v.get("right_only", 0):
        say("    differing rows by engine: " + str(m[m["_merge"] != "both"].groupby(["_merge", m["family"].str.split(":").str[0]]).size().to_dict()))
    Fs = pd.read_parquet(DEST / "features.parquet")
    Th = pd.read_parquet(DEST / "trades.parquet", columns=["t"]); w = (pd.to_datetime(Th["t"]) >= "2026-09-01") & (pd.to_datetime(Th["t"]) <= hist_end)
    num = [c for c in Fs.columns if Fs[c].dtype != object]
    d = np.nanmax(np.abs(R["X"].iloc[np.flatnonzero(w)][num].to_numpy(float) - Fs[w][num].to_numpy(float)))
    say(f"[2] features of the history rows 2026-09-01..10-05 rebuilt on history + new: max |diff| {d:.1e}")
    say(f"[3] monthly scores of history rows (2026-10-01..05) re-trained: worst |diff| {max(R['chk'].values()) if R['chk'] else float('nan'):.1e} over {len(R['chk'])} engine-combos")
    ref = pd.read_parquet(SUB / "adapt_trades_diag.parquet"); ref = ref[ref["t"] > hist_end]
    new = R["trades"]; new = new[new["t"] > hist_end]
    k = ["pos", "side", "eng"]
    m = ref.merge(new, on=k, how="outer", indicator=True, suffixes=("", "_2")); v = m["_merge"].value_counts().to_dict()
    bt = m[m["_merge"] == "both"]
    say(f"[4] ADAPT trades 2026-10-06..11-05 saved vs runner: {len(ref)} vs {len(new)} | {v} | max |dr| {np.nanmax(np.abs(bt.r - bt.r_2)):.1e}"
        f" max |dw| {np.nanmax(np.abs(bt.w - bt.w_2)):.1e} | sum wR {ref['wr'].sum():+.2f} vs {new['wr'].sum():+.2f}")
    (GREPORTS / "fwd_adapt_check.txt").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:2] == ["check"]:
        check()
