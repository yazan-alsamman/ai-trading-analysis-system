"""Build the point-in-time features of the label set's candidates (a developer tool).

    python -m ml.features.build [--label-set ls-...]   # reads TRADER_ANALYSIS_PRIVATE_DIR

Features are built ONLY for the rows of the label set (training and validation candidates), with
bars read through the lockbox's access layer, each period up to its own end (and up to
``lookback_pad_days`` before its start: past data). Writes ``features_<id>.parquet`` keyed by
(t, horizon, direction) in the label file's row order, and ``features_<id>.report.json`` (counts
and statistics only). No feature is compared with a label here.
"""

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import timedelta
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from app.news import load_calendar
from ml import features_code_version, splits
from ml.config import ModelConfig, load_model_config
from ml.data.access import BarStore, dataset_dir, read_derived
from ml.data.build import peak_memory_mb
from ml.features import compute
from ml.features.calendar_features import CalendarIndex
from ml.features.spec import (
    DIRECTION,
    GROUPS,
    HORIZON,
    SESSION_NAMES,
    feature_defs,
    levels,
)
from ml.labels.series import Series

PERIODS = ("train", "validation")
EPOCH = np.datetime64("1970-01-01T00:00", "m")


def feature_set_version(label_set_id: str, config: ModelConfig) -> dict:
    code = features_code_version()
    digest = hashlib.sha256("|".join([label_set_id, code, config.sha256]).encode()).hexdigest()
    return {
        "id": f"fs-{digest[:16]}",
        "label_set_id": label_set_id,
        "code_version": code,
        "config_sha256": config.sha256,
    }


def find_label_set(private_dir: Path, label_set: str | None) -> Path:
    folder = dataset_dir(private_dir) / "labels"
    pattern = f"labels_{label_set}.parquet" if label_set else "labels_ls-*.parquet"
    files = sorted(folder.glob(pattern), key=lambda f: (f.stat().st_mtime_ns, f.name))
    if not files:
        raise SystemExit("No label set: run python -m ml.labels.build first.")
    return files[-1]


def period_bounds(config: ModelConfig, period: str):
    if period == "train":
        return config.train_start, config.train_end
    return config.validation_start, config.validation_end


def psi(train: np.ndarray, validation: np.ndarray) -> float | None:
    """Population stability index of ``validation`` against ``train`` (NaN left out): bins are the
    training deciles (or the values themselves for a feature with up to 20 distinct values)."""
    a, b = train[~np.isnan(train)], validation[~np.isnan(validation)]
    if len(a) < 100 or len(b) < 100:
        return None
    values = np.unique(a)
    if len(values) <= 20:
        edges = np.concatenate([[-np.inf], (values[:-1] + values[1:]) / 2, [np.inf]])
    else:
        edges = np.unique(np.quantile(a, np.linspace(0, 1, 11)))
        edges[0], edges[-1] = -np.inf, np.inf
    if len(edges) < 3:
        return 0.0
    pa_ = np.histogram(a, bins=edges)[0] / len(a)
    pb_ = np.histogram(b, bins=edges)[0] / len(b)
    pa_, pb_ = np.maximum(pa_, 1e-4), np.maximum(pb_, 1e-4)
    return float(np.sum((pb_ - pa_) * np.log(pb_ / pa_)))


def build(private_dir: Path, label_set: str | None = None) -> dict:
    config = load_model_config()
    started = time.perf_counter()
    store = BarStore.find(private_dir, config=config)
    if store is None:
        raise SystemExit("No bar dataset: run python -m ml.data.build first.")
    labels_path = find_label_set(private_dir, label_set)
    label_meta = json.loads(pq.read_schema(labels_path).metadata[b"label_set"])
    if label_meta["dataset_id"] != store.version:
        raise SystemExit("The label set was built from another bar dataset: rebuild the labels.")
    version = feature_set_version(label_meta["id"], config)
    keys = read_derived(labels_path, ["t", "horizon", "direction", "period"])
    t_all = keys["t"].to_numpy().astype("datetime64[m]")
    t_min = (t_all - EPOCH).astype(np.int64)
    horizon_all = np.array(keys["horizon"].to_pylist())
    direction_all = keys["direction"].to_numpy()
    period_all = np.array(keys["period"].to_pylist())

    out_dir = dataset_dir(private_dir) / "features"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"features_{version['id']}.parquet"
    partial = path.with_suffix(".partial")
    calendar = CalendarIndex(
        load_calendar(version=config.features["calendar_version"]),
        config.features["calendar_cap_minutes"],
    )
    pad = timedelta(days=config.features["lookback_pad_days"])
    contexts = {}
    for period in PERIODS:
        start, end = period_bounds(config, period)
        table = store.read(start - pad, end, purpose="features", include_unusable=True)
        contexts[period] = compute.Context(Series.from_table(table, config), config, calendar)
        del table

    defs = feature_defs(config)
    names = [d.name for d in defs if d.name not in (DIRECTION, HORIZON)]
    schema_meta = {
        "feature_set": json.dumps(version),
        "timeframes": json.dumps({h: levels(config, h) for h in config.horizons}),
        "features": json.dumps([d.name for d in defs]),
        "directional": json.dumps([d.name for d in defs if d.directional]),
    }
    report: dict = {
        "feature_set": version,
        "label_set": label_meta,
        "timeframes_used": {h: levels(config, h) for h in config.horizons},
        "features_per_group": {GROUPS[g]: sum(d.group == g for d in defs) for g in GROUPS},
        "features_total": len(defs),
        "horizons": {},
    }
    writer, rows = None, 0
    order = [h for h in dict.fromkeys(horizon_all)]
    for horizon in order:
        in_h = horizon_all == horizon
        idx_h = np.flatnonzero(in_h)
        assert (np.diff(idx_h) == 1).all(), "the label set's rows of a horizon are not contiguous"
        n = len(idx_h)
        columns = {name: np.full(n, np.nan, dtype=np.float32) for name in names}
        dir_h = direction_all[idx_h]
        per = period_all[idx_h]
        for period in PERIODS:
            here = np.flatnonzero(per == period)
            if not len(here):
                continue
            minutes = t_min[idx_h][here]
            uniq, inverse = np.unique(minutes, return_inverse=True)
            base = compute.base_features(contexts[period], uniq, horizon)
            sign = dir_h[here].astype(np.float64)
            for d in defs:
                if d.name in (DIRECTION, HORIZON):
                    continue
                value = base[d.name][inverse]
                columns[d.name][here] = (value * sign if d.directional else value).astype(
                    np.float32
                )
        table = _table(columns, t_all[idx_h], horizon, dir_h, schema_meta)
        if writer is None:
            writer = pq.ParquetWriter(partial, table.schema, compression="zstd")
        writer.write_table(table)
        rows += n
        report["horizons"][horizon] = _horizon_report(columns, per, defs, dir_h)
        del columns, table
    writer.close()
    partial.replace(path)
    report["embargo"] = {
        "trading_hours": config.embargo.total_seconds() / 3600,
        "calendar_cutoffs_utc": {k: str(v) for k, v in splits.cutoffs(config).__dict__.items()},
    }
    report["performance"] = {
        "build_seconds": round(time.perf_counter() - started, 1),
        "peak_memory_mb": peak_memory_mb(),
        "features_file_mb": round(path.stat().st_size / 2**20, 1),
        "rows": rows,
        "cpu_cores_used_at_most": 1,
    }
    report_path = path.with_suffix(".report.json")
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    report["performance"]["report_file_kb"] = round(report_path.stat().st_size / 1024, 1)
    return report


def _table(columns, t, horizon, direction, meta) -> pa.Table:
    n = len(t)
    cols = {
        "t": pa.array(t.astype("datetime64[s]"), pa.timestamp("s")),
        HORIZON: pa.array([horizon] * n).dictionary_encode(),
        DIRECTION: pa.array(direction, pa.int8()),
    }
    for name, value in columns.items():
        if name == "session":
            codes = np.where(np.isnan(value), 0, value).astype(np.int8)
            cols[name] = pa.array(np.array(SESSION_NAMES)[codes]).dictionary_encode()
        else:
            cols[name] = pa.array(value, pa.float32(), mask=None)
    return pa.table(cols).replace_schema_metadata(meta)


def _horizon_report(columns, period, defs, direction) -> dict:
    out: dict = {"missing_share": {p: {} for p in PERIODS}, "median": {p: {} for p in PERIODS}}
    out["rows"] = {p: int((period == p).sum()) for p in PERIODS}
    out["psi_validation_vs_train"] = {}
    for d in defs:
        if d.name in (DIRECTION, HORIZON):
            continue
        v = columns[d.name].astype(np.float64)
        parts = {p: v[period == p] for p in PERIODS}
        for p in PERIODS:
            x = parts[p]
            out["missing_share"][p][d.name] = round(float(np.isnan(x).mean()), 4)
            out["median"][p][d.name] = (
                round(float(np.nanmedian(x)), 4) if (~np.isnan(x)).any() else None
            )
        value = psi(parts["train"], parts["validation"])
        out["psi_validation_vs_train"][d.name] = None if value is None else round(value, 4)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--private-dir", default=os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR"))
    parser.add_argument("--label-set", default=None)
    args = parser.parse_args(argv)
    if not args.private_dir:
        print("Set TRADER_ANALYSIS_PRIVATE_DIR (or --private-dir).", file=sys.stderr)
        return 2
    report = build(Path(args.private_dir), args.label_set)
    print(json.dumps({k: report[k] for k in ("feature_set", "embargo", "performance")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
