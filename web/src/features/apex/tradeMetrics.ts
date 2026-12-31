import type { ApexSetup, ApexShapFactor, ApexTpChoice } from '@/domain/apex';
import { formatNumber } from '@/lib/format';
import { strategyTitle, type UiLang } from './apexText';

export type EntryStatus = 'near' | 'extended' | 'better';

export interface LiveTradeMetrics {
  livePrice: number | null;
  riskUnit: number | null;
  slDistUsd: number | null;
  slDistPct: number | null;
  floatingR: number | null;
  floatingUsd: number | null;
  entryDriftUsd: number | null;
  entryDriftR: number | null;
  entryStatus: EntryStatus | null;
  slMoved: boolean;
  lockedR: number | null;
  isRiskFree: boolean;
  tp1Price: number | null;
  tp1R: number | null;
  tp2Price: number | null;
  tp2R: number | null;
  tp1ProfitUsd: number | null;
  tp2ProfitUsd: number | null;
  /** Progress bar positions (0–100) from current stop to furthest target. */
  progress: {
    entryPct: number;
    currentPct: number | null;
    tp1Pct: number;
    tp2Pct: number | null;
  } | null;
}

export interface PortfolioExposure {
  total: number;
  buys: number;
  sells: number;
  pricedCount: number;
  totalFloatingR: number;
  totalFloatingUsd: number | null;
  remainingRiskUsd: number | null;
  remainingRiskPct: number | null;
  riskFreeCount: number;
}

/** Human-readable fallback labels for market factors so raw feature identifiers never leak to users. */
const CLEAN_FACTOR_LABELS: Record<string, readonly [en: string, ar: string]> = {
  trend: ['Higher-timeframe trend', 'اتجاه الإطار الزمني الأكبر'],
  momentum: ['Short-term momentum', 'الزخم قصير المدى'],
  volatility: ['Current market volatility', 'تقلب السوق الحالي'],
  atr: ['Daily price range', 'نطاق الحركة اليومي'],
  spread: ['Execution spread condition', 'حالة السبريد الحالية'],
  volume: ['Trading activity', 'نشاط حجم التداول'],
  session: ['Active trading session', 'الجلسة النشطة حالياً'],
  vwap: ['Position relative to VWAP', 'موقع السعر بالنسبة لمتوسط VWAP'],
  rsi: ['Momentum balance', 'توازن الزخم'],
  ema: ['Moving average structure', 'بنية المتوسطات المتحركة'],
  breakout: ['Level breakout strength', 'قوة اختراق المستوى'],
  range: ['Recent price range', 'نطاق الحركة الأخير'],
  silver: ['Precious metals alignment', 'تناغم المعادن الثمينة'],
  dxy: ['US dollar pressure', 'ضغط الدولار الأمريكي'],
  usd: ['US dollar context', 'سياق الدولار الأمريكي'],
};

/** Return a clean human-readable factor label, or null if the factor only carries an unmapped internal code. */
export function cleanFactorLabel(factor: ApexShapFactor, lang: UiLang): string | null {
  const preferred = lang === 'ar' ? factor.label_ar : factor.label_en;
  const fallback = lang === 'ar' ? factor.label_en : factor.label_ar;
  const direct = (preferred ?? fallback)?.trim();
  if (direct && !/^[a-z0-9]+_[a-z0-9_]+$/i.test(direct)) return direct;

  const key = factor.feature.toLowerCase();
  for (const [token, pair] of Object.entries(CLEAN_FACTOR_LABELS)) {
    if (key.includes(token)) return lang === 'ar' ? pair[1] : pair[0];
  }
  return null;
}

const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));

/** Compute live floating R/USD, entry drift, stop protection, and price progress bar geometry. */
export function computeLiveTradeMetrics(
  setup: ApexSetup,
  livePrice: number | null,
  tpChoice?: ApexTpChoice,
): LiveTradeMetrics {
  const entry = setup.entry_price;
  const initialSl = setup.initial_sl;
  const currentSl = setup.current_sl ?? initialSl;
  const dirSign = setup.direction === 'sell' ? -1 : 1;

  const derivedRiskUnit =
    setup.sl_dist != null && setup.sl_dist > 0
      ? setup.sl_dist
      : entry != null && initialSl != null && Math.abs(entry - initialSl) > 0
        ? Math.abs(entry - initialSl)
        : entry != null && currentSl != null && Math.abs(entry - currentSl) > 0
          ? Math.abs(entry - currentSl)
          : null;

  const choice = tpChoice ?? setup.personal_plan?.recommended_tp_choice ?? setup.multi_tp?.official_choice ?? 'balanced';
  const tpOpt = setup.multi_tp?.options?.[choice] ?? null;
  const tp1Price = tpOpt?.tp1_price ?? setup.partial_tp1_price ?? setup.tp_price ?? null;
  const tp1R =
    tpOpt?.tp1_r ??
    (tp1Price != null && entry != null && derivedRiskUnit ? ((tp1Price - entry) * dirSign) / derivedRiskUnit : null);
  const tp2Price = tpOpt?.tp2_price ?? (setup.tp_price != null && setup.tp_price !== tp1Price ? setup.tp_price : null);
  const tp2R =
    tpOpt?.tp2_r ??
    (tp2Price != null && entry != null && derivedRiskUnit ? ((tp2Price - entry) * dirSign) / derivedRiskUnit : null);

  const riskUsd = setup.personal_plan?.effective_risk_usd ?? null;
  const tp1ProfitUsd = riskUsd != null && tp1R != null ? riskUsd * tp1R : null;
  const tp2ProfitUsd = riskUsd != null && tp2R != null ? riskUsd * tp2R : null;

  const slDistUsd = entry != null && currentSl != null ? Math.abs(entry - currentSl) : derivedRiskUnit;
  const slDistPct =
    setup.personal_plan?.sl_pct_price ?? (slDistUsd != null && entry != null && entry > 0 ? (slDistUsd / entry) * 100 : null);

  const slMoved = initialSl != null && currentSl != null && Math.abs(currentSl - initialSl) > 0.05;
  const lockedR =
    slMoved && entry != null && currentSl != null && derivedRiskUnit
      ? ((currentSl - entry) * dirSign) / derivedRiskUnit
      : null;
  const isRiskFree = setup.state === 'partial_be' || (lockedR !== null && lockedR >= -0.02);

  let floatingR: number | null = null;
  let floatingUsd: number | null = null;
  let entryDriftUsd: number | null = null;
  let entryDriftR: number | null = null;
  let entryStatus: EntryStatus | null = null;

  if (livePrice != null && Number.isFinite(livePrice) && entry != null && derivedRiskUnit) {
    entryDriftUsd = (livePrice - entry) * dirSign;
    entryDriftR = entryDriftUsd / derivedRiskUnit;
    floatingR = entryDriftR;
    floatingUsd = riskUsd != null ? floatingR * riskUsd : null;

    if (setup.state === 'signalled' || setup.state === 'open') {
      if (entryDriftR > 0.35) entryStatus = 'extended';
      else if (entryDriftR < -0.15) entryStatus = 'better';
      else entryStatus = 'near';
    }
  }

  let progress: LiveTradeMetrics['progress'] = null;
  const anchorLow = initialSl ?? currentSl;
  const anchorHigh = tp2Price ?? tp1Price;
  if (entry != null && anchorLow != null && anchorHigh != null) {
    const lo = (anchorLow - entry) * dirSign;
    const hi = (anchorHigh - entry) * dirSign;
    const span = hi - lo;
    if (span > 0.01) {
      const toPct = (p: number) => clamp((((p - entry) * dirSign - lo) / span) * 100, 0, 100);
      progress = {
        entryPct: toPct(entry),
        currentPct: livePrice != null && Number.isFinite(livePrice) ? toPct(livePrice) : null,
        tp1Pct: tp1Price != null ? toPct(tp1Price) : 100,
        tp2Pct: tp2Price != null ? toPct(tp2Price) : null,
      };
    }
  }

  return {
    livePrice,
    riskUnit: derivedRiskUnit,
    slDistUsd,
    slDistPct,
    floatingR,
    floatingUsd,
    entryDriftUsd,
    entryDriftR,
    entryStatus,
    slMoved,
    lockedR,
    isRiskFree,
    tp1Price,
    tp1R,
    tp2Price,
    tp2R,
    tp1ProfitUsd,
    tp2ProfitUsd,
    progress,
  };
}

/** Aggregate live exposure across all currently open unlocked trades. */
export function computePortfolioExposure(
  setups: readonly ApexSetup[],
  priceOf: (symbol: string) => number | null,
): PortfolioExposure {
  let buys = 0;
  let sells = 0;
  let pricedCount = 0;
  let totalFloatingR = 0;
  let totalFloatingUsd = 0;
  let hasUsd = false;
  let remainingRiskUsd = 0;
  let remainingRiskPct = 0;
  let hasRisk = false;
  let riskFreeCount = 0;

  for (const s of setups) {
    if (s.direction === 'sell') sells += 1;
    else buys += 1;
    if (s.locked) continue;

    const m = computeLiveTradeMetrics(s, priceOf(s.symbol));
    if (m.floatingR != null) {
      totalFloatingR += m.floatingR;
      pricedCount += 1;
    }
    if (m.floatingUsd != null) {
      totalFloatingUsd += m.floatingUsd;
      hasUsd = true;
    }
    if (m.isRiskFree) {
      riskFreeCount += 1;
    } else if (s.personal_plan) {
      remainingRiskUsd += s.personal_plan.effective_risk_usd;
      remainingRiskPct += s.personal_plan.effective_risk_pct;
      hasRisk = true;
    }
  }

  return {
    total: setups.length,
    buys,
    sells,
    pricedCount,
    totalFloatingR,
    totalFloatingUsd: hasUsd ? totalFloatingUsd : null,
    remainingRiskUsd: hasRisk ? remainingRiskUsd : riskFreeCount > 0 ? 0 : null,
    remainingRiskPct: hasRisk ? remainingRiskPct : riskFreeCount > 0 ? 0 : null,
    riskFreeCount,
  };
}

/** Build a clean, copy-ready summary of trade levels for manual MT5 entry. */
export function formatMt5CopyText(setup: ApexSetup, tpChoice: ApexTpChoice, lang: UiLang): string {
  const m = computeLiveTradeMetrics(setup, null, tpChoice);
  const side = setup.direction === 'sell' ? (lang === 'ar' ? 'بيع (SELL)' : 'SELL') : lang === 'ar' ? 'شراء (BUY)' : 'BUY';
  const lines = [
    `${setup.symbol} · ${side} · ${strategyTitle(setup.pillar, lang)}`,
    `${lang === 'ar' ? 'الدخول' : 'Entry'}: ${setup.entry_price != null ? formatNumber(setup.entry_price, 2) : '—'}`,
    `${lang === 'ar' ? 'الوقف' : 'SL'}: ${setup.current_sl != null ? formatNumber(setup.current_sl, 2) : '—'}`,
  ];
  if (m.tp1Price != null) {
    lines.push(`${lang === 'ar' ? 'الهدف الأول' : 'TP1'}: ${formatNumber(m.tp1Price, 2)}`);
  }
  if (m.tp2Price != null) {
    lines.push(`${lang === 'ar' ? 'الهدف الثاني' : 'TP2'}: ${formatNumber(m.tp2Price, 2)}`);
  }
  if (setup.personal_plan) {
    lines.push(
      `${lang === 'ar' ? 'الحجم المقترح' : 'Lots'}: ${formatNumber(setup.personal_plan.recommended_lots, 2)} (${formatNumber(setup.personal_plan.effective_risk_pct, 2)}%)`,
    );
  }
  return lines.join('\n');
}

/** Compute cumulative R points and max drawdown in R from closed setups (oldest to newest). */
export function computeClosedCurve(items: readonly ApexSetup[]): {
  points: { time: number; value: number }[];
  maxDrawdownR: number;
} {
  const sorted = [...items]
    .filter((t): t is ApexSetup & { closed_at: string; realized_r: number } => Boolean(t.closed_at) && t.realized_r != null)
    .sort((a, b) => Date.parse(a.closed_at) - Date.parse(b.closed_at));

  let cum = 0;
  let peak = 0;
  let maxDd = 0;
  const points: { time: number; value: number }[] = [];

  for (const t of sorted) {
    cum += t.realized_r;
    if (cum > peak) peak = cum;
    const dd = peak - cum;
    if (dd > maxDd) maxDd = dd;
    const sec = Math.floor(Date.parse(t.closed_at) / 1000);
    // Avoid colliding identical timestamps on Lightweight Charts line series.
    const prevTime = points[points.length - 1]?.time;
    const time = prevTime != null && sec <= prevTime ? prevTime + 60 : sec;
    points.push({ time, value: Number(cum.toFixed(2)) });
  }

  return { points, maxDrawdownR: Number(maxDd.toFixed(2)) };
}
