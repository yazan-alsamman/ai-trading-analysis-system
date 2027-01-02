import { Activity, CheckCircle2, Radio, RefreshCw, RotateCcw, ShieldCheck, SlidersHorizontal, XCircle } from 'lucide-react';
import { useState } from 'react';
import { usePreferences, useServices, useToast } from '@/app/contexts';
import { Badge, type BadgeTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Dialog } from '@/components/ui/Dialog';
import { Select } from '@/components/ui/Form';
import { JsonView } from '@/components/ui/JsonView';
import { Panel, Stat } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/StateViews';
import { TableRegion, Td, Th } from '@/components/ui/Table';
import type { ApexChallenger, ApexEventItem, ApexPillarHealth } from '@/domain/apex';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useResource } from '@/hooks/useResource';
import { formatDateTime, formatNumber, formatR, formatRelative } from '@/lib/format';
import { userMessage } from '@/services/errors';

const HEALTH_TONE: Record<string, BadgeTone> = {
  healthy: 'up',
  watch: 'warning',
  dampened: 'warning',
  shadow: 'danger',
};

const CHALLENGER_TONE: Record<string, BadgeTone> = {
  promoted: 'up',
  passed_gates: 'accent',
  failed_gates: 'danger',
  rolled_back: 'neutral',
  training: 'info',
};

const EVENT_TONE: Record<string, BadgeTone> = {
  heartbeat: 'up',
  radar_snapshot: 'info',
  signal_detected: 'accent',
  trade_opened: 'up',
  trade_updated: 'warning',
  trade_closed: 'neutral',
};

const EVENT_TYPES = [
  { value: '', label: 'All event types' },
  { value: 'heartbeat', label: 'Heartbeat' },
  { value: 'radar_snapshot', label: 'Radar snapshot' },
  { value: 'signal_detected', label: 'Signal detected' },
  { value: 'trade_opened', label: 'Trade opened' },
  { value: 'trade_updated', label: 'Trade updated' },
  { value: 'trade_closed', label: 'Trade closed' },
] as const;

function asRecord(value: unknown): Record<string, unknown> | null {
  return value && typeof value === 'object' && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
}

function extractRejectCounts(data: Record<string, unknown> | undefined): [string, number][] {
  if (!data) return [];
  const raw = asRecord(data.ea_rejected_counts) ?? asRecord(data.rejected_counts);
  if (!raw) return [];
  return Object.entries(raw)
    .map(([k, v]) => [k, Number(v)] as [string, number])
    .filter(([, n]) => Number.isFinite(n) && n > 0)
    .sort((a, b) => b[1] - a[1]);
}

function challengerGates(c: ApexChallenger): { label: string; pass: boolean }[] {
  const wfPf = Number(c.wf_metrics?.pf ?? 0);
  const stressPf = Number(c.stress_metrics?.pf_40pt ?? c.stress_metrics?.pf ?? 0);
  const maxDd = Number(c.wf_metrics?.max_dd_pct ?? 0);
  const trades = Number(c.wf_metrics?.trades ?? 0);
  const gates: { label: string; pass: boolean }[] = [
    { label: `WF PF ≥ 1.15 (${formatNumber(wfPf, 2)})`, pass: wfPf >= 1.15 },
    { label: `40pt Stress ≥ 1.05 (${formatNumber(stressPf, 2)})`, pass: stressPf >= 1.05 },
  ];
  if (c.placebo_p != null) {
    gates.push({ label: `Placebo p < 0.05 (${formatNumber(c.placebo_p, 4)})`, pass: c.placebo_p < 0.05 });
  }
  if (trades > 0) {
    gates.push({ label: `Trades ≥ 100 (${trades})`, pass: trades >= 100 });
  }
  if (maxDd > 0) {
    gates.push({ label: `DD ≤ 20% (${formatNumber(maxDd, 1)}%)`, pass: maxDd <= 20 });
  }
  return gates;
}

/**
 * Admin governance & live VPS diagnostics console for TRIAD v2 (GOLD APEX v5.06+):
 * 1. Live Windows VPS Heartbeat, EA telemetry & rejection breakdown
 * 2. Raw VPS Push Events explorer (/api/v1/admin/apex/events)
 * 3. Daily Self-Learning Pillar Health Monitor (CUSUM + Bayesian Edge + Override)
 * 4. Human-in-the-Loop Champion vs Challenger Retraining Governance
 */
export function AdminApexPage() {
  usePageTitle('Admin · TRIAD v2');
  const services = useServices();
  const { timeZone } = usePreferences();
  const { notify } = useToast();
  const [eventType, setEventType] = useState('');
  const [inspectEvent, setInspectEvent] = useState<ApexEventItem | null>(null);

  const overview = useResource('admin:apex:overview', (signal) => services.apex.overview({ signal }));
  const latestHb = useResource('admin:apex:hb', (signal) =>
    services.apex.adminEvents({ type: 'heartbeat', limit: 1 }, { signal }),
  );
  const events = useResource(`admin:apex:events:${eventType}`, (signal) =>
    services.apex.adminEvents({ ...(eventType ? { type: eventType } : {}), limit: 30 }, { signal }),
  );
  const health = useResource('admin:apex:health', (signal) => services.apex.adminPillarHealth({ signal }));
  const challengers = useResource('admin:apex:challengers', (signal) =>
    services.apex.adminChallengers({ signal }),
  );
  const [evaluating, setEvaluating] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);

  const refreshDiagnostics = () => {
    overview.reload();
    latestHb.reload();
    events.reload();
  };

  const runEvaluation = async () => {
    setEvaluating(true);
    try {
      const updated = await services.apex.adminEvaluateHealth();
      health.setData(() => updated);
      notify(`Evaluated ${updated.length} TRIAD v2 pillars.`, 'success');
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setEvaluating(false);
    }
  };

  const quickOverride = async (
    row: ApexPillarHealth,
    weight: number | null,
    status: 'healthy' | 'watch' | 'dampened' | 'shadow' | null,
  ) => {
    setBusyId(row.pillar);
    try {
      const updated = await services.apex.adminOverrideHealth(row.pillar, {
        override_weight: weight,
        override_status: status,
        notes: status ? `Admin manual override (${status}, ${weight ?? 'auto'}x)` : 'Override cleared',
      });
      health.setData((prev = []) => prev.map((x) => (x.pillar === updated.pillar ? updated : x)));
      notify(`Updated override for ${row.pillar}.`, 'success');
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setBusyId(null);
    }
  };

  const promote = async (id: string) => {
    setBusyId(id);
    try {
      await services.apex.adminPromoteChallenger(id);
      challengers.reload();
      notify('Challenger promoted! Recompile MT5 EA with its synced .mqh artifact.', 'success');
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setBusyId(null);
    }
  };

  const rollback = async (id: string) => {
    setBusyId(id);
    try {
      await services.apex.adminRollbackChallenger(id);
      challengers.reload();
      notify('Rolled back to baseline Champion v5.06.0.', 'info');
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setBusyId(null);
    }
  };

  const ov = overview.data;
  const hbEvent = latestHb.data?.items[0] ?? null;
  const hbData = hbEvent?.data;
  const rejects = extractRejectCounts(hbData);
  const spreadPts = typeof hbData?.spread_pts === 'number' ? hbData.spread_pts : null;
  const datrUsd = typeof hbData?.datr === 'number' ? hbData.datr : null;
  const eaSource = typeof hbData?.signal_source === 'string' ? hbData.signal_source : null;

  return (
    <div className="flex flex-col gap-5">
      {/* 1. Live VPS Telemetry & EA Diagnostics */}
      <Panel
        title="Live Windows VPS & EA Telemetry"
        meta={
          ov && (
            <span className="inline-flex items-center gap-1.5">
              <Badge tone={ov.heartbeat_stale ? 'warning' : 'up'}>
                <Radio className="size-3" aria-hidden />
                {ov.heartbeat_stale ? 'Stale / Offline' : 'Live'}
              </Badge>
              <span>Engine v{ov.engine_version}</span>
            </span>
          )
        }
        actions={
          <Button size="sm" icon={RefreshCw} loading={overview.isRefreshing || events.isRefreshing} onClick={refreshDiagnostics}>
            Refresh telemetry
          </Button>
        }
      >
        {overview.status === 'loading' && !ov ? (
          <SkeletonRows rows={2} />
        ) : overview.status === 'error' && !ov ? (
          <ErrorState error={overview.error} onRetry={refreshDiagnostics} compact />
        ) : ov ? (
          <div className="flex flex-col gap-4">
            <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
              <Stat
                label="Last heartbeat"
                value={ov.last_heartbeat_at ? formatRelative(Date.parse(ov.last_heartbeat_at)) : 'Never'}
                hint={ov.last_heartbeat_at ? formatDateTime(Date.parse(ov.last_heartbeat_at), timeZone) : undefined}
              />
              <Stat
                label="Last event"
                value={ov.last_event_at ? formatRelative(Date.parse(ov.last_event_at)) : 'None'}
                hint={ov.last_event_at ? formatDateTime(Date.parse(ov.last_event_at), timeZone) : undefined}
              />
              <Stat
                label="Open setups"
                value={<span className="num">{ov.open_setups_count}</span>}
                hint={ov.active_symbols.join(', ') || 'XAUUSD'}
              />
              <Stat
                label="Closed track record"
                value={<span className="num">{ov.closed_summary.trades} trades</span>}
                hint={`Total ${formatR(ov.closed_summary.total_r)} · PF ${ov.closed_summary.profit_factor != null ? formatNumber(ov.closed_summary.profit_factor, 2) : '—'}`}
              />
              <Stat
                label="VPS spread / DATR"
                value={
                  <span className="num">
                    {spreadPts != null ? `${formatNumber(spreadPts, 1)} pt` : '—'}
                    {datrUsd != null ? ` · $${formatNumber(datrUsd, 1)}` : ''}
                  </span>
                }
                hint={eaSource ? `Source: ${eaSource}` : 'From latest heartbeat'}
              />
              <Stat
                label="Events stored"
                value={<span className="num">{events.data ? formatNumber(events.data.total, 0) : '—'}</span>}
                hint="Idempotent VPS push log"
              />
            </dl>

            {rejects.length > 0 && (
              <div className="flex flex-col gap-1.5 rounded-lg border border-line bg-inset px-3 py-2.5">
                <p className="text-xs font-medium text-fg-2">EA Gate Rejections (latest heartbeat window)</p>
                <div className="flex flex-wrap gap-1.5">
                  {rejects.map(([reason, count]) => (
                    <Badge key={reason} tone="warning">
                      {reason}: <span className="num font-semibold">{count}</span>
                    </Badge>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : null}
      </Panel>

      {/* 2. Raw VPS Events Explorer */}
      <Panel
        title="Raw VPS Push Events"
        meta={<span>Latest {events.data?.items.length ?? 0} of {events.data?.total ?? 0} events (/api/v1/admin/apex/events)</span>}
        actions={
          <Select
            aria-label="Filter VPS event type"
            value={eventType}
            onChange={(e) => setEventType(e.target.value)}
            className="h-8 w-44 text-xs"
          >
            {EVENT_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </Select>
        }
        flush
      >
        {events.status === 'loading' ? (
          <SkeletonRows rows={4} className="p-4" />
        ) : events.status === 'error' && !events.data ? (
          <ErrorState error={events.error} onRetry={events.reload} compact />
        ) : !events.data?.items.length ? (
          <EmptyState
            icon={Activity}
            compact
            title="No VPS events match this filter"
            description="Once the Windows VPS sidecar pushes heartbeats, radar snapshots, or trade events, they appear here in real time."
          />
        ) : (
          <TableRegion label="VPS push events">
            <thead>
              <tr>
                <Th>Received</Th>
                <Th>Type</Th>
                <Th>Symbol</Th>
                <Th>Pillar / Setup</Th>
                <Th>Version</Th>
                <Th>
                  <span className="sr-only">Payload</span>
                </Th>
              </tr>
            </thead>
            <tbody>
              {events.data.items.map((ev) => (
                <tr key={ev.event_id} className="hover:bg-hover">
                  <Td className="text-xs text-fg-2" title={formatDateTime(Date.parse(ev.received_at), timeZone)}>
                    {formatDateTime(Date.parse(ev.received_at), timeZone)}
                  </Td>
                  <Td>
                    <Badge tone={EVENT_TONE[ev.type] ?? 'neutral'}>{ev.type}</Badge>
                  </Td>
                  <Td className="font-medium">{ev.symbol}</Td>
                  <Td className="max-w-[240px] truncate text-xs text-fg-2" title={ev.setup_id ?? ev.pillar ?? undefined}>
                    {ev.pillar ?? '—'}
                    {ev.setup_id ? ` · ${ev.setup_id}` : ''}
                  </Td>
                  <Td className="num text-xs text-fg-3">{ev.engine_version}</Td>
                  <Td className="text-end">
                    <Button size="sm" variant="ghost" onClick={() => setInspectEvent(ev)}>
                      Inspect
                    </Button>
                  </Td>
                </tr>
              ))}
            </tbody>
          </TableRegion>
        )}
      </Panel>

      {/* 3. Self-Learning Pillar Health Monitor */}
      <Panel
        title="Self-Learning Pillar Health Monitor"
        meta={<span>CUSUM + Bayesian Edge + Slippage Drift (bounded 0.0x–1.0x auto-dampening)</span>}
        actions={
          <Button size="sm" icon={RefreshCw} loading={evaluating} onClick={runEvaluation}>
            Run Health Audit Now
          </Button>
        }
        flush
      >
        {health.status === 'loading' ? (
          <SkeletonRows rows={5} className="p-4" />
        ) : health.status === 'error' ? (
          <ErrorState error={health.error} onRetry={health.reload} compact />
        ) : !health.data?.length ? (
          <EmptyState
            icon={SlidersHorizontal}
            title="No pillar health snapshots yet"
            description="Click 'Run Health Audit Now' to evaluate all 17 TRIAD v2 pillars."
            compact
          />
        ) : (
          <TableRegion label="APEX pillar health">
            <thead>
              <tr>
                <Th>Pillar</Th>
                <Th>Symbol</Th>
                <Th numeric>Trades</Th>
                <Th numeric>Live PF</Th>
                <Th numeric>CUSUM</Th>
                <Th numeric>Bayes Edge</Th>
                <Th>Status</Th>
                <Th numeric>Weight</Th>
                <Th>Admin Override</Th>
              </tr>
            </thead>
            <tbody>
              {health.data.map((h) => {
                const effStatus = h.override_status ?? h.status;
                const effWeight = h.override_weight ?? h.suggested_weight;
                return (
                  <tr key={h.pillar}>
                    <Td className="font-medium">{h.pillar}</Td>
                    <Td>{h.symbol}</Td>
                    <Td numeric>{h.window_trades}</Td>
                    <Td numeric>{h.live_pf != null ? formatNumber(h.live_pf, 2) : '—'}</Td>
                    <Td numeric>{formatNumber(h.cusum_score, 2)}</Td>
                    <Td numeric>{formatNumber(h.bayesian_edge_prob * 100, 1)}%</Td>
                    <Td>
                      <Badge tone={HEALTH_TONE[effStatus] ?? 'neutral'}>{effStatus}</Badge>
                      {h.override_status && <span className="ml-1 text-xs text-fg-3">(manual)</span>}
                    </Td>
                    <Td numeric className="font-semibold">
                      {formatNumber(effWeight, 2)}x
                    </Td>
                    <Td>
                      <div className="flex flex-wrap gap-1">
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={busyId === h.pillar}
                          onClick={() => quickOverride(h, 0.5, 'dampened')}
                        >
                          0.5x
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={busyId === h.pillar}
                          onClick={() => quickOverride(h, 0.0, 'shadow')}
                        >
                          Shadow
                        </Button>
                        {(h.override_weight !== null || h.override_status !== null) && (
                          <Button
                            size="sm"
                            variant="ghost"
                            disabled={busyId === h.pillar}
                            onClick={() => quickOverride(h, null, null)}
                          >
                            Auto
                          </Button>
                        )}
                      </div>
                    </Td>
                  </tr>
                );
              })}
            </tbody>
          </TableRegion>
        )}
      </Panel>

      {/* 4. Champion vs Challenger Retraining Governance */}
      <Panel
        title="Champion vs Challenger Retraining Governance"
        meta={<span>Baseline Champion: v5.06.0 (cutoff 2025-12-31) · Human-in-the-Loop approval</span>}
        flush
      >
        {challengers.status === 'loading' ? (
          <SkeletonRows rows={3} className="p-4" />
        ) : challengers.status === 'error' ? (
          <ErrorState error={challengers.error} onRetry={challengers.reload} compact />
        ) : !challengers.data?.length ? (
          <EmptyState
            icon={ShieldCheck}
            title="No challenger retraining runs registered yet"
            description="When a Challenger (e.g. v5.07.0 trained through 2026-12-31) completes Purged Walk-Forward, 40pt Stress, and Placebo tests, it appears here for Approve/Promote or Rollback."
            compact
          />
        ) : (
          <TableRegion label="APEX challengers">
            <thead>
              <tr>
                <Th>Version</Th>
                <Th>Cutoff UTC</Th>
                <Th>Status</Th>
                <Th>Acceptance Gates</Th>
                <Th>.mqh Artifact</Th>
                <Th>Actions</Th>
              </tr>
            </thead>
            <tbody>
              {challengers.data.map((c) => (
                <tr key={c.id}>
                  <Td className="font-semibold">{c.version_id}</Td>
                  <Td className="text-xs text-fg-2">{c.train_cutoff_utc.slice(0, 10)}</Td>
                  <Td>
                    <Badge tone={CHALLENGER_TONE[c.status] ?? 'neutral'}>{c.status}</Badge>
                  </Td>
                  <Td>
                    <div className="flex flex-wrap gap-1.5">
                      {challengerGates(c).map((g) => (
                        <Badge key={g.label} tone={g.pass ? 'up' : 'danger'}>
                          {g.pass ? <CheckCircle2 className="size-3" aria-hidden /> : <XCircle className="size-3" aria-hidden />}
                          {g.label}
                        </Badge>
                      ))}
                    </div>
                  </Td>
                  <Td className="max-w-[200px] truncate text-xs text-fg-3">{c.mqh_artifact_path ?? '—'}</Td>
                  <Td>
                    <div className="flex gap-1.5">
                      {c.status === 'passed_gates' && (
                        <Button size="sm" icon={CheckCircle2} loading={busyId === c.id} onClick={() => promote(c.id)}>
                          Promote
                        </Button>
                      )}
                      {c.status === 'promoted' && (
                        <Button size="sm" variant="secondary" icon={RotateCcw} loading={busyId === c.id} onClick={() => rollback(c.id)}>
                          Rollback
                        </Button>
                      )}
                    </div>
                  </Td>
                </tr>
              ))}
            </tbody>
          </TableRegion>
        )}
      </Panel>

      <Dialog
        open={inspectEvent !== null}
        onClose={() => setInspectEvent(null)}
        size="lg"
        title={inspectEvent ? `${inspectEvent.type} · ${inspectEvent.symbol}` : ''}
        description={inspectEvent?.event_id}
        footer={<Button onClick={() => setInspectEvent(null)}>Close</Button>}
      >
        {inspectEvent && (
          <div className="flex flex-col gap-3">
            <p className="text-xs text-fg-3">
              Event ts: {formatDateTime(Date.parse(inspectEvent.ts), timeZone)} · Received:{' '}
              {formatDateTime(Date.parse(inspectEvent.received_at), timeZone)} · Engine v{inspectEvent.engine_version}
            </p>
            <JsonView value={inspectEvent.data} />
          </div>
        )}
      </Dialog>
    </div>
  );
}
