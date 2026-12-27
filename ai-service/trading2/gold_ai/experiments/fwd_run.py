"""FORWARD runners, stage 5-6: one command that books every hypothesis listed in gold_ai/plans/FORWARD_SEAL.md on new
days, with no rule changed, and prints the FORWARD scorecard.

  1. REF      BOOK5 + TRIAD (unified_scorecard.reference, B rules), engines from the stage 1-3 runners
  2. AMEND7   REF + the 3 family engines of AMEND4 (monthly XGB, top 10%, 24-month pause, one per opportunity,
              chosen exit of the year, equal risk), combined 0.8 / 0.2 (unified_amend6.combine)
  3. ADAPT    fwd_adapt (quarterly choices of 2026-10-01 as they are, monthly models)
  4. K3       SETTING_BOOK_PLAN_AMEND1: one entry per setting at 3 distinct families of REF + ADAPT trades

History (days <= hist_end) is the saved research output; only new days are built. The trading_senior side runs first:
    D:/trading_senior/.venv/Scripts/python.exe research/forward/fwd_ts_all.py <mode> [KEY]
then (SUBV=2):
    python -m gold_ai.experiments.fwd_run repro              saved tables -> the published numbers (REF, AMEND7, K3)
    python -m gold_ai.experiments.fwd_run pseudo             2026-10-06..11-05 as new days, compared with the saved books
    python -m gold_ai.experiments.fwd_run forward OPEN-FORWARD   (only with the owner's go-ahead)
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("SUBV", "2")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from ..registry import sha256_file, verify  # noqa: E402
from ..settings import PKG, REPORTS, ROOT, costs  # noqa: E402
from . import fwd_adapt as FA  # noqa: E402
from . import fwd_model as FM  # noqa: E402
from .book4 import tday_of  # noqa: E402
from .book_triad import nyd  # noqa: E402
from .cand_redundancy import _cluster  # noqa: E402
from .fwd_data import load_bars  # noqa: E402
from .new_engine_screen import equal_risk  # noqa: E402
from .raw_traits2 import at  # noqa: E402
from .sub_step1 import SUB  # noqa: E402
from .trend_filter import OURS, TRI, trades as saved_trades  # noqa: E402
from .unified_amend4 import FAMS  # noqa: E402
from .unified_amend6 import combine  # noqa: E402
from .unified_book_build import eq_risk, random_inside  # noqa: E402
from .unified_eoe import Q, class_weight  # noqa: E402
from .unified_stage0 import DEST, TRIAD_COST  # noqa: E402
from .unified_stage1 import ladder  # noqa: E402
from .unified_stage3 import EXIT_CODE, fit_predict  # noqa: E402
from .unified_stage4 import run as select_run  # noqa: E402
from .zones_build import CONFIGS, build as zones_build  # noqa: E402
from .zones_forward import PARAMS as Z_PARAMS, ROUNDS as Z_ROUNDS, START as Z_START, THR as Z_THR, W as Z_W, check_lock, \
    month_start_ns  # noqa: E402
from .zones_model import features as z_features, take as z_take  # noqa: E402
from .zones_trend import slope_at  # noqa: E402

RUNS = Path("D:/forward_sandbox/runs")
MODES = {"pseudo": ("2026-10-05", "2026-11-05"), "forward": ("2026-11-05", "2026-12-11")}
START_UTC = {"pseudo": pd.Timestamp("2026-10-05 21:00", tz="UTC"), "forward": pd.Timestamp("2026-11-05 22:00", tz="UTC")}
S_AMEND7 = 0.2
FAM = {"T_LEVELS": "LEVELS"}
JUDGE_RED = {"REF (BOOK5+TRIAD)": -4.98, "AMEND7: REF + 3 engines (s=0.2)": -4.36, "ADAPT": -5.77, "K3": -3.90,   # FORWARD_JUDGE.md
             "BOOK5 alone (follow-up only)": -4.16,                                                                # FOLLOWUP_BOOK5.md
             "REF without T_TREND (follow-up only)": -3.87}                                                         # FOLLOWUP_REF_NO_TTREND.md
PLANS = ["FOLLOWUP_REF_NO_TTREND.md", "FOLLOWUP_BOOK5.md", "FORWARD_JUDGE.md", "FORWARD_SEAL.md", "UNIFIED_ENGINE_PLAN_AMEND7.md", "SETTING_BOOK_PLAN_AMEND1.md", "SETTING_BOOK_PLAN.md", "ADAPT_PLAN.md",
         "TREND_FILTER_PLAN.md", "UNIFIED_ENGINE_PLAN_AMEND4.md", "UNIFIED_ENGINE_PLAN_AMEND6.md"]
AMEND1_FP = {"setting_book.py": "c532273442ba4134", "adapt_run.py": "a69d2e49855f191b", "adapt_scores.py": "188a171f04796789",
             "adapt_diag.py": "84a44a49b66e210d", "dd_brake.py": "6c3fe0f973156193", "trend_filter.py": "754c5dca1a843209",
             "cand_redundancy.py": "e4ee49a2706c07c7"}


# ---------------------------------------------------------------- fingerprints
def fingerprints() -> list[str]:
    """Frozen plans (registry sha files), AMEND1 code fingerprints, ZONES lock. Returns problems (empty = all good)."""
    bad = []
    for p in PLANS:
        f = PKG / "plans" / p
        if (f.parent / (p + ".sha256")).exists():
            try:
                verify(f)
            except Exception as e:                              # noqa: BLE001
                bad.append(f"{p}: {e}")
    for f, h in AMEND1_FP.items():
        got = sha256_file(PKG / "experiments" / f)[:16]
        if got != h:
            bad.append(f"{f}: {got} != {h}")
    try:
        check_lock()
    except Exception as e:                                  # noqa: BLE001
        bad.append(f"ZONES lock: {e}")
    return bad


def driver_gaps(key: str | None = None) -> dict:
    """Driver markets (X6 families) must reach the FORWARD end; returns {symbol: last bar} for the short ones.
    Reads the owner's exports only in FORWARD mode (so the check runs with the key)."""
    from . import fwd_cands
    old = dict(fwd_cands._MODE)
    try:
        fwd_cands._MODE.update(through="FORWARD", key=key)
        out = {}
        for sym in ("SILVER", "USSPX500", "USDJPY"):
            e = fwd_cands.driver_rows(sym).index.max()
            if e < pd.Timestamp("2026-12-11 20:00", tz="UTC"):
                out[sym] = str(e)
        return out
    finally:
        fwd_cands._MODE.clear(); fwd_cands._MODE.update(old)


# ---------------------------------------------------------------- REF
def ref_daily(T: dict, days: pd.DatetimeIndex) -> pd.Series:
    """unified_scorecard.reference with the day range as a parameter (B rules from 2024, A rules before)."""
    start = {"MODEL": pd.Timestamp("2018-01-01"), "$50": pd.Timestamp("2018-01-01"), "LEVELS": pd.Timestamp("2019-01-01"),
             "COMP": pd.Timestamp("2016-01-01"), "ZONES": T["ZONES"]["t"].min()}
    D = pd.DataFrame({n: d.groupby("t")["r"].sum().reindex(days, fill_value=0.0) for n, d in T.items()})
    b5 = equal_risk(D, start, OURS, "2024-01")
    tri = (D[list(TRI)] * pd.Series(TRI)).sum(1); tri[tri.index < "2025-01-01"] = 0.0
    rB = equal_risk(pd.DataFrame({"BOOK5": b5, "TRIAD": tri}), {"BOOK5": pd.Timestamp("2024-01-01"), "TRIAD": pd.Timestamp("2025-01-01")},
                    ["BOOK5", "TRIAD"], "2024-01")
    oA = equal_risk(D, start, ["MODEL", "$50", "LEVELS", "COMP"], "2019-01")
    rA = equal_risk(pd.DataFrame({"OURS": oA, "TRIAD": D["T_LEVELS"] + 0.5 * D["T_TREND"]}),
                    {"OURS": pd.Timestamp("2019-01-01"), "TRIAD": pd.Timestamp("2019-01-01")}, ["OURS", "TRIAD"], "2019-01")
    return pd.concat([rA[rA.index < "2024-01-01"], rB[rB.index >= "2024-01-01"]])


def book5_daily(T: dict, days: pd.DatetimeIndex) -> pd.Series:
    """FOLLOWUP_BOOK5.md: the BOOK5 part of ref_daily without TRIAD (A rules before 2024, B rules from 2024)."""
    start = {"MODEL": pd.Timestamp("2018-01-01"), "$50": pd.Timestamp("2018-01-01"), "LEVELS": pd.Timestamp("2019-01-01"),
             "COMP": pd.Timestamp("2016-01-01"), "ZONES": T["ZONES"]["t"].min()}
    D = pd.DataFrame({n: d.groupby("t")["r"].sum().reindex(days, fill_value=0.0) for n, d in T.items()})
    b5 = equal_risk(D, start, OURS, "2024-01")
    oA = equal_risk(D, start, ["MODEL", "$50", "LEVELS", "COMP"], "2019-01")
    return pd.concat([oA[oA.index < "2024-01-01"], b5[b5.index >= "2024-01-01"]])


def ref_no_ttrend_daily(T: dict, days: pd.DatetimeIndex) -> pd.Series:
    """FOLLOWUP_REF_NO_TTREND.md: ref_daily with T_TREND taken out of TRIAD (B: T_LEVELS 1 + T_SWARM 0.25 from 2025; A: T_LEVELS)."""
    start = {"MODEL": pd.Timestamp("2018-01-01"), "$50": pd.Timestamp("2018-01-01"), "LEVELS": pd.Timestamp("2019-01-01"),
             "COMP": pd.Timestamp("2016-01-01"), "ZONES": T["ZONES"]["t"].min()}
    D = pd.DataFrame({n: d.groupby("t")["r"].sum().reindex(days, fill_value=0.0) for n, d in T.items()})
    b5 = equal_risk(D, start, OURS, "2024-01")
    tri = D["T_LEVELS"] + 0.25 * D["T_SWARM"]; tri[tri.index < "2025-01-01"] = 0.0
    rB = equal_risk(pd.DataFrame({"BOOK5": b5, "TRIAD": tri}), {"BOOK5": pd.Timestamp("2024-01-01"), "TRIAD": pd.Timestamp("2025-01-01")},
                    ["BOOK5", "TRIAD"], "2024-01")
    oA = equal_risk(D, start, ["MODEL", "$50", "LEVELS", "COMP"], "2019-01")
    rA = equal_risk(pd.DataFrame({"OURS": oA, "TRIAD": D["T_LEVELS"]}),
                    {"OURS": pd.Timestamp("2019-01-01"), "TRIAD": pd.Timestamp("2019-01-01")}, ["OURS", "TRIAD"], "2019-01")
    return pd.concat([rA[rA.index < "2024-01-01"], rB[rB.index >= "2024-01-01"]])


def zones_new(b: pd.DataFrame) -> pd.DataFrame:
    """zones_forward.run (LOCKED) computation on the given bars, without writing its report/model files."""
    tr, bz = zones_build(CONFIGS["v2"], "GOLD", bars=b.drop(columns=["atr"]).copy())
    tr = tr.sort_values("j").reset_index(drop=True)
    X = z_features(tr, bz); y = tr["r"].clip(-1.2, 5.0)
    tr["month"] = pd.to_datetime(tr["tday"]).dt.to_period("M")
    tr["exit_ns"] = bz.index.as_unit("ns").asi8[tr["xi"].to_numpy()]
    p = pd.Series(np.nan, index=tr.index); months = sorted(tr["month"].unique())
    import lightgbm as lgb
    for M in months:
        if M < months[0] + Z_W:
            continue
        trm = (tr["month"] >= M - Z_W) & (tr["month"] < M) & (tr["exit_ns"] < month_start_ns(M)); tem = tr["month"] == M
        if trm.sum() < 500 or not tem.any():
            continue
        p[tem] = lgb.train(Z_PARAMS, lgb.Dataset(X[trm], y[trm]), Z_ROUNDS).predict(X[tem])
    tr["pred"] = p
    h1 = bz["close"].resample("1h").last().dropna()
    tr["slope_h1"] = slope_at(h1, h1.index + pd.Timedelta(hours=1), 50, 6, tr["t_dec"])
    tr["keep"] = z_take(tr, ((tr["pred"] > Z_THR) & (tr["side"] * tr["slope_h1"] > 0)).to_numpy())
    k = tr[tr["keep"] & (tr["month"] >= pd.Period(Z_START))].copy()
    k["exit_time"] = bz.index[k["xi"].to_numpy()]
    return k


def ref_trades(b: pd.DataFrame, mode: str, fm: dict) -> tuple[dict, dict]:
    """History: trend_filter.trades on the saved files (days <= hist_end; TRIAD entries before the new-day start).
    New days: the runners. Returns (all trades per engine, new-day trades per engine)."""
    hist, _ = MODES[mode]; s0 = START_UTC[mode]; run = RUNS / mode
    H = saved_trades(b); idx = b.index
    new = {}
    M = fm["trades"]; M = M[M["t"] > hist]; keyM = set(zip(M["m"], M["side"]))
    new["MODEL"] = M[["pos", "side", "r", "t"]]
    r5 = FA.r50_partial(b, fm["families"]["r50_retouch"][["m", "side"]].drop_duplicates())
    r5 = r5.assign(pos=r5["m"] + 1, t=pd.to_datetime(b["tday"].to_numpy()[r5["m"].to_numpy() + 1]))
    r5 = r5[(r5["t"] > hist) & [x not in keyM for x in zip(r5["m"], r5["side"])]]
    new["$50"] = r5[["pos", "side", "r", "t"]]
    z = zones_new(b)
    z = pd.DataFrame({"pos": at(idx, z["t_dec"]) + 1, "side": z["side"].to_numpy(), "r": z["r"].to_numpy(),
                      "t": tday_of(b, z["t_dec"]).to_numpy(), "x": at(idx, z["exit_time"])})
    new["ZONES"] = z[z["t"] > hist]
    lv = pd.read_parquet(run / "ts_levels_p1.parquet")
    new["LEVELS"] = pd.DataFrame({"pos": at(idx, lv["entry_time"]), "side": lv["side"].to_numpy(), "r": lv["r"].to_numpy(),
                                  "t": tday_of(b, lv["entry_time"]).to_numpy()})
    c = fm["families"]["composite_macd"]
    c = c.assign(t=pd.to_datetime(b["tday"].to_numpy()[c["m"].to_numpy() + 1]))
    c = c[(c["t"] > hist) & [x not in keyM for x in zip(c["m"], c["side"])]]
    new["COMP"] = pd.DataFrame({"pos": c["m"].to_numpy() + 1, "side": c["side"].to_numpy(), "r": c["r"].to_numpy(), "t": c["t"].to_numpy()})
    tl = pd.read_parquet(run / "ts_t_levels.parquet")
    new["T_LEVELS"] = pd.DataFrame({"pos": at(idx, tl["t"]), "side": tl["side"].to_numpy(), "r": (tl["r"] * tl["u"]).to_numpy(), "t": nyd(tl["t"])})
    i5 = pd.read_parquet(run / "ts_t_trend.parquet")
    new["T_TREND"] = pd.DataFrame({"pos": at(idx, i5["entry_time"]), "side": i5["side"].to_numpy(), "r": i5["r_tp2"].to_numpy(), "t": nyd(i5["entry_time"])})
    af = pd.read_parquet(run / "ts_t_swarm.parquet"); af = af[af["entry_time"] >= s0]
    new["T_SWARM"] = pd.DataFrame({"pos": at(idx, af["entry_time"]), "side": af["side"].to_numpy(), "r": af["r"].to_numpy(), "t": nyd(af["entry_time"])})
    out = {}
    for n in H:
        h = H[n]
        h = h[idx[h["pos"].to_numpy()] < s0] if n in TRI else h[h["t"] <= hist]
        d = new[n][new[n]["pos"] >= 0].copy(); d["t"] = pd.to_datetime(d["t"]); new[n] = d.reset_index(drop=True)
        out[n] = pd.concat([h[["pos", "side", "r", "t"]], d[["pos", "side", "r", "t"]]], ignore_index=True)
    return out, new


# ---------------------------------------------------------------- AMEND7 (3 family engines)
def labels_new(b: pd.DataFrame, T: pd.DataFrame, nh: int, Y: int) -> pd.DataFrame:
    """unified_stage1 labels (year-Y targets, ladder exits e1/e2, y1) for the new rows (tid >= nh)."""
    tg = pd.read_parquet(DEST / "stage1_targets.parquet"); tg = tg[tg["Y"] == Y]
    X = T.iloc[nh:]
    m = X[["family"]].merge(tg[["family", "tp1", "tp2", "tp3"]], on="family", how="left")
    o, h, l, c = (b[x].to_numpy(np.float64) for x in ("open", "high", "low", "close"))
    raw = b["spread"].to_numpy(np.float64) * costs()["point"]; k = TRIAD_COST
    args = (o, h, l, c, raw, X["pos"].to_numpy(np.int64), X["side"].to_numpy(np.int64), X["sl_dist"].to_numpy(np.float64),
            X["force"].to_numpy(np.int64), m["tp1"].to_numpy(np.float64), m["tp2"].to_numpy(np.float64), m["tp3"].to_numpy(np.float64))
    r1, y1, _, _ = ladder(*args, np.zeros(len(X), np.bool_), k["spread_add"], k["min_spread"], k["slip_mkt"], k["slip_stop"], k["comm"])
    r2, _, _, _ = ladder(*args, np.ones(len(X), np.bool_), k["spread_add"], k["min_spread"], k["slip_mkt"], k["slip_stop"], k["comm"])
    return pd.DataFrame({"tid": np.arange(nh, len(T)), "Y": Y, "r_e1": r1, "r_e2": r2, "y1": y1})


def spec_2026(T: pd.DataFrame, new_lab: pd.DataFrame, Y: int = 2026):
    """unified_stage3.spec_for_year(T, Y) with the new rows' labels added (same columns, same rules)."""
    n = len(T)
    L = pd.read_parquet(DEST / "stage1_labels.parquet", filters=[("Y", "=", Y)])
    L = pd.concat([L[L["tid"] < new_lab["tid"].min()], new_lab[L.columns.intersection(new_lab.columns)]], ignore_index=True)
    tg = pd.read_parquet(DEST / "stage1_targets.parquet"); tg = tg[tg["Y"] == Y].set_index("family")
    ch = pd.read_csv(DEST / "stage1_exit_choice.csv"); ch = ch[ch["Y"] == Y].set_index("family")["exit"]
    L = L.set_index("tid").reindex(np.arange(n))
    ex = T["family"].map(ch).fillna("e0").to_numpy()
    yR = np.select([ex == "e1", ex == "e2"], [L["r_e1"].to_numpy(), L["r_e2"].to_numpy()], T["r_e0"].to_numpy())
    y1 = L["y1"].to_numpy()
    extra = pd.DataFrame({"tp1": T["family"].map(tg["tp1"]).to_numpy(), "tp2": T["family"].map(tg["tp2"]).to_numpy(),
                          "tp3": T["family"].map(tg["tp3"]).to_numpy(), "exit_code": pd.Series(ex).map(EXIT_CODE).to_numpy()})
    return yR, y1, extra


def amend7(b: pd.DataFrame, AD: dict, hist: str, days: pd.DatetimeIndex) -> dict:
    T = AD["T"].copy(); nh = int((pd.to_datetime(T["t"]) <= pd.Timestamp(hist)).sum())
    T["t"] = pd.to_datetime(T["t"])
    assert (T["t"].iloc[nh:].dt.year == 2026).all(), "new rows outside 2026 need that year's stage-1 spec"
    F = pd.read_parquet(DEST / "features.parquet")
    F = pd.concat([F.iloc[:nh], AD["X"].iloc[nh:][F.columns]], ignore_index=True)
    lab = labels_new(b, T, nh, 2026)
    yR, y1, extra = spec_2026(T, lab)
    T["w_opp"] = 1.0 / T["cid"].map(T["cid"].value_counts()).to_numpy()
    # realised R = chosen-exit R of the trade's year (all history years from the saved spec, 2026 with new labels)
    from .unified_stage4 import realised
    rr = realised(T.iloc[:nh].copy()); T["rr"] = np.r_[rr, yR[nh:]]
    T["w"] = class_weight(T); T["engine"] = T["family"]
    X = pd.concat([F, extra], axis=1)
    old = pd.read_parquet(DEST / "amend4_scores.parquet"); old = old[old["tid"] < nh]
    force_t = b.index[np.minimum(T["force"].to_numpy(), len(b) - 1)]
    months = sorted(set(T["t"].iloc[nh:].dt.to_period("M")))
    out, chk = [old], {}
    for M in months:
        C = M.start_time
        tr = (T["t"] < C).to_numpy() & (force_t < C.tz_localize("UTC")) & np.isfinite(yR) & ~pd.isna(y1)
        te = ((T["t"] >= C) & (T["t"] < C + pd.DateOffset(months=1))).to_numpy()
        for f in FAMS:
            m = (T["family"] == f).to_numpy(); a, e = tr & m, te & m
            if e.sum() == 0 or a.sum() < 500:
                continue
            s, p = fit_predict(X[a], yR[a], y1[a].astype(int), T["w_opp"].to_numpy()[a], X[e])
            tid = np.flatnonzero(e); h = tid < nh
            if h.any():
                sv = old.drop_duplicates("tid", keep="last").set_index("tid")["score"].reindex(tid[h]).to_numpy()
                chk[(f, str(M))] = float(np.nanmax(np.abs(sv - s[h])))
            out.append(pd.DataFrame({"tid": tid[~h], "cut": C, "score": s[~h], "p1": p[~h]}))
        print("AMEND7 scores", M, flush=True)
    S = pd.concat(out, ignore_index=True)
    fam_of = T.loc[S["tid"], "family"].to_numpy()
    P = pd.concat([select_run(T, S[fam_of == f], q_fixed=Q, p1_floor=False)[0].assign(engine=f) for f in FAMS])
    P = P.assign(wr=P["w"] * P["rr"])
    D = pd.DataFrame({f: P[P["engine"] == f].groupby("t")["wr"].sum().reindex(days, fill_value=0.0) for f in FAMS})
    return {"T": T, "P": P, "D": D, "three": eq_risk(D), "chk": chk}


# ---------------------------------------------------------------- K3
def k3(b: pd.DataFrame, R: dict, A: pd.DataFrame, days: pd.DatetimeIndex) -> tuple[pd.DataFrame, pd.DataFrame]:
    """SETTING_BOOK_PLAN (setting_book.build) at K3 | 2nd none | cap none: with no cap the exits play no part."""
    Rr = pd.concat([d.assign(fam=FAM.get(n, n), src=0, eng=n) for n, d in R.items()], ignore_index=True)[["pos", "side", "r", "t", "fam", "src", "eng"]]
    Aa = A.assign(src=1)[["pos", "side", "r", "t", "fam", "src", "eng"]]
    U = pd.concat([Rr, Aa], ignore_index=True); U["t"] = pd.to_datetime(U["t"])
    U = U[(U["t"] >= days[0]) & (U["t"] <= days[-1])]
    U = U.sort_values(["side", "pos", "src", "fam"], kind="stable").reset_index(drop=True); U["ord"] = np.arange(len(U))
    ns = b.index.as_unit("ns").asi8; o = b["open"].to_numpy(); atr = b["atr"].to_numpy(); p = U["pos"].to_numpy()
    cid = np.empty(len(U), np.int64)
    for s in (-1, 1):
        i = np.flatnonzero(U["side"].to_numpy() == s)
        cid[i] = _cluster(ns[p[i]], o[p[i]], atr[p[i]], np.zeros(len(i), np.int64), 30 * 60 * 10**9, 0.5) + (0 if s < 0 else 10**9)
    U["cid"] = cid
    U["first_fam"] = ~U.duplicated(["cid", "fam"]); U["dist"] = U.groupby("cid")["first_fam"].cumsum()
    E = U[U["first_fam"] & (U["dist"] == 3)].sort_values(["pos", "side", "ord"], kind="stable").assign(w=1.0)
    return E, U


# ---------------------------------------------------------------- scorecard
def card(x: pd.Series, n: pd.Series | None = None, r: pd.Series | None = None) -> dict:
    vol = x.std(); eq = x.cumsum()
    out = {"days": len(x), "sharpe": x.mean() / vol * np.sqrt(252) if vol > 0 else np.nan, "total": x.sum(),
           "win_days%": 100 * (x[x != 0] > 0).mean() if (x != 0).any() else np.nan,
           "maxDD": (eq - eq.cummax().clip(lower=0)).min(), "maxDD/vol_d": (eq - eq.cummax().clip(lower=0)).min() / vol if vol > 0 else np.nan}
    if n is not None:
        out["trades/day"] = n.mean()
    if r is not None:
        out["R/trade"] = r.mean()
    return out


def books(b: pd.DataFrame, mode: str, key: str | None) -> dict:
    hist, last = MODES[mode]
    days = pd.bdate_range("2018-01-01", last)
    t0 = time.time(); say = lambda s: print(f"[{mode}] {s} ({time.time() - t0:.0f}s)", flush=True)   # noqa: E731
    months = list(pd.period_range(pd.Timestamp(hist) + pd.Timedelta(days=1), last, freq="M"))
    fm = FM.run(b, months, hist); say("MODEL chain")
    R, Rnew = ref_trades(b, mode, fm); say("REF engines: " + str({n: len(d) for n, d in Rnew.items()}))
    ref = ref_daily(R, days)
    AD = FA.run(b, hist, RUNS / mode, f"{mode}_adapt", pd.bdate_range("2020-01-01", last), fm=fm); say("ADAPT")
    Ah = pd.read_parquet(SUB / "adapt_trades_diag.parquet"); Ah = Ah[Ah["t"] <= hist]
    An = AD["trades"]; An = An[An["t"] > hist]
    A = pd.concat([Ah, An[[c for c in An.columns if c in Ah.columns]]], ignore_index=True)
    A7 = amend7(b, AD, hist, days); say("AMEND7")
    E, U = k3(b, R, A, pd.bdate_range("2021-07-01", last)); say("K3")
    return {"R": R, "Rnew": Rnew, "ref": ref, "AD": AD, "A": A, "A7": A7, "E": E, "U": U, "days": days, "hist": hist, "last": last}


def scorecard(B: dict, mode: str) -> pd.DataFrame:
    nd = pd.bdate_range(pd.Timestamp(B["hist"]) + pd.Timedelta(days=1), B["last"])
    w = lambda s: s.reindex(nd, fill_value=0.0)                                   # noqa: E731
    Rall = pd.concat([d.assign(eng=n) for n, d in B["R"].items()]); Rall = Rall[Rall["t"].isin(nd)]
    A = B["A"][B["A"]["t"].isin(nd)]; E = B["E"][B["E"]["t"].isin(nd)]
    P = B["A7"]["P"]; P = P[P["t"].isin(nd)]
    three = B["A7"]["three"]; both = combine(B["ref"], three, S_AMEND7)
    rows = [{"book": "REF (BOOK5+TRIAD)", **card(w(B["ref"]), Rall.groupby("t").size().reindex(nd, fill_value=0), Rall["r"])},
            {"book": "BOOK5 alone (follow-up only)", **card(w(book5_daily(B["R"], B["days"])))},
            {"book": "REF without T_TREND (follow-up only)", **card(w(ref_no_ttrend_daily(B["R"], B["days"])))},
            {"book": "AMEND7: REF + 3 engines (s=0.2)", **card(w(both))},
            {"book": "AMEND7: 3 engines alone", **card(w(three), P.groupby("t").size().reindex(nd, fill_value=0), P["rr"])},
            {"book": "ADAPT", **card(w(A.groupby("t")["wr"].sum()), A.groupby("t").size().reindex(nd, fill_value=0), A["r"])},
            {"book": "K3", **card(w(E.groupby("t")["r"].sum()), E.groupby("t").size().reindex(nd, fill_value=0), E["r"])}]
    # luck: K3 vs random same count from that day's universe; 3 engines vs random inside (20 seeds)
    U = B["U"]; G = {t: g["r"].to_numpy() for t, g in U[U["t"].isin(nd)].groupby("t")}
    n = E.groupby("t").size().reindex(nd, fill_value=0); rng = np.random.default_rng(0); kr = []
    for _ in range(20):
        rb = pd.Series({t: rng.choice(G[t], size=min(int(k), len(G[t])), replace=False).sum() if k and t in G else 0.0 for t, k in n.items()})
        kr.append(card(rb.reindex(nd, fill_value=0.0))["sharpe"])
    s_k3 = rows[-1]["sharpe"]
    rows.append({"book": f"K3 luck: random same count median (beats K3 {int(np.sum(np.array(kr) >= s_k3))}/20)", "sharpe": float(np.median(kr))})
    T7 = B["A7"]["T"]; r3, rb3 = [], []
    for sd in range(20):
        Pr = random_inside(T7, B["A7"]["P"], sd).assign(wr=lambda d: d["w"] * d["rr"])
        Dr = pd.DataFrame({f: Pr[Pr["engine"] == f].groupby("t")["wr"].sum().reindex(B["days"], fill_value=0.0) for f in FAMS})
        t3 = eq_risk(Dr); r3.append(card(w(t3))["sharpe"]); rb3.append(card(w(combine(B["ref"], t3, S_AMEND7)))["sharpe"])
    rows.append({"book": f"AMEND7 luck: 3 random-inside median (beats 3 engines {int(np.sum(np.array(r3) >= rows[4]['sharpe']))}/20)",
                 "sharpe": float(np.median(r3))})
    rows.append({"book": f"AMEND7 luck: REF + 3 random-inside median (beats REF+3 {int(np.sum(np.array(rb3) >= rows[3]['sharpe']))}/20)",
                 "sharpe": float(np.median(rb3))})
    S = pd.DataFrame(rows)
    def light(r):                                                    # FORWARD_JUDGE.md (frozen before the opening)
        if r["book"] not in JUDGE_RED:
            return ""
        if not np.isfinite(r["sharpe"]) or (r.get("trades/day", 1) == 0):
            return "RED (no trades)"
        if r["sharpe"] < JUDGE_RED[r["book"]]:
            return f"RED (< {JUDGE_RED[r['book']]})"
        return "GREEN" if r["total"] > 0 else f"YELLOW (>= {JUDGE_RED[r['book']]})"
    S["light"] = S.apply(light, axis=1)
    S.to_csv(REPORTS / f"fwd_scorecard_{mode}.csv", index=False)
    return S


# ---------------------------------------------------------------- checks
def repro() -> None:
    """The stage-5 pieces on the saved tables give the published numbers."""
    L = []; say = lambda s: (print(s, flush=True), L.append(s))     # noqa: E731
    b = load_bars(); days = pd.bdate_range("2018-01-01", "2026-11-05")
    T = saved_trades(b)
    ref = ref_daily(T, days); sv = pd.read_parquet(REPORTS / "unified_reference_daily.parquet")["R"]
    say(f"REF daily vs unified_reference_daily: max |diff| {np.abs(ref - sv.reindex(ref.index)).max():.1e}")
    P = pd.read_parquet(DEST / "amend4_selected.parquet").assign(wr=lambda d: d["w"] * d["rr"])
    D = pd.DataFrame({f: P[P["engine"] == f].groupby("t")["wr"].sum().reindex(days, fill_value=0.0) for f in FAMS})
    both = combine(ref, eq_risk(D), S_AMEND7); x = both["2025-07-01":"2026-11-05"]; y = both["2024-01-01":"2025-06-30"]
    W6 = pd.read_csv(REPORTS / "unified_amend6_weights.csv").set_index("choice")
    say(f"AMEND7 Sharpe 2024-01..2025-06 {y.mean() / y.std() * np.sqrt(252):.4f} (saved {W6.loc['s=0.2', '2024-01..2025-06 sharpe']:.4f}), "
        f"2025-07..2026-11 {x.mean() / x.std() * np.sqrt(252):.4f} (saved {W6.loc['s=0.2', '2025-07..2026-11 sharpe']:.4f})")
    A = pd.read_parquet(SUB / "adapt_trades_diag.parquet")
    dk = pd.bdate_range("2021-07-01", "2026-11-05")
    E, _ = k3(b, T, A, dk)
    k = E.groupby("t")["r"].sum().reindex(dk, fill_value=0.0)
    O = pd.read_csv(REPORTS / "setting_book.csv"); O = O[O["variant"] == "K3 | 2nd none | cap None"].set_index("window")
    for wn, (a, z) in {"DEV": ("2021-07-01", "2025-06-30"), "TEST(info)": ("2025-07-01", "2026-11-05")}.items():
        x = k[a:z]; e = E[(E["t"] >= a) & (E["t"] <= z)]
        say(f"K3 {wn}: Sharpe {x.mean() / x.std() * np.sqrt(252):.4f} (saved {O.loc[wn, 'sharpe']:.4f}), R/trade {e['r'].mean():.4f} "
            f"(saved {O.loc[wn, 'R/trade']:.4f}), trades/day {len(e) / len(x):.4f} (saved {O.loc[wn, 'trades/day']:.4f})")
    (REPORTS / "fwd_run_repro.txt").write_text("\n".join(L), encoding="utf-8")


def pseudo_check(B: dict) -> list[str]:
    """New days 2026-10-06..11-05 built by the runners vs the saved research books."""
    L = []; hist, last = MODES["pseudo"]; nd = pd.bdate_range("2026-10-06", last)
    S = saved_trades(B["b"])
    def cmpt(a, z, k=("pos", "side")):
        k = list(k); a = a.assign(_n=a.groupby(k).cumcount()); z = z.assign(_n=z.groupby(k).cumcount())
        m = a.merge(z, on=k + ["_n"], how="outer", indicator=True, suffixes=("", "_2")); v = m["_merge"].value_counts().to_dict()
        bt = m[m["_merge"] == "both"]
        return (f"{len(a)} vs {len(z)} | both {v.get('both', 0)} only-saved {v.get('left_only', 0)} only-runner {v.get('right_only', 0)}"
                f" | max |dr| {np.abs(bt['r'] - bt['r_2']).max() if len(bt) else 0:.1e} | sum R {a['r'].sum():+.2f} vs {z['r'].sum():+.2f}")
    s0 = START_UTC["pseudo"]; idx = B["b"].index
    for n in S:
        a = S[n]; a = a[(idx[a["pos"].to_numpy()] >= s0) & (a["t"] <= last)] if n in TRI else a[a["t"] > hist]   # saved TRIAD books run past 11-05
        z = B["Rnew"][n]
        L.append(f"REF {n:8s}: {cmpt(a, z)}")
    ref_s = pd.read_parquet(REPORTS / "unified_reference_daily.parquet")["R"].reindex(nd, fill_value=0.0)
    ref_n = B["ref"].reindex(nd, fill_value=0.0)
    L.append(f"REF daily 2026-10-06..11-05: sum saved {ref_s.sum():+.2f} runner {ref_n.sum():+.2f}, corr {np.corrcoef(ref_s, ref_n)[0, 1]:.3f}")
    P0 = pd.read_parquet(DEST / "amend4_selected.parquet"); P0 = P0[P0["t"] > hist]; P1 = B["A7"]["P"]; P1 = P1[P1["t"] > hist]
    L.append(f"AMEND7 3-engine selections: {cmpt(P0.assign(r=P0['rr']), P1.assign(r=P1['rr']), ('pos', 'side', 'engine'))}")
    L.append(f"AMEND7 history-row scores re-trained: worst |diff| {max(B['A7']['chk'].values()) if B['A7']['chk'] else float('nan'):.1e}")
    A0 = pd.read_parquet(SUB / "adapt_trades_diag.parquet"); A0 = A0[A0["t"] > hist]; A1 = B["A"][B["A"]["t"] > hist]
    L.append(f"ADAPT trades: {cmpt(A0, A1, ('pos', 'side', 'eng'))} | sum wR {A0['wr'].sum():+.2f} vs {A1['wr'].sum():+.2f}")
    E0, _ = k3(B["b"], S, pd.read_parquet(SUB / "adapt_trades_diag.parquet"), pd.bdate_range("2021-07-01", last))
    E0 = E0[E0["t"] > hist]; E1 = B["E"][B["E"]["t"] > hist]
    L.append(f"K3 entries: {cmpt(E0, E1, ('pos', 'side'))}")
    return L


def main() -> None:
    mode = sys.argv[1]
    if mode == "repro":
        repro(); return
    key = sys.argv[2] if len(sys.argv) > 2 else None
    bad = fingerprints()
    print("fingerprints:", "all match" if not bad else bad, flush=True)
    if mode == "forward":
        if key != "OPEN-FORWARD":
            raise PermissionError("FORWARD opens only with the owner's go-ahead")
        if bad:
            raise SystemExit("a frozen file changed: not running FORWARD")
        from . import fwd_cands
        short = driver_gaps(key)
        if short:
            raise SystemExit(f"driver M1 data ends before the FORWARD end (X6 families need it): {short}")
        from .fwd_data import FWD_PARQ, build_forward_parquet
        if not FWD_PARQ.exists():
            build_forward_parquet(key)
        fwd_cands.set_forward(key)
    b = load_bars(forward_key=key if mode == "forward" else None)
    B = books(b, mode, key); B["b"] = b
    S = scorecard(B, mode)
    pd.set_option("display.width", 240)
    L = [f"FORWARD scorecard ({mode}): new days {pd.Timestamp(B['hist']) + pd.Timedelta(days=1):%Y-%m-%d} .. {B['last']}",
         "fingerprints: " + ("all match" if not bad else "; ".join(bad)), "", S.round(3).to_string(index=False)]
    both = combine(B["ref"], B["A7"]["three"], S_AMEND7)
    mon = {"REF": B["ref"], "BOOK5": book5_daily(B["R"], B["days"]), "REF-TT": ref_no_ttrend_daily(B["R"], B["days"]), "AMEND7": both, "ADAPT": B["A"].groupby("t")["wr"].sum().reindex(B["days"], fill_value=0.0),
           "K3": B["E"].groupby("t")["r"].sum().reindex(B["days"], fill_value=0.0)}
    L += ["", "calendar months (FORWARD_JUDGE month rule; the last month is partial):"]
    for n, x in mon.items():
        x = x[x.index >= pd.Timestamp(B["hist"]) - pd.offsets.MonthBegin(1)]
        L.append(f"  {n:7s} " + "  ".join(f"{p}: {v:+.2f}" for p, v in x.groupby(x.index.to_period("M")).sum().items()))
    if mode == "pseudo":
        L += ["", "pseudo-forward vs the saved research books:"] + pseudo_check(B)
    txt = "\n".join(L); print(txt)
    (REPORTS / f"fwd_scorecard_{mode}.txt").write_text(txt, encoding="utf-8")


if __name__ == "__main__":
    main()
