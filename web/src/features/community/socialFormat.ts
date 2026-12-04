import type { PostDirection, PostVisibility } from '@/domain/social';
import { canPostToSubscribers } from '@/domain/user';

/* Formatting of server-owned JSON shown generically (e.g. an expert's signal feed). */

/** "snake_case_key" → "Snake case key", for server-owned JSON shown generically. */
export function humanizeKey(key: string): string {
  const text = key.replace(/_/g, ' ').trim();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function displayValue(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—';
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') return String(value);
  return JSON.stringify(value);
}

export const DIRECTION_LABELS: Record<PostDirection, string> = { bullish: 'Bullish', bearish: 'Bearish', neutral: 'Neutral' };

export const VISIBILITY_LABELS: Record<PostVisibility, string> = { public: 'Public', followers: 'Followers only', subscribers: 'Subscribers only' };

/**
 * The visibilities a post by an author of this role may have. Subscribers-only
 * is for experts (the server answers 422 otherwise). `keep` stays listed so an
 * edit never silently changes a value the post already has.
 */
export function visibilityOptions(authorRole: string | null | undefined, keep?: PostVisibility): PostVisibility[] {
  return (Object.keys(VISIBILITY_LABELS) as PostVisibility[]).filter((v) => v !== 'subscribers' || canPostToSubscribers(authorRole) || v === keep);
}
