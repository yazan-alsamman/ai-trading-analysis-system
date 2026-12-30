import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';
import 'risk_templates.dart';

// ═══════════════════════════════════════════════════════════
// R9: حدود المخاطرة من الخادم (`GET / PUT /me/risk-profile`، docs/risk-management.md).
// - الخادم بينشئ الملف بأول قراءة (balanced، 10,000 USDT، رافعة 100): ما في 404
//   ولا علامة "مش محدد"، فمنعتبر الافتراضي يلي ما انلمس "مش محدد" (VERIFY R9-1).
// - التطبيق بيعدّل الحقول يلي بتأثر على حجم الـ AI setups بس (رصيد، مخاطرة
//   الصفقة، الخسارة اليومية، التراجع، الرافعة)؛ باقي القواعد (الوقف، الأهداف،
//   الرسوم) بترجع للخادم متل ما هي.
// ═══════════════════════════════════════════════════════════

/// عملة الحساب يلي التطبيق بيحفظها (الذهب مسعّر بالدولار)
const String kRiskAccountCurrency = 'USD';

/// USD / USDT / USDC = نفس الدولار (نفس قاعدة الخادم `USD_ALIASES`)
const Set<String> kUsdAliases = {'USD', 'USDT', 'USDC'};

/// الحقول يلي الشاشة بتعدّلها (ترتيب العرض)
enum RiskField { accountSize, riskPerTrade, dailyLoss, maxDrawdown, leverage }

/// حدود العقد (`RiskProfileUpdate` + `RiskSizing` + `GuardsIn`): الحد الأدنى
/// **مستثنى** (> 0) والأعلى مشمول
abstract final class RiskBounds {
  static const double maxAccountSize = 1e12;
  static const double maxPct = 100;
  static const double maxLeverage = 10000;

  static double maxOf(RiskField field) => switch (field) {
        RiskField.accountSize => maxAccountSize,
        RiskField.leverage => maxLeverage,
        _ => maxPct,
      };
}

/// القيم يلي الخادم بيحسب فيها حجم الـ AI setups (`ai_risk`)
@immutable
final class AiRiskInputs {
  const AiRiskInputs({
    this.balance,
    this.currency,
    this.leverage,
    this.riskPerTradePct,
    this.dailyLossLimitPct,
    this.maxDrawdownPct,
    this.error,
  });

  final double? balance;
  final String? currency;
  final double? leverage;
  final double? riskPerTradePct;
  final double? dailyLossLimitPct;
  final double? maxDrawdownPct;

  /// ليش الملف ما بينفع (null = بينفع)
  final String? error;

  static AiRiskInputs fromJson(Json? json) => json == null
      ? const AiRiskInputs()
      : AiRiskInputs(
          balance: json.number('balance'),
          currency: json.string('currency'),
          leverage: json.number('leverage'),
          riskPerTradePct: json.number('risk_per_trade_pct'),
          dailyLossLimitPct: json.number('daily_loss_limit_pct'),
          maxDrawdownPct: json.number('max_drawdown_pct'),
          error: json.string('error'),
        );
}

/// `RiskProfileRead`
@immutable
final class RiskProfile {
  const RiskProfile({
    required this.accountSize,
    required this.currency,
    required this.leverage,
    required this.config,
    this.template,
    this.updatedAt,
    this.ai = const AiRiskInputs(),
  });

  final double accountSize;
  final String currency;
  final double leverage;

  /// القواعد كاملة متل ما رجّعها الخادم (بترجع معدّلة بالحفظ)
  final Map<String, Object?> config;
  final String? template;
  final DateTime? updatedAt;
  final AiRiskInputs ai;

  // الافتراضي يلي الخادم بينشئه بأول قراءة (`risk_service.get_or_create`)
  static const double serverDefaultAccountSize = 10000;
  static const String serverDefaultCurrency = 'USDT';
  static const double serverDefaultLeverage = 100;
  static const String serverDefaultTemplate = 'balanced';

  // الافتراضيات يلي الخادم بيحسب فيها لما الحقل ناقص (AI_DEFAULT_*)
  static const double fallbackRiskPct = 1;
  static const double fallbackDailyPct = 3;
  static const double fallbackDrawdownPct = 10;

  Map<String, Object?>? get _sizing => _map(config['sizing']);
  Map<String, Object?>? get _guards => _map(config['guards']);

  /// `sizing.risk_pct` لما الوضع `risk` (غير هيك null)
  double? get configRiskPct {
    final sizing = _sizing;
    if (sizing == null || sizing['mode'] != 'risk') return null;
    return _positive(sizing['risk_pct']);
  }

  double? get configDailyPct => _positive(_guards?['max_daily_loss_pct']);
  double? get configDrawdownPct => _positive(_guards?['max_drawdown_pct']);

  /// يلي الخادم فعليًا بيحسب فيه (`ai_risk`، وإلا القاعدة، وإلا الافتراضي)
  double get riskPerTradePct => ai.riskPerTradePct ?? configRiskPct ?? fallbackRiskPct;
  double get dailyLossLimitPct => ai.dailyLossLimitPct ?? configDailyPct ?? fallbackDailyPct;
  double get maxDrawdownPct => ai.maxDrawdownPct ?? configDrawdownPct ?? fallbackDrawdownPct;

  /// الملف ما بينفع للحساب (`ai_risk.error`)
  bool get unusable => ai.error != null;

  /// "مش محدد": الافتراضي يلي الخادم أنشأه وما انلمس، أو ملف ما بينفع (VERIFY R9-1)
  bool get isSet =>
      !unusable &&
      !(accountSize == serverDefaultAccountSize &&
          currency == serverDefaultCurrency &&
          leverage == serverDefaultLeverage &&
          template == serverDefaultTemplate);

  /// عملة العرض: الدولار بأسمائه التلاتة = USD
  String get displayCurrency => kUsdAliases.contains(currency.toUpperCase()) ? kRiskAccountCurrency : currency;

  /// المبلغ المعرّض بالصفقة الوحدة
  double get riskAmountPerTrade => accountSize * riskPerTradePct / 100;

  static RiskProfile? fromJson(Json? json) {
    if (json == null) return null;
    final size = json.number('account_size');
    final currency = json.string('quote_currency');
    final config = json.object('config');
    if (size == null || currency == null || currency.trim().isEmpty || config == null) return null;
    return RiskProfile(
      accountSize: size,
      currency: currency.trim(),
      leverage: json.number('leverage') ?? serverDefaultLeverage,
      config: Map<String, Object?>.of(config.raw),
      template: json.string('template'),
      updatedAt: json.dateTime('updated_at'),
      ai: AiRiskInputs.fromJson(json.object('ai_risk')),
    );
  }

  /// قيم الشاشة الحالية (لما الملف "مش محدد" الرصيد فاضي: المستخدم بيكتبه)
  RiskLimitsInput toInput() => RiskLimitsInput(
        accountSize: isSet ? accountSize : null,
        riskPerTradePct: riskPerTradePct,
        dailyLossLimitPct: dailyLossLimitPct,
        maxDrawdownPct: maxDrawdownPct,
        leverage: leverage,
      );

  static Map<String, Object?>? _map(Object? value) => value is Map ? Map<String, Object?>.from(value) : null;

  static double? _positive(Object? value) => value is num && value > 0 && value.isFinite ? value.toDouble() : null;
}

/// القيم بالشاشة (null = فاضي / مش رقم)
@immutable
final class RiskLimitsInput {
  const RiskLimitsInput({
    this.accountSize,
    this.riskPerTradePct,
    this.dailyLossLimitPct,
    this.maxDrawdownPct,
    this.leverage,
  });

  final double? accountSize;
  final double? riskPerTradePct;
  final double? dailyLossLimitPct;
  final double? maxDrawdownPct;
  final double? leverage;

  double? valueOf(RiskField field) => switch (field) {
        RiskField.accountSize => accountSize,
        RiskField.riskPerTrade => riskPerTradePct,
        RiskField.dailyLoss => dailyLossLimitPct,
        RiskField.maxDrawdown => maxDrawdownPct,
        RiskField.leverage => leverage,
      };

  /// جسم `PUT /me/risk-profile`: الحساب + القواعد كاملة من [base] مع الحجم
  /// (`sizing` وضع risk) والحدّين بس معدّلين. لازم يكون صالح ([validateRiskLimits]).
  ///
  /// MOBILE-16: [template] = قالب انطبّق: القيم متل القالب = `{template}` (الخادم
  /// بيحفظ القالب باسمه)؛ معدّلة = قواعد القالب كاملة مع الحقول المعدّلة.
  Map<String, Object?> toPutBody(RiskProfile base, {RiskTemplate? template}) {
    if (template != null && matches(template)) {
      return {
        'account_size': accountSize,
        'quote_currency': kRiskAccountCurrency,
        'leverage': leverage,
        'template': template.name,
      };
    }
    final config = Map<String, Object?>.of(template?.config ?? base.config);
    final oldSizing = RiskProfile._map(config['sizing']) ?? const {};
    config['sizing'] = {
      'mode': 'risk',
      'risk_pct': riskPerTradePct,
      // سقف المركز والحد الأدنى بيضلّوا متل ما هنن (نفس الحقول بكل الأوضاع)
      if (oldSizing['max_position_pct'] is num) 'max_position_pct': oldSizing['max_position_pct'],
      if (oldSizing['min_notional'] is num) 'min_notional': oldSizing['min_notional'],
    };
    config['guards'] = {
      ...?RiskProfile._map(config['guards']),
      'max_daily_loss_pct': dailyLossLimitPct,
      'max_drawdown_pct': maxDrawdownPct,
    };
    return {
      'account_size': accountSize,
      'quote_currency': kRiskAccountCurrency,
      'leverage': leverage,
      'config': config,
    };
  }

  /// نسبة الصفقة والحدّين متل [template] (الحساب والرافعة مش من القالب)
  bool matches(RiskTemplate template) =>
      riskPerTradePct == template.riskPerTradePct &&
      dailyLossLimitPct == template.dailyLossLimitPct &&
      maxDrawdownPct == template.maxDrawdownPct;

  /// القالب بالحقول التلاتة؛ الحساب والرافعة بيضلّوا متل ما هنن
  RiskLimitsInput withTemplate(RiskTemplate template) => RiskLimitsInput(
        accountSize: accountSize,
        riskPerTradePct: template.riskPerTradePct,
        dailyLossLimitPct: template.dailyLossLimitPct,
        maxDrawdownPct: template.maxDrawdownPct,
        leverage: leverage,
      );

  @override
  bool operator ==(Object other) =>
      other is RiskLimitsInput &&
      other.accountSize == accountSize &&
      other.riskPerTradePct == riskPerTradePct &&
      other.dailyLossLimitPct == dailyLossLimitPct &&
      other.maxDrawdownPct == maxDrawdownPct &&
      other.leverage == leverage;

  @override
  int get hashCode => Object.hash(accountSize, riskPerTradePct, dailyLossLimitPct, maxDrawdownPct, leverage);
}

enum RiskFieldError {
  /// فاضي أو مش رقم
  required,

  /// ≤ 0 أو فوق حد العقد
  outOfRange,
}

/// أخطاء الحقول من حدود العقد (فاضي = صالح)
Map<RiskField, RiskFieldError> validateRiskLimits(RiskLimitsInput input) => {
      for (final field in RiskField.values)
        if (_check(input.valueOf(field), RiskBounds.maxOf(field)) case final error?) field: error,
    };

RiskFieldError? _check(double? value, double max) {
  if (value == null) return RiskFieldError.required;
  if (!value.isFinite || value <= 0 || value > max) return RiskFieldError.outOfRange;
  return null;
}

/// 422 من الخادم: آخر جزء من `loc` → الحقل (غير معروف = null = سطر عام)
RiskField? riskFieldOfServerKey(String key) => switch (key) {
      'account_size' => RiskField.accountSize,
      'risk_pct' => RiskField.riskPerTrade,
      'max_daily_loss_pct' => RiskField.dailyLoss,
      'max_drawdown_pct' => RiskField.maxDrawdown,
      'leverage' => RiskField.leverage,
      _ => null,
    };

/// رقم مكتوب بإيد المستخدم ("10,000" أو "1.5" أو "١٫٥") → double (null لو مش رقم)
double? parseUserNumber(String text) {
  const arabicDigits = '٠١٢٣٤٥٦٧٨٩';
  var cleaned = text.trim().replaceAll(',', '').replaceAll('٬', '').replaceAll('٫', '.');
  for (var i = 0; i < arabicDigits.length; i++) {
    cleaned = cleaned.replaceAll(arabicDigits[i], '$i');
  }
  if (cleaned.isEmpty) return null;
  final value = double.tryParse(cleaned);
  return value == null || value.isNaN || value.isInfinite ? null : value;
}
