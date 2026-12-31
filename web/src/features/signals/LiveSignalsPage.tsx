import { BellRing, CandlestickChart, RefreshCw, ShieldCheck } from 'lucide-react';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router';
import { usePreferences, useServices } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Page, PageHeader } from '@/components/ui/Panel';
import { SegmentedControl } from '@/components/ui/SegmentedControl';
import { SideSheet } from '@/components/ui/SideSheet';
import { EmptyState, ErrorState, Loading, SkeletonRows } from '@/components/ui/StateViews';
import { EMPTY_CONTEXT } from '@/domain/assistant';
import type { ApexOverview, ApexSetup } from '@/domain/apex';
import { isInstrumentSymbol } from '@/domain/instruments';
import { strategyTitle, type UiLang } from '@/features/apex/apexText';
import { Num, SubscriptionNotice } from '@/features/apex/apexUi';
import { ExperimentalNotice } from '@/features/apex/ExperimentalNotice';
import { RadarSection } from '@/features/apex/RadarSection';
import { ResultsSection } from '@/features/apex/ResultsSection';
import { SetupCard } from '@/features/apex/SetupCard';
import { TraderSettings } from '@/features/apex/TraderSettings';
import { computePortfolioExposure } from '@/features/apex/tradeMetrics';
import { useUiLang } from '@/features/apex/useUiLang';
import { AssistantPanel, type PromptSuggestion } from '@/features/assistant/AssistantPanel';
import { useLiveQuotes } from '@/hooks/useMarketData';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useResource } from '@/hooks/useResource';
import { formatDateTime, formatMoney, formatNumber, formatR } from '@/lib/format';

const TABS = ['open', 'results', 'radar', 'settings'] as const;
type Tab = (typeof TABS)[number];
type OpenFilter = 'all' | 'fit' | 'buy' | 'sell';

const TAB_LABEL: Record<Tab, { ar: string; en: string }> = {
  open: { ar: 'المفتوحة', en: 'Open' },
  results: { ar: 'النتائج', en: 'Results' },
  radar: { ar: 'الرادار', en: 'Radar' },
  settings: { ar: 'إعداداتي', en: 'My settings' },
};
/** Pushes can be missed while a connection drops, so the page also re-reads now and then. */
const REFRESH_MS = 60_000;
const CLOSED_PAGE_SIZE = 50;

/** What the chat beside the page is about: one signal, or one price. */
type Ask = { kind: 'setup'; setup: ApexSetup } | { kind: 'price'; price: number };

function EngineStatus({ overview, lang, timeZone }: { overview: ApexOverview; lang: UiLang; timeZone: string }) {
  const ar = lang === 'ar';
  if (!overview.heartbeat_stale) return <Badge tone="up">{ar ? 'مباشر' : 'Live'}</Badge>;
  const last = overview.last_heartbeat_at;
  return (
    <Badge tone="warning">
      {ar ? 'المحرك غير متصل' : 'Engine offline'}
      {last && (
        <>
          {ar ? ' منذ ' : ' since '}
          <span dir="ltr">{formatDateTime(Date.parse(last), timeZone)}</span>
        </>
      )}
    </Badge>
  );
}

function askSuggestions(ask: Ask, lang: UiLang): PromptSuggestion[] {
  const ar = lang === 'ar';
  if (ask.kind === 'price') {
    const p = ask.price.toFixed(2);
    return [
      { label: ar ? `ماذا يمكن أن يحدث إذا وصل السعر إلى ${p}؟` : `What could happen if price reaches ${p}?`, focus: { whatIfPrice: ask.price } },
      { label: ar ? `كيف يؤثر الوصول إلى ${p} على الصفقات المفتوحة؟` : `How would ${p} affect the open trades?`, focus: { whatIfPrice: ask.price } },
    ];
  }
  const { setup_id: id, entry_price: entry, current_sl: stop } = ask.setup;
  const focus = { apexSetupId: id };
  return [
    { label: ar ? 'لماذا ظهرت هذه الإشارة؟' : 'Why did this signal appear?', focus },
    { label: ar ? 'ما الحجم والهدف المناسبان لحسابي؟' : 'What size and target suit my account?', focus },
    ...(stop !== null ? [{ label: ar ? `ماذا لو وصل السعر إلى الوقف ${formatNumber(stop, 2)}؟` : `What if price reaches the stop at ${formatNumber(stop, 2)}?`, focus: { ...focus, whatIfPrice: stop } }] : []),
    ...(entry !== null && entry !== stop ? [{ label: ar ? 'ما الذي يُضعف هذه الإشارة؟' : 'What would weaken this signal?', focus }] : []),
  ];
}

/** The one place for everything the signal engine returns: open signals, results, what may come next, and the user's sizing. */
export function LiveSignalsPage() {
  usePageTitle('Signals');
  const services = useServices();
  const navigate = useNavigate();
  const { timeZone, updateWorkspace } = usePreferences();
  const [params, setParams] = useSearchParams();
  const [lang] = useUiLang();
  const [ask, setAsk] = useState<Ask | null>(null);
  const [openFilter, setOpenFilter] = useState<OpenFilter>('all');
  const [loadingMoreClosed, setLoadingMoreClosed] = useState(false);
  const ar = lang === 'ar';
  const wanted = params.get('tab');
  const tab: Tab = TABS.find((t) => t === wanted) ?? 'open';

  const quotes = useLiveQuotes();
  const overview = useResource('apex:overview', (signal) => services.apex.overview({ signal }));
  const open = useResource('apex:open', (signal) => services.apex.openSetups({ limit: 50 }, { signal }));
  const closed = useResource('apex:closed', (signal) => services.apex.closedSetups({ limit: CLOSED_PAGE_SIZE }, { signal }));
  const radar = useResource('apex:radar', (signal) => services.apex.radar('XAUUSD', { signal }));

  const { reload: reloadOverview } = overview;
  const { reload: reloadOpen } = open;
  const { reload: reloadClosed } = closed;
  const { reload: reloadRadar } = radar;
  const entitled = overview.data?.entitled === true;

  useEffect(() => {
    if (!entitled) return;
    return services.apex.subscribe((event) => {
      if (event === 'radar') reloadRadar();
      else if (event === 'setup') {
        reloadOpen();
        reloadClosed();
      }
    });
  }, [services, entitled, reloadOpen, reloadClosed, reloadRadar]);

  useEffect(() => {
    const timer = setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      reloadOverview();
      reloadOpen();
      if (entitled) reloadRadar();
    }, REFRESH_MS);
    return () => clearInterval(timer);
  }, [entitled, reloadOverview, reloadOpen, reloadRadar]);

  const setTab = (next: Tab) =>
    setParams(
      (prev) => {
        const p = new URLSearchParams(prev);
        if (next === 'open') p.delete('tab');
        else p.set('tab', next);
        return p;
      },
      { replace: true },
    );

  const loadMoreClosed = async () => {
    const current = closed.data;
    if (!current || loadingMoreClosed || current.items.length >= current.total) return;
    setLoadingMoreClosed(true);
    try {
      const next = await services.apex.closedSetups({ limit: CLOSED_PAGE_SIZE, offset: current.items.length });
      closed.setData((prev) =>
        prev
          ? {
              ...next,
              items: [...prev.items, ...next.items.filter((x) => !prev.items.some((p) => p.setup_id === x.setup_id))],
            }
          : next,
      );
    } finally {
      setLoadingMoreClosed(false);
    }
  };

  const priceOf = useCallback(
    (sym: string): number | null => {
      const live = isInstrumentSymbol(sym) ? quotes.quotes.get(sym)?.price : undefined;
      if (live != null && Number.isFinite(live)) return live;
      if (sym === 'XAUUSD' && radar.data?.close_price != null) return radar.data.close_price;
      return null;
    },
    [quotes.quotes, radar.data?.close_price],
  );

  const suggestions = useMemo(() => (ask ? askSuggestions(ask, lang) : []), [ask, lang]);
  const askTitle =
    ask?.kind === 'setup'
      ? `${ask.setup.symbol} · ${strategyTitle(ask.setup.pillar, lang)}`
      : ask
        ? ar
          ? `إذا وصل السعر إلى ${formatNumber(ask.price, 2)}`
          : `If price reaches ${formatNumber(ask.price, 2)}`
        : '';

  const items = useMemo(() => open.data?.items ?? [], [open.data?.items]);
  const locked = open.data?.subscription_required === true && !open.data.entitled;
  const exposure = useMemo(() => computePortfolioExposure(items, priceOf), [items, priceOf]);
  const visibleItems = useMemo(
    () =>
      items.filter((s) => {
        if (openFilter === 'buy') return s.direction === 'buy';
        if (openFilter === 'sell') return s.direction === 'sell';
        if (openFilter === 'fit') return !s.personal_plan || (s.personal_plan.fit_grade !== 'skip' && s.personal_plan.fit_grade !== 'caution');
        return true;
      }),
    [items, openFilter],
  );

  const goldPrice = priceOf('XAUUSD');

  return (
    <Page>
      <div dir={ar ? 'rtl' : 'ltr'} className="flex flex-col gap-5">
        <PageHeader
          title={ar ? 'الإشارات' : 'Signals'}
          meta={overview.data && <EngineStatus overview={overview.data} lang={lang} timeZone={timeZone} />}
          actions={
            <>
              <Button size="sm" icon={BellRing} onClick={() => setTab('settings')}>
                {ar ? 'التنبيهات' : 'Notifications'}
              </Button>
              <Button
                size="sm"
                icon={RefreshCw}
                loading={open.isRefreshing}
                onClick={() => {
                  reloadOverview();
                  reloadOpen();
                  reloadClosed();
                  reloadRadar();
                }}
              >
                {ar ? 'تحديث' : 'Refresh'}
              </Button>
            </>
          }
        />
        <ExperimentalNotice lang={lang} />

        {overview.data?.onboarding_completed === false && (
          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-accent/40 bg-surface px-4 py-3 text-sm">
            <ShieldCheck aria-hidden className="size-4 shrink-0 text-accent" />
            <p className="min-w-0 flex-1 text-fg-2">
              {ar
                ? 'أحجام اللوت والمخاطرة محسوبة حالياً على رصيد افتراضي ($10,000). اضبط رصيد حسابك الحقيقي لتصلك أحجام دقيقة.'
                : 'Lot sizes and risk are currently calculated on a default $10,000 balance. Set your real account capital for accurate sizing.'}
            </p>
            <Link to="/risk" className="font-medium text-accent underline underline-offset-2">
              {ar ? 'اضبط رصيدك الآن' : 'Set your capital'}
            </Link>
          </div>
        )}

        <div className="overflow-x-auto">
          <SegmentedControl
            label={ar ? 'أقسام الإشارات' : 'Signal sections'}
            size="md"
            value={tab}
            options={TABS.map((t) => ({ value: t, label: t === 'open' && open.data ? `${TAB_LABEL[t][lang]} (${open.data.total})` : TAB_LABEL[t][lang] }))}
            onChange={setTab}
          />
        </div>

        {tab === 'open' &&
          (open.status === 'loading' ? (
            <Loading label={ar ? 'تحميل الإشارات' : 'Loading signals'}>
              <SkeletonRows rows={4} />
            </Loading>
          ) : open.status === 'error' && !open.data ? (
            <ErrorState error={open.error} onRetry={open.reload} />
          ) : (
            <div className="flex flex-col gap-4">
              {locked && (
                <div className="rounded-xl border border-line bg-surface">
                  <SubscriptionNotice lang={lang} />
                </div>
              )}

              {items.length > 0 && !locked && (
                <section
                  aria-label={ar ? 'ملخص الصفقات المفتوحة' : 'Open exposure summary'}
                  className="flex flex-wrap items-center gap-x-5 gap-y-2 rounded-xl border border-line bg-surface px-4 py-3 text-sm"
                >
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-fg">
                      <Num>{exposure.total}</Num> {ar ? 'مفتوحة' : 'open'}
                    </span>
                    <span className="text-xs text-fg-3">
                      (<Num className="text-up">{exposure.buys}</Num> {ar ? 'شراء' : 'buy'} ·{' '}
                      <Num className="text-down">{exposure.sells}</Num> {ar ? 'بيع' : 'sell'})
                    </span>
                  </div>
                  {exposure.pricedCount > 0 && (
                    <div className="flex items-center gap-1.5">
                      <span className="text-xs text-fg-3">{ar ? 'العائم:' : 'Floating:'}</span>
                      <Num className={exposure.totalFloatingR > 0 ? 'font-semibold text-up' : exposure.totalFloatingR < 0 ? 'font-semibold text-down' : 'font-semibold text-fg'}>
                        {formatR(exposure.totalFloatingR)}
                      </Num>
                      {exposure.totalFloatingUsd != null && (
                        <Num className="text-xs text-fg-2">({formatMoney(exposure.totalFloatingUsd, 'USD', { signed: true })})</Num>
                      )}
                    </div>
                  )}
                  {exposure.remainingRiskUsd != null && exposure.remainingRiskPct != null && (
                    <div className="flex items-center gap-1.5">
                      <span className="text-xs text-fg-3">{ar ? 'المخاطرة المكشوفة:' : 'Open risk:'}</span>
                      <Num className="font-semibold text-fg">
                        ${formatNumber(exposure.remainingRiskUsd, 2)} ({formatNumber(exposure.remainingRiskPct, 2)}%)
                      </Num>
                      {exposure.riskFreeCount > 0 && (
                        <Badge tone="up">
                          {ar ? `${exposure.riskFreeCount} مؤمّنة` : `${exposure.riskFreeCount} protected`}
                        </Badge>
                      )}
                    </div>
                  )}
                  <div className="ms-auto flex flex-wrap items-center gap-2">
                    {items.length > 1 && (
                      <SegmentedControl
                        label={ar ? 'تصفية الصفقات المفتوحة' : 'Filter open trades'}
                        value={openFilter}
                        options={[
                          { value: 'all', label: ar ? 'الكل' : 'All' },
                          { value: 'fit', label: ar ? 'المناسبة لي' : 'Fits me' },
                          { value: 'buy', label: ar ? 'شراء' : 'Buy' },
                          { value: 'sell', label: ar ? 'بيع' : 'Sell' },
                        ]}
                        onChange={setOpenFilter}
                      />
                    )}
                    <Button
                      size="sm"
                      variant="secondary"
                      icon={CandlestickChart}
                      onClick={() => {
                        const firstSym = items[0]?.symbol;
                        if (firstSym && isInstrumentSymbol(firstSym)) updateWorkspace({ symbol: firstSym });
                        navigate(`/workspace?symbol=${encodeURIComponent(firstSym ?? 'XAUUSD')}`);
                      }}
                    >
                      {ar ? 'اعرض على الشارت' : 'View on chart'}
                    </Button>
                  </div>
                </section>
              )}

              {visibleItems.map((s) => (
                <SetupCard
                  key={s.setup_id}
                  setup={s}
                  lang={lang}
                  timeZone={timeZone}
                  livePrice={priceOf(s.symbol)}
                  onAsk={(setup) => setAsk({ kind: 'setup', setup })}
                />
              ))}

              {items.length > 0 && visibleItems.length === 0 && (
                <div className="rounded-xl border border-line bg-surface">
                  <EmptyState
                    compact
                    title={ar ? 'لا توجد صفقات مفتوحة تطابق هذه التصفية' : 'No open signals match this filter'}
                    action={
                      <Button size="sm" onClick={() => setOpenFilter('all')}>
                        {ar ? 'اعرض الكل' : 'Show all'}
                      </Button>
                    }
                  />
                </div>
              )}

              {items.length === 0 && (
                <div className="rounded-xl border border-line bg-surface">
                  <EmptyState
                    title={ar ? 'لا توجد إشارات مفتوحة الآن' : 'No open signals right now'}
                    description={
                      overview.data?.heartbeat_stale
                        ? ar
                          ? 'المحرك غير متصل، لذلك لن تظهر إشارات جديدة حتى يعود.'
                          : 'The engine is offline, so no new signal can appear until it is back.'
                        : ar
                          ? 'تظهر الإشارة الجديدة هنا مباشرة. يمكنك رؤية الأقرب في الرادار.'
                          : 'A new signal appears here by itself. The radar shows what is closest.'
                    }
                    action={
                      <Button size="sm" onClick={() => setTab('radar')}>
                        {ar ? 'افتح الرادار' : 'Open the radar'}
                      </Button>
                    }
                  />
                </div>
              )}
            </div>
          ))}
        {tab === 'results' && (
          <ResultsSection
            closed={closed}
            lang={lang}
            hasMore={Boolean(closed.data && closed.data.items.length < closed.data.total)}
            loadingMore={loadingMoreClosed}
            onLoadMore={() => void loadMoreClosed()}
          />
        )}
        {tab === 'radar' && (
          <RadarSection
            radar={radar}
            lang={lang}
            livePrice={goldPrice}
            onAskPrice={(price) => setAsk({ kind: 'price', price })}
          />
        )}
        {tab === 'settings' && <TraderSettings lang={lang} lastPrice={goldPrice} onSaved={reloadOpen} />}
      </div>

      <SideSheet
        open={ask !== null}
        onClose={() => setAsk(null)}
        title={ar ? 'المساعد' : 'Assistant'}
        meta={<span dir="auto" className="truncate text-xs text-fg-3">{askTitle}</span>}
      >
        {ask && (
          <AssistantPanel
            context={{ ...EMPTY_CONTEXT, symbol: 'XAUUSD' }}
            variant="drawer"
            lang={lang}
            timeZone={timeZone}
            suggestions={suggestions}
            focus={ask.kind === 'setup' ? { apexSetupId: ask.setup.setup_id } : null}
            storageKey={ask.kind === 'setup' ? `ata.assistant.thread.v1:${ask.setup.setup_id}` : 'ata.assistant.thread.v1:what-if'}
          />
        )}
      </SideSheet>
    </Page>
  );
}
