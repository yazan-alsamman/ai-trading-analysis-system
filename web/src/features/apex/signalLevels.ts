import type { ApexSetup } from '@/domain/apex';
import type { ChartLevel } from '@/features/chart/PriceChart';
import type { UiLang } from './apexText';

/** More signals than this would bury the candles under lines; the list beside the chart has them all. */
const MAX_ON_CHART = 2;

/** The first target of the plan that fits this trader. */
export function firstTarget(setup: ApexSetup): number | null {
  const plan = setup.multi_tp?.options?.[setup.personal_plan?.recommended_tp_choice ?? setup.multi_tp.official_choice];
  return plan?.tp1_price ?? setup.partial_tp1_price ?? setup.tp_price;
}

/** Entry, current stop and first target of the open signals on one instrument. Locked signals have no prices to draw. */
export function signalLevels(setups: readonly ApexSetup[], symbol: string, lang: UiLang): ChartLevel[] {
  const ar = lang === 'ar';
  const shown = setups.filter((s) => s.symbol === symbol && !s.locked).slice(0, MAX_ON_CHART);
  return shown.flatMap((s, i) => {
    const n = shown.length > 1 ? ` ${i + 1}` : '';
    const all: { price: number | null; kind: ChartLevel['kind']; title: string }[] = [
      { price: s.entry_price, kind: 'entry', title: (ar ? 'الدخول' : 'Entry') + n },
      { price: s.current_sl, kind: 'stop', title: (ar ? 'الوقف' : 'Stop') + n },
      { price: firstTarget(s), kind: 'target', title: (ar ? 'الهدف' : 'Target') + n },
    ];
    return all.filter((l): l is ChartLevel => l.price !== null);
  });
}
