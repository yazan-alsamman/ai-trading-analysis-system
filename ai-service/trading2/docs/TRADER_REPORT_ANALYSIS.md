# Analysis of the trader's trade report (2026-12-12)

**Source:** an MT5 trade report (FxPro, a real account, without commission) supplied by the owner. The report itself is not in the repo.
**Code:** `gold_ai/experiments/trader_report/` (`baskets.py` reads the parsed report tables; `match.py` / `more.py` match it against our M1 data).
**Period:** 2026-10-14 → 2026-12-11. 608 positions: 544 from the automated system and 64 manual (−$45).

## What the system is (from the order comments)
- **An expert advisor named "AH",** with two setup types: S0 (300 baskets) and S1 (28).
- **Every basket = entry 1 (E1)** at market at the start of a minute, **plus entry 2 (E2)** as a limit order placed at the same moment at a deeper price, at **exactly 2× the lot.**
  - E2 filled in 216 of 328 baskets.
  - The rest were cancelled once E1 closed.
- **The stop is shared** between the two entries, and so is the target (the same price in 94% of baskets).
- The stop was moved (to about breakeven) in 30% of baskets. Many exits weren't at the stop or the target (EA or manual management).

## The real geometry (158 baskets matched against our M1 data, 14/10 → 5/11; our data ends at 2026-11-05)
- **The move:** from A (the start of the move) to B (its extreme). Median size ≈ **0.9–1 ATR_H1** (~$14). Not ≥ 2 ATR as we assumed.
- **The stop:** exactly at A (median $0.02 from it).
- **E1:** at market after a **shallow pullback of ~25%** of the move (half between 20% and 30%), about 5 minutes after the extreme.
- **E2:** a limit at the **38.2%** pullback (median 0.378, a Fibonacci level), at 2× the lot.
- **The target:** **just beyond the extreme B** (~4.5% of the move, ~$0.6). That means a retest of the high or low, not a fixed 0.3R.
  - This gives ~0.39 R1 for E1 and ~0.69 of E2's risk.
- In 99 of 158 baskets this geometry is very clear. The rest may be measured from a different, smaller move.
- **Trend:** half the trades are against the H4 trend.
  - Against the trend: −0.25R per basket.
  - With the trend: −0.03R.
  - A small sample.

## Results after normalizing the lots (E1 = 0.01, E2 = 0.02 in every basket)
| | Normalized | Actual |
|---|---|---|
| Baskets | 328 | 328 |
| Winning baskets | 68.6% | |
| R per basket (in E1's risk) | −0.096 (total −31.5R) | |
| Total $ | **+$15** (about zero) | **−$198** (the account report: −$243 with the manual trades) |
| Before 16/11 (lot ≤ 0.02) | +$277 | +$446 |
| After 16/11 (lot 0.03) | **−$262** | **−$644** |

- **When E2 fills:** 55% win, −0.29R, worst −4.7R.
- **When it doesn't:** 95% win, +0.28R.
- **Positive days:** 56%. Daily Sharpe (normalized) ≈ 0.1.

## What explains the losses
1. **The lot increase on 16/11 coincided with the system's weak period.**
   - With a fixed lot, it would have lost −$262 after 16/11 instead of −$644.
   - Over the whole period it would have been ~flat instead of −$198.
2. **But the lot isn't the only cause.**
   - Even normalized, the system turned negative after 16/11.
   - Over the whole period it's −0.096R per basket. In dollars it's flat only because the wins came on the bigger moves.

## The difference from the version we tested (PULLBACK_PLAN)
| | Our version | The trader's system |
|---|---|---|
| Move size | ≥ 2 ATR | ~1 ATR |
| E1 | 52% | ~25% at market, minutes after the extreme |
| E2 | 82% | 38.2% (limit) |
| Stop | the start of the move | the start of the move ✔ |
| Target | 0.3R | retest of the extreme (+4.5%) |

**The next step worth doing:** test the trader's version (the numbers above) on 2016–2026 with the same checks and controls.
