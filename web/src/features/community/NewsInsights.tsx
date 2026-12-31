import { useState } from 'react';
import { usePreferences, useServices } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Panel } from '@/components/ui/Panel';
import { SegmentedControl } from '@/components/ui/SegmentedControl';
import { ErrorState, Loading, SkeletonRows } from '@/components/ui/StateViews';
import { TableRegion, Td, Th } from '@/components/ui/Table';
import type { SentimentBucket } from '@/domain/marketExtras';
import { useUiLang } from '@/features/apex/useUiLang';
import { tr } from '@/lib/i18n';
import { useResource } from '@/hooks/useResource';
import { formatDateTime, formatNumber, formatRelative, MISSING } from '@/lib/format';

const WINDOWS = [
  { value: '1h', label: '1 hour' },
  { value: '24h', label: '24 hours' },
  { value: '7d', label: '7 days' },
] as const;
type SentimentWindow = (typeof WINDOWS)[number]['value'];

const score = (v: number | null) => (v === null ? MISSING : `${v > 0 ? '+' : ''}${formatNumber(v, 2)}`);

function Counts({ b }: { b: SentimentBucket }) {
  return (
    <>
      <Td numeric>{b.articles}</Td>
      <Td numeric className="text-up">
        {b.positive}
      </Td>
      <Td numeric>{b.neutral}</Td>
      <Td numeric className="text-down">
        {b.negative}
      </Td>
      <Td numeric>{score(b.meanScore)}</Td>
    </>
  );
}

function SentimentGauge({ bucket, title, lang }: { bucket: SentimentBucket; title: string; lang: 'ar' | 'en' }) {
  const ar = lang === 'ar';
  if (bucket.articles <= 0) return null;
  const posPct = Math.round((bucket.positive / bucket.articles) * 100);
  const neuPct = Math.round((bucket.neutral / bucket.articles) * 100);
  const negPct = Math.max(0, 100 - posPct - neuPct);
  const mood =
    posPct >= negPct + 12
      ? { tone: 'up' as const, label: ar ? 'مزاج إيجابي للذهب' : 'Positive tone' }
      : negPct >= posPct + 12
        ? { tone: 'down' as const, label: ar ? 'مزاج سلبي للذهب' : 'Negative tone' }
        : { tone: 'neutral' as const, label: ar ? 'مزاج محايد / متوازن' : 'Neutral / balanced tone' };

  return (
    <div dir={ar ? 'rtl' : 'ltr'} className="flex flex-col gap-2 border-b border-line bg-inset/40 px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-semibold text-fg">{title}</span>
        <Badge tone={mood.tone}>{mood.label}</Badge>
      </div>
      <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-surface" role="img" aria-label={`${posPct}% positive, ${neuPct}% neutral, ${negPct}% negative`}>
        {posPct > 0 && <div className="bg-up transition-all" style={{ width: `${posPct}%` }} />}
        {neuPct > 0 && <div className="bg-fg-3/35 transition-all" style={{ width: `${neuPct}%` }} />}
        {negPct > 0 && <div className="bg-down transition-all" style={{ width: `${negPct}%` }} />}
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-fg-2">
        <span className="text-up">
          {ar ? 'إيجابي' : 'Positive'}: <strong className="num">{posPct}%</strong> ({bucket.positive})
        </span>
        <span className="text-fg-3">
          {ar ? 'محايد' : 'Neutral'}: <strong className="num">{neuPct}%</strong> ({bucket.neutral})
        </span>
        <span className="text-down">
          {ar ? 'سلبي' : 'Negative'}: <strong className="num">{negPct}%</strong> ({bucket.negative})
        </span>
      </div>
    </div>
  );
}

/**
 * Backend news sentiment per instrument (GET /news/sentiment): visual gauge + counts
 * from the FinBERT classifier. An automated reading of headlines, not advice.
 */
export function NewsSentimentPanel() {
  const services = useServices();
  const [lang] = useUiLang();
  const ar = lang === 'ar';
  const [win, setWin] = useState<SentimentWindow>('24h');
  const res = useResource(`news-sentiment:${win}`, (signal) => services.marketContext.sentiment(win, null, { signal }));
  const goldBucket = res.data?.instruments.find((i) => i.symbol.replace('/', '').toUpperCase() === 'XAUUSD');
  const gaugeBucket = goldBucket && goldBucket.articles > 0 ? goldBucket : res.data?.overall;
  const gaugeTitle =
    goldBucket && goldBucket.articles > 0
      ? ar
        ? 'المزاج الإخباري العام للذهب (XAU/USD)'
        : 'Overall Gold (XAU/USD) news sentiment'
      : ar
        ? 'المزاج الإخباري العام لكل الأخبار'
        : 'Overall market news sentiment';

  return (
    <Panel
      title={tr('News sentiment')}
      meta={<span>{tr('Scored by the backend’s language model; not advice')}</span>}
      actions={<SegmentedControl label={tr('Sentiment window')} value={win} onChange={setWin} options={WINDOWS} />}
      flush
    >
      {res.status === 'loading' ? (
        <Loading label={tr('Loading sentiment')}>
          <SkeletonRows rows={2} className="p-4" />
        </Loading>
      ) : res.status === 'error' && !res.data ? (
        <ErrorState error={res.error} onRetry={res.reload} compact />
      ) : res.data ? (
        <>
          {gaugeBucket && <SentimentGauge bucket={gaugeBucket} title={gaugeTitle} lang={lang} />}
          <TableRegion label={tr('News sentiment by instrument')}>
            <thead>
              <tr>
                <Th>{tr('Instrument')}</Th>
                <Th numeric>{tr('Articles')}</Th>
                <Th numeric>{tr('Positive')}</Th>
                <Th numeric>{tr('Neutral')}</Th>
                <Th numeric>{tr('Negative')}</Th>
                <Th numeric>{tr('Mean score')}</Th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <Td className="font-medium">{tr('All news')}</Td>
                <Counts b={res.data.overall} />
              </tr>
              {res.data.instruments.map((i) => (
                <tr key={i.instrumentId}>
                  <Td>{i.symbol}</Td>
                  <Counts b={i} />
                </tr>
              ))}
            </tbody>
          </TableRegion>
        </>
      ) : null}
    </Panel>
  );
}

/** The backend's news sources (GET /news/sources): where the articles come from and when each was last read. */
export function NewsSourcesDisclosure() {
  const services = useServices();
  const { timeZone } = usePreferences();
  const [open, setOpen] = useState(false);
  const res = useResource(open ? 'news-sources' : 'news-sources:closed', (signal) => (open ? services.marketContext.newsSources({ signal }) : Promise.resolve([])));
  return (
    <details className="rounded-lg border border-line bg-surface" onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary className="cursor-pointer px-4 py-2.5 text-sm font-medium text-fg">{tr('News sources')}</summary>
      <div className="border-t border-line">
        {res.status === 'loading' ? (
          <Loading label={tr('Loading news sources')}>
            <SkeletonRows rows={2} className="p-4" />
          </Loading>
        ) : res.status === 'error' ? (
          <ErrorState error={res.error} onRetry={res.reload} compact />
        ) : (
          <TableRegion label={tr('News sources')}>
            <thead>
              <tr>
                <Th>{tr('Source')}</Th>
                <Th>{tr('Kind')}</Th>
                <Th>{tr('Language')}</Th>
                <Th>{tr('Status')}</Th>
                <Th>{tr('Last fetched')}</Th>
                <Th>{tr('Last error')}</Th>
              </tr>
            </thead>
            <tbody>
              {(res.data ?? []).map((s) => (
                <tr key={s.id}>
                  <Td className="font-medium">{s.name}</Td>
                  <Td>{s.kind.toUpperCase()}</Td>
                  <Td>{s.language}</Td>
                  <Td>
                    <Badge tone={s.isActive ? 'up' : 'neutral'}>{s.isActive ? tr('Active') : tr('Disabled')}</Badge>
                  </Td>
                  <Td title={s.lastFetchedAt ? formatDateTime(s.lastFetchedAt, timeZone) : undefined}>{s.lastFetchedAt ? formatRelative(s.lastFetchedAt) : MISSING}</Td>
                  <Td className="max-w-xs truncate whitespace-nowrap text-fg-2" title={s.lastError ?? undefined}>
                    {s.lastError ?? MISSING}
                  </Td>
                </tr>
              ))}
            </tbody>
          </TableRegion>
        )}
      </div>
    </details>
  );
}
