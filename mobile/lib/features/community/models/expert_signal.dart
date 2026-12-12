import 'package:flutter/foundation.dart';

import '../../../core/widgets/direction_badge.dart';

/// هدف بخطة الخبير (`targets[]`: السعر، R، نسبة الإغلاق)
@immutable
final class ExpertSignalTarget {
  const ExpertSignalTarget({required this.price, this.r, this.closePct});

  final double price;
  final double? r;

  /// كم % من الصفقة بيتسكّر عند الهدف (0–100)
  final double? closePct;
}

/// خطة الخبير للإشارة (`plan`، docs/risk-management.md "Trade plans"). كل رقم من
/// الخادم كما هو، ما في شي محسوب بالتطبيق.
@immutable
final class ExpertSignalPlan {
  const ExpertSignalPlan({this.entry, this.stop, this.targets = const [], this.riskAmount, this.riskPct});

  /// `entry_ref` (إغلاق شمعة الإشارة)
  final double? entry;
  final double? stop;
  final List<ExpertSignalTarget> targets;

  /// `risk_amount` (بعملة حساب الخبير) و `risk_pct` (% من حسابه)
  final double? riskAmount;
  final double? riskPct;

  bool get isEmpty => entry == null && stop == null && targets.isEmpty && riskAmount == null && riskPct == null;
}

/// قوة الإشارة (`strength` 0–1 من استراتيجية الخبير): **مش احتمال** ولا نسبة
/// نجاح، فبتنعرض كلمة + شريط بس، ولا مرة رقم أو %.
enum ExpertSignalStrength {
  weak,
  moderate,
  strong;

  static ExpertSignalStrength? fromValue(double? value) {
    if (value == null || value.isNaN || value < 0) return null;
    if (value < 1 / 3) return ExpertSignalStrength.weak;
    if (value < 2 / 3) return ExpertSignalStrength.moderate;
    return ExpertSignalStrength.strong;
  }
}

/// إشارة من استراتيجيات الخبير العامة (`GET /experts/{id}/signals`). عمل الخبير
/// نفسه: ولا مرة بتنخلط مع إشارات نموذج الـ AI (Signals) أو مزوّديها.
@immutable
final class ExpertSignal {
  const ExpertSignal({
    required this.id,
    required this.symbol,
    required this.direction,
    required this.price,
    required this.time,
    this.timeframe,
    this.strategyName,
    this.strength,
    this.reason = '',
    this.plan,
  });

  final String id;

  /// `instrument.symbol` كما هو (الاسم من الكتالوج إذا معروف)
  final String symbol;

  /// `side` buy / sell → Long / Short (سهم + كلمة)
  final SignalDirection direction;
  final double price;

  /// `bar_time`
  final DateTime time;
  final String? timeframe;
  final String? strategyName;
  final ExpertSignalStrength? strength;

  /// `reason` نص الخادم كما هو
  final String reason;

  /// null = ما في خطة محسوبة
  final ExpertSignalPlan? plan;
}
