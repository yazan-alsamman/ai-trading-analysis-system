import { describe, expect, it } from 'vitest';
import type { ApexRadar, ApexSetup } from '@/domain/apex';
import type { ExtractedSignal } from '@/domain/signalDetector';
import { crossCheckSignalWithEngine } from './crossCheck';

const ext = (over: Partial<ExtractedSignal> = {}): ExtractedSignal => ({
  symbol: 'XAUUSD',
  direction: 'BUY',
  entry_price: 3600,
  entry_zone: null,
  stop_loss: 3585,
  take_profits: [3630],
  has_open_or_trailing_sl: false,
  hype_phrases: [],
  is_pure_advertisement: false,
  ...over,
});

const openSetup = (direction: 'buy' | 'sell'): ApexSetup =>
  ({ setup_id: `s-${direction}`, symbol: 'XAUUSD', direction, pillar: 'P03_Round50_AI' }) as ApexSetup;

describe('crossCheckSignalWithEngine', () => {
  it('returns aligned when engine holds an open gold position in the same direction', () => {
    const res = crossCheckSignalWithEngine(ext({ direction: 'BUY' }), 3600, [openSetup('buy')], null, 'ar');
    expect(res?.status).toBe('aligned');
  });

  it('returns conflicting when engine holds an open gold position in the opposite direction', () => {
    const res = crossCheckSignalWithEngine(ext({ direction: 'BUY' }), 3600, [openSetup('sell')], null, 'ar');
    expect(res?.status).toBe('conflicting');
  });

  it('matches nearby Radar level when no open trade exists without leaking pillar codes', () => {
    const radar: ApexRadar = {
      symbol: 'XAUUSD',
      ts: '2026-12-31T10:00:00Z',
      close_price: 3592,
      data: { near_misses: [{ pillar: 'P03_Round50_AI', direction: 'buy', trigger_price: 3600, distance_usd: 8 }] },
    };
    const res = crossCheckSignalWithEngine(ext({ direction: 'BUY' }), 3598, [], radar, 'ar');
    expect(res?.status).toBe('radar_near');
    expect(res?.detailAr).not.toContain('P03_');
    expect(res?.detailAr).toContain('3,600.00');
  });

  it('returns null for non-gold symbols', () => {
    expect(crossCheckSignalWithEngine(ext({ symbol: 'EURUSD' }), 1.1, [openSetup('buy')], null, 'en')).toBeNull();
  });
});
