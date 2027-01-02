import type { ApexNearMiss } from '@/domain/apex';
import { formatNumber } from '@/lib/format';
import type { UiLang } from './apexText';

const LEAK_RE =
  /(?:درجة ذكاء|ذكاء\s*\d+|ميزة|إجماع|نماذج|بوابة\s*VG|VG28|CHOP|iScore|AI\s*>=|consensus\s*>=|\d+-feat|P\d{2}_[A-Za-z0-9_]+)/i;

/** Resolve the trigger price regardless of whether the VPS snapshot sent `trigger_level` or `trigger_price`. */
export function nearMissPrice(n: Pick<ApexNearMiss, 'trigger_price' | 'trigger_level'>): number | null {
  const v = n.trigger_price ?? n.trigger_level ?? null;
  return typeof v === 'number' && Number.isFinite(v) ? v : null;
}

/**
 * Signed distance from reference price to trigger level:
 *   > 0 => trigger sits ABOVE current price
 *   < 0 => trigger sits BELOW current price
 * Never treats unsigned `distance_usd` as always-above.
 */
export function nearMissSignedDistance(n: ApexNearMiss, refPrice: number | null): number | null {
  const trig = nearMissPrice(n);
  if (trig !== null && refPrice !== null && Number.isFinite(refPrice)) {
    return trig - refPrice;
  }
  if (typeof n.distance_usd === 'number' && Number.isFinite(n.distance_usd)) {
    const abs = Math.abs(n.distance_usd);
    return n.direction === 'sell' ? -abs : abs;
  }
  return null;
}

/** Clean objective market description if a legacy VPS snapshot still carries internal AI/gate phrasing. */
export function cleanRadarCondition(
  raw: string | null | undefined,
  lang: UiLang,
  pillar: string,
  direction: string,
  trig: number | null,
): string {
  const text = raw?.trim() ?? '';
  if (text && !LEAK_RE.test(text)) return text;

  const ar = lang === 'ar';
  const lvl = trig !== null ? `$${formatNumber(trig, 2)}` : '';
  const up = direction !== 'sell';

  if (pillar.includes('Round100')) {
    return ar
      ? `مستوى نفسي رئيسي (مضاعفات 100$)${lvl ? ` عند ${lvl}` : ''}؛ منطقة تمركز سيولة وأوامر كبرى.`
      : `Major psychological $100 level${lvl ? ` at ${lvl}` : ''}; key institutional liquidity zone.`;
  }
  if (pillar.includes('Round50')) {
    return ar
      ? `اقتراب من المستوى النفسي الدائري${lvl ? ` (${lvl})` : ''}؛ ${up ? 'تجاوزه بثبات يعكس زخماً صاعداً وسيولة شرائية.' : 'كسره بثبات يعكس ضغطاً بيعياً وزخماً هابطاً.'}`
      : `Approaching psychological $50 level${lvl ? ` (${lvl})` : ''}; ${up ? 'sustained move above reflects bullish momentum.' : 'sustained break below reflects selling pressure.'}`;
  }
  if (pillar.includes('VWAP')) {
    return ar
      ? `تفاعل السعر مع متوسط السعر المرجّح بالحجم VWAP${lvl ? ` (${lvl})` : ''}؛ مرجع يومي لتوازن السيولة.`
      : `Price interacting with intraday VWAP${lvl ? ` (${lvl})` : ''}; key session liquidity balance level.`;
  }
  if (pillar.includes('NarrowAsia') || pillar.includes('Asia')) {
    return ar
      ? `${up ? 'قمة' : 'قاع'} نطاق الجلسة الآسيوية${lvl ? ` (${lvl})` : ''}؛ تجاوزه خلال سيولة لندن أو نيويورك يعكس توسّعاً سعرياً.`
      : `${up ? 'Upper' : 'Lower'} boundary of the Asian session range${lvl ? ` (${lvl})` : ''}; breakout during active sessions signals range expansion.`;
  }
  if (pillar.includes('StructLvl')) {
    return ar
      ? `${up ? 'قمة' : 'قاع'} اليوم السابق${lvl ? ` (${lvl})` : ''}؛ مستوى هيكلي يومي مهم لاختبار السيولة.`
      : `Previous day’s ${up ? 'high' : 'low'}${lvl ? ` (${lvl})` : ''}; key daily structural liquidity reference.`;
  }
  if (pillar.includes('Turtle') || pillar.includes('Ext10d')) {
    return ar
      ? `مستوى اختراق هيكلي ممتد${lvl ? ` عند ${lvl}` : ''}؛ يعكس اختبار امتداد الاتجاه.`
      : `Multi-day structural breakout zone${lvl ? ` at ${lvl}` : ''}; tests trend continuation.`;
  }

  return ar
    ? `منطقة سعرية محورية${lvl ? ` عند ${lvl}` : ''} يراقبها السوق حالياً.`
    : `Key technical price zone${lvl ? ` at ${lvl}` : ''} currently monitored by the market.`;
}
