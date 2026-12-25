"""The hand-trial tool (tools/try_report.py): a developer tool, nothing in app/ imports it."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests.trader.conftest import FIXTURES
from tools.trader_synth import try_report

HTML = FIXTURES / "scenario_fxpro_demo.html"


@pytest.fixture(autouse=True)
def no_private_candles(monkeypatch):
    monkeypatch.delenv("TRADER_ANALYSIS_PRIVATE_DIR", raising=False)


def test_the_summary_mentions_the_rules_that_hit(capsys):
    assert try_report.main([str(HTML)]) == 0
    out = capsys.readouterr().out
    assert "M01:" in out and "M03:" in out
    for part in ("FILE", "RULES", "PROFILE", "CONTEXT", "run time"):
        assert part in out
    assert "mt5_en" in out and "****0001" in out and "Test Trader" not in out
    assert "candles unavailable" in out  # said plainly, not hidden


def test_json_inside_the_repository_is_refused(capsys):
    inside = Path(try_report.__file__).parent / "out.json"
    assert try_report.main([str(HTML), "--json", str(inside)]) == 2
    assert "inside the repository" in capsys.readouterr().out
    assert not inside.exists()


def test_json_outside_the_repository_is_written(tmp_path, capsys):
    out = tmp_path / "deep" / "report.json"
    assert try_report.main([str(HTML), "--json", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["header"]["report_schema_version"]


def test_a_missing_or_unreadable_file_is_said_in_words(tmp_path, capsys):
    assert try_report.main([str(tmp_path / "nope.html")]) == 2
    junk = tmp_path / "junk.html"
    junk.write_text("<html></html>", encoding="utf-8")
    assert try_report.main([str(junk)]) == 1
    assert "could not be read" in capsys.readouterr().out


def test_nothing_in_app_imports_the_tool():
    root = Path(try_report.__file__).parents[2] / "app" / "trader"
    importing = re.compile(r"^\s*(from|import)\s+tools\b", re.MULTILINE)
    assert not [f for f in root.rglob("*.py") if importing.search(f.read_text(encoding="utf-8"))]


def test_it_runs_as_a_module_from_the_project_folder():
    root = Path(try_report.__file__).parents[2]
    done = subprocess.run(
        [sys.executable, "-m", "tools.trader_synth.try_report", str(HTML)],
        cwd=root, capture_output=True, text=True, encoding="utf-8", check=False,
    )  # fmt: skip
    assert done.returncode == 0 and "M03:" in done.stdout
