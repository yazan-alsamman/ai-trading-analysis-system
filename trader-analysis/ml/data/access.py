"""The ONE access layer for bars used by candidates, labels, features, training, validation and
evaluation. It is the only module in ``ml/`` that reads the dataset, and it calls the lockbox
(``ml.lockbox.guard``) on every request.

Rule for features (enforced in the feature step): a feature may read bars before a period
starts, but never a bar after the candidate's entry time.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from ml import lockbox
from ml.config import ModelConfig, load_model_config

PREFIX = "bars_m1_"


def dataset_dir(private_dir: Path) -> Path:
    return Path(private_dir) / "ml"


class BarStore:
    def __init__(self, path: Path, config: ModelConfig | None = None) -> None:
        self.path = Path(path)
        self.config = config or load_model_config()
        meta = pq.read_schema(self.path).metadata or {}
        self.metadata: dict = json.loads(meta.get(b"bars_dataset", b"{}"))

    @classmethod
    def find(
        cls, private_dir: Path, version: str | None = None, config: ModelConfig | None = None
    ) -> "BarStore | None":
        """The dataset ``version`` (its id), or the most recently written one; None if absent."""
        folder = dataset_dir(private_dir)
        pattern = f"{PREFIX}{version}.parquet" if version else f"{PREFIX}*.parquet"
        found = (f for f in folder.glob(pattern) if ".gaps." not in f.name)
        files = sorted(found, key=lambda f: (f.stat().st_mtime_ns, f.name))
        return cls(files[-1], config) if files else None

    @property
    def version(self) -> str | None:
        return self.metadata.get("dataset", {}).get("id")

    def read(
        self,
        start: datetime,
        end: datetime,
        *,
        purpose: str,
        include_unusable: bool = False,
    ) -> pa.Table:
        """The bars that open in [start, end) (naive UTC). Unusable rows (summary bars, duplicates,
        invalid prices) are left out unless ``include_unusable``: they are gaps, not prices.

        Raises ``LockboxSealedError`` if the request touches the sealed final-test period."""
        if purpose not in lockbox.PURPOSES:
            raise ValueError(f"Unknown purpose {purpose!r}; one of {sorted(lockbox.PURPOSES)}.")
        lockbox.guard(start, end, config=self.config)
        filters = [("ts_utc", ">=", start), ("ts_utc", "<", end)]
        if not include_unusable:
            filters.append(("usable", "==", True))
        return pq.read_table(self.path, filters=filters)

    def read_window(
        self, entry: datetime, lookback: timedelta, *, purpose: str = "features"
    ) -> pa.Table:
        """The bars of the ``lookback`` before ``entry`` and the bar that opens at ``entry`` is
        NOT included: a feature never reads the entry bar or anything after it."""
        return self.read(entry - lookback, entry, purpose=purpose)


def read_derived(path: Path, columns: list[str] | None = None) -> pa.Table:
    """A table derived from the dataset (the label set): candidates of the training and validation
    periods only, no bars. Read here so that this is the only module that reads parquet."""
    return pq.read_table(path, columns=columns)
