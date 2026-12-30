import { tr } from '@/lib/i18n';
import type { PlanPerks } from '@/domain/social';

/** "19.00 USD / month" — the server's decimal string, never re-rounded. */
export const priceText = (price: string, currency: string, interval: string) => `${price} ${currency} / ${tr(interval)}`;

export function perksText(perks: PlanPerks): string {
  const list = [perks.premiumPosts && tr('premium posts'), perks.chat && tr('chat'), perks.signalsFeed && tr('signal feed')].filter(Boolean);
  return list.length ? list.join(', ') : tr('no extra perks');
}
