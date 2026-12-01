import { describe, expect, it } from 'vitest';
import { MIN_DECIDED_FOR_METRICS, trackRecordView, type PredictionRecord } from './predictions';

const rec = (over: Partial<PredictionRecord>): PredictionRecord => ({
  id: Math.random().toString(36),
  symbol: 'XAUUSD',
  timeframe: '15m',
  direction: 'long',
  probability: null,
  riskReward: null,
  generatedAt: 0,
  outcome: 'sl_hit',
  requestedByUser: false,
  modelVersion: 'rules-only',
  provenance: 'live',
  ...over,
});

describe('trackRecordView (how live setups may be presented)', () => {
  it('v1 setups without a probability are rule-based: no metrics', () => {
    const v = trackRecordView([rec({}), rec({ outcome: 'tp_hit' })]);
    expect(v).toMatchObject({ ruleBased: true, metricsReady: false, decidedWithProbability: 0 });
  });

  it('a model with too few decided setups shows no hit rate, calibration or Brier yet', () => {
    const records = Array.from({ length: MIN_DECIDED_FOR_METRICS - 1 }, () => rec({ probability: 0.6, modelVersion: 'm-2' }));
    const v = trackRecordView([...records, rec({ probability: 0.6, outcome: 'open', modelVersion: 'm-2' })]);
    expect(v).toMatchObject({ ruleBased: false, metricsReady: false, decidedWithProbability: MIN_DECIDED_FOR_METRICS - 1, modelVersions: ['m-2'] });
  });

  it('enough decided setups with a probability unlock the metrics', () => {
    const records = Array.from({ length: MIN_DECIDED_FOR_METRICS }, (_, i) => rec({ probability: 0.6, outcome: i % 2 ? 'tp_hit' : 'sl_hit' }));
    expect(trackRecordView(records).metricsReady).toBe(true);
  });

  it('demo records always show the evaluation method', () => {
    expect(trackRecordView([rec({ provenance: 'demo', probability: 0.7 })])).toMatchObject({ ruleBased: false, metricsReady: true });
  });
});
