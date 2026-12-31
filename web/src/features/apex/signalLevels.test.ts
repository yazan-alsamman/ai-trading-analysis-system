import { describe, expect, it } from 'vitest';
import type { ApexRadar, ApexSetup } from '@/domain/apex';
import { buildRadarLevels, buildTradeChartOverlay, signalLevels } from './signalLevels';

const setup = (over: Partial<ApexSetup>) =>
  ({
    setup_id: 's1',
    symbol: 'XAUUSD',
    pillar: 'P03_Round50_AI',
    direction: 'buy',
    state: 'open',
    locked: false,
    entry_price: 2400,
    initial_sl: 2390,
    current_sl: 2390,
    sl_dist: 10,
    tp_price: 2430,
    partial_tp1_price: 2415,
    multi_tp: null,
    personal_plan: null,
    opened_at: '2026-12-30T10:00:00Z',
    created_at: '2026-12-30T10:00:00Z',
    ...over,
  }) as ApexSetup;

describe('signalLevels & live chart overlays', () => {
  it('marks entry, stop and first target, only for this instrument and only when unlocked', () => {
    const levels = signalLevels([setup({}), setup({ symbol: 'EURUSD' }), setup({ locked: true, entry_price: null })], 'XAUUSD', 'en');
    expect(levels).toEqual([
      { price: 2400, kind: 'entry', title: 'Entry' },
      { price: 2390, kind: 'stop', title: 'Stop' },
      { price: 2415, kind: 'target', title: 'Target' },
    ]);
  });

  it('builds rich focused overlay with solid entry, TP1/TP2, shaded zones, and entry markers', () => {
    const s1 = setup({ setup_id: 'a', entry_price: 3600, initial_sl: 3580, current_sl: 3600, state: 'partial_be', partial_tp1_price: 3624, tp_price: 3648, sl_dist: 20 });
    const s2 = setup({ setup_id: 'b', direction: 'sell', entry_price: 3620, initial_sl: 3640, current_sl: 3640, sl_dist: 20 });

    const out = buildTradeChartOverlay([s1, s2], 'XAUUSD', 'ar', { focusedId: 'a', showTrades: true, showZones: true, livePrice: 3612 });
    expect(out.focusedSetup?.setup_id).toBe('a');
    expect(out.levels.some((l) => l.kind === 'entry' && l.lineStyle === 'solid' && l.lineWidth === 2)).toBe(true);
    expect(out.levels.some((l) => l.kind === 'stopSafe')).toBe(true);
    expect(out.levels.some((l) => l.kind === 'initialStop' && l.price === 3580)).toBe(true);
    expect(out.levels.some((l) => l.kind === 'target' && l.price === 3624)).toBe(true);
    expect(out.levels.some((l) => l.kind === 'target2' && l.price === 3648)).toBe(true);
    // Risk-free trade only draws reward zone (no red risk zone).
    expect(out.tradeZones?.zones).toEqual([{ low: 3600, high: 3648, kind: 'tp' }]);
    expect(out.markers).toHaveLength(2);
  });

  it('respects hiddenIds and showTrades toggle cleanly', () => {
    const s1 = setup({ setup_id: 'a' });
    expect(buildTradeChartOverlay([s1], 'XAUUSD', 'en', { showTrades: false }).levels).toEqual([]);
    expect(buildTradeChartOverlay([s1], 'XAUUSD', 'en', { hiddenIds: new Set(['a']) }).levels).toEqual([]);
  });

  it('converts nearest radar triggers into deduplicated dotted chart levels', () => {
    const radar: ApexRadar = {
      symbol: 'XAUUSD',
      ts: '2026-12-30T10:00:00Z',
      close_price: 3575,
      data: {
        near_misses: [
          { pillar: 'P03_Round50_AI', direction: 'buy', trigger_level: 3600, distance_usd: 25 },
          { pillar: 'P10_Round100_AI', direction: 'buy', trigger_price: 3600, distance_usd: 25 },
          { pillar: 'P15_VWAPRec_AI', direction: 'sell', trigger_level: 3541.56, distance_usd: 33.44 },
        ],
      },
    };
    const lv = buildRadarLevels(radar, 'XAUUSD', 'ar');
    expect(lv).toHaveLength(2);
    expect(lv[0]).toMatchObject({ price: 3600, kind: 'radar', lineStyle: 'dotted' });
    expect(lv[0]!.title).not.toContain('P03_');
    expect(lv[1]).toMatchObject({ price: 3541.56, kind: 'radar', lineStyle: 'dotted' });
  });
});
