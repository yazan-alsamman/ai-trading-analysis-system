import { AlertTriangle, ShieldCheck, Sparkles } from 'lucide-react';
import { useState } from 'react';
import { useServices, useToast } from '@/app/contexts';
import { Badge, type BadgeTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Panel, Stat } from '@/components/ui/Panel';
import type { BacktestAudit } from '@/domain/apex';
import { useUiLang } from '@/features/apex/useUiLang';
import { tr } from '@/lib/i18n';
import { formatNumber } from '@/lib/format';
import { userMessage } from '@/services/errors';

const VERDICT_TONE: Record<BacktestAudit['verdict'], BadgeTone> = {
  robust: 'up',
  moderate: 'warning',
  high_risk: 'danger',
};

const VERDICT_LABEL: Record<BacktestAudit['verdict'], { ar: string; en: string }> = {
  robust: { ar: 'متينة إحصائياً', en: 'Robust' },
  moderate: { ar: 'مقبولة بحذر', en: 'Moderate' },
  high_risk: { ar: 'خطر حفظ مرتفع', en: 'High risk' },
};

/**
 * Institutional Strategy Audit & TRIAD v2 Benchmark panel mounted inside BacktestDetailPage.
 */
export function BacktestAuditPanel({ backtestId }: { backtestId: string }) {
  const services = useServices();
  const { notify } = useToast();
  const [lang] = useUiLang();
  const ar = lang === 'ar';
  const [loading, setLoading] = useState(false);
  const [audit, setAudit] = useState<BacktestAudit | null>(null);

  const runAudit = async () => {
    setLoading(true);
    try {
      setAudit(await services.apex.auditBacktest(backtestId));
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setLoading(false);
    }
  };

  return (
    <Panel
      title={tr('Strategy Audit & GOLD APEX Benchmark')}
      meta={<span>{tr('Statistical t-stat, overfitting risk, FxPro 40pt cost erosion & v5.06 benchmark')}</span>}
      actions={
        <Button size="sm" icon={Sparkles} loading={loading} onClick={runAudit}>
          {audit ? tr('Re-run Audit') : tr('Audit Strategy')}
        </Button>
      }
    >
      {!audit ? (
        <p className="text-sm text-fg-2">{tr('Run an institutional audit to test statistical significance (t-stat / p-value), overfitting risk, realistic FxPro spread erosion, and compare side-by-side with GOLD APEX v5.06.')}</p>
      ) : (
        <div className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={VERDICT_TONE[audit.verdict]}>
              <ShieldCheck className="size-3" />
              {ar ? `الحكم: ${VERDICT_LABEL[audit.verdict].ar}` : tr('Verdict: {0}', [VERDICT_LABEL[audit.verdict].en])}
            </Badge>
            <Badge tone={audit.overfitting_risk_score >= 65 ? 'danger' : audit.overfitting_risk_score >= 40 ? 'warning' : 'up'}>
              {tr('Overfitting Risk: {0}/100', [audit.overfitting_risk_score])}
            </Badge>
          </div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-inset" aria-hidden>
            <div
              className={`h-full rounded-full ${audit.overfitting_risk_score >= 65 ? 'bg-down' : audit.overfitting_risk_score >= 40 ? 'bg-warning' : 'bg-up'}`}
              style={{ width: `${Math.min(100, Math.max(4, audit.overfitting_risk_score))}%` }}
            />
          </div>

          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <Stat
              label={tr('t-stat / p-value')}
              value={
                <span className="num">
                  {formatNumber(Number(audit.statistics.t_stat ?? 0), 2)} (p=
                  {formatNumber(Number(audit.statistics.p_value ?? 1), 3)})
                </span>
              }
            />
            <Stat
              label={tr('FxPro 40pt Stress PF')}
              value={<span className="num">{formatNumber(Number(audit.fxpro_cost_audit.stress_profit_factor ?? 0), 2)}</span>}
            />
            <Stat
              label={tr('Top-3 Profit Share')}
              value={<span className="num">{formatNumber(Number(audit.statistics.top3_profit_share_pct ?? 0), 1)}%</span>}
            />
            <Stat
              label={tr('vs GOLD APEX v5.06 PF')}
              value={
                <span className="num">
                  {tr('{0}{1} (ref 1.36)', [Number(audit.apex_benchmark.pf_delta ?? 0) >= 0 ? '+' : '', formatNumber(Number(audit.apex_benchmark.pf_delta ?? 0), 2)])}</span>
              }
            />
          </dl>

          <div dir={ar ? 'rtl' : 'ltr'} className="rounded-lg border border-line bg-inset p-3 text-sm leading-relaxed text-fg-2">
            <p className="mb-1 text-xs font-semibold text-fg">{ar ? 'ملخّص التقييم الإحصائي' : tr('Audit summary')}</p>
            <p>{ar ? audit.summary_ar || audit.summary_en : audit.summary_en || audit.summary_ar}</p>
          </div>

          {((ar ? audit.flags_ar : audit.flags_en).length > 0 || audit.flags_en.length > 0) && (
            <ul dir={ar ? 'rtl' : 'ltr'} className="flex flex-col gap-1.5 text-xs text-fg-2">
              {(ar && audit.flags_ar.length > 0 ? audit.flags_ar : audit.flags_en).map((f) => (
                <li key={f} className="flex items-start gap-1.5">
                  <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-warning" />
                  <span>{f}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Panel>
  );
}
