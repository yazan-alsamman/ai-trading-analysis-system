from pathlib import Path

import pytest

from app.report import parse_report

FIXTURES = Path(__file__).parent / "fixtures" / "mt5_reports"


def fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


@pytest.fixture(scope="session")
def html():
    return parse_report(fixture_bytes("scenario_fxpro_demo.html"))


@pytest.fixture(scope="session")
def xlsx():
    return parse_report(fixture_bytes("scenario_fxpro_demo.xlsx"))


@pytest.fixture(params=["html", "xlsx"])
def report(request):
    return request.getfixturevalue(request.param)
