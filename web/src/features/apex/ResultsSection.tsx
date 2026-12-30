import { usePreferences } from '@/app/contexts';
import { Panel, Stat } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/StateViews';
import { TableRegion, Td, Th } from '@/components/ui/Table';
import type { ApexClosedPage } from '@/domain/apex';
import type { Resource } from '@/hooks/useResource';
import { formatDateTime, formatNumber, formatR } from '@/lib/format';
import { exitText, strategyTitle, type UiLang } from './apexText';
import { Num, SideBadge } from './apexUi';

/** Closed trades and what they add up to. */
export function ResultsSection({ closed, lang }: { closed: Resource<ApexClosedPage>; lang: UiLang }) {
  const ar = lang === 'ar';
  const { timeZone } = usePreferences();
  if (closed.status === 'loading') return <SkeletonRows rows={5} />;
  if (closed.status === 'error' && !closed.data) return <ErrorState error={closed.error} onRetry={closed.reload} compact />;
  const page = closed.data;
  if (!page?.items.length)
    return (
      <Panel title={ar ? 'الصفقات المغلقة' : 'Closed trades'}>
        <EmptyState compact title={ar ? 'لا توجد صفقات مغلقة بعد' : 'No closed trades yet'} description={ar ? 'تظهر نتيجة كل صفقة هنا عند إغلاقها.' : 'Each trade’s result appears here when it closes.'} />
      </Panel>
    );
  const s = page.summary;
  return (
    <>
      <dl className="grid grid-cols-2 gap-4 rounded-xl border border-line bg-surface p-4 sm:grid-cols-4">
        <Stat label={ar ? 'الصفقات' : 'Trades'} value={<Num>{s.trades}</Num>} />
        <Stat label={ar ? 'الرابحة' : 'Winners'} value={<Num>{formatNumber(s.win_rate_pct, 1)}%</Num>} />
        <Stat
          label={ar ? 'المجموع (R)' : 'Total (R)'}
          value={<Num>{formatR(s.total_r)}</Num>}
          hint={ar ? '1R = المبلغ المخاطر به في الصفقة' : '1R = the amount risked on a trade'}
        />
        <Stat
          label={ar ? 'معامل الربح' : 'Profit factor'}
          value={<Num>{s.profit_factor === null ? '—' : formatNumber(s.profit_factor, 2)}</Num>}
          hint={ar ? 'الأرباح مقسومة على الخسائر' : 'Profits divided by losses'}
        />
      </dl>
      <Panel
        title={ar ? 'الصفقات المغلقة' : 'Closed trades'}
        meta={page.total > page.items.length ? <span>{ar ? `آخر ${page.items.length} من ${page.total}` : `Latest ${page.items.length} of ${page.total}`}</span> : undefined}
        flush
      >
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
            {page.items.map((t) => (
              <tr key={t.setup_id}>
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
                  <Num className={(t.realized_r ?? 0) > 0 ? 'text-up' : (t.realized_r ?? 0) < 0 ? 'text-down' : ''}>{formatR(t.realized_r)}</Num>
                </Td>
                <Td className="text-fg-2">{exitText(t.exit_reason, lang)}</Td>
              </tr>
            ))}
          </tbody>
        </TableRegion>
      </Panel>
    </>
  );
}
