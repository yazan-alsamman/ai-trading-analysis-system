import { CheckCircle2, RefreshCw, RotateCcw, ShieldCheck, SlidersHorizontal } from 'lucide-react';
import { useState } from 'react';
import { useServices, useToast } from '@/app/contexts';
import { Badge, type BadgeTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/StateViews';
import { TableRegion, Td, Th } from '@/components/ui/Table';
import type { ApexPillarHealth } from '@/domain/apex';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useResource } from '@/hooks/useResource';
import { formatNumber } from '@/lib/format';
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

/**
 * Admin governance console for GOLD APEX v5.06+:
 * 1. Daily Self-Learning Pillar Health Monitor (CUSUM + Bayesian Edge + Slippage Drift + Override)
 * 2. Human-in-the-Loop Champion vs Challenger Retraining (Approve / Promote / Rollback)
 */
export function AdminApexPage() {
  usePageTitle('Admin · GOLD APEX');
  const services = useServices();
  const { notify } = useToast();
  const health = useResource('admin:apex:health', (signal) => services.apex.adminPillarHealth({ signal }));
  const challengers = useResource('admin:apex:challengers', (signal) =>
    services.apex.adminChallengers({ signal }),
  );
  const [evaluating, setEvaluating] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);

  const runEvaluation = async () => {
    setEvaluating(true);
    try {
      const updated = await services.apex.adminEvaluateHealth();
      health.setData(() => updated);
      notify(`Evaluated ${updated.length} GOLD APEX pillars.`, 'success');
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

  return (
    <div className="flex flex-col gap-5">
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
            description="Click 'Run Health Audit Now' to evaluate all 17 GOLD APEX and multi-asset pillars."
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
                <Th numeric>WF PF</Th>
                <Th numeric>Stress 40pt PF</Th>
                <Th numeric>Placebo p</Th>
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
                  <Td numeric>{formatNumber(Number(c.wf_metrics?.pf ?? 0), 2)}</Td>
                  <Td numeric>
                    {formatNumber(Number(c.stress_metrics?.pf_40pt ?? c.stress_metrics?.pf ?? 0), 2)}
                  </Td>
                  <Td numeric>{c.placebo_p != null ? formatNumber(c.placebo_p, 4) : '—'}</Td>
                  <Td className="max-w-[200px] truncate text-xs text-fg-3">
                    {c.mqh_artifact_path ?? '—'}
                  </Td>
                  <Td>
                    <div className="flex gap-1.5">
                      {c.status === 'passed_gates' && (
                        <Button
                          size="sm"
                          icon={CheckCircle2}
                          loading={busyId === c.id}
                          onClick={() => promote(c.id)}
                        >
                          Promote
                        </Button>
                      )}
                      {c.status === 'promoted' && (
                        <Button
                          size="sm"
                          variant="secondary"
                          icon={RotateCcw}
                          loading={busyId === c.id}
                          onClick={() => rollback(c.id)}
                        >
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
    </div>
  );
}
