import { usePreferences } from '@/app/contexts';
import { EmptyState, ErrorState, Loading, OfflineState, Skeleton } from '@/components/ui/StateViews';
import type { Instrument } from '@/domain/instruments';
import type { Opportunity } from '@/domain/opportunity';
import { PriceChart, type ChartLevel, type TradeEntryMarker, type TradeZoneOverlay } from '@/features/chart/PriceChart';
import { tr } from '@/lib/i18n';
import { useOnlineStatus } from '@/hooks/useEnvironment';
import type { LiveCandles } from '@/hooks/useMarketData';

interface Props {
  instrument: Instrument;
  live: LiveCandles;
  opportunity?: Opportunity | null;
  showForecast?: boolean;
  levels?: readonly ChartLevel[];
  tradeZones?: TradeZoneOverlay | null;
  tradeMarkers?: readonly TradeEntryMarker[];
  includeLevelsInScale?: boolean;
}

/** The chart of the active workspace, or why there is none (loading, offline, failed, no history). */
export function ChartArea({
  instrument,
  live,
  opportunity = null,
  showForecast = false,
  levels,
  tradeZones,
  tradeMarkers,
  includeLevelsInScale,
}: Props) {
  const { activeWorkspace: ws, resolvedTheme, timeZone } = usePreferences();
  const online = useOnlineStatus();
  const series = live.resource.data;

  if (live.resource.status === 'loading')
    return (
      <Loading label={tr('Loading {0} {1} chart', [instrument.display, ws.timeframe])}>
        <div className="flex h-full flex-col gap-3 p-4">
          <Skeleton className="h-4 w-64" />
          <Skeleton className="w-full flex-1" />
        </div>
      </Loading>
    );
  if (live.resource.status === 'error' && !series)
    return online ? (
      <ErrorState error={live.resource.error} onRetry={live.resource.reload} title={tr('Could not load {0} {1} candles', [instrument.display, ws.timeframe])} />
    ) : (
      <OfflineState />
    );
  if (live.candles.length === 0)
    return <EmptyState title={tr('No price history')} description={tr('No candles are available for {0} on {1}.', [instrument.display, ws.timeframe])} />;
  return (
    // Time runs left to right on a chart in every language.
    <div dir="ltr" className="h-full">
      <PriceChart
        instrument={instrument}
        timeframe={ws.timeframe}
        candles={live.candles}
        chartType={ws.chartType}
        indicators={ws.indicators}
        opportunity={opportunity}
        showForecast={showForecast}
        {...(levels ? { levels } : {})}
        {...(tradeZones !== undefined ? { tradeZones } : {})}
        {...(tradeMarkers ? { tradeMarkers } : {})}
        {...(includeLevelsInScale !== undefined ? { includeLevelsInScale } : {})}
        timeZone={timeZone}
        theme={resolvedTheme}
        volumeKind={series?.volumeKind ?? 'tick'}
        provenance={series?.provenance ?? 'demo'}
      />
    </div>
  );
}
