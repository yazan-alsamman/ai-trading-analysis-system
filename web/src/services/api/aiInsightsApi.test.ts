import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { EMPTY_CONTEXT, type AssistantMessage } from '@/domain/assistant';
import { computePredictionStats } from '@/domain/predictions';
import { apiAIInsightsService, apiAssistantService, apiPredictionService, toTriadChartReading } from './aiInsightsApi';
import { createHttpClient } from './http';

/**
 * The AI outputs wired into the web client (assistant, prediction history,
 * expected move, recommendations, chart analysis) against RECORDED responses
 * of the real backend (docs/postman/tools/examples.json).
 */
type Recorded = Record<string, { code: number; body: string }[]>;
const examples = JSON.parse(readFileSync(resolve(process.cwd(), '../docs/postman/tools/examples.json'), 'utf8')) as Recorded;
const recAll = (name: string, code = 200): unknown[] => {
  const list = (examples[name] ?? []).filter((x) => x.code === code).map((x) => JSON.parse(x.body) as unknown);
  if (list.length === 0) throw new Error(`No recorded example "${name}" ${code}`);
  return list;
};
const rec = (name: string, code = 200): unknown => recAll(name, code)[0];

function respond(status: number, payload: unknown) {
  return vi.fn().mockImplementation(() =>
    Promise.resolve(new Response(status === 204 ? null : JSON.stringify(payload), { status, headers: { 'content-type': 'application/json' } })),
  );
}
const http = () => createHttpClient({ baseUrl: 'http://api.test/api/v1', timeoutMs: 1000, getToken: () => 'tok', onUnauthorized: vi.fn() });
const lastUrl = (f: ReturnType<typeof vi.fn>) => new URL((f.mock.calls.at(-1) as [string])[0]);
const lastInit = (f: ReturnType<typeof vi.fn>) => (f.mock.calls.at(-1) as [string, RequestInit])[1];
const msg = (role: 'user' | 'assistant', content: string): AssistantMessage => ({ id: content, role, content, createdAt: 0 });
const GOLD_ID = '7f560b7c-da33-4814-8201-47dcb3134566';

afterEach(() => vi.unstubAllGlobals());

describe('assistant → POST /ai/chat', () => {
  it('sends the conversation, the language of the question and the instrument; shows the reply with its disclaimer', async () => {
    const f = respond(200, rec('ai_chat_ask'));
    vi.stubGlobal('fetch', f);
    const assistant = apiAssistantService(http(), () => Promise.resolve(GOLD_ID));
    expect(assistant.describe().provider).toBe('remote');
    const reply = await assistant.reply([msg('assistant', 'hello'), msg('user', 'ما الذي يحرك الذهب اليوم؟')], { ...EMPTY_CONTEXT, symbol: 'XAUUSD' });
    expect(lastUrl(f).pathname).toBe('/api/v1/ai/chat');
    const body = JSON.parse(String(lastInit(f).body)) as { messages: { role: string }[]; language: string; instrument_id: string };
    // a leading assistant turn is dropped: the backend wants the user to speak first
    expect(body.messages.map((m) => m.role)).toEqual(['user']);
    expect(body.language).toBe('ar');
    expect(body.instrument_id).toBe(GOLD_ID);
    const raw = rec('ai_chat_ask') as { reply: string; disclaimer: string };
    expect(reply.provider).toBe('remote');
    expect(reply.content).toContain(raw.reply);
    expect(reply.content).toContain(raw.disclaimer);
  });

  it('sends the signal and the price a question is about, and names the engine data the server used', async () => {
    const f = respond(200, {
      ...(rec('ai_chat_ask') as object),
      apex_context: { symbol: 'XAUUSD', entitled: true, open_setups_count: 2, near_misses_count: 1, what_if_price: 3652, triggered_pillars: [], focused_setup_id: 'live_0' },
    });
    vi.stubGlobal('fetch', f);
    const asked: AssistantMessage = { ...msg('user', 'What if?'), focus: { apexSetupId: 'live_0', whatIfPrice: 3652 } };
    const reply = await apiAssistantService(http(), () => Promise.resolve(GOLD_ID)).reply([asked], { ...EMPTY_CONTEXT, symbol: 'XAUUSD' });
    expect(JSON.parse(String(lastInit(f).body))).toMatchObject({ apex_setup_id: 'live_0', what_if_price: 3652 });
    expect(reply.contextUsed.slice(0, 4)).toEqual(['This signal', 'Open signals (2)', 'Signal radar', 'What-if at 3652']);
  });

  it('falls back to the rule-based answer when the model is unavailable (503)', async () => {
    vi.stubGlobal('fetch', respond(503, { detail: { code: 'not_configured', message: 'x' } }));
    const reply = await apiAssistantService(http(), () => Promise.resolve(null)).reply([msg('user', 'Explain reward-to-risk in simple terms')], EMPTY_CONTEXT);
    expect(reply.provider).toBe('demo-rules');
    expect(reply.content).toMatch(/unavailable right now/);
  });

  it('falls back when today’s quota is used up, and rethrows other errors', async () => {
    vi.stubGlobal('fetch', respond(429, { detail: { code: 'quota_exceeded', message: 'x' } }));
    const assistant = apiAssistantService(http(), () => Promise.resolve(null));
    const reply = await assistant.reply([msg('user', 'hi')], EMPTY_CONTEXT);
    expect(reply.provider).toBe('demo-rules');
    vi.stubGlobal('fetch', respond(422, { detail: { code: 'blocked', message: 'x' } }));
    await expect(assistant.reply([msg('user', 'hi')], EMPTY_CONTEXT)).rejects.toMatchObject({ kind: 'validation' });
  });
});

describe('prediction history → GET /predictions?source=ai', () => {
  it('maps AI setups and keeps a missing probability missing', async () => {
    // the recording filtered on source=ai (XAU/USD 15m setups)
    const body = recAll('predictions_list').find((b) => (b as { items: { source: string }[] }).items.some((i) => i.source === 'ai'));
    const f = respond(200, body);
    vi.stubGlobal('fetch', f);
    const records = await apiPredictionService(http()).listHistory();
    expect(lastUrl(f).searchParams.get('source')).toBe('ai');
    expect(records.length).toBe((body as { items: unknown[] }).items.length);
    for (const r of records) {
      expect(r).toMatchObject({ symbol: 'XAUUSD', timeframe: '15m', provenance: 'live' });
      expect(['long', 'short']).toContain(r.direction);
    }
    const stats = computePredictionStats(records.map((r) => ({ ...r, probability: null })));
    expect(stats.brierScore).toBeNull();
    expect(stats.calibration).toEqual([]);
  });
});

describe('AI insights', () => {
  it('expected move: every recorded answer parses (stored day and pending)', async () => {
    for (const body of recAll('ai_volatility_today')) {
      const f = respond(200, body);
      vi.stubGlobal('fetch', f);
      const v = await apiAIInsightsService(http()).volatilityToday(GOLD_ID);
      expect(lastUrl(f).searchParams.get('instrument_id')).toBe(GOLD_ID);
      expect(v.day).toMatch(/^\d{4}-\d{2}-\d{2}$/);
      if (v.status !== 'ok') expect(v.reason).not.toBeNull();
    }
  });

  it('recommendations keep the score and its reasons', async () => {
    vi.stubGlobal('fetch', respond(200, rec('me_recommendations')));
    const list = await apiAIInsightsService(http()).recommendations(10);
    const raw = rec('me_recommendations') as { score: number; score_reasons: string[] }[];
    expect(list.map((r) => r.score)).toEqual(raw.map((r) => r.score));
    expect(list.map((r) => r.scoreReasons)).toEqual(raw.map((r) => r.score_reasons));
  });

  it('chart analysis: multipart upload, history and quota', async () => {
    const f = respond(200, rec('chart_analysis_create'));
    vi.stubGlobal('fetch', f);
    const svc = apiAIInsightsService(http());
    const a = await svc.analyseChart({ image: new Blob(['x'], { type: 'image/png' }), fileName: 'c.png', language: 'ar', symbol: 'XAU/USD', timeframe: null });
    expect(lastUrl(f).pathname).toBe('/api/v1/analysis/chart-image');
    const form = lastInit(f).body as FormData;
    expect(form.get('language')).toBe('ar');
    expect(form.get('symbol')).toBe('XAU/USD');
    expect(form.has('timeframe')).toBe(false);
    expect(['ok', 'not_chart', 'refused', 'error']).toContain(a.status);
    if (a.result) expect(a.result.disclaimer.length).toBeGreaterThan(0);

    vi.stubGlobal('fetch', respond(200, rec('chart_analysis_history')));
    expect(Array.isArray(await svc.chartHistory(5))).toBe(true);
    vi.stubGlobal('fetch', respond(200, rec('chart_analysis_quota')));
    const q = await svc.chartQuota();
    expect(q.remaining).toBeLessThanOrEqual(q.limit);
    vi.stubGlobal('fetch', respond(200, rec('ai_chat_quota')));
    expect((await svc.chatQuota()).limit).toBeGreaterThan(0);
  });
});

describe('news sentiment → POST /news/sentiment/classify', () => {
  it('sends one headline as `text`, several as `texts`, and keeps the label (not the probabilities)', async () => {
    const f = respond(200, rec('news_classify'));
    vi.stubGlobal('fetch', f);
    const svc = apiAIInsightsService(http());
    const res = await svc.classifyHeadlines(['Gold rises as dollar weakens after soft US jobs data']);
    expect(lastUrl(f).pathname).toBe('/api/v1/news/sentiment/classify');
    expect(lastInit(f).method).toBe('POST');
    expect(JSON.parse(String(lastInit(f).body))).toEqual({ text: 'Gold rises as dollar weakens after soft US jobs data' });
    expect(res.model).toBe('finbert-gold-v1');
    expect(res.results[0]).toEqual({ text: 'Gold rises as dollar weakens after soft US jobs data', label: 'positive', score: expect.any(Number) as number });
    expect(res.results[0]).not.toHaveProperty('probabilities');

    await svc.classifyHeadlines(['a', 'b']).catch(() => undefined); // recorded answer has one result; only the request matters
    expect(JSON.parse(String(lastInit(f).body))).toEqual({ texts: ['a', 'b'] });
  });

  it('surfaces a 503 when the classifier is off', async () => {
    vi.stubGlobal('fetch', respond(503, { detail: 'The news classifier is turned off (NEWS_NLP_ENABLED=false)' }));
    await expect(apiAIInsightsService(http()).classifyHeadlines(['gold'])).rejects.toMatchObject({ status: 503 });
  });
});

/**
 * TRIAD's reading inside a chart analysis: the backend's own view of Fadi's recorded
 * triad-explain/0.1 samples (backend/tests/fixtures/triad_explain), written by its view().
 */
describe('toTriadChartReading', () => {
  const views = JSON.parse(readFileSync(resolve(__dirname, '__fixtures__/triad_chart.json'), 'utf-8'));

  it('keeps the signal, its SHAP factors and the conditions on SIGNAL', () => {
    const t = toTriadChartReading(views.signal)!;
    expect(t.verdict).toBe('SIGNAL');
    expect(t.label).toBe('demo / forward test');
    expect(t.signalsNow[0]).toMatchObject({ brain: 'LEVELS', side: 'buy' });
    expect(t.signalsNow[0]?.factors[0]?.meaningAr).toBeTruthy();
    expect(t.conditions.length).toBeGreaterThan(0);
    expect(t.candleAt).toBe(Date.UTC(2025, 10, 28, 10));
    expect(t.text).toMatch(/^عند هذه الشمعة أعطى TRIAD/);
    expect(t.textSource).toBe('template');
  });

  it('never shows conditions on NO_TRADE, even if they arrive', () => {
    const t = toTriadChartReading(views.no_trade_with_conditions)!;
    expect(t.verdict).toBe('NO_TRADE');
    expect(t.signalsNow).toEqual([]);
    expect(t.conditions).toEqual([]);
  });

  it('keeps the model paragraph and its source; an unknown source becomes null', () => {
    const t = toTriadChartReading({ ...views.no_trade, text: 'TRIAD لا يرى صفقة.', text_source: 'llm' })!;
    expect(t.text).toBe('TRIAD لا يرى صفقة.');
    expect(t.textSource).toBe('llm');
    expect(toTriadChartReading({ ...views.no_trade, text_source: 'other' })!.textSource).toBeNull();
    expect(toTriadChartReading({ ...views.no_trade, text: undefined, text_source: undefined })!.text).toBeNull();
  });

  it('drops a malformed block instead of the analysis', () => {
    expect(toTriadChartReading({ verdict: 'MAYBE' })).toBeNull();
    expect(toTriadChartReading(undefined)).toBeNull();
  });
});
