import { ArrowUp, CandlestickChart, ChevronLeft, ChevronRight, Newspaper, Radar } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router';
import { usePreferences, useServices } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Form';
import { ChangeText, FeedStatusPill } from '@/components/ui/Market';
import { Page, PageHeader, Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, Skeleton, SkeletonRows } from '@/components/ui/StateViews';
import type { ApexChatSuggestion, ApexOverview, ApexRadar } from '@/domain/apex';
import { getInstrument } from '@/domain/instruments';
import { strategyTitle, type UiLang } from '@/features/apex/apexText';
import { Num, SideBadge } from '@/features/apex/apexUi';
import { ExperimentalNotice } from '@/features/apex/ExperimentalNotice';
import { OpenSignalsList } from '@/features/apex/OpenSignalsList';
import { useOpenSignals } from '@/features/apex/useOpenSignals';
import { useUiLang } from '@/features/apex/useUiLang';
import { dayStats } from '@/features/workspace/dayStats';
import { useNow } from '@/hooks/useEnvironment';
import { useLiveCandles, useLiveQuotes } from '@/hooks/useMarketData';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useResource } from '@/hooks/useResource';
import { formatDateTime, formatNumber, formatPercentChange, formatPrice, formatR } from '@/lib/format';
import { TypicalRange } from './TypicalRange';
import { useTypicalRange } from './useTypicalRange';

const GOLD = 'XAUUSD' as const;
const DAY = 86_400_000;
const EVENTS_SHOWN = 4;

function MoreLink({ to, lang, children }: { to: string; lang: UiLang; children: ReactNode }) {
  const Icon = lang === 'ar' ? ChevronLeft : ChevronRight;
  return (
    <Link to={to} className="inline-flex items-center gap-1 text-sm text-fg-2 hover:text-fg">
      {children}
      <Icon aria-hidden className="size-4" />
    </Link>
  );
}

function countdownText(ms: number, lang: UiLang): string {
  const min = Math.max(1, Math.round(ms / 60_000));
  if (min < 60) return lang === 'ar' ? `بعد ${min} دقيقة` : `in ${min}m`;
  const h = Math.floor(min / 60);
  if (h < 48) {
    const rem = min % 60;
    return lang === 'ar' ? (rem ? `بعد ${h} س ${rem} د` : `بعد ${h} ساعة`) : rem ? `in ${h}h ${rem}m` : `in ${h}h`;
  }
  const d = Math.round(h / 24);
  return lang === 'ar' ? `بعد ${d} أيام` : `in ${d}d`;
}

function GoldPrice({ lang }: { lang: UiLang }) {
  const ar = lang === 'ar';
  const inst = getInstrument(GOLD);
  const live = useLiveCandles(GOLD, '15m');
  const quote = useLiveQuotes().quotes.get(GOLD);
  const range = useTypicalRange(GOLD);
  const stats = dayStats(live.candles, quote);
  const p = inst.pricePrecision;

  return (
    <section aria-label={ar ? 'سعر الذهب' : 'Gold price'} className="flex flex-wrap items-center gap-x-10 gap-y-4 rounded-xl border border-line bg-surface p-4">
      {live.resource.status === 'loading' ? (
        <Skeleton className="h-12 w-64" />
      ) : !stats ? (
        <p className="text-sm text-fg-2">{ar ? 'سعر الذهب غير متوفر الآن.' : 'The gold price is not available right now.'}</p>
      ) : (
        <>
          <div>
            <p className="flex items-center gap-2 text-xs text-fg-3">
              {ar ? 'الذهب' : 'Gold'} <Num>{inst.display}</Num> <FeedStatusPill status={live.feedStatus} />
            </p>
            <p className="mt-1 flex items-baseline gap-3">
              <Num className="text-2xl font-semibold text-fg">{formatPrice(stats.price, p)}</Num>
              <span dir="ltr">
                <ChangeText value={stats.change} text={formatPercentChange(stats.changeRatio)} />
              </span>
            </p>
          </div>
          <dl className="flex flex-wrap gap-x-10 gap-y-3">
            <div>
              <dt className="text-xs text-fg-3">{ar ? 'أدنى وأعلى سعر خلال 24 ساعة' : '24-hour low and high'}</dt>
              <dd className="mt-0.5 text-base font-semibold text-fg">
                <Num>
                  {formatPrice(stats.low, p)} – {formatPrice(stats.high, p)}
                </Num>
              </dd>
            </div>
            <TypicalRange range={range} lang={lang} currentRangeUsd={stats.high - stats.low} />
          </dl>
        </>
      )}
      <span className="ms-auto">
        <MoreLink to="/workspace" lang={lang}>
          {ar ? 'افتح الشارت' : 'Open the chart'}
        </MoreLink>
      </span>
    </section>
  );
}

function GoldNewsPulse({ lang, overview }: { lang: UiLang; overview: ApexOverview | undefined }) {
  const ar = lang === 'ar';
  const services = useServices();
  const sent = useResource('today:news-sentiment', async (signal) => {
    try {
      return await services.marketContext.sentiment('24h', null, { signal });
    } catch {
      return null;
    }
  });

  const bucket =
    sent.data?.instruments.find((i) => i.symbol.replace('/', '').toUpperCase() === GOLD) ??
    sent.data?.overall ??
    null;
  const totalArticles = bucket?.articles ?? 0;
  const posPct = totalArticles > 0 && bucket ? Math.round((bucket.positive / totalArticles) * 100) : 0;
  const neuPct = totalArticles > 0 && bucket ? Math.round((bucket.neutral / totalArticles) * 100) : 0;
  const negPct = totalArticles > 0 && bucket ? Math.max(0, 100 - posPct - neuPct) : 0;
  const mood =
    !bucket || totalArticles === 0
      ? null
      : posPct >= negPct + 12
        ? { tone: 'up' as const, label: ar ? 'يميل للإيجابية' : 'Leaning positive' }
        : negPct >= posPct + 12
          ? { tone: 'down' as const, label: ar ? 'يميل للسلبية' : 'Leaning negative' }
          : { tone: 'neutral' as const, label: ar ? 'متوازن / محايد' : 'Balanced / neutral' };

  const closed = overview?.closed_summary;
  if (!mood && (!closed || closed.trades === 0)) return null;

  return (
    <div className="grid gap-5 lg:grid-cols-2">
      {mood && bucket && (
        <Panel
          title={ar ? 'نبض أخبار الذهب (24 ساعة)' : 'Gold news pulse (24h)'}
          meta={<Badge tone={mood.tone}>{mood.label}</Badge>}
          actions={
            <MoreLink to="/community/news" lang={lang}>
              {ar ? 'الأخبار' : 'News'}
            </MoreLink>
          }
        >
          <div className="flex flex-col gap-2.5">
            <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-inset" aria-hidden>
              {posPct > 0 && <div className="bg-up" style={{ width: `${posPct}%` }} />}
              {neuPct > 0 && <div className="bg-fg-3/35" style={{ width: `${neuPct}%` }} />}
              {negPct > 0 && <div className="bg-down" style={{ width: `${negPct}%` }} />}
            </div>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-fg-2">
              <span className="inline-flex items-center gap-1">
                <Newspaper aria-hidden className="size-3.5 text-fg-3" />
                <Num>{totalArticles}</Num> {ar ? 'خبر' : 'articles'}
              </span>
              <span className="text-up">
                {ar ? 'إيجابي' : 'Positive'} <Num>{posPct}%</Num>
              </span>
              <span className="text-fg-3">
                {ar ? 'محايد' : 'Neutral'} <Num>{neuPct}%</Num>
              </span>
              <span className="text-down">
                {ar ? 'سلبي' : 'Negative'} <Num>{negPct}%</Num>
              </span>
            </div>
          </div>
        </Panel>
      )}
      {closed && closed.trades > 0 && (
        <Panel
          title={ar ? 'السجل الموثّق للمحرك' : 'Verified engine track record'}
          actions={
            <MoreLink to="/signals?tab=results" lang={lang}>
              {ar ? 'النتائج' : 'Results'}
            </MoreLink>
          }
        >
          <dl className="grid grid-cols-3 gap-3 text-sm">
            <div>
              <dt className="text-xs text-fg-3">{ar ? 'الصفقات' : 'Trades'}</dt>
              <dd className="mt-0.5 text-base font-semibold text-fg">
                <Num>{closed.trades}</Num>
              </dd>
            </div>
            <div>
              <dt className="text-xs text-fg-3">{ar ? 'المجموع (R)' : 'Total (R)'}</dt>
              <dd className="mt-0.5 text-base font-semibold">
                <Num className={closed.total_r > 0 ? 'text-up' : closed.total_r < 0 ? 'text-down' : 'text-fg'}>
                  {formatR(closed.total_r)}
                </Num>
              </dd>
            </div>
            <div>
              <dt className="text-xs text-fg-3">{ar ? 'معامل الربح' : 'Profit factor'}</dt>
              <dd className="mt-0.5 text-base font-semibold text-fg">
                <Num>{closed.profit_factor != null ? formatNumber(closed.profit_factor, 2) : '—'}</Num>
              </dd>
            </div>
          </dl>
        </Panel>
      )}
    </div>
  );
}

function NearestRadarPreview({ radar, livePrice, lang }: { radar: ApexRadar | null; livePrice: number | null; lang: UiLang }) {
  const ar = lang === 'ar';
  const near = (radar?.data?.near_misses ?? []).slice(0, 2);
  if (near.length === 0) return null;
  const ref = livePrice ?? radar?.close_price ?? null;

  return (
    <div className="border-t border-line bg-inset/40 px-4 py-3">
      <div className="mb-2 flex items-center justify-between gap-2 text-xs">
        <span className="inline-flex items-center gap-1.5 font-medium text-fg-2">
          <Radar aria-hidden className="size-3.5 text-accent" />
          {ar ? 'الأقرب حالياً على الرادار' : 'Closest on the Radar now'}
        </span>
        <div className="flex items-center gap-3">
          <Link to="/workspace?symbol=XAUUSD&radar=1" className="inline-flex items-center gap-1 text-accent hover:underline">
            <CandlestickChart aria-hidden className="size-3" />
            {ar ? 'الشارت' : 'Chart'}
          </Link>
          <Link to="/signals?tab=radar" className="text-fg-2 hover:text-fg">
            {ar ? 'كل الرادار' : 'Full radar'}
          </Link>
        </div>
      </div>
      <ul className="flex flex-col gap-2">
        {near.map((n, idx) => {
          const dist = n.trigger_price != null && ref != null ? Math.abs(n.trigger_price - ref) : n.distance_usd != null ? Math.abs(n.distance_usd) : null;
          return (
            <li key={`${n.pillar}-${idx}`} className="flex flex-wrap items-center gap-2 rounded-lg border border-line bg-surface px-3 py-2 text-xs">
              <SideBadge direction={n.direction} lang={lang} />
              <span className="font-medium text-fg">{strategyTitle(n.pillar, lang)}</span>
              {n.trigger_price != null && (
                <span className="ms-auto text-fg-2">
                  <Num className="font-semibold text-fg">{formatNumber(n.trigger_price, 2)}</Num>
                  {dist != null && (
                    <span className="text-fg-3">
                      {' '}
                      ({ar ? 'يبعد ' : ''}
                      <Num>${formatNumber(dist, 2)}</Num>
                      {ar ? '' : ' away'})
                    </span>
                  )}
                </span>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function questionHref(s: ApexChatSuggestion): string {
  const q = new URLSearchParams({ q: s.prompt });
  if (s.apex_setup_id) q.set('apex_setup_id', s.apex_setup_id);
  if (s.what_if_price) q.set('what_if_price', String(s.what_if_price));
  return `/assistant?${q}`;
}

function AskAssistant({ lang }: { lang: UiLang }) {
  const ar = lang === 'ar';
  const services = useServices();
  const navigate = useNavigate();
  const [text, setText] = useState('');
  const ready = useResource(`apex:chat:suggestions:${lang}`, (signal) => services.apex.chatSuggestions({ symbol: GOLD, language: lang }, { signal }));

  // Two open signals of one strategy produce the same words, so the second adds nothing here.
  const questions = [...new Map((ready.data?.suggestions ?? []).map((s) => [s.label, s] as const)).values()].slice(0, 3);

  return (
    <Panel title={ar ? 'اسأل المساعد' : 'Ask the assistant'}>
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (text.trim()) navigate(`/assistant?q=${encodeURIComponent(text.trim())}`);
        }}
      >
        <Input
          // An empty field has no text to take its direction from.
          dir={text ? 'auto' : ar ? 'rtl' : 'ltr'}
          aria-label={ar ? 'سؤالك' : 'Your question'}
          placeholder={ar ? 'ماذا لو وصل الذهب إلى…؟' : 'What if gold reaches…?'}
          maxLength={1000}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <Button type="submit" variant="primary" icon={ArrowUp} disabled={!text.trim()}>
          {ar ? 'إرسال' : 'Send'}
        </Button>
      </form>
      {questions.length > 0 && (
        <ul className="mt-3 flex flex-col gap-1">
          {questions.map((s) => (
            <li key={s.label}>
              <Link to={questionHref(s)} className="block rounded-md px-2 py-1.5 text-sm text-fg-2 hover:bg-hover hover:text-fg">
                {s.label}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function NextEvents({ lang }: { lang: UiLang }) {
  const ar = lang === 'ar';
  const services = useServices();
  const { timeZone } = usePreferences();
  const now = useNow(60_000);
  const res = useResource('today:events', (signal) => {
    const start = Date.now();
    return services.calendar.events({ start, end: start + 3 * DAY, currencies: ['USD'], minImpact: 'medium' }, { signal });
  });
  const events = (res.data?.events ?? []).filter((e) => e.scheduledAt !== null && e.scheduledAt > now).slice(0, EVENTS_SHOWN);
  const nextHigh = events.find((e) => e.impact === 'high' && e.scheduledAt !== null);
  const highMs = nextHigh?.scheduledAt != null ? nextHigh.scheduledAt - now : null;

  return (
    <Panel
      title={ar ? 'أخبار الدولار القادمة' : 'Next dollar events'}
      meta={
        highMs != null ? (
          <Badge tone={highMs <= 30 * 60_000 ? 'danger' : 'warning'}>{countdownText(highMs, lang)}</Badge>
        ) : undefined
      }
      actions={
        <MoreLink to="/calendar" lang={lang}>
          {ar ? 'التقويم' : 'Calendar'}
        </MoreLink>
      }
      flush
    >
      {res.status === 'loading' ? (
        <SkeletonRows rows={3} className="p-4" />
      ) : res.status === 'error' && !res.data ? (
        <ErrorState error={res.error} onRetry={res.reload} compact />
      ) : events.length === 0 ? (
        <EmptyState compact title={ar ? 'لا يوجد خبر مهم خلال 3 أيام' : 'No important event in the next 3 days'} />
      ) : (
        <ul className="flex flex-col divide-y divide-line">
          {events.map((e) => (
            <li key={e.key} className="flex items-center gap-3 px-4 py-2.5 text-sm">
              <Num className="shrink-0 text-xs text-fg-3">{formatDateTime(e.scheduledAt ?? 0, timeZone)}</Num>
              <span dir="ltr" className="min-w-0 flex-1 truncate text-start text-fg">
                {e.title}
              </span>
              <Badge tone={e.impact === 'high' ? 'danger' : 'warning'}>{e.impact === 'high' ? (ar ? 'قوي' : 'High') : ar ? 'متوسط' : 'Medium'}</Badge>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

/** The first page after sign-in: what matters now, each part one click from its full page. */
export function TodayPage() {
  usePageTitle('Today');
  const services = useServices();
  const [lang] = useUiLang();
  const ar = lang === 'ar';
  const { open, overview } = useOpenSignals();
  const goldQuote = useLiveQuotes().quotes.get(GOLD)?.price ?? null;
  const entitled = overview.data?.entitled === true;

  const radar = useResource(
    `today:radar:${entitled ? '1' : '0'}`,
    async (signal) => {
      if (!entitled) return null;
      try {
        return await services.apex.radar(GOLD, { signal });
      } catch {
        return null;
      }
    },
  );

  const hasOpen = (open.data?.items.length ?? 0) > 0;

  return (
    <Page>
      <div dir={ar ? 'rtl' : 'ltr'} className="flex flex-col gap-5">
        <PageHeader
          title={ar ? 'اليوم' : 'Today'}
          meta={
            overview.data && (
              <Badge tone={overview.data.heartbeat_stale ? 'warning' : 'up'}>
                {overview.data.heartbeat_stale ? (ar ? 'المحرك غير متصل' : 'Engine offline') : ar ? 'المحرك مباشر' : 'Engine live'}
              </Badge>
            )
          }
        />
        <GoldPrice lang={lang} />
        <div className="grid items-start gap-5 lg:grid-cols-2">
          <Panel
            title={ar ? 'الإشارات المفتوحة' : 'Open signals'}
            meta={open.data && open.data.total > 0 && <Num>{open.data.total}</Num>}
            actions={
              <MoreLink to="/signals" lang={lang}>
                {ar ? 'كل الإشارات' : 'All signals'}
              </MoreLink>
            }
            flush
          >
            <OpenSignalsList open={open} overview={overview} lang={lang} livePrice={goldQuote} />
            {!hasOpen && <NearestRadarPreview radar={radar.data ?? null} livePrice={goldQuote} lang={lang} />}
          </Panel>
          <div className="flex min-w-0 flex-col gap-5">
            <AskAssistant lang={lang} />
            <NextEvents lang={lang} />
          </div>
        </div>
        <GoldNewsPulse lang={lang} overview={overview.data} />
        <ExperimentalNotice lang={lang} />
      </div>
    </Page>
  );
}
