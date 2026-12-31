"""Loader helper of the thesis notebooks (tools/trader_synth/notebooks/thesis/).

The thesis notebooks tell each experiment as a short research narrative. Their code cells read
the saved results through this module by plain names ("final test", "classifier comparison"),
so the visible cells read naturally. Internal step folders and file names stay inside this
module.

Everything here only reads committed files: the results JSON files, the figure CSVs, the
experiments table, the registry and the Markdown docs. Nothing is computed on a test set and no
model or language model is called. Figures are linked by relative path, never embedded or copied.
``check`` asserts that a number shown in a notebook equals its saved source, at the precision
shown.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]  # ai-service
DOCS = ROOT / "docs" / "trader"
FROM_THESIS = "../../../../"  # ai-service, seen from tools/trader_synth/notebooks/thesis
PRIVATE_ENV = "TRADER_ANALYSIS_PRIVATE_DIR"

# --- plain names ---------------------------------------------------------------------------------

RESULTS = {
    "final test": "E8a_aggregates.json",
    "calibration comparison": "Q2_calibration_comparison.json",
    "fresh test": "Q2b_fresh_test.json",
    "paired bootstrap": "Q2c_paired_bootstrap.json",
    "explanation offline check": "E6_offline.json",
    "explanation live run": "E6b_live.json",
    "persona checks": "E8b_aggregates.json",
}

FIGURES = {
    # the data
    "spread by month": ("E2c", "spread_by_month"),
    "news events per year": ("E2c", "high_events_per_year"),
    "news range ratio": ("E2c", "range_ratio_by_series"),
    "scoring curves": ("E2c", "scoring_curves"),
    # the generator (final dataset)
    "shortcut check": ("E3a3", "shortcut_check"),
    "skill against random": ("E3a3", "skill_vs_random"),
    "history length": ("E3a3", "history_length"),
    "regime balance": ("E3a3", "regime_balance"),
    "blend pairs": ("E3a3", "blend_pairs"),
    "dataset counts": ("E3a3", "counts_heatmap"),
    "outcome share": ("E3a3", "p_good"),
    "equity samples": ("E3a3", "equity_samples"),
    "shortcut check, generator 1.1": ("E3a", "shortcut_check"),
    "shortcut check, generator 1.2": ("E3a2", "shortcut_check"),
    # the classifier
    "cluster table": ("E4a", "cluster_table"),
    "projections": ("E4a", "projection_pca_tsne"),
    "classifier comparison": ("E4a", "model_comparison"),
    "classifier ablation": ("E4a", "ablation"),
    "classifier learning curve": ("E4a", "learning_curve"),
    "classifier reliability": ("E4a", "reliability"),
    "classifier confusion": ("E4a", "confusion_models"),
    "unclear coverage": ("E4a", "unclear_coverage"),
    "feature importance": ("E4a", "importance_shap"),
    "classifier by history length": ("E4a", "macro_f1_by_length"),
    # the detectors
    "detector confusion": ("E3b", "confusion"),
    "detector grid": ("E3b", "detector_grid"),
    "detector flag rates": ("E3b", "flag_rates_v2_v3"),
    # the outcome model and the final score
    "outcome model comparison": ("E4b", "layer_b_comparison"),
    "outcome model calibration": ("E4b", "layer_b_calibration"),
    "outcome model coefficients": ("E4b", "layer_b_coefficients"),
    "outcome model roc": ("E4b", "layer_b_roc_pr"),
    "final score by type": ("E4b", "final_score_by_archetype"),
    "final score scatter": ("E4b", "final_score_scatter"),
    "band width before and after": ("E4c", "band_width_before_after"),
    "calibration after the spread break": ("E4c", "layer_b_calibration_after_break"),
    # robustness and style change
    "classifier by severity": ("E4d", "classifier_vs_severity"),
    "outcome model by severity": ("E4d", "layer_b_by_severity"),
    "final score shift": ("E4d", "final_score_shift"),
    "detectors by severity": ("E4d", "detectors_by_severity"),
    "drift traders": ("E4d", "drift_traders"),
    "style change false positives": ("E4e", "style_change_false_positives"),
    "style change recall": ("E4e", "style_change_recall"),
    "outcome model gap": ("E4e", "layer_b_gap"),
    # weak points
    "weak point funnel": ("E5", "bh_funnel"),
    "planted behaviour recall": ("E5", "planted_recall"),
    "money impact by segment": ("E5", "money_impact_by_segment"),
    "what-if distribution": ("E5c", "what_if_distribution"),
    "what-if example": ("E5c", "what_if_example"),
    "outcome model contributions": ("E5c", "layer_b_contributions"),
    "model explanation groups": ("E5d", "group_frequency"),
    # the explanation
    "explanation number check": ("E6", "number_check"),
    "explanation live pass rate": ("E6", "llm_pass_rate"),
    "explanation live latency": ("E6", "llm_latency"),
    "explanation length": ("E6", "length"),
    # the final held-out test and the price guard
    "final test confusion": ("E8", "confusion"),
    "final test reliability": ("E8", "reliability"),
    "final test outcome calibration": ("E8", "layer_b_calibration"),
    "final test final score by type": ("E8", "final_score_by_archetype"),
    "final test detectors": ("E8", "detector_confusion"),
    "with and without prices": ("E8", "with_vs_without_prices"),
    "persona sub-scores": ("E8b", "persona_sub_scores"),
    # calibration comparison and the fresh test
    "reliability, no calibration": ("Q2", "reliability_none"),
    "reliability, isotonic": ("Q2", "reliability_isotonic"),
    "reliability, sigmoid": ("Q2", "reliability_sigmoid"),
    "fresh test confusion, served": ("Q2b", "confusion_a"),
    "fresh test confusion, candidate": ("Q2b", "confusion_b"),
    "fresh test reliability, served": ("Q2b", "reliability_a"),
    "fresh test reliability, candidate": ("Q2b", "reliability_b"),
}

STEPS = {  # plain name -> row of the generated experiments table
    "score rules": "E2",
    "news calendar": "E2b",
    "reference spread": "E2c",
    "generator 1.1": "E3a",
    "generator 1.2": "E3a2",
    "generator 1.3": "E3a3",
    "detectors": "E3b",
    "classifier": "E4a",
    "outcome model": "E4b",
    "corrections": "E4c",
    "robustness": "E4d",
    "style change": "E4e",
    "weak points": "E5",
    "weak points v2": "E5c",
    "model explanations": "E5d",
    "final test": "E8a",
    "price guard": "E8a2",
    "explanation": "E6",
    "explanation live run": "E6b",
    "calibration comparison": "Q2",
    "fresh test": "Q2b",
}

REGISTRATIONS = {  # plain name -> registry id
    "generator 1.3": "E3a3-dataset-v1",
    "detectors": "E3b-detectors-v1",
    "classifier": "E4a-classifier-v1",
    "outcome model": "E4b-final-v1",
    "corrections": "E4c-corrections-v1",
    "robustness": "E4d-robustness-v1",
    "style change": "E4e-style-change-v1",
    "weak points": "E5-weak-points-v1",
    "weak points v2": "E5c-weak-points-v2",
    "model explanations": "E5d-model-explanations-v1",
    "final test": "E8a-final-test-v1",
    "price guard": "E8a2-price-guard-v1",
    "explanation": "E6-narrative-v1",
    "explanation live run": "E6b-narrative-v1.1",
    "calibration comparison": "Q2-calibration-comparison-v1",
    "fresh test": "Q2b-fresh-test-v1",
}

DOCUMENTS = {
    "data sources": "docs/trader/data_sources.md",
    "generator design": "docs/trader/generator.md",
    "features": "docs/trader/features.md",
    "classifier model card": "docs/trader/model_card_classifier.md",
    "detector model card": "docs/trader/model_card_detectors.md",
    "outcome model card": "docs/trader/model_card_layer_b.md",
    "robustness report": "docs/trader/robustness.md",
    "weak points report": "docs/trader/weak_points.md",
    "explanation design": "docs/trader/narrative.md",
    "final test report": "docs/trader/final_test.md",
    "registry": "docs/trader/registry.md",
    "deployment": "docs/trader/DEPLOYMENT.md",
    "corrections": "docs/trader/corrections.md",
    "experiments table": "docs/trader/experiments.md",
    "calendar": "app/trader/data/calendar/us_calendar_2016-01_2026-12_v2026.12.22-1.csv",
}

_CHECKS: list[dict] = []


# --- reading -------------------------------------------------------------------------------------


def text(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def doc_text(name: str) -> str:
    return text(DOCUMENTS[name])


def result(name: str) -> dict:
    """A saved results file by its plain name."""
    return json.loads((DOCS / "results" / RESULTS[name]).read_text(encoding="utf-8"))


def table(name: str) -> pd.DataFrame:
    """The data behind a saved figure, by its plain name."""
    folder, file = FIGURES[name]
    return pd.read_csv(DOCS / "figures" / folder / f"{file}.csv", keep_default_na=False,
                       na_values=[""])  # fmt: skip


def key_numbers(step: str) -> dict[str, str]:
    """The key numbers of a step in the generated experiments table (label -> value text)."""
    rows = list(csv.DictReader(io.StringIO(text("docs/trader/experiments.csv"))))
    (row,) = [r for r in rows if r["step"] == STEPS[step]]
    if row["key_numbers"] == "not recorded":
        return {}
    out = {}
    for part in row["key_numbers"].split("; "):
        label, _, value = part.rpartition(": ")
        out[label] = value
    return out


def key(step: str, label: str) -> str:
    return key_numbers(step)[label]


def doc_number(name: str, pattern: str) -> str:
    """Group 1 of a regular expression in a committed document (spaces match line breaks)."""
    m = re.search(re.sub(r" +", r"\\s+", pattern), doc_text(name))
    if not m:
        raise ValueError(f"{name}: no match for {pattern!r}")
    return m.group(1)


def doc_table(name: str, header_starts: str, nth: int = 1) -> pd.DataFrame:
    """The ``nth`` Markdown table of a committed document whose header starts with the text."""
    lines = [line.strip() for line in doc_text(name).splitlines()]
    seen = 0
    for i, line in enumerate(lines):
        if line.startswith(header_starts):
            seen += 1
            if seen < nth:
                continue
            rows = []
            for row in lines[i:]:
                if not row.startswith("|"):
                    break
                rows.append([c.strip().strip("*").strip("`") for c in row.strip("|").split("|")])
            return pd.DataFrame(rows[2:], columns=rows[0])
    raise ValueError(f"{name}: no table starting {header_starts!r}")


def registration(name: str, hashed: bool = True) -> dict:
    """When the plan of a step was registered, and whether its file still has the recorded hash.

    Returns the date and a yes/no; the identifier and the hash are not returned (they are kept
    in the registry). ``hashed=False`` for a plan whose file was later amended by a recorded
    amendment (the explanation's time limits): then only the date is returned."""
    for line in text("docs/trader/registry.md").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0] == REGISTRATIONS[name]:
            if not hashed:
                return {"registered on": cells[1]}
            data = (ROOT / cells[2].strip("`")).read_bytes().replace(b"\r\n", b"\n")
            same = hashlib.sha256(data).hexdigest() == cells[3].strip("`")
            return {"registered on": cells[1], "file unchanged since": "yes" if same else "NO"}
    raise KeyError(name)


def calendar_counts() -> dict:
    """Rows, rows added back to 2016, cancelled rows and dated events of the shipped calendar.

    The rows added when the calendar was extended to 2016 carry identifiers in a block of their
    own (they start with "E2"); identifiers are used here only to count, never shown."""
    rows = list(csv.DictReader(io.StringIO(doc_text("calendar"))))
    dated = [r for r in rows if r["datetime_utc"]]
    first = min(r["datetime_utc"] for r in dated)[:10]
    last = max(r["datetime_utc"] for r in dated)[:10]
    added = sum(r["event_id"].startswith("E2") for r in rows)
    return {
        "rows": len(rows),
        "added back to 2016": added,
        "cancelled (no date)": len(rows) - len(dated),
        "dated events": len(dated),
        "series": len({r["event_code"] for r in rows}),
        "first event": first,
        "last event": last,
    }


def calendar_manifest() -> dict:
    path = DOCUMENTS["calendar"].replace(".csv", ".manifest.json")
    return json.loads(text(path))


# --- showing -------------------------------------------------------------------------------------


def link(path: str, label: str) -> str:
    return f"[{label}]({FROM_THESIS}{path})"


def doc_link(name: str, label: str | None = None) -> str:
    return link(DOCUMENTS[name], label or name)


def figure(name: str, what: str) -> None:
    """Show a link to a saved figure (never embedded) with one sentence on what it shows."""
    from IPython.display import Markdown, display

    folder, file = FIGURES[name]
    path = f"docs/trader/figures/{folder}/{file}.png"
    if not (ROOT / path).exists():
        raise FileNotFoundError(path)
    display(Markdown(f"Figure: {link(path, name)}. {what}"))


def notebook_link(file: str, label: str) -> str:
    """A link from the overview to another thesis notebook in the same folder."""
    if not (ROOT / "tools/trader_synth/notebooks/thesis" / file).exists():
        raise FileNotFoundError(file)
    return f"[{label}]({file})"


def private_dir() -> Path | None:
    """The private folder if it is set and present; its path is never printed."""
    value = os.environ.get(PRIVATE_ENV)
    return Path(value) if value and Path(value).is_dir() else None


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# --- checks --------------------------------------------------------------------------------------


def _parts(shown) -> tuple[Decimal, int, int]:
    """The shown number, its decimals and its scale (100 for a percent)."""
    s = str(shown).replace(",", "").strip()
    scale = 100 if s.endswith("%") else 1
    s = s.rstrip("%").lstrip("+")
    decimals = len(s.split(".")[1]) if "." in s else 0
    return Decimal(s), decimals, scale


def saved_value(saved, shown_as_percent: bool) -> Decimal:
    """A saved value in the units of the shown number. A saved fraction (0.29) is scaled by 100
    for a shown percent; a saved text that is already a percent ("29.0%") is not scaled again,
    and is divided by 100 when the shown number is a fraction."""
    s = str(saved).replace(",", "").strip()
    if s.endswith("%"):
        value = Decimal(s.rstrip("%"))
        return value if shown_as_percent else value / 100
    return Decimal(s) * (100 if shown_as_percent else 1)


def check(label: str, shown, saved, source: str) -> None:
    """Assert that ``shown`` (as printed, e.g. "0.727" or "29.0%") equals ``saved`` at that
    precision (half-up rounding). A percent shown twice ("2900%" for a saved "29.0%") fails."""
    value, decimals, scale = _parts(shown)
    exact = saved_value(saved, scale == 100)
    rounded = exact.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    ok = rounded == value
    _CHECKS.append({"number": label, "shown": str(shown), "saved": str(saved), "source": source,
                    "equal": "yes" if ok else "NO"})  # fmt: skip
    assert ok, f"{label}: shown {shown}, saved {saved} ({source})"


def check_true(label: str, condition: bool, source: str) -> None:
    _CHECKS.append({"number": label, "shown": "yes", "saved": "yes" if condition else "no",
                    "source": source, "equal": "yes" if condition else "NO"})  # fmt: skip
    assert condition, f"{label} ({source})"


def passed() -> None:
    """Print the short pass list of the reproducibility check."""
    bad = [c for c in _CHECKS if c["equal"] != "yes"]
    print(f"{len(_CHECKS) - len(bad)} of {len(_CHECKS)} numbers equal their saved source:")
    for c in _CHECKS:
        print(f"  {'pass' if c['equal'] == 'yes' else 'FAIL'}  {c['number']} = {c['shown']}"
              f"  ({c['source']})")  # fmt: skip
    assert not bad


def reset() -> None:
    _CHECKS.clear()


# --- the two test-opening logs and the fresh test's saved predictions ----------------------------


def fresh_test_openings() -> int:
    """Entries in the fresh test's committed opening log (one per opening)."""
    log = ROOT / "tools" / "trader_synth" / "experimental" / "q2" / "fresh_test_opening.log"
    return sum(1 for line in log.read_text(encoding="utf-8").splitlines() if line.strip())


def final_test_openings(private: Path) -> int:
    """Entries in the final test's private opening log (one per opening); needs the private dir."""
    log = private / "results" / "E8a" / "openings.jsonl"
    return sum(1 for line in log.read_text(encoding="utf-8").splitlines() if line.strip())


def fresh_predictions_match(private: Path) -> bool:
    """Whether the saved per-trader predictions of the fresh test still have the hash the paired
    bootstrap recorded (hash only; nothing is evaluated)."""
    from tools.trader_synth import q2b

    file = q2b.dataset_dir(private) / "evaluation" / "fresh_results.parquet"
    return file.exists() and file_sha256(file) == result("paired bootstrap")["source_sha256"]
