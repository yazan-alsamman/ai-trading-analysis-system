/** Plain-language names for the codes the engine sends. A code must never reach the trader's screen. */
export type { UiLang } from '@/lib/i18n';
import type { UiLang } from '@/lib/i18n';
type Pair = readonly [en: string, ar: string];

const pick = (p: Pair, lang: UiLang) => (lang === 'ar' ? p[1] : p[0]);

/** "tp2_partial_closed" → "Tp2 partial closed": readable even for a code this build does not know. */
function humanize(code: string): string {
  const s = code.replace(/_/g, ' ').trim();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/** Same titles as the backend's PILLAR_META; the radar and the what-if answer send only the code. */
const STRATEGIES: Record<string, Pair> = {
  P01_GlobalMacro: ['Global macro breakout', 'اختراق الماكرو العالمي'],
  P02_InstBO_L: ['Institutional breakout', 'اختراق مؤسسي صاعد'],
  P03_Round50_AI: ['Round $50 level', 'اختراق مستوى 50$'],
  P04_MACD_MetaAI: ['MACD momentum', 'زخم MACD'],
  P05_StructLvl: ['Previous day high/low breakout', 'اختراق قمة/قاع اليوم السابق'],
  P06_Ext10d_Trail: ['10-day extreme', 'كسر قمة/قاع 10 أيام'],
  P07_AsiaSGE_AI: ['Asia / Shanghai gold session', 'جلسة آسيا وشنغهاي'],
  P08_DipH4_AI: ['4-hour trend pullback', 'ارتداد مع اتجاه 4 ساعات'],
  P09_Swarm_AI: ['Short-term market structure', 'البنية الدقيقة للسوق'],
  P10_Round100_AI: ['Round $100 level', 'المستوى النفسي 100$'],
  P11_NarrowAsia_AI: ['Narrow Asia range breakout', 'اختراق نطاق آسيا الضيق'],
  P12_VolSpike_AI: ['Volume spike', 'اندفاع حجم التداول'],
  P14_H1Keltner_AI: ['1-hour Keltner channel', 'اختراق قناة كيلتنر (ساعة)'],
  P15_VWAPRec_AI: ['VWAP reclaim', 'استعادة متوسط VWAP'],
  P16_Turtle5d_AI: ['5-day breakout', 'اختراق 5 أيام'],
  P17_Turtle20d: ['20-day trend', 'اتجاه 20 يوم'],
  P19_H1Squeeze: ['1-hour volatility squeeze', 'انفجار ضغط التقلب (ساعة)'],
  USDJPY_NarrowAsia: ['USD/JPY narrow Asia breakout', 'اختراق نطاق آسيا (دولار/ين)'],
  GERMANY40_Turtle20d: ['DAX 40 20-day breakout', 'اختراق 20 يوم (داكس 40)'],
  WTI_Turtle20d: ['WTI crude 20-day breakout', 'اختراق 20 يوم (نفط WTI)'],
  JAPAN225_Turtle20d: ['Nikkei 225 20-day breakout', 'اختراق 20 يوم (نيكاي 225)'],
};

export function strategyTitle(code: string | null | undefined, lang: UiLang): string {
  if (!code) return lang === 'ar' ? 'استراتيجية غير محددة' : 'Unknown strategy';
  const known = STRATEGIES[code];
  // "P01_Donchian55_AI" → "Donchian55"
  return known ? pick(known, lang) : humanize(code.replace(/^P\d+_/, '').replace(/_AI$/, ''));
}

const STATES: Record<string, Pair> = {
  signalled: ['Waiting for entry', 'بانتظار الدخول'],
  open: ['Open', 'مفتوحة'],
  partial_be: ['First target hit, stop at entry', 'تحقق الهدف الأول والوقف عند الدخول'],
  trailing: ['Stop following price', 'الوقف يلحق السعر'],
  closed: ['Closed', 'مغلقة'],
  expired: ['Expired', 'انتهت'],
};

const UPDATES: Record<string, Pair> = {
  signal_detected: ['Signal', 'ظهرت الإشارة'],
  signal_expired: ['Signal expired', 'انتهت الإشارة'],
  trade_opened: ['Opened', 'فُتحت الصفقة'],
  trade_updated: ['Updated', 'تحديث'],
  tp1_partial_closed: ['First target hit', 'تحقق الهدف الأول'],
  opened: ['Opened', 'فُتحت الصفقة'],
  be_protected: ['Stop moved to entry', 'نُقل الوقف إلى الدخول'],
  sl_moved: ['Stop moved', 'تحرّك الوقف'],
  be_pyramid_added: ['Position added, stop at entry', 'أُضيف للصفقة والوقف عند الدخول'],
  sl_trailed: ['Stop moved', 'تحرّك الوقف'],
  trade_closed: ['Closed', 'أُغلقت الصفقة'],
};

const EXITS: Record<string, Pair> = {
  tp: ['Target', 'الهدف'],
  sl: ['Stop', 'الوقف'],
  be: ['Break-even', 'تعادل'],
  trail: ['Trailing stop', 'الوقف المتحرك'],
  eod: ['End of day', 'نهاية اليوم'],
  time: ['Time limit', 'انتهاء المدة'],
  stop_loss: ['Stop', 'الوقف'],
  take_profit: ['Target', 'الهدف'],
  stop_out: ['Margin stop-out', 'إغلاق لنقص الهامش'],
  manual: ['Closed by hand', 'إغلاق يدوي'],
};

const FITS: Record<string, Pair> = {
  excellent: ['Fits you very well', 'تناسبك جداً'],
  good: ['Fits you', 'تناسبك'],
  caution: ['Be careful', 'انتبه'],
  skip: ['Does not fit your account', 'لا تناسب حسابك'],
};

const lookup = (map: Record<string, Pair>, code: string, lang: UiLang) => {
  const p = map[code.toLowerCase()];
  return p ? pick(p, lang) : humanize(code);
};

export const stateText = (code: string, lang: UiLang) => lookup(STATES, code, lang);
export const updateText = (code: string, lang: UiLang) => lookup(UPDATES, code, lang);
export const exitText = (code: string | null, lang: UiLang) => (code ? lookup(EXITS, code, lang) : '—');
export const fitText = (code: string, lang: UiLang) => lookup(FITS, code, lang);
