"""TRIAD → backend push (docs/BACKEND_PUSH.md, contract triad-push/0.1).

Two halves:
- the services call `emit(...)`: one JSON line appended to data/live/outbox/<brain>.jsonl. No network, never raises, so the
  trading loop cannot be slowed or broken by the backend;
- scripts/triad_push.py runs `Sender` (outbox → POST /api/v1/triad/events, at-least-once, idempotent by event_id) and
  `DealWatcher` (MT5 deal history of the three magics → trade_opened / trade_closed). Read-only towards MT5.
Nothing ever comes back from the backend: the push is a report of what already happened (advisory only).
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from .. import config

SCHEMA = "triad-push/0.1"
ENGINE_VERSION = "TRIAD v2"
SYMBOL = "XAUUSD"
MAGIC = {"LEVELS": 550012, "TREND": 550005, "SWARM": 550020}
BRAIN_OF_MAGIC = {v: k for k, v in MAGIC.items()}
COMMENT_PREFIX = {"LEVELS": "I5_", "TREND": "I5_", "SWARM": "IF_"}   # LEVELS' V12 runs on a second INTRA5 bridge EA
OUTBOX = config.DATA / "live" / "outbox"
MAX_BATCH = 500
HEARTBEAT_S = 60

_STATE = {"dir": None}        # None = emit is off (replays, tests); a service turns it on with enable()


# ---------------------------------------------------------------------------------------------------------- events
def iso(ts) -> str:
    """UTC ISO-8601 with Z (accepts pandas / datetime / epoch seconds)."""
    t = pd.Timestamp(ts, unit="s") if isinstance(ts, (int, float)) else pd.Timestamp(ts)
    t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def setup_id(brain: str, bridge_id: int | str) -> str:
    """The id the EA bridge file uses (also in the MT5 order comment), prefixed with the brain."""
    return f"triad-{brain.lower()}-{bridge_id}"


def event(brain: str, type_: str, data: dict, ts=None, sid: str | None = None, event_id: str | None = None,
          seq: int | None = None) -> dict:
    ts = iso(ts if ts is not None else pd.Timestamp.now(tz="UTC"))
    if event_id is None:
        if sid is not None:
            event_id = f"{sid}-{type_}"
        else:
            h = hashlib.sha1(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()[:8]
            event_id = f"triad-{brain.lower()}-{type_}-{ts.replace('-', '').replace(':', '')}-{h}"
    ev = {"event_id": event_id, "schema": SCHEMA, "type": type_, "brain": brain, "engine_version": ENGINE_VERSION,
          "magic": MAGIC[brain], "symbol": SYMBOL, "setup_id": sid, "seq": seq, "ts": ts, "data": data}
    return ev


def enable(outbox: Path | None = None) -> None:
    _STATE["dir"] = Path(outbox) if outbox is not None else OUTBOX
    _STATE["dir"].mkdir(parents=True, exist_ok=True)


def disable() -> None:
    _STATE["dir"] = None


def emit(ev: dict) -> None:
    """Append one event to its brain's outbox. Never raises; a failure is printed and the service carries on."""
    d = _STATE["dir"]
    if d is None:
        return
    try:
        line = json.dumps(ev, ensure_ascii=False, default=str, separators=(",", ":"))
        with open(d / f"{ev['brain'].lower()}.jsonl", "a", encoding="utf-8") as f:
            f.write(line + "\n")
            f.flush()
            os.fsync(f.fileno())
    except Exception as e:  # noqa: BLE001
        print(f"push.emit failed: {type(e).__name__}: {e}")


class Heartbeat:
    """Emits at most one heartbeat per HEARTBEAT_S seconds (event_id per brain and minute)."""

    def __init__(self, brain: str, service: str, every: float = HEARTBEAT_S, clock: Callable[[], float] = time.time):
        self.brain, self.service, self.every, self.clock, self.last, self.errors = brain, service, every, clock, None, 0

    def error(self) -> None:
        self.errors += 1

    def tick(self, **data) -> None:
        now = self.clock()
        if self.last is not None and now - self.last < self.every:
            return
        self.last = now
        ts = pd.Timestamp(now, unit="s", tz="UTC")
        emit(event(self.brain, "heartbeat", {"service": self.service, "errors_since_last": self.errors, **data}, ts=ts,
                   event_id=f"triad-{self.brain.lower()}-hb-{ts:%Y%m%d%H%M}"))
        self.errors = 0


def model_event(brain: str, art: dict) -> dict:
    return event(brain, "model_retrained", {"model_month": art.get("month"), "threshold": float(art.get("thr", "nan")),
                                            "data_end": art.get("data_end")},
                 event_id=f"triad-{brain.lower()}-model-{art.get('month')}")


def candidate_event(brain: str, ts, data: dict) -> dict:
    """Near miss (docs/WHY_SHAP.md §6): the best candidate of a minute in which this brain took no signal, with its SHAP
    `why` (top factors only). One per brain and minute; `ts` = the decision time (bar close)."""
    t = pd.Timestamp(ts)
    t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    return event(brain, "candidate_scored", data, ts=t, event_id=f"triad-{brain.lower()}-cand-{t:%Y%m%d%H%M}")


def alert_event(brain: str, level: str, message: str) -> dict:
    return event(brain, "alert", {"level": level, "message": message[:500]})


# ---------------------------------------------------------------------------------------------------------- sender
class PostError(Exception):
    def __init__(self, status: int | None, body: str = ""):
        super().__init__(f"HTTP {status}: {body[:200]}")
        self.status, self.body = status, body


def http_post(url: str, key: str, payload: dict, timeout: float = 15.0) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8"),
                                 method="POST", headers={"Content-Type": "application/json",
                                                         "X-API-Key": key})   # backend API keys (Bearer = user JWTs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise PostError(e.code, e.read().decode("utf-8", "replace")) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise PostError(None, str(e)) from None


class Sender:
    """Reads every <outbox>/*.jsonl from the last acknowledged byte offset and POSTs complete lines in batches.

    The offset moves only after a 2xx, so every event is sent at least once; the backend dedupes on event_id.
    A 422 (bad events) moves the batch to rejected.jsonl instead of blocking the queue; 401/403/429/5xx/network errors
    keep the batch and raise, and the caller backs off.
    """

    def __init__(self, url: str, key: str, outbox: Path = OUTBOX, post: Callable[..., dict] | None = None,
                 batch: int = MAX_BATCH, per_minute: int = 60, sleep: Callable[[float], None] = time.sleep):
        self.url, self.key, self.dir, self.batch = url, key, Path(outbox), batch
        self.post = post or http_post
        self.gap, self.sleep, self.last_post = 60.0 / per_minute, sleep, None   # backend rate limit: 60 requests/min
        self.state_path = self.dir / "sent.json"
        self.offsets: dict[str, int] = json.loads(self.state_path.read_text()) if self.state_path.exists() else {}

    def _save(self) -> None:
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.offsets, indent=1))
        os.replace(tmp, self.state_path)

    def _read(self, f: Path) -> list[tuple[int, dict | None]]:
        """(end offset, event) for each complete line after the saved offset; a torn last line waits for the next run."""
        start = self.offsets.get(f.name, 0)
        with open(f, "rb") as fh:
            fh.seek(start)
            raw = fh.read()
        out, pos = [], start
        for line in raw.split(b"\n")[:-1]:              # the part after the last \n is incomplete (or empty)
            pos += len(line) + 1
            try:
                out.append((pos, json.loads(line)))
            except json.JSONDecodeError:
                out.append((pos, None))                 # unreadable line: skipped, never sent
        return out

    def pending(self) -> int:
        return sum(1 for f in sorted(self.dir.glob("*.jsonl")) if f.name != "rejected.jsonl"
                   for _, e in self._read(f) if e is not None)

    def flush(self) -> int:
        """Send everything pending. Returns the number of events acknowledged; raises PostError to ask for a backoff."""
        sent = 0
        for f in sorted(self.dir.glob("*.jsonl")):
            if f.name == "rejected.jsonl":
                continue
            rows = self._read(f)
            for k in range(0, len(rows), self.batch):
                chunk = rows[k:k + self.batch]
                events = [e for _, e in chunk if e is not None]
                if events:
                    if self.last_post is not None:
                        wait = self.gap - (time.monotonic() - self.last_post)
                        if wait > 0:
                            self.sleep(wait)
                    self.last_post = time.monotonic()
                    try:
                        self.post(self.url, self.key, {"events": events})
                    except PostError as e:
                        if e.status != 422:
                            raise
                        with open(self.dir / "rejected.jsonl", "a", encoding="utf-8") as rj:
                            rj.write(json.dumps({"at": iso(pd.Timestamp.now(tz="UTC")), "response": e.body[:2000],
                                                 "events": events}, ensure_ascii=False) + "\n")
                    sent += len(events)
                self.offsets[f.name] = chunk[-1][0]
                self._save()
        return sent


def backoff(failures: int) -> float:
    """5 s, 10, 20, … capped at 5 min."""
    return float(min(300, 5 * 2 ** max(0, failures - 1)))


# ---------------------------------------------------------------------------------------------------------- MT5 deals
DEAL_ENTRY_IN, DEAL_ENTRY_OUT = 0, 1
DEAL_REASON = {0: "manual", 1: "manual", 2: "manual", 3: "ea", 4: "sl", 5: "tp", 6: "stop_out"}


def _get(d, k):
    return d[k] if isinstance(d, dict) else getattr(d, k)


class DealWatcher:
    """Turns the account's deal history (three TRIAD magics, one symbol) into trade_opened / trade_closed events.

    `deals_fn(from_dt, to_dt)` returns MT5 deals (objects or dicts with ticket, position_id, magic, symbol, entry, type,
    reason, volume, price, profit, commission, swap, fee, time, comment). Only reads; state = last deal time + open map.
    `sl_dist` (setup_id → $ stop distance, from the signal events) lets trade_closed carry R.
    """

    def __init__(self, deals_fn: Callable, state_path: Path, symbol_prefix: tuple = ("GOLD", "XAU"), lookback_days: int = 3):
        self.deals_fn, self.path, self.sym, self.lookback = deals_fn, Path(state_path), symbol_prefix, lookback_days
        s = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.last_time = s.get("last_time", 0)
        self.done: set[int] = set(s.get("done", []))
        self.open: dict[str, dict] = s.get("open", {})
        self.sl_dist: dict[str, float] = {}

    def _save(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"last_time": self.last_time, "done": sorted(self.done)[-5000:], "open": self.open}))
        os.replace(tmp, self.path)

    def _sid(self, brain: str, comment: str, position: int) -> str:
        pre = COMMENT_PREFIX[brain]
        if comment.startswith(pre) and comment[len(pre):].isdigit():
            return setup_id(brain, comment[len(pre):])
        return setup_id(brain, f"pos{position}")         # opened by hand or comment cut by the broker

    def poll(self, now: pd.Timestamp | None = None) -> list[dict]:
        now = now or pd.Timestamp.now(tz="UTC")
        frm = pd.Timestamp(self.last_time, unit="s", tz="UTC") - pd.Timedelta(hours=1) if self.last_time \
            else now - pd.Timedelta(days=self.lookback)
        deals = self.deals_fn(frm.to_pydatetime(), (now + pd.Timedelta(days=1)).to_pydatetime()) or []
        out = []
        for d in sorted(deals, key=lambda x: (_get(x, "time"), _get(x, "ticket"))):
            tk, mg = int(_get(d, "ticket")), int(_get(d, "magic"))
            if tk in self.done or mg not in BRAIN_OF_MAGIC or not str(_get(d, "symbol")).startswith(self.sym):
                continue
            brain, pos, entry = BRAIN_OF_MAGIC[mg], str(_get(d, "position_id")), int(_get(d, "entry"))
            t = pd.Timestamp(int(_get(d, "time")), unit="s", tz="UTC")
            if entry == DEAL_ENTRY_IN:
                sid = self._sid(brain, str(_get(d, "comment")), int(pos))
                side = "buy" if int(_get(d, "type")) == 0 else "sell"
                self.open[pos] = {"sid": sid, "brain": brain, "side": side, "price": float(_get(d, "price")),
                                  "lots": float(_get(d, "volume"))}
                out.append(event(brain, "trade_opened", {"ticket": int(pos), "side": side, "lots": float(_get(d, "volume")),
                                                         "entry_price": float(_get(d, "price"))}, ts=t, sid=sid, seq=2))
            elif entry == DEAL_ENTRY_OUT:
                o = self.open.pop(pos, None) or {"sid": setup_id(brain, f"pos{pos}"), "side": None, "price": None}
                px = float(_get(d, "price"))
                costs = sum(float(_get(d, k) or 0.0) for k in ("commission", "swap", "fee"))
                sl = self.sl_dist.get(o["sid"])
                r = None
                if sl and o["price"] is not None and o["side"]:
                    r = round((px - o["price"]) * (1 if o["side"] == "buy" else -1) / sl, 4)
                out.append(event(brain, "trade_closed", {
                    "ticket": int(pos), "exit_price": px, "exit_reason": DEAL_REASON.get(int(_get(d, "reason")), "other"),
                    "r": r, "profit_usd": float(_get(d, "profit")), "costs_usd": round(costs, 2)}, ts=t, sid=o["sid"], seq=3))
            self.done.add(tk)
            self.last_time = max(self.last_time, int(_get(d, "time")))
        if out:
            self._save()
        return out
