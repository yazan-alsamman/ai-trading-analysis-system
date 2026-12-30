import { describe, expect, it } from 'vitest';
import { DEFAULT_RISK_PROFILE } from '@/domain/risk';
import type { ServerRiskProfile } from '@/services/types';
import { reconcile, withServerValues } from './serverProfile';

const server: ServerRiskProfile = { capital: 5000, currency: 'USDT', riskPerTradePct: 0.5, dailyLossLimitPct: 3, isDefault: false, template: null, updatedAt: 0 };
const synced = { capital: 4000, currency: 'USD', riskPerTradePct: 0.5, dailyLossLimitPct: 3 };
const mine = { ...DEFAULT_RISK_PROFILE, capital: 4000, maxRiskPerTradePct: 0.5 };

describe('one risk profile', () => {
  it('does not present the server’s starting balance as the trader’s own', () => {
    expect(reconcile(DEFAULT_RISK_PROFILE, { ...server, capital: 10000, isDefault: true }, null)).toBe('unset');
  });
  it('takes the account’s values when this browser has none', () => {
    expect(reconcile(DEFAULT_RISK_PROFILE, server, null)).toBe('adopt');
    const next = withServerValues(DEFAULT_RISK_PROFILE, server);
    expect(next).toMatchObject({ capital: 5000, currency: 'USD', maxRiskPerTradePct: 0.5 });
    expect(reconcile(next, server, null)).toBe('same');
  });
  it('follows a change made on another device, but asks when both sides were edited', () => {
    expect(reconcile(mine, server, synced)).toBe('adopt');
    expect(reconcile(mine, server, null)).toBe('ask');
    expect(reconcile({ ...mine, capital: 4500 }, server, synced)).toBe('ask');
  });
});
