"""The lockbox: the final test period is sealed.

Every ``ml/`` function that reads bars for candidates, labels, features, training, validation or
evaluation goes through ONE access layer (``ml.data.access.BarStore``), and that layer calls
``guard`` here. A request that touches any timestamp at or after the sealed date raises
``LockboxSealedError`` unless ``open_final_test`` was called in this process.

Opening needs a frozen-model marker (``ml/frozen/<model_version>.json``), so it cannot happen by
accident while a model is still being developed, and every opening is appended to
``ml/lockbox_log.jsonl`` (date, reason, model version, code version; never data). The opening
lasts for the process only.

The feature rule (enforced in the feature step, later): a feature may read bars BEFORE a
period starts (that is past data), but never a bar AFTER the candidate's entry time.

Part A of step 2 (data verification: counts and percentages, no labels, inputs or metrics) is
outside this: it reads the export in ``ml.data.build`` and never goes through the model steps.
"""

import json
import threading
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from ml import ROOT, code_version
from ml.config import ModelConfig, load_model_config

PURPOSES = frozenset({"candidates", "labels", "features", "training", "validation", "evaluation"})
_lock = threading.Lock()
_opened: set[str] = set()  # model versions opened in this process


class LockboxSealedError(PermissionError):
    """Bars of the sealed final test period were requested while the lockbox is closed."""


class LockboxError(RuntimeError):
    """The lockbox cannot be opened (no frozen marker, bad marker, or the log cannot be written)."""


def _naive(value) -> datetime:
    if isinstance(value, np.datetime64):
        value = value.astype("datetime64[us]").astype(datetime)
    if value.tzinfo is not None:
        value = value.astimezone(UTC).replace(tzinfo=None)
    return value


def is_open() -> bool:
    return bool(_opened)


def guard(start, end, *, config: ModelConfig | None = None) -> None:
    """Allow a request for bars opening in [start, end) (naive UTC, or aware: converted).

    Raises ``LockboxSealedError`` when the request touches the sealed period and the lockbox is
    closed. ``end`` is exclusive, so a single bar at ``t`` is ``guard(t, t + 1 minute)``."""
    config = config or load_model_config()
    first, last = _naive(start), _naive(end)
    if last < first:
        raise ValueError("A bar request must not end before it starts.")
    if last > config.test_start and not is_open():
        raise LockboxSealedError(
            f"The final test period (from {config.test_start.date()}) is sealed: "
            "no bars from it may be read until the frozen model opens the lockbox."
        )


def guard_timestamps(times, *, config: ModelConfig | None = None) -> None:
    """The same, for an array of timestamps (each is the open of a bar)."""
    times = np.asarray(times)
    if times.size:
        guard(times.min(), times.max() + np.timedelta64(1, "m"), config=config)


def open_final_test(
    reason: str,
    model_version: str,
    *,
    frozen_dir: Path | None = None,
    log_path: Path | None = None,
    config: ModelConfig | None = None,
) -> None:
    """Open the sealed period for this process, once the model is frozen.

    Needs ``<frozen_dir>/<model_version>.json`` (written when a model is frozen; it must name
    this model version). The opening is logged BEFORE it takes effect; if the log cannot be
    written, the lockbox stays closed."""
    config = config or load_model_config()
    if not reason or not reason.strip():
        raise LockboxError("Opening the final test needs a reason.")
    if not model_version or not model_version.strip():
        raise LockboxError("Opening the final test needs the model version.")
    frozen_dir = frozen_dir or ROOT / config.raw["lockbox"]["frozen_dir"]
    log_path = log_path or ROOT / config.raw["lockbox"]["log"]
    marker = frozen_dir / f"{model_version}.json"
    if "/" in model_version or "\\" in model_version or not marker.is_file():
        raise LockboxError(
            f"No frozen-model marker for {model_version}: the final test cannot be opened "
            "while the model is still being developed."
        )
    try:
        content = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise LockboxError("The frozen-model marker cannot be read.") from None
    if not isinstance(content, dict) or content.get("model_version") != model_version:
        raise LockboxError("The frozen-model marker does not name this model version.")
    entry = {
        "date": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "reason": reason.strip(),
        "model_version": model_version,
        "code_version": code_version(),
    }
    with _lock:
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8", newline="\n") as file:
                file.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            raise LockboxError("The opening could not be logged, so it was not opened.") from None
        _opened.add(model_version)


def close_final_test() -> None:
    """Seal again (for tests and long-running processes). Nothing is logged."""
    with _lock:
        _opened.clear()


def sealed_from(config: ModelConfig | None = None) -> datetime:
    return (config or load_model_config()).test_start


__all__ = [
    "PURPOSES",
    "LockboxError",
    "LockboxSealedError",
    "close_final_test",
    "guard",
    "guard_timestamps",
    "is_open",
    "open_final_test",
    "sealed_from",
]
