import { z } from 'zod';
import { ACCOUNT_CURRENCIES, type AccountCurrency, type RiskProfile } from '@/domain/risk';
import { readStored, writeStored } from '@/lib/storage';
import type { ServerRiskProfile } from '@/services/types';

/** What the server accepts; signals are sized with these values. */
export const SERVER_LIMITS = { riskPct: { min: 0.1, max: 5 }, dailyLossPct: { min: 0.5, max: 20 } } as const;

const same = (a: number | null, b: number | null) => a !== null && b !== null && Math.abs(a - b) < 1e-9;

/** The account currency for a server currency: dollar stablecoins count as dollars, others only if supported. */
export function accountCurrency(currency: string): AccountCurrency | null {
  if (currency === 'USDT' || currency === 'USDC') return 'USD';
  return (ACCOUNT_CURRENCIES as readonly string[]).includes(currency) ? (currency as AccountCurrency) : null;
}

/** Whether the saved profile matches the server's on the fields both sides have. */
export function profilesMatch(local: RiskProfile, server: ServerRiskProfile): boolean {
  return (
    same(local.capital, server.capital) &&
    local.currency === accountCurrency(server.currency) &&
    same(local.maxRiskPerTradePct, server.riskPerTradePct) &&
    same(local.dailyLossLimitPct, server.dailyLossLimitPct)
  );
}

export function withServerValues(local: RiskProfile, server: ServerRiskProfile): RiskProfile {
  return {
    ...local,
    capital: server.capital,
    currency: accountCurrency(server.currency) ?? local.currency,
    maxRiskPerTradePct: server.riskPerTradePct ?? local.maxRiskPerTradePct,
    dailyLossLimitPct: server.dailyLossLimitPct ?? local.dailyLossLimitPct,
  };
}

const SyncedSchema = z.object({ capital: z.number(), currency: z.string(), riskPerTradePct: z.number().nullable(), dailyLossLimitPct: z.number().nullable() });
export type Synced = z.infer<typeof SyncedSchema>;
const SYNCED_KEY = 'ata.riskProfile.synced.v1';

export const readSynced = (): Synced | null => readStored(SYNCED_KEY, SyncedSchema.nullable(), null);
export const writeSynced = ({ capital, currency, riskPerTradePct, dailyLossLimitPct }: ServerRiskProfile) =>
  writeStored(SYNCED_KEY, { capital, currency, riskPerTradePct, dailyLossLimitPct });

/**
 * What to do with the server's profile:
 *  - `unset`: nobody has chosen a balance yet, here or on the server
 *  - `same`: nothing to do
 *  - `adopt`: this browser holds nothing of its own, so the server's values replace it
 *  - `ask`: both hold different values someone entered; only the person can say which is right
 */
export function reconcile(local: RiskProfile, server: ServerRiskProfile, synced: Synced | null): 'unset' | 'same' | 'adopt' | 'ask' {
  if (local.capital === null && server.isDefault) return 'unset';
  if (profilesMatch(local, server)) return 'same';
  if (accountCurrency(server.currency) === null) return 'ask';
  if (local.capital === null) return 'adopt';
  return synced && profilesMatch(local, { ...server, ...synced }) ? 'adopt' : 'ask';
}
