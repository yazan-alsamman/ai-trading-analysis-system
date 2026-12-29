from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_JWT_SECRETS = {"change-me", ""}
MIN_JWT_SECRET_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+asyncpg://trading:trading@localhost:5432/trading"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    jwt_access_minutes: int = 30
    jwt_refresh_days: int = 14
    first_admin_email: str | None = None
    first_admin_password: str | None = None
    ai_service_url: str = "http://localhost:8001"
    # ai-service client (B7, docs/ai-contract.md): per-attempt timeouts, retries on timeouts,
    # connection errors and 5xx (same body and request_id), bars sent per timeframe
    ai_evaluate_timeout_seconds: float = 10.0
    ai_size_timeout_seconds: float = 5.0
    ai_explain_timeout_seconds: float = 30.0
    ai_max_retries: int = 2
    # bars per timeframe of an evaluate request (Fadi, point 5 & Y41: 2,500 x 15m covers 20 New
    # York trading days plus ATR warm-up for volatility and cost_regime; 1d covers ~1 year).
    # Shorter history: sent as it is, and the coverage is reported
    ai_bars_15m: int = 2500
    ai_bars_1h: int = 500
    ai_bars_4h: int = 300
    ai_bars_1d: int = 260
    # gzip the request bodies (Content-Encoding: gzip); only once ai-service decompresses them
    ai_request_gzip: bool = False
    # The periodic evaluation (B9, docs/ai-contract.md#8-the-evaluate-task): off until enabled
    # on the server. A beat tick at each 15m boundary schedules one ai.evaluate per instrument
    # and profile, AI_EVALUATE_DELAY_SECONDS after the boundary (the bar is closed and stored)
    ai_evaluate_enabled: bool = False
    ai_evaluate_instruments: str = "fxpro:XAU/USD"  # comma list of source:symbol
    ai_profiles: str = "intraday"  # comma list; intraday only in v1 (Fadi)
    ai_evaluate_delay_seconds: int = 20
    # The gold_levels profile (B13, contract 0.3.0): evaluated every 5m (its smallest timeframe)
    # on its own instruments and bar counts, only once "gold_levels" is in AI_PROFILES. Every
    # other profile keeps AI_EVALUATE_INSTRUMENTS and AI_BARS_* (15m)
    ai_gold_levels_bars: str = "5m:3000,1h:500,4h:300,1d:260"  # timeframe:count comma list
    ai_gold_levels_instruments: str = "fxpro:XAU/USD"  # comma list of source:symbol
    # a stop move (sl_moved) is notified to the users who took the setup (never to followers)
    ai_notify_sl_moved: bool = True
    # AI setup sizing (B10, docs/risk-management.md#ai-setups): auto = ai-service /v1/size, then
    # the local B4 lot sizing if it is unavailable; remote = no fallback (503); local = never call
    ai_size_mode: str = "auto"
    # a 404 from /v1/size (ai-service has no /v1/size yet) falls back to the local sizing;
    # turned off once Fadi's P6 ships it: then a 404 is a 503, never a silent local size
    ai_size_local_fallback_on_404: bool = True
    ai_size_concurrency: int = 4  # ai-service calls at once when one setup is sized for many users
    # used when the risk config does not give the value (sizing mode not "risk", guard unset)
    ai_default_risk_pct: float = 1.0
    ai_default_daily_loss_pct: float = 3.0
    ai_default_max_drawdown_pct: float = 10.0
    # AI setup alerts (B11, docs/notifications.md#ai-setup-alerts): the outbox dispatcher
    ai_alerts_enabled: bool = True
    ai_alerts_batch: int = 50  # outbox rows per dispatcher run
    ai_alerts_max_attempts: int = 8  # then the row is failed (admin retry)
    ai_alerts_max_age_seconds: int = 900  # an older ARMED alert is skipped (stale)
    ai_explain_langs: str = "ar,en"  # explanations asked of ai-service on ARMED
    # a follow's min_grade is applied to ARMED alerts only when this is on. v1 (contract 0.2.1)
    # has no model and every grade is null, so it is off: every follower gets the alert. Turn
    # it on only when ai-service returns grades
    ai_grades_enabled: bool = False
    # B2 before USD releases (ai-service /v1/news/pre-release; PREREG_NEWS_REVISED Addendum 2):
    # off until Fadi's decision after the single read of the 2026 cTrader test
    ai_news_pre_release_enabled: bool = False
    ai_news_pre_release_hours: int = 24
    ai_news_pre_release_timeout_seconds: float = 5.0
    # Prediction tracking (Y16, docs/predictions.md): each buy/sell signal is resolved after
    # PREDICTION_HORIZON_BARS closed bars of its timeframe (the value is stored on each row); the
    # predictions.resolve_signals task runs every PREDICTION_RESOLVE_INTERVAL_SECONDS and
    # resolves at most PREDICTION_RESOLVE_BATCH signals per run (old ones too, gradually)
    prediction_horizon_bars: int = 10
    prediction_resolve_interval_seconds: int = 300
    prediction_resolve_batch: int = 500
    # Recommendations (Y17, docs/recommendations.md): a signal older than this many bars of its
    # timeframe is not actionable any more; below RECOMMENDATION_MIN_SAMPLES decided predictions
    # a track record is "not enough history" (neutral 0.5 prior); the per-(instrument,
    # timeframe) track records are cached in Redis (never anything user specific);
    # RECOMMENDATIONS_NOTIFY adds the track record line to signal notifications (off: unchanged)
    recommendation_max_age_bars: int = 3
    recommendation_min_samples: int = 20
    recommendation_cache_seconds: int = 300
    recommendations_notify: bool = False
    # Deliveries a lost send task left pending are sent again after this (notifications.sweep)
    notification_sweep_after_seconds: int = 120
    notification_sweep_batch: int = 500
    # older unsent deliveries are not sent any more (skipped, "expired"): a day-old signal or
    # price alert is worse than none
    notification_sweep_max_age_seconds: int = 86400
    # WebSocket hub (/ws/market)
    ws_heartbeat_seconds: float = 25
    ws_idle_timeout_seconds: float = 75
    ws_queue_size: int = 256
    ws_max_subscriptions: int = 50
    ws_max_message_bytes: int = 4096
    cors_origins: str = "http://localhost:5173"
    # Rate limiting (app/core/rate_limit.py). All limits are per minute.
    rate_limit_enabled: bool = True
    rate_limit_key_prefix: str = "rl"  # Redis key prefix of buckets, lockouts and usage
    rate_limit_trader: int = 60
    rate_limit_analyst: int = 300
    rate_limit_expert: int = 300
    rate_limit_admin: int = 1000
    rate_limit_expensive_cost: int = 5  # indicators compute + strategy preview
    auth_login_ip_per_minute: int = 10  # /auth/login and /auth/token
    auth_login_email_per_minute: int = 5
    auth_register_ip_per_minute: int = 5
    auth_refresh_ip_per_minute: int = 30
    login_lockout_failures: int = 10  # failed logins of one email within the window ...
    login_lockout_window_seconds: int = 900
    login_lockout_seconds: int = 900  # ... lock that email for this long
    ws_max_connections_per_identity: int = 5
    ws_new_connections_ip_per_minute: int = 20
    # Workspaces: at most this many per user, by role
    workspace_limit_trader: int = 5
    workspace_limit_analyst: int = 20
    workspace_limit_expert: int = 20
    workspace_limit_admin: int = 20
    # Backtests: queued + running at once, and created per UTC day (0 = unlimited), by role
    backtest_concurrent_trader: int = 2
    backtest_concurrent_analyst: int = 5
    backtest_concurrent_expert: int = 5
    backtest_concurrent_admin: int = 10
    backtest_daily_trader: int = 30
    backtest_daily_analyst: int = 200
    backtest_daily_expert: int = 200
    backtest_daily_admin: int = 0
    backtest_max_bars: int = 200_000
    backtest_time_limit_seconds: int = 300  # Celery soft time limit of one backtest
    # Custom strategies (Y12): at most this many per user, by role
    custom_strategy_limit_trader: int = 5
    custom_strategy_limit_analyst: int = 50
    custom_strategy_limit_expert: int = 50
    custom_strategy_limit_admin: int = 50
    rate_limit_validate_cost: int = 2  # POST /custom-strategies/validate
    # Notifications (Y15). Empty secrets = that channel is disabled (reported, never an error).
    telegram_bot_token: str = ""
    telegram_bot_username: str = ""  # optional: otherwise read once with getMe
    telegram_mode: str = "polling"  # polling (no HTTPS needed) | webhook
    telegram_webhook_secret: str = ""
    telegram_api_base: str = "https://api.telegram.org"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True
    fcm_project_id: str = ""
    fcm_credentials_json: str = ""  # service-account JSON, or a path to the file
    notification_timeout_seconds: float = 10.0  # every outbound call
    notification_max_attempts: int = 5
    notification_breaker_failures: int = 5  # consecutive failures that open a channel's circuit
    notification_breaker_seconds: int = 300  # how long it stays open
    notification_test_cost: int = 5  # rate-limit cost of POST /me/notifications/test
    # News (Y18). The RSS task only fetches the seeded public feeds an admin left active.
    news_rss_enabled: bool = True
    news_finnhub_enabled: bool = False
    finnhub_api_key: SecretStr = SecretStr("")
    news_fetch_timeout_seconds: float = 10.0  # per feed, whole request
    news_fetch_max_bytes: int = 2 * 1024 * 1024  # larger feeds are refused
    news_retention_days: int = 180
    # Headline sentiment classifier (docs/news-nlp.md): the news-nlp container with the frozen F2
    # FinBERT model (PREREG_SENTIMENT §11). Off by default; the weights are only on the server.
    news_nlp_enabled: bool = False
    news_nlp_url: str = "http://news-nlp:8003"
    news_nlp_timeout_seconds: float = 15.0
    # Which stored headlines news.classify labels: "gold_strict" (tagged to XAU/USD and the title
    # names gold), "gold" (tagged to XAU/USD) or "all" (every English headline). Switching it
    # never deletes stored labels.
    news_nlp_scope: Literal["gold_strict", "gold", "all"] = "gold_strict"
    # Posts and comments (Y18)
    post_roles: str = "trader,analyst,expert,admin"  # who may publish posts (everyone may comment)
    post_edit_window_hours: int = 24  # authors edit their posts within this time; admins always
    posts_per_day: int = 10  # per user, rolling 24 h
    comments_per_hour: int = 60  # per user, rolling hour
    reports_per_day: int = 20  # per user, rolling 24 h
    content_create_cost: int = 2  # rate-limit cost of POST /posts, comments and reports
    # Price alerts (Y18): active alerts per user, by role
    price_alert_limit_trader: int = 20
    price_alert_limit_analyst: int = 100
    price_alert_limit_expert: int = 100
    price_alert_limit_admin: int = 100
    # Subscriptions and payments (Y19). Demo only: no real money, no real provider keys.
    payment_provider: str = "demo"
    payment_demo_webhook_secret: str = ""  # empty: generated once and shared through Redis
    payment_demo_tools: bool = False  # admin fast-forward in production (always on elsewhere)
    payment_return_url: str = ""  # where the demo page sends the browser after paying
    public_base_url: str = ""  # e.g. http://187.127.76.76:8080; empty: from the request (Host)
    # the public HTTPS name (docs/https.md); for docs and links only, nothing depends on it
    public_hostname: str = ""
    platform_fee_pct: float = 20.0  # kept from every paid invoice (expert earnings view)
    subscription_grace_days: int = 3  # past_due keeps access this long, then expired
    checkout_ttl_minutes: int = 30
    # Chat (Y19)
    chat_messages_per_minute: int = 30
    chat_messages_per_day: int = 2000
    chat_edit_window_minutes: int = 15
    chat_notify_collapse_minutes: int = 5  # one external notification per conversation
    # Operations (T05/T07 + hardening)
    log_format: str = "auto"  # auto: JSON when ENVIRONMENT=production, text otherwise | json | text
    app_version: str = "dev"  # the image tag / git sha, baked in at build time (APP_VERSION)
    # Swagger UI, ReDoc and /openapi.json. Empty: on outside production, off in production;
    # true / false force them on / off (e.g. true for a live demo, then back to empty).
    api_docs_enabled: bool | None = None
    # Database connections per process (API and each Celery process). Under overload a request
    # waits db_pool_timeout seconds for a connection, then gets 503 + Retry-After (not a 500).
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout: float = 10
    # API keys
    api_key_last_used_interval_seconds: int = 60  # last_used_at is written at most this often
    # Data-quality gate (B5, docs/data-quality.md): checked every minute for these instruments
    data_quality_enabled: bool = True
    data_quality_instruments: str = "fxpro:XAU/USD"  # comma list of source:symbol
    data_quality_max_lag_seconds: int = 120  # watermark lag allowed while the market is open
    data_quality_max_missing_pct: float = 1.0  # missing 1m bars over the lookback window
    data_quality_spike_pct: float = 2.0  # largest 1m close-to-close move on the evaluated bar
    # an instrument flapping between ok and degraded alerts the admins at most once per this
    # (the state in /health/data still changes at once)
    data_quality_alert_cooldown_seconds: int = 1800
    # Economic calendar (B6, docs/economic-calendar.md): the ForexFactory weekly JSON, fetched
    # at most once per interval (one request), with a back-off after a 429/403
    calendar_enabled: bool = True
    calendar_ff_url: str = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
    calendar_fetch_interval_minutes: int = 240
    calendar_fetch_timeout_seconds: float = 15.0  # whole request
    calendar_fetch_max_bytes: int = 2 * 1024 * 1024
    calendar_backoff_hours: float = 6.0  # no request at all for this long after a 429/403
    calendar_currencies: str = "USD"  # default filter of reads and of for_evaluate (comma list)
    # cTrader Open API live feed (B1, docs/ctrader-feed.md): the feed-ctrader service idles
    # until enabled AND an account is linked (GET /admin/feeds/ctrader/connect)
    ctrader_enabled: bool = False
    ctrader_env: str = "demo"  # demo | live: the host the account belongs to
    ctrader_account_id: int | None = None  # empty: the account chosen when linking
    ctrader_symbol: str = "XAUUSD"  # the broker's symbol name
    ctrader_instrument: str = "fxpro:XAU/USD"  # source:symbol of the instrument the bars go to
    ctrader_close_grace_seconds: float = 3.0  # a bar without a next tick closes this late
    ctrader_backfill_max_days: int = 7  # gap filled on start and after a reconnect
    # the Open API application (written by the deploy from GitHub secrets; never in git)
    ctrader_client_id: str = ""
    ctrader_client_secret: str = ""
    # development and CI only: the mock server (tools/fake_ctrader); empty: the official host
    ctrader_ws_url: str = ""
    # TRIAD (docs/triad.md): the MT5 gold engine on the VPS pushes its events to
    # POST /triad/events. Off: that route answers 503 (the reads keep working)
    triad_enabled: bool = False
    # GOLD APEX v5.06+ live platform vertical (/api/v1/apex/*): isolated alongside TRIAD.
    # The Windows VPS sidecar pushes events via X-API-Key (apex:write).
    apex_enabled: bool = True
    apex_require_subscription: bool = True
    apex_active_symbols: str = "XAUUSD"
    apex_push_per_minute: int = 120
    apex_heartbeat_stale_seconds: int = 180
    apex_ai_timeout_seconds: float = 15.0
    apex_explain_langs: str = "ar,en"
    # who reads the TRIAD setups and status (GET /triad/*): every logged-in user (true) or
    # admins only (false). The raw events (GET /admin/triad/events) are always admin-only
    triad_reads_for_all_users: bool = True
    # pushes per minute per key on POST /triad/events (on top of the key's normal limit)
    triad_push_per_minute: int = 60
    # a service whose last heartbeat is older than this is shown as stale
    triad_heartbeat_stale_seconds: int = 180
    # TRIAD explain (ai-service/triad/docs/TRIAD_EXPLAIN.md, triad-explain/0.1): after a gold
    # chart screenshot is aligned to our candles, the backend asks POST <url>/explain on the
    # TRIAD VPS for the engine's own reading. Empty URL or key: off, the levels engine answers.
    # The key (tx_...) is written by the deploy from the GitHub secret TRIAD_EXPLAIN_KEY; it is
    # not the push key. TRIAD runs one request at a time: 20 s timeout, at most 10 a minute.
    triad_explain_url: str = ""
    triad_explain_key: SecretStr = SecretStr("")
    triad_explain_timeout_seconds: float = 20
    triad_explain_per_minute: int = 10
    # TRIAD's /explain uses a self-signed certificate: the PEM file to trust for it, and nothing
    # else (pinned; app/certs/triad_explain.pem, SHA-256 B5:52:32:...:E1:CA). Empty: the system
    # CAs. TLS verification is never turned off.
    triad_explain_ca_file: str = ""
    # the plain-text explanation under TRIAD's reading: the language model's budget (OpenRouter,
    # then Gemini; Yazan: up to a minute); 0 or a miss: a fixed template writes it. Nginx and the
    # clients wait up to 150 s for a chart analysis because of it (vision 45 + TRIAD 20 + 60)
    triad_explain_text_timeout_seconds: float = 60
    # Chart image analysis (Y14, docs/chart-analysis.md) with Gemini. GEMINI_API_KEY is written
    # by the deploy from the GitHub secret (never in git); empty: the feature is off (503) and
    # the rest of the platform is unaffected
    gemini_api_key: str = ""
    chart_analysis_enabled: bool = True
    chart_vision_model: str = "gemini-3.6-flash"
    chart_vision_timeout_seconds: float = 45
    chart_image_max_bytes: int = 5_242_880  # 5 MB (Nginx allows 6m on this route)
    # analyses per user per UTC day, by role (a duplicate within 24 h is free)
    chart_analysis_daily_limit_trader: int = 5
    chart_analysis_daily_limit_analyst: int = 20
    chart_analysis_daily_limit_expert: int = 20
    chart_analysis_daily_limit_admin: int = 100
    # analyses in flight per API worker (memory: measured in docs/chart-analysis.md); more wait
    # up to 10 s for a slot, then 503 busy
    chart_analysis_max_concurrent: int = 1
    # development and load tests only: a fake Gemini server; empty: Google's official host
    chart_vision_base_url: str = ""
    # The chart reader (chart-reader container, CV-5): when the platform has no candles for the
    # chart, support and resistance come from the image's pixels instead of the vision model.
    # Off by default; turn on only after the v4 model is in /opt/trading/models/chart-reader-v4
    chart_reader_enabled: bool = False
    chart_reader_url: str = "http://chart-reader:8004"
    chart_reader_timeout_seconds: float = 10.0
    # Trader report evaluation (docs/ai-contract.md#15-trader-report-evaluation): an MT5 History
    # Report forwarded as it is to ai-service's /v1/trader/evaluate and its gzip JSON answer
    # passed back. Stateless: nothing is stored. One attempt (a second only when the connection
    # could not be opened); max bytes = the file, plus 64 KB of multipart overhead on top
    trader_evaluate_enabled: bool = True
    ai_trader_timeout_seconds: float = 90
    trader_report_max_bytes: int = 20_000_000
    trader_max_concurrent: int = 2  # per API worker (each holds the report in memory); more: 429
    # WhatsApp OTP codes via LightOTP (docs/otp.md, https://lightotp.com/en/docs/otp-messages).
    # LIGHTOTP_TOKEN is the API key from the LightOTP dashboard, sent as X-Api-Key (server .env
    # or the GitHub secret of the same name, never in git); empty: phone verification and
    # OTP login answer 503 and the rest of the platform is unaffected
    lightotp_token: str = ""
    lightotp_base_url: str = "https://api.lightotp.com"
    lightotp_timeout_seconds: float = 15
    # BCP-47 language of the WhatsApp template; empty: the LightOTP account's default
    lightotp_language: str = "ar"
    otp_length: int = 5  # digits (the mobile app's code field has 5 boxes)
    otp_ttl_seconds: int = 300  # a code expires after this
    otp_max_attempts: int = 5  # wrong codes before the challenge is dropped
    otp_resend_seconds: int = 60  # wait before another code to the same phone
    otp_phone_per_hour: int = 5  # codes sent to one phone per hour (all purposes)
    auth_otp_ip_per_minute: int = 5  # /auth/otp/request and /users/me/phone per client IP
    # Comments on news articles (docs/news-comments.md); the hourly cap is comments_per_hour
    news_comments_enabled: bool = True
    # AI assistant chat (docs/ai-chat.md): Gemini text answers with the platform's market
    # context. Uses GEMINI_API_KEY; empty key: 503 not_configured
    ai_chat_enabled: bool = True
    ai_chat_model: str = ""  # empty: CHART_VISION_MODEL
    ai_chat_timeout_seconds: float = 40
    ai_chat_max_output_tokens: int = 1200
    # questions per user per UTC day, by role
    ai_chat_daily_limit_trader: int = 30
    ai_chat_daily_limit_analyst: int = 100
    ai_chat_daily_limit_expert: int = 100
    ai_chat_daily_limit_admin: int = 300
    ai_chat_cost: int = 3  # rate-limit cost of POST /ai/chat
    # The model provider of the assistant chat and the chart analysis (docs/ai-providers.md):
    # "gemini" (default) or "hosted", an open-weight model behind an OpenAI-compatible API
    # (OpenRouter, ...). With hosted, a failed, rate-limited or slow call falls back to Gemini
    # when GEMINI_API_KEY is set; without a key, the hosted model alone answers. LLM_API_KEY
    # belongs only in the server .env, never in git
    ai_llm_provider: str = "gemini"
    llm_base_url: str = ""
    llm_api_key: str = ""  # one key, or several separated by commas: tried in order
    # how long a key that answered 429/401/402/403 is skipped before it is tried again
    llm_key_rest_seconds: int = 600
    llm_model: str = ""  # one model, or several separated by commas (OpenRouter fallback order)
    # how a JSON answer (the chart analysis) is asked for: json_schema | json_object | none
    llm_response_format: str = "json_schema"
    # thinking of reasoning models (OpenRouter's "reasoning" field): off (default, fastest),
    # low | medium | high, or default (the field is not sent, e.g. for a non-OpenRouter API)
    llm_reasoning: str = "off"
    # the smallest max_tokens sent: thinking counts against it, and a cut answer is "too_long"
    llm_min_output_tokens: int = 4096
    # the share of each feature's budget (AI_CHAT_ / CHART_VISION_TIMEOUT_SECONDS) the hosted
    # model may use when Gemini can take over; the rest is left for the fallback
    llm_chat_timeout_seconds: float = 25
    llm_chart_timeout_seconds: float = 30
    # Paper trading (docs/paper-trading.md): simulated orders on live prices, no real money
    paper_trading_enabled: bool = True
    paper_initial_balance: float = 10_000.0  # USD, for a new or reset account
    paper_default_leverage: int = 100
    paper_max_leverage: int = 500
    # a market order needs a 1m candle at most this old (the market is closed otherwise)
    paper_max_price_age_minutes: int = 15
    paper_max_open_positions: int = 50
    paper_max_pending_orders: int = 50
    # Trading coach simulator (docs/coach-simulator.md): historical gold scenarios replayed bar by
    # bar on a virtual account, scored by rules, with an AI report. Off until the scenario bars
    # are imported on the server (python -m app.cli sim-import).
    sim_coach_enabled: bool = False
    sim_max_active_sessions: int = 3  # per user; the oldest active one must be finished first
    sim_report_timeout_seconds: float = 40  # hosted model, then Gemini, then the template

    @field_validator("api_docs_enabled", "ctrader_account_id", mode="before")
    @classmethod
    def _empty_is_auto(cls, value: object) -> object:
        # the deploy appends new keys to the server .env as `KEY=` (empty): that means automatic
        return None if isinstance(value, str) and not value.strip() else value

    @model_validator(mode="after")
    def _check_production_secret(self) -> "Settings":
        if self.environment == "production" and (
            self.jwt_secret in INSECURE_JWT_SECRETS or len(self.jwt_secret) < MIN_JWT_SECRET_LENGTH
        ):
            raise ValueError(
                "JWT_SECRET is insecure: in production it must not be 'change-me' and must be "
                f"at least {MIN_JWT_SECRET_LENGTH} characters long. "
                'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        if "*" in self.cors_origin_list:
            # the API allows credentials: a wildcard would let any site call it as the user
            raise ValueError("CORS_ORIGINS must list the web app origins, not '*'")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def tier_limit(self, role: str) -> int:
        """Requests per minute of a role (``trader``, ``analyst``, ``expert``, ``admin``)."""
        return getattr(self, f"rate_limit_{role}")

    def workspace_limit(self, role: str) -> int:
        return getattr(self, f"workspace_limit_{role}")

    def custom_strategy_limit(self, role: str) -> int:
        return getattr(self, f"custom_strategy_limit_{role}")

    @property
    def demo_tools_enabled(self) -> bool:
        """The admin fast-forward of subscriptions: on outside production, or when asked."""
        return self.environment != "production" or self.payment_demo_tools

    @property
    def docs_enabled(self) -> bool:
        """Serve Swagger UI, ReDoc and /openapi.json: API_DOCS_ENABLED when set, otherwise only
        outside production (the public contract is the committed docs/api/openapi.json)."""
        if self.api_docs_enabled is not None:
            return self.api_docs_enabled
        return self.environment != "production"

    def price_alert_limit(self, role: str) -> int:
        return getattr(self, f"price_alert_limit_{role}")

    @property
    def data_quality_instrument_list(self) -> list[tuple[str, str]]:
        """``(source, symbol)`` of DATA_QUALITY_INSTRUMENTS (entries without ``:`` are
        ignored), normalised like stored instruments."""
        return _pairs(self.data_quality_instruments)

    @property
    def ai_explain_lang_list(self) -> list[str]:
        return [x.strip() for x in self.ai_explain_langs.split(",") if x.strip() in ("ar", "en")]

    @property
    def ai_bar_counts(self) -> dict[str, int]:
        """Bars per timeframe in an evaluate request, oldest first (0 leaves it out)."""
        counts = {
            "15m": self.ai_bars_15m,
            "1h": self.ai_bars_1h,
            "4h": self.ai_bars_4h,
            "1d": self.ai_bars_1d,
        }
        return {tf: n for tf, n in counts.items() if n > 0}

    @property
    def ai_evaluate_instrument_list(self) -> list[tuple[str, str]]:
        """``(source, symbol)`` of AI_EVALUATE_INSTRUMENTS, normalised like stored ones."""
        return _pairs(self.ai_evaluate_instruments)

    def ai_profile_bar_counts(self, profile: str) -> dict[str, int]:
        """Bars per timeframe of a profile's requests: ``gold_levels`` from
        AI_GOLD_LEVELS_BARS, every other profile from AI_BARS_* (0 leaves a timeframe out)."""
        if profile == GOLD_LEVELS:
            return _counts(self.ai_gold_levels_bars)
        return self.ai_bar_counts

    def ai_profile_instrument_list(self, profile: str) -> list[tuple[str, str]]:
        """``(source, symbol)`` a profile is evaluated on."""
        if profile == GOLD_LEVELS:
            return _pairs(self.ai_gold_levels_instruments)
        return self.ai_evaluate_instrument_list

    @property
    def ai_profile_list(self) -> list[str]:
        out = []
        for item in self.ai_profiles.split(","):
            name = item.strip().lower()
            if name and name not in out:
                out.append(name)
        return out

    @property
    def ctrader_instrument_key(self) -> tuple[str, str] | None:
        """``(source, SYMBOL)`` of CTRADER_INSTRUMENT (None when malformed)."""
        pairs = _pairs(self.ctrader_instrument)
        return pairs[0] if pairs else None

    @property
    def calendar_currency_list(self) -> list[str]:
        out = []
        for item in self.calendar_currencies.split(","):
            code = item.strip().upper()
            if code and code not in out:
                out.append(code)
        return out

    @property
    def post_role_set(self) -> frozenset[str]:
        return frozenset(r.strip() for r in self.post_roles.split(",") if r.strip())

    @property
    def apex_active_symbol_list(self) -> list[str]:
        out = []
        for item in self.apex_active_symbols.split(","):
            sym = item.strip().upper().replace("/", "")
            if sym and sym not in out:
                out.append(sym)
        return out or ["XAUUSD"]

    def backtest_quota(self, role: str) -> tuple[int, int]:
        """(concurrent queued + running, per UTC day; 0 = unlimited)."""
        return getattr(self, f"backtest_concurrent_{role}"), getattr(self, f"backtest_daily_{role}")


GOLD_LEVELS = "gold_levels"
_KNOWN_TIMEFRAMES = ("1m", "5m", "15m", "30m", "1h", "4h", "1d")


def _counts(value: str) -> dict[str, int]:
    """``5m:3000,1h:500`` -> ``{"5m": 3000, "1h": 500}`` (unknown timeframes, malformed and
    non-positive counts are ignored), smallest timeframe first."""
    out: dict[str, int] = {}
    for item in value.split(","):
        tf, sep, count = item.strip().partition(":")
        tf = tf.strip().lower()
        if not sep or tf not in _KNOWN_TIMEFRAMES:
            continue
        try:
            n = int(count.strip())
        except ValueError:
            continue
        if n > 0:
            out[tf] = n
    return {tf: out[tf] for tf in _KNOWN_TIMEFRAMES if tf in out}


def _pairs(value: str) -> list[tuple[str, str]]:
    """``source:symbol`` comma list -> ``(source, SYMBOL)`` pairs (entries without ``:`` are
    ignored, duplicates dropped)."""
    out = []
    for item in value.split(","):
        source, sep, symbol = item.strip().partition(":")
        if sep and source.strip() and symbol.strip():
            pair = (source.strip().lower(), symbol.strip().upper())
            if pair not in out:
                out.append(pair)
    return out


@lru_cache
def get_settings() -> Settings:
    return Settings()
