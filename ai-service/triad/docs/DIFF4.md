# DIFF4 — four invented engines that should earn where TRIAD does not (pre-registration, 2026-12-02)

User request (2026-12-02): look for engines built the TRIAD way that profit by a different mechanism.
All four ideas are INVENTED (not published strategies). This file is written BEFORE any run; nothing below may be
changed after the first run. Script: scripts/diff4_screen.py. Report: reports/diff4_screen.md.

## Why "different"
TRIAD (LEVELS + TREND + SWARM) is one bet: intraday gold trend continuation with a fat right tail. 2026: best 20 days
+370R, other 190 days −31R; it dies when cost÷ATR > 0.03 (2017–23). A different engine must earn on other days,
at other times, or by another payoff shape (high win %, small wins).

## Data, costs, conventions
- Gold M1 FxPro (factory_common.load(), to 2026-11-26), bars are bid; FxPro Raw costs (tsr.costs.GOLD_FXPRO_RAW):
  spread = max(bar spread + 0.05, 0.08), commission $0.07/oz round trip, slip 0.02 market / 0.05 stop.
- Entry at the OPEN of the entry bar. Stop checked before target inside a bar (conservative). Time exit at the open of the
  exit bar. R = P&L ÷ planned stop distance (fixed at entry). A = H1 ATR(24) known at the bar before entry.
- Trading day (TD) = NY time + 6 h (Sunday 18:00 NY belongs to Monday). One trade at a time per variant.
- Periods: DEV 2017-01 → 2023-12, CHECK 2024-01 → 2025-12, 2026 = third look (gold 2026 is already seen → no clean test).

## The four ideas (12 variants in total)
**1. AFTERMATH (the day after a big trend day)** — 4 variants.
Big day D: range ≥ 1.5 × mean range of the previous 20 TDs, |close − open| ≥ 0.6 × range, close in the outer 20 % of the
range on the move's side. Direction dD = sign(close − open). On TD D+1: entry at 03:00 NY (A3) or 09:30 NY (A9),
side CONT = dD or REV = −dD, stop 1.0 × A, no target, exit 16:55 NY.
Idea control: the same rule on random ordinary TDs (side from that day's previous-day direction), same count, 200 draws.

**2. PIN (gold options expiry magnet)** — 2 variants.
Expiry E = 4th-last US business day of each month (federal holidays + Good Friday removed). Window = E−1 and E.
Checks every 30 min, 08:30–16:30 NY on E−1 and 08:30–13:00 NY on E. Grid G = $25 (P25) or $50 (P50); K = nearest grid level
to the check-bar close; x = close − K. If |x| ≥ 0.5 × A: side toward K, target K, stop 1.0 × A, time exit 16:55 NY on E−1
and 13:30 NY on E (no overnight).
Idea control: the same rule on every other two-day window of the month (E−1/E excluded, and E−3…E+1 skipped), random sample
with the same number of windows, 200 draws.

**3. NIGHT SHIFT (Asia session, TRIAD is mostly flat)** — 4 variants.
Entry 01:00 UTC (Beijing 09:00, SGE day open), exit 07:30 UTC (Beijing 15:30, before London), stop 1.0 × A, no target.
Signal F (Asia flow): sign(open at entry − open of the first bar ≥ 18:05 NY). Signal E (day echo): sign(close of the last
bar before 16:55 NY − open of the first bar ≥ 08:00 NY) of the previous NY session. Each with CONT or REV.
Monday TDs (Sunday-evening session) are EXCLUDED from the gates (INTRA-F lesson: bull-year long convexity) and reported apart.
Idea control: always-long at the same times (reported; must not explain the result).

**4. REOPEN GAP (daily 17:00–18:00 NY break and weekend gap)** — 2 variants.
P0 = close of the last bar before 17:00 NY. Entry bar = first bar ≥ reopen + 5 min (reopen = first bar ≥ 18:00 NY, Sunday
included). g = open(entry bar) − P0. If |g| ≥ k × A (G15: k = 0.15, G30: k = 0.30): side = −sign(g), target P0,
stop 0.5 × A, time exit 21:00 NY. Weekend gaps reported apart.
Idea control: the same rule at 02:00, 10:00 and 13:00 NY on weekdays (P0 = close 65 min before entry, entry at HH:05), random
sample with the same count, 200 draws. Cost stress: spread × 2 reported (minute-minimum spread hides the reopen spike).

## Gates (fixed; 12 trials counted in RESEARCH_LOG)
- G1 net R/trade > 0 in DEV AND in CHECK.
- G2 total net R (DEV+CHECK) > q95 of the same-entry RANDOM-SIDE placebo (200 draws; target distance mirrored).
- G2b total net R (DEV+CHECK) > q95 of the idea control (NIGHT: > always-long R).
- G3 difference, 2024-01 → 2026-11: daily corr with TRIAD ≤ 0.10 AND R on TRIAD's losing days > 0.
  TRIAD daily (LEVELS-R units) = v1.2 daily + 0.5 × TREND (INTRA-5 C+D TP2) + 0.25 × SWARM proxy ($15, stop/ATR ≥ 0.6).
- G4 ≥ 80 trades in DEV+CHECK.
PASS = all → next stage (candidates into the C+D machine, registered separately).
NEAR = G2 and G3 pass but one of G1/G2b fails → probation-eligible list (user decides).
FAIL = otherwise. A FAIL closes the variant; no re-tuning of thresholds.
