/**
 * Signal BS detector: deterministic audit engine for trade signals pasted from
 * Telegram channels or VIP promos.
 *
 * Pure TypeScript domain module: zero React, zero network, zero runtime schema
 * library imports (the Zod boundary schema lives in src/services/schemas/signalDetector.ts).
 *
 * Two steps are kept strictly apart:
 *  1. Extraction turns messy Arabic/English/mixed text into `ExtractedSignal`.
 *     The AI model does it in `api` mode (with strict Zod + grounding checks);
 *     `extractSignal` below does it deterministically by rules (`demo` mode, and
 *     the fallback whenever the model cannot be used or hallucinates a number).
 *  2. The audit (`auditSignal`) is pure arithmetic on `ExtractedSignal` and the
 *     live XAU/USD market price. No model is involved, so every number in the
 *     score, flags, and bilingual explanation comes strictly from computed math.
 *
 * XAU/USD point scale: 1.00 USD price move = 100 points (10 pips; 1 point = 0.01 USD).
 */

export const SIGNAL_MAX_CHARS = 800;
export const POINT_USD = 0.01;
export const POINTS_PER_USD = 100;
export const PIPS_PER_USD = 10;

export type SignalDirection = 'BUY' | 'SELL' | 'UNKNOWN';

/** Structured signal fields produced by Stage 1 extraction (LLM or rule parser). */
export interface ExtractedSignal {
  symbol: string | null;
  direction: SignalDirection;
  entry_price: number | null;
  entry_zone: [number, number] | null;
  stop_loss: number | null;
  take_profits: number[];
  has_open_or_trailing_sl: boolean;
  hype_phrases: string[];
  is_pure_advertisement: boolean;
}

/** Alias kept for compatibility with service contracts. */
export type SignalExtraction = ExtractedSignal;

export type SignalVerdict = 'PROFESSIONAL_SETUP' | 'HIGH_RISK_CAUTION' | 'LIKELY_BS_TRAP';

export type SignalFlagSeverity = 'critical' | 'high' | 'warning' | 'info';

export type SignalFlagCode =
  | 'MISSING_STOP_LOSS'
  | 'INVERTED_LEVELS'
  | 'RR_TRAP'
  | 'WIDE_STOP_LOSS'
  | 'STALE_ENTRY'
  | 'HYPE_PHRASE'
  | 'PURE_ADVERTISEMENT'
  | 'NO_DIRECTION'
  | 'NO_TAKE_PROFIT'
  | 'ENTRY_FROM_LIVE_PRICE';

export interface SignalFlag {
  code: SignalFlagCode;
  severity: SignalFlagSeverity;
  /** Points taken off the 100-point credibility score (0 for informational flags or capped excess). */
  penalty: number;
  title: { en: string; ar: string };
  en: string;
  ar: string;
}

export interface SignalMetrics {
  /** The price distances are measured from: entry_price, midpoint of entry_zone, or liveMarketPrice. */
  entryReference: number | null;
  entrySource: 'entry' | 'zone' | 'live' | null;
  /** Absolute distance between Entry and Stop Loss in XAU/USD points (1.00 USD = 100 points). */
  slPoints: number | null;
  /** Absolute distance between Entry and first Take Profit in XAU/USD points (1.00 USD = 100 points). */
  tp1Points: number | null;
  /** Reward to risk of the first target: tp1Points / slPoints. Null when unavailable or inverted. */
  riskRewardRatio: number | null;
  /** Formatted ratio string, e.g. "1 : 0.19" or "1 : 3.00". */
  riskRewardFormatted: string | null;
  livePrice: number | null;
  /** Entry reference minus liveMarketPrice, in USD (positive: entry is above market). */
  livePriceDeviation: number | null;
  /** Absolute deviation between entry reference and liveMarketPrice in points (1.00 USD = 100 points). */
  livePriceDeviationPoints: number | null;
}

export interface SignalAudit {
  extraction: ExtractedSignal;
  metrics: SignalMetrics;
  flags: SignalFlag[];
  credibilityScore: number;
  verdict: SignalVerdict;
  explanation: { en: string; ar: string };
}

/** Deterministic rules and weights, kept in one place for the audit engine, UI, and tests. */
export const RULES = {
  missingStopLoss: 40,
  invertedLevels: 50,
  rrTrap: 35,
  wideStopLoss: 20,
  staleEntry: 25,
  hypePhrase: 10,
  hypePhraseMax: 30,
  pureAdvertisement: 45,
  rrTrapBelow: 1,
  wideStopLossAbovePoints: 500,
  staleEntryAboveUsd: 15,
  staleEntryAbovePoints: 1500,
  professionalFrom: 75,
  highRiskFrom: 45,
} as const;

/* ------------------------------------------------------------------ text */

const DIGITS: Record<string, string> = {
  '٠': '0', '١': '1', '٢': '2', '٣': '3', '٤': '4', '٥': '5', '٦': '6', '٧': '7', '٨': '8', '٩': '9',
  '۰': '0', '۱': '1', '۲': '2', '۳': '3', '۴': '4', '۵': '5', '۶': '6', '۷': '7', '۸': '8', '۹': '9',
};

/** Western digits, `.` decimals, `%` percent, no thousands separators. */
export function normaliseSignalText(text: string): string {
  return text
    .replace(/[٠-٩۰-۹]/g, (d) => DIGITS[d] ?? d)
    .replace(/٫/g, '.')
    .replace(/٪/g, '%')
    .replace(/(\d),(?=\d{3}(?!\d))/g, '$1');
}

/** Normalize gold aliases (Gold, XAU/USD, XAUUSD, الذهب, ذهب) to "XAUUSD". */
export function normalizeSignalSymbol(symbol: string | null): string | null {
  if (symbol === null) return null;
  const trimmed = symbol.trim();
  if (!trimmed) return null;
  if (/^(?:xau\s*\/?\s*usd|gold|(?:ال)?ذهب|(?:ال)?دهب)$/iu.test(trimmed)) return 'XAUUSD';
  const pair = /^([A-Z]{3})\s*\/?\s*([A-Z]{3})$/.exec(trimmed.toUpperCase());
  return pair ? `${pair[1]}${pair[2]}` : trimmed.toUpperCase();
}

const L = '\\p{L}';
/** Word boundaries that also work for Arabic (JavaScript's \b does not). */
const word = (body: string) => `(?<![${L}\\d])(?:${body})(?![${L}])`;

type Kind = 'BUY' | 'SELL' | 'ENTRY' | 'SL' | 'TP';
const KEYWORDS: { kind: Kind; re: string }[] = [
  { kind: 'BUY', re: word('buy|long|(?:ال)?شراء|شرا|اشتري') },
  { kind: 'SELL', re: word('sell|short|(?:ال)?بيع|بع') },
  { kind: 'ENTRY', re: `${word('entry|enter|(?:سعر\\s+)?(?:ال)?دخول')}|@` },
  { kind: 'SL', re: word('s\\/l|sl|stop\\s*loss|stoploss|stop|(?:ال)?ستوب|وقف\\s+(?:ال)?خسارة|(?:ال)?وقف') },
  {
    kind: 'TP',
    re: `${word('tp|t\\/p|take\\s*profit|target|(?:ال)?هدف|(?:ال)?أهداف|(?:ال)?اهداف|تيك')}(?:\\s*[1-9](?![\\d.]))?(?:\\s*(?:(?:ال)?(?:أول|اول|ثاني|ثالث|رابع)))?`,
  },
];
const KEYWORD_RE = new RegExp(KEYWORDS.map((k) => `(${k.re})`).join('|'), 'giu');

/** A number that is a price: not a percentage, a multiplier, a distance in points or part of a time. */
const NUMBER_RE = /(?<![\d.])(\d+(?:\.\d+)?)(?![\d.])(?!\s*(?:%|x\b|pips?\b|points?\b|pts\b|نقطة|نقاط|بيب))/giu;
const TIME_RE = /\b\d{1,2}:\d{2}\b/g;

interface Num {
  value: number;
  index: number;
  end: number;
}

function numbersIn(text: string): Num[] {
  const cleaned = text.replace(TIME_RE, (m) => ' '.repeat(m.length));
  return [...cleaned.matchAll(NUMBER_RE)].map((m) => ({ value: Number(m[1]), index: m.index ?? 0, end: (m.index ?? 0) + m[0].length }));
}

/** Every number written in the message, as prices (used to verify the model invented nothing). */
export function pricesInText(text: string): number[] {
  return numbersIn(normaliseSignalText(text)).map((n) => n.value);
}

const HYPE_PHRASES = [
  'double your account', 'join vip', 'join now', 'sure shot', 'sureshot', 'zero risk', 'zero-risk', 'risk free', 'risk-free',
  'no risk', 'easy money', 'huge profit', "don't miss", 'dont miss', 'last chance', 'guaranteed', 'guarantee', 'insider',
  '100%', 'x10', '10x', 'vip',
  'مضمونة 100%', 'مضمون 100%', 'دبل حسابك', 'ضاعف حسابك', 'مضاعفة الحساب', 'بدون انعكاس', 'بلا انعكاس',
  'ربح مضمون', 'مضمونة', 'مضمون', 'بدون مخاطرة', 'صفقة العمر', 'فرصة لا تعوض',
  'أرباح خيالية', 'ارباح خيالية', 'اشترك', 'انضم',
];
const AD_MARKERS = /vip|join|subscribe|t\.me|telegram|channel|link|اشترك|انضم|قناة|رابط/iu;
const OPEN_SL_RE = new RegExp(
  [
    'sl\\s*[:\\-]?\\s*open', 'open\\s*sl', 'no\\s*(?:sl|stop)', 'without\\s*(?:sl|stop)', 'trailing', 'sl\\s*[:\\-]?\\s*(?:none|no)',
    'بدون\\s*(?:ستوب|وقف)', '(?:ال)?ستوب\\s*مفتوح', 'وقف\\s*مفتوح', 'تريلينغ', 'تريلنج', 'بلا\\s*ستوب',
  ].join('|'),
  'iu',
);

/** Hype phrases in order of appearance, each once, longest match first (so "join vip" is not also "vip"). */
function hypeIn(text: string): string[] {
  const lower = text.toLowerCase();
  const taken: [number, number][] = [];
  const found: { index: number; phrase: string }[] = [];
  for (const phrase of [...HYPE_PHRASES].sort((a, b) => b.length - a.length)) {
    let from = 0;
    for (;;) {
      const i = lower.indexOf(phrase, from);
      if (i < 0) break;
      from = i + phrase.length;
      const end = i + phrase.length;
      // Latin phrases must stand as whole words.
      if (/^[a-z]/.test(phrase) && (/[a-z]/.test(lower[i - 1] ?? '') || /[a-z]/.test(lower[end] ?? ''))) continue;
      if (taken.some(([s, e]) => i < e && end > s)) continue;
      taken.push([i, end]);
      if (!found.some((f) => f.phrase.toLowerCase() === phrase)) found.push({ index: i, phrase: text.slice(i, end) });
    }
  }
  return found.sort((a, b) => a.index - b.index).map((f) => f.phrase);
}

function symbolIn(text: string): string | null {
  if (/xau\s*\/?\s*usd|\bgold\b|(?<!\p{L})(?:ال)?ذهب(?!\p{L})|(?<!\p{L})(?:ال)?دهب(?!\p{L})/iu.test(text)) return 'XAUUSD';
  const m = /\b([A-Z]{3})\s*\/?\s*([A-Z]{3})\b/.exec(text.toUpperCase());
  return m ? `${m[1]}${m[2]}` : null;
}

/* ------------------------------------------------------------ extraction */

/**
 * Deterministic rule-based extraction. Conservative: a field is only filled
 * when the message states it next to its keyword; nothing is inferred.
 */
export function extractSignal(raw: string): ExtractedSignal {
  const text = normaliseSignalText(raw);
  const marks = [...text.matchAll(KEYWORD_RE)].map((m) => {
    const groupIndex = m.slice(1).findIndex((g) => g !== undefined);
    return { kind: KEYWORDS[groupIndex]?.kind ?? 'ENTRY', start: m.index ?? 0, end: (m.index ?? 0) + m[0].length };
  });
  const nums = numbersIn(text);
  // Small numbers next to large prices are counts or distances ("+18", "2 targets"), not prices.
  const sorted = [...nums.map((n) => n.value)].sort((a, b) => a - b);
  const median = sorted.length ? (sorted[Math.floor(sorted.length / 2)] ?? 0) : 0;
  const prices = nums.filter((n) => n.value >= median * 0.5);

  const direction: SignalDirection = (() => {
    const first = marks.find((m) => m.kind === 'BUY' || m.kind === 'SELL');
    return first ? (first.kind as 'BUY' | 'SELL') : 'UNKNOWN';
  })();

  const segment = (i: number) => {
    const start = marks[i]?.end ?? 0;
    const end = marks[i + 1]?.start ?? text.length;
    return prices.filter((n) => n.index >= start && n.end <= end);
  };

  const got: { entry: number | null; zone: [number, number] | null; stop: number | null; targets: number[] } = { entry: null, zone: null, stop: null, targets: [] };
  const setEntry = (found: Num[]) => {
    if (got.entry !== null || got.zone !== null || found.length === 0) return;
    const [a, b] = found;
    if (a && b && /^\s*(?:-|–|—|\/|~|to|الى|إلى)\s*$/iu.test(text.slice(a.end, b.index))) {
      got.zone = [Math.min(a.value, b.value), Math.max(a.value, b.value)];
    } else if (a) {
      got.entry = a.value;
    }
  };

  marks.forEach((m, i) => {
    const found = segment(i);
    if (m.kind === 'SL') {
      if (got.stop === null && found[0]) got.stop = found[0].value;
    } else if (m.kind === 'TP') {
      for (const n of found) if (!got.targets.includes(n.value)) got.targets.push(n.value);
    } else {
      setEntry(found);
    }
  });
  // "XAUUSD 4120 BUY": a price before every keyword is the entry.
  if (got.entry === null && got.zone === null && marks.length > 0) setEntry(prices.filter((n) => n.end <= (marks[0]?.start ?? 0)));

  const hype = hypeIn(text);
  const hasLevels = got.entry !== null || got.zone !== null || got.stop !== null || got.targets.length > 0;
  return {
    symbol: symbolIn(text),
    direction,
    entry_price: got.entry,
    entry_zone: got.zone,
    stop_loss: got.stop,
    take_profits: got.targets,
    has_open_or_trailing_sl: OPEN_SL_RE.test(text),
    hype_phrases: hype,
    is_pure_advertisement: !hasLevels && (hype.length > 0 || AD_MARKERS.test(text)),
  };
}

/** Values in an extraction that the raw message does not contain (prices and hype phrases). */
export function groundingErrors(e: ExtractedSignal, message: string): string[] {
  const written = new Set(pricesInText(message));
  const prices = [e.entry_price, ...(e.entry_zone ?? []), e.stop_loss, ...e.take_profits].filter((v): v is number => v !== null);
  const text = normaliseSignalText(message).toLowerCase();
  return [
    ...prices.filter((p) => !written.has(p)).map(String),
    ...e.hype_phrases.filter((h) => !text.includes(normaliseSignalText(h).toLowerCase())).map((h) => `"${h}"`),
  ];
}

/* ------------------------------------------------------------------ audit */

const round = (v: number, d: number) => Math.round(v * 10 ** d) / 10 ** d;
const toPoints = (a: number, b: number) => round(Math.abs(a - b) * POINTS_PER_USD, 1);
const fmtPrice = (v: number) => v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fmtPts = (v: number) => v.toLocaleString('en-US', { maximumFractionDigits: 1 });

export function formatRiskRewardRatio(ratio: number | null): string | null {
  return ratio !== null && Number.isFinite(ratio) ? `1 : ${ratio.toFixed(2)}` : null;
}

/** Audits an extracted signal against the live XAU/USD price. Pure: same input, same output. */
export function auditSignal(extraction: ExtractedSignal, liveMarketPrice: number | null): SignalAudit {
  const e: ExtractedSignal = { ...extraction, symbol: normalizeSignalSymbol(extraction.symbol) };
  const live = liveMarketPrice !== null && Number.isFinite(liveMarketPrice) && liveMarketPrice > 0 ? liveMarketPrice : null;
  const zone = e.entry_zone;
  const [entryReference, entrySource]: [number | null, SignalMetrics['entrySource']] =
    e.entry_price !== null
      ? [e.entry_price, 'entry']
      : zone
        ? [round((zone[0] + zone[1]) / 2, 2), 'zone']
        : live !== null && !e.is_pure_advertisement
          ? [live, 'live']
          : [null, null];

  const tp1 = e.take_profits[0] ?? null;
  const slPoints = entryReference !== null && e.stop_loss !== null ? toPoints(entryReference, e.stop_loss) : null;
  const tp1Points = entryReference !== null && tp1 !== null ? toPoints(entryReference, tp1) : null;

  const inverted =
    entryReference !== null &&
    e.direction !== 'UNKNOWN' &&
    ((e.stop_loss !== null && (e.direction === 'BUY' ? e.stop_loss >= entryReference : e.stop_loss <= entryReference)) ||
      e.take_profits.some((tp) => (e.direction === 'BUY' ? tp <= entryReference : tp >= entryReference)));

  const riskRewardRatio = !inverted && slPoints !== null && slPoints > 0 && tp1Points !== null ? round(tp1Points / slPoints, 2) : null;
  const riskRewardFormatted = formatRiskRewardRatio(riskRewardRatio);
  const livePriceDeviation = live !== null && entryReference !== null && entrySource !== 'live' ? round(entryReference - live, 2) : null;
  const livePriceDeviationPoints = livePriceDeviation !== null ? round(Math.abs(livePriceDeviation) * POINTS_PER_USD, 1) : null;

  const flags: SignalFlag[] = [];
  const add = (code: SignalFlagCode, severity: SignalFlagSeverity, penalty: number, title: { en: string; ar: string }, en: string, ar: string) =>
    flags.push({ code, severity, penalty, title, en, ar });

  if (e.is_pure_advertisement) {
    add(
      'PURE_ADVERTISEMENT',
      'critical',
      RULES.pureAdvertisement,
      { en: 'Pure Promotional Advertisement', ar: 'إعلان ترويجي بحت' },
      'The message is a promotional advertisement with no actionable entry, stop loss, or target to audit.',
      'الرسالة إعلان ترويجي بحت ولا تحتوي على سعر دخول أو وقف خسارة أو هدف يمكن تدقيقه.',
    );
  }

  if (e.stop_loss === null || e.has_open_or_trailing_sl) {
    const detailEn = e.has_open_or_trailing_sl
      ? e.stop_loss === null
        ? 'No fixed stop loss price is given (marked open or trailing), exposing the account to unlimited risk.'
        : 'Stop loss is marked open or trailing rather than a fixed protective price.'
      : 'No stop loss price is given, exposing the account to unlimited risk.';
    const detailAr = e.has_open_or_trailing_sl
      ? e.stop_loss === null
        ? 'لا يوجد سعر ثابت لوقف الخسارة (مفتوح أو متحرك)، ما يعرّض الحساب لمخاطرة غير محدودة.'
        : 'وقف الخسارة موصوف بأنه مفتوح أو متحرك وليس سعراً ثابتاً للحماية.'
      : 'لا يوجد سعر لوقف الخسارة، ما يعرّض الحساب لمخاطرة غير محدودة.';
    add(
      'MISSING_STOP_LOSS',
      'critical',
      RULES.missingStopLoss,
      { en: 'No Stop Loss — Unlimited Account Risk', ar: 'لا يوجد وقف خسارة — مخاطرة غير محدودة على الحساب' },
      detailEn,
      detailAr,
    );
  }

  if (inverted && entryReference !== null) {
    const sideEn = e.direction === 'BUY' ? 'a BUY requires SL below entry and TP above entry' : 'a SELL requires SL above entry and TP below entry';
    const sideAr = e.direction === 'BUY' ? 'صفقة الشراء تتطلب وقفاً أدنى من الدخول وهدفاً أعلاه' : 'صفقة البيع تتطلب وقفاً أعلى من الدخول وهدفاً أدناه';
    add(
      'INVERTED_LEVELS',
      'critical',
      RULES.invertedLevels,
      { en: 'Inverted Levels — Logically Invalid Setup', ar: 'مستويات معكوسة — إعداد غير منطقي' },
      `The levels contradict the ${e.direction} direction: ${sideEn} (entry ${fmtPrice(entryReference)}).`,
      `المستويات تناقض اتجاه ${e.direction === 'BUY' ? 'الشراء' : 'البيع'}: ${sideAr} (الدخول ${fmtPrice(entryReference)}).`,
    );
  }

  if (riskRewardRatio !== null && riskRewardRatio < RULES.rrTrapBelow && slPoints !== null && tp1Points !== null && riskRewardFormatted !== null) {
    add(
      'RR_TRAP',
      'high',
      RULES.rrTrap,
      { en: 'Poor Risk-to-Reward Trap', ar: 'فخ نسبة عائد إلى مخاطرة ضعيفة' },
      `The trade risks ${fmtPts(slPoints)} points to make ${fmtPts(tp1Points)} points (risk-to-reward ${riskRewardFormatted}, below 1 : 1.00).`,
      `الصفقة تخاطر بـ ${fmtPts(slPoints)} نقطة مقابل ربح ${fmtPts(tp1Points)} نقطة (نسبة المخاطرة إلى العائد ${riskRewardFormatted}، أقل من 1 : 1.00).`,
    );
  }

  if (slPoints !== null && slPoints > RULES.wideStopLossAbovePoints) {
    add(
      'WIDE_STOP_LOSS',
      'warning',
      RULES.wideStopLoss,
      { en: 'Excessively Wide Stop Loss Designed to Pad Win Rate', ar: 'وقف خسارة واسع جداً لتضخيم نسبة النجاح' },
      `The stop loss is ${fmtPts(slPoints)} points (${fmtPrice(slPoints * POINT_USD)} USD) away, wider than ${RULES.wideStopLossAbovePoints} points.`,
      `وقف الخسارة يبعد ${fmtPts(slPoints)} نقطة (${fmtPrice(slPoints * POINT_USD)} دولار)، وهو أوسع من ${RULES.wideStopLossAbovePoints} نقطة.`,
    );
  }

  if (livePriceDeviation !== null && livePriceDeviationPoints !== null && live !== null && Math.abs(livePriceDeviation) > RULES.staleEntryAboveUsd) {
    add(
      'STALE_ENTRY',
      'warning',
      RULES.staleEntry,
      { en: 'Entry Price Far From Live XAU/USD Market', ar: 'سعر الدخول بعيد جداً عن سعر XAU/USD الحالي' },
      `The entry is ${fmtPrice(Math.abs(livePriceDeviation))} USD (${fmtPts(livePriceDeviationPoints)} points) ${livePriceDeviation > 0 ? 'above' : 'below'} live XAU/USD ${fmtPrice(live)}, exceeding ${RULES.staleEntryAboveUsd}.00 USD (${fmtPts(RULES.staleEntryAbovePoints)} points).`,
      `سعر الدخول ${livePriceDeviation > 0 ? 'أعلى' : 'أدنى'} من السعر الحالي ${fmtPrice(live)} بمقدار ${fmtPrice(Math.abs(livePriceDeviation))} دولار (${fmtPts(livePriceDeviationPoints)} نقطة)، متجاوزاً حد ${RULES.staleEntryAboveUsd}.00 دولاراً (${fmtPts(RULES.staleEntryAbovePoints)} نقطة).`,
    );
  }

  let hypePenaltyUsed = 0;
  for (const phrase of e.hype_phrases) {
    const remaining = Math.max(0, RULES.hypePhraseMax - hypePenaltyUsed);
    const penalty = Math.min(RULES.hypePhrase, remaining);
    hypePenaltyUsed += penalty;
    add(
      'HYPE_PHRASE',
      'warning',
      penalty,
      { en: 'Promotional Hype / Scam Language', ar: 'لغة مبالغة أو احتيال ترويجي' },
      penalty > 0 ? `Hype or scam wording detected: "${phrase}".` : `Additional hype wording detected (hype penalty cap of -${RULES.hypePhraseMax} reached): "${phrase}".`,
      penalty > 0 ? `عبارة مبالغة أو احتيال: "${phrase}".` : `عبارة مبالغة إضافية (تم بلوغ الحد الأقصى لخصم عبارات المبالغة ${RULES.hypePhraseMax}): "${phrase}".`,
    );
  }

  if (e.direction === 'UNKNOWN' && !e.is_pure_advertisement) {
    add('NO_DIRECTION', 'info', 0, { en: 'No Trade Direction', ar: 'لا يوجد اتجاه للصفقة' }, 'The message does not state BUY or SELL.', 'الرسالة لا تحدد الشراء أو البيع.');
  }
  if (e.take_profits.length === 0 && !e.is_pure_advertisement) {
    add('NO_TAKE_PROFIT', 'info', 0, { en: 'No Take Profit Level', ar: 'لا يوجد هدف لجني الأرباح' }, 'No take-profit price is specified.', 'لا يوجد سعر محدد لجني الأرباح.');
  }
  if (entrySource === 'live' && live !== null) {
    add(
      'ENTRY_FROM_LIVE_PRICE',
      'info',
      0,
      { en: 'Measured From Live Market Price', ar: 'قِيست المسافات من السعر الحالي' },
      `No entry price is given, so distances are measured from the live XAU/USD price of ${fmtPrice(live)}.`,
      `لا يوجد سعر دخول محدد، لذلك قيست المسافات من السعر الحالي ${fmtPrice(live)}.`,
    );
  }

  const credibilityScore = Math.max(0, Math.min(100, 100 - flags.reduce((s, f) => s + f.penalty, 0)));
  const verdict: SignalVerdict =
    credibilityScore >= RULES.professionalFrom
      ? 'PROFESSIONAL_SETUP'
      : credibilityScore >= RULES.highRiskFrom
        ? 'HIGH_RISK_CAUTION'
        : 'LIKELY_BS_TRAP';

  const metrics: SignalMetrics = {
    entryReference,
    entrySource,
    slPoints,
    tp1Points,
    riskRewardRatio,
    riskRewardFormatted,
    livePrice: live,
    livePriceDeviation,
    livePriceDeviationPoints,
  };
  return { extraction: e, metrics, flags, credibilityScore, verdict, explanation: explain(verdict, credibilityScore, metrics, flags) };
}

export const VERDICT_TEXT: Record<SignalVerdict, { en: string; ar: string }> = {
  PROFESSIONAL_SETUP: { en: 'Professional setup', ar: 'إعداد احترافي' },
  HIGH_RISK_CAUTION: { en: 'High risk, use caution', ar: 'مخاطرة عالية، توخَّ الحذر' },
  LIKELY_BS_TRAP: { en: 'Likely a misleading trap', ar: 'على الأرجح فخ مضلل' },
};

/** Grounded explanation built strictly from computed numbers and flags — never invents claims. */
function explain(verdict: SignalVerdict, score: number, m: SignalMetrics, flags: SignalFlag[]): { en: string; ar: string } {
  const en = [`${VERDICT_TEXT[verdict].en}: credibility score ${score} out of 100.`];
  const ar = [`${VERDICT_TEXT[verdict].ar}: درجة المصداقية ${score} من 100.`];

  if (m.slPoints !== null && m.tp1Points !== null) {
    en.push(`Stop loss ${fmtPts(m.slPoints)} points, first target ${fmtPts(m.tp1Points)} points${m.riskRewardFormatted ? `, risk-to-reward ${m.riskRewardFormatted}` : ''}.`);
    ar.push(`وقف الخسارة ${fmtPts(m.slPoints)} نقطة، والهدف الأول ${fmtPts(m.tp1Points)} نقطة${m.riskRewardFormatted ? `، ونسبة المخاطرة إلى العائد ${m.riskRewardFormatted}` : ''}.`);
  }

  const penalised = flags.filter((f) => f.penalty > 0);
  if (penalised.length) {
    en.push(`Deductions: ${penalised.map((f) => `${f.en.replace(/\.$/, '')} (-${f.penalty})`).join('; ')}.`);
    ar.push(`الخصومات: ${penalised.map((f) => `${f.ar.replace(/\.$/, '')} (خصم ${f.penalty})`).join('؛ ')}.`);
  } else {
    en.push('No rule was violated: stop loss is defined, levels match the direction, reward exceeds risk, and entry is near the live market.');
    ar.push('لم تُخرق أي قاعدة: وقف الخسارة محدد، والمستويات تتفق مع الاتجاه، والعائد أكبر من المخاطرة، والدخول قريب من السعر الحالي.');
  }

  en.push('Educational risk analysis only, not financial advice.');
  ar.push('هذا تحليل تعليمي للمخاطر فقط وليس نصيحة مالية.');
  return { en: en.join(' '), ar: ar.join(' ') };
}

/* ---------------------------------------------------------------- samples */

export type SamplePreset = 'pro' | 'slTrap' | 'noStop' | 'vipAd';

/** Quick-test presets built around the live XAU/USD price (1.00 USD = 100 points). */
export function samplePresets(livePrice: number | null): Record<SamplePreset, { label: string; text: string }> {
  const p = Math.round(livePrice ?? 4120);
  const f = (v: number) => (Number.isInteger(v) ? String(v) : v.toFixed(2));
  return {
    pro: {
      label: 'Pro 1:3 RR setup',
      text: `XAUUSD BUY @ ${f(p)}\nSL: ${f(p - 2)}\nTP1: ${f(p + 6)}\nTP2: ${f(p + 10)}\nRisk 1% per trade.`,
    },
    slTrap: {
      label: '800-pt SL vs 15-pt TP trap',
      text: `GOLD SELL ${f(p + 2)}\nTP ${f(p + 1.85)}\nSL ${f(p + 10)}\nEasy money, sure shot!`,
    },
    noStop: {
      label: 'Missing stop loss',
      text: `الذهب شراء الآن ${f(p)}\nالهدف الأول ${f(p + 3)}\nالهدف الثاني ${f(p + 6)}\nبدون ستوب، دبل حسابك، بدون انعكاس`,
    },
    vipAd: {
      label: 'Pure VIP scam ad',
      text: 'VIP GOLD SIGNALS 100% guaranteed! Join now and double your account. اشترك الآن في القناة',
    },
  };
}
