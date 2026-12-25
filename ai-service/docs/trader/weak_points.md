# Weak points, model explanations and what-if (steps E5, E5c and E5d)

**Current rules: step E5c, with step E5d's selection of model-explanation weak points.**
Pre-registrations `tools/trader_synth/config/preregistration_E5c.toml` (E5c-weak-points-v2) and
`preregistration_E5d.toml` (E5d-model-explanations-v1, amending only E5c A7), each frozen before
its rules were computed on data (SHA-256 in `registry.md`). Code: `app/trader/weak_points.py`
(run time, pure numpy; imports only `app.trader` modules), `tools/trader_synth/e5c.py` and
`e5d.py` (evaluation). Report fields in schema v3, engine `trader-eval/0.6.2`:
`weak_points`, `scores.outcome_score.contributions` and the top-level `what_if` list.

**Nothing here changes the score, the type, the band, the grade or the style change.** A test
runs the route with and without weak points and compares every other section.

**Source of the rules.** The design documents are in `../design-docs/` (outside git): the guide
v1.0 (sections 9 and 11) and the AI scope document, Amendment 4 (decision 78, Component 3).
Where they differ, the decisions apply; where the decisions say nothing, the guide applies. Each
rule below names its source: **[decision]**, **[guide]**, or **[addition]** (a documented addition
of ours, not in the documents). Every E5c change comes from the E5b audit
(`design_alignment.md`, PART A). The E5 results were seen before E5c was registered; no E5c
change was chosen from them.

**Step E5 (superseded).** The first version (E5-weak-points-v1) was written from the step brief
before the documents were in hand. Its rules stay frozen in `tools/trader_synth/weak_points_e5.py`
so that its evaluation stays reproducible (section 6).

## 1. Money weak points

### Segments (A1)

Each segment is built from the trader's own closed trades. Its "rest" is every other trade on which
the segment is defined.

| Segment ids | Definition | Source |
| --- | --- | --- |
| `session:<name>` | The engine's five sessions (asia, london, london_new_york_overlap, new_york, late), via `session_of` on the UTC entry. Trades without a UTC entry are on neither side. | [decision] |
| `after_loss_15m` | The last trade closed at or before the entry lost money (net < 0), and the entry is at most 15 minutes after that close. | [decision]; the window is the guide's example |
| `with_initial_stop`, `no_initial_stop` | A stop with the opening order, or none. Trades whose opening order is unknown are on neither side. | [decision] |
| `news_15m` | A High release of the score's news series within ±15 minutes of the UTC entry. Only entries inside the calendar's coverage count. | [decision] |
| `trend:aligned`, `trend:counter` | The trade's direction against the sign of the per-trade H1 EMA(50) slope that `trend_alignment` uses (`PriceFacts.slope` of a covered trade). A zero or missing slope is on neither side. Without prices the segments are not tested. | [decision] |
| `hold:scalper`, `hold:intraday`, `hold:swing` | The trade's holding time: under 15 minutes, 15 minutes to under 1,440, or 1,440 and more. | [decision] |
| `direction:long`, `direction:short` | Buy or sell. | [decision] |
| `weekday:mon` … `sun` | The entry date on the history clock. | [decision] |
| `volume:above_median`, `volume:at_or_below_median` | Compared with the median volume of all the trader's trades. | [addition] |
| `day_after_large_loss` | Days are grouped by close date. A large-loss day loses more than the 90th percentile of the trader's daily losses (numpy linear). The segment is the trades opened on the next entry date after such a day. | [addition] |
| `weekend_hold` | Held through the weekend (`held_over_weekend`, probe hour 12). | [addition] |

The E5 hour blocks are removed: they repeat the sessions. The symbol segment of the guide does not
apply (gold only, decision 66).

### Eligibility (A2)

- A segment is eligible when it has at least **15 trades with a computable R** **[decision]** and
  its rest at least 10 **[addition]**. E5's 5% share rule is dropped.
- Histories under 30 trades get no segment weak points (reason `too_few_trades`) **[addition]**.
- Under 10 trades the section is `not_assessed` (reason `too_few_trades`) **[decision 69]**.

### Test (A3)

- **Unit:** mean **R** per trade **[guide 9.1]**: the engine's R (`Derived.r`), net P&L divided by
  the money risk at the initial stop. Trades without a known initial stop use the features' proxy
  risk: the median stopped risk, or else `proxy_atr_multiple` × ATR(14, H1). Trades with no
  computable R are left out of both segment and rest, and counted (`segments.r_excluded`).
- **Statistic:** the segment's mean R minus the rest's mean R.
- **Bootstrap test** **[decision]**: two-sided. The segment and the rest are resampled with
  replacement, each on its own, B = 2,000 times. With d* the resampled difference:
  p = min(1, 2 × min((#{d* ≥ 0} + 1) / (B + 1), (#{d* ≤ 0} + 1) / (B + 1))).
- **Seed:** the first 8 bytes of SHA-256 of `"20261226:<segment id>"`, so the same history always
  gives the same p-values.
- **Multiple testing:** Benjamini-Hochberg at q = 0.05 across the trader's eligible segments
  **[guide 9.1]**.
- **Candidate:** a segment that BH rejects *and* whose mean R is below the rest's. A segment that
  does better than the rest is never a weak point.

### Stability (A4) [addition]

The history is split into the E4e halves: the first floor(n/2) trades, then the rest. A candidate
is kept only if its mean R is below the rest's in both halves, with at least 5 segment trades and
5 rest trades (with R) in each half. Otherwise it is dropped with reason `not_stable`.

### Money impact (A5) [guide]

One definition for segments and detectors:
- **Money** = the weak point's **own net total**: the sum of its trades' net P&L in account
  currency.
- **"Large":** reported only if that total is **at most −1% of the starting balance**. The guide
  requires a large impact without a number; −1% is our explicit reading. The ids that fail go to
  `dropped_below_large_rule`.
- **Starting balance** = the account balance just before the first closed trade: the opening
  balance plus the cash flows before that close. It works for custom-period reports without an
  opening balance line, because the converter's anchor is the balance before the first row.
  When it is unknown, no money weak point is reported.
- **Also reported:** the E5 relative difference ((mean − rest mean) in money × trades) and the
  final balance without the weak point's trades.
- The detectors section keeps every flag, cap and evidence whatever this rule decides.

### Detector weak points (A8) [addition]

- Revenge, martingale, grid, overtrading, tilt, no_stop and stop_moved_away. A flagged detector
  becomes a weak point with its trade ids, its own net total and its validation status. It sits in
  the behavioural tier and follows the −1% rule.
- **Overlap** = |A ∩ B| / min(|A|, |B|). Detectors that overlap by 0.5 or more merge
  (transitively). The title is "emotional burst after losses" when revenge or tilt is among them.
- **Tilt** is never shown alone: it is kept only when it overlaps a flagged revenge, martingale or
  overtrading by 0.5 or more.
- A kept segment that overlaps a detector weak point by 0.5 or more joins it (highest overlap) and
  carries its statistics.

### Ordering and limit (A6) [decision]

Two money tiers. The decision prefers behavioural findings over calendar ones:
- **behavioural:** after a loss, with and without a stop, news, trend, holding time, direction,
  volume, the day after a large loss, weekend hold, and the detector weak points;
- **calendar:** session and weekday.

Inside a tier, the most money lost comes first (ties by id). Model explanations (A7) fill the slots
left. **At most 5 in total** (`items`); the number left out is `not_shown`.

## 2. Model explanations: Layer B contributions (A7) [decision]

- **Contributions:** for each Layer B input j, c_j = coef_j × z_j in log-odds. Here z_j is the
  served transform (impute, clip, standardise) from `layer_b_logistic.json`, computed in pure numpy.
  Each numeric feature is grouped with its `__missing` indicator; the `style` and `main_session`
  one-hots are summed with their indicators. That gives 44 groups.
- The intercept and the E4c offset are reported apart. **Intercept + offset + the sum of the
  groups = the Layer B logit, exactly** (tested). This is the exact SHAP value of a linear model
  against the standardised training mean (z = 0).
- The full sorted list is in `scores.outcome_score.contributions` (null when the outcome score is
  not scored). Since E5d each group also carries `delta` (below), signed.
- **Weak points (step E5d).** Two rules, each with its source:
  - **Only behaviour can be a weakness** (source: the descriptive list of `features.md`). The
    groups the project treats as descriptive are never model-explanation weak points, though they
    stay in the contributions. These are every feature whose Scored column is `desc`, the
    strategy-profile block, and the one-hot groups `style` and `main_session`. That gives 14
    groups: win_rate, breakeven_wr, realised_payoff, trend_alignment, trades_per_day_mean,
    trades_per_day_max, mfe_r, planned_rr_median, tp_hit_rate, return_concentration,
    median_hold_minutes, long_share, style, main_session. edge_pvalue and ea_share are
    descriptive but not Layer B inputs.
  - **A threshold in score points** (source: E5 A7's 5 points lost for a Layer A weak point, on the
    Score_B scale, where Score_B = 100 × P(good)). For each remaining group:

    delta = 100 × (sigmoid(z − c) − sigmoid(z))

    Here z is the trader's Layer B logit (intercept and offset included) and c the group's
    contribution. delta is the number of Score_B points the trader would gain if the group were
    at the training average. A group becomes a weak point only if **c < 0 and delta ≥ 5**,
    largest delta first (ties by name). The step brief wrote the difference the other way round,
    which is negative for every c < 0; the pre-registration uses the gain the brief describes and
    says so.
  - The weak point shows delta as `evidence.outcome_score_points`. Its wording: "<feature> lowers
    your outcome score compared with the average training trader".
  - These fill the slots after the money weak points (unchanged from E5c).
  - E5c used c ≤ −0.25, most negative first; that rule is kept for the record in
    `tools/trader_synth/e5c.py` (`model_items_e5c`).
- A group is skipped when this fixed mapping links it to a reported money weak point:

| Layer B group | Skipped when this is reported |
| --- | --- |
| no_sl_rate | segment no_initial_stop, detector no_stop |
| weekend_hold_rate | segment weekend_hold |
| news_entry_rate | segment news_15m |
| trend_alignment | any trend segment |
| pnl_after_loss, reentry_gap_after_loss, same_side_reentry | segment after_loss_15m, detector revenge |
| size_after_loss, martingale_index | detector martingale |
| tilt_score | detector tilt |
| trades_per_day_mean, trades_per_day_max, trades_per_day_cv | detector overtrading |
| loss_beyond_sl_rate | detector stop_moved_away |
| risk_cv | any volume segment |
| median_hold_minutes, style | any holding-time segment |
| main_session | any session segment |
| long_share | any direction segment |

## 3. Layer A weak points [guide; the top-3 list is an addition]

These are listed apart (`weak_points.rule_score`). At most 3 scored features, each with at least 5
points lost (cap lines excluded). Each comes with its value, anchors, points lost and
`advice_key` `rule_<feature>`. The full list stays in `scores.rule_score.points_lost`. A feature is
skipped when a reported weak point already covers it, by the E5 mapping, with `friday_close`
renamed `weekend_hold`.

## 4. What-if (A9) [decision 78, guide 11]

The report has a top-level `what_if` list with the two decided rules. Each entry has rule,
advice_key, status, trades_affected, net_pnl_before, net_pnl_after, max_drawdown_before,
max_drawdown_after, approximation, and the note "estimate: other trades assumed unchanged".
Deposits and withdrawals are applied at their times. Equity curves appear in figures only. Under 10
trades, or with no starting balance, the status is `not_available`.

- **fixed_1pct_risk** (approximation): the trades are replayed in open order. E_i is the replay
  balance before the trade: the start, plus cash flows to date, plus the replayed nets of the
  trades closed before it opened. Then k_i = 0.01 × E_i / risk_i, with the initial-stop risk or
  the proxy risk. The implied lot (volume × k_i) is rounded to 0.01 and clipped to the FxPro gold
  limits [0.01, 50], and k_i is recomputed from it. The trade's net P&L (with commission and swap)
  is scaled by k_i. A trade with no computable risk, or a replay balance ≤ 0, is kept unchanged and
  counted (`trades_unchanged_no_risk`).
- **no_trade_30min_after_loss:** every trade opened within 30 minutes after the close of a losing
  trade (net < 0) is removed, on the original sequence.

Kept as documented additions **[addition]**, on each money weak point: E5's own hindsight what-if
(`skip` without its trades, and `size_cap` at the median volume for the volume segment), marked
`hindsight_estimate: true`.

## 5. Advice keys (A10)

Every weak point and what-if carries a fixed `advice_key`; the text is written in step E6. The
keys are:
- `seg_<segment>` for segments (one key for all sessions, `seg_session`, and one for all weekdays,
  `seg_weekday`);
- `det_emotional_burst`, or `det_<first detector>`, for detector weak points;
- `model_<group>` for model explanations;
- `rule_<feature>` for Layer A;
- `whatif_fixed_1pct_risk` and `whatif_no_trade_30min_after_loss`.

The full list is in the pre-registration.

## 6. Evaluation

### E5d evaluation (A3)

Run once with `python -m tools.trader_synth.e5d run`, which took 5.9 minutes with 12 processes on
1,818 validation traders and 1,894 robustness variants. Both selections are computed in the same
pass from the same contributions. The E5c selection recomputed this way matches the stored E5c
results exactly, trader by trader. Notebook 07, section "Step E5d"; figures in `figures/E5d/`.
Nothing was changed after the run.

| Group | Traders | E5c: with a model item | E5d: with a model item | E5c: no weak point | E5d: no weak point |
| --- | --- | --- | --- | --- | --- |
| conservative | 150 | 74.7% | 20.0% | 23.3% | 73.3% |
| disciplined | 150 | 86.7% | 26.7% | 10.0% | 60.7% |
| aggressive | 150 | 70.0% | 39.3% | 19.3% | 45.3% |
| gambler | 144 | 99.3% | 45.1% | 0.0% | 16.7% |
| revenge | 150 | 77.3% | 44.0% | 9.3% | 27.3% |
| martingale | 149 | 97.3% | 72.5% | 0.0% | 0.0% |
| overtrader | 150 | 100% | 60.7% | 0.0% | 28.0% |
| novice | 148 | 97.3% | 41.9% | 2.0% | 25.7% |
| blends | 627 | 92.8% | 58.7% | 4.1% | 20.9% |
| all | 1,818 | 89.5% | 48.9% | 6.7% | 30.0% |

- **Reported weak points:** 2,438 (E5c: 5,790). The 779 money weak points are unchanged; model
  explanations fall from 5,011 to 1,659. Mean weak points per trader: 1.34 (E5c: 3.19).
- **Most frequent groups in E5d** (share of validation traders): no_sl_rate 11.6%,
  leverage_used_p95 10.8%, entry_efficiency 10.0%, disposition_ratio 9.7%, size_after_loss 7.9%,
  max_drawdown 6.2%, tilt_score 6.0%, martingale_index 5.7%, profit_factor 5.6%, exposure_peak
  5.0%.
- **Gone:** win_rate (28.3% in E5c), style (25.7%), breakeven_wr (12.2%) and return_concentration
  (11.5%) no longer appear.
- **New:** exposure_peak and exit_efficiency appear in E5d but never did in E5c. Their contribution
  is above −0.25 but worth 5 or more points, because a logit near 0 is where P(good) is most
  sensitive.
- **Planted behaviours:** identical to E5c, as expected; the robustness references match variant
  by variant. Careful types: H2 1/25 recall, 0/25 false; H3 1/4, 0/4; H4 none eligible; H6 0/9,
  0/9. E1 is met for H2, H3 and H6; E2 is met for H2 and H3, not for H6. All archetypes, H2: 28/85
  vs 7/85.
- **Time and determinism:** the 878-trade history takes 0.34 s for weak points, 20.38 s in all
  (budget 60 s), with two runs identical. Other programs were open (MT5 terminal, NordVPN,
  RogueKiller); no job of ours was running.

### E5c evaluation (A11)

Run once with `python -m tools.trader_synth.e5c run`, which took 6.1 minutes with 12 processes:
1,894 E4d variants with 10 or more trades (all reproduced their stored features) and 1,818
validation traders. Notebook: `tools/trader_synth/notebooks/07_weak_points.ipynb`, section
"Step E5c"; figures in `figures/E5c/`. Nothing was changed after the run.

**Planted behaviours.** A match is a reported weak point (one of the at most 5) that contains a
listed segment or detector:
- H2 → `after_loss_15m`, revenge or tilt (the emotional-burst detector weak point);
- H3 → `no_initial_stop`, no_stop or stop_moved_away;
- H4 → any session segment;
- H6 → `weekend_hold`.

Eligible variants are heavy variants without drift with at least 30 trades, at least 15 touched
and at least 10 untouched trades. E5 used 10 touched and 5%, so it had more eligible variants.
Rates have Wilson 95% intervals.

| Group | Behaviour | E5 recall | E5c recall | E5 false rate | E5c false rate |
| --- | --- | --- | --- | --- | --- |
| careful types | H2 | 3/29, 10.3% | 1/25, 4.0% [0.7, 19.5] | 0/29 | 0/25 [0.0, 13.3] |
| careful types | H3 | 3/11, 27.3% | 1/4, 25.0% [4.6, 69.9] | 0/11 | 0/4 |
| careful types | H4 | 0/1 | 0/0 (none eligible) | 0/1 | 0/0 |
| careful types | H6 | 0/21 | 0/9 [0.0, 29.9] | 0/21 | 0/9 |
| all archetypes | H2 | 54/114, 47.4% | 28/85, 32.9% [23.9, 43.5] | 14/114, 12.3% | 7/85, 8.2% [4.0, 16.0] |
| all archetypes | H3 | 5/16, 31.2% | 1/7, 14.3% | 1/16, 6.2% | 0/7 |
| all archetypes | H4 | 3/10, 30.0% | 1/3, 33.3% | 1/10, 10.0% | 0/3 |
| all archetypes | H6 | 0/21 | 0/9 | 0/21 | 0/9 |

**Expectations, careful types (as in E5):**
- **E1** (false rate ≤ 10%): **met** for H2, H3 and H6; H4 has no eligible careful variant.
- **E2** (recall above the false rate): **met for H2 and H3; not met for H6**; H4 not
  assessable.
- The counts are small; the differences from E5 are within the intervals. Fewer variants are
  eligible (15 trades), and q = 0.05 with the −1% rule is stricter. All archetypes: recall on H2
  is lower (32.9% vs 47.4%) and the false rate too (8.2% vs 12.3%).

**Segment funnel (validation, 1,274 traders with 30 or more trades).**

| Step | E5 | E5c |
| --- | --- | --- |
| eligible segments | 19,253 | 16,485 |
| below the rest | 9,696 | 8,394 |
| significant before BH | 1,702 (p ≤ 0.10) | 1,182 (p ≤ 0.05) |
| after BH | 527 (q = 0.10) | 447 (q = 0.05) |
| after the stability rule | 410 | 396 |
| after the −1% rule | — | 279 |

- **E5c drops:** BH drops 62% of the raw hits, the stability rule 11% of the BH survivors, and the
  −1% rule 30% of the stable segments.
- The −1% rule also dropped 271 detector weak points; their detectors stay flagged in the
  detectors section.
- No trade lacked a computable R; every synthetic trader has stopped trades for the proxy.

**Validation summary (1,818 traders).**

| Group | Traders | Items per trader | Money | Model | Share with none | With a model item | E5 money | E5 share none |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| conservative | 150 | 1.92 | 0.08 | 1.84 | 23.3% | 74.7% | 0.08 | 92.0% |
| disciplined | 150 | 2.04 | 0.20 | 1.84 | 10.0% | 86.7% | 0.19 | 83.3% |
| aggressive | 150 | 1.92 | 0.28 | 1.64 | 19.3% | 70.0% | 0.43 | 64.0% |
| gambler | 144 | 4.37 | 0.66 | 3.71 | 0.0% | 99.3% | 0.90 | 23.6% |
| revenge | 150 | 2.55 | 0.63 | 1.93 | 9.3% | 77.3% | 0.76 | 38.7% |
| martingale | 149 | 3.52 | 0.56 | 2.96 | 0.0% | 97.3% | 1.05 | 1.3% |
| overtrader | 150 | 3.49 | 0.27 | 3.22 | 0.0% | 100% | 0.42 | 64.7% |
| novice | 148 | 4.43 | 0.63 | 3.80 | 2.0% | 97.3% | 0.74 | 38.5% |
| blends | 627 | 3.50 | 0.46 | 3.04 | 4.1% | 92.8% | 0.64 | 43.5% |
| all | 1,818 | 3.19 | 0.43 | 2.76 | 6.7% | 89.5% | 0.60 | 48.4% |

- **Money weak points** are rarer than in E5 (0.43 vs 0.60 per trader). The order still follows
  risk: careful traders get the fewest.
- **Model explanations fill most slots:** 89.5% of traders have at least one, and 5,011 of the
  5,790 reported items are model explanations (740 behavioural, 39 calendar). Even 74.7% of
  conservative traders get one.
- The −0.25 log-odds threshold is reached often because the Layer B coefficients reach ±1.2 on
  standardised inputs. The groups most often at or below −0.25 are size_after_loss (33%),
  no_sl_rate (31%), win_rate (31%), disposition_ratio (28%), style (28%), leverage_used_p95 (26%)
  and max_drawdown and entry_efficiency (23% each) (`figures/E5c/layer_b_contributions`).
- These are relative to the average *training* trader, so a careful trader can still have
  features that lower its outcome estimate.
- This is the registered rule. It is reported as found and not tuned.

**What-if on validation (both rules computed for all 1,818 traders).**

| Rule | Trades affected (median) | Net P&L change: median, p10, p90 | Share better | Max DD change (median) | Share with lower DD |
| --- | --- | --- | --- | --- | --- |
| fixed_1pct_risk | 50 | 0, −3,383, +2,329 | 49.3% | −3.5 points | 69.3% |
| no_trade_30min_after_loss | 8 | 0, −956, +1,516 | 48.7% | −0.4 points | 56.3% |

- **The medians are exactly 0:** about half the traders gain and half lose, and the middle falls
  among traders with no change (1.8% and 11.6%).
- Fixed 1% risk mostly lowers the drawdown; its P&L effect goes either way. No trade lacked a risk
  value.
- Both are estimates with other trades assumed unchanged.

**Time and determinism (E5c).** The same 878-trade history with prices, with the measurement taken
when no job of ours was running. Other programs were open (MT5 terminal, NordVPN, RogueKiller).

| Part | E5 | E5c |
| --- | --- | --- |
| evaluation | 3.40 s | 3.89 s |
| weak points (with contributions and both what-ifs) | 0.48 s | 0.35 s |
| 500 bootstrap resamples | 15.44 s | 16.18 s |
| style change | 0.04 s | 0.04 s |
| **total** | 19.92 s | **20.91 s** (budget 60 s) |

The weak points are faster despite the bootstrap tests, because there are fewer segments (no hour
blocks) and the resampling is vectorised. Two runs give identical output (tested on the route as
well).

### E5 evaluation (as recorded in step E5)

Run once with `python -m tools.trader_synth.e5 run`, which took 7.1 minutes with 12 processes:
1,894 E4d variants with 10 or more trades and 1,818 validation traders. All 1,894 variant
histories reproduced their stored features. Notebook:
`tools/trader_synth/notebooks/07_weak_points.ipynb`; figures in `figures/E5/`.

**Planted behaviours.** A match is a reported money weak point (one of the top 5) that contains a
segment or detector mapped to the behaviour:
- H2 → revenge, tilt or `after_loss_15m`;
- H3 → `no_initial_stop`, no_stop or stop_moved_away;
- H4 → any session or hour-block segment;
- H6 → `friday_close`.

Only heavy variants without drift count, and only those whose planted trades are eligible (at
least 30 trades, at least 10 and 5% touched, at least 10 untouched). Rates have Wilson 95%
intervals.

| Group | Behaviour | Recall on heavy | False rate on clean twins |
| --- | --- | --- | --- |
| careful types | H2 | 10.3% [3.6, 26.4] (3/29) | 0.0% [0.0, 11.7] (0/29) |
| careful types | H3 | 27.3% [9.7, 56.6] (3/11) | 0.0% [0.0, 25.9] (0/11) |
| careful types | H4 | 0.0% (0/1) | 0.0% (0/1) |
| careful types | H6 | 0.0% [0.0, 15.5] (0/21) | 0.0% [0.0, 15.5] (0/21) |
| all archetypes | H2 | 47.4% [38.4, 56.5] (54/114) | 12.3% [7.5, 19.6] (14/114) |
| all archetypes | H3 | 31.2% [14.2, 55.6] (5/16) | 6.2% [1.1, 28.3] (1/16) |
| all archetypes | H4 | 30.0% [10.8, 60.3] (3/10) | 10.0% [1.8, 40.4] (1/10) |
| all archetypes | H6 | 0.0% [0.0, 15.5] (0/21) | 0.0% [0.0, 15.5] (0/21) |

**Expectations, careful types:**
- **E1** (false rate ≤ 10% for each behaviour): **met** for all four behaviours (0 of 29, 11, 1 and
  21).
- **E2** (recall above the false rate for each behaviour): **met for H2 and H3; not met for H4 and
  H6.** H4 has a single eligible careful variant. H6 Friday holds were never found: the held trades
  do not lose clearly more money than the rest, so no segment passes BH. Weak points measure money
  given up, not rule breaking; a Friday hold that does not cost money is not a weak point. The
  rule-break itself still shows in Layer A (`weekend_hold_rate`).

These numbers are small and descriptive. Nothing was changed because of them.

**Validation split (1,818 traders with 10 or more trades).**

| Group | Traders | Money weak points per trader | Share with none | Layer A weak points per trader |
| --- | --- | --- | --- | --- |
| conservative | 150 | 0.08 | 92.0% | 0.15 |
| disciplined | 150 | 0.19 | 83.3% | 0.14 |
| aggressive | 150 | 0.43 | 64.0% | 0.36 |
| gambler | 144 | 0.90 | 23.6% | 1.26 |
| revenge | 150 | 0.76 | 38.7% | 0.31 |
| martingale | 149 | 1.05 | 1.3% | 0.93 |
| overtrader | 150 | 0.42 | 64.7% | 0.12 |
| novice | 148 | 0.74 | 38.5% | 0.56 |
| blends | 627 | 0.64 | 43.5% | 0.48 |
| all | 1,818 | 0.60 | 48.4% | 0.48 |

- Careful traders mostly get none; risky archetypes get more. No trader had more than five money
  weak points, so none was ever left out.
- **Segments:** 1,274 traders had 30 or more trades, giving 19,253 eligible segments:
  - 9,696 below the rest;
  - 1,702 significant before BH (raw p ≤ 0.10);
  - 527 after BH, so **BH dropped 69%** of the raw hits;
  - 410 kept, so **the stability rule dropped 22%** of the BH survivors.
- Kept segments are mostly holding-time, volume, direction and session groupings (see
  `figures/E5/money_impact_by_segment`).
- **Layer A weak points are rare:** 26% of traders have any. The score's weights spread the points
  lost thinly, so few features reach 5 points.

**Time and determinism.** On the 878-trade synthetic history with prices (the E4b/E4c timing history,
no background job):

| Part | Time |
| --- | --- |
| evaluation | 3.40 s |
| weak points | 0.48 s |
| 500 bootstrap resamples | 15.44 s |
| style change | 0.04 s |
| **total** | **19.92 s** (the route's budget is 60 s) |

Two runs give identical weak points. The route returns the same body apart from `generated_at`
(tested).

## 7. PART 0.2 of step E5: LLM availability (findings only)

This was a read-only search of tracked files with `git grep`, plus a check of which variable
names are set in the current process environment (names only, never values). **No .env file was
opened**: `.env` is git-ignored, so `git grep` never reads it. No key was printed or written
anywhere, and no network call was made.

- **ai-service**
  - `pyproject.toml` lists `google-genai==2.30.1` among the core dependencies.
  - `app/agent/llm.py` calls Gemini through `google.genai`, with default model `gemini-3.6-flash` and
    the variables `GEMINI_API_KEY`, `GEMINI_MODEL` and `EXPLAIN_LLM_TIMEOUT_SECONDS`. It is used by
    `app/agent/explain.py`.
- **backend**
  - `google-genai==2.30.1`.
  - Settings for Gemini (`gemini_api_key`, `chart_vision_model`, `ai_chat_model`,
    `ai_llm_provider = "gemini"`) and for a hosted OpenAI-compatible chat API (`llm_base_url`,
    `llm_api_key`, `llm_model`).
- **Templates and CI**
  - `.env.example` (a tracked template) and `docker-compose.yml` name those variables.
  - CI uses a dummy key with a fake Gemini; deploy writes the key from a repository secret.
- **Not found:** no OpenAI or Anthropic SDK, and no `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`.
- **Set in this environment:** none of `GEMINI_API_KEY`, `GEMINI_MODEL`,
  `EXPLAIN_LLM_TIMEOUT_SECONDS`, `AI_CHAT_MODEL`, `AI_LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_API_KEY`,
  `LLM_MODEL`, `CHART_VISION_MODEL`, `CHART_VISION_BASE_URL`, `OPENAI_API_KEY` or
  `ANTHROPIC_API_KEY`.
- **For the narrative step:** `app/trader` imports no other ai-service module, so it cannot reuse
  `app/agent/llm.py` directly.

## 8. Limits

- Segment tests on small histories have little power. Most histories end with few or no segment
  weak points.
- Overlapping segments are tested separately. BH controls the false discovery rate across them only
  under positive dependence.
- The −1% threshold is our reading of the guide's "large"; the documents give no number.
- The 5-point rule borrows Layer A's threshold; it was not chosen on these data. Layer B
  contributions explain the model's estimate against the average training trader; they are
  not causal.
- Fixed 1% risk is an approximation: other trades are assumed unchanged, and prices are not
  re-simulated. The skip what-if is a hindsight estimate that overstates the gain.
- No weak point, contribution, score, type or band of the real trader or the demo fixtures is
  reported. The demo what-if figures are written only under `TRADER_ANALYSIS_PRIVATE_DIR`.
