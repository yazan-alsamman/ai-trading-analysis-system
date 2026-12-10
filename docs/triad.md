# TRIAD events (backend side)

TRIAD is the MT5 gold engine that runs on the Windows VPS next to MT5 and trades a **demo
account**. It pushes what it does to the backend, which stores it and shows it in the app and
the website. The engine side (outbox, `triad_push.py`) is described in
`ai-service/triad/docs/BACKEND_PUSH.md` (contract `triad-push/0.1`).

**Advisory only.** Data flows one way. The backend never sends anything to the engine: no
endpoint on the VPS, no command channel. Orders are placed only by the EAs on the demo account.

**Who reads.** Every logged-in user sees the setups, closed trades and service health (Yazan's
decision, 2026-12-01); `TRIAD_READS_FOR_ALL_USERS=false` makes them admin-only without a code
change. The reads need a login and are never reachable with an API key (not even one with
`signals:read`). The raw events and the engine's alert messages are always admin-only. Every read
answer carries an `advisory` text: demo forward test, not financial advice, results not
guaranteed.

## 1. Switch it on

| Setting | Default | |
|---|---|---|
| `TRIAD_ENABLED` | `false` | off: `POST /triad/events` answers 503 (reads still work, empty) |
| `TRIAD_READS_FOR_ALL_USERS` | `true` | `false`: the `/triad/*` reads answer 403 to non-admins |
| `TRIAD_PUSH_PER_MINUTE` | `60` | pushes per minute per key, on top of the key's normal limit |
| `TRIAD_HEARTBEAT_STALE_SECONDS` | `180` | a service without a heartbeat for longer is `stale` |

1. An admin creates the VPS key with **only** this scope:
   ```bash
   curl -s -X POST "$BASE/api/v1/me/api-keys" -H "Authorization: Bearer $ADMIN_TOKEN" \
     -H 'Content-Type: application/json' \
     -d '{"name":"triad vps","scopes":["triad:write"],"rate_limit_per_minute":60}'
   ```
   `triad:write` can only be put on a key by an admin, and the key stops working if its owner
   is no longer an admin. The key goes into the VPS `.env` (`TSR_BACKEND_KEY`), never into git.
2. `TRIAD_ENABLED=true` in the server `.env`, restart `backend`.

## 2. Push: `POST /api/v1/triad/events`

| | |
|---|---|
| Auth | `X-API-Key: tk_…` (scope `triad:write`) **only**. `Authorization: Bearer` is refused, even with an admin's login token |
| Body | `{"events": [ … ]}`, 1–500 events, JSON. Keep a batch under 1 MB (Nginx limit) |
| Idempotency | upsert on `event_id`: an event stored exactly as sent counts as a `duplicate`; a changed one replaces the stored version (`updated`) |
| Order | any order: the state of a setup is computed from `ts`, not from arrival or `seq` |
| `200` | `{"accepted": n, "duplicates": m, "updated": u}` (`accepted` = new + changed) |
| `422` | one or more bad events: **nothing is stored**; each error's `loc` is `["body", "events", <index>, …]`. Fix or set aside those lines and resend |
| `401` | no key, an unknown/revoked key, or the key sent as `Bearer` |
| `403` | key without `triad:write`, its owner is not an admin, or a login token instead of a key |
| `429` | more than `TRIAD_PUSH_PER_MINUTE` pushes in a minute (`Retry-After`) |
| `503` | `TRIAD_ENABLED=false` |

> The sender should not retry a `422` unchanged (it will fail forever). Move the bad lines to a
> side file and send the rest.

Event (as in BACKEND_PUSH.md §4):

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
  "data": {"side": "buy", "ref_price": 2650.5, "sl_dist": 6.2, "exit_utc": "2026-12-01T17:42:00Z"}
}
```

Checks: `event_id` and `setup_id` use `A-Z a-z 0-9 . _ : -` (≤ 200); `schema` is
`triad-push/0.x`; `brain` is `LEVELS`, `TREND` or `SWARM`; `ts` has a time zone and is at most
5 minutes in the future; `data` is at most 32 KB (a signal carries its SHAP `why`, about 3-4 KB,
ai-service/triad/docs/WHY_SHAP.md); no unknown top-level fields.
`signal`, `signal_skipped`, `trade_opened`, `trade_closed` and `paper_closed` need a `setup_id`.

| `type` | `data` must have | checked values |
|---|---|---|
| `signal` | `side`, `ref_price`, `sl_dist` | `side` buy/sell |
| `signal_skipped` | `side`, `reason` | |
| `trade_opened` | `ticket`, `side`, `lots`, `entry_price` | |
| `trade_closed` | `ticket`, `exit_price`, `exit_reason` (`r` may be null: stop unknown) | `exit_reason` sl/tp/time/ea/manual/stop_out |
| `paper_closed` | `book`, `exit_price`, `exit_reason` | LEVELS' virtual tracker result (every book; V12 also gets `trade_closed`) |
| `heartbeat` | `service` | |
| `model_retrained` | `model_month` | |
| `candidate_scored` | `side`, `score`, `reason` | a near miss: the best rejected candidate of a brain and minute, no `setup_id`, with `why` (WHY_SHAP.md §6) |
| `alert` | `level`, `message` | `level` info/warn/error |

Prices, lots, R, `profit_usd`, `costs_usd`, `score`, `threshold` and `gap` must be numbers when present. Other keys are kept
as sent. Keys that look like account details (`account`, `login`, `password`, `balance`,
`token`, …) are refused at any depth.

## 3. Read

Every logged-in user (admins only when `TRIAD_READS_FOR_ALL_USERS=false`):

| | |
|---|---|
| `GET /triad/setups/open` | signalled (no trade yet; `expired` once the signal's `exit_utc` passed) or with an open trade. `brain`, `symbol`, `limit`, `offset` |
| `GET /triad/setups/closed` | closed trades with R, newest first, and a `summary` (trades, wins, losses, total and mean R, profit in USD) over every match. `brain`, `symbol`, `since`, `source`: `demo_account` (MT5 fills, the default), `paper` (LEVELS' tracker, incl. the observation books) or `all` |
| `GET /triad/setups/{setup_id}` | one setup |
| `GET /triad/status` | service health: last heartbeat per brain and service (`stale` after 3 min), latest model per brain, `open_setups`. `alerts` (latest 20) is filled for admins only |

Admins only: `GET /admin/triad/events`, the raw events as sent (`type`, `brain`, `setup_id`,
`since`).

A setup (view `triad_setups`, migration 0028) has `state`: `closed` > `open` > `skipped` >
`signalled`, and the `data` of the latest `signal`, `signal_skipped`, `trade_opened` and closing
event. `closed` is the MT5 `trade_closed` when there is one, else the `paper_closed`;
`result_source` says which (`demo_account` / `paper`) and `paper` always holds the paper result.
The signal's SHAP `why` is inside `signal`.

## 4. Network

Only Fadi's VPS, **162.35.107.117**, may post to `/api/v1/triad/events` (his request,
2026-12-02: his sender still posts over plain HTTP). The stack's Nginx
(`infra/nginx/trading-site.inc`) answers 403 to any other address on both entries: port 80
(`:8080`, the connection's own address; a sent X-Forwarded-For is ignored) and 8090 behind the
host proxy (the real client from our compose subnet only). CI checks both. The host proxy
(`infra/host-nginx/trading.yazanalsamman.com.conf`) has the same `allow`/`deny` (installed by
hand, `nginx -t`, then reload; docs/https.md). A new VPS address: change both and redeploy. The
public HTTPS name is still the better route, since over `http://…:8080` the key travels in
clear. The container Nginx allows 2 MB bodies on this path.

## 5. Open question

The project rule is "no direction model" for anything shown to users. TRIAD signals are buy/sell
directions on a demo account, and they are visible to every logged-in user by Yazan's decision.
The answers say "advisory, demo, not guaranteed"; whether that is enough under the rule is for
Yazan and Fadi to settle (the setting above switches it to admins only).
