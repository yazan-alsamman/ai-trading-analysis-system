import type { InstrumentSymbol } from './instruments';
import type { Provenance, Timeframe } from './market';
import type { Direction } from './opportunity';

/** SF14 / SF15 — prediction history and evaluation. */

export type PredictionOutcome = 'tp_hit' | 'sl_hit' | 'expired' | 'open';

export const OUTCOME_LABELS: Record<PredictionOutcome, string> = {
  tp_hit: 'Target reached',
  sl_hit: 'Stop reached',
  expired: 'Expired',
  open: 'Open',
};

export interface PredictionRecord {
  id: string;
  symbol: InstrumentSymbol;
  timeframe: Timeframe;
  direction: Exclude<Direction, 'neutral'>;
  /** Null when the producer gives none (the backend's rules-only v1 has no model probability). */
  probability: number | null;
  riskReward: number | null;
  generatedAt: number;
  resolvedAt?: number;
  outcome: PredictionOutcome;
  /** Realised result in R once resolved (TP = +RR, SL = −1, expired = mark-to-market). */
  realizedR?: number;
  /** True when the current user explicitly requested this prediction (SF15). */
  requestedByUser: boolean;
  modelVersion: string;
  provenance: Provenance;
}

export interface CalibrationBin {
  /** Inclusive lower bound of the predicted-probability bin. */
  from: number;
  to: number;
  count: number;
  meanPredicted: number;
  /** Fraction of predictions in the bin whose target was reached. */
  observedRate: number;
}

export interface PredictionStats {
  total: number;
  resolved: number;
  open: number;
  /** Target reached ÷ resolved predictions. */
  hitRate: number | null;
  meanPredicted: number | null;
  /** Mean squared error of probability vs outcome (lower is better; 0.25 = coin flip at 50%). */
  brierScore: number | null;
  meanRealizedR: number | null;
  calibration: CalibrationBin[];
}

/** 1 when the target was reached, 0 for stop/expiry; null while open. */
export function outcomeValue(outcome: PredictionOutcome): 0 | 1 | null {
  if (outcome === 'open') return null;
  return outcome === 'tp_hit' ? 1 : 0;
}

/** Per-prediction Brier error: (p − y)². Null while the prediction is open. */
export function predictionError(record: PredictionRecord): number | null {
  const y = outcomeValue(record.outcome);
  return y === null || record.probability === null ? null : (record.probability - y) ** 2;
}

const mean = (values: number[]): number | null =>
  values.length === 0 ? null : values.reduce((a, b) => a + b, 0) / values.length;

export function computePredictionStats(records: readonly PredictionRecord[], binWidth = 0.1): PredictionStats {
  const resolved = records.filter((r) => r.outcome !== 'open');
  const ys = resolved.map((r) => outcomeValue(r.outcome) ?? 0);
  // Calibration, mean prediction and Brier score only use records that carry a probability.
  const scored = resolved.flatMap((r) => (r.probability === null ? [] : [{ p: r.probability, y: outcomeValue(r.outcome) ?? 0 }]));

  const bins: CalibrationBin[] = [];
  const binCount = Math.round(1 / binWidth);
  for (let k = 0; k < binCount; k++) {
    // Integer arithmetic avoids floating drift (0.1 + 0.2 ≠ 0.3).
    const from = k / binCount;
    const to = (k + 1) / binCount;
    const isLast = k === binCount - 1;
    const inBin = scored.filter((r) => r.p >= from && (r.p < to || (isLast && r.p <= 1)));
    if (inBin.length === 0) continue;
    bins.push({
      from,
      to,
      count: inBin.length,
      meanPredicted: mean(inBin.map((r) => r.p)) ?? 0,
      observedRate: mean(inBin.map((r) => r.y)) ?? 0,
    });
  }

  return {
    total: records.length,
    resolved: resolved.length,
    open: records.length - resolved.length,
    hitRate: mean(ys),
    meanPredicted: mean(scored.map((r) => r.p)),
    brierScore: mean(scored.map((r) => (r.p - r.y) ** 2)),
    meanRealizedR: mean(resolved.flatMap((r) => (r.realizedR === undefined ? [] : [r.realizedR]))),
    calibration: bins,
  };
}

/**
 * How live records may be presented (ai-service owner's rules, 2026-12-01):
 * - v1 setups carry no probability: they are "rule-based setups", shown with
 *   their outcomes only, never with a win rate or score;
 * - a probability or grade is shown only with the model version and the number
 *   of decided setups behind it;
 * - hit rate, calibration and Brier only once enough decided setups exist.
 * Demo records are simulated and always show the full evaluation method.
 */
export const MIN_DECIDED_FOR_METRICS = 100;

export interface TrackRecordView {
  /** No record carries a probability (rules-only engine). */
  ruleBased: boolean;
  /** Resolved records with a probability whose target or stop was hit. */
  decidedWithProbability: number;
  /** Hit rate, calibration and Brier may be shown. */
  metricsReady: boolean;
  /** Model versions behind the records that carry a probability. */
  modelVersions: string[];
}

export function trackRecordView(records: readonly PredictionRecord[], minDecided = MIN_DECIDED_FOR_METRICS): TrackRecordView {
  const demo = records.length > 0 && records.every((r) => r.provenance === 'demo');
  const scored = records.filter((r) => r.probability !== null);
  const decided = scored.filter((r) => r.outcome === 'tp_hit' || r.outcome === 'sl_hit').length;
  return {
    ruleBased: !demo && scored.length === 0,
    decidedWithProbability: decided,
    metricsReady: demo || decided >= minDecided,
    modelVersions: [...new Set(scored.map((r) => r.modelVersion))],
  };
}

/** The only wording for a model probability: a chance, never a promise. */
export const PROBABILITY_LABEL = 'Estimated chance TP is hit before SL';
