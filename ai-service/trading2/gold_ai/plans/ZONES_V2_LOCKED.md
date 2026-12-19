# Zones engine v2 on gold — locked version

**Lock date:** 2026-12-12 (owner's decision). Any change to the rules or the code is a new engine with a new name; this file is never edited.
**Run:** `python -m gold_ai.experiments.zones_forward`. Before running, it checks that this file and every file in `ZONES_V2_LOCK.json` are byte-identical, and refuses to run otherwise.

## Rules (exactly as tested)
1. **Levels:**
   - Previous day's high, low and close, and previous week's high and low.
   - The last 4 H4 swing highs/lows (5-bar fractals) within 10 days.
   - Every hour the levels are clustered: any gap ≤ 0.5 ATR_H1 (Wilder ATR(24) of completed hours) joins them into one zone. A single level counts as a zone.
2. **Touch:** the first minute that reaches a zone from outside. Within 30 minutes, a close back out = bounce, a close beyond the far side = break. Entry at the next minute's open.
3. **Stop:**
   - Bounce: beyond the touch wick or the zone edge, + 0.2 ATR_H1.
   - Break: beyond the opposite edge, + 0.2 ATR_H1.
   - Minimum stop 1 ATR_H1.
4. **Target:** the next zone in the trade's direction, at least 1 ATR past the zone and within 6 ATR. Otherwise 2R. Skip the trade if the target is under 0.5R away.
5. **Exit:** stop, target, or the forced exit at 16:45 New York (Friday 16:30). When both hit in the same minute, the stop counts first.
6. **No entry:** 16:00–18:15 NY, around news, or when the spread is above 60 points.
7. **Model:**
   - Every month, LightGBM is trained on the previous 6 months' trades that closed before the month started.
   - Settings: regression, lr 0.03, 15 leaves, min 100 per leaf, 300 rounds, seed 7. Target: r clipped to [−1.2, 5].
8. **Trade selection:** prediction > 0.1 **and** the H1 trend (slope of EMA50 over 6 hours) in the trade's direction. At most 3 open at once. 1R per trade.
9. **Costs:** the bar's spread + 2 points, commission 7$ per lot round trip.

## Reference results (before the lock, data through 2026-11-05)
| Period | Trades | R/trade | Total | Sharpe |
|---|---|---|---|---|
| 2024-01 → 2026-11 | 1261 | +0.071 | +89R | 0.82 |
| Last 12 months | 444 | +0.129 | +57R | 1.53 |

Every year 2017–2023 was negative. The profit is concentrated in the best days.

## Monthly health (decided before any forward data)
- **OK:** otherwise.
- **WARN:** the last 6 months together lose (R per trade < 0). Watch closely; do not change anything.
- **REVIEW:** the drawdown from the best point since 2024 is deeper than 72R (1.5 × the 48R seen). Stop and review.

## New data
Opening FORWARD data (2026-11-06+) needs the owner's go-ahead, then: `--forward OPEN-FORWARD`.
Every run also saves next month's model in `gold_ai/models/`.
