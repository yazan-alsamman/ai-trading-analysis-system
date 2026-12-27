"""Step E4b figures (docs/trader/reporting.md): the row functions on toy inputs, the figure
list, and the committed figures and notebook 05."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from app.trader.classifier import CLASSES
from tests.trader.conftest import no_private_dir_name
from tools.trader_synth import e4b_figures as ef
from tools.trader_synth import reporting

ROOT = Path(__file__).resolve().parents[2]
NOTEBOOK = ROOT / "tools" / "trader_synth" / "notebooks" / "05_layer_b_and_final_score.ipynb"


def test_the_figures_are_registered():
    assert ef.STEP == "E4b" and "E4b" in reporting.STEPS
    assert reporting.STEPS.index("E4b") == reporting.STEPS.index("E4a") + 1
    assert len(ef.REQUIRED) == 11 and "equivalence" in ef.REQUIRED
    assert "classifier_floor" in ef.REQUIRED and "band_width_by_length" in ef.REQUIRED


def toy_predictions(n: int = 160) -> pd.DataFrame:
    rng = np.random.default_rng(2)
    final = rng.uniform(0, 100, n)
    return pd.DataFrame({
        "archetype": np.repeat(CLASSES, n // 8),
        "score_a": rng.uniform(0, 100, n), "score_b": rng.uniform(0, 100, n),
        "final": final,
        "grade": np.select([final >= 80, final >= 65, final >= 50, final >= 35],
                           ["A", "B", "C", "D"], "E"),
    })  # fmt: skip


def test_scatter_rows_are_aggregates():
    rows = ef.scatter_rows(toy_predictions())
    assert [r["archetype"] for r in rows] == list(CLASSES)
    for r in rows:
        cells = [int(v) for v in r["histogram_10x10_a_rows"].split()]
        assert len(cells) == 100 and sum(cells) == r["traders"] == 20
        assert "trader_id" not in r and "score_a" not in r


def test_final_rows_count_every_grade():
    rows = ef.final_rows(toy_predictions())
    for r in rows:
        assert sum(r[f"grade_{g}"] for g in ef.GRADES) == r["traders"]
        assert r["final_p5"] <= r["final_p50"] <= r["final_p95"]


def test_band_rows():
    bands = pd.DataFrame({"low": [40.0, 50.0, 10.0], "high": [60.0, 55.0, 70.0],
                          "seconds": [1.0, 2.0, 3.0]})  # fmt: skip
    rows = ef.band_rows(bands, pd.Series(["10-29", "10-29", "300+"]))
    assert [r["length"] for r in rows] == ["10-29", "300+"]
    assert rows[0]["traders"] == 2 and rows[1]["width_p50"] == 60.0


def test_the_committed_e4b_figures_are_complete_and_aggregate():
    folder = reporting.FIGURES / "E4b"
    for name in ef.REQUIRED:
        for kind in ("png", "csv", "txt"):
            assert (folder / f"{name}.{kind}").is_file(), (name, kind)
        assert len((folder / f"{name}.txt").read_text(encoding="utf-8").splitlines()) == 2
        header = (folder / f"{name}.csv").read_text(encoding="utf-8").splitlines()[0]
        for column in ("trader_id", "entry_price", "exit_price", "open_minute", "p_good"):
            assert column not in header.split(","), (name, column)
    floor = (folder / "classifier_floor.txt").read_text(encoding="utf-8")
    assert "post-hoc" in floor.lower()
    assert (reporting.FIGURES / "README.md").read_text(encoding="utf-8") == reporting.index_text()


def test_notebook_05_ran_top_to_bottom_without_error():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    code = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert [c["execution_count"] for c in code] == list(range(1, len(code) + 1))
    for cell in code:
        assert all(o["output_type"] != "error" for o in cell["outputs"])
    texts = [o.get("text", "") for c in code for o in c["outputs"]]
    printed = "".join("".join(t) if isinstance(t, list) else t for t in texts)
    assert printed.count("produced  E4b/") == len(ef.REQUIRED) and "MISSING" not in printed
    text = NOTEBOOK.read_text(encoding="utf-8")
    assert no_private_dir_name(text) and "\\\\Users\\\\" not in text  # no local paths
