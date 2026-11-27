# GoldLive EA: full description and results (as of 2026-11-26)

One file for comparing our gold EA with another system. Every number comes from a project
document, named in brackets. "R" is one unit of the trade's own risk (its stop distance), so
+0.05 R a trade means 5% of the risk taken, on average, after costs.

## 1. Summary

| Item | Value |
| --- | --- |
| What | An MT5 Expert Advisor (`tools/mt5/GoldLive.mq5`) that trades gold intraday with seven rule-based strategies. No ML, no discretion |
| Market | Gold CFD (FxPro `GOLD`); the research history is INZO `XAUUSD` 2012-2026 and FxPro `GOLD` 2016-2026 |
| Style | Mostly breaks of known price levels (previous day, week, pivots, Asian range, $50 round numbers), plus one fade of the previous week's levels |
| Time in market | Entries 02:00-16:00 New York, Monday to Friday; flat by 16:45 New York (PWREJ by 13:00). No overnight positions |
| Trades | About 2 a day (INZO 2012-2021) to 3-5 a day (FxPro 2016-2026, 2026) for the seven together |
| Edge | Small: about +0.03 to +0.10 R a trade after costs, depending on strategy and period (§7) |
| Main risk | Long drawdowns, because the strategies are correlated: up to 67% (old sizing) or 32% (ERC sizing) on FxPro 2016-2026 at the demo's risk levels (§7.4) |
| Status | On an FxPro demo ($10,000, hedging) on MetaTrader VPS since 2026-11-10. Live money only after the demo checks (§7.6) |
| Proof level | v1 (LVL4H + PIVOT) passed a sealed out-of-sample exam (+0.052 R, §7.2). PIVW, ASIA and PWHL passed tests registered before their results. ROUND and PWREJ were chosen after seeing results, so the demo is their test |

## 2. How the EA works

- **Bars.** It reads the terminal's closed M5 bars. It builds 1h, 4h and trading days (17:00 to
  17:00 New York) from them on the New York clock, exactly as the research does. The server clock
  is Europe/Athens.
- **Each new M5 bar:**
  1. M8 management on open trades;
  2. the time and horizon exits;
  3. for each strategy with no open trade, a stop order at every level not touched yet today,
     valid for that one bar (at market if price is already through).
- **Each tick:** when one order of a strategy fills, its other orders go. It also watches SLs the
  broker refused, and closes trades at 16:45 New York.
- **One trade at a time per strategy, each level once a day.** A hedging account is needed,
  because strategies may hold opposite trades.
- **Logging.** Every signal, fill, SL move, skip and exit goes to
  `<Common>/Files/gold_live_log.csv`.
- **A Python twin of every strategy** (`app/research/gold_live.py`) reproduces the EA's trades
  from an M1 export. It is used to check the EA and the demo (§7.3).
- **Each strategy has its own magic number** (base 20261106: LVL4H +0, PIVOT +1, PIVW +2,
  ASIA +3, PWHL +4, ROUND +5, PWREJ +6) and its own order comment (e.g. "LVL4H PDL").

## 3. The seven strategies

### 3.1 The common engine (LVL4H, PIVOT, PIVW, ASIA, PWHL, ROUND)

| Part | Rule |
| --- | --- |
| Entry | The first touch today of each level, 02:00-16:00 New York, Mon-Fri: a **stop order at the level in the direction of approach** (from below: buy; from above: sell). If price is already through the level: at market |
| Stop | Entry ∓ D. **No target** |
| Cost cap | Skip if (spread + $0.07) / D > 0.05 (not for PIVOT) |
| M8 management (each closed M5 bar) | After +1 D in favour, the SL moves to entry + cost. From then on it trails to the last confirmed M5 swing (2 bars each side) ∓ 0.1 × ATR(14, M5), whenever that is better and price is beyond it |
| Exit | The stop, 16:45 New York, or the horizon, whichever comes first |

| Strategy | Levels (from the previous trading day unless stated) | D | Horizon (M5 bars) |
| --- | --- | --- | --- |
| **LVL4H** (v1) | Previous day high and low; 5-day high and low | 0.75 × ATR(14, 4h) | 200 |
| **PIVOT** (v1) | R1 = 2P − L, S1 = 2P − H, P = (H + L + C) / 3 | ATR(14, 1h), no cost cap | 48 |
| **PIVW** | Same R1 / S1, with LVL4H's settings | 0.75 × ATR(14, 4h) | 200 |
| **ASIA** | High and low of the Asian session, 19:00-02:00 New York, same trading day | 0.75 × ATR(14, 4h) | 200 |
| **PWHL** | Previous week's high and low | 0.75 × ATR(14, 4h) | 200 |
| **ROUND** | The $50 multiples above and at-or-below the previous day's close | 0.75 × ATR(14, 4h) | 200 |

### 3.2 PWREJ: a fade of the previous week's levels

| Part | Rule |
| --- | --- |
| Levels | Previous week's high, low and close, and high + 1 and + 2 ranges, low − 1 and − 2 ranges |
| Signal | An M5 bar trades through a level from the previous close's side and closes within 0.05 × ATR(14, M5) of it (the level nearest the close). From below: sell; from above: buy |
| Window | Signal bar opens 02:00-13:00 New York; entry bar closes by 13:00 |
| Entry | At market, at the next bar's open |
| Target | The next level on the side price came from |
| Stop | The midpoint between the level and the next level beyond it |
| Cost filter | Target ≥ 3 × cost and stop ≥ 1.5 × cost (cost = spread + $0.07) |
| 5-hour rule | After 5 hours: at +1 R or more, the stop goes to +1 R and the trade runs; otherwise it closes |
| End | Everything closes at 13:00 New York. About 1-2 trades a week |

## 4. Sizing and risk controls

| Control | Rule |
| --- | --- |
| **Sizing = ERC** (default from 2026-11-26) | Risk a trade, % of equity, × `RiskScale`: LVL4H 0.250, PIVOT 0.155, PIVW 0.284, ASIA 0.233, PWHL 0.627, ROUND 0.392, PWREJ 0.309 (sum 2.25). These are the equal risk contribution of the seven's daily results on INZO 2012-2021 |
| **Sizing = BASE** (until 2026-11-26) | `RiskPct` for v1, `ShadowRiskPct` for the shadows. The demo runs 0.5% / 0.5% since 2026-11-10 |
| Lot | floor(equity × risk% / (D × 100 oz) / 0.01) × 0.01. **Below 0.01 lot the trade is skipped.** PWREJ instead takes 0.01 lot if that risks at most `PwrejMaxRiskPct` (1.5%) |
| `MaxOpenRiskPct` | Cap on the money all open trades and pending orders could lose. Demo: 3.5% |
| `DailyLossPct` | Close everything and stop for the day at this loss of the day's opening equity. Demo: 3% |
| `MaxDrawdownPct` | Close everything and stop at this drawdown from the equity peak, until `ResetGuards`. Demo: 25% |
| Per-strategy stop rule | A strategy whose mean net R is ≤ −0.10 at its 100th demo trade (then every 50) is turned off. The same rule applies to all seven together |

**The minimum lot on a $10,000 account.** At 2026's gold prices D is about $18 (PIVOT) to $29,
and $89 for PWREJ. So 0.01 lot already risks 0.18-0.29% of $10,000 (0.89% for PWREJ). Under ERC
at `RiskScale = 1`, LVL4H, PIVOT, ASIA and PIVW round below 0.01 lot and are skipped. Every
strategy trades only above about $12,100 of equity at `RiskScale = 1`, or above `RiskScale` ≈ 1.25
at $10,000.

## 5. Costs used everywhere

- **Spread:** the broker's recorded spread, from the M1 export (bar mean).
- **Commission:** $0.07 per oz round trip ($3.5 per lot per side, FxPro Raw). INZO has no
  commission, so the INZO results carry $0.07 of cost they would not pay.
- **Stop slippage:** $0.10 on every stop exit.
- **Measured on the demo:** stop-entry slippage averaged +$0.89 (worst +$6.73) over the first 9
  trades.

| Median spread, 02:00-17:00 NY ($) | 2016 | 2018 | 2020 | 2022 | 2024 | 2025 | 2026 (Jan) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| INZO `XAUUSD` (no commission) | 0.32 | 0.20 | 0.16 | 0.05 | 0.14 | 0.15 | 0.04 |
| FxPro `GOLD` (+ $0.07 commission) | 0.29 | 0.24 | 0.26 | 0.25 | 0.10 | 0.10 | 0.12 |

## 6. Where the results come from

| Data | Period | Use |
| --- | --- | --- |
| INZO `XAUUSD` M1 | 2012-01 to 2021-12 | Development: rules and settings were chosen here (v1 tuned on 2012-2017) |
| INZO `XAUUSD` M1 | 2022-01 to 2026-01-09 | Check period |
| INZO `XAUUSD` M1 | 2026-01-12 to 2026-10-20 | Sealed lockbox, read once for the v1 exam |
| FxPro `GOLD` M1 | 2016-02 to 2026-11 | The broker the EA trades. 2016-2025 overlaps years already seen on INZO |
| FxPro demo | From 2026-11-10 | Live forward test |

## 7. Results

### 7.1 Each strategy: net R a trade after costs (with stop slippage where available)

| Strategy | INZO 2012-2021 (years +) | INZO 2022 to 2026-01 | FxPro 2016-2026 | FxPro 2026 |
| --- | --- | --- | --- | --- |
| LVL4H | +0.151 (100%) | +0.102 | +0.073 (1,379 trades) | +0.007; lockbox +0.044 |
| PIVOT | 2012 to 2026-01 together: +0.020 (2,790 trades, 60% of years +) | (in the left column) | −0.013 (2,114) | lockbox +0.062 |
| PIVW | +0.070 (62%) | +0.039 (800) | +0.022 (1,213) | +0.102 (138) |
| ASIA | +0.011 (88%) | +0.039 (1,268) | +0.016 (1,940) | +0.134 (231) |
| PWHL | +0.081 (62%) | +0.096 (382) | +0.095 (605) | −0.074 (62) |
| ROUND ($50) | +0.144 (286) | +0.167 | +0.132 (794) | +0.044 (174) |
| PWREJ | −0.005 | +0.095 | n/a | +0.475 (82) |

- The standard error of each FxPro mean is about ±0.03 R. **No single strategy proves an edge on
  its own.** The seven together do better than any one.
- Daily correlation with LVL4H (INZO 2012-2021): PIVW +0.59, ASIA +0.54, ROUND +0.49, PWHL +0.34,
  PIVOT +0.21, PWREJ −0.01.
- The seven together, FxPro 2025-01 to 2026-11-09: 2,268 trades, +0.086 R a trade (2025 +0.092,
  2026 +0.080). That is about three times their ten-year average of +0.031 R.

### 7.2 The sealed out-of-sample exam (v1: LVL4H + PIVOT, 2026-11-05)

- Data: the sealed INZO lockbox, 2026-01-12 to 2026-10-20, read once, in MT5 on real ticks.
- 274 trades, **+0.052 R a trade (SE 0.071)**. The registered bar was > 0, so it passed.
  - LVL4H +0.044 (146 trades), PIVOT +0.062 (128).
- The run was uneven:
  - February to April: +21.2 R.
  - The peak was +28.7 R on 2026-09-09; the run ended at +14.3 R.
  - Largest drawdown: 15.8 R.
- The 95% range is about −0.09 to +0.19 R, so a pass does not prove the edge.

### 7.3 The EA does what the research says

- **Strategy Tester, FxPro GOLD 2026-01-12 to 2026-10-21** (the five, "1 minute OHLC"):
  - 694 EA trades against 692 in Python;
  - 98.6% matched on strategy and signal bar, all in the same direction;
  - gross R correlation 0.999;
  - net R +0.096 a trade on both;
  - profit factor 1.33 at 1 lot.
- **Demo, first check (2026-11-10 to 11-13):** 9 of 9 trades matched Python, the largest level
  difference was $0.00, and the net R was +0.514 on both.

### 7.4 The seven together (daily sums, added, not compounded)

| Feed and period | Sizing | Return (% of start) | Sharpe (annual) | Max drawdown | Return ÷ drawdown |
| --- | --- | --- | --- | --- | --- |
| INZO 2012-2021 | BASE | +65.9% | 0.37 | 32.0% | 2.06 |
| INZO 2012-2021 | ERC | +57.4% | 0.46 | 14.8% | 3.88 |
| INZO 2022 to 2026-01-09 | BASE | +133.7% | 1.28 | 20.5% | 6.51 |
| INZO 2022 to 2026-01-09 | ERC | +122.0% | 1.40 | 19.1% | 6.39 |
| FxPro 2016-02 to 2026-11-09 | BASE | +78.4% | 0.38 | 67.0% | 1.17 |
| FxPro 2016-02 to 2026-11-09 | ERC | +100.5% | 0.60 | 32.4% | 3.10 |
| FxPro 2026-01-12 on | BASE | +19.3% | 1.00 | 20.7% | 0.93 |
| FxPro 2026-01-12 on | ERC | +22.0% | 1.20 | 15.4% | 1.42 |

BASE = 0.5% for v1 and 0.25% for the shadows. ERC = §4. ERC's weights come from INZO 2012-2021,
so that row is in-sample.

### 7.5 A $10,000 account, compounded, with the EA's lot rounding (ERC sizing, FxPro GOLD)

The guards are not applied here. A 10% drawdown stop would have fired at every level from 0.5.

| RiskScale | 2016-2026: end equity / CAGR / max DD | 2025-2026: end equity / return / max DD |
| --- | --- | --- |
| 1 | $20,501 / 6.9% / 26% | $14,159 / +42% / 12% |
| 2 | $40,098 / 13.8% / 48% | $19,608 / +96% / 25% |
| 3 | $63,079 / 18.6% / 67% | $27,477 / +175% / 37% |
| 4 | $79,143 / 21.2% / 79% | $35,928 / +259% / 47% |
| 6 | $65,148 / 19.0% / 93% | $53,763 / +438% / 62% |
| 10 | $54 / ruined / 100% | $56,957 / +470% / 81% |

**Sensitivity.** If the edge is 0.05 R a trade smaller than in 2025-2026, which is about the
ten-year average, the 2025-2026 end equity is $11,109 at 1, $11,364 at 3, $7,845 at 6 and
$2,351 at 10. High risk levels only pay if the recent edge holds.

### 7.6 The demo so far

- FxPro demo, $10,000, hedging, on MetaTrader VPS from 2026-11-10.
- The last full check (to 2026-11-13) has 9 trades, +0.514 R a trade. That is far too few to judge.
- The first decision comes at each strategy's 100th trade (§4). A fresh account report is needed
  to update this section.

## 8. Known weaknesses

1. **The edge is small and uncertain.** The ten-year mean is +0.031 R a trade for the seven on
   FxPro. Its error is about the same size as the edge.
2. **The strategies are correlated**, mostly level breaks. Their good and bad days coincide,
   which gives long drawdowns (FxPro 2016-06 to 2022-08 under BASE). Capping concurrent trades
   was tested and destroys the edge, because the trend days carry the profit.
3. **Results depend on the period.** 2025-2026 is about three times the long-run average.
   September and October 2026 lost.
4. **PIVOT is about zero on FxPro** (it passed the exam on INZO).
5. **ROUND and PWREJ were chosen after seeing results.** The demo is their test.
6. **On $10,000 the minimum lot dominates sizing** (§4).
7. **Not tested:** other brokers' execution, news-spike slippage beyond the M1 spread, and swap
   (not needed: no overnight positions).

## 9. How to compare with another system fairly

Ask for, or compute, the same things for both:

| Measure | Why |
| --- | --- |
| Full trade list (MT5 account report, HTML) | Everything else is computed from it. We can run it through the same checks (`gold-demo check`-style) |
| Net result **per trade in R** and in % of equity, after spread, commission, swap and slippage | Compares edges at any account size |
| Number of trades and trades a day | A big % from 20 trades means little |
| Largest drawdown (% from peak), longest time under water, worst month | The cost of the return |
| Return ÷ drawdown and annual Sharpe on daily results | Scale-free: not changed by risk level |
| **Which period is out of sample** (rules fixed before it) and whether there is a live or demo record | Backtests chosen after the fact look better than they trade |
| Risk per trade and lot rule | The same edge at 4× risk shows 4× return and 4× drawdown |
| Same instrument, same broker costs, same dates | Otherwise the comparison is of brokers or years, not systems |
| Correlation of daily results with ours | A low correlation can make both together better than either |

Sources: `GOLD_V1.md`, `GOLD_SHADOW.md`, `GOLD_ROUND.md`, `GOLD_PWREJ.md`, `GOLD_LOCKBOX_EXAM.md`,
`gold_demo_check.md`, `docs/data_quality/SOURCE.md`, and the personal lab's `portsize.md` and
`account10k.md` (not committed).
