import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';
import 'risk_profile.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-16: قوالب المخاطرة من `GET /risk/schema` (docs/risk-management.md
// "Profiles, templates, overrides"). القيم كلها من الخادم؛ التطبيق بيترجم
// الأسماء بس. حقل ناقص بالقالب (مثلًا حدّ الخسارة اليومية) = نفس الافتراضي يلي
// الخادم بيحسب فيه حجم الـ AI setups (`AI_DEFAULT_*` = [RiskProfile.fallbackDailyPct]).
// ═══════════════════════════════════════════════════════════

/// قاعدة الوقف للعرض (`stop`)
sealed class RiskStopRule {
  const RiskStopRule();

  static RiskStopRule? fromConfig(Object? raw) {
    if (raw is! Map) return const RiskStopNone();
    double? n(Object? v) => v is num && v.isFinite ? v.toDouble() : null;
    return switch (raw['type']) {
      'percent' when n(raw['value']) != null => RiskStopPercent(n(raw['value'])!),
      'atr' when n(raw['length']) != null && n(raw['multiplier']) != null =>
        RiskStopAtr(length: n(raw['length'])!.round(), multiplier: n(raw['multiplier'])!),
      'swing' when n(raw['lookback']) != null => RiskStopSwing(n(raw['lookback'])!.round()),
      _ => null,
    };
  }
}

final class RiskStopNone extends RiskStopRule {
  const RiskStopNone();
}

final class RiskStopPercent extends RiskStopRule {
  const RiskStopPercent(this.pct);
  final double pct;
}

final class RiskStopAtr extends RiskStopRule {
  const RiskStopAtr({required this.length, required this.multiplier});
  final int length;
  final double multiplier;
}

final class RiskStopSwing extends RiskStopRule {
  const RiskStopSwing(this.lookback);
  final int lookback;
}

/// قالب واحد: اسمه بالعقد (`conservative` …) والقواعد المطبّعة كاملة
@immutable
final class RiskTemplate {
  const RiskTemplate({required this.name, required this.config});

  final String name;
  final Map<String, Object?> config;

  Map<String, Object?>? get _sizing => _map(config['sizing']);
  Map<String, Object?>? get _guards => _map(config['guards']);

  /// `sizing.risk_pct` بوضع `risk` (وإلا افتراضي الخادم للـ AI setups)
  double get riskPerTradePct =>
      (_sizing?['mode'] == 'risk' ? _positive(_sizing?['risk_pct']) : null) ?? RiskProfile.fallbackRiskPct;

  double get dailyLossLimitPct => _positive(_guards?['max_daily_loss_pct']) ?? RiskProfile.fallbackDailyPct;

  double get maxDrawdownPct => _positive(_guards?['max_drawdown_pct']) ?? RiskProfile.fallbackDrawdownPct;

  /// null = قاعدة ما بيعرفها التطبيق (ما منعرض سطر الوقف)
  RiskStopRule? get stop => RiskStopRule.fromConfig(config['stop']);

  static Map<String, Object?>? _map(Object? value) => value is Map ? Map<String, Object?>.from(value) : null;

  static double? _positive(Object? value) => value is num && value > 0 && value.isFinite ? value.toDouble() : null;
}

/// `RiskSchema` (الـ JSON Schema نفسه مش مستعمل بالتطبيق)
@immutable
final class RiskTemplates {
  const RiskTemplates({required this.templates, required this.defaultTemplate});

  /// بترتيب العرض: من الأحذر للأجرأ، وبعدين أي اسم جديد من الخادم
  final List<RiskTemplate> templates;
  final String? defaultTemplate;

  static const List<String> knownOrder = ['conservative', 'balanced', 'aggressive'];

  static RiskTemplates? fromJson(Json? json) {
    final raw = json?.object('templates');
    if (raw == null) return null;
    final list = <RiskTemplate>[
      for (final entry in raw.raw.entries)
        if (entry.value is Map) RiskTemplate(name: entry.key, config: Map<String, Object?>.from(entry.value as Map)),
    ];
    int rank(String name) {
      final i = knownOrder.indexOf(name);
      return i < 0 ? knownOrder.length : i;
    }

    list.sort((a, b) => rank(a.name).compareTo(rank(b.name)));
    if (list.isEmpty) return null;
    return RiskTemplates(templates: List.unmodifiable(list), defaultTemplate: json?.string('default_template'));
  }
}
