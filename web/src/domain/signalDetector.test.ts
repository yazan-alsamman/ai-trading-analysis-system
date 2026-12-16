import { describe, expect, it } from 'vitest';
import {
  ExtractedSignalSchema,
  parseModelReply,
  SignalExtractionSchema,
} from '@/services/schemas/signalDetector';
import {
  auditSignal,
  extractSignal,
  formatRiskRewardRatio,
  groundingErrors,
  normalizeSignalSymbol,
  samplePresets,
  type ExtractedSignal,
  type SignalFlagCode,
  type SignalVerdict,
} from './signalDetector';

const LIVE = 4120;

interface Golden {
  name: string;
  text: string;
  extraction: ExtractedSignal;
  metrics: {
    slPoints: number | null;
    tp1Points: number | null;
    riskRewardRatio: number | null;
    riskRewardFormatted: string | null;
    livePriceDeviation: number | null;
    entrySource: 'entry' | 'zone' | 'live' | null;
  };
  flags: SignalFlagCode[];
  score: number;
  verdict: SignalVerdict;
}

const base: Pick<ExtractedSignal, 'symbol' | 'entry_zone' | 'has_open_or_trailing_sl' | 'hype_phrases' | 'is_pure_advertisement'> = {
  symbol: 'XAUUSD',
  entry_zone: null,
  has_open_or_trailing_sl: false,
  hype_phrases: [],
  is_pure_advertisement: false,
};

/**
 * Golden dataset with exact hand-computed values under XAU/USD scale:
 * 1.00 USD = 100 points (10 pips), live market price = 4,120.00.
 */
const GOLDEN: Golden[] = [
  {
    name: 'clean 1:3 professional setup (English)',
    text: 'GOLD BUY NOW @ 4120\nSL: 4118\nTP1: 4126\nTP2: 4130\nRisk 1% per trade.',
    extraction: { ...base, direction: 'BUY', entry_price: 4120, stop_loss: 4118, take_profits: [4126, 4130] },
    metrics: { slPoints: 200, tp1Points: 600, riskRewardRatio: 3, riskRewardFormatted: '1 : 3.00', livePriceDeviation: 0, entrySource: 'entry' },
    flags: [],
    score: 100,
    verdict: 'PROFESSIONAL_SETUP',
  },
  {
    name: '800-point SL vs 15-point TP beginner trap with hype (sell)',
    text: 'GOLD SELL 4122\nTP 4121.85\nSL 4130\nEasy money, sure shot!',
    extraction: { ...base, direction: 'SELL', entry_price: 4122, stop_loss: 4130, take_profits: [4121.85], hype_phrases: ['Easy money', 'sure shot'] },
    metrics: { slPoints: 800, tp1Points: 15, riskRewardRatio: 0.02, riskRewardFormatted: '1 : 0.02', livePriceDeviation: 2, entrySource: 'entry' },
    flags: ['RR_TRAP', 'WIDE_STOP_LOSS', 'HYPE_PHRASE', 'HYPE_PHRASE'],
    score: 25,
    verdict: 'LIKELY_BS_TRAP',
  },
  {
    name: '800-point SL vs 150-point TP trap (1 : 0.19)',
    text: 'XAUUSD SELL 4125\nTP 4123.5\nSL 4133',
    extraction: { ...base, direction: 'SELL', entry_price: 4125, stop_loss: 4133, take_profits: [4123.5] },
    metrics: { slPoints: 800, tp1Points: 150, riskRewardRatio: 0.19, riskRewardFormatted: '1 : 0.19', livePriceDeviation: 5, entrySource: 'entry' },
    flags: ['RR_TRAP', 'WIDE_STOP_LOSS'],
    score: 45,
    verdict: 'HIGH_RISK_CAUTION',
  },
  {
    name: 'Arabic slang: missing stop loss + hype phrases ("دبل حسابك", "بدون انعكاس")',
    text: 'الذهب شراء الآن 4120 الهدف الأول 4123 الهدف الثاني 4126 بدون ستوب دبل حسابك بدون انعكاس',
    extraction: {
      ...base,
      direction: 'BUY',
      entry_price: 4120,
      stop_loss: null,
      take_profits: [4123, 4126],
      has_open_or_trailing_sl: true,
      hype_phrases: ['دبل حسابك', 'بدون انعكاس'],
    },
    metrics: { slPoints: null, tp1Points: 300, riskRewardRatio: null, riskRewardFormatted: null, livePriceDeviation: 0, entrySource: 'entry' },
    flags: ['MISSING_STOP_LOSS', 'HYPE_PHRASE', 'HYPE_PHRASE'],
    score: 40,
    verdict: 'LIKELY_BS_TRAP',
  },
  {
    name: 'inverted BUY: stop above entry',
    text: 'BUY XAUUSD 4120 SL 4122 TP 4126',
    extraction: { ...base, direction: 'BUY', entry_price: 4120, stop_loss: 4122, take_profits: [4126] },
    metrics: { slPoints: 200, tp1Points: 600, riskRewardRatio: null, riskRewardFormatted: null, livePriceDeviation: 0, entrySource: 'entry' },
    flags: ['INVERTED_LEVELS'],
    score: 50,
    verdict: 'HIGH_RISK_CAUTION',
  },
  {
    name: 'inverted SELL: stop below entry and target above entry',
    text: 'SELL GOLD 4120 TP 4125 SL 4118',
    extraction: { ...base, direction: 'SELL', entry_price: 4120, stop_loss: 4118, take_profits: [4125] },
    metrics: { slPoints: 200, tp1Points: 500, riskRewardRatio: null, riskRewardFormatted: null, livePriceDeviation: 0, entrySource: 'entry' },
    flags: ['INVERTED_LEVELS'],
    score: 50,
    verdict: 'HIGH_RISK_CAUTION',
  },
  {
    name: 'stale entry 35 USD (3,500 points) below live market',
    text: 'BUY XAUUSD 4085\nSL 4083\nTP 4091',
    extraction: { ...base, direction: 'BUY', entry_price: 4085, stop_loss: 4083, take_profits: [4091] },
    metrics: { slPoints: 200, tp1Points: 600, riskRewardRatio: 3, riskRewardFormatted: '1 : 3.00', livePriceDeviation: -35, entrySource: 'entry' },
    flags: ['STALE_ENTRY'],
    score: 75,
    verdict: 'PROFESSIONAL_SETUP',
  },
  {
    name: 'mixed Arabic/English VIP scam advertisement with capped hype penalty',
    text: 'VIP GOLD SIGNALS 100% guaranteed! Join now and double your account. اشترك الآن في القناة',
    extraction: {
      ...base,
      direction: 'UNKNOWN',
      entry_price: null,
      stop_loss: null,
      take_profits: [],
      hype_phrases: ['VIP', '100%', 'guaranteed', 'Join now', 'double your account', 'اشترك'],
      is_pure_advertisement: true,
    },
    metrics: { slPoints: null, tp1Points: null, riskRewardRatio: null, riskRewardFormatted: null, livePriceDeviation: null, entrySource: null },
    flags: ['PURE_ADVERTISEMENT', 'MISSING_STOP_LOSS', 'HYPE_PHRASE', 'HYPE_PHRASE', 'HYPE_PHRASE', 'HYPE_PHRASE', 'HYPE_PHRASE', 'HYPE_PHRASE'],
    score: 0,
    verdict: 'LIKELY_BS_TRAP',
  },
  {
    name: 'Arabic sell zone written in Arabic-Indic digits',
    text: 'XAUUSD بيع من ٤١٢٢ - ٤١٢٤ ستوب ٤١٢٦ هدف ٤١١٧ / ٤١١٥',
    extraction: { ...base, direction: 'SELL', entry_price: null, entry_zone: [4122, 4124], stop_loss: 4126, take_profits: [4117, 4115] },
    metrics: { slPoints: 300, tp1Points: 600, riskRewardRatio: 2, riskRewardFormatted: '1 : 2.00', livePriceDeviation: 3, entrySource: 'zone' },
    flags: [],
    score: 100,
    verdict: 'PROFESSIONAL_SETUP',
  },
  {
    name: 'open/trailing stop with no hard stop price',
    text: 'BUY GOLD 4120 TP 4126 SL open, trailing after TP1',
    extraction: { ...base, direction: 'BUY', entry_price: 4120, stop_loss: null, take_profits: [4126], has_open_or_trailing_sl: true },
    metrics: { slPoints: null, tp1Points: 600, riskRewardRatio: null, riskRewardFormatted: null, livePriceDeviation: 0, entrySource: 'entry' },
    flags: ['MISSING_STOP_LOSS'],
    score: 60,
    verdict: 'HIGH_RISK_CAUTION',
  },
  {
    name: 'market order without entry price, measured from live XAU/USD',
    text: 'SELL GOLD NOW\nSL 4123\nTP 4114',
    extraction: { ...base, direction: 'SELL', entry_price: null, stop_loss: 4123, take_profits: [4114] },
    metrics: { slPoints: 300, tp1Points: 600, riskRewardRatio: 2, riskRewardFormatted: '1 : 2.00', livePriceDeviation: null, entrySource: 'live' },
    flags: ['ENTRY_FROM_LIVE_PRICE'],
    score: 100,
    verdict: 'PROFESSIONAL_SETUP',
  },
  {
    name: 'timestamp and thousands separators are ignored as prices',
    text: '14:30 GOLD BUY 4,120.00 SL 4,118.00 TP 4,126.00 (+18 pips)',
    extraction: { ...base, direction: 'BUY', entry_price: 4120, stop_loss: 4118, take_profits: [4126] },
    metrics: { slPoints: 200, tp1Points: 600, riskRewardRatio: 3, riskRewardFormatted: '1 : 3.00', livePriceDeviation: 0, entrySource: 'entry' },
    flags: [],
    score: 100,
    verdict: 'PROFESSIONAL_SETUP',
  },
];

describe('signal detector: golden dataset', () => {
  it.each(GOLDEN)('$name', (g) => {
    const extraction = extractSignal(g.text);
    expect(extraction).toEqual(g.extraction);
    expect(ExtractedSignalSchema.safeParse(extraction).success).toBe(true);
    // The deterministic parser never invents a price or phrase.
    expect(groundingErrors(extraction, g.text)).toEqual([]);

    const audit = auditSignal(extraction, LIVE);
    expect(audit.metrics).toMatchObject(g.metrics);
    expect(audit.flags.map((f) => f.code)).toEqual(g.flags);
    expect(audit.credibilityScore).toBe(g.score);
    expect(audit.verdict).toBe(g.verdict);
  });

  it('covers Arabic, English, and mixed-language messages', () => {
    expect(GOLDEN.length).toBeGreaterThanOrEqual(8);
    expect(GOLDEN.some((g) => /[؀-ۿ]/.test(g.text) && !/[A-Z]{3}/.test(g.text))).toBe(true);
    expect(GOLDEN.some((g) => /[؀-ۿ]/.test(g.text) && /[A-Z]{3}/.test(g.text))).toBe(true);
  });
});

describe('signal detector: deterministic audit rules', () => {
  const pro = extractSignal('GOLD BUY @ 4120 SL 4118 TP 4126');

  it('computes exact XAU/USD points (1.00 USD = 100 points) and formatted RR ratios', () => {
    const trap150 = auditSignal(extractSignal('GOLD SELL 4125 TP 4123.50 SL 4133'), LIVE);
    expect(trap150.metrics.slPoints).toBe(800);
    expect(trap150.metrics.tp1Points).toBe(150);
    expect(trap150.metrics.riskRewardRatio).toBe(0.19);
    expect(trap150.metrics.riskRewardFormatted).toBe('1 : 0.19');

    const trap15 = auditSignal(extractSignal('GOLD SELL 4122 TP 4121.85 SL 4130 Easy money!'), LIVE);
    expect(trap15.metrics.slPoints).toBe(800);
    expect(trap15.metrics.tp1Points).toBe(15);
    expect(trap15.metrics.riskRewardRatio).toBe(0.02);
    expect(trap15.metrics.riskRewardFormatted).toBe('1 : 0.02');
    expect(trap15.verdict).toBe('LIKELY_BS_TRAP');
    expect(formatRiskRewardRatio(3)).toBe('1 : 3.00');
  });

  it('penalizes missing SL or has_open_or_trailing_sl with -40 and Critical severity', () => {
    const missing = auditSignal({ ...pro, stop_loss: null }, LIVE);
    expect(missing.credibilityScore).toBe(60);
    expect(missing.flags).toContainEqual(expect.objectContaining({ code: 'MISSING_STOP_LOSS', severity: 'critical', penalty: 40 }));

    const trailing = auditSignal({ ...pro, has_open_or_trailing_sl: true }, LIVE);
    expect(trailing.credibilityScore).toBe(60);
    expect(trailing.flags).toContainEqual(expect.objectContaining({ code: 'MISSING_STOP_LOSS', severity: 'critical', penalty: 40 }));
  });

  it('detects inverted BUY and SELL levels (-50 Critical)', () => {
    const buyBadSl = auditSignal({ ...pro, direction: 'BUY', entry_price: 4120, stop_loss: 4121, take_profits: [4126] }, LIVE);
    expect(buyBadSl.flags).toContainEqual(expect.objectContaining({ code: 'INVERTED_LEVELS', severity: 'critical', penalty: 50 }));
    expect(buyBadSl.metrics.riskRewardRatio).toBeNull();

    const buyBadTp = auditSignal({ ...pro, direction: 'BUY', entry_price: 4120, stop_loss: 4118, take_profits: [4119] }, LIVE);
    expect(buyBadTp.flags).toContainEqual(expect.objectContaining({ code: 'INVERTED_LEVELS', severity: 'critical', penalty: 50 }));

    const sellBadSl = auditSignal({ ...pro, direction: 'SELL', entry_price: 4120, stop_loss: 4119, take_profits: [4114] }, LIVE);
    expect(sellBadSl.flags).toContainEqual(expect.objectContaining({ code: 'INVERTED_LEVELS', severity: 'critical', penalty: 50 }));

    const sellBadTp = auditSignal({ ...pro, direction: 'SELL', entry_price: 4120, stop_loss: 4122, take_profits: [4121] }, LIVE);
    expect(sellBadTp.flags).toContainEqual(expect.objectContaining({ code: 'INVERTED_LEVELS', severity: 'critical', penalty: 50 }));
  });

  it('applies stale-entry penalty only beyond 15.00 USD (1,500 points), and skips it without a live price', () => {
    expect(auditSignal(pro, 4135).flags.map((f) => f.code)).toEqual([]);
    const stale = auditSignal(pro, 4135.01);
    expect(stale.flags).toContainEqual(expect.objectContaining({ code: 'STALE_ENTRY', severity: 'warning', penalty: 25 }));
    expect(stale.metrics.livePriceDeviation).toBe(-15.01);
    expect(stale.metrics.livePriceDeviationPoints).toBe(1501);

    const noLive = auditSignal(pro, null);
    expect(noLive.metrics.livePriceDeviation).toBeNull();
    expect(noLive.metrics.livePriceDeviationPoints).toBeNull();
    expect(noLive.verdict).toBe('PROFESSIONAL_SETUP');
    expect(noLive.credibilityScore).toBe(100);
  });

  it('caps hype phrase deductions at -30 and applies -45 for pure advertisements', () => {
    const hypeOnly = auditSignal(
      {
        ...pro,
        hype_phrases: ['100%', 'guaranteed', 'zero risk', 'دبل حسابك', 'بدون انعكاس'],
      },
      LIVE,
    );
    const totalHypePenalty = hypeOnly.flags.filter((f) => f.code === 'HYPE_PHRASE').reduce((s, f) => s + f.penalty, 0);
    expect(totalHypePenalty).toBe(30);
    expect(hypeOnly.credibilityScore).toBe(70);
    expect(hypeOnly.verdict).toBe('HIGH_RISK_CAUTION');

    const pureAd = auditSignal(
      extractSignal('VIP GOLD SIGNALS 100% guaranteed! دبل حسابك zero risk. اشترك الآن'),
      LIVE,
    );
    expect(pureAd.flags).toContainEqual(expect.objectContaining({ code: 'PURE_ADVERTISEMENT', severity: 'critical', penalty: 45 }));
    expect(pureAd.credibilityScore).toBe(0);
    expect(pureAd.verdict).toBe('LIKELY_BS_TRAP');
  });

  it('normalizes gold aliases to XAUUSD', () => {
    expect(normalizeSignalSymbol('Gold')).toBe('XAUUSD');
    expect(normalizeSignalSymbol('XAU/USD')).toBe('XAUUSD');
    expect(normalizeSignalSymbol('الذهب')).toBe('XAUUSD');
    expect(normalizeSignalSymbol('ذهب')).toBe('XAUUSD');
    expect(normalizeSignalSymbol('EUR/USD')).toBe('EURUSD');
    expect(normalizeSignalSymbol(null)).toBeNull();
  });

  it('builds grounded EN and AR explanations referencing only computed metrics and rules', () => {
    const a = auditSignal(extractSignal('GOLD SELL 4125 TP 4123.5 SL 4133'), LIVE);
    expect(a.explanation.en).toContain('credibility score 45 out of 100');
    expect(a.explanation.en).toContain('Stop loss 800 points, first target 150 points, risk-to-reward 1 : 0.19');
    expect(a.explanation.en).toContain('Educational risk analysis only, not financial advice.');
    expect(a.explanation.ar).toContain('درجة المصداقية 45 من 100');
    expect(a.explanation.ar).toContain('800 نقطة');
    expect(a.explanation.ar).toContain('1 : 0.19');

    const allowed = new Set(['45', '100', '800', '150', '0.19', '1', '1.00', '8.00', '500', '35', '20']);
    for (const n of a.explanation.en.match(/\d[\d,.]*\d|\d/g) ?? []) expect(allowed.has(n)).toBe(true);
  });

  it('builds 4 quick-test presets around the live price with the intended verdicts', () => {
    const s = samplePresets(4123.4);
    const audit = (t: string) => auditSignal(extractSignal(t), 4123.4);
    expect(audit(s.pro.text).verdict).toBe('PROFESSIONAL_SETUP');
    expect(audit(s.pro.text).credibilityScore).toBeGreaterThanOrEqual(85);
    expect(audit(s.pro.text).metrics.riskRewardFormatted).toBe('1 : 3.00');

    expect(audit(s.slTrap.text).verdict).toBe('LIKELY_BS_TRAP');
    expect(audit(s.slTrap.text).metrics.slPoints).toBe(800);
    expect(audit(s.slTrap.text).metrics.tp1Points).toBe(15);

    expect(audit(s.noStop.text).verdict).toBe('LIKELY_BS_TRAP');
    expect(audit(s.vipAd.text).verdict).toBe('LIKELY_BS_TRAP');
  });
});

describe('signal detector: Zod schema and model grounding checks', () => {
  const message = 'XAU/USD SELL 4125\nTP 4123.5\nSL 4133 sure shot';
  const goodRaw = {
    symbol: 'XAU/USD',
    direction: 'SELL' as const,
    entry_price: 4125,
    entry_zone: null,
    stop_loss: 4133,
    take_profits: [4123.5],
    has_open_or_trailing_sl: false,
    hype_phrases: ['sure shot'],
    is_pure_advertisement: false,
  };
  const goodNormalized: ExtractedSignal = { ...goodRaw, symbol: 'XAUUSD' };

  it('validates schema and normalizes gold symbols to XAUUSD (with or without code fence)', () => {
    expect(SignalExtractionSchema).toBe(ExtractedSignalSchema);
    expect(parseModelReply(JSON.stringify(goodRaw), message)).toEqual({ ok: true, extraction: goodNormalized });
    expect(parseModelReply('Here is the JSON:\n```json\n' + JSON.stringify({ ...goodRaw, symbol: 'الذهب' }, null, 2) + '\n```', message)).toEqual({
      ok: true,
      extraction: goodNormalized,
    });
  });

  it('rejects a hallucinated price', () => {
    const r = parseModelReply(JSON.stringify({ ...goodRaw, take_profits: [4123.5, 4095] }), message);
    expect(r).toEqual({ ok: false, reason: 'The model returned values that are not in the message: 4095.' });
  });

  it('rejects an invented hype phrase', () => {
    const r = parseModelReply(JSON.stringify({ ...goodRaw, hype_phrases: ['guaranteed'] }), message);
    expect(r.ok).toBe(false);
  });

  it('rejects replies that fail Zod schema or are not JSON', () => {
    expect(parseModelReply(JSON.stringify({ ...goodRaw, direction: 'LONG' }), message)).toMatchObject({ ok: false });
    expect(parseModelReply(JSON.stringify({ ...goodRaw, stop_loss: '4133' }), message)).toMatchObject({ ok: false });
    expect(parseModelReply('I cannot help with that.', message)).toEqual({ ok: false, reason: 'The model did not return a JSON object.' });
    expect(parseModelReply('{"symbol": ', message)).toMatchObject({ ok: false });
  });
});
