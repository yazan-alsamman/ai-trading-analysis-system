# Plan: the trader's pullback version (from his trade report), raw rules (frozen before any result, 2026-12-12)

**Source:** `docs/TRADER_REPORT_ANALYSIS.md`. Those numbers come from 158 baskets in Oct–Nov 2026. They are the only input; nothing is tuned on our history.
**Code:** `gold_ai/experiments/pullback_trader.py`. **Data:** gold M1 2016 → 2026-11-05. Focus: 2024-01 → 2026-11.

## 1. The move A → B (causal, on M1 bars completed at the decision minute m)
- **The start pivot:** zigzag on completed M5 closes, threshold k × ATR_H1 (`mp_setup._zigzag`, unchanged). k = 0.5 main (the trader's moves are ~1 ATR); 1.0 info.
- **For a buy:**
  - the last confirmed low pivot gives the pivot's M5 bar;
  - A = the lowest M1 low from that bar to m (a lower low moves A and restarts B);
  - B = the highest M1 high since A.
  - Sell = mirror.
- **The move:** B − A between 0.5 and 2.0 ATR_H1(m) (the trader's middle 80% ≈ 0.4–1.7).
- **The extreme is recent:** B was made within the last 15 minutes (the trader's median is 5).

## 2. Entries
- **E1 (1 lot):** at the close of m, the pullback (B − close)/(B − A) ≥ 0.25 and the close still above the 38.2% level. A valid market entry at m+1 (`cand_lab.entries_ok`). Fill at the open of m+1 (buys at ask).
  - **One basket per extreme B,** per direction.
- **E2 (2 lots):** a limit order placed with E1 at the 38.2% pullback (buy: B − 0.382·(B − A)), active while E1 is open.
  - Fills when the ask low (buy) / bid high (sell) reaches it, at the limit price, or at the open if the bar gaps through it.
  - On the bar it fills, it can be stopped out but **can't take its target in that same bar** (conservative).
- **Trend filter:** none (the trader traded both sides). H4 trend = info.

## 3. Stop, target, exit
- **Stop:** exactly A (buy: bid ≤ A; sell: ask ≥ A), shared by both entries.
- **Target:** B + 0.045·(B − A) for a buy (mirror for sells), shared by both entries (buy exits at bid, sell at ask).
- **Forced close** at the day's flat time (16:45 NY, Friday 16:30) at that minute's open.
- **Stop first** when stop and target are both inside one minute.
- **Costs:** bar spread + 2 pts, commission $7/lot round trip (Raw account, as everywhere). Results also reported **before costs** (zero spread and commission).
- **Units:** R1 = E1 risk = fill1 − stop. Basket R = (pnl1 + 2·pnl2)/R1. Trade R = each entry's pnl / its own risk. Also in $ per basket with E1 = 0.01 lot and E2 = 0.02 lot.

## 4. Grid (all reported, nothing chosen on 2024–26)
- k ∈ {0.5, 1.0} × E1 pullback ∈ {0.15, 0.25, 0.35}\* × {E1 only, E1+E2} × {no filter, H4 trend} = 24.
  - \*E1 at 0.35 still requires the close above the 38.2% level.
- **Main configuration:** k 0.5, E1 0.25, E1+E2, no filter.

## 5. Controls
- **Random minutes:**
  - for each real basket, a random valid minute in the same month;
  - a random direction;
  - the same distances in ATR from the close to: the stop, the E2 limit and the target;
  - the same exits;
  - 20 draws.
  - Main configuration and its E1-only version.
- **Reproduction check:** how many of the trader's 158 baskets (14/10 → 5/11/2026) have a main-configuration basket on the same side within ±5 minutes, and how their outcomes compare.

## 6. Measures
As in `PULLBACK_PLAN.md` §6:
- per basket and per trade;
- daily Sharpe, positive days, best-10-days share;
- worst basket / day / month, losing streak, drawdown and recovery;
- buys/sells, by year;
- before costs.

## 7. Checks
- A cut test of the setups.
- A plain-Python re-walk of 500 random baskets (limit fills, stop, target, forced exit).
- 3 baskets printed bar by bar.
