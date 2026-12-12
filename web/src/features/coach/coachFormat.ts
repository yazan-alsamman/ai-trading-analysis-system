import type { CoachBar } from '@/domain/coach';

export const STATUS_TONE = { active: 'accent', finished: 'up', abandoned: 'neutral' } as const;

/** Merge newly revealed bars (same timeframe) into the shown ones. */
export function mergeBars(shown: readonly CoachBar[], fresh: readonly CoachBar[]): CoachBar[] {
  if (fresh.length === 0) return [...shown];
  const first = fresh[0]?.time ?? 0;
  return [...shown.filter((b) => b.time < first), ...fresh];
}
