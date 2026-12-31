import type { ApexRadar, ApexSetup } from '@/domain/apex';
import type { ExtractedSignal } from '@/domain/signalDetector';
import { strategyTitle, type UiLang } from '@/features/apex/apexText';
import { formatNumber } from '@/lib/format';

export type CrossCheckStatus = 'aligned' | 'conflicting' | 'mixed' | 'radar_near' | 'neutral';

export interface EngineCrossCheck {
  status: CrossCheckStatus;
  titleAr: string;
  titleEn: string;
  detailAr: string;
  detailEn: string;
}

function isGoldSymbol(sym: string | null): boolean {
  if (!sym) return true;
  const norm = sym.toUpperCase().replace(/[^A-Z]/g, '');
  return norm === 'XAUUSD' || norm === 'GOLD' || norm === 'XAU';
}

/**
 * Compare an externally pasted signal against TRIAD v2's currently open positions and nearby Radar levels.
 * Keeps explanations objective and never exposes raw internal strategy codes.
 */
export function crossCheckSignalWithEngine(
  extraction: ExtractedSignal,
  entryRef: number | null,
  openSetups: readonly ApexSetup[],
  radar: ApexRadar | null,
  lang: UiLang,
): EngineCrossCheck | null {
  if (!isGoldSymbol(extraction.symbol)) return null;
  if (extraction.direction !== 'BUY' && extraction.direction !== 'SELL') return null;

  const side = extraction.direction === 'BUY' ? 'buy' : 'sell';
  const goldOpen = openSetups.filter((s) => s.symbol === 'XAUUSD');

  if (goldOpen.length > 0) {
    const same = goldOpen.filter((s) => s.direction === side);
    const opp = goldOpen.filter((s) => s.direction !== side);

    if (same.length > 0 && opp.length === 0) {
      return {
        status: 'aligned',
        titleAr: 'متوافقة مع اتجاه محرك المنصة الحالي',
        titleEn: 'Aligned with TRIAD v2 open direction',
        detailAr: `لدى المحرك حالياً ${same.length} صفقة مفتوحة بنفس الاتجاه (${side === 'buy' ? 'شراء' : 'بيع'}) على الذهب.`,
        detailEn: `The engine currently holds ${same.length} open ${side} position(s) on gold in the same direction.`,
      };
    }

    if (opp.length > 0 && same.length === 0) {
      return {
        status: 'conflicting',
        titleAr: 'تعاكس اتجاه محرك المنصة الحالي',
        titleEn: 'Conflicts with TRIAD v2 open direction',
        detailAr: `انتبه: المحرك فاتح حالياً ${opp.length} صفقة بالاتجاه المعاكس (${side === 'buy' ? 'بيع' : 'شراء'}) على الذهب.`,
        detailEn: `Caution: the engine currently holds ${opp.length} open trade(s) in the opposite direction on gold.`,
      };
    }

    return {
      status: 'mixed',
      titleAr: 'صفقات المحرك الحالية موزّعة بالاتجاهين',
      titleEn: 'Engine currently holds both sides',
      detailAr: `المحرك يحتفظ حالياً بـ ${same.length} صفقة بنفس الاتجاه و${opp.length} بالاتجاه المعاكس.`,
      detailEn: `The engine currently holds ${same.length} trade(s) in the same direction and ${opp.length} opposite.`,
    };
  }

  // No open trades right now: check whether entry sits near an active Radar level.
  const near = radar?.data?.near_misses ?? [];
  if (entryRef != null && near.length > 0) {
    const closeMatch = near
      .filter((n) => n.trigger_price != null && Math.abs(n.trigger_price - entryRef) <= 12)
      .sort((a, b) => Math.abs((a.trigger_price ?? 0) - entryRef) - Math.abs((b.trigger_price ?? 0) - entryRef))[0];

    if (closeMatch && closeMatch.trigger_price != null) {
      const sameDir = closeMatch.direction === side;
      const lvl = formatNumber(closeMatch.trigger_price, 2);
      const label = strategyTitle(closeMatch.pillar, lang);
      return {
        status: sameDir ? 'radar_near' : 'conflicting',
        titleAr: sameDir ? 'قريبة من مستوى مراقبة فعّال على الرادار' : 'قريبة من مستوى رادار بالاتجاه المعاكس',
        titleEn: sameDir ? 'Near an active Radar level in the same direction' : 'Near an opposing Radar level',
        detailAr: `سعر الدخول قريب من مستوى (${label}) عند ${lvl} على رادار الذهب.`,
        detailEn: `Entry sits close to the Radar level (${label}) at ${lvl} on gold.`,
      };
    }
  }

  return {
    status: 'neutral',
    titleAr: 'لا توجد صفقات مفتوحة للمحرك حالياً للمقارنة',
    titleEn: 'No open TRIAD v2 trade right now',
    detailAr: 'المحرك في وضع المراقبة حالياً ولا توجد صفقة مفتوحة على الذهب — راجع تبويب الرادار لأقرب المستويات.',
    detailEn: 'The engine is currently monitoring with no open gold trade — check the Radar tab for upcoming levels.',
  };
}
