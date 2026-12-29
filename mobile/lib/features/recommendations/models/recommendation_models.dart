import 'package:flutter/foundation.dart';

import '../../markets/models/market_models.dart';
import '../../strategy_signals/models/strategy_signals_models.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-08: «مقترحات لك» (Recommendations, Y17)
// ═══════════════════════════════════════════════════════════
//
// العقد (VERIFIED من الكود: backend/app/api/v1/recommendations.py،
// backend/app/schemas/recommendations.py، docs/recommendations.md):
// - `GET /me/recommendations?limit` (≤ 50) → `RecommendationRead[]` (الأعلى درجة أول).
// - `GET /recommendations/strategies?instrument_id&timeframe&limit` (≤ 20) →
//   `StrategyRecommendation[]` (404 أداة مش معروفة، 422 إطار مش معروف).
// الدرجة ترتيب استرشادي من نتائج سابقة بس: ولا توقّع ولا احتمال.

/// مصدر الاقتراح
enum RecommendationSource {
  /// AI setup لأداة / ملف متابَع (`/me/ai/follows`)
  ai,

  /// إشارة من تفعيل استراتيجية فعّال
  strategy;

  static RecommendationSource? fromApi(String? value) => switch (value?.trim().toLowerCase()) {
        'ai' => ai,
        'strategy' => strategy,
        _ => null,
      };
}

/// ليش ما في خطة مخزّنة (`plan_missing_reason`)
enum PlanMissingReason {
  /// إشارة بلا خطة مخزّنة
  noPlanStored,

  /// AI setup ما انحسب حجمه لسّا (`GET /ai/setups/{id}/size` بيحسبه)
  notSizedYet;

  static PlanMissingReason? fromApi(String? value) => switch (value?.trim()) {
        'no_plan_stored' => noPlanStored,
        'not_sized_yet' => notSizedYet,
        _ => null,
      };
}

/// نتائج Y16 لنفس الاستراتيجية (أو ملف الـ AI) على نفس الأداة والإطار
@immutable
final class TrackRecord {
  const TrackRecord({
    this.resolved = 0,
    this.decided = 0,
    this.hitRate,
    this.hitRateLower,
    this.meanReturnPct,
    this.meanRealizedR,
  });

  /// tp_hit + sl_hit + expired
  final int resolved;

  /// tp_hit + sl_hit (مقام نسبة الإصابة)
  final int decided;

  /// 0..1؛ null = ولا نتيجة محسومة
  final double? hitRate;

  /// حد Wilson الأدنى (95%)، 0..1
  final double? hitRateLower;
  final double? meanReturnPct;
  final double? meanRealizedR;

  /// كم مرة أصابت الهدف (tp_hit = hit_rate × decided)
  int? get won => hitRate == null || decided == 0 ? null : (hitRate! * decided).round();

  bool get hasHistory => decided > 0 && hitRate != null;
}

/// خطة AI setup المخزّنة (`ai_setup_sizes`)
@immutable
final class StoredAiSize {
  const StoredAiSize({required this.lots, this.riskAmount, this.currency, this.feasible});

  final double lots;
  final double? riskAmount;
  final String? currency;
  final bool? feasible;
}

/// اقتراح واحد (`RecommendationRead`)
@immutable
final class Recommendation {
  const Recommendation({
    required this.id,
    required this.source,
    required this.instrumentId,
    required this.symbol,
    required this.timeframeRaw,
    required this.strategyKey,
    required this.side,
    required this.generatedAt,
    required this.ageBars,
    required this.trackRecord,
    required this.score,
    this.userStrategyId,
    this.signalPlan,
    this.aiSize,
    this.planMissingReason,
    this.scoreReasons = const [],
  });

  /// معرّف Y16 (`sig:<uuid>` أو `ai:<setup_id>`)
  final String id;
  final RecommendationSource source;
  final String instrumentId;
  final String symbol;
  final String timeframeRaw;

  /// مفتاح الاستراتيجية؛ للـ AI: الملف (`intraday`)
  final String strategyKey;
  final LiveSignalSide side;
  final DateTime generatedAt;
  final int ageBars;
  final String? userStrategyId;

  /// خطة الإشارة المخزّنة (المصدر strategy)
  final TradePlan? signalPlan;

  /// الحجم المخزّن (المصدر ai)
  final StoredAiSize? aiSize;
  final PlanMissingReason? planMissingReason;
  final TrackRecord trackRecord;

  /// 0..1 (ترتيب استرشادي بس)
  final double score;

  /// الأسباب كما بعتها الخادم (إنجليزي؛ الشاشة بتترجم المعروف منها)
  final List<String> scoreReasons;

  static const String _signalPrefix = 'sig:';
  static const String _aiPrefix = 'ai:';

  /// معرّف الإشارة (بلا `sig:`) أو الـ setup (بلا `ai:`)
  String get targetId {
    for (final prefix in const [_signalPrefix, _aiPrefix]) {
      if (id.startsWith(prefix)) return id.substring(prefix.length);
    }
    return id;
  }

  Timeframe? get timeframe => Timeframe.fromApi(timeframeRaw);
}

/// آخر اختبار مكتمل للمستخدم هون (للمعلومة بس)
@immutable
final class BacktestBrief {
  const BacktestBrief({required this.id, this.totalReturnPct, this.winRatePct, this.maxDrawdownPct, this.finishedAt});

  final String id;
  final double? totalReturnPct;
  final double? winRatePct;
  final double? maxDrawdownPct;
  final DateTime? finishedAt;
}

/// استراتيجية وترتيبها على سوق (`StrategyRecommendation`)
@immutable
final class StrategyFit {
  const StrategyFit({
    required this.rank,
    required this.strategyKey,
    required this.name,
    required this.isCustom,
    required this.trackRecord,
    required this.insufficientHistory,
    required this.alreadyActive,
    this.backtest,
  });

  final int rank;
  final String strategyKey;

  /// الاسم من الخادم (للمخصّصة: اسمها)
  final String name;
  final bool isCustom;
  final TrackRecord trackRecord;
  final bool insufficientHistory;

  /// المستخدم مفعّلها على هالأداة والإطار
  final bool alreadyActive;
  final BacktestBrief? backtest;
}
