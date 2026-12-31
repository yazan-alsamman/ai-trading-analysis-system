import type { ApexRadar, ApexSetup } from '@/domain/apex';
import type { ChartLevel, TradeEntryMarker, TradeZoneOverlay } from '@/features/chart/PriceChart';
import { formatNumber, formatR } from '@/lib/format';
import { strategyTitle, type UiLang } from './apexText';
import { nearMissPrice } from './radarUtils';
import { computeLiveTradeMetrics } from './tradeMetrics';

/** More signals than this would bury the candles under lines; the list beside the chart has them all. */
const MAX_ON_CHART = 2;
const MAX_EXTRA_ENTRIES = 3;

/** The first target of the plan that fits this trader. */
export function firstTarget(setup: ApexSetup): number | null {
  const plan = setup.multi_tp?.options?.[setup.personal_plan?.recommended_tp_choice ?? setup.multi_tp.official_choice];
  return plan?.tp1_price ?? setup.partial_tp1_price ?? setup.tp_price;
}

/** Entry, current stop and first target of the open signals on one instrument. Locked signals have no prices to draw. */
export function signalLevels(setups: readonly ApexSetup[], symbol: string, lang: UiLang): ChartLevel[] {
  const ar = lang === 'ar';
  const shown = setups.filter((s) => s.symbol === symbol && !s.locked).slice(0, MAX_ON_CHART);
  return shown.flatMap((s, i) => {
    const n = shown.length > 1 ? ` ${i + 1}` : '';
    const all: { price: number | null; kind: ChartLevel['kind']; title: string }[] = [
      { price: s.entry_price, kind: 'entry', title: (ar ? 'الدخول' : 'Entry') + n },
      { price: s.current_sl, kind: 'stop', title: (ar ? 'الوقف' : 'Stop') + n },
      { price: firstTarget(s), kind: 'target', title: (ar ? 'الهدف' : 'Target') + n },
    ];
    return all.filter((l): l is ChartLevel => l.price !== null);
  });
}

export interface TradeChartOverlay {
  focusedSetup: ApexSetup | null;
  levels: ChartLevel[];
  tradeZones: TradeZoneOverlay | null;
  markers: TradeEntryMarker[];
}

export interface TradeOverlayOptions {
  focusedId?: string | null;
  hiddenIds?: ReadonlySet<string>;
  showTrades?: boolean;
  showZones?: boolean;
  livePrice?: number | null;
}

/**
 * Rich, clutter-controlled overlay for live open trades on the workspace chart:
 * - Focused trade gets full solid Entry, Current SL (green if BE-protected), Initial SL (when moved),
 *   TP1, TP2, optional risk/reward shaded zones starting at its entry candle, and an entry arrow marker.
 * - Additional visible trades get a clean dashed Entry line and entry marker so lines never bury the candles.
 */
export function buildTradeChartOverlay(
  setups: readonly ApexSetup[],
  symbol: string,
  lang: UiLang,
  opts: TradeOverlayOptions = {},
): TradeChartOverlay {
  const ar = lang === 'ar';
  const { focusedId = null, hiddenIds, showTrades = true, showZones = true, livePrice = null } = opts;

  const eligible = setups.filter((s) => s.symbol === symbol && !s.locked && !hiddenIds?.has(s.setup_id));
  if (!showTrades || eligible.length === 0) {
    return { focusedSetup: null, levels: [], tradeZones: null, markers: [] };
  }

  const focused = (focusedId ? eligible.find((s) => s.setup_id === focusedId) : null) ?? eligible[0];
  if (!focused) {
    return { focusedSetup: null, levels: [], tradeZones: null, markers: [] };
  }
  const others = eligible.filter((s) => s.setup_id !== focused.setup_id).slice(0, MAX_EXTRA_ENTRIES);
  const levels: ChartLevel[] = [];
  const markers: TradeEntryMarker[] = [];

  const m = computeLiveTradeMetrics(focused, livePrice);
  const sideLabel = focused.direction === 'sell' ? (ar ? 'بيع' : 'Sell') : ar ? 'شراء' : 'Buy';

  if (focused.entry_price != null) {
    const floatTag = m.floatingR != null ? ` (${formatR(m.floatingR)})` : '';
    const lotTag = focused.personal_plan ? ` · ${formatNumber(focused.personal_plan.recommended_lots, 2)}L` : '';
    levels.push({
      price: focused.entry_price,
      kind: 'entry',
      title: `${sideLabel} · ${ar ? 'الدخول' : 'Entry'}${lotTag}${floatTag}`,
      lineStyle: 'solid',
      lineWidth: 2,
    });
  }

  if (focused.current_sl != null) {
    levels.push({
      price: focused.current_sl,
      kind: m.isRiskFree ? 'stopSafe' : 'stop',
      title: m.isRiskFree
        ? m.lockedR != null && m.lockedR > 0.05
          ? `${ar ? 'الوقف' : 'SL'} (${formatR(m.lockedR)})`
          : ar
            ? 'الوقف (تعادل)'
            : 'SL (BE)'
        : ar
          ? 'الوقف'
          : 'SL',
      lineStyle: 'dashed',
      lineWidth: 1,
    });
  }

  if (m.slMoved && focused.initial_sl != null) {
    levels.push({
      price: focused.initial_sl,
      kind: 'initialStop',
      title: ar ? 'الوقف الأصلي' : 'Initial SL',
      lineStyle: 'dotted',
      lineWidth: 1,
    });
  }

  if (m.tp1Price != null) {
    const rTag = m.tp1R != null ? ` (${formatR(m.tp1R)})` : '';
    levels.push({
      price: m.tp1Price,
      kind: 'target',
      title: `${ar ? 'الهدف 1' : 'TP1'}${rTag}`,
      lineStyle: 'dashed',
      lineWidth: 1,
    });
  }

  if (m.tp2Price != null) {
    const rTag = m.tp2R != null ? ` (${formatR(m.tp2R)})` : '';
    levels.push({
      price: m.tp2Price,
      kind: 'target2',
      title: `${ar ? 'الهدف 2' : 'TP2'}${rTag}`,
      lineStyle: 'dotted',
      lineWidth: 1,
    });
  }

  const openedMs = Date.parse(focused.opened_at ?? focused.created_at);
  const fromSec = Number.isFinite(openedMs) ? Math.floor(openedMs / 1000) : null;
  if (fromSec !== null) {
    markers.push({
      time: fromSec,
      direction: focused.direction === 'sell' ? 'sell' : 'buy',
      text: sideLabel,
    });
  }

  let tradeZones: TradeZoneOverlay | null = null;
  if (showZones && focused.entry_price != null) {
    const zones: { low: number; high: number; kind: 'tp' | 'sl' | 'entry' }[] = [];
    const targetTop = m.tp2Price ?? m.tp1Price;
    if (targetTop != null && targetTop !== focused.entry_price) {
      zones.push({
        low: Math.min(focused.entry_price, targetTop),
        high: Math.max(focused.entry_price, targetTop),
        kind: 'tp',
      });
    }
    if (!m.isRiskFree && focused.current_sl != null && focused.current_sl !== focused.entry_price) {
      zones.push({
        low: Math.min(focused.entry_price, focused.current_sl),
        high: Math.max(focused.entry_price, focused.current_sl),
        kind: 'sl',
      });
    }
    if (zones.length > 0) {
      tradeZones = { fromTime: fromSec, zones };
    }
  }

  // Secondary visible trades: compact dashed entry line + marker to avoid clutter.
  for (const other of others) {
    const oSide = other.direction === 'sell' ? (ar ? 'بيع' : 'Sell') : ar ? 'شراء' : 'Buy';
    if (other.entry_price != null) {
      levels.push({
        price: other.entry_price,
        kind: 'entry',
        title: `${oSide} · ${strategyTitle(other.pillar, lang)}`,
        lineStyle: 'dotted',
        lineWidth: 1,
      });
    }
    const ms = Date.parse(other.opened_at ?? other.created_at);
    if (Number.isFinite(ms)) {
      markers.push({
        time: Math.floor(ms / 1000),
        direction: other.direction === 'sell' ? 'sell' : 'buy',
        text: oSide,
      });
    }
  }

  return { focusedSetup: focused, levels, tradeZones, markers };
}

/** Convert nearest Radar trigger levels into clean dotted reference lines on the live chart. */
export function buildRadarLevels(
  radar: ApexRadar | null | undefined,
  symbol: string,
  lang: UiLang,
  limit = 4,
): ChartLevel[] {
  if (!radar || radar.symbol !== symbol) return [];
  const ar = lang === 'ar';
  const near = radar.data?.near_misses ?? [];
  const seen = new Set<string>();
  const out: ChartLevel[] = [];

  for (const n of near) {
    if (out.length >= limit) break;
    const trig = nearMissPrice(n);
    if (trig == null) continue;
    const key = trig.toFixed(2);
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({
      price: trig,
      kind: 'radar',
      title: `${ar ? 'رادار' : 'Radar'} · ${strategyTitle(n.pillar, lang)}`,
      lineStyle: 'dotted',
      lineWidth: 1,
    });
  }
  return out;
}
