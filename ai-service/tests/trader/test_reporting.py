"""The reporting standard (docs/trader/reporting.md): the figure helper writes PNG + CSV + caption
only under docs/trader/figures/<step>/ or the private folder; the E2c figure numbers; the
committed notebook ran top to bottom."""

import json
import math
from datetime import datetime
from pathlib import Path

import pytest

pytest.importorskip("matplotlib")

from app.trader.engine.config import V1_PATH, V2_PATH, load_engine_config  # noqa: E402
from app.trader.news import load_calendar, validation  # noqa: E402
from tools.trader_synth import e2c_figures as e2c  # noqa: E402
from tools.trader_synth import reporting  # noqa: E402

NOTEBOOK = (
    Path(__file__).resolve().parents[2]
    / "tools"
    / "trader_synth"
    / "notebooks"
    / "00_data_and_score_config.ipynb"
)
CAPTION = ("What it shows.", "Data, split and seed.")


@pytest.fixture
def fig():
    reporting.apply_style()
    figure, ax = reporting.figure()
    ax.plot([0, 1], [0, 1])
    return figure


def test_a_figure_is_a_png_a_csv_and_a_two_line_caption(tmp_path, fig):
    paths = reporting.save(
        fig, step="E9", name="demo", rows=[{"x": 0, "y": 0}, {"x": 1, "y": 1}],
        caption=CAPTION, figures=tmp_path,
    )  # fmt: skip
    assert {p.name for p in paths.values()} == {"demo.png", "demo.csv", "demo.txt"}
    assert all(p.parent == tmp_path / "E9" for p in paths.values())
    assert paths["png"].read_bytes()[:4] == b"\x89PNG"
    assert paths["csv"].read_text(encoding="utf-8") == "x,y\n0,0\n1,1\n"
    assert paths["txt"].read_text(encoding="utf-8").splitlines() == list(CAPTION)
    index = reporting.index_text(tmp_path)
    assert "## E9" in index and "[PNG](E9/demo.png)" in index and "What it shows." in index


BAD = [("../E2c", "x"), ("E2c", "../x"), ("E2c", "a/b"), ("/abs", "x"), ("E2c", ""), ("..", "x")]


@pytest.mark.parametrize("step, name", [*BAD, ("E2c", "x.png")])
def test_it_never_writes_outside_the_figures_folder(tmp_path, fig, step, name):
    with pytest.raises(reporting.FigurePathError):
        reporting.save(fig, step=step, name=name, rows=[{"x": 1}], caption=CAPTION,
                       figures=tmp_path / "figures")  # fmt: skip
    assert not any(tmp_path.rglob("*.png"))


def test_a_private_figure_goes_only_under_the_private_folder(tmp_path, fig, monkeypatch):
    monkeypatch.delenv(reporting.PRIVATE_ENV, raising=False)
    with pytest.raises(reporting.FigurePathError):
        reporting.target_dir("E5", private=True)
    monkeypatch.setenv(reporting.PRIVATE_ENV, str(tmp_path / "private"))
    paths = reporting.save(fig, step="E5", name="real", rows=[{"x": 1}], caption=CAPTION,
                           private=True, figures=tmp_path / "figures")  # fmt: skip
    assert paths["png"].parent == tmp_path / "private" / "figures" / "E5"
    assert not (tmp_path / "figures").exists()


def test_the_default_root_is_docs_trader_figures():
    assert reporting.FIGURES.parts[-3:] == ("docs", "trader", "figures")
    assert reporting.target_dir("E2c") == reporting.FIGURES / "E2c"


def test_captions_and_rows_are_required(tmp_path, fig):
    with pytest.raises(ValueError):
        reporting.save(fig, step="E9", name="x", rows=[{"x": 1}], caption=("one",),
                       figures=tmp_path)  # fmt: skip
    with pytest.raises(ValueError):
        reporting.save(fig, step="E9", name="x", rows=[], caption=CAPTION, figures=tmp_path)


# --- the E2c figure numbers ---------------------------------------------------------------------


def test_scoring_curves_are_the_anchors_with_v1_where_they_changed():
    v2, v1 = load_engine_config(V2_PATH), load_engine_config(V1_PATH)
    rows = e2c.scoring_curve_rows(v2.score["features"], v1.score["features"])
    assert {r["feature"] for r in rows} == set(v2.score["features"])
    changed = {r["feature"] for r in rows if r["changed"]}
    assert changed == {"leverage_used_p95", "hour_entropy", "return_concentration"}
    lev = [(r["value"], r["points"]) for r in rows
           if r["feature"] == "leverage_used_p95" and r["version"] == "v2"]  # fmt: skip
    assert lev[1:4] == [(10.0, 100), (40.0, 50), (150.0, 0)]
    assert not [r for r in rows if r["feature"] == "risk_cv" and r["version"] == "v1"]


def test_high_events_rows_count_by_series_and_year():
    calendar = load_calendar()
    counted = set(load_engine_config(V2_PATH).features["news_series"])
    rows = e2c.high_event_rows(calendar, counted)
    nfp = {r["year"]: r["events"] for r in rows if r["series"] == "US_NFP"}
    assert nfp[2016] == 11 and nfp[2017] == 12
    assert all(r["events"] > 0 for r in rows if r["counted"])
    assert {r["series"] for r in rows if not r["counted"]} == {"US_FOMC_PRESSER"}


def test_release_ratios_and_their_histogram():
    # every minute's range is 1 except the release minute (3) and one missing day
    release = datetime(2020, 3, 6, 8, 30)  # New York, EST -> 13:30 UTC

    def bar_range(when_utc):
        if when_utc == datetime(2020, 3, 6, 13, 30):
            return 3.0
        if when_utc.date() == datetime(2020, 3, 1).date():
            return None
        return 1.0

    found = validation.release_ratios([("E1", "US_NFP", release)], bar_range)
    assert found[0].ratio == 3.0
    late = validation.release_ratios([("E2", "US_NFP", release)], lambda w: None)
    assert late[0].ratio is None and "release minute" in late[0].reason
    short = validation.release_ratios(
        [("E3", "US_CPI", release)], bar_range, days=20, max_back_days=10
    )
    assert short[0].ratio is None and "earlier days" in short[0].reason
    rows = e2c.ratio_histogram_rows(found + late + short)
    nfp = {r["bin_low"]: r["events"] for r in rows if r["series"] == "US_NFP"}
    assert nfp[3.0] == 1 and nfp["not checked"] == 1 and sum(nfp.values()) == 2
    assert e2c.ratio_share_above(rows)["US_NFP"] == 1.0
    assert math.isnan(e2c.ratio_share_above(rows)["US_CPI"])


def test_the_committed_figures_are_complete():
    folder = reporting.FIGURES / "E2c"
    for name in ("spread_by_month", "scoring_curves", "high_events_per_year",
                 "range_ratio_by_series"):  # fmt: skip
        for kind in ("png", "csv", "txt"):
            assert (folder / f"{name}.{kind}").is_file(), (name, kind)
        assert len((folder / f"{name}.txt").read_text(encoding="utf-8").splitlines()) == 2
    assert (reporting.FIGURES / "README.md").read_text(encoding="utf-8") == reporting.index_text()
    months = e2c.read_csv("spread_by_month")
    assert months[0]["month"] == "2016-01" and months[-1]["month"] == "2026-12"
    assert e2c.break_month(months) == "2023-10"
    assert set(months[0]) == {"month", "bars", "median", "p90"}  # aggregates, no prices


def test_the_notebook_ran_top_to_bottom_without_error():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    code = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert [c["execution_count"] for c in code] == list(range(1, len(code) + 1))
    for cell in code:
        assert cell["outputs"], "every code cell was run"
        assert all(o["output_type"] != "error" for o in cell["outputs"])
    texts = [o.get("text", "") for c in code for o in c["outputs"]]
    printed = "".join("".join(t) if isinstance(t, list) else t for t in texts)
    assert "MISSING" not in printed and "Traceback" not in printed
    assert printed.count("produced  E2c/") == 4
