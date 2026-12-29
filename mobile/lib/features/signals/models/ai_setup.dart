import 'package:flutter/foundation.dart';

import '../../../core/widgets/direction_badge.dart';

// ═══════════════════════════════════════════════════════════
// R7a: AI setup حقيقي (docs/ai-contract.md §2 Setup، docs/notifications.md
// "AI setup alerts"، docs/predictions.md) - مش Opportunity (ما في طريقة ولا
// احتمال محاكى). كل قيمة من الخادم كما هي؛ يلي ما وصل = null (والقسم بينخفى).
// ═══════════════════════════════════════════════════════════

/// حالة الـ setup (SetupState). قيمة جديدة من الخادم = [unknown] مع النص الأصلي.
enum AiSetupState {
  developing,
  armed,
  active,
  closed,
  expired,
  invalidated,
  unknown;

  static AiSetupState fromApi(String? raw) => switch (raw?.trim().toUpperCase()) {
        'DEVELOPING' => developing,
        'ARMED' => armed,
        'ACTIVE' => active,
        'CLOSED' => closed,
        'EXPIRED' => expired,
        'INVALIDATED' => invalidated,
        _ => unknown,
      };

  /// ARMED / ACTIVE = "حالية" (الخطة لسّا إلها معنى)
  bool get isLive => this == armed || this == active;

  /// خلصت (ما في رجعة)
  bool get isFinal => this == closed || this == expired || this == invalidated;

  /// الترتيب (الحالة ما بترجع لورا: docs/ai-contract.md §7 النقطة 10)
  int get rank => switch (this) {
        developing => 0,
        armed => 1,
        active => 2,
        closed || expired || invalidated => 3,
        unknown => -1,
      };
}

/// نتيجة setup قديم (`PredictionRead.outcome`). قيمة جديدة = [unknown] + النص.
enum AiSetupOutcome {
  open,
  tpHit,
  slHit,
  expired,
  unknown;

  static AiSetupOutcome fromApi(String? raw) => switch (raw?.trim().toLowerCase()) {
        'open' => open,
        'tp_hit' => tpHit,
        'sl_hit' => slHit,
        'expired' => expired,
        _ => unknown,
      };
}

/// "Size this trade" من الخادم (`AISizeRead`، أو `data.size` بإشعار ARMED)
@immutable
final class AiSetupSize {
  const AiSetupSize({
    required this.lots,
    required this.riskAmount,
    required this.feasible,
    this.currency,
    this.marginRequired,
    this.warnings = const [],
    this.source,
    this.balance,
    this.riskPerTradePct,
    this.taken,
  });

  /// R9: الخادم ما قدر يحسب لأنو وصل حد الخسارة اليومي / التراجع (`warnings`)
  static const String dailyLossGuard = 'daily_loss_limit_reached';
  static const String drawdownGuard = 'max_drawdown_reached';

  final double lots;

  /// المبلغ المعرّض للخسارة عند الوقف (بعملة الحساب)
  final double riskAmount;
  final String? currency;

  /// null = ما في سعر صرف
  final double? marginRequired;
  final bool feasible;
  final List<String> warnings;

  /// remote / local (حجم محلي دايمًا معه تحذير من الخادم)
  final String? source;

  /// R9: المدخلات يلي انحسب فيها (`inputs.balance`، `inputs.risk_per_trade_pct`)
  final double? balance;
  final double? riskPerTradePct;

  /// `AISizeRead.taken`: المستخدم قال إنه أخد هالـ setup (null = ما وصل، متل `data.size` بالإشعار)
  final bool? taken;

  bool get dailyLossReached => warnings.contains(dailyLossGuard);
  bool get drawdownReached => warnings.contains(drawdownGuard);

  /// أصغر لوت بيخاطر أكتر من المسموح (`round_lots`: "below the minimum of …")
  bool get belowMinimum => !feasible && warnings.any((w) => w.startsWith('below the minimum'));
}

/// setup واحد: من إشعار `ai_setup`، أو frame حي، أو `/predictions` (التاريخ).
@immutable
final class AiSetup {
  const AiSetup({
    required this.setupId,
    required this.direction,
    required this.state,
    this.stateRaw,
    this.symbol,
    this.instrumentId,
    this.timeframe = '15m',
    this.entry,
    this.sl,
    this.tp,
    this.riskReward,
    this.probability,
    this.grade,
    this.validUntil,
    this.reasons = const [],
    this.late = false,
    this.explanation,
    this.size,
    this.outcome,
    this.outcomeRaw,
    this.realizedR,
    this.generatedAt,
    this.resolvedAt,
    this.updatedAt,
  });

  /// المعرّف الحتمي من ai-service (بدون `ai:`)
  final String setupId;

  /// buy → Long، sell → Short
  final SignalDirection direction;
  final AiSetupState state;

  /// النص الأصلي للحالة (لحالة [AiSetupState.unknown])
  final String? stateRaw;
  final String? symbol;
  final String? instrumentId;
  final String timeframe;
  final double? entry;
  final double? sl;
  final double? tp;

  /// العائد : المخاطرة (`r_multiple` / `risk_reward`)
  final double? riskReward;

  /// 0..1 (null بـ v1: ما في نموذج) - ولا مرة محسوب بالتطبيق
  final double? probability;

  /// A–D (null بـ v1)
  final String? grade;
  final DateTime? validUntil;

  /// الأسباب كما بعتها الخادم (نص واحد = سبب واحد، قائمة = بالترتيب)
  final List<String> reasons;

  /// إشعار متأخر (`late: true`)
  final bool late;

  /// الشرح يلي إجا مع الإشعار (إذا في)
  final String? explanation;
  final AiSetupSize? size;

  /// للتاريخ (`/predictions`)
  final AiSetupOutcome? outcome;
  final String? outcomeRaw;
  final double? realizedR;
  final DateTime? generatedAt;
  final DateTime? resolvedAt;

  /// وقت آخر تغيير (`transition.at` أو وقت الإشعار) - الأحدث بيربح
  final DateTime? updatedAt;

  /// معرّف `/predictions/{id}` تبعه
  String get predictionId => 'ai:$setupId';

  /// حالي = ARMED / ACTIVE وما خلصت صلاحيته
  bool isCurrentAt(DateTime now) => state.isLive && (validUntil == null || now.isBefore(validUntil!));

  /// الخطة كاملة؟ (الرسم والكرت بيحتاجوا الدخول والوقف)
  bool get hasLevels => entry != null && sl != null;

  /// نفسه مع رمز الأداة (frame حي ما فيه رمز: الـ topic تبع أداة معروفة)
  AiSetup withSymbol(String value) => AiSetup(
        setupId: setupId,
        direction: direction,
        state: state,
        stateRaw: stateRaw,
        symbol: value,
        instrumentId: instrumentId,
        timeframe: timeframe,
        entry: entry,
        sl: sl,
        tp: tp,
        riskReward: riskReward,
        probability: probability,
        grade: grade,
        validUntil: validUntil,
        reasons: reasons,
        late: late,
        explanation: explanation,
        size: size,
        outcome: outcome,
        outcomeRaw: outcomeRaw,
        realizedR: realizedR,
        generatedAt: generatedAt,
        resolvedAt: resolvedAt,
        updatedAt: updatedAt,
      );

  /// [other] أحدث: قيمه بتربح، والناقص منه بياخد من هون. الحالة ما بترجع لورا.
  AiSetup mergedWith(AiSetup other) {
    final keepState = other.state.rank >= 0 && other.state.rank < state.rank;
    return AiSetup(
      setupId: setupId,
      direction: other.direction,
      state: keepState ? state : other.state,
      stateRaw: keepState ? stateRaw : other.stateRaw,
      symbol: other.symbol ?? symbol,
      instrumentId: other.instrumentId ?? instrumentId,
      timeframe: other.timeframe,
      entry: other.entry ?? entry,
      sl: other.sl ?? sl,
      tp: other.tp ?? tp,
      riskReward: other.riskReward ?? riskReward,
      probability: other.probability ?? probability,
      grade: other.grade ?? grade,
      validUntil: other.validUntil ?? validUntil,
      reasons: other.reasons.isNotEmpty ? other.reasons : reasons,
      late: other.late,
      explanation: other.explanation ?? explanation,
      size: other.size ?? size,
      outcome: other.outcome ?? outcome,
      outcomeRaw: other.outcomeRaw ?? outcomeRaw,
      realizedR: other.realizedR ?? realizedR,
      generatedAt: generatedAt ?? other.generatedAt,
      resolvedAt: other.resolvedAt ?? resolvedAt,
      updatedAt: _latest(updatedAt, other.updatedAt),
    );
  }

  static DateTime? _latest(DateTime? a, DateTime? b) {
    if (a == null) return b;
    if (b == null) return a;
    return b.isAfter(a) ? b : a;
  }

  @override
  String toString() => 'AiSetup($setupId, ${state.name}, ${direction.name})';
}

/// ملخّص التاريخ المحمّل بس (نتائج سابقة، مش وعد)
@immutable
final class AiSetupHistorySummary {
  const AiSetupHistorySummary({
    required this.total,
    required this.targetHits,
    required this.stopHits,
    required this.expired,
    this.averageR,
  });

  factory AiSetupHistorySummary.of(Iterable<AiSetup> items) {
    var total = 0, tp = 0, sl = 0, expired = 0, withR = 0;
    var sumR = 0.0;
    for (final s in items) {
      total++;
      if (s.realizedR case final r?) {
        withR++;
        sumR += r;
      }
      switch (s.outcome) {
        case AiSetupOutcome.tpHit:
          tp++;
        case AiSetupOutcome.slHit:
          sl++;
        case AiSetupOutcome.expired:
          expired++;
        default:
          break;
      }
    }
    return AiSetupHistorySummary(
      total: total,
      targetHits: tp,
      stopHits: sl,
      expired: expired,
      averageR: withR == 0 ? null : sumR / withR,
    );
  }

  /// أقل من هيك = "Small sample"
  static const int smallSample = 10;

  final int total;
  final int targetHits;
  final int stopHits;
  final int expired;

  /// متوسط R المحقّق (يلي إلهن R بس)؛ null = ولا واحد
  final double? averageR;

  bool get isSmallSample => total < smallSample;
}

/// The detail screen shows the first [kTopReasons] reasons; the rest sit behind
/// "More reasons (N)" (moved from the deleted simulated `signal_rationale.dart`, G1).
const int kTopReasons = 3;
