"""Step E4d figures (docs/trader/reporting.md): the metric functions on toy inputs and the
committed figures."""

import numpy as np
import pandas as pd

from tools.trader_synth import e4d_figures as ef
from tools.trader_synth import reporting


def test_the_figures_are_registered():
    assert reporting.STEPS.index("E4d") == reporting.STEPS.index("E4c") + 1
    assert len(ef.REQUIRED) == 8


def test_macro_f1_auc_and_the_expectations_on_toy_inputs():
    true = np.array(["gambler", "gambler", "novice", "novice"])
    assert ef.macro_f1(true, true) == 2 / 8  # two of eight classes present, both perfect
    assert ef.auc(np.array([0.9, 0.8, 0.2, 0.1]), np.array([1, 1, 0, 0])) == 1.0
    assert ef.auc(np.array([0.5]), np.array([1])) is None
    cls = [{"severity": s, "macro_f1": f, "confident_accuracy": a, "unclear_rate": u}
           for s, f, a, u in zip(ef.SEVERITIES, (0.95, 0.89, 0.9, 0.8), (0.9, 0.9, 0.84, 0.8),
                                 (0.03, 0.02, 0.1, 0.2), strict=True)]  # fmt: skip
    lb = [{"severity": s, "auc": 0.81} for s in ef.SEVERITIES]
    met = [e["met"] for e in ef.expectations(cls, lb)]
    assert met == [False, False, False, True]


def test_the_final_score_shift_is_paired_on_the_clean_twin():
    v = pd.DataFrame({"index": [0, 0, 1, 1], "severity": ["clean", "light"] * 2,
                      "archetype": ["gambler"] * 2 + ["novice"] * 2, "drift": False,
                      "final": [60.0, 50.0, 40.0, 45.0]})  # fmt: skip
    d = ef.paired(v, "final")
    assert sorted(d["shift"]) == [-10.0, 5.0]
    rows = ef.final_shift_rows(v)
    light = next(r for r in rows if r["severity"] == "light" and r["archetype"] == "all")
    assert light["pairs"] == 2 and light["mean"] == -2.5 and light["share_lower"] == 0.5


def test_the_committed_e4d_figures_are_complete_and_aggregate():
    folder = reporting.FIGURES / "E4d"
    for name in ef.REQUIRED:
        for kind in ("png", "csv", "txt"):
            assert (folder / f"{name}.{kind}").is_file(), (name, kind)
        assert len((folder / f"{name}.txt").read_text(encoding="utf-8").splitlines()) == 2
        header = (folder / f"{name}.csv").read_text(encoding="utf-8").splitlines()[0]
        for column in ("trader_id", "index", "seed", "entry_price", "exit_price", "p_good"):
            assert column not in header.split(","), (name, column)
    assert (reporting.FIGURES / "README.md").read_text(encoding="utf-8") == reporting.index_text()
