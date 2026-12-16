"""The 2026 cTrader final test (docs/news/PREREG_E7_FINAL.md, Parts 1 and 2).

    python -m app research news-impact final freeze --clusters PATH --calendar PATH \
        --gvz PATH --dgs2 PATH [--stamps PATH]
    python -m app research news-impact final read --clusters PATH --calendar PATH \
        --gvz PATH --dgs2 PATH --bars PATH
    python -m app research news-impact final report
    python -m app research news-impact final b2-params --clusters PATH --calendar PATH \
        --gvz PATH --dgs2 PATH [--result docs/news/final_result.json]

``freeze`` (§5) refits the six frozen models once on every usable cluster from 2012-01-01 to
2026-01-09 (the build of the registered run) and writes ``docs/news/final_freeze.json``: code
commit, calendar and FRED SHA-256, D, the 2026 counts from the calendar (and, with ``--stamps``,
bar timestamps) only, and for each model its L1 penalty, conformal shift and fingerprints. It reads
no 2026 price.

``read`` (§8) is the single read. Before it opens the cTrader bars it refuses unless the freeze
record is committed and unchanged, no result exists, and the six models refitted now reproduce the
freeze fingerprints exactly. It then refuses bars after D + 1 day + 2 hours (data after D stays
unread for news research), runs the bid-bar check (§2), builds the 2026 clusters with the
registered rules, scores F1-F4 and writes ``docs/news/final_result.json`` once.

``report`` writes ``docs/news/final_result.md`` from that JSON. ``b2-params`` writes the frozen B2
of P2.7 as ``app/config/news_b2_v1.json`` (checked against the freeze fingerprint; no 2026 price):
without ``--result`` its coverage is null and the live service shows nothing; after the read,
``--result`` adds each lead's 2026 coverage.

Models (§4, P2.3): ``E1_QL`` (QL, stage A), ``E7_QL`` (QL, stage A + E7), ``B2`` on y_60;
``B_QL`` (QL, stage B), ``C_QL`` (QL, stage C), ``BC`` (OLS on the first-five-minute log range
and the lead's past median y_60, residual quantiles) on ``y_e4``. QL keeps the registered inner CV
and CQR (``news_models.cqr``). The ``--bars`` file is the export of ``final_export_2026.sql``."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from app.research import news_impact as ni
from app.research import news_models as nm
from app.research import news_run as nr

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "news"
FREEZE = DOCS / "final_freeze.json"
RESULT = DOCS / "final_result.json"
REPORT = DOCS / "final_result.md"
B2_PARAMS = ROOT / "app" / "config" / "news_b2_v1.json"
D_DEFAULT = "2026-11-10"
TEST_FROM = pd.Timestamp("2026-01-12", tz="UTC")
SEED_P1, SEED_P2 = 20261203, 20261204
SPREAD_MISSING_MAX = 0.10
COVERAGE_FLAG = (0.45, 0.65)  # P2.7 (3): B2's lead events outside this band are hidden or flagged
P1_MODELS = ("E1_QL", "E7_QL", "B2")
P2_MODELS = ("B_QL", "C_QL", "BC")
DISPLAY_LEADS = ("Nonfarm Payrolls", "CPI m/m", "Core CPI m/m", "Fed Interest Rate Decision")


def d_end(d: str) -> pd.Timestamp:
    """Clusters run to the end of D; bars to D + 1 day + 2 hours (the last windows' closes)."""
    return pd.Timestamp(d, tz="UTC") + pd.Timedelta(days=1)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint(q: np.ndarray) -> str:
    return hashlib.sha256(np.round(np.asarray(q, float), 10).tobytes()).hexdigest()


# ------------------------------------------------------------------------------- models


def bc(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    """BC (F4): OLS of y_e4 on the first-five-minute log range and the lead's past median y_60,
    plus the 0.2 / 0.8 quantiles of the train residuals; missing inputs take the train median."""

    def x(f: pd.DataFrame) -> np.ndarray:
        r = f.c_log_range5.replace([np.inf, -np.inf], np.nan)
        return np.column_stack([r.fillna(r_fill), f.past_median_y60.fillna(m_fill)])

    r_tr = train.c_log_range5.replace([np.inf, -np.inf], np.nan)
    r_fill, m_fill = float(r_tr.median()), float(train.y60.median())
    return np.sort(nm._ols(x(train), train.y_e4.to_numpy(), x(test)), axis=1)


def fit_predict(name: str, train, test, leads, info: dict | None = None) -> np.ndarray:
    if name == "E1_QL":
        return nm.predict("QL", train, test, leads, stage="A", info=info)
    if name == "E7_QL":
        return nm.predict("QL", train, test, leads, stage="E7", info=info)
    if name == "B2":
        return nm.predict("B2", train, test, leads)
    if name == "B_QL":
        return nm.predict("QL", train, test, leads, stage="B", target="y_e4", info=info)
    if name == "C_QL":
        return nm.predict("QL", train, test, leads, stage="C", target="y_e4", info=info)
    if name == "BC":
        return bc(train, test)
    raise ValueError(name)


def part2_rows(f: pd.DataFrame) -> pd.DataFrame:
    """Rows for Part 2 (as E4): a y_e4, a valid z and the five stage C bars."""
    ok = f.y_e4.notna() & ~f.z_missing.astype(bool) & f.c_available.astype(bool)
    return f[ok].sort_values("t0").reset_index(drop=True)


def training(frame: pd.DataFrame, calendar: pd.DataFrame, table, u) -> pd.DataFrame:
    """The registered run's clusters (2012 to 2026-01-09) with G4, E7 and M3 joined, usable for
    y_60 (G3 pass, a target, no overlap), as the run prepared them."""
    if frame.t0.max() >= nr.LOCKBOX:
        raise ValueError("training clusters must stop before 2026-01-10 (the registered build)")
    from app.research import news_e7

    cal = calendar[calendar.ts_utc < nr.LOCKBOX]
    f = nr.restage_b(frame, cal)
    f = news_e7.add_features(f, table, ni.surprise_z(nr.g4_calendar(cal)))
    data = nm.usable(f)
    return nr.with_m3(data, u, nr.LOCKBOX) if u is not None else data


def refit(train: pd.DataFrame) -> dict:
    """Each model fitted once on all training rows; fingerprints of its training predictions."""
    leads = sorted(train.lead.unique())
    p2 = part2_rows(train)
    out = {}
    for name in (*P1_MODELS, *P2_MODELS):
        rows = p2 if name in P2_MODELS else train
        info: dict = {}
        q = fit_predict(name, rows, rows, leads, info)
        out[name] = {
            "rows": len(rows),
            "fingerprint_sha256": fingerprint(q),
            **{k: float(v) for k, v in info.items()},
        }
    return out


# ------------------------------------------------------------------------------- 2026 counts


def counts_2026(calendar: pd.DataFrame, d: str, stamps: pd.DataFrame | None = None) -> dict:
    """§6 / P2.2 counts from the calendar (and bar timestamps) only: no price is read."""
    rows = ni.clusters(calendar)
    rows = rows[(rows.t0 >= TEST_FROM) & (rows.t0 < d_end(d))].reset_index(drop=True)
    b = ni.stage_b(
        rows.assign(events=rows.events.map(tuple)), ni.surprise_z(nr.g4_calendar(calendar))
    )
    rows = rows.merge(b[["t0", "z_missing"]], on="t0", how="left")
    out = {
        "clusters": len(rows),
        "overlap_60": int(rows.overlap_60.sum()),
        "z_valid_no_overlap": int((~rows.overlap_60 & ~rows.z_missing.astype(bool)).sum()),
    }
    if stamps is not None:
        g3 = pd.DataFrame([ni.g3(stamps, t) for t in rows.t0])
        ok = g3.ok.to_numpy() & ~rows.overlap_60.to_numpy()
        out["usable_y60"] = int(ok.sum())
        out["usable_part2"] = int((ok & ~rows.z_missing.astype(bool).to_numpy()).sum())
        blocks = (rows.t0[ok] - pd.Timestamp("2018-01-01", tz="UTC")).dt.days // 28
        out["blocks_y60"] = int(blocks.nunique())
    return out


# ------------------------------------------------------------------------------- freeze


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def freeze(frame, calendar, table, u, d, calendar_path, stamps=None, out: Path = FREEZE) -> dict:
    if out.exists():
        raise RuntimeError(f"{out} exists: the freeze is written once (a change needs an addendum)")
    if out == FREEZE:
        code_identity(git("rev-parse", "HEAD"))  # a clean worktree: code_commit is the code run
    train = training(frame, calendar, table, u)
    record = {
        "registration": "docs/news/PREREG_E7_FINAL.md (Parts 1 and 2)",
        "code_commit": git("rev-parse", "HEAD"),
        "D": d,
        "calendar_sha256": sha256(calendar_path),
        "fred_files": table.attrs.get("files", {}),
        "m3_joined": u is not None,
        "training": {
            "from": str(train.t0.min()),
            "to": str(train.t0.max()),
            "usable_y60": len(train),
            "part2_rows": len(part2_rows(train)),
        },
        "counts_2026_no_prices": counts_2026(calendar[calendar.ts_utc < d_end(d)], d, stamps),
        "models": refit(train),
        "note": "fingerprints are SHA-256 of each model's training predictions rounded to 1e-10; "
        "the read refits and must reproduce them before it opens the cTrader bars, and refuses "
        "unless ai-service/app/research equals code_commit and the worktree is clean",
        "fred_modified_utc_note": "modified_utc is the file time in the worktree at the freeze "
        "(the checkout time), not the download time (browser download, 2026-12-04 ~13:35 UTC)",
    }
    out.write_text(json.dumps(record, indent=2, default=str) + "\n")
    return record


# ------------------------------------------------------------------------------- read


def committed(path: Path) -> bool:
    # git runs in ai-service/; ":(top)" makes the repo-root-relative path match (bug found at
    # the first read attempt, 2026-12-11: without it every committed file looked uncommitted).
    rel = ":(top)" + path.resolve().relative_to(ROOT.parent).as_posix()
    return bool(git("log", "-1", "--format=%H", "--", rel)) and not git(
        "status", "--porcelain", "--", rel
    )


RESEARCH_CODE = ":(top)ai-service/app/research"


def code_identity(code_commit: str) -> None:
    """Refuse unless the worktree is clean and the research code is the frozen code (Fadi,
    2026-12-10): ``git diff`` of ``ai-service/app/research`` between the freeze's code commit and
    HEAD must be empty."""
    dirty = git("status", "--porcelain", "--untracked-files=no")
    if dirty:
        raise RuntimeError(f"the worktree is not clean: nothing is read\n{dirty}")
    if not code_commit or git("cat-file", "-t", code_commit) != "commit":
        raise RuntimeError(f"the frozen code commit {code_commit!r} is not in this repository")
    changed = git("diff", "--name-only", code_commit, "HEAD", "--", RESEARCH_CODE)
    if changed:
        raise RuntimeError(f"research code differs from the frozen {code_commit[:7]}:\n{changed}")


def preflight(freeze_path: Path, result_path: Path, train: pd.DataFrame, d: str) -> dict:
    """Every refusal that must hold before a 2026 price is read."""
    if result_path.exists():
        raise RuntimeError(f"{result_path} exists: the final test is read once (§8)")
    if not freeze_path.exists() or not committed(freeze_path):
        raise RuntimeError("final_freeze.json must be committed, unchanged, before the read (§5)")
    rec = json.loads(freeze_path.read_text())
    if rec["D"] != d:
        raise ValueError(f"D {d} differs from the frozen D {rec['D']}")
    code_identity(rec["code_commit"])
    now = refit(train)
    for name, m in rec["models"].items():
        if now[name]["fingerprint_sha256"] != m["fingerprint_sha256"]:
            raise RuntimeError(f"{name} does not reproduce its frozen fit: nothing is read")
    return rec


def bid_bar_check(bars: pd.DataFrame, d: str) -> dict:
    """§2: one source, bid basis, bars after D refused, live capture against backfill reported."""
    if bars.index.max() >= d_end(d) + pd.Timedelta(hours=2):
        raise ValueError("the export holds bars after D + 1 day + 2 h: data after D stays unread")
    sources = sorted(bars.source.dropna().unique())
    if len(sources) != 1:
        raise ValueError(f"the export must hold one source, got {sources}")
    spread_missing = float(bars.spread.isna().mean())
    out = {
        "source": sources[0],
        "bars": len(bars),
        "first": str(bars.index.min()),
        "last": str(bars.index.max()),
        "price_side": "bid, taken from the backend code and not measured from the export "
        "(backend/app/feeds/ctrader/candles.py builds live bars on the bid; cTrader history trend "
        "bars are bid bars)",
        "spread_missing_share": spread_missing,
        "spread_rule_applied": spread_missing > SPREAD_MISSING_MAX,
    }
    live = bars.spread.notna()  # a bar built live carries a spread; a backfilled trend bar none
    out["capture"] = {
        "live_share_by_spread": float(live.mean()),
        "backfilled_share_by_spread": float((~live).mean()),
        "rule": "the live builder writes a spread and keep_live never overwrites it; history "
        "trend bars carry none",
    }
    if "received_at" in bars:
        lag = (pd.to_datetime(bars.received_at, utc=True) - bars.index).dt.total_seconds()
        out["capture"]["received_within_5_min_share"] = float((lag <= 300).mean())
        out["capture"]["received_lag_median_s"] = float(np.nanmedian(lag))
    by_month = live.groupby(bars.index.strftime("%Y-%m")).mean().round(4).to_dict()
    out["capture"]["live_share_by_month"] = by_month
    return out


def test_frame(minutes, calendar, train, table, u, d, spread_rule: bool) -> pd.DataFrame:
    """The 2026 clusters with the registered rules: G3, targets, stage A (the lead's past median
    from training outcomes plus 2026 outcomes closed before t0), G4 stage B, stage C, E7, M3."""
    from app.research import news_e7

    sparse = set(ni.sparse_days(minutes))
    minutes = minutes.loc[~minutes.index.floor("D").isin(sparse)]
    rows = ni.clusters(calendar)
    rows = rows[(rows.t0 >= TEST_FROM) & (rows.t0 < d_end(d))].reset_index(drop=True)
    gates = pd.DataFrame([ni.g3(minutes, t) for t in rows.t0])
    tg = pd.DataFrame([ni.targets(minutes, t) for t in rows.t0])
    sc = pd.DataFrame([ni.stage_c(minutes, t) for t in rows.t0])
    frame = pd.concat([rows, gates, tg, sc], axis=1)
    frame.loc[frame.overlap_60, ["y60", "y60_close", "y_e4"]] = np.nan
    history = pd.concat(
        [train[["lead", "t0", "y60"]], frame.loc[frame.ok, ["lead", "t0", "y60"]]],
        ignore_index=True,
    )
    a = ni.stage_a(minutes, rows, history).drop(columns=["lead", "n_releases", "n_high", "fomc"])
    frame = frame.merge(a.drop(columns=["fomc_sep", "non_usd"]), on="t0")
    if spread_rule:  # §2: spread missing on more than 10% of bars
        frame["spread_p"] = float(train.spread_p.median())
    frame = nr.restage_b(frame, calendar)
    frame = news_e7.add_features(frame, table, ni.surprise_z(nr.g4_calendar(calendar)))
    frame = nm.usable(frame)
    if u is not None:
        frame = nr.with_m3(frame, u, nr.LOCKBOX)
    return frame.assign(sparse_days=len(sparse))


def m3_days_with_bars(minutes: pd.DataFrame, d: str, m3_calendar: Path | None = None):
    """M3's daily inputs for 2026 days from 15m / 4h bars built from the cTrader 1-minute bars,
    after the INZO store's days (to 2026-01-09) so the HAR terms have their history."""
    from app.data import aggregate as ag
    from app.research import gold_lab as gl
    from app.research import vol_forecast as vf
    from app.scoring import volatility as vs

    fr = gl.load()
    bars = minutes.reset_index().rename(columns={"index": "ts_utc"})
    bars = bars.assign(tick_volume=0)
    m15 = ag.aggregate(bars, "15m", ni.MIN)
    h4 = ag.aggregate(bars, "4h", ni.MIN)
    m15 = pd.concat([fr["15m"], m15[m15.ts_utc >= TEST_FROM]], ignore_index=True)
    h4 = pd.concat([fr["4h"], h4[h4.ts_utc >= TEST_FROM]], ignore_index=True)
    cal = pd.read_parquet(m3_calendar or vf.CAL)
    last = pd.Timestamp(d)
    return vf.features(m15, h4, cal, last=last, step=vs.STEP)


def compare(r: pd.DataFrame, cand: str, base: str, seed: int) -> dict:
    d = (r[cand] - r[base]).to_numpy()
    from app.research import decide as dc

    (star,), _ = dc.bootstrap([d], dc.block_ids(r.t0), nr.BOOT, np.random.default_rng(seed))
    p = (1 + np.count_nonzero(star >= 0)) / (nr.BOOT + 1)
    return {
        "difference": float(d.mean()),
        "p_one_sided": float(p),
        "ci95": [float(np.percentile(star, 2.5)), float(np.percentile(star, 97.5))],
    }


def score(train: pd.DataFrame, test: pd.DataFrame, target: str, names) -> tuple:
    leads = sorted(train.lead.unique())
    y = test[target].to_numpy()
    q = {m: fit_predict(m, train, test, leads) for m in names}
    r = pd.DataFrame(
        {
            "t0": test.t0.to_numpy(),
            "lead": test.lead.to_numpy(),
            **{m: nm.pinball(y, v) for m, v in q.items()},
        }
    )
    cov = {m: (y >= v[:, 0]) & (y <= v[:, 2]) for m, v in q.items()}
    return r, q, cov


def coverage_table(r: pd.DataFrame, cov: dict) -> dict:
    out = {}
    for m, c in cov.items():
        g = pd.Series(c).groupby(r.lead.to_numpy())
        out[m] = {
            "overall": float(np.mean(c)),
            "by_lead": g.agg(["mean", "size"]).round(4).to_dict("index"),
            "by_month": pd.Series(c)
            .groupby(r.t0.dt.strftime("%Y-%m").to_numpy())
            .mean()
            .round(4)
            .to_dict(),
        }
    return out


def read(
    frame,
    calendar,
    table,
    u_train,
    minutes,
    d,
    m3_calendar=None,
    freeze_path: Path = FREEZE,
    result_path: Path = RESULT,
    bars_source: dict | None = None,
) -> dict:
    train = training(frame, calendar, table, u_train)
    rec = preflight(freeze_path, result_path, train, d)  # nothing from 2026 is read before this
    check = bid_bar_check(minutes, d)
    u = m3_days_with_bars(minutes, d, m3_calendar) if u_train is not None else None
    test = test_frame(
        minutes,
        calendar[calendar.ts_utc < d_end(d)],
        train,
        table,
        u,
        d,
        check["spread_rule_applied"],
    )
    r1, _, cov1 = score(train, test, "y60", P1_MODELS)
    f1 = compare(r1, "E7_QL", "B2", SEED_P1)
    f2 = compare(r1, "E7_QL", "E1_QL", SEED_P1)
    adj1 = nr.holm({"F1": f1["p_one_sided"], "F2": f2["p_one_sided"]})
    tr2, te2 = part2_rows(train), part2_rows(test)
    r2, q2, cov2 = score(tr2, te2, "y_e4", P2_MODELS)
    f3 = compare(r2, "C_QL", "B_QL", SEED_P2)
    f4 = compare(r2, "C_QL", "BC", SEED_P2)
    adj2 = nr.holm({"F3": f3["p_one_sided"], "F4": f4["p_one_sided"]})
    for k, f, adj in (("F1", f1, adj1), ("F2", f2, adj1), ("F3", f3, adj2), ("F4", f4, adj2)):
        f["p_holm"] = adj[k]
        f["passes"] = bool(f["difference"] < 0 and adj[k] < 0.05)
        f["verdict"] = "passes" if f["passes"] else "inconclusive (non-pass, MDE above effect)"
    cov_b2 = coverage_table(r1, {"B2": cov1["B2"]})["B2"]
    flagged = [
        k
        for k, v in cov_b2["by_lead"].items()
        if not COVERAGE_FLAG[0] <= v["mean"] <= COVERAGE_FLAG[1]
    ]
    result = {
        "registration": "docs/news/PREREG_E7_FINAL.md",
        "freeze_commit": git("log", "-1", "--format=%H", "--", str(freeze_path)),
        "code_commit": git("rev-parse", "HEAD"),
        "D": d,
        # the export the read used (Fadi, 2026-12-11: the same CSV as the refused attempt)
        "bars_source": bars_source,
        "bid_bar_check": check,
        "clusters": {
            "usable_y60": len(test),
            "part2": len(te2),
            "sparse_days": int(test.sparse_days.iloc[0]) if len(test) else 0,
        },
        "part1": {
            "mean_loss": {m: float(r1[m].mean()) for m in P1_MODELS},
            "F1": f1,
            "F2": f2,
            "E1_QL_minus_B2_reported": compare(r1, "E1_QL", "B2", SEED_P1),
            "loss_by_month": r1.groupby(r1.t0.dt.strftime("%Y-%m"))[list(P1_MODELS)]
            .mean()
            .round(5)
            .to_dict("index"),
            "loss_by_lead": r1.groupby("lead")[list(P1_MODELS)].mean().round(5).to_dict("index"),
            "coverage": coverage_table(r1, cov1),
        },
        "part2": {
            "mean_loss": {m: float(r2[m].mean()) for m in P2_MODELS},
            "F3": f3,
            "F4": f4,
            "loss_by_month": r2.groupby(r2.t0.dt.strftime("%Y-%m"))[list(P2_MODELS)]
            .mean()
            .round(5)
            .to_dict("index"),
            "loss_by_lead": r2.groupby("lead")[list(P2_MODELS)].mean().round(5).to_dict("index"),
            "coverage": coverage_table(r2, cov2),
            "band_dollars_display": dollar_band(te2, q2["C_QL"], minutes),
        },
        "b2_display": {
            "coverage": cov_b2,
            "leads_outside_45_65": flagged,
            "frozen_fingerprint": rec["models"]["B2"]["fingerprint_sha256"],
        },
        "serving": "nothing is served without a separate decision from Fadi (§10, P2.6, P2.7)",
    }
    result_path.write_text(json.dumps(result, indent=2, default=str) + "\n")
    return result


def dollar_band(test: pd.DataFrame, q: np.ndarray, minutes: pd.DataFrame) -> dict:
    """Median dollar width of stage C's 20-80 band for NFP, CPI and FOMC clusters (display only):
    P x (exp(q80) - exp(q20)), P the close at t0 - 1m."""
    out = {}
    for lead in DISPLAY_LEADS:
        m = test.lead.eq(lead).to_numpy()
        if not m.any():
            continue
        p = np.array([ni.reference_close(minutes, t) for t in test.t0[m]])
        width = p * (np.exp(q[m, 2]) - np.exp(q[m, 0]))
        out[lead] = {"clusters": int(m.sum()), "median_width_usd": float(np.median(width))}
    return out


# ------------------------------------------------------------------------------- B2 display (P2.7)


def b2_params(train: pd.DataFrame) -> dict:
    """The frozen B2 (``news_models.b2`` fitted on every training row) as numbers a live service
    can apply: OLS of y_60 on the lead's median and log_rv_hour, plus the 0.2 / 0.8 residual
    quantiles. Checked here: applied to the training rows it gives exactly ``nm.b2``."""
    y = train[nm.TARGET].to_numpy()
    med_tr = train.past_median_y60.fillna(train[nm.TARGET].median()).to_numpy()
    rv_fill = float(train.log_rv_hour.median())
    x = np.column_stack([np.ones(len(train)), med_tr, train.log_rv_hour.fillna(rv_fill)])
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    lo, hi = np.quantile(y - x @ beta, [nm.QUANTILES[0], nm.QUANTILES[2]])
    pooled = float(np.quantile(y, nm.QUANTILES[1]))
    medians = {}
    for lead, past in train.groupby("lead")[nm.TARGET]:
        if len(past) >= ni.MIN_HISTORY:
            medians[str(lead)] = float(np.quantile(past, nm.QUANTILES[1]))
    out = {
        "intercept": float(beta[0]),
        "coef_lead_median": float(beta[1]),
        "coef_log_rv_hour": float(beta[2]),
        "resid_q20": float(lo),
        "resid_q80": float(hi),
        "log_rv_hour_fill": rv_fill,
        "pooled_median": pooled,
        "lead_median": medians,
        "min_history": ni.MIN_HISTORY,
    }
    check = b2_apply(out, train.lead, train.log_rv_hour)
    q = nm.predict("B2", train, train, sorted(train.lead.unique()))
    if not np.allclose(check, q, rtol=0, atol=1e-9):
        raise AssertionError("b2_params does not reproduce news_models.b2 on the training rows")
    return out


def b2_apply(params: dict, leads, log_rv_hour) -> np.ndarray:
    """B2's sorted (q20, q50, q80) of y_60 for each row, from ``b2_params``."""
    med = np.array(
        [params["lead_median"].get(str(lead), params["pooled_median"]) for lead in leads]
    )
    rv = pd.Series(log_rv_hour, dtype=float).fillna(params["log_rv_hour_fill"]).to_numpy()
    mean = params["intercept"] + params["coef_lead_median"] * med + params["coef_log_rv_hour"] * rv
    q = np.column_stack([mean + params["resid_q20"], mean, mean + params["resid_q80"]])
    return np.sort(q, axis=1)


def write_b2_params(
    train: pd.DataFrame,
    freeze_path: Path = FREEZE,
    result_path: Path | None = None,
    out: Path = B2_PARAMS,
) -> dict:
    """``app/config/news_b2_v1.json``: the frozen B2 after its fingerprint matches the freeze.
    Without the read's result, ``coverage`` is null and the service shows nothing (P2.7 (2));
    with it, each lead's 2026 cTrader coverage and whether it is inside 45-65% (P2.7 (3))."""
    rec = json.loads(freeze_path.read_text())
    leads = sorted(train.lead.unique())
    fp = fingerprint(fit_predict("B2", train, train, leads))
    if fp != rec["models"]["B2"]["fingerprint_sha256"]:
        raise RuntimeError("B2 refitted now does not match the freeze fingerprint: not written")
    coverage = None
    if result_path is not None:
        res = json.loads(result_path.read_text())
        if res["b2_display"]["frozen_fingerprint"] != fp:
            raise RuntimeError("the result was read with another B2")
        by_lead = res["b2_display"]["coverage"]["by_lead"]
        coverage = {
            "source": "cTrader XAU/USD 2026-01-12 to D (single read)",
            "result_commit": git("log", "-1", "--format=%H", "--", str(result_path)),
            "overall": res["b2_display"]["coverage"]["overall"],
            "by_lead": {
                k: {
                    "coverage": float(v["mean"]),
                    "clusters": int(v["size"]),
                    "inside_45_65": bool(COVERAGE_FLAG[0] <= v["mean"] <= COVERAGE_FLAG[1]),
                }
                for k, v in by_lead.items()
            },
        }
    params = {
        "version": "news-b2-v1",
        "registration": "docs/news/PREREG_NEWS_REVISED.md Addendum 2; PREREG_E7_FINAL.md P2.7",
        "label": "descriptive baseline and size estimate (no direction); not a model that passed",
        "target": "y_60 = log(range of [t0, t0+60m) / P), P = close of the bar at t0-1m",
        "freeze_fingerprint_sha256": fp,
        "training_rows": len(train),
        "b2": b2_params(train),
        "coverage_band": list(COVERAGE_FLAG),
        "coverage": coverage,
    }
    out.write_text(json.dumps(params, indent=2) + "\n")
    return params


# ------------------------------------------------------------------------------- report


def _f(x, nd=4) -> str:
    return "n/a" if x is None else f"{x:+.{nd}f}" if isinstance(x, float) else str(x)


def report(result_path: Path = RESULT, out: Path = REPORT) -> str:
    """``docs/news/final_result.md`` from ``final_result.json``: numbers only, no reading of
    bars. The verdict rules are those of the registration (Holm within each pair)."""
    r = json.loads(result_path.read_text())
    lines = [
        "# 2026 cTrader final test: result",
        "",
        f"Registration: `{r['registration']}`. Freeze commit `{r['freeze_commit'][:7]}`, code "
        f"commit `{r['code_commit'][:7]}`, D = {r['D']}. Read once; this file is generated by "
        "`python -m app research news-impact final report`.",
        "",
    ]
    src = r.get("bars_source")
    if src:
        lines += [
            f"Bars: `{src['file']}`, {src['rows']:,} rows, SHA-256 `{src['sha256']}`.",
            "",
        ]
    lines += [
        "## Verdicts",
        "",
        "| Test | Comparison | Difference (pinball) | 95% CI | p one-sided | p Holm | Verdict |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    names = {
        "F1": "E7_QL vs B2 (y_60)",
        "F2": "E7_QL vs E1_QL (y_60)",
        "F3": "C_QL vs B_QL (y_e4)",
        "F4": "C_QL vs BC (y_e4)",
    }
    for part, keys in (("part1", ("F1", "F2")), ("part2", ("F3", "F4"))):
        for k in keys:
            f = r[part][k]
            ci = f.get("ci95") or [None, None]
            lines.append(
                f"| {k} | {names[k]} | {_f(f['difference'])} | {_f(ci[0])} to {_f(ci[1])} | "
                f"{f['p_one_sided']:.4f} | {f['p_holm']:.4f} | {f['verdict']} |"
            )
    c, b = r["clusters"], r["bid_bar_check"]
    lines += [
        "",
        f"Clusters: {c['usable_y60']} usable for y_60, {c['part2']} for Part 2.",
        "",
        "## Bid-bar check (§2)",
        "",
        "The price side (bid) is taken from the backend code that writes the bars, not measured "
        "from the export.",
        "",
        "```json",
        json.dumps(b, indent=2, default=str),
        "```",
        "",
        "## Mean losses",
        "",
    ]
    for part in ("part1", "part2"):
        for m, v in r[part]["mean_loss"].items():
            lines.append(f"- {part} {m}: {v:.5f}")
    d = r["b2_display"]
    lines += [
        "",
        "## B2 display (P2.7, descriptive baseline)",
        "",
        f"Overall 20-80 coverage on cTrader 2026: {d['coverage']['overall']:.3f}. Leads outside "
        f"45-65% (hidden or flagged): {', '.join(d['leads_outside_45_65']) or 'none'}.",
        "",
        "| Lead | Coverage | Clusters |",
        "| --- | --- | --- |",
    ]
    for k, v in d["coverage"]["by_lead"].items():
        lines.append(f"| {k} | {v['mean']:.3f} | {v['size']} |")
    band = r["part2"].get("band_dollars_display") or {}
    if band:
        lines += ["", "## Stage C band in dollars (display only)", ""]
        for k, v in band.items():
            lines.append(f"- {k}: median width ${v['median_width_usd']:.2f} ({v['clusters']})")
    lines += ["", f"Serving: {r['serving']}", ""]
    text = "\n".join(lines)
    out.write_text(text, encoding="utf-8")
    return text


# ------------------------------------------------------------------------------- CLI


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m app research news-impact final")
    ap.add_argument(
        "cmd", choices=("freeze", "read", "report", "b2-params", "shadow", "shadow-check")
    )
    ap.add_argument("--clusters", type=Path, help="build 2012-01-01..2026-01-10")
    ap.add_argument("--calendar", type=Path, help="calendar.parquet (MT5)")
    ap.add_argument("--gvz", type=Path, help="FRED GVZCLS csv, downloaded after D")
    ap.add_argument("--dgs2", type=Path, help="FRED DGS2 csv, downloaded after D")
    ap.add_argument("--m3-calendar", type=Path, default=None, help="default: vol_forecast.CAL")
    ap.add_argument("--no-m3", action="store_true", help="tests only: skip M3")
    ap.add_argument("--d", default=D_DEFAULT)
    ap.add_argument("--stamps", type=Path, default=None, help="freeze: bar timestamps (ts_utc)")
    ap.add_argument("--bars", type=Path, default=None, help="read: export of final_export_2026.sql")
    ap.add_argument(
        "--result", type=Path, default=None, help="b2-params: final_result.json (after the read)"
    )
    args = ap.parse_args(argv)
    if args.cmd == "report":
        print(report())
        return 0
    if args.cmd == "shadow-check":
        from app.research import news_shadow

        print(json.dumps(news_shadow.check(), indent=2, default=str))
        return 0
    for name in ("clusters", "calendar", "gvz", "dgs2"):
        if getattr(args, name) is None:
            ap.error(f"{args.cmd} needs --{name}")
    frame = pd.read_parquet(args.clusters)
    calendar = pd.read_parquet(args.calendar)
    if args.cmd != "shadow":  # the shadow scores clusters after D (plan §1)
        calendar = calendar[calendar.ts_utc < d_end(args.d)]
    table = nr.e7_table(args.gvz, args.dgs2)
    u = None if args.no_m3 else nr.m3_days(args.m3_calendar)
    if args.cmd == "b2-params":
        params = write_b2_params(training(frame, calendar, table, u), result_path=args.result)
        print(
            json.dumps({k: params[k] for k in ("version", "training_rows", "coverage")}, indent=2)
        )
        return 0
    if args.cmd == "freeze":
        stamps = None
        if args.stamps is not None:
            stamps = (
                pd.read_parquet(args.stamps, columns=["ts_utc"]).set_index("ts_utc").sort_index()
            )
        rec = freeze(frame, calendar, table, u, args.d, args.calendar, stamps)
        print(json.dumps({k: rec[k] for k in ("D", "counts_2026_no_prices", "models")}, indent=2))
        return 0
    if args.bars is None:
        ap.error(f"{args.cmd} needs --bars")
    bars = pd.read_parquet(args.bars) if args.bars.suffix == ".parquet" else pd.read_csv(args.bars)
    bars["ts_utc"] = pd.to_datetime(bars.pop("ts") if "ts" in bars else bars.ts_utc, utc=True)
    minutes = bars.set_index("ts_utc").sort_index()
    if args.cmd == "shadow":
        from app.research import news_shadow

        info = news_shadow.run(frame, calendar, table, u, minutes, args.bars, args.m3_calendar)
        print(json.dumps(info, indent=2, default=str))
        return 0
    source = {"file": args.bars.name, "sha256": sha256(args.bars), "rows": len(bars)}
    res = read(frame, calendar, table, u, minutes, args.d, args.m3_calendar, bars_source=source)
    print(json.dumps({k: res[k] for k in ("bid_bar_check", "clusters")}, indent=2, default=str))
    for part, keys in (("part1", ("F1", "F2")), ("part2", ("F3", "F4"))):
        for k in keys:
            print(k, res[part][k]["verdict"], res[part][k]["difference"], res[part][k]["p_holm"])
    return 0
