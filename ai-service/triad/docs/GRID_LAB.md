# GRID-LAB: neutral gold grid + drawdown-limiting layers (pre-registered 2026-11-28, before any result)

## Why
The user's idea: a grid with protective layers that keep the drawdowns small. The user chose:
- a NEUTRAL grid (both directions, no trend bias);
- a fixed dollar size (0.01 lot = 1 oz, account $4,000).

The protective layers bound the losses but do not create edge by themselves. On a random walk a neutral grid earns −cost.
Our earlier tests found intraday gold reversion ≈ −cost (INTRA-REV, QUIET-FADE, RANGE-SPENT, burst scalp), so prior odds
are low.

## Grid mechanics (fixed, M1 bid OHLC + spread; buys fill on the ask)
- **Session:** each trading day 02:00 → 16:55 NY. Anchor A = the 02:00 NY open.
- **Levels:** buy limits at A − k·s and sell limits at A + k·s, for k = 1 … L.
- **Size and target:** each fill is 1 oz. Its take-profit is one step back toward the anchor (buy at A − k·s → TP at A − (k−1)·s).
- **Recycling:** after a TP the level re-arms and can fill again.
- **No same-bar TP:** a position cannot take profit on the bar it filled (conservative).
- **Close:** everything is closed at 16:55 NY.
- **Costs:** FxPro Raw (`GOLD_FXPRO_RAW`: effective spread, $3.5/lot/side commission, market slippage on forced closes).
  Limit fills and TPs get no slippage.
- **Steps:** s ∈ {$3, $6}.

## Variants (layers are cumulative where stated)
| code | layers |
|------|--------|
| G0 | L = 10, nothing else (baseline) |
| G1 | L = 5 (max layers) |
| G2 | G1 + EDGE stop: a close beyond A ± (L+1)·s → close all, done for the day |
| G3 | G1 + BASKET stop: the day's realised + floating P&L ≤ −$80 (2% of $4,000) → close all, done for the day |
| G4 | G3 + NEWS: flat 5 min before each USD high-impact release (calendar `load_all`); no fills until 30 min after |
| G5 | G4 + SKIP the days the 01:59 range forecast puts in its top quintile (quiet_fade_forecast pred_q = 5) |
| G6 | G5 + EDGE stop |

The basket-stop check uses each bar's worst price, and the exit is at that worst price (pessimistic).

## Measures
On $4,000 with 0.01-lot layers, per window:
- net $;
- daily t;
- % profitable days;
- fills per day;
- max equity DD (marked to market at every M1 close, incl. floating) in $ and %;
- worst day.

## Windows
2025-01 → 2025-12 and 2026-01 → 2026-11-26, judged SEPARATELY. The H1 ATR roughly doubled between them; the median per year is
reported. 2024 is reported for reference.

## Gate (per variant × step)
A cell "works" only if ALL of these hold:
- net $ > 0 in 2025 AND in 2026;
- daily t ≥ 2 over 2025-01 → end;
- max equity DD ≤ 20% ($800) in each year.

One run, no tuning after it. The live stack is not touched. Files: scripts/grid_lab.py, reports/grid_lab.md.
