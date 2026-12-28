import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../../strategy_signals/data/strategy_signals_repository.dart' show tradePlanFromJson;
import '../../strategy_signals/models/strategy_signals_models.dart';
import '../models/recommendation_models.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-08: «مقترحات لك» (docs/recommendations.md)
// ═══════════════════════════════════════════════════════════
//
// - `GET /me/recommendations?limit` → `RecommendationRead[]` (≤ 50؛ ولا حساب حجم هون).
// - `GET /recommendations/strategies?instrument_id&timeframe&limit` → `StrategyRecommendation[]`
//   (≤ 20؛ 404 أداة مش معروفة، 422 إطار ناقص / مش معروف).
// ولا log للعناوين أو التوكن.

abstract interface class RecommendationsRepository {
  Future<List<Recommendation>> mine({int limit = kRecommendationsLimit});

  Future<List<StrategyFit>> strategies({required String instrumentId, required String timeframe, int limit = kStrategyFitsLimit});
}

/// كم اقتراح بالطلب (الخادم: الافتراضي 20، الأقصى 50)
const int kRecommendationsLimit = 20;

/// كم استراتيجية بكتلة «استراتيجيات تناسب السوق الآن»
const int kStrategyFitsLimit = 5;

final class ApiRecommendationsRepository implements RecommendationsRepository {
  ApiRecommendationsRepository(this._client);

  final ApiClient _client;

  static List<T> _list<T extends Object>(Object? raw, T? Function(Json) item, String what) {
    if (raw is! List) throw ApiException(ApiErrorKind.server, message: what);
    return mapValid([for (final e in raw) if (Json.from(e) case final j?) j], item);
  }

  @override
  Future<List<Recommendation>> mine({int limit = kRecommendationsLimit}) => _client.get(
        '/me/recommendations',
        query: {'limit': limit},
        decode: (raw) => _list(raw, recommendationFromJson, 'Recommendations not readable'),
      );

  @override
  Future<List<StrategyFit>> strategies({required String instrumentId, required String timeframe, int limit = kStrategyFitsLimit}) =>
      _client.get(
        '/recommendations/strategies',
        query: {'instrument_id': instrumentId, 'timeframe': timeframe, 'limit': limit},
        decode: (raw) {
          final items = _list(raw, strategyFitFromJson, 'Strategy ranking not readable');
          return items..sort((a, b) => a.rank.compareTo(b.rank));
        },
      );
}

final recommendationsRepositoryProvider = Provider<RecommendationsRepository>(
  (ref) => ApiRecommendationsRepository(ref.watch(apiClientProvider)),
);

// ── التحويل (ولا دالة بترمي: عنصر ما بينقرا = null وبينتشال) ─────────────

String? _text(Json json, String key) {
  final v = json.string(key)?.trim();
  return v == null || v.isEmpty ? null : v;
}

/// `TrackRecord` (أو حقوله مباشرة بـ `StrategyRecommendation`)
TrackRecord trackRecordFromJson(Json? json) {
  if (json == null) return const TrackRecord();
  return TrackRecord(
    resolved: json.integer('resolved') ?? 0,
    decided: json.integer('decided') ?? 0,
    hitRate: json.number('hit_rate'),
    hitRateLower: json.number('hit_rate_lower'),
    meanReturnPct: json.number('mean_return_pct'),
    meanRealizedR: json.number('mean_realized_r'),
  );
}

/// حجم AI setup المخزّن (null = بلا لوتات)
StoredAiSize? storedAiSizeFromJson(Json json) {
  final lots = json.number('lots');
  if (lots == null) return null;
  return StoredAiSize(
    lots: lots,
    riskAmount: json.number('risk_amount'),
    currency: _text(json, 'currency'),
    feasible: json.boolean('feasible'),
  );
}

/// `RecommendationRead` (null = ناقص معرّف / مصدر / أداة / اتجاه / وقت)
Recommendation? recommendationFromJson(Json json) {
  final id = _text(json, 'id');
  final source = RecommendationSource.fromApi(json.string('source'));
  final instrument = _text(json, 'instrument_id');
  final timeframe = _text(json, 'timeframe');
  final key = _text(json, 'strategy_key');
  final side = LiveSignalSide.fromApi(json.string('direction'));
  final generated = json.dateTime('generated_at');
  if (id == null || source == null || instrument == null || timeframe == null || key == null || side == null || generated == null) {
    return null;
  }
  final plan = json.object('plan');
  final reasons = json.raw['score_reasons'];
  return Recommendation(
    id: id,
    source: source,
    instrumentId: instrument,
    symbol: _text(json, 'symbol') ?? '',
    timeframeRaw: timeframe,
    strategyKey: key,
    side: side,
    generatedAt: generated,
    ageBars: json.integer('age_bars') ?? 0,
    userStrategyId: _text(json, 'user_strategy_id'),
    signalPlan: source == RecommendationSource.strategy && plan != null ? tradePlanFromJson(plan) : null,
    aiSize: source == RecommendationSource.ai && plan != null ? storedAiSizeFromJson(plan) : null,
    planMissingReason: PlanMissingReason.fromApi(json.string('plan_missing_reason')),
    trackRecord: trackRecordFromJson(json.object('track_record')),
    score: (json.number('score') ?? 0).clamp(0, 1).toDouble(),
    scoreReasons: [
      if (reasons is List)
        for (final r in reasons)
          if (r is String && r.trim().isNotEmpty) r.trim(),
    ],
  );
}

/// `BacktestBrief` (null = بلا معرّف)
BacktestBrief? backtestBriefFromJson(Json? json) {
  if (json == null) return null;
  final id = _text(json, 'id');
  if (id == null) return null;
  return BacktestBrief(
    id: id,
    totalReturnPct: json.number('total_return_pct'),
    winRatePct: json.number('win_rate_pct'),
    maxDrawdownPct: json.number('max_drawdown_pct'),
    finishedAt: json.dateTime('finished_at'),
  );
}

/// `StrategyRecommendation` (null = بلا مفتاح / ترتيب)
StrategyFit? strategyFitFromJson(Json json) {
  final key = _text(json, 'strategy_key');
  final rank = json.integer('rank');
  if (key == null || rank == null) return null;
  final decided = json.integer('decided') ?? 0;
  return StrategyFit(
    rank: rank,
    strategyKey: key,
    name: _text(json, 'name') ?? key,
    isCustom: json.string('kind') == 'custom',
    trackRecord: trackRecordFromJson(json),
    insufficientHistory: json.boolean('insufficient_history') ?? decided == 0,
    alreadyActive: json.boolean('already_active') ?? false,
    backtest: backtestBriefFromJson(json.object('backtest')),
  );
}
