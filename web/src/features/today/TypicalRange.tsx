import type { UiLang } from '@/features/apex/apexText';
import { Num } from '@/features/apex/apexUi';
import type { VolatilityToday } from '@/domain/aiInsights';
import type { Resource } from '@/hooks/useResource';
import { formatNumber } from '@/lib/format';

/** One figure: how far price usually travels between the day's low and high. Absent until the server publishes it. */
export function TypicalRange({ range, lang }: { range: Resource<VolatilityToday | null>; lang: UiLang }) {
  const ar = lang === 'ar';
  const usd = range.data?.status === 'ok' ? range.data.rangeUsd : null;
  if (!usd || usd.p20 === null || usd.p80 === null) return null;
  const level = range.data?.levelLabel?.[lang];
  return (
    <div>
      <dt className="text-xs text-fg-3">{ar ? 'الحركة المعتادة اليوم' : 'Typical move today'}</dt>
      <dd className="mt-0.5 text-base font-semibold text-fg">
        <Num>
          ${formatNumber(usd.p20, 0)} – ${formatNumber(usd.p80, 0)}
        </Num>
      </dd>
      <dd className="text-xs text-fg-3">
        {level && `${level} · `}
        {ar ? 'بين أدنى وأعلى سعر، بلا اتجاه' : 'low to high, no direction'}
      </dd>
    </div>
  );
}
