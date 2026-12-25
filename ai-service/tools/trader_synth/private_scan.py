"""Private-string scan that holds no private value and no hash of one.

The SHA-256 of each private value (lower case) is kept outside git, in
``TRADER_ANALYSIS_PRIVATE_DIR/private_scan_hashes.json`` (``{"hashes": {kind: sha256}}``): a hash
of a short value such as an account number can be reversed by trying every value, so it is not
committed. When the folder or the file is missing, the hash part of the scan is skipped
(``hashes()`` returns no table and ``skip_reason()`` says why); the shape checks still run.

``find(text)`` splits the text into candidate tokens and hashes each one:
- every word (letters, digits, ``_`` and ``-``), lower case;
- every contiguous part of a word joined by ``_`` or ``-`` (up to ``MAX_PARTS`` parts), so a
  value inside a longer name or path is found;
- every run of digits, so a number inside a word is found.
A token whose hash is in the private table (or in ``extra``, for tests that plant a dummy value)
is a hit; the result names its kind, never the value.

Shapes that are not private values themselves (an absolute user path, an API key, the demo
persona's file prefix) stay as regular expressions in ``STRUCTURAL``.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Iterable, Mapping
from pathlib import Path

PRIVATE_ENV = "TRADER_ANALYSIS_PRIVATE_DIR"
HASHES_FILE = "private_scan_hashes.json"
STRUCTURAL: dict[str, str] = {
    "absolute Windows user path": r"[A-Za-z]:[\\/]+Users[\\/]",
    "absolute posix home path": r"/home/\w+",
    "absolute macOS user path": r"/Users/\w+",
    "Google API key": r"AIza[0-9A-Za-z_\-]{10,}",
    "demo persona file prefix": r"demo_revenge_",
}
WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9_\-]*")
DIGITS = re.compile(r"\d+")
SEPARATOR = re.compile(r"[_\-]")
MAX_PARTS = 6


def hashes_path() -> Path | None:
    folder = os.environ.get(PRIVATE_ENV)
    return Path(folder) / HASHES_FILE if folder else None


def skip_reason() -> str | None:
    """Why the hash part of the scan cannot run, or None when it can."""
    path = hashes_path()
    if path is None:
        return f"{PRIVATE_ENV} is not set: private value hashes not checked"
    if not path.is_file():
        return f"{HASHES_FILE} is missing in {PRIVATE_ENV}: private value hashes not checked"
    return None


def hashes() -> dict[str, str]:
    """kind -> SHA-256 from the private folder; empty when it is not available."""
    if skip_reason() is not None:
        return {}
    table = json.loads(hashes_path().read_text(encoding="utf-8"))["hashes"]
    if not all(isinstance(h, str) and len(h) == 64 for h in table.values()):
        raise ValueError(f"{HASHES_FILE}: every value must be a SHA-256 hex digest")
    return dict(table)


def sha256(value: str) -> str:
    return hashlib.sha256(value.lower().encode("utf-8")).hexdigest()


def candidates(text: str) -> Iterable[str]:
    for m in WORD.finditer(text):
        word = m.group().lower()
        yield word
        cuts = [0] + [s.end() for s in SEPARATOR.finditer(word)]
        ends = [s.start() for s in SEPARATOR.finditer(word)] + [len(word)]
        if len(cuts) > 1:
            for i in range(len(cuts)):
                for j in range(i, min(len(ends), i + MAX_PARTS)):
                    if (i, j) != (0, len(ends) - 1):
                        yield word[cuts[i] : ends[j]]
    yield from DIGITS.findall(text)


def find(text: str, extra: Mapping[str, str] | None = None,
         structural: bool = False) -> list[str]:  # fmt: skip
    """Kinds of private value found in ``text`` (sorted, no values). ``extra``: kind -> SHA-256
    added for this call only. ``structural``: also apply the ``STRUCTURAL`` patterns."""
    table = {h: k for k, h in {**hashes(), **(extra or {})}.items()}
    found = {table[h] for t in candidates(text) if (h := sha256(t)) in table}
    if structural:
        found |= {k for k, p in STRUCTURAL.items() if re.search(p, text, re.IGNORECASE)}
    return sorted(found)
