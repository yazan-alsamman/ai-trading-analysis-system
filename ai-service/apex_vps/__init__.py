"""Windows VPS read-only live sidecar service for GOLD APEX v5.06.

Runs alongside MT5 (zero order placement, read-only MT5 access, one-way HTTPS push via
a crash-safe JSONL outbox to ``POST /api/v1/apex/events``).
"""

from __future__ import annotations

__all__ = []
