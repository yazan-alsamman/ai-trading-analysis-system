"""Step E9: the experiments table of the Trader Report Scoring Engine.

    python -m tools.trader_synth.experiments      # writes docs/trader/experiments.{csv,md}

One row per step (E1 to E6b) with its goal, what was tried, what was chosen, the selection rule,
the data the choice was made on, its key numbers, its pre-registration and hash, its commits and
whether it came after the test.

- **Numbers:** every number is read from a committed file (a figure CSV, a results JSON, a
  config TOML, or a sentence of a committed Markdown file), never typed here. Each key number
  names its source file. A step with no recorded number says "not recorded".
- **Hashes:** pre-registration ids and hashes are read from the registry table.
- **Commits:** read from the git history (subjects naming the step).
- **Text:** the goal and the description fields are plain summaries of the committed documents.
"""

from __future__ import annotations

import csv
import io
import json
import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "trader"
CSV_PATH = DOCS / "experiments.csv"
MD_PATH = DOCS / "experiments.md"
NOT_RECORDED = "not recorded"
COLUMNS = ("step", "goal", "tried", "chosen", "selection_rule", "chosen_on", "key_numbers",
           "sources", "preregistration", "preregistration_sha256", "commits",
           "after_the_test")  # fmt: skip


# --- number sources -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Num:
    """One key number: a label and where it is read from.

    kind "csv": ``where`` is a dict of column -> value selecting one row, ``key`` the column.
    kind "json": ``key`` is a dotted path. kind "toml": ``key`` is a dotted path.
    kind "md": ``key`` is a regular expression whose group 1 is the number (whitespace in the
    file, line breaks included, matches any whitespace in the pattern written as a space).
    """

    label: str
    kind: str
    path: str
    key: str
    where: tuple = ()

    def read(self) -> str:
        file = ROOT / self.path
        if self.kind == "csv":
            rows = list(csv.DictReader(io.StringIO(file.read_text(encoding="utf-8"))))
            hits = [r for r in rows if all(r[k] == v for k, v in self.where)]
            if len(hits) != 1:
                raise ValueError(f"{self.path}: {len(hits)} rows match {dict(self.where)}")
            return hits[0][self.key]
        if self.kind in ("json", "toml"):
            text = file.read_text(encoding="utf-8")
            data = json.loads(text) if self.kind == "json" else tomllib.loads(text)
            for part in self.key.split("."):
                data = data[int(part)] if isinstance(data, list) else data[part]
            return str(data)
        if self.kind == "md":
            pattern = re.sub(r" +", r"\\s+", self.key)
            m = re.search(pattern, file.read_text(encoding="utf-8"))
            if not m:
                raise ValueError(f"{self.path}: no match for {self.key!r}")
            return m.group(1)
        raise ValueError(f"unknown kind {self.kind}")


def csvn(label, path, key, **where) -> Num:
    return Num(label, "csv", path, key, tuple(where.items()))


def jsonn(label, path, key) -> Num:
    return Num(label, "json", path, key)


def tomln(label, path, key) -> Num:
    return Num(label, "toml", path, key)


def mdn(label, path, pattern) -> Num:
    return Num(label, "md", path, pattern)


REG = "docs/trader/registry.md"
FIG = "docs/trader/figures"
RES = "docs/trader/results"


@dataclass
class Step:
    step: str
    goal: str
    tried: str
    chosen: str
    selection_rule: str
    chosen_on: str
    numbers: list = field(default_factory=list)
    registry_id: str | None = None
    commit_patterns: tuple = ()
    after_the_test: str = "no"


STEPS = [
    Step(
        "E1",
        "Move the milestone-1 trader engine into ai-service and serve it.",
        "Moving trader-analysis/app unchanged (decision 68), import and resource paths only.",
        "POST /v1/trader/evaluate with the schema-v1 report and the engine block.",
        "Byte-identical snapshots and fixtures of milestone 1.",
        "none (no fitting)",
        [],
        None,
        (r"\(step E1\)",),
    ),
    Step(
        "E2",
        "Add the feature engine, the behaviour detectors and the Layer A rule score.",
        "Piecewise-linear anchors per feature, five axes with fixed weights, caps after the total.",
        "score_v1: axis weights and caps of decision 72; report schema v2.",
        "By definition (decision 72); nothing fitted.",
        "none (definitions)",
        [
            tomln("weight of the risk axis", "app/trader/config/score_v1.toml", "score.axes.risk"),
            tomln("martingale cap", "app/trader/config/score_v1.toml", "score.caps.martingale"),
            tomln("no-stop cap", "app/trader/config/score_v1.toml", "score.caps.no_stop_majority"),
            tomln(
                "minimum closed trades for a score",
                "app/trader/config/score_v1.toml",
                "minimum.no_score_below",
            ),
        ],
        None,
        (r"\(step E2, part",),
    ),
    Step(
        "E2b",
        "Extend the economic calendar of High events back to 2016.",
        "The six High events from the publishers' own pages only.",
        "Calendar v2026.12.22-1.",
        "Every dated row re-checked against its source page.",
        "none (data)",
        [
            mdn(
                "new calendar rows", "docs/trader/data_sources.md", r"\*\*Rows:\*\* (\d+) new rows"
            ),
            mdn("total calendar rows", "docs/trader/data_sources.md", r"Total ([\d,]+) rows"),
        ],
        None,
        (r"\(step E2b, part",),
    ),
    Step(
        "E2c",
        "Score configuration v2, the reporting standard and the data figures.",
        "Spread aggregates by month, sessions, descriptive features, new anchors.",
        "score_v2 with one reference spread for spread costs.",
        "Every change justified by definition, not by results.",
        "training price period",
        [
            tomln(
                "reference spread (USD)",
                "app/trader/config/score_v2.toml",
                "features.reference_spread",
            ),
            csvn(
                "median spread, 2023-09 (USD)",
                f"{FIG}/E2c/spread_by_month.csv",
                "median",
                month="2023-09",
            ),
            csvn(
                "median spread, 2023-11 (USD)",
                f"{FIG}/E2c/spread_by_month.csv",
                "median",
                month="2023-11",
            ),
        ],
        None,
        (r"\(step E2c\)",),
    ),
    Step(
        "E3a",
        "Generate the first synthetic dataset of eight archetypes.",
        "Generator v1, then v1.1 after a training-split definition check.",
        "Dataset e3a (kept as a record).",
        "Training-split sanity check only.",
        "training",
        [
            csvn(
                "shortcut check macro F1 (all inputs, target length)",
                f"{FIG}/E3a/shortcut_check.csv",
                "macro_f1",
                model="all (target)",
            )
        ],
        "E3a-dataset-v1",
        (r"\(step E3a, part", r"\(step E3a, parts"),
    ),
    Step(
        "E3a2",
        "Generator v1.2: costs, swap, per-archetype skill, sizing modes, regimes.",
        "A training skill pilot of 40 traders per archetype for the skill centres.",
        "Generator v1.2 and dataset e3a2.",
        "A rule written before the pilot (training).",
        "training",
        [
            csvn(
                "shortcut check macro F1 (all, pre-registered)",
                f"{FIG}/E3a2/shortcut_check.csv",
                "macro_f1",
                model="all (pre-registered)",
            ),
            mdn("run time after the performance fix", REG, r"restarted run took (\d+ h \d+ min)"),
        ],
        "E3a2-dataset-v1",
        (r"\(step E3a2,",),
    ),
    Step(
        "E3a3",
        "Generator v1.3: no negative skill (clip at 0); the final dataset.",
        "Truncation by redraw against clipping at 0.",
        "Clipping at 0; dataset e3a3-b39bbd64962b used by every later step.",
        "The guide's definition of a random novice, not a result.",
        "none (definition)",
        [
            csvn(
                "shortcut check macro F1 (all, pre-registered)",
                f"{FIG}/E3a3/shortcut_check.csv",
                "macro_f1",
                model="all (pre-registered)",
            ),
            mdn("share of gamblers at skill 0", REG, r"exactly 0 is gambler (\S+) and"),
        ],
        "E3a3-dataset-v1",
        (r"\(step E3a3,",),
    ),
    Step(
        "E3b",
        "Calibrate the behaviour detectors and freeze score configuration v3.",
        "A grid of thresholds per detector against the generator's ground truth.",
        "score_v3 thresholds.",
        "Highest F1 among candidates with FPR <= 5% (else the lowest FPR); ties stricter.",
        "training (validation evaluated once after)",
        [
            csvn(
                "no_stop F1, validation",
                f"{FIG}/E3b/confusion.csv",
                "f1",
                detector="no_stop",
                split="validation",
            ),
            csvn(
                "grid F1, validation",
                f"{FIG}/E3b/confusion.csv",
                "f1",
                detector="grid",
                split="validation",
            ),
            csvn(
                "overtrading FPR, validation",
                f"{FIG}/E3b/confusion.csv",
                "fpr",
                detector="overtrading",
                split="validation",
            ),
            csvn(
                "tilt F1, validation",
                f"{FIG}/E3b/confusion.csv",
                "f1",
                detector="tilt",
                split="validation",
            ),
        ],
        "E3b-detectors-v1",
        (r"\(step E3b,",),
    ),
    Step(
        "E3c",
        "Detector figures readable; detector validation status documented.",
        "Figures and documentation only.",
        "Validation status per detector in the model card.",
        "No value changed.",
        "none",
        [],
        None,
        (r"\(step E3c,",),
    ),
    Step(
        "E4a",
        "Train the trader-type classifier (eight archetypes).",
        "Logistic regression, random forest and LightGBM grids; isotonic calibration;"
        " isolation forest for out-of-distribution.",
        "LightGBM (31 leaves, 60 min child samples, feature fraction 0.7), isotonic calibration.",
        "LightGBM unless a baseline beats it by more than one standard error (CV log loss).",
        "5-fold CV on 80% of training; calibration on the 20% hold-out; validation once",
        [
            csvn(
                "CV log loss, LightGBM",
                f"{FIG}/E4a/model_comparison.csv",
                "cv_log_loss",
                model="lightgbm",
                table="",
                final="True",
            ),
            csvn(
                "CV log loss, random forest",
                f"{FIG}/E4a/model_comparison.csv",
                "cv_log_loss",
                model="random_forest",
                table="",
            ),
            csvn(
                "CV log loss, logistic regression",
                f"{FIG}/E4a/model_comparison.csv",
                "cv_log_loss",
                model="logistic",
                table="",
            ),
            csvn(
                "validation macro F1, calibrated",
                f"{FIG}/E4a/model_comparison.csv",
                "validation_macro_f1",
                model="lightgbm (calibrated)",
            ),
            csvn(
                "validation log loss, calibrated",
                f"{FIG}/E4a/model_comparison.csv",
                "validation_log_loss",
                model="lightgbm (calibrated)",
            ),
        ],
        "E4a-classifier-v1",
        (r"\(step E4a,",),
    ),
    Step(
        "E4b",
        "Probability floor, the Layer B outcome model, the final score and its band;"
        " numpy serving.",
        "L2 logistic regression over 8 values of C; LightGBM as a reported comparison.",
        "Logistic regression, C = 0.1; final = 0.5 Layer A + 0.5 x 100"
        " P(good); grades A-E; 500 resamples for the band.",
        "Lowest CV log loss among the logistic candidates.",
        "5-fold CV on the fitting part; validation once",
        [
            csvn(
                "CV log loss, chosen logistic",
                f"{FIG}/E4b/layer_b_comparison.csv",
                "cv_log_loss",
                model="logistic",
                chosen="True",
            ),
            csvn(
                "validation AUC, logistic",
                f"{FIG}/E4b/layer_b_comparison.csv",
                "auc",
                model="logistic",
                config="validation",
            ),
            csvn(
                "validation AUC, LightGBM (reported only)",
                f"{FIG}/E4b/layer_b_comparison.csv",
                "auc",
                model="lightgbm",
                config="validation",
            ),
            mdn(
                "classifier validation log loss after the floor", REG, r"log loss 0\.752 -> (\S+)\."
            ),
            csvn(
                "numpy serving, max difference of calibrated probabilities (validation)",
                f"{FIG}/E4b/equivalence.csv",
                "max_abs_diff",
                output="calibrated_probability",
                split="validation",
            ),
        ],
        "E4b-final-v1",
        (r"\(step E4b,",),
    ),
    Step(
        "E4c",
        "Two corrections: an offset for the October 2023 spread break and the band"
        " rule for short histories.",
        "One additive log-odds offset; pooled day resampling"
        " when weekdays are thin; no band under 3 trading days.",
        "Offset fitted by maximum likelihood; Layer B v1.1.",
        "No alternative method tried (fixed before fitting).",
        "validation traders after 2023-10-01 (in-sample)",
        [
            mdn("offset (log-odds)", REG, r"offset (\+[\d.]+) log-odds"),
            csvn(
                "median band width, 10-29 trades, E4c rule",
                f"{FIG}/E4c/band_width_before_after.csv",
                "width_p50",
                rule="E4c rule",
                length="10-29",
            ),
            csvn(
                "share of 10-29 histories with no band",
                f"{FIG}/E4c/band_width_before_after.csv",
                "null_band",
                rule="E4c rule",
                length="10-29",
            ),
        ],
        "E4c-corrections-v1",
        (r"\(step E4c,",),
    ),
    Step(
        "E4d",
        "Robustness of the frozen models on human-like synthetic traders.",
        "Six human behaviours at three severities on 480 base traders.",
        "Nothing (evaluation only).",
        "Four descriptive expectations, all met.",
        "none (evaluation only)",
        [
            csvn(
                "macro F1, clean",
                f"{FIG}/E4d/classifier_vs_severity.csv",
                "macro_f1",
                severity="clean",
            ),
            csvn(
                "macro F1, heavy",
                f"{FIG}/E4d/classifier_vs_severity.csv",
                "macro_f1",
                severity="heavy",
            ),
            csvn(
                "unclear rate, heavy",
                f"{FIG}/E4d/classifier_vs_severity.csv",
                "unclear_rate",
                severity="heavy",
            ),
            mdn("Layer B AUC at medium", REG, r"Layer B AUC at medium\s+(\d+\.\d+)"),
        ],
        "E4d-robustness-v1",
        (r"\(step E4d,",),
    ),
    Step(
        "E4e",
        "A style-change check (early against recent half of 60+ trades).",
        "One rule fixed as written, no alternatives.",
        "The rule as written (report field).",
        "Expectation: false-positive rate <= 10% on validation pure traders.",
        "none (evaluation only)",
        [
            csvn(
                "false-positive rate, validation pure",
                f"{FIG}/E4e/style_change_false_positives.csv",
                "rate",
                group="validation pure",
            ),
            csvn(
                "false-positive rate, validation blends",
                f"{FIG}/E4e/style_change_false_positives.csv",
                "rate",
                group="validation blend",
            ),
            mdn("recall on drift traders", REG, r"Recall on drift traders ([\d.]+%)"),
        ],
        "E4e-style-change-v1",
        (r"\(step E4e,",),
    ),
    Step(
        "E5",
        "Weak points (segment permutation tests with BH, detector weak points) and"
        " the hindsight what-if.",
        "Rules fixed in the pre-registration, no tuning.",
        "The E5 run-time rules.",
        "Descriptive expectations on planted behaviours.",
        "none (rules fixed before data)",
        [
            csvn(
                "eligible segments (validation)",
                f"{FIG}/E5/bh_funnel.csv",
                "segments",
                step="eligible segments",
            ),
            csvn(
                "kept after BH and the stability rule",
                f"{FIG}/E5/bh_funnel.csv",
                "segments",
                step="kept after the stability rule",
            ),
            csvn(
                "share dropped by BH",
                f"{FIG}/E5/bh_funnel.csv",
                "share",
                step="share dropped by BH (of significant before BH)",
            ),
        ],
        "E5-weak-points-v1",
        (r"\(step E5,",),
    ),
    Step(
        "E5b",
        "Audit the engine against the design guide and Amendment 4.",
        "Documentation only.",
        "design_alignment.md; no fix applied.",
        "The decisions apply where they differ from the guide.",
        "none",
        [],
        None,
        (r"\(step E5b,",),
    ),
    Step(
        "E5c",
        "Weak points v2 aligned with decision 78, Layer B contributions, the two decided what-ifs.",
        "Rules from decision 78, Component 3 and the guide.",
        "The E5c rules.",
        "Every change from the documents, none chosen from results.",
        "none (rules fixed before data)",
        [
            csvn(
                "fixed 1% risk: share with lower max drawdown",
                f"{FIG}/E5c/what_if_distribution.csv",
                "share_dd_lower",
                rule="fixed_1pct_risk",
            ),
            csvn(
                "no trade 30 min after a loss: share with lower max drawdown",
                f"{FIG}/E5c/what_if_distribution.csv",
                "share_dd_lower",
                rule="no_trade_30min_after_loss",
            ),
            mdn(
                "money weak points per validation trader",
                REG,
                r"Validation: ([\d.]+) money weak points per trader\. BH dropped 62%",
            ),
        ],
        "E5c-weak-points-v2",
        (r"\(step E5c,",),
    ),
    Step(
        "E5d",
        "Which Layer B feature groups become model-explanation weak points.",
        "The descriptive list of features.md and the 5-point rule; no other threshold tried.",
        "The E5d rule.",
        "Earlier definitions, not a target share.",
        "none (definitions)",
        [
            mdn(
                "traders with a model-explanation weak point",
                REG,
                r"model-explanation weak point: ([\d.]+%) \(E5c",
            ),
            mdn("traders with no weak point", REG, r"no weak point at all: ([\d.]+%)"),
        ],
        "E5d-model-explanations-v1",
        (r"\(step E5d,",),
    ),
    Step(
        "E8a",
        "Freeze the engine and open the test split once.",
        "The frozen artifacts on the test split, next to validation; the no-price check.",
        "Nothing (evaluation of the frozen engine).",
        "Pre-registered metrics, opened once.",
        "test split (opened once)",
        [
            jsonn(
                "macro F1 pure, validation",
                f"{RES}/E8a_aggregates.json",
                "validation.classifier.summary.macro_f1_pure",
            ),
            jsonn(
                "macro F1 pure, test",
                f"{RES}/E8a_aggregates.json",
                "test.classifier.summary.macro_f1_pure",
            ),
            jsonn(
                "Layer B AUC, validation",
                f"{RES}/E8a_aggregates.json",
                "validation.layer_b.metrics.auc",
            ),
            jsonn("Layer B AUC, test", f"{RES}/E8a_aggregates.json", "test.layer_b.metrics.auc"),
        ],
        "E8a-final-test-v1",
        (r"\(step E8a,",),
        "the test",
    ),
    Step(
        "E8a2",
        "Withhold the outcome and final scores when prices are missing.",
        "A coverage guard (10+ trades, coverage below 0.90).",
        "price_guard.py, engine trader-eval/0.6.3.",
        "Justified by the E8a no-price result.",
        "none (rule)",
        [
            csvn(
                "test mean P(good) without prices",
                f"{FIG}/E8/with_vs_without_prices.csv",
                "mean_p",
                split="test",
                source="no prices",
            ),
            csvn(
                "test observed share good",
                f"{FIG}/E8/with_vs_without_prices.csv",
                "base_rate",
                split="test",
                source="no prices",
            ),
            mdn(
                "synthetic histories withheld without prices",
                REG,
                r"removed, (all \d+) synthetic histories withheld",
            ),
        ],
        "E8a2-price-guard-v1",
        (r"\(step E8a2,", r"E8a2 check scripts"),
        "yes",
    ),
    Step(
        "E6",
        "The written explanation (narrative) in English and Arabic.",
        "A language model with a number check, one regeneration and a template fallback.",
        "narrative_v1 (structure, wording, check, prompt).",
        "Fixed before any language-model call.",
        "none (design)",
        [
            jsonn(
                "template pass rate, with prices, English",
                f"{RES}/E6_offline.json",
                "groups.with_prices_en.pass_rate",
            ),
            jsonn(
                "template pass rate, without prices, Arabic",
                f"{RES}/E6_offline.json",
                "groups.without_prices_ar.pass_rate",
            ),
            jsonn(
                "template histories per group",
                f"{RES}/E6_offline.json",
                "groups.with_prices_en.histories",
            ),
        ],
        "E6-narrative-v1",
        (r"\(step E6, part",),
        "yes",
    ),
    Step(
        "E6b",
        "The live language-model evaluation; time-limit amendment.",
        "gemini-3.6-flash at the frozen 10 s limit, then 20 s a call and 30 s a request.",
        "narrative_v1.1 time limits.",
        "Registered before the live run.",
        "none (amendment); live run on 50 validation traders",
        [
            jsonn(
                "first calls not rate-limited, English",
                f"{RES}/E6b_live.json",
                "groups.en.first_call_not_rate_limited",
            ),
            jsonn(
                "first calls not rate-limited, Arabic",
                f"{RES}/E6b_live.json",
                "groups.ar.first_call_not_rate_limited",
            ),
            jsonn(
                "rate-limit or quota errors, English",
                f"{RES}/E6b_live.json",
                "groups.en.rate_limit_or_quota_errors",
            ),
            jsonn(
                "rate-limit or quota errors, Arabic",
                f"{RES}/E6b_live.json",
                "groups.ar.rate_limit_or_quota_errors",
            ),
            jsonn(
                "median latency answered in time, English (s)",
                f"{RES}/E6b_live.json",
                "groups.en.latency_answered_s.median",
            ),
        ],
        "E6b-narrative-v1.1",
        (r"\(step E6b",),
        "yes",
    ),
    Step(
        "Q2",
        "Supervisor-requested calibration comparison, separate experimental engine, validation.",
        "Calibrations none, isotonic and sigmoid (Platt) of the frozen classifier, each with the"
        " 0.005 floor, fitted on the E4a hold-out.",
        "Served model unchanged: isotonic + 0.005 floor. Candidate for the fresh test (Q2b): none"
        " (raw probabilities + floor), experimental only.",
        "Pre-registered: a variant qualifies if its validation log loss is at least 0.005 below"
        " isotonic's; both within 0.002 of each other: none (fewer parameters).",
        "validation (calibrators fitted on the training hold-out)",
        [
            jsonn(
                "validation log loss, none",
                f"{RES}/Q2_calibration_comparison.json",
                "validation.none.log_loss",
            ),  # fmt: skip
            jsonn(
                "validation log loss, isotonic (served)",
                f"{RES}/Q2_calibration_comparison.json",
                "validation.isotonic.log_loss",
            ),  # fmt: skip
            jsonn(
                "validation log loss, sigmoid",
                f"{RES}/Q2_calibration_comparison.json",
                "validation.sigmoid.log_loss",
            ),  # fmt: skip
            jsonn(
                "validation Brier, none",
                f"{RES}/Q2_calibration_comparison.json",
                "validation.none.brier",
            ),  # fmt: skip
            jsonn(
                "validation Brier, isotonic (served)",
                f"{RES}/Q2_calibration_comparison.json",
                "validation.isotonic.brier",
            ),  # fmt: skip
            jsonn(
                "validation Brier, sigmoid",
                f"{RES}/Q2_calibration_comparison.json",
                "validation.sigmoid.brier",
            ),  # fmt: skip
            jsonn(
                "validation macro F1 pure, none",
                f"{RES}/Q2_calibration_comparison.json",
                "validation.none.macro_f1_pure",
            ),  # fmt: skip
            jsonn(
                "validation macro F1 pure, isotonic (served)",
                f"{RES}/Q2_calibration_comparison.json",
                "validation.isotonic.macro_f1_pure",
            ),  # fmt: skip
            jsonn(
                "validation macro F1 pure, sigmoid",
                f"{RES}/Q2_calibration_comparison.json",
                "validation.sigmoid.macro_f1_pure",
            ),  # fmt: skip
            jsonn("candidate", f"{RES}/Q2_calibration_comparison.json", "rule.candidate"),
        ],
        "Q2-calibration-comparison-v1",
        (r"preregister Q2 calibration", r"experiment Q2:"),
        "yes",
    ),
    Step(
        "Q2b",
        "Fresh test, new seed and period, served engine unchanged.",
        "The served engine (isotonic + 0.005 floor) and the Q2a candidate (none + floor), each"
        " evaluated once on 1,844 new synthetic traders (seed 20261224, 2025-07 to 2026-11).",
        "Nothing changes: the served engine stays isotonic + 0.005 floor; the result goes to"
        " the owner, who decides.",
        "Pre-registered: no decision rule; evaluation only.",
        "fresh test (new seed and period, opened once; the original test split not used)",
        [
            jsonn(
                "fresh macro F1 pure, served",
                f"{RES}/Q2b_fresh_test.json",
                "fresh.a_served.summary.macro_f1_pure",
            ),  # fmt: skip
            jsonn(
                "fresh macro F1 pure, candidate",
                f"{RES}/Q2b_fresh_test.json",
                "fresh.b_candidate.summary.macro_f1_pure",
            ),  # fmt: skip
            jsonn(
                "fresh log loss, served",
                f"{RES}/Q2b_fresh_test.json",
                "fresh.a_served.summary.log_loss",
            ),  # fmt: skip
            jsonn(
                "fresh log loss, candidate",
                f"{RES}/Q2b_fresh_test.json",
                "fresh.b_candidate.summary.log_loss",
            ),  # fmt: skip
            jsonn("fresh Brier, served", f"{RES}/Q2b_fresh_test.json", "fresh.a_served.brier"),
            jsonn(
                "fresh Brier, candidate", f"{RES}/Q2b_fresh_test.json", "fresh.b_candidate.brier"
            ),  # fmt: skip
            jsonn(
                "fresh top-label ECE, served",
                f"{RES}/Q2b_fresh_test.json",
                "fresh.a_served.ece_top",
            ),  # fmt: skip
            jsonn(
                "fresh top-label ECE, candidate",
                f"{RES}/Q2b_fresh_test.json",
                "fresh.b_candidate.ece_top",
            ),  # fmt: skip
            jsonn(
                "fresh Layer B AUC, served",
                f"{RES}/Q2b_fresh_test.json",
                "fresh.a_layer_b.metrics.auc",
            ),  # fmt: skip
            jsonn(
                "fresh share of point scores inside their band",
                f"{RES}/Q2b_fresh_test.json",
                "fresh.a_final_score.share_point_inside_band",
            ),  # fmt: skip
        ],
        "Q2b-fresh-test-v1",
        (r"preregister Q2b fresh test", r"experiment Q2b:"),
        "yes",
    ),
]


# --- building the table -------------------------------------------------------------------------


def registry_rows() -> dict[str, tuple[str, str]]:
    """Registry table: id -> (file, SHA-256)."""
    out = {}
    for line in (ROOT / REG).read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\| (\S[^|]*?) \| [\d-]+ \| `([^`]+)` \| `([0-9a-f]{64})` \|", line)
        if m:
            out[m.group(1)] = (m.group(2), m.group(3))
    return out


def commits(patterns: tuple) -> str:
    """Short hashes of the commits whose subject names the step, oldest first."""
    found: list[str] = []
    for pattern in patterns:
        try:
            out = subprocess.run(["git", "log", "--reverse", "--format=%h %s", "-E",
                                  f"--grep={pattern}"], cwd=ROOT, capture_output=True,
                                 text=True, check=True).stdout  # fmt: skip
        except (OSError, subprocess.CalledProcessError):
            return NOT_RECORDED
        for line in out.splitlines():
            sha, subject = line.split(" ", 1)
            if re.search(pattern, subject) and sha not in found:
                found.append(sha)
    return " ".join(found) if found else NOT_RECORDED


def key_numbers(step: Step) -> tuple[str, str]:
    if not step.numbers:
        return NOT_RECORDED, NOT_RECORDED
    values = [f"{n.label}: {n.read()}" for n in step.numbers]
    sources = sorted({n.path for n in step.numbers})
    return "; ".join(values), "; ".join(sources)


def build(with_commits: bool = True) -> list[dict]:
    reg = registry_rows()
    rows = []
    for s in STEPS:
        numbers, sources = key_numbers(s)
        prereg, sha = (s.registry_id, reg[s.registry_id][1]) if s.registry_id else ("none", "none")
        rows.append({"step": s.step, "goal": s.goal, "tried": s.tried, "chosen": s.chosen,
                     "selection_rule": s.selection_rule, "chosen_on": s.chosen_on,
                     "key_numbers": numbers, "sources": sources, "preregistration": prereg,
                     "preregistration_sha256": sha,
                     "commits": commits(s.commit_patterns) if with_commits else "",
                     "after_the_test": s.after_the_test})  # fmt: skip
    return rows


def csv_text(rows: list[dict]) -> str:
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return out.getvalue()


def md_text(rows: list[dict]) -> str:
    lines = ["# Experiments of the Trader Report Scoring Engine (step E9)", "",
             "Generated by `python -m tools.trader_synth.experiments` from committed files only;"
             " do not edit by hand. Every number is read from the source file named in the"
             " step's entry. \"not recorded\" means the step recorded no number (documentation"
             " or data steps). The same rows are in [experiments.csv](experiments.csv).", "",
             "| Step | Goal | Chosen | Chosen on | After the test | Pre-registration |",
             "| --- | --- | --- | --- | --- | --- |"]  # fmt: skip
    for r in rows:
        lines.append(f"| {r['step']} | {r['goal']} | {r['chosen']} | {r['chosen_on']} |"
                     f" {r['after_the_test']} | {r['preregistration']} |")  # fmt: skip
    for r in rows:
        sha = r["preregistration_sha256"]
        lines += ["", f"## {r['step']}", "",
                  f"- **Goal:** {r['goal']}",
                  f"- **Tried:** {r['tried']}",
                  f"- **Chosen:** {r['chosen']}",
                  f"- **Selection rule:** {r['selection_rule']}",
                  f"- **Chosen on:** {r['chosen_on']}",
                  f"- **Pre-registration:** {r['preregistration']}"
                  + (f" (`{sha}`)" if sha != "none" else ""),
                  f"- **Commits:** {r['commits']}",
                  f"- **After the test:** {r['after_the_test']}",
                  "- **Key numbers:**" + ("" if r["key_numbers"] != NOT_RECORDED
                                          else f" {NOT_RECORDED}")]  # fmt: skip
        if r["key_numbers"] != NOT_RECORDED:
            lines += [f"  - {x}" for x in r["key_numbers"].split("; ")]
            lines.append(f"- **Sources:** {r['sources']}")
    return "\n".join(lines) + "\n"


def write() -> list[dict]:
    rows = build()
    CSV_PATH.write_text(csv_text(rows), encoding="utf-8", newline="")
    MD_PATH.write_text(md_text(rows), encoding="utf-8")
    return rows


def main(argv=None) -> None:
    rows = write()
    print(f"{len(rows)} steps written to {CSV_PATH.relative_to(ROOT)} and"
          f" {MD_PATH.relative_to(ROOT)}")  # fmt: skip


if __name__ == "__main__":
    sys.exit(main())
