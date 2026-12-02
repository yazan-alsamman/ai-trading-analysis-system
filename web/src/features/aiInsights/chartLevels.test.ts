import type { ChartAnalysisResult } from '@/domain/aiInsights';
import { fitAxis, levelsOf, spreadLabels } from './chartLevels';

const base: ChartAnalysisResult = {
  isChart: true,
  symbolGuess: 'XAUUSD',
  timeframeGuess: 'M5',
  trend: 'up',
  trendStrength: 0.55,
  patterns: [],
  supportLevels: [3572.3],
  resistanceLevels: [3641.3],
  indicatorsSeen: [],
  idea: null,
  summary: '',
  reasoning: [],
  warnings: [],
  disclaimer: 'd',
  priceAxis: [],
  levelsSource: 'model',
  engine: null,
  engineSkipped: null,
  modelReading: null,
  triad: null,
  triadSkipped: null,
};

describe('fitAxis', () => {
  it('maps a price to its height through the read axis labels', () => {
    const toY = fitAxis([
      { price: 3650, y: 0.1 },
      { price: 3550, y: 0.9 },
    ]);
    expect(toY).not.toBeNull();
    expect(toY!(3600)).toBeCloseTo(0.5);
    expect(toY!(3650)).toBeCloseTo(0.1);
  });

  it('refuses an axis that cannot place prices', () => {
    expect(fitAxis([{ price: 3650, y: 0.1 }])).toBeNull();
    expect(
      fitAxis([
        { price: 3650, y: 0.9 },
        { price: 3550, y: 0.1 },
      ]),
    ).toBeNull();
  });
});

describe('levelsOf', () => {
  it('draws support, resistance and only the zone to watch for a wait idea', () => {
    const { levels, bands } = levelsOf({
      ...base,
      idea: { action: 'wait', confidence: 0.45, entry: null, entryLow: 1, entryHigh: 2, stopLoss: null, takeProfit: null, riskReward: null },
    });
    expect(levels.map((l) => l.kind)).toEqual(['support', 'resistance']);
    expect(bands).toEqual([{ kind: 'entry', low: 1, high: 2 }]);
  });

  it('draws the entry zone, the risk and the reward for a buy idea', () => {
    const { levels, bands } = levelsOf({
      ...base,
      idea: { action: 'buy', confidence: 0.5, entry: 3600, entryLow: 3595, entryHigh: 3605, stopLoss: 3580, takeProfit: 3640, riskReward: 2 },
    });
    expect(bands).toEqual([
      { kind: 'entry', low: 3595, high: 3605 },
      { kind: 'risk', low: 3580, high: 3600 },
      { kind: 'reward', low: 3600, high: 3640 },
    ]);
    expect(levels.map((l) => l.kind)).toEqual(['support', 'resistance', 'entry', 'stop', 'target']);
  });
});

describe('spreadLabels', () => {
  it('moves labels apart and keeps them inside the box', () => {
    const out = spreadLabels([0.15, 0.16, 0.5, 0.99], 0.05);
    expect(out[0]).toBeCloseTo(0.15);
    expect(out[1]).toBeCloseTo(0.2);
    expect(out[2]).toBeCloseTo(0.5);
    expect(out[3]).toBeCloseTo(0.98);
  });
});
