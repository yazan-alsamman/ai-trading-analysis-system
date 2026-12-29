# GOLD APEX v5.06 — Production Deployment & Operations Guide

This guide covers deploying the isolated **GOLD APEX v5.06** platform vertical alongside the existing `ai-trading-analysis-system` stack (`https://triad.blog`) and the Windows VPS MT5 sidecar.

---

## 1. Architecture Summary

```text
[Windows VPS]
  ├── MT5 Terminal running GOLD_APEX_v5_06_LIVE_EA.ex5 (autonomous order execution)
  └── apex-live-service (read-only MT5 + 19 LightGBM boosters + TreeSHAP + JSONL Outbox)
           │  HTTPS POST /api/v1/apex/events  (X-API-Key, scope: apex:write)
           ▼
[Production Linux Server — https://triad.blog]
  ├── backend (FastAPI + Alembic 0032 + Risk Fit + Entitlements + Stateless AI Chat)
  ├── ai-service (FastAPI + /v1/apex/* TreeSHAP, Multi-TP, What-If, Retraining & .mqh export)
  ├── worker / beat (Celery notifications + daily 22:15 UTC Pillar Health Monitor)
  ├── telegram-bot (Personal per-user Telegram alerts with lot, $ risk, Fit Score & Multi-TP)
  └── web (React /apex & /admin/apex) + mobile (Flutter /signals/apex)
```

- **Zero disruption to legacy code**: Legacy `TRIAD` routes remain untouched (set `TRIAD_ENABLED=false` when operating purely on GOLD APEX).
- **One-way outbound security**: The Linux server never connects inward to the Windows VPS. The VPS pushes signed HTTPS batches using an `apex:write` API key.

---

## 2. Production `.env` Configuration (Linux Server)

Add or verify the following variables in `/opt/trading/.env` (see `.env.example`):

```env
# Disable legacy TRIAD push if launching exclusively on GOLD APEX v5.06
TRIAD_ENABLED=false

# GOLD APEX v5.06 Platform Vertical
APEX_ENABLED=true
APEX_REQUIRE_SUBSCRIPTION=true
APEX_ACTIVE_SYMBOLS=XAUUSD
APEX_PUSH_PER_MINUTE=120
APEX_HEARTBEAT_STALE_SECONDS=180
APEX_AI_TIMEOUT_SECONDS=15.0
APEX_EXPLAIN_LANGS=ar,en

# Personal Telegram Bot (users link via /start <token> from Web/Mobile Settings)
TELEGRAM_BOT_TOKEN=<your_botfather_token>
TELEGRAM_BOT_USERNAME=<your_bot_username>
TELEGRAM_MODE=polling

# Optional LLM Narration & Interactive AI Chat (deterministic fallback works even if empty)
GEMINI_API_KEY=<your_gemini_key>
AI_CHAT_ENABLED=true
```

---

## 3. Database Migration & Docker Rebuild

1. Pull the branch `feat/apex-v506-platform` (or merge to `main` after review).
2. Rebuild and restart services (`ai-service/Dockerfile` now installs `libgomp1` for LightGBM):

```bash
docker compose build ai-service backend worker beat telegram-bot
docker compose up -d
```

3. Verify Alembic reached single head `0032` (runs automatically on `backend` startup, or run manually):

```bash
docker compose exec backend alembic heads
# Expected: 0032 (head)
docker compose exec backend alembic upgrade head
```

4. Verify health endpoints:

```bash
curl -fsS https://triad.blog/api/v1/health/ready
docker compose exec backend curl -fsS http://ai-service:8001/v1/apex/health
```

---

## 4. Create the Admin `apex:write` API Key for the Windows VPS

Log in as an Admin user (Web UI or API) and issue a dedicated API key with scope `apex:write`:

```bash
curl -X POST https://triad.blog/api/v1/api-keys \
  -H "Authorization: Bearer <ADMIN_JWT>" \
  -H "Content-Type: application/json" \
  -d '{"name": "windows-vps-apex-v506", "scopes": ["apex:write"]}'
```

Save the returned `key` value once — it is placed into `ai-service\apex_vps\.env` on the Windows VPS.

---

## 5. Windows VPS Setup (`apex-live-service` + MT5)

1. Keep **`GOLD_APEX_v5_06_LIVE_EA.ex5`** running normally on the MT5 `XAUUSD` / `GOLD` chart (autonomous execution).
2. Copy `ai-service/` (or pull the repo) onto the Windows VPS and create a Python 3.12+ virtualenv:

```powershell
cd C:\apex-live\ai-service
python -m venv .venv
.\.venv\Scripts\pip.exe install --upgrade pip
.\.venv\Scripts\pip.exe install -e . MetaTrader5
```

3. Copy `ai-service\apex_vps\.env.example` to `ai-service\apex_vps\.env` and fill in:

```env
APEX_BACKEND_URL=https://triad.blog
APEX_API_KEY=<key_from_step_4>
APEX_ACTIVE_SYMBOLS=XAUUSD
MT5_TERMINAL_PATH=C:\Program Files\FxPro - MetaTrader 5\terminal64.exe
APEX_OUTBOX_PATH=C:\apex-live\data\apex_outbox.jsonl
APEX_LOG_LEVEL=INFO
```

4. Dry-run once with the mock reader to confirm connectivity before attaching to live MT5:

```powershell
.\.venv\Scripts\python.exe -m apex_vps.run_apex_vps --mock-mt5 --once
```

5. Start live via `ai-service\apex_vps\start_apex_vps.bat` (or register it under **Windows Task Scheduler** / **NSSM** with auto-restart on failure).
   - If the internet drops, events queue safely in `apex_outbox.jsonl` and flush idempotently with zero duplicates once connectivity returns.

---

## 6. Expanding to Additional Symbols (Multi-Asset Ready)

When ready to activate additional assets (`USDJPY`, `GERMANY40`, `WTI`, `JAPAN225`):

1. Update `APEX_ACTIVE_SYMBOLS` on **both** the Linux server `.env` and the Windows VPS `apex_vps\.env`:
   ```env
   APEX_ACTIVE_SYMBOLS=XAUUSD,USDJPY,GERMANY40,WTI,JAPAN225
   ```
2. Restart `backend` and `apex-live-service`. No database migration or frontend code change is required.

---

## 7. Training & Promoting `Challenger v5.07 (2027)` (Cutoff `2026-12-31`)

`v5.06.0` (trained through `2025-12-31`) remains the frozen live Champion until a new Challenger passes all 7 institutional gates:

1. Train candidate LightGBM boosters through `2026-12-31T23:59:59Z` and run Purged Walk-Forward, FxPro 40pt Stress, and Placebo tests.
2. Call `POST /v1/apex/retrain/evaluate-gates` and `POST /v1/apex/retrain/export-mqh` on `ai-service` to verify bit-exact MQL5 tree parity (`max_parity_err < 1e-8`) and export the synchronized `.mqh` header + versioned model bundle under `ai-service/app/apex_core/models_challengers/v5.07.0/`.
3. Register the Challenger in the Admin API (`POST /api/v1/admin/apex/challengers`).
4. Review all gate metrics in **`/admin/apex`** and click **Promote to Champion** (instant **Rollback** is always available).
5. Copy the exported `.mqh` to MetaEditor on the Windows VPS, compile `GOLD_APEX_v5_07_LIVE_EA.ex5`, and swap the chart EA.

---

## 8. Mobile Flutter CI Verification

On any machine/CI runner with Flutter SDK (`>=3.3.0`) installed:

```bash
cd mobile
flutter pub get
flutter analyze
flutter test
```
