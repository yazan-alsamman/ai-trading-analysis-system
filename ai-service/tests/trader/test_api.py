"""POST /v1/trader/evaluate (app/trader/api.py): the schema-v3 report (the milestone-1 report
plus features, detectors, trader type and scores) through the ai-service app, refusals with
reason codes, determinism, the time on the longest fixture, nothing written to disk, and the
package's boundaries."""

import ast
import gzip
import json
import os
import re
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.trader import api
from app.trader.analysis import Sources, analyse, validate_report
from app.trader.engine.report import analyse_v2
from app.trader.engine.report_v3 import analyse_v3
from app.trader.news import load_calendar
from app.trader.report import parse_report
from app.trader.report.errors import ReportParseError
from tests.trader.conftest import FIXTURES, fixture_bytes
from tests.trader.test_report_fixtures import csv_rows
from tests.trader.timing import assert_within

PACKAGE = Path(api.__file__).parent
EXPECTED = csv_rows("scenario_expected.csv")
REPORTS = sorted(p.name for p in FIXTURES.iterdir() if p.suffix in (".html", ".xlsx"))


@pytest.fixture(scope="module")
def sources():
    """No candles (the private export is not needed): the calendar shipped with the package."""
    return Sources(None, load_calendar(), "none")


@pytest.fixture(scope="module")
def client(sources):
    app.dependency_overrides[api.get_sources] = lambda: sources
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(api.get_sources, None)


def post(client, content: bytes, name: str = "report.html", field: str = "file"):
    return client.post(api.ROUTE, files={field: (name, content, "application/octet-stream")})


def without_time(report: dict) -> dict:
    copy = json.loads(json.dumps(report))
    copy["header"]["generated_at"] = None
    return copy


V2_SECTIONS = ("features", "detectors", "rule_score", "engine")
MILESTONE_2 = {"value": None, "reason": "milestone 2"}


NOT_YET = {"value": None, "reason": "not yet available"}


def v2_part(report: dict) -> dict:
    """A v3 report with its additions taken out and the v2 layout put back."""
    copy = without_time(report)
    copy.pop("trader_type")
    copy.pop("weak_points")
    copy.pop("what_if")
    copy.pop("narrative")
    scores = copy.pop("scores")
    engine = copy.pop("engine")
    copy["rule_score"] = scores["rule_score"]
    copy["engine"] = {"version": "trader-eval/0.4",
                      "not_yet_available": ["final_score", "trader_type", "weak_points",
                                            "narrative"]}  # fmt: skip
    assert engine["version"] == "trader-eval/0.7"
    for item in copy["detectors"].values():
        item.pop("validation_status")
        item.pop("caveat")
    header = copy["header"]
    header["report_schema_version"] = "2"
    header.update(label_definition=dict(NOT_YET), model=dict(NOT_YET))
    return copy


def v1_part(report: dict) -> dict:
    """A v2 report with its additions taken out and the v1 header put back."""
    copy = without_time(report)
    for key in V2_SECTIONS:
        copy.pop(key)
    header = copy["header"]
    header["report_schema_version"] = "1"
    header["versions"].pop("score_config")
    header.update(feature_set=MILESTONE_2, label_definition=MILESTONE_2, model=MILESTONE_2)
    return copy


# --- a demo report ---


def test_a_demo_report_returns_200_gzip_json(client):
    response = post(client, fixture_bytes("scenario_fxpro_demo.html"))
    assert response.status_code == 200
    assert response.headers["content-encoding"] == "gzip"
    assert response.headers["content-type"].startswith("application/json")
    assert response.headers["cache-control"] == "no-store"
    report = response.json()  # httpx undoes the gzip (the raw body: the next test)
    assert report["engine"] == {"version": "trader-eval/0.7", "not_yet_available": []}
    assert report["header"]["report_schema_version"] == "3"
    assert validate_report(report, "3") == []
    rule = report["scores"]["rule_score"]
    assert rule["label"] == "Layer A: the rule-based part of the score, not the final score"
    assert rule["config"]["version"] == "score_v3" and len(rule["config"]["sha256"]) == 64
    assert report["header"]["versions"]["score_config"] == rule["config"]


def test_the_body_on_the_wire_is_gzip(client):
    with client.stream(
        "POST", api.ROUTE, files={"file": ("r.html", fixture_bytes("scenario_fxpro_demo.html"))}
    ) as response:
        raw = b"".join(response.iter_raw())
    assert raw[:2] == b"\x1f\x8b"
    assert json.loads(gzip.decompress(raw))["engine"]["version"] == "trader-eval/0.7"


@pytest.mark.parametrize("row", EXPECTED, ids=[r["code"] for r in EXPECTED])
def test_the_demo_report_has_the_expected_rule_results(client, row):
    report = post(client, fixture_bytes("scenario_fxpro_demo.html")).json()
    ticket = int(row["position"])
    found = {r["rule"]: r for r in report["rules"]["results"] if ticket in r["scope"]["positions"]}
    for wanted in filter(None, row["must_fire"].split(";")):
        rule, _, band = wanted.partition("(")
        if rule == "M08":  # needs candles for the clock offset
            continue
        assert rule in found, wanted
        if band:
            assert found[rule]["band"] == band.rstrip(")").upper()
    for unwanted in filter(None, row["must_not_fire"].split(";")):
        assert unwanted == "M08" or unwanted not in found, unwanted


@pytest.mark.parametrize("name", REPORTS)
def test_the_route_returns_exactly_the_v3_report(client, sources, name):
    """Every fixture, html and xlsx: the multipart path hands over the file byte for byte, the
    body is valid schema v3, its v2 part is exactly the v2 report and its v1 part exactly the
    milestone-1 report. No score, type or band is asserted or shown (that is step E8)."""
    data = fixture_bytes(name)
    response = post(client, data, name)
    assert response.status_code == 200
    report = response.json()
    assert validate_report(report, "3") == []
    assert without_time(report) == without_time(analyse_v3(data, sources, api.config()))
    v2 = v2_part(report)
    assert validate_report({**v2, "header": {**v2["header"], "generated_at": "x"}}, "2") == []
    assert v2 == without_time(analyse_v2(data, sources, api.config()))
    assert v1_part(v2) == without_time(analyse(data, sources, api.config()))


def test_the_same_upload_twice_gives_the_same_body(client):
    """Determinism (design rule 5): identical apart from generated_at."""
    data = fixture_bytes("scenario_long_fxpro_demo.html")
    first, second = (post(client, data).json() for _ in range(2))
    assert json.dumps(without_time(first)) == json.dumps(without_time(second))


def test_the_longest_fixture_runs_well_inside_the_time_budget(client):
    """The fixture with the most closed trades, through the route (no candles)."""
    longest = max(REPORTS, key=lambda n: (len(parse_report(fixture_bytes(n)).positions), n))
    data = fixture_bytes(longest)
    began = time.perf_counter()
    response = post(client, data, longest)
    elapsed = time.perf_counter() - began
    assert response.status_code == 200
    trades = response.json()["features"]["input"]["closed_trades"]
    print(f"\n{longest}: {trades} closed trades, {elapsed:.2f} s")
    limit = api.config().upload["time_budget_seconds"] / 4
    assert_within(elapsed, limit, "the longest fixture through the route")


# --- refusals ---


@pytest.mark.parametrize(
    "content",
    [b"<html><body>hello</body></html>", b"just some text", b"PK\x03\x04 not a zip at all"],
)
def test_an_unsupported_file_returns_its_reason_code(client, content):
    response = post(client, content)
    assert response.status_code == 422
    assert response.json()["detail"]["reason"] == "unsupported_file"
    assert response.headers.get("content-encoding") is None


def test_an_oversized_declared_body_is_refused_before_it_is_read(client):
    limit = api.max_body_bytes()
    response = client.post(
        api.ROUTE,
        content=b"x",
        headers={
            "content-type": "multipart/form-data; boundary=b",
            "content-length": str(limit + 1),
        },
    )
    assert response.status_code == 413
    assert response.json()["detail"] == {
        "reason": "limit_exceeded",
        "message": "The file is too large.",
    }


def test_an_oversized_streamed_body_is_refused(client):
    def chunks():
        for _ in range(api.max_body_bytes() // 1_000_000 + 2):
            yield b"0" * 1_000_000

    response = client.post(
        api.ROUTE, content=chunks(), headers={"content-type": "multipart/form-data; boundary=b"}
    )
    assert response.status_code == 413
    assert response.json()["detail"]["reason"] == "limit_exceeded"


def test_a_file_over_the_engine_limit_is_refused(client):
    """Inside the body cap but over [upload] max_file_bytes: the engine's own limit."""
    response = post(client, b"<" * (api.config().upload["max_file_bytes"] + 1))
    assert response.status_code == 413
    assert response.json()["detail"]["reason"] == "limit_exceeded"


def test_the_time_budget_returns_its_reason_code(client, monkeypatch):
    monkeypatch.setitem(api.config().upload, "time_budget_seconds", -1)
    response = post(client, fixture_bytes("scenario_fxpro_demo.html"))
    assert response.status_code == 503
    assert response.json()["detail"]["reason"] == "time_budget_exceeded"


def test_not_multipart_or_no_file_field_is_an_invalid_request(client):
    response = client.post(api.ROUTE, content=b"{}", headers={"content-type": "application/json"})
    assert (response.status_code, response.json()["detail"]["reason"]) == (400, "invalid_request")
    response = post(client, fixture_bytes("scenario_fxpro_demo.html"), field="report")
    assert (response.status_code, response.json()["detail"]["reason"]) == (400, "invalid_request")
    cut = b'--b\r\nContent-Disposition: form-data; name="file"\r\n\r\n<html>'
    response = client.post(
        api.ROUTE, content=cut, headers={"content-type": "multipart/form-data; boundary=b"}
    )
    assert (response.status_code, response.json()["detail"]["reason"]) == (400, "invalid_request")


def test_an_unexpected_failure_logs_only_its_type(client, monkeypatch, caplog):
    def broken(*args, **kwargs):
        raise RuntimeError("secret content from the file")

    monkeypatch.setattr(api, "evaluate_bytes", broken)
    response = post(client, fixture_bytes("scenario_fxpro_demo.html"))
    assert (response.status_code, response.json()["detail"]["reason"]) == (500, "internal_error")
    assert "secret" not in caplog.text and "secret" not in response.text
    assert "RuntimeError" in caplog.text


def _engine_messages() -> list[str]:
    """Every literal message the package raises ReportParseError with (f-string parts joined)."""
    out = []
    for path in PACKAGE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and getattr(node.func, "id", None) == "ReportParseError"
                and node.args
            ):
                arg = node.args[0]
                if isinstance(arg, ast.Constant):
                    out.append(arg.value)
                elif isinstance(arg, ast.JoinedStr):
                    out.append(
                        "".join(
                            v.value if isinstance(v, ast.Constant) else "{}" for v in arg.values
                        )
                    )
    return out


LIMIT_MESSAGES = {
    "The report has too many rows.",
    "The file is too large.",
    "The XLSX file contains a forbidden XML declaration.",
    "The XLSX file has too many parts.",
    "The XLSX file is compressed suspiciously well.",
    "The report has too many columns.",
}


def test_every_engine_message_has_the_intended_reason_code():
    messages = _engine_messages()
    assert len(messages) >= 20  # the scan found them
    assert LIMIT_MESSAGES <= set(messages)
    for message in messages:
        code = api.reason_for(ReportParseError(message)).reason
        if message == "The analysis took too long.":
            assert code == "time_budget_exceeded"
        elif message in LIMIT_MESSAGES:
            assert code == "limit_exceeded", message
        else:
            assert code == "unsupported_file", message


# --- nothing is written to disk ---

WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
WRITE_EVENTS = {
    "os.mkdir", "os.rename", "os.remove", "os.rmdir", "os.truncate", "os.link", "os.symlink",
    "shutil.copyfile", "shutil.move", "tempfile.mkstemp", "tempfile.mkdtemp",
}  # fmt: skip
_watch = {"on": False, "writes": []}


def _audit(event: str, args: tuple) -> None:
    if not _watch["on"]:
        return
    if event == "open":
        path, mode, flags = (tuple(args) + (None, None, None))[:3]
        writing = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (
            isinstance(flags, int) and flags & WRITE_FLAGS
        )
        if writing:
            _watch["writes"].append((event, str(path)))
    elif event in WRITE_EVENTS:
        _watch["writes"].append((event, str(args[0]) if args else ""))


sys.addaudithook(_audit)  # process-wide and permanent, so it only records while switched on


@pytest.mark.parametrize("name", ["scenario_fxpro_demo.html", "scenario_long_fxpro_demo.xlsx"])
def test_nothing_is_written_to_disk_during_a_request(client, name):
    # larger than Starlette's 1 MB in-memory limit for form files: trailing whitespace after
    # the html is still the same report
    data = fixture_bytes(name)
    if name.endswith(".html"):
        data += b" " * 1_500_000
    _watch["writes"].clear()
    _watch["on"] = True
    try:
        response = post(client, data, name)
        junk = post(client, b"x" * 1_500_000)
    finally:
        _watch["on"] = False
    assert response.status_code == 200 and junk.status_code == 422
    assert _watch["writes"] == []


def test_the_audit_hook_does_see_a_write(tmp_path):
    _watch["writes"].clear()
    _watch["on"] = True
    try:
        (tmp_path / "probe.txt").write_text("x", encoding="utf-8")
    finally:
        _watch["on"] = False
    assert _watch["writes"]


# --- the package's boundaries (decision 68) ---

TEAM_PACKAGES = {
    p.name for p in PACKAGE.parent.iterdir() if (p / "__init__.py").exists() and p.name != "trader"
} | {p.stem for p in PACKAGE.parent.glob("*.py") if p.stem != "__init__"}


def test_the_package_imports_no_other_ai_service_module():
    assert {"data", "scoring", "research", "agent", "main", "lockbox"} <= TEAM_PACKAGES
    found = []
    for path in PACKAGE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            for name in names:
                if name == "app" or (name.startswith("app.") and not name.startswith("app.trader")):
                    found.append(f"{path.relative_to(PACKAGE).as_posix()}: {name}")
    # decision 68's one exception: the team's google-genai client setup, for the narrative (E6)
    assert found == ["narrative/llm.py: app.agent.llm"]


def test_the_package_never_touches_a_database():
    pattern = re.compile(
        r"^\s*(from|import)\s+(sqlalchemy|psycopg\w*|asyncpg|sqlite3|redis)\b", re.M
    )
    assert [p.name for p in PACKAGE.rglob("*.py") if pattern.search(p.read_text("utf-8"))] == []


def test_schema_v2_keeps_every_v1_definition_except_the_header():
    from app.trader.analysis.validate import load_schema

    v1, v2 = load_schema("1"), load_schema("2")
    assert v1["$defs"]["header"]["properties"]["report_schema_version"] == {"const": "1"}
    for name, definition in v1["$defs"].items():
        if name != "header":
            assert v2["$defs"][name] == definition, name
    assert v2["required"][: len(v1["required"])] == v1["required"]
    assert v2["required"][len(v1["required"]) :] == list(V2_SECTIONS)


def test_schema_v3_keeps_every_v2_definition():
    from app.trader.analysis.validate import load_schema

    v2, v3 = load_schema("2"), load_schema("3")
    for name, definition in v2["$defs"].items():
        assert v3["$defs"][name] == definition, name
    assert v3["properties"]["header"] == {"$ref": "#/$defs/header_v3"}
    assert "rule_score" not in v3["required"]
    assert v3["required"][-6:] == ["trader_type", "scores", "weak_points", "what_if", "narrative",
                                   "engine"]  # fmt: skip
