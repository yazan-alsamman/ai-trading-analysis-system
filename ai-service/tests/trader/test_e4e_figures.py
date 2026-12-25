"""Step E4e figures (docs/trader/reporting.md): registration and the committed figures."""

from tools.trader_synth import e4e, reporting


def test_the_figures_are_registered():
    assert reporting.STEPS.index("E4e") == reporting.STEPS.index("E4d") + 1
    assert e4e.FIGURES == ("style_change_recall", "style_change_false_positives", "layer_b_gap")


def test_the_committed_e4e_figures_are_complete_and_aggregate():
    folder = reporting.FIGURES / "E4e"
    for name in e4e.FIGURES:
        for kind in ("png", "csv", "txt"):
            assert (folder / f"{name}.{kind}").is_file(), (name, kind)
        assert len((folder / f"{name}.txt").read_text(encoding="utf-8").splitlines()) == 2
        header = (folder / f"{name}.csv").read_text(encoding="utf-8").splitlines()[0].split(",")
        for column in ("trader_id", "index", "seed", "p_good", "early_top", "recent_top"):
            assert column not in header, (name, column)
        assert {"n", "rate", "low", "high"} <= set(header) or name == "layer_b_gap"
    assert (reporting.FIGURES / "README.md").read_text(encoding="utf-8") == reporting.index_text()
