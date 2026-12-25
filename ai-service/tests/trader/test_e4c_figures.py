"""Step E4c figures (docs/trader/reporting.md): the row functions on toy inputs and the committed
figures."""

import numpy as np
import pandas as pd

from tools.trader_synth import e4c, reporting


def test_the_figures_are_registered():
    assert reporting.STEPS.index("E4c") == reporting.STEPS.index("E4b") + 1
    assert e4c.FIGURES == ("layer_b_calibration_after_break", "band_width_before_after")


def test_band_rows_count_null_and_narrow_bands():
    trades = np.array([12, 15, 20, 40, 50, 400])
    before = pd.DataFrame({"trades": trades, "low": [50.0, 50, 50, 40, 40, 30],
                           "high": [50.5, 50.2, 60, 60, 41, 50]})  # fmt: skip
    after = before.assign(
        low=[None, 45.0, 45, 40, 40, 30],
        high=[None, 55.0, 60, 60, 41, 50],
        method=["pooled", "pooled", "weekday", "weekday", "pooled", "weekday"],
    )
    rows = e4c.band_compare_rows(before, after)
    old = next(r for r in rows if r["rule"].startswith("E4b") and r["length"] == "10-29")
    new = next(r for r in rows if r["rule"] == "E4c rule" and r["length"] == "10-29")
    assert old["traders"] == new["traders"] == 3
    assert old["under_1_point"] == 2 / 3 and old["null_band"] == 0
    assert new["under_1_point"] == 0 and new["null_band"] == 1 / 3 and new["pooled"] == 2 / 3


def test_the_committed_e4c_figures_are_complete_and_aggregate():
    folder = reporting.FIGURES / "E4c"
    for name in e4c.FIGURES:
        for kind in ("png", "csv", "txt"):
            assert (folder / f"{name}.{kind}").is_file(), (name, kind)
        caption = (folder / f"{name}.txt").read_text(encoding="utf-8")
        assert len(caption.splitlines()) == 2
        header = (folder / f"{name}.csv").read_text(encoding="utf-8").splitlines()[0]
        for column in ("trader_id", "entry_price", "exit_price", "p_good"):
            assert column not in header.split(","), (name, column)
    assert (
        "in-sample"
        in (folder / "layer_b_calibration_after_break.txt").read_text(encoding="utf-8").lower()
    )
    assert (reporting.FIGURES / "README.md").read_text(encoding="utf-8") == reporting.index_text()


def test_one_equivalence_figure_with_full_model_names():
    folder = reporting.FIGURES / "E4b"
    assert sorted(p.name for p in folder.glob("*equivalence*")) == [
        "equivalence.csv", "equivalence.png", "equivalence.txt"]  # fmt: skip
    csv = (folder / "equivalence.csv").read_text(encoding="utf-8")
    assert "classifier (LightGBM, isotonic, isolation forest)" in csv
