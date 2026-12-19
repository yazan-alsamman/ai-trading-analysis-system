# Research log (gold, dev data 2016-01 → 2026-01-09; lockbox untouched)

## Phase 1 — engine check (reports/phase1_random_sanity.md)
Random entries lose exactly their friction (gap to expectation within ±0.02R), so the simulator has no look-ahead.
Today's cost per trade: ≈0.06R at a $10 stop, ≈0.03R at $18–20.

## Phase 2 — raw level setups (reports/phase2_baseline.md)
- Every raw setup is net-negative.
- Gross edge before costs:
  - BREAK of previous-day / previous-week high-low: +0.02 to +0.04R, stable between train and valid.
  - FADE of the same levels: −0.03 to −0.09R, worse than random.
  - Asia range and H4: about 0.

## Phase 3 — context features + walk-forward LightGBM on all level breaks (reports/phase3_meta.md)
- **Intraday** (stop 1.5×H1 ATR ≈ $18, TP 2R). The model ranks consistently, giving roughly +0.05 to +0.09R over the unfiltered breaks in both OOS windows:

  | | OOS 2019–22 | VALID 2023–26 |
  |---|---|---|
  | all breaks | −0.072R | −0.033R |
  | top 20% | −0.020R | **+0.058R** (t 2.7, ~3.3/day) |
  | top 10% | +0.020R | +0.063R |

  - With one position at a time, top 20% falls to +0.02R.
  - 2022 was negative.
  - Predicted win rates sit in a narrow 35–55% band. Calibration is roughly right where trades exist.
- **Scalp** (≈ $10 stop, TP 1.5R, 3h time stop): the best case is ≈0 net. Scalping breakouts is not viable in this form.
- Top features: previous-day candle direction relative to the trade, H4 EMA slope, H1/D1 volatility ratio, time of day, volatility regime.
- **Verdict:** there is real but thin edge, not strong enough to trade yet.
- **Note:** VALID 2023–26 has now been looked at. From here, compare variants on the walk-forward OOS and keep the lockbox as the only clean test.

## Phase 3b — exits for the model's top-20% intraday breaks (reports/phase3b_exits.md)
- 360 exit plans were tested on the same 6,042 entries. The plan was chosen on OOS 2019–22 only.
- **Best plan: stop 1.5×H1 ATR, no fixed TP, hold to 16:55 NY** (closes before the 17:00 NY swap).

  | | OOS 2019–22 | VALID 2023–26 |
  |---|---|---|
  | Phase 3 plan (TP 2R) | −0.020R | +0.058R |
  | **best plan (no TP)** | **+0.015R** | **+0.090R** (t 3.5) |

- Marginal effects agree in both periods:
  - Wider stops are better (1.0 < 1.5 < 2.0 ATR).
  - No TP beats any TP.
  - Breakeven, ATR trailing, 50% partials and a 4h time stop all slightly hurt, because they cut the trend-day winners.
- **Implication:** these breaks pay through trend days, so management should not choke winners. "Close on adverse conditions" must be smarter than mechanical BE/trailing, for example re-scoring the open trade with the model or exiting on news.

## Phase 3c — model v2: news features + exit before news (reports/phase3c_model_v2.md)
- The MT5 calendar was ingested from 2010. Its times are exported at the current server offset, so the `time_utc` column is the true UTC; NFP checks out at 08:30 NY.
- Drivers (DXY/silver/S&P) were NOT used. FxPro serves M1 history back only to ~2018–2023 so far, and the download is still running.
- The model was retrained on the no-TP exit label. Results for top 10% / top 20%, OOS 2019–22 → VALID 2023–26:

  | variant | top 10% | top 20% |
  |---|---|---|
  | hold, base features | +0.033 → +0.079 | +0.003 → +0.058 |
  | hold, + news features | +0.074 → +0.062 | +0.018 → +0.063 |
  | **exit 5 min before USD high-impact news, base** | **+0.069 → +0.113** (t 2.4 / 3.5) | +0.022 → +0.051 |

- **Exit before news:** it helps top 10% in both periods and cuts max drawdown by about a third (OOS −76R → −51R, VALID −52R → −33R). **Keep it.**
- **News features:** no consistent gain; differences are within noise.
- **One position at a time** weakens results a lot, e.g. top 10% news-exit becomes −0.026 OOS / +0.066 VALID. When signals overlap, taking the first one is not taking the best one, so a portfolio rule is needed: take the highest-probability signal, or allow a few concurrent positions.
- **Candidate v1:** all level breaks → model top 10% (≈1.6 signals/day) → stop 1.5×H1 ATR, no TP → close 5 min before USD high-impact news, else 16:55 NY.

## Phase 3d — overlapping signals / position rules (reports/phase3d_portfolio.md)
- 27 rules were tested: threshold top 5/10/20% × max positions 1/2/3 × direction policy (any / same / flip). Same-bar ties are taken highest-probability first.
- **Best on OOS 2019–22 and confirmed on VALID: top 5%, up to 3 positions.**

  | | OOS 2019–22 | VALID 2023–26 |
  |---|---|---|
  | avg R | +0.17R (t 3.8–3.9) | +0.18R (t 3.8–3.9) |
  | max drawdown | −23R | −22R |
  | trades per day | ≈0.7 | ≈0.7 |

  Every year from 2019 to 2025 is positive (+0.12 to +0.25R). 2026-01 (first 9 days) has 9 trades at −0.66R, a tiny sample.
- **Why max_pos matters:** with only 1 position, top 5% falls to +0.08–0.10R. Signals cluster on trend days, and the 2nd/3rd breaks in the same move are good trades, so stacking is pyramiding into trend days. **Concurrent risk can reach 3R.**
- The direction policy barely matters ("flip" ≈ "any" ≈ "same").
- **Candidate v1.1:** v1 entries/exits + model top 5% (threshold = 95th percentile of 2019–22 OOS probabilities) + up to 3 open positions.

## Phase 3e — breakeven / trailing on v1.1 (reports/phase3e_breakeven.md)
v1.1 without management: +0.167 OOS / +0.177R VALID.

| variant | OOS 2019–22 | VALID 2023–26 | note |
|---|---|---|---|
| BE at +0.5R | +0.10R | +0.13R | ~30% of trades get stopped at entry, then the move continues without them |
| BE at +1R | +0.16R | +0.14R | worse in VALID |
| BE at +1.5R / +2R | ≈ +0.17R | ≈ +0.17R | neutral; triggers on only 1–4% of trades; slightly lower OOS drawdown |
| trail 1.5×ATR | — | — | hurts |
| trail 3×ATR from +1R, or 2×ATR from +2R | ≈ neutral | ≈ neutral | |

**Conclusion:** stop management adds no edge. Early BE hurts because gold retraces to entry on noise (+0.5R ≈ $9 < one hour's typical range). BE at ≥ +1.5R is harmless if wanted for comfort.
**Decision (user, 2026-11-23):** v1.1 stays without BE or trailing.

## Phase 3f — cost stress and label variants (reports/phase3f_stress_labels.md)
**(a) Cost stress on v1.1:**

| cost scenario | OOS 2019–22 | VALID 2023–26 |
|---|---|---|
| base | +0.167R | +0.177R |
| harsh (+$0.15 spread, $0.10/$0.20 slippage) | +0.10R | +0.154R |
| Standard account (+$0.30 spread, no commission) | +0.107R | +0.161R |
| very harsh (1.5× spread +$0.25, $0.20/$0.40 slippage) | +0.017R | +0.112R |

The edge survives realistic cost overruns. Costs matter more in 2019–22, when gold's ATR was smaller relative to the fixed $ costs.

**(b) Alternative model targets** (r > 1R, r > 2R, regression on R): all ≈ 0 on OOS 2019–22, even though they look strong on VALID (+0.15 to +0.27R). Chosen on OOS, so they are **rejected as unstable**, and the r > 0 classifier stays.

## Phase 3g — size by model confidence (reports/phase3g_sizing.md)
Avg R by score bucket (independent trades) rises with confidence in both periods:

| bucket | OOS 2019–22 | VALID 2023–26 | win rate |
|---|---|---|---|
| top 0–1% | +0.25R | +0.29R | 56–62% |
| top 1–2% | +0.40R | +0.12R | |
| top 2–5% | +0.06 to +0.16R | +0.06 to +0.16R | |
| top 5–10% | ≈ 0 to +0.07R | ≈ 0 to +0.07R | |
| rest | negative | negative | |

Sizing schemes (same v1.1 trades):

| scheme | return ÷ maxDD (OOS / VALID) | R per unit risk |
|---|---|---|
| flat 1× (v1.1) | 5.7 / 4.2 | +0.167 / +0.177 |
| **top 2% at 2×, 2–5% at 1×** | **7.4 / 7.3** (best on OOS) | +0.213 / +0.196 |

- Cost of the 2× scheme: worst day ≈ −8R (vs −4.6R flat). Worst-case open risk is 6R (3 positions at 2R).
- Adding the 5–10% band at 0.5× hurts.

**Decision (user, 2026-11-23):** adopt as **v1.2** (top 2% at 2×). The full spec is in docs/SYSTEM_SPEC.md.

## Phase 3h — DXY / silver / S&P features (reports/phase3h_drivers.md)
- Driver M1 history was pulled from FxPro MT5 for 2016 → now, with the same lockbox split. The synthetic DXY uses the ICE formula on EURUSD/USDJPY/GBPUSD/USDCAD/USDSEK/USDCHF.
- Sanity checks:
  - corr(gold, DXY) on 60-min moves = −0.46.
  - corr(gold, silver) = +0.77.
  - DXY covers 99.9% of gold bars.
- Under the v1.2 rules, R per unit risk (OOS 2019–22 → VALID 2023–26):

  | feature set | R per unit risk |
  |---|---|
  | base (v1.2) | +0.213 → +0.196 (reproduces Phase 3g exactly) |
  | + DXY | +0.139 → +0.135 |
  | + DXY + silver | +0.126 → +0.137 |
  | + DXY + silver + S&P | +0.115 → +0.090 |

- **Drivers make the model worse in both periods.** These moves are largely already in gold's own price action, and the extra noisy features dilute the ranking. **Rejected; v1.2 keeps the base features.**

## LOCKBOX — v1.2 one-shot test (reports/lockbox_v12.md), 2026-11-23
- **Pre-registered criteria:** PASS = R per unit risk > 0 and max drawdown no worse than −32R.
- **Result: PASS.**
  - 204 trades in 213 trading days (0.96/day; expected ≈0.7, because the thresholds shift a little with the final model).
  - R per unit risk **+0.148** (development +0.20; well inside the ±0.2 noise band), total **+39.6R**.
  - Max drawdown −10.2R, worst day −8.3R.
  - Flat avg +0.121R (t 1.75; with this many trades it is not significant on its own, but consistent with development).
  - Win rate 51%.
- **Sizing confirmed:** the 2R band (top 2%) averaged +0.232R vs +0.070R for the 1R band.
- **Model lift confirmed:** all lockbox breaks without the model averaged +0.013R.
- **By month:** 6 of 11 months positive. The profit comes in bursts: Jan +21.8R, Mar +17R, Aug +15.3R, Oct +8.5R. Worst month Sep −9.9R.
- **By group:** ASIA breaks were negative (−0.21R, 21 trades), and ROUND / H4 / PD were positive. Too few trades to act on.

## SILVER — v1.2 pipeline on XAGUSD (reports/silver_v12.md), 2026-11-23
- **Data:** FxPro "SILVER" (5000 oz/lot) from the MT5 pull, cleaned like gold. The lockbox (2026-01-10 →) is split off, read-only and **untouched**.
- **Costs are the problem.** Silver's spread (~$0.03–0.04) is large relative to its volatility. The expected cost per trade at stop 1.5×H1 ATR has a yearly median of 0.20–0.65R from 2016 to 2025, vs 0.07R for gold. In early Jan 2026 it is 0.04R, because silver's volatility exploded at ~$80.
- **The edge transfers:** the gold walk-forward models applied unchanged to silver earn **+0.13R (OOS) / +0.19R (VALID) before costs**, close to gold's own edge. The model learned something general about breakouts.
- **Net of FxPro costs it fails:**

  | variant | OOS 2019–22 | VALID 2023–26 |
  |---|---|---|
  | gold model, k = 1.5 | −0.225R | −0.053R |
  | gold model, k = 2.5 | −0.10R | ≈ 0 |
  | gold model, k = 4 | −0.07R | ≈ 0 |
  | silver's own model | worse than the gold model in every case | |

- **With an expected-cost filter (take the trade only if expected cost ≤ 0.10R):**
  - +0.147R (OOS, 50 trades) and +0.142R (VALID, 101 trades).
  - Positive, but there are too few trades for significance (t < 1).
- **Verdict (dev):** silver is not tradable intraday at FxPro costs in normal volatility.
- **The user's view:** silver only became tradable in the last ~1.5 years, so judge it on recent data with no cost filter.
  - Since mid-2024, unfiltered: +0.10R per unit risk, 347 trades.
  - Most of that came from Q4 2025 (+42.6R), when spread/ATR fell to ~10% (4% in 2026Q1).

### SILVER LOCKBOX — gold model transferred, no cost filter (reports/lockbox_silver_v12T.md)
- **Pre-registered:** PASS = R per unit risk > 0 and max drawdown no worse than −32R.
- **Result: FAIL.**
  - 281 trades (2026-01-11 → 2026-11-23).
  - **−0.145R per unit risk**, −52.6R total, max drawdown −57.8R, flat t −2.05.
  - Only 2 of 11 months positive.
- **Cost was NOT the reason:** expected cost was only 0.057R per trade.
- **The edge did not hold on silver in 2026.** Unfiltered breaks were −0.037R, and the model's picks were worse. The top-2% band was the worst at −0.28R, so the ranking inverted.
- **Conclusion:** do not trade silver with this system. The silver lockbox is used.
- **Caution for gold:** a breakout edge can fail in a regime, so live/paper monitoring of gold must have a stop rule.

## FX MAJORS — v1.2 pipeline (reports/fx_v12.md), 2026-11-23
- **Pairs:** EURUSD, GBPUSD, USDJPY, USDCAD, USDCHF, from the MT5 pull. USDSEK was excluded (spread ≈ 103% of H1 ATR).
- **Costs:** the MT5 history spread (Standard-like, EURUSD ≈ 1.4 pips) + buffers, no commission. Round levels at 00/50 pips.
- **Gross edge of all breaks ≈ 0** for every pair (−0.02 to +0.03R), vs +0.03 to +0.04R on gold. Cost per trade is 0.06–0.15R.
- **v1.2 rules, gold model transferred:** negative on every pair in both periods.
- **v1.2 rules, own model:** nothing is consistent across OOS and VALID:
  - USDJPY: −0.06 → +0.10
  - USDCAD: +0.03 → −0.21
  - USDCHF: +0.04 → −0.17
  - GBPUSD: ≈ 0 / 0
  - EURUSD: negative in both
- **Verdict:** intraday level breakouts have no edge on FX majors, which matches the old research (FX scalps −0.08R). No FX lockbox was spent; all five remain clean.
- **FX fades tested** (reports/fx_fades.md):
  - **Setup:** resting limit at the same levels; stop 1 or 1.5×H1 ATR; TP 1R, 1.5R or none; news/16:55 exits; own walk-forward model + v1.2 selection; 30 configs over 5 pairs.
  - **Gross edge of all fades ≈ 0** for every pair (−0.09 to +0.04R), and the cost is 0.06–0.22R.
  - **With the model, nothing holds across both periods.** Best per pair on OOS → VALID:
    - USDCAD: +0.088 → −0.137
    - USDCHF: +0.051 → +0.024 (noise among 30 cells)
    - The other pairs: ≤ 0
- **Verdict:** FX majors show no edge at these levels in either direction (break or fade). They behave close to a random walk there, so costs make them negative. FX is dropped; its lockboxes remain clean.

## GOLD — ORB and post-news drift (reports/gold_orb_news.md), 2026-11-23
- **Pipeline refactor:** `trades_from_events` is a shared path for any event table. The regression check reproduces v1.2 exactly (+0.213 / +0.196).
- **Setups:**
  - Opening-range breakouts: London 08:00 local and NY 09:30 local, 15/30-minute ranges. Entry on the first M1 close beyond the range within 3h.
  - Post-news drift: at a USD high-impact release, trade the direction of the first 5 or 15 minutes' move.
  - Exits as v1.2 for both.
- **Raw edge before costs:**
  - NY ORB: +0.03 to +0.05R, similar to the PD/PW breaks.
  - London ORB: ≈ 0.
  - News drift: ≈ 0 or negative, including when the move agrees with the data surprise.
  - Everything is net-negative unfiltered.
- **Own walk-forward models:** only ORB NY 30m top 25% is positive in both periods (+0.044 / +0.060, t < 1.2). Nothing else is consistent. News has no edge at all.
- **Combined with v1.2** (one book, up to 3 positions), OOS → VALID:

  | combination | R per unit risk | return ÷ max drawdown |
  |---|---|---|
  | v1.2 alone | +0.213 → +0.196 | 7.4 → 7.3 |
  | + ORB NY 30m | +0.175 → +0.153 | 8.4 → 6.7 |
  | + ORB NY 15m as well | worse | worse |

  Adding ORB NY 30m gives more trades for about the same total, so it is less efficient.
- **Verdict:** not adopted; v1.2 stays unchanged. The existing level-break pool already captures the opening-session breakouts that matter.

## PHASE 4 — daily bias / trend-day model (reports/phase4_trend_day.md), 2026-11-23
- **Setup:** decision at 01:59 NY (end of Asia). There are 2,476 dev days; 51% are up-days and 26.5% are trend days (|rest-of-day move| ≥ 0.6 daily ATR).
- **Features:** previous day / 5-day / 20-day context, EMA position, the Asia session's move, range and volume, distances to PD/PW levels, H1/H4 trend, and the USD events scheduled today.
- **Walk-forward models** (small LightGBM and logistic regression):

  | target | AUC |
  |---|---|
  | **Direction** of the rest of the day | **0.51–0.52**: a coin flip, so gold's daily direction is not predictable from this information |
  | **Trend day** (how much it will move) | **0.57–0.60**, stable in both periods and for both models: a real but modest signal |

- **Standalone daily trade in the predicted direction:** ≈ 0 (best cells are noisy and flip between periods).
- **As a layer on v1.2** (skip trades against the bias, ×1.5 when aligned, skip predicted range days, ×1.5 on predicted trend days): none improves return ÷ max drawdown in both periods. Some help OOS and hurt VALID, or the reverse.
- **Verdict:** not adopted. The v1.2 model already contains the useful trend information (previous-day candle, H4 slope, volatility features), and the separate daily view adds nothing on top.

## PULLBACK entries for v1.2 signals (reports/pullback_v12.md), 2026-11-23
- **Setup:** the same v1.2 signals, but entry is a limit order back at the broken level (f = 0) or half-way (f = 0.5), live for 60 or 240 minutes. Stop is 1.0 or 1.5×H1 ATR from the fill.
- **Every variant is worse than v1.2's market entry in both periods.**

  | variant | return ÷ max drawdown (OOS / VALID) |
  |---|---|
  | v1.2 market entry | 7.4 / 7.3 |
  | best pullback (f = 0.5, 60m) | 6.7 / 4.9 |
  | k = 1.0 (smaller stop) | drawdowns of −46 to −80R |

- **Strong adverse selection:**
  - The 7–16% of signals that never pull back are the best trades (+0.63 to +1.39R each with a market entry).
  - The signals that do pull back average only +0.06 to +0.11R.
  - The strongest breakouts don't come back, so the better price is paid for by missing the winners.
- **Verdict:** not adopted. v1.2 keeps market entry at the breakout.

## BITCOIN — v1.2 pipeline (reports/btc_v12.md), 2026-11-23
- **Data:** FxPro BITCOIN CFD, M1 from 2017. It traded Mon–Fri only until 2021 and 7 days a week from 2022.
- **Spread:** unrecorded (0) before 2022, so it is estimated at 0.15% of price (the 2022–25 median was 0.10–0.21%). The cost model inflates the spread 1.5× for buffer and slippage.
- **Spread vs H1 ATR:** 10–27% (gold is ~1–2%). Cost per trade is 0.20–0.23R at k = 1.5 and 0.12–0.14R at k = 2.5.
- **Gross edge of all breaks:** +0.01 to +0.04R, smaller than the cost.
- **Results** (OOS 2019–22 → VALID 2023–26):

  | model | result |
  |---|---|
  | gold model transferred | negative in both periods at both stop sizes |
  | BTC's own model, k = 2.5 | +0.048 → +0.008, only ~0.1 trades/day in VALID; not significant |
  | BTC's own model, k = 1.5 | negative |

- **Verdict:** not tradable intraday at FxPro BTC CFD costs. Dropped; the BTC lockbox remains clean.

## BITCOIN SWING SEARCH (reports/btc_swing_search.md), 2026-11-23
- **Why swing:** intraday failed on cost, so the search moved to multi-day trades.
- **Swap modelled:** FxPro swap_mode 5 = annual interest on price; long −30%/yr, short −10%/yr; one charge per calendar night. Added as `tsr.backtest.apply_swap` with a test.
- **Families:** decided at the trading-day close, stop s×daily ATR, exit after `hold` days, spread ×1.5 + swap.
- **Step 1 — 50 configs:**
  - **Donchian breakout** (close beyond the prior N-day high/low): positive in **18/18 configs in BOTH periods**, mean +0.19R. Cost 0.02–0.03R, swap 0.02–0.13R.
  - Time-series momentum: ≈ 0.
  - Large-day reversal: negative.
- **Drift check:** BTC rose +1.45 / +1.70 log in the two periods, so Donchian was compared with entering every day with the same exits.

  | side | Donchian minus "every day" (OOS / VALID) | verdict |
  |---|---|---|
  | **long** | **+0.17R / +0.35R**, positive in all configs | real trend-following edge beyond drift |
  | short | +0.21R / −0.20R | inconsistent; dropped |

- **Long-only with position limits:** every config is positive in both periods.
  - Best on OOS return ÷ max drawdown: **N = 55, hold 15 days, stop 2×daily ATR, up to 3 positions.**

    | | OOS 2019–22 | VALID 2023–26 |
    |---|---|---|
    | avg R | +0.79R | +0.86R |
    | R per year | +8.9R | +10.3R |
    | max drawdown | −7.0R | −3.8R |
    | trades | 45 (~11/yr) | 36 |

  - Neighbouring configs are similar, e.g. N = 20 / hold 15: +9.5 / +16.8R per year.
- **Caveats:**
  - This is a low-frequency swing system (~1 trade/month), not intraday.
  - Few trades, so the t-stats are modest.
  - Long-only depends on BTC trend phases.
  - The BTC lockbox (2026-01-10 →) is still clean. BTC fell from ~$91k to ~$61k in 2026, so the lockbox is a bear-market test.

### BTC swing step 2 — regime filter / trailing exits / shorts in downtrends (reports/btc_swing_improve.md)
- **Regime filter "SMA50 > SMA200" for longs:**
  - Best OOS return ÷ max drawdown: N20 fixed 15d gives 10.4 OOS / 5.6 VALID, vs 5.1 / 8.3 for the unfiltered N55 base. Mixed.
  - It takes **no trades in the 2022 bear year**, which protects the downside.
- **ATR trailing exits (≤60d):** not better than the fixed 15-day exit.
- **Shorts in downtrends:** positive in OOS (the 2022 bear year) but negative in VALID. Not reliable.
- **User feedback (2026-11-23):** BTC swing trades are too few and too long, and the user does not want this much swing. The next direction is shorter swing (1–3 days) and/or more coins.

### BTC intraday stop-rule sweep (reports/btc_stop_sweep.md)
- **The user asked:** maybe the stop was set "like gold" and BTC needs different rules?
- **Tested on all BTC level breaks** with v1.2 exits:
  - k × H1 ATR, k = 1–6
  - 0.5 / 1 / 2% of price
  - structural: beyond the level by 0.25–1×H1 ATR
- **Every rule is net-negative in both periods** (−0.05 to −0.76R).
- **Why the stop can't fix it:** the stop only rescales R. Gross edge (R) × stop size (% of price) is roughly constant: the average break earns **≈ 0.03–0.09% of price** before costs, while the spread (×1.5) costs **≈ 0.2–0.3% of price**.
  - Wider stops cut cost_r (0.30R → 0.05R), but gross_r falls in proportion (0.06 → 0.00R).
  - Tight structural stops raise gross_r (0.28R), but cost_r jumps to 0.9–1.0R.
- **Verdict:** the intraday BTC problem is edge per trade vs spread, not stop placement. It needs longer horizons (bigger $ moves) or a cheaper venue.
- **Decision (user, 2026-11-23): Bitcoin is dropped entirely.** The swing candidate (Donchian long) is shelved, and the BTC lockbox remains clean and unused.

## PARALLEL LAYERS on gold (user direction 2026-11-23: independent strategies that add trades; v1.2 frozen)
- **Protocol for every layer:**
  1. Standalone, net of costs.
  2. Choose on OOS 2019–22, then it must also hold on VALID 2023–26.
  3. Low daily-PnL correlation with v1.2.
  4. Then a one-shot 2026 test, then paper trading.

### Layer A — time-of-day windows (reports/layer_time_of_day.md)
- **Setup:** enter at a fixed NY clock time (every 30 min), exit 1/2/4h later, in the direction of that window's past drift. Windows are selected walk-forward (years < Y), requiring |t| ≥ 3 and |mean| ≥ 0.05 H1 ATR.
- **Result:** almost no window qualifies. The one picked in 2019–22 (long 18:30 NY for 4h) lost −0.075R per trade. No stable intraday seasonality in gold. **Failed.**

### Layer B — impulse candles (reports/layer_impulse.md, layer_impulse_model.md)
- **Event:** an M5 candle with range ≥ X × the previous day's median and body ≥ 60%.
- **Raw results:**
  - Fading it (REV): negative everywhere.
  - Continuation (CONT): gross +0.02 to +0.03R, net negative. Only X = 6 is slightly positive (+0.06 / +0.05, t < 1.5).
- **CONT + walk-forward model** (v1.2 method):

  | selection | OOS 2019–22 | VALID 2023–26 |
  |---|---|---|
  | top 10% | +0.016R | +0.058R |
  | top 5% | −0.015R | +0.134R |

  Not consistent; the model does not lift it in OOS. Daily correlation with v1.2 is low (0.08–0.20). **Failed.**
- **User decision (2026-11-23):** gold's regime changed after 2019–22 (Covid, ~3× volatility), so judge Layer B on 2023–26.
  - The top-5% variant (stop 2×H1 ATR, exit after 240 min / news / 16:55 NY) is kept as a **recent-regime candidate**: VALID +0.134R, t 2.7, ~0.3 trades/day.
  - **Caveat:** choosing the judging period after seeing results is what failed for silver.
  - **Final verdict = a one-shot, pre-registered 2026 test** (to be run on the user's go-ahead).

### Layer B — 2026 one-shot test (reports/lockbox_layerB.md), 2026-11-23
- **Pre-registered:** PASS = avg R > 0 and max drawdown no worse than −17R.
- **Result: FAIL.**
  - 68 trades (0.32/day), **−0.091R per trade**, −6.2R total, max drawdown −7.4R, t −1.3.
  - Only 3 of 11 months positive.
  - The model's picks did worse than all impulses unfiltered (−0.019R).
- The recent-regime view did not hold up. **Layer B is rejected**, and its 2026 test is used.

### Layer C — VWAP stretch mean reversion (reports/layer_c_vwap.md)
- **Setup:** fade toward the session VWAP (anchored at the 18:00 NY reopen) when |close − VWAP| ≥ Z×H1 ATR. TP at the VWAP, stop k×ATR, time exit.
- **All day:** gross ≈ 0, net negative.
- **Asia hours only:** a small positive gross edge in both periods (+0.04 to +0.15R).
- **Real book** (up to 3 positions, with or without a small walk-forward model): ≈ 0 (−0.04 to +0.03R) in both periods.
- **Failed:** the edge is too small for the costs.

### Layer D — volatility squeeze (reports/layer_d_squeeze.md)
- **Setup:** M15 Bollinger inside Keltner for ≥ L bars arms a box; trade the first M1 close beyond it.
- **First version looked excellent:** model top 10–20% gave +0.16 to +0.24R in BOTH periods, t ≈ 4–5, with near-zero correlation to v1.2.
  - **It was a look-ahead artifact.** The box/run end was defined with the NEXT M15 bar, which closes after the breakout. That silently dropped breakouts that fizzled, i.e. failed breaks where the squeeze continued.
- **Causal rebuild:** each M1 bar sees only completed M15 bars, and the box is armed while the run is live and for 180 min after it ends.
  - Raw net: −0.16 to +0.02R.
  - Model book: ≈ 0 in both periods.
- **Failed.**
- **Lesson:** any event that depends on a higher-timeframe "state ended" condition must be built from completed bars only. Layers B and C and v1.2 were re-checked for the same issue and are causal: B's M5 candle is used after it closes, C's VWAP is cumulative to the signal bar, and v1.2/ORB have perturbation tests.

## ICT / SMC DEFINITIONS STUDY (reports/smc_definitions.md), 2026-11-23
- **User's idea:** don't hunt for a rare strict setup; find which way of DEFINING sweep / BOS / CHoCH / OB / FVG reflects what the market does.
- **Code:** `tsr/smc.py`, with causal tests in tests/test_smc.py. Swings are known only n bars after the pivot.
- **Variants:** M5/M15, swing n = 2/3/5. BOS/CHoCH by close vs wick, with/without displacement ≥ 1 ATR. Sweeps by same-bar vs ≤3-bar reclaim, any vs 0.1–1 ATR penetration, any swing vs equal highs/lows. OB (range/body) and FVG retests after displacement breaks.
- **Yardstick:** trade the predicted direction with a symmetric bracket (stop 1×H1 ATR, TP 1R, ≤240 min). Random ≈ 0 gross.
- **Results (gross, before costs), about 170 definition × period cells:**
  - **Almost everything ≈ 0** (−0.04 to +0.07R). No definition reaches significance; the best t is ≈ 1.7.
  - **Sweeps:** the best and most consistent family member is the classic ICT liquidity sweep: **equal highs/lows, wick through by 0.1–1 ATR, close back inside on the same candle**. M15 n2 gives +0.037 / +0.028R (0.38/day); M5 n2 gives +0.017 / +0.046R (≈1/day). Sweeps of ordinary swings ≈ 0.
  - **BOS:** best is **wick through + displacement candle ≥ 1 ATR**, M15 n5: +0.026 / +0.020R (0.8/day). Plain close-BOS ≈ +0.01R.
  - **CHoCH:** ≈ 0 under every definition. A "change of character" carries no directional information here.
  - **OB / FVG retests:** ≈ 0 or negative. FVG after BOS was +0.035 in OOS but −0.022 in VALID, consistent with the pullback finding that strong breaks don't come back.
- **Net of costs** (≈0.05–0.11R per trade at a 1 ATR stop): every definition is negative.
- **Answer to the user's question:** if you use SMC terms, the definitions that carry (a little) information are:
  - Sweep = equal highs/lows taken by a wick and closed back inside on the same candle, with moderate penetration.
  - BOS = displacement candle through the swing.
  - CHoCH, OB and FVG as usually drawn add nothing measurable on gold.

## ICT FULL ENTRY MODEL — sweep → CHoCH → FVG → limit entry (reports/ict_combo.md), 2026-11-23
- **Sequence** (`tsr/ict.py`, causal test in tests/test_smc.py), on M5:
  1. Sweep of liquidity with a close back inside.
  2. Within 1h/3h, a close through the last swing that held price, before the sweep extreme is retaken.
  3. The last FVG in that displacement leg.
  4. A limit entry at the FVG edge or CE (midpoint), valid 1h.
  5. Stop beyond the sweep extreme (+0.1 ATR, min 0.25 ATR); target 2R / 3R / day end; news and 16:55 exits.
  - Kill-zone filter tested on/off.
- **72 variants by liquidity source:**

  | source | net R (OOS / VALID) | notes |
  |---|---|---|
  | **any swing** | −0.13 to −0.22R everywhere | gross ≈ 0; ~1 setup/day |
  | **equal highs/lows** | gross +0.05 / +0.18R | only 0.02–0.08 trades/day (15–66 trades per period); the big VALID cells are noise on tiny samples |
  | **session liquidity** (PDH/PDL, Asia high/low, i.e. the "Judas swing") | best 3h/CE/day-end: −0.017 / +0.101R (≈0.13/day) | not consistent |

- **AI ranking on the pooled setups:** ≈ 0 or negative at top 30% and 15%, in both periods.
- **Costs:** ICT stops are tight (0.5–1 H1 ATR), so costs are ~0.1–0.2R per trade, which the small gross edge cannot cover.
- **Verdict:** the ICT entry model as defined does not have a tradable edge on gold at FxPro costs. **Failed.**

## SMC / ICT AS PURE DIRECTION PREDICTION (no trade rules) (reports/smc_direction.md), 2026-11-23
- **User's question:** are ICT trades failing only because of tight stops, even though the direction is right ("hits SL, then goes to TP")?
- **Tool:** `tsr/excursion.py` measures, per signal and in H1 ATR units:
  - drift in the predicted direction (minus gold's own drift) at 15m–1 day
  - share of times right
  - which comes first, +X or −X (X = 1/2/3 ATR, up to 2 days)
  - time to +X
  - adverse excursion (MAE) suffered before +X
- **Benchmarks:** random entries (same hours, random side) and the v1.2 picks.

  | signal | +1 ATR before −1 ATR | +2 before −2 |
  |---|---|---|
  | random | 50.2% | 50.6% |
  | **v1.2 picks** | **55.4%** | **57.1%** |
  | best SMC: equal-H/L sweep | 52.8% | 50.4% |
  | other SMC signals | 49–51% | |
  | ICT full model, swing liquidity | 48% | (worse than random) |
  | ICT full model, session liquidity | 56.5% (2019–22) → 46% (2023–26) | |

  - **v1.2:** 4h drift +0.18 ATR (t 4.2), right 55% at 1h/4h/1d, stable in both periods.
  - **ICT full model, swing liquidity:** 4h drift −0.06 ATR.
  - **ICT full model, session liquidity:** flips between periods.
- **Time and heat:**
  - Random and all SMC signals reach +1 ATR within 2 days ~82–83% of the time (median ≈ 4h) after a median adverse move of ≈ 0.7 ATR (p75 ≈ 1.6).
  - v1.2 picks get there faster (191 min) with less heat (median MAE 0.58, p75 1.31).
- **Answer:**
  - The SMC/ICT signals do not predict direction even with no stop at all. Price goes +X and −X equally often after them, exactly like random.
  - "Hit my SL then went to TP" also happens with random entries: price usually wanders ~0.7 ATR against you and still reaches +1 ATR in either direction. That is why it feels convincing in hindsight.
  - Tight stops are not the cause; there is no directional information to begin with.

## NEW GOLD IDEAS — direction screens first (reports/screen_gold_ideas.md), 2026-11-23
- **Pass bar:** +1 ATR before −1 ATR clearly > 0.50 and positive drift in both periods. For reference, v1.2 picks are 0.547 / 0.565 and random is 0.50.

  | idea | +1 before −1 (OOS / VALID) | verdict |
  |---|---|---|
  | Failed-breakout trap (break closes back inside within 5/15/30m → reverse) | 0.495–0.50 | random; **dropped** |
  | Volume profile 80% rule (back inside prior value → other edge) | 0.496 / 0.488 | slightly worse than random; **dropped** |
  | Volume profile, prior POC bounce | 0.525 / 0.510 (+2 before −2: 0.55 → 0.497) | unstable; **dropped** |
  | **VP-ACC** (2 consecutive M30 closes outside the prior day's value area → continue) | **0.529 / 0.524** | passed (see below) |

  - VP-ACC also has +2 before −2 of 0.517 / 0.524, 1-day drift +0.13 / +0.27 ATR, less heat than random (0.65 vs 0.71 ATR), and ≈1.1 signals/day. **Passed the screen.**

### VP-ACC as a trade (reports/layer_vp_acc.md)
- **Raw:** ≈ 0 net.
- **With the model,** top 25% at stop 2×H1 ATR and no TP: **+0.061 / +0.044R** (t 0.9 / 0.75), ~0.3 trades/day, max drawdown −9 / −14R.
- Daily correlation with v1.2: 0.15.
- **Weak candidate:** positive in both periods but not significant; costs eat most of the 52.5% direction edge.

### Idea 2 — gold multi-day Donchian (reports/gold_swing.md)
- **Swap:** GOLD swap_mode 2 (money), long ≈ −$0.69/oz/night (~6.3%/yr), short ≈ +1.6%/yr. Modelled with apply_swap.
- **Long-only:** **24/24 configs positive in both periods** (mean +0.19 / +0.26R per trade), ~10–15 trades/yr. Daily correlation with v1.2 ≈ 0.07.
  - Best on OOS (N55, hold 15d, stop 2×D1 ATR, SMA50>200 regime): +0.55 / +0.47R per trade, 4.7 / 7.2R per year, max drawdown −3.8 / −6.0R.
- **Excess vs "long every day" is small:** +0.09 (OOS) / +0.02 (VALID). It is largely "trend-filtered long gold": big gains in strong up-years (2019, 2020, 2024, 2025), small losses in flat/choppy years (2016, 2017, 2021, 2023: −1 to −7R).
- **Long+short:** shorts lose in both periods (gold uptrend).
- **Candidate:** a slow diversifier whose payoff depends on gold trending. A 2026 one-shot test (gold fell from ~$4450 to ~$4090 over the lockbox) would show its behaviour in a non-bull year.

## VOLUME PROFILE — richer definitions (reports/vp_screen.md, layer_vp_acc2.md), 2026-11-23
- **User's question:** maybe we used volume profile the wrong way?
- **New toolkit:** `tsr/profile.py`, built from completed days only, with composite profiles P1 / P3 / P5 (prior 1/3/5 days).
- **Direction screen of ~20 definitions** (+1 ATR before −1 ATR, OOS / VALID; random 0.50, v1.2 0.55):

  | definition | result | verdict |
  |---|---|---|
  | **Acceptance outside value** | stronger with longer acceptance and composite profiles: P3 k3 (3 consecutive M30 closes outside the 3-day value area) 0.536 / 0.525, MAE 0.63 / 0.68 (less heat than random) | the **only family that works** |
  | Open-drive at LDN/NY | ≈ 0.51–0.53 | weak |
  | Value migration | ≈ 0.50 | random |
  | LVN transit | ≈ 0.50 | random |
  | Open-inside value-edge fade | flips between periods | unstable |
  | **Naked POC as a magnet** | **wrong**: 0.42–0.49, price tends to move AWAY from a nearby untouched POC (it is "naked" because price trended away) | inverted reading is post-hoc, not tested further |

- **Acceptance as a trade** (stop 2×H1 ATR, no TP, model top 25%, book up to 3):

  | definition | net R (OOS / VALID) | t | other |
  |---|---|---|---|
  | **P3 k3** | **+0.115 / +0.073R** | 1.8 / 1.2 | max drawdown −6.4 / −12.9R, ~0.22–0.34/day |
  | P1 k3 | +0.081 / +0.101R | 1.2 / 1.6 | |
  | P5 k3 | +0.142 / +0.054R | | |

  - Most neighbouring variants (P1/P3/P5 × k2/k3 × top 25–50%) are positive in both periods, which is a robustness sign.
  - Daily correlation with v1.2: 0.03–0.14.
- **Verdict:** **candidate "VP-ACC v2"** = 3-day composite value area, 3 consecutive M30 closes outside, model top 25%, stop 2×H1 ATR, no TP, news / 16:55 exits, up to 3 positions. Better than the first definition (+0.061 / +0.044). Not yet significant on its own; needs the one-shot 2026 test.

## BATCH 2 of new gold ideas — direction screen (reports/screen_batch2.md), 2026-11-23
+1 ATR before −1 ATR, OOS / VALID; random 0.50, v1.2 0.55.

| idea | result | verdict |
|---|---|---|
| **NR7 → next-day breakout** (Crabel) | **0.631 / 0.605**; MAE before +1 ≈ 0.41–0.47 ATR (random 0.71) | **strongest single signal found so far**, but only ~0.14/day |
| Inside day → next-day breakout | 0.522 / 0.591 | |
| Asia→London continuation (≥ 0.5 D-ATR) | 0.547 / 0.545 | consistent, but only ~0.09/day |
| Multi-timeframe alignment at LDN/NY open | ≈ 0.50–0.52 | random |
| SMT divergence gold vs silver (ICT) | 0.48–0.50 | random |
| MA pullback in trend | ≈ 0.50 | random |
| Wyckoff climax | inconsistent | |
| London→NY continuation | inconsistent | |

### Compression breakout as a trade (reports/layer_compression.md)
- **No TP, close at day end:** NR7 gives +0.18 / +0.09R (t 1.3 / 0.6), noisy year to year.
- **With a bracket matching the screen,** **NR7, SL 1×H1 ATR, TP 1R, close at day end / before news:**

  | | OOS 2019–22 | VALID 2023–26 |
  |---|---|---|
  | net R | **+0.095R** (t 1.2) | **+0.170R** (t 1.9) |
  | win rate | 56% | 60% |
  | max drawdown | −4.7R | −5.6R |

  - **Every year 2019–2025 is positive** (+1.7 to +8.3R).
  - ~0.7 trades/week; daily correlation with v1.2 is 0.08.
  - The TP 1.5R / 48h variant gives +0.20 / +0.14R (2023 ≈ 0).
- Inside-day and NR7∪inside are weaker; inside alone is negative in OOS.
- **Candidate "NR7-BO":** NR7 day → next day's first M1 close beyond its high/low; SL 1×H1 ATR, TP 1R, exit by 16:55 NY / 5 min before USD high news.

## BATCH 3 — direction screen (reports/screen_batch3.md) + trades (reports/layer_batch3.md), 2026-11-23
- **Screen:** +1 ATR before −1 ATR, OOS / VALID.

  | idea | result | verdict |
  |---|---|---|
  | **NR7-ID** (NR7 + inside day) | **0.692 / 0.750**; MAE 0.28–0.43 ATR | strong, ~0.3/week |
  | **Narrow week** (NR4 weekly) → break of last week's range | 0.653 / 0.559; +2 before −2: 0.653 / 0.735 | strong, ~0.2/week |
  | Wide-range day → continue | 0.574 / 0.541 | |
  | Volatility contraction (ATR5/ATR20 ≤ 0.75) | 0.581 / 0.521 | |
  | **H4-NR7 / H1-NR7** | **0.46–0.49** | compression works on DAILY/WEEKLY bars only |
  | Turtle soup (20-day false break → reverse) | 0.45 / 0.46 | false breaks keep going |
  | Close-location continuation | 0.51 / 0.52 | random |
  | Narrow Asia range breakout | 0.50 / 0.53 | random |
  | Two strong days → continue | 0.59 / 0.39 | flips |

- **Trades:**
  - Wide-range and volatility-contraction setups alone are weak or inconsistent.
  - NR7-ID: +0.14 / +0.39R (1R target), but only 52 trades per period.
  - Narrow week with a 1.5R target over 48h: +0.24 / +0.37R, but 2022 was −8.8R and the trades are few.
  - **COMPRESS = NR7 ∪ NWEEK ∪ VOLC breakouts** (first per day), **SL 1×H1 ATR, TP 1.5R, hold ≤ 48h (with swap):**

    | | OOS 2019–22 | VALID 2023–26 |
    |---|---|---|
    | net R | **+0.146R** (t 1.8) | **+0.151R** (t 1.6) |
    | R per year | 8.6R | 8.8R |
    | max drawdown | −10.5R | −9.3R |

    - **Every year 2019–2025 is positive** (+3.7 to +14R).
    - ~1.1 trades/week; **daily correlation with v1.2 ≈ 0.03**.

## BATCH 4 — intraday / scalping ideas (reports/screen_batch4.md), 2026-11-23
- **New scalp target:** the screen tool now also measures 0.5 ATR (≈ $6 today, close to the user's 60-point scalps).
- **All 8 ideas ≈ random** (scalp +0.5 before −0.5 between 0.45 and 0.54 in the worse period):

  | idea | scalp result | intraday result (+1 before −1) |
  |---|---|---|
  | NY first-hour momentum | 0.518 / 0.543 | 0.48 / 0.53 |
  | COMEX opening drive | 0.514 / 0.529 | |
  | London / NY opening drives | ≤ 0.50 | |
  | VWAP pullback in trend | ≈ 0.50 | |
  | Volume-confirmed M5 breakout | 0.497 / 0.519 | |
  | 30-min momentum | ≈ 0.49 | |
  | London fix reversal | ≈ 0.50 | |
  | Close drift | ≈ 0.50 | |
  | $5/$10 micro round levels | ≈ 0.50 | |

- **Only the v1.2 picks show a scalp edge:** +0.5 before −0.5 = 0.548 / 0.551, reached in a median 53–56 min with only 0.32–0.35 ATR of heat. So the only intraday edge found on gold so far is the model-ranked level breaks. Simple intraday price-action rules are ≈ random.
- **Note:** two existing candidates already trade intraday (entry and exit the same day):
  - VP-ACC v2 (M30 acceptance).
  - COMPRESS-BO day variant (+0.165 / +0.089R at TP 1.5R, closes by 16:55 NY).

### Batch 4 events pooled + walk-forward model (the v1.2 method) (reports/intraday_pool_model.md)
- **Pool:** 57k events (≈ 20/day); the model mostly picks $10 round breaks, 30-min momentum, volume breakouts and VWAP pullbacks.
- **Results** (OOS 2019–22 / VALID 2023–26):

  | profile | selection | net R | t |
  |---|---|---|---|
  | INTRADAY (v1.2 exits) | top 10% | −0.039 / +0.031R | |
  | INTRADAY | top 5% | −0.046 / +0.112R | |
  | INTRADAY | **top 2%** | **+0.069 / +0.243R** | 1.1 / 3.0 |
  | SCALP (1:1, ≤ 2h) | top 2% | −0.06 / +0.10R | |
  | SCALP | any | negative in OOS | |

  - INTRADAY top 2%: ~0.36 / 0.15 trades/day, max drawdown −20 / −7.5R.
- Daily correlation with v1.2: 0.15–0.21.
- **Verdict:** only the deepest tail (INTRADAY top 2%) is positive in both periods, and its OOS is weak. This is the same "weak OOS, strong VALID" pattern that failed before (Layer B). At most a **weak candidate** ("INTRA-POOL top 2%"); there is a multiple-testing risk (4 selection depths × 2 exit profiles).

## 2026 ONE-SHOT TESTS OF THE FOUR CANDIDATES (reports/lockbox_candidates.md), 2026-11-23
- Pre-registered: PASS = avg R > 0 and max drawdown within ≈1.5× the dev worst.
- Gold fell from ~$4450 to ~$4090 over the period.
- All four tests are now used (data/lockbox/USED_cand_*.json).

| candidate | verdict | trades | avg R | total | max DD | dev avg R | notes |
|---|---|---|---|---|---|---|---|
| **COMPRESS-BO** | **PASS** | 54 | +0.058R | +3.1R | −6.0R | +0.15R | 6 of 10 months ≥ 0; much weaker than dev, t 0.34 |
| **VP-ACC v2** | **PASS (barely)** | 71 | +0.023R | +1.7R | −10.4R | | t 0.19; ≈ breakeven |
| **GOLD SWING** | PASS (uninformative) | 4 | | +0.15R | | | Sat out a non-bull year as designed: did not lose, proved nothing |
| **INTRA-POOL top 2%** | **FAIL** | 387 | −0.037R | −14.5R | **−43.6R** (limit −30R) | | the threshold let in ~1.8 trades/day; rejected |

- **Reading:** the two intraday-capable candidates survived 2026 but with much smaller edges than in development, so they are positive but not convincing on their own. Together with the very low correlation to v1.2, they may still add diversification at reduced size. That is a decision for the user.
- **Decision (user, 2026-11-23): keep v1.2 alone.** No extra layers are added. COMPRESS-BO and VP-ACC v2 stay documented as tested-but-not-adopted. INTRA-POOL is rejected.

## NASDAQ 100 — v1.2 method (reports/nasdaq_v12.md, nasdaq_tune.md), 2026-11-23
- **Data:** FxPro #USNDAQ100 CFD, M1 from 2016-03, ~23h/day with the 17:00 NY break. Spread 1.5–2 points. Cost model: spread ×1.5, no commission. Round levels ≈1% of price.
- **Cost vs movement:** spread / H1 ATR is **2.3–4.1% since 2018**, close to gold (1–2%) and far from silver / FX / BTC (10–27%).
- **Raw level breaks:** random (+1 before −1 ≈ 0.505); gross ≈ +0.02 / −0.01R.
- **Gold model transferred:** fails (−0.02 / −0.10R per unit risk). Each market needs its own model.
- **Nasdaq's own walk-forward model:**
  - Top 5% screen: **0.566 / 0.552** (+1 before −1), similar to gold v1.2.
  - v1.2 rules: +0.067 / +0.088R per unit risk.
- **Tuning on OOS 2019–22** (selection depth × max positions × session × sizing). **Best: top 2%, up to 3 positions, all hours, flat 1R:**

  | | OOS 2019–22 | VALID 2023–26 |
  |---|---|---|
  | R per unit risk | **+0.149** (t 2.85) | **+0.175** (t 2.72) |
  | R per year | 14.4R | 6.8R |
  | max drawdown | −13.3R | −4.4R |
  | trades per day | 0.37 | 0.15 (fewer: the score distribution shifted) |

  - Yearly (2× sizing view): 2019 +56, **2020 −11**, 2021 +48, 2022 +22, 2023 +12, 2024 +20, 2025 +9.
  - US-hours-only and deeper selections (10–20%) are worse.
- **Candidate "NQ v1":** all Nasdaq level breaks → own model top 2% → stop 1.5×H1 ATR, no TP, close 5 min before USD high news / 16:55 NY, up to 3 positions, 1R each. Nasdaq lockbox (2026) is clean.
- **Pre-lockbox improvement round** (user agreed: three bounded steps, chosen on OOS):
  1. **Exits** (reports/nasdaq_exits.md), same entries:

     | setting | OOS / VALID | verdict |
     |---|---|---|
     | stop 1.0×H1 ATR | +0.22 / +0.27R | **tighter stops are better**, unlike gold |
     | stop 1.5×H1 ATR | +0.15 / +0.21R | |
     | stop 2.0×H1 ATR | +0.09 / +0.17R | |
     | close before news vs hold through it | mixed | keep closing before news |
     | **best: stop 1×ATR, TP 3R, news exit** | **+0.244 / +0.257R** (t 3.65 / 2.72) | every year 2019–25 positive |

  2. **Nasdaq-specific features** (reports/nasdaq_features.md):
     - The first run was impossible (+1.36R, t ≈ 17). **Cause: a look-ahead leak.** The "after 09:30" test used the clock hour, so evening signals (18:00–24:00 NY, the same trading day) saw the NEXT morning's opening gap. Fixed by using session minutes (09:30 = 930 min after the reopen).
     - After the fix, cash-session features (minutes from the cash open, overnight move, opening gap), DXY and NQ-vs-SPX strength **do not help**.
     - Labelling the model with the final exits ranks worse (+0.095 / +0.05R) than the v1.2 label.
  3. **Classic Nasdaq setups screened** (reports/screen_nasdaq.md):

     | setup | +1 before −1 | verdict |
     |---|---|---|
     | **COMPRESS** | **0.58 / 0.58** | the same phenomenon as on gold; but as a trade (reports/nasdaq_compress.md) only +0.02 to +0.04R, eaten by spread and ~8.5%/yr long swap |
     | NR7 / NR7-ID | 0.58–0.71 | |
     | 09:30 opening drive | 0.53 | weak |
     | 09:30 ORB (5 / 15 min) | 0.50 | random |
     | gap & go, gap fill | | inconsistent |
     | VP-ACC | 0.52 / 0.51 | weak |

- **Frozen: NQ v1.1** (docs/SYSTEM_SPEC_NQ.md) = v1.2-label own model top 2% + stop 1×H1 ATR, TP 3R, news / 16:55 exits, ≤3 positions.

### NASDAQ LOCKBOX — NQ v1.1 one-shot (reports/lockbox_nq_v11.md), 2026-11-23
- **Pre-registered:** PASS = avg R > 0 and max drawdown no worse than −20R.
- **Result: FAIL.**
  - **31 trades** (0.6/week, fewer than the dev 1–2/week), **−0.073R per trade**, −2.3R total.
  - Max drawdown −7.4R, within the limit.
  - Win rate 39%, and only 1 trade (3%) reached the 3R target.
  - 4 of 10 months positive. January 2026 alone was −4.1R (0 of 5 won).
- **Context:**
  - With only 31 trades the standard error is ≈ ±0.22R, so −0.07 is ≈ 1.5 SE below the dev estimate (+0.25). That is weak evidence on its own, but the pre-registered rule is binding.
  - All 2026 Nasdaq breaks without the model averaged −0.02R.
- **Verdict:** NQ v1.1 is **not adopted**. The Nasdaq lockbox is used. Any further Nasdaq judgement can only come from live / demo forward trading.

## "TRADE THE OPPOSITE OF PREDICTED LOSERS" (reports/reverse_losers.md), 2026-11-23
- **User's question:** learn why breaks lose and trade the opposite.
- **Method:** use the v1.2 walk-forward scores. The bottom-ranked breaks are the predicted losers. Reverse them at the same entry time, with the same exits (stop 1.5×H1 ATR, no TP, news / 16:55) and costs.
- **Results** (OOS 2019–22 / VALID 2023–26):

  | group | own direction, gross | own direction, net | reversed, net |
  |---|---|---|---|
  | all breaks | ≈ 0 | | −0.056 / −0.032R (costs twice) |
  | bottom 20% | | | −0.06 / +0.04R |
  | bottom 10% | | | −0.03 / +0.06R |
  | **bottom 5%** | −0.21 / −0.10R | −0.30 / −0.14R | **+0.072 / +0.064R** (t 1.65 / 0.74), book ≈ 8.7R/yr both periods |
  | bottom 2% | | −0.35 / −0.18R | +0.215 / +0.054R (t 3.0 / 0.5) |
  | top 5% (v1.2 picks), as a check | | | −0.195 / −0.169R |

  - The worst breaks do lose MORE than their costs, which is the precondition for reversing to work.
- **Why the model expects a loss** (SHAP-style contributions):
  - the break goes against the previous day's candle (prev_day_ret −0.43 vs +0.45 for the top picks)
  - it goes against the H4 EMA slope (−0.66 vs +0.75) and is below the H1 trend
  - it happens in Asia hours (~01:00 NY vs ~10:20 NY for the top picks)
  - it comes after an already extended 4h move (mom_240 0.86 vs −0.10)
  - it has a lot of "room" (no nearby level)
  - In short: **counter-trend breaks in quiet hours after an extended move.** Reversing them = joining the higher-timeframe trend.
- **Verdict:** a weak but real effect. Only the extreme tail (bottom 2–5%) clears the double cost, and only modestly in 2023–26. The gold holdouts are used, so this could only be judged by demo forward trading. **Not adopted.**
- **Overlap check** (reports/layer_overlap.md; the user asked to add it as a trial layer if independent):

  | | REV5 (reversed bottom 5%) | COMPRESS (for comparison) |
  |---|---|---|
  | daily correlation with v1.2 (OOS / VALID) | **0.43 / 0.24** | 0.04 / 0.01 |
  | trades on the same day as v1.2 | 44–55% | |
  | starts while v1.2 holds the same direction | 15–19% | |

  Adding each at 0.5R to v1.2 (OOS / VALID):

  | book | R per year | max drawdown | return ÷ max DD |
  |---|---|---|---|
  | v1.2 alone | 59.6 / 46.9 | −31.7 / −18.5 | 7.5 / 7.6 |
  | **+ REV5** | +4 | **−49.3 / −28.1** | **5.2 / 5.5** |
  | + COMPRESS | +4.3 | slightly lower | **8.6 / 8.7** |

  - **REV5 is a weaker copy of v1.2's trend logic:** it adds risk faster than return. **Rejected as a layer.**
  - **COMPRESS is the only candidate that is independent and improves return ÷ drawdown.**
- **Decision (user, 2026-11-23):** add **COMPRESS-BO as a demo-only trial layer at 0.5R** with a pre-set kill/keep rule (docs/SYSTEM_SPEC_COMPRESS.md):
  - suspend at a −16R layer drawdown
  - review at 50 trades
  - promote or remove at 100 trades

  v1.2 remains the only validated system.

## HOW MUCH WILL GOLD MOVE TODAY? (volatility, not direction) (reports/vol_forecast.md), 2026-11-23
- **Setup:** decision at 01:59 NY. Target = rest-of-day range (02:00–16:54 NY) ÷ daily ATR, i.e. how much the day moves beyond what ATR already says. Walk-forward by year.
- **Results** (OOS / VALID):

  | forecast | correlation | R² beyond "today ≈ ATR" | AUC for "big day" (top 30%) |
  |---|---|---|---|
  | yesterday's range | ≈ 0 | | |
  | Asia range | 0.15–0.22 | | |
  | **ridge regression on the daily features** | **0.34 / 0.36** | **11–13%** | **0.65 / 0.64** |
  | LightGBM | 0.26 / 0.35 | 4–10% | 0.62 / 0.64 |

  - The daily ATR already captures most of the volatility level (volatility clustering); the model adds a modest but stable 11–13% on top.
- **In practice (VALID):** AI-forecast "very quiet" days moved a median **$22 (0.67 ATR)**, "very active" days **$38 (0.97 ATR)**, about **1.7× apart**.
- **Drivers:**
  - intraday vs daily volatility (H1 ATR ÷ D1 ATR)
  - the Asia range so far
  - **a big USD release scheduled today** (NFP / CPI / FOMC)
  - yesterday's range
  - the number of USD events today
- **Use:** volatility is predictable, direction is not (Phase 4: direction AUC 0.52). Phase 4 already showed that using a trend-day forecast to filter or size v1.2 did not improve it consistently. The practical value is **context and risk**: show the expected range in each signal, warn on very-active / big-news days, and set realistic targets. It is not a new source of trades.

## MULTI-TIMEFRAME TREND SYSTEM (user idea) (reports/mtf_screen.md), 2026-11-23
- **Design:** H4 trend (swing structure HH+HL / LH+LL, or EMA20 slope) → H1 levels (last swing H/L, previous-day H/L, H1 **trend lines** through the last two rising lows / falling highs) → M15 entry.
  - Confirmed **bounce:** touch within 0.1 ATR, then close back on the trend side in the trend's colour.
  - Confirmed **break:** M15 close through the level with the trend.
  - Trend-line break followed.
  - Contrast rows run the same patterns against the trend.
- **Result** (+1 before −1, OOS / VALID):

  | variant | result |
  |---|---|
  | **with the trend** | **0.50–0.54**; best bounce PD H/L (EMA) 0.511 / 0.539, bounce H1 trend line (EMA) 0.514 / 0.511, break H1 swing (EMA) 0.516 / 0.506 |
  | **against the trend** | **0.45–0.50**, consistently worse than random |
  | trend lines (bounce or break) | ≈ 0.50 |
  | for reference: v1.2 picks | 0.547 / 0.565 |

  - EMA-slope trend beats swing structure.
- **Reading:**
  - **The trend filter is real:** with-trend beats against-trend by ~2–5 points in both periods. That matches v1.2's top features and the "reverse losers" analysis.
  - **But as hand-written rules the edge is only ~51–52%**, too small for costs.
  - v1.2 is effectively an optimised version of this same idea: HTF trend as features, D/W/H4 levels, M1 close entry, with the model weighting it all, which is why it reaches 55%.
- **Verdict:** no new layer. The MTF logic is confirmed as the reason v1.2 works, not as a separate system.

## CANDIDATES awaiting one-shot 2026 tests (now tested — see above) (user: collect more before testing)
1. **VP-ACC v2:** 3-day composite value area, 3×M30 acceptance, model top 25% (+0.115 / +0.073R).
2. **COMPRESS-BO** (replaces NR7-BO, which it contains): NR7 / narrow-week / volatility-contraction breakouts, SL 1×H1 ATR, TP 1.5R, ≤48h (+0.146 / +0.151R, every year positive).
3. **Gold Donchian long swing:** N55, hold 15d (+0.55 / +0.47R per trade; mostly drift).
4. *(weak)* **INTRA-POOL top 2%:** batch-4 intraday events + model, v1.2 exits (+0.069 / +0.243R; weak OOS).

## Open ideas, by expected value
1. Exits and management for the ranked trades: TP/SL ratio, breakeven, trailing, partials. Use MFE/MAE of the top-ranked trades.
2. Missing drivers: DXY, US yields, and an economic calendar (news blackout / surprise).
3. Deduplicate simultaneous correlated breaks (H4 dominates the count).
4. Model expected R directly instead of win/loss.

## ICT entry model with hindsight vs honest (2026-11-23) — reports/ict_hindsight.md
Question from the user: how many trades would the ICT combo (sweep → CHoCH → FVG → limit at FVG mid, SL beyond sweep, TP 2R) win if we "cheat" with hindsight?
- HONEST (swings known after 2 confirming M5 bars): 2,169 filled trades 2019–2025 (SWING+EQUAL+SESSION), win rate 32–37%, avg −0.06 to −0.21R. Losing.
- PEEK 1 bar (swing known one bar early): no change (win 32–37%). The confirmation lag is NOT why it loses.
- PEEK 2 bars (swing known at its own bar): setups almost vanish (SWING 3,463 → 34) because the sweep candle itself becomes the newest swing high/low — on a finished chart the sweep wick IS the swing. Artifact, not a result.
- FINISHED-CHART filter (keep only setups whose sweep extreme turned out to be the top/bottom of ±K M5 bars — what a person sees scrolling back):
  ±30 min → no change; ±1 h → ≈ break-even; ±4 h → 289 trades, 189 winners, win 58–85%, +0.55 to +1.36R; ±1 day → 57 trades, ~82% win.
  Only ~13% of honest trades are such "obvious" turning points, and they cannot be identified in real time.
  Even with perfect hindsight, ~2/3 of those setups never fill (price leaves without returning to the FVG).
- Verdict: the textbook ICT examples are survivorship — the pattern looks great on the turning points you can see afterwards, and loses on the full set you actually trade. `smc.HINDSIGHT` is now an int (bars of look-ahead), default 0.

## Idea 11 — abnormal spread widening (2026-11-23) — reports/spread_signal.md, scripts/spread_signal.py
Spread of each M1 bar vs its causal baseline (median at the same minute-of-day, previous 20 days); spikes ≥1.5/2/3/5×, 30 min apart, news ±15 min excluded (kept as reference group). Dev data 2018 → 2026-01-09.
- Data limit: the MT5 bar spread is one number per minute and in 2023–25 it changes on only 2–9% of bars (stuck at the 0.10 floor). Tick-level spread dynamics are invisible in this data.
- Volatility: spikes are followed by slightly more movement than matched normal bars (same half-hour × prior-15-min range decile): ≥2× → +12% next 15 min / +6% next 60 min; ≥5× (0.24/week) → +31% / +22%. Per year unstable (2020, 2022, 2023 below normal). Weak.
- Direction: none. +0.5 before −0.5 ATR = 0.46–0.53 for momentum and reversal at every threshold; no |t| > 2.2 among 16 direction tests (expected by chance).
- Verdict: no direction edge from bar-level spread; a small, unstable volatility hint. v1.2 already has `spread_rel` as a feature. Only open path: real tick data (bid/ask per tick from MT5 copy_ticks_range) for recent months. Trials counted: 4 thresholds × 2 sides + 1 reference.

## Idea 11 on real ticks (2026-11-24) — reports/tick_spread_signal_mid.md (bid version: _bid.md)
Ticks: FxPro MT5 GOLD, 2025-01-02 → 2026-11-23, 489 days, 277M ticks, stored in data/ticks/GOLD/<day>.parquet (scripts/pull_ticks.py;
needs the terminal to have the ticks cached — after the user's manual request in View → Symbols → Ticks, Python reads them instantly).
- Checked: the MT5 M1 bar `spread` = the MINIMUM spread of the minute (99% exact match), so bar data cannot see short widenings.
- Spreads widen inside a minute (max ≥ 2× min) on only 0.6% of minutes; spikes outside news ≈ 0.3–0.7 per day.
- VOLATILITY — real, on mid-price candles too (not a bid artifact): after a spike the next 15 min range is +40–63% vs matched normal minutes
  (same hour × prior-15-min range tercile), next 60 min +17–37%. Event study: |1-min move| is 1.2–1.7× normal before the spike and
  2–4.7× in the 1–3 minutes after, still ~1.5–2× after 10 min. The spread widens just before/at the start of a burst.
- DIRECTION — none: +0.5 before −0.5 ATR = 0.43–0.57, no |t| > 1.7 over 12 tests (reversal after ≥3× spikes 0.545–0.569, n 58–156: noise level).
- Verdict: spread spikes are a short-term VOLATILITY warning, not a direction signal. Possible uses (untested): no-entry filter for 1–3 min
  after a spike; direction-free OCO breakout (needs the wide spread priced in). Sample covers 2025 (seen) + 2026 (lockbox spent) → hint only.
- Side finding: the account the terminal is logged into now quotes GOLD at 0.30–0.34 typical spread (API bars and ticks, 2025–26),
  while the research M1 CSV (Raw account) shows 0.10–0.17 for the same minutes. Different account type → must confirm which account the
  live service and the real trading use; costs differ by ≈ $0.12–0.20/oz per trade.

## Spread spikes: no-entry filter and OCO breakout (2026-11-24) — reports/spread_filter_oco.md, scripts/spread_filter_oco.py, tsr/ticks.py
Tick period 2025-01-02 → 2026-11-05 (gold lockbox already spent). Spikes = max tick spread ≥ T× causal baseline (not the reopen).
A. No-entry filter (trades whose signal is ≤ K min after a spike):
 - All raw breaks (9,873): after ≥2–3× spikes within 3 min −0.16R (n≈75) vs +0.03 others, but flips sign at K = 1/5 min → noise (t ≈ 1.5).
 - v1.2 picks (447): trades after spikes are BETTER (+0.5–0.6R, win 70–83%, n 7–20) than the rest (+0.18) → the filter would cost ~10R. Rejected.
 - COMPRESS: 0–3 overlapping trades → irrelevant.
B. OCO breakout (buy/sell stop beyond the last 5-min range + 0.05 ATR, stop = other side, TP 1/2R, 15 min life, 60 min max), costs of the
   current account (tick average spread ≈0.33 + commission):
 - Spike ≥1.5–3× no news, TP 2R: gross +0.05–0.10R, net ≈ 0 (−0.005 to +0.014). Control at random minutes: gross +0.05, net −0.07.
   The spike adds ≈ +0.05–0.08R over random, all eaten by costs. Half-box stops lose (cost 0.23–0.30R).
 - Spike ≥3× AT news, TP 2R: net +0.165 (n=100, t ≈ 1.3) — one of 28 OCO rows, news-trading territory (post-news ideas failed before). Hint only.
Verdict: neither use gives a tradable edge. Spread spikes stay a volatility description, nothing to add to v1.2 / COMPRESS.
Trials this idea so far: 16 (bar) + 12 (tick direction) + 54 (filter) + 28 (OCO).

## Invented ideas batch 1 (2026-11-24) — reports/invented_batch1.md (+ .csv), scripts/invented_batch1.py
Rules and the PASS rule fixed before running (discovery 2016–22 |z| ≥ 3 at 0.5 ATR, validation 2023–25 same sign z ≥ 2, every year 2023/24/25 right side).
83 tests: candle alphabet (64 three-letter M15 words), votes vs weight, stairs vs elevator, $5-level fatigue, silence before the move, 2 placebos.
- PASS: 0. Discovery |z| ≥ 3: 1 (word "dDD", z 3.5 → validation 0.506 vs base 0.512, gone). Chance expectation ≈ 0.2+ (overlapping events) → consistent with noise.
- Placebos (prime-minute candle colour, moon phase): 0.50 / 0.50, |z| < 1.2 → the screen is not fooling us at this level.
- Nearest miss: VOTES vs WEIGHT, "votes win" (most of the last 60 M1 candles one colour but the net move ≥ 0.5 ATR the other way → follow the candle majority):
  0.542 (z 2.2, n 722) / validation 0.531 (z 1.0, n 292), edge 2023 +0.08, 2024 +0.02, 2025 0.00. Not a pass; watch-list only (do NOT tune it — that would be data mining).
- Silence (idea 8) definition too strict: 82 events in 7 years → untestable as written.
- Stairs/elevator and level fatigue: ≈ baseline everywhere.
Running trial count for invented ideas: 83.

## Tick spread in the DAILY range forecast (2026-11-24) — reports/vol_spread.md, scripts/vol_spread.py
Base ridge (trained 2016–24) scored on 2025-01 → 2026-11-05: corr 0.435 with the real rest-of-day range (holds up out of sample).
Adding Asia-session tick features (spread level, max spread spike, spike count, quote count; all known at 01:59 NY), walk-forward monthly on 315 days:
corr 0.419 (base recalibrated) → 0.405 (with features); big days caught 0.365 → 0.365. No improvement.
Single features: spread ones ≈ 0.04–0.07 corr; Asia QUOTE COUNT rel 0.16 (0.13 with the base residual) — the only hint, noted, not tuned.
Verdict: spread spikes are a minutes-scale volatility signal; they do not help the once-a-day forecast. Their place is a short-horizon (15–60 min) volatility feature.

## Engine E0 (2026-11-24) — reports/engine_e0.md, src/tsr/engine/events.py, tests/test_engine_events.py
Design v2 (docs/ENGINE_DESIGN.md) after a 3-agent review (improver / defender / judge): architecture kept; rows only for proposed sides,
LEVEL = v1.2 dedupe, threshold = stricter of ≈2.5/day percentile and expected net R ≥ +0.05R, combined-book E2 gate, context-only null,
no tick features, Raw + Standard costs, delay stress, E1a/E1b.
E0: 8 families registered (LEVEL, COMPRESS, IMPULSE, SWEEP, STRUCTURE, FLOW, SESSION, CONTROL). Causality test: events up to a cut are
identical when the future is removed or altered, at 5 cut points (inside an M5 bar, NFP+1 min, pre-close, London-open window, Friday close).
Fixes found by the tests / counts: deterministic ordering; uniform text dtypes; control hash used µs timestamps (pandas index is datetime64[us])
→ fixed to minutes; TICKVOL_SURGE removed (tick counting regime changes by year: p99÷median 7–9× in 2018–19 vs 1.7× in 2024–26).
Counts (dev 2016 → 2026-01-09, NO outcomes): 2,586 days, ≈ 89 event minutes/day, ≈ 99 proposed (minute, side) rows/day before the E1
cool-downs; families disagree on direction in 11% of event minutes; CONTROL 14/day. Biggest: STRUCTURE 23/day, LEVEL 32–39/day, SWEEP 18/day,
IMPULSE 18/day; COMPRESS 0.25/day (94% of its minutes are also LEVEL breaks). 2.5 trades/day ≈ the top 2.5% of rows.
Side note: invented batch-1 placebo A used asi8 // 3.6e12 (µs index) → its "random prime minute per hour" changed only every ~1000 h. Still a valid nonsense placebo.

## Engine E1 (2026-11-24) — reports/engine_e1.md, engine_e1_debug.md, engine_e1_ablation.md
- E1a (engine label + v1.2 rows/features): rows and net R identical to v1.2 (100% matched); trade overlap 89% vs the ≥95% gate → formally FAIL,
  but the gate was impossible: v1.2 against ITSELF with another LightGBM seed overlaps only 80–82% (row bagging), and R per risk moves
  0.167–0.215 (OOS) / 0.116–0.188 (VALID) by seed alone. E1a (0.197 / 0.193 when ordered like v1.2) is inside that band → plumbing OK.
  Gate corrected (documented): E1a passes if overlap ≥ the seed-to-seed overlap and R per risk is inside the seed range.
- E1b (engine features + merged rows) 0.09–0.10 OOS vs v1.2 0.18–0.19 — real, beyond seed noise. Ablation (seeds 0–2, means):
  A v1.2 rows + v1.2 feats 0.182 / 0.168; B MERGED rows + v1.2 feats 0.117 / 0.153; C v1.2 rows + ENGINE feats 0.171 / 0.152; D merged + engine 0.088 / 0.126.
  → merging same-minute events into one row is the damage (v1.2 trades a minute if ANY of its level rows scores high, and trains on all of them);
  the engine features are fine (C ÷ A = 0.94 / 0.90, inside ±10% → E1b PASS for C).
- Design v2.1: ONE ROW PER KEPT EVENT (own strength/level details + the minute's event block, `row_family`, `row_type`); a (minute, side) trades
  if its best row passes (the book keeps the highest score per entry bar and side). Implemented as points.event_rows. Trials used in E1: 4 variants × 3 seeds.

## Engine E2 (2026-11-24) — reports/engine_e2.md, scripts/engine_e2.py — **FAIL** (pre-registered gates)
272,860 event rows (all families, v2.1 rows), 3-seed walk-forward average, threshold stricter-of → 0.4934 (the 2.5/day rule bound; E[R] rule 0.490).
Books at Raw costs (R per risk / ret÷DD):
- v1.2 alone: OOS 0.213 / 7.52; VALID 0.196 / 7.64.
- engine only (0.5R, after dropping v1.2 overlaps/opposites): OOS 0.091 / 1.16 (flat +0.061, t 1.09); VALID 0.168 / 2.31 (flat +0.153, t 1.64).
- v1.2 + engine: OOS ret÷DD 4.35 (< 7.52), VALID 5.60 (< 7.64) → the engine adds return but more drawdown. Daily correlation with v1.2 0.45 (like REV5).
- context-only null (no event block, random minutes matched by hour): OOS 0.183, VALID 0.037 → engine does not clearly beat context alone.
- CONTROL (random-minute) rows chosen by the engine averaged +0.15R (184 trades) — as good as event rows; LEVEL rows left after v1.2 +0.04/+0.06.
- OOS score bands: only the top 1% of rows is clearly positive (+0.25R), 97.5–99% +0.07, 95–97.5% ≈ 0 → 2.5/day reaches into a zero-edge band (as the judge warned).
Gates: combined ret÷DD ✗ ✗; engine-only positive ✓ ✓; beats context null ✗ (OOS) ✓ (VALID); OOS t ≥ 2 ✗. Bootstrap CI includes 0 in both; deflated Sharpe 0.03 / 0.07.
Reading: the edge on gold is in the trend CONTEXT that v1.2 already harvests; extra event types mostly re-select the same trend minutes (corr 0.45) or random minutes in a good context.
Not done (post-hoc, would be data snooping): re-thresholding at the top 1%.
Useful side results for the live service:
- v1.2 at STANDARD costs (≈0.33 spread, no commission), first cost stress of the 2× sizing: OOS 0.182 / ret÷DD 4.23, VALID 0.190 / 7.10 → v1.2 survives the Standard account.
- v1.2 with manual delay: entry +1 bar 0.207 / 0.189, +2 bars 0.201 / 0.185 → a 1–2 minute Telegram delay costs little.

## Engine — exploratory threshold sweep (2026-11-24, user request, ⚠ DATA SNOOPING) — reports/engine_e2_explore.md
Same E2 rows/scores/book, only the cut-off changed (top x% of OOS row scores). Engine at 0.5R next to v1.2 (v1.2 alone ret÷DD 7.52 OOS / 7.64 VALID).
| top % | engine trades/day OOS / VALID | engine flat avg R | combined ret÷DD OOS / VALID |
| 5    | 1.32 / 0.92 | −0.04 / +0.04 | 2.90 / 3.35 |
| 2.5  | 0.69 / 0.48 | +0.07 / +0.16 | 4.62 / 5.31 |
| 1    | 0.30 / 0.20 | +0.12 / +0.14 | 5.91 / 6.15 |
| 0.5  | 0.16 / 0.12 | +0.33 / +0.19 | 7.14 / 7.24 |
| 0.25 | 0.10 / 0.07 | +0.46 / +0.29 | 9.75 / 6.77 |
No cut-off beats v1.2 alone on return ÷ DD in BOTH periods, even after choosing with hindsight. Best case (top 0.5%) adds ≈ +34R / +15R
at ≈ 1 trade a week with about the same ret÷DD. Correlation with v1.2 stays 0.26–0.47. CONTROL rows still selected at top 1% (OOS +0.11, VALID −0.47).
Verdict unchanged: engine not adopted.

## Scalping on v1.2 signals (2026-11-24) — reports/scalp_v12.md, scripts/scalp_v12.py — rules fixed before running
Profit per trade in units of the H1 ATR (A) at the signal, Raw costs, OOS 2019–22 / VALID 2023–25:
- v1.2 as is (SL 1.5A, no TP, to 16:55 / news): +0.250A / +0.265A (t 3.8 / 3.8), every year 2019–25 positive.
- A1 SL 0.5A TP 0.5A 60m: −0.065 / −0.014. A2 SL 0.5A TP 1A 120m: −0.048 / +0.019. A3 SL 1.5A TP 0.5A: −0.044 / +0.028 (win 59–65%).
  A4 SL $8 TP $8 60m: −0.021 / +0.023. All ≈ 0 or negative; Standard costs worse.
- B pullback scalps INSIDE open v1.2 trades (≈ 2 per v1.2 trade): B1 limit at best − 0.5A: −0.071 / −0.026; B2 resumption after a
  0.5A pullback: −0.087 / −0.010. CONTROL (same scalps inside bottom-half breaks): −0.087 / −0.062 and −0.119 / −0.071 → the v1.2
  context makes pullback scalps less bad, not good.
Verdict: no scalp management and no pullback-scalp layer. v1.2's edge is the slow trend-day drift held to the end of the day; cutting it
short or re-entering on pullbacks (often the start of a failed day) loses it. Trials: 4 A variants + 2 B variants + 2 controls, ×2 costs.

## Close on a pullback and flip (2026-11-24, user idea) — reports/flip_v12.md, scripts/flip_v12.py — rules fixed before running
v1.2 trades 2019–2025, profit per ORIGINAL signal in H1-ATR units (Raw; OOS / VALID). v1.2 as is: +0.250 / +0.265.
- Close when price pulls back X·A from the best close after ≥ 1A profit (no flip): X 0.5 → +0.044 / +0.105 (closes ~47–49%); X 1.0 → +0.098 / +0.126.
- + FLIP (opposite trade, stop beyond the original's best price): flip trades win only 24–42% and average −0.16 to −0.40A each;
  totals −0.10 to +0.02 per signal. Standard costs worse.
Verdict: rejected. Closing on pullbacks throws away the trend-day tail (same as Phase 3e trailing), and after a pullback the original
direction resumes more often than it reverses, so the flip fights the trend. Trials: 2 X × (close only + 2 flip exits) × 2 costs.

## Breaks of the day's own high/low + v1.2 by level group (2026-11-24) — reports/intraday_hl_breaks.md
1. v1.2 (top 5% picks, net R; OOS / VALID): ASIA +0.29 / +0.36, PD +0.25 / +0.37, PW +0.25 / +0.19, H4 +0.14 / +0.13, ROUND +0.08 / +0.06.
   The same groups UNFILTERED: −0.06 to +0.05 (≈ random). The edge is the model's selection, not the level type.
2. New: the day's running high/low (≥ 30 / ≥ 120 min old), first close through, raw: +0.5 before −0.5 ATR 0.48–0.52 (random 0.50);
   Template A net −0.09 / +0.01 (30 min), −0.06 / +0.03 (120 min). Raw PD, H4, ASIA breaks: 0.49–0.50, net −0.06 to −0.01. Random minutes: 0.50, −0.04 / −0.01.
Verdict: no raw edge for any level break on gold 2019–25, intraday-formed or not, in the scalp view or the intraday view. Asia's range (formed during the
day) is the best group once the model selects. Day running high/low not added (v1.2 frozen; it overlaps Asia/H4).

## Key Level Rejection (2026-11-24, strategy pasted by the user) — reports/key_level_rejection.md, scripts/key_level_rejection.py
Rules translated before running (levels set each morning: PD, PW, $25/$50 rounds, H1 bounce zones; M15 wick through + close back; stop wick + 0.3 ATR(M15);
half at the midpoint to the opposite level, rest at that level; exit on an M15 close back beyond; day end). 9,037 setups 2019–2025.
Net avg R (Raw; OOS 2019–22 / VALID 2023–25), trades per week:
- base: −0.199 / −0.125 (≈ 24/week, win 30–34%); + H4 trend filter: −0.205 / −0.119; + RSI divergence: −0.139 / −0.054 (≈ 2/week);
  + both: −0.200 / +0.062 (≈ 1.3/week); + both & strength ≥ 2: −0.223 / +0.302 (90 / 62 trades, t −1.9 / +1.4 — sign flips → noise).
- Standard costs a bit worse everywhere. Daily correlation with v1.2 ≈ 0 (−0.04 to +0.11): independent, but losing.
Verdict: rejected — negative in OOS in every variant. Consistent with Phase 2 (fades at levels lose) and the SMC sweep studies. Trials: 5 variants × 2 costs.

## False breaks + model, the mirror of v1.2 (2026-11-24, user idea) — reports/false_break_model.md, scripts/false_break_model.py
Gates = E2's (combined ret÷DD > v1.2 in OOS and VALID, book positive in both, OOS day-t ≥ 2). 3-seed walk-forward, top 5% (2% at 2×), 0.5R next to v1.2.
- FB1 every M1 false break of v1.2's levels (wick through, close back), v1.2 features and exits: 37,535 events, unfiltered −0.061 / −0.027R.
  Model picks: +0.030 / +0.024R (≈ 3/week), day-t 0.56 / 0.37, daily corr with v1.2 0.59 / 0.67 (!), combined ret÷DD 5.77 / 5.10 vs 7.52 / 7.64 → FAIL.
  The model keeps the false breaks that point WITH the trend (a dip below a level that closes back up in an uptrend) — the same days and
  direction as v1.2's breaks.
- FB2 Key Level Rejection setups (M15) + model: unfiltered −0.199 / −0.125 → picks −0.150 / −0.079 (≈ 1.2/week), corr ≈ 0, combined worse → FAIL.
Verdict: rejected. Same lesson as the engine: the model's edge is the trend context; filtering a different event type either re-selects v1.2's
trend days (FB1) or stays negative (FB2). Trials: 2 books × 3 seeds.

## Tiered risk + bad-break re-entries (2026-11-24, user ideas, rules agreed before running) — reports/tiers_and_bad_breaks.md
Book here = one position per (entry bar, side), ≤ 3 open (base OOS 179R / ret÷DD 6.17, VALID 122R / 8.02).
- IDEA 1 (5–10% band added, only while < 2 positions open): the band itself −0.058R OOS / +0.032R VALID.
  At 0.25R: total R 171 / 116 (lower), ret÷DD 5.20 / 8.30; at 0.5R: 162 / 120, ret÷DD 4.15 / 6.95. Standard costs worse → FAIL.
- IDEA 2 check: the model does find stop-prone breaks — stop hit 50% / 52% in its bottom 10% vs 31% / 26% in its top 5%.
  But waiting at that stop level gives nothing: 2A (buy-limit in the break direction at the stop) bottom 10%: −0.060 / −0.005 (TP 1R),
  −0.008 / +0.025 (no TP); bottom 20% −0.027 / −0.074 and +0.026 / −0.101. 2B (stop order against the break there): −0.08 / −0.02,
  −0.06 / +0.02; bottom 20% −0.10 / +0.02, −0.04 / +0.02. All 8 FAIL (combined ret÷DD lower in at least one period).
  Reading: once a bad break reaches its stop, the next move is a coin flip.
Side finding (important for the live service): the official v1.2 book (pipeline.apply_v12 → run_portfolio) can open SEVERAL positions on the
same minute and side when several levels break in that bar (800 OOS trades / 238R vs 718 / 179R with one position per minute). That stacking is
part of the validated v1.2 (lockbox included) → the live engine must reproduce it (one signal per level row, up to 3 open).

## Reverse the worst breaks with a fixed 1:1 target (2026-11-24, user idea) — reports/rev_fixed_target.md
Opposite trade at once on bottom-X% breaks; TP = the break's stop level (1.5 × H1 ATR), SL 1.5 × H1 ATR the other way; vs REV (no TP). 0.5R next to official v1.2.
- bottom 2%, 1:1: +0.077 / +0.149R (win 56% / 58%, ≈ 1.3 / 0.7 per week, day-t 1.15 / 1.43), corr with v1.2 0.27 / 0.19 (lower than REV's 0.43 / 0.32);
  combined ret÷DD 7.69 vs 7.52 (OOS ✓) but 6.45 vs 7.64 (VALID ✗); adds +10.8R / +7.7R. Standard: +0.044 / +0.130. → FAIL (VALID gate), nearest miss.
- bottom 2% REV no TP: +0.18 / +0.07, corr 0.43 / 0.32, combined 7.01 / 6.46 → FAIL. bottom 5%: 1:1 +0.01 / +0.08, REV +0.05 / +0.06 → FAIL.
  bottom 10%: negative OOS → FAIL.
Reading: the fixed target makes the reversal cleaner and less tied to v1.2's trend days, but it is thin (t ≈ 1.2–1.4) and only the extreme 2% tail works.
Chosen among 6 variants after seeing them → at most a shadow (observation-only) signal for forward data. Trials: 3 bands × 2 exits × 2 costs.

## Live signal service built (2026-11-24) — docs/LIVE_SERVICE.md, src/tsr/live/, scripts/run_live.py
Books: V12 (validated), COMPRESS (trial 0.5R), REV2 (observation only, docs/SYSTEM_SPEC_REV2_SHADOW.md). Signals only; MT5 read-only.
- Replay check 2025-09 → 2025-12 vs the research pipeline with the same live model (reports/replay_check.md): V12 171/171 matched (+1 borderline extra),
  REV2 20/20 (+1), COMPRESS 28/28; model scores within 0.005; tracker R = simulator R exactly on 136 trades. (2025 is in the live model's training
  data, so that replay's rate / profit are inflated — mechanics check only.)
- Unseen-data replay 2026-08-03 → 2026-11-05 (live model trained < 2026): V12 75 trades (1.14/day), avg +0.073R before commission, win 55%;
  COMPRESS 13 trades +0.15R; REV2 12 trades −0.63R (win 8%) — early negative evidence for REV2 (observation only, tiny sample).
- Bugs found and fixed while building: the live service must load the FULL calendar (calendar.load_all — dev file stops at the lockbox);
  REV2 one per (bar, side); Arabic console output; replay messages kept out of the live log.
- MT5 smoke test: 118k bars loaded, evaluation 0.3 s, current GOLD spread ≈ 0.15 (Raw-like).

## "Opus analyses and trades" trial (2026-11-24, user request) — reports/opus_trial.md, data/opus_trial/, scripts/opus_trial_*.py
Month 2026-10-20 → 2026-11-20 (after the model's knowledge cutoff → no memory of the outcome). 48 checkpoints (02:00 NY and 08:00 NY each day);
each Opus analyst agent saw ONLY a packet built from bars closed before its checkpoint (H4/H1/M15/M5 charts with levels, numbers, USD news) and wrote
0–4 conditional scalp scenarios (limit / stop / M5-close entries, SL 0.25–1.0 × H1 ATR, R:R ≥ 1). A fixed executor ran them on M1 bars (Raw costs,
16:55 NY / pre-news exits). Workflow: 48 agents, ≈ 3.9M tokens.
- 125 scenarios, 0 rejected, 72 never triggered, 53 trades: total −2.28R, avg −0.043R, win 40%, max DD −11.3R, 11 of 23 days positive.
- By checkpoint: before London +0.089R (23 trades) vs before NY −0.144R (30). By entry: limit pullbacks +0.10R (27), M5-close breakdown sells −0.35R (18),
  M5-close-above +0.55R (6), stops −1.0R (2). With its own bias +0.11R (32) vs against −0.27R (21). Bias bearish 31/48 in a month gold fell ≈ 14 %.
- v1.2 on the same days (live model, ≤ 3 positions, flat 1R): 36 trades, +5.28R, avg +0.147R, win 64%.
Reading: one month, 53 trades — far too small to judge skill (±0.14R s.e.). The analyst read the trend direction well, but tight discretionary scalps
lost to noise and costs, mostly on breakdown-confirmation sells; the systematic v1.2 did better on the same days.

## Do levels attract price? (2026-11-24, user idea: trade the space between levels) — reports/level_magnet.md, scripts/level_magnet.py
200k random minutes 02:00–13:00 NY, 2019–2025; nearest v1.2 level above vs below; which is touched first before 16:55 NY vs the random-walk chance
d_below/(d_above+d_below); control with fake levels at the same distances.
- Overall: actual 0.497 vs chance 0.500 (all levels), 0.508 vs 0.507 (without rounds); magnet effect −0.003 to +0.003 → none.
- By distance ratio: the nearer level is reached ≈ 1 point more often than chance at the extremes (e.g. 0.911 vs 0.902) — about $0.05 per trade on a
  typical $5 gap, far below the spread + commission (~$0.22).
- By level type: −0.056 to +0.035, signs flip between OOS and VALID (e.g. PDH above −0.014 / −0.020, H4 high below +0.035 / −0.010) → noise.
Verdict: between levels gold moves like a random walk; levels neither pull nor push price beyond chance. Stage 2 (model) not run, as agreed.

## Levels + trend (2026-11-24, user follow-up) — reports/level_magnet_trend.md, scripts/level_magnet_trend.py
Same 200k-minute design (levels without rounds); trend score = signs of (close − EMA50 H1) + (H4 EMA20 slope) + (close − close 60 min ago).
- When all three agree (score ±3), the level in the trend direction is reached first: +1.3 / −0.3 points vs chance (score +3, OOS / VALID),
  +0.9 / −1.9 (score −3). Score ±1: within ±0.7. → the trend barely tilts level-to-level races (median gap $5–8).
- Trades (score ±3, one per 30 min, TP = level ahead, SL = level behind, SL 0.25–1.5 × H1 ATR, ≈ 6.7/day): with the trend −0.161 / −0.104R net
  (gross −0.133 / −0.084), against the trend −0.217 / −0.122. With beats against by ≈ 0.02–0.06R, nowhere near the costs.
Verdict: rejected. The trend tilt that exists (+1–2 points) is far too small for level-to-level trades; v1.2's edge comes from the model choosing
the breaks AND holding the trend-day tail, not from short moves between levels.

## Strong reversals: recall vs precision of our tools (2026-11-25, user question) — reports/reversal_recall_precision.md
Strong reversal (after the fact) = M5 extreme of ±4 h followed by ≥ 1.5 × H1 ATR the other way within 4 h: 4,935 in 2019–25 (≈ 2.7/day, 1.06% of candles).
- RECALL: key-level touches (PD/PW/Asia/H4) were present at 44–47% of them, + $25 rounds 51–52%, our SMC sweeps 19–21%, any 57%. → ≈ 43% happen
  with no level and no sweep at all.
- PRECISION: candles touching a level reversed strongly 2.0–2.1% of the time, sweeps 2.9–3.4%, base 1.06%.
- Fair test (only candles making a new 4 h extreme, where 98% of reversals happen): reversal rate 6.3–7.1% without a level/sweep, 8.1–8.8% with a level
  (×1.25–1.30), 9.9–11.7% with a sweep (×1.47–1.65). Real but small information: ~9 of 10 flagged pushes still do not reverse strongly.
Answer to the user: both — we miss ~40% of strong reversals entirely, and our cues fire ~10 times for each real one.

## Reversal model — learn what precedes a strong reversal (2026-11-25, user idea; design and gates agreed first) — reports/reversal_model.md
M5 candidates = new 4 h highs / lows (where ≈ 98% of strong reversals start). ~95 past-only features (12 candle shapes, extension, momentum, RSI
divergence, run length, volatility, time, H4 slope, levels, sweeps, tick volume, news timing). Walk-forward LightGBM per wait k = 0,1,2,3,6,12 candles.
- v1 had a LABEL FLAW: "drop of 1.5 × H1 ATR from the extreme" counted drops that had already happened by the decision (big wick / pullback while
  waiting) → fake 34–96% precision, trades all negative. Kept as scripts/reversal_model_v1_flawed.py / reports/reversal_model_v1_flawed.md.
- v2 label (from the decision close): price moves 1 × H1 ATR the other way before trading back beyond the extreme + 0.1 ATR.
  Base rate rises with waiting: 18.7% (k=0) → 25.6 (1) → 27.9 (2) → 29.4 (3) → 32.3 (6) → 33.8% (12).
  Model top 2%: 44% / 46% (k=0, lift 2.3 / 2.5), 54 / 51 (k=1), 56 / 60 (k=2), 61 / 56% (k=12) → GATE 1 PASS (lift ≥ 2 in both periods).
- Trades (top 2%, SL beyond extreme, TP 1 ATR from entry, Raw costs), OOS / VALID: k=0 −0.19 / −0.07; k=1 −0.09 / −0.18; k=2 −0.06 / −0.07;
  k=3 −0.12 / −0.07; k=6 −0.05 / +0.02; k=12 −0.03 / −0.04 → GATE 2 FAIL (best k on OOS = 12, VALID negative). Correlation with v1.2 ≈ 0.
  Waiting raises the hit rate, but the reward:risk falls just as fast (median TP 0.95R at k=0 → 0.45R at k=12, because the stop stays beyond the
  extreme while the entry moves away from it) — there is no wait that pays after costs.
- What the model uses: pullback already made, time of day, M5÷H1 volatility, minutes to USD news, range of the last hour, last candle's wick/body.
  Candle-pattern features carry little.
Verdict: the model DOES find reversal-prone moments (2–2.5× the base rate), but not enough to beat the payoff structure and costs. Rejected as a layer.

## Reversal model put to work (2026-11-25, user: "develop it, don't drop it") — reports/reversal_guard.md, reports/reversal_layer.md
Scores saved per wait k (data/reversal/scores_k*.parquet). Rules / gates fixed before running.
- GUARD for v1.2 (v1.2 ret÷DD 7.52 OOS / 7.64 VALID): EXIT on a top-2% threatening signal 5.33 / 9.78 (OOS loses 66R, VALID gains);
  SKIP 7.94 / 7.46; EXIT+SKIP 5.52 / 9.83; top-5% versions: EXIT 3.57 / 3.79, SKIP 8.01 / 7.55, both 3.70 / 3.86. None better in BOTH periods → all FAIL.
  (SKIP top 5% is the nearest miss: +0.49 OOS, −0.09 VALID.)
- LAYER (1,788 top-2% signals, one per extreme, 0.5R next to v1.2): L1 market no TP −0.149 / −0.082R; L2 market TP 2A −0.163 / −0.118;
  L3 retest limit (0.3 A stop) TP 1.5A −0.375 / −0.172 (win 15–18%); L4 retest no TP −0.422 / −0.064. All FAIL; all lower combined ret÷DD.
Reading: the model's lift is real (≈ 45% hit vs 19% base for a 1-ATR move before the extreme breaks), but a 1:1 trade needs > ~53% after costs, and
cutting v1.2 at those signals throws away trend-day continuation as often as it saves reversals. No version qualifies for a 2026 test.

## Reversal model v3 — H1, 2-ATR target (2026-11-25) — reports/reversal_h1.md, reports/reversal_h1_2026.md
Candidates = new 24 h H1 extremes (≤ 14:00 NY); label = 2 × H1 ATR from the decision close before the extreme + 0.1 ATR breaks, by 16:55 NY;
H1 + H4 candles + context features; walk-forward per wait k = 0–3 H1 candles; trade top 10% at 0.5R next to v1.2.
- Hit rate top 10% vs base: k=0 36% / 35% vs 18% / 17% (lift 2.0 / 2.1); k=3 46% / 51% vs 24% / 24% (1.9 / 2.2).
- Trades: k=0 −0.07 / −0.07R; k=1 +0.005 / +0.047; k=2 −0.12 / −0.05; k=3 +0.018 / +0.056 (t 0.23 / 0.79), corr with v1.2 ≈ −0.02,
  combined ret÷DD 7.54 / 7.93 vs 7.52 / 7.64 → both gates PASS, by a hair (k chosen on OOS among 4).
- ONE-SHOT 2026 (model trained ≤ 2025, threshold from OOS): 257 candidates, 36 selected, hit 31% vs base 23% (lift 1.35);
  trades avg −0.007R, total −0.26R, win 53%; v1.2 + layer ret÷DD 3.58 vs v1.2 alone 3.88 → **FAIL**.
Verdict: the reversal information is real (lift 1.35–2.2 in every test) but it does not survive costs as a trade, in any form tried
(M5 / H1, 1 / 2 ATR targets, market / retest entries, guard for v1.2). Reversal track closed as a trading layer.

## v1.2: overnight extension and expected-R sizing (2026-11-25) — reports/v12_extend_and_size.md, reports/v12_extend_and_size_2026.md
Same v1.2 picks; only management / size change. Rules and gates fixed before running (gate: total R AND ret÷DD above v1.2 in both dev periods).
Dev (v1.2 here: OOS 247.8R ret÷DD 8.75, VALID 143.4R 7.74):
- Overnight extension of winners at 16:55 (BE stop, news exits, swap): E-1d TOP2 226.8 / 132.7R (avg extra −0.19 / −0.10R), E-1d ALL 228.9 / 142.3,
  E-2d TOP2 217.1 / 102.7, E-2d ALL 225.0 / 116.1 → all FAIL in development.
- S-KELLY (weight ∝ isotonic expected R fitted on OOS 2019–22 only, clipped 0.25–3, scaled to the same average risk): 320.9R / 11.06 and
  175.3R / 8.51 → PASS (OOS partly in-sample for the calibration; VALID is clean). S-TIERS (3R/2R/1R): 288.2 / 9.15 and 184.5 / 9.29 → PASS.
ONE-SHOT 2026 (model and calibration ≤ 2025; v1.2 here 177 trades, 38.2R, max DD −14.4R, ret÷DD 2.65, worst day −8.3R):
- S-KELLY: 51.3R (+34%), max DD −19.2R, ret÷DD 2.67, worst day −13.2R → PASS (ret÷DD only just higher; tail risk larger).
- S-TIERS: 45.8R, max DD −18.1R, ret÷DD 2.54 → FAIL.
- The extensions that failed in development did very well in 2026 (+35 to +42R, ret÷DD 4.3–5.0): a 2026 trend-regime effect. Not adopted —
  choosing them now would be choosing on the holdout. Worth logging forward (observation only).
- S-KELLY-CAP2 (user choice: same rule, weight capped at 2R, 0.25–2R, scale solved on OOS for v1.2's average risk; decided BEFORE its 2026 run,
  but 2026 had already been seen for the uncapped version):
  OOS 266.9R (vs 247.8) but max DD −34.9 → ret÷DD 7.64 vs 8.75 ✗; VALID 151.5R, ret÷DD 9.51 vs 7.74 ✓, worst day −7.4R;
  2026 41.7R vs 38.2, ret÷DD 2.96 vs 2.65 ✓, worst day −8.3R (same as v1.2). → FAILS the pre-registered gate on OOS.
  Note: the expected-R calibration is fitted on OOS 2019–22, so OOS is not a clean test for any S-KELLY variant; the clean periods
  (VALID, 2026) both favour CAP2 with no bigger tail. Decision left to the user (see conversation 2026-11-25).
- User decision 2026-11-25: S-KELLY-CAP2 runs as an OBSERVATION in the live service (official size stays 1R / 2R). Live artifact stores
  the OOS-2019–22 calibration (models/live_gold.pkl → v12.conf_size); signals show "حجم الثقة المقترح", closes and the daily brief show
  the result at that size. Replay Oct 2026: 23 V12 trades, confidence sizes 0.25–2.0 (median 1.26).

## Reversal after the 08:30 NY news spike (2026-11-25; pointed to by the reversal model's hour profile) — reports/news_reversal.md
1,719 days with a high-impact USD release at 08:30 NY (2016–2025). Rules / gate fixed before running. Net avg R (OOS 2019–22 / VALID 2023–25):
- R1-50 fade at minute 15 if the spike ≥ 1 A, SL beyond the post-news extreme, TP 50% retrace: −0.249 / +0.037 (≈ 2.5–3 / month, win 36–45%).
- R1-100 same, TP full retrace: −0.302 / −0.021.  R2 confirmed fade (after a 30% pullback, TP back to pre-news): −0.101 / −0.138 (≈ 5 / month).
- Controls: R1-FOLLOW (go with the spike) −0.324 / −0.282; R1-50 on no-news days −0.603 / −0.113; R2 no-news −0.189 / −0.163. 2016–18 all negative.
Verdict: all FAIL. Fading the news spike is less bad than following it and news days are less bad than quiet days — consistent with the reversal
model's tilt — but no version is positive in both periods after costs. No 2026 test.

## Reversal TRADE model — label = the trade's net R (2026-11-25) — reports/reversal_trade_model.md, scripts/reversal_trade_model.py
Same M5 candidates (k = 0,1,2,3,6 pooled), same features + trade geometry (stop distance in ATR / $). LightGBM regressor on the simulated net R
(SL beyond the extreme, TP m × stop, ≤ 4 h, Raw costs). Top 2% of OOS predictions and > 0; one trade per extreme. m chosen on OOS.
- Unfiltered rows: −0.33R (OOS) / −0.20R (VALID). Model picks: m=1.0 −0.038 / +0.012 (≈ 2 / 1 per week); m=1.5 −0.022 / −0.045 (chosen on OOS);
  m=2.0 −0.051 / −0.024. Win 38–51%, t between −1.1 and +0.2.
Verdict: FAIL. Learning the trade instead of the reversal lifts the picks from −0.33R to ≈ 0R, but not above costs. Final word on the reversal
information: real, consistent (lift 1.35–2.5 everywhere), worth ≈ 0R net per trade on gold at FxPro Raw costs. Reversal track closed.
- Gross vs costs (same picks, zero-cost simulation): avg R with NO costs m=1.0 +0.077 / +0.084, m=1.5 +0.095 / +0.042, m=2.0 +0.096 / +0.065
  (OOS / VALID). Modelled cost now $0.35–0.60 per oz per trade (spread + buffer + slippage + $0.07 commission, incl. path effects); break-even
  total cost $0.20–0.44 per oz. Median stop only $3.8–5.4, so costs are ~10% of the risk (v1.2: stops $15–25 → ~1–2%).
  → the reversal picks would need costs roughly 30–50% lower to break even; gross edge itself is thin (+0.04–0.10R).
- BIG targets (user follow-up: small stop, target 3–5× the stop, held to 16:55 NY / news; reports/reversal_trade_model_big.md):
  3R −0.049 / −0.035 (win 28–29%), 4R −0.056 / +0.016 (win 26–27%), 5R −0.032 / −0.004 (win 24–25%; chosen on OOS) → FAIL.
  No-cost +0.04 to +0.15R; break-even cost $0.14–0.41 per oz vs $0.25–0.48 modelled. Bigger targets do not change the picture: the reversal
  rarely runs 4–5 stops far before the extreme is retaken or the day ends.

## Models → rules programme (2026-11-25; user goal: models are teachers, the deliverable is a rule-based strategy) — src/tsr/explain.py
- MODEL 1 SECOND LEG (reports/model_second_leg.md): after a new 4 h M5 extreme, the first close 1 ATR back; trade the new direction with v1.2 geometry.
  4.7 candidates/day; raw rule −0.081 / −0.054R. Walk-forward model does NOT separate: top 5% −0.174 (OOS) / +0.043 (VALID). SHAP = scattered candle
  details; distilled tree's best leaf +0.03R. → nothing to extract.
- MODEL 2 EXPANSION (reports/model_expansion.md): every 30 min 02:00–13:00 NY, label = ±2 H1 ATR reached within 120 min. Base 18.5% →
  model top 5% 62.5% / 66.7% (lift ≈ 3.5), top 10% 54 / 58%. Learned: clock (06:30–11:00 NY), current M1 activity vs H1 ATR, minutes to the next
  high USD release and number of releases in the next 2 h, low vol regime, mid-week. Tree: "news ≤ 108 min away AND ≥ 3 releases in the next 2 h → 56%".
  BUT the direction-free OCO (±0.5 ATR stops, stop at the other side) stays ≈ 0: top 10% −0.077 / +0.016R; all −0.101 / −0.038R.
  → strong timing knowledge, trade structure not yet right. Rules + alternative structures to be agreed with the user before testing.

## 2026-11-25 — Models → rules, models 3–5 + expansion rules A/B (7 trials)
Shared runner `src/tsr/m2r.py`; reports `reports/model_{asia_break,pullback_depth,day_extreme_done,expansion_rules}.md`.
- **Model 3 Asia range break** (02:00 NY, ≥1.5 H1 ATR beyond the Asia range by 12:00): base 65%, lift 1.2 (OOS) / 1.4 (VALID).
  Learned: narrow Asia range vs D1 ATR, quiet previous day, low vol regime, price sitting near the range edge → break more likely
  (compression → expansion). OCO trade: all ≈0R; top-5% +0.13R OOS / +0.11R VALID on ~40–50 trades only. Knowledge yes, money no.
- **Model 4 pullback depth** (after ≥1.5 ATR / 60-min impulse at a 4h extreme): base 57%, lift ≤1.3, driven almost only by
  "already pulling back at the decision". Limit-on-pullback trade negative everywhere. Nothing learned.
- **Model 5 day high/low done** (10:00–14:00 NY): label decided by distance to the extreme (trivial). Fade trade negative in
  every bucket. Side lesson: within 0.5 ATR of the day extreme it is broken 75–90% of the time (continuation, as in v1.2).
- **Model 2 expansion rules** (06:30–11:00 NY, not Monday, news ≤120 min or M1/H1 ATR >0.19; first setup per day; OCO ±1 ATR):
  A/B × exit-before-news/hold = 4 variants, all **FAIL** on VALID 2023–25 (best B-exit5 −0.008R, t −0.19). Rule beat the control
  only in the years it was read from. No 2026 test (gate not met).
- Programme conclusion: the models learn WHEN gold moves (volatility), not WHICH WAY; direction-free entries lose the
  whipsaw. The tradable edge stays trend context (v1.2).

## 2026-11-25 — Asia rule (model 3 → rule), 1 trial (+~36 exploration looks on 2016–22)
`scripts/model_asia_rule.py`, `reports/model_asia_rule.md`. Rule: at 02:00 NY, if |prev day close−open| ≤ 0.30 D1 ATR →
OCO stops Asia high/low ± 0.1 H1 ATR until 12:00, SL other side of range, no TP, hold through news, out 16:55.
Net R: 2016–18 +0.030 (310), 2019–22 +0.026 (417), **VALID 2023–25 +0.104R, 298 trades, t 1.42, DD −11R** — control (every
day) −0.022 / −0.039 / +0.017. Gate (avg ≥ +0.05 AND t ≥ 1.5) → **FAIL by t (near miss)**. 2026 one-shot NOT run (gate rule).
Note: narrow Asia ranges raise the break rate but LOWER the trade result (false first breaks + costs on small risk).

## 2026-11-25 — Telegram channel audit: SAFE PIPS (public free channel), gold calls 2022-08 → 2026-11
Scripts: `signals_parse.py`, `signals_replay.py`, `signals_checks.py`; data `data/signals/safepips_*.parquet`, `reports/signals_safepips_by_year.csv`.
- Export: 50,814 messages, 2,392 deleted ids (~1.5/day), 97% of messages edited (mostly within 20 s; 10% of calls edited >10 min later).
- 1,997 calls parsed, 1,900 usable (bars end 2026-11-05). Median risk $6 (60 "points"), median TP1 1.86R.
- Replay on FxPro M1, Raw costs, TP1-or-SL: 1,618 filled, **win 38.7%, avg −0.111R, total −177R, t −3.45**; negative every year
  2022–2026. Half at TP1 + BE + last TP: −0.083R (−134R). Zero cost & generous fill at the posted price: still −0.02 to −0.03R.
- NOW calls are posted ~$1.0 (0.16R) after price already moved their way (no broker offset: −$0.16).
- No sign of deleting losers (fewer deletions after SL calls). Why it LOOKS good: 959 "GOLD +NN" progress posts; 45% of losing
  calls showed +30 points and 28% showed +50 points before the stop; weekly result posts list winners (VIP).

## 2026-11-25 — Telegram channel audit: WOLF TRADING (public), gold calls 2023-02 → 2026-11
2,608 calls parsed (parser now reads "LIMITED"), 2,533 usable, 2,487 filled. Median risk $10, TP1 = 1:1.
- Replay TP1-or-SL, Raw costs: **win 49.6%, avg −0.036R, total −89.5R, t −1.77**; every year ≤ 0 (2024 −0.008R).
  Half at TP1 + BE + TP2: −0.032R (−79R). Zero cost: −0.005R follower / +0.000R generous → no edge, costs decide.
- NOW calls ~$0.7 (0.07R) late. Deletions not linked to losers.
- Late edits: calls edited ≥180 min after posting win 38% (−0.225R) vs 52% (+0.003R) for calls edited within 10 min —
  later edits sit on losing calls (content of the edit unknown).
- 82 calls carry ✅ only but hit SL first in the replay; in 46 of them price reached TP1 later (after the stop).
- Perception: 57% of losing calls showed +30 points and 39% showed +50 points before the stop.
- SAFE PIPS with the channel's OWN management applied at posting time (`signals_managed.py`, reports/signals_safepips_managed.csv):
  560 reply instructions on 453 of 1,592 calls (BE 337, close 124, half 71, SL-to-price 28) + 1,442 unattached instructions
  given to the latest open call (generous). Replies only: −0.085R (−135R). Replies + unattached: win 33% / ≈0 20% / loss 48%,
  **−0.037R, −59R**; to last TP −0.033R. Auto-BE at +30 points: 43% end ≈0 but TP1 drops 39%→23%, −0.071R. Still no edge.
- METHOD of both channels (`signals_method.py`, reports/signals_*_method.csv): calls cluster 07–11 NY and 18–20 NY; 60–65% buys;
  entered AGAINST the last 60 min (69% SAFE / 60% WOLF = buying dips / selling rallies); trend alignment ~50% (not trend-based).
  Direction has a small real read: 240-min move their way minus random same-side same-hour = +0.025/+0.093 ATR (SAFE buys/sells),
  +0.066/+0.056 (WOLF) — too small for costs. 12 alternative managements (incl. v1.2-like 1.5 ATR no TP, and reversed side):
  none ≥ +0.05R in both 2022–24 and 2025–26. Calls that agree with H1 trend (top quartile) move +0.21–0.25 ATR in 4 h = the
  trend-context effect v1.2 already uses.
- TREND FILTER on channel calls (`signals_trend_filter.py`, `signals_trend_placebo.py`, reports/signals_trend_filter.md; 18 combos
  per channel chosen on 2022–24): SAFE (trend>0 & H4, SL 1.5 ATR TP 2R) 2025–26 +0.053R t 1.05 → FAIL. WOLF (trend>1 ATR & H4,
  SL 1.5 ATR no TP 16:55) 2025–26 +0.087R, 518 trades, t 1.50 → formal PASS. **Placebo kills it:** random minutes at the same NY
  hours with the same trend filter & management earn +0.081R (WOLF set, t 2.95) and +0.091R (SAFE set) in 2025–26. The channel
  adds nothing beyond the trend filter; the 2022–24 WOLF +0.21R was selection. 37% of filtered 2026 trades fell on v1.2 same-side days.

## 2026-11-26 — More / different levels for v1.2 (user idea), 13 configs × 3 seeds — scripts/levels_expand.py, reports/levels_expand.csv
Exact v1.2 pipeline, only the level set changes; gates fixed before running (3-seed means).
- Side finding: v1.2 stacks positions when levels of different groups coincide (e.g. PDH = previous H4 high). Without that
  stacking BASE OOS 2019–22 = +133R; with it +238R (default seed). Confluence carries a large part of v1.2.
- BASE (3-seed mean): OOS +218R (sd 24), VALID +145R (sd 28).
- STAGE A ($25 grid replaced by a shifted grid): SHIFT6 53%/65% of BASE R, SHIFT12 89%/87%, SHIFT18 72%/77%; all three added
  89%/82%. The grid's own rows earn about the same (+8 to +20R), but the other groups lose → real round numbers are better,
  the half-step grid ($x12.50) is closest.
- STAGE B (BASE + one family): RND10 94%/63%, PM 93%/84%, LDN 71%/94%, ORB 76%/114%, PDCO 56%/73%, PIVD 75%/82%, PIVW 80%/70%,
  SWH1 84%/65%, VWAP −15%/54%. **No family passes** (needed ≥110% in both periods). New rows earn ≈0 or negative themselves and
  take top-5% places and position slots from better trades. No 2026 test (nothing passed).
- Verdict: v1.2's five level families stay. More levels dilute; level identity matters somewhat.

## 2026-11-26 — Level confluence in v1.2 — scripts/confluence.py, confluence_sizing.py, reports/confluence*.md (3 trials, 3 seeds)
- Raw breaks: several levels in the same bar (n_bar ≥ 2) ≈ random like single breaks (−0.02R) → confluence alone is no edge.
- v1.2 picks (top 5%): alone +0.08 / +0.14R per row (OOS / VALID); 2 levels +0.37 / +0.31; 3 levels +0.99 / +0.57 (n 12/17).
  Same price (n_close ≥ 2) carries it (225/120 rows, +0.40 / +0.31). Not a big-bar effect: holds in every bar-size quintile
  (smallest bars: +0.50 vs +0.01). → Confluence works only together with the model's choice; v1.2's stacking already uses it.
- Confluence features in the model: OOS 176R vs 222R, VALID 130R vs 139R → FAIL (the model sees it already via duplicate rows).
- Sizing: stacked picks ×1.5 → ret/DD OOS +15%, VALID −7% → FAIL; single-level picks ×0.5 → OOS +24%, VALID −12% → FAIL.
- Verdict: keep v1.2 as is; its one-position-per-level stacking is already the right way to use confluence.

## 2026-11-26 — Did the least-correlated ideas win when v1.2 lost? — scripts/diversifiers.py, reports/diversifiers.md (description)
Monthly R 2019–2025 (dev, walk-forward, 1R per idea trade). v1.2 lost in 30 of 84 months.
| idea | R/yr | monthly corr | R in v1.2's 30 losing months | positive in those months |
| COMPRESS | +8.7 | −0.10 | **+21.3** | **70%** |
| NQ (v1.2 method, top 2%) | +11.2 | −0.07 | **+32.4** | 57% |
| ASIA rule | +6.0 | +0.19 | +15.9 | 47% |
| SWING (long, Donchian 20) | +6.8 | +0.14 | +0.7 | 23% |
| REV5 | +8.7 | +0.37 | −30.1 | 30% (loses WITH v1.2) |
v1.2's 3 deepest drawdowns: 2019-02→07 (−31.7R): COMPRESS +4.9, SWING +4.5, NQ +27.2, ASIA −11.1, REV5 −29.2;
2020-03→07 (−25.8R): all ≈ 0 (NQ +4.9); 2024-06→07 (−18.5R): COMPRESS +3.4, others ≈ 0, REV5 −11.2.
Caveats: COMPRESS 2026 one-shot +3.1R (weak pass); NQ v1.1 2026 one-shot FAIL (−2.3R); ASIA rule failed its VALID gate (t 1.42).
COMPRESS's earnings are the same whether v1.2 wins or loses (+0.71 vs +0.74 R/month) → independent, not a hedge.

## 2026-11-26 — Nasdaq research round (user: research only) — scripts/nq_research.py, reports/nq_research.md (5 configs × 3 seeds)
BASE = NQ v1.1 rebuilt (3-seed mean): OOS 2020–22 1.66 trades/wk, +0.156R, +40.5R, DD −12.8; VALID 2023–25 0.77/wk, +0.162R, +19.3R, DD −8.1.
- IDEA 1 ROLL threshold (trailing 12 months): VALID trades double (1.52/wk) but avg R halves (+0.071) → FAIL. The fewer VALID trades
  were not a threshold bug; there were fewer good setups.
- IDEA 2 Nasdaq levels (prev cash H/L, overnight H/L, prev cash close, cash open): ADD (on top) dilutes → FAIL.
  SWAP (instead of ASIA): OOS +53.5R (+32%), VALID +23.8R (+24%), avg R +0.168 / +0.141, DD −15.4 / −9.9 → FAIL by a hair
  (VALID avg R 0.001 below the limit, OOS DD 0.1R beyond it). Not bent.
- IDEA 3 confluence (BASE picks): 1 level +0.099 / +0.054R (220 / 102 trades); ≥ 2 levels **+0.487 / +0.803R** (40 / 18 trades).
  Same pattern as gold, even stronger: Nasdaq's edge sits almost entirely in the confluence picks.
- 2026 ONE look at Nasdaq confluence (scripts/nq_confluence_2026.py, reports/nq_confluence_2026.md; v1.1 lockbox protocol, 3 seeds):
  all picks 37 trades +0.004R (rebuild ≈ v1.1's 31 / −0.073R); ≥2-level picks only 1–4 trades per seed (mean 2.7), avg −0.45R;
  1-level picks +0.024R → **FAIL**. Too few confluence trades in 2026 to say much, but no support. Nasdaq: nothing adopted.

## 2026-11-26 — COMPRESS + own filter model — scripts/compress_model.py, reports/compress_model_mcs{300,30}.md (2 trials, 3 seeds)
- Expanded pool (every first PD/PW break after NR7 / NR4 / vol-contraction / NR4-week): only 1,008 trades 2016–2026 (0.39/day).
  Unfiltered +0.049 / +0.062R vs COMPRESS-today (first break of the day, original conditions) **+0.170 / +0.172R** → the
  "first break of the day" rule is itself the edge; extra breaks dilute.
- Trial 1 (v1.2 params, min leaf 300): the model made no splits on ~700 training rows (all SHAP = 0) → ties; top 25% −0.018 / +0.135R.
- Trial 2 (min leaf 30): model learns (m1/h1 activity, previous day move, 60-min momentum…) but picks are WORSE than random:
  top 10% −0.271 / −0.079R, top 25% −0.038 / −0.045R vs random 25% +0.037 / +0.023R → overfit on too few events. FAIL both.
- Correlation with v1.2 stayed low (≤ 0.14), but there was nothing to keep. COMPRESS stays as is (simple rule, demo trial).
- Lesson: a per-strategy filter model needs thousands of events; with ~100 events/year it only adds noise.

## 2026-11-26 — NQ from scratch, N1: how Nasdaq moves (design years 2016-03 → 2021-12 only) — scripts/nq_n1.py, reports/nq_n1_microstructure.md
Design: docs/NQ_DESIGN.md (design 2016–21, check 2022–25, S&P 500 as the untouched holdout, 2026 NQ info only).
- Activity: 61% of daily variance in the cash session; the first 30 min (09:30) is the busiest (6.4% of all movement), then
  decays to lunch and rises again 15:30. Spread ≈ 5–7.5% of H1 ATR (cheapest 10:00–11:30, dearest 15:00–16:00) — dearer than gold.
- Trend vs reversion: variance ratios ≈ 1 at 5–30 min (cash and overnight), 0.89 at 60 min in cash (mild reversion over hours);
  first-hour direction continues 51.8% (rest-of-day move −0.002 D, t −0.15); trend-day closes 48% vs 49.5% shuffled → ≈ random walk.
- Opening: gaps fill at the same rate as an equal move the other way (fill first 33–54% for gaps < 0.3 D), except big gaps
  > 0.6 D (fill first 60%, n 177). Opening-range breaks (5/15/30 min): +0.5A before −0.5A = 0.50 / 0.51 / 0.49 → random;
  30-min break → close −0.11 A.
- Levels (first cash touch, continue +0.5A before −0.5A back): real ≈ fake for onh, pcc, round 100s; previous cash LOW 0.579 vs
  fake 0.527 (n 461), previous cash high 0.526 vs 0.490, overnight low 0.485 vs 0.520 → small, unconfirmed.
- Regime: high-volatility days are trendier — trend-day closes 56% (low vol 43%), first hour continues 54%, VR 0.94; 2020–21 the same.
- Reading: in 2016–21 Nasdaq intraday is close to a random walk through every common lens; that is why copied designs struggle.
  Leads for N2: (1) momentum only in high-volatility regimes, (2) hour-scale reversion in calm regimes, (3) big-gap fills,
  (4) breaks of the previous cash low. All small vs ≈ 5–7% of H1 ATR spread.

## 2026-11-26 — NQ from scratch, N2: candidate events (design years only) — scripts/nq_n2.py, reports/nq_n2_events.md (4 trials)
Net R per event, SL 1 H1 ATR / TP 1R unless noted, day-clustered t; gate = t ≥ 2, ≥ 0.05R above its control, ≥ 300 events/yr.
- F1 high-vol momentum (every 30 min 10:00–15:00 with the day's direction): −0.036R (t −1.76, 954/yr); random side −0.094R;
  same rule on calm days −0.111R → real direction information (+0.058R vs random, better on high-vol days) but costs
  (≈ 0.09R per trade at a 1 ATR stop) eat it → FAIL.
- F2 calm-day fade of a ≥ 1 ATR hour: −0.124R vs random −0.110R → FAIL (no reversion).
- F3 big-gap fill (> 0.6 D, 30/yr): −0.015R vs random +0.013R → FAIL (the N1 60% "fill first" did not survive the trade).
- F4 previous cash high/low break: −0.132R vs fake levels −0.103R → FAIL.
- Reading: on 2016–21 Nasdaq, the only real directional hint is momentum on high-volatility days, and it is smaller than the
  cost of a 1-ATR trade. A wider stop / longer hold would cut the cost share; that is a new trial for the user to decide.
- N2b wide stops for high-vol momentum (scripts/nq_n2b.py, reports/nq_n2b_wide.md; 12 trials, design years): all 12 variants turn
  net positive (+0.018 to +0.044R) but t only 0.75–1.07 → 0 of 12 pass (gate t ≥ 2). Best: one trade per high-vol day at 10:29 NY
  with the day's direction, stop 2 ATR, no TP, out 15:59: +0.044R, 5/6 years > 0, ≈ 97 trades/yr, random side −0.079R.
  Verdict: a consistent but tiny momentum tilt on high-vol days; far too weak to trade. NQ from-scratch path stops at N2
  (no check years, S&P 500 or 2026 used).

## 2026-11-26 — v1.2 on a $10,000 account, 2025-01 → 2026-11-05 — scripts/v12_account_sim.py, reports/v12_account_sim.md
418 trades (2025 walk-forward + 2026 lockbox), +78.2R incl. weights, median stop $26 (0.01 lot ≈ $26 risk = 0.26% of $10k →
0.25% risk is not executable: 55–62 trades skipped). Actual compound path: 0.5% → $14,090 (DD −6.6%), 1% → $18,792 (−13.3%),
2% → $31,974 (−27.4%), 3% → $44,724 (−40.5%). Jan–Aug 2025 was a long losing stretch (1%: −12.5% by July), then Sep 2025 →.
Bootstrap (1,000 day-resampled paths, compound): 1% median $17.7k, p5 $9.98k, 5.4% chance of a loss, worst-5% DD −33%;
3% median $39k but worst-5% DD −76%.

## 2026-11-26 — Account guards for v1.2 (idea from the user's GoldLive EA) — scripts/v12_guards.py, reports/v12_guards.md (4 trials)
1,526 trades 2019-01 → 2026-11-05 (walk-forward + 2026 lockbox). Gate: ret/DD up in OOS and VALID, not down in 2026, ≤ 15% less R.
- v1.2: OOS +238R / DD −32 (7.4), VALID +148R / −19 (7.7), 2026 +33R / −10 (3.2).
- DAY-2R stop for the day: 5.8 / 3.9 / 2.8 → FAIL. DAY-3R: 6.0 / 5.8 / 4.4 (better only in 2026) → FAIL.
- OPEN risk cap 3R: 4.7 / 5.7 / 1.8 (R −46% OOS) → FAIL. 4R: 6.8 / 7.1 / 2.4 → FAIL. Caps cut the stacked trend-day trades
  that carry the profit (GoldLive found the same).
- Drawdown stop (compound from $10,000, 2019-01): a 15/20/25% stop would have fired in Jan–Jul 2019 at every risk level from 1%,
  i.e. before almost all of the system's gains. A hard DD stop must be set from the system's own history (−32R dev worst),
  not from a round %.
- Verdict: no guard adopted; risk is controlled by the risk-per-R choice. Same lesson as the EA: trend days carry the profit.

## 2026-11-27 — ICT Silver Bullet, exact rules (user; stop below the low of the whole structure-break leg) — scripts/silver_bullet.py,
reports/silver_bullet_{gold,nq}.md (8 trials: 2 markets × M1/M5 × bias none / premium-discount)
Windows 03–04, 10–11, 14–15 NY; sweep of the latest swing → MSS close through the swing known at the sweep → last FVG of the leg →
limit at CE until the window ends; stop = leg extreme ∓ 0.1 ATR(TF); target = nearest opposite liquidity ≥ 1R (PDH/L, Asia, London,
4 h extreme) else 2R; out at day end. Placebo = random side at the same fill time, same stop and R target.
- GOLD (choose 2019–22 / check 2023–25): M1 no bias −0.405 / −0.250R (1,310 / 1,110 trades, win 23% / 28%, median stop $1.4 / $2.0),
  placebo −0.404 / −0.155 → no information beyond random, and costs dominate tiny M1 stops. M1 premium/discount −0.43 / −0.25.
  M5: only ~0.4/week; −0.45 / +0.03 (no bias), −0.61 / −0.18 (bias). Chosen M1 no bias → FAIL.
- NASDAQ (choose 2016–21 / check 2022–25): M1 −0.40 / −0.15R (placebo −0.33 / −0.06), M5 −0.34 / −0.35R; every variant negative
  and at or below its placebo → FAIL. S&P 500 not used.
- By window (gold, chosen): 03:00 −0.45R, 10:00 −0.22R, 14:00 −0.55R. Verdict: Silver Bullet has no edge on gold or Nasdaq in
  this data, in line with the earlier ICT studies (setups ≈ random direction; tight stops make costs decisive).

## 2026-11-27 — Pattern lab "level as a magnet", LAB stage 2016–2020 only — docs/PATTERN_LAB.md, scripts/lab_magnet*.py, reports/lab_magnet.md
158k candidates (every 5 min, nearest v1.2 level 0.5–2.5 H1 ATR away, trade toward it, TP just before it, SL same distance).
- Reach rate 0.509 vs random walk 0.516 (edge −0.6 pts; every year ≤ +0.2) → no magnet, as in level_magnet.md.
- What separates (edge by quintile, max−min): H4 slope 5.2 pts, H1 trend 5.1, then day move / day range / H1-vs-D1 2.4–2.6.
  Approach-SHAPE features carry almost nothing: straightness 0.9–1.2, coiling 0.3, candle growth 0.5, stair steps 0.7, tick
  volume 0.7 pts. Toward the level WITH a strong trend: +2 pts; against: −3 pts.
- Model as teacher (train 2016–18, score 2019–20): top 2% reach 0.559 vs 0.513 (+4.6 pts, ≈1/day), driven by H4 slope, day move, H1 trend.
- Net with Raw costs (costs ≈ 0.17R: targets are only ≈ 0.5–2.5 ATR away): all −0.18R; model top 2% −0.025R (19 −0.13, 20 +0.05);
  trend-aligned rules −0.13 to −0.16R. Nothing reaches the CONFIRM stage. No CONFIRM or TEST years used.
- CLOSED by the user (2026-11-27) after the LAB stage. CONFIRM 2021–23 and TEST 2024–25 stay sealed for future questions.

## 2026-11-27 — Adds to v1.2 after a pause + resumption (user idea 2; any pause depth) — scripts/v12_adds.py, reports/v12_adds.md (8 variants)
Parent v1.2 trades untouched (1,313, 2019–2025). PAUSE = no new best for N min (15/30), any depth; RESUMPTION = first M1 close beyond
the best → add (≤ 2 per parent); add stop STRUCT (pause low − 0.1A) or WIDE (1.5A); v1.2 exits; size 0.5R / 1R.
- v1.2 alone: OOS +238R / DD −32 (ret/DD 7.4); VALID +148R / −19 (7.7).
- WIDE adds are positive alone: N15 +0.061R (t 1.6) / +0.183R (t 3.7); N30 +0.077 (t 1.8) / +0.185 (t 2.9). STRUCT adds ≈ 0 or
  negative (tight stops). Chosen on OOS: N30 WIDE ×0.5 → OOS +260R but DD −42.7 (ret/DD 6.1 < 7.4); VALID +174R, ret/DD 7.7 → **FAIL**
  (adds sit on the same days as v1.2 and deepen its drawdowns, mainly 2019).
- By pause depth (WIDE): tiny pauses (< 0.25A) lose (−0.15 to −0.43R, few); pauses deeper than 1 ATR are the best in both periods
  (+0.16 to +0.20 OOS, +0.13 to +0.29 VALID). This is a post-hoc observation: a "deep pause only" add would need its own one-shot
  2026 test.
- Close the v1.2 parent when an add is stopped (scripts/v12_adds_close_parent.py, reports/v12_adds_close_parent.md): WORSE.
  Cut parents average −0.19 to −0.34R when cut vs +0.04 / −0.15 / −0.04 / −0.28R if kept (all 4 cells better kept); 22–30 cut
  winners (> +1R) in OOS. Books: ret/DD down in OOS for every variant (e.g. N30 ×0.5: 6.09 → 5.02), VALID ≈ unchanged.
  The rule alone on v1.2 (no adds): OOS 238 → 194R. Rejected.
- DEEP-PAUSE adds, ONE look at 2026 (scripts/v12_adds_deep.py, reports/v12_adds_deep_2026.md; rule chosen from the 2019–25 depth
  table → those years are in-sample): N30, WIDE stop, add only if the pause pulled back > 1 H1 ATR, 0.5R, ≤ 2 per parent.
  In-sample: 2019–22 +255R / DD −31 (ret/DD 8.2 vs 7.4; adds +0.163R, 202); 2023–25 +162R / −21 (7.6 vs 7.7; adds +0.29R, 93).
  **2026: v1.2 +39.6R / DD −10.2 (3.88) → with adds +42.7R / −10.8 (3.95); adds 27 trades, +0.23R (t 1.27) → PASS** (small sample).
- Deep-pause adds GRID (scripts/v12_adds_deep_grid.py, reports/v12_adds_deep_grid.md; exploration on 2019–25, 2026 info only —
  2026 is spent for this rule): size 0.5 → 0.75 → 1R: total R up (19–22 255 → 263 → 271), ret/DD 8.2 → 7.9 → 7.6 (19–22) and
  7.6 → 7.6 → 7.5 (23–25) → size is a risk choice, 0.5–0.75 best per unit of drawdown. Depth > 0.5 / 0.75 A: more adds but weaker
  (2026 +0.02 / +0.06R); > 1.25 / 1.5 A: few and weaker → 1 A is the sweet spot (not flat: treat with care). Pause 15/30/45 min ≈ same
  (robust). Stop 1 A: higher avg R (+0.23 / +0.51) but deeper 19–22 DD (ret/DD 7.2); 2 A ≈ 1.5 A. Kept as frozen: N30, > 1 A, 1.5 A.
- ADD added to the live service as OBSERVATION (tracker.scan_adds, run_live.py, notify.py; docs/SYSTEM_SPEC.md, LIVE_SERVICE.md).
  Replay 2026-01-12 → 11-05 (data/live_replay_add): 38 adds (22 distinct moments; stacked v1.2 parents give stacked adds, as in
  research), +0.137R avg before commission (+2.6R at 0.5R). Research 2026: 27 adds / 18 moments, +0.23R. 13 of 18 research moments
  matched; the rest come from different parents (the live model's V12 trades overlap the lockbox trades 145 / ~200, model-version
  difference), not from the ADD logic.

## 2026-11-27 — Pullback lab (user idea 1: strong move → pullback → back to the extreme), LAB 2016–2020 — docs/PULLBACK_LAB.md,
scripts/lab_pullback.py, reports/lab_pullback.md
5,176 impulses (≥ 2 H1 ATR in ≤ 120 min) with a ≥ 20% pullback (4/day). 70% retest the extreme, 16% break the origin, 14% neither.
- But 45% of retests happen after a pullback of only 20–30% (before a deeper entry exists). Once the pullback has reached depth f,
  P(retest before origin) = 0.714 / 0.594 / 0.477 / 0.354 / 0.251 at f = 30–70% vs random walk 0.70 / 0.60 / 0.50 / 0.40 / 0.30 →
  a random walk (slightly worse when deep).
- At the 50% point (1,536): impulse size, vol regime, pullback straightness, day move, nearby level separate by 6–12 pts across
  quintiles but without a clean monotone pattern; model as teacher (2016–18 → 2019–20) top 10% 52% (n 65) → nothing.
- Limit entries at f = 30–70%, TP extreme, SL origin, Raw costs: −0.09 / −0.11 / −0.14 / −0.18 / −0.23R (gross also negative).
- Contrast: inside v1.2 trades, adds after a > 1 ATR pause did work (v12_adds_deep) → the edge is v1.2's context, not the pullback.
  Nothing goes to CONFIRM; CONFIRM / TEST years stay sealed.
- LAB stage 2, entry on a TURN inside the pullback (scripts/lab_pullback_trigger.py; reports/lab_pullback.md §5): after ≥ 30% / 50%
  depth, first M1 close above the prior 15 / 30-min high (still ≥ 25% below the extreme); TP extreme; SL pullback low − 0.1A (STRUCT)
  or origin. 8 variants, 1–1.5 trades/day: STRUCT target-first 27% vs random walk 42–46% (net −0.26 to −0.30R); ORIGIN 34–40% vs
  60–65% (net −0.14 to −0.17R); every year negative, gross too. The turn signal makes it WORSE (small M1 breakouts inside a
  pullback tend to fail). Pullback lab: nothing for CONFIRM.
- LAB stage 3, user's modification (scripts/lab_pullback_2r.py; reports/lab_pullback.md §6): limit at 30%, stop 0.1 A beyond the
  nearest strong level (v1.2 levels + pre-impulse extreme, ≥ 0.25 A from entry; found for 92%) else the origin; target 2R
  (1.5R / 3R info). 3,410 trades (2.6/day), median stop 0.82 A. 2R: target first 20% vs random walk 33%, time exits 20%,
  gross −0.17R, net −0.21R, every year negative; 1.5R −0.22R; 3R −0.19R. Level stops and origin stops both lose. Limit fills
  inside a running pullback are adversely selected (worse than random). Pullback idea: nothing for CONFIRM.
- LAB stage 4 "when is the pullback ending?" (scripts/lab_pullback_states.py, reports/lab_pullback_states.md): 97,097 states (every
  5 min inside 4,413 pullbacks, depth 20–80%), 26 end-of-pullback features; trade from the state, stop under the pullback low
  (≥ 0.25 A; median 0.49 A), 2R. All states −0.23 to −0.36R every year (1.5R / 3R the same). Best separators (2016–18): bounce
  already made, minutes since the low, depth, pullback age, vol regime — every quintile negative (best −0.16R); candle shapes,
  breaks of 5/15/30-min highs, higher lows, levels, volume ≤ 0.13R spread. Model as teacher (2016–18 → 2019–20, 1st signal per
  pullback): top 20 / 10 / 5 / 2% = −0.18 / −0.12 / −0.13 / −0.04R (60 trades); best tree leaves −0.24 to −0.27R on 2019–20.
  Verdict: no detectable "end of pullback" on gold M1 in 2016–20; tight structural stops make costs decisive, wider ones fall back
  to the random-walk baseline. Pullback idea closed at the LAB stage; CONFIRM / TEST years remain sealed.
- Timeframe check (scripts/lab_pullback_tf.py, reports/lab_pullback_tf.md): same pullback lab on M5 / M15 / H1 candles (impulse ≥ 6
  ATR(TF) in ≤ 24 bars; features on the TF's own candles; stop under the TF pullback low, 2R; H1 up to 5 days with swap).
  P(retest | depth f) is slightly BELOW the random walk on every TF at every depth (−0.6 to −4.5 pts). All-state net R: M5 −0.47,
  M15 −0.32, H1 −0.11 (H1 every year −0.02 to −0.18) — better only because the stop is wider (0.33 → 0.52 → 1.39 H1 ATR) so costs
  weigh less. Model as teacher on 2019–20: M5 all negative; M15 top 5% +0.19R (42, t 0.9), top 2% +1.32R (11 trades); H1 top 20%
  +0.10R (84, t 0.65), top 2% −0.73R — scattered small cells = noise. The timeframe was not the problem; pullback idea stays closed.
- Reversed pullback-state trades (scripts/lab_pullback_reverse.py; reports/lab_pullback_tf.md §3), same entry / stop distance / 2R:
  M5 original −0.475R vs reversed −0.474R; M15 −0.317 vs −0.312; H1 −0.106 vs −0.186 (every year negative both ways). The loss is
  cost (spread + slippage ≈ 0.40R and commission ≈ 0.08R per trade at a 0.33 H1-ATR stop on M5), not direction; reversing pays it again.
- Fixed wider stops (scripts/lab_pullback_widestop.py; reports/lab_pullback_tf.md §4), stop k × H1 ATR, 2R, M5 / M15 states:
  k 0.5 / 1 / 1.5 / 2 / 3 (≈ 85 / 170 / 255 / 340 / 510 points at today's ATR) → M5 −0.28 / −0.17 / −0.13 / −0.10 / −0.06R,
  M15 −0.29 / −0.19 / −0.14 / −0.11 / −0.07R; every year negative; reversed side also negative (slightly less). Wider stops only
  shrink the cost share toward zero; there is no directional edge to uncover. Pullback idea closed.

## 2026-11-27 — Third-party gold bot, real FxPro account report (user) — scripts/bot_report.py, bot_analyze.py; data/raw/bots/
$3,000 deposit 2026-10-14, $400 withdrawn, balance $3,106.85 on 2026-11-27 → +$507 (+17%) in 34 trading days, 491 positions.
61 positions without the bot's comment (manual): −$97. Bot: 257 setups (≈ 7.5/day), +$604, win 70% per setup, avg +0.035R per setup
(t of $ ≈ 0.9), bot-only max DD −14% (account −19%), weekly results −$387 to +$579; PF 1.13; avg win $15 vs avg loss $20.
Inferred logic (from orders + FxPro M1): decisions on M1 closes, 24 h; direction WITH the last 15–60 min (83–88%) after a 5-min dip
against it (69%); stop ≈ 0.6 H1 ATR (≈ 95 points) ~ beyond the last ~45-min extreme; TP ≈ 0.4 × stop; a 2nd order (E2) = limit 15%
of the stop deeper with 2× lot, same stop (scale-in); ~27% of positions closed by the bot itself. Same structure as our small-target
scalps / pullback scalps (≈ 0 or negative 2019–25). v1.2 replay in the overlapping window (14 Oct–5 Nov): 22 trades, +4.7R.
- Bot REPLICA (scripts/bot_replica.py, reports/bot_replica.md): 60-min move ≥ 0.3 H1 ATR + 15-min same way + 5-min dip → E1 market;
  stop beyond the 45-min extreme (0.3–1.5 A), TP 0.4 × stop, E2 limit 15% deeper ×2 lots; one setup at a time; STANDARD costs.
  Live window (Oct 14 – Nov 26 2026): 15 setups/day, win 67%, +0.020R/setup (real bot 7.6/day, 70%, +0.035R) → same profile.
  2016–2025 by year: −0.11 / −0.17 / −0.14 / −0.14 / −0.05 / −0.06 / −0.06 / −0.08 / −0.01 / **+0.03 (2025, t 3.1)**; 2026 +0.11 (95).
  All years −0.070R (t −19); RAW −0.053R; with a 30-min time stop worse (−0.11R). The style loses for 8 of 10 years and only pays in
  the 2025–26 high-volatility trend regime (cost share smaller, trend persistence higher). The real bot's extra rules are unknown.
- Filters / AI on the replica for the current regime (scripts/bot_filter.py, reports/bot_filter.md; SELECT 2024-01→2025-06,
  VALIDATE 2025 H2, TEST 2026-01→11-26; 109k candidates; one setup at a time):
  unfiltered: SELECT +0.006R (14.3/day), VALIDATE +0.030 (t 2.1), **TEST 2026 +0.042R (t 3.9, 14.9/day, ≈ +177R in total)**.
  A greedy rule filters [M1/H1 ATR > 0.176; Thu–Fri; not at the day extreme]: SELECT +0.083 → VALIDATE −0.056 → TEST +0.078 (3.8/day) → FAIL.
  B monthly-retrained LightGBM, score ≥ p85: SELECT +0.066 → VALIDATE +0.001 → TEST +0.074 (t 3.5, 3.85/day, ≈ +71R total) → FAIL
  (count < 4/day; validation flat). Filters raise R per trade in 2026 but cut total R; neither held in VALIDATE.
- ON/OFF switch by the replica's own trailing results (scripts/bot_regime_switch.py, reports/bot_regime_switch.md; 2016-01 →
  2026-11-26, one look): always-on −2,488R (avg −0.060, max DD −2,824R). MAIN (trade month M only if the last 3 months' avg R > 0):
  on 25 / 131 months, +302R, +0.032R/setup (t 4.5), max DD −27R → PASS. 6-month lookback ≈ same (+312R); 1-month lookback +177R with
  false starts in 2020 / 2022 (−17R, −61R). The switch never turned on in 2016–2023 and came on in late 2024 (−10R), 2025 +138R,
  2026 +175R. Caveat: only ONE off→on regime change in the history; how fast it turns OFF at the end of a good regime is untested.
- Bot CLONE (scripts/bot_clone.py, reports/bot_clone.md): LightGBM trained to IMITATE the 257 real entries (indicator fingerprint:
  M5 %b ≈ 0.8 / stoch ≈ 79 / RSI ≈ 58 / MACD > 0 / above M5 EMAs for buys, mirror for sells; NY 08:00 peak; ≥ 10 min after a close),
  threshold → 7.6 setups/day; fidelity ≈ 45–50% of entries. Live window −0.027R (real bot +0.035R). 2016–2023 −0.05 to −0.25R every
  year; 2024 +0.001, 2025 +0.007, 2026 +0.021R; with the 3-month switch +2R total (t 0.05). Fewer, bot-like entries do not help.
- Management grid on the replica (scripts/bot_mgmt.py, bot_sim.py, bot_mgmt_history.py; reports/bot_mgmt.md; 18 variants,
  SELECT 2024-01→2025-06 / VALIDATE 2025 H2 / TEST 2026): the 2× scale-in (E2) carries everything — without E2 every target loses
  (−0.016 to −0.061R); E2 ×1 ≈ 0 to +0.04. Chosen on SELECT: target 1 × stop, E2 ×2, no BE → SELECT +0.027, VALIDATE +0.064 (t 2.05),
  **TEST 2026 +0.064R (t 2.75), 7.1 setups/day → PASS** (vs the replica's 0.4-target +0.042R at 14.9/day). Break-even at +0.5 stop
  never helps. History of the chosen variant: 2016–2023 −0.01 to −0.13R every year, 2024 +0.019, 2025 +0.053, 2026 +0.064; always-on
  −1,067R; with the 3-month switch +180R (+0.029R, t 2.2, max DD −74R; false starts in 2022–23 cost ≈ −41R).
- BOTX added to the live service as OBSERVATION (tracker BOTX book with E2 limit, botx_status() switch, run_live.botx_signal,
  notify texts; morning brief shows the switch). Replay 14 Oct – 5 Nov 2026: 150 setups vs research 140 (128 identical decision
  minutes), +0.076R vs +0.068R. Seed months: data/live/botx_seed_monthly.csv (switch ON at 2026-11: Sep +14.8R, Oct −1.5R, Nov +9.9R).

## 2026-11-27 — BOTX vs v1.2, and the whole service on 2026 (scripts/botx_corr.py; replay data/live_replay_2026all)
- Correlation BOTX (research, always on) vs v1.2: daily 0.035 / 0.053 / 0.031 (2019–26 / 2024–26 / 2026), monthly 0.18 / 0.02 / 0.08.
  In v1.2's losing months 2024–26: BOTX +102R, positive in 71% (2026: 5 / 5 months, +60R).
- Service replay 2026-01-12 → 11-05 (tracker R, before commission and without the STANDARD +$0.22 spread buffer → BOTX optimistic):
  V12 201 trades +49.0R (DD −9.0); COMPRESS 53 +1.0R (0.5R); ADD 38 +2.6R (0.5R); REV2 34 −1.8R (not traded);
  BOTX 1,856 setups +0.082R (research with STANDARD costs: +0.064R, ≈ +128R at 1R); BOTX positive in every month of 2026.
  Combined v1.2 + COMPRESS + ADD: +52.6R, DD −10.6 (ret/DD 4.95); + BOTX at 0.25R / 0.5R / 1R per setup: +90.6 / +128.5 / +204.4R,
  DD −10.2 / −12.6 / −17.8, ret/DD 8.9 / 10.2 / 11.5.

## 2026-11-27 — Monthly re-tuning of BOTX on the trailing 6 months (user: adapt to the regime) — scripts/botx_adaptive.py, reports/botx_adaptive.md
18 configs (target 0.4/0.6/1.0 × E2 ×1/×2 × 60-min threshold 0.2/0.3/0.5 ATR), 2016-07 → 2026-11, procedure fixed before running.
FIXED (1.0, ×2, 0.3) −993R; FIXED+SWITCH +180R (t 2.3, DD −58); ADAPTIVE (always on) −1,168R; **ADAPTIVE+SWITCH +198R (t 2.7,
DD −49, 2024–26 +247R vs +222R) → PASS**. The gain is modest; the ON/OFF switch does most of the work. Re-tuning alone (no switch)
is worse than fixed. The procedure mostly picks (1.0, ×2, 0.5) (61 of 125 months; E2 ×2 in all months) → the stricter 0.5 ATR
threshold is the main change; 2026 alone was better with the fixed 0.3 (+128R vs +100R).
- Monthly re-tuning applied to the live BOTX (tsr/live/botx_config.py; run_live re-selects on the first poll of a month and sends
  the new settings; tracker uses the config's target / E2 lot; switch = chosen config's 6-month avg R > 0). Nov 2026 selection
  (May–Oct): target 1×, E2 ×2, threshold 0.5 ATR, +0.062R, 7.8/day → ON (same as the research pick).

## 2026-11-27 — PWREJ (Previous Week REJection, from the user's GoldLive EA) replicated exactly — scripts/pwrej.py, reports/pwrej.md
Levels H+2R … L−2R of the previous week; M5 bar through a level closing within 0.05 ATR(M5) → fade at the next M5 open; target next
level, stop half-way to the level beyond; cost filter; 5-h rule; 02:00–13:00 NY; one trade at a time; FxPro Raw costs.
- Replica 2026: 91 trades, +0.432R (EA file: 82 trades, +0.475R) → faithful copy.
- By year: 2016 −0.18, 2017 −0.01, 2018 −0.05, 2019 −0.08, 2020 −0.04, 2021 −0.07, 2022 −0.18, 2023 −0.14, 2024 −0.24, 2025 +0.05,
  2026 +0.43 (t 0.9). 2016–2023 −0.092R (t −2.6); 2024–25 −0.104R. ALL −0.054R (1,190 trades, ≈ 2.6/week).
- 2026 is ONE trade: max +43.2R (tiny stop vs a far target); without the top 5 trades 2026 is −0.114R; median R 0.0.
- 5-h rule and cost filter barely matter; extended levels (±1/±2 ranges) are only 61 trades in 10 years (≈ 0R); base levels carry it.
- 2026 daily corr: PWREJ–v1.2 +0.06, PWREJ–BOTX −0.05; in v1.2's 5 losing months +1.0R.
- Verdict: not worth adding (loses 9 of 11 years; the 2026 result is one outlier); not even as observation.

## 2026-11-27 — Regime factory (docs/REGIME_FACTORY.md; scripts/regime_fingerprint.py, factory_common.py, regime_factory.py)
- Fingerprint (reports/regime_fingerprint.md): the regime variable that matters is COST ÷ H1 ATR (0.156 in 2016–23 → 0.024 in the
  last 6 months; corr −0.68 with BOTX monthly R). Persistence (ac15/60/240, cont60, trend-day) barely changed.
- **MEASUREMENT BUG FOUND in every BOTX script (bot_sim / bot_replica / bot_filter / bot_mgmt / bot_clone / botx_adaptive and
  live tracker.py):** setup R = P&L ÷ REALISED risk (E1 + E2 only if E2 filled). Wins come mostly without E2 (small divisor) and
  losses with E2 (big divisor) → a look-ahead that makes a zero-edge scale-in look profitable. Proof: the same-minute RANDOM-side
  placebo earned +233R (CONT) under that metric. With EX-ANTE risk (d × (1 + 0.85 × e2m), fixed at entry):
  BOTX (tp 1, E2 ×2, thr 0.3) −0.121R all years; 2024 −0.056, 2025 −0.033, **2026 −0.028R**; E2 ×2 ≈ no E2 (−0.1207 both).
  → The BOTX "regime edge", the E2 result, the switch PASS (+180 / +198 / +302R) and the BOTX combined-book numbers are ARTIFACTS.
  The real bot's live +$604 / 257 setups (t ≈ 0.9) is consistent with noise.
- Factory walk-forward with ex-ante R (7 invented families × 18 configs, 6-month pick + switch, 20 same-minute random placebos):
  every family FAILS (CONT −78R, EXHFADE −57, RFADE −73, PB240 −74, IGNITE −8, RBO / TWAPMR never ON); BOTX ref −52R.
  Placebo family-wise max: median −1R, q95 +17R (now ≈ 0 as it should be). No regime strategy found in this library.
  The first (ex-post) run is kept as reports/regime_factory_EXPOST_flawed.md.
- Follow-up (user: "E2 has its own target"). The real bot's 173 E2 setups show that when E2 fills: E2 TP = E1's ORIGINAL TP
  (93%), E1's TP moves to ≈ 2× (0.88 stop), and after E2's TP E1's stop goes to entry. Re-simulated with exactly that, ex-ante
  risk 2.7 × stop: all years −0.123R; 2025–26 −0.041R (t −4.9); 2026 −0.043R; E1 alone −0.035R in 2026; same-minute random side
  −0.05 to −0.06R. BOTX direction beats random by ≈ 0.02R, but stays below cost. The same simulation with REALISED risk gives
  +0.030R in 2025–26 (matching the earlier "edge") → the edge is the metric. Real bot, $ per planned risk per setup:
  −0.020R (t −0.5, 257 setups); its +$604 came from larger lots on the winning setups, not from a positive average.
- Follow-up 2 (user: "yesterday there was profit; find a better metric or better management"). Real bot report re-read
  (same file as data/raw/bots/report_516840166.html): lot does NOT scale with stop (corr −0.03), so $ risk ∝ stop. All the $ comes
  from the widest-stop quartile (stop > $15: 64 setups +$1,033, win 80%); stops < $9.8 lose −$469. Setups without E2 +$562,
  with E2 +$40 (E1 −$288, E2 +$328). Weekly −$259 to +$590.
  History (real mechanics, ex-ante): wider stop is less negative every year, but the RANDOM-side placebo shows the same gradient
  → it is the cost share (cost ÷ stop), not direction. Wide quartile still negative in every year 2016–2026 (2026 −0.020).
  Fixed-lot book negative every year. Honest management grid (reports/botx_honest_mgmt.csv; targets 0.45/1/2/6 × E2 on/off ×
  all/wide-only; net & gross; BOTX vs random side): 2016–24 negative in all 16; in 2025–26 only far targets turn positive
  (best: wide-only, target 6, E2 +0.145R t 1.5, n 271; E1 only target 6 all setups +0.068R t 1.4) but random side earns
  +0.01 to +0.07R with the same management → it is the 2025–26 "let winners run" trend regime (what v1.2 already trades), not BOTX.
  Post-hoc best of 16, t < 2 → no adoption; at most an observation candidate with the honest metric.
- Follow-up 3 (user: E2 limit filled only when price trades THROUGH it, reports/botx_e2_fill.csv): through-by $0 / 0.05 / 0.10 /
  0.20 / 0.50, both E2 styles (shared TP 1R; real-bot own TP). Stricter fill = worse every time (fill-only-through drops the
  touch-and-bounce E2s, which are its best). Shared TP 1R, honest 2026: −0.028 → −0.041R; real-bot style −0.043 → −0.057R.
  Note: under the old metric, RANDOM side in 2026 = +0.063R vs BOTX +0.064R → yesterday's 2026 "profit" was fully the metric.
- Follow-up 4 (user info: lot 0.02/0.04 → 0.03/0.06 in the last ~10 days was a HUMAN risk-setting change, not a bot rule).
  Bot's own closes (65 E1 events, 101 legs): NOT news (3% within 30 min of high-impact USD news = same as TP/SL closes), NOT a
  fixed $ basket, NOT a clean M5 indicator level (stoch ≥ 80 in 46%, RSI ≥ 65 in 20%); random seconds → tick-based; typically
  in profit (66%, median +0.11R after MFE 0.30R) while 5/15-min momentum is still WITH the trade. Rule not identified.
  Counterfactual: holding those legs to their SL/TP would have made $361 vs $443 actual → the early closes added ≈ +$82 here.
  S1 = the same entry logic on a SECOND slot: every S1 opened while an S0 position was still open (median m60 +0.43 A, 5-min
  dip, stop 0.62 A, TP 0.42 R — same as S0); 10 of 26 are opposite to the open S0. Only difference: weaker 4-h trend
  (m240 +0.09 vs +0.49). S1 total −$38.6. Our replica is one-setup-at-a-time, so it omits S1 (immaterial: S1 loses).
- Follow-up 5: early-close rules modelled on the bot's own closes (scripts/botx_early_close.py, reports/botx_early_close.md;
  9 rules: trailing giveback, profit after time, momentum fade, spike take; honest R; random-side placebo). All FAIL:
  2025–26 −0.032 to −0.047R (baseline −0.041), 2026 −0.022 to −0.035R (baseline −0.043). Early closes help a little
  (≈ +0.01–0.02R, matching the bot's +$82), but nothing turns positive. BOTX beats its random-side placebo by ≈ +0.02–0.03R
  under every rule → the entry has a small real directional tilt, about half of the ≈ 0.05R cost per setup.
- 2026-11-27 USER DECISION: BOTX REMOVED from the live service (scripts/run_live.py: no BOTX signals, no monthly re-tuning, no
  brief line). tracker.py / notify.py / botx_config.py keep their BOTX code paths, now unused. data/live/botx_config.json and
  botx_seed_monthly.csv were left in place. Tests 54/54 pass; replay 2026-11-02 → 06 runs with V12 / REV2 only.
- 2026-11-27 USER DECISION: BOTX REMOVED from the live service (run_live.py no longer builds BOTX signals, monthly config or
  the brief line; tracker/notify BOTX branches are dead code). Tests 54 pass; replay 2026-11-02 → 05 shows no BOTX messages.

## 2026-11-27 — INTRA-5 funnel (docs/INTRA5.md; scripts/intra5_build.py, intra5_model.py; reports/intra5.md) — one run, pre-registered
Candidates: BOTX pullback trigger (15-min cool-down) + v1.2 level breaks, BOTH sides as rows (≈ 54 candidates/day); template:
market, stop 1 × H1 ATR, no TP, 16:55 NY / news exit, FxPro Raw, honest R. Monthly LightGBM, TRAIL12 (12-month window);
5/day threshold from the previous 3 months' OOS scores; v1.2 book (≤ 3 open). Placebos: P-SIDE and P-PICK, 20 seeds each.
- Raw trigger side (no model) with this template: 2025 +0.041, 2026 +0.032R (2016–23 −0.05 to −0.16).
- TRAIL12: **2025–26 +0.092R/trade (t 3.0), 2.6 trades/day, +143R**; 2024–26 +0.066 (t 2.65); STANDARD costs 2025–26
  +0.078; 2017–23 −0.066 (regime-dependent, as expected). Placebos 2025–26: P-SIDE median −0.030 / q95 +0.004; P-PICK median
  +0.018 / q95 +0.071. EXPANDING window +0.049 (t 1.7) → the trailing-12-month window helps.
- Gates: G1 ✗ (2.6/day < 3: the ≤ 3-open book with day-end holds caps the count), G2 ✓, G3 ✓ → **NEAR MISS**.
- vs v1.2 (2026 replay window, 167 days): daily corr −0.11, 15 of 669 entries overlap; v1.2 49.0R (DD −9.0, ret/DD 5.47);
  + INTRA-5 at 0.5R 84.5R (DD −11.9, ret/DD 7.08); at 1R 120.1R (DD −18.5, 6.50). INTRA-5 alone in 2026: +71R, DD −35.8R.
- Caveats: 2026 has been looked at many times today (the pullback trigger and the "hold to day end" idea both came from
  2025–26 observations), so this is not a clean holdout; P-PICK q95 (+0.071) is close to the result; months swing −15R to +42R.
  → probation candidate (demo, 0.5R, kill rule), per the user's probation track.
- INTRA-5 standalone, position cap (user: judge it alone, open as many as it wants; POST-HOC book change, same model,
  threshold and template; reports/intra5_nocap.md). 2025–26 net R/trade, t, trades/day, total, ret/DD (daily):
  max 3: +0.092, t 3.0, 2.6/day, +143R, 3.99 | max 5: +0.100, t 4.0, 3.6/day, +218R, 4.45 |
  **unlimited: +0.122, t 6.3, 5.6/day, +414R, DD −57R, ret/DD 7.26** (STANDARD +0.109); 2024–26 +0.101 (t 6.2).
  Placebos with no cap: P-SIDE q95 −0.003, P-PICK q95 +0.064 → beats both; all pre-registered gates would pass.
  2017–23 −0.069 (regime track). Risk: up to 33 positions open together (avg 5.8), worst day −24R, best +84R at 1R/trade —
  the gain comes from stacking same-side trades on trend days (like v1.2's level stacking). Needs small per-trade size.
- 2026-11-27 INTRA-5 EA bridge built (user: EA + Python, 1% risk/trade): src/tsr/intra5.py (shared logic), scripts/intra5_train_live.py
  (monthly model + threshold → models/intra5_live.pkl), scripts/run_intra5.py (signal writer → MT5 Common\Files\intra5_signals.csv),
  mql5/INTRA5_Bridge.mq5 (compiled 0 errors; demo-only unless InpAllowReal; risk %, optional max-open / open-risk / daily-loss
  caps, time exit via global variables), docs/INTRA5_EA.md. Parity (scripts/intra5_parity.py, 120-day buffer): all 120 test
  minutes found; score diff median 0, max 0.015; Nov-2026 thresholds live 0.555 vs research 0.564 (227 vs 243 selected minutes).
  Same-minute level-break tie order made deterministic (research build used an unstable sort; immaterial). NOTE: the MT5
  login at build time was a REAL account (trade_mode 2). Live selection runs ~10–17/day in Nov 2026 (above 5/day: volatile month).
- EA v1.10: Strategy Tester mode (reads Common\Files\intra5_signals_hist.csv in server-time epochs, OnTick processing, demo
  guard bypassed in the tester). scripts/intra5_export_mt5.py exported 3,389 walk-forward signals 2025-01 → 2026-11
  (research avg +0.122R, Raw). Compiled 0 errors / 0 warnings. MT5 tester run not done yet (user runs it).
- MT5 STRATEGY TESTER (user, FxPro-MT5 Demo account, 1-minute OHLC, history quality 99%, 2025-01-02 → 2026-11-26, deposit
  $3,000, 1% equity risk/trade, no caps): 3,381 trades of 3,389 signals; net +$33,667 (final ≈ $36.7k); PF 1.20; win 49.7%;
  avg win $121.5 / avg loss $99.6 (≈ +0.10R per trade, vs research +0.122 Raw / +0.109 STD) → INDEPENDENT CONFIRMATION of the
  edge with broker costs. Risk: equity DD 54.7% ($31.6k), balance DD 44%; Jan–Jul 2026 drawdown/flat (≈ $17.9k → ≈ $9k);
  gains concentrated in Dec-2025/Jan-2026, Aug-2026, Oct–Nov-2026; Z-score −36.5 (wins and losses cluster: stacked same-side
  trades on trend days, effective sample smaller than 3,381). Profit mostly booked at the 16:55 NY time exit (23:xx server).
- MT5 tester at 0.25% risk with a $3,000 deposit: only 392 of 3,389 signals opened (−$101, PF 0.91). INVALID test: risk $7.5
  per trade is below the 0.01-lot minimum (0.01 lot = 1 oz → risk = stop $; 2026 stops $20–40), so the EA skipped every
  signal whose stop was > $7.5 → only the small-stop (low-volatility, high cost-share) signals were traded (Jan–Mar 2025 +
  a few Jul–Aug). Rule: equity must be ≥ max stop $ ÷ risk% (≈ $40 ÷ 0.25% = $16k; ideally ~$100k for fine lot steps).
- MT5 tester at 0.25% risk, $100,000 deposit (valid; 1-min OHLC, 2025-01 → 2026-11, FxPro demo costs): 3,383 trades;
  net +$162,165 (+162%); PF 1.32; win 49.7%; avg win $394 / avg loss $292; ≈ +0.11R per trade; Sharpe 2.94; recovery
  factor 3.28; equity DD max 16.9% ($49.4k) / relative 18.7%; balance DD 12.5%. 2026 Jan–Jul still a flat/down stretch
  (≈ −18% from the Jan peak), big gain Aug 2026. → 0.25% is the workable size; forward demo is the real test (2026 not clean).
- INTRA-5 diagnostics (scripts/intra5_diag.py, reports/intra5_diag.md; no-cap book; 2017-23 / 2024-26 avg R):
  stacking IS the edge in the regime: 11+th signal of the day −0.113 / +0.154; 11+ same-side already open −0.114 / +0.192;
  days with 21+ trades +3.5R/day (std 19) and give 221 of 515R; 87% of days are one-sided. Score rank within month is the
  most robust lever: top 10% +0.060 / +0.171 (positive even in 2017–23), bottom 25% −0.112 / +0.016. Entry hour: 18–02 NY
  +0.059 / +0.199 (longest holds), 12–17 NY weakest. 3-month ON/OFF switch HURTS (2024–26 515R → 275R): the bad months come
  right after the best ones. Bad 2026 months: Feb −9.6, Mar −11.3, May −13.1, Nov −21.6R.

## 2026-11-27 — INTRA-5 improvement round (docs/INTRA5_IMPROVE.md, scripts/intra5_improve.py, reports/intra5_improve.md; 7 variants at once)
Per period 2017-23 / 2024-26 (R per risk, daily Sharpe, maxDD R, ret/DD):
V0 −0.069/+0.101, Sh −0.86/1.32, DD −815/−96, 5.34 | A score size −0.052/+0.114, Sh −0.49/1.42, ret/DD 5.90, worst day −50R (2× V0) |
B 3.75/day −0.057/+0.123, Sh −0.61/1.47, DD −76, 6.38 | **C ensemble3** −0.058/+0.103, Sh −0.71/1.33, **DD −73, 7.18** |
**D regression on R** −0.010/**+0.211**, Sh −0.08/**1.62**, DD −170, 6.06, total 2024-26 1,032R vs 515R | C+A 6.14 | C+B 6.80.
All six pass the gate (Sharpe up in both periods, ret/DD ≥ V0, R ≥ V0 − 0.01).
D checks (scripts/intra5_check_D.py): placebos 2024-26 P-SIDE q95 +0.033, P-PICK q95 +0.035 vs D +0.211; only 38% of D's
picks are V0's; better than V0 in 8 of 10 years (2021, 2023 worse); 2025-26 +0.238R but maxDD −128R (V0 −57R): D picks
higher-variance trades → same risk needs ≈ half the size per trade. E (with v1.2, 2024-26): v1.2 alone Sharpe 1.34, ret/DD
6.6; + V0 at 0.5R 1.86 / 8.2; + D at 0.5R 1.92 / 6.6. In 2019-23 adding INTRA-5 hurts (regime).
- C+D (3-seed LightGBM regression on R, scripts/intra5_cd.py, reports/intra5_cd.md; one planned test). 2017-23 / 2024-26 / 2025-26:
  R −0.012 / +0.195 / +0.237; daily Sharpe −0.10 / 1.48 / 2.05; maxDD −539 / −169 / −116R; ret/DD −0.24 / 5.63 / 6.63
  (V0: −0.069 / +0.101 / +0.122; Sh −0.86 / 1.32 / 1.64; DD −96 / −57; ret/DD 5.34 / 7.26. C: ret/DD 7.18 / 8.07).
  Placebos 2024-26 q95 +0.034 / +0.025. Verdict: C+D ≈ D (ensemble gives seed robustness, little else). Risk-adjusted vs V0:
  Sharpe higher, ret/DD about equal (bigger R per trade comes with bigger swings → half the size per trade); main gain is
  robustness out of regime (2017-23 ≈ 0 instead of −0.07). Exported for the MT5 tester: Common\Files\intra5_signals_hist_cd.csv.
- MT5 STRATEGY TESTER, C+D (intra5_signals_hist_cd.csv, 0.125% risk, $100k, 1-min OHLC, 2025-01 → 2026-11, FxPro demo costs):
  3,233 trades (of 3,254); net +$145,724 (+146%); PF 1.50 (V0 @0.25%: 1.32); recovery factor 5.26 (3.28); Sharpe 3.29 (2.94);
  equity DD max 11.2% (16.9%), relative 18.2% (early-2025 dip, same as V0's 18.7%); win 43.6%, avg win $309 / avg loss $158;
  ≈ +0.21R per trade (research +0.237). Half the risk per trade, about the same return, smaller drawdowns, smoother 2026.
  → C+D confirmed by MT5; candidate for the live service (3 regression models monthly), 0.125% per trade.
- 2026-11-27 LIVE SERVICE SWITCHED TO C+D (user): intra5_train_live.py trains 3 LightGBM regressions (seeds 0/1/2) per month,
  threshold from the previous 3 months' ensemble scores; run_intra5.py scores with intra5.predict (mean expected R) and retrains
  automatically if the saved model is the old classifier. Nov-2026 parity: threshold live 0.463 vs research 0.469; score corr
  0.992; selected minutes 182 vs 179 (170 common); live-path features vs research: score diff median 0 (max 0.23, one
  same-minute multi-break tie). EA v1.20: default InpRiskPct 0.125 (was 1.0), compiled 0 errors, copied to both terminals.

## 2026-11-27 — INTRA-5 C+D management round (docs/INTRA5_MGMT.md, scripts/intra5_mgmt.py, reports/intra5_mgmt.md; 8 variants vs M0)
Same entries (M0 reproduces the research R exactly, corr 1.00). 2024-26 R / daily Sharpe / maxDD / ret÷DD:
M0 (no target) +0.195 / 1.48 / −169 / 5.63 | TP1 +0.033 / 0.55 | TP2 +0.134 / 1.49 / −106 / 6.22 | TP3 +0.154 / 1.44 / −148 / 5.11 |
P1 (½ at 1R) +0.114 / 1.27 | P1BE +0.081 / 0.99 | BE1 +0.128 / 1.12 | ATR TRAIL +0.049 / 0.62 | **M8 (user's AI-service rule) +0.054 / 0.72 / 2.11**.
ALL FAIL the gate. INTRA-5's edge is the fat right tail (avg win +1.73R vs avg loss −0.89R); every rule that banks early or
trails cuts it (M8 −72% of R). Only TP2 is close on risk-adjusted terms (smaller DD −106 vs −169, ret÷DD 6.2 vs 5.6) but
gives up 0.06R per trade and is worse in 2017-23 → not adopted. Same lesson as v1.2 phase 3e. M0 stays.
- EA v1.30: optional take-profit input InpTargetR (R multiple of the stop; 0 = none, the tested best). Compiled 0 errors,
  copied to both terminals, for the user's MT5 check of TP2 (research 2025-26 TP2: +0.176R, DD −80R vs M0 +0.237R, DD −116R).
- MT5 TESTER, C+D with TP 2R (EA v1.30, 0.125%, $100k, 1-min OHLC, 2025-01 → 2026-11): 3,233 trades; +$97,237 (+97%); PF 1.39;
  recovery 6.84; Sharpe 4.19; equity DD max 7.2% / relative 12.4%; win 45.8%; avg win $234 / loss $141; largest win $476.
  vs no target (same run otherwise): +146%, PF 1.50, recovery 5.26, Sharpe 3.29, DD 11.2% / 18.2%. Return ÷ max DD ≈ equal
  (13.5 vs 13.0); TP2 smoother (Sharpe +27%), but in 2017-23 research TP2 is worse (−0.059 vs −0.012R/trade) → if the regime
  ends TP2 loses more. Choice left to the user.
- 2026-11-27 USER DECISION: INTRA-5 demo runs C+D with TP 2R (EA v1.40 defaults InpTargetR = 2, InpRiskPct = 0.125). Kill rule:
  stop and review at a 20% drawdown; review after 3 months / 300 trades vs the MT5 test (+0.17R/trade, DD ≤ ~12%).

## 2026-11-27 — Low-correlation partners for INTRA-5 (two parallel agents, one pre-registered run each)
- INTRA-NQ (docs/INTRA_NQ.md, scripts/intra_nq_*.py, reports/intra_nq.md): INTRA-5 C+D machine on NAS100. FAIL. Daily corr with
  INTRA-5 TP2 −0.047 (independent) but no stable edge: R by year 2024 −0.233, 2025 −0.018, 2026 +0.138 (seen data); 2024→end
  −0.034 (t −1.65); raw trigger side negative every year 2016–26; combined ret/DD with INTRA-5 6.29 → 2.95 (0.5) / 1.45 (1.0).
- INTRA-REV (docs/INTRA_REV.md, scripts/intra_rev_*.py, reports/intra_rev*.md): gold mean reversion (failed breaks, TWAP stretch,
  day-extreme rejection; stop 0.75 ATR, TP 1R, 90-min time stop). Diagnosis: INTRA-5 wins on trend days (trend ratio 0.57 vs
  0.43), failed breaks don't separate days. Result FAIL: 2025→end +0.042 (t 2.7) but 2024→end 0.000; corr with INTRA-5 +0.13 /
  +0.16 (positive: the model learned to fade pullbacks INSIDE trend days: +0.78R/day on INTRA-5 winning days, −0.29 on losing
  days); combined ret/DD 6.22 → 4.45 / 3.35. No range-day reversion edge found in gold with this machinery.
- Existing low-corr partner remains v1.2 (corr −0.11 with INTRA-5; combined Sharpe 1.34 → 1.86 at 0.5R, 2024-26).
- 2026-11-27 USER DECISION: demo PORTFOLIO = v1.2 (0.25%/R, 2× for top 2%, ≤3 open) + INTRA-5 C+D TP2 (0.125%). Combined book
  (scripts/combo_v12_intra5.py, reports/combo_v12_intra5.md), daily corr 0.008 (2024-26) / −0.059 (2025-26):
  2024-26 Sharpe 1.87 vs 1.34 (v1.2) / 1.46 (INTRA-5), ret/DD 6.84; 2025-26 Sharpe 2.41, ret/DD 8.54, DD ≈ 10.4%.
  In 2019-23 INTRA-5 drags (regime). Build: run_live.py writes accepted V12 signals to Common\Files\v12_signals.csv (+weight
  column; --no-bridge to disable); EA v1.50 reads an optional weight column (risk × weight); second EA instance (magic 550012,
  0.25%, no target). Both services running in terminal tabs (INTRA5 signals, v1.2 signals); Telegram not configured (dry).

## 2026-11-27 — SWING-D, multi-day gold book (docs/SWING_D.md, scripts/swing_d_*.py, reports/swing_d.md; one pre-registered run)
6 decisions/day (both sides), stop 1 × daily ATR (median $83 in 2025-26), exit 16:50 NY on the 2nd trading day after, swap
included; 3-seed regression on a 24-month window (training rows must exit before the test month), ~3 trades/day.
- 2024→end +0.228R (t 6.8), Sharpe 1.66, DD −45R; 2025→end +0.298; TP2 ≈ same. 2018-23 −0.027 (t −1.3).
- By year: 2024 +0.112, **2025 +0.561, 2026 −0.025**; 69–76% longs in 2024-26 → the result leans on gold's 2025 bull run;
  2026 is flat. Placebos 2024→end: P-SIDE q95 +0.104 (median +0.048: random sides earn in the bull), P-PICK q95 +0.077 → beaten.
- Daily corr 2024→end: INTRA-5 +0.101, v1.2 +0.102 → **G4 fails by a hair**. Portfolio v1.2 + INTRA-5 0.5 (+ SWING-D 0.5):
  ret/DD 7.12 → 8.11, Sharpe 1.89 → 2.17 (G5 pass).
- Verdict per pre-registration: **FAIL** (G4). Near miss; the edge is concentrated in 2025 and flat in 2026 → at most a paper
  observation candidate (user decision). Live stack untouched.

## 2026-11-27 — CONFIRM lab phase 1: price-action confirmations as an entry step (docs/CONFIRM.md, scripts/confirm_lab.py, reports/confirm.md, reports/confirm_summary.txt)
7 confirmations (ENGULF, PIN, FOLLOW, RETEST, BREAKCONF stop-entry, INSIDE break, MOMO3), 30-min M5 window, on A = INTRA-5 C+D
picks and B = raw trigger side; vs IMMEDIATE, SAME-IMMEDIATE (same candidates entered at once) and a same-delay random placebo.
- ALL 14 gate checks FAIL. Set A 2024-26 avg R: immediate +0.195 (954R); ENGULF +0.274 / PIN +0.258 / MOMO3 +0.250 / FOLLOW
  +0.233 but they keep only 32–45% of trades → total R 396–600 (−37 to −58%) and no gain in 2017-23 → pure filtering.
- KEY LESSON: the confirmed candidates were great if entered AT ONCE (SAME-IMMEDIATE FOLLOW +0.670, MOMO3 +0.636), but waiting for
  the confirmation pays away almost all of it (+0.233 / +0.250): the confirmation costs exactly the move it waits for. Delay
  placebo ≈ immediate (+0.19) → waiting itself is neutral; the confirmation only identifies winners after the fact.
- Structural stops (confirmation candle's extreme): 2024-26 R per trade up (ENGULF +0.423, INSIDE +0.349) with win 15–25%, but
  2017-23 −0.20 to −0.37 and t lower → tight-stop leverage on trend days, not robust.
- Set B (raw trigger): no confirmation creates an edge (best ENGULF +0.037 vs placebo +0.019; 2017-23 −0.115).
- CONFIRM phase 2 (scripts/confirm_phase2.py, reports/confirm_phase2.md): 27 candle-shape features (M5/M15/H1 body, wicks,
  engulf, pin, inside/outside, run with the trade, range/ATR) added to INTRA-5 C+D. 2024-26 R +0.195 → +0.231, Sharpe 1.48 →
  1.76, ret/DD 5.63 → 6.54 (2025-26 Sharpe 2.05 → 2.36), but 2017-23 −0.012 → −0.040 → pre-registered gate FAIL (needed both
  periods). Candle features carry 9% of gain importance (top: H1 range/ATR, H1 wick with the trade). Regime-only help; a
  candidate for a future INTRA-5 v2 only if the user unfreezes it.
- Parked ideas for later use (candle features for INTRA-5 v2, SWING-D, 2R vs no target): docs/PARKED_IDEAS.md

## 2026-11-27 — FLOW-T, short trades from tick flow (docs/FLOW_T.md, scripts/flow_t_ticks.py, flow_t_model.py, reports/flow_t.md; one run)
489 days of FxPro GOLD ticks → per-minute flow features (burst, uptick/downtick imbalance 1/5/15 min, efficiency/absorption,
late push, longest run, relative spread). Candidates 8.8/day (burst ≥ 2 or |imb5| ≥ 0.25), both sides; stop 0.5 × H1 ATR,
TP 1R, 30-min time stop; 6-month walk-forward 3-seed regression, 5/day. Test 2025-09 → 2026-11: −0.041R (t −2.1), both halves
negative; random-side placebo median −0.041 (identical) → the tick-flow features carry NO directional information at 5–30 min.
Raw both-sides −0.064 (= cost of the short template). Uncorrelated (−0.05 / −0.02) but adding it lowers portfolio ret/DD
9.96 → 7.30. FAIL. Fits earlier findings: after an entry gold is close to a random walk; spread spikes = volatility, not direction.

## 2026-11-28 — QUIET-FADE, reversion only on forecast-quiet days (docs/QUIET_FADE.md, scripts/quiet_fade_*.py, reports/quiet_fade_check.md, reports/quiet_fade.md; one pre-registered run)
- Check: walk-forward 01:59 range forecast (corr 0.33); quietest 40% → INTRA-5 +0.33 vs +0.92 R/day (not monotonic: Q1 and Q5 both bad), model-free reversion −0.052 vs −0.064 R/trade (noise) → weak GO.
- Run (TWAPX / SESSREJ / PDFAIL, stop 0.2 × expected range, TP 1R, 90-min, C+D machine 24-month window, 3/quiet day): 2024→end −0.060R (t −2.1), 2025→end −0.040, 2017-23 −0.164; below both placebos; corr INTRA-5 +0.03 / +0.06; portfolio ret/DD 6.84 → 6.19. **FAIL, all 9 gates.** It also loses on INTRA-5's losing days (−0.31 R/day) → forecast-quiet days are not reversion days in gold; no fade edge after costs. Live stack untouched.

## 2026-11-28 — RANGE-SPENT quick check (scripts/range_spent_check.py, reports/range_spent_check.md; criterion fixed first) — **STOP**
- Days that used ≥ 1× the 01:59 forecast range by 10:00 / 11:00 NY: the rest-of-day fade move ≈ 0 E in every bucket (no give-back); INTRA-5 is BETTER on those days in 2024→end (+0.81/+0.89 vs +0.70/+0.65 R/day), so no hedge; model-free fade rule +0.25 / +0.12R on 49 / 102 trades (t < 1), 2017-23 −0.01 / −0.13. Third intraday gold reversion idea to fail (after INTRA-REV, QUIET-FADE).

## 2026-11-28 — GOLD vs SILVER pair, quick check (scripts/gs_pair_check.py, reports/gs_pair_check.md; rule fixed first) — **STOP**
- Dollar-neutral pair at the 16:49 NY close after a k-day gap (|z| ≥ 1), held h days, k,h ∈ {1,3,5}, reversion and momentum (18 cells), FxPro costs (pair ≈ 21 bp round trip, silver 19) + swap. Gross is ≈ 0 before costs (±3 bp/day; momentum-ish in 2017-23, reversion-ish in 2024→, not stable); net negative in all 18 cells. Corr with INTRA-5 ≈ 0 (independent, but no edge). Idea closed.

## 2026-11-28 — Liquidity sweeps at levels, descriptive (scripts/level_sweep_stats.py, reports/level_sweep_stats.md; user question)
- First sweep per day of PDH/PDL/PWH/PWL (wick beyond, close back inside), 02:00–14:00 NY, vs a no-level placebo of the same shape.
  P(price goes 1 × H1 ATR away before any close beyond the level): real levels 0.13–0.20 vs placebo 0.10 (2 ATR: 0.06–0.12 vs
  0.05) → levels DO hold price more than random. But 90–95% of swept levels are closed beyond later the same day. With-H4-trend
  rejections slightly better (0.18–0.19 vs 0.16–0.17 at 1 ATR). Break-even for a 1-ATR target with a tight stop ≈ 20% + costs
  → ≈ 0 before costs, consistent with KLR / FB2 / PDFAIL / PWREJ failures. Tradeable only if a subset reaches ≳ 30%.

## 2026-11-28 — SWEEP CONDITIONS MAP (scripts/sweep_map.py, reports/sweep_map.md; rule fixed first) — **NOTHING FOUND**
- Sweeps of PD/PW/ASIA levels on M1/M5/M15/H1 candles (wick beyond, close back inside), trade = next open, stop beyond the
  sweep extreme, 1-ATR target, day-end exit, FxPro Raw. Real levels beat the no-level placebo on every TF (P(target first)
  M1 0.16–0.18 vs 0.07–0.12, M5 0.25–0.27 vs 0.11–0.16, M15 0.32–0.33 vs 0.18–0.21, H1 0.39–0.40 vs 0.26–0.29), but the
  stop widens with the TF so break-even rises with it (H1 0.47–0.49): gross R < 0 on every TF in both periods.
- 620 cells (single + pairs of level/session/approach/touches/wick/reclaim/H4): 0 pass (≥ 30% and net > 0 in 2017-23 AND
  2024-26). Best: M15 deep wick (≥ 0.4 ATR) +0.05 to +0.10 net in 2024-26 but −0.09 to −0.13 in 2017-23 (regime). Topic closed.

## 2026-11-28 — USD-driven vs gold-specific moves, quick check (scripts/usd_split_check.py, reports/usd_split_check.md; rule fixed first) — **STOP**
- Gold's 30/60-min move split by a rolling 20-day β on synthetic DXY (median β −0.99; USD explains ≈ 22% of move variance) into USD part
  and residual. Forward 60-min correlation with the residual −0.005, with the USD part −0.004, with the raw move −0.006 → no
  information in either part. Trades (|z| ≥ 1.5, stop 1 H1 ATR, 60/120-min exit): every family, both CONT and REV ≈ −cost
  (2017-23 −0.10 to −0.13R, 2024-26 −0.00 to −0.06R); RES vs RAW differences ±0.03. Corr with INTRA-5 ≈ 0. Idea closed.

## 2026-11-28 — SMC-CD, SMC events in the C+D machine (docs/SMC_CD.md, scripts/smc_cd_*.py, reports/smc_cd.md; one pre-registered run) — **FAIL**
- Candidates: M5 sweep, M15 equal-highs/lows sweep, M15 displacement BOS, M5 CHoCH (≈ 20/day), both sides as rows, INTRA-5 C+D TP2
  template and machine. 2024→end +0.022R (t 1.3, placebo q95 +0.024), 2025→end +0.075 (t 3.4, beats placebos), 2017-23 −0.083.
- Daily corr with INTRA-5 +0.39 / +0.46: the model ignored the SMC labels (with-trigger 47% of picks, +0.019 vs against +0.026) and
  re-learned INTRA-5's trend context (−2.1 R/day on INTRA-5 losing days, +3.4 on winning days). Portfolio ret/DD 6.84 → 5.37.
  Both verdicts FAIL (SMC edge: G1–G3; partner: G4–G5). SMC closed for good.

## 2026-11-28 — PORTFOLIO RISK, day-level rules for v1.2 + INTRA-5 (docs/PORTFOLIO_RISK.md, scripts/portfolio_risk.py, reports/portfolio_risk.md; one run)
- ret/DD (2019-23 / 2024→11-05 / 2025→11-05): B0 (v1.2 1 + INTRA-5 0.5) 0.70 / 6.84 / 8.54; **ERC (monthly inverse-vol weights,
  sum 1.5) 1.15 / 7.28 / 10.30, Sharpe up in all three → PASS**; VT, DDC, ERC+VT FAIL (DDC great in 2024-26 but kills 2019-23).
  ERC now ≈ v1.2 1.19 / INTRA-5 0.31 (0.30% / 0.078% per trade at 1R = 0.25%).
- Kill-rule risk (block bootstrap): at current sizes P(20% DD within 1 year) 2.8% on 2024-26 data but **26%** if the 2019-23
  regime returns (median 1-yr max DD 15%); ERC 0.1% / 11%. Recommendation to the user, live stack unchanged until they decide.

## 2026-11-28 — BURST SCALP quick check (scripts/burst_scalp_check.py, reports/burst_scalp_check.md; user idea: many quick scalps at every burst; rule fixed first) — **STOP**
- M1 burst (range ≥ 3× / 5× the median of the last 60 bars), next-open entry with or against it, target 0.25/0.5 × burst range,
  stop 1 × range, 5-min exit. GROSS R ≈ 0 in every cell (CONT −0.02 to −0.05, REV +0.01 to +0.025: a tiny snap-back) while costs
  are 0.05–0.39R per scalp → net −0.03 to −0.41R everywhere. Only 2–13 bursts/day exist (not 200–300). Cost-wall table:
  break-even direction accuracy 61–66% at 1 min, 55–57% at 5 min (2025-26). High-frequency retail scalping on FxPro gold closed.
- 2026-11-28 v1.2 MT5 tester file: scripts/v12_export_mt5.py → Common\Files\v12_signals_hist.csv (409 trades 2025-01-03 → 2026-11-05,
  130 of them 2× written as two rows since the EA tester ignores `weight`; ids unique per stacked minute). Research: +85.0 weighted R,
  +0.155R per trade. For the INTRA5_Bridge tester with InpTargetR = 0.

## 2026-11-28 — MT5 tester, v1.2 alone and combined with INTRA-5 (reports/mt5_combined.md; user's runs, FxPro demo, 2025-01 → 2026-11)
- v1.2 (0.25%, no TP, v12_signals_hist.csv): +21.6%, PF 1.46, balance DD 3.4% — research +21.25% → independent confirmation of v1.2.
- Combined with INTRA-5 TP2 (0.125%): +132% compounded, max DD −10.7%, return/DD 12.3, daily Sharpe 2.79, 5 losing months of 23,
  daily corr −0.04. ERC sizes (linear rescale): +90%, DD −7.9%, return/DD 11.5, Sharpe 2.94 → smoother, not better on ret/DD here.
- 2026-11-28 USER DECISION: keep the current demo sizes (v1.2 0.25%/R with 2× top 2%, INTRA-5 C+D TP2 0.125%); ERC not adopted
  (MT5 2025-26: current ret/DD 12.3 vs ERC 11.5). Revisit ERC if INTRA-5's regime weakens (bootstrap: 26%/yr risk of a 20% DD
  at current sizes if the 2019-23 regime returns).

## 2026-11-28 — INTRA-5 smaller stop on the same entries (scripts/intra5_stop_check.py, reports/intra5_stop_check.md; user: smaller stop for small accounts) — **NO**
- Live S1.0/TP2: 2024-26 +0.134R, ret/DD 6.22, Sharpe 1.49; 2025-26 +0.176, 7.17, 1.98; 2017-23 −0.059.
- S0.75/TP2 +0.072 / ret/DD 3.15; S0.75/TP2.67 +0.118 / 4.86; S0.5/TP2 ("reduce both") −0.012 / −0.27 (edge gone);
  S0.5/TP4 +0.118 / 4.22. 2017-23 worse in all (−0.09 to −0.22). All fail the gate: the 1-ATR stop is part of INTRA-5's edge
  (tight stops are hit by noise before the trend pays). Small accounts: halving the stop halves the minimum account but kills the result.

## 2026-11-28 — GRID-LAB, neutral gold grid + drawdown layers (docs/GRID_LAB.md, scripts/grid_lab.py, reports/grid_lab.md; user idea; one run) — **NO cell works**
- 02:00–16:55 NY grid around the 02:00 open, 1 oz per layer, TP one step back, steps $3 / $6, $4,000 account; layers: max 5 layers,
  edge stop, −$80 basket stop, news flat, skip forecast-Q5 days (H1 ATR median 2024 $5 → 2025 $9 → 2026 $18).
- Baseline G0 ($3): 2025→end −$32,235 (−806% of $4k), worst day −$2,079. All layers (G6): $3 −$3,240, $6 −$5,417 over 2025→end,
  max equity DD −$1,260 to −$3,540 per year (31–89% of $4k). Layers cut the losses ~10× but every one of 14 cells loses in 2024,
  2025 and 2026 (daily t −1.2 to −9.6); grids win 52–65% of days and still lose. Gold trends inside the day (the same fact INTRA-5
  earns from), so a neutral grid is structurally short that edge. Grid closed; don't re-propose.

## 2026-11-28 — INTRA-F Phase A, fixed-dollar stop feasibility map (docs/INTRA_F_PLAN.md, docs/INTRA_F.md, scripts/intra_f_a_map.py, reports/intra_f_a_map.md)
- INTRA-5 candidates, both sides, 2025-07 → 2025-12 only, stops $10/$15/$20 × exits NONE/TP2/TP3/TIME120, 7 conditions (single + pairs).
  Formal GO (89 viable cells), but only exit NONE works and the top branches are one month: stop_atr < 0.7 @ $15 = Oct-2025 shorts
  (+0.73) — Nov/Dec negative; noise ≥ 0.3 carried by Oct/Dec; with- and against-trigger sides equal (+0.170) → convexity of a
  tight stop + no target in a trending month, not selection skill. Awaiting the user before Phase B (adds a month-concentration rule).
- 2026-11-28 INTRA-F Phase A2, candidate-source tournament (scripts/intra_f_a2_*.py, reports/intra_f_a2.md; C+D machine per family,
  $15 stop no target, TEST 2025-07 → 12): USEFUL = PULLBACK, LEVEL, DAYEXT (+0.234, best vs placebo, no losing month), COMPRESS,
  IMPULSE; TIMEGRID highest R (+0.30) but one month + random sides earn +0.22 there (timing/regime, not direction); pooling all 8
  families hurt (85% one month). Breakout moments (day-extreme, level breaks) carry the most direction skill.
- 2026-11-28 INTRA-F Phase B (scripts/intra_f_b.py, reports/intra_f_b.md): SEPARATE per-source C+D books on DAYEXT/LEVEL/IMPULSE/
  COMPRESS/PULLBACK, $15 stop no target → PASS: 26.5 trades/day, +0.213R (t 9.1), skill +0.13 over random side, all 9 months positive
  (2025-04→12), corr INTRA-5 0.33. Joint models fail. Risk: up to 75 open positions, worst day −59R, DD −156R in 6 months. 2026 untouched.
- 2026-11-28 INTRA-F Phase B2, open-position caps (scripts/intra_f_caps.py, reports/intra_f_caps.md): none +0.21R / cap 20 +0.16 /
  cap 10 +0.10 (viable, barely) / cap 5 +0.03 / cap 3 −0.01 in 2025-07→12 (ROBUST window ≈ +0.20 for all). Stacking carries the edge;
  cap 10 still means −$1,114 DD in 6 months at 0.01 lot (≈ 37% of $3k) → realistic account ≈ $8–10k (cap 10) or $15k+ (no cap).
- 2026-11-28 INTRA-F Phase C, exit heads (scripts/intra_f_c.py, reports/intra_f_c.md): per-exit models choosing NONE/TP2/TP3/TIME120 →
  +0.180R / 780R vs NONE +0.213R / 890R (2025-07→12) → exit NONE stays; trades given a target earned only +0.05 to +0.07R.
- 2026-11-28 INTRA-F Phase D stress tests (scripts/intra_f_d.py, reports/intra_f_d.md): STANDARD costs +0.204, spread ×2 +0.200, entry
  +1/+2 bars +0.207/+0.200, seeds 3/4/5 +0.209 (93% same picks) vs +0.213 (2025-07→12) → robust; cleared for the one-shot 2026 test.
- 2026-11-28 INTRA-F Phase D2, final selection layer (scripts/intra_f_d2.py, reports/intra_f_d2.md): TOP-7 (best per-family scores,
  ≈ 11/day) +0.374R, DD −95R; CONSENSUS (two families agree within 30 min, ≈ 14/day) +0.336R, DD −83R, ret/DD 8.8 vs SEPARATE
  +0.213R, DD −156R, ret/DD 5.7 (2025-07→12). Both qualify as 2026 candidates next to SEPARATE.
- 2026-11-28 INTRA-F Phase E, one-shot 2026 test (scripts/intra_f_e.py, reports/intra_f_e.md): SEPARATE +0.089R (t 4.1, 22/day) PASS;
  TOP-7 +0.189R (t 4.9, 7.4/day, ret/DD 3.0) PASS; CONSENSUS +0.094 FAIL (one month 62%). Half the 2025 edge; corr with INTRA-5
  0.55–0.61 in 2026 (not a diversifier). EA mql5_intraf/INTRAF_Bridge.mq5 (fixed lot, magic 550020) compiled in both terminals;
  tester files intraf_signals_hist_{separate,top7,consensus}.csv. No live service.
- 2026-11-28 INTRA-F Phase H, 2017–2026 (scripts/intra_f_h*.py, reports/intra_f_h.md): 2017-23 negative for SEPARATE/TOP-7 with the $15 stop
  (−0.026 / −0.016) and clearly negative with a 0.9-ATR stop (−0.104 / −0.093); positive only 2024–26 (2025 best). A regime strategy
  like INTRA-5 (corr 0.35–0.80), not an all-weather one.
- 2026-11-28 INTRA-F Phase A3, source tournament round 2 (scripts/intra_f_a3*.py, reports/intra_f_a3.md): 7 new families on 2025; only
  PREVBAR (previous-H1-candle break) useful (+0.249R, skill +0.16); REFPX / SECOND-PUSH / MA-TURN fail; HTFEXT / SESSBRK / POSTNEWS too
  rare to train. Adding PREVBAR: SEPARATE 890 → 1,051R, TOP-7 +0.374 → +0.397R (2025-07→12) → adopted (INTRA-F-6); forward demo only.

## 2026-11-28 — INTRA-5 DEV 1: TP2-LABEL (docs/INTRA5_DEV_TP2LABEL.md, scripts/intra5_dev_tp2label.py, reports/intra5_dev_tp2label.md; one pre-registered run) — **FAIL**
- Model trained on the TP2 net R (the live exit) vs live REF (no-target label), all books under TP2: 2024→end +0.088 vs +0.134R (ret/DD 3.53 vs 6.22), 2025→end +0.111 vs +0.176 (3.22 vs 7.17), 2017-23 −0.058 vs −0.059; beats placebos (q95 ≤ +0.015) but fails gates 1–2.
- Lesson: the uncapped label is the better teacher even for a TP2 book (the >2R tail marks trend context). Purge control (train rows exit before the test month) ≈ REF → live build OK. Live stack untouched.
- 2026-11-28 INTRA-F-6 on 2026, information only (scripts/intra_f_e2.py, reports/intra_f_e2.md): TOP-7 +0.189 → +0.213R, ret/DD 3.0 → 3.8;
  SEPARATE +0.089 → +0.104R; CONSENSUS +0.094 → +0.132R. Same direction as 2025; still corr ≈ 0.58 with INTRA-5.

## 2026-11-28 — INTRA-5 DEV 2: COST-GATE (docs/INTRA5_DEV_COSTGATE.md, scripts/intra5_dev_costgate.py, reports/intra5_dev_costgate.md; one pre-registered run) — **FAIL**
- Skip REF picks with ex-ante cost > 0.06 × stop (TP2 exit): 2024→end ret/DD 6.22 → 7.77, but 2025→end 7.17 → 6.66 (gate 1 fail); 2017-23 −624R → −15R only by trading 0.45/day; kept cheap picks −0.015 vs skipped −0.063 (t 1.2) and below a random same-count skip (+0.046) → cost explains the era, not the losers.
- Fact: REF 2017-23 is ≈ +0.08R gross (cost 0.135R) → the old-regime loss is a cost wall, direction skill persists. G08/G10 cost nothing now (sensitivity only). Live stack untouched.
- 2026-11-28 INTRA-F-6 MT5 tester files: Common\Files\intraf_signals_hist_{top7,separate,consensus}_6.csv (2,036 / 7,242 / 4,176 signals; scripts/intra_f_export_mt5.py --books intra_f_e2_books.parquet --suffix _6).
- 2026-11-28 MT5 TESTER, INTRA-F-6 TOP-7 (user, $3,000, 0.01 lot, 2026-01 → 11; reports/mt5_intraf6.md): 2,031 trades, +$6,544 (research
  +$6,503), PF 1.39, win 39%, largest loss −$15.04; equity DD −$2,347 (24.5%), relative DD 55% (Jan–Mar 2026 from $3k → ≈ $1.4k),
  68-trade losing streak. Research confirmed by MT5; the small-account DD warning confirmed too.
- 2026-11-28 INTRA-F Phase G, loss stops on TOP-7-6 (scripts/intra_f_g.py, reports/intra_f_g.md): daily −3/−5/−8R and weekly −8/−12/−20R
  closed-P&L stops → none keeps ≥ 90% of profit with a smaller DD in both 2025 and 2026 (daily: 2025 profit −33 to −44% and DD larger;
  weekly: fine in 2025, −31 to −46% profit in 2026). Losing streaks unchanged. Not adopted.
- 2026-11-28 INTRA-F Phase S, each source alone (scripts/intra_f_s.py, reports/intra_f_s.md): RAW ≈ 0 in 2024/2026 except DAYEXT (positive
  all three windows: +0.04/+0.06/+0.09R, ~9/day); H4-trend filter ≈ doubles R in 2024–25 only; model adds +0.13–0.20R in 2025; in 2026 only
  the PULLBACK (+0.285) and PREVBAR (+0.196) models stay strong. Leadership rotates by year → the 6-source combination is steadier.
- 2026-11-28 INTRA-F source correlations (scripts/intra_f_corr.py, reports/intra_f_corr.md): MODEL books avg daily corr 0.53 (2025) / 0.48
  (2026), RAW 0.64–0.66, though picks overlap only 0–20% → six sources ≈ 1.7 independent bets; COMPRESS least correlated; the models raise
  each source's corr with INTRA-5 (RAW 0.05–0.19 → MODEL 0.17–0.55).
- 2026-11-28 INTRA-F Phase L, other model lenses on the same six sources (scripts/intra_f_l.py, reports/intra_f_l.md): NO-TREND features
  +0.149R but corr 0.63 with the base; 120-min label +0.053R, corr 0.54; both together corr 0.18 but −0.016R (2025); 2026 ≈ 0 for all.
  None passes → the profit on these candidates is the trend itself; diversification has to come from other candidates/markets.
- 2026-11-28 INTRA-F Phase N, neutral moments + fixed targets (scripts/intra_f_n.py, reports/intra_f_n.md; user hypothesis "the open target
  forces trend"): TIMEGRID every 15 min, TP 1R / 1.5R, 120-min cap, C+D model 7/day → 2025 −0.005 / −0.019R, corr with base 0.42 / 0.35;
  2026 +0.04 / +0.03 (info). FAIL → no non-trend intraday gold edge with this machinery; the open target is not the cause.
- 2026-11-28 INTRA-F Phase M, INTRA-F-6 on 7 other markets (scripts/intra_f_mm.py, reports/intra_f_mm.md; dev data 2025-04→12, lockboxes
  untouched): every market fails. FX −0.05 to −0.38R (costs ≈ 0.1–0.2R on a 10-pip stop), silver −0.41, NAS100 −0.14; USDJPY TOP-7 +0.139
  (t 3.6, corr with gold −0.07) but one month = 58% → watch-only. INTRA-F is gold-specific; the FX 2026 lockboxes stay clean.

## 2026-11-29 REGIME GATE (TRIAD P1) — docs/REGIME_GATE.md, reports/regime_gate.md
Weekly on/off gates for TREND and SWARM (SWARM proxy = Phase H TOP-7, 5 families, no arm F), parameters walk-forward each January,
eval 2019-01 → 2026-11. Registered verdict: NO PASS (per-year placebo fails everywhere; it can't judge a year-level switch).
SHADOW / ER gates fail outright. Cost÷ATR (≤ 0.03) and ATR ≥ $8 pass rules 1–2 on both books (2019–23 loss → ≈ 0, 88–100% of 2024–26
kept) but represent ONE structural break (cost÷ATR never ≤ 0.03 before 2024-04). No help inside 2026. Proposal: regime alarm in the
monitor (probation), TREND+SWARM → shadow if cost÷ATR(20d) > 0.03; currently ON (0.019, ATR $16.9).

## 2026-11-30 TRIAD P2 cluster stress — docs/TRIAD_STRESS.md, reports/triad_stress.md
2026 TRIAD book, fixed 0.01 lot, $10k. Registered: NO breaker (no N meets both rules on the ATR-scaled shock). Book is always
one-sided (net oz = same-side count; p99 45, max 64). Costs are not the danger (spread ×3 −15%, +$2 stop slip −18%, all brains
positive). Real 2026 drops small (5 min −$892, max DD −$3.7k). Hypothetical full cluster × real crash ($219/5 min, 2026-01-29) = −$14k.
Post-hoc $-metric: cap 30/side gives up 6.3% and halves that case. Decision (accept / cap 30 as v2 probation / handle in P3) = user.
Also 2026-11-30: cost÷ATR regime alarm adopted on probation (scripts/triad_regime_alarm.py, live ON 0.012).
2026-11-30 USER DECISION: TRIAD v2 = v1 + side cap 30 (all brains, per account), probation. docs/TRIAD_V2.md; EAs in mql5_v2 (compiled
0/0). Order of brains irrelevant (cap-30 net $15.8k in every order vs $16.9k uncapped).

## 2026-11-30 TRIAD P3 small-account rounding — docs/TRIAD_SIZING.md, reports/triad_sizing.md
2026 book, compounding, cap 30, intended 0.25/0.125/0.0625 %. Registered winner: ACC (per-brain accumulator) at all 5 deposits
($3k–50k). FLOOR (current EA) opens 0 / 12 / 162 trades at $3k / $5k / $10k; UP (A+) over-risks (DD −51% at $3k, −27% at $10k vs
−13% intended). ACC/SR fidelity ≈ 1, DD ≈ intended; small accounts luck-heavy (SR $3k +81…+186%). EA change awaiting the user.

## 2026-11-30 TRIAD P4 part 1 — DIRML vs TRIAD (docs/TRIAD_P4.md, reports/triad_p4.md)
DIRML F1 proxy (1-h trades when |pred| > 3 × cost, 2026 read once by the lab): +0.031R/trade, 11/day, daily corr with TRIAD −0.01,
+44R on TRIAD's losing days, combined ret/DD 6.50 → 7.07. Beats the random-side placebo, but day-clustered t 1.24 (cost ×2: 0.96).
Registered rule → PROBATION CANDIDATE (forward demo, small risk). Part 2 (USDJPY SWARM one-shot 2026, clean lockbox) awaits the user.
2026-11-30 USDJPY SWARM one-shot 2026 LOCKBOX (user yes): FAIL — TOP-7 −0.131R (t −4.4), −275R, 4/11 months; probation FAIL too
(TRIAD ret/DD 6.50 → 4.55). USDJPY lockbox now USED (other FX lockboxes still clean). P4 left with DIRML as the only probation candidate.

## 2026-11-30 MICRO Step 0 (user idea: micro-context detector) — docs/MICRO.md, reports/micro_step0.md → STOP
Micro-only features (M1/M5/M15), stop 0.4 % of price, walk-forward 2020–2025: DIR AUC ≈ 0.49–0.53 (≥ placebo only 2023), top-10 %
net R < 0 every year. MOVE AUC 0.68–0.81 (timing of moves, not direction). No non-trend direction edge at realistic stops.
2026-11-30 MICRO TIMING (micro MOVE probability as a skip filter on TRIAD trades 2024–26): STOP — F20 0/3 years for TREND and SWARM;
in 2026 low-MOVE trades were better than the rest. Micro thread closed (no direction info, no timing value for TRIAD).

## 2026-11-30 SLOW-RESCUE (user idea: close long-underwater TRIAD trades when they come back to profit) → STOP
docs/TRIAD_SLOWRESCUE.md, reports/triad_slowrescue.md. T 60/120/180 min × X 0/+0.25/+0.5R on TREND + SWARM (2024, 2025, 2026):
0/18 cells pass; R change < 0 in 52/54 brain-years. Recovered slow trades finish above X on average (e.g. +0.73 vs +0.48R).

## 2026-12-01 SLTP-LAB — AI model picks SL/TP per signal (docs/SLTP_LAB.md, reports/sltp_lab.md) → FAIL
User idea: a model that sees highs/lows, strong levels (and balance) and outputs the best SL/TP for each signal. Balance excluded
by design (sizing only; would leak the year). Menu 7 SL (0.6/1/1.5 ATR, M15 swing 1st/2nd, H1 swing, nearest level) × 5 TP
(none, 1.5/2/3R, next level) on TREND book 2017-04→2026-11; one LightGBM on signal×pair rows, monthly 24-m walk-forward, 3 seeds.
Design 2019–24: MODEL −0.009 vs DEFAULT −0.019 vs BEST-FIXED A15/NONE +0.034 (t 1.04). Test 2025–26: MODEL 0.173 vs DEFAULT 0.176
vs A15/NONE 0.186, below RANDOM q95 0.172 barely, t −0.16, 2026 negative. Rules tree ≈ default. FLIP placebo: model "improves" bad
signals as much (t 2.2) → it learned generic exit habits, not signal-specific structure. SWARM transfer: 0.217 vs its own $15/no-TP 0.346.
ORACLE (hindsight best pair) +1.2–1.6R/trade = why chart examples of "perfect SL/TP" look convincing. Structure stops ≈ ATR stops.
Lesson: SL/TP placement adds no edge on top of the entry; per-signal exit models closed (with TP-HEADS, LIVE-EXIT, SIXSTOPS).

## 2026-12-01 TREND threshold update frequency (user question) — scripts/intra5_thr_freq.py, reports/intra5_thr_freq.md → FAIL (keep monthly)
Stored walk-forward C+D scores, TP2 R; same 5/day quantile rule on a trailing window, only update frequency/window change. Parity: monthly
= stored book (15,560 trades). Registered: replace only if ret/DD AND Sharpe beat monthly in BOTH 2017-23 and 2024->end → all 5 FAIL.
2024->end Sharpe: monthly 1.49 vs weekly63 1.36, daily63 1.30, weekly20 1.41, daily20 1.37, daily5 1.21. 2025->end the 20-day windows
look better (daily20 Sharpe 2.15 vs 1.98) but 2024 worse (−0.010 vs +0.052 R/trade) → noise / seen data. Zero-trade days stay ≈ 47%
under every variant: a faster threshold does not make quiet days trade. Near miss for observation only: WEEKLY 20d.

## 2026-12-01 SWARM threshold update frequency (user question) — scripts/intraf_thr_freq.py, reports/intraf_thr_freq.md → FAIL (keep monthly)
Stored arm F walk-forward pool (intra_fx_step3_pool), F15 R, 7/day quantile rule on a trailing window. Parity 2026: monthly = stored
ARM F book (1,842 = 1,842 common). Registered: beat monthly on ret/DD AND Sharpe in BOTH 2025 (04-12) and 2026 → all 5 FAIL.
Sharpe 2025 / 2026: monthly 3.13 / 2.74; weekly63 3.08 / 2.67; daily63 2.99 / 2.64; weekly20 2.95 / 2.33; daily20 2.91 / 2.58;
daily5 3.08 / 2.49. Only daily20 has a slightly better 2026 ret/DD (5.58 vs 5.42) with lower Sharpe. Faster thresholds trade less
(monthly runs above 7/day because scores drift up within the month) and don't remove zero-trade days. Threshold frequency closed for
both TREND and SWARM; don't re-propose.

## 2026-12-01 SLTP-TRAIL (docs/SLTP_TRAIL.md, reports/sltp_trail.md) → Part 1 no change, Part 2 FAIL on all brains
Part 1 (fixed exits on same entries): LEVELS v1.2 already = A15/NONE and it is the best exit 2019–24 (R 0.218, Sharpe 2.56, DD −32 vs
A10/R2 0.131). SWARM: A15/NONE has lower R than its $15/NONE (2025 0.326 vs 0.379, 2026 0.218 vs 0.297) with smaller DD
(−77 vs −101 in 2026) → R/DD about equal; A20/NONE the same story. Seen data, no clear gain → SWARM keeps $15.
Part 2 ORACLE-TRAIL (one learned in-trade edit: KEEP/BE/trail M15 swing/tight 0.5 ATR/close, every 30 min to 4 h, model trained to
predict the hindsight gain): MODEL − KEEP 2025–26 TREND −0.067 (t −2.0), LEVELS −0.082 (t −2.5), SWARM −0.112 (t −2.8), below random
edits; it mostly closes trades early. It only "helps" the FLIP placebo (+0.063, losing trades) → it learned "cut trades", which only
pays on bad entries. ORACLE (hindsight) +0.5–1.0R/trade — the future can't be learned from in-trade state. In-trade stop edits closed again.

## 2026-12-01 ORACLE-SKIP + oracle diagnostics (docs/ORACLE_SKIP.md, reports/oracle_skip.md) → FAIL; oracle explained
Idea 1 (skip signals the oracle would cut early; FAST_FAIL = SL within 60 min or oracle CLOSE at 30/60 min): AUC only 0.52–0.57.
20% skip: TREND test +10R (t 0.25, 2025 negative), LEVELS −14R, SWARM −238R (t −2.0) → FAIL on all; plain R-SKIP is no better
consistently (TREND test +83R but design 2020 −178R). Idea 2 (oracle that sees only h minutes ahead): 1–5 min foresight LOSES vs
keep (−7% to −34% of the oracle gain); 30 min ≈ 4–30%, 4 h ≈ 50–64% → the oracle's value is knowing the next hours of trend, not
speed. Idea 3: 100% of oracle gain is CLOSE (never BE/trail), 59–83% from trades that end at the full SL, ~30% at the first
checkpoint; winners > 1R give ≈ 0%. → The oracle = "know the losers in advance" = direction prediction, which our features can't do
beyond what the brains already use. Oracle thread closed.

## 2026-12-01 TREND model memory + in-day ranking (user: "a better way we missed?") — docs/INTRA5_MEMORY_RANK.md, scripts/intra5_memory_rank.py, reports/intra5_memory_rank.md → FAIL (all 5)
- Parity: REF rebuild = stored C+D scores exactly (corr 1.0000, 15,560 = 15,560 trades). TP2 R, 5/day, 3 seeds.
- 2017-23 / 2024→end ret/DD (Sharpe): REF −0.88 / 6.22 (−0.66 / 1.49); W6 −0.97 / −0.04; W24 −0.78 / 1.83; HL3 −0.97 / 1.62;
  HL6 −0.87 / 3.61 (−0.61 / 1.45); RANK (lambdarank per day) −0.97 / −0.28. Picks shared with REF 27–57%.
- HL6 looks better in 2026 (Sharpe 3.52 vs 2.59, +0.339 vs +0.239R) but loses 2024 (−0.48 vs +0.56) → chasing one year; not adopted.
- Lessons: 12 equal months is the sweet spot (6 too noisy, 24 too stale); the lambdarank objective is clearly worse than R regression
  (absolute expected R, not in-day order, is what carries the edge). Model-construction thread closed for TREND; don't re-propose
  window/recency/ranking variants. SWARM not tested (rule: only if TREND passed). Live stack untouched.

## 2026-12-01 TREND wider stop (user idea 1 after the cost-wall finding) — docs/INTRA5_WIDE_STOP.md, scripts/intra5_wide_stop.py, reports/intra5_wide_stop.md → FAIL (both)
- Label parity k=1.0 exact (0 diff for no-target and TP2). Same candidates, labels + 3-seed models rebuilt per stop, TP2 = 2 × own stop.
- 2017-23 / 2024→end ret/DD (Sharpe): REF −0.88 / 6.22 (−0.66 / 1.49); S15 (1.5 ATR) −0.58 / 4.90 (−0.28 / 1.37); S20 (2 ATR) −0.37 / 3.56 (−0.22 / 1.17).
- Trade-off, not a win: wider stop halves the old-regime loss (2017-23 −624 → −267 / −183R) but costs the trend regime (2026 +357 → +232 / +84R,
  2025→end ret/DD 7.17 → 4.26 / 2.30). 2017-23 no-target R unchanged (−0.012 / −0.010 / −0.025) → the cost share falls, but the model does not
  pick better trades; the 1-ATR stop is what makes the trend years convex. Don't re-propose wider fixed stops for TREND. Live stack untouched.

## 2026-12-01 TREND QUIET-FLOOR step 0 (user: focus on quiet days; today moved but all candidates were below thr) — scripts/intra5_quiet_floor.py, reports/intra5_quiet_floor.md → STOP
- Rule (before running): extra trades taken only while the day has no main pick yet, at a lower threshold (10/day or 20/day quantile);
  GO only if 2024→end R/trade > 0 with t ≥ 2 and 2017-23 not below the live book (−0.059).
- Zero-pick days ≈ 46–48% of all days; about half of them MOVED (day range above median) → "moving but no trade" is normal.
- Extra trades (TP2 R): floor 10/day 2024→end −0.052 (t −1.9), 2017-23 −0.067; floor 20/day −0.019 / −0.097. Moved days are no better
  (−0.048 / −0.001). STOP: the below-threshold candidates lose, also on moving days → the threshold is right to reject them.
  Quiet/no-trade days need a different engine (DIRML is the only diversifier candidate so far), not a lower threshold.

## 2026-12-01 DIRML on TRIAD's no-trade days (2026, descriptive) — scripts/dirml_quiet_days.py, reports/dirml_quiet_days.md
- Days where TREND+SWARM both opened nothing (67 of ~221): DIRML ALL +47.7R, +0.066R/trade, day t 1.56 (GOLD +12.6R t 1.40, indices +35.2R);
  days where TREND traded: +0.025R/trade, t 0.64. Days where all of TRIAD (incl. LEVELS) is silent (43): ≈ 0 (+2.1R).
- Shape fits (earns more when TREND/SWARM are silent), but no cell reaches t 2 and 2026 was read by the lab before → weak evidence.
  Only a forward demo can settle it (lab/live/dirml_live.py in ai-service; indices need FxPro symbols).

## 2026-12-02 DIRML forward test stage A set up (user: quiet days; recorder first, separate demo later, gold + 6 indices) — docs/DIRML_FORWARD.md
- Files: scripts/dirml_calendar_sync.py (TRIAD calendar → ai-service calendar.parquet; ai-service copy ended 2026-12-10), vps/run_dirml_recorder.bat
  (auto-restart, lab recorder, never trades), start_triad.bat starts it if the lab is present, scripts/dirml_forward_report.py (60-min proxy R per
  recorded signal from MT5 bars, split by TREND/SWARM day logs; maths checked on a fake series: R 0.817 = expected), vps/dirml_bundle.zip (73 files).
- Registered stage-B rule: after ≥ 40 quiet days, GO (EA on a separate demo) if quiet-day R/trade ≥ +0.02, total > 0, 5-s entry slip < 0.10 V;
  STOP if quiet-day R/trade < 0; else 40 more quiet days, then final. Not deployed yet — the user copies the bundle to the VPS.

## 2026-12-02 DIFF4 (user: engines that earn differently from TRIAD; 4 invented ideas) — docs/DIFF4.md, scripts/diff4_screen.py, reports/diff4_screen.md → 12/12 FAIL
- Pre-registered 12 variants: AFTERMATH (day after a big trend day, 03:00/09:30 NY, CONT/REV), PIN (gold options expiry E−1/E,
  fade to nearest $25/$50), NIGHT SHIFT (01:00→07:30 UTC, Asia-flow or NY-day echo, CONT/REV, Mondays apart), REOPEN GAP (fade the
  17–18 NY break gap back to the 16:59 close, k 0.15/0.30 × ATR). Gates: net > 0 DEV 2017–23 and CHK 2024–25, beat random side q95,
  beat idea control q95, corr with TRIAD ≤ 0.10 and R > 0 on TRIAD losing days (2024–26), n ≥ 80.
- All net negative in DEV+CHK (−0.03 to −0.31R); gross ≈ 0 and equal to the controls (PIN +0.036 vs +0.005 non-expiry; GAP −0.035
  vs +0.017 other hours). Cost 0.11–0.26R/trade at 2017–25 ATR. Gap-fill, expiry pin, day-after and Asia-session ideas closed.
- 2026 (seen) best-of-12: NIGHT F-REV +0.155R × 186, AFTERMATH A9-CONT +0.56R × 24 — both negative in DEV → chance-level, observation only.
- Lesson repeated: at gold's intraday scale the only edge found so far is trend context; new engines need another horizon,
  another market set (DIRML) or the low-vol regime (WINTER idea, not run).

## 2026-12-02 ORTHO (docs/ORTHO.md, reports/ortho.md) → FAIL
Model trained on the residual after removing a trend-only fit, with no trend inputs (every M15 close, both sides, SL 1 ATR / TP 1R /
120 min). Design 2019–24 −0.083R (≈ cost, below random-side q95 −0.073); test 2025–26 +0.005R (t 0.17). PLAIN (same inputs, raw
label) also ≈ 0; TREND-ONLY picks +0.080R in 2025–26. Conclusion: no non-trend intraday gold edge reachable with price/time/level
inputs. (Correlation columns came out NaN from a date-index mismatch; irrelevant since the book has no edge.)
Also 2026-12-02: expert brief doc written (claude.ai artifact AY18wGkUyjzcojAgKuNTVX) summarising TRIAD + all attempts.

## 2026-12-02 TRIAD v3 Phase 0 — opportunity audit (research_v3/, descriptive)
Expert research program adopted as research_v3 (validation policy frozen, registry, data/PIT policy). Audit: TRIAD-2 daily Sharpe
0.59 (2019–21), −0.35 (2022–23), 1.42 (2024–25), 2.73 (2026). Losses = quiet/chop days (quiet quintile −0.85R/day, wild +7.1R/day);
67–87% of loss R is wrong side, 13–33% right side stopped early, costs ≈ 0. DIRML proxy 2019–26: corr ≈ 0 everywhere (incl. TRIAD
losing and high-vol days), +0.004…+0.039R/trade, beats placebo in 4/8 years, long share 60–70%; +0.5-vol DIRML lifts Sharpe and
ret/DD in every period (2022–23 −0.35 → +0.05). Index commissions unconfirmed. Next: Track 01 cost check + LOMO + delay; downloads
(FRED/CFTC/WGC) need the user's OK. Day convention for v3 = 18:00→17:00 NY trading day.

## 2026-12-02 — OPP-1 Opportunity Engine v0 (user's multi-strategy + regime + meta-labeling proposal) — FAIL
Spec/outcome research_v3/experiments/failed/OPP-1.md; report research_v3/tracks/opportunity_engine/OPP-1_REPORT.md.
3 fixed price-action brains on M5 (TC trend continuation, LR liquidity-sweep reversal, VE compression breakout), 39k candidates
2016–26, causal H1 regime router learned in 2019–21, LightGBM meta-labeling on ALL candidates (walk-forward) + ablations.
No brain beats random side (LR below it every period); router cells don't persist; META −0.13R 2022–23 / +0.07R 2024–25 (after LR day-id fix);
regime-only model = 2024 structural break only; TC-META corr 0.41 with TRIAD in 2026. Placebo C (same-day random time) leaked
(times before the signal) → rule: sample only after the signal. Answer to "many small vs few big": few big (right tail).
- 2026-12-02 v3 data: Treasury par real/nominal yields 2010→2026-12-01 (FRED blocked) and CFTC COT gold 2006→2026-11-24 downloaded → research_v3/datasets/point_in_time (conservative PIT rules). WGC ETF flows need a signed-in account (403). Q5: TRIAD daily R vs real-yield shocks corr ≈ −0.03…+0.06 (same day and previous day) → yields do not explain TRIAD losses.
- 2026-12-02 T01-AUDIT (DIRML, research_v3): gate FAIL with +1.2 bp/side index commission (ALL −0.009…−0.016R/period), PASS if indices are spread-only (ALL +0.015…+0.028R, beats placebo, 5-min delay keeps 59–70%, corr −0.02). Gold alone fails (2019–21 −0.004, below placebo). Track 01 blocked on the user confirming FxPro index commission.
- 2026-12-02 T01 final: user confirmed #US30 commission $1.5/lot/deal (contract 1). With it no DIRML subset passes (US30 −0.003R, US-IDX −29R 2019–25, NAS100 +0.005R); gold-only +0.024…+0.037R 2022–26 but fails 2019–21. Track 01 model work stopped; DIRML = observation (forward recorder).

## 2026-12-02 — OPP-2 Failed Auction / Session Auction / Volatility Transition — FAIL
Spec/outcome research_v3/experiments/failed/OPP-2.md; report research_v3/tracks/opportunity_engine/OPP-2_REPORT.md.
FA (prior-day value area exploration rejected within 1h), SA (first break of previous session range: Asia→London, London→NY),
VT (quiet→active vol ratio, directional + OCO). All net negative 2019–23, none beats random side or trend side; Asia→London
flips sign at the 2024 break; VT direction-free OCO loses. Day-id bug (asi8 on datetime64[us]) found pre-result, fixed in
OPP-1 too (rerun, verdict unchanged). Price-structure brains closed; next = non-price information (Track 02–04).
- 2026-12-02 T02-MACRO registered (M0–M4 gates fixed before results; principle: no gate change after T01's near-zero gold). M0 data audit ACCEPTED: Treasury yields complete (2 real closures), no revisions across archives, 2021-12-06 method change harmless, PIT D+1 08:00 NY kept, 2,724 gold-period events; M3 to start 2016 (gold data start).
- 2026-12-02 T02-MACRO M1–M4 → FAIL, Track 02 closed. Real-yield shock IC on gold −0.024…+0.017 at 1h/4h/close/24h/72h (Holm p 1.0), event trades negative 2022–23, costs×2 negative everywhere; nominal / 2Y / real⟂breakeven nothing; M3 macro-only never beats shuffled/delayed ablations. Post-hoc only: breakeven (+z) positive 2019–25 at 24–72h but IC not significant (best of 25 tests) → watch item, needs 2027+ registered test.

## 2026-12-03 SCORE-BANDS (user: rejected candidates with scores near zero, + or −, may win) — scripts/score_bands.py, reports/score_bands.md → FAIL
- Every candidate row, score decile inside the previous 3 months' scores (causal). Rule: a band passes only if R/trade > 0, day t ≥ 2 and
  ≥ +0.03R over the month's all-rows mean in EVERY window (TREND 2017-23 + 2024→end TP2 R; SWARM 2025 + 2026 F15 R).
- Only SWARM D10 passes = the top decile the threshold already trades. NEAR-0 band: TREND −0.128 (2017-23) / +0.030 (2024→end, t 1.4);
  SWARM −0.003 (2025) / +0.055 (2026, t 1.4) → sign flips by window, noise. R rises almost monotonically with score (TREND 2024→end D1 −0.079 …
  D10 +0.070; SWARM 2026 D1 −0.075 … D10 +0.248). No middle-score or low-score trick; the top-score rule is right. Don't re-propose score bands.

## 2026-12-03 TREND-BREAK LAG (user: does TRIAD catch a trend break?) — scripts/trend_break_lag.py, reports/trend_break_lag.md (descriptive, hindsight pivots)
- Zigzag pivots K × H1 ATR (K 2 / 3) where the book traded the old side in the 2 h before; TREND 2024→end, SWARM ARM F 2026.
- Break confirmed (price K ATR off the pivot) after a median 160–165 min (K2). TRIAD stops the old side at about that time on its own: median last
  old-side entry 146–149 min after the pivot. It rarely flips: 87–90% of K2 pivots get NO new-side entry before the next pivot.
- Cost: old-side entries between pivot and confirmation lose −0.74 (TREND) / −0.80R (SWARM) each, ≈ 3.2 per pivot; TREND −347R over 200 K2
  pivots (book +659R 2024→end). Unavoidable without foresight (that window is unknowable by definition).
- Old-side entries AFTER confirmation earn +0.20 (TREND) / +0.58R (SWARM), above the book average → a "stop the old side after a confirmed
  break" rule would cut winners (same lesson as SLOW-RESCUE / ORACLE). Answer: TRIAD notices a break by going quiet, not by reversing.

## 2026-12-03 REVERSE-LOW (user: trade the lowest-score candidates in the opposite direction) — scripts/reverse_low_score.py, reports/reverse_low_score.md → FAIL
- Reverse = the paired other-side row (same minute, real costs). Rule: R > 0, day t ≥ 2, ≥ +0.03 over month mean in every window.
- TREND reversed D1: 2017-23 −0.083 (t −3.8) / 2024→end +0.015 (t 0.5). SWARM reversed D1: 2025 +0.075 (t 1.2) / 2026 +0.227 (t 2.8) → FAIL (2025).
- Why SWARM 2026 looks good: the model scores both sides, so a low BUY score is mostly a high SELL score — 51% of the reversed D1 rows are
  D9–D10 on their own side (35% D10), i.e. largely trades the threshold already takes. No new information; same as v1.2 reverse-losers (2026-11-23).

## 2026-12-03 Trades per day vs day R (user question; descriptive) — scripts/day_count_vs_r.py, reports/day_count_vs_r.md
- TREND 2024→end: days with 21+ trades (57) avg +8.06R, 65% winning, 70% of all R; 1–5 trades ≈ 0. TREND 2017-23: reversed — 21+ days
  avg −3.56R, 34% winning, −466R. SWARM 2026: best at 11–20 trades (+10.6R/day, 59% winning), 21+ +3.2R. Spearman ≈ 0 overall (−0.20 / +0.04 / −0.03).
- Busy days = trend days: big wins in the trend regime, big losses outside it; the count is known only after the day → not a rule.

## 2026-12-08 — SWARM WIN/LOSS LABEL (scripts/intraf_winloss_label.py, reports/intraf_winloss_label.md)
User: train SWARM on win/loss instead of net R. Same arm F pipeline; REG rebuilt (parity 1842/1842 with the stored ARM F book).
CLF = LGBMClassifier on (net R > 0), score P(win). Rule (before run): CLF must beat REG on R/trade, Sharpe and ret/DD in both 2025 (04-12) and 2026.
- REG: 2025 +0.379R/trade (+1045R, Sharpe 3.13, ret/DD 10.5); 2026 +0.297 (+547R, 2.74, 5.4).
- CLF: 2025 +0.295 (+367R, 2.99, 9.6, win 57%, worst day −13R); 2026 +0.090 (+182R, 1.47, 1.3, win 47%).
- **FAIL.** Higher win %, smaller trades; loses the big runners that carry SWARM. Same result as TREND (V0/C classifier vs C+D regression). Net-R regression stays.

## 2026-12-08 — TRIAD FAMILY QUOTA (scripts/triad_family_quota.py, reports/triad_family_quota.md)
User: one system over all candidate families, a model per family, a quota per family. T1 = TREND PULLBACK / LEVEL (new per-family
C+D models, TP2), T2 = SWARM six (arm F per-family), LEVELS unchanged; one trade per minute (highest in-family percentile); 4:2:1 weights.
Rule (before run): Q-EQUAL (equal quota inside each brain) must beat TRIAD on Sharpe AND ret/DD in 2025 (04-12) and 2026.
- BASE TRIAD: 2025 Sharpe 3.53 / ret/DD 9.55 / +425R; 2026 3.18 / 6.85 / +339R.
- Q-EQUAL: 2025 3.54 / 8.53 / +347R; 2026 3.07 / 6.75 / +259R → **FAIL** (corr with TRIAD 0.90–0.92).
- Q-SHARE (info only, quota = family's share of today's book over the previous 3 months): 2025 3.57 / 10.41 / +357R (DD −34 vs −44);
  2026 3.55 / 8.70 / +302R (DD −35 vs −49). Better risk-adjusted in both windows with ~15% less total R, but NOT the registered
  variant and 2025-26 seen → post-hoc idea only; would need its own forward/probation test. COMPRESS family weakest (2026 −0.09R).
