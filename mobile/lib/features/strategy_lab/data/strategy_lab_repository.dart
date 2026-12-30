import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../../../core/network/api_time.dart';
import '../../markets/models/market_models.dart';
import '../models/backtest_compare.dart';
import '../models/strategy_lab_models.dart';

// R7c: الطرق كلها عالخادم (§6f B3). الكلفة بميزانية الطلبات (60 / دقيقة): الكتالوج
// 1، الـ preview 5، إنشاء اختبار 5، الباقي 1. ولا log للعناوين أو التوكن.

abstract interface class StrategyLabRepository {
  /// `GET /strategies`
  Future<List<StrategyInfo>> catalog();

  /// `POST /strategies/{key}/preview` `{instrument_id, timeframe, params, end, limit}`
  Future<StrategyPreview> preview(
    String key, {
    required String instrumentId,
    required Timeframe timeframe,
    required Map<String, num> params,
    DateTime? end,
    int limit,
  });

  /// `POST /backtests` → 202 `{id, status}`؛ بيرجع المعرّف
  Future<String> createBacktest(BacktestRequest request);

  /// `GET /backtests/{id}` (`BacktestRead`)
  Future<BacktestRun> backtest(String id);

  /// `GET /backtests/{id}/trades?limit&offset`
  Future<BacktestTradesPage> trades(String id, {int offset = 0, int limit = kBacktestTradesPage});

  /// `DELETE /backtests/{id}` (queued / running = إلغاء)
  Future<void> cancelBacktest(String id);

  /// `GET /backtests?instrument_id&limit` (الأحدث أولًا)
  Future<BacktestList> backtests({String? instrumentId, int limit = kPastBacktestsShown});

  /// MOBILE-14: `POST /backtests/compare` `{ids}` (2–6 مكتملة) → بنفس الترتيب
  Future<List<BacktestRun>> compare(List<String> ids);

  /// MOBILE-14: `GET /backtests/{id}/trades.csv` → البايتات متل ما هي (`text/csv`)
  Future<List<int>> tradesCsv(String id);
}

/// MOBILE-14: كم اختبار بينعرض بوضع المقارنة (أكتر من [kPastBacktestsShown] حتى
/// يوصل الاختيار لـ [kCompareMax])
const int kCompareCandidatesShown = 20;

/// كم صفقة بالصفحة (الخادم ≤ 500)
const int kBacktestTradesPage = 50;

/// كم اختبار سابق بالمختبر
const int kPastBacktestsShown = 5;

/// كم شمعة بنافذة الإشارة (والعلامات على الرسم الصغير)
const int kSignalWindow = 120;

final class ApiStrategyLabRepository implements StrategyLabRepository {
  ApiStrategyLabRepository(this._client);

  final ApiClient _client;

  static String _path(String id) => '/backtests/${Uri.encodeComponent(id)}';

  @override
  Future<List<StrategyInfo>> catalog() => _client.get(
        '/strategies',
        decode: (raw) => mapValid([
          for (final s in (raw is List ? raw : const []))
            if (Json.from(s) case final j?) j
        ], StrategyInfo.fromJson),
      );

  @override
  Future<StrategyPreview> preview(
    String key, {
    required String instrumentId,
    required Timeframe timeframe,
    required Map<String, num> params,
    DateTime? end,
    int limit = kSignalWindow,
  }) =>
      _client.post(
        '/strategies/${Uri.encodeComponent(key)}/preview',
        body: {
          'instrument_id': instrumentId,
          'timeframe': timeframe.apiValue,
          'params': params,
          if (end != null) 'end': toIsoUtc(end),
          'limit': limit,
        },
        decode: StrategyPreview.fromJson,
      );

  @override
  Future<String> createBacktest(BacktestRequest request) => _client.post(
        '/backtests',
        body: request.toJson(),
        decode: (raw) => Json.from(raw)?.string('id') ?? (throw const ApiException(ApiErrorKind.server, message: 'bad backtest id')),
      );

  @override
  Future<BacktestRun> backtest(String id) => _client.get(
        _path(id),
        decode: (raw) => BacktestRun.fromJson(raw) ?? (throw const ApiException(ApiErrorKind.server, message: 'bad backtest')),
      );

  @override
  Future<BacktestTradesPage> trades(String id, {int offset = 0, int limit = kBacktestTradesPage}) => _client.get(
        '${_path(id)}/trades',
        query: {'limit': limit, 'offset': offset},
        decode: BacktestTradesPage.fromJson,
      );

  @override
  Future<void> cancelBacktest(String id) => _client.delete(_path(id), decode: (_) {});

  @override
  Future<BacktestList> backtests({String? instrumentId, int limit = kPastBacktestsShown}) => _client.get(
        '/backtests',
        query: {'limit': limit, if (instrumentId != null) 'instrument_id': instrumentId},
        decode: BacktestList.fromJson,
      );

  @override
  Future<List<BacktestRun>> compare(List<String> ids) =>
      _client.post('/backtests/compare', body: {'ids': ids}, decode: parseCompareResponse);

  @override
  Future<List<int>> tradesCsv(String id) => _client.get(
        '${_path(id)}/trades.csv',
        options: Options(responseType: ResponseType.bytes, headers: const {Headers.acceptHeader: 'text/csv'}),
        decode: (raw) => raw is List<int> ? raw : (throw const ApiException(ApiErrorKind.server, message: 'CSV not readable')),
      );
}

final strategyLabRepositoryProvider = Provider<StrategyLabRepository>(
  (ref) => ApiStrategyLabRepository(ref.watch(apiClientProvider)),
);
