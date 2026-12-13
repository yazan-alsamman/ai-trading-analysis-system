import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { halfLots, mergeBars } from '@/features/coach/coachFormat';
import { apiCoachService } from './coachApi';
import { createHttpClient } from './http';

/** The coach simulator client against a RECORDED response of the real backend (a finished session). */
const finished = JSON.parse(readFileSync(resolve(__dirname, '__fixtures__/coach_session_finished.json'), 'utf8')) as Record<string, unknown>;

function respond(status: number, payload: unknown) {
  return vi.fn().mockImplementation(() => Promise.resolve(new Response(JSON.stringify(payload), { status, headers: { 'content-type': 'application/json' } })));
}
const http = () => createHttpClient({ baseUrl: 'http://api.test/api/v1', timeoutMs: 1000, getToken: () => 'tok', onUnauthorized: vi.fn() });
const lastCall = (f: ReturnType<typeof vi.fn>) => f.mock.calls.at(-1) as [string, RequestInit];

afterEach(() => vi.unstubAllGlobals());

describe('coach → /me/sim', () => {
  it('maps a finished session: score, report, trades, events', async () => {
    vi.stubGlobal('fetch', respond(200, finished));
    const s = await apiCoachService(http()).get('abc');
    expect(s.status).toBe('finished');
    expect(s.score?.status).toBe('scored');
    expect(s.score?.total).toBeGreaterThanOrEqual(0);
    expect(s.score?.findings.length).toBeGreaterThan(5);
    expect(s.report?.summary).toBeTruthy();
    expect(s.trades.length).toBe(2);
    expect(s.trades[0]?.entryTime).toBeGreaterThan(Date.UTC(2022, 0, 1));
    expect(s.scenario.titleAr).toContain('أزمة');
    expect(s.equityCurve[0]?.time).toBeLessThan(2_000_000_000); // unix seconds for the chart
  });

  it('sends an order with null levels and no price for a market order', async () => {
    const f = respond(200, finished);
    vi.stubGlobal('fetch', f);
    await apiCoachService(http()).placeOrder('abc', { side: 'sell', type: 'market', lots: 0.1, price: 1900, stopLoss: 1910, tags: ['news'], note: '  ' });
    const [url, init] = lastCall(f);
    expect(new URL(url).pathname).toBe('/api/v1/me/sim/sessions/abc/orders');
    expect(JSON.parse(String(init.body))).toEqual({ side: 'sell', type: 'market', lots: 0.1, price: null, stop_loss: 1910, take_profit: null, note: null, tags: ['news'] });
  });

  it('maps the cap and a partial close, and sends lots only for a partial close', async () => {
    const capped = structuredClone(finished) as { score: Record<string, unknown>; trades: Record<string, unknown>[] };
    capped.score = { ...capped.score, total: 55, capped: true, cap: 55, total_r: 1.25 };
    capped.trades = [...capped.trades, { ...capped.trades[0], id: 99, position_id: 1, partial: true }];
    const f = respond(200, capped);
    vi.stubGlobal('fetch', f);
    const s = await apiCoachService(http()).closePosition('abc', 3, 0.04);
    expect(s.score?.cappedAt).toBe(55);
    expect(s.score?.totalR).toBe(1.25);
    expect(s.trades.at(-1)).toMatchObject({ partial: true, positionId: 1 });
    expect(s.trades[0]).toMatchObject({ partial: false, positionId: null });
    const [url, init] = lastCall(f);
    expect(new URL(url).pathname).toBe('/api/v1/me/sim/sessions/abc/positions/3/close');
    expect(JSON.parse(String(init.body))).toEqual({ lots: 0.04 });
    await apiCoachService(http()).closePosition('abc', 3);
    expect(lastCall(f)[1].body ?? null).toBeNull();
  });

  it('asks for chart bars by timeframe and maps them to unix seconds', async () => {
    const f = respond(200, [{ ts: '2022-09-12T00:00:00Z', open: 1, high: 2, low: 0.5, close: 1.5 }]);
    vi.stubGlobal('fetch', f);
    const bars = await apiCoachService(http()).bars('abc', '15m');
    expect(new URL(lastCall(f)[0]).searchParams.get('timeframe')).toBe('15m');
    expect(bars[0]).toEqual({ time: Date.UTC(2022, 8, 12) / 1000, open: 1, high: 2, low: 0.5, close: 1.5 });
  });
});

describe('mergeBars', () => {
  const b = (time: number, close = 1) => ({ time, open: 1, high: 2, low: 0, close });
  it('appends new bars and replaces an overlapping last bar', () => {
    expect(mergeBars([b(1), b(2)], [b(3)]).map((x) => x.time)).toEqual([1, 2, 3]);
    expect(mergeBars([b(1), b(2, 5)], [b(2, 9), b(3)]).map((x) => x.close)).toEqual([1, 9, 1]);
    expect(mergeBars([b(1)], [])).toEqual([b(1)]);
  });

  it('halves a position on the lot step, or not at all at the minimum', () => {
    expect(halfLots(0.1, 0.01, 0.01)).toBe(0.05);
    expect(halfLots(0.03, 0.01, 0.01)).toBe(0.02);
    expect(halfLots(0.01, 0.01, 0.01)).toBeNull();
  });
});
