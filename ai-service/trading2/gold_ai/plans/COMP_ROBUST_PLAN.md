# Plan: robustness of the composite strategy (2026-12-12)

**The question:** does the composite strategy stay useful if we move its numbers a little? If it collapses with a small change, its result is luck in the choice of numbers.

## The original rule (on M15, `cand_families3.composite_macd`)
- **A buy when all of these hold:**
  - EMA20 > EMA50;
  - the MACD(12, 26, 9) histogram crosses above zero;
  - RSI14 between 45 and 65;
  - the close above the day's VWAP;
  - the H4 trend is up (the slope of EMA50 over 3 bars).
- **A sell is the mirror** (RSI between 35 and 55).
- **The exit as in BOOK5:** `S2_T2_HEOD`.

## The variants (one change at a time, fixed in advance)
1. 5-minute timeframe
2. 30-minute timeframe
3. EMA 10/30
4. EMA 30/100
5. MACD 8/21/5
6. MACD 19/39/9
7. A wider RSI band (40–70 for buys, 30–60 for sells)
8. A narrower RSI band (50–60, 40–50)
9. Without the VWAP condition
10. Without the H4 trend condition
11. H1 trend instead of H4

**The code:** a new file (`comp_robust.py`), and `cand_families3.py` isn't touched. The original version is rebuilt first, and it has to give the same trades as the saved file.

## The measures for each variant
- trades a day, R/trade 2019–23 and 2024–26, the number of positive years;
- **ΔSharpe:** add it as a fifth engine to BOOK4 (the same equal-risk rule, removing the model's trades) and compare with BOOK4 alone, 2024-07 → 2026-11.

## The strategy is robust if
1. at least 8 of the 11 variants have R/trade 2024–26 > 0 **and** ΔSharpe > 0;
2. **and** the median R/trade 2024–26 of the variants ≥ half of the original's.
