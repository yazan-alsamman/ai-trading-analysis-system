import { Eye, EyeOff, Lock } from 'lucide-react';
import { Link } from 'react-router';
import { Badge } from '@/components/ui/Badge';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/StateViews';
import type { ApexOpenPage, ApexOverview, ApexSetup } from '@/domain/apex';
import type { Resource } from '@/hooks/useResource';
import { cn } from '@/lib/cn';
import { formatNumber, formatR } from '@/lib/format';
import { strategyTitle, type UiLang } from './apexText';
import { Num, SideBadge } from './apexUi';
import { firstTarget } from './signalLevels';
import { computeLiveTradeMetrics } from './tradeMetrics';

interface Props {
  open: Resource<ApexOpenPage>;
  overview: Resource<ApexOverview>;
  lang: UiLang;
  /** Only the signals of one instrument, e.g. the one on the chart. */
  symbol?: string;
  /** Show at most this many; the rest are one click away on the Signals page. */
  limit?: number;
  /** Current live market price for floating R badges. */
  livePrice?: number | null;
  /** Interactive chart mode: highlight the selected trade and let users switch/hide trades on the chart. */
  selectedId?: string | null;
  hiddenIds?: ReadonlySet<string>;
  onSelect?: (setup: ApexSetup) => void;
  onToggleVisible?: (setupId: string) => void;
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

function Row({
  setup,
  lang,
  livePrice,
  selected,
  hidden,
  onSelect,
  onToggleVisible,
}: {
  setup: ApexSetup;
  lang: UiLang;
  livePrice?: number | null;
  selected: boolean;
  hidden: boolean;
  onSelect?: (setup: ApexSetup) => void;
  onToggleVisible?: (setupId: string) => void;
}) {
  const ar = lang === 'ar';
  const metrics = !setup.locked ? computeLiveTradeMetrics(setup, livePrice ?? null) : null;
  const content = (
    <>
      <span className="flex flex-wrap items-center gap-2 text-sm">
        <SideBadge direction={setup.direction} lang={lang} />
        <strong className="text-fg">{setup.symbol}</strong>
        <span className="min-w-0 truncate text-fg-2">{strategyTitle(setup.pillar, lang)}</span>
        {metrics?.floatingR != null && (
          <Badge tone={metrics.floatingR > 0 ? 'up' : metrics.floatingR < 0 ? 'down' : 'neutral'} className="ms-auto">
            <Num>{formatR(metrics.floatingR)}</Num>
          </Badge>
        )}
      </span>
      {setup.locked ? (
        <span className="flex items-center gap-1.5 text-sm text-fg-2">
          <Lock aria-hidden className="size-3.5 text-warning" />
          {ar ? 'الأسعار للمشتركين' : 'Prices are for subscribers'}
        </span>
      ) : (
        <dl className="grid grid-cols-3 gap-3 text-fg">
          <Level label={ar ? 'الدخول' : 'Entry'} value={setup.entry_price} />
          <Level label={ar ? 'الوقف' : 'Stop'} value={setup.current_sl} className={metrics?.isRiskFree ? 'text-up' : 'text-down'} />
          <Level label={ar ? 'الهدف' : 'Target'} value={firstTarget(setup)} className="text-up" />
        </dl>
      )}
    </>
  );

  if (!onSelect) {
    return (
      <li>
        <Link to="/signals" className="flex flex-col gap-2 px-4 py-3 hover:bg-hover">
          {content}
        </Link>
      </li>
    );
  }

  return (
    <li className={cn('relative transition-colors', selected ? 'bg-selected/70' : 'hover:bg-hover', hidden && 'opacity-55')}>
      <div className={cn('flex items-start gap-2 px-3 py-3', selected && 'border-s-2 border-accent')}>
        <button
          type="button"
          onClick={() => onSelect(setup)}
          aria-pressed={selected}
          className="flex min-w-0 flex-1 flex-col gap-2 text-start focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          {content}
        </button>
        {!setup.locked && onToggleVisible && (
          <button
            type="button"
            onClick={() => onToggleVisible(setup.setup_id)}
            title={hidden ? (ar ? 'إظهار على الشارت' : 'Show on chart') : ar ? 'إخفاء عن الشارت' : 'Hide from chart'}
            aria-label={hidden ? (ar ? 'إظهار على الشارت' : 'Show on chart') : ar ? 'إخفاء عن الشارت' : 'Hide from chart'}
            aria-pressed={!hidden}
            className="mt-0.5 inline-flex size-7 shrink-0 items-center justify-center rounded-md text-fg-3 hover:bg-inset hover:text-fg"
          >
            {hidden ? <EyeOff className="size-4" /> : <Eye className="size-4 text-accent" />}
          </button>
        )}
      </div>
    </li>
  );
}

/** Open signals in short: side, strategy and the three prices. Interactive when mounted beside the chart. */
export function OpenSignalsList({
  open,
  overview,
  lang,
  symbol,
  limit = 3,
  livePrice = null,
  selectedId = null,
  hiddenIds,
  onSelect,
  onToggleVisible,
}: Props) {
  const ar = lang === 'ar';
  if (open.status === 'loading') return <SkeletonRows rows={3} className="p-4" />;
  if (open.status === 'error' && !open.data) return <ErrorState error={open.error} onRetry={open.reload} compact />;
  const items = (open.data?.items ?? []).filter((s) => !symbol || s.symbol === symbol);
  if (items.length === 0)
    return (
      <EmptyState
        compact
        title={ar ? 'لا توجد إشارات مفتوحة الآن' : 'No open signals right now'}
        {...(overview.data?.heartbeat_stale
          ? { description: ar ? 'المحرك غير متصل، لذلك لن تظهر إشارات جديدة حتى يعود.' : 'The engine is offline, so no new signal can appear until it is back.' }
          : {})}
      />
    );
  return (
    <ul className="flex flex-col divide-y divide-line">
      {items.slice(0, limit).map((s) => (
        <Row
          key={s.setup_id}
          setup={s}
          lang={lang}
          livePrice={livePrice}
          selected={selectedId === s.setup_id}
          hidden={Boolean(hiddenIds?.has(s.setup_id))}
          {...(onSelect ? { onSelect } : {})}
          {...(onToggleVisible ? { onToggleVisible } : {})}
        />
      ))}
    </ul>
  );
}
