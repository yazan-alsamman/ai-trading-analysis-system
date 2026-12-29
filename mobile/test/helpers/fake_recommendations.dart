import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:trading_app/features/recommendations/data/recommendations_repository.dart';

import 'fake_ai_setups.dart' show isoZ, kTestGoldId;
import 'fake_api.dart';
import 'fake_strategy_signals.dart' show tradePlanJson;
import 'test_app.dart' show kTestNow;

// MOBILE-08: خادم «مقترحات لك» بالذاكرة (ولا شبكة): نفس عقد
// backend/app/api/v1/recommendations.py + schemas/recommendations.py، على
// [FakeApiAdapter]، فالمستودع الحقيقي بيقرا JSON حقيقي. [fail] بيبدّل أي رد.

/// `TrackRecord`
Map<String, Object?> trackRecordJson({int decided = 120, int won = 70, double? lower = 0.4939, double? meanReturnPct = 0.31}) => {
      'resolved': decided + 4,
      'decided': decided,
      'hit_rate': decided == 0 ? null : won / decided,
      'hit_rate_lower': decided == 0 ? null : lower,
      'mean_return_pct': meanReturnPct,
      'mean_realized_r': null,
    };

/// `RecommendationRead` من إشارة تفعيل (المصدر strategy)
Map<String, Object?> strategyRecoJson({
  String signalId = 'sig-1',
  String strategyKey = 'ma_crossover',
  String direction = 'buy',
  double score = 0.4698,
  int ageBars = 1,
  Map<String, Object?>? plan = const {},
  Map<String, Object?>? trackRecord,
  List<String>? reasons,
}) =>
    {
      'id': 'sig:$signalId',
      'source': 'strategy',
      'instrument_id': kTestGoldId,
      'symbol': 'XAU/USD',
      'timeframe': '15m',
      'strategy_key': strategyKey,
      'direction': direction,
      'generated_at': isoZ(kTestNow.subtract(const Duration(minutes: 20))),
      'age_bars': ageBars,
      'user_strategy_id': 'act-1',
      'plan': plan == null ? null : (plan.isEmpty ? tradePlanJson() : plan),
      'plan_missing_reason': plan == null ? 'no_plan_stored' : null,
      'track_record': trackRecord ?? trackRecordJson(),
      'score': score,
      'score_reasons': reasons ??
          const [
            'track record: 70 of 120 hit (58%), 95% lower bound 49%',
            '1 bar old: x0.85',
            'risk profile complete: +0.05',
          ],
    };

/// `RecommendationRead` من AI setup متابَع (المصدر ai). [size] null = `not_sized_yet`.
Map<String, Object?> aiRecoJson({
  String setupId = 'setup-1',
  String direction = 'sell',
  double score = 0.425,
  Map<String, Object?>? size,
  Map<String, Object?>? trackRecord,
}) =>
    {
      'id': 'ai:$setupId',
      'source': 'ai',
      'instrument_id': kTestGoldId,
      'symbol': 'XAU/USD',
      'timeframe': '15m',
      'strategy_key': 'intraday',
      'direction': direction,
      'generated_at': isoZ(kTestNow.subtract(const Duration(minutes: 10))),
      'age_bars': 0,
      'user_strategy_id': null,
      'plan': size,
      'plan_missing_reason': size == null ? 'not_sized_yet' : null,
      'track_record': trackRecord ?? trackRecordJson(decided: 6, won: 4, lower: 0.3),
      'score': score,
      'score_reasons': const [
        'not enough history (6 of 20 decided): neutral prior 0.5',
        'on the last closed bar',
        'risk profile uses defaults: no bonus',
      ],
    };

/// `StrategyRecommendation`
Map<String, Object?> strategyFitJson({
  required int rank,
  String key = 'ma_crossover',
  String name = 'MA crossover',
  String kind = 'builtin',
  int decided = 120,
  int won = 70,
  double? lower = 0.4939,
  bool insufficient = false,
  bool active = false,
  double? backtestReturn,
}) =>
    {
      'rank': rank,
      'strategy_key': key,
      'name': name,
      'kind': kind,
      'resolved': decided,
      'decided': decided,
      'hit_rate': decided == 0 ? null : won / decided,
      'hit_rate_lower': decided == 0 ? null : lower,
      'mean_return_pct': 0.2,
      'insufficient_history': insufficient,
      'already_active': active,
      'backtest': backtestReturn == null
          ? null
          : {
              'id': 'bt-$key',
              'total_return_pct': backtestReturn,
              'win_rate_pct': 55.0,
              'max_drawdown_pct': 4.1,
              'finished_at': isoZ(kTestNow.subtract(const Duration(days: 2))),
            },
    };

final class FakeRecommendationsServer {
  FakeRecommendationsServer({List<Map<String, Object?>>? items, Map<String, List<Map<String, Object?>>>? fits})
      : items = [...?items],
        fits = {...?fits} {
    adapter = FakeApiAdapter(_handle);
  }

  late final FakeApiAdapter adapter;
  final List<Map<String, Object?>> items;

  /// timeframe → الترتيب
  final Map<String, List<Map<String, Object?>>> fits;

  /// بيبدّل الرد (null = الخادم العادي)
  FakeReply? Function(RequestOptions options)? fail;

  List<RequestOptions> sent(String path) => [for (final r in adapter.requests) if (r.uri.path.endsWith(path)) r];

  RecommendationsRepository get repository => ApiRecommendationsRepository(fakeApiClient(adapter));

  FakeReply _handle(RequestOptions o) {
    if (fail?.call(o) case final reply?) return reply;
    final path = o.uri.path;
    final q = o.uri.queryParameters;
    if (o.method == 'GET' && path.endsWith('/me/recommendations')) {
      final limit = int.tryParse(q['limit'] ?? '') ?? 20;
      return FakeReply(200, items.take(limit).toList());
    }
    if (o.method == 'GET' && path.endsWith('/recommendations/strategies')) {
      if (q['instrument_id'] == null || q['timeframe'] == null) {
        return const FakeReply(422, {'detail': 'Field required'});
      }
      if (q['instrument_id'] != kTestGoldId) return const FakeReply(404, {'detail': 'Instrument not found'});
      return FakeReply(200, fits[q['timeframe']] ?? const []);
    }
    return const FakeReply(404, {'detail': 'Not Found'});
  }
}

/// المستودع على [server]
List<Override> recommendationsOverrides(FakeRecommendationsServer server) => [
      recommendationsRepositoryProvider.overrideWithValue(server.repository),
    ];
