"""The registered news-impact run (PREREG_NEWS_REVISED.md, approved by Fadi at ``a9df605``).

    python -m app research news-impact run --clusters PATH --minutes PATH --calendar PATH

``--clusters`` is ``news-impact build --start 2012-01-01 --end 2026-01-10`` (the lockbox from
2026-01-10 stays sealed and is refused here). The run is read once: it refuses to start if its
result file exists. It writes ``run_result.json`` (numbers only) next to the clusters file and,
while the E2 permutations run, ``run_permutations.json`` (resumable: finished permutations are
kept, so a restart does not refit the main comparisons).

What it does (section numbers of the registration):

- **M3 (§5.2):** the ``vol-m3-15m-v1`` inputs (HAR terms, overnight RV, the day's scheduled USD
  news flags, weekday; no news value) for each New York day, with M3's OLS refitted inside every
  fold on days that ended before the fold's training cut; the cluster's feature is that day's
  forecast when t0 is at or after 02:00 New York (when M3 is known), else missing.
- **Families:** E1's (QL or QG) chosen on six-month windows 2015-2023 (Option 1); E2's on
  2015-2017 only (decision at the end of §13). Lower mean stage A pinball loss on y_60 wins.
- **E1 (Option 1):** window 13 (2024-01 to 2024-06) from models fitted on 2012-2023, the secondary
  holdout (2024-07-01 to 2026-01-09) from models refitted to 2024-06-30. Rules 1-4 on the pooled
  period; the placebo (§7.3) at the same New York clock time 1 and 2 weeks before each cluster
  with no USD importance-2/3 release in the hour, event features copied, G3 applied.
- **E2 (§7.2):** stage B against stage A of E2's family on the 13 walk-forward windows 2018-01 to
  2024-06, scored on clusters with a valid z; Holm with E1's three p-values; z permuted within lead
  event (1,000 permutations, stage B refitted each time); lower in at least 5 of 2019-2024. G4:
  event-years whose forecast coverage is below 80% give no z.
- **Secondary, reported:** E3 (OLS of the 1- and 15-minute signed return on net USD z, weekly
  block bootstrap), E4 (stage C against stage B on the E4 target), coverage per year and lead
  event, the event study of y_15 / y_60 per lead event and year, E1 on y_15.

- **E7 (Addendum 1, approved 2026-12-02):** stage A + four market-uncertainty features
  (``news_e7``) against stage A of E1's family on E1's two folds, in this same run; the lead's
  previous |z| uses the G4-applied z of stage B. FRED files are logged by SHA-256.

Not run here, and reported as such: E5 (the FOMC-RoBERTa model is not pinned, §12 item 4), QN,
SHAP, the ForexFactory robustness rerun (licence not checked, §12 item 3), and the winsorised and
second-readout reruns (§8.5)."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from app.research import decide as dc
from app.research import news_impact as ni
from app.research import news_models as nm

LOCKBOX = pd.Timestamp("2026-01-10", tz="UTC")
E1_FROM, HOLD_FROM = pd.Timestamp("2024-01-01", tz="UTC"), pd.Timestamp("2024-07-01", tz="UTC")
BOOT, BOOT_SEED = 10_000, 20261119
PERMUTATIONS, PERM_SEED = 1_000, 20261120
G4_MIN = 0.80
BASELINES = ("B1", "B2", "B3")


# ------------------------------------------------------------------------------- M3


def m3_days(calendar_path: Path | None = None) -> pd.DataFrame:
    """M3's daily inputs and target from the research store (stops at the lockbox)."""
    from app.research import gold_lab as gl
    from app.research import vol_forecast as vf
    from app.scoring import volatility as vs

    fr = gl.load()
    cal = pd.read_parquet(calendar_path or vf.CAL)
    return vf.features(fr["15m"], fr["4h"], cal, step=vs.STEP)


def with_m3(frame: pd.DataFrame, u: pd.DataFrame, train_end: pd.Timestamp) -> pd.DataFrame:
    """``frame`` plus ``m3``: M3 refitted on days whose window ended before ``train_end``."""
    from app.scoring import volatility as vs

    cut = train_end.tz_convert(ni.NY).tz_localize(None).normalize()
    fit = u[u.index < cut]  # the day's window ends 16:45 New York, before the next midnight
    a = np.c_[np.ones(len(fit)), fit[vs.M3].to_numpy()]  # vol_forecast.ols, without its imports
    beta, *_ = np.linalg.lstsq(a, fit["y"].to_numpy(), rcond=None)
    f = pd.Series(np.c_[np.ones(len(u)), u[vs.M3].to_numpy()] @ beta, index=u.index)
    ny = frame.t0.dt.tz_convert(ni.NY)
    day = ny.dt.tz_localize(None).dt.normalize()
    known = (ny.dt.hour * 60 + ny.dt.minute) >= vs.W_FROM  # M3 is known at 02:00 New York
    return frame.assign(m3=day.map(f).where(known).astype(float).to_numpy())


# ------------------------------------------------------------------------------- inputs


def g4_calendar(calendar: pd.DataFrame) -> pd.DataFrame:
    """The calendar with forecasts removed for event-years below 80% coverage (§3 G4)."""
    cov = ni.g4_coverage(calendar)
    low = {(e, y) for (e, y), c in cov.coverage.items() if c < G4_MIN}
    cal = calendar.copy()
    drop = [(e, y) in low for e, y in zip(cal.event, cal.ts_utc.dt.year, strict=True)]
    cal.loc[drop, "forecast"] = np.nan
    return cal


def restage_b(frame: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    """Stage B features again with G4 applied: an event-year below 80% forecast coverage gives
    no z (§3 G4)."""
    cal = g4_calendar(calendar)
    rows = frame[["t0", "events", "lead"]].copy()
    rows["events"] = rows.events.map(tuple)
    b = ni.stage_b(rows, ni.surprise_z(cal))
    keep = frame.drop(columns=[c for c in b.columns if c != "t0" and c in frame.columns])
    return keep.merge(b, on="t0", how="left")


def placebo_rows(
    frame: pd.DataFrame, minutes: pd.DataFrame, calendar: pd.DataFrame, start, end
) -> pd.DataFrame:
    """§7.3 placebo rows for the real clusters with t0 in [start, end): same New York clock time
    and weekday 1 and 2 weeks earlier, no USD importance-2/3 release in the hour, G3 applied,
    event features copied, the placebo time itself inside [start, end)."""
    real = frame[(frame.t0 >= start) & (frame.t0 < end)]
    times = ni.placebo_times(real, calendar)
    times = times[times.clean & (times.t0 >= start) & (times.t0 < end)]
    ev = real.set_index("t0")
    rows = []
    for r in times.itertuples(index=False):
        if not ni.g3(minutes, r.t0)["ok"]:
            continue
        e = ev.loc[r.t0_real]
        rows.append(
            {
                "t0": r.t0,
                "t0_real": r.t0_real,
                "events": e.events,
                "lead": e.lead,
                "n_releases": e.n_releases,
                "n_high": e.n_high,
                "fomc": e.fomc,
                "fomc_sep": e.fomc_sep,
                "non_usd": e.non_usd,
            }
        )
    if not rows:
        return pd.DataFrame()
    p = pd.DataFrame(rows)
    history = frame.loc[frame.ok.astype(bool), ["lead", "t0", "y60"]]
    a = ni.stage_a(minutes, p, history)
    a = a.drop(columns=["lead", "n_releases", "n_high", "fomc", "fomc_sep", "non_usd"])
    tg = pd.DataFrame([ni.targets(minutes, t) for t in p.t0])
    out = pd.concat([p.drop(columns=["t0"]), a, tg[["y60"]]], axis=1)
    return out[out.y60.notna()].reset_index(drop=True)


# ------------------------------------------------------------------------------- statistics


def p_less(d: np.ndarray, t0: pd.Series) -> tuple[float, list[float]]:
    """One-sided p that mean(d) < 0, 4-week block bootstrap (§7), and its 95% interval."""
    (star,), _ = dc.bootstrap([d], dc.block_ids(t0), BOOT, np.random.default_rng(BOOT_SEED))
    p = (1 + np.count_nonzero(star >= 0)) / (BOOT + 1)
    return float(p), [float(np.percentile(star, 2.5)), float(np.percentile(star, 97.5))]


def holm(p: dict[str, float]) -> dict[str, float]:
    order = sorted(p, key=p.get)
    out, run = {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (len(order) - i) * p[k]))
        out[k] = run
    return out


def coverage(y: np.ndarray, q: np.ndarray) -> float:
    return float(((y >= q[:, 0]) & (y <= q[:, 2])).mean())


# ------------------------------------------------------------------------------- folds


def fold_frames(data, fold, u):
    train = data[ni.in_train(data.t0, fold)]
    test = data[(data.t0 >= fold.test_start) & (data.t0 < fold.test_end)]
    if u is not None:
        train, test = with_m3(train, u, fold.train_end), with_m3(test, u, fold.train_end)
    return train, test


def choose_family(data: pd.DataFrame, u, start: str, end: str, leads: list[str]) -> dict:
    """QL or QG by the lower mean stage A pinball loss on y_60 over six-month windows."""
    losses = {"QL": [], "QG": []}
    for fold in ni.walk_forward(start, end):
        train, test = fold_frames(data, fold, u)
        if len(test) == 0:
            continue
        y = test.y60.to_numpy()
        for k in losses:
            losses[k].append(nm.pinball(y, nm.predict(k, train, test, leads)))
    mean = {k: float(np.concatenate(v).mean()) for k, v in losses.items()}
    return {"family": "QL" if mean["QL"] <= mean["QG"] else "QG", "mean_loss": mean,
            "windows": f"{start} to {end}"}  # fmt: skip


# ------------------------------------------------------------------------------- E1


def e1(data, frame15, u, fam, leads, placebo) -> dict:
    folds = [
        ni.Fold(E1_FROM, HOLD_FROM, E1_FROM - pd.Timedelta(days=1)),
        ni.Fold(HOLD_FROM, LOCKBOX, HOLD_FROM - pd.Timedelta(days=1)),
    ]
    rows, prow, rows15 = [], [], []
    for fold in folds:
        train, test = fold_frames(data, fold, u)
        pl = placebo[(placebo.t0 >= fold.test_start) & (placebo.t0 < fold.test_end)]
        if u is not None and len(pl):
            pl = with_m3(pl, u, fold.train_end)
        both = pd.concat([test, pl], ignore_index=True) if len(pl) else test
        info: dict = {}
        q = {m: nm.predict(m, train, both, leads) for m in BASELINES}
        q[fam] = nm.predict(fam, train, both, leads, info=info)
        n = len(test)
        y = test.y60.to_numpy()
        rows.append(pd.DataFrame({"t0": test.t0.to_numpy(), "y": y,
                                  **{m: nm.pinball(y, v[:n]) for m, v in q.items()},
                                  "covered": (y >= q[fam][:n, 0]) & (y <= q[fam][:n, 2]),
                                  "lead": test.lead.to_numpy()}))  # fmt: skip
        if len(pl):
            yp = pl.y60.to_numpy()
            prow.append(pd.DataFrame({"t0": pl.t0.to_numpy(),
                                      "cand": nm.pinball(yp, q[fam][n:]),
                                      "B3": nm.pinball(yp, q["B3"][n:])}))  # fmt: skip
        # y_15, reported (overlap rows kept for 15 minutes, §4)
        tr15, te15 = fold_frames(frame15, fold, u)
        y15 = te15.y15.to_numpy()
        q15 = {m: nm.predict(m, tr15, te15, leads, target="y15") for m in (*BASELINES, fam)}
        rows15.append({m: nm.pinball(y15, v) for m, v in q15.items()})
        rows[-1].attrs["info"] = info
    r = pd.concat(rows, ignore_index=True)
    mean = {m: float(r[m].mean()) for m in (*BASELINES, fam)}
    p, ci = {}, {}
    for m in BASELINES:
        p[m], ci[m] = p_less((r[fam] - r[m]).to_numpy(), r.t0)
    adj = holm(p)
    best = min(BASELINES, key=mean.get)
    y2024 = r.t0 < pd.Timestamp("2025-01-01", tz="UTC")
    periods = {
        "2024": (float(r.loc[y2024, fam].mean()), float(r.loc[y2024, best].mean())),
        "2025-01-01 to 2026-01-09": (float(r.loc[~y2024, fam].mean()),
                                     float(r.loc[~y2024, best].mean())),
    }  # fmt: skip
    cov = float(r.covered.mean())
    pl = pd.concat(prow, ignore_index=True) if prow else pd.DataFrame(columns=["t0", "cand", "B3"])
    if len(pl):
        p_pl, ci_pl = p_less((pl.cand - pl.B3).to_numpy(), pl.t0)
    else:
        p_pl, ci_pl = float("nan"), [float("nan")] * 2
    rules = {
        "1_below_each_baseline_holm": all(mean[fam] < mean[m] and adj[m] < 0.05 for m in BASELINES),
        "2_below_best_in_both_periods": all(a < b for a, b in periods.values()),
        "3_coverage_55_65": 0.55 <= cov <= 0.65,
        "4_placebo_not_significant": bool(len(pl) and p_pl > 0.05),
    }
    by_year = r.assign(year=r.t0.dt.year).groupby("year")
    l15 = {m: float(np.concatenate([x[m] for x in rows15]).mean()) for m in (*BASELINES, fam)}
    return {
        "candidate": fam,
        "clusters": len(r),
        "mean_loss": mean,
        "difference": {m: mean[fam] - mean[m] for m in BASELINES},
        "p_one_sided": p,
        "p_holm": adj,
        "ci95_difference": ci,
        "best_baseline": best,
        "periods_candidate_vs_best": periods,
        "coverage": cov,
        "coverage_by_year": by_year.covered.mean().round(4).to_dict(),
        "coverage_by_lead": r.groupby("lead")
        .covered.agg(["mean", "size"])
        .round(4)
        .to_dict("index"),
        "loss_by_year": by_year[[*BASELINES, fam]].mean().round(5).to_dict("index"),
        "placebo": {
            "rows": len(pl),
            "candidate_loss": float(pl.cand.mean()) if len(pl) else None,
            "B3_loss": float(pl.B3.mean()) if len(pl) else None,
            "p_one_sided": p_pl,
            "ci95_difference": ci_pl,
        },
        "rules": rules,
        "passes": all(rules.values()),
        "y15_mean_loss_reported": l15,
        "fit_info": [x.attrs.get("info", {}) for x in rows],
    }, r


# ------------------------------------------------------------------------------- E2 / E4


def e2_folds() -> list[ni.Fold]:
    return ni.walk_forward("2018-01-01", "2024-07-01")


def e2_fit(data, u, fam, leads, alphas=None, collect=True) -> tuple[pd.DataFrame, list]:
    """Stage A and stage B of ``fam`` on each walk-forward window; rows with a valid z only."""
    out, used = [], []
    for i, fold in enumerate(e2_folds()):
        train, test = fold_frames(data, fold, u)
        test = test[~test.z_missing.astype(bool)]
        if len(test) == 0:
            used.append(None)
            continue
        y = test.y60.to_numpy()
        info_a, info_b = {}, {}
        kw_b = {"alpha": alphas[i]} if alphas is not None else {}
        qa = nm.predict(fam, train, test, leads, stage="A", info=info_a) if collect else None
        qb = nm.predict(fam, train, test, leads, stage="B", info=info_b, **kw_b)
        used.append(info_b.get("alpha"))
        out.append(pd.DataFrame({"t0": test.t0.to_numpy(), "B": nm.pinball(y, qb),
                                 **({"A": nm.pinball(y, qa)} if collect else {})}))  # fmt: skip
    return pd.concat(out, ignore_index=True), used


def permute_z(data: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """z features shuffled within each lead event, among clusters with a valid z (§7.2)."""
    d = data.copy()
    zc = [c for c in nm.Z_COLS if c != "z_missing"]
    for _, idx in d[~d.z_missing.astype(bool)].groupby("lead").groups.items():
        idx = np.asarray(idx)
        d.loc[idx, zc] = d.loc[rng.permutation(idx), zc].to_numpy()
    return d


def e2(data, u, fam, leads, e1_p: dict) -> tuple[dict, list, pd.DataFrame]:
    r, alphas = e2_fit(data, u, fam, leads)
    d = (r.B - r.A).to_numpy()
    p, ci = p_less(d, r.t0)
    adj = holm({**{f"E1_{k}": v for k, v in e1_p.items()}, "E2": p})["E2"]
    yearly = r.assign(year=r.t0.dt.year).groupby("year")[["A", "B"]].mean()
    years = yearly.loc[yearly.index.isin(range(2019, 2025))]
    return (
        {
            "family": fam,
            "clusters_with_z": len(r),
            "mean_loss": {"stage_A": float(r.A.mean()), "stage_B": float(r.B.mean())},
            "difference": float(d.mean()),
            "p_one_sided": p,
            "p_holm_with_e1": adj,
            "ci95_difference": ci,
            "loss_by_year": yearly.round(5).to_dict("index"),
            "years_lower_2019_2024": int((years.B < years.A).sum()),
            "real_gain": float(-d.mean()),
        },
        alphas,
        r,
    )


def permutation_gains(data, u, fam, leads, alphas, path: Path, n: int, jobs: int) -> list[float]:
    """Stage B gain over stage A (mean A - B) with z permuted; resumable through ``path``."""
    from joblib import Parallel, delayed

    done = json.loads(path.read_text())["gains"] if path.exists() else []
    real_a, _ = e2_fit(data, u, fam, leads, alphas=alphas)  # stage A is unchanged by z
    a_loss = real_a.A.to_numpy()

    def one(k: int) -> float:
        d = permute_z(data, np.random.default_rng([PERM_SEED, k]))
        r, _ = e2_fit(d, u, fam, leads, alphas=alphas, collect=False)
        return float(a_loss.mean() - r.B.mean())

    while len(done) < n:
        batch = list(range(len(done), min(n, len(done) + max(jobs, 1) * 4)))
        done += Parallel(n_jobs=jobs)(delayed(one)(k) for k in batch)
        path.write_text(json.dumps({"gains": done}))
        print(f"permutations {len(done)}/{n}", flush=True)
    return done


def e4(data, u, fam, leads) -> dict:
    """Stage C against stage B on the E4 target (reported)."""
    out = []
    for fold in e2_folds():
        train, test = fold_frames(data, fold, u)
        train = train[train.y_e4.notna()]
        test = test[~test.z_missing.astype(bool) & test.y_e4.notna()
                    & test.c_available.astype(bool)]  # fmt: skip
        if len(test) == 0:
            continue
        y = test.y_e4.to_numpy()
        qb = nm.predict(fam, train, test, leads, stage="B", target="y_e4")
        qc = nm.predict(fam, train, test, leads, stage="C", target="y_e4")
        out.append(pd.DataFrame({"t0": test.t0.to_numpy(), "B": nm.pinball(y, qb),
                                 "C": nm.pinball(y, qc)}))  # fmt: skip
    r = pd.concat(out, ignore_index=True)
    p, ci = p_less((r.C - r.B).to_numpy(), r.t0)
    return {
        "clusters": len(r),
        "stage_B": float(r.B.mean()),
        "stage_C": float(r.C.mean()),
        "difference": float((r.C - r.B).mean()),
        "p_one_sided": p,
        "ci95_difference": ci,
    }


def e3(frame: pd.DataFrame) -> dict:
    """OLS of the signed 1- and 15-minute log return on net USD z, weekly block bootstrap
    (association only; walk-forward period 2018-01 to 2024-06)."""
    f = frame[(frame.t0 >= pd.Timestamp("2018-01-01", tz="UTC")) & (frame.t0 < HOLD_FROM)]
    f = f[f.z_net_usd.notna() & f.ok.astype(bool)]
    out = {}
    for lead, g in [("all", f)] + [(x, f[f.lead.eq(x)]) for x in ("Nonfarm Payrolls", "CPI m/m")]:
        for w in ("ret1", "ret15"):
            gg = g[g[w].notna()]
            if len(gg) < 20:
                continue
            x, y = gg.z_net_usd.to_numpy(), gg[w].to_numpy()
            slope = float(np.polyfit(x, y, 1)[0])
            blocks = dc.block_ids(gg.t0, weeks=1)
            ids, inv = np.unique(blocks, return_inverse=True)
            rng = np.random.default_rng(BOOT_SEED)
            star = []
            for _ in range(2000):
                pick = rng.integers(0, len(ids), len(ids))
                m = np.concatenate([np.flatnonzero(inv == k) for k in pick])
                star.append(np.polyfit(x[m], y[m], 1)[0])
            out[f"{lead}:{w}"] = {
                "n": len(gg),
                "slope": slope,
                "ci95": [float(np.percentile(star, 2.5)), float(np.percentile(star, 97.5))],
                "sign_agreement": float(np.mean(np.sign(x) == -np.sign(y))),
            }
    return out


def event_study(frame: pd.DataFrame) -> dict:
    f = frame[frame.ok.astype(bool)].assign(year=frame.t0.dt.year)
    g = f.groupby(["lead", "year"])[["y15", "y60"]].agg(["mean", "median", "size"])
    g.columns = [f"{a}_{b}" for a, b in g.columns]
    return {f"{k[0]}|{k[1]}": v for k, v in g.round(4).to_dict("index").items()}


# ------------------------------------------------------------------------------- run


def e7_result(data, u, fam, leads, table) -> dict | str:
    if table is None:
        return "not run: no FRED files given"
    from app.research import news_e7

    res = news_e7.e7(data, u, fam, leads)
    res["not_run"] = {"y15": "not computed (Addendum 1)", "SHAP": "not computed (Addendum 1)"}
    res["fred_files"] = table.attrs.get("files", {})
    return res


def e7_table(gvz: Path, dgs2: Path) -> pd.DataFrame:
    """The E7 daily table from the two FRED CSVs, with their SHA-256 for the result file."""
    from app.research import news_e7

    t = news_e7.daily_table(news_e7.read_fred(gvz), news_e7.read_fred(dgs2))
    t.attrs["files"] = {
        p.name: {"sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                 "modified_utc": pd.Timestamp(p.stat().st_mtime, unit="s", tz="UTC").isoformat()}
        for p in (gvz, dgs2)
    }  # fmt: skip
    return t


def run(
    frame, minutes, calendar, u, out: Path, permutations: int, jobs: int, e7_table=None
) -> dict:
    result_file = out / "run_result.json"
    if result_file.exists():
        raise RuntimeError(f"{result_file} exists: the registered run is read once (§9)")
    if frame.t0.max() >= LOCKBOX:
        raise ValueError("clusters from 2026-01-10 on are the lockbox: build with --end 2026-01-10")
    frame = restage_b(frame, calendar)
    if e7_table is not None:  # Addendum 1: as-of features, nothing fitted, joined before the folds
        from app.research import news_e7

        frame = news_e7.add_features(frame, e7_table, ni.surprise_z(g4_calendar(calendar)))
    data = nm.usable(frame)  # G3 pass, a y_60, no 60-minute overlap
    frame15 = frame[frame.ok.astype(bool) & frame.y15.notna()].sort_values("t0")
    frame15 = frame15.reset_index(drop=True)
    leads = sorted(data.lead.unique())

    fam_e1 = choose_family(data[data.t0 < E1_FROM], u, "2015-01-01", "2024-01-01", leads)
    fam_e2 = choose_family(
        data[data.t0 < pd.Timestamp("2018-01-01", tz="UTC")], u, "2015-01-01", "2018-01-01", leads
    )
    placebo = placebo_rows(frame, minutes, calendar, E1_FROM, LOCKBOX)
    res_e1, _ = e1(data, frame15, u, fam_e1["family"], leads, placebo)
    res_e2, alphas, _ = e2(data, u, fam_e2["family"], leads, res_e1["p_one_sided"])
    result = {
        "registration": "docs/news/PREREG_NEWS_REVISED.md at a9df605",
        "clusters": {"all": len(frame), "usable_y60": len(data), "usable_y15": len(frame15)},
        "m3_joined": u is not None,
        "family_e1": fam_e1,
        "family_e2": fam_e2,
        "E1": res_e1,
        "E2": res_e2,
        "E7": e7_result(data, u, fam_e1["family"], leads, e7_table),
        "E4_reported": e4(data, u, fam_e2["family"], leads),
        "E3_reported": e3(frame),
        "event_study_reported": event_study(frame),
        "not_run": {
            "E5": "FOMC-RoBERTa not pinned (§12 item 4)",
            "QN": "secondary model not built",
            "SHAP": "not computed",
            "robustness_8_5": "ForexFactory licence unchecked (§12 item 3); winsorised and "
            "second-readout reruns not built",
        },
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "run_main.json").write_text(json.dumps(result, indent=2, default=str))
    print("main comparisons written; E2 permutations next", flush=True)
    gains = permutation_gains(
        data, u, fam_e2["family"], leads, alphas, out / "run_permutations.json", permutations, jobs
    )
    share = float(np.mean(np.array(gains) < res_e2["real_gain"]))
    rules = {
        "1_lower_holm_with_e1": res_e2["difference"] < 0 and res_e2["p_holm_with_e1"] < 0.05,
        "2_permutation_95": share >= 0.95,
        "3_lower_in_5_of_2019_2024": res_e2["years_lower_2019_2024"] >= 5,
    }
    result["E2"].update(
        permutations=len(gains),
        permutation_share_below_real=share,
        permutation_note="stage B refitted for every permutation; QL's L1 penalty per window "
        "is the one the real run chose (the inner CV is not repeated)",
        rules=rules,
        passes=all(rules.values()),
    )
    result_file.write_text(json.dumps(result, indent=2, default=str))
    return result


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m app research news-impact run")
    ap.add_argument("--clusters", type=Path, required=True, help="build 2012-01-01..2026-01-10")
    ap.add_argument("--minutes", type=Path, required=True, help="UTC M1 bars parquet")
    ap.add_argument("--calendar", type=Path, required=True, help="calendar.parquet")
    ap.add_argument("--m3-calendar", type=Path, default=None, help="default: vol_forecast.CAL")
    ap.add_argument("--permutations", type=int, default=PERMUTATIONS)
    ap.add_argument("--jobs", type=int, default=-1)
    ap.add_argument("--gvz", type=Path, required=True, help="FRED GVZCLS csv (Addendum 1, E7)")
    ap.add_argument("--dgs2", type=Path, required=True, help="FRED DGS2 csv (Addendum 1, E7)")
    args = ap.parse_args(argv)
    frame = pd.read_parquet(args.clusters)
    calendar = pd.read_parquet(args.calendar)
    calendar = calendar[calendar.ts_utc < LOCKBOX]
    minutes = pd.read_parquet(
        args.minutes,
        filters=[
            ("ts_utc", ">=", E1_FROM - pd.Timedelta(days=30)),
            ("ts_utc", "<", LOCKBOX),
        ],
    )
    minutes = minutes.set_index("ts_utc").sort_index()
    sparse = set(ni.sparse_days(minutes))
    minutes = minutes.loc[~minutes.index.floor("D").isin(sparse)]
    u = m3_days(args.m3_calendar)
    table = e7_table(args.gvz, args.dgs2)
    out = args.clusters.parent
    res = run(frame, minutes, calendar, u, out, args.permutations, args.jobs, table)
    print(json.dumps({k: res[k] for k in ("family_e1", "family_e2")}, indent=2))
    for k in ("E1", "E2"):
        print(k, "passes" if res[k]["passes"] else "does not pass", json.dumps(res[k]["rules"]))
    e7 = res["E7"]
    print("E7", e7 if isinstance(e7, str) else f"supported={e7['supported']} p={e7['p_one_sided']}")
    return 0
