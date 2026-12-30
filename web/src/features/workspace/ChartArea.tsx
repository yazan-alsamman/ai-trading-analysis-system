import { usePreferences } from '@/app/contexts';
import { EmptyState, ErrorState, Loading, OfflineState, Skeleton } from '@/components/ui/StateViews';
import type { Instrument } from '@/domain/instruments';
import type { Opportunity } from '@/domain/opportunity';
import { PriceChart, type ChartLevel } from '@/features/chart/PriceChart';
import { useOnlineStatus } from '@/hooks/useEnvironment';
import type { LiveCandles } from '@/hooks/useMarketData';

interface Props {
  instrument: Instrument;
  live: LiveCandles;
  opportunity?: Opportunity | null;
  showForecast?: boolean;
  levels?: readonly ChartLevel[];
}

/** The chart of the active workspace, or why there is none (loading, offline, failed, no history). */
export function ChartArea({ instrument, live, opportunity = null, showForecast = false, levels }: Props) {
  const { activeWorkspace: ws, resolvedTheme, timeZone } = usePreferences();
  const online = useOnlineStatus();
  const series = live.resource.data;

  if (live.resource.status === 'loading')
    return (
      <Loading label={`Loading ${instrument.display} ${ws.timeframe} chart`}>
        <div className="flex h-full flex-col gap-3 p-4">
          <Skeleton className="h-4 w-64" />
          <Skeleton className="w-full flex-1" />
        </div>
      </Loading>
    );
  if (live.resource.status === 'error' && !series)
    return online ? (
      <ErrorState error={live.resource.error} onRetry={live.resource.reload} title={`Could not load ${instrument.display} ${ws.timeframe} candles`} />
    ) : (
      <OfflineState />
    );
  if (live.candles.length === 0)
    return <EmptyState title="No price history" description={`No candles are available for ${instrument.display} on ${ws.timeframe}.`} />;
  return (
    <PriceChart
      instrument={instrument}
      timeframe={ws.timeframe}
      candles={live.candles}
      chartType={ws.chartType}
      indicators={ws.indicators}
      opportunity={opportunity}
      showForecast={showForecast}
      {...(levels ? { levels } : {})}
      timeZone={timeZone}
      theme={resolvedTheme}
      volumeKind={series?.volumeKind ?? 'tick'}
      provenance={series?.provenance ?? 'demo'}
    />
  );
}
