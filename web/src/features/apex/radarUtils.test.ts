import { describe, expect, it } from 'vitest';
import { cleanRadarCondition, nearMissPrice, nearMissSignedDistance } from './radarUtils';

describe('radarUtils', () => {
  it('resolves trigger price from either trigger_price or VPS trigger_level', () => {
    expect(nearMissPrice({ trigger_level: 3600 })).toBe(3600);
    expect(nearMissPrice({ trigger_price: 3550, trigger_level: 3600 })).toBe(3550);
    expect(nearMissPrice({})).toBeNull();
  });

  it('computes signed distance so sell levels below price are negative (below price)', () => {
    expect(nearMissSignedDistance({ pillar: 'P03_Round50_AI', direction: 'buy', trigger_level: 3600, distance_usd: 16.59 }, 3583.41)).toBeCloseTo(16.59);
    expect(nearMissSignedDistance({ pillar: 'P03_Round50_AI', direction: 'sell', trigger_level: 3550, distance_usd: 33.41 }, 3583.41)).toBeCloseTo(-33.41);
    expect(nearMissSignedDistance({ pillar: 'P15_VWAPRec_AI', direction: 'sell', trigger_level: 3557.36, distance_usd: 26.05 }, 3583.41)).toBeCloseTo(-26.05);
    // Fallback when trigger is absent still respects direction sign.
    expect(nearMissSignedDistance({ pillar: 'P03_Round50_AI', direction: 'sell', distance_usd: 20 }, null)).toBe(-20);
  });

  it('sanitizes legacy VPS internal-threshold phrasing while keeping clean objective text', () => {
    const legacyAr = 'اختراق مستوى $3600.00 النفسي مع درجة ذكاء >= 45%';
    const cleaned = cleanRadarCondition(legacyAr, 'ar', 'P03_Round50_AI', 'buy', 3600);
    expect(cleaned).not.toMatch(/درجة ذكاء|45%|إجماع|VG28/);
    expect(cleaned).toContain('3,600.00');

    const legacyVwap = 'استعادة شمعة M5 لمستوى ($3557.36) VWAP مع اتجاه H4 وإجماع >= 70%';
    const cleanedVwap = cleanRadarCondition(legacyVwap, 'ar', 'P15_VWAPRec_AI', 'sell', 3557.36);
    expect(cleanedVwap).not.toMatch(/إجماع|70%/);
    expect(cleanedVwap).toContain('VWAP');

    const alreadyClean = 'اقتراب من المستوى النفسي الدائري ($3600.00)؛ تجاوزه بثبات يعكس زخماً صاعداً';
    expect(cleanRadarCondition(alreadyClean, 'ar', 'P03_Round50_AI', 'buy', 3600)).toBe(alreadyClean);
  });
});
