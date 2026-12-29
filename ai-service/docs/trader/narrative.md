# The written explanation (narrative, step E6)

**This step comes after the test.** It adds the narrative only. It changes no score, type, band,
grade, weak point, what-if or guard output. The design is fixed in
[`app/trader/config/narrative_v1.toml`](../../app/trader/config/narrative_v1.toml), hashed and
recorded in the [registry](registry.md) before any language-model call.

It follows:
- **Decision 79:** an LLM writes the narrative in Arabic or English, only from numbers in the
  result JSON. Every number is checked, with one regeneration and then a template fallback. A
  template-only mode exists. No direction predictions and no financial advice.
- **Guide section 10:** fixed structure (summary, strengths, three weaknesses, three actions), and
  the user's language.
- **Component 3:** the LLM input carries no identifiers, and the consent text says an external
  language-model service writes the explanation.

## Flow

1. **Payload (A1):** a small JSON built from the finished v3 report. The report is read, never
   changed.
2. **Outline (A2, A3):** the chosen strengths, weaknesses and actions, and the sentences that must
   appear. The rules are below.
3. **Template text (A7):** the outline written out in fixed sentences. It always exists.
4. **Language model (A5):** used only when `GEMINI_API_KEY` is set and the mode is `auto`. It gets
   the payload and the outline and rewrites them as one text.
5. **Check (A6):** the model's text is checked. On a rejection the model is asked once more, with
   the reasons. On a second rejection, a timeout, an error or no key, the template text is used.

## A1. The facts payload

Built by whitelist (`app/trader/narrative/payload.py`). It holds only:

| Part | Fields (rounding) |
|---|---|
| `history` | closed trades; period length in days (first to last deal, both included); account currency |
| `thresholds` | `min_trades` 10, `low_confidence_below` 30 |
| `scores` | status (`scored`, `withheld` or `not_scored`) and reason; rule score and its confidence; when scored: final score, band, grade, outcome score, confidence; when withheld: price coverage in percent. Scores to 1 decimal |
| `rule_axes` | the five Layer A axis scores (1 decimal) |
| `points_lost` | the five Layer A features with the most points lost (feature, axis, points, 1 decimal) |
| `trader_type` | status; top 3 types with whole-percent probabilities; unclear flag and reasons; whether price features were unavailable; style change status, with the early and recent top types when detected |
| `detectors` | name, fired or not, assessed or not, validation status |
| `weak_points` | status; per item: kind, tier, advice key, title; for money items: segment id, detector names, trade count, net result (whole currency units), share of the starting balance (percent, 1 decimal), validation statuses, possible-sign flag, and the item's own skip what-if (final balance before and after); for model items: feature and outcome-score points (1 decimal) |
| `what_if` | the two decided rules: rule, advice key, status, the rule's parameter (1% risk, 30 minutes), net result before and after, largest drawdown before and after (percent, 1 decimal) |

**Never in the payload:**
- the account number, masked or not;
- names, broker, server, file name, comments;
- trade ids, prices, timestamps or raw trades.

A test checks this on a report that holds all of them.

## A2. Structure

Four sections, each starting with its heading on its own line:

| | English | Arabic |
|---|---|---|
| Summary | Summary | الملخص |
| Strengths | Strengths | نقاط القوة |
| Weaknesses | Weaknesses | نقاط الضعف |
| Actions | Actions | الإجراءات المقترحة |

- **Summary:** the scores (or why there is none), the number of trades and days, the confidence
  note, and the trader type.
- **Strengths:** up to 3.
  - First, Layer A axes with a sub-score of 80 or more, highest first.
  - Then detectors with validation status "validated" that were assessed and did not fire.
  - If none qualify, the text says so plainly.
- **Weaknesses:** the first three weak points in report order (fewer if fewer exist). With fewer
  than 10 trades, or when weak points were not assessed, the text says they need more trades.
- **Actions:** at most 3.
  - First, the advice for the advice keys of those weak points (an advice text is not repeated).
  - Then the two decided what-if rules, when they lower the largest drawdown.
  - If none, the text says no specific action is suggested.
- **Closing line:** the fixed simulated-training sentence ends the text.

Every advice key has a label and an advice text in English and Arabic in the config:

| Keys | Count |
|---|---|
| `seg_*` (segments) | 17 |
| `det_*` (detectors; revenge and tilt share `det_emotional_burst`) | 6 |
| `whatif_*` (the two decided rules) | 2 |
| `rule_<feature>` and `model_<feature>`, read from one entry per Layer A feature | 31 features |

## A3. Wording rules (template and language model alike)

- **Similar types:** when the top two types are conservative and disciplined, or novice and
  gambler, and the top probability is below 0.60, the text describes a family:
  - "a cautious style, closer to disciplined";
  - "an unplanned style, closer to novice".
- **Unclear profile:** the text says the profile is mixed and gives the top two types with their
  probabilities.
- **Style change (detected only):** "your recent trades look more like X than your earlier ones
  (Y)"; never "you became X".
- **Possible signs:** a weak point with an experimental or with-caveat detector is called "a
  possible sign, not a certain finding".
- **What-if wording:**
  - a weak point's own skip what-if is "a hindsight estimate that overstates the gain";
  - the two decided rules are "an estimate; other trades assumed unchanged".
- **History length:**
  - 10 to 29 trades: low confidence;
  - under 10: no score, and the text says why.
- **Withheld outcome (prices unavailable):**
  - the text says that the outcome and final scores are not available because price data was
    missing for this history;
  - it gives the rule score;
  - it never states or estimates a final score, band or grade.
- **Band:** always mentioned when it exists.
- **Closing line:** the models were trained on simulated traders, and this is not financial
  advice.
- **Forbidden (decision 79):**
  - direction or price predictions;
  - buy, sell or position advice;
  - promises of profit;
  - types or numbers not in the payload;
  - judging the person instead of the trading.

## A4. Language

- **Choice:** English (`en`, the default) or Arabic (`ar`), set by a query parameter of the route:
  `POST /v1/trader/evaluate?lang=ar`.
- **Arabic:** Modern Standard Arabic with Western digits 0-9.

## A5. Language-model call

- **Client:** the team's google-genai client setup (`app.agent.llm.Gemini`, decision 68).
  - Importing it loads only pydantic: no database, settings, network, threads or other
    ai-service module.
  - Its own request uses temperature 0.2, so a subclass in `app/trader/narrative/llm.py` sends the
    request with the narrative's settings.
  - No team file changed and no dependency was added.
- **Key and model:**
  - the key comes from `GEMINI_API_KEY`;
  - the model is the team's default (`GEMINI_MODEL`, else `gemini-3.6-flash`) unless
    `TRADER_NARRATIVE_MODEL` names another.
- **Limits:**
  - temperature 0 and at most 2,048 output tokens;
  - 10 s per call, at most 2 calls (first attempt and one regeneration) and 20 s in total;
  - no call when less than 25 s is left of the report's 60 s time budget.
- **Logging:** only the status (`llm_ok`, `regenerated`, or `fallback` with its reason). Never the
  key, the payload or a text.

## A6. Number check

`app/trader/narrative/check.py`.

**Numbers:**
- Every number in the text must equal a payload number after rounding: a number written with d
  decimals matches x when |t − x| ≤ 0.5 × 10^−d + 10^−6. So 30.76 may be written 30.76, 30.8 or
  31.
- Signs are ignored.
- A payload number of at most 1 may also be written as a percentage; a `_pct` number may also be
  written as a fraction.

**Also rejected:**
- Eastern Arabic digits;
- a phrase from the forbidden lists in the config (English and Arabic);
- a trader type name not in the payload (whole words; in Arabic after removing a leading article
  or attached preposition);
- a missing or out-of-order section;
- a missing band when the band exists;
- a missing closing sentence;
- a what-if mention without an estimate phrase;
- when the outcome is withheld: a missing withheld sentence, or a stated final score, band or
  grade.

**Rejection:** the model is asked once more, with the reasons. A second rejection gives the
template.

## A7. Template

Deterministic text from the same payload and outline (`app/trader/narrative/template.py`). It is
used:
- when the key is missing;
- in template-only mode (`?narrative=template`, for offline use and tests);
- on a timeout or a client error;
- after the second rejection;
- when less than 25 s of the time budget is left.

The template passes the number check (tested in both languages, and in the offline evaluation).

## A8. Report field

```json
"narrative": {
  "lang": "en",
  "text": "...",
  "source": "llm | template",
  "regenerated": false,
  "check": {"passed": true, "reasons": []},
  "fallback_reason": null,
  "model": null,
  "disclosure": "..."
}
```

- `lang` and `text` are the guide's section 11 fields.
- **Additions:**
  - `source`, and `regenerated` (whether a second call was made);
  - `check`: the check of the returned text;
  - `fallback_reason`: `no_key`, `template_only`, `timeout`, `llm_error`, `rejected_twice` or
    `time_budget`;
  - `model`: the model asked, or null;
  - `disclosure`.
- **Engine block:** `engine.version` is `trader-eval/0.7` and `engine.not_yet_available` is empty.
- **Determinism:** with `source` "llm", determinism tests compare the report without
  `narrative.text`. The template text is fully deterministic.

## Privacy

- **What leaves the server**, only when a key is set and the mode is `auto`: the payload above
  and the outline (fixed sentences filled from the payload), sent to the language-model service.
- **What never leaves:**
  - the uploaded file and the parsed rows;
  - the account number, names, broker, server, file name, comments;
  - trade ids, prices and timestamps.
- **Logs:** nothing about the trader is logged, and the narrative logs only its status.

## Disclosure (for the app's consent screen)

- English: "This explanation is written by an external language-model service. No account
  identifiers are sent to it."
- Arabic: "يكتب هذا الشرح خدمة نماذج لغوية خارجية، ولا تُرسل إليها أي معرّفات للحساب."

The report returns the sentence in its language in `narrative.disclosure`.

## Evaluation (step E6, part B)

**Equality check (B2).** With the narrative added, every other report field matches the E8a2
output (`python -m tools.trader_synth.e6 equality`; comparison in the private folder):

| Group | Identical apart from `narrative` and `engine` |
|---|---|
| 40 fixed synthetic validation histories, with prices | yes (40/40) |
| The same 40, without prices | yes (40/40) |
| The real trader | yes |
| The revenge persona | yes |

For the real trader and the revenge persona the narrative was replaced by a stub: by B5 no
narrative is made for them, and nothing about them is sent anywhere.

**Offline evaluation of the template (B3).** 200 validation traders (seed 60006), each with
prices and with prices removed, in English and Arabic (`python -m tools.trader_synth.e6 offline`;
aggregates in `docs/trader/results/E6_offline.json`, figures in `figures/E6/`):

| Group | Number check passed | Words, median (5th-95th pct) | Outcome status |
|---|---|---|---|
| With prices, English | 200/200 | 187 (120-231) | 199 scored, 1 under 10 trades |
| With prices, Arabic | 200/200 | 165 (107-197) | 199 scored, 1 under 10 trades |
| Without prices, English | 200/200 | 163 (111-228) | 199 withheld, 1 under 10 trades |
| Without prices, Arabic | 200/200 | 150 (100-199) | 199 withheld, 1 under 10 trades |

- **Pass rate:** 100% in every group, as required.
- **Rule coverage:** every A2 and A3 rule was reached by at least one case. The unit tests also
  cover every rule on hand-made reports.
- **Expected gaps:** the withheld wording and the "type without price features" note appear only
  without prices. The band, the "no band" note and the model weak points appear only with prices.

**Live evaluation (B4): skipped in E6, run in step E6b (next section).** `GEMINI_API_KEY` is not set on this machine, so no
language-model call was made. The route answers with the template (`fallback_reason` `no_key`).

**Timing (B1).** The route on an 878-trade made-up history:

| Case | Seconds | Result |
|---|---|---|
| Template mode | 4.56 | template |
| Mocked language model that times out twice (the worst case) | 24.37 | template, reason `timeout`, 2 calls |

Both are inside the 60 s budget.

## Live evaluation (step E6b, after the test)

**Model:** `gemini-3.6-flash`, the team's default (no `GEMINI_MODEL` or `TRADER_NARRATIVE_MODEL`
set), temperature 0, config `narrative_v1.1`.

**Before the run.**
- **Test calls:** two test calls timed out at the 10 s limit (504 `DEADLINE_EXCEEDED`). A
  diagnostic call with a 60 s limit answered in 11.8 s and passed the check.
- **Amendment, registered before the run** (`E6b-narrative-v1.1`, after the test): 20 s a call,
  30 s of language-model time a request, and the regeneration only with at least 10 s of it
  left. No call is made with less than 30 s of the report's budget left.
- **Unchanged:** wording, rules, template and number check.
- **Worst case on 878 trades, mocked models:**

  | Mocked model | Seconds |
  |---|---|
  | Never answers | 34.08 |
  | Rejected at 19 s, then never answers | 34.11 |

  Both are inside the 60 s budget. In this run the analysis took about 4 s; the registered reason
  allows about 20 s.
- **A boundary:** after a full 20 s timeout almost exactly 10 s of the budget is left. Whether
  the regeneration runs then depends on milliseconds; either way the model's time stays within
  30 s.
- **Equality:** the E6 B2 check confirmed that no field outside the narrative changed
  (synthetic 40/40 with and without prices, real trader and revenge persona identical).

**The run** (`python -m tools.trader_synth.e6b live`):
- **Sample:** 50 validation traders (seed 60006, with prices), English and Arabic: 100
  narratives and 187 calls in 21.8 minutes.
- **Pacing:** narratives started at least 12 s apart (at most 10 calls a minute).
- **Payloads:** synthetic only. Nothing about the real trader or the demo personas was sent.
- **Storage:** texts in the private folder only. Aggregates in
  `docs/trader/results/E6b_live.json`; figures `figures/E6/llm_*`.

| | English | Arabic |
|---|---|---|
| Narratives | 50 | 50 |
| First call not rate-limited | 7 | 6 |
| Number check passed, first attempt (all 50) | 4 (8%) | 2 (4%) |
| Number check passed, after the regeneration (all 50) | 4 (8%) | 2 (4%) |
| The same, among narratives whose first call was not rate-limited | 4/7 (57%) | 2/6 (33%) |
| Fell back to the template | 46 (92%) | 48 (96%) |
| Fallback reasons | `llm_error` 43, `timeout` 3 | `llm_error` 44, `timeout` 4 |
| Calls rejected by the check | 0 | 0 |
| Rate-limit or quota errors (429 `RESOURCE_EXHAUSTED`) | 86 | 88 |
| Model failures (timeouts) | 3 | 4, one of them an answer after the 20 s limit |
| Latency of calls answered in time, median / 95th pct (n) | 14.7 / 17.8 s (4) | 12.8 / 17.5 s (2) |
| Words of the model's texts, median | 200.5 | 145.5 |

**What it shows.**
- **Quota:** the key's quota ran out after 13 calls. Every later call got 429
  `RESOURCE_EXHAUSTED`, for the rest of the run (about 20 minutes), so this is a daily or
  per-project limit, not the per-minute spacing.
- **All 50 narratives:** the pass rates over all 50 mostly measure the quota, not the model. The
  regenerations after a 429 were the one more call the E6 rule allows, and they also got 429.
  The report names these fallbacks `llm_error`; it does not tell a rate limit apart.
- **The 13 calls that reached the model:**
  - 6 answered within 20 s, and all 6 passed the check at once. No answer was rejected.
  - 7 timed out: 6 hit the 20 s limit, and 1 answered at 20.4 s, too late to be used.
  - The model takes about 6-18 s, so 20 s a call is close to its own latency.
- **Not enough for a conclusion:** 13 reached calls cannot support a pass rate. A
  representative run needs a quota of about 200 calls (two languages x 50 traders x up to two
  calls) on the same day.

**Calls the model actually answered** (separate from the quota failures):

| | English | Arabic |
|---|---|---|
| Texts the model returned | 4 | 3 |
| Passed the number check at the first attempt | 4 of 4 | 3 of 3 |
| Passed after a regeneration | none needed (no text was rejected) | none needed (no text was rejected) |
| Rejection reasons | none | none |
| Returned within the 20 s limit and used | 4 | 2 (the third came at 20.4 s, after the limit, so the template was used) |
| Latency of the returned texts, median / 95th pct (min-max) | 14.7 / 17.8 s (6.3-18.3) | 18.0 / 20.2 s (7.5-20.4) |

**Limit.**
- **What happened:** the free key's daily quota stopped the pre-registered 50-trader run after
  13 of 187 calls.
- **So:** the live pass rate is not established. The template, which passed 800 of 800 offline,
  carried the rest.
- **Future work:** a full live evaluation needs a production key with a larger quota.

