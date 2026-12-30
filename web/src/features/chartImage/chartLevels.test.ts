import type { ChartAnalysisResult } from '@/domain/aiInsights';
import { fitAxis, levelsOf, spreadLabels, TRIAD_LEVELS_DRAWN, triadLevelsOf } from './chartLevels';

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

describe('TRIAD on the chart', () => {
  const triad = (verdict: 'SIGNAL' | 'NO_TRADE'): ChartAnalysisResult['triad'] => ({
    label: 'demo / forward test',
    disclaimer: 'd',
    verdict,
    timeframe: 'M15',
    candleAt: null,
    signalsNow: [],
    price: 4171.9,
    session: null,
    levels: [
      { name: 'previous 4-hour block low', code: 'h4l', price: 4172.77, where: 'above', distanceUsd: 0.87 },
      { name: 'round number above', code: 'rnd_up', price: 4175, where: 'above', distanceUsd: 3.1 },
      { name: 'previous week low', code: 'pwl', price: 3997.93, where: 'below', distanceUsd: -173.97 },
    ],
    nextRelease: null,
    rangeSignals: [],
    nearMisses: [],
    conditions: [{ text: 'a 1-minute candle CLOSES above 4172.77', side: 'buy', price: 4172.77, status: null }],
    text: null,
    textSource: null,
  });

  it('draws the trigger level with a SIGNAL, in place of the plain level under it', () => {
    const lv = triadLevelsOf({ ...base, triad: triad('SIGNAL') });
    expect(lv.find((l) => l.kind === 'trigger')).toMatchObject({ price: 4172.77, label: 'TRIAD buy trigger' });
    expect(lv.filter((l) => l.price === 4172.77)).toHaveLength(1);
    expect(lv.find((l) => l.price === 4175)?.label).toBe('TRIAD RND_UP');
  });

  it('draws no trigger on NO_TRADE, even if conditions arrive', () => {
    const lv = triadLevelsOf({ ...base, triad: triad('NO_TRADE') });
    expect(lv.some((l) => l.kind === 'trigger')).toBe(false);
    expect(lv.map((l) => l.price)).toContain(4172.77);
  });

  it('keeps only the nearest levels and adds nothing without TRIAD', () => {
    const t = triad('NO_TRADE')!;
    const many = { ...t, levels: Array.from({ length: 10 }, (_, i) => ({ ...t.levels[0]!, code: `l${i}`, price: 4170 + i * 10, distanceUsd: i * 10 })) };
    expect(triadLevelsOf({ ...base, triad: many })).toHaveLength(TRIAD_LEVELS_DRAWN);
    expect(triadLevelsOf(base)).toEqual([]);
    expect(levelsOf({ ...base, triad: t }).levels.filter((l) => l.kind === 'triad').length).toBe(3);
  });
});
