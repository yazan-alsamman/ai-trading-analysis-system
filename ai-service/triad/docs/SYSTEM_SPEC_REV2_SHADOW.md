# REV2 — observation-only signal (shadow)

Status: **OBSERVATION ONLY — never traded** (user decision, 2026-11-24). Evidence: docs/RESEARCH_LOG.md, "Reverse the worst breaks with a fixed 1:1 target" (reports/rev_fixed_target.md). It failed its gate on VALID 2023–25, and it was chosen among 6 variants, so only forward data can judge it.

## Rule
- Take every v1.2 candidate break (same events and features as v1.2) that the live v1.2 model scores in its **bottom 2%**. The threshold is the 2nd percentile of walk-forward OOS scores 2019–2025, stored as `thr_bottom2` in models/live_gold.pkl.
- **Direction:** opposite to the break. A break up is followed by a SELL.
- **Entry:** market, at the open of the next bar.
- **Stop:** 1.5 × H1 ATR(24) beyond the entry.
- **Target:** 1.5 × H1 ATR(24) in the trade's favour. This is the break's own stop level, so the trade is 1 : 1.
- **Exit:** closed 5 minutes before the next USD high-importance release, or at 16:55 NY, whichever comes first.
- **Skip** the signal if it is opposite an open v1.2 position.

## What to expect
These are development numbers, net at Raw costs, for OOS 2019–22 / VALID 2023–25:
- Average R per trade: +0.08 / +0.15.
- Win rate: about 56–58%.
- Frequency: about 1 per week.
- Daily correlation with v1.2: 0.2–0.3.

## Labelling and judgement
- The Telegram message starts with **"👁 مراقبة — بدون تداول"**.
- The result is tracked virtually in its own log, which is never mixed with v1.2 or COMPRESS.

**Decision point:** after **100 observed signals**:
- Average R > 0 **and** adding it at 0.5R to the v1.2 log improves return ÷ max DD → propose a demo trial layer to the user.
- Otherwise → drop it.
- No rule changes during observation.
