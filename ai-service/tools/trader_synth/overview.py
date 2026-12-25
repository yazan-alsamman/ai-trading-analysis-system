"""Step E9: tested helpers of the overview notebook (10_engine_overview.ipynb).

Every table is read from a committed file (figure CSVs, results JSONs, configs, the registry,
the experiments table) or from the frozen code's constants; nothing is typed in. Figures are
linked by relative path, never embedded. The live demo runs one synthetic validation trader
through the frozen report functions in template mode (no language-model call); it needs the
private dataset and is skipped without it. The integrity checks verify every freeze manifest in
order, the one-entry opening log and the loader's refusal of the test split.
"""

from __future__ import annotations

import csv
import io
import json
import re
import tomllib
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "trader"
FIGURES = DOCS / "figures"
RESULTS = DOCS / "results"
NOTEBOOKS = ROOT / "tools" / "trader_synth" / "notebooks"
FIGURE_LINK_PREFIX = "../../../docs/trader/figures/"  # from the notebooks folder


# --- reading committed files --------------------------------------------------------------------


def fig_csv(step: str, name: str) -> pd.DataFrame:
    return pd.read_csv(FIGURES / step / f"{name}.csv", keep_default_na=False, na_values=[""])


def result(name: str) -> dict:
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def toml(path: str) -> dict:
    return tomllib.loads((ROOT / path).read_text(encoding="utf-8"))


def figure(step: str, name: str) -> str:
    """A relative markdown image link to a committed figure (checked to exist)."""
    path = FIGURES / step / f"{name}.png"
    if not path.exists():
        raise FileNotFoundError(path.relative_to(ROOT))
    caption = (FIGURES / step / f"{name}.txt").read_text(encoding="utf-8").splitlines()[0]
    return f"![{step}/{name}]({FIGURE_LINK_PREFIX}{step}/{name}.png)\n\n*{caption}*"


def caption(step: str, name: str) -> str:
    return (FIGURES / step / f"{name}.txt").read_text(encoding="utf-8").splitlines()[0]


def registry_table() -> pd.DataFrame:
    rows = []
    for line in (DOCS / "registry.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\| (\S[^|]*?) \| ([\d-]+) \| `([^`]+)` \| `([0-9a-f]{64})` \|", line)
        if m:
            rows.append({"id": m.group(1), "date": m.group(2), "file": m.group(3),
                         "sha256": m.group(4)[:12] + "…"})  # fmt: skip
    return pd.DataFrame(rows)


# --- section tables -----------------------------------------------------------------------------


def report_fields() -> pd.DataFrame:
    from app.trader.engine.report_v3 import ENGINE_VERSION, SCHEMA_VERSION

    schema = json.loads((ROOT / "app/trader/analysis/schema/report_v3.schema.json").read_text(
        encoding="utf-8"))  # fmt: skip
    return pd.DataFrame({"report field (schema v" + SCHEMA_VERSION + ", " + ENGINE_VERSION + ")":
                         schema["required"]})  # fmt: skip


def upload_limits() -> pd.DataFrame:
    upload = toml("app/trader/config/rules_v1.toml")["upload"]
    return pd.DataFrame([{"setting": k, "value": v} for k, v in upload.items()])


def spread_break(months=("2023-07", "2023-08", "2023-09", "2023-10", "2023-11", "2023-12")):
    df = fig_csv("E2c", "spread_by_month")
    return df[df.month.isin(months)].reset_index(drop=True)


def calendar_rows() -> pd.DataFrame:
    text = (DOCS / "data_sources.md").read_text(encoding="utf-8")
    new = re.search(r"\*\*Rows:\*\*\s+(\d+)\s+new\s+rows", text).group(1)
    total = re.search(r"Total\s+([\d,]+)\s+rows", text).group(1)
    return pd.DataFrame([{"calendar rows added in E2b": new, "calendar rows in total": total}])


def archetypes() -> pd.DataFrame:
    df = fig_csv("E3a3", "skill_edge")
    return df[["archetype", "traders", "skill_centre", "skill_median", "skill_at_zero",
               "edge_target_low", "edge_target_high", "expectancy_median"]]  # fmt: skip


def shortcut_check() -> pd.DataFrame:
    df = fig_csv("E3a3", "shortcut_check")
    return df[df.true.isna()][["model", "macro_f1"]].reset_index(drop=True)


def generator_versions() -> pd.DataFrame:
    reg = registry_table()
    return reg[reg.id.str.contains("generator|dataset")].reset_index(drop=True)


def score_axes() -> pd.DataFrame:
    rows = []
    for v in ("score_v1", "score_v2", "score_v3"):
        s = toml(f"app/trader/config/{v}.toml")["score"]
        rows.append({"config": v, **s["axes"], **{f"cap_{k}": c for k, c in s["caps"].items()}})
    return pd.DataFrame(rows)


def layer_a_by_archetype() -> pd.DataFrame:
    return fig_csv("E3b", "layer_a_v3")[["archetype", "traders", "p25", "p50", "p75", "mean"]]


def detectors() -> pd.DataFrame:
    from app.trader.engine.report_v3 import VALIDATION_STATUS

    df = fig_csv("E3b", "confusion")
    out = df.pivot(index="detector", columns="split", values=["precision", "recall", "f1", "fpr"])
    out.columns = [f"{a}_{b}" for a, b in out.columns]
    out = out.reset_index()
    out["status"] = out.detector.map(lambda d: VALIDATION_STATUS[d][0])
    out["caveat"] = out.detector.map(lambda d: VALIDATION_STATUS[d][1] or "")
    return out


def classifier_models() -> pd.DataFrame:
    df = fig_csv("E4a", "model_comparison")
    return df[df.table.isna()][["model", "cv_log_loss", "cv_log_loss_se", "validation_log_loss",
                                "validation_macro_f1"]].reset_index(drop=True)  # fmt: skip


def classifier_floor() -> pd.DataFrame:
    return fig_csv("E4b", "classifier_floor")


def top_inputs(n: int = 10) -> pd.DataFrame:
    return fig_csv("E4a", "importance_shap")[["input", "gain_share"]].head(n)


def serving_equivalence() -> pd.DataFrame:
    return fig_csv("E4b", "equivalence")


def layer_b_models() -> pd.DataFrame:
    df = fig_csv("E4b", "layer_b_comparison")
    return df[(df.config == "validation") | (df.chosen == True)].reset_index(drop=True)  # noqa: E712


def layer_b_after_break() -> pd.DataFrame:
    df = fig_csv("E4c", "layer_b_calibration_after_break")
    return df[df.table == "metrics"].dropna(axis=1, how="all").reset_index(drop=True)


def layer_b_contributions(n: int = 8) -> pd.DataFrame:
    return fig_csv("E5c", "layer_b_contributions").head(n)


def grades() -> pd.DataFrame:
    from app.trader.final_score import BOOTSTRAP_SEED, GRADES, RESAMPLES, WEIGHT_A, WEIGHT_B

    rows = [{"grade": g, "from": low} for g, low in GRADES]
    meta = {"weight Layer A": WEIGHT_A, "weight Layer B": WEIGHT_B, "band resamples": RESAMPLES,
            "band seed": BOOTSTRAP_SEED}  # fmt: skip
    return pd.DataFrame(rows), pd.DataFrame([meta])


def final_by_archetype() -> pd.DataFrame:
    return fig_csv("E4b", "final_score_by_archetype")


def band_rule() -> pd.DataFrame:
    return fig_csv("E4c", "band_width_before_after")[["rule", "length", "traders", "width_p50",
                                                       "under_1_point", "null_band"]]  # fmt: skip


def robustness() -> pd.DataFrame:
    cols = ["severity", "traders", "macro_f1", "confident_accuracy", "unclear_rate"]
    return fig_csv("E4d", "classifier_vs_severity")[cols]


def style_change() -> pd.DataFrame:
    return fig_csv("E4e", "style_change_false_positives")


def bh_funnel() -> pd.DataFrame:
    return fig_csv("E5c", "segment_funnel_e5_vs_e5c")


def what_if() -> pd.DataFrame:
    cols = ["rule", "traders", "affected_median", "share_net_better", "share_dd_lower"]
    return fig_csv("E5c", "what_if_distribution")[cols]


def model_explanations() -> pd.DataFrame:
    return fig_csv("E5d", "model_share_by_archetype")


def test_vs_validation() -> pd.DataFrame:
    a = result("E8a_aggregates.json")
    rows = []
    for label, path in (("classifier macro F1 (pure)", "classifier.summary.macro_f1_pure"),
                        ("classifier log loss", "classifier.summary.log_loss"),
                        ("classifier ECE (top label)", "classifier.ece_top"),
                        ("unclear share", "classifier.confident.unclear_share"),
                        ("Layer B AUC", "layer_b.metrics.auc"),
                        ("Layer B Brier", "layer_b.metrics.brier"),
                        ("Layer B log loss", "layer_b.metrics.log_loss"),
                        ("Layer B mean P(good)", "layer_b.metrics.mean_p"),
                        ("observed share good", "layer_b.metrics.base_rate")):  # fmt: skip
        row = {"metric": label}
        for split in ("validation", "test"):
            v = a[split]
            for part in path.split("."):
                v = v[part]
            row[split] = v
        rows.append(row)
    return pd.DataFrame(rows)


def no_prices() -> pd.DataFrame:
    return fig_csv("E8", "with_vs_without_prices")


def guard_rule() -> pd.DataFrame:
    from app.trader import price_guard

    return pd.DataFrame([{"minimum trades": price_guard.MIN_TRADES,
                          "coverage threshold": price_guard.THRESHOLD,
                          "reason": price_guard.REASON}])  # fmt: skip


def narrative_template() -> pd.DataFrame:
    a = result("E6_offline.json")
    return pd.DataFrame([{"group": k, "histories": g["histories"], "passed": g["passed"],
                          "pass_rate": g["pass_rate"], "words_median": g["words"]["median"]}
                         for k, g in a["groups"].items()])  # fmt: skip


def narrative_limits() -> pd.DataFrame:
    llm = toml("app/trader/config/narrative_v1.toml")["llm"]
    return pd.DataFrame([{"setting": k, "value": v} for k, v in llm.items()
                         if k != "model_env"])  # fmt: skip


def narrative_live() -> pd.DataFrame:
    a = result("E6b_live.json")
    keys = ("narratives", "calls", "first_call_not_rate_limited", "first_attempt_passed",
            "passed_after_regeneration", "template_share", "rate_limit_or_quota_errors",
            "model_failures", "answered_after_the_limit")  # fmt: skip
    return pd.DataFrame([{"lang": k, **{c: g.get(c) for c in keys}}
                         for k, g in a["groups"].items()])  # fmt: skip


def narrative_answered() -> pd.DataFrame:
    """The calls the model answered, from the committed per-call rows of llm_latency."""
    df = fig_csv("E6", "llm_latency")
    calls = df[df.row == "call"]
    rows = []
    for lang, g in calls.groupby("lang", sort=False):
        in_time = g[g.in_time.astype(str) == "True"]
        rows.append({"lang": lang, "texts returned": len(g), "answered in time": len(in_time),
                     "after the limit": len(g) - len(in_time),
                     "latency median (s)": round(float(g.latency_s.median()), 2),
                     "latency max (s)": float(g.latency_s.max())})  # fmt: skip
    rej = fig_csv("E6", "llm_rejections")
    rejected = rej[(rej.what == "call outcome") & (rej.name == "rejected")].set_index("lang")
    out = pd.DataFrame(rows)
    out["rejected by the check"] = out.lang.map(rejected["count"])
    return out


def statuses() -> pd.DataFrame:
    from app.trader.engine.report_v3 import VALIDATION_STATUS

    return pd.DataFrame([{"detector": d, "status": s, "caveat": c or ""}
                         for d, (s, c) in VALIDATION_STATUS.items()])  # fmt: skip


def experiments() -> pd.DataFrame:
    from tools.trader_synth.experiments import CSV_PATH

    df = pd.read_csv(CSV_PATH, keep_default_na=False)
    return df[["step", "goal", "chosen_on", "preregistration", "after_the_test", "key_numbers"]]


# --- the live demo ------------------------------------------------------------------------------

DEMO_RULE = ("the first pure disciplined trader with 100+ trades of the validation split, in the"
             " order the dataset generated them (column 'index')")  # fmt: skip


def demo_trader(traders: pd.DataFrame, trades: pd.DataFrame) -> str:
    """The demo trader by the fixed rule (validation split only)."""
    if set(traders.split) != {"validation"}:
        raise ValueError("the demo trader comes from the validation split only")
    counts = trades.groupby("trader_id").size()
    ok = traders[(traders.kind == "pure") & (traders["first"] == "disciplined")
                 & (traders.trader_id.map(counts).fillna(0) >= 100)]  # fmt: skip
    return str(ok.sort_values("index").iloc[0].trader_id)


def summary(report: dict) -> dict:
    """What the demo prints: scores, band, grade, type, detectors, weak points, what-ifs. No
    price row, no trade, no timestamp."""
    s, t = report["scores"], report["trader_type"]
    final = s["final_score"]
    probs = sorted((t.get("probabilities") or {}).items(), key=lambda kv: -kv[1])[:3]
    return {
        "closed trades": s["rule_score"]["trades"],
        "Layer A (rule score)": s["rule_score"]["total"],
        "Layer B (outcome score)": s["outcome_score"].get("value"),
        "outcome status": s["outcome_score"]["status"],
        "final score": final.get("value"), "grade": final.get("grade"),
        "band": None if not final.get("band") else
        (final["band"].get("low"), final["band"].get("high")),
        "trader type (top 3)": [(k, round(v, 3)) for k, v in probs],
        "unclear": t.get("unclear"),
        "detectors fired": [n for n, d in report["detectors"].items() if d.get("flag") is True],
        "weak points": [w["title"] for w in report["weak_points"]["items"]],
        "what-if": [(w["rule"], w["status"]) for w in report["what_if"]],
    }  # fmt: skip


def run_demo(private: Path) -> dict:
    """The demo trader through the frozen report functions (the ones the route calls after
    parsing an MT5 file), with prices and with the price source removed; narrative in template
    mode, English and Arabic. Synthetic validation data only; no language-model call."""
    from app.trader.engine import evaluate
    from app.trader.narrative import narrative_section
    from tools.trader_synth import e6, e8
    from tools.trader_synth.generator import history_from_trades

    traders, trades = e8.split_tables(private, "validation")
    tid = demo_trader(traders, trades)
    e8.init_worker(str(private), "validation")
    c = e8.CTX
    (job,) = e8.jobs_for(traders[traders.trader_id == tid], trades[trades.trader_id == tid])
    _, balance, rows = job
    history = history_from_trades(rows, balance, c["prices"], c["gcfg"])
    out = {"rule": DEMO_RULE}
    for label, prices in (("with prices", c["prices"]), ("price source removed", None)):
        report = e6.report_of(evaluate(history, prices, c["calendar"], c["engine"]), history)
        narratives = {lang: narrative_section(report, lang, "template") for lang in ("en", "ar")}
        out[label] = {"summary": summary(report),
                      "narrative": {k: {"text": n["text"], "source": n["source"],
                                        "check": n["check"]["passed"],
                                        "fallback_reason": n["fallback_reason"]}
                                    for k, n in narratives.items()}}  # fmt: skip
    return out


# --- integrity ----------------------------------------------------------------------------------


def integrity(private: Path | None) -> pd.DataFrame:
    """Every freeze manifest in order, the opening log, the loader's refusal of the test split."""
    from tests.trader import test_freeze_e8 as F
    from tools.trader_synth import classifier as C

    checks = [("original freeze manifest (the final test ran on it)", F.test_the_manifest_hash),
              ("E8a2 manifest, after the test", F.test_the_e8a2_manifest_stays_recorded),
              ("E6 narrative manifest, after the test",
               F.test_the_narrative_manifest_stays_recorded),
              ("E6b time-limit manifest, after the test",
               F.test_the_time_limit_manifest_stays_recorded),
              ("E12 price-source manifest: every served file matches",
               F.test_every_served_file_matches_the_price_source_manifest),
              ("only after-the-test files differ from the original freeze",
               F.test_only_the_after_the_test_files_differ_from_the_original_freeze),
              ("hashes agree with the runtime constants",
               F.test_known_hashes_agree_with_the_runtime_constants)]  # fmt: skip
    rows = []
    for name, fn in checks:
        try:
            fn()
            rows.append({"check": name, "result": "pass"})
        except AssertionError:
            rows.append({"check": name, "result": "fail"})
    try:
        C.read_table(Path("."), "test", "traders")
        rows.append({"check": "the normal loader refuses the test split", "result": "fail"})
    except C.TestSplitRefused:
        rows.append({"check": "the normal loader refuses the test split", "result": "pass"})
    if private is None:
        rows.append({"check": "the E8 opening log has exactly one entry",
                     "result": "skipped (private folder not set)"})  # fmt: skip
    else:
        log = private / "results" / "E8a" / "openings.jsonl"
        n = len(log.read_text(encoding="utf-8").splitlines()) if log.exists() else 0
        rows.append({"check": "the E8 opening log has exactly one entry",
                     "result": "pass" if n == 1 else "fail"})  # fmt: skip
    return pd.DataFrame(rows)


def csv_rows(df: pd.DataFrame) -> list[dict]:
    """A DataFrame as CSV rows (for the tests)."""
    return list(csv.DictReader(io.StringIO(df.to_csv(index=False))))
