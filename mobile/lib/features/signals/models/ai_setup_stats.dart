import 'dart:math' as math;

import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-AI-STATS: "AI performance" من `GET /predictions/stats` (كل النتائج
// المحلولة عالخادم، مش بس الصفحة المحمّلة). العقد (VERIFIED:
// backend/app/schemas/predictions.py `PredictionStats`، docs/predictions.md §4–5):
// total, resolved, open, hit_rate (tp / (tp + sl)، null بلا ولا وحدة)،
// tp_hit_count, sl_hit_count, expired_count, excluded_count, mean_realized_r, ...
//
// الخادم ما بيبعت حدّ Wilson بالـ stats (موجود بس بـ /recommendations): التطبيق
// بيحسبه من أعداد الخادم نفسها (tp من tp + sl، z = 1.96، نفس معادلة
// recommendation_service.wilson_lower). إذا الخادم بعت `hit_rate_lower` يومًا
// بيربح هو. (Backend ask بالـ PR.)
// ═══════════════════════════════════════════════════════════

/// الفترة: بتغيّر `from` بس (`to` = الآن)
enum AiStatsPeriod {
  days30(30),
  days90(90),
  all(null);

  const AiStatsPeriod(this.days);

  /// null = كل التاريخ (بلا `from`)
  final int? days;

  /// `from` لهالفترة بالنسبة لـ [now] (UTC)
  DateTime? fromAt(DateTime now) => days == null ? null : now.toUtc().subtract(Duration(days: days!));
}

/// z لثقة 95%
const double kWilsonZ95 = 1.96;

/// الحدّ الأدنى لمجال Wilson لـ [hits] من [n] (0..1)؛ null لما n = 0
double? wilsonLowerBound(int hits, int n, {double z = kWilsonZ95}) {
  if (n <= 0) return null;
  final p = hits / n;
  final z2 = z * z;
  final centre = p + z2 / (2 * n);
  final margin = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n));
  return math.max(0, (centre - margin) / (1 + z2 / n));
}

@immutable
final class AiSetupStats {
  const AiSetupStats({
    required this.total,
    required this.resolved,
    required this.open,
    required this.targetHits,
    required this.stopHits,
    required this.expired,
    this.excluded = 0,
    this.hitRate,
    this.hitRateLower,
    this.averageR,
  });

  /// أقل من هيك نتائج محسومة (هدف + وقف) = "Small sample"
  static const int smallSample = 10;

  /// open + resolved (بلا فجوات البيانات)
  final int total;
  final int resolved;
  final int open;
  final int targetHits;
  final int stopHits;
  final int expired;

  /// انحلّت فوق فجوة بيانات (مش محسوبة)
  final int excluded;

  /// tp / (tp + sl) من الخادم (0..1)؛ null = ولا وحدة محسومة
  final double? hitRate;

  /// حدّ Wilson الأدنى بثقة 95% (0..1)؛ null = ولا وحدة محسومة
  final double? hitRateLower;

  /// متوسط R المحقّق (`mean_realized_r`)؛ null = ولا وحدة
  final double? averageR;

  /// العدد يلي وراه نسبة الإصابة (هدف + وقف)
  int get decided => targetHits + stopHits;

  bool get isEmpty => total == 0;

  /// قاعدة "Small sample": العدد من الخادم (المحسومة، مش الصفحة المحمّلة)
  bool get isSmallSample => decided < smallSample;

  /// `PredictionStats` → null إذا الأعداد الأساسية ناقصة
  static AiSetupStats? fromJson(Json json) {
    final total = json.integer('total');
    final resolved = json.integer('resolved');
    final tp = json.integer('tp_hit_count');
    final sl = json.integer('sl_hit_count');
    if (total == null || resolved == null || tp == null || sl == null || total < 0 || tp < 0 || sl < 0) return null;
    final rate = json.number('hit_rate');
    final serverLower = json.number('hit_rate_lower');
    return AiSetupStats(
      total: total,
      resolved: resolved,
      open: json.integer('open') ?? math.max(0, total - resolved),
      targetHits: tp,
      stopHits: sl,
      expired: json.integer('expired_count') ?? 0,
      excluded: json.integer('excluded_count') ?? 0,
      hitRate: rate == null ? (tp + sl == 0 ? null : tp / (tp + sl)) : rate.clamp(0.0, 1.0),
      hitRateLower: serverLower?.clamp(0.0, 1.0) ?? wilsonLowerBound(tp, tp + sl),
      averageR: json.number('mean_realized_r'),
    );
  }
}
