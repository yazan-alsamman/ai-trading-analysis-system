"""Build the cleaned M1 dataset and its data-quality report (developer tool, run by hand).

    python -m ml.data.build            # reads TRADER_ANALYSIS_PRIVATE_DIR, writes <dir>/ml/

Writes ``bars_m1_<id>.parquet`` (the dataset; its metadata holds the version), ``.quality.json``
(counts and percentages per year) and ``.gaps.parquet`` (the missing open minutes). Never writes
into the repository. This is data verification and reads ALL years; model steps do not use this
module (see ``ml.lockbox``).
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from app.news import load_calendar
from ml.config import load_model_config
from ml.data import bars as bars_mod
from ml.data import verify
from ml.data.access import PREFIX, BarStore, dataset_dir


def peak_memory_mb() -> float | None:
    """The process's peak working set (Windows) or max RSS (elsewhere)."""
    try:
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                (name, ctypes.c_size_t)
                for name in (
                    "PeakWorkingSetSize",
                    "WorkingSetSize",
                    "QuotaPeakPagedPoolUsage",
                    "QuotaPagedPoolUsage",
                    "QuotaPeakNonPagedPoolUsage",
                    "QuotaNonPagedPoolUsage",
                    "PagefileUsage",
                    "PeakPagefileUsage",
                )
            ]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        kernel, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
        if not psapi.GetProcessMemoryInfo(
            kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb
        ):
            return None
        return round(counters.PeakWorkingSetSize / 2**20, 1)
    except (AttributeError, OSError, ImportError):
        try:
            import resource

            return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
        except ImportError:
            return None


def find_export(folder: Path, pattern: str) -> Path:
    files = sorted(folder.glob(pattern), key=lambda f: (f.stat().st_mtime_ns, f.name))
    if not files:
        raise SystemExit(f"No candle export ({pattern}) in the private folder.")
    return files[-1]


def build(private_dir: Path, export: Path | None = None) -> dict:
    config = load_model_config()
    calendar = load_calendar()
    timings: dict[str, float] = {}
    clock_start = time.perf_counter()

    def lap(name: str) -> None:
        nonlocal clock_start
        now = time.perf_counter()
        timings[name] = round(now - clock_start, 1)
        clock_start = now

    export = export or find_export(private_dir, config.market["file_pattern"])
    source_sha = bars_mod.sha256_of(export)
    lap("hash_source")
    raw = bars_mod.read_export(export, config)
    lap("read_csv")
    bars = bars_mod.build_bars(raw, config)
    del raw
    lap("convert_clean_flag")
    version = bars_mod.dataset_version(source_sha, config)
    metadata = {
        "dataset": version,
        "source_file": export.name,
        "source_size_bytes": export.stat().st_size,
        "rows": len(bars),
        "first_bar_utc": str(np.datetime64(int(bars.ts_utc[0]) * 60, "s")),
        "last_bar_utc": str(np.datetime64(int(bars.ts_utc[-1]) * 60, "s")),
        "columns": "ts_utc, ts_server (naive, bar open), OHLC bid, tick_volume, volume, "
        "spread_points ($0.01), flags (bitmask), usable",
        "summary_bars": "kept as rows with no prices (a gap), flag 1",
        "built_at": datetime.now().astimezone().replace(microsecond=0).isoformat(),
    }
    report, gaps = verify.quality_report(bars, calendar, config, metadata)
    lap("quality_report")

    out = dataset_dir(private_dir)
    path = out / f"{PREFIX}{version['id']}.parquet"
    bars_mod.write_dataset(bars, metadata, path, config)
    start, stop, missing = gaps
    table = pa.table(
        {
            "first_missing_utc": pa.array((start * 60).astype("datetime64[s]"), pa.timestamp("s")),
            "next_bar_utc": pa.array((stop * 60).astype("datetime64[s]"), pa.timestamp("s")),
            "missing_open_minutes": pa.array(missing, pa.int64()),
        }
    )
    pq.write_table(table, path.with_suffix(".gaps.parquet"), compression="zstd")
    lap("write")

    store = BarStore(path, config)
    first = datetime.fromisoformat(metadata["first_bar_utc"])
    loaded = store.read(first, config.test_start, purpose="evaluation")
    lap("reload_unsealed_years")
    report["performance"] = {
        "dataset_size_mb": round(path.stat().st_size / 2**20, 1),
        "source_size_mb": round(export.stat().st_size / 2**20, 1),
        "reload_rows_before_sealed_period": loaded.num_rows,
        "reload_seconds_before_sealed_period": timings["reload_unsealed_years"],
        "seconds": timings,
        "peak_memory_mb": peak_memory_mb(),
        "cpu_cores_used_at_most": min(config.data["max_cpu"], 8),
    }
    path.with_suffix(".quality.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--private-dir", default=os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR"))
    parser.add_argument("--export", type=Path, default=None)
    args = parser.parse_args(argv)
    if not args.private_dir:
        print("Set TRADER_ANALYSIS_PRIVATE_DIR (or --private-dir).", file=sys.stderr)
        return 2
    report = build(Path(args.private_dir), args.export)
    print(json.dumps({k: report[k] for k in ("dataset", "totals", "performance")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
