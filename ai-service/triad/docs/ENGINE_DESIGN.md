# Universal Event Engine — design (gold first)

Status: **E2 FAILED its pre-registered gates (2026-11-24) — engine NOT adopted.** See reports/engine_e2.md and RESEARCH_LOG. E0/E1 code (src/tsr/engine) kept for reuse. v1 was reviewed by three agents (improver / defender / judge);
the judge kept the architecture and changed rows, gates and costs. Every change is listed in §7.

## 1. Idea in one paragraph
Today v1.2 looks at ONE kind of event (level breaks) and lets a model pick the best 5%.
The engine generalises that: many event generators fire "candidates" all day; at every minute where at least one
fires, ONE model scores the direction(s) the events propose, using the market context plus which events fired and
how strongly; only the top few are traded with one fixed, proven trade template. Built on what machines do better
than people: breadth (every event, every minute), weighing many features at once, perfect discipline, measuring its
own edge. Events too weak alone (compression, sweeps, votes-vs-weight, impulse candles…) become inputs.
Expectation set honestly: v1.2's own edge fades below its top 5% (≈ 0.7/day), so 2–3/day is reachable only if the
engine finds NEW quality, not just more volume (INTRA-POOL, a small version of this idea, failed 2026 mainly by
letting in 5–12× its development rate at ≈ zero edge).

## 2. Building blocks

### 2.1 Event generators (all causal: known at the close of the trigger bar)
| family | events (natural side) | status of the idea alone |
|---|---|---|
| LEVEL | break / touch of PD, PW, ASIA, H4, $25 rounds (v1.2 events) | breaks + model = v1.2 ✅ |
| COMPRESS | first close beyond prior day/week range after NR7 / NR4 / ATR5÷ATR20 ≤ 0.75 | trial layer, weak pass |
| IMPULSE | M1/M5 candle body ≥ k × its ATR; 15-min / 60-min move ≥ k × H1 ATR | failed alone |
| SWEEP | swing / equal-high-low / session-level sweep and reclaim (tsr/smc.py, tsr/ict.py) | ≈ 0 alone |
| STRUCTURE | BOS / CHoCH by close (tsr/smc.py) | ≈ 0 alone |
| FLOW | votes-vs-weight divergence (tick-volume surge removed in E0: the broker's tick counting changed by year) | near miss |
| SESSION | London open, NY open, first move after a high-impact USD release | failed alone |
| CONTROL | RANDOM minutes (≈ same count as an average family) | placebo — must stay worthless |

Every family returns rows `(bar i, natural side, family, type, strength)`; strength is normalised (ATR units or
ratios). Each family gets a perturbation test (changing future bars never changes past rows).

### 2.2 Decision points (the rows the model sees)
- A decision point = one minute where ≥ 1 event fired.
- **One row per side PROPOSED by at least one family.** If families disagree in that minute (e.g. LEVEL up, SWEEP
  down) both sides get a row. "Fade every event" is not in the main model; it is one reported ablation (fades lost
  −0.03 to −0.09R in Phase 2; v1.2 picks reversed lose −0.17 to −0.20R).
- **v2.1 (after E1):** ONE ROW PER KEPT EVENT, carrying its own strength/level details plus the block of its (minute, side). A (minute, side) is traded if its best-scoring row passes; the book keeps one trade per entry bar and side. (Merging same-minute events into one row cut v1.2's OOS R per risk 0.18 → 0.12 — reports/engine_e1_ablation.md.)
- De-duplication: **LEVEL keeps v1.2's rule exactly** (first break per day, level, value, direction; no time
  cool-down — the 2nd/3rd breaks of a move are good trades, Phase 3d). Other families: 15-min cool-down keyed by
  (family, type, direction). Recent activity enters as a feature (`n_events_60m`).
- Eligible minutes: 30 → 1320 minutes after the 18:00 NY reopen (as v1.2).

### 2.3 Features (target ≈ 25 + 25)
1. **Market context (v1.2's 25 features)** — time, volatility regime, ATR ratios, trend H1/H4, momentum 15/60/240,
   position in the prior day, room to the next level, spread_rel, tick volume…
2. **Compact event block (≈ 25)** — per family: fired flag, strongest strength, agreement with the row's side
   (+1 / −1 / 0); plus `n_agree`, `n_oppose`, `n_events_60m`.
3. **Volatility forecast** — the daily range forecast (ridge, out-of-sample corr 0.435 on 2025–26) and a
   short-horizon one built from bar data only (recent ranges, tick volume). **No tick/spread inputs**: ticks exist
   only from 2025 (cannot be learned walk-forward) and reports/vol_spread.md shows no gain.
4. **Level map** — distance (ATR) to the **nearest 2 levels above and 2 below**.
Excluded on purpose: cross-asset drivers (DXY, silver, SPX made v1.2 worse — Phase 3h).

### 2.4 Label and trade template (fixed before any test)
- **Template A (intraday, = v1.2):** market entry next bar open, stop 1.5 × H1 ATR, no TP, close 5 min before the
  next USD high-impact release or 16:55 NY.
- **Label stays net R > 0.** Barrier labels (e.g. +1 ATR before −1) are rejected: alternatives were ≈ 0 / unstable
  (Phase 3f) and the edge comes from the trend-day tail that a barrier cuts off (Phase 3b).
- **Template B (scalp)** comes later (phase E3), as a separate model, same protocol.

### 2.5 Model, threshold, book rules
- LightGBM, v1.2 parameters (no tuning on VALID). Walk-forward by year (train < Y, score Y).
- **Seed noise (found in E1):** the same model with another LightGBM seed overlaps v1.2's trades only ≈ 80% and moves R per risk by ±0.03–0.05. So every E2 result is the mean over seeds 0–2, and the score used for selection is the AVERAGE of the 3 seeds' predictions (a small ensemble; same in live).
- **Threshold, set once on OOS 2019–22, then never changed:** the STRICTER of
  (a) the score percentile that gives ≈ 2.5 selected trades per trading day, and
  (b) the score where an isotonic fit of net R on score (OOS) reaches expected net R ≥ +0.05R.
  If (b) binds, the trade rate will be below the 2–3/day target — reported, not forced. Top fifth of the selected at 2×.
- **Safety:** max 4 engine signals per day; live alarm if the 20-day trade rate exceeds 2× the OOS rate.
- **Book rules:** ≤ 3 open engine positions. An engine signal OPPOSITE any open position (v1.2 or engine) is dropped.
  When v1.2 and the engine want the same minute and direction, v1.2's signal is sent and the engine's dropped.
  v1.2's own rules are unchanged.
- Calibrated confidence (isotonic on OOS) for the Telegram message.

## 3. Validation protocol (fixed now)
| stage | data | what must be true |
|---|---|---|
| E1a plumbing | 2016–2025 | v1.2 features, LEVEL only → trade overlap with v1.2 ≥ v1.2's own seed-to-seed overlap (≈ 80%) and R per risk inside v1.2's seed range (the original ≥ 95% gate was impossible: LightGBM row bagging) |
| E1b features | 2016–2025 | engine features, LEVEL only → R per risk within ±10% of v1.2 (seed means 0–2). PASSED with event rows: 0.94 / 0.90 |
| E2 discovery | OOS 2019–22 (walk-forward) | **combined book** (v1.2 + engine at 0.5R, book rules applied) beats v1.2 alone on return ÷ max DD; engine-only trades positive; engine-only **day-clustered t ≥ 2** |
| E2 read-along | VALID 2023–25 | combined book beats v1.2 alone on return ÷ max DD; engine-only trades positive |
| null 1 | both | RANDOM family in the top selection is not better than random |
| null 2 | both | a **context-only model** (no event block) scored at random minutes matched to the events' time of day — the engine must beat it |
| statistics | both | day-block bootstrap CI; deflated Sharpe using the cumulative trial count from RESEARCH_LOG |
| costs | both | run at Raw (≈ $0.10 spread) and Standard (≈ $0.30) costs; the PASS uses the cost of the account the signals will really be traded on (to be confirmed first) |
| delay | both | stress test: entry 1 and 2 bars late, both books, reported before E4 |
| reports (informational) | both | daily-PnL correlation with v1.2; OOS R-by-score-band table; per-family ablation (never used to prune); "fade everything" ablation |
| E4 one-shot | 2026-01-10 → latest | net positive, max DD within 1.5× VALID's; run ONCE; labelled **"weak confirmation (VALID/2026 partly known); the forward demo decides"** |
| forward | demo, via the Telegram service | kill rule like COMPRESS: suspend at −16R, review at 50 trades |

Every run is logged in RESEARCH_LOG with the trial count. No parameter changes after seeing VALID without restarting
the count and saying so.

## 4. Code layout (planned)
```
src/tsr/engine/
  events.py      registry: family name → function(bars, lv, arr) → events DataFrame
  points.py      events → decision points (merge, de-dup rules, proposed sides)
  features.py    context + compact event block + vol forecasts + level map
  label.py       templates → orders → tsr.backtest.simulate → net R
  train.py       walk-forward, threshold, calibration, nulls, bootstrap, ablation
scripts/engine_e1.py, engine_e2.py …      reports/engine_*.md
tests/test_engine_events.py               perturbation tests per family
```
The same `events/points/features` code runs in the live service, so live signals = backtest signals.

## 5. Phases
- **E0** registry + causality tests + event counts per family and year (no results looked at).
- **E1** decision points + Template A labels; E1a / E1b sanity vs v1.2.
- **E2** all families, walk-forward, nulls, costs, delay → decision.
- **E3** Template B (scalp head), same protocol.
- **E4** 2026 one-shot → if it passes, the engine joins the Telegram service on demo next to v1.2 (both labelled).

## 6. Decisions (user, 2026-11-24)
1. Template B (scalp) comes **after** the intraday engine passes E2.
2. Target **2–3 trades per day** — a target, not a forced rate (see 2.5 threshold).
3. If the engine wins, it runs **next to v1.2 as a separate, labelled book**; v1.2 stays the core.
4. Still open: which account (Raw vs Standard) the signals will be traded on — needed before E2.

## 7. Review log (2026-11-24, improver / defender / judge)
Adopted: combined-book judgement; stricter-of threshold + safety cap + rate alarm; v1.2-exact LEVEL de-dup; rows only
for proposed sides; context-only null; bootstrap + deflated Sharpe; compact features, nearest-2 level map; no tick
features; two cost levels; delay stress; drop opposing engine signals; E1 split; E4 labelled weak.
Rejected: correlation ≤ 0.2 gate (arbitrary; return ÷ DD already separates REV5 from COMPRESS); rolling-percentile
threshold (forces the rate, leaks in-sample walk-forward scores); timestamp-shuffle null (same question as the
context-only null at 20× compute); family pruning by OOS (extra selection trials); barrier label (Phase 3b/3f).
Fact checks: "NQ 0.15 vs 0.37" was OOS vs VALID inside development; Phase 3g 5–10% band is ≈ 0 to +0.07R;
"AUC 0.52" is rest-of-day direction, not direction at events; Phase 3f Standard-cost figures (+0.107/+0.161R) are
v1.1 flat sizing — v1.2's 2× sizing was never cost-stressed.
