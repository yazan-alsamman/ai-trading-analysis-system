"""GOLD APEX v5.06 unified platform core (multi-asset ready, XAUUSD active by default).

Isolated vertical inside ``ai-service`` providing:
- Strictly causal incremental M1/M5/M15/H1/H4/D1 + cross-asset feature computation
- 17-pillar GOLD APEX v5.06 signal mirror + multi-asset rule hooks (USDJPY, DAX40, WTI)
- Exact TreeSHAP attribution (LightGBM ``pred_contrib=True``) + pure-rule evidence trees
- Physical Multi-TP planner (Conservative / Balanced [v5.06 official] / Runner)
- Trader DNA Risk & Smart Lot optimizer with ``$1K`` Auto-Graduation guards & Fit Score
- Live Opportunity Radar & What-If price-close simulator
- Grounded Arabic/English explanation layer verified by ``app.agent.verify``
"""

from __future__ import annotations

APEX_VERSION = "5.06.0"
APEX_SCHEMA_VERSION = "apex-push/1.0"

__all__ = ["APEX_SCHEMA_VERSION", "APEX_VERSION"]
