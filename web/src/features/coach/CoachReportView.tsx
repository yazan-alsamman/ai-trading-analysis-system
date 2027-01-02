import { Crosshair, RefreshCw, Sparkles } from 'lucide-react';
import { useMemo } from 'react';
import { usePreferences } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Panel, Stat } from '@/components/ui/Panel';
import { TableRegion, Td, Th } from '@/components/ui/Table';
import { AXIS_LABEL, type CoachFinding, type CoachSession } from '@/domain/coach';
import { tr } from '@/lib/i18n';
import { cn } from '@/lib/cn';
import { formatDateTime, formatMoney, formatPct, formatPrice } from '@/lib/format';
import { SeriesChart } from '../chart/SeriesChart';

const AXES: CoachFinding['axis'][] = ['risk', 'execution', 'discipline', 'outcome'];

/** The result of a finished session: the rule score, the AI report, the trades (click a trade to jump on the chart). */
export function CoachReportView({
  session,
  onRegenerate,
  onJumpToTrade,
  busy,
}: {
  session: CoachSession;
  onRegenerate: () => void;
  onJumpToTrade?: (entryTimeMs: number) => void;
  busy: boolean;
}) {
  const { timeZone } = usePreferences();
  const score = session.score;
  const report = session.report;
  const p = session.scenario.precision;
  const equity = useMemo(
    () => [
      {
        name: tr('Equity'),
        points: session.equityCurve.map((x) => ({
          time: x.time,
          value: x.value,
        })),
      },
    ],
    [session.equityCurve],
  );
  if (!score) return null;

  return (
    <div className="grid gap-4 lg:grid-cols-[320px_minmax(0,1fr)]">
      <Panel title={tr('Your score')}>
        {score.status === 'no_trades' ? (
          <p className="text-sm text-fg-2">{tr('No trades: nothing to score.')}</p>
        ) : (
          <div className="flex flex-col gap-4">
            <div className="flex items-baseline gap-3">
              <span className="text-5xl font-semibold tabular-nums">{score.total}</span>
              <span className="text-fg-3">/ 100</span>
              <Badge tone={score.grade === 'A' || score.grade === 'B' ? 'up' : score.grade === 'C' ? 'warning' : 'down'} className="ms-auto text-base">
                {score.grade}
              </Badge>
            </div>
            <ul className="flex flex-col gap-2">
              {AXES.map((axis) => {
                const a = score.axes[axis];
                if (!a) return null;
                const pct = a.max ? (a.points / a.max) * 100 : 0;
                return (
                  <li key={axis}>
                    <div className="flex justify-between text-xs">
                      <span>{AXIS_LABEL[axis]}</span>
                      <span className="tabular-nums text-fg-3">
                        {a.points} / {a.max}
                      </span>
                    </div>
                    <div className="mt-1 h-1.5 rounded bg-hover">
                      <div className={cn('h-1.5 rounded', pct >= 70 ? 'bg-up' : pct >= 45 ? 'bg-warning' : 'bg-down')} style={{ width: `${pct}%` }} />
                    </div>
                  </li>
                );
              })}
            </ul>
            {score.cappedAt !== null && (
              <div role="note" dir="rtl" lang="ar" className="rounded-md border border-warning/40 bg-warning/10 p-2 text-xs leading-relaxed">
                <span className="font-semibold">الدرجة محدودة عند {score.cappedAt}: </span>
                في صفقة انفتحت بلا وقف خسارة أو بمخاطرة فوق 2% من الحساب. مهما كانت باقي القواعد منيحة، الجلسة ما بتتجاوز {score.cappedAt} لحتى تحط وقف لكل صفقة.
                {(() => {
                  const sum = Math.round(score.findings.reduce((acc, f) => acc + f.points, 0) * 10) / 10;
                  return sum > (score.cappedAt ?? 0) ? ` (بدون الحد كانت ${sum}.)` : '';
                })()}
              </div>
            )}
          </div>
        )}
        <div className="mt-4 grid grid-cols-2 gap-3">
          <Stat label={tr('Return')} value={formatPct(score.returnPct)} />
          <Stat label={tr('Buy & hold')} value={formatPct(score.buyHoldPct)} hint={tr('the same period')} />
          <Stat label={tr('Max drawdown')} value={formatPct(score.maxDrawdownPct)} />
          <Stat label={tr('Win rate')} value={formatPct(score.winRatePct, 0)} hint={tr('{0} trades', [score.trades])} />
          {score.totalR !== null && <Stat label={tr('Result in R')} value={`${score.totalR > 0 ? '+' : ''}${score.totalR.toFixed(1)}R`} hint={tr('net P/L over the risk taken')} />}
        </div>
      </Panel>

      <Panel
        title={tr('Coach report')}
        meta={
          report && (
            <span className="flex items-center gap-1">
              <Sparkles size={12} aria-hidden /> {report.source === 'model' ? (report.model ?? tr('AI model')) : tr('Template (the model was unavailable)')}
            </span>
          )
        }
        actions={
          report?.source === 'template' && score.status === 'scored' ? (
            <Button size="sm" icon={RefreshCw} onClick={onRegenerate} loading={busy}>{tr('Ask the AI again')}</Button>
          ) : null
        }
      >
        {report && (
          <div dir="rtl" lang="ar" className="flex flex-col gap-3 text-sm leading-relaxed">
            <p className="text-base">{report.summary}</p>
            {report.strengths.length > 0 && (
              <section>
                <h3 className="mb-1 font-semibold text-up">نقاط القوة</h3>
                <ul className="list-disc pe-5">
                  {report.strengths.map((s) => (
                    <li key={s}>{s}</li>
                  ))}
                </ul>
              </section>
            )}
            {report.mistakes.length > 0 && (
              <section>
                <h3 className="mb-1 font-semibold text-down">أهم الأخطاء</h3>
                <ul className="flex flex-col gap-1.5">
                  {report.mistakes.map((m) => (
                    <li key={m.title + m.detail}>
                      <span className="font-medium">{m.title}: </span>
                      {m.detail}
                    </li>
                  ))}
                </ul>
              </section>
            )}
            <section>
              <h3 className="mb-1 font-semibold text-accent">تمارين للمرة الجاية</h3>
              <ol className="list-decimal pe-5">
                {report.drills.map((d) => (
                  <li key={d}>{d}</li>
                ))}
              </ol>
            </section>
          </div>
        )}
      </Panel>

      {score.status === 'scored' && (
        <Panel title={tr('How the score was computed')} flush className="lg:col-span-2">
          <TableRegion label={tr('Score rules')}>
            <thead>
              <tr>
                <Th>{tr('Axis')}</Th>
                <Th>القاعدة</Th>
                <Th numeric>{tr('Points')}</Th>
                <Th>التفاصيل</Th>
              </tr>
            </thead>
            <tbody>
              {score.findings.map((f) => (
                <tr key={f.key} className="border-t border-line">
                  <Td className="text-fg-3">{AXIS_LABEL[f.axis]}</Td>
                  <Td dir="rtl">{f.titleAr}</Td>
                  <Td numeric className={cn(f.points < f.max * 0.5 && 'text-down')}>
                    {f.points} / {f.max}
                  </Td>
                  <Td dir="rtl" className="text-fg-2">
                    {f.detailAr}
                  </Td>
                </tr>
              ))}
            </tbody>
          </TableRegion>
        </Panel>
      )}

      {session.trades.length > 0 && (
        <Panel title={tr('Trades & equity')} className="lg:col-span-2">
          <SeriesChart label={tr('Account equity during the scenario')} lines={equity} height={180} />
          <TableRegion label={tr('Closed trades')} className="mt-3">
            <thead>
              <tr>
                <Th>#</Th>
                <Th>{tr('Side')}</Th>
                <Th numeric>{tr('Lots')}</Th>
                <Th>{tr('Entry')}</Th>
                <Th>{tr('Exit')}</Th>
                <Th>{tr('Reason')}</Th>
                <Th numeric>P/L</Th>
              </tr>
            </thead>
            <tbody>
              {session.trades.map((t) => (
                <tr
                  key={t.id}
                  onClick={onJumpToTrade ? () => onJumpToTrade(t.entryTime) : undefined}
                  className={cn('border-t border-line', onJumpToTrade && 'cursor-pointer hover:bg-hover')}
                >
                  <Td>
                    {t.partial && t.positionId !== null ? (
                      <span title={tr('part of position #{0}', [t.positionId])}>
                        #{t.positionId} <span className="text-xs text-fg-3">{tr('part')}</span>
                      </span>
                    ) : (
                      t.id
                    )}
                  </Td>
                  <Td>
                    <Badge tone={t.side === 'buy' ? 'up' : 'down'}>{t.side === 'buy' ? tr('Buy') : tr('Sell')}</Badge>
                  </Td>
                  <Td numeric>{t.lots}</Td>
                  <Td>
                    {formatPrice(t.entryPrice, p)} <span className="text-xs text-fg-3">{formatDateTime(t.entryTime, timeZone)}</span>
                  </Td>
                  <Td>
                    {formatPrice(t.exitPrice, p)} <span className="text-xs text-fg-3">{formatDateTime(t.exitTime, timeZone)}</span>
                  </Td>
                  <Td>{tr(t.reason.replace('_', ' '))}</Td>
                  <Td numeric className={cn(t.pnl > 0 && 'text-up', t.pnl < 0 && 'text-down')}>
                    <span className="inline-flex items-center gap-1.5">
                      {formatMoney(t.pnl, 'USD', { signed: true })}
                      {onJumpToTrade && <Crosshair className="size-3.5 text-fg-3" aria-hidden />}
                    </span>
                  </Td>
                </tr>
              ))}
            </tbody>
          </TableRegion>
        </Panel>
      )}
    </div>
  );
}
