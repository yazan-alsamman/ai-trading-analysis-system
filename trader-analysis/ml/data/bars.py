"""The training bar loader: the FxPro MT5 GOLD M1 export -> cleaned bars with flags.

Source: tab-separated DATE, TIME, OPEN, HIGH, LOW, CLOSE, TICKVOL, VOL, SPREAD; bid prices; the
spread in points of $0.01 (the lowest in the bar). Times are the broker's server clock; they are
converted to UTC with the offset MEASURED from the file (``app.market.clock``: the daily-break
reopen at 18:00 New York), which is then compared with Europe/Athens, never assumed.

This is the offline model's own loader. It reuses ``app/market`` (``clock``, ``schedule``) and
does NOT import team code (amendment 2, decision 1; this supersedes the design's loader-reuse
line, assumption B32).

Nothing is silently deleted. A row is kept with flags (``ml.data.integrity``). A summary bar
(assumption B30: VOL == 0 and TICKVOL > 5000) is kept as a marked row WITHOUT prices, so that
later steps see a gap there and can never read it as a price.

This module is data verification, not model work: it reads every year, including the sealed
final-test period, and reports counts and percentages only. Model steps read the Parquet
dataset through ``ml.data.access`` and the lockbox, never through this module.
"""

import hashlib
import json
from array import array
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

from app.market import clock
from ml import code_version
from ml.config import ModelConfig
from ml.data import integrity as it

COLUMNS = ("DATE", "TIME", "OPEN", "HIGH", "LOW", "CLOSE", "TICKVOL", "VOL", "SPREAD")
SCHEMA_VERSION = 1


@dataclass
class Bars:
    """The cleaned bars, sorted by time. Times are minutes since 1970-01-01."""

    ts_utc: np.ndarray
    ts_server: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    tick_volume: np.ndarray
    volume: np.ndarray
    spread_points: np.ndarray
    flags: np.ndarray  # uint8, see ml.data.integrity
    clock_table: clock.ClockTable
    dropped_before_first_date: int = 0

    def __len__(self) -> int:
        return len(self.ts_utc)

    @property
    def usable(self) -> np.ndarray:
        return (self.flags & it.UNUSABLE) == 0


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while block := file.read(1 << 24):
            digest.update(block)
    return digest.hexdigest()


def read_export(path: Path, config: ModelConfig) -> dict[str, np.ndarray]:
    """The export's columns, in FILE order, with server times as minutes. Raises ``ValueError``
    on an unexpected header, an unreadable value, or a time with seconds."""
    pa.set_cpu_count(min(config.data["max_cpu"], 8))
    names = [f"<{c}>" for c in COLUMNS]
    types = {n: pa.string() for n in names[:2]} | {n: pa.float64() for n in names[2:6]}
    types |= {n: pa.int64() for n in names[6:]}
    try:
        table = pacsv.read_csv(
            path,
            read_options=pacsv.ReadOptions(encoding="utf8"),
            parse_options=pacsv.ParseOptions(delimiter="\t"),
            convert_options=pacsv.ConvertOptions(column_types=types),
        )
    except pa.ArrowInvalid as error:
        raise ValueError(f"The candle file cannot be read: {error}") from None
    if table.column_names != names:
        raise ValueError("Not an MT5 M1 export: unexpected header.")
    if any(table[name].null_count for name in names):
        raise ValueError("The candle file has empty values.")
    day = pc.replace_substring(table[names[0]], ".", "-")
    stamp = pc.binary_join_element_wise(day, table[names[1]], "T")
    try:
        seconds = pc.cast(stamp, pa.timestamp("s")).cast(pa.int64()).to_numpy()
    except pa.ArrowInvalid:
        raise ValueError("A date or time in the candle file cannot be read.") from None
    if (seconds % 60).any():
        raise ValueError("A bar time has seconds: this is not an M1 export.")
    keep = pc.greater_equal(day, config.data_first_date.isoformat()).to_numpy(zero_copy_only=False)
    columns = {"server_min": seconds // 60}
    for name, key in zip(
        names[2:], ("open", "high", "low", "close", "tick", "vol", "spread"), strict=True
    ):
        columns[key] = table[name].to_numpy()
    if not keep.all():
        columns = {k: v[keep] for k, v in columns.items()}
    columns["dropped"] = np.array([int((~keep).sum())])
    return columns


def _to_array(minutes: np.ndarray) -> array:
    out = array("q")
    out.frombytes(np.ascontiguousarray(minutes, dtype="<i8").tobytes())
    return out


def build_bars(raw: dict[str, np.ndarray], config: ModelConfig) -> Bars:
    """Sort, convert to UTC, clean and flag. Row-order problems are measured on the FILE order."""
    server = raw["server_min"]
    out_of_order = np.zeros(len(server), dtype=bool)
    out_of_order[1:] = server[1:] < server[:-1]
    order = np.argsort(server, kind="stable")
    sorted_server = server[order]
    take = {k: raw[k][order] for k in ("open", "high", "low", "close", "tick", "vol", "spread")}
    out_of_order = out_of_order[order]

    flags = np.zeros(len(server), dtype=np.uint8)
    flags[out_of_order] |= it.F_OUT_OF_ORDER
    dup = np.zeros(len(server), dtype=bool)
    dup[1:] = sorted_server[1:] == sorted_server[:-1]
    flags[dup] |= it.F_DUPLICATE
    market = config.market
    summary = (take["vol"] == 0) & (take["tick"] > market["summary_tick_volume"])
    flags[summary] |= it.F_SUMMARY
    flags[it.ohlc_invalid(take["open"], take["high"], take["low"], take["close"])] |= it.F_OHLC

    # the clock is measured on the real bars only, as the production analysis does
    table = clock.measure(_to_array(sorted_server[~summary]), market)
    utc = _to_array(sorted_server)
    clock.to_utc(utc, table, market["reference_timezone"])
    ts_utc = np.frombuffer(utc, dtype=np.int64).copy()
    if (np.diff(ts_utc) < 0).any():
        raise ValueError("Converting to UTC changed the order of the bars.")

    valid = (flags & it.UNUSABLE) == 0
    flags[it.extreme_jumps(ts_utc, take["close"], valid, config.data)] |= it.F_JUMP
    grid = it.OpenMinutes(int(ts_utc[0]), int(ts_utc[-1]), market)
    flags[~grid.is_open(ts_utc) & ~summary] |= it.F_CLOSED_MARKET
    return Bars(
        ts_utc=ts_utc,
        ts_server=sorted_server,
        open=take["open"],
        high=take["high"],
        low=take["low"],
        close=take["close"],
        tick_volume=take["tick"],
        volume=take["vol"],
        spread_points=take["spread"],
        flags=flags,
        clock_table=table,
        dropped_before_first_date=int(raw["dropped"][0]),
    )


def dataset_version(source_sha256: str, config: ModelConfig) -> dict:
    """The version id: from the source file, the code and the configuration."""
    code = code_version()
    digest = hashlib.sha256("|".join([source_sha256, code, config.sha256]).encode()).hexdigest()
    return {
        "id": f"ds-{digest[:16]}",
        "source_sha256": source_sha256,
        "code_version": code,
        "config_sha256": config.sha256,
        "schema_version": SCHEMA_VERSION,
    }


def _times(minutes: np.ndarray) -> pa.Array:
    return pa.array((minutes * 60).astype("datetime64[s]"), pa.timestamp("s"))


def to_table(bars: Bars, metadata: dict) -> pa.Table:
    """The dataset. A summary bar keeps its time and flag, but no price, volume or spread."""
    gap = (bars.flags & it.F_SUMMARY) != 0

    def column(values, kind):
        return pa.array(values, kind, mask=gap)

    table = pa.table(
        {
            "ts_utc": _times(bars.ts_utc),
            "ts_server": _times(bars.ts_server),
            "open": column(bars.open, pa.float64()),
            "high": column(bars.high, pa.float64()),
            "low": column(bars.low, pa.float64()),
            "close": column(bars.close, pa.float64()),
            "tick_volume": column(bars.tick_volume.astype(np.int32), pa.int32()),
            "volume": column(bars.volume, pa.int64()),
            "spread_points": column(bars.spread_points.astype(np.int32), pa.int32()),
            "flags": pa.array(bars.flags, pa.uint8()),
            "usable": pa.array(bars.usable, pa.bool_()),
        }
    )
    return table.replace_schema_metadata({"bars_dataset": json.dumps(metadata)})


def write_dataset(bars: Bars, metadata: dict, path: Path, config: ModelConfig) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    pq.write_table(
        to_table(bars, metadata),
        partial,
        compression=config.data["parquet_compression"],
        row_group_size=config.data["row_group_rows"],
    )
    partial.replace(path)
