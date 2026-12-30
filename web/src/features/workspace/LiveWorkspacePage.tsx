import { Bot } from 'lucide-react';
import { useMemo, useState } from 'react';
import { usePreferences, useServices } from '@/app/contexts';
import { Button } from '@/components/ui/Button';
import { SideSheet } from '@/components/ui/SideSheet';
import { EMPTY_CONTEXT } from '@/domain/assistant';
import { getInstrument, INSTRUMENT_SYMBOLS, type InstrumentSymbol } from '@/domain/instruments';
import type { Timeframe } from '@/domain/market';
import { OpenSignalsList } from '@/features/apex/OpenSignalsList';
import { signalLevels } from '@/features/apex/signalLevels';
import { useOpenSignals } from '@/features/apex/useOpenSignals';
import { useUiLang } from '@/features/apex/useUiLang';
import { AssistantPanel } from '@/features/assistant/AssistantPanel';
import { TypicalRange } from '@/features/today/TypicalRange';
import { useTypicalRange } from '@/features/today/useTypicalRange';
import { tr } from '@/lib/i18n';
import { useMediaQuery, useNow } from '@/hooks/useEnvironment';
import { useHotkeys } from '@/hooks/useHotkeys';
import { useLiveCandles, useLiveQuotes } from '@/hooks/useMarketData';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useResource } from '@/hooks/useResource';
import { cn } from '@/lib/cn';
import { ChartArea } from './ChartArea';
import { ChartToolbar } from './ChartToolbar';
import { InstrumentHeader } from './InstrumentHeader';
import { Watchlist } from './Watchlist';

type SideTab = 'signals' | 'watchlist';

/** Chart, watchlist and what the engine has open on the instrument, with the assistant one click away. */
export function LiveWorkspacePage() {
  const services = useServices();
  const { activeWorkspace: ws, updateWorkspace, timeZone } = usePreferences();
  const instrument = getInstrument(ws.symbol);
  usePageTitle(tr('{0} {1} · Chart', [instrument.display, ws.timeframe]));
  const live = useLiveCandles(ws.symbol, ws.timeframe);
  const quotes = useLiveQuotes();
  const now = useNow(1000);
  const wide = useMediaQuery('(min-width: 90rem)');
  const [lang] = useUiLang();
  const ar = lang === 'ar';
  const { open, overview } = useOpenSignals();
  const levels = useMemo(() => signalLevels(open.data?.items ?? [], ws.symbol, lang), [open.data, ws.symbol, lang]);
  const range = useTypicalRange(ws.symbol);
  const [sideTab, setSideTab] = useState<SideTab>('signals');
  const [askOpen, setAskOpen] = useState(false);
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
  });

  const watchlist = (
    <Watchlist quotes={quotes} active={ws.symbol} onSelect={(symbol) => updateWorkspace({ symbol })} sparks={sparkRes.data ?? new Map<InstrumentSymbol, number[]>()} />
  );
  const signals = (
    <section aria-label={ar ? 'إشارات هذه الأداة' : tr('Signals on this instrument')} dir={ar ? 'rtl' : 'ltr'} className="flex h-full flex-col bg-surface">
      {wide && <h2 className="flex h-11 shrink-0 items-center border-b border-line px-4 text-sm font-semibold text-fg">{ar ? 'الإشارات المفتوحة' : tr('Open signals')}</h2>}
      <div className="min-h-0 flex-1 overflow-y-auto">
        <OpenSignalsList open={open} overview={overview} lang={lang} symbol={ws.symbol} limit={10} />
        <dl className="border-t border-line px-4 py-3 empty:hidden">
          <TypicalRange range={range} lang={lang} />
        </dl>
      </div>
      <div className="shrink-0 border-t border-line p-3">
        <Button icon={Bot} variant="primary" className="w-full" onClick={() => setAskOpen(true)}>
          {ar ? 'اسأل المساعد' : tr('Ask the assistant')}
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
      />

      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        {wide && (
          <aside aria-label={tr('Watchlist')} className="w-[272px] shrink-0 border-e border-line bg-surface">
            <h2 className="flex h-11 items-center border-b border-line px-4 text-sm font-semibold text-fg">{tr('Watchlist')}</h2>
            <div className="h-[calc(100%-2.75rem)]">{watchlist}</div>
          </aside>
        )}
        <section aria-label={tr('Price chart')} className="relative h-[420px] min-w-0 bg-surface sm:h-[480px] lg:h-auto lg:flex-1">
          <ChartArea instrument={instrument} live={live} levels={levels} />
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
                    {tab === 'signals' ? tr('Signals') : tr('Watchlist')}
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
        open={askOpen}
        onClose={() => setAskOpen(false)}
        title={ar ? 'المساعد' : tr('Assistant')}
        meta={
          <span className="text-xs text-fg-3">
            {instrument.display} · {ws.timeframe}
          </span>
        }
      >
        <AssistantPanel context={{ ...EMPTY_CONTEXT, symbol: ws.symbol, timeframe: ws.timeframe }} variant="drawer" lang={lang} timeZone={timeZone} />
      </SideSheet>
    </div>
  );
}
