"""Stage C shadow run, Option A: weekly batch replay (docs/news/STAGE_C_SHADOW_PLAN.md).

    python -m app research news-impact final shadow --clusters PATH --calendar PATH --gvz PATH
        --dgs2 PATH --bars PATH [--m3-calendar PATH]
    python -m app research news-impact final shadow-check

Each run takes a fresh read-only export of the cTrader 1-minute bars from 2026-01-11 on (with
``spread`` and ``received_at``) and a fresh MT5 calendar, rebuilds the clusters with the read's
own ``test_frame`` and scores the frozen C_QL, BC (on ``y_e4``) and E1_QL (on ``y_60``,
descriptive) on clusters from ``SHADOW_FROM`` whose outcome hour has closed. The three models are
refitted on the registered training rows and must reproduce their fingerprints in
``final_freeze.json`` before any shadow row is computed.

A cluster is scored only if every bar in [t0 - 60m, t0 + 60m) was built live (it carries a spread
and was received within ``LIVE_LAG_S`` of its close); other clusters are logged as skipped with
the reason. Rows are appended to ``docs/news/shadow/rows.csv`` and never rewritten; each run adds
a line to ``docs/news/shadow/runs.csv``. No price is written: quantiles and outcomes are in log
units, widths in dollars. The research code must stay as it was at the first run (restart rule)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from app.research import news_final as nf
from app.research import news_impact as ni
from app.research import news_models as nm

SHADOW_DIR = nf.DOCS / "shadow"
ROWS = SHADOW_DIR / "rows.csv"
RUNS = SHADOW_DIR / "runs.csv"
CHECK = SHADOW_DIR / "check.md"
# Decision 2026-12-11 (plan §6): the first minute after the read's export (D + 1 day + 2 h), so
# every shadow bar is one the read never loaded and all of them are live-capture months.
SHADOW_FROM = pd.Timestamp("2026-11-11 02:00", tz="UTC")
LIVE_LAG_S = 120  # received within 2 minutes of the bar's close (plan §1)
MODELS = ("C_QL", "BC", "E1_QL")
TEST_LOSS = 0.1132  # C_QL's mean pinball on y_e4 in the single read (final_result.json)
COVERAGE_BAND = (0.55, 0.65)
MIN_SCORED = 30
MIN_DAYS = 28
BOOT, SEED = 10_000, 20261211


def research_tree() -> str:
    """Git tree id of ai-service/app/research at HEAD: equal trees mean equal research code."""
    return nf.git("rev-parse", "HEAD:ai-service/app/research")


def live_mask(minutes: pd.DataFrame) -> pd.Series:
    """A bar built live: it carries a spread (the live builder writes one, history bars none) and,
    where the export has ``received_at``, it arrived within LIVE_LAG_S of its close."""
    live = minutes.spread.notna()
    if "received_at" in minutes:
        close = minutes.index + ni.MIN
        lag = (pd.to_datetime(minutes.received_at, utc=True) - close).dt.total_seconds()
        live &= pd.Series(lag.to_numpy() <= LIVE_LAG_S, index=minutes.index)
    return live


def window_live(minutes: pd.DataFrame, live: pd.Series, t0: pd.Timestamp) -> bool:
    w = ni.window(minutes, t0 - 60 * ni.MIN, t0 + 60 * ni.MIN)
    return bool(len(w)) and bool(live.loc[w.index].all())


def check_models(train: pd.DataFrame, freeze_path: Path = nf.FREEZE) -> dict:
    """Refit the three models on the registered training rows; refuse unless each reproduces its
    frozen fingerprint."""
    rec = json.loads(freeze_path.read_text())
    leads = sorted(train.lead.unique())
    p2 = nf.part2_rows(train)
    out = {}
    for name in MODELS:
        rows = p2 if name in nf.P2_MODELS else train
        fp = nf.fingerprint(nf.fit_predict(name, rows, rows, leads))
        if fp != rec["models"][name]["fingerprint_sha256"]:
            raise RuntimeError(f"{name} does not reproduce its frozen fit: no shadow row written")
        out[name] = fp
    return out


def rows_for(train, test, all_clusters, minutes, live, last_bar) -> pd.DataFrame:
    """One row per cluster from SHADOW_FROM whose outcome hour closed by the last bar."""
    closed = all_clusters.t0 + 61 * ni.MIN <= last_bar + ni.MIN
    todo = all_clusters[(all_clusters.t0 >= SHADOW_FROM) & closed].reset_index(drop=True)
    p2_train, p2_test = nf.part2_rows(train), nf.part2_rows(test)
    usable = set(test.t0)
    part2 = set(p2_test.t0)
    q = {}
    if len(p2_test):
        leads2 = sorted(p2_train.lead.unique())
        for m in ("C_QL", "BC"):
            q[m] = pd.DataFrame(
                nf.fit_predict(m, p2_train, p2_test, leads2), index=p2_test.t0.to_numpy()
            )
    if len(test):
        leads1 = sorted(train.lead.unique())
        q["E1_QL"] = pd.DataFrame(
            nf.fit_predict("E1_QL", train, test, leads1), index=test.t0.to_numpy()
        )
    by_t0 = test.set_index("t0")
    out = []
    for r in todo.itertuples(index=False):
        t0 = r.t0
        row = {"t0": t0, "lead": r.lead, "events": "|".join(r.events)}
        is_live = window_live(minutes, live, t0)
        if t0 not in usable:
            row.update(status="skipped", reason="not usable (G3, overlap or no target)")
        elif not is_live:
            row.update(status="skipped", reason="backfill or late bar in [t0-60m, t0+60m)")
        elif t0 not in part2:
            row.update(status="skipped", reason="no valid z or stage C bars (Part 2 rows)")
        else:
            row.update(status="scored", reason="")
        if t0 in usable:
            f = by_t0.loc[t0]
            p = float(f.P)
            row.update(y60=float(f.y60), y_e4=float(f.y_e4))
            for m in ("E1_QL", "C_QL", "BC"):
                if m in q and t0 in q[m].index:
                    v = q[m].loc[t0].to_numpy()
                    y = row["y60"] if m == "E1_QL" else row["y_e4"]
                    row.update(
                        {
                            f"{m}_q20": v[0],
                            f"{m}_q50": v[1],
                            f"{m}_q80": v[2],
                            f"{m}_loss": float(nm.pinball(np.array([y]), v[None, :])[0]),
                            f"{m}_covered": bool(v[0] <= y <= v[2]),
                            f"{m}_width_usd": round(p * (np.exp(v[2]) - np.exp(v[0])), 2),
                        }
                    )
        out.append(row)
    return pd.DataFrame(out)


def append(new: pd.DataFrame, run: dict, rows_path: Path = ROWS, runs_path: Path = RUNS) -> int:
    """Append rows for clusters after the last logged one; never rewrite a row."""
    rows_path.parent.mkdir(parents=True, exist_ok=True)
    if runs_path.exists():
        first = pd.read_csv(runs_path).iloc[0]
        if first.research_tree != run["research_tree"]:
            raise RuntimeError(
                "app/research differs from the first shadow run: the restart rule applies "
                "(plan §3), start a new shadow directory"
            )
    old = pd.read_csv(rows_path, parse_dates=["t0"]) if rows_path.exists() else None
    if old is not None and len(old):
        new = new[new.t0 > pd.to_datetime(old.t0, utc=True).max()]
    if len(new):
        new.to_csv(rows_path, mode="a", header=old is None, index=False)
    run = {**run, "new_rows": len(new), "new_scored": int(new.status.eq("scored").sum())}
    pd.DataFrame([run]).to_csv(runs_path, mode="a", header=not runs_path.exists(), index=False)
    return len(new)


def run(frame, calendar, table, u_train, minutes, bars_path: Path, m3_calendar=None) -> dict:
    dirty = nf.git("status", "--porcelain", "--untracked-files=no")
    if dirty:
        raise RuntimeError(f"the worktree is not clean: no shadow row is written\n{dirty}")
    train = nf.training(frame, calendar, table, u_train)
    fps = check_models(train)
    last_bar = minutes.index.max()
    d = (last_bar - pd.Timedelta(days=1)).strftime("%Y-%m-%d")  # clusters to the last bar's day
    u = nf.m3_days_with_bars(minutes, d, m3_calendar) if u_train is not None else None
    test = nf.test_frame(minutes, calendar, train, table, u, d, spread_rule=True)
    cal = calendar[calendar.ts_utc < nf.d_end(d)]
    sparse = set(ni.sparse_days(minutes))
    all_clusters = ni.clusters(cal)
    all_clusters = all_clusters[~all_clusters.t0.dt.floor("D").isin(sparse)]
    new = rows_for(train, test, all_clusters, minutes, live_mask(minutes), last_bar)
    info = {
        "run_utc": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"),
        "code_commit": nf.git("rev-parse", "HEAD"),
        "research_tree": research_tree(),
        "bars_file": bars_path.name,
        "bars_sha256": nf.sha256(bars_path),
        "bars_rows": len(minutes),
        "last_bar": str(last_bar),
        "calendar_sha256": hashlib.sha256(
            pd.util.hash_pandas_object(calendar, index=False).to_numpy().tobytes()
        ).hexdigest(),
        "fingerprints": ";".join(f"{k}={v[:12]}" for k, v in fps.items()),
    }
    n = append(new, info)
    return {**info, "new_rows": n}


# ------------------------------------------------------------------------------- the check


def clopper_pearson(k: int, n: int, level: float = 0.95) -> tuple[float, float]:
    from scipy.stats import beta

    a = (1 - level) / 2
    lo = 0.0 if k == 0 else float(beta.ppf(a, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(1 - a, k + 1, n - k))
    return lo, hi


def check(rows_path: Path = ROWS, out: Path = CHECK, final: bool = False) -> dict:
    """Plan §4. Before 4 weeks and 30 scored clusters it reports progress only (no verdict)."""
    rows = pd.read_csv(rows_path, parse_dates=["t0"])
    s = rows[rows.status.eq("scored")]
    n = len(s)
    days = (s.t0.max() - s.t0.min()).days if n else 0
    res: dict = {
        "scored": n,
        "skipped": rows.status.eq("skipped").groupby(rows.reason).sum().to_dict(),
        "days": days,
    }
    if n:
        k = int(s.C_QL_covered.sum())
        lo, hi = clopper_pearson(k, n)
        loss = s.C_QL_loss.to_numpy()
        rng = np.random.default_rng(SEED)
        boot = rng.choice(loss, size=(BOOT, n), replace=True).mean(axis=1)
        b_lo, b_hi = (float(x) for x in np.quantile(boot, [0.025, 0.975]))
        diff = (s.C_QL_loss - s.BC_loss).to_numpy()
        res.update(
            coverage={"k": k, "n": n, "point": k / n, "cp95": [lo, hi]},
            loss={"mean": float(loss.mean()), "boot95": [b_lo, b_hi], "test": TEST_LOSS},
            c_minus_bc={"mean": float(diff.mean())},
            coverage_pass=bool(hi >= COVERAGE_BAND[0] and lo <= COVERAGE_BAND[1]),
            loss_pass=bool(b_lo <= TEST_LOSS),
        )
        e1 = rows[rows.E1_QL_loss.notna() & rows.status.eq("scored")] if "E1_QL_loss" in rows else s
        if len(e1):
            res["e1_ql_descriptive"] = {
                "n": len(e1),
                "mean_loss": float(e1.E1_QL_loss.mean()),
                "coverage": float(e1.E1_QL_covered.mean()),
            }
    ready = n >= MIN_SCORED and days >= MIN_DAYS
    res["ready"] = ready
    if ready:
        res["verdict"] = "pass" if res["coverage_pass"] and res["loss_pass"] else "fail"
    out.write_text(_report(res), encoding="utf-8")
    return res


def _report(r: dict) -> str:
    lines = [
        "# Stage C shadow: progress and check",
        "",
        "Generated by `python -m app research news-impact final shadow-check` from `rows.csv`.",
        f"Rules: `docs/news/STAGE_C_SHADOW_PLAN.md` §4. Verdict only after {MIN_SCORED} scored "
        f"clusters and {MIN_DAYS} days.",
        "",
        f"- Scored clusters: {r['scored']} over {r['days']} days",
        f"- Skipped: {r['skipped']}",
    ]
    if "coverage" in r:
        c, lo = r["coverage"], r["loss"]
        lines += [
            f"- Coverage 20-80: {c['k']}/{c['n']} = {c['point']:.3f}, Clopper-Pearson 95% "
            f"{c['cp95'][0]:.3f} to {c['cp95'][1]:.3f} (overlaps 55-65%: {r['coverage_pass']})",
            f"- C_QL mean pinball: {lo['mean']:.4f}, bootstrap 95% {lo['boot95'][0]:.4f} to "
            f"{lo['boot95'][1]:.4f}; test {lo['test']} (not clearly worse: {r['loss_pass']})",
            f"- C_QL minus BC (descriptive): {r['c_minus_bc']['mean']:+.4f}",
        ]
        if "e1_ql_descriptive" in r:
            e = r["e1_ql_descriptive"]
            lines.append(
                f"- E1_QL on y_60 (descriptive): n {e['n']}, mean pinball {e['mean_loss']:.4f}, "
                f"coverage {e['coverage']:.3f}"
            )
    lines += ["", f"**Verdict: {r.get('verdict', 'not yet (progress only)')}**", ""]
    return "\n".join(lines)
