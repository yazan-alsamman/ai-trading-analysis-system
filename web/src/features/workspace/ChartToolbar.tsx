import { Layers, Radar, Scaling, SlidersHorizontal, Sparkles, TrendingUp } from 'lucide-react';
import { Popover } from '@/components/ui/Popover';
import { Checkbox } from '@/components/ui/Form';
import { SegmentedControl } from '@/components/ui/SegmentedControl';
import { INDICATORS, type IndicatorId } from '@/domain/indicators';
import { CHART_TYPES, TIMEFRAMES, type ChartType, type Timeframe } from '@/domain/market';
import type { UiLang } from '@/features/apex/apexText';
import { tr, trx } from '@/lib/i18n';
import { cn } from '@/lib/cn';

export interface LiveChartLayers {
  lang: UiLang;
  openCount: number;
  radarCount: number;
  showTrades: boolean;
  showZones: boolean;
  showRadar: boolean;
  fitLevels: boolean;
  onShowTrades: (v: boolean) => void;
  onShowZones: (v: boolean) => void;
  onShowRadar: (v: boolean) => void;
  onFitLevels: (v: boolean) => void;
}

interface Props {
  timeframe: Timeframe;
  chartType: ChartType;
  indicators: IndicatorId[];
  /** The demo model's zones and forecast; left out where there is no such model. */
  aiLayer?: { showOverlay: boolean; showForecast: boolean; onShowOverlay: (v: boolean) => void; onShowForecast: (v: boolean) => void };
  /** Live TRIAD v2 layers: open trades, risk/reward zones, radar levels, and auto-fit scale. */
  liveLayers?: LiveChartLayers;
  onTimeframe: (tf: Timeframe) => void;
  onChartType: (type: ChartType) => void;
  onIndicators: (ids: IndicatorId[]) => void;
}

function Toggle({ pressed, onClick, children, label }: { pressed: boolean; onClick: () => void; children: React.ReactNode; label: string }) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      title={label}
      onClick={onClick}
      className={cn(
        'inline-flex h-8 items-center gap-1.5 rounded-md border px-2.5 text-sm font-medium transition-colors duration-150',
        // Quiet when on: a selected surface + violet icon, not a filled violet button.
        pressed ? 'border-line-strong bg-selected text-fg [&_svg]:text-forecast' : 'border-line text-fg-3 hover:bg-hover hover:text-fg',
      )}
    >
      {children}
    </button>
  );
}

export function ChartToolbar(props: Props) {
  const { timeframe, chartType, indicators, aiLayer, liveLayers } = props;
  const toggleIndicator = (id: IndicatorId, on: boolean) =>
    props.onIndicators(on ? [...indicators, id] : indicators.filter((x) => x !== id));

  return (
    <div className="flex flex-wrap items-center gap-2 border-b border-line bg-surface px-3 py-2">
      <SegmentedControl
        label={tr('Timeframe')}
        value={timeframe}
        onChange={props.onTimeframe}
        options={TIMEFRAMES.map((t) => ({ value: t.id, label: t.label, title: `${t.label} — ${tr(t.description)}` }))}
      />
      <SegmentedControl label={tr('Chart type')} value={chartType} onChange={props.onChartType} options={CHART_TYPES.map((c) => ({ value: c.id, label: c.label }))} />

      <Popover
        label={tr('Indicators')}
        trigger={(t) => (
          <button
            type="button"
            {...t}
            className="inline-flex h-8 items-center gap-1.5 rounded-md border border-line px-2.5 text-sm font-medium text-fg-2 hover:bg-hover hover:text-fg"
          >
            <SlidersHorizontal aria-hidden className="size-4" />
            {trx('Indicators{0}', [indicators.length > 0 && <span className="num rounded-sm bg-selected px-1 text-xs text-fg">{indicators.length}</span>])}
          </button>
        )}
      >
        <fieldset className="flex flex-col gap-2.5 p-2">
          <legend className="mb-1 text-xs font-medium text-fg-3">{tr('Technical indicators')}</legend>
          {INDICATORS.map((ind) => (
            <Checkbox
              key={ind.id}
              label={ind.label}
              description={ind.description}
              checked={indicators.includes(ind.id)}
              onChange={(e) => toggleIndicator(ind.id, e.target.checked)}
            />
          ))}
        </fieldset>
      </Popover>

      {aiLayer && (
        <div className="ms-auto flex items-center gap-2">
          <span className="hidden text-xs text-fg-3 xl:inline">{tr('AI layer')}</span>
          <Toggle pressed={aiLayer.showOverlay} onClick={() => aiLayer.onShowOverlay(!aiLayer.showOverlay)} label={tr('Show AI entry, stop-loss and take-profit zones on the chart')}>
            <Layers aria-hidden className="size-4" />
            {tr('Zones')}
          </Toggle>
          <Toggle pressed={aiLayer.showForecast} onClick={() => aiLayer.onShowForecast(!aiLayer.showForecast)} label={tr('Show the AI forecast path on the chart')}>
            <Sparkles aria-hidden className="size-4" />
            {tr('Forecast')}
          </Toggle>
        </div>
      )}

      {liveLayers && (
        <div className="ms-auto flex flex-wrap items-center gap-1.5">
          <Toggle
            pressed={liveLayers.showTrades}
            onClick={() => liveLayers.onShowTrades(!liveLayers.showTrades)}
            label={liveLayers.lang === 'ar' ? 'إظهار الصفقات المفتوحة على الشارت (T)' : 'Show open trades on chart (T)'}
          >
            <TrendingUp aria-hidden className="size-4" />
            <span>{liveLayers.lang === 'ar' ? 'الصفقات' : 'Trades'}</span>
            {liveLayers.openCount > 0 && <span className="num rounded-sm bg-inset px-1 text-xs text-fg">{liveLayers.openCount}</span>}
          </Toggle>
          {liveLayers.showTrades && liveLayers.openCount > 0 && (
            <Toggle
              pressed={liveLayers.showZones}
              onClick={() => liveLayers.onShowZones(!liveLayers.showZones)}
              label={liveLayers.lang === 'ar' ? 'إظهار مناطق الربح والوقف المظللة (Z)' : 'Show risk/reward shaded zones (Z)'}
            >
              <Layers aria-hidden className="size-4" />
              <span>{liveLayers.lang === 'ar' ? 'المناطق' : 'Zones'}</span>
            </Toggle>
          )}
          <Toggle
            pressed={liveLayers.showRadar}
            onClick={() => liveLayers.onShowRadar(!liveLayers.showRadar)}
            label={liveLayers.lang === 'ar' ? 'إظهار مستويات الرادار القريبة على الشارت (R)' : 'Show nearby radar levels on chart (R)'}
          >
            <Radar aria-hidden className="size-4" />
            <span>{liveLayers.lang === 'ar' ? 'الرادار' : 'Radar'}</span>
            {liveLayers.radarCount > 0 && <span className="num rounded-sm bg-inset px-1 text-xs text-fg">{liveLayers.radarCount}</span>}
          </Toggle>
          {(liveLayers.showTrades && liveLayers.openCount > 0) && (
            <Toggle
              pressed={liveLayers.fitLevels}
              onClick={() => liveLayers.onFitLevels(!liveLayers.fitLevels)}
              label={liveLayers.lang === 'ar' ? 'تضمين الوقف والأهداف ضمن مقياس السعر' : 'Include stop and targets in price scale'}
            >
              <Scaling aria-hidden className="size-4" />
              <span className="hidden xl:inline">{liveLayers.lang === 'ar' ? 'مقياس الأهداف' : 'Fit levels'}</span>
            </Toggle>
          )}
        </div>
      )}
    </div>
  );
}
