import { Bot, ExternalLink, ShieldCheck } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { usePreferences, useServices } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { SideSheet } from '@/components/ui/SideSheet';
import { EMPTY_CONTEXT } from '@/domain/assistant';
import type { ApexSetup } from '@/domain/apex';
import { getInstrument, INSTRUMENT_SYMBOLS, isInstrumentSymbol, type InstrumentSymbol } from '@/domain/instruments';
import type { Timeframe } from '@/domain/market';
import { strategyTitle } from '@/features/apex/apexText';
import { Num, SideBadge } from '@/features/apex/apexUi';
import { OpenSignalsList } from '@/features/apex/OpenSignalsList';
import { buildRadarLevels, buildTradeChartOverlay } from '@/features/apex/signalLevels';
import { computeLiveTradeMetrics } from '@/features/apex/tradeMetrics';
import { useOpenSignals } from '@/features/apex/useOpenSignals';
import { useUiLang } from '@/features/apex/useUiLang';
import { AssistantPanel, type PromptSuggestion } from '@/features/assistant/AssistantPanel';
import { TypicalRange } from '@/features/today/TypicalRange';
import { useTypicalRange } from '@/features/today/useTypicalRange';
import { tr } from '@/lib/i18n';
import { useMediaQuery, useNow } from '@/hooks/useEnvironment';
import { useHotkeys } from '@/hooks/useHotkeys';
import { useLiveCandles, useLiveQuotes } from '@/hooks/useMarketData';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useResource } from '@/hooks/useResource';
import { cn } from '@/lib/cn';
import { formatMoney, formatNumber, formatR } from '@/lib/format';
import { ChartArea } from './ChartArea';
import { ChartToolbar } from './ChartToolbar';
import { InstrumentHeader } from './InstrumentHeader';
import { Watchlist } from './Watchlist';

type SideTab = 'signals' | 'watchlist';

/** Chart, watchlist and interactive open-trade + radar overlays, with a signal-aware assistant one click away. */
export function LiveWorkspacePage() {
  const services = useServices();
  const { activeWorkspace: ws, updateWorkspace, timeZone } = usePreferences();
  const [params, setParams] = useSearchParams();
  const urlSymbol = params.get('symbol');
  const urlSetupId = params.get('setup');
  const urlRadar = params.get('radar') === '1';

  // Honour deep links like /workspace?symbol=XAUUSD&setup=...&radar=1.
  useEffect(() => {
    if (urlSymbol && isInstrumentSymbol(urlSymbol) && urlSymbol !== ws.symbol) {
      updateWorkspace({ symbol: urlSymbol });
    }
  }, [urlSymbol, ws.symbol, updateWorkspace]);

  const instrument = getInstrument(ws.symbol);
  usePageTitle(tr('{0} {1} · Chart', [instrument.display, ws.timeframe]));
  const live = useLiveCandles(ws.symbol, ws.timeframe);
  const quotes = useLiveQuotes();
  const now = useNow(1000);
  const wide = useMediaQuery('(min-width: 90rem)');
  const [lang] = useUiLang();
  const ar = lang === 'ar';
  const { open, overview } = useOpenSignals();
  const entitled = overview.data?.entitled === true;

  // Radar levels for the active instrument (gracefully returns null for instruments without radar).
  const radar = useResource(
    `workspace:radar:${ws.symbol}:${entitled ? '1' : '0'}`,
    async (signal) => {
      if (!entitled) return null;
      try {
        return await services.apex.radar(ws.symbol, { signal });
      } catch {
        return null;
      }
    },
  );
  const { reload: reloadRadar } = radar;

  useEffect(() => {
    if (!entitled) return;
    return services.apex.subscribe((event) => {
      if (event === 'radar') reloadRadar();
    });
  }, [services, entitled, reloadRadar]);

  const [selectedSetupId, setSelectedSetupId] = useState<string | null>(urlSetupId);
  const [hiddenIds, setHiddenIds] = useState<Set<string>>(() => new Set());
  const [showTrades, setShowTrades] = useState(true);
  const [showZones, setShowZones] = useState(true);
  const [showRadar, setShowRadar] = useState(urlRadar);
  const [fitLevels, setFitLevels] = useState(true);
  const [sideTab, setSideTab] = useState<SideTab>('signals');
  const [askTarget, setAskTarget] = useState<'instrument' | 'setup' | null>(null);

  useEffect(() => {
    if (urlSetupId) {
      setSelectedSetupId(urlSetupId);
      setShowTrades(true);
    }
  }, [urlSetupId]);

  useEffect(() => {
    if (urlRadar) setShowRadar(true);
  }, [urlRadar]);

  const currentPrice = quotes.quotes.get(ws.symbol)?.price ?? live.candles[live.candles.length - 1]?.close ?? null;
  const symbolOpenTrades = useMemo(
    () => (open.data?.items ?? []).filter((s) => s.symbol === ws.symbol),
    [open.data?.items, ws.symbol],
  );

  const tradeOverlay = useMemo(
    () =>
      buildTradeChartOverlay(symbolOpenTrades, ws.symbol, lang, {
        focusedId: selectedSetupId,
        hiddenIds,
        showTrades,
        showZones,
        livePrice: currentPrice,
      }),
    [symbolOpenTrades, ws.symbol, lang, selectedSetupId, hiddenIds, showTrades, showZones, currentPrice],
  );

  const radarLevels = useMemo(
    () => buildRadarLevels(radar.data, ws.symbol, lang, 4),
    [radar.data, ws.symbol, lang],
  );

  const combinedLevels = useMemo(
    () => [...tradeOverlay.levels, ...(showRadar ? radarLevels : [])],
    [tradeOverlay.levels, showRadar, radarLevels],
  );

  const focusedSetup = tradeOverlay.focusedSetup;
  const focusedMetrics = useMemo(
    () => (focusedSetup ? computeLiveTradeMetrics(focusedSetup, currentPrice) : null),
    [focusedSetup, currentPrice],
  );

  const range = useTypicalRange(ws.symbol);
  // Last 24 hourly closes per instrument, for watchlist sparklines.
  const sparkRes = useResource('sparklines', async (signal) => {
    const series = await Promise.all(INSTRUMENT_SYMBOLS.map((s) => services.market.getCandles(s, '1h', { signal, limit: 24 })));
    return new Map(series.map((x) => [x.symbol, x.candles.map((c) => c.close)] as const));
  });

  const step = (delta: number) => {
    const i = INSTRUMENT_SYMBOLS.indexOf(ws.symbol);
    const next = INSTRUMENT_SYMBOLS[(i + delta + INSTRUMENT_SYMBOLS.length) % INSTRUMENT_SYMBOLS.length];
    if (next) updateWorkspace({ symbol: next });
  };
  const setTimeframe = (timeframe: Timeframe) => updateWorkspace({ timeframe });
  useHotkeys({
    '1': () => setTimeframe('15m'),
    '2': () => setTimeframe('1h'),
    '3': () => setTimeframe('4h'),
    '[': () => step(-1),
    ']': () => step(1),
    t: () => setShowTrades((v) => !v),
    z: () => setShowZones((v) => !v),
    r: () => setShowRadar((v) => !v),
  });

  const handleSelectSetup = (setup: ApexSetup) => {
    setSelectedSetupId(setup.setup_id);
    setShowTrades(true);
    if (hiddenIds.has(setup.setup_id)) {
      setHiddenIds((prev) => {
        const next = new Set(prev);
        next.delete(setup.setup_id);
        return next;
      });
    }
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        next.set('symbol', setup.symbol);
        next.set('setup', setup.setup_id);
        return next;
      },
      { replace: true },
    );
  };

  const handleToggleVisible = (setupId: string) => {
    setHiddenIds((prev) => {
      const next = new Set(prev);
      if (next.has(setupId)) next.delete(setupId);
      else next.add(setupId);
      return next;
    });
  };

  const setupSuggestions = useMemo<PromptSuggestion[]>(() => {
    if (!focusedSetup) return [];
    const focus = { apexSetupId: focusedSetup.setup_id };
    return [
      { label: ar ? 'لماذا ظهرت هذه الإشارة؟' : 'Why did this signal appear?', focus },
      { label: ar ? 'ما الحجم والهدف المناسبان لحسابي؟' : 'What size and target suit my account?', focus },
      { label: ar ? 'ما الذي يُضعف هذه الصفقة الآن؟' : 'What would weaken this trade now?', focus },
    ];
  }, [focusedSetup, ar]);

  const watchlist = (
    <Watchlist quotes={quotes} active={ws.symbol} onSelect={(symbol) => updateWorkspace({ symbol })} sparks={sparkRes.data ?? new Map<InstrumentSymbol, number[]>()} />
  );
  const signals = (
    <section aria-label={ar ? 'إشارات هذه الأداة' : tr('Signals on this instrument')} dir={ar ? 'rtl' : 'ltr'} className="flex h-full flex-col bg-surface">
      {wide && (
        <div className="flex h-11 shrink-0 items-center justify-between border-b border-line px-4">
          <h2 className="text-sm font-semibold text-fg">
            {ar ? 'الإشارات المفتوحة' : tr('Open signals')}
            {symbolOpenTrades.length > 0 && <span className="num ms-1.5 text-xs font-normal text-fg-3">({symbolOpenTrades.length})</span>}
          </h2>
          <Link to="/signals" className="text-xs text-fg-3 hover:text-fg">
            {ar ? 'كل الإشارات' : 'All'}
          </Link>
        </div>
      )}
      <div className="min-h-0 flex-1 overflow-y-auto">
        <OpenSignalsList
          open={open}
          overview={overview}
          lang={lang}
          symbol={ws.symbol}
          limit={10}
          livePrice={currentPrice}
          selectedId={focusedSetup?.setup_id ?? null}
          hiddenIds={hiddenIds}
          onSelect={handleSelectSetup}
          onToggleVisible={handleToggleVisible}
        />
        <dl className="border-t border-line px-4 py-3 empty:hidden">
          <TypicalRange range={range} lang={lang} />
        </dl>
      </div>
      <div className="shrink-0 border-t border-line p-3">
        <Button icon={Bot} variant="primary" className="w-full" onClick={() => setAskTarget(focusedSetup ? 'setup' : 'instrument')}>
          {focusedSetup ? (ar ? 'اسأل عن الصفقة المحددة' : 'Ask about focused trade') : ar ? 'اسأل المساعد' : tr('Ask the assistant')}
        </Button>
      </div>
    </section>
  );

  return (
    <div className="flex flex-col lg:min-h-0 lg:flex-1">
      <InstrumentHeader
        instrument={instrument}
        candles={live.candles}
        quote={quotes.quotes.get(ws.symbol)}
        feedStatus={live.feedStatus}
        lastUpdateMs={live.lastUpdateMs}
        provenance={live.resource.data?.provenance}
        timeZone={timeZone}
        now={now}
        loading={live.resource.status === 'loading'}
      />
      <ChartToolbar
        timeframe={ws.timeframe}
        chartType={ws.chartType}
        indicators={ws.indicators}
        onTimeframe={setTimeframe}
        onChartType={(chartType) => updateWorkspace({ chartType })}
        onIndicators={(indicators) => updateWorkspace({ indicators })}
        liveLayers={{
          lang,
          openCount: symbolOpenTrades.length,
          radarCount: radarLevels.length,
          showTrades,
          showZones,
          showRadar,
          fitLevels,
          onShowTrades: setShowTrades,
          onShowZones: setShowZones,
          onShowRadar: setShowRadar,
          onFitLevels: setFitLevels,
        }}
      />

      {focusedSetup && focusedMetrics && showTrades && (
        <div
          dir={ar ? 'rtl' : 'ltr'}
          className="flex flex-wrap items-center gap-x-4 gap-y-1.5 border-b border-line bg-inset/70 px-3 py-2 text-xs"
        >
          <div className="flex items-center gap-2">
            <SideBadge direction={focusedSetup.direction} lang={lang} />
            <strong className="text-fg">{strategyTitle(focusedSetup.pillar, lang)}</strong>
          </div>
          {focusedMetrics.floatingR != null && (
            <Badge tone={focusedMetrics.floatingR > 0 ? 'up' : focusedMetrics.floatingR < 0 ? 'down' : 'neutral'}>
              {ar ? 'العائم ' : 'Live '}
              <Num>{formatR(focusedMetrics.floatingR)}</Num>
              {focusedMetrics.floatingUsd != null && (
                <>
                  {' · '}
                  <Num>{formatMoney(focusedMetrics.floatingUsd, 'USD', { signed: true })}</Num>
                </>
              )}
            </Badge>
          )}
          <span className="text-fg-2">
            {ar ? 'الدخول ' : 'Entry '}
            <Num className="font-semibold text-fg">{formatNumber(focusedSetup.entry_price, 2)}</Num>
            {' · '}
            {ar ? 'الوقف ' : 'SL '}
            <Num className={cn('font-semibold', focusedMetrics.isRiskFree ? 'text-up' : 'text-down')}>
              {formatNumber(focusedSetup.current_sl, 2)}
            </Num>
            {focusedMetrics.isRiskFree && <ShieldCheck aria-hidden className="ms-1 inline size-3.5 text-up" />}
            {focusedMetrics.tp1Price != null && (
              <>
                {' · '}
                {ar ? 'الهدف ' : 'TP1 '}
                <Num className="font-semibold text-up">{formatNumber(focusedMetrics.tp1Price, 2)}</Num>
              </>
            )}
          </span>
          {focusedSetup.personal_plan && (
            <span className="text-fg-2">
              {ar ? 'الحجم ' : 'Size '}
              <Num className="font-semibold text-accent">{formatNumber(focusedSetup.personal_plan.recommended_lots, 2)}</Num> {ar ? 'لوت' : 'lots'}
            </span>
          )}
          <div className="ms-auto flex items-center gap-2">
            <Button size="sm" variant="ghost" icon={Bot} onClick={() => setAskTarget('setup')}>
              {ar ? 'اسأل عن الصفقة' : 'Ask about trade'}
            </Button>
            <Link to="/signals" className="inline-flex items-center gap-1 text-fg-2 hover:text-fg">
              {ar ? 'التفاصيل' : 'Details'}
              <ExternalLink aria-hidden className="size-3" />
            </Link>
          </div>
        </div>
      )}

      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        {wide && (
          <aside aria-label={tr('Watchlist')} className="w-[272px] shrink-0 border-e border-line bg-surface">
            <h2 className="flex h-11 items-center border-b border-line px-4 text-sm font-semibold text-fg">{tr('Watchlist')}</h2>
            <div className="h-[calc(100%-2.75rem)]">{watchlist}</div>
          </aside>
        )}
        <section aria-label={tr('Price chart')} className="relative h-[420px] min-w-0 bg-surface sm:h-[480px] lg:h-auto lg:flex-1">
          <ChartArea
            instrument={instrument}
            live={live}
            levels={combinedLevels}
            tradeZones={tradeOverlay.tradeZones}
            tradeMarkers={tradeOverlay.markers}
            includeLevelsInScale={fitLevels}
          />
        </section>
        <div className="flex min-h-0 flex-col border-t border-line lg:w-[300px] lg:shrink-0 lg:border-t-0 lg:border-s">
          {wide ? (
            signals
          ) : (
            <>
              <div role="tablist" aria-label={tr('Side panel')} className="flex shrink-0 border-b border-line bg-surface">
                {(['signals', 'watchlist'] as const).map((tab) => (
                  <button
                    key={tab}
                    role="tab"
                    type="button"
                    id={`side-tab-${tab}`}
                    aria-selected={sideTab === tab}
                    aria-controls={`side-panel-${tab}`}
                    onClick={() => setSideTab(tab)}
                    className={cn('h-10 flex-1 border-b-2 text-sm font-medium', sideTab === tab ? 'border-accent text-fg' : 'border-transparent text-fg-2 hover:text-fg')}
                  >
                    {tab === 'signals' ? `${tr('Signals')}${symbolOpenTrades.length ? ` (${symbolOpenTrades.length})` : ''}` : tr('Watchlist')}
                  </button>
                ))}
              </div>
              <div role="tabpanel" id={`side-panel-${sideTab}`} aria-labelledby={`side-tab-${sideTab}`} className="min-h-0 flex-1 lg:overflow-hidden">
                {sideTab === 'signals' ? signals : <div className="h-[420px] bg-surface lg:h-full">{watchlist}</div>}
              </div>
            </>
          )}
        </div>
      </div>

      <SideSheet
        open={askTarget !== null}
        onClose={() => setAskTarget(null)}
        title={ar ? 'المساعد' : tr('Assistant')}
        meta={
          <span className="text-xs text-fg-3">
            {askTarget === 'setup' && focusedSetup
              ? `${focusedSetup.symbol} · ${strategyTitle(focusedSetup.pillar, lang)}`
              : `${instrument.display} · ${ws.timeframe}`}
          </span>
        }
      >
        {askTarget !== null && (
          <AssistantPanel
            context={{ ...EMPTY_CONTEXT, symbol: ws.symbol, timeframe: ws.timeframe }}
            variant="drawer"
            lang={lang}
            timeZone={timeZone}
            {...(askTarget === 'setup' && focusedSetup
              ? {
                  focus: { apexSetupId: focusedSetup.setup_id },
                  suggestions: setupSuggestions,
                  storageKey: `ata.assistant.thread.v1:${focusedSetup.setup_id}`,
                }
              : {})}
          />
        )}
      </SideSheet>
    </div>
  );
}
