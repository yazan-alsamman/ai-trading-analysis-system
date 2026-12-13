import type { CoachBar } from '@/domain/coach';

export const STATUS_TONE = { active: 'accent', finished: 'up', abandoned: 'neutral' } as const;

/** Merge newly revealed bars (same timeframe) into the shown ones. */
export function mergeBars(shown: readonly CoachBar[], fresh: readonly CoachBar[]): CoachBar[] {
  if (fresh.length === 0) return [...shown];
  const first = fresh[0]?.time ?? 0;
  return [...shown.filter((b) => b.time < first), ...fresh];
}

/** Half the position, on the lot step, and never less than the minimum on either side. */
export function halfLots(lots: number, step: number, min: number): number | null {
  const half = Math.round(lots / 2 / step) * step;
  if (half < min - 1e-9 || lots - half < min - 1e-9) return null;
  return Number(half.toFixed(8));
}
