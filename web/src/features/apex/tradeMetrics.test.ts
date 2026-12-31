import { describe, expect, it } from 'vitest';
import type { ApexSetup } from '@/domain/apex';
import {
  cleanFactorLabel,
  computeClosedCurve,
  computeLiveTradeMetrics,
  computePortfolioExposure,
  formatMt5CopyText,
} from './tradeMetrics';

const baseSetup = (over: Partial<ApexSetup> = {}): ApexSetup => ({
  advisory: '',
  setup_id: 's1',
  symbol: 'XAUUSD',
  pillar: 'P03_Round50_AI',
  pillar_title_en: null,
  pillar_title_ar: null,
  magic: null,
  direction: 'buy',
  state: 'open',
  locked: false,
  entry_price: 3600,
  initial_sl: 3580,
  current_sl: 3580,
  sl_dist: 20,
  tp_price: 3640,
  partial_tp1_price: 3624,
  multi_tp: {
    symbol: 'XAUUSD',
    direction: 'buy',
    entry_price: 3600,
    sl_price: 3580,
    sl_dist: 20,
    official_choice: 'balanced',
    options: {
      conservative: { choice: 'conservative', label_en: 'Conservative', label_ar: 'محافظة', tp1_price: 3620, tp1_r: 1.0 },
      balanced: { choice: 'balanced', label_en: 'Balanced', label_ar: 'متوازنة', tp1_price: 3624, tp1_r: 1.2, tp2_price: 3648, tp2_r: 2.4, partial_close_pct: 30 },
      runner: { choice: 'runner', label_en: 'Runner', label_ar: 'طويلة النفس', tp1_price: 3630, tp1_r: 1.5, tp2_price: 3670, tp2_r: 3.5 },
    },
  },
  percentile_score: 0.85,
  threshold: 0.45,
  conviction_mult: 1,
  sl_taper_applied: false,
  shap_why: null,
  explanation_ar: null,
  explanation_en: null,
  context: {},
  updates: [],
  realized_r: null,
  net_pnl_usd: null,
  slippage_pts: null,
  exit_price: null,
  exit_reason: null,
  opened_at: '2026-12-30T10:00:00Z',
  closed_at: null,
  created_at: '2026-12-30T10:00:00Z',
  updated_at: '2026-12-30T10:00:00Z',
  personal_plan: {
    fit_score: 88,
    fit_grade: 'excellent',
    recommended_lots: 0.05,
    effective_risk_usd: 100,
    effective_risk_pct: 1.0,
    sl_dist: 20,
    sl_pct_price: 0.56,
    is_micro_account: false,
    micro_graduation_pct: 100,
    sl_taper_applied: false,
    sl_taper_mult: 1,
    margin_required_usd: 180,
    margin_ok: true,
    recommended_tp_choice: 'balanced',
    warnings_ar: [],
    warnings_en: [],
    reasons_ar: [],
    reasons_en: [],
  },
  ...over,
});

describe('computeLiveTradeMetrics', () => {
  it('computes floating R, floating USD, entry status, and progress bar for a live buy trade', () => {
    const m = computeLiveTradeMetrics(baseSetup(), 3612);
    expect(m.floatingR).toBeCloseTo(0.6);
    expect(m.floatingUsd).toBeCloseTo(60);
    expect(m.entryStatus).toBe('extended');
    expect(m.tp1Price).toBe(3624);
    expect(m.tp2Price).toBe(3648);
    expect(m.tp1ProfitUsd).toBeCloseTo(120);
    expect(m.isRiskFree).toBe(false);
    expect(m.progress).not.toBeNull();
    expect(m.progress!.currentPct).toBeGreaterThan(m.progress!.entryPct);
  });

  it('marks trade risk-free when stop moved to break-even or beyond', () => {
    const m = computeLiveTradeMetrics(baseSetup({ state: 'trailing', current_sl: 3610 }), 3630);
    expect(m.slMoved).toBe(true);
    expect(m.lockedR).toBeCloseTo(0.5);
    expect(m.isRiskFree).toBe(true);
  });

  it('handles sell trades with inverted price direction', () => {
    const sell = baseSetup({
      direction: 'sell',
      entry_price: 3600,
      initial_sl: 3620,
      current_sl: 3620,
      sl_dist: 20,
      multi_tp: null,
      partial_tp1_price: 3576,
      tp_price: 3560,
    });
    const m = computeLiveTradeMetrics(sell, 3590);
    expect(m.floatingR).toBeCloseTo(0.5);
    expect(m.floatingUsd).toBeCloseTo(50);
  });
});

describe('computePortfolioExposure', () => {
  it('excludes risk-free break-even trades from remaining downside exposure', () => {
    const open1 = baseSetup({ setup_id: 'a', direction: 'buy', state: 'open' });
    const open2 = baseSetup({ setup_id: 'b', direction: 'sell', state: 'partial_be', entry_price: 3620, initial_sl: 3640, current_sl: 3620 });
    const exp = computePortfolioExposure([open1, open2], () => 3610);
    expect(exp.total).toBe(2);
    expect(exp.buys).toBe(1);
    expect(exp.sells).toBe(1);
    expect(exp.riskFreeCount).toBe(1);
    expect(exp.remainingRiskUsd).toBeCloseTo(100);
    expect(exp.remainingRiskPct).toBeCloseTo(1.0);
    expect(exp.totalFloatingR).toBeCloseTo(1.0);
  });
});

describe('cleanFactorLabel', () => {
  it('uses clean human labels and hides raw unmapped internal feature codes', () => {
    expect(cleanFactorLabel({ feature: 'ret_15m', label_ar: 'الزخم قصير المدى', contribution: 0.2 }, 'ar')).toBe('الزخم قصير المدى');
    expect(cleanFactorLabel({ feature: 'ema_20_50_slope', contribution: 0.1 }, 'ar')).toBe('بنية المتوسطات المتحركة');
    expect(cleanFactorLabel({ feature: 'xyz_internal_gate_44', contribution: 0.3 }, 'ar')).toBeNull();
  });
});

describe('formatMt5CopyText & computeClosedCurve', () => {
  it('formats MT5 copy text with clean strategy title and levels', () => {
    const txt = formatMt5CopyText(baseSetup(), 'balanced', 'ar');
    expect(txt).toContain('XAUUSD');
    expect(txt).toContain('3,600.00');
    expect(txt).toContain('3,580.00');
    expect(txt).toContain('3,624.00');
    expect(txt).not.toContain('P03_Round50_AI');
  });

  it('computes cumulative R curve and max drawdown in chronological order', () => {
    const closed = [
      baseSetup({ setup_id: 'c3', closed_at: '2026-12-30T14:00:00Z', realized_r: 2.0 }),
      baseSetup({ setup_id: 'c1', closed_at: '2026-12-30T10:00:00Z', realized_r: 1.5 }),
      baseSetup({ setup_id: 'c2', closed_at: '2026-12-30T12:00:00Z', realized_r: -1.0 }),
    ];
    const curve = computeClosedCurve(closed);
    expect(curve.points.map((p) => p.value)).toEqual([1.5, 0.5, 2.5]);
    expect(curve.maxDrawdownR).toBe(1.0);
  });
});
