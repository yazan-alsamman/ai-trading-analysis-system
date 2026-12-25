# Synthetic trader generator (steps E3a, E3a2 and E3a3)

Decisions 73, 74, 82 and 83; the guide's Section 6; Amendment 4 "Split windows", "History
lengths", "Layer B label" and "Cost model".

- **E3a3 (current):** `tools/trader_synth/config/generator_v1_3.toml` under
  `preregistration_E3a3.toml` (see "v1.2 -> v1.3"): v1.2 with skill never below 0.
- **E3a2 (kept unchanged as a record):** `generator_v1_2.toml` under `preregistration_E3a2.toml`
  (see "v1.1 -> v1.2"); dataset `e3a2-ff9044b95252`.
- **E3a (kept unchanged as a record):** `generator_v1_1.toml`, a correction of `generator_v1.toml`
  (see "v1 -> v1.1"), under `preregistration_E3.toml`; dataset `e3a-22100375c9d9`.
- Hashes of all of them: [registry.md](registry.md).

**Integrity.** Every value below was written before any synthetic trader was generated. Each one
comes from the guide's table 6.1 or from common trading practice, and the source is given row by
row. Nothing was tuned to make the real trader or the demo fixtures fall into a type.

A corrected `generator_v1.1` is allowed in one case only: a TRAINING-split sanity figure shows an
archetype not behaving as its own definition here says. The reason is then recorded in this file.
Validation and test results never change the generator.

## v1 -> v1.1 (correction allowed by the pre-registration)

**Check.** Before the dataset was built, a sanity check ran 40 pure TRAINING traders of each
archetype under v1. These are the first 40 of each archetype in the pre-registered plan, so they
are the same traders the dataset will hold. Each archetype's measured behaviour was compared with
its own definition. Figure `E3a/definition_check` shows v1 and v1.1 side by side.

**Finding.** Three archetypes failed their definitions, all for one reason: the planned holding
time ended trades before their orders could act.

| Archetype | Definition (guide 6.1) | v1, measured | Change in v1.1 | v1.1, measured |
|---|---|---|---|---|
| Disciplined pro | "TP hits" | 60% of trades closed on the time limit | hold_minutes 30-720 -> 240-2880 (the orders act first) | 19% on time |
| Martingale / grid | "win rate 70-90%" | win rate 52% (single positions 60%; 53% closed on time) | hold_minutes 30-1440 -> 1440-10080 (held until the target) | win rate 66% |
| Overtrader / scalper | "small - after costs" | median expectancy -0.44 R; spread 0.35 R a trade | stop_atr 0.1-0.5 -> 0.5-1.2 (a scalper's stop of about $1.5-4 on 2016-2022 gold) | -0.15 R; spread 0.13 R |

**Scope.** Nothing else changed: skill, costs, counts and every other range stay as in v1. No
validation or test trader was generated before the change.

**Seen and not changed.** Seen in the same check, and left as they are because changing them is
not allowed for this reason:
- The martingale trader's realised trades per day (about 3) are below its range of 5-40, because
  one position at a time is held until its target.
- With one skill distribution, no archetype reaches a positive median expectancy after costs, so
  the guide's "Edge" column is not met. Disciplined traders, for example, measured -0.07 R.

The brief fixes the skill distribution, so neither was changed; both are reported.

## v1.1 -> v1.2 (step E3a2)

**Why.** The E3a review found problems visible on the TRAINING split and against the guide's own
definitions:
- the commission was inferred, not read from the broker;
- swap was missing;
- every archetype had the same skill, so the guide's "Edge" column was not met;
- every trader sized by percent risk, so real traders fell outside the synthetic `risk_cv` range;
- very fast traders had no regime;
- the regime came out as planned for only 37-42% of traders.

**Disclosure.** The E3a validation and test aggregates (P(good)) were seen in that review. No model
has been trained. Every v1.2 change below is justified by the training split, the guide or the
broker's specification, never by validation or test results.

**What stays.**
- Every behaviour range of v1.1 (except the two lower risk bounds below), the label, the splits
  and the counts.
- The E3a dataset is kept unchanged as a record. v1.1 still reproduces it: 21 of 21 sampled
  training traders came out identical after the v1.2 code was added.

| Area | v1.1 | v1.2 | Justification |
|---|---|---|---|
| Commission | $8 per lot round trip, at the close | $3.50 per lot per deal, entry and exit, each deal rounded to the cent half up | Broker specification (A2); explains the measured 0.01-lot trade exactly |
| Swap | none | long -$69.25, short +$17.15 per lot per night at the server day change, triple on Wednesday night; constant for all years | Broker specification (A3); constant is a stated limitation |
| Contract, lots | 100 oz; 0.01-50 lots | 100 oz; 0.01-500 lots, step 0.01 | Broker specification (A1) |
| Skill | one distribution, U[0, 0.10], peek only right | per archetype: centre from the training pilot, +-0.30 uniform, signed (a negative skill takes the wrong side) | Guide 6.1 "Edge" column (B1) |
| Sizing | percent risk, or a fixed lot set from it, per archetype share | per trader, independent of archetype: fixed lot 55% (from 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1), percent 30%, erratic 15%; novice 35 / 15 / 50 | Most retail traders trade a fixed lot (B2); guide: novice "unstable" |
| Minimum lot | a wanted lot under 0.01 skipped the trade | traded as 0.01: small accounts over-risk | B3 |
| Lowest risk | conservative 0.25%, disciplined 0.5% | conservative 0.02%, disciplined 0.05% | B3: down to 0.02% where the account allows |
| Sessions | primary session + concentration | plus a narrow window (one 1-3 hour window a day) for 15% of traders in every archetype | B4 |
| Direction | peek, else H1 trend with weight U[0, 1], else a coin | peek (skill), else a fair coin; no trend following | B5: 50/50 in expectation; swap is asymmetric |
| Regime | window over the whole history; none under 4 days | the 20 trading days (server days) ending at the history's last trade; thresholds from 20-day windows of the training prices | B6: every trader has one |
| Strata | one trader per planned cell | 1.6x candidates, then quota selection on (target, regime, year) only | B7 |
| History start | 4 days after the split's start | at least 30 days after it, so the regime's 20 trading days lie inside the split | B6 |

**Rules in detail.**
- **Swap:** the server clock is UTC plus the export's measured offset. Each server 00:00 that a
  position is open across charges one night if it ends a Monday to Friday, three if it ends a
  Wednesday. A position closed before 00:00 pays none, and the weekend day changes are free. Swap
  is credited at the close, rounded to the cent.
- **Fixed lot:** the listed lot nearest (in log) to the lot the trader's percent risk would give at
  its first trade of that day mode, never above what the margin allows. It then stays constant,
  except for rule breaks, tilt, martingale escalation, the size after a loss and size errors. Its
  risk per trade then varies with the stop distance.
- **Erratic:** the percent-risk lot times a lognormal factor (sigma 0.9) on every trade.
- **Blends:** one sizing mode per trader, drawn from the two archetypes' shares mixed by the blend
  weight; skill centred on the weighted mean of the two centres.
- **Direction:** every entry draws the peek and the coin, so the random stream does not depend on
  which one is used.

## v1.2 -> v1.3 (step E3a3)

**Why.** In v1.2 the skill pilot set the Random novice's centre to -0.3, and gambler and martingale
kept negative tails. A negative skill means the generator looks at the future and takes the WRONG
side on purpose. No human does that: a trader who is reliably wrong would be profitable by
reversing. It also contradicts the guide's name "Random novice", and it makes `skill_vs_random`
behave in synthetic traders as it cannot in real ones (decision 83). The change follows the guide's
definition, not any result.

**Disclosure.** The E3a2 validation and test aggregates were seen, including the overtrader test
P(good) of 0.80. No change is based on them, and no model has been trained.

| Item | v1.2 | v1.3 |
| --- | --- | --- |
| Skill | centre + 0.3 x U(-1, 1), clipped to [-1, 1]; a negative skill takes the wrong side | max(0, centre + 0.3 x U(-1, 1)): a draw below 0 is exactly 0 (random direction) |
| Novice | centre -0.3 (pilot) | skill exactly 0: centre 0, half-width 0; every trade a coin flip |
| Blend | weighted centre, half-width 0.3 | weighted centre and weighted half-width: the novice share contributes 0 |
| Mean skill (pure) | gambler 0.20, martingale 0.10 | gambler about 0.21 (1/6 at exactly 0), martingale about 0.13 (1/3 at 0) |
| Everything else | | unchanged: other centres, half-width 0.3, costs, sizing, sessions, regime, counts; no new pilot |

Clipping, not redrawing: the brief first asked for a redraw, which would move martingale's mean
skill from 0.10 to 0.20 and gambler's from 0.20 to 0.25. The project owner replaced it with
clipping before anything was written (registry.md). The novice's negative edge now comes only from
costs, risk and exits, as the guide describes.

## Skill pilot (B1, training only)

**Setup.**
- **Traders:** 40 pure TRAINING traders per archetype, with their own seed (73100), never a
  dataset seed, and the E3a strata cycle.
- **Grid:** each trader was simulated at every centre from -0.5 to 0.6 in steps of 0.1, with common random
  numbers: the same traders, only the centre moves.
- **Expectancy:** the engine's own R (`derive`: net P&L over the stop risk, or the engine's proxy),
  averaged over the history.
- **Rule:** written in the configuration before the pilot. The chosen centre is the one whose
  pilot median lies inside the target range, nearest to its midpoint.

**Edge mapping.** The guide's qualitative "Edge" column, mapped to expectancy after costs (R a
trade):

| Guide wording | R a trade |
|---|---|
| "small" | up to 0.10 |
| "+" | up to 0.25 |
| "-" | down to -0.30 |

**Result.**

| Archetype | Target (R) | Centre | Pilot median (R) | Pilot positive share |
|---|---|---|---|---|
| conservative | +0.00 to +0.10 | +0.3 | +0.059 | 60% |
| disciplined | +0.05 to +0.25 | +0.6 | +0.133 | 72% |
| aggressive | +0.00 to +0.20 | +0.6 | +0.124 | 62% |
| gambler | -0.15 to +0.00 | +0.2 | -0.081 | 28% |
| revenge | +0.00 to +0.10 | +0.6 | +0.074 | 62% |
| martingale | -0.05 to +0.05 | +0.1 | -0.004 | 50% |
| overtrader | -0.10 to -0.02 | +0.5 | -0.066 | 18% |
| novice | -0.30 to -0.05 | -0.3 | -0.177 | 2% |

**Pilot medians by centre (R):**

| Archetype | -0.5 | -0.4 | -0.3 | -0.2 | -0.1 | +0.0 | +0.1 | +0.2 | +0.3 | +0.4 | +0.5 | +0.6 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| conservative | -0.46 | -0.32 | -0.25 | -0.22 | -0.16 | -0.09 | -0.02 | +0.01 | +0.06 | +0.11 | +0.15 | +0.22 |
| disciplined | -0.37 | -0.33 | -0.29 | -0.22 | -0.19 | -0.20 | -0.14 | -0.02 | +0.05 | +0.06 | +0.11 | +0.13 |
| aggressive | -0.46 | -0.40 | -0.35 | -0.28 | -0.24 | -0.25 | -0.19 | -0.11 | -0.08 | -0.03 | +0.03 | +0.12 |
| gambler | -0.40 | -0.34 | -0.33 | -0.28 | -0.24 | -0.14 | -0.12 | -0.08 | -0.03 | +0.02 | +0.07 | +0.16 |
| revenge | -0.27 | -0.27 | -0.19 | -0.16 | -0.15 | -0.09 | -0.07 | -0.08 | -0.03 | -0.03 | +0.01 | +0.07 |
| martingale | -0.46 | -0.24 | -0.24 | -0.17 | -0.10 | -0.11 | -0.00 | -0.07 | +0.12 | +0.09 | +0.23 | +0.30 |
| overtrader | -0.22 | -0.21 | -0.19 | -0.19 | -0.18 | -0.15 | -0.13 | -0.13 | -0.12 | -0.08 | -0.07 | -0.07 |
| novice | -0.38 | -0.19 | -0.18 | -0.12 | -0.13 | -0.09 | -0.12 | -0.10 | -0.03 | -0.01 | +0.01 | +0.04 |

**Notes.**
- **Top of the grid:** disciplined, aggressive and revenge are chosen at 0.6. At that centre their
  medians are inside the target range, and the 0.5 centre is too.
- **Novice:** its target is "-" ([-0.30, -0.05] R). Its centre of -0.3 gives skill from -0.6 to 0,
  so only 2.5% of the pilot's novices had a positive expectancy. It is expected to fall under the
  10% positive-share flag; that is reported, not changed.
- **Peeks:** a peek reads the move over the planned holding time, and a stop can still end the
  trade first. That is why a skill of 0.3 buys only about 0.1-0.2 R.

## How one trader trades

The guide's 6.2 loop is run on events rather than on every bar. Results are the same, and the
simulation is fast enough for about 12,000 traders.

1. **Drawing the trader.** Every parameter is drawn once from the trader's archetype ranges.
   - Draws are uniform, except `trades_per_day`, `hold_minutes` and the account size, which are
     log-uniform.
   - Every draw is independent of the others.
   - Any value an archetype does not fix comes from `[common]`. This includes the primary session,
     the session concentration, trend following, news share, daily dispersion, the size-error rate
     and the account size ($200-$50,000).
2. **Entry times.** Each trading day gets a number of entries drawn as Poisson(`trades_per_day` x
   a gamma day-activity factor). The factor's shape is `day_dispersion`; a low shape gives bursty
   days. Each entry minute is then drawn as follows:
   - with probability `session_concentration`, inside the primary session;
   - with probability `news_share`, within 15 minutes of a High release of the five counted
     series;
   - otherwise, any open minute of the day.

   An entry must fall on an M1 bar that exists and lies inside the gold schedule. The schedule is
   the engine's: America/New_York, a daily break 17:00-18:00 and the weekend. Holidays have no
   bars, so the market is never entered while closed.
3. **Direction.**
   - With probability `skill`, the direction is the sign of the bid move from entry to entry plus
     the planned holding time. This is the only look at future prices, and it is guide 6.2's
     mechanism.
   - Otherwise the direction follows the H1 EMA(50) slope with probability
     `trend_follow_weight`, and is random the rest of the time.
   - A revenge re-entry keeps the losing trade's side.
4. **Stop and target.**
   - **Stop:** placed with probability `stop_use`, at `stop_atr` x ATR(14, H1). While tilted, the
     probability is lowered by `tilt_stop_drop`.
   - **Target:** placed with probability `target_use`, at `rr` x the stop distance.
   - **Mental stop:** a trade without a stop still has one at the same distance. It is used for
     sizing, and the trade is closed at `pain_r` of these distances (the trader holds the loser).
5. **Size.**
   - **Fixed-risk sizing** (probability `fixed_risk_share`): the closed balance x `risk_pct` x a
     per-trade lognormal noise (`risk_noise`), divided by the stop distance x 100 oz.
   - **Otherwise a fixed lot,** set from the starting balance.
   - **Multipliers:** `size_after_loss` applies after a loss. A martingale trader instead uses
     `martingale_multiplier` per consecutive loss, up to `max_steps`, then starts again. While
     tilted the size is multiplied by `tilt_risk_multiple`. A size error (`size_error_rate`) makes
     the lot 10x too large or too small.
   - **Limits:** the lot is rounded to 0.01, with at least 0.01 and at most 50 lots, and capped by
     1:200 margin. A small account is therefore forced above its risk percentage, as in real life.
6. **Path.** The exit is found on M1 bars:
   - Stop and target are checked on each bar's range. A buy exits at the bid and a sell at the ask
     (bid + the bar's spread).
   - If both are inside one bar, the stop is taken first. A bar that opens beyond the stop fills at
     its open.
   - **Stop widening (hope):** with probability `stop_widen_rate`, the first touch of the stop moves
     it away once, by `widen_factor`. The final stop then differs from the opening one.
   - **Early close (fear):** with probability `early_close_rate`, a winner is closed at
     `early_close_fraction` of its target.
   - **Loss cutting:** with probability `cut_loss_rate`, a loser is cut at `cut_at_r` R.
   - **Time exit:** otherwise the trade closes at the end of its planned holding time.
7. **Grid.** With probability `grid_rate`, a position is averaged down: up to `grid_adds` more
   positions open at `grid_spacing_atr` steps against it. They all close together at the target
   measured from the average entry, at the pain limit, or at the time limit.
8. **After a close.**
   - **Balance:** the closed balance and the win and loss streaks are updated.
   - **Tilt:** every loss adds 1 to the tilt level, which halves every `tilt_half_life_minutes`.
     The trader is tilted at a level of 2 or more.
   - **Revenge:** after a loss, with probability `revenge_rate`, a same-side re-entry follows within
     `revenge_gap_minutes`.
   - **Blown account:** at a balance of 10% of the start or less, the account is blown and the
     trader stops.
9. **Rule breaks.** With probability `rule_break_rate` per trade, the trader breaks its own rule:
   the stop decision is flipped, so a disciplined trader skips a stop and a gambler uses one, and
   the risk is multiplied by U[0.5, 3].
10. **Blends.** A blended trader of the pair (A, B) has weight w ~ U[0.3, 0.7] and a soft label
    (w, 1 - w). It draws full parameter sets for both archetypes and trades each day with A's set
    with probability w, else with B's. The account, session preference, skill and seed are shared.
    This reads guide 6.3's "real people are mixtures" as a mood that lasts a day.

**Costs** (Amendment 4 "Cost model", brief B2):
- **Spread:** the export's per-bar spread, which is the lowest in the bar, a lower bound.
- **Commission (v1 and v1.1):** $8 per lot per round trip, inferred from one 0.01-lot trade on the
  FxPro MT5 demo account on 21 December 2026. **Corrected in v1.2** to the broker's specification:
  $3.50 per lot per deal, each deal rounded to the cent half up, which explains that trade exactly
  ($0.035 -> $0.04 per deal, $0.08 in all). The E3a dataset keeps the v1.1 value as a record.
- **Swap (v1 and v1.1):** not modelled. v1.2 charges the specification's swap (see "v1.1 -> v1.2").

**Output.** Each trader is produced in exactly the engine's `History` structure (`normalise`):
- server-clock times, from the export's measured offset, plus UTC times;
- stop and target at entry and at closing, and the commission;
- the source left as "manual".

The features and detectors then come from `app.trader.engine.evaluate`, the same code as real
reports. It reads prices through `ClippedPrices`, which refuses any bar after the history's last
close. The engine imports nothing from `tools/` (tested).

## Windows and labels

- **Span.** A trader's history and its 6-month future window lie inside its split's period:
  - training 2016-01-19 to 2022-12-31;
  - validation 2023-01-01 to 2024-06-30;
  - test 2024-07-01 to 2025-06-30.

  The history ends at the earlier of two points: the target number of closed trades, or split end
  minus 6 months. Both the target and the actual length are recorded. The future window starts at
  the next minute and lasts 6 calendar months, with the same behaviour and the same state.
- **Label.** good = 1 if, over the future window, the closed-balance drawdown stayed at or below
  30% and the net return was above 0. An account blown in the future window, or already blown in
  the history, is good = 0. Drawdown and return are measured from the balance at the start of the
  future window.
- **Sensitivity (brief C6).** The same traders, with the same seeds, are re-simulated with the
  reference spread of $0.26 instead of the per-bar spread. Only the label is kept from that run.

## Parameter table and justification

"Guide" means the guide's table 6.1; the table's figures are used as written there.

| Parameter | Ranges by archetype (Cons / Disc / Aggr / Gamb / Reven / Mart / Over / Nov) | Source |
|---|---|---|
| risk_pct (%) | .25-1 / .5-2 / 2-5 / 5-25 / 1-3 / .3-.8 / .5-2 / 1-10 | Guide. Martingale: "0.5% base", set to .3-.8 |
| risk_noise (sigma) | .1-.2 / .05-.15 / .2-.4 / .4-.8 / .2-.4 / .1-.2 / .2-.4 / .6-1.0 | Practice; novice "unstable" (guide) |
| fixed_risk_share | .7 / .9 / .5 / .2 / .5 / .3 / .5 / .2 | Practice: risk-based sizing is a discipline habit |
| stop_use | .95-1 / .95-1 / .7-.95 / 0-.5 / .6-.9 / 0-.2 / .5-1 / .2-.8 | Guide |
| stop_atr (x ATR H1) | 1-3 / .5-2 / .4-1.5 / .2-2 / .3-1.5 / .5-2 / .1-.5 / .2-3 | Practice: swing stops wide, scalps inside one H1 range |
| target_use | .8-1 / .9-1 / .7-1 / 0-.5 / .3-.8 / .9-1 / .5-1 / .2-.8 | Guide: "TP hits" (disc), "RR >= 1.5" (cons), "high RR targets" (aggr); practice otherwise |
| rr | 1.5-3 / 1-3 / 2-5 / .5-5 / .8-2 / .3-.8 / .5-1.5 / .5-3 | Guide: cons RR >= 1.5, aggr high RR; martingale small targets give the guide's 70-90% win rate |
| hold_minutes | 240-4320 / 30-720 / 15-720 / 2-2880 / 5-240 / 30-1440 / 1-10 / 3-4320 | Guide: scalper <= 10 min; practice for the others |
| trades_per_day | .3-2 / 1-6 / 3-15 / 2-30 / 1-8 / 5-40 / 20-80 / 1-20 | Guide; revenge "bursts" set to 1-8 with bursty days |
| size_after_loss | .95-1.05 / .8-1 / 1-1.3 / 1-2 / 1.5-3 / (martingale) / 1-1.2 / .5-2 | Guide; cons 1.0 widened by +/-5% for overlap |
| martingale_multiplier, max_steps | Martingale only: 1.5-2.0, 4-8 steps | Guide "1.5-2.0 per loss"; steps: practice (margin ends a run) |
| grid_rate, grid_adds | Mart .2-.8, 2-5; Gamb and Nov 0-.1, 1-3; Aggr and Reven 0-.05, 1-2 | Guide "Martingale / grid"; rare averaging elsewhere is practice |
| early_close_rate | .1-.4 / 0-.1 / .05-.2 / .1-.4 / .1-.3 / 0-.05 / .1-.3 / .2-.6 | Guide: cons "misses moves"; disposition effect (practice) |
| cut_loss_rate | .05-.3 / .2-.6 / 0-.2 / 0-.1 / 0-.1 / 0-.05 / 0-.2 / 0-.2 | Guide: disc "cuts losers fast" |
| stop_widen_rate | 0-.05 / 0-.02 / .05-.15 / .1-.3 / .1-.3 / 0-.1 / 0-.1 / .1-.4 | Practice: moving a stop away is hope, rare for disciplined traders |
| pain_r (no-stop exit) | 1-2 / 1-1.5 / 1.5-3 / 2-6 / 1.5-4 / 3-10 / 1-2 / 1.5-5 | Guide: martingale "rare wipe-outs", gambler drawdowns |
| revenge_rate, gap (min) | 0-.05 / 0-.05 / 0-.2 / .1-.4 / .4-.9 (1-15) / 0-.1 / .1-.3 / .1-.4 | Guide: revenge "fast same-side re-entries after losses"; 15 min is the engine's revenge gap |
| tilt_risk_multiple | 1-1.2 / 1-1.1 / 1-1.5 / 1-2 / 2-4 / 1-1.2 / 1-1.3 / 1-2 | Guide: revenge "2-4x on tilt" |
| tilt_stop_drop | 0-.1 / 0-.05 / 0-.2 / 0-.3 / .3-.7 / 0-.1 / 0-.2 / 0-.4 | Guide: revenge stop use "drops on tilt" |
| session_concentration | common .2-.9; Disc .8-1; Gamb 0-.3 | Guide: disc "fixed sessions", gambler "random hours" |
| news_share | common 0-.05; Gamb .15-.5 | Guide: gambler "news entries" |
| day_dispersion (gamma shape) | common 1-4; Disc 3-8; Reven .3-1; Nov .3-1.5 | Guide: revenge "bursts", novice "inconsistent" |
| max_open | 1 / 1-2 / 1-3 / 1-5 / 1-3 / 1 (+grid) / 1-2 / 1-4 | Practice; gambler "all-in trades" |
| rule_break_rate | .01-.03 / .01-.03 / .02-.05 / .02-.08 / .02-.05 / .01-.03 / .02-.05 / .05-.15 | E3a brief C3 |
| size_error_rate | common 0-.003; Nov .005-.02 | Practice: a mistyped lot |
| skill | U[0, 0.10] for every archetype | Brief B3; guide 6.2 "e.g. 0.02-0.08", widened to include no skill |
| account size | log-uniform $200-$50,000 for every archetype | Brief C3 |

**Overlap by design.** No parameter separates the archetypes on its own:
- risk: aggressive meets disciplined at 2% and revenge at 2-3%, and novice spans 1-10%;
- stop use: overtrader .5-1 covers the revenge and aggressive ranges;
- trades per day: gambler 2-30 and novice 1-20 cover most of the others;
- every behaviour has a non-zero floor or ceiling in neighbouring archetypes;
- every archetype has rule breaks.

**The guide's "Edge" column, and why skill is not set per archetype.** Table 6.1 also gives an
edge column, from "small +" (disciplined) to "-" (novice). It is read as the result the guide
expects after costs and behaviour, not as a skill setting, for two reasons:
- Guide 6.2 simulates edge with one `skill` parameter.
- The E3a brief asks for the same skill distribution in every archetype, so that each one holds
  good and bad traders.

The differences in realised edge therefore come from costs (overtraders pay the spread many times),
holding, targets and sizing. This is a choice: the guide could be read as fixing skill per
archetype, and the report names it.

## Strata (brief C2)

**Assignment.** Within each archetype, or each blend pair, the trader index fixes three things:
- the target length: index mod 4, over {20, 50, 100, 300};
- the year of the history's first day: the years the split allows;
- the regime cell: (trend up / down / range) x (volatility high / low).

A start day is then drawn among the days whose window, over the trader's expected span, has that
regime. The realised regime of the realised window is recorded, and every count uses it.

**Regime thresholds.** They come from training prices only and are fixed for every split:
- the trend statistic's terciles;
- the volatility median.

Both are taken over all training windows of 30, 90, 180 and 365 days. The values are in the
dataset manifest.

**Years by split.** The history must end by split end minus 6 months, so:
- training uses 2016-2022, with 2022 only to June;
- validation uses 2023 only;
- test uses 2024-07 to 2024-12 only.

Slow archetypes rarely reach 300 trades in the short splits. Empty and thin cells are reported as
they are.

## The dataset (step E3a results)

**Identity.**
- Dataset `e3a-22100375c9d9`, built with generator_v1.1 under pre-registration E3a-dataset-v1.
- The manifest (hashes, seeds, counts, regime thresholds) is in
  `docs/trader/datasets/e3a-22100375c9d9/manifest.json`. The Parquet files are only in the
  private folder.
- Figures: `docs/trader/figures/E3a/`, made by notebook `01_generator_check.ipynb`.

**Counts.** As pre-registered.

| Split | Traders | Pure | Blended | History trades |
|---|---|---|---|---|
| Training | 8,624 | 5,600 (700 per archetype) | 3,024 (108 per pair) | 761,460 |
| Validation | 1,844 | 1,200 (150 per archetype) | 644 (23 per pair) | 157,400 |
| Test | 1,844 | 1,200 (150 per archetype) | 644 (23 per pair) | 149,995 |

**Time.**
- **Pilot,** one process: the first 100 training traders, all conservative. They took 1.19 s a
  trader on average (median 0.66 s), which projected 4.1 CPU hours for the whole set.
- **Full run,** 12 processes: 64 minutes of wall time in all (training 55 minutes, validation 4.6,
  test 4.2). That is about 3.7 s a trader per process, longer than the pilot because the pilot's
  conservative traders are cheaper than average and the 12 processes compete for the machine.
- **Where the time goes:** the engine's own price facts, the same code as real reports, and the
  second simulation for the spread sensitivity.

**Regime thresholds.** From 8,057 training windows:
- trend statistic terciles: -0.194 and 0.677;
- volatility median: 0.115 (annualised).

**Strata.**
- **Planned regime vs realised:** the realised regime of the realised window matched the planned
  one for 37% of pure traders in training (42% in validation, 37% in test). The realised span
  differs from the expected one.
- **Cells (archetype x target x year x regime):**

  | Split | Cells | Empty | Thin (1-2 traders) |
  |---|---|---|---|
  | Training | 1,344 | 222 | 332 |
  | Validation | 192 | 16 | 35 |
  | Test | 192 | 34 | 31 |

- **No regime:** 781 / 154 / 161 pure traders have a history shorter than 4 trading days, too short
  for a regime. They are mostly overtraders and other fast traders with a target of 20 or 50.
- **Short splits:** the 300-trade target was reached by 48% of training, 41% of validation and 29%
  of test pure traders; slow archetypes rarely reach it in the short splits.

**Shortcut check (C4).**
- **Result:** macro F1 0.182 on validation, against the pre-registered threshold of 0.20 (chance
  0.125). Passed.
- **Which variable:** almost all of it comes from the regime variable, at 0.181 alone, through its
  "no regime" value: a history under 4 days marks a fast trader. Each of the others alone is below
  chance (start year 0.03, account size 0.05, target length 0.03).
- **Actual length:** the secondary check with the actual length instead of the target gives 0.224.
  It is reported, not the criterion, because the length reflects trading frequency, which is part
  of an archetype's definition.

**P(good) of pure traders** (per-bar spread; reference spread $0.26 in brackets).

| Archetype | Training | Validation | Test |
|---|---|---|---|
| Conservative | 0.401 (0.413) | 0.533 (0.433) | 0.480 (0.487) |
| Disciplined | 0.193 (0.171) | 0.267 (0.253) | 0.453 (0.400) |
| Aggressive | 0.011 (0.011) | 0.027 (0.013) | 0.053 (0.027) |
| Gambler | 0.001 (0.001) | 0.000 (0.007) | 0.000 (0.007) |
| Revenge | 0.010 (0.010) | 0.020 (0.013) | 0.100 (0.060) |
| Martingale | 0.159 (0.206) | 0.267 (0.200) | 0.307 (0.260) |
| Overtrader | 0.000 (0.000) | 0.000 (0.000) | 0.020 (0.000) |
| Novice | 0.021 (0.026) | 0.047 (0.033) | 0.067 (0.053) |
| All traders | 0.077 (0.082) | 0.111 (0.088) | 0.154 (0.136) |

- **Outside 5-95% in training:** aggressive, gambler, revenge, overtrader and novice are below 5%.
  This is reported, not changed (brief C5). The label is thereby close to "is a low-activity,
  low-risk archetype".
- **Spread drop:** P(good) rises in the later splits. The per-bar spread fell in October 2023,
  inside the validation period, and the reference-spread run narrows the gap in validation and
  test.

**Coverage (C7).** Every committed FxPro demo fixture falls outside the synthetic 1st-99th
percentile range on the same four features:
- risk_pct_median: below the range;
- risk_cv: above;
- hour_entropy: below;
- mae_r: below.

The real trader's comparison is written only in the private folder; its feature names are given in
the step report, not here.

**Detector flags** (pure training traders, score_v2 provisional thresholds):
- grid flags 89% of martingale traders;
- revenge flags 66% of revenge traders;
- overtrading flags 82% of overtraders;
- no_stop and overtrading also flag 26-75% of most other archetypes.

The thresholds are calibrated in E3 on training data only.

## The dataset (step E3a2 results)

**Identity.**
- Dataset `e3a2-ff9044b95252`, built with generator_v1.2 (`863d81bf…`) under pre-registration
  E3a2-dataset-v1 (`e32823fd…`) and score_v2. Manifest:
  `docs/trader/datasets/e3a2-ff9044b95252/manifest.json`; the Parquet tables (candidates, traders,
  features, trades per split) live only in the private folder.
- Notebook `tools/trader_synth/notebooks/01b_generator_v1_2_check.ipynb`; figures in
  `docs/trader/figures/E3a2/` (checklist in reporting.md).
- The E3a dataset (`e3a-22100375c9d9`, generator v1.1) is kept unchanged.

**Counts and time.**

| Split | Candidates | Kept | Pure | Blended | History trades | Candidate stage | Evaluate stage |
| --- | --- | --- | --- | --- | --- | --- | --- |
| train | 13,804 | 8,624 | 5,600 | 3,024 | 853,103 | 2,706 s | 5,267 s |
| validation | 2,956 | 1,844 | 1,200 | 644 | 170,996 | 173 s | 458 s |
| test | 2,956 | 1,844 | 1,200 | 644 | 153,886 | 150 s | 357 s |

12 processes; 9,110 s in all (2 h 32 min), after the lookup fix in registry.md (the first run
was stopped after its training candidate stage; its candidate table is byte-identical to this
run's). Counts are as pre-registered: 700 / 150 / 150 pure per archetype, 108 / 23 / 23 per pair.

**Regime balance (B6, B7).** Every trader has a regime (trailing 20 trading days at the last
history trade; training thresholds t_low -0.332, t_high 0.562, v_mid 0.118). Share of pure
traders per regime, after selection (before in brackets):

| Regime | train | validation | test |
| --- | --- | --- | --- |
| up/high | 0.164 (0.138) | 0.169 (0.155) | 0.217 (0.208) |
| up/low | 0.166 (0.191) | 0.142 (0.095) | 0.220 (0.188) |
| down/high | 0.168 (0.191) | 0.138 (0.106) | 0.276 (0.230) |
| down/low | 0.167 (0.147) | 0.176 (0.191) | 0.000 (0.000) |
| range/high | 0.168 (0.166) | 0.202 (0.281) | 0.288 (0.374) |
| range/low | 0.168 (0.166) | 0.172 (0.173) | 0.000 (0.000) |

Training is balanced (24-30 pure traders in every archetype x target x regime cell, no empty
cell; 99-101 per start year). Validation and test can only be as balanced as their prices allow:
2024 has no down/low or range/low window under the training thresholds, so those cells are empty
in test before selection too (8-12 empty of 24 cells per archetype); validation has 0-5 empty.

**Shortcut check (C1).** Multinomial LR on start year, account size, target length, regime,
sizing mode and session preference (primary session and narrow window), trained on training pure
traders, scored on validation: macro F1 **0.147** (chance 0.125, threshold 0.20): **pass**. One
variable at a time: start year 0.028, account size 0.058, target length 0.053, regime 0.081,
sizing mode 0.092, session preference 0.081. Secondary (adds actual length and duration, reported
only): 0.466, almost all from the duration in days (0.241 alone): how fast a trader reaches its
target trade count is part of the archetype itself (trade frequency), not a sampling artefact.

**Skill and edge (B1, training, pure).** Median history expectancy (engine R) against the guide's
Edge range, and the share of traders with expectancy > 0:

| Archetype | Skill centre | Median R | Edge range | Positive share |
| --- | --- | --- | --- | --- |
| conservative | 0.3 | +0.081 | 0 to 0.10 | 67.4% |
| disciplined | 0.6 | +0.140 | 0.05 to 0.25 | 77.7% |
| aggressive | 0.6 | +0.160 | 0 to 0.20 | 81.1% |
| gambler | 0.2 | -0.075 | -0.15 to 0 | 28.1% |
| revenge | 0.6 | +0.051 | 0 to 0.10 | 61.6% |
| martingale | 0.1 | -0.056 | -0.05 to 0.05 | 42.9% |
| overtrader | 0.5 | -0.067 | -0.10 to -0.02 | 17.4% |
| novice | -0.3 | -0.242 | -0.30 to -0.05 | **6.6% (below the 10% flag)** |

Every median falls in its Edge range except martingale (-0.056, just below -0.05). Novice is
flagged as pre-registered: the guide's novice has a negative edge, so few positive traders are
expected; nothing was changed.

**Sizing (B2, training).** Pure-trader mode shares match the config (about 55 / 30 / 15% fixed
lot / percent / erratic; novice 31 / 15 / 54%). risk_cv median: fixed lot 0.48, percent 0.43,
erratic 1.04 (p99 2.29 / 2.09 / 2.34).

**Direction (B5, training, pure).** Mean long share of trades 0.505 (0.494-0.513 per archetype);
long trades carry 49.3% of the absolute P&L. P(good): mostly long (> 60% long) 0.287, balanced
0.378, mostly short (< 40%) 0.245.

**Costs (training, pure).** As a share of the summed absolute gross P&L: spread 22.1%, commission
5.3%, swap 2.3% (all archetypes); overtrader 133.5% / 32.3% / 0.0% (it never holds overnight), novice
50.8% / 12.8% / 4.5%, martingale swap 10.9%.

**P(good) (C2).** Pure traders per archetype and split, with the reference-spread ($0.26 constant)
and zero-swap sensitivities (the label keeps the per-bar spread and the swap):

| Group | train | validation | test | train, ref. spread | train, zero swap |
| --- | --- | --- | --- | --- | --- |
| conservative | 0.694 | 0.780 | 0.720 | 0.700 | 0.733 |
| disciplined | 0.776 | 0.880 | 0.907 | 0.783 | 0.811 |
| aggressive | 0.594 | 0.647 | 0.753 | 0.627 | 0.601 |
| gambler | 0.083 | 0.080 | 0.160 | 0.076 | 0.091 |
| revenge | 0.414 | 0.560 | 0.747 | 0.454 | 0.404 |
| martingale | 0.163 | 0.160 | 0.193 | 0.163 | 0.167 |
| overtrader | 0.097 | 0.200 | 0.800 | 0.116 | 0.097 |
| novice | 0.001 | 0.000 | 0.000 | 0.001 | 0.001 |
| all pure | 0.353 | 0.413 | 0.535 | 0.365 | 0.363 |
| all blended | 0.214 | 0.297 | 0.449 | 0.237 | 0.226 |

By training start year (all traders): 2016 0.243, 2017 0.236, 2018 0.238, 2019 0.295, 2020 0.368,
2021 0.379, 2022 0.373. Test P(good) is higher than training, most of all for overtraders
(0.80 against 0.10; 0.48 with the reference spread). This is recorded as seen; under the
pre-registration no generator change may be based on validation or test results.

**Coverage (C3).** Demo fixtures (committed) outside the synthetic 1st-99th percentile range: E3a
4 features each, E3a2 2-3 (`risk_cv`, `mae_r`, and `risk_pct_median` for two fixtures);
`hour_entropy` moved inside with the narrow-window option. The real trader is compared only in
the private folder (two features outside; values not reported).

**Detector flags (C4, informational, training, pure, score_v2 provisional thresholds).** Highest
rates: grid 89.7% for martingale, revenge 67.4% for revenge, overtrading 70.3% for overtraders;
no_stop is high across archetypes (10.4% conservative to 74.2% gambler). Thresholds are E3b's work.

## The dataset (step E3a3 results)

**Identity.**
- Dataset `e3a3-b39bbd64962b`, built with generator_v1.3 (`1d58b217…`) under pre-registration
  E3a3-dataset-v1 (`91976a40…`) and score_v2. Manifest:
  `docs/trader/datasets/e3a3-b39bbd64962b/manifest.json`; the Parquet tables live only in the
  private folder.
- Notebook `tools/trader_synth/notebooks/01c_generator_v1_3_check.ipynb`; figures in
  `docs/trader/figures/E3a3/` (checklist in reporting.md).
- The E3a2 dataset (`e3a2-ff9044b95252`, generator v1.2) is kept unchanged as a record.

**Counts and time.**

| Split | Candidates | Kept | Pure | Blended | History trades | Candidate stage | Evaluate stage |
| --- | --- | --- | --- | --- | --- | --- | --- |
| train | 13,804 | 8,624 | 5,600 | 3,024 | 869,068 | 2,459 s | 5,256 s |
| validation | 2,956 | 1,844 | 1,200 | 644 | 171,280 | 184 s | 429 s |
| test | 2,956 | 1,844 | 1,200 | 644 | 155,952 | 151 s | 354 s |

12 processes; 8,834 s in all (2 h 27 min; the 100-trader pilot projected 0.8 h because its
traders were all conservative). Counts are as pre-registered: 700 / 150 / 150 pure per archetype,
108 / 23 / 23 per pair.

**Skill at zero (the v1.3 change, training, pure).** Share of traders whose drawn skill is
exactly 0 (random direction): novice 100% (by definition), martingale 32.4% (expected 1/3),
gambler 15.3% (expected 1/6), every other archetype 0%.

**Regime balance (B6, B7).** Same thresholds as E3a2 (t_low -0.332, t_high 0.562, v_mid 0.118).
Share of pure traders per regime, after selection (before in brackets):

| Regime | train | validation | test |
| --- | --- | --- | --- |
| up/high | 0.165 (0.139) | 0.172 (0.154) | 0.219 (0.195) |
| up/low | 0.166 (0.187) | 0.126 (0.086) | 0.218 (0.192) |
| down/high | 0.168 (0.198) | 0.135 (0.102) | 0.275 (0.247) |
| down/low | 0.166 (0.144) | 0.183 (0.192) | 0.000 (0.000) |
| range/high | 0.168 (0.170) | 0.202 (0.280) | 0.288 (0.366) |
| range/low | 0.168 (0.163) | 0.182 (0.188) | 0.000 (0.000) |

Training: 20-30 pure traders in every archetype x target x regime cell, no empty cell; 99-101
per start year. Test has no down/low or range/low window in 2024 (8-11 empty of 24 cells per
archetype); validation 0-7.

**Shortcut check (C1).** Macro F1 **0.162** (chance 0.125, threshold 0.20): **pass**. One
variable at a time: start year 0.028, account size 0.056, target length 0.054, regime 0.059,
sizing mode 0.099, session preference 0.089. Secondary (reported only): 0.464, duration in days
0.221 alone.

**Skill and edge (B1, training, pure).** Median history expectancy (engine R), Edge range and
share with expectancy > 0 (E3a2 in brackets):

| Archetype | Skill centre | Median R | Edge range | Positive share |
| --- | --- | --- | --- | --- |
| conservative | 0.3 | +0.089 (+0.081) | 0 to 0.10 | 69.0% (67.4%) |
| disciplined | 0.6 | +0.167 (+0.140) | 0.05 to 0.25 | 76.9% (77.7%) |
| aggressive | 0.6 | +0.172 (+0.160) | 0 to 0.20 | 82.9% (81.1%) |
| gambler | 0.2 | -0.085 (-0.075) | -0.15 to 0 | 25.1% (28.1%) |
| revenge | 0.6 | +0.046 (+0.051) | 0 to 0.10 | 61.0% (61.6%) |
| martingale | 0.1 | -0.051 (-0.056) | -0.05 to 0.05 | 44.9% (42.9%) |
| overtrader | 0.5 | -0.074 (-0.067) | -0.10 to -0.02 | 16.1% (17.4%) |
| novice | 0.0 | -0.134 (-0.242) | -0.30 to -0.05 | 13.3% (6.6%) |

No archetype is below the 10% positive-share flag (novice was flagged in E3a2). Every median is in
its Edge range except martingale (-0.051, just below -0.05, as in E3a2). The non-novice archetypes
move by small amounts only: their centres are unchanged and the draws differ by the clip and the
new seeds. Novice still has a clearly negative edge with zero skill: costs and its exits are
enough. Nothing was changed.

**skill_vs_random (training, pure).** Share of traders below the random baseline's 5th
percentile (skill_vs_random < 0.05), and the median (E3a2 in brackets):

| Archetype | Below 5th percentile | Median |
| --- | --- | --- |
| conservative | 2.6% (2.9%) | 0.822 (0.802) |
| disciplined | 3.4% (1.6%) | 0.922 (0.910) |
| aggressive | 1.7% (1.6%) | 0.968 (0.954) |
| gambler | 24.0% (23.5%) | 0.250 (0.299) |
| revenge | 10.9% (9.6%) | 0.749 (0.783) |
| martingale | 11.9% (10.6%) | 0.536 (0.521) |
| overtrader | 51.4% (50.7%) | 0.039 (0.042) |
| novice | 33.3% (57.4%) | 0.150 (0.029) |

The novice drop (57% to 33%) is the intended effect: v1.2's negative skill picked the wrong side
on purpose. A third of zero-skill novices still fall below the 5th percentile, and half of the
overtraders do: the flipped copies keep the trader's exits and sizes, so exit behaviour and costs
on many short trades push the measure down without any wrong-side direction. The committed demo
fixtures sit at 0.004-0.008. The real trader is overlaid only in a private figure.

**Sizing (B2, training).** Mode shares as configured (about 54 / 30 / 16% fixed lot / percent /
erratic; novice 34 / 13 / 53%). risk_cv median: fixed lot 0.48, percent 0.44, erratic 1.03.

**Direction (B5, training, pure).** Mean long share 0.505 (0.495-0.514 per archetype). Long
trades carry 60.5% of the absolute P&L, driven by gambler (76.4%, a few large long winners);
48.5-54.4% elsewhere. P(good): mostly long 0.299, balanced 0.370, mostly short 0.293.

**Costs (training, pure).** Share of summed absolute gross P&L: spread 21.2%, commission 5.4%,
swap 4.2%; overtrader 130.7% / 33.4% / 0.0%, novice 78.3% / 19.3% / 7.9%, martingale swap 10.5%.

**P(good) (C2).** Pure traders per archetype and split, with the reference-spread and zero-swap
sensitivities (all splits):

| Group | train | validation | test | ref. spread (train / val / test) | zero swap (train / val / test) |
| --- | --- | --- | --- | --- | --- |
| conservative | 0.713 | 0.753 | 0.787 | 0.729 / 0.693 / 0.773 | 0.730 / 0.780 / 0.787 |
| disciplined | 0.760 | 0.873 | 0.927 | 0.793 / 0.867 / 0.927 | 0.787 / 0.887 / 0.927 |
| aggressive | 0.619 | 0.727 | 0.773 | 0.647 / 0.693 / 0.767 | 0.630 / 0.740 / 0.800 |
| gambler | 0.076 | 0.107 | 0.187 | 0.069 / 0.100 / 0.120 | 0.081 / 0.127 / 0.160 |
| revenge | 0.397 | 0.547 | 0.700 | 0.430 / 0.500 / 0.700 | 0.397 / 0.560 / 0.680 |
| martingale | 0.163 | 0.207 | 0.267 | 0.181 / 0.140 / 0.233 | 0.199 / 0.220 / 0.220 |
| overtrader | 0.099 | 0.287 | 0.853 | 0.114 / 0.200 / 0.533 | 0.099 / 0.287 / 0.853 |
| novice | 0.006 | 0.040 | 0.033 | 0.010 / 0.027 / 0.020 | 0.006 / 0.027 / 0.040 |
| all pure | 0.354 | 0.442 | 0.566 | 0.372 / 0.402 / 0.509 | 0.366 / 0.453 / 0.558 |
| all blended | 0.227 | 0.298 | 0.497 | 0.237 / 0.273 / 0.435 | 0.240 / 0.323 / 0.495 |

By training start year (all traders): 2016 0.247, 2017 0.211, 2018 0.262, 2019 0.303, 2020 0.376,
2021 0.369, 2022 0.398. Test is again higher than training, most of all for overtraders (0.853;
0.533 with the reference spread). Recorded as seen; no change is based on it.

**Coverage (C3).** Demo fixtures outside the synthetic 1st-99th percentile range: 3 features each
(E3a2: 3 / 2 / 3). closeby: `risk_pct_median`, `risk_cv`, `mae_r`; fxpro: `risk_cv`, `mae_r`,
`profit_factor` (new against E3a2); long: `risk_pct_median`, `risk_cv`, `mae_r`. The real trader
is compared only in the private folder (one feature outside; values not reported).

**Detector flags (C4, informational, training, pure).** Highest rates: grid 89.4% for martingale,
revenge 66.6% for revenge, overtrading 70.7% for overtraders; no_stop 13.7% (conservative) to
75.4% (novice). Thresholds are E3b's work.

## Detector ground truth (step E3b)

Pre-registered in `tools/trader_synth/config/preregistration_E3b.toml` (E3b-detectors-v1) before
any detector was computed on the E3a3 dataset. A behaviour is present when the trader's own drawn
generator parameters meet the rule, not because of its archetype's name. A blended trader has it
when the archetype that carries it (its drawn parameters meet the rule) has blend weight >= 0.5.
The detectors never read these parameters; they are used only to build the truth.

| Detector | Present when (generator parameters) | Archetypes whose ranges can carry it (share of the range) |
| --- | --- | --- |
| revenge | `revenge_rate >= 0.3` | revenge (all, 0.4-0.9), gambler and novice (1/3 of 0.1-0.4) |
| martingale | `martingale_multiplier >= 1.5` and `max_steps >= 1` | martingale (all, 1.5-2.0 per loss, 4-8 steps) |
| grid | `grid_rate >= 0.05`, `grid_adds >= 1` and `stop_use < 0.5` | martingale (all), gambler (1/2: grid_rate 0-0.1), novice (about 1/4: grid_rate and stop_use) |
| overtrading | `trades_per_day >= 20` | overtrader (all, 20-80), martingale (1/3 of 5-40, log-uniform), gambler (0.15 of 2-30) |
| tilt | `tilt_risk_multiple >= 1.5` | revenge (all, 2-4), gambler and novice (1/2 of 1-2) |
| no_stop | `stop_use < 0.5` | gambler (all, 0-0.5), martingale (all, 0-0.2), novice (1/2 of 0.2-0.8) |
| stop_moved_away | `stop_widen_rate >= 0.1` | gambler, revenge and novice (all), aggressive (1/2 of 0.05-0.15) |

Notes on how the generator produces each behaviour (generator.py):
- revenge: after a loss, with probability `revenge_rate`, a same-side re-entry after a gap drawn
  in [1, `revenge_gap_minutes`].
- martingale: the volume is multiplied by `martingale_multiplier` per consecutive loss, reset after
  `max_steps`; the 0.01 lot step can flatten a chain at small volumes.
- grid: with probability `grid_rate` a position gets up to `grid_adds` legs of the same size at
  `grid_spacing_atr` x ATR steps against the first entry, closed together.
- overtrading: the generator draws a mean entry rate (`trades_per_day`); the v2 / v3 detector looks
  for bursts against the trader's own usual rate, which is a different measure (stated, kept).
- tilt: two or more recent losses (half-life `tilt_half_life_minutes`) multiply the risk by
  `tilt_risk_multiple` and lower stop use by `tilt_stop_drop`; the detector looks for a burst of
  entries after a 2% daily loss, also a different measure (stated, kept).
- no_stop: each trade carries a stop with probability `stop_use` (lower while tilted; a rule break
  flips it).
- stop_moved_away: a stopped trade has its stop moved `widen_factor` x further away at the first
  touch with probability `stop_widen_rate`.

## Detector calibration (step E3b results)

**Identity.**
- Pre-registration E3b-detectors-v1 (`5994127292d947a6…`).
- Dataset e3a3-b39bbd64962b (generator v1.3).
- Result: `app/trader/config/score_v3.toml`, SHA-256
  `20631ebaa7863ce809762a30a2e73952b0d8efdfc37e52adf9a676e7f985565e`, engine `trader-eval/0.4`.
- Code: `tools/trader_synth/calibrate_detectors.py` (`grid`, `select`, `v3`).
- Notebook: `tools/trader_synth/notebooks/02_detector_calibration.ipynb`.
- Figures: `docs/trader/figures/E3b/` (checklist in reporting.md).
- The per-trader outputs stay in the private folder (`synthetic/<dataset>/e3b/`).

**Rebuild check.** Each history was rebuilt from the stored trades table and the full score_v2
evaluation was run again. It gives 0 differences from the stored features and flags on all 8,624
training traders, so the detectors ran on exactly the histories the dataset build evaluated. A
second `run_detectors` call on each derived history under score_v3 agrees on every detector flag
for all training and validation traders.

**Ground truth prevalence (training, all 8,624 traders).** revenge 20.9%, martingale 12.3%,
grid 21.8%, overtrading 18.1%, tilt 25.0%, no_stop 31.1%, stop_moved_away 44.0%.

**Chosen values and results.** Every detector reached FPR <= 5% on training. Validation was
evaluated once, after score_v3 was written and hashed. Precision / recall / F1 / FPR:

| Detector | Chosen values | Training | Validation |
| --- | --- | --- | --- |
| revenge | gap 5 min, risk 2 ×, scale 0.4, ≥ 5 episodes | 0.591 / 0.268 / 0.369 / 0.049 | 0.632 / 0.289 / 0.396 / 0.043 |
| martingale | m 2.0, s 3, E 1, r 0.25 | 0.474 / 0.305 / 0.372 / 0.047 | 0.454 / 0.274 / 0.341 / 0.048 |
| grid | ≥ 2 unprotected, risk 3 ×, ≥ 3 groups | 0.750 / 0.456 / 0.567 / 0.042 | 0.762 / 0.455 / 0.570 / 0.039 |
| overtrading | 2 h window, 8 × the usual rate | 0.451 / 0.182 / 0.259 / 0.049 | 0.346 / 0.162 / 0.220 / **0.069** |
| tilt | 1% daily loss, 4 h after | 0.190 / 0.027 / 0.047 / 0.038 | 0.267 / 0.045 / 0.076 / 0.039 |
| no_stop | q = 0.7 | 0.901 / 0.566 / 0.695 / 0.028 | 0.920 / 0.577 / 0.709 / 0.023 |
| stop_moved_away | share ≥ 0.1 (0.5 × 0.2) | 0.835 / 0.170 / 0.283 / 0.027 | 0.795 / 0.173 / 0.284 / 0.035 |

Where training and validation differ:
- **Overtrading:** validation FPR is 6.9%, above the 5% limit set on training, and F1 falls from
  0.26 to 0.22.
- **Tilt:** F1 is 0.05 / 0.08, so the detector finds almost none of the generator's tilt. The
  generator's tilt is a larger risk after losses; the detector looks for a burst of entries after
  a daily loss. The two measure different things.
- **Overtrading's low recall** has the same cause: the generator's overtrader has a high mean
  rate, and the detector looks for bursts against the trader's own usual rate.
- **The other five** are close on both splits.

Several chosen values sit at the strict end of their grid (revenge gap, risk multiple and scale;
martingale m; grid risk multiple; no-stop q 0.7), and tilt sits at the lenient end. A wider grid
was not pre-registered, so nothing was added.

Martingale recall is 0.31, although every martingale-archetype trader multiplies by 1.5-2.0 after
each loss:
- the 0.01 lot step flattens chains at small volumes;
- percent sizing shrinks the base lot as the balance falls;
- grid legs close together and reset the streak order;
- m = 2.0 needs the multiplier near its upper end.

**Validation status (step E3c, documentation only; no value changed).** Full table and caveats:
[model_card_detectors.md](model_card_detectors.md), "Detector validation status".
- **Validated:** grid, no_stop.
- **Validated with caveat:** revenge, martingale and stop moved away (low recall); overtrading
  ("validation false-positive rate above target", 0.069 against 0.05). It was not re-tuned:
  re-tuning on validation would be selection on validation, and no cap depends on it. A constantly
  high frequency is described by `trades_per_day_mean` / `trades_per_day_max`.
- **Experimental:** tilt, "not validated against the generator". The detector follows the guide (a
  burst of trades after a daily loss); the generator models tilt as a larger risk after losses, so
  there is no matching ground truth (training F1 0.05). It is reported as experimental information,
  with no cap and no weight change. A risk increase after losses is measured by `size_after_loss`
  and `tilt_score`.
- **Martingale:** recall 0.31, for the reasons above (0.01-lot step, percent sizing, m = 2.0). The
  grid detector catches 78.0% of pure martingale traders.

### Candidate index tables (step E3c)

The x axis of `figures/E3b/detector_grid` uses the candidate index for the three detectors with many
candidates. Each row below is one run of the fastest-varying parameter (the last one listed), so
every index appears once; `detector_grid.csv` has one row per index with its values (`label`) and
the axis label (`short_label`). The chosen candidate is in bold. Presentation only: these are the
pre-registered grids of preregistration_E3b.toml.

**revenge** (chosen: index 106, `g5 x2.0 s0.4 e5`; g = gap (min), x = risk multiple, s = strength scale, e = minimum episodes)

| indexes | revenge_gap_minutes | revenge_risk_multiple | revenge_strength_scale | flag_min_episodes |
| --- | --- | --- | --- | --- |
| 0-2 | 30 | 1.3 | 0.1 | 2 / 5 / 10 |
| 3-5 | 30 | 1.3 | 0.2 | 2 / 5 / 10 |
| 6-8 | 30 | 1.3 | 0.3 | 2 / 5 / 10 |
| 9-11 | 30 | 1.3 | 0.4 | 2 / 5 / 10 |
| 12-14 | 30 | 1.5 | 0.1 | 2 / 5 / 10 |
| 15-17 | 30 | 1.5 | 0.2 | 2 / 5 / 10 |
| 18-20 | 30 | 1.5 | 0.3 | 2 / 5 / 10 |
| 21-23 | 30 | 1.5 | 0.4 | 2 / 5 / 10 |
| 24-26 | 30 | 2.0 | 0.1 | 2 / 5 / 10 |
| 27-29 | 30 | 2.0 | 0.2 | 2 / 5 / 10 |
| 30-32 | 30 | 2.0 | 0.3 | 2 / 5 / 10 |
| 33-35 | 30 | 2.0 | 0.4 | 2 / 5 / 10 |
| 36-38 | 15 | 1.3 | 0.1 | 2 / 5 / 10 |
| 39-41 | 15 | 1.3 | 0.2 | 2 / 5 / 10 |
| 42-44 | 15 | 1.3 | 0.3 | 2 / 5 / 10 |
| 45-47 | 15 | 1.3 | 0.4 | 2 / 5 / 10 |
| 48-50 | 15 | 1.5 | 0.1 | 2 / 5 / 10 |
| 51-53 | 15 | 1.5 | 0.2 | 2 / 5 / 10 |
| 54-56 | 15 | 1.5 | 0.3 | 2 / 5 / 10 |
| 57-59 | 15 | 1.5 | 0.4 | 2 / 5 / 10 |
| 60-62 | 15 | 2.0 | 0.1 | 2 / 5 / 10 |
| 63-65 | 15 | 2.0 | 0.2 | 2 / 5 / 10 |
| 66-68 | 15 | 2.0 | 0.3 | 2 / 5 / 10 |
| 69-71 | 15 | 2.0 | 0.4 | 2 / 5 / 10 |
| 72-74 | 5 | 1.3 | 0.1 | 2 / 5 / 10 |
| 75-77 | 5 | 1.3 | 0.2 | 2 / 5 / 10 |
| 78-80 | 5 | 1.3 | 0.3 | 2 / 5 / 10 |
| 81-83 | 5 | 1.3 | 0.4 | 2 / 5 / 10 |
| 84-86 | 5 | 1.5 | 0.1 | 2 / 5 / 10 |
| 87-89 | 5 | 1.5 | 0.2 | 2 / 5 / 10 |
| 90-92 | 5 | 1.5 | 0.3 | 2 / 5 / 10 |
| 93-95 | 5 | 1.5 | 0.4 | 2 / 5 / 10 |
| 96-98 | 5 | 2.0 | 0.1 | 2 / 5 / 10 |
| 99-101 | 5 | 2.0 | 0.2 | 2 / 5 / 10 |
| 102-104 | 5 | 2.0 | 0.3 | 2 / 5 / 10 |
| **105-107** | 5 | 2.0 | 0.4 | 2 / **5** / 10 |

**martingale** (chosen: index 64, `m2.0 s3 E1 r0.25`; m = volume multiple, s = minimum steps, E = minimum episodes, r = minimum escalation rate)

| indexes | martingale_volume_multiple | martingale_min_steps | martingale_min_episodes | martingale_min_escalation |
| --- | --- | --- | --- | --- |
| 0-2 | 1.3 | 2 | 1 | 0.1 / 0.25 / 0.5 |
| 3-5 | 1.3 | 2 | 2 | 0.1 / 0.25 / 0.5 |
| 6-8 | 1.3 | 2 | 3 | 0.1 / 0.25 / 0.5 |
| 9-11 | 1.3 | 3 | 1 | 0.1 / 0.25 / 0.5 |
| 12-14 | 1.3 | 3 | 2 | 0.1 / 0.25 / 0.5 |
| 15-17 | 1.3 | 3 | 3 | 0.1 / 0.25 / 0.5 |
| 18-20 | 1.5 | 2 | 1 | 0.1 / 0.25 / 0.5 |
| 21-23 | 1.5 | 2 | 2 | 0.1 / 0.25 / 0.5 |
| 24-26 | 1.5 | 2 | 3 | 0.1 / 0.25 / 0.5 |
| 27-29 | 1.5 | 3 | 1 | 0.1 / 0.25 / 0.5 |
| 30-32 | 1.5 | 3 | 2 | 0.1 / 0.25 / 0.5 |
| 33-35 | 1.5 | 3 | 3 | 0.1 / 0.25 / 0.5 |
| 36-38 | 1.8 | 2 | 1 | 0.1 / 0.25 / 0.5 |
| 39-41 | 1.8 | 2 | 2 | 0.1 / 0.25 / 0.5 |
| 42-44 | 1.8 | 2 | 3 | 0.1 / 0.25 / 0.5 |
| 45-47 | 1.8 | 3 | 1 | 0.1 / 0.25 / 0.5 |
| 48-50 | 1.8 | 3 | 2 | 0.1 / 0.25 / 0.5 |
| 51-53 | 1.8 | 3 | 3 | 0.1 / 0.25 / 0.5 |
| 54-56 | 2.0 | 2 | 1 | 0.1 / 0.25 / 0.5 |
| 57-59 | 2.0 | 2 | 2 | 0.1 / 0.25 / 0.5 |
| 60-62 | 2.0 | 2 | 3 | 0.1 / 0.25 / 0.5 |
| **63-65** | 2.0 | 3 | 1 | 0.1 / **0.25** / 0.5 |
| 66-68 | 2.0 | 3 | 2 | 0.1 / 0.25 / 0.5 |
| 69-71 | 2.0 | 3 | 3 | 0.1 / 0.25 / 0.5 |

**grid** (chosen: index 22, `u2 x3.0 G3`; u = minimum unprotected positions, x = risk multiple, G = minimum groups)

| indexes | grid_min_unprotected | grid_risk_multiple | grid_min_groups |
| --- | --- | --- | --- |
| 0-3 | 1 | 1.5 | 1 / 2 / 3 / 5 |
| 4-7 | 1 | 2.0 | 1 / 2 / 3 / 5 |
| 8-11 | 1 | 3.0 | 1 / 2 / 3 / 5 |
| 12-15 | 2 | 1.5 | 1 / 2 / 3 / 5 |
| 16-19 | 2 | 2.0 | 1 / 2 / 3 / 5 |
| **20-23** | 2 | 3.0 | 1 / 2 / **3** / 5 |
| 24-27 | 3 | 1.5 | 1 / 2 / 3 / 5 |
| 28-31 | 3 | 2.0 | 1 / 2 / 3 / 5 |
| 32-35 | 3 | 3.0 | 1 / 2 / 3 / 5 |

**Flag rate per archetype (pure training, %, v2 provisional → v3).**

| Archetype | revenge | martingale | grid | overtrading | tilt | no_stop | stop moved |
| --- | --- | --- | --- | --- | --- | --- | --- |
| conservative | 0.0 → 0.0 | 0.6 → 0.0 | 0.0 → 0.0 | 0.1 → 0.0 | 0.0 → 0.0 | 13.7 → 0.0 | 1.1 → 1.1 |
| disciplined | 5.3 → 0.0 | 1.9 → 0.3 | 0.0 → 0.0 | 28.6 → 0.0 | 1.1 → 0.0 | 29.4 → 0.0 | 0.1 → 0.1 |
| aggressive | 22.4 → 1.4 | 1.6 → 1.4 | 5.9 → 1.9 | 52.1 → 1.4 | 13.6 → 0.6 | 67.7 → 0.0 | 6.6 → 6.6 |
| gambler | 41.3 → 8.4 | 9.4 → 4.3 | 12.3 → 7.1 | 48.3 → 2.0 | 10.1 → 0.7 | 65.9 → 53.4 | 19.1 → 19.1 |
| revenge | 66.6 → 41.3 | 23.7 → 8.7 | 3.7 → 1.6 | 63.9 → 5.6 | 23.9 → 2.0 | 70.4 → 0.1 | 15.6 → 15.6 |
| martingale | 6.9 → 0.7 | 34.7 → 34.1 | 89.3 → 78.0 | 73.4 → 4.4 | 16.1 → 0.9 | 57.3 → 98.7 | 2.4 → 2.4 |
| overtrader | 27.4 → 13.9 | 8.6 → 0.4 | 0.0 → 0.0 | 70.7 → 18.7 | 32.6 → 10.1 | 28.6 → 0.6 | 0.1 → 0.1 |
| novice | 37.0 → 7.7 | 16.9 → 7.3 | 16.9 → 9.1 | 54.0 → 4.3 | 19.3 → 2.0 | 73.0 → 13.3 | 27.6 → 27.6 |

The v2 values are the stored dataset flags over all pure training traders: a detector that did
not run counts as not flagged, as pre-registered. They are lower than the E3a3 `detector_flags`
figure where many detectors did not run (gambler, novice), because that figure divides by the
traders on which each detector ran.

**Layer A v3 (pure training, report only; no anchor changed).**

| Archetype | p25 | median | p75 | v2 median | martingale cap 40 binding | no-stop cap 50 binding |
| --- | --- | --- | --- | --- | --- | --- |
| conservative | 76.2 | 82.7 | 87.3 | 83.3 | 0 | 0 |
| disciplined | 78.6 | 84.8 | 89.3 | 85.0 | 2 | 0 |
| aggressive | 61.2 | 69.2 | 75.5 | 69.1 | 10 | 1 |
| gambler | 41.5 | 46.3 | 50.0 | 46.3 | 28 | 206 |
| revenge | 45.0 | 56.4 | 66.6 | 53.4 | 53 | 15 |
| martingale | 40.0 | 50.0 | 50.0 | 50.0 | 202 | 366 |
| overtrader | 62.4 | 68.2 | 73.7 | 68.8 | 3 | 40 |
| novice | 41.6 | 46.6 | 50.0 | 46.4 | 44 | 107 |

Caps applied (binding or not): martingale 239 martingale traders, no-stop 698. The median order
is disciplined > conservative > aggressive > overtrader > revenge > martingale > novice > gambler.
Gambler is not above disciplined. To report:
- the overtrader (negative edge after costs) scores close to the aggressive trader (median 68
  against 69): its losses from costs appear only in the performance axis (weight 15%). Layer B,
  trained on outcomes, is the part designed to capture this. The anchors were fixed before any
  result and are not changed;
- the martingale median sits at the no-stop cap (50), not at the martingale cap (40), because the
  martingale detector flags only a third of martingale traders.

**Limitation.** The detectors are calibrated against our own generator's definitions of each
behaviour. Their real-world validity is checked later, on the demo persona accounts.

## The human layer h (step E4d)

Preregistration `tools/trader_synth/config/preregistration_E4d.toml` (E4d-robustness-v1); code
`tools/trader_synth/human.py`, hooked into `generator.simulate(..., human=...)`. **Off by default:**
`human=None` runs v1.3 unchanged (a private test re-simulates stored E3a3 validation traders and
compares every trade field; a public test shows the h-off call is the plain v1.3 call). With h on,
every base decision of v1.3 still comes from the trader's own stream; h draws only from its own
stream `SeedSequence([trader seed, trader index, H])`, H = the first 4 bytes of SHA-256(b"h"). Two
tests prove the separation: with every h probability at zero the history is identical to h off,
and with h on every trade opened before h's first intervention is identical to the clean twin's.

| Code | Behaviour | Light / medium / heavy |
| --- | --- | --- |
| H1 | drift to a second archetype (uniform among the other 7, its parameters drawn from the h stream) at a UTC day start, after the closed balance falls 10% below its running peak or after ceil(u x target) closes, u ~ U(0.30, 0.70); the second parameters apply to the rest of the history and to the future window | 0 / 25% / 50% of traders |
| H2 | after a losing streak of 3 (at most one burst per 24 h): 3-8 trades within 60 min, size x U(1.5, 3), stop omitted with probability 0.5, side a fair coin, ignoring max_open | 15% / 35% / 60% per streak |
| H3 | stop omitted at entry; stop moved away once (to U(1.5, 2.5) x the distance) when price comes within 30% of it; trade closed by hand after U(0.1, 0.5) of its hold | 1% / 3% / 6% each, per trade |
| H4 | skipped week; skipped day; planned entry moved to an open bar outside the trader's session or window | 2/5/10% a week; 3/8/15% a day; 0.5/1.5/3% an entry |
| H5 | lot rounded to a common value (0.01 ... 2); fat finger x5; always step-rounded, within the margin cap and max lot, never below the minimum | 1.5/4.5/9%; 0.1/0.3/0.6% per trade |
| H6 | careful types (conservative, disciplined) only: no target; a Friday trade held past the weekend (to Monday 02:00 UTC + its hold, clipped to the window) | 2/5/10%; 20/40/60% of Friday trades |

Each trade h touches records its codes in an `h` field (not part of the engine's input). A
trader drawn for drift that never switches within its history counts as non-drift. Results:
`docs/trader/robustness.md`.
