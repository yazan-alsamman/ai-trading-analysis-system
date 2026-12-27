# Nasdaq 100 intraday signal system — NQ v1.1 spec

Status: **LOCKBOX FAIL** (2026-11-23). Not adopted. See reports/lockbox_nq_v11.md.
- **Result:** 31 trades from 2026-01-12 to 2026-11-23, −0.073R per trade, −2.3R total, max drawdown −7.4R.
- The Nasdaq lockbox is now used (data/lockbox/USED_nq_v11.json).
Evidence for the design: docs/RESEARCH_LOG.md, "NASDAQ 100".

## Market and data
- FxPro `#USNDAQ100` CFD on M1 bars, timestamps in UTC.
- The trading day runs 18:00 → 17:00 New York.
- **Costs:** bar spread × 1.5 (covers buffer + slippage), no commission. Trades are intraday, so no swap.

## 1. Candidate events
- Level breaks, the same definitions as gold v1.2: previous day / previous week high-low, Asia range, previous H4 block, and round numbers ≈ 1% of price (1/2/5 × 10ⁿ grid).
- The first M1 close through a level after the previous close was on the other side.
- Eligible from 30 min after the 18:00 NY reopen until 22h after it.

## 2. Model
- LightGBM classifier with the v1.2 parameters and **v1.2 context features only**. Tested and rejected: cash-session features, DXY, and Nasdaq-vs-S&P strength.
- **Label:** "net R > 0" under the v1.2 exits (stop 1.5×H1 ATR, no TP, news / 16:55 exits). This label ranked better than labelling with the final exits.
- **Trained on Nasdaq only.** The gold model does not transfer.
- **Selection:** score ≥ the 98th percentile of the walk-forward out-of-sample scores (2019–2025), i.e. the **top 2%**.

## 3. Entry and exits
- Market entry at the open of the bar after the break.
- **Stop-loss:** 1.0 × H1 ATR(24). **Take-profit:** 3R.
- **Close at market** at whichever comes first:
  - 5 minutes before the next high-importance USD calendar release
  - 16:55 New York

## 4. Positions and size
- Up to 3 open positions, any direction, 1R each.

## 5. Development evidence (walk-forward, net of costs)

| period | R per trade | t | R per year | max drawdown |
|---|---|---|---|---|
| OOS 2019–22 | **+0.244** | 3.65 | 23.8 | −13.1R |
| VALID 2023–26 | **+0.257** | 2.72 | 9.9 | −6.6R |

- Every year 2019–2025 was positive.
- About 1–2 trades per week (fewer in 2023–26 because the score distribution shifted).

## 6. Lockbox test (pre-registered)
- **Period:** entries from 2026-01-10 to the end of the Nasdaq data. Model trained on all dev events before 2026-01-10.
- **PASS:** average R per trade > 0 **and** max drawdown no worse than **−20R**.
