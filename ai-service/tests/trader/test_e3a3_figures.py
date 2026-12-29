"""The checks and figures of step E3a3: the new row functions on hand-made tables, and the committed
figures and notebook 01c (run top to bottom, every required figure produced, aggregates only)."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tests.trader.conftest import no_private_dir_name
from tools.trader_synth import e3a3_figures as e33
from tools.trader_synth import reporting

ROOT = Path(__file__).resolve().parents[2]
NOTEBOOK = ROOT / "tools" / "trader_synth" / "notebooks" / "01c_generator_v1_3_check.ipynb"
REQUIRED = list(e33.PREREG["figures"]["required"])


def tables(n_per=20):
    traders, features = [], []
    for a in e33.ARCHETYPES:
        for k in range(n_per):
            tid = f"{a}-{k}"
            traders.append({"trader_id": tid, "split": "train", "kind": "pure", "first": a})
            features.append({
                "trader_id": tid,
                "f_skill_vs_random": (k + 0.5) / n_per,  # evenly spread over 0..1
                "f_expectancy_r": -0.205 + 0.02 * k,  # positive for k >= 11
            })  # fmt: skip
    traders.append({"trader_id": "b", "split": "train", "kind": "blend", "first": "novice"})
    features.append({"trader_id": "b", "f_skill_vs_random": 0.0, "f_expectancy_r": 9.0})
    return pd.DataFrame(traders), pd.DataFrame(features)


def test_skill_vs_random_rows_count_the_share_below_the_5th_percentile():
    t, f = tables()
    rows = {r["archetype"]: r for r in e33.skill_vs_random_rows(t, f, "x")}
    r = rows["novice"]
    assert r["traders"] == 20 and r["measured"] == 20  # the blend is not counted
    assert r["below_5th_percentile_share"] == pytest.approx(1 / 20)  # only 0.025 < 0.05
    assert r["above_95th_percentile_share"] == pytest.approx(1 / 20)
    assert r["p50"] == pytest.approx(0.5)


def test_expectancy_rows_flag_and_edge_range():
    t, f = tables()
    rows = {r["archetype"]: r for r in e33.expectancy_rows(t, f, "x", e33.GENERATOR)}
    r = rows["conservative"]
    assert r["positive_share"] == pytest.approx(9 / 20)
    assert not r["flag_below_10pct"]
    assert (r["edge_target_low"], r["edge_target_high"]) == (0.0, 0.1)
    assert r["skill_centre"] == e33.GENERATOR["skill"]["centre"]["conservative"]
    assert rows["novice"]["skill_centre"] == 0.0
    assert np.isfinite(r["p50"])


# --- committed figures and notebook --------------------------------------------------------------


def test_the_committed_e3a3_figures_are_complete_and_aggregate():
    folder = reporting.FIGURES / "E3a3"
    assert len(REQUIRED) == 20
    for name in REQUIRED:
        for kind in ("png", "csv", "txt"):
            assert (folder / f"{name}.{kind}").is_file(), (name, kind)
        assert len((folder / f"{name}.txt").read_text(encoding="utf-8").splitlines()) == 2
        header = (folder / f"{name}.csv").read_text(encoding="utf-8").splitlines()[0]
        for column in ("entry_price", "exit_price", "open_minute", "close_minute"):
            assert column not in header, (name, column)
    for private in ("feature_coverage_real", "skill_vs_random_real"):
        assert not (folder / f"{private}.png").exists()  # the private versions stay private
    assert (reporting.FIGURES / "README.md").read_text(encoding="utf-8") == reporting.index_text()


def test_notebook_01c_ran_top_to_bottom_without_error():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    code = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert [c["execution_count"] for c in code] == list(range(1, len(code) + 1))
    for cell in code:
        assert all(o["output_type"] != "error" for o in cell["outputs"])
    texts = [o.get("text", "") for c in code for o in c["outputs"]]
    printed = "".join("".join(t) if isinstance(t, list) else t for t in texts)
    assert "MISSING" not in printed and "Traceback" not in printed
    assert printed.count("produced  E3a3/") == len(REQUIRED)
    text = NOTEBOOK.read_text(encoding="utf-8")
    assert no_private_dir_name(text) and "\\\\Users\\\\" not in text  # no local paths
