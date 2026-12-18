# Spec: descriptive screen of the five "other market" mechanisms for P3 (written 2026-12-08 BEFORE the run)

- **Status:** a descriptive screen, not a trial. It decides only which families join P3 in `research/BUILD_PLAN.md`.
- **Code:** `research/cands/screen_p3.py`.
- **Data:**
  - Gold M1 from 2016-06 to 2026-06-30 21:00 UTC.
  - Driver M1 from TRIAD (`processed/drivers` + `lockbox/drivers`), UTC, cut at the same time.
  - HOLDOUT is not read.

## Families (no model; 30-min cool-down per side unless stated)
- **Common definitions:**
  - Signals at allowed gold minutes (`intra5.base` okm: 30 min .. 22 h after the 18:00 NY reopen).
  - z = the 5-min log change ÷ its rolling std over the previous 2000 bars.
  - "Gold quiet" = |gold z| ≤ 0.5.
- **USDLEAD (reference, as trial 10).**
  - Trigger: |EURUSD z| ≥ 2 and gold quiet.
  - Natural side = sign of the EURUSD move.
- **A1 USDBASKET.**
  - Basket = mean of the USD-strength 5-min log changes of six pairs:
    - minus EURUSD and minus GBPUSD;
    - plus USDJPY, USDCHF, USDCAD and USDSEK.
  - Trigger: |basket z| ≥ 2 and gold quiet.
  - Natural side = minus the sign of the basket move (stronger USD → gold down).
- **A2 USDLEVEL.**
  - DXY's previous-day high and low, with days taken as gold trading days (NY + 6 h).
  - Trigger: the first M1 DXY close above the high (gold natural side short) or below the low (gold long).
  - First per side per day.
- **A3 SILVERLEAD.**
  - Trigger: |silver z| ≥ 2 and gold quiet.
  - Natural side = sign of the silver move.
- **A4 EQSHOCK.**
  - Trigger: |US500 z| ≥ 2 and gold quiet.
  - Natural side = minus the sign of the US500 move (stocks down → gold up).
- **A5 YENLEAD.**
  - Trigger: |USDJPY z| ≥ 2 and gold quiet.
  - Natural side = minus the sign of the USDJPY move.
- **CONTROL.**
  - Random allowed minutes, random side, seed 20261208.
  - Count = the median count of A1–A5.

## Geometry and costs
- **Entry and stop:** market at the next M1 open; SL 1 × H1 ATR(24); no TP.
- **H4 (the P3 exit in the plan):** close at the earliest of:
  - the signal + 4 h;
  - 16:55 NY;
  - 5 min before the next USD high-importance release.
- **VEOD (info):** no 4-h limit.
- **No entry** if that release is ≤ 5 min after the signal.
- **Both sides reported:** nat and opp.
- **R:** gross (zero cost) and net (GOLD_FXPRO_RAW).
- **Periods:**
  - OLD 2017–23 (info).
  - RECENT 2024-01 .. 2026-06 (decides).

## Rule to join P3 (all on RECENT, H4, natural side, gross R)
1. **Beats random:** gross R > CONTROL gross R.
2. **Both directions:** gross R ≥ 0 for long signals and for short signals separately.
3. **Not Asia:** ≤ 50% of candidates in 18:00–03:00 NY.
4. **Independent:** daily-PnL correlation < 0.20 with each of SWARM, TREND and T10.
5. **Not a copy:**
   - If ≥ 50% of a family's candidates have a same-side USDLEAD candidate within ±5 bars, it is the same as USDLEAD.
   - It then joins only if it passes 1–4 with a higher gross R than USDLEAD, and it replaces USDLEAD.
- **Also reported:**
  - OLD gross;
  - candidates per day;
  - overlap with the P2 families and between the new families;
  - win rate;
  - day-clustered t.
- **Without a model,** net R is expected to be near or below zero. The model in P3 does the selection.
- **USDLEAD itself is already in P3.** It is screened here as the reference.
