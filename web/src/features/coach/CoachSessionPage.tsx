import { ArrowLeft, CalendarClock, ChevronsRight, Flag, Pause, Play, SkipForward, StepForward, X } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useParams } from 'react-router';
import { usePreferences, useServices, useToast } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button, IconButton } from '@/components/ui/Button';
import { ConfirmDialog } from '@/components/ui/Dialog';
import { Page, PageHeader, Panel, Stat } from '@/components/ui/Panel';
import { SegmentedControl } from '@/components/ui/SegmentedControl';
import { ErrorState, SkeletonRows } from '@/components/ui/StateViews';
import { COACH_TIMEFRAMES, type CoachBar, type CoachChartTimeframe, type CoachSession } from '@/domain/coach';
import { tr } from '@/lib/i18n';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useResource } from '@/hooks/useResource';
import { cn } from '@/lib/cn';
import { formatDateTime, formatMoney, formatPct, formatPrice } from '@/lib/format';
import { userMessage } from '@/services/errors';
import { CoachChart } from './CoachChart';
import { CoachReportView } from './CoachReportView';
import { mergeBars, STATUS_TONE } from './coachFormat';
import { DecisionLog, OrderTicket, PositionsPanel } from './coachParts';

const SECONDS: Record<CoachChartTimeframe, number> = {
  '1m': 60,
  '5m': 300,
  '15m': 900,
  '1h': 3600,
  '4h': 14_400,
};
const SPEEDS = [
  { value: '1x', label: '1x', ms: 900 },
  { value: '2x', label: '2x', ms: 450 },
  { value: '4x', label: '4x', ms: 220 },
] as const;
type ReplaySpeed = (typeof SPEEDS)[number]['value'];

export function CoachSessionPage() {
  const { sessionId = '' } = useParams();
  const services = useServices();
  const loaded = useResource(`coach:session:${sessionId}`, (signal) => services.coach.get(sessionId, { signal }));
  usePageTitle(tr('Coach session'));
  if (loaded.status === 'loading') {
    return (
      <Page>
        <SkeletonRows rows={8} />
      </Page>
    );
  }
  if (loaded.status === 'error' || !loaded.data) {
    return (
      <Page>
        <ErrorState error={loaded.error} onRetry={loaded.reload} />
      </Page>
    );
  }
  return <Replay initial={loaded.data} />;
}

function Replay({ initial }: { initial: CoachSession }) {
  const services = useServices();
  const { timeZone } = usePreferences();
  const { notify } = useToast();
  const [session, setSession] = useState(initial);
  const [timeframe, setTimeframe] = useState<CoachChartTimeframe>(initial.step === '1h' ? '1h' : initial.step === '1m' ? '5m' : initial.step);
  const [bars, setBars] = useState<CoachBar[]>([]);
  // two kinds of work: stepping the replay (busy) and the user's own actions (acting). While
  // playing, the replay steps almost all the time, so an order or a close must not wait for
  // a gap between steps: it waits for the step in flight, and holds the next one back.
  const [busy, setBusy] = useState(false);
  const [acting, setActing] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<ReplaySpeed>('1x');
  const [focusTime, setFocusTime] = useState<number | null>(null);
  const [confirm, setConfirm] = useState<'finish' | 'abandon' | null>(null);
  const chartHostRef = useRef<HTMLDivElement>(null);
  const busyRef = useRef(false);
  const actingRef = useRef(false);
  const stepRef = useRef<Promise<void> | null>(null);
  const id = session.id;
  const active = session.status === 'active';
  const sc = session.scenario;

  // the chart's bars: reloaded on a timeframe change (always up to the cursor, never after)
  useEffect(() => {
    const controller = new AbortController();
    services.coach
      .bars(id, timeframe, { signal: controller.signal })
      .then(setBars)
      .catch((e) => {
        if (!controller.signal.aborted) notify(userMessage(e), 'danger');
      });
    return () => controller.abort();
  }, [id, timeframe, services, notify]);

  const run = useCallback(
    async (fn: () => Promise<CoachSession>) => {
      if (actingRef.current) return;
      actingRef.current = true;
      setActing(true);
      try {
        if (stepRef.current) await stepRef.current;
        setSession(await fn());
      } catch (e) {
        notify(userMessage(e), 'danger');
        setPlaying(false);
      } finally {
        actingRef.current = false;
        setActing(false);
      }
    },
    [notify],
  );

  const advance = useCallback(
    async (input: { steps?: number; to?: 'next_event' }) => {
      if (busyRef.current || actingRef.current) return;
      busyRef.current = true;
      setBusy(true);
      let done = () => {};
      stepRef.current = new Promise<void>((resolve) => {
        done = resolve;
      });
      try {
        const r = await services.coach.advance(id, input);
        setSession(r.session);
        if (timeframe === r.session.step) setBars((prev) => mergeBars(prev, r.bars));
        else setBars(await services.coach.bars(id, timeframe));
        if (r.session.status !== 'active') setPlaying(false);
        const closed = r.session.log.filter((e) => e.kind === 'position_closed' && e.at > session.cursor - 1);
        for (const e of closed.slice(-2)) {
          const reason = String(e.data.reason ?? '');
          if (reason !== 'manual' && !e.data.partial) notify(tr('#{0} closed: {1} ({2})', [e.positionId, reason.replace('_', ' '), formatMoney(Number(e.data.pnl ?? 0), 'USD', { signed: true })]), 'info');
        }
      } catch (e) {
        notify(userMessage(e), 'danger');
        setPlaying(false);
      } finally {
        busyRef.current = false;
        setBusy(false);
        stepRef.current = null;
        done();
      }
    },
    [id, services, timeframe, notify, session.cursor],
  );

  // play: one step at a time while nothing else runs, at the selected speed
  const playMs = SPEEDS.find((s) => s.value === speed)?.ms ?? 900;
  useEffect(() => {
    if (!playing || !active) return;
    const timer = window.setInterval(() => void advance({ steps: 1 }), playMs);
    return () => window.clearInterval(timer);
  }, [playing, active, advance, playMs]);

  // Keyboard shortcuts during active replay: Space = play/pause, ArrowRight = next bar.
  useEffect(() => {
    if (!active) return;
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT' || target.isContentEditable)) return;
      if (e.code === 'Space') {
        e.preventDefault();
        setPlaying((p) => !p);
      } else if (e.key === 'ArrowRight' && !playing && !busyRef.current && !actingRef.current) {
        e.preventDefault();
        void advance({ steps: 1 });
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [active, playing, advance]);

  const released = useMemo(
    () =>
      session.events
        .filter((e) => e.scheduledAt < session.cursor)
        .map((e) => ({
          time: Math.floor(e.scheduledAt / 1000),
          title: e.title,
        })),
    [session.events, session.cursor],
  );
  const next = session.nextEvent;
  const a = session.account;

  return (
    <Page>
      <PageHeader
        eyebrow={tr('Trading coach')}
        title={sc.titleEn}
        meta={<Badge tone={STATUS_TONE[session.status]}>{session.status}</Badge>}
        description={
          <span dir="rtl" lang="ar" className="block">
            {sc.titleAr}
          </span>
        }
        actions={
          <Link to="/coach" className="inline-flex items-center gap-1 text-sm text-fg-3 hover:text-fg">
            <ArrowLeft size={14} aria-hidden />{' '}{tr('All scenarios')}</Link>
        }
      />

      {session.status === 'finished' && (
        <CoachReportView
          session={session}
          onRegenerate={() => run(() => services.coach.regenerateReport(id))}
          onJumpToTrade={(entryTimeMs) => {
            setFocusTime(Math.floor(entryTimeMs / 1000));
            chartHostRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
          }}
          busy={acting}
        />
      )}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div ref={chartHostRef} className="flex min-w-0 flex-col gap-4">
          <Panel
            title={`${sc.symbol} · ${formatDateTime(session.cursor, timeZone)}`}
            meta={<span className="tabular-nums">{formatPrice(a.lastPrice, sc.precision)}</span>}
            actions={<SegmentedControl label={tr('Chart timeframe')} value={timeframe} onChange={setTimeframe} options={COACH_TIMEFRAMES.map((v) => ({ value: v, label: v }))} />}
            flush
          >
            <CoachChart
              bars={bars}
              barSeconds={SECONDS[timeframe]}
              positions={session.positions}
              orders={session.orders}
              trades={session.trades}
              eventTimes={released}
              focusTime={focusTime}
              precision={sc.precision}
            />
            <div className="flex flex-wrap items-center gap-2 border-t border-line px-4 py-2">
              <Button size="sm" icon={StepForward} onClick={() => advance({ steps: 1 })} disabled={!active || busy || acting || playing}>{tr('Next bar')}</Button>
              <Button size="sm" icon={ChevronsRight} onClick={() => advance({ steps: 12 })} disabled={!active || busy || acting || playing}>{tr('+12 bars')}</Button>
              <Button size="sm" icon={playing ? Pause : Play} onClick={() => setPlaying((p) => !p)} disabled={!active}>
                {playing ? tr('Pause') : tr('Play')}
              </Button>
              <SegmentedControl
                label={tr('Replay speed')}
                value={speed}
                onChange={setSpeed}
                options={SPEEDS.map((s) => ({ value: s.value, label: s.label }))}
              />
              <Button
                size="sm"
                icon={SkipForward}
                onClick={() => advance({ to: 'next_event' })}
                disabled={!active || busy || acting || playing}
                title={tr('Stops 15 minutes before the next high-impact USD release')}
              >{tr('Next event')}</Button>
              <span className="text-xs text-fg-3">{tr('step {0}', [session.step])}</span>
              <div className="ms-auto flex items-center gap-2">
                <Button size="sm" variant="primary" icon={Flag} onClick={() => setConfirm('finish')} disabled={!active || acting}>{tr('Finish & score')}</Button>
                <IconButton icon={X} label={tr('Abandon session')} size="sm" onClick={() => setConfirm('abandon')} disabled={!active || acting} />
              </div>
            </div>
            <div className="h-1 w-full bg-hover" role="progressbar" aria-label={tr('Scenario progress')} aria-valuenow={session.progressPct} aria-valuemin={0} aria-valuemax={100}>
              <div className="h-1 bg-accent transition-all" style={{ width: `${session.progressPct}%` }} />
            </div>
          </Panel>
          <DecisionLog session={session} timeZone={timeZone} />
        </div>

        <div className="flex flex-col gap-4">
          <Panel title={tr('Account')}>
            <div className="grid grid-cols-2 gap-3">
              <Stat label={tr('Equity')} value={formatMoney(a.equity, 'USD')} />
              <Stat
                label={tr('Open P/L')}
                value={<span className={cn(a.openPnl > 0 && 'text-up', a.openPnl < 0 && 'text-down')}>{formatMoney(a.openPnl, 'USD', { signed: true })}</span>}
              />
              <Stat label={tr('Free margin')} value={formatMoney(a.freeMargin, 'USD')} />
              <Stat label={tr('Return')} value={formatPct(a.returnPct)} />
              <Stat label={tr('Max drawdown')} value={formatPct(a.maxDrawdownPct)} />
              <Stat label={tr('Margin level')} value={a.marginLevelPct === null ? '—' : formatPct(a.marginLevelPct, 0)} />
            </div>
          </Panel>
          {active && <OrderTicket session={session} busy={acting} onSubmit={(input) => run(() => services.coach.placeOrder(id, input))} />}
          <PositionsPanel
            session={session}
            busy={acting}
            onClose={(pid, lots) => run(() => services.coach.closePosition(id, pid, lots))}
            onLevels={(pid, levels) => run(() => services.coach.updateLevels(id, pid, levels))}
            onCancel={(oid) => run(() => services.coach.cancelOrder(id, oid))}
          />
          <Panel title={tr('High-impact USD events')} meta={<CalendarClock size={14} aria-hidden />}>
            {session.events.length === 0 && <p className="text-sm text-fg-3">{tr('No high-impact USD event in this scenario’s archive.')}</p>}
            <ul className="flex flex-col gap-1.5 text-sm">
              {session.events.map((e) => (
                <li key={`${e.title}-${e.scheduledAt}`} className={cn('flex flex-col', next?.scheduledAt === e.scheduledAt && next.title === e.title && 'font-semibold')}>
                  <span>
                    {e.title} <span className="text-xs text-fg-3">{formatDateTime(e.scheduledAt, timeZone)}</span>
                  </span>
                  <span className="text-xs text-fg-3">{tr('forecast {0} · previous {1}{2}', [e.forecast ?? '—', e.previous ?? '—', e.released ? tr(' · actual {0}', [e.actual ?? '—']) : ''])}
                  </span>
                </li>
              ))}
            </ul>
          </Panel>
        </div>
      </div>

      <ConfirmDialog
        open={confirm !== null}
        title={confirm === 'finish' ? tr('Finish and score this session?') : tr('Abandon this session?')}
        description={
          confirm === 'finish'
            ? tr('Open positions close at the last price you have seen and pending orders are cancelled. Writing the report can take up to a minute.')
            : tr('The session ends without a score.')
        }
        confirmLabel={confirm === 'finish' ? tr('Finish') : tr('Abandon')}
        destructive={confirm === 'abandon'}
        onCancel={() => setConfirm(null)}
        onConfirm={() => {
          const what = confirm;
          setConfirm(null);
          setPlaying(false);
          void run(() => (what === 'finish' ? services.coach.finish(id) : services.coach.abandon(id)));
        }}
      />
    </Page>
  );
}
