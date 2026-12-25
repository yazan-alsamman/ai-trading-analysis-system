"""The checks and figures of step E3a (docs/trader/reporting.md; brief parts C and E).

Every function takes the dataset's tables (pandas frames read from the private Parquet files)
and returns plain rows: aggregates only, never a price or a trade. The notebook
01_generator_check.ipynb plots them and saves them through ``reporting.save``.
"""

import json
import os
from dataclasses import replace
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

from tools.trader_synth.generator import PREREG_PATH, SESSIONS, TRENDS, VOLS, load_toml

STEP = "E3a"
SPLITS = ("train", "validation", "test")
PREREG, PREREG_SHA = load_toml(PREREG_PATH)
ARCHETYPES: list[str] = PREREG["counts"]["archetypes"]
SHORT = {
    "conservative": "Cons",
    "disciplined": "Disc",
    "aggressive": "Aggr",
    "gambler": "Gamb",
    "revenge": "Reven",
    "martingale": "Mart",
    "overtrader": "Over",
    "novice": "Nov",
}
DETECTORS = ["revenge", "martingale", "grid", "overtrading", "tilt", "no_stop", "stop_moved_away"]
KEY_FEATURES = [
    "risk_pct_median",
    "no_sl_rate",
    "trades_per_day_mean",
    "median_hold_minutes",
    "size_after_loss",
    "same_side_reentry",
    "win_rate",
    "hour_entropy",
]
LENGTH_BUCKETS = [(0, 19), (20, 49), (50, 99), (100, 299), (300, 10**9)]


def bucket(n: int) -> str:
    for lo, hi in LENGTH_BUCKETS:
        if lo <= n <= hi:
            return f"{lo}-{hi}" if hi < 10**9 else f"{lo}+"
    return "?"


# --- loading ------------------------------------------------------------------------------------


def dataset_folder(manifest: dict) -> Path:
    return Path(os.environ["TRADER_ANALYSIS_PRIVATE_DIR"]) / "synthetic" / manifest["dataset_id"]


def load_manifest(repo_datasets: Path, prefix: str = "e3a-") -> dict:
    """The committed manifest of the dataset whose id starts with ``prefix`` (e3a- or e3a2-)."""
    found = sorted(repo_datasets.glob(f"{prefix}*/manifest.json"))
    return json.loads(found[-1].read_text(encoding="utf-8"))


def load_tables(folder: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(traders, features) of all splits, one row per trader, joined by trader_id."""
    traders = pd.concat([pd.read_parquet(folder / f"{s}_traders.parquet") for s in SPLITS])
    features = pd.concat([pd.read_parquet(folder / f"{s}_features.parquet") for s in SPLITS])
    return traders.reset_index(drop=True), features.reset_index(drop=True)


def scored_features(score_config) -> list[str]:
    return list(score_config.score["features"])


# --- C1/C2: counts and strata ---------------------------------------------------------------------


def count_rows(traders: pd.DataFrame) -> list[dict]:
    """Pure traders by split x archetype x target length x year x realised regime."""
    pure = traders[traders.kind == "pure"].copy()
    pure["trend"] = pure["trend"].fillna("none")
    pure["volatility"] = pure["volatility"].fillna("none")
    keys = ["split", "first", "target", "start_year", "trend", "volatility"]
    grouped = pure.groupby(keys).size().reset_index(name="traders")
    return [
        {
            "split": r.split,
            "archetype": r.first,
            "target": int(r.target),
            "year": int(r.start_year),
            "trend": r.trend,
            "volatility": r.volatility,
            "traders": int(r.traders),
        }
        for r in grouped.itertuples()
    ]


def strata_summary(traders: pd.DataFrame) -> list[dict]:
    """Per split: cells (archetype x target x year x regime) the split allows, and how many are
    empty or thin (fewer than 3 pure traders)."""
    rows = []
    pure = traders[traders.kind == "pure"]
    for split in SPLITS:
        part = pure[pure.split == split]
        years = sorted(part.start_year.unique())
        counts = part.groupby(["first", "target", "start_year", "trend", "volatility"]).size()
        cells = [
            (a, t, y, tr, v)
            for a in ARCHETYPES
            for t in PREREG["strata"]["history_targets"]
            for y in years
            for tr in TRENDS
            for v in VOLS
        ]
        n = np.array([int(counts.get(c, 0)) for c in cells])
        rows.append(
            {
                "split": split,
                "years": f"{years[0]}-{years[-1]}" if years else "",
                "cells": len(cells),
                "empty": int((n == 0).sum()),
                "thin_1_2": int(((n > 0) & (n < 3)).sum()),
                "median_per_cell": float(np.median(n)),
                "no_regime": int(part.trend.isna().sum()),
            }
        )
    return rows


def regime_rows(traders: pd.DataFrame) -> list[dict]:
    """Planned vs realised regime of pure traders, by split."""
    pure = traders[traders.kind == "pure"]
    rows = []
    for split in SPLITS:
        part = pure[pure.split == split]
        same = (part.planned_trend == part.trend) & (part.planned_volatility == part.volatility)
        rows.append(
            {
                "split": split,
                "traders": len(part),
                "realised_as_planned": round(float(same.mean()), 3),
            }
        )
    return rows


def blend_rows(traders: pd.DataFrame) -> tuple[list[dict], list[dict]]:
    """(pair counts per split, blend-weight histogram per split)."""
    blends = traders[traders.kind == "blend"]
    pairs = []
    for split in SPLITS:
        part = blends[blends.split == split]
        for a, b in combinations(ARCHETYPES, 2):
            pairs.append(
                {
                    "split": split,
                    "first": a,
                    "second": b,
                    "traders": int(((part["first"] == a) & (part["second"] == b)).sum()),
                }
            )
    edges = np.linspace(0.3, 0.7, 9)
    hist = []
    for split in SPLITS:
        counts, _ = np.histogram(blends[blends.split == split].weight, bins=edges)
        hist += [
            {
                "split": split,
                "w_low": round(float(lo), 3),
                "w_high": round(float(hi), 3),
                "traders": int(c),
            }
            for lo, hi, c in zip(edges[:-1], edges[1:], counts, strict=True)
        ]
    return pairs, hist


# --- parameters and features ----------------------------------------------------------------------


def quantile_rows(frame: pd.DataFrame, column: str, by: str = "first") -> list[dict]:
    rows = []
    for a in ARCHETYPES:
        x = frame.loc[frame[by] == a, column].dropna().astype(float)
        if not len(x):
            rows.append({"archetype": a, "variable": column, "n": 0})
            continue
        q = np.percentile(x, [5, 25, 50, 75, 95])
        rows.append(
            {
                "archetype": a,
                "variable": column,
                "n": int(len(x)),
                **{
                    f"p{p}": round(float(v), 6) for p, v in zip((5, 25, 50, 75, 95), q, strict=True)
                },
            }
        )
    return rows


def parameter_rows(traders: pd.DataFrame) -> list[dict]:
    pure = traders[(traders.kind == "pure") & (traders.split == "train")]
    rows = []
    for column in (
        "pa_risk_pct",
        "account_size",
        "pa_hold_minutes",
        "pa_trades_per_day",
        "pa_stop_use",
    ):
        rows += quantile_rows(pure, column)
    for a in ARCHETYPES:
        part = pure[pure["first"] == a]
        for s in SESSIONS:
            rows.append(
                {
                    "archetype": a,
                    "variable": f"primary_session={s}",
                    "n": len(part),
                    "share": round(float((part.primary_session == s).mean()), 4),
                }
            )
    return rows


def feature_rows(traders: pd.DataFrame, features: pd.DataFrame, names: list[str]) -> list[dict]:
    joined = traders[["trader_id", "split", "kind", "first"]].merge(features, on="trader_id")
    pure = joined[(joined.kind == "pure") & (joined.split == "train")]
    rows = []
    for name in names:
        rows += quantile_rows(pure, f"f_{name}")
    return rows


def length_rows(traders: pd.DataFrame) -> list[dict]:
    rows = []
    for (split, a, t), part in traders[traders.kind == "pure"].groupby(
        ["split", "first", "target"]
    ):
        x = part.actual.astype(float)
        rows.append(
            {
                "split": split,
                "archetype": a,
                "target": int(t),
                "traders": len(part),
                "actual_p10": float(np.percentile(x, 10)),
                "actual_median": float(np.median(x)),
                "actual_p90": float(np.percentile(x, 90)),
                "reached_target": round(float((x >= t).mean()), 3),
            }
        )
    return rows


def unavailable_rows(traders: pd.DataFrame, features: pd.DataFrame, names: list[str]) -> list[dict]:
    """Share of the scored features that are unavailable, by start year and by actual length."""
    cols = [f"f_{n}" for n in names]
    joined = traders[["trader_id", "start_year", "actual"]].merge(
        features[["trader_id", *cols]], on="trader_id"
    )
    joined["share"] = joined[cols].isna().mean(axis=1)
    joined["length"] = joined.actual.map(bucket)
    rows = [
        {
            "by": "year",
            "group": str(y),
            "traders": len(p),
            "unavailable_share": round(float(p.share.mean()), 4),
        }
        for y, p in joined.groupby("start_year")
    ]
    order = [bucket(lo) for lo, _ in LENGTH_BUCKETS]
    rows += [
        {
            "by": "length",
            "group": b,
            "traders": int((joined.length == b).sum()),
            "unavailable_share": round(float(joined.loc[joined.length == b, "share"].mean()), 4)
            if (joined.length == b).any()
            else None,
        }
        for b in order
    ]
    return rows


# --- C4: the shortcut check -----------------------------------------------------------------------


def nuisance_matrix(frame: pd.DataFrame, length: str = "target") -> pd.DataFrame:
    """Start year, account size, history length and regime: one-hot, plus log10 account size."""
    out = pd.DataFrame(index=frame.index)
    for y in range(2016, 2026):
        out[f"year_{y}"] = (frame.start_year == y).astype(float)
    out["log_account"] = np.log10(frame.account_size.astype(float))
    if length == "target":
        for t in PREREG["strata"]["history_targets"]:
            out[f"target_{t}"] = (frame.target == t).astype(float)
    else:
        out["log_actual"] = np.log10(frame.actual.astype(float).clip(lower=1))
    for t in [*TRENDS, None]:
        out[f"trend_{t}"] = (
            (frame.trend == t).astype(float) if t else frame.trend.isna().astype(float)
        )
    for v in [*VOLS, None]:
        out[f"vol_{v}"] = (
            (frame.volatility == v).astype(float) if v else frame.volatility.isna().astype(float)
        )
    return out


def shortcut_check(
    traders: pd.DataFrame, length: str = "target", columns: list[str] | None = None
) -> dict:
    """Multinomial logistic regression on nuisance variables only: fit on training pure traders,
    macro F1 on validation pure traders (pre-registered, brief C4)."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import confusion_matrix, f1_score
    from sklearn.preprocessing import StandardScaler

    pure = traders[traders.kind == "pure"]
    train, valid = pure[pure.split == "train"], pure[pure.split == "validation"]
    xt, xv = nuisance_matrix(train, length), nuisance_matrix(valid, length)
    if columns is not None:
        keep = [c for c in xt.columns if any(c.startswith(p) for p in columns)]
        xt, xv = xt[keep], xv[keep]
    scaler = StandardScaler().fit(xt)
    model = LogisticRegression(max_iter=2000)  # C = 1.0, the default (pre-registered)
    model.fit(scaler.transform(xt), train["first"])
    pred = model.predict(scaler.transform(xv))
    return {
        "macro_f1": float(f1_score(valid["first"], pred, average="macro", labels=ARCHETYPES)),
        "chance": 1 / len(ARCHETYPES),
        "threshold": PREREG["shortcut_check"]["threshold"],
        "confusion": confusion_matrix(valid["first"], pred, labels=ARCHETYPES).tolist(),
        "train": len(train),
        "validation": len(valid),
    }


def shortcut_by_variable(traders: pd.DataFrame) -> list[dict]:
    """Each nuisance variable alone (diagnostic: which one, if any, carries the archetype)."""
    rows = []
    for name, prefixes, length in (
        ("start year", ["year_"], "target"),
        ("account size", ["log_account"], "target"),
        ("target length", ["target_"], "target"),
        ("actual length", ["log_actual"], "actual"),
        ("regime", ["trend_", "vol_"], "target"),
    ):
        r = shortcut_check(traders, length, prefixes)
        rows.append({"variables": name, "macro_f1": round(r["macro_f1"], 4)})
    return rows


# --- C5/C6: outcomes ------------------------------------------------------------------------------


def p_good_rows(traders: pd.DataFrame) -> list[dict]:
    rows = []
    for split in SPLITS:
        part = traders[traders.split == split]
        for a in ARCHETYPES:
            p = part[(part.kind == "pure") & (part["first"] == a)]
            rows.append(
                {
                    "split": split,
                    "group": a,
                    "traders": len(p),
                    "p_good": round(float(p.good.mean()), 4),
                    "p_good_reference_spread": round(float(p.good_reference_spread.mean()), 4),
                    "blown_share": round(float((p.blown_in_history | p.blown_in_future).mean()), 4),
                }
            )
        for kind in ("blend", "pure"):
            p = part[part.kind == kind]
            rows.append(
                {
                    "split": split,
                    "group": f"all {kind}",
                    "traders": len(p),
                    "p_good": round(float(p.good.mean()), 4),
                    "p_good_reference_spread": round(float(p.good_reference_spread.mean()), 4),
                    "blown_share": round(float((p.blown_in_history | p.blown_in_future).mean()), 4),
                }
            )
        rows.append(
            {
                "split": split,
                "group": "all",
                "traders": len(part),
                "p_good": round(float(part.good.mean()), 4),
                "p_good_reference_spread": round(float(part.good_reference_spread.mean()), 4),
                "blown_share": round(
                    float((part.blown_in_history | part.blown_in_future).mean()), 4
                ),
            }
        )
    return rows


# --- C7: coverage of real traders -----------------------------------------------------------------


def synthetic_ranges(traders: pd.DataFrame, features: pd.DataFrame, names: list[str]) -> dict:
    joined = traders[["trader_id", "split"]].merge(features, on="trader_id")
    train = joined[joined.split == "train"]
    out = {}
    for n in names:
        x = train[f"f_{n}"].dropna().astype(float)
        out[n] = (
            (float(np.percentile(x, 1)), float(np.percentile(x, 99))) if len(x) else (None, None)
        )
    return out


def coverage_rows(ranges: dict, reports: dict[str, dict]) -> list[dict]:
    """Per feature: the synthetic 1st-99th percentile range and each report's value (None:
    unavailable for that report), with whether it falls outside."""
    rows = []
    for n, (lo, hi) in ranges.items():
        row = {"feature": n, "synthetic_p1": lo, "synthetic_p99": hi}
        for label, values in reports.items():
            v = values.get(n)
            row[label] = v
            row[f"{label}_outside"] = None if v is None or lo is None else bool(v < lo or v > hi)
        rows.append(row)
    return rows


def report_features(report: dict, names: list[str]) -> dict:
    items = report["features"]["items"]
    return {
        n: items[n]["value"] if isinstance(items[n]["value"], (int, float)) else None for n in names
    }


def demo_fixture_features(fixtures: Path, names: list[str], sources, config) -> dict[str, dict]:
    """The English FxPro demo fixtures (committed), through the product's own analysis."""
    from app.trader.engine.report import analyse_v2

    budget = replace(config, upload={**config.upload, "time_budget_seconds": 10**6})
    out = {}
    for path in sorted(fixtures.glob("*fxpro_demo.xlsx")):
        report = analyse_v2(path.read_bytes(), sources, budget)
        out[path.stem] = report_features(report, names)
    return out


# --- detectors ------------------------------------------------------------------------------------


def detector_rows(traders: pd.DataFrame, features: pd.DataFrame) -> list[dict]:
    joined = traders[["trader_id", "split", "kind", "first"]].merge(features, on="trader_id")
    pure = joined[(joined.kind == "pure") & (joined.split == "train")]
    rows = []
    for a in ARCHETYPES:
        part = pure[pure["first"] == a]
        row = {"archetype": a, "traders": len(part)}
        for d in DETECTORS:
            flags = part[f"d_{d}_flag"]
            ran = flags.notna()
            row[f"{d}_flag_rate"] = (
                round(float(flags[ran].astype(bool).mean()), 4) if ran.any() else None
            )
            row[f"{d}_not_run"] = int((~ran).sum())
        rows.append(row)
    return rows


# --- figures --------------------------------------------------------------------------------------


def heat(ax, matrix, rows, cols, fmt="{:.0f}", cmap="Blues", vmax=None):
    data = np.asarray(matrix, dtype=float)
    image = ax.imshow(data, aspect="auto", cmap=cmap, vmin=0, vmax=vmax)
    ax.set_xticks(range(len(cols)), cols, rotation=90, fontsize=6)
    ax.set_yticks(range(len(rows)), rows, fontsize=6)
    if data.size <= 400:
        for i in range(data.shape[0]):
            for j in range(data.shape[1]):
                if not np.isnan(data[i, j]):
                    ax.text(
                        j,
                        i,
                        fmt.format(data[i, j]),
                        ha="center",
                        va="center",
                        fontsize=6,
                        color="white" if data[i, j] > np.nanmax(data) * 0.6 else "black",
                    )
    return image


# --- the training-split definition check behind generator_v1.1 ------------------------------------


def _definition_one(spec) -> dict:
    from app.trader.engine import evaluate
    from tools.trader_synth import build_dataset as bd
    from tools.trader_synth.generator import simulate, to_history

    ctx = bd.CTX
    market = ctx["markets"][spec.split]
    r = simulate(spec, ctx["gcfg"], ctx["prereg"], market)
    trades = pd.DataFrame(r.history)
    out = {"archetype": spec.first, "trades": len(trades)}
    if len(trades):
        days = max((trades.close_minute.max() - trades.open_minute.min()) / 1440 * 5 / 7, 1.0)
        reasons = trades.reason.value_counts(normalize=True)
        ev = evaluate(
            to_history(r, market.prices, ctx["gcfg"]), market.prices, ctx["calendar"], ctx["engine"]
        )
        out.update(
            trades_per_day=len(trades) / days,
            hold_minutes=float((trades.close_minute - trades.open_minute).median()),
            win_rate=float((trades.net_pnl > 0).mean()),
            time_exit_share=float(reasons.get("time", 0.0)),
            target_exit_share=float(reasons.get("target", 0.0)),
            expectancy_r=ev.features["expectancy_r"].value,
            spread_cost_r=ev.features["spread_cost_r"].value,
        )
    return out


def definition_rows(
    private: Path,
    thresholds: dict,
    generator: Path,
    version: str,
    per: int = 40,
    processes: int | None = None,
) -> list[dict]:
    """The first ``per`` pure TRAINING traders of each archetype under one generator version,
    summarised per archetype (medians; win rate over all their trades)."""
    from multiprocessing import Pool

    from tools.trader_synth import build_dataset as bd
    from tools.trader_synth.generator import plan_split

    plan = plan_split(PREREG, "train")
    n = PREREG["counts"]["pure_per_archetype"]["train"]
    specs = [s for k in range(len(ARCHETYPES)) for s in plan[k * n : k * n + per]]
    with Pool(
        processes or os.cpu_count(),
        initializer=bd.init_worker,
        initargs=(str(private), thresholds, str(generator)),
    ) as pool:
        results = pool.map(_definition_one, specs, chunksize=2)
    frame = pd.DataFrame(results)
    rows = []
    for a in ARCHETYPES:
        part = frame[frame.archetype == a]
        rows.append(
            {
                "version": version,
                "archetype": a,
                "traders": len(part),
                **{
                    k: round(float(part[k].dropna().median()), 4)
                    for k in (
                        "trades_per_day",
                        "hold_minutes",
                        "win_rate",
                        "time_exit_share",
                        "target_exit_share",
                        "expectancy_r",
                        "spread_cost_r",
                    )
                },
            }
        )
    return rows
