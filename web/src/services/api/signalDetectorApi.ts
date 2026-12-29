import type { SignalAuditResult, SignalDetectorService } from '../types';
import type { SignalDetectorResponseDto } from '../schemas/signalDetector';
import { AI_TIMEOUT_MS } from './aiInsightsApi';
import { endpoints } from './endpoints';
import type { HttpClient } from './http';

function parseIsoMs(iso: string | null): number | null {
  if (!iso) return null;
  const ms = Date.parse(iso);
  return Number.isFinite(ms) ? ms : null;
}

export function toSignalAuditResult(dto: SignalDetectorResponseDto): SignalAuditResult {
  return {
    audit: {
      extraction: dto.extraction,
      metrics: {
        entryReference: dto.metrics.entry_reference,
        entrySource: dto.metrics.entry_source,
        slPoints: dto.metrics.sl_points,
        tp1Points: dto.metrics.tp1_points,
        riskRewardRatio: dto.metrics.risk_reward_ratio,
        riskRewardFormatted: dto.metrics.risk_reward_formatted,
        livePrice: dto.metrics.live_price,
        livePriceDeviation: dto.metrics.live_price_deviation,
        livePriceDeviationPoints: dto.metrics.live_price_deviation_points,
      },
      flags: dto.flags,
      credibilityScore: dto.credibility_score,
      verdict: dto.verdict,
      explanation: dto.explanation,
    },
    meta: {
      method: dto.meta.method,
      model: dto.meta.model,
      note: dto.meta.note,
      livePriceSource: dto.meta.live_price_source,
      livePriceAt: parseIsoMs(dto.meta.live_price_at),
    },
    disclaimer: dto.disclaimer,
  };
}

/**
 * Backend (`api`) mode: calls `POST /api/v1/ai/signal-detector` (docs/signal-detector.md).
 * The server performs LLM extraction, strict schema + grounding checks, fallback to its
 * deterministic parser when needed, live XAU/USD lookup, and the 7-rule audit.
 */
export function apiSignalDetectorService(http: HttpClient): SignalDetectorService {
  return {
    reader: 'model',
    async audit(text, options) {
      // Loaded on first use, so the detector stays out of the startup bundle.
      const { SignalDetectorResponseSchema } = await import('../schemas/signalDetector');
      const dto = await http.request('POST', endpoints.ai.signalDetector, {
        body: { text, live_price: options?.livePrice ?? null },
        schema: SignalDetectorResponseSchema,
        timeoutMs: AI_TIMEOUT_MS,
        ...(options?.signal ? { signal: options.signal } : {}),
      });
      return toSignalAuditResult(dto);
    },
  };
}
