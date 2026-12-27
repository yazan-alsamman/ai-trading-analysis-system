# TRIAD → backend push (contract `triad-push/0.1`)

Status: agreed with Yazan (backend) on 2026-12-01, with his changes (X-API-Key header; read endpoints open to
every signed-in user, labelled demo / forward test, accepted by Fadi the same day).
TRIAD's side is built and tested against a mock endpoint (`src/tsr/live/push.py`, `scripts/triad_push.py`,
`tests/test_push.py`); the backend PR is in progress (Yazan); not running on the VPS yet.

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
- TRIAD's buy/sell signals are direction calls, an explicit exception to ai-service's "direction stays
  unforecastable" research finding. Fadi and Yazan agreed on 2026-12-01 to show them to every signed-in
  user, always labelled **demo / forward test**. They stay out of ai-service's own setups and models.

## 3. Transport

| Item | Rule |
| --- | --- |
| Endpoint | `POST https://triad.blog/api/v1/triad/events` (since 2026-12-10; before that `http://187.127.76.76:8080/...`, which still works but sends the key in clear text) |
| Auth | `X-API-Key: tk_…` (the backend's API-key header; `Authorization: Bearer` is for user JWTs), a key with the new scope `triad:write` only, created by an admin account (like `news:write`) |
| Rate limit | 60 requests/min on the backend; the sender waits ≥ 1 s between requests and backs off on `429` |
| Network | optional second layer: an Nginx IP allow-list on this path if the VPS has a fixed IP |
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
  "event_id": "triad-trend-17645977202-signal",
  "schema": "triad-push/0.1",
  "type": "signal",
  "brain": "TREND",
  "engine_version": "TRIAD v2",
  "magic": 550005,
  "symbol": "XAUUSD",
  "setup_id": "triad-trend-17645977202",
  "seq": 1,
  "ts": "2026-12-01T14:02:00Z",
  "data": {"side": "buy", "ref_price": 2650.4, "sl_dist": 9.8, "exit_utc": "2026-12-01T21:55:00Z",
           "score": 0.21, "threshold": 0.15, "weight": 1.0, "executed_by_ea": true,
           "detail": {"ctype": 1, "with_trigger": 0, "model_month": "2026-12"}}
}
```

`brain`: `LEVELS` (magic 550012), `TREND` (550005), `SWARM` (550020). `symbol` is always `XAUUSD`
(the broker calls it `GOLD`).
`setup_id` = `triad-<brain>-<bridge id>`: the id TRIAD writes to the EA bridge file, which the EA also puts in the
MT5 order comment (`I5_<id>` / `IF_<id>`), so MT5 deals join their signal. LEVELS' observation books
(COMPRESS, REV2, ADD: Telegram only, no EA) use `triad-levels-<book>-<tracker id>`.
`seq`: 1 signal, 2 trade_opened, 3 trade_closed, 4 paper_closed.

| `type` | When | `data` |
| --- | --- | --- |
| `signal` | a brain accepts a signal (same moment it writes the EA bridge row) | `side` (`buy`/`sell`), `ref_price`, `sl_dist`, `exit_utc` (time stop), `score`, `threshold` (TREND/SWARM), `weight`, `executed_by_ea`, `book` (LEVELS), `detail` (brain-specific: level / ctype / family), `why` (SHAP explanation, docs/WHY_SHAP.md; also on `signal_skipped`) |
| `signal_skipped` | LEVELS sees a signal but the tracker refuses it (no `setup_id`) | `book`, `side`, `ref_price`, `reason`, `detail` |
| `trade_opened` | MT5 shows the EA's entry deal | `ticket` (MT5 position id), `side`, `lots`, `entry_price` |
| `trade_closed` | MT5 shows the closing deal | `ticket`, `exit_price`, `exit_reason` (`sl`, `tp`, `ea` = EA close at the time stop or cap, `manual`, `stop_out`), `r` (null when the stop is unknown), `profit_usd`, `costs_usd` (commission + swap + fee) |
| `paper_closed` | LEVELS' virtual tracker closes a position (all books; for V12 the real result is `trade_closed`) | `book`, `entry_price`, `exit_price`, `exit_reason`, `r`, `weight` |
| `heartbeat` | at most once a minute per service, after a healthy loop | `service`, `last_bar_utc`, `model_month` or `open_positions`, `errors_since_last` |
| `model_retrained` | first poll of a new month (TREND, SWARM) | `model_month`, `threshold`, `data_end` |
| `candidate_scored` | a brain scored candidates in a minute but took no signal (near miss; one per brain and minute, `setup_id` null) | `side`, `score`, `threshold`, `gap`, `ref_price`, `reason`, `detail`, `why` (top SHAP factors), see docs/WHY_SHAP.md §6 |
| `alert` | the service catches an error; SWARM's news calendar runs out | `level` (`warn`/`error`), `message` |

`event_id` rules: `<setup_id>-<type>` for setup events, `triad-<brain>-cand-<yyyymmddHHMM>` for near misses, `triad-<brain>-hb-<yyyymmddHHMM>` for heartbeats,
`triad-<brain>-model-<yyyy-mm>` for retrains, `triad-<brain>-<type>-<ts>-<hash of data>` for skips and alerts.
A health view should treat a brain as down when its last heartbeat is older than 3 minutes.

## 5. Where it hooks into TRIAD (built)

- `src/tsr/live/push.py`: `emit(event)` appends one JSON line to `data/live/outbox/<brain>.jsonl`
  (append + fsync). It never does network I/O and never raises, so the trading loop cannot be slowed or
  broken by the backend. It is off unless the live service calls `push.enable()`; replays never emit.
- `scripts/run_live.py`: signal / signal_skipped next to each Telegram signal message, paper_closed next to
  `close_text`, heartbeat after each healthy step, alert in the error handler.
- `scripts/run_intra5.py`, `scripts/run_intraf.py`: signal right after the EA bridge row and the log row,
  model_retrained in `ensure_month`, heartbeat, alert.
- `scripts/triad_push.py` (fourth service in `vps/start_triad.bat`, same auto-restart): every 5 s reads MT5
  `history_deals_get` for the three magics (read-only) and emits trade_opened / trade_closed (R from the
  signal's `sl_dist`), then sends every complete outbox line after the last acknowledged byte offset
  (`data/live/outbox/sent.json`) in batches of ≤ 500. A torn last line waits; an unreadable line is skipped.
  Failures: 401/403/429/5xx/network keep the batch and back off 5 s → 5 min; 422 moves the batch to
  `rejected.jsonl` so one bad event cannot block the queue.
- Config in the VPS `.env` (never in git): `TSR_BACKEND_URL`, `TSR_BACKEND_KEY`.
  Current value: `TSR_BACKEND_URL=https://triad.blog/api/v1/triad/events`; the key and contract are unchanged,
  and the path only accepts the VPS IP (162.35.107.117). The URL is read once at start, so after editing `.env`
  restart the push service (Ctrl+C in the "TRIAD PUSH (backend)" window, answer N, it restarts in 30 s).
  TLS uses the Windows certificate store (Python `urllib`); `sent.json` offsets do not depend on the URL.
  Without them the outbox still fills and nothing is sent.
- Not handled yet: outbox rotation (≈ 4,500 heartbeat lines a day; a monthly rotation is a later step).

Checked (2026-12-01): 13 push tests against a local mock (X-API-Key, batches, 503 then retry, lost
offsets → resend deduped, crash between batches, bad key, network down, 422, torn line, 60/min spacing,
heartbeat rate, MT5 deal mapping); all 67 TRIAD tests pass; LEVELS replay 2025-10..12 with push off gives
byte-identical trades; with push on it emits 377 events with unique ids, and the mock accepts all 377.

## 6. Backend side (Yazan, agreed 2026-12-01)

1. Scope `triad:write` for API keys, restricted to admin accounts; one key, held only on the VPS.
2. A separate table `triad_events` (`event_id` unique, `type`, `brain`, `setup_id`, `ts`, `data` JSONB,
   `received_at`) and a current-state view per `setup_id`. Not mixed into the existing signals tables:
   raw events have a different lifecycle, and it keeps TRIAD apart from ai-service setups.
3. `POST /api/v1/triad/events` as in section 3, rate limit 60/min.
4. Read endpoints for every signed-in user: open setups, closed trades with R, service health from the last
   heartbeat (stale after 3 min). The app and website label everything TRIAD as demo / forward test.

## 7. Decided and open

- Decided (2026-12-01, Fadi + Yazan): separate table; reads open to all signed-in users with the demo /
  forward-test label; `triad:write` key on admin accounts only; public HTTPS via Nginx with the key as the
  only credential (+ IP allow-list if the VPS IP is fixed); `X-API-Key` header; 60 requests/min.
- Done: VPS IP 162.35.107.117 is on the backend allow-list; the backend moved to https://triad.blog on 2026-12-10.
  triad-explain is unchanged (the backend still calls the VPS from 187.127.76.76).
