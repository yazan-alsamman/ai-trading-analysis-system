"""Step E3b figures (docs/trader/reporting.md): the row functions on toy tables, the hand-made
martingale examples, the registered figure list, and the committed figures and notebook."""

import json
from pathlib import Path

import pandas as pd

from tests.trader.conftest import no_private_dir_name
from tools.trader_synth import e3b_figures as eb
from tools.trader_synth import reporting
from tools.trader_synth.calibrate_detectors import DETECTORS

ROOT = Path(__file__).resolve().parents[2]
NOTEBOOK = ROOT / "tools" / "trader_synth" / "notebooks" / "02_detector_calibration.ipynb"
REQUIRED = eb.PREREG["figures"]["required"]


def test_the_figures_are_registered():
    assert eb.STEP == "E3b" and "E3b" in reporting.STEPS
    assert REQUIRED == ["detector_grid", "confusion", "flag_rates_v2_v3", "martingale_chain",
                        "layer_a_v3"]  # fmt: skip


def test_a_detector_that_did_not_run_is_not_flagged():
    assert list(eb.flagged(pd.Series([True, False, None, float("nan")]))) == [
        True, False, False, False]  # fmt: skip


def test_confusion_rows_on_a_toy_table():
    ids = ["a", "b", "c", "d"]
    truth = pd.DataFrame({n: [True, True, False, False] for n in DETECTORS}, index=ids)
    flags = pd.DataFrame({f"d_{n}_flag": [True, None, True, False] for n in DETECTORS}, index=ids)
    rows = eb.confusion_rows({"train": truth}, {"train": flags})
    r = rows[0]
    assert (r["tp"], r["fn"], r["fp"], r["tn"]) == (1, 1, 1, 1)
    assert r["prevalence"] == 0.5 and r["f1"] == 0.5 and len(rows) == len(DETECTORS)


def test_the_martingale_examples():
    rows, results = eb.chain_rows()
    assert results["doubling"].flag is True and results["doubling"].episodes == 3
    assert results["varying"].flag is False and results["varying"].episodes == 0
    named = [r for r in rows if r["example"] == "doubling" and r["in_episode"]]
    assert sorted({r["volume"] for r in named}) == [0.5, 1.0, 2.0, 4.0]


def test_the_committed_e3b_figures_are_complete_and_aggregate():
    folder = reporting.FIGURES / "E3b"
    for name in REQUIRED:
        for kind in ("png", "csv", "txt"):
            assert (folder / f"{name}.{kind}").is_file(), (name, kind)
        assert len((folder / f"{name}.txt").read_text(encoding="utf-8").splitlines()) == 2
        header = (folder / f"{name}.csv").read_text(encoding="utf-8").splitlines()[0]
        for column in ("trader_id", "entry_price", "exit_price", "open_minute", "pa_stop_use"):
            assert column not in header, (name, column)
    grid = pd.read_csv(folder / "detector_grid.csv")
    assert grid.groupby("detector").chosen.sum().to_dict() == dict.fromkeys(DETECTORS, 1)
    assert (reporting.FIGURES / "README.md").read_text(encoding="utf-8") == reporting.index_text()


def test_notebook_02_ran_top_to_bottom_without_error():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    code = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert [c["execution_count"] for c in code] == list(range(1, len(code) + 1))
    for cell in code:
        assert all(o["output_type"] != "error" for o in cell["outputs"])
    texts = [o.get("text", "") for c in code for o in c["outputs"]]
    printed = "".join("".join(t) if isinstance(t, list) else t for t in texts)
    assert "MISSING" not in printed and "Traceback" not in printed
    assert printed.count("produced  E3b/") == len(REQUIRED)
    assert "0 differences in 8624 traders" in printed
    assert "agrees on 8624" in printed and "agrees on 1844" in printed
    assert "training metrics of the shipped score_v3 equal the selection: True" in printed
    text = NOTEBOOK.read_text(encoding="utf-8")
    assert no_private_dir_name(text) and "\\\\Users\\\\" not in text  # no local paths


# step E3c: figure readability only; no number, value or configuration changed

SCORE_V3_SHA256 = "20631ebaa7863ce809762a30a2e73952b0d8efdfc37e52adf9a676e7f985565e"
# SHA-256 of each figure CSV's E3b columns (as committed in 39e9776), written with LF endings
E3B_CSV_SHA256 = {
    "confusion": "52b06c184051bcedfd970e956df356d5b267c8476ca9cf887315dbf6387e5286",
    "detector_grid": "645860ad78d54dcfcdb2a2117e41f54f966a3889f71c250d3f5fa0c8b8d284b6",
    "flag_rates_v2_v3": "78c3c58f908df72d910d1d1d2a29a6a740dbe5b58719f7f01cc0f73379f0e322",
    "layer_a_v3": "e91219950651e283a899a8dad14c8b98f11a5ba82020eec700bffc71826650cf",
    "martingale_chain": "dcb819249fa61dbc53c3e56bfa374208b537d99a08b926434c7d3c2b464f8c35",
}
E3B_COLUMNS = {
    "confusion": None, "flag_rates_v2_v3": None, "layer_a_v3": None, "martingale_chain": None,
    "detector_grid": ["detector", "candidate", "label", "precision", "recall", "f1", "fpr",
                      "flagged", "tp", "fp", "fn", "tn", "chosen"],
}  # fmt: skip


def test_score_v3_is_unchanged():
    from app.trader.engine.config import DEFAULT_PATH, file_hash

    assert DEFAULT_PATH.name == "score_v3.toml"
    assert file_hash(DEFAULT_PATH.read_bytes()) == SCORE_V3_SHA256


def test_no_number_in_the_e3b_figure_csvs_changed():
    import hashlib

    folder = reporting.FIGURES / "E3b"
    for name, digest in E3B_CSV_SHA256.items():
        table = pd.read_csv(folder / f"{name}.csv")
        columns = E3B_COLUMNS[name] or list(table.columns)
        text = table[columns].to_csv(index=False, lineterminator="\n")
        assert hashlib.sha256(text.encode()).hexdigest() == digest, name
    grid = pd.read_csv(folder / "detector_grid.csv")
    assert list(grid.columns) == E3B_COLUMNS["detector_grid"] + ["short_label"]


def test_short_labels_and_index_groups():
    assert eb.short_label("martingale", "martingale_volume_multiple=2.0, martingale_min_steps=3, "
                          "martingale_min_episodes=1, martingale_min_escalation=0.25") == (
        "m2.0 s3 E1 r0.25")  # fmt: skip
    assert eb.short_label("tilt", "burst_window_hours=2, burst_multiple=8.0, "
                          "tilt_daily_loss=0.01, tilt_after_hours=4") == "1% 4h"  # fmt: skip
    rows = pd.read_csv(reporting.FIGURES / "E3b" / "detector_grid.csv").to_dict("records")
    for name in DETECTORS:
        own = [r for r in rows if r["detector"] == name]
        groups = eb.candidate_groups(rows, name)
        covered = sum(int(g["indexes"].split("-")[1]) - int(g["indexes"].split("-")[0]) + 1
                      for g in groups)  # fmt: skip
        assert covered == len(own), name
        assert len({r["short_label"] for r in own}) == len(own), name  # labels are unique
