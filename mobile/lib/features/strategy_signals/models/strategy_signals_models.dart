import 'package:flutter/foundation.dart';

import '../../markets/models/market_models.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-07: تفعيل استراتيجية للإشارات الحية + إشاراتها + خطط الصفقات
// ═══════════════════════════════════════════════════════════
//
// العقد (VERIFIED: backend/app/api/v1/strategies.py، backend/app/schemas/strategies.py
// `UserStrategyRead` / `SignalRead`، backend/app/api/v1/risk.py `/me/signal-plans`،
// backend/app/schemas/risk.py `SignalPlanRead`، docs/risk-management.md "Trade plans").
// كل شي تحليل وتدريب: ولا أمر بيروح لوسيط، والحجم من حجم الحساب المعلن بس.

/// تفعيل وحدة (`UserStrategyRead`)
@immutable
final class StrategyActivation {
  const StrategyActivation({
    required this.id,
    required this.strategyKey,
    required this.params,
    required this.instrumentId,
    required this.timeframeRaw,
    required this.isActive,
    required this.notify,
    required this.createdAt,
    this.name,
    this.riskOverride,
  });

  final String id;
  final String strategyKey;

  /// الإعدادات كما خزّنها الخادم (الجاهزة: كلها بالافتراضي؛ المخصّصة: `{}`)
  final Map<String, Object?> params;
  final String instrumentId;

  /// الإطار كما انبعت (إطار مش معروف عالتطبيق بينعرض نصّه)
  final String timeframeRaw;
  final String? name;
  final bool isActive;
  final bool notify;

  /// قواعد مخاطرة خاصة بالتفعيل (null = ملف المخاطرة)
  final Map<String, Object?>? riskOverride;
  final DateTime createdAt;

  Timeframe? get timeframe => Timeframe.fromApi(timeframeRaw);

  StrategyActivation copyWith({String? name, bool clearName = false, bool? isActive, bool? notify}) => StrategyActivation(
        id: id,
        strategyKey: strategyKey,
        params: params,
        instrumentId: instrumentId,
        timeframeRaw: timeframeRaw,
        name: clearName ? null : (name ?? this.name),
        isActive: isActive ?? this.isActive,
        notify: notify ?? this.notify,
        riskOverride: riskOverride,
        createdAt: createdAt,
      );

  /// نفس الإعداد ([requestParams] = يلي بيبعتها المختبر: كل إعداد بقيمته)
  bool matches({
    required String strategyKey,
    required String instrumentId,
    required Timeframe timeframe,
    Map<String, num> requestParams = const {},
  }) {
    if (this.strategyKey != strategyKey || this.instrumentId != instrumentId || timeframeRaw != timeframe.apiValue) {
      return false;
    }
    for (final MapEntry(:key, :value) in requestParams.entries) {
      final stored = params[key];
      if (stored is! num || stored.toDouble() != value.toDouble()) return false;
    }
    return true;
  }
}

/// جسم `POST /me/strategies`
@immutable
final class ActivationDraft {
  const ActivationDraft({
    required this.strategyKey,
    required this.instrumentId,
    required this.timeframe,
    this.params = const {},
    this.name,
    this.isActive = true,
    this.notify = true,
    this.riskOverride,
  });

  /// "Undo" بعد الحذف: نفس التفعيل من جديد (POST)
  factory ActivationDraft.restoring(StrategyActivation a) => ActivationDraft(
        strategyKey: a.strategyKey,
        instrumentId: a.instrumentId,
        timeframe: a.timeframeRaw,
        params: a.params,
        name: a.name,
        isActive: a.isActive,
        notify: a.notify,
        riskOverride: a.riskOverride,
      );

  final String strategyKey;
  final String instrumentId;

  /// `apiValue` الإطار
  final String timeframe;
  final Map<String, Object?> params;
  final String? name;
  final bool isActive;
  final bool notify;
  final Map<String, Object?>? riskOverride;

  Map<String, Object?> toJson() => {
        'strategy_key': strategyKey,
        'instrument_id': instrumentId,
        'timeframe': timeframe,
        'params': params,
        if (name != null && name!.trim().isNotEmpty) 'name': name!.trim(),
        'is_active': isActive,
        'notify': notify,
        if (riskOverride != null) 'risk_override': riskOverride,
      };
}

/// اتجاه الإشارة (`SignalSide`: buy / sell)
enum LiveSignalSide {
  buy,
  sell;

  static LiveSignalSide? fromApi(String? value) => switch (value?.trim().toLowerCase()) {
        'buy' || 'long' => buy,
        'sell' || 'short' => sell,
        _ => null,
      };
}

/// إشارة حية وحدة (`SignalRead`)
@immutable
final class LiveSignal {
  const LiveSignal({
    required this.id,
    required this.instrumentId,
    required this.timeframeRaw,
    required this.strategyKey,
    required this.barTime,
    required this.side,
    required this.price,
    this.strength,
    this.reason,
  });

  final String id;
  final String instrumentId;
  final String timeframeRaw;
  final String strategyKey;

  /// بداية شمعة الإشارة (UTC)
  final DateTime barTime;
  final LiveSignalSide side;
  final double price;
  final double? strength;
  final String? reason;

  Timeframe? get timeframe => Timeframe.fromApi(timeframeRaw);
}

/// هدف من الخطة (`{price, r, close_pct}`)
@immutable
final class PlanTarget {
  const PlanTarget({required this.price, this.r, this.closePct});

  final double price;
  final double? r;
  final double? closePct;
}

/// خطة صفقة (`plan` بـ `SignalPlanRead`، docs/risk-management.md "Trade plans")
@immutable
final class TradePlan {
  const TradePlan({
    this.entryRef,
    this.stop,
    this.targets = const [],
    this.quantity,
    this.lots,
    this.lotsFeasible,
    this.riskAmount,
    this.riskPct,
    this.rr,
    this.invalidReason,
    this.currency,
    this.accountSize,
  });

  final double? entryRef;
  final double? stop;
  final List<PlanTarget> targets;
  final double? quantity;

  /// null = الأداة بلا مواصفات عقد (الكمية بس)
  final double? lots;
  final bool? lotsFeasible;

  /// الخسارة عند الوقف بعملة الحساب، ونسبتها من الحساب
  final double? riskAmount;
  final double? riskPct;
  final double? rr;

  /// null، أو ليش ما بتنفع (`stop_unavailable`، `size_below_min`...)
  final String? invalidReason;

  /// عملة الحساب (`quote_currency`)
  final String? currency;
  final double? accountSize;

  bool get isValid => invalidReason == null;
}

/// خطة إشارة لتفعيل (`SignalPlanRead`)
@immutable
final class SignalPlan {
  const SignalPlan({required this.id, required this.signal, required this.plan, this.userStrategyId});

  final String id;
  final String? userStrategyId;
  final LiveSignal signal;
  final TradePlan plan;
}

/// صفحة من `/signals` أو `/me/signal-plans`
@immutable
final class LivePage<T> {
  const LivePage({required this.items, required this.total, required this.nextOffset});

  final List<T> items;
  final int total;

  /// offset الصفحة الجاية (عدد العناصر يلي رجعت، حتى يلي ما انقرت)
  final int nextOffset;

  bool get hasMore => nextOffset < total;
}
