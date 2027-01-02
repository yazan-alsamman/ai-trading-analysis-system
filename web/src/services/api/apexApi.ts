import { z } from 'zod';
import type {
  ApexChallenger,
  ApexChatSuggestionsResponse,
  ApexClosedPage,
  ApexEventsPage,
  ApexOpenPage,
  ApexOverview,
  ApexPillarHealth,
  ApexRadar,
  ApexRiskPreview,
  ApexSetup,
  ApexTraderProfile,
  ApexTraderProfileUpdate,
  ApexWhatIfResult,
  BacktestAudit,
  StrategyFromTextResult,
} from '@/domain/apex';
import type { ApexService, CallOptions } from '../types';
import { endpoints } from './endpoints';
import type { HttpClient } from './http';
import type { MarketSocket } from './marketSocket';

const AnyJson = z.custom<unknown>(() => true);
const opt = (signal?: AbortSignal): { signal?: AbortSignal } => (signal ? { signal } : {});

/**
 * Backend REST adapter for the GOLD APEX v5.06+ vertical, Backtest Audit,
 * AI Strategy Builder, contextual AI chat suggestions, and Admin governance.
 */
export function apiApexService(http: HttpClient, socket?: Pick<MarketSocket, 'subscribeTopic'>): ApexService {
  return {
    subscribe(onEvent) {
      if (!socket) return () => undefined;
      return socket.subscribeTopic('apex', null, 'apex:live', (msg) => {
        if (msg.type === 'apex_setup') onEvent('setup');
        else if (msg.type === 'apex_radar') onEvent('radar');
        else if (msg.type === 'apex_heartbeat') onEvent('heartbeat');
      });
    },

    overview: (o?: CallOptions) =>
      http.request('GET', endpoints.apex.overview, {
        schema: AnyJson as z.ZodType<ApexOverview>,
        ...opt(o?.signal),
      }),

    openSetups: (query, o?: CallOptions) =>
      http.request('GET', endpoints.apex.openSetups, {
        query: {
          symbol: query?.symbol,
          pillar: query?.pillar,
          limit: query?.limit ?? 50,
          offset: query?.offset ?? 0,
        },
        schema: AnyJson as z.ZodType<ApexOpenPage>,
        ...opt(o?.signal),
      }),

    closedSetups: (query, o?: CallOptions) =>
      http.request('GET', endpoints.apex.closedSetups, {
        query: {
          symbol: query?.symbol,
          pillar: query?.pillar,
          limit: query?.limit ?? 50,
          offset: query?.offset ?? 0,
        },
        schema: AnyJson as z.ZodType<ApexClosedPage>,
        ...opt(o?.signal),
      }),

    setup: (setupId: string, o?: CallOptions) =>
      http.request('GET', endpoints.apex.setup(setupId), {
        schema: AnyJson as z.ZodType<ApexSetup>,
        ...opt(o?.signal),
      }),

    radar: (symbol = 'XAUUSD', o?: CallOptions) =>
      http.request('GET', endpoints.apex.radar, {
        query: { symbol },
        schema: AnyJson as z.ZodType<ApexRadar>,
        ...opt(o?.signal),
      }),

    whatIf: (input, o?: CallOptions) =>
      http.request('POST', endpoints.apex.whatIf, {
        body: input,
        schema: AnyJson as z.ZodType<ApexWhatIfResult>,
        ...opt(o?.signal),
      }),

    getTraderProfile: (o?: CallOptions) =>
      http.request('GET', endpoints.apex.traderProfile, {
        schema: AnyJson as z.ZodType<ApexTraderProfile>,
        ...opt(o?.signal),
      }),

    saveTraderProfile: (input: ApexTraderProfileUpdate) =>
      http.request('PUT', endpoints.apex.traderProfile, {
        body: input,
        schema: AnyJson as z.ZodType<ApexTraderProfile>,
      }),

    riskPreview: (input) =>
      http.request('POST', endpoints.apex.riskPreview, {
        body: input,
        schema: AnyJson as z.ZodType<ApexRiskPreview>,
      }),

    chatSuggestions: (query, o?: CallOptions) =>
      http.request('GET', endpoints.ai.chatSuggestions, {
        query: { symbol: query?.symbol ?? 'XAUUSD', language: query?.language },
        schema: AnyJson as z.ZodType<ApexChatSuggestionsResponse>,
        ...opt(o?.signal),
      }),

    auditBacktest: (backtestId: string) =>
      http.request('POST', endpoints.backtests.audit(backtestId), {
        schema: AnyJson as z.ZodType<BacktestAudit>,
      }),

    strategyFromText: (input) =>
      http.request('POST', endpoints.customStrategies.fromText, {
        body: input,
        schema: AnyJson as z.ZodType<StrategyFromTextResult>,
      }),

    adminEvents: (query, o?: CallOptions) =>
      http.request('GET', endpoints.apex.adminEvents, {
        query: {
          type: query?.type,
          symbol: query?.symbol,
          setup_id: query?.setup_id,
          limit: query?.limit ?? 30,
          offset: query?.offset ?? 0,
        },
        schema: AnyJson as z.ZodType<ApexEventsPage>,
        ...opt(o?.signal),
      }),

    adminPillarHealth: (o?: CallOptions) =>
      http.request('GET', endpoints.apex.adminHealth, {
        schema: AnyJson as z.ZodType<ApexPillarHealth[]>,
        ...opt(o?.signal),
      }),

    adminEvaluateHealth: () =>
      http.request('POST', endpoints.apex.adminHealthEvaluate, {
        schema: AnyJson as z.ZodType<ApexPillarHealth[]>,
      }),

    adminOverrideHealth: (pillar, input) =>
      http.request('PUT', endpoints.apex.adminHealthOverride(pillar), {
        body: input,
        schema: AnyJson as z.ZodType<ApexPillarHealth>,
      }),

    adminChallengers: (o?: CallOptions) =>
      http.request('GET', endpoints.apex.adminChallengers, {
        schema: AnyJson as z.ZodType<ApexChallenger[]>,
        ...opt(o?.signal),
      }),

    adminPromoteChallenger: (challengerId: string) =>
      http.request('POST', endpoints.apex.adminChallengerPromote(challengerId), {
        schema: AnyJson as z.ZodType<ApexChallenger>,
      }),

    adminRollbackChallenger: (challengerId: string) =>
      http.request('POST', endpoints.apex.adminChallengerRollback(challengerId), {
        schema: AnyJson as z.ZodType<ApexChallenger>,
      }),
  };
}
