import {
  CandlestickSeries,
  ColorType,
  createChart,
  createSeriesMarkers,
  LineStyle,
  type IChartApi,
  type IPriceLine,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type SeriesMarker,
  type Time,
  type UTCTimestamp,
} from 'lightweight-charts';
import { useEffect, useRef } from 'react';
import { usePreferences } from '@/app/contexts';
import type { CoachBar, CoachOrder, CoachPosition, CoachTrade } from '@/domain/coach';
import { tr } from '@/lib/i18n';
import { formatDateTime } from '@/lib/format';
import { readChartPalette } from '../chart/chartTheme';

interface Props {
  bars: readonly CoachBar[];
  /** Seconds per chart bar: markers are placed on the bar that holds their time. */
  barSeconds: number;
  positions: readonly CoachPosition[];
  orders: readonly CoachOrder[];
  trades: readonly CoachTrade[];
  /** High-impact events already reached (unix seconds), shown as small squares. */
  eventTimes?: readonly { time: number; title: string }[];
  /** Jump/center chart on a trade timestamp (unix seconds) when clicked from the report. */
  focusTime?: number | null;
  precision: number;
  height?: number;
}

const bucket = (ms: number, seconds: number) => (Math.floor(ms / 1000 / seconds) * seconds) as UTCTimestamp;

/**
 * The replay chart. Unlike SeriesChart it is created once and updated in place, so the
 * user's zoom and scroll survive every revealed bar. Open positions and pending orders are
 * price lines; entries and exits are markers.
 */
export function CoachChart({ bars, barSeconds, positions, orders, trades, eventTimes = [], focusTime = null, precision, height = 460 }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null);
  const markersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const linesRef = useRef<IPriceLine[]>([]);
  const shownRef = useRef<readonly CoachBar[]>([]);
  const { resolvedTheme, timeZone } = usePreferences();

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    const palette = readChartPalette();
    const chart = createChart(el, {
      autoSize: true,
      layout: {
        attributionLogo: true, // Licence requirement (Apache-2.0 NOTICE) — keep enabled.
        background: { type: ColorType.Solid, color: palette.background },
        textColor: palette.text,
        fontFamily: "'Inter Variable', system-ui, sans-serif",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: palette.grid },
        horzLines: { color: palette.grid },
      },
      crosshair: {
        vertLine: {
          color: palette.crosshair,
          labelBackgroundColor: palette.crosshair,
          style: LineStyle.Dashed,
        },
        horzLine: {
          color: palette.crosshair,
          labelBackgroundColor: palette.crosshair,
          style: LineStyle.Dashed,
        },
      },
      rightPriceScale: { borderColor: palette.border },
      timeScale: {
        borderColor: palette.border,
        timeVisible: true,
        secondsVisible: false,
        rightOffset: 8,
      },
      localization: {
        locale: 'en-GB',
        timeFormatter: (time: Time) => formatDateTime((time as number) * 1000, timeZone),
      },
    });
    const series = chart.addSeries(CandlestickSeries, {
      upColor: palette.up,
      downColor: palette.down,
      borderVisible: false,
      wickUpColor: palette.up,
      wickDownColor: palette.down,
      priceFormat: { type: 'price', precision, minMove: 1 / 10 ** precision },
    });
    chartRef.current = chart;
    seriesRef.current = series;
    markersRef.current = createSeriesMarkers(series, []);
    shownRef.current = [];
    return () => {
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
      markersRef.current = null;
      linesRef.current = [];
    };
  }, [resolvedTheme, timeZone, precision]);

  // bars: append the new ones in place (keeps the zoom), or replace all on a timeframe change
  useEffect(() => {
    const series = seriesRef.current;
    if (!series) return;
    const shown = shownRef.current;
    const toPoint = (b: CoachBar) => ({
      time: b.time as UTCTimestamp,
      open: b.open,
      high: b.high,
      low: b.low,
      close: b.close,
    });
    const extends_ = shown.length > 0 && bars.length >= shown.length && bars[shown.length - 1]?.time === shown[shown.length - 1]?.time;
    if (extends_) {
      for (let i = Math.max(0, shown.length - 1); i < bars.length; i++) {
        const b = bars[i];
        if (b) series.update(toPoint(b));
      }
    } else {
      series.setData(bars.map(toPoint));
      if (bars.length > 0) {
        const last = bars.length - 1;
        chartRef.current?.timeScale().setVisibleLogicalRange({
          from: Math.max(0, last - 150),
          to: last + 8,
        });
      }
    }
    shownRef.current = bars;
  }, [bars, resolvedTheme, timeZone, precision]);

  // Center chart on a chosen trade candle when clicked in the post-session report.
  useEffect(() => {
    if (focusTime == null || bars.length === 0 || !chartRef.current) return;
    const targetSec = Math.floor(focusTime / barSeconds) * barSeconds;
    let idx = bars.findIndex((b) => b.time >= targetSec);
    if (idx === -1) idx = bars.length - 1;
    const from = Math.max(0, idx - 40);
    const to = Math.min(bars.length + 6, idx + 40);
    chartRef.current.timeScale().setVisibleLogicalRange({ from, to });
  }, [focusTime, bars, barSeconds]);

  // levels and markers
  useEffect(() => {
    const series = seriesRef.current;
    if (!series) return;
    const palette = readChartPalette();
    for (const line of linesRef.current) series.removePriceLine(line);
    linesRef.current = [];
    const add = (price: number | null, color: string, title: string, style: LineStyle) => {
      if (price === null) return;
      linesRef.current.push(
        series.createPriceLine({
          price,
          color,
          title,
          lineWidth: 1,
          lineStyle: style,
          axisLabelVisible: true,
        }),
      );
    };
    for (const p of positions) {
      add(p.entryPrice, palette.accent, `#${p.id} ${p.side} ${p.lots}`, LineStyle.Solid);
      add(p.stopLoss, palette.down, `SL #${p.id}`, LineStyle.Dashed);
      add(p.takeProfit, palette.up, `TP #${p.id}`, LineStyle.Dashed);
    }
    for (const o of orders) add(o.price, palette.muted, `${o.type} ${o.side} #${o.id}`, LineStyle.Dotted);

    const last = bars[bars.length - 1]?.time ?? 0;
    const markers: SeriesMarker<Time>[] = [];
    const entry = (id: number, side: string, ms: number) =>
      markers.push({
        time: bucket(ms, barSeconds),
        position: side === 'buy' ? 'belowBar' : 'aboveBar',
        shape: side === 'buy' ? 'arrowUp' : 'arrowDown',
        color: side === 'buy' ? palette.up : palette.down,
        text: `#${id}`,
      });
    for (const t of trades) {
      entry(t.id, t.side, t.entryTime);
      markers.push({
        time: bucket(t.exitTime, barSeconds),
        position: 'inBar',
        shape: 'circle',
        color: t.pnl >= 0 ? palette.up : palette.down,
        text: `${t.pnl >= 0 ? '+' : ''}${Math.round(t.pnl)}`,
      });
    }
    for (const p of positions) entry(p.id, p.side, p.entryTime);
    for (const e of eventTimes)
      markers.push({
        time: bucket(e.time * 1000, barSeconds),
        position: 'aboveBar',
        shape: 'square',
        color: palette.forecast,
        text: e.title.slice(0, 14),
      });
    markersRef.current?.setMarkers(markers.filter((m) => (m.time as number) <= last).sort((a, b) => (a.time as number) - (b.time as number)));
  }, [bars, barSeconds, positions, orders, trades, eventTimes, resolvedTheme, timeZone, precision]);

  return (
    <figure dir="ltr" className="m-0">
      <div ref={host} role="img" aria-label={tr('Replay chart: bars revealed so far, your entries, exits, stops and targets')} style={{ height }} className="w-full" />
    </figure>
  );
}
