# Gold intraday signal system: v1.2 spec

Status: **FROZEN — lockbox PASS** (2026-11-23).
- Lockbox 2026-01-10 → 2026-11-05: 204 trades, +0.148R per unit risk, +39.6R total, max drawdown −10.2R. See reports/lockbox_v12.md.
- The lockbox is now used (data/lockbox/USED_v1.2.json). Any change to this spec must be validated by forward / paper trading.
Evidence: docs/RESEARCH_LOG.md, phases 2–3g.

> **Observation (not traded): confidence sizing.** Each v1.2 signal also shows a "confidence size" = clip(expected R / norm × scale,
> 0.25, 2.0)R, with expected R from an isotonic fit of R on walk-forward scores and norm / scale fixed on OOS 2019–22 so the average
> equals v1.2's own weight (S-KELLY-CAP2, reports/v12_extend_and_size*.md). It failed the pre-registered OOS gate but improved the
> clean periods (VALID ret÷DD 7.7 → 9.5, 2026 2.65 → 2.96, no bigger worst day). The live service logs the result of both sizes;
> decide after 100 real v1.2 trades. The official size stays 1R / 2R.

> **Observation (not traded): ADD — deep-pause add-ons (2026-11-27).** Inside each open v1.2 position (not on its fill bar): once
> price has made no new best for ≥ 30 min, every first M1 close beyond the best is a "resumption" (≤ 2 per position); if the pause
> had pulled back MORE than 1 × H1 ATR from the best, the service sends an ADD signal: same direction, market at the next open,
> stop 1.5 × H1 ATR, no TP, v1.2's news / 16:55 exit, counted at 0.5R. Research: reports/v12_adds_deep_2026.md (2026 one look:
> 27 adds, +0.23R, v1.2 +39.6R → +42.7R, ret/DD 3.88 → 3.95; small sample) and reports/v12_adds_deep_grid.md. Recorded in
> data/live/trades_ADD.csv in R; the size (0.5R vs 1R) is decided after forward trades. Closing the parent when an add stops
> out was tested and rejected (reports/v12_adds_close_parent.md).

> **REMOVED 2026-11-27 (user decision): BOTX is no longer in the live service.** Its research R divided P&L by the REALISED risk
> (E2 counted only when filled), a look-ahead. With planned risk fixed at entry it loses in every year including 2026 (−0.028R;
> real-bot mechanics −0.043R; 9 early-close rules all negative). See RESEARCH_LOG 2026-11-27 "Regime factory" and follow-ups 1–5.
> The original spec below is kept for the record only.
>
> ~~Observation (not traded): BOTX — rebuilt third-party bot (2026-11-27).~~ Separate from v1.2. At an M1 close (30 min after the
> reopen → 21:50 after it): 60-min move ≥ 0.3 H1 ATR, 15-min move the same way, 5-min move against it → E1 market at the next open;
> stop beyond the 45-min extreme ± 0.05 H1 ATR, clipped to 0.3–1.5 H1 ATR (set at the fill); target 1 × stop; E2 limit 15% of the stop
> deeper with 2× lot, same stop / target; out 16:55 NY; one setup at a time. Result = R over the total risk of E1 + E2.
> ON/OFF indicator: ON if the average R per setup of the last 3 complete months > 0 (seed: data/live/botx_seed_monthly.csv from the
> research, then live paper trades). Evidence: reports/bot_mgmt.md (2026 TEST +0.064R, t 2.75, 7.1/day; 2016–2023 negative every
> year; with the switch +180R since 2016, max DD −74R) and reports/bot_regime_switch.md. Replay 14 Oct – 5 Nov 2026: 150 setups
> (research 140, 128 identical minutes), +0.076R.
> **Monthly re-tuning (2026-11-27, reports/botx_adaptive.md: +198R vs +180R fixed, DD −49 vs −58R since 2016):** on the first poll
> of each month the service runs tsr/live/botx_config.py: 18 configs (target 0.4/0.6/1.0 × stop, E2 lot ×1/×2, 60-min threshold
> 0.2/0.3/0.5 H1 ATR) over the previous 6 complete months (FxPro M1 from MT5, STANDARD costs), keeps the best average R per setup
> with ≥ 4 setups/day, and sets ON only if that average is > 0. Saved in data/live/botx_config.json and announced on Telegram.
> November 2026: target 1×, E2 ×2, threshold 0.5 ATR, May–Oct avg +0.062R → ON.

> **Trial layer (demo only):** COMPRESS-BO runs alongside v1.2 at 0.5R, with its own kill/keep rule. See docs/SYSTEM_SPEC_COMPRESS.md. It is not part of the validated system until it passes that rule.

## Market and data
- XAUUSD (FxPro MT5 symbol `GOLD`) on M1 bars, timestamps in UTC.
- The trading day runs 18:00 → 17:00 New York.
- Costs are modelled as FxPro Raw+: commission $3.5/lot/side, bar spread + $0.05 buffer, slippage $0.02 (market) / $0.05 (stop).

## 1. Candidate events (setups)
These are breaks of levels that are known before the bar:

| level | name |
|---|---|
| previous trading day high/low | PD |
| previous week high/low | PW |
| Asia range (18:00–02:00 NY), active after 02:00 NY | ASIA |
| previous completed 4-hour session block high/low | H4 |
| $25 round numbers | ROUND |

- **A break** is an M1 bar that closes through the level after the previous close was on the other side.
  - Break up → BUY.
  - Break down → SELL.
- Only the first break per (day, level, value, direction) counts.
- Breaks are eligible from 30 minutes after the 18:00 NY reopen until 22 hours after it.

## 2. Model and confidence
- **Model:** LightGBM classifier, target = "trade closes with net R > 0" under the exits below. Features are in `tsr.features.event_features`.
- **Training:** walk-forward. Live, it is retrained yearly on all history before the current year.
- **Score:** `p_raw`. Thresholds are percentiles of out-of-sample scores:
  - **top 5%** → trade.
  - **top 2%** → trade at double size.
- **Confidence % shown to the user:** the calibrated win probability of that score band. Historically:
  - top 1%: about 56–62% wins.
  - top 2–5%: about 47–54% wins.

## 3. Entry and stop
- Market entry at the open of the bar after the break.
- Stop-loss = entry ∓ 1.5 × ATR(24) of H1 bars, taken at the signal bar. That is about $18 (180 points) at late-2025 volatility.
- **No take-profit.**

## 4. Exit and trade management
A trade closes at market at whichever comes first:
1. Stop-loss hit.
2. 5 minutes before the next high-importance USD calendar release (NFP, CPI, FOMC, …).
3. 16:55 New York, which is before the daily close and the swap.

There is **no breakeven and no trailing stop**. Tested: early BE hurts, late BE / wide trailing is neutral.

## 5. Position rules and size
- Up to **3 open positions** at once, in any direction.
- Signals arriving on the same bar are taken highest score first. A signal is skipped when 3 positions are open.
- Risk per trade is **1R** (top 2–5%) or **2R** (top 2%), where 1R is the account risk unit chosen by the user.
- **Risk envelope seen in tests:**
  - max open risk 6R.
  - worst day ≈ −8R.
  - max drawdown ≈ −20 to −32R over 3–4 years.

## 6. Expected behaviour (development data, net of costs)
- Average signals: about 0.7 per day (3–4 per week).
- **Return per unit of risk** (Σ w·r ÷ Σ w, where w = size multiplier and r = trade result in R):

  | period | return per unit of risk | return ÷ max drawdown |
  |---|---|---|
  | walk-forward OOS 2019–22 | +0.21R | 7.4 |
  | VALID 2023–26 | +0.20R | 7.3 |

- Every year 2019–2025 was positive with flat sizing.

## Open before freezing
- ~~Whether DXY / silver / S&P features improve the model~~: tested in Phase 3h. They hurt in both periods and are rejected.
- Exact thresholds for the final model: use the 95th/98th percentiles of walk-forward OOS scores, 2019–2025.
- **Lockbox (2026-01-10 → 2026-11-05):** run once on the frozen spec, with no changes afterwards.
