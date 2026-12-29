import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { demoSignalDetector } from '../demo/signalDetector';
import { createHttpClient } from './http';
import { apiSignalDetectorService } from './signalDetectorApi';

/**
 * Signal BS Detector service tests against the RECORDED responses of
 * POST /api/v1/ai/signal-detector (docs/postman/tools/examples.json), covering
 * Zod response parsing, model vs rules method, market vs request vs null price
 * source, 422 validation, 401 unauthorized, 429/503/contract/abort errors, and demo mode.
 */
type Recorded = Record<string, { code: number; body: string; variant?: string | null }[]>;
const examples = JSON.parse(readFileSync(resolve(process.cwd(), '../docs/postman/tools/examples.json'), 'utf8')) as Recorded;
const recorded = (idx: number) => JSON.parse(examples.signal_detector?.[idx]?.body ?? '{}') as Record<string, unknown>;

function respond(status: number, payload: unknown) {
  return vi.fn().mockResolvedValue(new Response(JSON.stringify(payload), { status, headers: { 'content-type': 'application/json' } }));
}
const http = (onUnauthorized = vi.fn()) =>
  createHttpClient({ baseUrl: 'http://api.test/api/v1', timeoutMs: 1000, getToken: () => 'tok', onUnauthorized });
const lastInit = (f: ReturnType<typeof vi.fn>) => (f.mock.calls.at(-1) as [string, RequestInit])[1];
const lastUrl = (f: ReturnType<typeof vi.fn>) => new URL((f.mock.calls.at(-1) as [string])[0]);

afterEach(() => vi.unstubAllGlobals());

const MESSAGE = 'XAUUSD BUY @ 4120\nSL: 4105\nTP1: 4126\nTP2: 4135\nمضمونة 100% VIP';

describe('signal detector service (api mode)', () => {
  it('posts to /ai/signal-detector and maps the recorded model response (request price source)', async () => {
    const payload = recorded(0);
    const f = respond(200, payload);
    vi.stubGlobal('fetch', f);

    const res = await apiSignalDetectorService(http()).audit(MESSAGE, { livePrice: 4121.5 });
    expect(lastUrl(f).pathname).toBe('/api/v1/ai/signal-detector');
    expect(lastInit(f).method).toBe('POST');
    expect(JSON.parse(String(lastInit(f).body))).toEqual({ text: MESSAGE, live_price: 4121.5 });

    expect(res.audit.credibilityScore).toBe(25);
    expect(res.audit.verdict).toBe('LIKELY_BS_TRAP');
    expect(res.audit.metrics).toMatchObject({
      entryReference: 4120,
      entrySource: 'entry',
      slPoints: 1500,
      tp1Points: 600,
      riskRewardRatio: 0.4,
      riskRewardFormatted: '1 : 0.40',
      livePrice: 4121.5,
      livePriceDeviation: -1.5,
      livePriceDeviationPoints: 150,
    });
    expect(res.audit.flags.map((fl) => fl.code)).toEqual(['RR_TRAP', 'WIDE_STOP_LOSS', 'HYPE_PHRASE', 'HYPE_PHRASE']);
    expect(res.meta).toEqual({
      method: 'model',
      model: 'gemini-3.6-flash',
      note: null,
      livePriceSource: 'request',
      livePriceAt: null,
    });
    expect(res.disclaimer).toBe('Educational risk analysis only, not financial advice.');
  });

  it('sends live_price: null by default and maps market price source with UTC timestamp', async () => {
    const base = recorded(0);
    const marketIso = '2026-12-28T14:05:00Z';
    const payload = {
      ...base,
      meta: {
        method: 'model',
        model: 'gemini-2.5-flash',
        note: null,
        live_price_source: 'market',
        live_price_at: marketIso,
      },
    };
    const f = respond(200, payload);
    vi.stubGlobal('fetch', f);

    const res = await apiSignalDetectorService(http()).audit(MESSAGE);
    expect(JSON.parse(String(lastInit(f).body))).toEqual({ text: MESSAGE, live_price: null });
    expect(res.meta).toEqual({
      method: 'model',
      model: 'gemini-2.5-flash',
      note: null,
      livePriceSource: 'market',
      livePriceAt: Date.parse(marketIso),
    });
  });

  it('maps the recorded rules-method answer with note and null live price source', async () => {
    vi.stubGlobal('fetch', respond(200, recorded(1)));
    const res = await apiSignalDetectorService(http()).audit('GOLD SELL 4140-4145 SL 4152 TP 4130');
    expect(res.audit.credibilityScore).toBe(80);
    expect(res.audit.verdict).toBe('PROFESSIONAL_SETUP');
    expect(res.audit.extraction.entry_zone).toEqual([4140, 4145]);
    expect(res.audit.metrics.entrySource).toBe('zone');
    expect(res.meta).toEqual({
      method: 'rules',
      model: 'gemini-3.6-flash',
      note: 'The model returned values that are not in the message: 4999. The built-in rules read the message.',
      livePriceSource: null,
      livePriceAt: null,
    });
  });

  it('surfaces recorded 422 validation errors with field messages', async () => {
    vi.stubGlobal('fetch', respond(422, recorded(2)));
    await expect(apiSignalDetectorService(http()).audit('   ')).rejects.toMatchObject({
      kind: 'validation',
      status: 422,
      fieldErrors: { text: ['the signal text is empty'] },
    });
  });

  it('handles 401 unauthorized by invoking onUnauthorized and rejecting', async () => {
    const onUnauthorized = vi.fn();
    vi.stubGlobal('fetch', respond(401, { detail: 'Not authenticated' }));
    await expect(apiSignalDetectorService(http(onUnauthorized)).audit(MESSAGE)).rejects.toMatchObject({
      kind: 'unauthorized',
      status: 401,
    });
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
  });

  it('maps 429 rate limit, 503 server error, contract drift, and AbortSignal cancellation', async () => {
    vi.stubGlobal('fetch', respond(429, { detail: 'Rate limit exceeded' }));
    await expect(apiSignalDetectorService(http()).audit(MESSAGE)).rejects.toMatchObject({ kind: 'rate_limited', status: 429 });

    vi.stubGlobal('fetch', respond(503, { detail: 'Service unavailable' }));
    await expect(apiSignalDetectorService(http()).audit(MESSAGE)).rejects.toMatchObject({ kind: 'server', status: 503 });

    vi.stubGlobal('fetch', respond(200, { unexpected: true }));
    await expect(apiSignalDetectorService(http()).audit(MESSAGE)).rejects.toMatchObject({ kind: 'contract' });

    const controller = new AbortController();
    controller.abort();
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new DOMException('aborted', 'AbortError')));
    await expect(apiSignalDetectorService(http()).audit(MESSAGE, { signal: controller.signal })).rejects.toMatchObject({ kind: 'aborted' });
  });
});

describe('signal detector service (demo mode)', () => {
  it('audits pasted Arabic/English text locally with built-in rules without calling the network', async () => {
    const f = vi.fn();
    vi.stubGlobal('fetch', f);
    const res = await demoSignalDetector().audit('الذهب بيع 4125\nTP 4123.5\nSL 4133\nصفقة مضمونة 100%', { livePrice: 4120 });
    expect(res.meta).toEqual({
      method: 'rules',
      model: null,
      note: null,
      livePriceSource: 'request',
      livePriceAt: null,
    });
    expect(res.audit.extraction).toMatchObject({
      symbol: 'XAUUSD',
      direction: 'SELL',
      entry_price: 4125,
      stop_loss: 4133,
      take_profits: [4123.5],
      hype_phrases: ['مضمونة 100%'],
    });
    expect(res.audit.metrics).toMatchObject({
      slPoints: 800,
      tp1Points: 150,
      riskRewardRatio: 0.19,
      riskRewardFormatted: '1 : 0.19',
    });
    expect(f).not.toHaveBeenCalled();
  });
});
