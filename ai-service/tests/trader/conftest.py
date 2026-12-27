from pathlib import Path

import pytest

from app.trader.report import parse_report

FIXTURES = Path(__file__).parent / "fixtures" / "mt5_reports"


def pytest_configure(config):
    # the markers trader-analysis/pyproject.toml registered; ai-service's own pytest settings
    # are left unchanged (decision 68), so they are registered here for tests/trader/ only
    config.addinivalue_line(
        "markers", "real_trader: needs the private export (TRADER_ANALYSIS_PRIVATE_DIR); skipped"
    )
    config.addinivalue_line(
        "markers", "candles: needs the FxPro M1 export in TRADER_ANALYSIS_PRIVATE_DIR; else skipped"
    )


@pytest.fixture(autouse=True)
def _no_backend_candle_settings(monkeypatch):
    """Step E12: no trader test may reach the team's real backend, so the backend price-source
    settings are cleared for every test (a test that wants them sets them itself)."""
    from app.trader.market import backend_candles

    for name in backend_candles.SETTINGS:
        monkeypatch.delenv(name, raising=False)


def fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def no_private_dir_name(text: str) -> bool:
    """True if the private folder's name (the basename of TRADER_ANALYSIS_PRIVATE_DIR, read at run
    time and never written in the repository) is not in ``text``; True when it is unset."""
    import os

    folder = os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR", "").strip()
    name = Path(folder).name if folder else ""
    return not name or name not in text


@pytest.fixture(scope="session")
def html():
    return parse_report(fixture_bytes("scenario_fxpro_demo.html"))


@pytest.fixture(scope="session")
def xlsx():
    return parse_report(fixture_bytes("scenario_fxpro_demo.xlsx"))


@pytest.fixture(params=["html", "xlsx"])
def report(request):
    return request.getfixturevalue(request.param)
