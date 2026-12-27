"""Step E4a figures (docs/trader/reporting.md): the row functions on toy inputs, the registered
figure list, and the committed figures and notebooks."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from app.trader.classifier import CLASSES
from tests.trader.conftest import no_private_dir_name
from tools.trader_synth import e4a_figures as ef
from tools.trader_synth import reporting

ROOT = Path(__file__).resolve().parents[2]
NOTEBOOKS = ROOT / "tools" / "trader_synth" / "notebooks"
REQUIRED = ef.PREREG["figures"]["required"]


def test_the_figures_are_registered():
    assert ef.STEP == "E4a" and "E4a" in reporting.STEPS
    assert len(REQUIRED) == 13 and "ablation" in REQUIRED and "bias_check" in REQUIRED


def test_projection_rows_are_aggregates():
    rng = np.random.default_rng(1)
    points = rng.normal(size=(80, 2))
    arch = np.repeat(np.arange(8), 10)
    rows = ef.projection_rows(points, arch, "pca")
    assert [r["archetype"] for r in rows] == list(CLASSES)
    assert all(r["traders"] == 10 for r in rows)
    assert all(sum(int(v) for v in r["histogram_12x12"].split()) == 10 for r in rows)
    assert not any("x" == k or "y" == k for r in rows for k in r)


def test_cluster_rows():
    table = pd.DataFrame(np.eye(8, dtype=int) * 5 + 1, columns=list(CLASSES))
    rows = ef.cluster_rows(table, 0.5, 0.2)
    assert len(rows) == 8 and rows[0]["largest_archetype"] == "conservative"
    assert rows[0]["traders"] == 13 and rows[0]["ari"] == 0.5


def test_the_committed_e4a_figures_are_complete_and_aggregate():
    folder = reporting.FIGURES / "E4a"
    for name in REQUIRED:
        for kind in ("png", "csv", "txt"):
            assert (folder / f"{name}.{kind}").is_file(), (name, kind)
        assert len((folder / f"{name}.txt").read_text(encoding="utf-8").splitlines()) == 2
        header = (folder / f"{name}.csv").read_text(encoding="utf-8").splitlines()[0]
        for column in ("trader_id", "entry_price", "exit_price", "open_minute", "pa_", "skill"):
            assert column not in header.split(","), (name, column)
    assert (reporting.FIGURES / "README.md").read_text(encoding="utf-8") == reporting.index_text()


def _printed(nb: dict) -> str:
    code = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert [c["execution_count"] for c in code] == list(range(1, len(code) + 1))
    for cell in code:
        assert all(o["output_type"] != "error" for o in cell["outputs"])
    texts = [o.get("text", "") for c in code for o in c["outputs"]]
    return "".join("".join(t) if isinstance(t, list) else t for t in texts)


def test_notebooks_03_and_04_ran_top_to_bottom_without_error():
    nb03 = json.loads((NOTEBOOKS / "03_unsupervised_check.ipynb").read_text(encoding="utf-8"))
    nb04 = json.loads((NOTEBOOKS / "04_classifier.ipynb").read_text(encoding="utf-8"))
    p03, p04 = _printed(nb03), _printed(nb04)
    assert "adjusted Rand index" in p03 and p03.count("produced  E4a/") == 2
    assert "MISSING" not in p03 + p04 and "Traceback" not in p03 + p04
    assert p04.count("produced  E4a/") == len(REQUIRED)
    assert "'train': 0, 'validation': 0} differing cells" in p04
    for name in ("03_unsupervised_check.ipynb", "04_classifier.ipynb"):
        text = (NOTEBOOKS / name).read_text(encoding="utf-8")
        assert no_private_dir_name(text) and "\\\\Users\\\\" not in text  # no local paths
