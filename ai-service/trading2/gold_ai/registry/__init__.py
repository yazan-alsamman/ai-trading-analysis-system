"""Experiment registry: freezing plans by sha256 and logging every run, including failures."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import subprocess
from pathlib import Path

from ..settings import REGISTRY, ROOT


def sha256_file(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def freeze(path: str | Path) -> str:
    """Write <path>.sha256 next to the file. Refuses to overwrite an existing freeze."""
    p = Path(path)
    out = p.with_name(p.name + ".sha256")
    if out.exists():
        raise FileExistsError(f"{out} exists: a frozen file is never re-frozen; make a new version")
    h = sha256_file(p)
    out.write_text(f"{h}  {p.name}\n", encoding="utf-8")
    return h


def verify(path: str | Path) -> str:
    """Raise if the file changed since it was frozen. Returns the hash."""
    p = Path(path)
    ref = p.with_name(p.name + ".sha256")
    if not ref.exists():
        raise FileNotFoundError(f"{p} is not frozen (no {ref.name})")
    want = ref.read_text(encoding="utf-8").split()[0]
    got = sha256_file(p)
    if got != want:
        raise RuntimeError(f"{p} changed after freezing: {got[:12]} != {want[:12]}")
    return got


def git_commit() -> str:
    try:
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        # logs and generated reports change on every run; only code/config/plans count as "dirty"
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "gold_ai", ":!gold_ai/registry/*.jsonl",
                                ":!gold_ai/reports"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        return sha + ("+dirty" if dirty else "")
    except Exception:  # noqa: BLE001 - registry must never crash a run
        return "unknown"


def _append(name: str, row: dict) -> None:
    REGISTRY.mkdir(parents=True, exist_ok=True)
    row = {"utc": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"), **row}
    with open(REGISTRY / name, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


def log_run(experiment: str, status: str, **fields) -> None:
    """One line per run in runs.jsonl. status: started | ok | failed | aborted."""
    _append("runs.jsonl", {"experiment": experiment, "status": status, "commit": git_commit(), **fields})


def log_access(period: str, key: str, purpose: str) -> None:
    _append("access_log.jsonl", {"period": period, "key": key, "purpose": purpose, "commit": git_commit()})
