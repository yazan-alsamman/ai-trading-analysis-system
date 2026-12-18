"""The offline entry-quality model (milestone 2).

Separate from ``app/`` (the production analysis): ``ml`` may import from ``app``, never the
reverse (tests/test_ml_boundaries.py). Datasets are written outside the repository, under
``TRADER_ANALYSIS_PRIVATE_DIR/ml/``.
"""

import hashlib
from functools import cache
from pathlib import Path

ML_VERSION = "0.1.0"
ROOT = Path(__file__).resolve().parents[1]  # the trader-analysis folder

# The sources whose behaviour decides a dataset's content: a change to any of them changes the
# code version, so a dataset is always traceable to the code that made it.
_VERSIONED = (
    "ml/config.py",
    "ml/data/bars.py",
    "ml/data/integrity.py",
    "ml/data/timecheck.py",
    "ml/data/verify.py",
    "app/market/clock.py",
    "app/market/schedule.py",
    "app/market/candles.py",
)


@cache
def code_version() -> str:
    digest = hashlib.sha256()
    for name in _VERSIONED:
        digest.update((ROOT / name).read_bytes().replace(b"\r\n", b"\n"))
    return f"ml-{ML_VERSION}+{digest.hexdigest()[:12]}"


_LABEL_SOURCES = (
    "ml/config.py",
    "ml/splits.py",
    "ml/lockbox.py",
    "ml/labels/atr.py",
    "ml/labels/barriers.py",
    "ml/labels/series.py",
    "ml/labels/weights.py",
    "ml/labels/pipeline.py",
    "ml/labels/build.py",
    "app/context/indicators.py",
    "app/context/frames.py",
    "app/market/schedule.py",
)


@cache
def labels_code_version() -> str:
    """The version of the code that makes labels (a change to any of its sources changes it)."""
    digest = hashlib.sha256()
    for name in _LABEL_SOURCES:
        digest.update((ROOT / name).read_bytes().replace(b"\r\n", b"\n"))
    return f"ml-labels-{ML_VERSION}+{digest.hexdigest()[:12]}"


_FEATURE_SOURCES = (
    "ml/config.py",
    "ml/features/spec.py",
    "ml/features/bars.py",
    "ml/features/sessions.py",
    "ml/features/calendar_features.py",
    "ml/features/compute.py",
    "ml/features/build.py",
    "ml/data/holidays.py",
    "ml/splits.py",
    "ml/labels/atr.py",
    "ml/labels/series.py",
    "app/context/indicators.py",
    "app/context/frames.py",
    "app/news/calendar.py",
    "app/market/schedule.py",
)


@cache
def features_code_version() -> str:
    """The version of the code that makes features (a change to any of its sources changes it)."""
    digest = hashlib.sha256()
    for name in _FEATURE_SOURCES:
        digest.update((ROOT / name).read_bytes().replace(b"\r\n", b"\n"))
    return f"ml-features-{ML_VERSION}+{digest.hexdigest()[:12]}"
