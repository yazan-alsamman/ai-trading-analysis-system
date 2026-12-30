import { Lock } from 'lucide-react';
import { Link } from 'react-router';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/StateViews';
import type { ApexOpenPage, ApexOverview, ApexSetup } from '@/domain/apex';
import type { Resource } from '@/hooks/useResource';
import { formatNumber } from '@/lib/format';
import { strategyTitle, type UiLang } from './apexText';
import { Num, SideBadge } from './apexUi';

interface Props {
  open: Resource<ApexOpenPage>;
  overview: Resource<ApexOverview>;
  lang: UiLang;
  /** Only the signals of one instrument, e.g. the one on the chart. */
  symbol?: string;
  /** Show at most this many; the rest are one click away on the Signals page. */
  limit?: number;
}

function Level({ label, value, className }: { label: string; value: number | null | undefined; className?: string }) {
  return (
    <div>
      <dt className="text-xs text-fg-3">{label}</dt>
      <dd className="text-sm font-semibold">
        <Num {...(className ? { className } : {})}>{value == null ? '—' : formatNumber(value, 2)}</Num>
      </dd>
    </div>
  );
}

function Row({ setup, lang }: { setup: ApexSetup; lang: UiLang }) {
  const ar = lang === 'ar';
  const target = setup.multi_tp?.options?.[setup.personal_plan?.recommended_tp_choice ?? setup.multi_tp.official_choice];
  return (
    <li>
      <Link to="/signals" className="flex flex-col gap-2 px-4 py-3 hover:bg-hover">
        <span className="flex flex-wrap items-center gap-2 text-sm">
          <SideBadge direction={setup.direction} lang={lang} />
          <strong className="text-fg">{setup.symbol}</strong>
          <span className="text-fg-2">{strategyTitle(setup.pillar, lang)}</span>
        </span>
        {setup.locked ? (
          <span className="flex items-center gap-1.5 text-sm text-fg-2">
            <Lock aria-hidden className="size-3.5 text-warning" />
            {ar ? 'الأسعار للمشتركين' : 'Prices are for subscribers'}
          </span>
        ) : (
          <dl className="grid grid-cols-3 gap-3 text-fg">
            <Level label={ar ? 'الدخول' : 'Entry'} value={setup.entry_price} />
            <Level label={ar ? 'الوقف' : 'Stop'} value={setup.current_sl} className="text-down" />
            <Level label={ar ? 'الهدف' : 'Target'} value={target?.tp1_price ?? setup.partial_tp1_price ?? setup.tp_price} className="text-up" />
          </dl>
        )}
      </Link>
    </li>
  );
}

/** Open signals in short: side, strategy and the three prices. The full card is on the Signals page. */
export function OpenSignalsList({ open, overview, lang, symbol, limit = 3 }: Props) {
  const ar = lang === 'ar';
  if (open.status === 'loading') return <SkeletonRows rows={3} className="p-4" />;
  if (open.status === 'error' && !open.data) return <ErrorState error={open.error} onRetry={open.reload} compact />;
  const items = (open.data?.items ?? []).filter((s) => !symbol || s.symbol === symbol);
  if (items.length === 0)
    return (
      <EmptyState
        compact
        title={ar ? 'لا توجد إشارات مفتوحة الآن' : 'No open signals right now'}
        {...(overview.data?.heartbeat_stale ? { description: ar ? 'المحرك غير متصل، لذلك لن تظهر إشارات جديدة حتى يعود.' : 'The engine is offline, so no new signal can appear until it is back.' } : {})}
      />
    );
  return (
    <ul className="flex flex-col divide-y divide-line">
      {items.slice(0, limit).map((s) => (
        <Row key={s.setup_id} setup={s} lang={lang} />
      ))}
    </ul>
  );
}
