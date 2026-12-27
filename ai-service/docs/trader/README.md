# Trader analysis in ai-service (`app/trader/`)

Trader Report Scoring Engine, milestone 2 (AI scope document, Amendment 4, decisions 64-85,
Component 3). This folder holds the design notes, and later the pre-registrations and results.

**Start here:** the overview notebook
[`10_engine_overview.ipynb`](../../tools/trader_synth/notebooks/10_engine_overview.ipynb) walks
through the whole engine with tables and figures from committed files, and
[experiments.md](experiments.md) lists every step: what was tried, what was chosen and why.
[corrections.md](corrections.md) lists every correction made on the way, and
[DEPLOYMENT.md](DEPLOYMENT.md) says how the engine is served and what it needs.
Every experiment has a notebook; [`index.ipynb`](../../tools/trader_synth/notebooks/index.ipynb) tells the project in order and links each step's notebook.

For the thesis committee, [`thesis/00_overview.ipynb`](../../tools/trader_synth/notebooks/thesis/00_overview.ipynb) tells the same story as one readable notebook per experiment, explaining with numbers why each model or method was chosen.

[`committee/00_overview.ipynb`](../../tools/trader_synth/notebooks/committee/00_overview.ipynb) is the same set as executed training notebooks: each experiment's real training and evaluation code with its saved output, professional figures, and a proof that each model trained there equals the saved one.

[`comparisons/00_overview.ipynb`](../../tools/trader_synth/notebooks/comparisons/00_overview.ipynb) gives one notebook per model or method, chosen and compared alike, from data to a third test set evaluated once.

Commit hashes quoted in these docs refer to the development history, which is kept in the owner's local repository; the pull request carries the final result as one commit.

**Status (step E2, 22 December 2026):** the milestone-1 engine moved here unchanged (step E1)
and is served at `POST /v1/trader/evaluate`. Step E2 added the feature engine, the behaviour
detectors and the Layer A rule score (`engine/`, described in [features.md](features.md)). The
route returns report schema v2: the milestone-1 report plus `features`, `detectors`, `rule_score`
and `engine`. The final score, trader type, weak points and narrative are **not built yet**; the
response names them in `engine.not_yet_available` rather than showing placeholder numbers.

**Step E8a (24 December 2026):**
- **Freeze:** the engine is frozen ([freeze_E8.md](freeze_E8.md); a test fails if a served artifact changes).
- **Test split:** opened once with `tools/trader_synth/e8.py`. Results, next to validation: [final_test.md](final_test.md).
- **Real data:** the real trader and the revenge persona were checked; their results stay private.
- **Price export:** re-pinned ([data_sources.md](data_sources.md)).
- **After the test:** any later change to a frozen artifact is reported as "after the test".

**Step E8a2 (24 December 2026, after the test):** a guard for missing prices
(`app/trader/price_guard.py`, engine `trader-eval/0.6.3`). With 10+ trades and price coverage
below 0.90, or no price source, the outcome and final scores are withheld (reason
`prices_unavailable`). See [final_test.md](final_test.md), "After the test".

**Step E6 (24 December 2026, after the test):** the written explanation (narrative,
`app/trader/narrative/`, engine `trader-eval/0.7`; design in [narrative.md](narrative.md)).
- **What it is:** the report's `narrative` field, written in English or Arabic
  (`?lang=en|ar`). The structure is fixed: summary, strengths, three weaknesses, three actions.
- **How it is written:** a language model (the team's Gemini client setup) writes it from a
  payload of report numbers only. Every number is checked. A deterministic template is used when
  `GEMINI_API_KEY` is not set, in template-only mode (`?narrative=template`), on a timeout or
  error, or after two rejected answers.
- **What it changes:** nothing else in the report. `engine.not_yet_available` is now empty.
- **Privacy:** the narrative sends no account identifiers. The report carries a disclosure
  sentence for the app's consent screen.

**Step E6b (24 December 2026, after the test):** the time limits were amended (20 s a call,
30 s a request; registry `E6b-narrative-v1.1`). The live evaluation ran on `gemini-3.6-flash`,
but the key's free quota ran out after 13 calls. See [narrative.md](narrative.md),
"Live evaluation".

## Design documents

The design documents are kept outside git, in `../design-docs/` (a sibling of the repository folder):

- the design guide `Trader_Report_Scoring_Engine.pdf` (version 1.0);
- the AI scope document (Amendment 4: decisions 64-85 and Component 3);
- the Phase 1 data-architecture document (Amendment 4).

**Where the guide and the decisions differ, the decisions apply.** Where the decisions say
nothing, the guide applies. The latest comparison of the engine with these documents is in
[design_alignment.md](design_alignment.md).

## What moved

The milestone-1 code moved from `trader-analysis/` (the MT5 History Report parser for `mt5_en`
and `mt5_ar`, per-file time-offset estimation, the pluggable candle source, equity
reconstruction, rules M01-M16, context rules C01-C05, hindsight notes A01-A02, the behavioural
profile, evidence sufficiency, upload-safety limits and the report JSON). It moved as it was
(decision 68). The only edits were:

- import paths: `app.*` became `app.trader.*`, `tests.*` became `tests.trader.*`, and `tools.*`
  became `tools.trader_synth.*`;
- resource paths: `rules_v1.toml` and the calendar folder now sit inside the package
  (`ledger/config.py` and `news/calendar.py` use `parents[1]`; before it was `parents[2]`), and
  the tools' and tests' root paths changed the same way;
- layout: `ruff format` wrapped four import lines that the longer module paths pushed past 100
  characters.

The golden snapshots and every fixture are byte-identical to the originals. The moved tests give
the same counts here as the same tests in `trader-analysis/`.

| From (`trader-analysis/`) | To (`ai-service/`) |
|---|---|
| `app/**` | `app/trader/**` |
| `config/rules_v1.toml` | `app/trader/config/rules_v1.toml` |
| `data/calendar/*.csv`, `*.manifest.json`, `.gitattributes` | `app/trader/data/calendar/` |
| `tests/` (milestone-1 tests, `conftest.py`, `synthetic.py`) | `tests/trader/` |
| `tests/fixtures/mt5_reports/`, `tests/snapshots/` | `tests/trader/fixtures/mt5_reports/`, `tests/trader/snapshots/` |
| `tools/try_report.py`, `tools/snapshots.py`, `tools/portal_export/` | `tools/trader_synth/` |
| (new) | `app/trader/api.py` (the route), `tests/trader/test_api.py`, this README |

Not moved: the stopped entry-quality model (`ml/`, its config files and its tests). It was
removed on 2026-12-24 by the owner's decision (decision 64 had stopped it); see the one-line note
"`ml/` - removed" in `trader-analysis/README.md`.

## Package map (`app/trader/`)

| Folder | Role |
|---|---|
| `report/` | Reads the MT5 file (HTML or XLSX), the language profiles, linking, and the upload-safety limits (`reader.py`). |
| `market/` | The candle-source interface, the FxPro M1 export reader (development only), the clock, the time offset, quotes, the gold schedule and the spread aggregates (`spread_stats.py`). |
| `ledger/` | Balance, cash flows, contract size, risk and equity, with evidence levels; `config.py` loads `config/rules_v1.toml`. |
| `rules/` | M01-M16 and severity. |
| `context/` | C01-C05 at entry, and A01-A02 after the trade. |
| `profile/` | The behavioural labels and evidence sufficiency. |
| `news/` | The versioned US economic calendar in `data/calendar/`, and its check against prices (`validation.py`, ratios only). |
| `analysis/` | `analyse()` turns report bytes into the report JSON (schema v1, `analysis/schema/`). |
| `engine/` | Step E2: the normalised input (`history.py`, `convert.py`), the price facts, features, detectors, the Layer A score and the schema-v2 report (`report.py`). See [features.md](features.md); the detectors' validation status is in [model_card_detectors.md](model_card_detectors.md). |
| `weak_points.py` | Steps E5, E5c and E5d (decision 78): the report's `weak_points` (money weak points from segments by mean R and detectors, the -1% rule, behavioural tier first, Layer B model explanations of behavioural features worth at least 5 outcome-score points, Layer A weak points), `scores.outcome_score.contributions` and the top-level `what_if` list (fixed 1% risk, no trade 30 minutes after a loss); they never change the score, type, band, grade or style change ([weak_points.md](weak_points.md)). |
| `api.py` | `POST /v1/trader/evaluate`. |
| `tools/trader_synth/` (outside `app/`) | Developer tools: golden snapshots, the figure helper (`reporting.py`), the notebooks behind every figure, and the synthetic trader generator (`generator.py`, `build_dataset.py`, `quota.py`, configuration and pre-registration in `config/`; steps E3a, E3a2 and E3a3, detector calibration `calibrate_detectors.py` in step E3b, the trader-type classifier `classifier.py` in step E4a ([model_card_classifier.md](model_card_classifier.md); run time `app/trader/classifier.py`, model files in `app/trader/models/`), the pure-numpy export `export_runtime.py`, Layer B and the final score `layer_b.py` in step E4b, its intercept offset and the short-history band rule `e4c.py` in step E4c ([model_card_layer_b.md](model_card_layer_b.md); run time `app/trader/inference.py`, `app/trader/final_score.py`, `app/trader/engine/bootstrap.py`, report schema v3 `app/trader/engine/report_v3.py`), the human layer `human.py` and the robustness test `robustness.py` in step E4d ([robustness.md](robustness.md)), the style-change check `e4e.py` in step E4e (run time `app/trader/style_change.py`), weak points and what-if `e5.py` in step E5 (its rules frozen in `weak_points_e5.py`) `e5c.py` in step E5c and `e5d.py` in step E5d ([weak_points.md](weak_points.md); run time `app/trader/weak_points.py`), [generator.md](generator.md), [registry.md](registry.md)). The dataset holds FxPro prices and lives only in the private folder; its manifest is in `docs/trader/datasets/`. The rules for figures are in [reporting.md](reporting.md); the index of figures is [figures/README.md](figures/README.md). |
| `config/`, `data/calendar/` | Every threshold (`rules_v1.toml`); engine settings, anchors, weights and caps (`score_v3.toml` since step E3b, hashed in the report; `score_v1.toml` and `score_v2.toml` kept as records); the pinned price export (`price_export.toml`); the calendar files with their checksum manifests. |

## The route

`POST /v1/trader/evaluate` takes `multipart/form-data` with one field, `file` (an MT5 History
Report as `.html` or `.xlsx`). The path follows ai-service's flat `/v1/...` style. The route is
registered in `app/main.py` with `app.include_router`.

- Stateless and synchronous. The body is read into memory with a size cap of `max_file_bytes`
  plus 64 KiB, and the multipart form is split in `api.py`. Starlette's form parser is not used
  because it spools any file over 1 MB to a temporary file on disk. No new dependency was needed.
- The engine's upload-safety limits and its 60-second time budget (`[upload]` in
  `rules_v1.toml`) apply unchanged.
- A successful response is `200`, `Content-Encoding: gzip`, `Cache-Control: no-store`. The body
  is a schema-v2 report (`analysis/schema/report_v2.schema.json`). It holds the v1 report
  unchanged in content, apart from the header's schema version and version entries, plus:
  - `features`: every feature with its axis, unit, value, or null with a reason;
  - `detectors`: flag, strength, episodes and trade ids for each detector;
  - `rule_score`: Layer A, labelled as the rule-based part, not the final score, with axis
    sub-scores, caps and points lost per feature;
  - `"engine": {"version": "trader-eval/0.2", "not_yet_available": ["final_score", "trader_type", "weak_points", "narrative"]}`.

  `report_v1.schema.json` is unchanged.
- Query parameters (step E6): `lang` (`en`, the default, or `ar`) for the narrative's language,
  and `narrative` (`auto`, the default, or `template` for template-only mode). Any other value or
  parameter is refused with `invalid_request`.
- A refusal returns `{"detail": {"reason": ..., "message": ...}}`. Messages never quote the file.

| Reason | Status | When |
|---|---|---|
| `limit_exceeded` | 413 | Size, XLSX parts or compression ratio, rows, columns, or XML declarations |
| `unsupported_file` | 422 | Not a readable MT5 History Report in a supported profile |
| `time_budget_exceeded` | 503 | The analysis ran past its time budget |
| `invalid_request` | 400 | Not multipart, or not exactly one `file` field |
| `internal_error` | 500 | Anything else. Only the exception's type is logged. |

Candles: the production source (the team's REST endpoint) is not part of milestone 1. Without
candles, the parts that need them say "unavailable". In development, `TRADER_ANALYSIS_PRIVATE_DIR`
makes the route use the FxPro M1 export named and hashed in `config/price_export.toml`
(checked at load; see [data_sources.md](data_sources.md)).

**Deployment note (step E8a2).** The pinned price file must be available to the service. Without
it, or when it does not cover a history (price coverage below 0.90 with 10+ trades):
- the outcome score, the final score with its band and grade, and the model explanations are
  withheld, with reason `prices_unavailable`;
- the rule score, trader type, detectors, money weak points and what-if are still shown.

Open items for the team: logged-in access, rate limit and daily quota (with the mobile screen,
after 1 January); the REST candle source; the image build (see below).

## Running the tests (PowerShell, from `ai-service`)

```powershell
.\.venv\Scripts\python -m pytest tests\trader
```

With the private data (real trader, FxPro candles, golden snapshots):

```powershell
$env:TRADER_ANALYSIS_PRIVATE_DIR = 'C:\path\to\<private-dir>'
$env:TRADER_REAL_TRADER_FILE = '<real-trader-file>.xlsx'      # file names only, inside that folder;
$env:TRADER_DEMO_PERSONA_FILE = '<demo-persona-file>.html.html' # never written in the repository
```

```powershell
.\.venv\Scripts\python -m pytest tests\trader
```

The private-string scan (`tools/trader_synth/private_scan.py`) reads its hashes from
`private_scan_hashes.json` in that folder, never from git: a hash of a short value such as an
account number can be reversed by trying every value. The file is JSON,
`{"hashes": {"<kind>": "<sha256>"}}`, with the SHA-256 (hex) of each value in lower case, UTF-8.
It holds five kinds: the demo account number, the Windows user name, the private folder's name,
the real trader's file name without its extension, and that name's last two words joined by `_`.
To recreate it, hash each value with `private_scan.sha256(value)`. Without the folder or the file
the hash checks are skipped with a reason; the path, key and demo-persona checks still run.

Lint, as CI does:

```powershell
.\.venv\Scripts\ruff check . ; .\.venv\Scripts\ruff format --check .
```

Tools:

```powershell
.\.venv\Scripts\python -m tools.trader_synth.try_report tests\trader\fixtures\mt5_reports\scenario_fxpro_demo.html
```

```powershell
.\.venv\Scripts\python -m tools.trader_synth.snapshots
```

The second one regenerates the golden snapshots on purpose and needs the private data. The pytest
markers `real_trader` and `candles` are registered in `tests/trader/conftest.py`, because
ai-service's pytest settings are not changed.

## Boundaries (decision 68)

- No existing ai-service file changes, except the two lines in `app/main.py` that register the
  router (step E1; step E2 changed no team file). No dependency was added: the engine uses only the standard library, plus `tzdata`,
  which pandas already installs.
- `app/trader/` imports no other ai-service module. The google-genai client setup will be the one
  exception, when the explanation layer is built. It never touches the team's database. Both
  rules are checked by `tests/trader/test_api.py`.
- Nothing about a trader is stored or logged. A test with a Python audit hook checks that no file
  is written during a request.
- Prices: FxPro gold M1 only, through the pluggable candle source. ai-service's own XAUUSD store
  is not used.
- Image build: the Dockerfile copies `app/` and runs from the source tree, so `config/` and
  `data/calendar/` are inside the image. `pyproject.toml`'s package-data does not list them, so a
  wheel-only install would miss them. That would need a team change to `pyproject.toml`, which was
  not made.
