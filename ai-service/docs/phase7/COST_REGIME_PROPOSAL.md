# Proposal: `volatility.cost_regime` (for Yazan)

_Fadi, 2026-11-30. One new optional key inside the existing `EvaluateResponse.volatility` block
(contract 0.3.0, section 14). Built and tested in ai-service (`app/scoring/cost_regime.py`,
`tests/test_cost_regime.py`, commit `d2f81b8`). Background: `docs/vol/COST_REGIME.md`. Nothing
existing changes: an answer without the key stays valid._

## What it is

The share of a typical hour's move that the trading cost takes, as a 20-day mean:
(median 15m spread + commission) ÷ ATR(1h). At 0.03 or below the state is `low_cost`, above it
`high_cost`. Gold has been `low_cost` since 2024. It was `high_cost` in every year from 2016
to 2023, and today it reads 0.0125. It is information for the user. It changes no setup, size or
abstention.

## The key

It is in `volatility` on `/v1/evaluate` (gold), built from the same 15m bars as the rest of the
block:

```json
"cost_regime": {"status": "ok", "version": "cost-regime-v1", "cost_atr": 0.0125,
                "threshold": 0.03, "state": "low_cost", "atr_1h_usd": 18.59,
                "cost_usd": 0.22, "days": 20}
```

| Field | Type | Notes |
| --- | --- | --- |
| `status` | `ok` \| `insufficient_history` \| `missing_spread` \| `not_supported` | every number is null unless `ok` |
| `version` | string | `cost-regime-v1` |
| `cost_atr` | number or null | the 20-day mean |
| `threshold` | number | 0.03 |
| `state` | `low_cost` \| `high_cost` \| null | |
| `atr_1h_usd` | number or null | 20-day mean ATR(1h) at 16:00 New York |
| `cost_usd` | number or null | 20-day mean of median spread + commission |
| `days` | integer | days used (20 when `ok`) |

The value only uses days before today's New York date, so it is fixed for the whole day, like
the rest of the block.

## What I need from the backend

1. **The `spread` of every 15m bar you send, not only of the decision bar.** Without spreads on
   the last 20 days the answer is `missing_spread`.
2. **About 2,500 x 15m bars** (the `AI_BARS_15M=2500` already asked for the volatility model).
   With 2,000 bars the 20 days plus the ATR warm-up are borderline.
3. **Keep the key when you store the block.** It should be kept in `ai_volatility_daily` and in
   Redis `ai:volatility:last`. If the block is stored as JSON, nothing is needed. If it is stored
   by column, it needs columns or a JSON column.

## Questions

1. Is the key OK inside `volatility`, or do you want it as its own top-level block?
2. Can the bars you send for the last 20 days carry spreads? Or do the stored ones start too
   late (the note in section 14)?
3. Should `GET /api/v1/ai/volatility/today` show it? Labels I'd suggest:
   - `low_cost`: {ar: "الكلفة صغيرة مقارنة بحركة السوق", en: "cost is small next to the market's
     moves"};
   - `high_cost`: {ar: "الكلفة كبيرة مقارنة بحركة السوق", en: "cost is large next to the market's
     moves"}.
