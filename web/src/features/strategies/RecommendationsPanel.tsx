import { RotateCw } from 'lucide-react';
import { usePreferences, useServices } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Panel } from '@/components/ui/Panel';
import { ErrorState } from '@/components/ui/StateViews';
import { TableRegion, Td, Th } from '@/components/ui/Table';
import { strategyName } from '@/domain/strategySignals';
import { tr } from '@/lib/i18n';
import { useResource } from '@/hooks/useResource';
import { formatDateTime, formatPercent } from '@/lib/format';

/** The open signals of the user's strategies, best track record first. Hidden while there is nothing to rank. */
export function RecommendationsPanel() {
  const services = useServices();
  const { timeZone } = usePreferences();
  const res = useResource('ai:recommendations', (signal) => services.aiInsights.recommendations(10, { signal }));
  // Setups of the older rule-based engine are not ranked here: the platform's signals are on the Signals page.
  const items = (res.data ?? []).filter((r) => r.source !== 'ai');
  if (res.status !== 'error' && items.length === 0) return null;

  return (
    <Panel
      title={tr('Best track record right now')}
      meta={<span>{tr('Open signals of your strategies')}</span>}
      actions={<Button size="sm" icon={RotateCw} onClick={res.reload} loading={res.isRefreshing} disabled={res.status === 'loading'} aria-label={tr('Refresh recommendations')} />}
      flush
    >
      {res.status === 'error' && !res.data ? (
        <ErrorState error={res.error} onRetry={res.reload} compact />
      ) : (
        <TableRegion label={tr('Recommendations')}>
          <thead>
            <tr>
              <Th>{tr('Market')}</Th>
              <Th>{tr('Source')}</Th>
              <Th>{tr('Side')}</Th>
              <Th numeric>{tr('Score')}</Th>
              <Th numeric>{tr('Track record')}</Th>
              <Th>{tr('Why')}</Th>
            </tr>
          </thead>
          <tbody>
            {items.map((r) => (
              <tr key={r.id} className="hover:bg-hover">
                <Td className="font-medium">
                  {r.symbol} <span className="text-fg-3">{r.timeframe}</span>
                  <div className="text-xs font-normal text-fg-3">{formatDateTime(r.generatedAt, timeZone)}</div>
                </Td>
                <Td className="text-fg-2">{strategyName(r.strategyKey)}</Td>
                <Td>
                  <Badge tone={r.direction === 'buy' ? 'up' : 'down'}>{r.direction === 'buy' ? tr('Buy') : tr('Sell')}</Badge>
                </Td>
                <Td numeric className="text-forecast">
                  {formatPercent(r.score)}
                </Td>
                <Td numeric className="text-fg-2">
                  {r.trackRecord.decided > 0 ? tr('{0} of {1}', [formatPercent(r.trackRecord.hitRate), r.trackRecord.decided]) : tr('No history')}
                </Td>
                <Td className="text-xs text-fg-2">{r.scoreReasons.join(' · ') || '—'}</Td>
              </tr>
            ))}
          </tbody>
        </TableRegion>
      )}
      <p className="border-t border-line px-4 py-2 text-xs text-fg-3">{tr('The score ranks your strategies’ open signals by their past results. It is not a probability of profit and not a promise.')}</p>
    </Panel>
  );
}
