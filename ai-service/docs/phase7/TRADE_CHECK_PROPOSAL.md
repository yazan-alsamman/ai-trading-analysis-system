# Proposal: trade check and strategy review (for Yazan)

_Fadi, 2026-11-27. Two new ai-service endpoints for the user's **own** trades (user stories 1, 2,
6, 7 and 11). Built and tested in ai-service (`app/check/`, `tests/test_check.py`); the models
live in `app/check/models.py`, **not** in `app/contract.py`, until you agree. `/v1` only gains
endpoints: nothing existing changes._

Both are information for the user. Neither forecasts direction or touches an order. Same request,
same bytes back.

## 1. `POST /v1/trade/check`

The user is about to open a trade. The answer is four checks and an overall verdict:
`support`, `caution`, `against`, or `unavailable` (not enough input). The overall verdict is
the worst check that ran.

### Request

| Field | Type | Notes |
| --- | --- | --- |
| `instrument` | string | XAUUSD, EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD |
| `as_of` | UTC time | the last closed bar |
| `direction` | `buy` / `sell` | |
| `entry`, `sl` | price | sl below the entry for a buy, above it for a sell (else 422) |
| `tp` | price or null | null: no range verdict |
| `spread` | price units or null | null: the last 15m bar's `spread` |
| `commission_per_unit` | price units or null | per round trip; null: ai-service's value (gold FxPro $0.07 per oz) |
| `bars` | `{"15m": [Bar]}` | the same `Bar` as `/v1/evaluate`; about 2,500 x 15m for the range check |
| `calendar` | `[CalendarEvent]` | the day's events, as `/v1/evaluate` |
| `instrument_spec`, `account`, `risk` | as `/v1/size` | |
| `open_positions` | `[{instrument, direction, entry, sl, lots}]` | the user's open positions (paper or real) |
| `max_currency_risk_pct` | number or null | null: 3% |

### The checks

| `id` | Story | What it measures | Verdicts |
| --- | --- | --- | --- |
| `cost` | 1 | (spread + commission + $0.10 stop slippage) / \|entry − sl\| in R | support < 0.05 R ≤ caution ≤ 0.10 R < against; `no_spread` |
| `range` | 2 | \|tp − entry\| against the day's expected range (`vol-m3-15m-v1`, the `volatility` of `/v1/evaluate`) | caution above p80, else support; `no_tp`, `insufficient_history`, `outside_window`, `not_supported` (non-gold) |
| `size` | 6 | `/v1/size`'s lot arithmetic with the cost in the risk | support; against `below_min_lot` with what 0.01 lot would risk and the balance it needs |
| `exposure` | 7 | open risk per currency (long XAUUSD = long XAU, short USD) before and after, % of balance | caution when a currency of the trade is over the limit; support |

Each check carries `numbers` (every number it used) and `notes`. The thresholds are in
`app/config/checks.toml`, not in code.

### Example answer (trimmed; the range numbers are illustrative)

```json
{"verdict": "caution",
 "checks": [
  {"id": "cost", "verdict": "support", "reason": "cost_small",
   "numbers": {"spread": 0.3, "commission": 0.07, "sl_slippage": 0.1, "cost": 0.47,
               "risk_distance": 10.0, "cost_r": 0.047}},
  {"id": "range", "verdict": "caution", "reason": "tp_beyond_p80",
   "numbers": {"range_usd_p50": 31.2, "range_usd_p80": 43.4, "tp_distance": 50.0}},
  {"id": "size", "verdict": "support", "reason": "size_ok",
   "numbers": {"lots": 0.04, "risk": 41.88, "risk_pct": 0.419}},
  {"id": "exposure", "verdict": "support", "reason": "exposure_ok",
   "numbers": {"before_pct": {"USD": -2.0, "XAU": 1.0, "EUR": 1.0},
               "after_pct": {"USD": -2.4, "XAU": 1.4, "EUR": 1.0}, "same_side_open": 2}}],
 "versions": {"checks": "trade-check-v1"}}
```

## 2. `POST /v1/strategy/review`

Is a strategy's record an edge, or luck? The backend sends the strategy's closed trades,
for example the user's paper positions (#86).

- **Request:** `{strategy, trades: [{entry_ts, net_r}]}`. Each trade can send `direction`,
  `entry`, `sl`, `exit` and `cost_per_unit` instead of `net_r`. Up to 5,000 trades.
- **Answer:** `verdict` and `reason`:
  - `too_few_trades`: under 30 trades;
  - `edge_shown`: the 95% interval is above 0;
  - `not_shown_yet`: positive mean, interval not above 0. Carries `trades_needed` for t ≥ 2;
  - `no_edge`: mean ≤ 0.
- **`numbers`:** mean, total, SD, SE, t, a weekly block-bootstrap 95% interval (fixed seed),
  the win rate and the break-even win rate.

## 3. Questions for you

1. Are these two new endpoints fine, or do you want the trade check as a field of
   `/v1/evaluate`?
2. Which paper-trading fields can you send for the review? (`opened_at`, side, entry, stop loss,
   exit, cost.) Positions without a stop loss have no R; we would leave them out.
3. Where does the day's calendar come from for the range check? It is the same need as
   `SERVING.md` §5.

## 4. Not in v1

- The share of past days whose move reached the target (story 2, AC 2). The range check flags
  only targets beyond p80.
- Commissions for the FX pairs: not recorded yet. The `cost` check counts 0 and says so.
- Stories 3, 4, 5, 8-10 and 12-15 (doc "قصص دعم قرار المتداول").
