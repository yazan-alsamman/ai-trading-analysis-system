"""Step N1: shared helpers of the experiment notebooks 13-16 and the index notebook.

Everything here only reads committed files: the experiments table, the results JSON files, the
figure CSVs, the pre-registrations, the registry and the Markdown docs. Nothing is computed on a
test set and no model or language model is called. Figures are linked by relative path, never
embedded. ``check`` asserts that a number shown in a notebook equals its saved source.
"""

from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import subprocess
import tomllib
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "trader"
RESULTS = DOCS / "results"
FIGURES = DOCS / "figures"
CONFIG = ROOT / "tools" / "trader_synth" / "config"
FROM_NOTEBOOKS = "../../../"  # the repository's ai-service folder, seen from the notebooks folder
PRIVATE_ENV = "TRADER_ANALYSIS_PRIVATE_DIR"

_CHECKS: list[dict] = []


# --- reading committed files --------------------------------------------------------------------


def text(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def result(name: str) -> dict:
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def toml(path: str) -> dict:
    return tomllib.loads(text(path))


def fig_csv(step: str, name: str) -> pd.DataFrame:
    return pd.read_csv(FIGURES / step / f"{name}.csv", keep_default_na=False, na_values=[""])


def experiments_row(step: str) -> dict:
    """The step's row of docs/trader/experiments.csv (generated from committed files)."""
    rows = list(csv.DictReader(io.StringIO(text("docs/trader/experiments.csv"))))
    hits = [r for r in rows if r["step"] == step]
    if len(hits) != 1:
        raise KeyError(f"experiments.csv: {len(hits)} rows for step {step}")
    return hits[0]


def key_numbers(step: str) -> dict[str, str]:
    """The step's key numbers in experiments.csv as label -> value text ({} if not recorded)."""
    raw = experiments_row(step)["key_numbers"]
    if raw == "not recorded":
        return {}
    out = {}
    for part in raw.split("; "):
        label, _, value = part.rpartition(": ")
        out[label] = value
    return out


def registry_entry(prereg_id: str) -> dict:
    """The registry table row of a pre-registration: date, file and sha256."""
    for line in text("docs/trader/registry.md").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0] == prereg_id:
            return {"id": cells[0], "date": cells[1], "file": cells[2].strip("`"),
                    "sha256": cells[3].strip("`")}  # fmt: skip
    raise KeyError(prereg_id)


def first_commit(path: str) -> str:
    """Short hash of the commit that first added a committed file."""
    out = subprocess.run(["git", "log", "--diff-filter=A", "--format=%h", "--", path], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout.split()  # fmt: skip
    return out[-1] if out else "not found"


def at_commit(commit: str, path: str) -> str:
    """A committed file's text at an earlier commit (path relative to ai-service)."""
    return subprocess.run(["git", "show", f"{commit}:ai-service/{path}"], cwd=ROOT,
                          capture_output=True, check=True, encoding="utf-8").stdout  # fmt: skip


def md_number(path: str, pattern: str) -> str:
    """Group 1 of a regular expression in a committed Markdown file (spaces match line breaks)."""
    m = re.search(re.sub(r" +", r"\\s+", pattern), text(path))
    if not m:
        raise ValueError(f"{path}: no match for {pattern!r}")
    return m.group(1)


def markdown_table(source: str, header_starts: str) -> pd.DataFrame:
    """The first Markdown table in ``source`` whose header row starts with ``header_starts``."""
    lines = source.splitlines()
    for i, line in enumerate(lines):
        if line.startswith(header_starts):
            rows = []
            for row in lines[i:]:
                if not row.startswith("|"):
                    break
                rows.append([c.strip() for c in row.strip().strip("|").split("|")])
            return pd.DataFrame(rows[2:], columns=rows[0])
    raise ValueError(f"no table starting {header_starts!r}")


# --- links --------------------------------------------------------------------------------------


def link(path: str, label: str | None = None) -> str:
    """A Markdown link from the notebooks folder to a file under ai-service."""
    return f"[{label or path}]({FROM_NOTEBOOKS}{path})"


def figure_link(step: str, name: str) -> str:
    """A link (not an embedded image) to a committed figure."""
    path = f"docs/trader/figures/{step}/{name}.png"
    if not (ROOT / path).exists():
        raise FileNotFoundError(path)
    return link(path, f"figure {step}/{name}")


# --- private data -------------------------------------------------------------------------------


def private_dir() -> Path | None:
    """The private folder if set and present; its path is never printed."""
    value = os.environ.get(PRIVATE_ENV)
    if value and Path(value).is_dir():
        return Path(value)
    return None


# --- checks -------------------------------------------------------------------------------------


def _number(value) -> float:
    if isinstance(value, str):
        value = value.replace(",", "").replace("%", "").strip()
    return float(value)


def check(label: str, shown, saved, source: str, tol: float = 0.0) -> None:
    """Assert that a number shown equals its saved source (within ``tol``) and record it."""
    a, b = _number(shown), _number(saved)
    ok = math.isclose(a, b, rel_tol=0.0, abs_tol=tol) if tol else a == b
    _CHECKS.append({"number": label, "shown": str(shown), "saved": str(saved), "source": source,
                    "equal": "yes" if ok else "NO"})  # fmt: skip
    assert ok, f"{label}: shown {shown} != saved {saved} ({source})"


def checks_table() -> pd.DataFrame:
    return pd.DataFrame(_CHECKS, columns=["number", "shown", "saved", "source", "equal"])


def reset_checks() -> None:
    _CHECKS.clear()
