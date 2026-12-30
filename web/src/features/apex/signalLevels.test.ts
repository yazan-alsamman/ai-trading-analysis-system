import { expect, it } from 'vitest';
import type { ApexSetup } from '@/domain/apex';
import { signalLevels } from './signalLevels';

const setup = (over: Partial<ApexSetup>) => ({ symbol: 'XAUUSD', locked: false, entry_price: 2400, current_sl: 2390, tp_price: 2430, partial_tp1_price: 2415, multi_tp: null, personal_plan: null, ...over }) as ApexSetup;

it('marks entry, stop and first target, only for this instrument and only when unlocked', () => {
  const levels = signalLevels([setup({}), setup({ symbol: 'EURUSD' }), setup({ locked: true, entry_price: null })], 'XAUUSD', 'en');
  expect(levels).toEqual([
    { price: 2400, kind: 'entry', title: 'Entry' },
    { price: 2390, kind: 'stop', title: 'Stop' },
    { price: 2415, kind: 'target', title: 'Target' },
  ]);
});
