"""Step E9: the overview notebook (10_engine_overview.ipynb) and its helpers."""

import json
import os
import re
from pathlib import Path

import pandas as pd
import pytest

from tools.trader_synth import overview as O
from tools.trader_synth import private_scan as S

NOTEBOOK = O.NOTEBOOKS / "10_engine_overview.ipynb"
# Private values are checked by their SHA-256, read from the private folder
# (tools/trader_synth/private_scan.py); the shapes (paths, keys, the demo persona prefix) always.
PRIVATE_PATTERNS = tuple(S.STRUCTURAL.values())
NO_HASHES = S.skip_reason() or ""
needs_hashes = pytest.mark.skipif(bool(NO_HASHES), reason=NO_HASHES)


def private_hits(text: str, extra: dict[str, str] | None = None) -> list[str]:
    """Kinds of private value (when the hashes are available) or shape found; never a value."""
    return S.find(text, extra=extra, structural=True)


LINK = re.compile(r"!\[[^\]]*\]\((\.\./[^)]+\.png)\)")


def nb() -> dict:
    return json.loads(NOTEBOOK.read_text(encoding="utf-8"))


def everything(n: dict) -> str:
    """Sources and outputs as text."""
    parts = []
    for c in n["cells"]:
        parts.append("".join(c["source"]))
        for o in c.get("outputs", []):
            parts.append(json.dumps(o))
    return "\n".join(parts)


def test_the_notebook_is_executed_and_small():
    n = nb()
    code = [c for c in n["cells"] if c["cell_type"] == "code"]
    assert code and all(c["execution_count"] for c in code)
    assert [c["execution_count"] for c in code] == list(range(1, len(code) + 1))
    assert not any(o["output_type"] == "error" for c in code for o in c["outputs"])
    assert NOTEBOOK.stat().st_size < 5_000_000


def test_every_linked_figure_exists():
    links = LINK.findall(everything(nb()))
    assert len(set(links)) >= 35
    for link in set(links):
        assert link.startswith(O.FIGURE_LINK_PREFIX)
        assert (NOTEBOOK.parent / link).resolve().is_file(), link
    for link in re.findall(r"\]\((\.\./[^)]+\.md)\)", everything(nb())):
        assert (NOTEBOOK.parent / link).resolve().is_file(), link


def test_figures_are_linked_not_embedded():
    for c in nb()["cells"]:
        for o in c.get("outputs", []):
            assert "image/png" not in o.get("data", {})


def test_every_section_is_present():
    heads = [ "".join(c["source"]).splitlines()[0] for c in nb()["cells"]
              if c["cell_type"] == "markdown"]  # fmt: skip
    numbered = [h for h in heads if re.match(r"## \d+\. ", h)]
    assert [int(re.match(r"## (\d+)\.", h).group(1)) for h in numbered] == list(range(1, 18))
    assert "## Demo personas" in heads


def test_no_private_shapes_in_the_notebook():
    text = everything(nb())
    assert [p for p in PRIVATE_PATTERNS if re.search(p, text, re.IGNORECASE)] == []


@needs_hashes
def test_no_private_values_in_the_notebook():
    assert private_hits(everything(nb())) == []


def test_the_prose_types_no_numbers_for_the_persona():
    persona = next("".join(c["source"]) for c in nb()["cells"]
                   if "".join(c["source"]).startswith("## Demo personas"))  # fmt: skip
    assert not re.search(r"\d+\.\d|\d{2,}", persona)


def test_no_language_model_call():
    text = everything(nb())
    assert "genai" not in text and "GEMINI" not in text
    src = Path(O.__file__).read_text(encoding="utf-8")
    assert 'narrative_section(report, lang, "template")' in src
    assert "app.agent" not in src and "genai" not in src
    for s in re.findall(r"source template, check passed (\w+), fallback (\w+)", text):
        assert s == ("True", "template_only")


def test_the_demo_ran_or_says_it_was_skipped():
    text = everything(nb())
    assert ("source template" in text) or ("skipped: TRADER_ANALYSIS_PRIVATE_DIR" in text)
    assert O.DEMO_RULE in text or "skipped" in text


def test_the_demo_trader_rule_is_deterministic_and_validation_only():
    traders = pd.DataFrame({
        "split": ["validation"] * 5, "index": [4, 1, 2, 3, 0],
        "trader_id": ["v4", "v1", "v2", "v3", "v0"],
        "kind": ["pure", "blend", "pure", "pure", "pure"],
        "first": ["disciplined", "disciplined", "conservative", "disciplined", "disciplined"],
    })  # fmt: skip
    counts = {"v4": 150, "v1": 300, "v2": 300, "v3": 120, "v0": 99}
    trades = pd.DataFrame({"trader_id": [t for t, n in counts.items() for _ in range(n)]})
    assert O.demo_trader(traders, trades) == "v3"
    assert O.demo_trader(traders.sample(frac=1, random_state=1), trades) == "v3"
    with pytest.raises(ValueError):
        O.demo_trader(traders.assign(split="test"), trades)


def test_every_table_reads_committed_files():
    for name in ("report_fields", "spread_break", "archetypes", "shortcut_check", "score_axes",
                 "detectors", "classifier_models", "layer_b_models", "final_by_archetype",
                 "band_rule", "robustness", "style_change", "bh_funnel", "what_if",
                 "test_vs_validation", "no_prices", "narrative_template", "narrative_live",
                 "narrative_answered", "experiments"):  # fmt: skip
        assert len(getattr(O, name)()) > 0, name


def test_the_answered_live_calls_match_the_committed_aggregates():
    live = O.result("E6b_live.json")["groups"]
    t = O.narrative_answered().set_index("lang")
    for lang, g in live.items():
        passed, rejected = g["passed_after_regeneration"], int(t.loc[lang, "rejected by the check"])
        assert t.loc[lang, "answered in time"] == passed + rejected
        assert t.loc[lang, "after the limit"] == g["answered_after_the_limit"]


def test_integrity_checks_pass():
    env = os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR", "").strip()
    rows = O.integrity(Path(env) if env else None)
    assert set(rows.result) <= {"pass", "skipped (private folder not set)"}
    assert (rows.result == "pass").sum() >= 7


def test_the_test_split_is_still_opened_once_and_nothing_frozen_changed():
    from tests.trader import test_price_guard as G

    G.test_the_test_split_was_opened_once()
    G.test_frozen_model_hashes_runtime_imports_and_dependencies_unchanged()
