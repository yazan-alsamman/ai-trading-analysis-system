import { CandlestickChart, Download } from 'lucide-react';
import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router';
import { usePreferences } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Panel, Stat } from '@/components/ui/Panel';
import { SegmentedControl } from '@/components/ui/SegmentedControl';
import { SideSheet } from '@/components/ui/SideSheet';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/StateViews';
import { TableRegion, Td, Th } from '@/components/ui/Table';
import type { ApexClosedPage, ApexSetup } from '@/domain/apex';
import { isInstrumentSymbol } from '@/domain/instruments';
import type { Resource } from '@/hooks/useResource';
import { formatDateTime, formatNumber, formatR } from '@/lib/format';
import { exitText, strategyTitle, updateText, type UiLang } from './apexText';
import { Num, SideBadge } from './apexUi';
import { cleanFactorLabel, computeClosedCurve } from './tradeMetrics';

type OutcomeFilter = 'all' | 'win' | 'loss';
type SideFilter = 'all' | 'buy' | 'sell';

function CumulativeRChart({ points, lang }: { points: readonly { time: number; value: number }[]; lang: UiLang }) {
  const ar = lang === 'ar';
  if (points.length < 2) return null;
  const W = 640;
  const H = 148;
  const padX = 10;
  const padY = 14;
  const values = [0, ...points.map((p) => p.value)];
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const toX = (i: number) => padX + (i / (points.length - 1)) * (W - padX * 2);
  const toY = (v: number) => H - padY - ((v - min) / span) * (H - padY * 2);
  const zeroY = toY(0);
  const last = points[points.length - 1]?.value ?? 0;
  const stroke = last >= 0 ? 'var(--up)' : 'var(--down)';
  const fill = last >= 0 ? 'rgb(47 198 143 / 0.14)' : 'rgb(255 111 119 / 0.14)';

  const coords = points.map((p, i) => `${toX(i).toFixed(1)},${toY(p.value).toFixed(1)}`);
  const linePath = `M ${coords.join(' L ')}`;
  const areaPath = `${linePath} L ${toX(points.length - 1).toFixed(1)},${zeroY.toFixed(1)} L ${toX(0).toFixed(1)},${zeroY.toFixed(1)} Z`;

  return (
    <Panel
      title={ar ? 'منحنى الأداء التراكمي (R)' : 'Cumulative performance (R)'}
      meta={
        <span>
          {ar ? 'صافي النتيجة: ' : 'Net: '}
          <Num className={last >= 0 ? 'font-semibold text-up' : 'font-semibold text-down'}>{formatR(last)}</Num>
        </span>
      }
    >
      <div dir="ltr" className="w-full overflow-hidden">
        <svg
          role="img"
          aria-label={ar ? `منحنى الأداء التراكمي ${formatR(last)}` : `Cumulative performance curve ${formatR(last)}`}
          viewBox={`0 0 ${W} ${H}`}
          className="h-36 w-full"
          preserveAspectRatio="none"
        >
          <line x1={padX} x2={W - padX} y1={zeroY} y2={zeroY} stroke="var(--line-strong)" strokeDasharray="4 4" strokeWidth={1} />
          <path d={areaPath} fill={fill} />
          <path d={linePath} fill="none" stroke={stroke} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        </svg>
        <div className="mt-1 flex items-center justify-between text-[11px] text-fg-3">
          <span>{ar ? 'الأقدم' : 'Oldest'}</span>
          <span className="num">
            {ar ? 'النطاق: ' : 'Range: '}
            {formatR(min)} → {formatR(max)}
          </span>
          <span>{ar ? 'الأحدث' : 'Latest'}</span>
        </div>
      </div>
    </Panel>
  );
}

function downloadCsv(rows: readonly ApexSetup[], lang: UiLang) {
  const header = ['closed_at', 'symbol', 'direction', 'strategy', 'entry_price', 'exit_price', 'realized_r', 'exit_reason'];
  const esc = (v: string | number | null | undefined) => `"${String(v ?? '').replace(/"/g, '""')}"`;
  const lines = [
    header.join(','),
    ...rows.map((t) =>
      [t.closed_at ?? '', t.symbol, t.direction, strategyTitle(t.pillar, lang), t.entry_price ?? '', t.exit_price ?? '', t.realized_r ?? '', exitText(t.exit_reason, lang)]
        .map(esc)
        .join(','),
    ),
  ];
  const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `triad-v2-results-${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

/** Closed trades, performance curve, filters, CSV export, and slide-over trade detail. */
export function ResultsSection({
  closed,
  lang,
  hasMore = false,
  loadingMore = false,
  onLoadMore,
}: {
  closed: Resource<ApexClosedPage>;
  lang: UiLang;
  hasMore?: boolean;
  loadingMore?: boolean;
  onLoadMore?: () => void;
}) {
  const ar = lang === 'ar';
  const navigate = useNavigate();
  const { timeZone, updateWorkspace } = usePreferences();
  const [outcome, setOutcome] = useState<OutcomeFilter>('all');
  const [side, setSide] = useState<SideFilter>('all');
  const [selected, setSelected] = useState<ApexSetup | null>(null);

  const page = closed.data;
  const items = useMemo(() => page?.items ?? [], [page?.items]);

  const curve = useMemo(() => computeClosedCurve(items), [items]);
  const filtered = useMemo(
    () =>
      items.filter((t) => {
        if (side !== 'all' && t.direction !== side) return false;
        const r = t.realized_r ?? 0;
        if (outcome === 'win' && r <= 0) return false;
        if (outcome === 'loss' && r >= 0) return false;
        return true;
      }),
    [items, outcome, side],
  );

  if (closed.status === 'loading') return <SkeletonRows rows={5} />;
  if (closed.status === 'error' && !closed.data) return <ErrorState error={closed.error} onRetry={closed.reload} compact />;
  if (!page?.items.length)
    return (
      <Panel title={ar ? 'الصفقات المغلقة' : 'Closed trades'}>
        <EmptyState
          compact
          title={ar ? 'لا توجد صفقات مغلقة بعد' : 'No closed trades yet'}
          description={ar ? 'تظهر نتيجة كل صفقة هنا عند إغلاقها.' : 'Each trade’s result appears here when it closes.'}
        />
      </Panel>
    );

  const s = page.summary;
  const selectedExplanation = selected ? (ar ? selected.explanation_ar : selected.explanation_en) : null;
  const selectedTimeline = selected ? [...selected.updates].sort((a, b) => Date.parse(a.ts) - Date.parse(b.ts)) : [];
  const selectedFactors = selected
    ? [...(selected.shap_why?.top_positive ?? []).slice(0, 4), ...(selected.shap_why?.top_negative ?? []).slice(0, 2)]
        .map((f) => ({ key: f.feature, label: cleanFactorLabel(f, lang), positive: f.contribution >= 0 }))
        .filter((f): f is { key: string; label: string; positive: boolean } => f.label !== null)
    : [];

  return (
    <>
      <dl className="grid grid-cols-2 gap-4 rounded-xl border border-line bg-surface p-4 sm:grid-cols-4">
        <Stat
          label={ar ? 'الصفقات' : 'Trades'}
          value={<Num>{s.trades}</Num>}
          hint={
            <span>
              <Num className="text-up">{s.wins}</Num> {ar ? 'رابحة' : 'W'} · <Num className="text-down">{s.losses}</Num> {ar ? 'خاسرة' : 'L'}
            </span>
          }
        />
        <Stat
          label={ar ? 'الرابحة' : 'Winners'}
          value={<Num>{formatNumber(s.win_rate_pct, 1)}%</Num>}
          hint={curve.maxDrawdownR > 0 ? `${ar ? 'أقصى تراجع ' : 'Max DD '}${formatR(-curve.maxDrawdownR)}` : undefined}
        />
        <Stat
          label={ar ? 'المجموع (R)' : 'Total (R)'}
          value={<Num className={s.total_r > 0 ? 'text-up' : s.total_r < 0 ? 'text-down' : undefined}>{formatR(s.total_r)}</Num>}
          hint={
            s.mean_r != null
              ? `${ar ? 'متوسط الصفقة: ' : 'Avg trade: '}${formatR(s.mean_r)}`
              : ar
                ? '1R = المبلغ المخاطر به في الصفقة'
                : '1R = the amount risked on a trade'
          }
        />
        <Stat
          label={ar ? 'معامل الربح' : 'Profit factor'}
          value={<Num>{s.profit_factor === null ? '—' : formatNumber(s.profit_factor, 2)}</Num>}
          hint={ar ? 'الأرباح مقسومة على الخسائر' : 'Profits divided by losses'}
        />
      </dl>

      {curve.points.length >= 2 && <CumulativeRChart points={curve.points} lang={lang} />}

      <Panel
        title={ar ? 'الصفقات المغلقة' : 'Closed trades'}
        meta={
          <span>
            {filtered.length !== items.length
              ? ar
                ? `${filtered.length} من ${items.length}`
                : `${filtered.length} of ${items.length}`
              : page.total > items.length
                ? ar
                  ? `آخر ${items.length} من ${page.total}`
                  : `Latest ${items.length} of ${page.total}`
                : `${items.length}`}
          </span>
        }
        actions={
          <Button size="sm" variant="ghost" icon={Download} onClick={() => downloadCsv(filtered, lang)}>
            {ar ? 'تصدير CSV' : 'Export CSV'}
          </Button>
        }
        flush
      >
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5">
          <SegmentedControl
            label={ar ? 'تصفية حسب النتيجة' : 'Filter by outcome'}
            value={outcome}
            options={[
              { value: 'all', label: ar ? 'الكل' : 'All' },
              { value: 'win', label: ar ? 'الرابحة' : 'Winners' },
              { value: 'loss', label: ar ? 'الخاسرة' : 'Losers' },
            ]}
            onChange={setOutcome}
          />
          <SegmentedControl
            label={ar ? 'تصفية حسب الاتجاه' : 'Filter by side'}
            value={side}
            options={[
              { value: 'all', label: ar ? 'كل الاتجاهات' : 'All sides' },
              { value: 'buy', label: ar ? 'شراء' : 'Buy' },
              { value: 'sell', label: ar ? 'بيع' : 'Sell' },
            ]}
            onChange={setSide}
          />
        </div>

        {filtered.length === 0 ? (
          <EmptyState compact title={ar ? 'لا توجد صفقات تطابق التصفية' : 'No closed trades match these filters'} />
        ) : (
          <TableRegion label={ar ? 'جدول الصفقات المغلقة' : 'Closed trades table'}>
            <thead>
              <tr>
                <Th>{ar ? 'أُغلقت' : 'Closed'}</Th>
                <Th>{ar ? 'الأصل' : 'Symbol'}</Th>
                <Th>{ar ? 'الاتجاه' : 'Side'}</Th>
                <Th>{ar ? 'الاستراتيجية' : 'Strategy'}</Th>
                <Th numeric>{ar ? 'الدخول' : 'Entry'}</Th>
                <Th numeric>{ar ? 'الإغلاق' : 'Exit'}</Th>
                <Th numeric>{ar ? 'النتيجة' : 'Result'}</Th>
                <Th>{ar ? 'سبب الإغلاق' : 'Closed by'}</Th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((t) => (
                <tr
                  key={t.setup_id}
                  onClick={() => setSelected(t)}
                  className="cursor-pointer transition-colors hover:bg-hover"
                >
                  <Td className="text-fg-2">
                    <Num>{t.closed_at ? formatDateTime(Date.parse(t.closed_at), timeZone) : '—'}</Num>
                  </Td>
                  <Td>{t.symbol}</Td>
                  <Td>
                    <SideBadge direction={t.direction} lang={lang} />
                  </Td>
                  <Td className="text-fg-2">{strategyTitle(t.pillar, lang)}</Td>
                  <Td numeric>
                    <Num>{formatNumber(t.entry_price, 2)}</Num>
                  </Td>
                  <Td numeric>
                    <Num>{formatNumber(t.exit_price, 2)}</Num>
                  </Td>
                  <Td numeric>
                    <Num className={(t.realized_r ?? 0) > 0 ? 'text-up' : (t.realized_r ?? 0) < 0 ? 'text-down' : ''}>
                      {formatR(t.realized_r)}
                    </Num>
                  </Td>
                  <Td className="text-fg-2">{exitText(t.exit_reason, lang)}</Td>
                </tr>
              ))}
            </tbody>
          </TableRegion>
        )}

        {hasMore && onLoadMore && (
          <div className="flex justify-center border-t border-line p-3">
            <Button size="sm" variant="secondary" loading={loadingMore} onClick={onLoadMore}>
              {ar ? 'تحميل المزيد من الصفقات' : 'Load more trades'}
            </Button>
          </div>
        )}
      </Panel>

      <SideSheet
        open={selected !== null}
        onClose={() => setSelected(null)}
        title={selected ? `${selected.symbol} · ${strategyTitle(selected.pillar, lang)}` : ''}
        meta={
          selected && (
            <Num className={(selected.realized_r ?? 0) > 0 ? 'font-semibold text-up' : (selected.realized_r ?? 0) < 0 ? 'font-semibold text-down' : ''}>
              {formatR(selected.realized_r)}
            </Num>
          )
        }
      >
        {selected && (
          <div dir={ar ? 'rtl' : 'ltr'} className="flex flex-col gap-4 p-4">
            <div className="flex flex-wrap items-center gap-2">
              <SideBadge direction={selected.direction} lang={lang} />
              <Badge tone={(selected.realized_r ?? 0) > 0 ? 'up' : (selected.realized_r ?? 0) < 0 ? 'down' : 'neutral'}>
                {exitText(selected.exit_reason, lang)}
              </Badge>
              {isInstrumentSymbol(selected.symbol) && (
                <Button
                  size="sm"
                  icon={CandlestickChart}
                  className="ms-auto"
                  onClick={() => {
                    if (isInstrumentSymbol(selected.symbol)) {
                      updateWorkspace({ symbol: selected.symbol });
                    }
                    setSelected(null);
                    navigate(`/workspace?symbol=${encodeURIComponent(selected.symbol)}`);
                  }}
                >
                  {ar ? 'افتح الشارت' : 'Open chart'}
                </Button>
              )}
            </div>

            <dl className="grid grid-cols-2 gap-3 rounded-lg border border-line bg-inset p-3 text-sm">
              <div>
                <dt className="text-xs text-fg-3">{ar ? 'الدخول' : 'Entry'}</dt>
                <dd className="font-semibold text-fg">
                  <Num>{formatNumber(selected.entry_price, 2)}</Num>
                </dd>
              </div>
              <div>
                <dt className="text-xs text-fg-3">{ar ? 'الإغلاق' : 'Exit'}</dt>
                <dd className="font-semibold text-fg">
                  <Num>{formatNumber(selected.exit_price, 2)}</Num>
                </dd>
              </div>
              <div>
                <dt className="text-xs text-fg-3">{ar ? 'الوقف الأصلي' : 'Initial stop'}</dt>
                <dd className="font-semibold text-down">
                  <Num>{formatNumber(selected.initial_sl, 2)}</Num>
                </dd>
              </div>
              <div>
                <dt className="text-xs text-fg-3">{ar ? 'النتيجة (R)' : 'Result (R)'}</dt>
                <dd className="font-semibold">
                  <Num className={(selected.realized_r ?? 0) > 0 ? 'text-up' : (selected.realized_r ?? 0) < 0 ? 'text-down' : ''}>
                    {formatR(selected.realized_r)}
                  </Num>
                </dd>
              </div>
            </dl>

            {selectedExplanation && (
              <section className="flex flex-col gap-1">
                <h3 className="text-xs font-medium text-fg-3">{ar ? 'ملخص الإشارة' : 'Signal context'}</h3>
                <p className="text-sm leading-relaxed text-fg-2">{selectedExplanation}</p>
              </section>
            )}

            {selectedFactors.length > 0 && (
              <ul className="flex flex-wrap gap-1.5">
                {selectedFactors.map((f) => (
                  <li key={f.key}>
                    <Badge tone={f.positive ? 'up' : 'down'}>{f.label}</Badge>
                  </li>
                ))}
              </ul>
            )}

            {selectedTimeline.length > 0 && (
              <section className="flex flex-col gap-1.5">
                <h3 className="text-xs font-medium text-fg-3">{ar ? 'سجل الصفقة' : 'Trade timeline'}</h3>
                <ol className="flex flex-col gap-1 text-sm">
                  {selectedTimeline.map((u, i) => (
                    <li key={`${u.kind}-${i}`} className="flex gap-3">
                      <Num className="shrink-0 text-xs leading-5 text-fg-3">{formatDateTime(Date.parse(u.ts), timeZone)}</Num>
                      <span className="text-fg">{updateText(u.kind, lang)}</span>
                    </li>
                  ))}
                </ol>
              </section>
            )}
          </div>
        )}
      </SideSheet>
    </>
  );
}
