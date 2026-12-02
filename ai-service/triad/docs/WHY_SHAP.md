# WHY — SHAP explanations of TRIAD moments for the chat LLM (`triad-why/0.1`, `triad-moment/0.1`)

Status (2026-12-02): built and tested on TRIAD's side (`src/tsr/live/why.py`, `scripts/triad_why.py`, `tests/test_why.py`).
Backend part (store + feed to Gemini at `/ai/chat`) is for Yazan, section 5. Not deployed on the VPS yet.

## 1. Why SHAP works here

All three brains score with LightGBM trees, so SHAP is exact (TreeSHAP) and comes from LightGBM itself
(`booster_.predict(X, pred_contrib=True)`). No new package. For every scored row:

    base_value + Σ shap(feature) = the brain's score            (checked to 1e-4 in tests and on Nov 2025 data)

| brain | model | score unit (`output`) | SHAP of |
|---|---|---|---|
| LEVELS v1.2 | 1 LGBMClassifier | `log_odds` (also `prob`, `base_prob`) | the break's win probability |
| TREND INTRA-5 | mean of 3 LGBMRegressor | `expected_net_R` | the mean (SHAP is linear, so mean of the 3 SHAPs) |
| SWARM INTRA-F-6 | the winning family's 3 LGBMRegressor | `expected_net_R` | that family's mean |

SHAP answers "which inputs pushed **the model's score** up or down at this minute, and by how much".
It does not say why the market moved, and it is not a forecast. The LLM prompt must keep that line.

## 2. What a "moment" is

A moment = one closed M1 bar (UTC, bar open time). The decision is taken at its close (+1 min).
At that close each brain builds its candidates (both sides), and the feature row of a candidate is the snapshot.
SHAP is computed on that row with the model that was live that month.

| question | where the answer comes from |
|---|---|
| "why did TRIAD buy at 14:02?" (a signal) | the `signal` / `signal_skipped` event already carries `data.why` (pushed live, no extra work) |
| "why no trade at 15:00?" — a brain had candidates | `candidate_scored` event (near miss, §6): that minute's best candidate, its gap to the threshold and its `why` (top factors) |
| "why no trade at 03:10?" — no event at all | no brain had a candidate at that close (no level break, no pullback, no SWARM family fired); the LLM says so |
| checking any minute by hand | `scripts/triad_why.py --at …` on the VPS / PC → `triad-moment/0.1` JSON: per brain, "no candidate" with the rule that did not fire, or every candidate's score vs threshold + its `why` |

The backend never calls the VPS (BACKEND_PUSH.md §2): everything the app can explain was pushed live.

## 3. `why` object (inside `signal.data.why`, and in each candidate of a moment)

```json
{
  "schema": "triad-why/0.1",
  "method": "TreeSHAP (LightGBM pred_contrib, exact)",
  "brain": "TREND",
  "model": "INTRA-5 C+D, 3 LightGBM regressions, month 2026-11",
  "output": "expected_net_R",
  "score_unit": "expected net R",
  "base_value": -0.01898,
  "raw_score": 0.49493,
  "score": 0.49493,
  "threshold": 0.4628,
  "sum_for": 0.59376,
  "sum_against": -0.07985,
  "factors": [
    {"feature": "prev_day_ret", "value": -0.1063, "shap": 0.21686, "effect": "for", "top": true,
     "meaning": "yesterday's move ÷ daily ATR (trade-relative)"},
    {"feature": "side", "value": 1.0, "value_text": "buy", "shap": -0.05013, "effect": "against", "top": true,
     "meaning": "trade direction (+1 buy, -1 sell)"},
    {"feature": "rng_15", "value": 0.41, "shap": 0.0012, "effect": "for", "top": false}
  ]
}
```

- `factors`: every model input, sorted by |shap|; the first 8 have `top: true` and a plain-English `meaning`.
  "trade-relative" inputs are sign-flipped for sells, so > 0 always means "with the trade".
- LEVELS adds `prob`, `base_prob`; REV2 adds `note` (it trades against the scored break); SWARM adds `family`.
- On any failure the object is `{"schema": "triad-why/0.1", "error": "…"}` and the signal still goes out.
- Size ≈ 3–4 KB per signal; ≈ 15–25 signals a day across the three brains.

## 4. `triad-moment/0.1` (scripts/triad_why.py)

```json
{"schema": "triad-moment/0.1", "moment_utc": "2025-11-24T04:38:00Z", "decision_utc": "2025-11-24T04:39:00Z",
 "price_close": 4047.65, "label": "demo / forward test",
 "brains": [
  {"brain": "LEVELS", "status": "no candidate: no previous-day / week / Asia / H4 / round level was broken at this close", "candidates": []},
  {"brain": "TREND", "status": "signal", "threshold": 0.4628, "model_month": "2026-11",
   "candidates": [{"side": "buy", "type": "pullback in a trend", "score": 0.4949, "passes": true, "why": {…}},
                  {"side": "sell", "type": "pullback in a trend", "score": -0.1461, "passes": false, "why": {…}}]},
  {"brain": "SWARM", "status": "below threshold or blocked", "consensus": "computed", "candidates": […]}]}
```

SWARM's old-strategy consensus needs the old project's Python (Windows). Where it cannot run, `consensus` says so and
the counts are 0, so SWARM scores can differ from live there.

## 5. Backend → LLM (Yazan)

1. Nothing new to store: `why` arrives inside `signal.data` (JSONB in `triad_events`).
2. When a user asks about a TRIAD moment, find the event(s): by `setup_id`, or by `ts` within ±1 min of the asked time
   (all brains). No event → tell the LLM "no TRIAD signal at that minute".
3. Send the LLM a compact input, not the whole event: the signal fields + `why` with only `top` factors + `sum_for`,
   `sum_against`, `base_value`, `score`, `threshold`, `output`.
4. System prompt for that call:

```
You explain decisions of TRIAD, an automated gold (XAUUSD) engine running as a DEMO / FORWARD TEST. Always say that.
You get a JSON "why" object: SHAP values from the brain's own LightGBM model at that minute.
Rules:
- Explain only from the JSON. Do not invent prices, news, or indicators that are not in it.
- SHAP = how much each input pushed the MODEL'S SCORE up ("for") or down ("against"), in the unit in "output"
  (expected net R, or log-odds for LEVELS). base_value is the model's average score; base + all SHAP = score.
- A signal is taken when score ≥ threshold. Say how far above/below the threshold it was.
- Name the 3–5 largest factors in plain words using "meaning" and "value_text"; say which ones argued against.
- "trade-relative" inputs are flipped for sells: positive means in the trade's direction.
- SHAP is not causality and not a forecast. Never tell the user to buy or sell, never promise an outcome.
- Answer in the user's language (Arabic if they write Arabic). Keep it short.
```

## 6. Near misses — `candidate_scored` (agreed with Fadi 2026-12-02)

For every minute in which a brain scored candidates but took **no** signal, it pushes its best candidate:

```json
{"event_id": "triad-trend-cand-202612011403", "type": "candidate_scored", "brain": "TREND", "setup_id": null, "seq": null,
 "ts": "2026-12-01T14:03:00Z",
 "data": {"side": "buy", "score": -0.01524, "threshold": 0.4628, "gap": -0.47805, "ref_price": 4084.15,
          "reason": "below threshold", "detail": {"ctype": 0, "with_trigger": 1, "model_month": "2026-11"},
          "why": {… same as §3, top 8 factors only …}}}
```

- One per brain and minute (`event_id` = `triad-<brain>-cand-<yyyymmddHHMM>`); never for a minute with a signal.
- LEVELS: best level break below the v1.2 threshold (`detail` = level, level_name, group).
  TREND: best side below the threshold. SWARM: best family/side; if every side was blocked by the entry rules,
  `reason` = `blocked: news release within 5 min` or `blocked: $15 stop is only … H1 ATR`, with `why: null`.
- Volume measured on 2025-11-21 → 12-10 (≈ 10 trading days): LEVELS ≈ 16, TREND ≈ 50, SWARM ≈ 87 per calendar day,
  ≈ 2.2 KB each (≈ 0.5 MB a day). Signals were unchanged with near misses on (42 / 52 / 13 on that window).
- Computed inside a try: a failure drops that minute's near misses, never a signal.
- Backend: store like any event; when the user asks about a minute with no `signal`, use its `candidate_scored`
  events. Extra prompt line: "A candidate_scored event is a setup the brain looked at and rejected; explain why its
  score stayed below the threshold (gap) using the factors."

## 7. Chart snapshot for any moment — `triad-chart/0.1` (agreed with Fadi 2026-12-02)

For "analyse this chart" even when TRIAD has no trade. The image model (separate, the user's own) reads only
**symbol + time** from the screenshot. TRIAD builds the analysis from its own bars and models, so every level and number
the LLM sees is one TRIAD really uses. Gold only.

`python scripts/triad_why.py --at "2026-12-01 14:02" --chart [--mt5] [--recent-min 120]` (code: `src/tsr/live/chart.py`).
≈ 2 s, ≈ 17 KB JSON.

```json
{"schema": "triad-chart/0.1", "symbol": "XAUUSD", "moment_utc": "2025-11-26T15:01:00Z", "label": "demo / forward test",
 "context": {
   "price": 4139.07, "time_ny": "2025-11-26 10:01", "session": "New York (08:30-17:00 NY)",
   "volatility": {"atr_h1_usd": 15.32, "atr_d1_usd": 91.35, "vol_regime": 0.85, "today_range_usd": 43.89,
                  "today_range_vs_atr_d1": 0.48,
                  "expected_today": {"label": "نشيط", "expected_range_usd": 81.9, "typical_range_usd": 70.74}},
   "trend": {"vs_h1_ema50_in_h1_atr": 0.4, "h4_ema20_slope_in_h1_atr": 1.02, "mom_60m_h1_atr": -0.98, "…": "…",
             "note": "all signed for a BUY: > 0 = price above the average / rising"},
   "levels": [{"level": "h4l", "name": "previous 4-hour block low", "price": 4140.1, "where": "above",
               "distance_usd": 1.03, "distance_h1_atr": 0.07, "broken_up_today": false, "broken_down_today": true}, "…"],
   "next_usd_high_impact": {"utc": "2025-11-26T15:30Z", "in_minutes": 29, "events": ["…"]}},
 "scenarios": [
   {"if": "a 1-minute candle CLOSES above 4140.10", "level": "h4l", "side": "buy", "distance_usd": 1.03,
    "status": "would be a level-break candidate",
    "levels": {"what_if_score": 0.4412, "threshold": 0.494, "would_pass": false, "why": {"…top SHAP…": 0}},
    "trend":  {"what_if_score": 0.4463, "threshold": 0.4628, "would_pass": false, "why": {}}},
   {"if": "a 1-minute candle CLOSES above 4150.00", "status": "already broken this way today: LEVELS takes only the first close-through, no new candidate"}],
 "scenario_note": "what_if_score = the brain's score if that close happened NOW … an estimate, not a promise",
 "recent": {"window_minutes": 120,
            "LEVELS": {"signals": [], "near_misses": [{"time_ny": "09:33", "side": "buy", "score": 0.4256, "gap": -0.0684, "top": ["…3 factors…"]}]},
            "TREND": {"…": "…"}, "SWARM": {"…": "…"}}}
```

- **context**: price against all ten LEVELS levels (previous day / week, Asia, previous H4 block, $25 round numbers),
  nearest first, with "already broken today" per direction; trend and momentum (buy-signed); volatility incl. the daily
  brief's expected range (after 01:59 NY); the next USD high-impact release.
- **scenarios**: the 2 nearest levels above and below. Why a close matters: TRIAD enters only after a 1-minute candle
  CLOSES through a level (market order at the next open), never on a touch, never with pending limit orders. Each
  scenario says whether it would make a candidate (not if already broken that way today, or outside 18:30-16:00 NY), and
  LEVELS' and TREND's score if that close happened now, with top SHAP factors. SWARM is not scored here (its inputs
  depend on its six families and the old-strategy consensus); its recent activity is in `recent`.
- **recent**: signals and the 5 closest near misses per brain in the last 2 h, each with its top 3 factors.
- Not in it: TRIAD's open positions (the backend has them from `trade_opened` / `trade_closed`; add them to the LLM input).

### Serving it

The backend never calls the VPS, so for the app there are two ways (to decide with Yazan):
1. TRIAD pushes a `chart_snapshot` event every 5 or 15 minutes (≈ 17 KB; ≈ 1.6 MB a day at 15 min); the backend uses the
   one nearest the asked time. Simple, keeps the one-way rule.
2. The snapshot is computed by a small service next to the backend from its own M1 gold feed + the model files.
   Exact for any minute, but TRIAD's code and models would run in two places.

### System prompt (chart analysis)

```
You are TRIAD's chart explainer for gold (XAUUSD). TRIAD is an automated engine running as a DEMO / FORWARD TEST; say so.
You get a JSON "triad-chart" snapshot computed by TRIAD from its own data at the time of the user's chart.
Rules:
- Use only levels, prices and numbers from the JSON. Never invent levels, patterns, indicators or news.
- Structure: 1) where price is: nearest levels above / below (distance in $), trend and momentum, volatility vs normal,
  the next high-impact USD release if it is within a few hours; 2) what TRIAD is waiting for: each scenario as
  "if a 1-minute candle closes above/below X → a buy/sell candidate", with its what_if_score vs threshold, and the
  top 2-3 factors in plain words; say clearly that what-if scores are estimates at this moment; mention levels already
  broken today (no new candidate there); 3) what TRIAD did recently (signals / near misses, from "recent").
- TRIAD enters only on a CLOSE through a level, never on a touch; say so when explaining zones.
- SHAP explains the model's score, it is not causality and not a forecast.
- Never tell the user to buy or sell or how much to risk; no promises of outcome.
- Answer in the user's language (Arabic if they write Arabic). Use short sections, numbers rounded to 2 decimals.
```

## 8. Open

- Translating `meaning` texts to Arabic on TRIAD's side instead of leaving it to the LLM.
