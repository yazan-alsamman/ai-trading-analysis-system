import { describe, expect, it, vi } from 'vitest';
import { apiApexService } from './apexApi';
import { endpoints } from './endpoints';
import type { HttpClient } from './http';

describe('apiApexService', () => {
  it('calls all GOLD APEX user, audit, strategy-builder, and admin endpoints with exact paths', async () => {
    const request = vi.fn().mockResolvedValue({ ok: true });
    const http = { request } as unknown as HttpClient;
    const svc = apiApexService(http);

    await svc.overview();
    await svc.openSetups({ symbol: 'XAUUSD' });
    await svc.closedSetups({ symbol: 'XAUUSD', limit: 20 });
    await svc.radar('XAUUSD');
    await svc.whatIf({ symbol: 'XAUUSD', hypothetical_close: 3580.5 });
    await svc.getTraderProfile();
    await svc.saveTraderProfile({
      style: 'intraday_balanced',
      tp_preference: 'balanced',
      risk_tolerance: 'medium',
      risk_pct: 1.0,
      daily_loss_limit_pct: 5.0,
      max_net_dir_risk_pct: 6.0,
      max_sl_pct_accept: 1.5,
      notify_mode: 'matched_only',
      notify_open_updates: true,
      min_fit_score: 65,
      preferred_pillars: [],
      onboarding_completed: true,
      account_size: 1000,
      leverage: 100,
    });
    await svc.auditBacktest('bt-123');
    await svc.strategyFromText({ prompt: 'Buy RSI below 30', save: false });
    await svc.chatSuggestions({ symbol: 'XAUUSD', language: 'ar' });
    await svc.adminPillarHealth();
    await svc.adminPromoteChallenger('challenger-1');

    const calls = request.mock.calls.map(([method, path]) => `${method} ${path}`);
    expect(calls).toEqual([
      `GET ${endpoints.apex.overview}`,
      `GET ${endpoints.apex.openSetups}`,
      `GET ${endpoints.apex.closedSetups}`,
      `GET ${endpoints.apex.radar}`,
      `POST ${endpoints.apex.whatIf}`,
      `GET ${endpoints.apex.traderProfile}`,
      `PUT ${endpoints.apex.traderProfile}`,
      `POST ${endpoints.backtests.audit('bt-123')}`,
      `POST ${endpoints.customStrategies.fromText}`,
      `GET ${endpoints.ai.chatSuggestions}`,
      `GET ${endpoints.apex.adminHealth}`,
      `POST ${endpoints.apex.adminChallengerPromote('challenger-1')}`,
    ]);
  });

  it('subscribes to the live topic without an instrument and maps its frames', () => {
    let push: (m: Record<string, unknown>) => void = () => undefined;
    const subscribeTopic = vi.fn((_t: string, _i: string | null, _k: string, h: typeof push) => {
      push = h;
      return () => undefined;
    });
    const seen: string[] = [];
    apiApexService({ request: vi.fn() } as unknown as HttpClient, { subscribeTopic }).subscribe((e) => seen.push(e));
    expect(subscribeTopic).toHaveBeenCalledWith('apex', null, 'apex:live', expect.any(Function));
    push({ type: 'apex_setup' });
    push({ type: 'apex_radar' });
    push({ type: 'something_else' });
    expect(seen).toEqual(['setup', 'radar']);
  });
});
