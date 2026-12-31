import { ArrowUp, ChevronLeft, ChevronRight } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router';
import { usePreferences, useServices } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Form';
import { ChangeText, FeedStatusPill } from '@/components/ui/Market';
import { Page, PageHeader, Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, Skeleton, SkeletonRows } from '@/components/ui/StateViews';
import type { ApexChatSuggestion } from '@/domain/apex';
import { getInstrument } from '@/domain/instruments';
import type { UiLang } from '@/features/apex/apexText';
import { Num } from '@/features/apex/apexUi';
import { ExperimentalNotice } from '@/features/apex/ExperimentalNotice';
import { OpenSignalsList } from '@/features/apex/OpenSignalsList';
import { useOpenSignals } from '@/features/apex/useOpenSignals';
import { useUiLang } from '@/features/apex/useUiLang';
import { dayStats } from '@/features/workspace/dayStats';
import { useNow } from '@/hooks/useEnvironment';
import { useLiveCandles, useLiveQuotes } from '@/hooks/useMarketData';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useResource } from '@/hooks/useResource';
import { formatDateTime, formatPercentChange, formatPrice } from '@/lib/format';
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
            <TypicalRange range={range} lang={lang} />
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

  return (
    <Panel
      title={ar ? 'أخبار الدولار القادمة' : 'Next dollar events'}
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
  const [lang] = useUiLang();
  const ar = lang === 'ar';
  const { open, overview } = useOpenSignals();
  const goldQuote = useLiveQuotes().quotes.get(GOLD)?.price ?? null;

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
          </Panel>
          <div className="flex min-w-0 flex-col gap-5">
            <AskAssistant lang={lang} />
            <NextEvents lang={lang} />
          </div>
        </div>
        <ExperimentalNotice lang={lang} />
      </div>
    </Page>
  );
}
