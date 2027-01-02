# Design-document alignment audit (step E5b)

**Date:** 24 December 2026. **Tree:** `b2c741a` (end of step E5). This is a read-only audit: no
code, config, model, data or test was changed.

**Documents read.** They live outside git, in `../design-docs/` (a sibling of the repository folder). Text
was extracted with `pypdf` installed in a scratch folder only.

| File | Version | Pages |
| --- | --- | --- |
| `Trader_Report_Scoring_Engine.pdf` | Design and build guide, version 1.0, 20 December 2026 | 19 |
| `XAUUSD trader analysis — AI scope rule engine and entry-quality model.pdf` | AI scope document, Amendment 4 (21 December 2026): decisions 64–85, "How conflicts and ambiguities are resolved", Component 3, assumptions B33–B35 | 85 |
| `XAUUSD trader analysis system — Phase 1 Data requirements & architecture.pdf` | Phase 1 data architecture, Amendment 4 (decisions touching storage, labels and training data) | 97 |

**Supersedes.** `weak_points.md` says the guide and Amendment 4 were not available in E5; they
were, outside the repository. This audit compares E5 with them. That file is left unchanged here,
because step E5b may write only this file and the README.

**Rule:** where the guide and the decisions differ, the decisions apply (Amendment 4, p. 12;
Component 3, p. 58). Where the decisions say nothing, the guide applies.

Statuses used below:

- **matches**
- **differs**
- **missing** (in our work)
- **beyond** (ours goes beyond the documents)
- **not yet implemented**
- **not applicable**

## PART A — Weak points

### A1. What the documents say

- **Guide §1, "The idea in one page" (p. 2).**
  - One of the four outputs is "top weaknesses, each with evidence".
  - The example is an after-loss segment in money: you lose more on trades opened within 15
    minutes of a loss.
- **Guide §3, "System architecture" (p. 5).**
  - Step 5 is "Weak points: segment tests + model explanations (SHAP)".
- **Guide §9, "Finding the strategy's weak points" (p. 12).** There are two sources, merged into
  one ranked list of at most five findings.
  - **§9.1 "Segment analysis (rule-based)":**
    - split trades by symbol, session (Asia, London, New York, overlap), weekday, direction,
      hold-time bucket, trend-aligned vs counter-trend, after-loss vs normal, with vs without stop,
      and news vs no news;
    - each segment needs **at least 15 trades**;
    - compare its **mean R** with the rest using a **bootstrap test**;
    - keep segments that are significant at **p ≤ 0.05 after Benjamini–Hochberg** across segments
      *and* whose money impact is "large" (no number given);
    - the example output gives the trade count, R per trade and the segment's money total, then
      says what the month would have been "without them".
  - **§9.2 "Model explanations":**
    - SHAP values on the score model show which features pulled the score down most;
    - they are phrased as advice in points.
  - **§9.3 "What-if simulation":**
    - replay the trader's own trades with one rule changed: fixed 1% risk, a stop at 1.5 ATR, no
      trades within 30 minutes after a loss, or no trading in the weakest segment;
    - show the equity curve before and after.
- **Guide §11.1, "API response JSON" (p. 14).**
  - `weaknesses: [{id, impact_usd, evidence, advice_key}]`.
  - A top-level `what_if: [{rule, pnl_before, pnl_after, max_dd_after}]`.
- **Guide §13.1–13.2 (p. 16).** `weaknesses.py` holds segment tests, SHAP and what-if replays
  (phase 6).
- **Decision 78, "Weak points" (scope, p. 14):**
  - segments: session, after-loss, with/without stop, news, trend-aligned, hold-time bucket,
    direction and weekday;
  - at least 15 trades per segment;
  - a bootstrap test with Benjamini–Hochberg correction;
  - ranked by money impact, at most five;
  - **behavioural segments preferred over calendar ones**;
  - SHAP on the score model;
  - **what-if replays for two rules in version 1: fixed 1% risk, and no new trade within 30
    minutes after a loss.**
- **Amendment 4, "Calibration and SHAP" (p. 17).** SHAP is computed on **Layer B** (exact
  contributions of a linear model), and **Layer A is shown as points lost per feature**.
- **Component 3, "Weak points" (p. 62).** Repeats decision 78 and the SHAP bullet. The delivery
  order says "(4) weak points and the two what-if replays".
- **Decision 85 and Component 3 "Future work" (p. 63).** The remaining what-ifs (stop at 1.5 ATR,
  no trading in the weakest segment) are future work.
- **Summary mode (p. 16):** no weak points.
- **Minimum history (decision 69):** 10 closed trades.
- **Not stated anywhere:**
  - a BH level in the decisions (the guide's 0.05 applies);
  - a time window for the after-loss segment (the guide's example uses 15 minutes;
    `pnl_after_loss` and the what-if use 30);
  - a threshold for "large" impact;
  - a stability rule;
  - detector weak points;
  - a "hindsight" label for what-ifs (the milestone-1 "hindsight notes" A01–A02 are something
    else).

### A2. Comparison with our E5 work

Our E5 work is `weak_points.md`, `preregistration_E5.toml` and `app/trader/weak_points.py`.

**Update, step E5c (2026-12-24).** The last column gives the state after step E5c
(`preregistration_E5c.toml`, E5c-weak-points-v2), which applied this audit's fixes. The E5 rules
stay frozen in `tools/trader_synth/weak_points_e5.py` for the record. The "Ours (E5)" and "Status"
columns are the audit as written.

| # | Item | Documents | Ours (E5) | Status | After E5c |
| --- | --- | --- | --- | --- | --- |
| 1 | Sources of findings | Segment tests + SHAP model explanations, merged, at most 5 | Segments + flagged detectors in the money list; Layer A listed separately; no SHAP | differs | Segments + detectors (money) and Layer B contributions (model explanations), merged, at most 5 — **matches** (detectors a documented addition) |
| 2 | Segment list | session, after-loss, with/without stop, news, trend-aligned, hold-time, direction, weekday (symbol: gold only) | All except **trend-aligned**; plus hour blocks, volume, day after a big loss, weekend hold | missing (trend) + beyond (4 extra) | Trend aligned / counter added (H1 EMA(50) slope); hour blocks removed; volume, day after a large loss, weekend hold kept as documented additions — **matches + additions** |
| 3 | After-loss window | Not set for segments (guide example 15 min) | 15 min | matches (guide example) | 15 min — matches (guide example) |
| 4 | With / without stop | with vs without | `no_initial_stop` (stop at entry) vs the rest; unknown order excluded | matches | `with_initial_stop` and `no_initial_stop` both tested — matches |
| 5 | Minimum per segment | ≥ 15 trades | ≥ 10 trades and ≥ 5% of trades; rest ≥ 10 | differs | ≥ 15 trades with R; rest ≥ 10; share rule dropped — **matches** (rest minimum an addition) |
| 6 | Minimum history | 10 trades (decision 69) | Segments from 30 trades; detectors and Layer A from 10 | beyond | Unchanged: segments from 30 trades (documented addition) |
| 7 | Unit of the test | mean **R** | mean net P&L in account currency | differs | Mean R (engine R; proxy risk without a stop; no-R trades excluded and counted) — **matches** |
| 8 | Test | bootstrap test | two-sided permutation test, 2,000 permutations, seeded | differs | Two-sided bootstrap, 2,000 resamples, segment and rest resampled independently, seeded — **matches** |
| 9 | Correction level | BH, p ≤ 0.05 (guide; decisions give no level) | BH, q = 0.10 | differs | BH at q = 0.05 — **matches** (guide) |
| 10 | "Large" money impact | Required, no threshold given | No size threshold; must be below the rest; stability rule in both halves | missing (undefined) + beyond (stability) | Own net total ≤ −1% of the starting balance (guide's "large" made explicit); stability kept as an addition — **matches + addition** |
| 11 | Only worse-than-rest | Implied ("weaknesses") | Enforced | matches | Enforced — matches |
| 12 | Impact definition | Segment's money total; "without them the month would have been …" | (segment mean − rest mean) × n, plus segment total and the skip what-if | differs (partly) | Own net total; final balance without them; E5 relative difference also reported — **matches** |
| 13 | Ranking and limit | By money impact, at most 5 | By impact, at most 5, `not_shown` count | matches | At most 5 including model explanations; `not_shown` — matches |
| 14 | Behavioural over calendar | Preferred | Not applied (impact only) | missing | Behavioural tier, then calendar (session, weekday), then model — **matches** |
| 15 | Layer A points lost | Shown per feature | Full list in `scores.rule_score.points_lost`; plus top 3 (≥ 5 points) with a skip mapping in `weak_points.rule_score` | matches + beyond | Unchanged — matches + addition |
| 16 | SHAP on Layer B | Exact linear contributions | Not computed | missing | Exact linear contributions per feature group in `scores.outcome_score.contributions`; groups ≤ −0.25 log-odds fill free slots — **matches** |
| 17 | What-if rules (v1) | fixed 1% risk; no new trade within 30 min after a loss | "skip this weak point's trades" and the volume size cap at the median | differs (both decided replays missing) | Top-level `what_if`: fixed_1pct_risk and no_trade_30min_after_loss — **matches**; skip and size cap kept as additions |
| 18 | What-if output | Top-level `what_if` list with rule, P&L before/after, max DD after; equity curve shown | Nested per weak point; final balance and max DD before/after; no curve in the report | differs | Top-level list with rule, P&L and max DD before/after, trades affected, note; equity curves in figures only — **matches** (curve not in the report body) |
| 19 | Hindsight label | Not in the documents | `hindsight_estimate: true` and a note | beyond | Kept on the per-weak-point what-if (addition) |
| 20 | Detector weak points, merges, tilt rule | Detectors point at trades as evidence (§5); not a weak-point source | Detector weak points, merges at overlap 0.5, tilt never alone | beyond | Kept; detector weak points follow the −1% rule, behavioural tier (addition) |
| 21 | Field names and advice | `weaknesses[{id, impact_usd, evidence, advice_key}]` | `weak_points.money[{id, kind, title, evidence, validation_status, what_if}]`; no `advice_key` | differs | `advice_key` on every item and what-if (fixed list in the pre-registration); field names stay schema v3 — **partly** (names differ from §11) |
| 22 | Summary mode | No weak points | Summary mode not built (PART B, decision 69) | not applicable | Not applicable |
| 23 | Symbol segment | In the guide's list | Gold only (decision 66) | not applicable | Not applicable |

#### Differences and fix options (none applied)

Every option below changes weak points only, never the score, type, band or grade. Each needs a
new pre-registration (E5c) and a re-run of the E5 evaluation (about 7 minutes).

**#1 and #16 — no SHAP on Layer B (missing).**
- **Effect:** the report cannot say which features hold the outcome score down. Decision 78 and
  the SHAP bullet require it.
- **Options:**
  - (a) Add exact linear contributions for Layer B: coefficient × standardised value, turned into
    Score_B points. List them in `scores.outcome_score` and as a "model explanation" source in
    `weak_points`. Pure numpy from the served runtime JSON; about 1 day with tests.
  - (b) As (a), but show only the top 3 negative contributions in `weak_points`, at about the
    same cost.
  - (c) Record it as not done; no code. This leaves decision 78 unmet.

**#2 — trend-aligned segment missing.**
- **Effect:** a decided segment is never tested.
- **Options:**
  - (a) Add `trend:aligned` / `trend:counter` from the per-trade H1 EMA(50) slope that
    `trend_alignment` already uses (prices needed; absent without prices). About half a day.
  - (b) As (a), and also drop the four extra segments to match the decided list exactly, at the
    same cost.
  - (c) Record the gap; no code.

**#5 — minimum 10 instead of 15 trades per segment.**
- **Effect:** segments of 10–14 trades are tested, which adds noisy tests and makes the BH
  correction stricter for every other segment.
- **Options:**
  - (a) Set the minimum to 15 (keep the rest ≥ 10, drop the 5% share). A constant and its tests;
    a few hours.
  - (b) 15 and keep the 5% share, at the same cost.
  - (c) Keep 10 as a documented deviation.

**#7 — money instead of R.**
- **Effect:** money weights large-lot trades more. R compares trades at their own risk but needs
  a stop; no-stop trades use the proxy risk.
- **Options:**
  - (a) Test mean R (the engine's R, with the proxy risk the features use) and keep impact in
    money. About half a day.
  - (b) Test both and report R as primary, for about the same cost plus a schema field.
  - (c) Keep money as a documented deviation (the decisions name no unit).

**#8 — permutation instead of bootstrap.**
- **Effect:** small. Both test equal means. The permutation test assumes exchangeable trades; a
  bootstrap of the mean difference does not.
- **Options:**
  - (a) Replace with a seeded bootstrap of the mean difference (2,000 resamples, two-sided).
    A few hours.
  - (b) Keep the permutation test and document it as the chosen equivalent.
  - (c) Compute both and use the bootstrap; this doubles the time (about +0.5 s on 878 trades).

**#9 — q = 0.10 instead of 0.05.**
- **Effect:** more lenient: more segments survive (527 of 1,702 in validation at 0.10).
- **Options:**
  - (a) Set q = 0.05; a one-constant change plus a re-run.
  - (b) Keep 0.10 as a documented deviation.

**#10 — "large" impact undefined.**
- **Effect:** small but significant segments can be listed.
- **Options:**
  - (a) Register a minimum, e.g. |impact| ≥ 1% of the starting balance. A few hours.
  - (b) Rely on ranking and the limit of 5, documented.

**#12 — impact definition.**
- **Effect:** a segment can be below the rest while making money in total. Ours ranks it by the
  relative difference; the guide speaks of the segment's own money and the month "without them".
- **Options:**
  - (a) Rank by the segment's own net total (negative only). A few hours.
  - (b) Keep the relative impact, and show the segment total and the "without them" balance
    first (both already computed).
  - (c) Document.

**#14 — behavioural segments are not preferred.**
- **Effect:** weekday, session and hour segments can outrank behavioural ones in the top 5.
- **Options:**
  - (a) Two tiers with a written classification: behavioural (after-loss, stop, news, trend,
    hold time, direction, volume, day after a big loss, detectors) before calendar (session, hour
    block, weekday); impact order within each tier. A few hours.
  - (b) At most 2 calendar findings among the 5, at the same cost.
  - (c) Use calendar status only as a tie-break.

**#17 and #18 — the two decided what-if replays are missing.**
- **Effect:** the report carries neither fixed 1% risk nor "no new trade within 30 minutes after a
  loss", which decision 78 and delivery step 4 require.
- **Options:**
  - (a) Add both as a top-level `what_if` list in the guide §11 form (rule, P&L before / after,
    max drawdown before / after):
    - 1% risk scales each stopped trade's net P&L by 0.01 × E_i / risk_i, recomputed in order
      (no-stop trades use the proxy risk, stated);
    - the 30-minute rule drops trades opened within 30 minutes of a losing close, defined on the
      original sequence.
    - Keep our two as extra, labelled. About 1–2 days.
  - (b) As (a), but replace ours, at about the same cost.
  - (c) As (a), plus the equity curve for the app (a larger payload; the mobile screen is out of
    scope anyway).

**#21 — field names and `advice_key`.**
- **Effect:** the narrative (E6) and the app have no stable key for advice text.
- **Options:**
  - (a) Add `advice_key` per segment type and detector group now. A few hours.
  - (b) Rename to `weaknesses` and `impact_usd` when the schema moves to `trader-eval/1.0`; a
    schema change and tests, about half a day.
  - (c) Leave it until E6.

The "beyond" items (#6, #10 stability, #15 skip mapping, #19, #20) do not contradict the
decisions. They can stay as documented additions, or be removed if the committee wants the
decided list only.

## PART B — Every other decision and section

| Item | Where | Status | Reason (when not "matches") |
| --- | --- | --- | --- |
| 64 Entry-quality model stopped | stopped; removed 2026-12-24 | matches | — |
| 65 Milestone 1 as foundation | `app/trader/report`, `ledger`, `rules`, `context`, `profile`; v1 part of the report unchanged | matches | — |
| 66 Gold only | engine and generator | matches | — |
| 67 Stateless | route, no storage, no logs of contents | matches | — |
| 68 Location and imports | `app/trader/` imports no other ai-service module | matches | The google-genai client setup is the one allowed import, used by the narrative since step E6 (`narrative/llm.py` imports `app.agent.llm`, which loads only pydantic). Team files: the two router lines in `app/main.py` and the optional extras in `pyproject.toml` (decision 68), plus the `app.trader` package-data entry approved by the owner in step E11 (below) |
| 69 Inputs | History Report: `report/`; minimum 10, low confidence 10–29 (`score_v3.toml`) | not yet implemented (part) | MT5 Trade Report summary mode is not built |
| 70 Features | `engine/features.py`, `features.md` | differs | Recorded changes: `lot_cv` → `risk_cv`, `edge_pvalue`, `planned_rr_median` and `tp_hit_rate` descriptive, anchors B4–B7, A1–A4 (`features.md`) |
| 71 Detectors | `engine/detectors.py`, `model_card_detectors.md` | differs | Recorded extra conditions for martingale and grid (C1, C2) and calibrated thresholds |
| 72 Layer A | `engine/score.py`, `config/score_v3.toml` | matches | — |
| 73 Generator | `tools/trader_synth/generator.py`, `generator.md` | matches | 8,624 training traders (700 pure per archetype plus 35% blends); the human layer is used only for robustness |
| 74 Split | generator and classifier loaders; the test split is refused | matches | — |
| 75 Classifier | `app/trader/classifier.py`, `model_card_classifier.md` | differs | A post-hoc probability floor of 0.005 (E4b, recorded); served in pure numpy |
| 76 Layer B | `app/trader/final_score.py`, `model_card_layer_b.md` | differs | Intercept offset for the October 2023 cost shift (E4c, recorded) |
| 77 Final score, band, grades | `final_score.py`, `engine/bootstrap.py` | differs | Short-history band rule (E4c): no band below 3 trading days |
| 78 Weak points | `app/trader/weak_points.py` (E5c, E5c-weak-points-v2; model-explanation selection E5d, E5d-model-explanations-v1) | matches | Aligned in step E5c (PART A, last column). Step E5d: SHAP explanations of descriptive features (features.md) are not shown as weak points, and one is shown only when it costs at least 5 outcome-score points (E5 A7's threshold). Documented additions: detector weak points and merges, the stability rule, three extra segments, the E5 skip and size-cap what-ifs |
| 79 Explanation | `app/trader/narrative/`, `config/narrative_v1.toml`, [narrative.md](narrative.md) | matches (step E6, after the test) | An LLM (Gemini through the team's client setup) writes the narrative in Arabic or English from a payload built only from the report. Every number is checked against the payload (rounded), with one regeneration, then a template; a template-only mode (`?narrative=template`). No direction predictions or financial advice (forbidden-phrase check). The LLM input carries no identifiers, and a disclosure sentence is returned for the consent screen. Time limits amended in E6b (20 s a call, 30 s a request). The live evaluation ran on `gemini-3.6-flash`, but the key's quota ran out after 13 calls. Of the 13, 6 answered in time and all passed the check; 7 timed out. See [narrative.md](narrative.md) |
| 80 Expert system | `trader_type` probabilities; milestone-1 labels in the report | matches | — |
| 81 API | `app/trader/api.py`: multipart, stateless, gzip, time budget | differs | The body is schema v3 (`trader-eval/0.6.2`), not the guide §11 layout and version `trader-eval/1.0` |
| 82 Pre-registration | `registry.md`, `tools/trader_synth/config/` | matches | — |
| 83 Leakage | split by period and seed, training-only preprocessing | matches | — |
| 84 Real data | `tools/trader_synth/e8.py`, [final_test.md](final_test.md) | done (steps E8a, E8b) | The real trader and the revenge persona went through the frozen engine with prices, with an independent check of weak-point and detector trade ids and P&L against the parsed rows. Results are kept private, by the E8a rule. After the test (step E8a2): with 10+ trades and price coverage below 0.90, or no price source, the outcome and final scores are withheld (reason `prices_unavailable`), because Layer B is miscalibrated without prices; with prices the report is unchanged. The disciplined persona (step E8b) met its pre-registered expectations D1-D3 (aggregates in `docs/trader/results/E8b_aggregates.json`) |
| 85 Future work | — | not applicable | — |
| Upload check: balance | `ledger/balance.py` (`balance_mismatch`, tolerance 0.01) | differs | A per-deal check with tolerance 0.01; the guide's 1% final-balance "partial export" warning was not found by that name |
| Upload check: stop on the wrong side | `engine/history.py` (`stop_wrong_side`) | matches | — |
| Privacy: masked account, no name | `report/parser.py` (last 4 digits) | matches | — |
| Guide §4.6 strategy profile | `style`, `main_session` features | matches | — |
| Guide §7.1 unsupervised check | notebook 03, `figures/E4a` | matches | — |
| Guide §10 explanation layer | `app/trader/narrative/` | matches (step E6) | Fixed structure (summary, strengths, three weaknesses, three actions), the user's language, only numbers from the JSON, the number check with one regeneration and the template fallback, template-only mode. Offline evaluation: [narrative.md](narrative.md) |
| Guide §11 report card and JSON | schema v3 | differs | Same as decision 81 |
| Guide §13.3 tests (monotonicity, determinism, planted detector) | `tests/trader/` | matches | — |
| Component 3 "Calibration and SHAP" | isotonic calibration: classifier | differs | Isotonic calibration matches; SHAP on Layer B is missing (PART A #16) |
| Calibration comparison (Q2, Q2b; owner's decision Q2c) | `model_card_classifier.md`, `results/Q2b_fresh_test.json` | matches | The served classifier stays isotonic + 0.005 floor; the Q2 candidate (no calibrator + floor) is not adopted: on the fresh test the differences are small (log loss 0.751539 against 0.749466, paired 95% interval of (b) - (a) -0.00634453 to 0.00218068) and adopting it would mean re-freezing the classifier and re-validating every downstream result |
| Amendment 2 price source (step E12) | `app/trader/market/backend_candles.py`, [DEPLOYMENT.md](DEPLOYMENT.md) section 5 | matches | The team's REST endpoint (M1, `market:read` key) as a candle source behind the existing interface, plus a `hybrid` mode (pinned export up to its last bar, backend after it); off by default (`TRADER_PRICE_SOURCE`); a failed or partial fetch counts as not covered, so the price guard decides; 8 s budget and 250,000-bar cap per upload. Not called by any backend, web or mobile code yet |
| Component 3 delivery order | steps 1–5 done | matches | The two decided what-ifs came in E5c; step 5 (the narrative) in E6 |
| "Not finished → reported as not done" | `engine.not_yet_available` | matches | — |
| Phase 1: stored on the server | models, configs and calendar only | matches | — |

## For step E6 (the narrative), from decision 79, guide §10 and Component 3

- **Client:** the LLM may be called through the **existing google-genai client setup**. That is the
  one import from outside `app/trader` that decision 68 allows. `GEMINI_API_KEY` is not set here,
  so the template path must work alone.
- **Content:**
  - Arabic or English, in the user's language;
  - only numbers present in the result JSON, cited;
  - no direction predictions and no financial-advice wording;
  - a fixed structure: summary, strengths, three weaknesses, three actions.
- **Number check:** after generation, extract every number and verify that it appears in the JSON
  (rounded). Regenerate once on a mismatch, then fall back to a template.
- **Template-only mode:** for offline use and tests.
- **Privacy:** the LLM input contains no identifiers (no masked account, comments or file name).
  The consent text must say the explanation is written by an external language-model service.
- **Output:** `"narrative": {"lang", "text"}` (guide §11). The weak points' `advice_key` (#21) and
  the two decided what-ifs (#17) feed the "three actions".

## For Amendment 5: an approved team-file change beyond decision 68 (step E11)

Decision 68 allows two team-file changes: registering the router in `app/main.py` and optional
extras in `pyproject.toml`. Step E11 adds a third, approved by the owner: one entry in
`[tool.setuptools.package-data]` of `ai-service/pyproject.toml`,
`"app.trader" = [...]`, listing the data folders of `app/trader` (report schemas, configs, the
calendar and the model files). Reason: the Docker image installs ai-service with `pip install .`,
and without the entry none of the 28 data files of `app/trader` was installed, so
`POST /v1/trader/evaluate` failed in the image. Nothing else in the file changed. Amendment 5
should record it next to decision 68. Details: [DEPLOYMENT.md](DEPLOYMENT.md), section 3, and
[corrections.md](corrections.md), entry 14.

## What could not be read

Nothing. All three PDFs opened and their text was extracted in full. Tables lose their layout in
text extraction; values were read in context.
