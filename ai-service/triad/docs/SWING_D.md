# SWING-D — multi-day gold book (pre-registered 2026-11-27, before any result)

Goal (user: a new strategy from scratch): a DIFFERENT horizon from the frozen stack (INTRA-5 = same-day trend, v1.2 = level
breaks to 16:55), so that the daily P&L is nearly uncorrelated with both. Holding 1–3 trading days, swap included.

## Invented hypotheses (features the model may use; the model picks the side)
1. **Unfinished day:** a day that closes near its extreme (close location in range) after a narrow day tends to carry on.
2. **Session authorship:** whether the day's move was made in Asia, London or New York (share of the move per session) says
   whether it was "real" (NY-driven) or likely to be given back.
3. **Stretch memory:** distance from the 20-day high/low and from the prior week's high/low in daily ATRs; multi-day returns
   1/3/5/10/20 days in daily ATRs; consecutive up/down days.
4. **Compression:** inside day, NR4/NR7, day range ÷ daily ATR, 5-day ÷ 20-day ATR.
Plus context: H4 trend, volatility regime, day of week, hour of decision.

## Decisions and template
- Decision points: six per trading day on the New York clock (22, 02, 06, 10, 14, 16 h; close of the minute before), both sides as rows.
- Entry: market at the next M1 open. Stop: 1 × daily ATR (completed days). No target (MAIN); TP 2R reported (SECONDARY).
- Exit: 16:50 NY on the 2nd trading day after the decision day, or the stop. No news exit (multi-day).
- Costs: FxPro Raw + swap (long −6.3 %/yr, short +1.6 %/yr of price, as scripts/gold_swing.py). Honest R = net ÷ stop.

## Model and selection (same machine as INTRA-5 C+D, adapted to fewer rows)
- 3-seed LightGBM regression on net R clipped to [−1.2, 4]; trained monthly on the previous **24** months (≈ 6,000 rows);
  min_child_samples 100 (pipeline PARAMS otherwise).
- Threshold for month M: the score quantile that gives **1 trade per trading day** over the previous 3 months' OOS scores;
  one side per decision point; no position cap.
- Evaluation from 2018-04 (first test month with 24 months of training + 3 months of OOS scores).

## Placebos
P-SIDE (same picks, random side) and P-PICK (random rows, same count per month), 20 seeds.

## Gates (2024-01 → end; 2025-01 → end reported)
1. Net R per trade > 0 with t ≥ 2;
2. above the 95th percentile of both placebos;
3. 2018-23 not worse than −0.03 R per trade (no strongly regime-only edge);
4. daily correlation with INTRA-5 (intra5_cd_tp2_R) and with v1.2 each ≤ 0.10 (P&L booked on the exit date);
5. the 3-book portfolio (v1.2 1R + INTRA-5 0.5 + SWING-D at 0.5) has higher return ÷ max DD than the current 2-book
   portfolio over 2024 → end.
Pass → candidate for a separate decision by the user. The frozen live stack is not touched.
