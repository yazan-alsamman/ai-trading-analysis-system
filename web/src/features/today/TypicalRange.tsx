import type { UiLang } from '@/features/apex/apexText';
import { Num } from '@/features/apex/apexUi';
import type { VolatilityToday } from '@/domain/aiInsights';
import type { Resource } from '@/hooks/useResource';
import { cn } from '@/lib/cn';
import { formatNumber } from '@/lib/format';

/** How far price usually travels between the day's low and high, plus how much of that range is already used today. */
export function TypicalRange({
  range,
  lang,
  currentRangeUsd = null,
}: {
  range: Resource<VolatilityToday | null>;
  lang: UiLang;
  currentRangeUsd?: number | null;
}) {
  const ar = lang === 'ar';
  const usd = range.data?.status === 'ok' ? range.data.rangeUsd : null;
  if (!usd || usd.p20 === null || usd.p80 === null) return null;
  const level = range.data?.levelLabel?.[lang];
  const mid = (usd.p20 + usd.p80) / 2;
  const usedPct = currentRangeUsd != null && mid > 0 ? Math.round((currentRangeUsd / mid) * 100) : null;
  const barWidth = usedPct != null ? Math.min(100, Math.max(4, usedPct)) : 0;

  return (
    <div className="min-w-44">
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
      {usedPct != null && currentRangeUsd != null && (
        <dd className="mt-1.5 flex flex-col gap-1">
          <div className="flex items-center justify-between text-[11px] text-fg-3">
            <span>
              {ar ? 'استهلاك مدى اليوم' : 'Day range used'}{' '}
              <Num className={cn('font-semibold', usedPct >= 115 ? 'text-warning' : 'text-fg')}>{usedPct}%</Num>
            </span>
            <Num>${formatNumber(currentRangeUsd, 0)}</Num>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-inset" aria-hidden>
            <div
              className={cn('h-full rounded-full transition-all', usedPct >= 115 ? 'bg-warning' : 'bg-accent')}
              style={{ width: `${barWidth}%` }}
            />
          </div>
        </dd>
      )}
    </div>
  );
}
