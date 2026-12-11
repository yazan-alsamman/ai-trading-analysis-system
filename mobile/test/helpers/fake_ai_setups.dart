// R7a: fakes for the real AI setups: a fake server on the fake Dio adapter
// (predictions, ai_setup notifications, follows, size, explanation) and JSON
// builders in the server's shapes. Never the real network.

import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:trading_app/core/data/app_lifecycle.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';

import 'fake_api.dart';
import 'fake_instrument_resolver.dart';
import 'fake_realtime.dart';
import 'test_app.dart';

/// The gold server id in tests (any value: the app reads it from the resolver)
const kTestGoldId = '5b0e4b7a-test-gold-0000-000000000001';

String isoZ(DateTime t) => t.toUtc().toIso8601String();

/// `PredictionRead` (source ai)
Map<String, Object?> predictionJson({
  required String setupId,
  String direction = 'buy',
  String outcome = 'tp_hit',
  double? realizedR = 0.41,
  double? riskReward = 1.5,
  double? probability,
  DateTime? generatedAt,
  DateTime? resolvedAt,
  String source = 'ai',
  String instrumentId = kTestGoldId,
  String symbol = 'XAU/USD',
}) =>
    {
      'id': 'ai:$setupId',
      'source': source,
      'instrument_id': instrumentId,
      'symbol': symbol,
      'timeframe': '15m',
      'strategy_key': 'intraday',
      'direction': direction,
      'probability': probability,
      'risk_reward': riskReward,
      'generated_at': isoZ(generatedAt ?? kTestNow.subtract(const Duration(days: 1))),
      'resolved_at': resolvedAt == null ? null : isoZ(resolvedAt),
      'outcome': outcome,
      'realized_r': realizedR,
      'return_pct': null,
      'model_version': null,
      'taken_by_user': false,
      'note': null,
    };

/// `PredictionDetail` = the item + `ai` (state and prices)
Map<String, Object?> predictionDetailJson(
  Map<String, Object?> item, {
  String state = 'CLOSED',
  double? entry = 2400.5,
  double? sl = 2396.0,
  double? tp = 2407.25,
  String? grade,
  DateTime? validUntil,
}) =>
    {
      ...item,
      'ai': {
        'setup_id': (item['id']! as String).substring(3),
        'state': state,
        'entry': entry,
        'sl': sl,
        'tp': tp,
        'grade': grade,
        'ev_r': null,
        'valid_until': validUntil == null ? null : isoZ(validUntil),
        'events': const [],
      },
    };

/// `data` of an `ai_setup` notification (docs/notifications.md "Content")
Map<String, Object?> aiSetupData({
  required String setupId,
  String state = 'ARMED',
  String direction = 'buy',
  double? entry = 2400.5,
  double? sl = 2396.0,
  double? tp = 2407.25,
  double? rMultiple = 1.5,
  double? probability,
  String? grade,
  DateTime? validUntil,
  Object? reason,
  bool late = false,
  String? explanation,
  Map<String, Object?>? size,
  String instrumentId = kTestGoldId,
  String symbol = 'XAU/USD',
  DateTime? at,
}) =>
    {
      'setup_id': setupId,
      'state': state,
      'transition': {'from': null, 'to': state, 'at': isoZ(at ?? kTestNow), 'reason': null, 'realized_r': null},
      'direction': direction,
      'instrument': {'id': instrumentId, 'symbol': symbol, 'source': 'fxpro', 'price_precision': 2},
      'profile': 'intraday',
      'entry': entry,
      'sl': sl,
      'tp': tp,
      'r_multiple': rMultiple,
      'probability': probability,
      'ev_r': null,
      'grade': grade,
      'valid_until': validUntil == null ? null : isoZ(validUntil),
      'reason': reason,
      'realized_r': null,
      'late': late,
      if (explanation != null) 'explanation': explanation,
      'explanation_status': explanation == null ? 'unavailable' : 'available',
      if (size != null) 'size': size,
    };

/// A `NotificationRead` of type `ai_setup`
Map<String, Object?> aiNotificationJson(String id, Map<String, Object?> data, {DateTime? createdAt}) => {
      'id': id,
      'type': 'ai_setup',
      'title': 'BUY setup XAU/USD: entry 2,400.50',
      'body': 'Stop 2,396.00 · Target 2,407.25',
      'data': data,
      'severity': 'warning',
      'created_at': isoZ(createdAt ?? kTestNow),
      'read_at': null,
    };

/// A live frame `ai_setup` on `ai:setups:<id>`
Map<String, Object?> aiSetupFrame({
  required String setupId,
  String to = 'ARMED',
  String? from,
  String direction = 'buy',
  double? entry = 2400.5,
  double? sl = 2396.0,
  double? tp = 2407.25,
  DateTime? validUntil,
  String instrumentId = kTestGoldId,
  DateTime? at,
  bool withTopic = true,
}) =>
    {
      'type': 'ai_setup',
      if (withTopic) 'topic': 'ai:setups:$instrumentId',
      'setup': {
        'setup_id': setupId,
        'state': to,
        'direction': direction,
        'entry': entry,
        'sl': sl,
        'tp': tp,
        'r_multiple': 1.5,
        'probability': null,
        'grade': null,
        'valid_until': validUntil == null ? null : isoZ(validUntil),
      },
      'transition': {'setup_id': setupId, 'from': from, 'to': to, 'at': isoZ(at ?? kTestNow), 'reason': null, 'realized_r': null},
    };

/// An in-memory server for the AI setup routes. [fail] answers first (null = normal).
final class FakeAiSetupsServer {
  FakeAiSetupsServer({
    List<Map<String, Object?>>? predictions,
    List<Map<String, Object?>>? notifications,
    Set<String>? follows,
    Map<String, Map<String, Object?>>? details,
    this.sizeReply,
    this.explanation,
  })  : predictions = predictions ?? [],
        notifications = notifications ?? [],
        follows = follows ?? {},
        details = details ?? {} {
    adapter = FakeApiAdapter(_handle);
  }

  late final FakeApiAdapter adapter;
  final List<Map<String, Object?>> predictions;
  final List<Map<String, Object?>> notifications;
  final Set<String> follows;

  /// `ai:<id>` → PredictionDetail
  final Map<String, Map<String, Object?>> details;
  FakeReply? sizeReply;

  /// lang → text (null = unavailable)
  Map<String, String?>? explanation;
  FakeReply? Function(RequestOptions o)? fail;

  /// Holds the next follow PUT / DELETE until completed (optimistic UI checks)
  Completer<void>? holdFollow;

  List<RequestOptions> sent(String method, String pathEnd) => [
        for (final r in adapter.requests)
          if (r.method == method && Uri.decodeFull(r.uri.path).endsWith(pathEnd)) r,
      ];

  Future<FakeReply> _handle(RequestOptions o) async {
    if (fail?.call(o) case final reply?) return reply;
    final path = Uri.decodeFull(o.uri.path);
    final q = o.uri.queryParameters;
    if (o.method == 'GET' && path.endsWith('/predictions')) {
      final offset = int.tryParse(q['offset'] ?? '') ?? 0;
      final limit = int.tryParse(q['limit'] ?? '') ?? 50;
      final items = predictions.skip(offset).take(limit).toList();
      return FakeReply(200, {'items': items, 'total': predictions.length});
    }
    if (o.method == 'GET' && path.contains('/predictions/')) {
      final id = path.substring(path.indexOf('/predictions/') + '/predictions/'.length);
      final detail = details[id];
      return detail == null ? const FakeReply(404, {'detail': 'Not found'}) : FakeReply(200, detail);
    }
    if (o.method == 'GET' && path.endsWith('/me/notifications')) {
      return FakeReply(200, {'items': notifications, 'total': notifications.length, 'limit': 50, 'offset': 0});
    }
    if (path.endsWith('/me/ai/follows') && o.method == 'GET') {
      return FakeReply(200, [
        for (final id in follows)
          {'instrument_id': id, 'profile': 'intraday', 'min_grade': null, 'created_at': isoZ(kTestNow), 'min_grade_active': false},
      ]);
    }
    if (path.contains('/me/ai/follows/')) {
      if (holdFollow case final hold?) await hold.future;
      final id = path.split('/me/ai/follows/').last.split('/').first;
      if (o.method == 'PUT') {
        follows.add(id);
        return FakeReply(200, {'instrument_id': id, 'profile': 'intraday', 'min_grade': null, 'created_at': isoZ(kTestNow), 'min_grade_active': false});
      }
      if (o.method == 'DELETE') {
        return follows.remove(id) ? const FakeReply(204) : const FakeReply(404, {'detail': 'Not followed'});
      }
    }
    if (path.endsWith('/size')) {
      return sizeReply ?? const FakeReply(409, {'detail': 'The setup has no prices'});
    }
    if (path.endsWith('/explanation')) {
      final lang = q['lang'] ?? 'en';
      final text = explanation?[lang];
      final id = path.split('/ai/setups/').last.split('/').first;
      return FakeReply(200, {
        'setup_id': id,
        'lang': lang,
        'explanation': text,
        'explanation_status': text == null ? 'unavailable' : 'verified',
      });
    }
    return const FakeReply(404, {'detail': 'Not found'});
  }
}

final class TestAppActive extends AppActiveNotifier {
  @override
  bool build() => true;
}

/// Gold real (resolver) + `markets` + `aiSetups` (+ `realtime` with a fake socket)
List<Override> aiSetupsOverrides(
  FakeAiSetupsServer server, {
  Map<String, String> real = const {'XAU/USD': kTestGoldId},
  bool aiSetups = true,
  FakeRealtimeConnector? connector,
  FakeRealtimeTimers? timers,
}) =>
    [
      apiConfigProvider.overrideWithValue(ApiConfig(
        baseUrl: kTestApiBaseUrl,
        realApi: {
          ApiFeature.markets,
          if (aiSetups) ApiFeature.aiSetups,
          if (connector != null) ApiFeature.realtime,
        },
      )),
      apiClientProvider.overrideWithValue(fakeApiClient(server.adapter)),
      instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: real)),
      if (connector != null) realtimeConnectorProvider.overrideWithValue(connector.call),
      if (timers != null) realtimeTimersProvider.overrideWithValue(timers),
      appActiveProvider.overrideWith(TestAppActive.new),
    ];
