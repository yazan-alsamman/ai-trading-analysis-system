"""Fair oracle: 9 families' moments vs grid moments, same trade shapes (spec: gold_ai/plans/ORACLE_FAIR_SPEC.md).

Descriptive only, NY trading days 2019-01-01 .. 2023-12-31 (DEV-OOS). No training, no VAL, no SEMI-HOLDOUT.
Run: python -m gold_ai.experiments.oracle_fair -> gold_ai/reports/oracle_fair.txt, oracle_fair.json
"""
from __future__ import annotations

import contextlib
import io
import json
import time

import numpy as np
import pandas as pd

from ..data.bars import asof, load_m1
from ..labeling.barriers import arrays, label
from ..labeling.sampler import atr_m15, prepare_bars
from ..registry import git_commit, log_run, verify
from ..settings import PKG, REPORTS, costs
from .e0_oracle import _pick
from .e2_metrics import block_boot_ci

SPEC = PKG / "plans" / "ORACLE_FAIR_SPEC.md"
T10 = PKG.parent / "research" / "trials" / "out" / "t10_rows.parquet"
A, Z = pd.Timestamp("2019-01-01"), pd.Timestamp("2023-12-31")
SHAPES = {"S30": dict(H=30, m=1.5, k=2.0, left=30), "SL": dict(H=10**6, m=1e9, k=8.0, left=60)}
KS = (1, 3, 5, 7, 10)
DRAWS = 20
NY = "America/New_York"
MIN_NS = 60 * 10**9
TD = pd.Timedelta(minutes=1)


def moments(b: pd.DataFrame, i: np.ndarray, sig: np.ndarray) -> pd.DataFrame:
    """Common filters for decision bar positions i (entry j = i + 1)."""
    c = costs()
    t = b.index.as_unit("ns").asi8
    n = len(b)
    ok = (i >= 0) & (i + 1 < n)
    i, sig = i[ok], sig[ok]
    j = i + 1
    ok = ((t[j] - t[i]) == MIN_NS) & ~b["entry_ban"].to_numpy()[j] & ~b["news_block"].to_numpy()[j] \
        & (b["spread_px"].to_numpy()[j] <= c["max_spread_pts"] * c["point"]) & np.isfinite(sig) & (sig > 0)
    i, j, sig = i[ok], j[ok], sig[ok]
    tday = pd.to_datetime(b["tday"].to_numpy()[j])
    keep = (tday >= A) & (tday <= Z)
    t_dec = b.index[i[keep]] + TD
    return pd.DataFrame({"i": i[keep], "j": j[keep], "sigma": sig[keep], "tday": tday[keep],
                         "hour": t_dec.tz_convert(NY).hour.to_numpy(), "year": tday[keep].year})


def label_moments(arr: dict, mo: pd.DataFrame, comm: float) -> dict:
    """Per shape: arrays [n, 2] (BUY, SELL) of r_net, r_gross, k_exit, d; NaN where not eligible."""
    out = {}
    t, flat = arr["t"], arr["flat"]
    j = mo["j"].to_numpy()
    for name, s in SHAPES.items():
        d = mo["sigma"].to_numpy(np.float64) * np.sqrt(s["k"])
        el = t[j] + s["left"] * MIN_NS <= flat[j]
        rn = np.full((len(mo), 2), np.nan)
        rg, kx = rn.copy(), np.zeros((len(mo), 2), np.int64)
        for c, side in enumerate((1, -1)):
            a, _, k, *_ = label(arr, j[el], side, d[el], s["m"], s["H"], comm)
            g, *_ = label(arr, j[el], side, d[el], s["m"], s["H"], comm, gross=True)
            rn[el, c], rg[el, c], kx[el, c] = a, g, k
        out[name] = {"rn": rn, "rg": rg, "k": kx, "d": d, "el": el}
    return out


def value_stats(rn: np.ndarray, rg: np.ndarray) -> dict:
    ok = np.isfinite(rn).all(1)
    rn, rg = rn[ok], rg[ok]
    return {"moments": int(ok.sum()), "best_dir_net": float(rn.max(1).mean()), "random_dir_net": float(rn.mean()),
            "sd_gross": float(rg.std()), "share_|gross|>=1": float((np.abs(rg) >= 1).mean())}


def oracle_days(tday, r, t_in, t_out) -> pd.DataFrame:
    ok = np.isfinite(r)
    a = pd.DataFrame({"tday": tday[ok], "r": r[ok], "t_in": t_in[ok], "t_out": t_out[ok]})
    a = a.sort_values(["tday", "r"], ascending=[True, False], kind="mergesort").reset_index(drop=True)
    day = a["tday"].to_numpy()
    cut = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
    st, en = cut, np.r_[cut[1:], len(a)]
    out = {}
    for K in KS:
        su, cu, sg, cg = _pick(st, en, a["r"].to_numpy(), a["t_in"].to_numpy(), a["t_out"].to_numpy(), K)
        out[f"free_K{K}"], out[f"noovl_K{K}"] = su, sg
    return pd.DataFrame(out, index=pd.DatetimeIndex(day[st]))


def both_sides(mo: pd.DataFrame, L: dict, tmin: np.ndarray, rows: np.ndarray | None = None):
    rows = np.arange(len(mo)) if rows is None else rows
    j = mo["j"].to_numpy()[rows]
    tday = np.r_[mo["tday"].to_numpy()[rows], mo["tday"].to_numpy()[rows]]
    r = np.r_[L["rn"][rows, 0], L["rn"][rows, 1]]
    t_in = np.r_[tmin[j], tmin[j]]
    t_out = np.r_[tmin[L["k"][rows, 0]], tmin[L["k"][rows, 1]]] + MIN_NS
    return tday, r, t_in, t_out


def main() -> None:
    t0 = time.time()
    spec_sha = verify(SPEC)
    log_run("ORACLE_FAIR", "started", spec=spec_sha[:12], commit=git_commit())
    c = costs()
    comm = c["commission_lot_rt"] / c["contract_oz"]
    b = prepare_bars(load_m1())
    arr = arrays(b)
    tmin = arr["t"]
    atr = atr_m15(b)

    # FAM
    R = pd.read_parquet(T10, columns=["i", "family", "side", "with_trigger", "sig_time", "entry_time"])
    R = R[(R.with_trigger == 1) & (R.family != "CONTROL")]
    pos = b.index.get_indexer(pd.DatetimeIndex(R["sig_time"]).as_unit("ns"))
    R = R.assign(ib=pos)
    unmapped = int((pos < 0).sum())
    R = R[R.ib >= 0]
    ent_ok = float((b.index[np.minimum(R.ib.to_numpy() + 1, len(b) - 1)]
                    == pd.DatetimeIndex(R["entry_time"]).as_unit("ns")).mean())
    if ent_ok < 0.99:
        raise RuntimeError(f"family entry_time matches bar j only {ent_ok:.3f}")
    iu = np.unique(R["ib"].to_numpy())
    sig_f = asof(b.index[iu] + TD, atr, ["atr"])["atr"].to_numpy()
    FM = moments(b, iu, sig_f)
    own = R[R.ib.isin(FM["i"])].groupby(["ib", "side"])["family"].agg(lambda s: ",".join(sorted(set(s)))).reset_index()

    # GRID
    G0 = pd.read_parquet(PKG / "datasets" / "labels_v1" / "decisions.parquet", columns=["i", "sigma15"])
    GM = moments(b, G0["i"].to_numpy(), G0["sigma15"].to_numpy(np.float64))

    LF, LG = label_moments(arr, FM, comm), label_moments(arr, GM, comm)
    fpos = pd.Series(np.arange(len(FM)), index=FM["i"].to_numpy())
    own["row"] = fpos.reindex(own["ib"]).to_numpy()
    own["col"] = np.where(own["side"] == 1, 0, 1)
    own["tday"] = FM["tday"].to_numpy()[own["row"]]
    own["year"] = FM["year"].to_numpy()[own["row"]]

    # matching cells (tday, hour)
    fcell = FM.groupby(["tday", "hour"]).size()
    gidx = GM.groupby(["tday", "hour"]).indices
    dropped = int(sum(n for k, n in fcell.items() if k not in gidx))
    draws = []
    for s in range(DRAWS):
        rng = np.random.default_rng(s)
        pick = [rng.choice(gidx[k], n, replace=len(gidx[k]) < n) for k, n in fcell.items() if k in gidx]
        draws.append(np.concatenate(pick))
    fkeep = FM.set_index(["tday", "hour"]).index.isin(list(gidx.keys()))

    res, js = {}, {"spec_sha256": spec_sha, "commit": git_commit(), "unmapped_family_rows": unmapped,
                   "entry_time_match": ent_ok, "fam_moments": int(len(FM)), "fam_trades": int(len(own)),
                   "grid_moments": int(len(GM)), "fam_moments_in_cells_without_grid": dropped}
    for sh in SHAPES:
        lf, lg = LF[sh], LG[sh]
        # A. value of the moment, overall and by year
        A_rows = {}
        for yr in [None, *range(2019, 2024)]:
            fm = fkeep & ((FM["year"] == yr).to_numpy() if yr else True)
            fa = value_stats(lf["rn"][fm], lf["rg"][fm])
            rr = [value_stats(lg["rn"][d][(GM["year"].to_numpy()[d] == yr) if yr else slice(None)],
                              lg["rg"][d][(GM["year"].to_numpy()[d] == yr) if yr else slice(None)]) for d in draws]
            ra = {k: float(np.mean([x[k] for x in rr])) for k in fa}
            ra_sd = {k: float(np.std([x[k] for x in rr])) for k in fa}
            ga = value_stats(lg["rn"][(GM["year"] == yr).to_numpy()] if yr else lg["rn"],
                             lg["rg"][(GM["year"] == yr).to_numpy()] if yr else lg["rg"])
            A_rows[yr or "all"] = {"FAM": fa, "RND": ra, "RND_sd_over_draws": ra_sd, "GRID": ga}
        # B. value of the family direction
        on = own[np.isfinite(lf["rn"][own["row"], 0]) & np.isfinite(lf["rn"][own["row"], 1])].copy()
        on["own_net"] = lf["rn"][on["row"], on["col"]]
        on["opp_net"] = lf["rn"][on["row"], 1 - on["col"]]
        on["own_gross"] = lf["rg"][on["row"], on["col"]]
        on["opp_gross"] = lf["rg"][on["row"], 1 - on["col"]]
        on["diff_net"], on["diff_gross"] = on.own_net - on.opp_net, on.own_gross - on.opp_gross
        dd = on.groupby("tday")["diff_net"].mean()
        ci = block_boot_ci(dd.to_numpy())
        B = {"trades": len(on), "own_net": on.own_net.mean(), "opp_net": on.opp_net.mean(),
             "own_gross": on.own_gross.mean(), "diff_net": on.diff_net.mean(), "diff_gross": on.diff_gross.mean(),
             "daily_diff_ci95": ci}
        Byear = on.groupby("year")[["own_net", "opp_net", "diff_net"]].mean()
        fam = on.assign(family=on.family.str.split(",")).explode("family")
        Bfam = fam.groupby("family").agg(n=("diff_net", "size"), own_net=("own_net", "mean"),
                                         opp_net=("opp_net", "mean"), diff_net=("diff_net", "mean"))
        # C. daily oracle
        frow = np.flatnonzero(fkeep)
        O = {"FAM-own": oracle_days(on["tday"].to_numpy(), on["own_net"].to_numpy(),
                                    tmin[FM["j"].to_numpy()[on["row"]]],
                                    tmin[lf["k"][on["row"], on["col"]]] + MIN_NS),
             "FAM-both": oracle_days(*both_sides(FM, lf, tmin, frow)),
             "GRID-all": oracle_days(*both_sides(GM, lg, tmin))}
        rd = [oracle_days(*both_sides(GM, lg, tmin, d)) for d in draws]
        days = O["GRID-all"].index
        O["RND-both"] = sum(x.reindex(days, fill_value=0.0) for x in rd) / DRAWS
        for k in ("FAM-own", "FAM-both"):
            O[k] = O[k].reindex(days, fill_value=0.0)
        Ctab = pd.DataFrame({k: v.mean() for k, v in O.items()}).T
        diff = O["FAM-both"]["noovl_K5"] - O["RND-both"]["noovl_K5"]
        Cyear = pd.DataFrame({k: v.groupby(v.index.year)["noovl_K5"].mean() for k, v in O.items()})
        Cyear["FAM-RND"] = diff.groupby(diff.index.year).mean()
        a_all = A_rows["all"]
        a_diff_year = {y: A_rows[y]["FAM"]["best_dir_net"] - A_rows[y]["RND"]["best_dir_net"] for y in range(2019, 2024)}
        res[sh] = dict(A=A_rows, B=B, Byear=Byear, Bfam=Bfam, C=Ctab, Cyear=Cyear, a_diff_year=a_diff_year,
                       c_diff=float(diff.mean()), c_ci=block_boot_ci(diff.to_numpy()),
                       d_usd={"FAM": float(np.nanmean(lf["d"][lf["el"]])), "GRID": float(np.nanmean(lg["d"][lg["el"]]))})
        js[sh] = {"A_all": a_all, "A_diff_best_dir_by_year": a_diff_year, "B": B,
                  "oracle_K5_noovl_FAM_minus_RND": [res[sh]["c_diff"], *res[sh]["c_ci"]],
                  "oracle_day_means": Ctab.round(4).to_dict()}

    richer = all(
        res[sh]["A"]["all"]["FAM"]["best_dir_net"] > res[sh]["A"]["all"]["RND"]["best_dir_net"]
        and res[sh]["c_diff"] > 0
        and sum(v > 0 for v in res[sh]["a_diff_year"].values()) >= 4
        and sum(v > 0 for v in res[sh]["Cyear"]["FAM-RND"].to_numpy()) >= 4 for sh in SHAPES)
    dir_info = any(res[sh]["B"]["daily_diff_ci95"][0] > 0 for sh in SHAPES)
    js["reading"] = {"family_moments_richer": bool(richer), "family_direction_informative": bool(dir_info)}

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        pd.set_option("display.width", 220)
        pd.set_option("display.max_columns", 30)
        print(f"Fair oracle (descriptive). spec sha {spec_sha[:12]}, commit {git_commit()[:12]}. NY days 2019-2023.")
        print(f"family rows mapped: unmapped {unmapped}, entry_time == bar j open: {ent_ok:.4f}")
        print(f"FAM moments {len(FM):,} (unique bars), FAM trades {len(own):,} (unique bar x family side); "
              f"GRID moments {len(GM):,}; FAM moments in cells without grid: {dropped}")
        for sh, s in SHAPES.items():
            r = res[sh]
            print(f"\n================ shape {sh} ({s}) ; mean stop $/oz: FAM {r['d_usd']['FAM']:.2f}, GRID {r['d_usd']['GRID']:.2f}")
            print("\nA. value of the moment (R per moment; best_dir = perfect direction call, net)")
            rows = []
            for yr, v in r["A"].items():
                for k in ("FAM", "RND", "GRID"):
                    rows.append({"year": yr, "set": k, **v[k]})
                rows.append({"year": yr, "set": "RND sd(draws)", **v["RND_sd_over_draws"]})
            print(pd.DataFrame(rows).set_index(["year", "set"]).round(4).to_string())
            print(f"  FAM - RND best_dir_net by year: { {y: round(v, 4) for y, v in r['a_diff_year'].items()} }")
            print("\nB. value of the family direction (own side vs opposite side at the same moments)")
            print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r["B"].items()})
            print(r["Byear"].round(4).to_string())
            print(r["Bfam"].round(4).to_string())
            print("\nC. daily oracle (mean R per day; free = top-K any, noovl = greedy without time overlap)")
            print(r["C"].round(3).to_string())
            print("  noovl K5 by year:")
            print(r["Cyear"].round(3).to_string())
            print(f"  FAM-both minus RND-both, noovl K5: mean {r['c_diff']:.4f}, daily CI95 "
                  f"({r['c_ci'][0]:.4f}, {r['c_ci'][1]:.4f})")
        print(f"\nREADING (spec section 6): family moments richer: {richer}; family direction informative: {dir_info}")
        print(f"seconds={time.time() - t0:.0f}")
    text = buf.getvalue()
    (REPORTS / "oracle_fair.txt").write_text(text, encoding="utf-8")
    (REPORTS / "oracle_fair.json").write_text(json.dumps(js, indent=2, default=str), encoding="utf-8")
    log_run("ORACLE_FAIR", "ok", spec=spec_sha[:12], richer=bool(richer), dir_info=bool(dir_info))
    print(text)


if __name__ == "__main__":
    main()
