"""Step E9: the experiments table is built from committed files only."""

import csv
import io
import json
import re
import subprocess
import tomllib

import pytest

from tests.trader.test_e9_overview import needs_hashes
from tools.trader_synth import experiments as X

LISTED = ["E1", "E2", "E2b", "E2c", "E3a", "E3a2", "E3a3", "E3b", "E3c", "E4a", "E4b", "E4c",
          "E4d", "E4e", "E5", "E5b", "E5c", "E5d", "E8a", "E8a2", "E6", "E6b", "Q2",
          "Q2b"]  # fmt: skip


def committed() -> list[dict]:
    return list(csv.DictReader(io.StringIO(X.CSV_PATH.read_text(encoding="utf-8"))))


def test_one_row_per_listed_step_in_order():
    assert [r["step"] for r in committed()] == LISTED
    assert [s.step for s in X.STEPS] == LISTED
    assert list(committed()[0]) == list(X.COLUMNS)


def test_the_committed_table_is_what_the_builder_reads_now():
    rows = X.build(with_commits=False)
    for old, new in zip(committed(), rows, strict=True):
        assert {k: v for k, v in old.items() if k != "commits"} == {
            k: v for k, v in new.items() if k != "commits"}  # fmt: skip
    md = X.MD_PATH.read_text(encoding="utf-8")
    for r in rows:
        assert f"## {r['step']}\n" in md


def raw_in_source(num: X.Num, value: str) -> bool:
    """The value appears in its source file as written there."""
    text = (X.ROOT / num.path).read_text(encoding="utf-8")
    if num.kind == "csv":
        rows = list(csv.DictReader(io.StringIO(text)))
        return any(r[num.key] == value and all(r[k] == v for k, v in num.where) for r in rows)
    if num.kind == "json":
        return value in text and json.loads(text) is not None
    if num.kind == "toml":
        return value in text and tomllib.loads(text) is not None
    return re.search(re.escape(value).replace(r"\ ", r"\s+"), text) is not None


def test_every_number_is_traceable_to_a_committed_file():
    tracked = subprocess.run(["git", "ls-files"], cwd=X.ROOT, capture_output=True, text=True)
    files = set(tracked.stdout.split()) if tracked.returncode == 0 else None
    by_step = {r["step"]: r for r in committed()}
    for step in X.STEPS:
        row = by_step[step.step]
        if not step.numbers:
            assert row["key_numbers"] == X.NOT_RECORDED == row["sources"]
            continue
        parts = row["key_numbers"].split("; ")
        assert len(parts) == len(step.numbers)
        for num, part in zip(step.numbers, parts, strict=True):
            label, value = part.rsplit(": ", 1)
            assert label == num.label and value == num.read()
            assert raw_in_source(num, value), (step.step, num.label)
            assert num.path in row["sources"]
            if files is not None:
                assert num.path in files, f"{num.path} is not committed"


def test_preregistration_hashes_match_the_registry_and_the_files():
    from app.trader.engine.config import file_hash

    reg = X.registry_rows()
    for row in committed():
        if row["preregistration"] == "none":
            assert row["preregistration_sha256"] == "none"
            continue
        path, sha = reg[row["preregistration"]]
        assert row["preregistration_sha256"] == sha
        if row["preregistration"] == "E8a-final-test-v1":  # private names redacted (e8.py)
            from tools.trader_synth import e8

            assert sha == e8.PREREG_E8A_SHA256
            assert file_hash((X.ROOT / path).read_bytes()) == e8.PREREG_E8A_REDACTED_SHA256, path
        elif row["preregistration"] not in ("E6-narrative-v1",):  # v1.1 replaced that file
            assert file_hash((X.ROOT / path).read_bytes()) == sha, path


def test_after_the_test_flags_and_commits():
    flags = {r["step"]: r["after_the_test"] for r in committed()}
    assert flags["E8a"] == "the test"
    assert {s for s, f in flags.items() if f == "yes"} == {"E8a2", "E6", "E6b", "Q2", "Q2b"}
    recorded = []
    for row in committed():
        assert row["commits"] != X.NOT_RECORDED, row["step"]
        for sha in row["commits"].split():
            assert re.fullmatch(r"[0-9a-f]{7,40}", sha), (row["step"], sha)
            recorded.append((row["step"], sha))

    def exists(sha: str) -> bool:
        cmd = ["git", "cat-file", "-e", f"{sha}^{{commit}}"]
        return subprocess.run(cmd, cwd=X.ROOT, capture_output=True).returncode == 0

    probe = subprocess.run(["git", "rev-parse", "HEAD"], cwd=X.ROOT, capture_output=True)
    if probe.returncode != 0:
        pytest.skip("git history not available")
    # The commits were recorded on the branch before it was squashed for publication; that history
    # is kept locally only. CI checks out one commit (fetch-depth 1), and a clone without the old
    # history has none of them: skip there. Where the first one exists, all of them must.
    if not exists(recorded[0][1]):
        pytest.skip("the recorded commits' history is not in this clone (shallow or unpublished)")
    for step, sha in recorded:
        assert exists(sha), (step, sha)


def test_no_private_shapes_in_the_table():
    from tests.trader.test_e9_overview import PRIVATE_PATTERNS

    for path in (X.CSV_PATH, X.MD_PATH):
        text = path.read_text(encoding="utf-8")
        assert [p for p in PRIVATE_PATTERNS if re.search(p, text, re.IGNORECASE)] == [], path.name


@needs_hashes
def test_no_private_values_in_the_table():
    from tests.trader.test_e9_overview import private_hits

    for path in (X.CSV_PATH, X.MD_PATH):
        assert private_hits(path.read_text(encoding="utf-8")) == [], path.name
