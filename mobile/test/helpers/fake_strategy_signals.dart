import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:trading_app/features/strategy_signals/data/strategy_signals_repository.dart';

import 'fake_ai_setups.dart' show kTestGoldId;
import 'fake_api.dart';
import 'test_app.dart' show kTestNow;

// MOBILE-07: خادم التفعيلات + الإشارات الحية + الخطط بالذاكرة (ولا شبكة):
// نفس عقد backend/app/api/v1/strategies.py و risk.py (`/me/signal-plans`)، على
// [FakeApiAdapter]، فالمستودع الحقيقي بيقرا JSON حقيقي. [fail] بيبدّل أي رد.

/// تفعيل بشكل `UserStrategyRead`
Map<String, Object?> activationJson({
  String id = 'act-1',
  String strategyKey = 'ma_crossover',
  Map<String, Object?> params = const {'fast': 9, 'slow': 21, 'adx_min': 0.0},
  String instrumentId = kTestGoldId,
  String timeframe = '1h',
  String? name,
  bool isActive = true,
  bool notify = true,
  Map<String, Object?>? riskOverride,
  DateTime? createdAt,
}) =>
    {
      'id': id,
      'strategy_key': strategyKey,
      'params': params,
      'params_hash': 'hash-$strategyKey',
      'instrument_id': instrumentId,
      'timeframe': timeframe,
      'name': name,
      'is_active': isActive,
      'notify': notify,
      'risk_override': riskOverride,
      'created_at': (createdAt ?? kTestNow.subtract(const Duration(days: 1))).toIso8601String(),
      'updated_at': (createdAt ?? kTestNow.subtract(const Duration(days: 1))).toIso8601String(),
    };

/// إشارة بشكل `SignalRead`
Map<String, Object?> liveSignalJson({
  String id = 'sig-1',
  String strategyKey = 'ma_crossover',
  String timeframe = '1h',
  String side = 'buy',
  double price = 2412.35,
  DateTime? barTime,
}) {
  final bar = barTime ?? kTestNow.subtract(const Duration(hours: 1));
  return {
    'id': id,
    'instrument_id': kTestGoldId,
    'timeframe': timeframe,
    'strategy_key': strategyKey,
    'params': {'fast': 9, 'slow': 21, 'adx_min': 0.0},
    'params_hash': 'hash-$strategyKey',
    'bar_time': bar.toIso8601String(),
    'side': side,
    'strength': 0.74,
    'price': price,
    'reason': 'ema_cross_up',
    'details': {},
    'created_at': bar.toIso8601String(),
    'time': bar.millisecondsSinceEpoch ~/ 1000,
  };
}

/// خطة بشكل `plan` (docs/risk-management.md "Trade plans")
Map<String, Object?> tradePlanJson({
  double entry = 2412.35,
  double stop = 2398.10,
  List<double> targets = const [2426.60, 2440.85],
  double? lots = 0.07,
  bool lotsFeasible = true,
  double riskAmount = 99.75,
  double riskPct = 1.0,
  double rr = 1.0,
  String? invalidReason,
}) =>
    {
      'side': 'long',
      'entry_ref': entry,
      'stop': stop,
      'targets': [
        for (final (i, t) in targets.indexed) {'price': t, 'r': (i + 1).toDouble(), 'close_pct': 50.0},
      ],
      'quantity': 7.0,
      'notional': 16886.45,
      'risk_amount': riskAmount,
      'risk_pct': riskPct,
      'rr': rr,
      'invalid_reason': invalidReason,
      'equity': 10000.0,
      'lots': lots,
      'lots_feasible': lotsFeasible,
      'account_size': 10000.0,
      'quote_currency': 'USD',
      'risk_source': 'profile',
    };

/// `SignalPlanRead`
Map<String, Object?> signalPlanJson(Map<String, Object?> signal, {String? id, Map<String, Object?>? plan, String activationId = 'act-1'}) => {
      'id': id ?? 'plan-${signal['id']}',
      'user_strategy_id': activationId,
      'plan': plan ?? tradePlanJson(),
      'created_at': signal['created_at'],
      'signal': signal,
    };

final class FakeStrategySignalsServer {
  FakeStrategySignalsServer({
    List<Map<String, Object?>>? activations,
    this.signals = const [],
    this.plans = const [],
    this.maxActivations = 20,
  }) : activations = [...?activations] {
    adapter = FakeApiAdapter(_handle);
  }

  late final FakeApiAdapter adapter;
  final List<Map<String, Object?>> activations;
  List<Map<String, Object?>> signals;
  List<Map<String, Object?>> plans;
  final int maxActivations;

  /// بيبدّل الرد (null = الخادم العادي)
  FakeReply? Function(RequestOptions options)? fail;

  int _nextId = 100;

  /// الطلبات بـ [method] على مسار فيه [path]
  List<RequestOptions> sent(String method, String path) =>
      [for (final r in adapter.requests) if (r.method == method && r.uri.path.contains(path)) r];

  StrategySignalsRepository get repository => ApiStrategySignalsRepository(fakeApiClient(adapter));

  static bool _sameParams(Object? a, Object? b) {
    final x = (a as Map?) ?? const {};
    final y = (b as Map?) ?? const {};
    if (x.length != y.length) return false;
    for (final e in x.entries) {
      final v = y[e.key];
      if (v is num && e.value is num) {
        if (v.toDouble() != (e.value as num).toDouble()) return false;
      } else if (v != e.value) {
        return false;
      }
    }
    return true;
  }

  static FakeReply _page(List<Map<String, Object?>> all, RequestOptions o) {
    final q = o.uri.queryParameters;
    final limit = int.tryParse(q['limit'] ?? '') ?? 50;
    final offset = int.tryParse(q['offset'] ?? '') ?? 0;
    return FakeReply(200, {
      'items': all.skip(offset).take(limit).toList(),
      'total': all.length,
      'limit': limit,
      'offset': offset,
    });
  }

  FakeReply _handle(RequestOptions o) {
    if (fail?.call(o) case final reply?) return reply;
    final path = o.uri.path;
    final segments = o.uri.pathSegments;
    if (path.endsWith('/signals') && o.method == 'GET') return _page(signals, o);
    if (path.endsWith('/me/signal-plans') && o.method == 'GET') return _page(plans, o);
    if (path.endsWith('/me/strategies')) {
      if (o.method == 'GET') return FakeReply(200, activations);
      if (o.method == 'POST') {
        final body = Map<String, Object?>.from(o.data as Map);
        final duplicate = activations.any((a) =>
            a['strategy_key'] == body['strategy_key'] &&
            a['instrument_id'] == body['instrument_id'] &&
            a['timeframe'] == body['timeframe'] &&
            _sameParams(a['params'], body['params']));
        if (duplicate) {
          return const FakeReply(409, {'detail': 'You already run this strategy with these parameters on this market and timeframe'});
        }
        if (activations.length >= maxActivations) {
          return FakeReply(400, {'detail': 'At most $maxActivations strategy activations per user'});
        }
        final created = activationJson(
          id: 'act-${_nextId++}',
          strategyKey: body['strategy_key']! as String,
          params: Map<String, Object?>.from((body['params'] as Map?) ?? const {}),
          instrumentId: body['instrument_id']! as String,
          timeframe: body['timeframe']! as String,
          name: body['name'] as String?,
          isActive: body['is_active'] as bool? ?? true,
          notify: body['notify'] as bool? ?? true,
          riskOverride: body['risk_override'] as Map<String, Object?>?,
          createdAt: kTestNow,
        );
        activations.add(created);
        return FakeReply(201, created);
      }
    }
    if (segments.length >= 2 && segments[segments.length - 2] == 'strategies') {
      final id = Uri.decodeComponent(segments.last);
      final index = activations.indexWhere((a) => a['id'] == id);
      if (index < 0) return const FakeReply(404, {'detail': 'Strategy activation not found'});
      if (o.method == 'DELETE') {
        activations.removeAt(index);
        return const FakeReply(204);
      }
      if (o.method == 'PATCH') {
        final body = Map<String, Object?>.from(o.data as Map);
        activations[index] = {...activations[index], ...body};
        return FakeReply(200, activations[index]);
      }
    }
    return const FakeReply(404, {'detail': 'Not Found'});
  }
}

/// المستودع على [server] (الشاشات والمختبر)
List<Override> strategySignalsOverrides(FakeStrategySignalsServer server) => [
      strategySignalsRepositoryProvider.overrideWithValue(server.repository),
    ];
