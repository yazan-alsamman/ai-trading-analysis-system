"""Step E6 figures on a hand-made offline table (no private data)."""

import matplotlib

matplotlib.use("Agg")

import pandas as pd  # noqa: E402

from tools.trader_synth import e6_figures as F  # noqa: E402

RULES = ["A2.strength_axis", "A3.withheld", "A3.band", "A3.closing"]


def table() -> pd.DataFrame:
    rows = []
    for i in range(6):
        for prices in (True, False):
            for lang in ("en", "ar"):
                rules = ["A3.closing", "A3.band" if prices else "A3.withheld"]
                if i % 2:
                    rules.append("A2.strength_axis")
                rows.append({"trader_id": f"t{i}", "prices": prices, "lang": lang, "trades": 40,
                             "status": "scored" if prices else "withheld", "passed": i != 5,
                             "reasons": "" if i != 5 else "missing_band",
                             "words": 120 + i + (0 if lang == "en" else -15), "chars": 700,
                             "rules": ";".join(sorted(rules))})  # fmt: skip
    return pd.DataFrame(rows)


def test_number_check_counts():
    fig, rows, caption = F.number_check(table())
    assert [r["group"] for r in rows] == ["with prices, en", "with prices, ar",
                                          "without prices, en", "without prices, ar"]  # fmt: skip
    assert all(r["histories"] == 6 and r["passed"] == 5 for r in rows)
    assert rows[0]["scored"] == 6 and rows[2]["withheld"] == 6
    assert len(caption) == 2


def test_rule_coverage_counts():
    _, rows, _ = F.rule_coverage(table(), RULES)
    by = {r["rule"]: r for r in rows}
    assert by["A3.band"]["with prices, en"] == 6 and by["A3.band"]["without prices, en"] == 0
    assert by["A3.withheld"]["without prices, ar"] == 6
    assert by["A2.strength_axis"]["with prices, ar"] == 3


def test_length_and_rows_hold_no_trader():
    _, rows, _ = F.length(table())
    assert rows[0]["words_min"] == 120 and rows[1]["words_max"] == 110
    for fn in (F.number_check, F.length):
        _, r, _ = fn(table())
        assert not any("trader" in k for row in r for k in row)


def test_save_all_writes_three_files_per_figure(tmp_path, monkeypatch):
    from tools.trader_synth import reporting

    monkeypatch.setattr(reporting, "FIGURES", tmp_path)
    real = reporting.save

    def save(fig, **kw):
        return real(fig, figures=tmp_path, **kw)

    monkeypatch.setattr(reporting, "save", save)
    assert F.save_all(table(), RULES) == ["number_check", "rule_coverage", "length"]
    for name in F.FIGURES:
        for kind in ("png", "csv", "txt"):
            assert (tmp_path / "E6" / f"{name}.{kind}").exists()


def live_inputs():
    from tests.trader.test_e6b import rows
    from tools.trader_synth import e6b

    r = rows()
    return e6b.aggregates(r), e6b.per_call_table(r)


def test_live_figures_count_by_language():
    agg, calls = live_inputs()
    _, rows, caption = F.llm_pass_rate(agg)
    assert [(r["lang"], r["first_attempt_pass_rate"], r["template_share"]) for r in rows] == [
        ("en", 0.5, 0.5), ("ar", 0.5, 0.5)]  # fmt: skip
    _, rows, _ = F.llm_rejections(agg)
    by = {(r["lang"], r["what"], r["name"]): r["count"] for r in rows}
    assert by[("en", "call outcome", "rate_limit")] == 2
    assert by[("ar", "rejection reason", "number_not_in_payload")] == 2
    _, rows, _ = F.llm_latency(calls, agg)
    assert rows[0]["answered_calls"] == 4 and rows[0]["median_s"] == 11.5
    assert len(caption) == 2 and not any("trader" in k for row in rows for k in row)


def test_live_latency_shows_every_answered_call():
    agg, calls = live_inputs()
    _, rows, _ = F.llm_latency(calls, agg)
    summary = [r for r in rows if r["row"] == "summary"]
    points = [r for r in rows if r["row"] == "call"]
    assert [r["lang"] for r in summary] == ["en", "ar"]
    assert len(points) == int(calls.answered.sum()) and all("trader" not in k for k in points[0])


BEFORE_E9 = "e841bd9"  # the E6b figures as committed before step E9


def test_e9_figure_fixes_keep_every_committed_value():
    """A4: the E6 live CSVs keep every value of the previous commit (rows and columns may be
    added after them)."""
    import csv
    import io
    import subprocess
    from pathlib import Path

    import pytest

    root = Path(__file__).resolve().parents[2]
    for name in ("llm_pass_rate", "llm_rejections", "llm_latency"):
        rel = f"ai-service/docs/trader/figures/E6/{name}.csv"
        try:
            cmd = ["git", "show", f"{BEFORE_E9}:{rel}"]
            old_text = subprocess.run(cmd, cwd=root, capture_output=True, text=True,
                                      check=True).stdout  # fmt: skip
        except (OSError, subprocess.CalledProcessError):
            pytest.skip("git history not available")
        old = list(csv.DictReader(io.StringIO(old_text)))
        new = list(csv.DictReader(io.StringIO((root / rel.removeprefix("ai-service/")).read_text(
            encoding="utf-8"))))  # fmt: skip
        assert len(new) >= len(old), name
        for a, b in zip(old, new, strict=False):
            assert {k: b[k] for k in a} == a, name
