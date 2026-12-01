# Gold COMPRESS-BO — trial layer (demo only)

Status: **TRIAL LAYER on the demo account** (user decision, 2026-11-23). It runs alongside v1.2 and is **not** part of the validated system until it passes the kill/keep rule below.
Evidence: docs/RESEARCH_LOG.md (batch 3, the 2026 candidate tests, overlap check).

## Why it is on trial

| test | result |
|---|---|
| walk-forward OOS 2019–22 | +0.146R per trade |
| VALID 2023–26 | +0.151R per trade |
| 2026 one-shot (PASS, weak) | +0.058R, 54 trades |
| daily correlation with v1.2 | ≈ 0.01–0.04 |
| v1.2 + this layer at 0.5R | return ÷ max DD 7.5 → 8.6 (OOS) and 7.6 → 8.7 (VALID), max DD not higher |

- Every year 2019–2025 was positive in development.
- The edge in 2026 was much smaller than in development, so it must prove itself forward.

## 1. Setups (facts from completed days / weeks only)
Any one of these qualifies (union):
- **NR7:** the prior trading day had the narrowest high-low range of the last 7 days.
- **Narrow week (NR4):** the prior week had the narrowest range of the last 4 weeks.
- **Volatility contraction:** daily ATR(5) ÷ ATR(20) ≤ 0.75 at the prior day's close.

## 2. Entry
- The first M1 close beyond the prior day's high/low. For the narrow-week setup, beyond the prior week's high/low.
- Above the high → BUY. Below the low → SELL.
- Market entry at the next bar's open.
- From 30 minutes after the 18:00 NY reopen. **One trade per trading day.**

## 3. Exits
- **Stop-loss:** 1.0 × H1 ATR(24) from the entry. **Take-profit:** 1.5R.
- **Maximum holding time:** 48 hours, then close at market. Overnight swap applies.
- This layer does **not** use the news exit (it was tested without it).

## 4. Size and limits
- **Risk per trade: 0.5R** (half of v1.2's base unit).
- Up to 3 open COMPRESS positions, counted separately from v1.2's own limit of 3.
- Signals are labelled **"COMPRESS (trial)"** so they are never confused with v1.2 signals.

## 5. Kill / keep rule (fixed now, before any forward trade)
Measured on demo forward trades only, in R units of this layer:
- **Suspend immediately** if the layer's drawdown reaches **−16R** (= −8 account units at 0.5R).
- **Review after 50 trades.** If average R < −0.10, suspend.
- **Decide after 100 trades:**
  - average R > 0 and drawdown better than −16R → **promote** to the validated system (the user decides the size).
  - otherwise → **remove**.
- No parameter changes during the trial. Any change restarts the count.
