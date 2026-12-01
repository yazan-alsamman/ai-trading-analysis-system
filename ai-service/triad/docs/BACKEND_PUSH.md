# TRIAD → backend push (proposal, contract `triad-push/0.1`)

Status: draft for Yazan's agreement (2026-12-01). Nothing is implemented yet.

## 1. Decision

TRIAD stays where it is: on the Windows VPS next to MT5, with its own Python services and EAs.
It does **not** become part of ai-service's `/v1/evaluate` (that service is stateless and Docker-based;
TRIAD is stateful, needs M1 bars from MT5, and retrains monthly from files on disk).

Instead TRIAD **pushes** what it does to the backend, which stores and shows it. Data flows one way:

```
VPS: run_live.py / run_intra5.py / run_intraf.py ──emit()──► data/live/outbox/*.jsonl
     triad_push.py (separate process) ──HTTPS POST──► backend /api/v1/triad/events
     triad_push.py also reads MT5 deal history (read-only, by magic) ──► trade_opened / trade_closed
```

## 2. Advisory only

- The backend **never** sends anything back to TRIAD: no endpoint on the VPS, no command channel,
  no polling for instructions. The push key has one scope and can only write events.
- Orders are placed only by the EAs on the demo account, exactly as today. The push is a report of
  what already happened, so a backend outage or bug cannot change a trade.
- Events carry prices, R and lots, never the account number, balance, password or the Telegram token.
- The backend shows TRIAD as "demo / forward test" signals, separate from ai-service setups.

## 3. Transport

| Item | Rule |
| --- | --- |
| Endpoint | `POST /api/v1/triad/events` (new, backend) |
| Auth | `Authorization: Bearer tk_…`, an API key with the new scope `triad:write` only |
| Body | `{"events": [ … ]}`, 1–500 events, JSON, UTF-8 |
| Idempotency | every event has a deterministic `event_id`; the backend upserts on it, so a resend is a no-op |
| Response | `200 {"accepted": n, "duplicates": m}`; `422` with the index of each bad event |
| Retries | the sender keeps the outbox until `200`; backoff 5 s → 10 → 20 … max 5 min; never drops |
| Order | events of one `setup_id` are sent in `seq` order; the backend must accept them out of order anyway |
| Time | all timestamps UTC ISO-8601 with `Z` |

## 4. Event schema

Common fields:

```json
{
  "event_id": "triad-trend-20261201T1342-buy-signal",
  "schema": "triad-push/0.1",
  "type": "signal",
  "brain": "TREND",
  "engine_version": "TRIAD v2",
  "magic": 550005,
  "symbol": "XAUUSD",
  "setup_id": "triad-trend-20261201T1342-buy",
  "seq": 1,
  "ts": "2026-12-01T13:42:00Z",
  "data": { }
}
```

`brain`: `LEVELS` (magic 550012), `TREND` (550005), `SWARM` (550020).
`setup_id` is the id TRIAD already writes to the EA bridge files, prefixed with the brain.

| `type` | When | `data` |
| --- | --- | --- |
| `signal` | a brain accepts a signal (same moment it writes the EA bridge row) | `side` (`buy`/`sell`), `ref_price`, `sl_dist`, `exit_utc` (time stop), `score`, `threshold`, `weight`, `detail` (brain-specific: level / ctype / family) |
| `signal_skipped` | LEVELS sees a signal but the tracker refuses it | `side`, `ref_price`, `reason` |
| `trade_opened` | MT5 shows the EA's deal for that `setup_id` | `ticket`, `side`, `lots`, `entry_price`, `sl`, `tp` (null if none) |
| `trade_closed` | MT5 shows the closing deal | `ticket`, `exit_price`, `exit_reason` (`sl`, `tp`, `time`, `manual`), `r`, `profit_usd`, `costs_usd` |
| `heartbeat` | every 60 s per service | `service`, `last_bar_utc`, `model_month`, `open_positions`, `errors_since_last` |
| `model_retrained` | first poll of a new month | `model_month`, `threshold`, `data_end` |
| `alert` | the service catches an error, or the regime alarm changes | `level` (`info`/`warn`/`error`), `message` |

`event_id` rules: `<setup_id>-<type>` for setup events, `triad-<brain>-hb-<yyyymmddHHMM>` for heartbeats,
`triad-<brain>-model-<yyyy-mm>` for retrains.

## 5. Where it hooks into TRIAD

- New module `src/tsr/live/push.py`: `emit(event)` appends one JSON line to
  `data/live/outbox/<brain>.jsonl` (append + fsync). It never does network I/O, so the trading loop
  cannot be slowed or broken by the backend.
- `scripts/run_live.py`: `emit` next to `bridge_v12` (signal), the skip message and `close_text`.
- `scripts/run_intra5.py` and `scripts/run_intraf.py`: `emit` next to the bridge row write
  (signal), `ensure_month` (model_retrained) and the error handler (alert).
- New `scripts/triad_push.py` (fourth service in `vps/start_triad.bat`, same auto-restart):
  reads the outboxes from its last sent offset, POSTs batches, keeps offsets in
  `data/live/outbox/sent.json`; every 30 s reads MT5 `history_deals_get` for the three magics and
  emits `trade_opened` / `trade_closed`; writes heartbeats.
- Config in the VPS `.env` (never in git): `TSR_BACKEND_URL`, `TSR_BACKEND_KEY`.
  Without them the outbox still fills and nothing is sent.

## 6. Backend side (Yazan)

1. Scope `triad:write` for API keys; one key, held only on the VPS.
2. Table `triad_events` (`event_id` unique, `type`, `brain`, `setup_id`, `ts`, `data` JSONB, `received_at`)
   and a view of current setups (latest state per `setup_id`).
3. `POST /api/v1/triad/events` as in section 3, with a rate limit (e.g. 60/min).
4. Read endpoints for the app and website (`signals:read`): open setups, closed trades with R,
   service health from the last heartbeat (stale after 3 min).

## 7. Open questions for Yazan

- Reuse the existing `signals` tables, or keep TRIAD in its own table?
- Which users can see TRIAD signals (admins only during the forward test?)
- Push to the backend's public URL through Nginx, or a VPN/IP allow-list for the VPS?
