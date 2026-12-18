"""Point-in-time market features of the candidates (milestone 2, step 4).

Leakage rules, enforced in the code and tested (tests/test_features*.py):

1. A feature of a candidate at ``t`` uses only M1 bars that CLOSED at or before ``t``. A bar of a
   higher timeframe is used only if it is fully closed at ``t``; the bar forming at ``t`` never.
2. A "typical" level (typical session range, long ATR) comes from data strictly before ``t``.
3. Scale-free only: ATR units, percent, ratios, counts and minutes. No price, no dollars.
4. Never: spread, tick volume, VOL, price level, year, date or timestamp, trader information,
   label or outcome. ``ml.features.spec.FEATURES`` is the explicit allow-list.
5. Economic calendar: ``Calendar.known_at(t)``, the schedule as the world knew it at ``t``.
6. EMA, ATR and the three-state trend are rule C01's (``app.context.indicators``).
"""
