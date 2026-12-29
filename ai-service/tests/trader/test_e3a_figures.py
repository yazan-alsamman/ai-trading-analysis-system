"""The checks and figures of step E3a: the row functions on hand-made tables, and the committed
figures and notebook 01 (run top to bottom, every required figure produced, aggregates only)."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tests.trader.conftest import no_private_dir_name
from tools.trader_synth import e3a_figures as e3
from tools.trader_synth import reporting

ROOT = Path(__file__).resolve().parents[2]
NOTEBOOK = ROOT / "tools" / "trader_synth" / "notebooks" / "01_generator_check.ipynb"
REQUIRED = [*e3.PREREG["figures"]["required"], "definition_check"]


def traders_table(n_per=12, seed=3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for split, years in (("train", [2016, 2017]), ("validation", [2023]), ("test", [2024])):
        for a in e3.ARCHETYPES:
            for k in range(n_per):
                rows.append(
                    {
                        "trader_id": f"{split}-{a}-{k}",
                        "split": split,
                        "kind": "pure",
                        "first": a,
                        "second": None,
                        "weight": None,
                        "target": [20, 50, 100, 300][k % 4],
                        "start_year": years[k % len(years)],
                        "trend": ["up", "down", "range"][k % 3],
                        "volatility": ["high", "low"][k % 2],
                        "planned_trend": "up",
                        "planned_volatility": "high",
                        "account_size": float(rng.uniform(200, 50000)),
                        "actual": 20,
                        "good": int(k % 3 == 0),
                        "good_reference_spread": int(k % 4 == 0),
                        "blown_in_history": False,
                        "blown_in_future": k == 1,
                    }
                )
    return pd.DataFrame(rows)


def test_count_rows_and_strata_summary():
    t = traders_table()
    rows = e3.count_rows(t)
    assert sum(r["traders"] for r in rows) == len(t)
    summary = {r["split"]: r for r in e3.strata_summary(t)}
    # validation: 8 archetypes x 4 targets x 1 year x 6 regimes = 192 cells, 96 traders
    assert summary["validation"]["cells"] == 192
    assert summary["validation"]["empty"] + summary["validation"]["thin_1_2"] <= 192


def test_p_good_rows_and_the_sensitivity_column():
    rows = {(r["split"], r["group"]): r for r in e3.p_good_rows(traders_table())}
    gamb = rows[("train", "gambler")]
    assert gamb["traders"] == 12 and gamb["p_good"] == pytest.approx(4 / 12, abs=1e-4)
    assert gamb["p_good_reference_spread"] == pytest.approx(3 / 12, abs=1e-4)
    assert gamb["blown_share"] == pytest.approx(1 / 12, abs=1e-4)


def test_the_shortcut_check_finds_no_signal_in_balanced_nuisance_variables():
    t = traders_table(n_per=48)
    result = e3.shortcut_check(t)
    assert result["validation"] == 8 * 48 and len(result["confusion"]) == 8
    assert result["macro_f1"] < 0.3


def test_the_shortcut_check_finds_a_planted_leak():
    t = traders_table(n_per=48)
    t["account_size"] = [10 ** (2.5 + e3.ARCHETYPES.index(a) / 3) for a in t["first"]]
    assert e3.shortcut_check(t)["macro_f1"] > 0.9


def test_nuisance_matrix_has_no_archetype_column():
    m = e3.nuisance_matrix(traders_table())
    assert not any(a in c for c in m.columns for a in e3.ARCHETYPES)
    assert {"log_account", "target_20", "trend_up", "vol_high"} <= set(m.columns)


def test_coverage_rows_mark_values_outside_the_range():
    rows = e3.coverage_rows(
        {"win_rate": (0.2, 0.7), "symbol_count": (None, None)},
        {"demo": {"win_rate": 0.9, "symbol_count": 1.0}},
    )
    assert rows[0]["demo_outside"] is True and rows[1]["demo_outside"] is None


def test_detector_rows_count_not_run_separately():
    t = traders_table(n_per=4)
    f = pd.DataFrame({"trader_id": t.trader_id})
    for d in e3.DETECTORS:
        f[f"d_{d}_flag"] = [None, True, False, True] * (len(t) // 4)
    row = e3.detector_rows(t, f)[0]
    assert row["revenge_flag_rate"] == pytest.approx(2 / 3, abs=1e-4)
    assert row["revenge_not_run"] == 1


# --- committed figures and notebook --------------------------------------------------------------


def test_the_committed_e3a_figures_are_complete_and_aggregate():
    folder = reporting.FIGURES / "E3a"
    for name in REQUIRED:
        for kind in ("png", "csv", "txt"):
            assert (folder / f"{name}.{kind}").is_file(), (name, kind)
        assert len((folder / f"{name}.txt").read_text(encoding="utf-8").splitlines()) == 2
        header = (folder / f"{name}.csv").read_text(encoding="utf-8").splitlines()[0]
        for column in ("entry_price", "exit_price", "open_minute", "close_minute", "net_pnl"):
            assert column not in header, (name, column)
    assert not (folder / "feature_coverage_real.png").exists()  # the private version stays private
    assert (reporting.FIGURES / "README.md").read_text(encoding="utf-8") == reporting.index_text()


def test_notebook_01_ran_top_to_bottom_without_error():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    code = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert [c["execution_count"] for c in code] == list(range(1, len(code) + 1))
    for cell in code:  # the execution counts above show every cell ran (some print nothing)
        assert all(o["output_type"] != "error" for o in cell["outputs"])
    texts = [o.get("text", "") for c in code for o in c["outputs"]]
    printed = "".join("".join(t) if isinstance(t, list) else t for t in texts)
    assert "MISSING" not in printed and "Traceback" not in printed
    assert printed.count("produced  E3a/") == len(REQUIRED)
    assert no_private_dir_name(NOTEBOOK.read_text(encoding="utf-8"))
