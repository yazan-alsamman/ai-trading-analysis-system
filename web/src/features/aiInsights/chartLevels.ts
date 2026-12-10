import type { AxisTick, ChartAnalysisResult } from '@/domain/aiInsights';

/** What the chart-image model read, as lines and bands to draw (ChartAnnotations). */

/** triad: one of TRIAD's own levels; trigger: TRIAD's trigger level, only with a SIGNAL. */
export type LevelKind = 'support' | 'resistance' | 'entry' | 'stop' | 'target' | 'triad' | 'trigger';

export interface Level {
  kind: LevelKind;
  price: number;
  label: string;
}

export interface Band {
  kind: 'entry' | 'risk' | 'reward';
  low: number;
  high: number;
}

/** y = a + b·price through the ticks (least squares); null unless higher prices sit higher. */
export function fitAxis(ticks: AxisTick[]): ((price: number) => number) | null {
  if (ticks.length < 2) return null;
  const n = ticks.length;
  const mx = ticks.reduce((s, t) => s + t.price, 0) / n;
  const my = ticks.reduce((s, t) => s + t.y, 0) / n;
  const sxx = ticks.reduce((s, t) => s + (t.price - mx) ** 2, 0);
  if (sxx === 0) return null;
  const b = ticks.reduce((s, t) => s + (t.price - mx) * (t.y - my), 0) / sxx;
  if (!(b < 0)) return null;
  return (price) => my + b * (price - mx);
}

export function levelsOf(r: ChartAnalysisResult): {
  levels: Level[];
  bands: Band[];
} {
  const levels: Level[] = [
    ...r.supportLevels.map((price, i) => ({
      kind: 'support' as const,
      price,
      label: `S${r.supportLevels.length > 1 ? i + 1 : ''}`,
    })),
    ...r.resistanceLevels.map((price, i) => ({
      kind: 'resistance' as const,
      price,
      label: `R${r.resistanceLevels.length > 1 ? i + 1 : ''}`,
    })),
  ];
  const bands: Band[] = [];
  const idea = r.idea;
  // wait: only the zone to watch, no entry, stop or target
  if (idea && idea.action === 'wait' && idea.entryLow !== null && idea.entryHigh !== null)
    bands.push({ kind: 'entry', low: idea.entryLow, high: idea.entryHigh });
  if (idea && idea.action !== 'wait') {
    const { entry, entryLow, entryHigh, stopLoss, takeProfit } = idea;
    if (entryLow !== null && entryHigh !== null) bands.push({ kind: 'entry', low: entryLow, high: entryHigh });
    if (entry !== null && stopLoss !== null)
      bands.push({
        kind: 'risk',
        low: Math.min(entry, stopLoss),
        high: Math.max(entry, stopLoss),
      });
    if (entry !== null && takeProfit !== null)
      bands.push({
        kind: 'reward',
        low: Math.min(entry, takeProfit),
        high: Math.max(entry, takeProfit),
      });
    if (entry !== null) levels.push({ kind: 'entry', price: entry, label: 'Entry' });
    if (stopLoss !== null) levels.push({ kind: 'stop', price: stopLoss, label: 'Stop' });
    if (takeProfit !== null) levels.push({ kind: 'target', price: takeProfit, label: 'Target' });
  }
  return { levels: [...levels, ...triadLevelsOf(r)], bands };
}

/** TRIAD's levels drawn with ours: the nearest few to its price, so the scale stays readable. */
export const TRIAD_LEVELS_DRAWN = 6;

/**
 * TRIAD's reading as lines: its nearest levels, and with a SIGNAL the level whose close-through
 * triggers it. On NO_TRADE no trigger (or entry) is drawn (Yazan): the backend sends no
 * conditions then, and they are ignored here too.
 */
export function triadLevelsOf(r: ChartAnalysisResult): Level[] {
  const t = r.triad;
  if (!t) return [];
  const near = [...t.levels]
    .sort((a, b) => Math.abs(a.distanceUsd ?? a.price - (t.price ?? a.price)) - Math.abs(b.distanceUsd ?? b.price - (t.price ?? b.price)))
    .slice(0, TRIAD_LEVELS_DRAWN);
  const out: Level[] = near.map((l) => ({ kind: 'triad', price: l.price, label: `TRIAD ${(l.code ?? l.name).toUpperCase()}` }));
  if (t.verdict === 'SIGNAL') {
    for (const c of t.conditions) {
      if (c.price === null) continue;
      const side = c.side === 'buy' ? ' buy' : c.side === 'sell' ? ' sell' : '';
      out.push({ kind: 'trigger', price: c.price, label: `TRIAD${side} trigger` });
    }
  }
  // one line per price: a trigger replaces the plain level it sits on
  const triggers = new Set(out.filter((l) => l.kind === 'trigger').map((l) => l.price));
  const seen = new Set<string>();
  return out.filter((l) => {
    if (l.kind === 'triad' && triggers.has(l.price)) return false;
    const key = `${l.kind}-${l.price}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

/**
 * Label heights (0..1) moved apart so no two are closer than `gap`, keeping their order and
 * staying inside [margin, 1 - margin]. Labels for levels that sit close together would overlap.
 */
export function spreadLabels(ys: number[], gap: number, margin = 0.02): number[] {
  const order = ys.map((y, i) => ({ y: Math.max(margin, Math.min(1 - margin, y)), i })).sort((a, b) => a.y - b.y);
  let prev = -Infinity;
  for (const o of order) {
    o.y = Math.max(o.y, prev + gap);
    prev = o.y;
  }
  let next = Infinity;
  for (const o of [...order].reverse()) {
    o.y = Math.min(o.y, 1 - margin, next - gap);
    next = o.y;
  }
  const result = ys.slice();
  for (const o of order) result[o.i] = o.y;
  return result;
}
