"""Richness of statistical events vs hour-matched random moments (spec: gold_ai/plans/EVENTS_RICHNESS_SPEC.md).

Descriptive only, NY trading days 2019-2023. Same shapes, simulator, matching and metrics as oracle_fair.
Contiguity is required for the move windows of each event (1, 60, 15, 30, 5, 15 bars); baseline statistics
(s1 over 240 bars, tick-volume mean over 240, cross std over 1440) use rolling windows with min_periods.
Run: python -m gold_ai.experiments.events_richness -> gold_ai/reports/events_richness.txt, .json
"""
from __future__ import annotations

import contextlib
import io
import json
import time

import numpy as np
import pandas as pd

from ..data.bars import asof, load_m1
from ..features import cross
from ..labeling.barriers import arrays
from ..labeling.sampler import atr_m15, prepare_bars
from ..registry import git_commit, log_run, verify
from ..settings import PKG, REPORTS, costs
from .e2_metrics import block_boot_ci
from .oracle_fair import MIN_NS, SHAPES, TD, both_sides, label_moments, moments, oracle_days, value_stats

SPEC = PKG / "plans" / "EVENTS_RICHNESS_SPEC.md"
EVENTS = ("SHOCK1", "RARE60", "RANGE15", "VOLJUMP", "TVSURGE", "XSILVER", "XDXY")
KS = (1, 3, 5)
DRAWS = 20
COOL = 15                       # minutes


def _lag(x: np.ndarray, k: int) -> np.ndarray:
    return np.r_[np.full(k, np.nan), x[:-k]]


def _z(x: pd.Series, n: int) -> np.ndarray:
    sd = x.diff().rolling(1440, min_periods=720).std()
    return ((x - x.shift(n)) / (sd * np.sqrt(n))).to_numpy()


def detect(b: pd.DataFrame, drivers: dict | None = None) -> dict:
    """Returns {event: (i positions, dir)} after the 15-minute cool-down. b: prepare_bars output."""
    t = b.index.as_unit("ns").asi8
    n = len(b)
    c, h, l = (b[x].to_numpy(np.float64) for x in ("close", "high", "low"))
    tv = b["tick_volume"].to_numpy(np.float64)

    def cont(k):
        ok = np.zeros(n, bool)
        ok[k:] = (t[k:] - t[:-k]) == k * MIN_NS
        return ok

    r1 = np.r_[np.nan, np.diff(c)]
    s1 = pd.Series(r1).rolling(240, min_periods=200).std().shift(1).to_numpy()
    sig15 = asof(b.index + TD, atr_m15(b), ["atr"])["atr"].to_numpy()
    d60, d15, d30, d5 = c - _lag(c, 60), c - _lag(c, 15), c - _lag(c, 30), c - _lag(c, 5)
    rng15 = pd.Series(h).rolling(15).max().to_numpy() - pd.Series(l).rolling(15).min().to_numpy()
    sd30 = pd.Series(r1).rolling(30).std().to_numpy()
    sdb = pd.Series(r1).rolling(240, min_periods=200).std().shift(30).to_numpy()
    tv5 = pd.Series(tv).rolling(5).sum().to_numpy()
    tvb = pd.Series(tv).rolling(240, min_periods=200).mean().shift(5).to_numpy()
    load = (lambda s: drivers[s]) if drivers is not None else cross.load_close
    grid = b.index.as_unit("ns")
    gold = pd.Series(c, index=grid)
    zg = _z(gold, 15)
    zs = _z(cross.on_grid(load(cross.SYMBOLS["silver"]), grid), 15)
    zd = _z(cross.on_grid(load(cross.SYMBOLS["dxy"]), grid), 15)
    with np.errstate(invalid="ignore", divide="ignore"):
        raw = {
            "SHOCK1": (np.abs(r1) >= 4 * s1) & cont(1), "RARE60": (np.abs(d60) >= 3 * s1 * np.sqrt(60)) & cont(60),
            "RANGE15": (rng15 >= 2 * sig15) & cont(15), "VOLJUMP": (sd30 / sdb >= 2.5) & cont(30),
            "TVSURGE": (tv5 / (5 * tvb) >= 3) & cont(5),
            "XSILVER": (np.abs(zg - zs) >= 3) & cont(15), "XDXY": (np.abs(zg + zd) >= 3) & cont(15)}
        dirs = {"SHOCK1": np.sign(r1), "RARE60": np.sign(d60), "RANGE15": np.sign(d15), "VOLJUMP": np.sign(d30),
                "TVSURGE": np.sign(d5), "XSILVER": -np.sign(zg - zs), "XDXY": -np.sign(zg + zd)}
    out = {}
    for k in EVENTS:
        idx = np.flatnonzero(np.nan_to_num(raw[k], nan=0).astype(bool) & (np.nan_to_num(dirs[k]) != 0))
        keep, last = [], -(2**62)
        for q in idx:
            if t[q] - last >= COOL * MIN_NS:
                keep.append(q)
                last = t[q]
        keep = np.array(keep, np.int64)
        out[k] = (keep, dirs[k][keep].astype(np.int8))
    return out


def measure(name, FM, dirs, GM, LG, arr, comm, tmin, gidx, with_dir=True) -> dict:
    LF = label_moments(arr, FM, comm)
    fcell = FM.groupby(["tday", "hour"]).size()
    draws = []
    for s in range(DRAWS):
        rng = np.random.default_rng(s)
        draws.append(np.concatenate([rng.choice(gidx[k], m, replace=len(gidx[k]) < m)
                                     for k, m in fcell.items() if k in gidx]))
    fkeep = FM.set_index(["tday", "hour"]).index.isin(list(gidx.keys()))
    ndays = FM["tday"].nunique()
    res = {"moments": int(len(FM)), "per_day": float(len(FM) / max(1, GM["tday"].nunique())), "days_with": int(ndays)}
    for sh in SHAPES:
        lf, lg = LF[sh], LG[sh]
        A = {}
        for yr in [None, *range(2019, 2024)]:
            fm = fkeep & ((FM["year"] == yr).to_numpy() if yr else True)
            fa = value_stats(lf["rn"][fm], lf["rg"][fm]) if fm.sum() else None
            rr = []
            for d in draws:
                msk = (GM["year"].to_numpy()[d] == yr) if yr else np.ones(len(d), bool)
                if msk.sum():
                    rr.append(value_stats(lg["rn"][d][msk], lg["rg"][d][msk]))
            if fa is None or not rr:
                continue
            ra = {k: float(np.mean([x[k] for x in rr])) for k in fa}
            A[yr or "all"] = {"EV": fa, "RND": ra, "diff_best_dir": fa["best_dir_net"] - ra["best_dir_net"]}
        # B. direction of the triggering move
        B = None
        if with_dir:
            ok = np.isfinite(lf["rn"]).all(1)
            col = np.where(dirs == 1, 0, 1)
            rows = np.flatnonzero(ok)
            own = lf["rn"][rows, col[rows]]
            opp = lf["rn"][rows, 1 - col[rows]]
            df = pd.DataFrame({"tday": FM["tday"].to_numpy()[rows], "year": FM["year"].to_numpy()[rows],
                               "own": own, "opp": opp, "diff": own - opp})
            dd = df.groupby("tday")["diff"].mean()
            B = {"trades": int(len(df)), "own_net": float(df.own.mean()), "opp_net": float(df.opp.mean()),
                 "diff": float(df["diff"].mean()), "ci95": block_boot_ci(dd.to_numpy()),
                 "diff_by_year": df.groupby("year")["diff"].mean().round(4).to_dict()}
        # C. daily oracle
        frow = np.flatnonzero(fkeep)
        ev = oracle_days(*both_sides(FM, lf, tmin, frow))
        rd = [oracle_days(*both_sides(GM, lg, tmin, d)) for d in draws]
        days = pd.DatetimeIndex(sorted(set(ev.index).union(*[set(x.index) for x in rd])))
        ev = ev.reindex(days, fill_value=0.0)
        rnd = sum(x.reindex(days, fill_value=0.0) for x in rd) / DRAWS
        C = {}
        for K in KS:
            dk = ev[f"noovl_K{K}"] - rnd[f"noovl_K{K}"]
            C[K] = {"EV": float(ev[f"noovl_K{K}"].mean()), "RND": float(rnd[f"noovl_K{K}"].mean()),
                    "diff": float(dk.mean()), "ci95": block_boot_ci(dk.to_numpy())}
        res[sh] = {"A": A, "B": B, "C": C}
    # reading (spec section 4)
    kk = 5 if res["per_day"] >= 5 else max(k for k in KS if k <= max(1, res["per_day"]))
    richer = all(sh in res and "all" in res[sh]["A"] and res[sh]["A"]["all"]["diff_best_dir"] > 0
                 and res[sh]["C"][kk]["diff"] > 0
                 and sum(res[sh]["A"][y]["diff_best_dir"] > 0 for y in range(2019, 2024) if y in res[sh]["A"]) >= 4
                 for sh in SHAPES)
    info, sign = False, 0
    if with_dir:
        for sh in SHAPES:
            B = res[sh]["B"]
            lo, hi = B["ci95"]
            s = 1 if lo > 0 else (-1 if hi < 0 else 0)
            if s and sum(np.sign(v) == s for v in B["diff_by_year"].values()) >= 4:
                info, sign = True, s
    res["reading"] = {"K_used": kk, "richer": bool(richer), "direction_informative": bool(info),
                      "direction_sign": "continuation" if sign > 0 else ("reversal" if sign < 0 else "none"),
                      "too_rare": bool(res["per_day"] < 0.5)}
    return res


def main() -> None:
    t0 = time.time()
    spec_sha = verify(SPEC)
    log_run("EVENTS_RICHNESS", "started", spec=spec_sha[:12], commit=git_commit())
    c = costs()
    comm = c["commission_lot_rt"] / c["contract_oz"]
    b = prepare_bars(load_m1())
    arr = arrays(b)
    tmin = arr["t"]
    atr = atr_m15(b)
    G0 = pd.read_parquet(PKG / "datasets" / "labels_v1" / "decisions.parquet", columns=["i", "sigma15"])
    GM = moments(b, G0["i"].to_numpy(), G0["sigma15"].to_numpy(np.float64))
    LG = label_moments(arr, GM, comm)
    gidx = GM.groupby(["tday", "hour"]).indices
    ev = detect(b)
    print(f"detected ({time.time() - t0:.0f}s): " + ", ".join(f"{k} {len(v[0]):,}" for k, v in ev.items()), flush=True)
    sigall = asof(b.index + TD, atr, ["atr"])["atr"].to_numpy()

    R = {}
    allm = []
    for k in EVENTS:
        i, d = ev[k]
        FM = moments(b, i, sigall[i])
        dmap = pd.Series(d, index=i)
        dirs = dmap.reindex(FM["i"]).to_numpy()
        allm.append(FM["i"].to_numpy())
        R[k] = measure(k, FM, dirs, GM, LG, arr, comm, tmin, gidx)
        print(f"{k}: {R[k]['reading']} ({time.time() - t0:.0f}s)", flush=True)
    iu = np.unique(np.concatenate(allm))
    FM = moments(b, iu, sigall[iu])
    R["ANY"] = measure("ANY", FM, None, GM, LG, arr, comm, tmin, gidx, with_dir=False)

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        pd.set_option("display.width", 220)
        print(f"Statistical events richness (descriptive). spec sha {spec_sha[:12]}, commit {git_commit()[:12]}. "
              f"NY days 2019-2023. Grid moments {len(GM):,}.")
        for sh in SHAPES:
            rows = []
            for k, r in R.items():
                a = r[sh]["A"].get("all")
                bb = r[sh]["B"]
                kk = r["reading"]["K_used"]
                rows.append({"event": k, "per_day": r["per_day"], "moments": r["moments"],
                             "EV best_dir": a["EV"]["best_dir_net"] if a else np.nan,
                             "RND best_dir": a["RND"]["best_dir_net"] if a else np.nan,
                             "A diff": a["diff_best_dir"] if a else np.nan,
                             "A years>0": sum(r[sh]["A"][y]["diff_best_dir"] > 0 for y in range(2019, 2024)
                                              if y in r[sh]["A"]),
                             "EV sd": a["EV"]["sd_gross"] if a else np.nan, "RND sd": a["RND"]["sd_gross"] if a else np.nan,
                             "EV |g|>=1": a["EV"]["share_|gross|>=1"] if a else np.nan,
                             "RND |g|>=1": a["RND"]["share_|gross|>=1"] if a else np.nan,
                             f"C diff (K)": f"{r[sh]['C'][kk]['diff']:+.4f} (K{kk})",
                             "C ci95": tuple(round(x, 4) for x in r[sh]["C"][kk]["ci95"]),
                             "B own": bb["own_net"] if bb else np.nan, "B opp": bb["opp_net"] if bb else np.nan,
                             "B diff": bb["diff"] if bb else np.nan,
                             "B ci95": tuple(round(x, 4) for x in bb["ci95"]) if bb else None})
            print(f"\n======== shape {sh} ({SHAPES[sh]})")
            print(pd.DataFrame(rows).set_index("event").round(4).to_string())
            print("\n  A diff (event - matched random, best_dir_net) by year:")
            print(pd.DataFrame({k: {y: r[sh]["A"][y]["diff_best_dir"] for y in range(2019, 2024) if y in r[sh]["A"]}
                                for k, r in R.items()}).T.round(4).to_string())
            print("\n  B diff (dir - opposite, net) by year:")
            print(pd.DataFrame({k: r[sh]["B"]["diff_by_year"] for k, r in R.items() if r[sh]["B"]}).T.round(4).to_string())
            print("\n  C oracle noovl, event - random, K=1/3/5:")
            print(pd.DataFrame({k: {f"K{K}": f"{r[sh]['C'][K]['diff']:+.3f} ({r[sh]['C'][K]['ci95'][0]:+.3f},"
                                              f"{r[sh]['C'][K]['ci95'][1]:+.3f})" for K in KS}
                                for k, r in R.items()}).T.to_string())
        print("\nREADING (spec section 4):")
        for k, r in R.items():
            print(f"  {k}: {r['reading']}")
        print(f"seconds={time.time() - t0:.0f}")
    text = buf.getvalue()
    (REPORTS / "events_richness.txt").write_text(text, encoding="utf-8")
    (REPORTS / "events_richness.json").write_text(json.dumps({"spec_sha256": spec_sha, "commit": git_commit(), **R},
                                                             indent=2, default=str), encoding="utf-8")
    log_run("EVENTS_RICHNESS", "ok", spec=spec_sha[:12],
            richer=[k for k, r in R.items() if r["reading"]["richer"]],
            informative=[k for k, r in R.items() if r["reading"]["direction_informative"]])
    print(text)


if __name__ == "__main__":
    main()
