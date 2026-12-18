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
