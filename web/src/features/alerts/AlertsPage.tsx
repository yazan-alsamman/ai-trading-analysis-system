import { BellPlus, Pause, Pencil, Play, RotateCcw, Trash2 } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { usePreferences, useServices, useToast } from '@/app/contexts';
import { appEvents } from '@/app/events';
import { Badge, DemoBadge } from '@/components/ui/Badge';
import { Button, IconButton } from '@/components/ui/Button';
import { ConfirmDialog } from '@/components/ui/Dialog';
import { Page, PageHeader, Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, Loading, SkeletonRows } from '@/components/ui/StateViews';
import { TableRegion, Td, Th } from '@/components/ui/Table';
import { CHANNEL_LABELS, CONDITION_LABELS, type PriceAlert, type PriceAlertDraft } from '@/domain/alerts';
import { getInstrument, type InstrumentSymbol } from '@/domain/instruments';
import { tr } from '@/lib/i18n';
import { useLiveQuotes } from '@/hooks/useMarketData';
import { useHashScroll } from '@/hooks/useHashScroll';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useResource } from '@/hooks/useResource';
import { formatDate, formatPips, formatPrice } from '@/lib/format';
import { userMessage } from '@/services/errors';
import { AlertHistoryPanel } from './AlertHistoryPanel';
import { OldEngineAlerts } from './OldEngineAlerts';
import { OpportunityNotifications } from './OpportunityNotifications';
import { SignalAlertSettings } from './SignalAlertSettings';
import { PriceAlertDialog } from './PriceAlertDialog';

const STATUS_TONE = { active: 'accent', paused: 'neutral', triggered: 'info' } as const;
const STATUS_LABEL = { active: 'Active', paused: 'Paused', triggered: 'Triggered' } as const;

export function AlertsPage() {
  usePageTitle(tr('Alerts'));
  useHashScroll();
  const services = useServices();
  const { timeZone } = usePreferences();
  const { notify } = useToast();
  const quotes = useLiveQuotes();
  const alerts = useResource('alerts', (signal) => services.alerts.list({ signal }));
  const [editing, setEditing] = useState<PriceAlert | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [deleting, setDeleting] = useState<PriceAlert | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  // Stay in sync with the alert monitor (an alert may fire while this page is open).
  const reloadAlerts = alerts.reload;
  useEffect(() => appEvents.on('alerts-changed', reloadAlerts), [reloadAlerts]);

  const quoteMap = quotes.quotes;
  const currentPrice = useCallback((symbol: InstrumentSymbol) => quoteMap.get(symbol)?.price, [quoteMap]);
  const isDemo = services.source === 'demo';

  const save = async (draft: PriceAlertDraft) => {
    if (editing) {
      const updated = await services.alerts.update(editing.id, draft);
      alerts.setData((list) => (list ?? []).map((a) => (a.id === updated.id ? updated : a)));
      notify(tr('Alert updated.'), 'success');
      appEvents.emit('alerts-changed');
    } else {
      const created = await services.alerts.create(draft);
      alerts.setData((list) => [created, ...(list ?? [])]);
      notify(tr('Alert created for {0}.', [getInstrument(created.symbol).display]), 'success');
      appEvents.emit('alerts-changed');
    }
  };

  const toggleStatus = async (alert: PriceAlert) => {
    setBusyId(alert.id);
    try {
      const updated = await services.alerts.update(alert.id, { status: alert.status === 'active' ? 'paused' : 'active' });
      alerts.setData((list) => (list ?? []).map((a) => (a.id === updated.id ? updated : a)));
      appEvents.emit('alerts-changed');
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setBusyId(null);
    }
  };

  const confirmDelete = async () => {
    if (!deleting) return;
    setBusyId(deleting.id);
    try {
      await services.alerts.remove(deleting.id);
      alerts.setData((list) => (list ?? []).filter((a) => a.id !== deleting.id));
      notify(tr('Alert deleted.'), 'info');
      appEvents.emit('alerts-changed');
      setDeleting(null);
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setBusyId(null);
    }
  };

  const openNew = () => {
    setEditing(null);
    setDialogOpen(true);
  };

  return (
    <Page width="reading">
      <PageHeader
        title={tr('Alerts')}
        meta={isDemo && <DemoBadge label={tr('Stored locally')} detail={tr('Demo: alerts are kept in this browser. Delivery needs the backend notification service.')} />}
        description={
          isDemo
            ? tr('Get notified when a pair reaches a price level, or when the AI detects an opportunity matching your criteria. Alerts notify only — they never open or close trades.')
            : tr('Signals from the engine and prices you choose.')
        }
        actions={
          <Button variant="primary" icon={BellPlus} onClick={openNew}>{tr('New price alert')}</Button>
        }
      />

      {!isDemo && <SignalAlertSettings />}

      <Panel title={tr('Price alerts')} meta={alerts.data && <span>{tr('{0} total', [alerts.data.length])}</span>} flush>
        {alerts.status === 'loading' ? (
          <Loading label={tr('Loading alerts')}>
            <SkeletonRows rows={3} className="p-4" />
          </Loading>
        ) : alerts.status === 'error' && !alerts.data ? (
          <ErrorState error={alerts.error} onRetry={alerts.reload} compact />
        ) : (alerts.data?.length ?? 0) === 0 ? (
          <EmptyState
            title={tr('No price alerts yet')}
            description={tr('Create an alert to be notified when a pair crosses a level you choose.')}
            action={
              <Button size="sm" icon={BellPlus} onClick={openNew}>{tr('New price alert')}</Button>
            }
          />
        ) : (
          <TableRegion label={tr('Price alerts table')}>
            <thead>
              <tr>
                <Th>{tr('Instrument')}</Th>
                <Th>{tr('Condition')}</Th>
                <Th numeric>{tr('Level')}</Th>
                <Th numeric>{tr('Current')}</Th>
                <Th numeric>{tr('Distance')}</Th>
                <Th>{tr('Channels')}</Th>
                <Th>{tr('Status')}</Th>
                <Th>{tr('Created')}</Th>
                <Th>
                  <span className="sr-only">{tr('Actions')}</span>
                </Th>
              </tr>
            </thead>
            <tbody>
              {(alerts.data ?? []).map((a) => {
                const inst = getInstrument(a.symbol);
                const price = currentPrice(a.symbol);
                return (
                  <tr key={a.id} className="hover:bg-hover">
                    <Td className="font-medium">
                      {inst.display}
                      {a.note && <span className="block max-w-56 truncate text-xs font-normal text-fg-3">{a.note}</span>}
                    </Td>
                    <Td className="text-fg-2">{CONDITION_LABELS[a.condition]}</Td>
                    <Td numeric>{formatPrice(a.price, inst.pricePrecision)}</Td>
                    <Td numeric className="text-fg-2">
                      {formatPrice(price, inst.pricePrecision)}
                    </Td>
                    <Td numeric className="text-fg-2">
                      {price === undefined ? '—' : formatPips(a.price - price, inst.pipSize)}
                    </Td>
                    <Td className="text-fg-2">{services.source === 'api' ? tr('Your notification settings') : a.channels.map((c) => CHANNEL_LABELS[c]).join(', ')}</Td>
                    <Td>
                      <Badge tone={STATUS_TONE[a.status]}>{STATUS_LABEL[a.status]}</Badge>
                    </Td>
                    <Td className="num text-fg-2">{formatDate(a.createdAt, timeZone)}</Td>
                    <Td>
                      <div className="flex justify-end gap-0.5">
                        <IconButton
                          icon={a.status === 'active' ? Pause : a.status === 'triggered' ? RotateCcw : Play}
                          label={
                            a.status === 'active'
                              ? tr('Pause alert for {0}', [inst.display])
                              : a.status === 'triggered'
                                ? tr('Re-arm alert for {0}', [inst.display])
                                : tr('Resume alert for {0}', [inst.display])
                          }
                          size="sm"
                          disabled={busyId === a.id}
                          onClick={() => toggleStatus(a)}
                          tooltipSide="left"
                        />
                        <IconButton
                          icon={Pencil}
                          disabled={a.condition !== 'crosses_above' && a.condition !== 'crosses_below'}
                          label={a.condition === 'crosses_above' || a.condition === 'crosses_below' ? tr('Edit alert for {0}', [inst.display]) : tr('This alert type is edited in the app that created it')}
                          size="sm"
                          onClick={() => {
                            setEditing(a);
                            setDialogOpen(true);
                          }}
                          tooltipSide="left"
                        />
                        <IconButton icon={Trash2} label={tr('Delete alert for {0}', [inst.display])} size="sm" onClick={() => setDeleting(a)} tooltipSide="left" />
                      </div>
                    </Td>
                  </tr>
                );
              })}
            </tbody>
          </TableRegion>
        )}
      </Panel>

      {!isDemo && <AlertHistoryPanel />}

      {isDemo ? (
        <OpportunityNotifications />
      ) : (
        <OldEngineAlerts />
      )}

      <PriceAlertDialog
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        alert={editing}
        currentPrice={currentPrice}
        onSubmit={save}
        provenanceLabel={isDemo ? 'simulated' : null}
      />
      <ConfirmDialog
        open={deleting !== null}
        title={tr('Delete price alert?')}
        description={
          deleting
            ? tr('The alert for {0} {1} {2} will be removed. This cannot be undone.', [getInstrument(deleting.symbol).display, CONDITION_LABELS[deleting.condition].toLowerCase(), formatPrice(deleting.price, getInstrument(deleting.symbol).pricePrecision)])
            : ''
        }
        confirmLabel={tr('Delete alert')}
        busy={busyId !== null && busyId === deleting?.id}
        onConfirm={confirmDelete}
        onCancel={() => setDeleting(null)}
      />
    </Page>
  );
}
