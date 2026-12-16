"""CV-5 chart reader (app/vision/reader.py): its levels replace the vision model's only when the
engine was skipped and CHART_READER_ENABLED is on; any failure keeps the model's levels."""

import httpx
import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.vision import reader
from app.vision.schemas import ChartAnalysis
from tests.test_chart_analysis_api import fake, people, post  # noqa: F401 - fixtures
from tests.test_chart_vision import png

BODY = {
    "version": "cv5-reader/1",
    "plot_area": {"cls": "plot_area", "conf": 0.97, "xyxy": [60, 40, 970, 570]},
    "axis": True,
    "candles": 150,
    "last_close": 2650.5,
    "atr": 12.3,
    "prices": [2601.0, 2640.0, 2700.0],
    "support": [2640.0, 2601.0],
    "resistance": [2700.0],
    "elapsed_ms": 1200.0,
}


def model_analysis() -> ChartAnalysis:
    return ChartAnalysis(
        is_chart=True, disclaimer="d", support_levels=[2500.0], resistance_levels=[2800.0]
    )


def mock(status: int, body: dict | None = None, seen: list | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=body or {"detail": "x"})

    return httpx.MockTransport(handler)


@pytest.fixture
def on(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(get_settings(), "chart_reader_enabled", True)


def test_apply_replaces_levels_and_keeps_the_model_reading() -> None:
    out = reader.apply(model_analysis(), BODY)
    assert out.levels_source == "reader"
    assert (out.support_levels, out.resistance_levels) == ([2640.0, 2601.0], [2700.0])
    assert out.model_reading.support_levels == [2500.0]
    assert out.reader.candles == 150 and out.reader.last_close == 2650.5


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"plot_area": None, "axis": False}, "no_plot_area"),
        ({"axis": False}, "no_axis"),
        ({}, "no_levels"),
    ],
)
def test_apply_without_levels_keeps_the_model(change, reason) -> None:
    out = reader.apply(model_analysis(), {**BODY, "support": [], "resistance": [], **change})
    assert out.levels_source == "model" and out.support_levels == [2500.0]
    assert out.reader_skipped == reason


async def test_off_by_default_never_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list = []
    monkeypatch.setattr(reader, "transport", mock(200, BODY, seen))
    assert get_settings().chart_reader_enabled is False
    out = await reader.with_reader(model_analysis(), b"img")
    assert out.levels_source == "model" and out.reader_skipped is None and not seen


async def test_unavailable_keeps_the_model(monkeypatch: pytest.MonkeyPatch, on) -> None:
    monkeypatch.setattr(reader, "transport", mock(503))
    out = await reader.with_reader(model_analysis(), b"img")
    assert out.levels_source == "model" and out.reader_skipped == "unavailable"


async def test_api_uses_the_reader_when_the_engine_is_skipped(
    client: AsyncClient,
    people,  # noqa: F811
    fake,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    on,
) -> None:
    seen: list = []
    monkeypatch.setattr(reader, "transport", mock(200, BODY, seen))
    (_, ah), _ = people
    data = png(color=(1, 2, 3))
    res = await post(client, ah, data, language="en")
    assert res.status_code == 200, res.text
    result = res.json()["result"]
    assert result["engine_skipped"] is not None  # no candles in the test database
    assert result["levels_source"] == "reader"
    assert result["support_levels"] == [2640.0, 2601.0]
    assert result["model_reading"] is not None
    assert len(seen) == 1 and seen[0].content == data  # the original upload, not the re-encode
