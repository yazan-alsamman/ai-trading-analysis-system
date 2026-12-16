import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { auditSignal, SIGNAL_MAX_CHARS } from '@/domain/signalDetector';
import { ExtractedSignalSchema } from '../schemas/signalDetector';
import { demoSignalDetector } from '../demo/signalDetector';
import { createHttpClient } from './http';
import { apiSignalDetectorService, extractionPrompt } from './signalDetectorApi';

/**
 * Stage 1 service tests against the RECORDED response of POST /api/v1/ai/chat
 * (docs/postman/tools/examples.json), covering Zod validation, symbol normalization,
 * grounding checks, fallback behavior, prompt size, and demo mode.
 */
type Recorded = Record<string, { code: number; body: string; variant?: string }[]>;
const examples = JSON.parse(readFileSync(resolve(process.cwd(), '../docs/postman/tools/examples.json'), 'utf8')) as Recorded;
const chatAnswer = (reply: string) => ({ ...(JSON.parse(examples.ai_chat_ask?.[0]?.body ?? '{}') as Record<string, unknown>), reply });

function respond(status: number, payload: unknown) {
  return vi.fn().mockResolvedValue(new Response(JSON.stringify(payload), { status, headers: { 'content-type': 'application/json' } }));
}
const http = () => createHttpClient({ baseUrl: 'http://api.test/api/v1', timeoutMs: 1000, getToken: () => 'tok', onUnauthorized: vi.fn() });
const lastInit = (f: ReturnType<typeof vi.fn>) => (f.mock.calls.at(-1) as [string, RequestInit])[1];
const lastUrl = (f: ReturnType<typeof vi.fn>) => new URL((f.mock.calls.at(-1) as [string])[0]);

afterEach(() => vi.unstubAllGlobals());

const MESSAGE = 'الذهب بيع 4125\nTP 4123.5\nSL 4133\nصفقة مضمونة 100%';
const MODEL_JSON = {
  symbol: 'XAUUSD',
  direction: 'SELL' as const,
  entry_price: 4125,
  entry_zone: null,
  stop_loss: 4133,
  take_profits: [4123.5],
  has_open_or_trailing_sl: false,
  hype_phrases: ['مضمونة 100%'],
  is_pure_advertisement: false,
};

describe('signal detector service (api mode)', () => {
  it('sends the extraction prompt to /ai/chat and accepts a grounded, Zod-valid answer', async () => {
    const f = respond(200, chatAnswer('```json\n' + JSON.stringify({ ...MODEL_JSON, symbol: 'الذهب' }) + '\n```'));
    vi.stubGlobal('fetch', f);
    const res = await apiSignalDetectorService(http()).extract(MESSAGE);
    expect(lastUrl(f).pathname).toBe('/api/v1/ai/chat');
    expect(lastInit(f).method).toBe('POST');
    const body = JSON.parse(String(lastInit(f).body)) as { messages: { role: string; content: string }[]; language: string };
    expect(body.language).toBe('en');
    expect(body.messages).toHaveLength(1);
    expect(body.messages[0]?.content).toBe(extractionPrompt(MESSAGE));
    expect(res).toEqual({ extraction: MODEL_JSON, method: 'model', model: expect.any(String) as string, note: null });
    expect(ExtractedSignalSchema.safeParse(res.extraction).success).toBe(true);
    // Stage 2 audit of the extracted fields: 800 pts SL vs 150 pts TP -> 1 : 0.19.
    expect(auditSignal(res.extraction, 4120).metrics).toMatchObject({
      slPoints: 800,
      tp1Points: 150,
      riskRewardRatio: 0.19,
      riskRewardFormatted: '1 : 0.19',
    });
  });

  it('keeps the full prompt within the 2,000-character /ai/chat message limit', () => {
    expect(extractionPrompt('x'.repeat(SIGNAL_MAX_CHARS)).length).toBeLessThanOrEqual(2000);
  });

  it('falls back to deterministic rules when the model hallucinates a price, and reports why', async () => {
    vi.stubGlobal('fetch', respond(200, chatAnswer(JSON.stringify({ ...MODEL_JSON, take_profits: [4123.5, 4090] }))));
    const res = await apiSignalDetectorService(http()).extract(MESSAGE);
    expect(res.method).toBe('rules');
    expect(res.note).toBe('The model returned values that are not in the message: 4090. The built-in rules read the message instead.');
    expect(res.extraction).toMatchObject({ symbol: 'XAUUSD', direction: 'SELL', entry_price: 4125, stop_loss: 4133, take_profits: [4123.5] });
  });

  it('falls back to rules when the model returns prose or breaks the Zod schema', async () => {
    vi.stubGlobal('fetch', respond(200, chatAnswer('Gold looks bearish today.')));
    expect(await apiSignalDetectorService(http()).extract(MESSAGE)).toMatchObject({
      method: 'rules',
      note: 'The model did not return a JSON object. The built-in rules read the message instead.',
    });
    vi.stubGlobal('fetch', respond(200, chatAnswer(JSON.stringify({ ...MODEL_JSON, direction: 'SHORT' }))));
    expect(await apiSignalDetectorService(http()).extract(MESSAGE)).toMatchObject({ method: 'rules' });
  });

  it('falls back to rules on 429 quota error and propagates AbortSignal cancellation', async () => {
    vi.stubGlobal('fetch', respond(429, { detail: { code: 'quota_exceeded', message: 'Daily limit reached' } }));
    const res = await apiSignalDetectorService(http()).extract(MESSAGE);
    expect(res.method).toBe('rules');
    expect(res.model).toBeNull();
    expect(res.note).toMatch(/^The AI model could not be used \(.+\), so the built-in rules read the message\.$/);

    const controller = new AbortController();
    controller.abort();
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new DOMException('aborted', 'AbortError')));
    await expect(apiSignalDetectorService(http()).extract(MESSAGE, { signal: controller.signal })).rejects.toMatchObject({ kind: 'aborted' });
  });
});

describe('signal detector service (demo mode)', () => {
  it('reads pasted Arabic/English text with built-in rules without calling the network', async () => {
    const f = vi.fn();
    vi.stubGlobal('fetch', f);
    const res = await demoSignalDetector().extract(MESSAGE);
    expect(res).toMatchObject({ method: 'rules', model: null, note: null });
    expect(res.extraction).toMatchObject({
      symbol: 'XAUUSD',
      direction: 'SELL',
      entry_price: 4125,
      stop_loss: 4133,
      take_profits: [4123.5],
      hype_phrases: ['مضمونة 100%'],
    });
    expect(f).not.toHaveBeenCalled();
  });
});
