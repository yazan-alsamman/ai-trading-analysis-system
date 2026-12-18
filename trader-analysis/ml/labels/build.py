"""Build the candidate and label set for the training and validation periods (a developer tool).

    python -m ml.labels.build        # reads TRADER_ANALYSIS_PRIVATE_DIR, writes <dir>/ml/labels/

Never touches the sealed final test: each period is read up to its own end through the lockbox's
access layer. Writes ``labels_<id>.parquet`` and ``labels_<id>.report.json`` (counts and rates
only). Needs the bar dataset from ``python -m ml.data.build``.
"""

import argparse
import hashlib
import json
import os
import sys
import time
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from ml import labels_code_version, splits
from ml.config import ModelConfig, load_model_config
from ml.data import integrity as it
from ml.data.access import BarStore, dataset_dir
from ml.data.build import peak_memory_mb
from ml.labels import barriers, pipeline
from ml.labels import series as series_mod
from ml.labels.series import REASONS, Series

PERIODS = ("train", "validation")


def label_set_version(dataset_id: str, config: ModelConfig) -> dict:
    code = labels_code_version()
    digest = hashlib.sha256("|".join([dataset_id, code, config.sha256]).encode()).hexdigest()
    return {
        "id": f"ls-{digest[:16]}",
        "dataset_id": dataset_id,
        "code_version": code,
        "config_sha256": config.sha256,
    }


def period_bounds(config: ModelConfig, period: str):
    if period == "train":
        return config.train_start, config.train_end
    return config.validation_start, config.validation_end


def _years(minutes: np.ndarray) -> np.ndarray:
    return it.years(minutes)


def grid_times(table, horizon, start_min: int, end_min: int) -> np.ndarray:
    """Entry minutes: the close of every bar of the horizon's grid inside [start, end)."""
    ts = table["ts_utc"].to_numpy().astype("datetime64[s]").astype(np.int64) // 60
    real = (table["flags"].to_numpy() & it.F_SUMMARY) == 0
    t = np.unique(ts[real] + 1)  # the close of the bar that opened at ts
    t = t[(t >= start_min) & (t < end_min)]
    return t[t % horizon.entry_grid_minutes == 0]


def atr_check(s: Series, table, ev, horizon, config: ModelConfig) -> dict:
    """Compare R with the production code (rule C01's ``Frames.closed_bars`` and ``atr``) on a
    sample of kept entries."""
    from datetime import datetime

    from app.context.frames import Frames
    from app.context.indicators import atr
    from app.market.candles import Bar, MemorySource

    kept = np.flatnonzero(ev.kept)
    if not len(kept):
        return {"samples": 0}
    rng = np.random.default_rng(7)
    pick = rng.choice(kept, size=min(config.labels["atr_check_samples"], len(kept)), replace=False)
    ts = table["ts_utc"].to_numpy().astype("datetime64[s]").astype(np.int64) // 60
    usable = table["usable"].to_numpy(zero_copy_only=False).astype(bool)
    cols = [table[c].to_numpy(zero_copy_only=False) for c in ("open", "high", "low", "close")]
    epoch = datetime(1970, 1, 1)
    bars = [
        Bar(epoch + timedelta(minutes=int(ts[i])), *(float(c[i]) for c in cols), 0, 0, 0.0)
        for i in np.flatnonzero(usable)
    ]
    frames = Frames(
        MemorySource(bars, config.market), config.market["reference_timezone"], config.context
    )
    worst = 0.0
    for i in pick:
        when = epoch + timedelta(minutes=int(ev.t[i]))
        closed = frames.closed_bars(horizon.timeframe, when, config.context["warmup_bars"])
        expected = atr(closed, config.context["atr_period"])[-1]
        worst = max(worst, abs(ev.r[i] / config.labels["r_atr_multiple"] - expected) / expected)
    return {"samples": int(len(pick)), "max_relative_difference": worst}


def build(private_dir: Path) -> dict:
    config = load_model_config()
    started = time.perf_counter()
    store = BarStore.find(private_dir, config=config)
    if store is None:
        raise SystemExit("No bar dataset: run python -m ml.data.build first.")
    dataset_id = store.version
    version = label_set_version(dataset_id, config)
    out_dir = dataset_dir(private_dir) / "labels"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"labels_{version['id']}.parquet"
    partial = path.with_suffix(".partial")
    pad = timedelta(days=config.labels["lookback_pad_days"])
    epoch = pipeline.EPOCH

    # the bars of each period, read once, up to the period's own end
    loaded = {}
    for period in PERIODS:
        start, end = period_bounds(config, period)
        table = store.read(start - pad, end, purpose="labels", include_unusable=True)
        loaded[period] = (table, Series.from_table(table, config))

    report: dict = {"label_set": version, "horizons": {}, "periods": {}}
    writer = None
    rows = 0
    first_minute = int((np.datetime64(config.train_start - pad, "m") - epoch).astype(np.int64))
    last_minute = int((np.datetime64(config.validation_end, "m") - epoch).astype(np.int64))
    trading_grid = it.OpenMinutes(first_minute, last_minute, config.market)
    for name, horizon in config.horizons.items():
        parts, evaluations = [], {}
        counts: dict = defaultdict(lambda: defaultdict(int))  # (period, year) -> reason -> n
        for period in PERIODS:
            table, s = loaded[period]
            start, end = period_bounds(config, period)
            t = grid_times(
                table,
                horizon,
                int((np.datetime64(start, "m") - epoch).astype(np.int64)),
                int((np.datetime64(end, "m") - epoch).astype(np.int64)),
            )
            codes = splits.assign(
                pipeline.to_datetime(t).astype("datetime64[s]"), config.window_span(horizon), config
            )
            ev = series_mod.evaluate(s, t, codes, horizon, config)
            evaluations[period] = (ev, s, table)
            years = _years(t)
            for y in np.unique(years):
                here = years == y
                cell = counts[(period, int(y))]
                cell["candidates"] += 2 * int(here.sum())
                for code, why in REASONS.items():
                    cell[why] += 2 * int((here & (ev.reason == code)).sum())
                cell["kept"] += 2 * int((here & ev.kept).sum())
                cell["kept_only_thanks_to_edge_minute_tolerance"] += 2 * int(
                    (here & ev.edge_dependent).sum()
                )
                cell["kept_window_continues_across_daily_break"] += 2 * int(
                    (here & ev.crosses_break).sum()
                )
                cell["kept_with_atr_lookback_crossing_weekend"] += 2 * int(
                    (here & ev.lookback_crosses_weekend).sum()
                )
            lab = pipeline.label_kept(s, ev, horizon, config)
            lab_period = np.full(len(lab.t), PERIODS.index(period), dtype=np.int8)
            parts.append((lab, lab_period))
        # weights: uniqueness over all of the horizon's samples
        merged = _merge([p for p, _ in parts])
        period_code = np.concatenate([q for _, q in parts])
        weight = pipeline.weights(merged, trading_grid)
        table_out = _table(merged, period_code, weight, name, dataset_id, version, config)
        if writer is None:
            writer = pq.ParquetWriter(partial, table_out.schema, compression="zstd")
        writer.write_table(table_out)
        rows += table_out.num_rows
        report["horizons"][name] = _horizon_report(
            merged, period_code, weight, counts, evaluations, horizon, config, name
        )
    writer.close()
    partial.replace(path)
    report["performance"] = {
        "build_seconds": round(time.perf_counter() - started, 1),
        "peak_memory_mb": peak_memory_mb(),
        "labels_file_mb": round(path.stat().st_size / 2**20, 1),
        "rows": rows,
        "cpu_cores_used_at_most": 1,
    }
    path.with_suffix(".report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    report["performance"]["report_file_kb"] = round(
        path.with_suffix(".report.json").stat().st_size / 1024, 1
    )
    return report


def _merge(parts: list[pipeline.Labelled]) -> pipeline.Labelled:
    cat = np.concatenate
    return pipeline.Labelled(
        t=cat([p.t for p in parts]),
        direction=cat([p.direction for p in parts]),
        r=cat([p.r for p in parts]),
        spread_points=cat([p.spread_points for p in parts]),
        entry=cat([p.entry for p in parts]),
        ny_hour=cat([p.ny_hour for p in parts]),
        outcome={v: cat([p.outcome[v] for p in parts]) for v in parts[0].outcome},
        t_end={v: cat([p.t_end[v] for p in parts]) for v in parts[0].t_end},
    )


def _table(lab, period_code, weight, horizon, dataset_id, version, config) -> pa.Table:
    n = len(lab.t)
    cols = {
        "t": pa.array(pipeline.to_datetime(lab.t).astype("datetime64[s]"), pa.timestamp("s")),
        "period": pa.array(np.array(PERIODS)[period_code]).dictionary_encode(),
        "horizon": pa.array([horizon] * n).dictionary_encode(),
        "direction": pa.array(lab.direction, pa.int8()),
        "entry_price": pa.array(lab.entry, pa.float64()),
        "r": pa.array(lab.r, pa.float64()),
        "spread_used": pa.array(lab.spread_points, pa.int32()),  # bar closing at t, points of $0.01
        "outcome": _names(lab.outcome["main"]),
        "label": _label(lab.outcome["main"]),
        "t_end": _minutes(lab.t_end["main"]),
        "weight": pa.array(weight, pa.float64()),
    }
    for v in lab.outcome:
        if v == "main":
            continue
        cols[f"outcome_{v}"] = _names(lab.outcome[v])
        cols[f"label_{v}"] = _label(lab.outcome[v])
        cols[f"t_end_{v}"] = _minutes(lab.t_end[v])
    cols["dataset_id"] = pa.array([dataset_id] * n).dictionary_encode()
    table = pa.table(cols)
    return table.replace_schema_metadata({"label_set": json.dumps(version)})


def _names(outcome: np.ndarray) -> pa.Array:
    names = np.array([barriers.NAMES[i] for i in range(4)])
    return pa.array(names[outcome]).dictionary_encode()


def _label(outcome: np.ndarray) -> pa.Array:
    label = barriers.label_of(outcome)
    return pa.array(label, pa.int8(), mask=label < 0)


def _minutes(m: np.ndarray) -> pa.Array:
    return pa.array(pipeline.to_datetime(m).astype("datetime64[s]"), pa.timestamp("s"))


def _rate(outcome: np.ndarray) -> float | None:
    decided = outcome != barriers.AMBIGUOUS
    return round(float((outcome[decided] == barriers.PROFIT).mean()), 4) if decided.any() else None


def _horizon_report(lab, period_code, weight, counts, evaluations, horizon, config, name) -> dict:
    year = _years(lab.t)
    out: dict = {"per_period_year": {}, "variants_base_rate": {}, "R_dollars": {}}
    for (period, y), cell in sorted(counts.items()):
        here = (period_code == PERIODS.index(period)) & (year == y)
        main = lab.outcome["main"][here]
        decided = main != barriers.AMBIGUOUS
        kept = int(here.sum())
        entry = {k: int(v) for k, v in cell.items() if v or k in ("candidates", "kept")}
        entry["outcome_share"] = {
            barriers.NAMES[c]: round(float((main == c).mean()), 4) if kept else None
            for c in (barriers.PROFIT, barriers.LOSS, barriers.TIMEOUT, barriers.AMBIGUOUS)
        }
        entry["base_rate_label_1"] = _rate(main)
        entry["base_rate_by_direction"] = {
            label: _rate(lab.outcome["main"][here & (lab.direction == d)])
            for label, d in (("long", 1), ("short", -1))
        }
        entry["mean_weight"] = (
            round(float(weight[here][decided].mean()), 4) if decided.any() else None
        )
        entry["variants_base_rate"] = {
            v: _rate(lab.outcome[v][here]) for v in lab.outcome if v != "main"
        }
        entry["variants_outcome_share"] = {
            v: {
                barriers.NAMES[c]: round(float((lab.outcome[v][here] == c).mean()), 4)
                for c in (barriers.PROFIT, barriers.LOSS, barriers.TIMEOUT, barriers.AMBIGUOUS)
            }
            for v in lab.outcome
            if v != "main" and kept
        }
        out["per_period_year"].setdefault(period, {})[str(y)] = entry
    for period in PERIODS:
        here = period_code == PERIODS.index(period)
        out["variants_base_rate"][period] = {v: _rate(lab.outcome[v][here]) for v in lab.outcome}
    out["train_vs_validation_base_rate_gap"] = {
        v: (
            round(
                out["variants_base_rate"]["validation"][v] - out["variants_base_rate"]["train"][v],
                4,
            )
            if out["variants_base_rate"]["validation"][v] is not None
            and out["variants_base_rate"]["train"][v] is not None
            else None
        )
        for v in lab.outcome
    }
    half = len(lab.r) // 2
    r = lab.r[:half]
    if half:
        spread_dollars = lab.spread_points[:half] / 100.0
        out["R_dollars"] = {
            "median": round(float(np.median(r)), 3),
            "p5": round(float(np.percentile(r, 5)), 3),
            "p95": round(float(np.percentile(r, 95)), 3),
            "spread_over_R_median": round(float(np.median(spread_dollars / r)), 3),
            "spread_over_R_p95": round(float(np.percentile(spread_dollars / r, 95)), 3),
        }
        hours = np.bincount(lab.ny_hour[:half], minlength=24)
        out["kept_share_by_new_york_hour"] = [round(float(h) / half, 4) for h in hours]
    ev, s, table = evaluations["train"]
    out["atr_check_vs_production_code_train"] = atr_check(s, table, ev, horizon, config)
    out["time_barrier_minutes"] = int(horizon.barrier.total_seconds() // 60)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--private-dir", default=os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR"))
    args = parser.parse_args(argv)
    if not args.private_dir:
        print("Set TRADER_ANALYSIS_PRIVATE_DIR (or --private-dir).", file=sys.stderr)
        return 2
    report = build(Path(args.private_dir))
    print(json.dumps({k: report[k] for k in ("label_set", "performance")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
