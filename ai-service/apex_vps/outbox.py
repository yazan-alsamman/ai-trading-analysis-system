"""Crash-safe JSONL Outbox + resilient one-way HTTPS pusher for APEX VPS live events.

Design guarantees:
- Zero blocking of MT5 or signal detection: events are appended & fsync'd locally first.
- Idempotency: every event carries a deterministic ``event_id`` and ``schema='apex-push/1.0'``.
- Exponential backoff on network/5xx errors (5s -> 10s -> 20s ... max 300s).
- Quarantine on 422 Unprocessable Entity so a malformed event never stalls subsequent signals.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from app.apex_core import APEX_SCHEMA_VERSION, APEX_VERSION

logger = logging.getLogger(__name__)


def make_event(
    *,
    event_type: str,
    symbol: str,
    data: dict[str, Any],
    pillar: str | None = None,
    setup_id: str | None = None,
    ts_utc: int | None = None,
    event_id: str | None = None,
) -> dict[str, Any]:
    """Construct a canonical ``apex-push/1.0`` event envelope."""
    ts = int(ts_utc if ts_utc is not None else time.time())
    iso = datetime.fromtimestamp(ts, tz=UTC).isoformat()
    if event_id is None:
        blob = json.dumps(data, sort_keys=True, default=str)[:160]
        key = f"{event_type}|{symbol}|{pillar or ''}|{setup_id or ''}|{ts}|{blob}"
        event_id = f"ev_{hashlib.sha256(key.encode('utf-8')).hexdigest()[:20]}"
    return {
        "schema": APEX_SCHEMA_VERSION,
        "engine_version": APEX_VERSION,
        "event_id": event_id,
        "type": event_type,
        "symbol": symbol,
        "pillar": pillar,
        "setup_id": setup_id,
        "ts_utc": ts,
        "ts_iso": iso,
        "data": data,
    }


@dataclass
class FlushResult:
    sent: int = 0
    quarantined: int = 0
    remaining: int = 0
    backoff_seconds: float = 0.0
    last_error: str | None = None


class JsonlOutbox:
    """Atomic append-and-fsync outbox with quarantine and ordered batch draining."""

    def __init__(self, outbox_path: Path, quarantine_path: Path | None = None) -> None:
        self.path = Path(outbox_path)
        self.quarantine_path = Path(quarantine_path or self.path.with_suffix(".quarantine.jsonl"))
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, event: dict[str, Any]) -> None:
        line = json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n"
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())

    def pending_events(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        events: list[dict[str, Any]] = []
        for raw in self.path.read_text(encoding="utf-8").splitlines():
            s = raw.strip()
            if not s:
                continue
            try:
                events.append(json.loads(s))
            except json.JSONDecodeError:
                self._append_quarantine({"raw_corrupt_line": s, "reason": "json_decode_error"})
        return events

    def _rewrite(self, events: list[dict[str, Any]]) -> None:
        tmp = self.path.with_suffix(".tmp.jsonl")
        with tmp.open("w", encoding="utf-8") as fh:
            for ev in events:
                fh.write(json.dumps(ev, ensure_ascii=False, separators=(",", ":")) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        tmp.replace(self.path)

    def _append_quarantine(self, payload: dict[str, Any]) -> None:
        self.quarantine_path.parent.mkdir(parents=True, exist_ok=True)
        with self.quarantine_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
            fh.flush()

    def pop_prefix(self, count: int) -> int:
        events = self.pending_events()
        rem = events[count:]
        self._rewrite(rem)
        return len(rem)

    def quarantine_prefix(self, count: int, reason: str) -> int:
        events = self.pending_events()
        bad = events[:count]
        for ev in bad:
            self._append_quarantine({"event": ev, "reason": reason, "ts": int(time.time())})
        rem = events[count:]
        self._rewrite(rem)
        return len(rem)


class ApexBackendPusher:
    """One-way HTTPS batch pusher from VPS outbox to ``POST /api/v1/apex/events``."""

    def __init__(
        self,
        *,
        outbox: JsonlOutbox,
        backend_url: str,
        api_key: str,
        batch_size: int = 25,
        timeout_s: float = 15.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.outbox = outbox
        self.endpoint = backend_url.rstrip("/") + "/api/v1/apex/events"
        self.api_key = api_key
        self.batch_size = max(1, batch_size)
        self.timeout_s = timeout_s
        self._client = client
        self._consecutive_failures = 0
        self._next_allowed_ts = 0.0

    def _http(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=self.timeout_s)
        return self._client

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def flush(self, *, now_ts: float | None = None) -> FlushResult:
        now = time.monotonic() if now_ts is None else now_ts
        pending = self.outbox.pending_events()
        if not pending:
            return FlushResult(sent=0, quarantined=0, remaining=0)
        if now < self._next_allowed_ts:
            return FlushResult(
                sent=0,
                quarantined=0,
                remaining=len(pending),
                backoff_seconds=round(self._next_allowed_ts - now, 1),
            )

        res = FlushResult(remaining=len(pending))
        headers = {
            "X-API-Key": self.api_key,
            "Content-Type": "application/json",
            "X-Apex-Schema": APEX_SCHEMA_VERSION,
        }

        while pending:
            batch = pending[: self.batch_size]
            try:
                resp = self._http().post(
                    self.endpoint,
                    headers=headers,
                    json={"schema": APEX_SCHEMA_VERSION, "events": batch},
                )
            except Exception as exc:
                self._consecutive_failures += 1
                backoff = min(300.0, 5.0 * (2 ** (self._consecutive_failures - 1)))
                self._next_allowed_ts = now + backoff
                res.backoff_seconds = backoff
                res.last_error = f"{type(exc).__name__}: {exc}"
                logger.warning("apex_vps push network error (backoff %.0fs): %s", backoff, exc)
                break

            if 200 <= resp.status_code < 300:
                self._consecutive_failures = 0
                self._next_allowed_ts = 0.0
                res.sent += len(batch)
                res.remaining = self.outbox.pop_prefix(len(batch))
                pending = self.outbox.pending_events()
            elif resp.status_code == 422:
                # Never allow a bad payload to block live signals
                reason = f"http_422: {resp.text[:300]}"
                logger.error("apex_vps quarantining %d rejected event(s): %s", len(batch), reason)
                res.quarantined += len(batch)
                res.remaining = self.outbox.quarantine_prefix(len(batch), reason)
                pending = self.outbox.pending_events()
            else:
                self._consecutive_failures += 1
                backoff = min(300.0, 5.0 * (2 ** (self._consecutive_failures - 1)))
                self._next_allowed_ts = now + backoff
                res.backoff_seconds = backoff
                res.last_error = f"http_{resp.status_code}: {resp.text[:200]}"
                logger.warning(
                    "apex_vps push failed status=%d (backoff %.0fs)", resp.status_code, backoff
                )
                break

        return res
