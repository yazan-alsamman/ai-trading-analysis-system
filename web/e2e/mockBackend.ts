import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { Page, Route, WebSocketRoute } from '@playwright/test';

/**
 * A stand-in for the FastAPI backend in browser tests of VITE_DATA_SOURCE=api.
 *
 * Response bodies are the backend's RECORDED responses (docs/postman/tools/
 * examples.json); instruments are the backend's seed list
 * (backend/app/services/seed_service.py). Auth behaves like the real service:
 * only issued access tokens are accepted, refresh tokens rotate, and a used
 * refresh token is rejected. Any request the backend does not offer gets 404
 * and is recorded in `unexpected`, so the client cannot silently call
 * endpoints that do not exist.
 *
 * This is not a substitute for a run against the live stack: it verifies the
 * client against the contract, not the server's behaviour.
 */
type Recorded = Record<string, { body: string }[]>;
const examples = JSON.parse(readFileSync(resolve(process.cwd(), '../docs/postman/tools/examples.json'), 'utf8')) as Recorded;
const rec = (name: string): Record<string, unknown> => JSON.parse(examples[name]?.[0]?.body ?? '{}') as Record<string, unknown>;
/** A recorded body as-is (lists stay arrays). */
const recRaw = (name: string): unknown => JSON.parse(examples[name]?.[0]?.body ?? 'null') as unknown;
/** The recorded response with a given status code (e.g. the 409 of a stale workspace version). */
const recVariant = (name: string, code: number): Record<string, unknown> =>
  JSON.parse(examples[name]?.find((e) => (e as { code?: number }).code === code)?.body ?? '{}') as Record<string, unknown>;

const RECORDED_SIGNAL = (JSON.parse(readFileSync(resolve(process.cwd(), 'src/services/api/__fixtures__/recorded-signal.json'), 'utf8')) as { signal: Record<string, unknown> }).signal;
const BACKTEST_ID = String(rec('backtests_get').id);
export const AI_SETUP_ID = String(rec('ai_setup_size').setup_id);
/** The recorded share slug (changes whenever the examples are re-captured). */
export const SHARE_SLUG = String(rec('ws_share').share_slug);

/** An `ai_setup` notification as the backend builds it (app/ai/alerts.py::_base_data); v1: no probability, EV or grade. */
function aiSetupNotification(nowMs: number) {
  const at = new Date(nowMs - 10 * 60_000).toISOString();
  return {
    id: '5b0f4a43-6f3e-4a8e-9a0c-1f2e3d4c5b6a',
    type: 'ai_setup',
    title: 'BUY setup XAU/USD: entry 2,400.00',
    body: 'Entry 2,400.00 · stop 2,395.00 · target 2,410.00',
    severity: 'warning',
    created_at: at,
    read_at: null,
    data: {
      setup_id: AI_SETUP_ID,
      state: 'ARMED',
      transition: { from: 'DEVELOPING', to: 'ARMED', at, reason: 'entry conditions met', realized_r: null },
      direction: 'buy',
      instrument: { id: 'i-xau', symbol: 'XAU/USD', source: 'twelvedata', price_precision: 2, quantity_precision: 2 },
      profile: 'intraday',
      entry: 2400,
      sl: 2395,
      tp: 2410,
      r_multiple: 2,
      probability: null,
      ev_r: null,
      grade: null,
      valid_until: new Date(nowMs + 50 * 60_000).toISOString(),
      reason: 'entry conditions met',
      realized_r: null,
      late: false,
    },
  };
}
const ID = '[^/]+';
/**
 * Endpoints answered with the backend's recorded success response (method, path, recording, status).
 * 204 rows send no body, like the server.
 */
const RECORDED_ROUTES: [string, RegExp, string, number][] = (
  [
    ['GET', '/me/price-alerts/history', 'alerts_history', 200],
    ['DELETE', `/me/notifications/${ID}`, '', 204],
    ['GET', '/me/notification-preferences', 'notif_prefs_get', 200],
    ['PUT', '/me/notification-preferences', 'notif_prefs_put', 200],
    ['GET', '/me/notifications/channels', 'notif_channels', 200],
    ['POST', '/me/notifications/test', 'notif_test', 200],
    ['POST', '/me/notifications/telegram/link', 'notif_telegram_link', 200],
    ['DELETE', '/me/notifications/telegram', '', 204],
    ['GET', '/strategies', 'strategies_catalog', 200],
    ['POST', `/strategies/${ID}/preview`, 'strategies_preview', 200],
    ['GET', '/me/strategies', 'me_strategies_list', 200],
    ['POST', '/me/strategies', 'me_strategies_create', 201],
    ['PATCH', `/me/strategies/${ID}`, 'me_strategies_update', 200],
    ['DELETE', `/me/strategies/${ID}`, '', 204],
    ['GET', '/me/signal-plans', 'risk_signal_plans', 200],
    ['GET', '/me/custom-strategies', 'custom_list', 200],
    ['POST', '/me/custom-strategies', 'custom_create', 201],
    ['POST', `/me/custom-strategies/${ID}/clone`, 'custom_clone', 201],
    ['GET', `/me/custom-strategies/${ID}`, 'custom_get', 200],
    ['PUT', `/me/custom-strategies/${ID}`, 'custom_replace', 200],
    ['PATCH', `/me/custom-strategies/${ID}`, 'custom_update', 200],
    ['DELETE', `/me/custom-strategies/${ID}`, '', 204],
    ['GET', '/custom-strategies/schema', 'custom_schema', 200],
    ['POST', '/custom-strategies/validate', 'custom_validate', 200],
    ['GET', '/custom-strategies/public', 'custom_public', 200],
    ['POST', `/custom-strategies/public/${ID}/clone`, 'custom_public_clone', 201],
    ['GET', '/backtests', 'backtests_list', 200],
    ['POST', '/backtests', 'backtests_create', 202],
    ['POST', '/backtests/compare', 'backtests_compare', 200],
    ['GET', `/backtests/${ID}/trades`, 'backtests_trades', 200],
    ['GET', `/backtests/${ID}`, 'backtests_get', 200],
    ['DELETE', `/backtests/${ID}`, '', 204],
    ['GET', '/me/workspaces', 'ws_list', 200],
    ['POST', '/me/workspaces', 'ws_create', 201],
    ['POST', `/me/workspaces/${ID}/duplicate`, 'ws_duplicate', 201],
    ['PATCH', `/me/workspaces/${ID}`, 'ws_update', 200],
    ['DELETE', `/me/workspaces/${ID}`, '', 204],
    ['POST', `/posts/${ID}/like`, 'posts_like', 200],
    ['DELETE', `/posts/${ID}/like`, 'posts_unlike', 200],
    ['PATCH', `/posts/${ID}`, 'posts_update', 200],
    ['DELETE', `/posts/${ID}`, '', 204],
    ['POST', `/posts/${ID}/comments`, 'comments_create', 201],
    ['PATCH', `/comments/${ID}`, 'comments_update', 200],
    ['DELETE', `/comments/${ID}`, '', 204],
    ['POST', '/reports', 'reports_create', 201],
    ['GET', `/users/${ID}/profile`, 'users_profile', 200],
    ['POST', `/users/${ID}/follow`, 'users_follow', 200],
    ['DELETE', `/users/${ID}/follow`, 'users_unfollow', 200],
    ['GET', '/me/following', 'me_following', 200],
    ['GET', '/me/followers', 'me_followers', 200],
    ['GET', `/experts/${ID}/signals`, 'experts_signals', 200],
    ['GET', `/experts/${ID}`, 'experts_get', 200],
    ['POST', '/subscriptions/checkout', 'subs_checkout', 201],
    ['GET', '/me/subscriptions', 'subs_mine', 200],
    ['POST', `/me/subscriptions/${ID}/cancel`, 'subs_cancel', 200],
    ['POST', `/me/subscriptions/${ID}/resume`, 'subs_resume', 200],
    ['GET', '/me/api-keys/scopes', 'keys_scopes', 200],
    ['GET', '/me/api-keys', 'keys_list', 200],
    ['POST', '/me/api-keys', 'keys_create', 201],
    ['GET', `/me/api-keys/${ID}/usage`, 'keys_usage', 200],
    ['PATCH', `/me/api-keys/${ID}`, 'keys_update', 200],
    ['DELETE', `/me/api-keys/${ID}`, '', 204],
    ['GET', '/conversations', 'chat_list', 200],
    ['GET', `/conversations/${ID}`, 'chat_get', 200],
    ['GET', `/ai/setups/${ID}/size`, 'ai_setup_size', 200],
    ['GET', `/ai/setups/${ID}/explanation`, 'ai_setup_explanation', 200],
    ['POST', `/ai/setups/${ID}/take`, 'ai_setup_take', 201],
    ['DELETE', `/ai/setups/${ID}/take`, '', 204],
    ['GET', '/me/ai/trades', 'ai_trades', 200],
    ['GET', '/calendar/events', 'calendar_events', 200],
    ['GET', '/health/ready', 'health_ready', 200],
    ['GET', '/me/expert-profile', 'expert_profile_get', 200],
    ['PUT', '/me/expert-profile', 'expert_profile_put', 200],
    ['GET', '/me/plans', 'plans_list', 200],
    ['POST', '/me/plans', 'plans_create', 201],
    ['PATCH', `/me/plans/${ID}`, 'plans_update', 200],
    ['DELETE', `/me/plans/${ID}`, '', 204],
    ['GET', '/me/earnings', 'experts_earnings', 200],
    ['PUT', '/me/workspaces/order', 'ws_reorder', 200],
    ['POST', `/me/workspaces/${ID}/share`, 'ws_share', 200],
    ['DELETE', `/me/workspaces/${ID}/share`, 'ws_unshare', 200],
    ['GET', `/workspaces/shared/${ID}`, 'ws_shared_get', 200],
    ['POST', `/workspaces/shared/${ID}/import`, 'ws_shared_import', 201],
    ['POST', `/conversations/${ID}/block`, 'chat_block', 200],
    ['POST', `/conversations/${ID}/unblock`, 'chat_unblock', 200],
    ['PATCH', `/messages/${ID}`, 'chat_edit', 200],
    ['DELETE', `/messages/${ID}`, '', 204],
    ['GET', '/news/sentiment', 'news_sentiment', 200],
    ['GET', '/news/sources', 'news_sources', 200],
    ['GET', `/news/${ID}`, 'news_get', 200],
    ['GET', '/indicators', 'indicators_catalog', 200],
    ['POST', `/market/instruments/${ID}/indicators`, 'indicators_compute', 200],
    ['GET', '/risk/schema', 'risk_schema', 200],
    ['GET', '/me/devices', 'notif_devices', 200],
    ['DELETE', `/me/devices/${ID}`, '', 204],
    ['POST', '/ingest/news', 'news_ingest', 200],
    ['POST', '/ingest/news/sentiment', 'news_ingest_sentiment', 200],
    ['GET', '/admin/system/status', 'admin_system_status', 200],
    ['GET', '/admin/realtime/stats', 'admin_realtime', 200],
    ['GET', '/admin/rate-limits/stats', 'admin_rate_limits', 200],
    ['GET', '/admin/notifications/stats', 'admin_notif_stats', 200],
    ['POST', '/admin/notifications/broadcast', 'admin_notif_broadcast', 202],
    ['GET', '/admin/payments/stats', 'admin_payment_stats', 200],
    ['GET', '/admin/users', 'admin_users', 200],
    ['PATCH', `/admin/users/${ID}/role`, 'admin_user_role', 200],
    ['PATCH', `/admin/users/${ID}/status`, 'admin_user_status', 200],
    ['GET', '/admin/reports', 'admin_reports', 200],
    ['POST', `/admin/reports/${ID}/resolve`, 'admin_report_resolve', 200],
    ['GET', '/admin/conversations', 'admin_conversations', 200],
    ['GET', '/admin/subscriptions', 'admin_subscriptions', 200],
    ['POST', `/admin/invoices/${ID}/refund`, 'admin_refund', 200],
    ['POST', `/admin/subscriptions/${ID}/fast-forward`, 'admin_fast_forward', 200],
    ['GET', '/admin/api-keys', 'admin_keys', 200],
    ['DELETE', `/admin/api-keys/${ID}`, '', 204],
    ['PATCH', `/admin/news/sources/${ID}`, 'admin_news_source', 200],
    ['POST', '/admin/calendar/refresh', 'admin_calendar_refresh', 200],
    ['POST', '/admin/calendar/import', 'admin_calendar_import', 200],
    ['POST', '/admin/instruments', 'admin_instrument_create', 201],
    ['PATCH', `/admin/instruments/${ID}`, 'admin_instrument_update', 200],
    ['POST', `/admin/instruments/${ID}/candles`, 'admin_candles_upsert', 200],
    ['GET', '/admin/feeds/ctrader', 'admin_feed_status', 200],
    ['PATCH', '/admin/feeds/ctrader', 'admin_feed_account', 200],
    ['GET', '/admin/feeds/ctrader/connect', 'admin_feed_connect', 200],
    ['POST', '/admin/feeds/ctrader/code', 'admin_feed_code', 200],
    ['POST', '/admin/feeds/ctrader/backfill', 'admin_feed_backfill', 202],
    ['GET', '/admin/ai/setups', 'admin_ai_setups', 200],
    ['GET', `/admin/ai/setups/${ID}`, 'admin_ai_setup', 200],
    ['GET', '/admin/ai/outbox', 'admin_ai_outbox', 200],
    ['POST', `/admin/ai/outbox/${ID}/retry`, 'admin_ai_outbox_retry', 200],
    ['GET', '/admin/ai/models', 'admin_ai_models', 200],
    ['POST', '/admin/ai/models', 'admin_ai_model_register', 200],
    ['POST', `/admin/ai/models/${ID}/activate`, 'admin_ai_model_activate', 200],
    ['GET', `/calendar/events/${ID}/history`, 'calendar_event_history', 200],
    ['POST', '/ai/chat', 'ai_chat_ask', 200],
    ['GET', '/ai/chat/quota', 'ai_chat_quota', 200],
    ['GET', '/ai/volatility/today', 'ai_volatility_today', 200],
    ['GET', '/me/recommendations', 'me_recommendations', 200],
    ['GET', '/analysis/chart-image/quota', 'chart_analysis_quota', 200],
    ['GET', '/analysis/chart-image', 'chart_analysis_history', 200],
    ['POST', '/analysis/chart-image', 'chart_analysis_create', 200],
    ['POST', '/news/sentiment/classify', 'news_classify', 200],
  ] as const
).map(([m, p, name, status]) => [m, new RegExp(`^${p}$`), name, status]);

const TRIAD_ADVISORY = 'TRIAD forward test on a demo account. Advisory only, not financial advice: results are not guaranteed and past R does not predict future R.';

/** A TRIAD setup as `GET /triad/setups/*` sends it (TriadSetupRead), with the SHAP `why` TRIAD pushes. */
function triadSetup(state: 'open' | 'closed', nowMs: number) {
  const at = new Date(nowMs - 3_600_000).toISOString();
  const why = {
    schema: 'triad-why/0.1',
    output: 'expected_net_R',
    score_unit: 'expected net R',
    score: 0.495,
    threshold: 0.463,
    factors: [
      { feature: 'prev_day_ret', value: -0.1, shap: 0.217, effect: 'for', top: true, meaning: 'yesterday’s move ÷ daily ATR (trade-relative)' },
      { feature: 'side', value: 1, value_text: 'buy', shap: -0.05, effect: 'against', top: true, meaning: 'trade direction (+1 buy, -1 sell)' },
      { feature: 'rng_15', value: 0.41, shap: 0.001, effect: 'for', top: false },
    ],
  };
  return {
    advisory: TRIAD_ADVISORY,
    setup_id: `triad-trend-${state}`,
    brain: 'TREND',
    symbol: 'XAUUSD',
    magic: 550005,
    state,
    expired: false,
    signal_ts: at,
    signal: { side: 'buy', ref_price: 4084.15, sl_dist: 9.8, score: 0.495, threshold: 0.463, why },
    skipped: null,
    opened_ts: at,
    opened: { ticket: 7, side: 'buy', lots: 0.1, entry_price: 4084.3 },
    closed_ts: state === 'closed' ? new Date(nowMs - 600_000).toISOString() : null,
    closed: state === 'closed' ? { ticket: 7, exit_price: 4097, exit_reason: 'tp', r: 1.3 } : null,
    first_ts: at,
    last_ts: at,
    events: state === 'closed' ? 3 : 2,
    result_source: state === 'closed' ? 'demo_account' : null,
    paper: null,
  };
}

export const INSTRUMENTS = [
  { symbol: 'XAU/USD', id: 'i-xau', market: 'commodity', base: 'XAU', quote: 'USD', pp: 2, price: 2400 },
  { symbol: 'EUR/USD', id: 'i-eur', market: 'forex', base: 'EUR', quote: 'USD', pp: 5, price: 1.08 },
  { symbol: 'GBP/USD', id: 'i-gbp', market: 'forex', base: 'GBP', quote: 'USD', pp: 5, price: 1.27 },
  { symbol: 'USD/JPY', id: 'i-jpy', market: 'forex', base: 'USD', quote: 'JPY', pp: 3, price: 150 },
  { symbol: 'BTC/USDT', id: 'i-btc', market: 'crypto', base: 'BTC', quote: 'USDT', pp: 2, price: 60000 },
];

const STEP: Record<string, number> = { '1m': 60, '5m': 300, '15m': 900, '1h': 3600, '4h': 14400, '1d': 86400 };

/** Deterministic candles ending at the last closed bar before `now`. */
function candles(price: number, tf: string, limit: number, nowSec: number) {
  const step = STEP[tf] ?? 3600;
  const end = Math.floor(nowSec / step) * step;
  const out = [];
  let p = price;
  for (let i = limit - 1; i >= 0; i--) {
    const open = p;
    const close = +(open * (1 + Math.sin(i / 3) * 0.0015)).toFixed(5);
    out.push({ time: end - i * step, open, high: Math.max(open, close) * 1.0006, low: Math.min(open, close) * 0.9994, close, volume: 100 + (i % 7) });
    p = close;
  }
  return out;
}

const iso = (ms: number) => new Date(ms).toISOString();

export interface MockBackend {
  calls: { method: string; path: string; body: unknown; auth: string | null }[];
  unexpected: string[];
  refreshCount: number;
  /** Make the next authenticated request see an expired access token. */
  expireAccessToken(): void;
  /** Revoke all refresh tokens (simulates reuse detection / server-side sign-out). */
  revokeRefreshTokens(): void;
  /** WebSocket messages the client sent. */
  wsSent: Record<string, unknown>[];
  ws: WebSocketRoute | null;
  /** Simulate a save of the test workspace from another device (the next PUT with the old version gets 409). */
  bumpWorkspaceVersion(): void;
}

export const USER = { id: '2b0ff791-1d77-4e0e-9ace-eb2cdce57724', email: 'trader@example.com', full_name: 'Sara Trader', role: 'trader', is_active: true, created_at: iso(0), updated_at: iso(0) };
export const PASSWORD = 'correct-pass1';

export async function mockBackend(page: Page, opts: { nowMs?: number; role?: string } = {}): Promise<MockBackend> {
  const role = opts.role ?? USER.role;
  const nowMs = opts.nowMs ?? Date.now();
  let seq = 1;
  const validAccess = new Set<string>();
  const validRefresh = new Set<string>();
  let fullName = USER.full_name;
  const issue = () => {
    const n = seq++;
    validAccess.add(`acc-${n}`);
    validRefresh.add(`ref-${n}`);
    return { access_token: `acc-${n}`, refresh_token: `ref-${n}`, token_type: 'bearer', expires_in: 1800 };
  };
  // A session already issued before the page loads (tests seed it into storage).
  validAccess.add('acc-0');
  validRefresh.add('ref-0');

  const state: MockBackend = {
    calls: [],
    unexpected: [],
    refreshCount: 0,
    wsSent: [],
    ws: null,
    bumpWorkspaceVersion: () => undefined,
    expireAccessToken: () => validAccess.clear(),
    revokeRefreshTokens: () => {
      validRefresh.clear();
      validAccess.clear();
    },
  };

  const reply = (route: Route, status: number, body?: unknown) =>
    route.fulfill({ status, contentType: 'application/json', headers: { 'x-request-id': `req-${state.calls.length}` }, body: body === undefined ? '' : JSON.stringify(body) });
  const page_ = (items: unknown[]) => ({ items, total: items.length, limit: 50, offset: 0 });
  /** The server version of the workspace edited in tests (bumped by `bumpWorkspaceVersion`, i.e. "another device"). */
  let workspaceVersion = Number(rec('ws_get').version ?? 1);
  let follows = [{ ...(recRaw('ai_follows') as Record<string, unknown>[])[0], instrument_id: 'i-xau', min_grade: null }] as Record<string, unknown>[];
  state.bumpWorkspaceVersion = () => {
    workspaceVersion += 1;
  };

  await page.route('**/api/v1/**', async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const path = url.pathname.replace(/^\/api\/v1/, '');
    const method = req.method();
    let body: unknown = null;
    try {
      body = req.postDataJSON() as unknown;
    } catch {
      body = req.postData();
    }
    const authHeader = (await req.allHeaders()).authorization ?? null;
    state.calls.push({ method, path, body, auth: authHeader });
    const b = (body ?? {}) as Record<string, unknown>;

    // --- public auth endpoints
    if (method === 'POST' && path === '/auth/login') return b.email === USER.email && b.password === PASSWORD ? reply(route, 200, issue()) : reply(route, 401, { detail: 'Incorrect email or password' });
    if (method === 'POST' && path === '/auth/refresh') {
      state.refreshCount++;
      const token = String(b.refresh_token ?? '');
      if (!validRefresh.has(token)) return reply(route, 401, { detail: 'Refresh token has been revoked' });
      validRefresh.delete(token); // rotation: one use only
      return reply(route, 200, issue());
    }

    if (method === 'GET' && path === '/health/data') return reply(route, 200, { status: 'ok', instruments: [] });
    // TRIAD reads (docs/triad.md): one open signal with its SHAP `why`, one closed demo trade
    if (method === 'GET' && path === '/triad/setups/open') return reply(route, 200, page_([triadSetup('open', nowMs)]));
    if (method === 'GET' && path === '/triad/setups/closed')
      return reply(route, 200, {
        ...page_([triadSetup('closed', nowMs)]),
        advisory: TRIAD_ADVISORY,
        summary: { trades: 1, wins: 1, losses: 0, total_r: 1.3, mean_r: 1.3, profit_usd: 83 },
      });

    // --- everything else needs a currently valid access token
    const token = authHeader?.replace(/^Bearer /, '') ?? '';
    if (!validAccess.has(token)) return reply(route, 401, { detail: 'Could not validate credentials' });

    if (method === 'POST' && path === '/auth/logout') {
      validRefresh.delete(String(b.refresh_token ?? ''));
      return reply(route, 204);
    }
    if (method === 'GET' && path === '/users/me') return reply(route, 200, { ...USER, role, full_name: fullName });
    if (method === 'PATCH' && path === '/users/me') {
      fullName = String(b.full_name ?? fullName);
      return reply(route, 200, { ...USER, full_name: fullName });
    }
    if (method === 'POST' && path === '/users/me/password') return b.current_password === PASSWORD ? reply(route, 204) : reply(route, 400, { detail: 'Current password is incorrect' });

    if (method === 'GET' && path === '/market/instruments')
      return reply(
        route,
        200,
        page_(INSTRUMENTS.map((i) => ({ id: i.id, symbol: i.symbol, source: i.market === 'crypto' ? 'binance' : 'twelvedata', market: i.market, base_asset: i.base, quote_asset: i.quote, price_precision: i.pp, quantity_precision: null, is_active: true, created_at: iso(0), updated_at: iso(0) }))),
      );
    const candleMatch = /^\/market\/instruments\/([^/]+)\/candles$/.exec(path);
    if (method === 'GET' && candleMatch) {
      const inst = INSTRUMENTS.find((i) => i.id === candleMatch[1]);
      if (!inst) return reply(route, 404, { detail: 'Instrument not found' });
      const tf = url.searchParams.get('timeframe') ?? '1h';
      const limit = Math.min(Number(url.searchParams.get('limit') ?? 500), 300);
      return reply(route, 200, { instrument_id: inst.id, timeframe: tf, candles: candles(inst.price, tf, limit, Math.floor(nowMs / 1000)) });
    }

    if (method === 'GET' && path === '/signals') {
      // The current recording may hold no signal (private-signal isolation, backend B12); then use one recorded earlier.
      const current = rec('signals_list').items as Record<string, unknown>[];
      const recorded = (current.length ? current : [RECORDED_SIGNAL, { ...RECORDED_SIGNAL, id: '0a7d6c1e-3f7b-4d55-9a51-1b2c3d4e5f60' }]).slice(0, 3);
      return reply(route, 200, page_(recorded.map((s, i) => ({ ...s, instrument_id: i === 0 ? 'i-xau' : 'i-btc', price: i === 0 ? 2398.4 : s.price }))));
    }

    // The signal engine (/apex): one open trade and one closed trade.
    const apexSetup = {
      advisory: 'x', setup_id: 'live_0', symbol: 'XAUUSD', pillar: 'P03_Round50_AI', pillar_title_en: 'Round $50 Level AI', pillar_title_ar: null, magic: 5103, direction: 'buy', state: 'open',
      locked: false, entry_price: 2398, initial_sl: 2373, current_sl: 2373, sl_dist: 25, tp_price: null, partial_tp1_price: 2428, multi_tp: null, percentile_score: 0.89, threshold: 0.72, conviction_mult: 1,
      sl_taper_applied: false, shap_why: null, explanation_ar: null, explanation_en: null, context: {}, updates: [], realized_r: null, net_pnl_usd: null, slippage_pts: null, exit_price: null, exit_reason: null,
      opened_at: iso(nowMs), closed_at: null, created_at: iso(nowMs), updated_at: iso(nowMs), personal_plan: null,
    };
    const apexSummary = { trades: 1, wins: 0, losses: 1, win_rate_pct: 0, profit_factor: null, total_r: -1, mean_r: -1, net_pnl_usd: -25 };
    if (method === 'GET' && path === '/apex/overview')
      return reply(route, 200, { enabled: true, advisory: 'x', engine_version: '5.06.0', active_symbols: ['XAUUSD'], entitled: true, subscription_required: true, heartbeat_stale: false, last_heartbeat_at: iso(nowMs), heartbeat_age_seconds: 5, last_event_at: iso(nowMs), open_setups_count: 1, closed_summary: apexSummary, onboarding_completed: true });
    if (method === 'GET' && path === '/apex/setups/open') return reply(route, 200, { advisory: 'x', entitled: true, subscription_required: true, ...page_([apexSetup]) });
    if (method === 'GET' && path === '/apex/setups/closed')
      return reply(route, 200, { advisory: 'x', summary: apexSummary, ...page_([{ ...apexSetup, setup_id: 'closed_0', state: 'closed', realized_r: -1, exit_price: 2373, exit_reason: 'sl', closed_at: iso(nowMs) }]) });
    if (method === 'GET' && path === '/apex/radar') return reply(route, 200, { symbol: 'XAUUSD', ts: iso(nowMs), close_price: 2400, data: { near_misses: [] } });
    if (method === 'GET' && path === '/ai/chat/suggestions') return reply(route, 200, { symbol: 'XAUUSD', language: 'ar', entitled: true, suggestions: [] });

    if (method === 'GET' && path === '/me/price-alerts') {
      const recorded = rec('alerts_list').items as Record<string, unknown>[];
      return reply(route, 200, page_(recorded.slice(0, 1).map((a) => ({ ...a, instrument: { id: 'i-xau', symbol: 'XAU/USD' }, condition: 'crosses_above', value: 2450 }))));
    }
    if (method === 'POST' && path === '/me/price-alerts') {
      const inst = INSTRUMENTS.find((i) => i.id === b.instrument_id);
      if (!inst) return reply(route, 404, { detail: 'Instrument not found' });
      return reply(route, 201, { id: 'alert-new', instrument: { id: inst.id, symbol: inst.symbol }, condition: b.condition, value: b.value, window_minutes: null, repeat: b.repeat, cooldown_minutes: null, note: b.note ?? null, is_active: true, last_triggered_at: null, trigger_count: 0, expires_at: null, created_at: iso(nowMs), updated_at: iso(nowMs), current_price: inst.price, would_trigger_now: false });
    }

    // The user's AI-setup history is their `ai_setup` notifications (none was recorded: built as alerts._base_data does).
    if (method === 'GET' && path === '/me/notifications' && url.searchParams.get('type') === 'ai_setup') return reply(route, 200, page_([aiSetupNotification(nowMs)]));
    if (method === 'GET' && path === '/me/notifications') return reply(route, 200, rec('notif_list'));
    // AI follows: the recorded responses, on the instrument the request names.
    if (method === 'GET' && path === '/me/ai/follows') return reply(route, 200, follows);
    const followMatch = /^\/me\/ai\/follows\/([^/]+)\/([^/]+)$/.exec(path);
    if (followMatch && method === 'PUT') {
      if (followMatch[2] !== 'intraday') return reply(route, 422, recVariant('ai_follow', 422));
      const f = { ...rec('ai_follow'), instrument_id: followMatch[1], profile: followMatch[2], min_grade: b.min_grade ?? null };
      follows = [f, ...follows.filter((x) => x.instrument_id !== f.instrument_id)];
      return reply(route, 200, f);
    }
    if (followMatch && method === 'DELETE') {
      follows = follows.filter((x) => x.instrument_id !== followMatch[1]);
      return reply(route, 204);
    }
    if (method === 'GET' && path === '/me/notifications/unread-count') return reply(route, 200, rec('notif_unread_count'));
    if (method === 'POST' && (path === '/me/notifications/read-all' || /^\/me\/notifications\/[^/]+\/read$/.test(path))) return reply(route, 204);

    if (method === 'GET' && path === '/news') return reply(route, 200, rec('news_list'));
    if (method === 'GET' && path === '/posts') return reply(route, 200, rec('posts_feed'));
    if (method === 'GET' && /^\/posts\/[^/]+\/comments$/.test(path)) return reply(route, 200, rec('comments_list'));
    if (method === 'GET' && path === '/experts') return reply(route, 200, rec('experts_list'));
    if (method === 'POST' && path === '/conversations') return reply(route, 200, rec('chat_open'));
    if (method === 'GET' && /^\/conversations\/[^/]+\/messages$/.test(path)) return reply(route, 200, rec('chat_history'));

    const trader = { style: 'intraday_balanced', tp_preference: 'balanced', risk_tolerance: 'medium', risk_pct: 0.5, daily_loss_limit_pct: 3, max_net_dir_risk_pct: 4.5, max_sl_pct_accept: 1.6, notify_mode: 'all', notify_open_updates: true, min_fit_score: 65, preferred_pillars: [], onboarding_completed: false, account_size: 10000, quote_currency: 'USDT', leverage: 100, is_micro_account: false, micro_graduation_pct: 100, updated_at: null };
    if (method === 'GET' && path === '/apex/trader-profile') return reply(route, 200, trader);
    if (method === 'PUT' && path === '/apex/trader-profile') return reply(route, 200, { ...trader, ...b });
    if (method === 'GET' && path === '/me/risk-profile') return reply(route, 200, rec('risk_profile_get'));
    if (method === 'PUT' && path === '/me/risk-profile') return reply(route, 200, { ...rec('risk_profile_get'), ...b });
    if (method === 'POST' && path === '/risk/position-size') return reply(route, 200, rec('risk_position_size'));

    // Workspaces: optimistic concurrency like the server (a stale version gets the recorded 409).
    if (method === 'PUT' && /^\/me\/workspaces\/[^/]+$/.test(path) && path !== '/me/workspaces/order') {
      if (b.version !== workspaceVersion) return reply(route, 409, { ...recVariant('ws_replace', 409), current_version: workspaceVersion });
      workspaceVersion += 1;
      return reply(route, 200, { ...rec('ws_replace'), version: workspaceVersion, state: b.state });
    }
    if (method === 'GET' && /^\/me\/workspaces\/[^/]+$/.test(path)) return reply(route, 200, { ...rec('ws_get'), version: workspaceVersion });
    if (method === 'GET' && path === '/backtests/' + BACKTEST_ID + '/trades.csv')
      return route.fulfill({ status: 200, contentType: 'text/csv', body: examples.backtests_trades_csv?.[0]?.body ?? '' });

    // Y16 prediction history: the recording filtered on source=ai (XAU/USD setups)
    if (method === 'GET' && path === '/predictions') {
      const all = (examples.predictions_list ?? []).map((e) => JSON.parse(e.body) as { items: { source: string; instrument_id: string }[] });
      const ai = all.find((p) => p.items.some((i) => i.source === 'ai')) ?? { items: [], total: 0 };
      return reply(route, 200, { ...ai, items: ai.items.map((i) => ({ ...i, instrument_id: 'i-xau' })) });
    }

    const recorded = RECORDED_ROUTES.find(([m, re]) => m === method && re.test(path));
    if (recorded) {
      const [, , name, status] = recorded;
      return status === 204 ? reply(route, 204) : reply(route, status, recRaw(name));
    }

    state.unexpected.push(`${method} ${path}`);
    return reply(route, 404, { detail: 'Not Found' });
  });

  // The market hub: a valid token is required; a subscription gets a snapshot then a live candle.
  await page.routeWebSocket('**/ws/market**', (ws) => {
    state.ws = ws;
    const token = new URL(ws.url()).searchParams.get('token') ?? '';
    if (!validAccess.has(token)) {
      void ws.close({ code: 4401, reason: 'invalid token' });
      return;
    }
    ws.onMessage((raw) => {
      const msg = JSON.parse(String(raw)) as Record<string, unknown>;
      state.wsSent.push(msg);
      if (msg.op === 'ping') ws.send(JSON.stringify({ type: 'pong' }));
      if (msg.op === 'subscribe' && msg.topic === 'ai_setups') ws.send(JSON.stringify({ type: 'subscribed', topic: `ai:setups:${String(msg.instrument_id)}` }));
      if (msg.op === 'subscribe' && msg.topic === 'candles') {
        const inst = INSTRUMENTS.find((i) => i.id === msg.instrument_id);
        const topic = `candles:${String(msg.instrument_id)}:${String(msg.timeframe)}`;
        if (!inst) return ws.send(JSON.stringify({ type: 'error', code: 'unknown_instrument', topic, message: 'instrument not found' }));
        const step = STEP[String(msg.timeframe)] ?? 60;
        const t = Math.floor(nowMs / 1000 / step) * step;
        ws.send(JSON.stringify({ type: 'subscribed', topic }));
        ws.send(JSON.stringify({ type: 'snapshot', topic, candle: { time: t, open: inst.price, high: inst.price, low: inst.price, close: inst.price, volume: 1 } }));
        ws.send(JSON.stringify({ type: 'candle', topic, instrument_id: inst.id, timeframe: msg.timeframe, candle: { time: t, open: inst.price, high: inst.price * 1.001, low: inst.price, close: inst.price * 1.0005, volume: 2 } }));
      }
    });
  });

  return state;
}

/** A session as the app stores it after sign-in (token issued by the mock as `acc-0`/`ref-0`). */
export async function seedSession(page: Page, over: { expiresInMs?: number; role?: string; lang?: 'en' | 'ar' } = {}): Promise<void> {
  const session = {
    user: { id: USER.id, name: USER.full_name, email: USER.email, role: over.role ?? USER.role },
    token: 'acc-0',
    refreshToken: 'ref-0',
    expiresAt: Date.now() + (over.expiresInMs ?? 30 * 60_000),
    isDemo: false,
  };
  await page.addInitScript(([s, lang]) => {
    if (!sessionStorage.getItem('e2e-seeded')) {
      localStorage.setItem('ata.session.v1', JSON.stringify(s));
      // The app opens in Arabic. Tests read English unless they ask for Arabic.
      localStorage.setItem('ata.signals.lang.v1', JSON.stringify(lang));
      sessionStorage.setItem('e2e-seeded', '1');
    }
  }, [session, over.lang ?? 'en'] as const);
}
