import { GraduationCap, Play } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { usePreferences, useServices, useToast } from '@/app/contexts';
import { Badge, type BadgeTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Select } from '@/components/ui/Form';
import { Page, PageHeader, Panel, Stat } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/StateViews';
import { TableRegion, Td, Th } from '@/components/ui/Table';
import { COACH_STEPS, DIFFICULTY_LABEL, type CoachDifficulty, type CoachScenario, type CoachStep } from '@/domain/coach';
import { tr } from '@/lib/i18n';
import { STATUS_TONE } from './coachFormat';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useResource } from '@/hooks/useResource';
import { formatDate, formatDateTime, formatMoney, formatPct } from '@/lib/format';
import { userMessage } from '@/services/errors';

const DIFFICULTY_TONE: Record<CoachDifficulty, BadgeTone> = {
  beginner: 'up',
  intermediate: 'warning',
  advanced: 'danger',
};

export function CoachPage() {
  usePageTitle(tr('Trading coach'));
  const services = useServices();
  const { timeZone } = usePreferences();
  const scenarios = useResource('coach:scenarios', (signal) => services.coach.scenarios({ signal }));
  const sessions = useResource('coach:sessions', (signal) => services.coach.sessions({ signal }));
  const scored = (sessions.data ?? []).filter((s) => s.status === 'finished' && s.total !== null);
  const avgScore = scored.length > 0 ? Math.round(scored.reduce((sum, s) => sum + (s.total ?? 0), 0) / scored.length) : null;
  const bestScore = scored.length > 0 ? Math.max(...scored.map((s) => s.total ?? 0)) : null;

  return (
    <Page>
      <PageHeader
        eyebrow={tr('Practice')}
        title={tr('Trading coach')}
        description={tr('Trade a historical gold market bar by bar on a virtual account. You only ever see the past; at the end you get a score out of 100 for risk, execution and discipline, and a coaching report. Training only: no real money, no advice for today’s market.')}
      />
      {scored.length > 0 && (
        <dl className="grid grid-cols-2 gap-4 rounded-xl border border-line bg-surface p-4 sm:grid-cols-3">
          <Stat label={tr('Completed sessions')} value={<span className="num font-semibold">{scored.length}</span>} />
          <Stat label={tr('Average score')} value={<span className="num font-semibold">{avgScore} / 100</span>} />
          <Stat label={tr('Best score')} value={<span className="num font-semibold text-up">{bestScore} / 100</span>} />
        </dl>
      )}
      {scenarios.status === 'loading' && <SkeletonRows rows={4} />}
      {scenarios.status === 'error' && <ErrorState error={scenarios.error} onRetry={scenarios.reload} />}
      {scenarios.data && (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {scenarios.data.map((s) => (
            <ScenarioCard key={s.key} scenario={s} timeZone={timeZone} />
          ))}
        </div>
      )}
      <Panel title={tr('Your sessions')} flush>
        {sessions.status === 'loading' && <SkeletonRows rows={3} className="p-4" />}
        {sessions.status === 'error' && <ErrorState error={sessions.error} onRetry={sessions.reload} compact />}
        {sessions.data?.length === 0 && <EmptyState compact icon={GraduationCap} title={tr('No sessions yet')} description={tr('Pick a scenario above to start.')} />}
        {sessions.data && sessions.data.length > 0 && (
          <TableRegion label={tr('Your coach sessions')}>
            <thead>
              <tr>
                <Th>{tr('Scenario')}</Th>
                <Th>{tr('Status')}</Th>
                <Th numeric>{tr('Score')}</Th>
                <Th numeric>{tr('Return')}</Th>
                <Th>{tr('Started')}</Th>
              </tr>
            </thead>
            <tbody>
              {sessions.data.map((s) => (
                <tr key={s.id} className="border-t border-line">
                  <Td>
                    <Link to={`/coach/${s.id}`} className="text-accent hover:underline" dir="rtl">
                      {s.titleAr}
                    </Link>
                  </Td>
                  <Td>
                    <Badge tone={STATUS_TONE[s.status]}>{tr(s.status)}</Badge>
                  </Td>
                  <Td numeric>{s.total === null ? '—' : `${s.total} (${s.grade})`}</Td>
                  <Td numeric>{formatPct(s.returnPct)}</Td>
                  <Td>{formatDateTime(s.createdAt, timeZone)}</Td>
                </tr>
              ))}
            </tbody>
          </TableRegion>
        )}
      </Panel>
    </Page>
  );
}

function ScenarioCard({ scenario: s, timeZone }: { scenario: CoachScenario; timeZone: string }) {
  const services = useServices();
  const navigate = useNavigate();
  const { notify } = useToast();
  const [step, setStep] = useState<CoachStep>(s.difficulty === 'beginner' ? '1m' : '5m');
  const [busy, setBusy] = useState(false);
  const start = async () => {
    setBusy(true);
    try {
      const session = await services.coach.start(s.key, step);
      navigate(`/coach/${session.id}`);
    } catch (e) {
      notify(userMessage(e), 'danger');
      setBusy(false);
    }
  };
  return (
    <section className="flex flex-col gap-3 rounded-lg border border-line bg-surface p-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={DIFFICULTY_TONE[s.difficulty]}>{DIFFICULTY_LABEL[s.difficulty]}</Badge>
        <span className="text-xs text-fg-3">
          {tr('{0} · {1} → {2} · {3} days', [s.symbol, formatDate(s.start, timeZone), formatDate(s.end, timeZone), s.days])}</span>
      </div>
      <div dir="rtl" lang="ar" className="flex flex-col gap-1.5">
        <h2 className="text-base font-semibold text-fg">{s.titleAr}</h2>
        <p className="text-sm leading-relaxed text-fg-2">{s.briefingAr}</p>
        <div className="flex flex-wrap gap-1.5">
          {s.skillsAr.map((k) => (
            <Badge key={k}>{k}</Badge>
          ))}
        </div>
      </div>
      <p className="text-xs text-fg-3">
        {s.titleEn} · {formatMoney(s.initialBalance, 'USD')} · 1:{s.leverage}
      </p>
      <div className="mt-auto flex items-center gap-2">
        <label className="flex items-center gap-2 text-xs text-fg-3">{tr('Step')}<Select value={step} onChange={(e) => setStep(e.target.value as CoachStep)} aria-label={tr('Replay step')} className="w-20">
            {COACH_STEPS.map((v) => (
              <option key={v} value={v}>
                {v}
              </option>
            ))}
          </Select>
        </label>
        <Button variant="primary" icon={Play} onClick={start} loading={busy} disabled={!s.available} className="ms-auto">{tr('Start')}</Button>
      </div>
      {!s.available && <p className="text-xs text-warning">{tr('The bars of this scenario are not imported on the server yet.')}</p>}
    </section>
  );
}
