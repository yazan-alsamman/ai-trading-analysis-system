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

/// `PredictionStats` as the server builds it from [items] (`generated_at >= from`)
Map<String, Object?> predictionStatsFrom(List<Map<String, Object?>> items, {DateTime? from}) {
  final rows = [
    for (final p in items)
      if (from == null || !DateTime.parse(p['generated_at']! as String).isBefore(from)) p,
  ];
  int count(String outcome) => rows.where((p) => p['outcome'] == outcome).length;
  final tp = count('tp_hit'), sl = count('sl_hit'), expired = count('expired'), open = count('open');
  final rs = [
    for (final p in rows)
      if ((p['outcome'] == 'tp_hit' || p['outcome'] == 'sl_hit') && p['realized_r'] != null) (p['realized_r']! as num).toDouble(),
  ];
  return predictionStatsJson(
    total: rows.length,
    open: open,
    tp: tp,
    sl: sl,
    expired: expired,
    meanR: rs.isEmpty ? null : rs.reduce((a, b) => a + b) / rs.length,
  );
}

/// `PredictionStats` (backend/app/schemas/predictions.py)
Map<String, Object?> predictionStatsJson({
  int total = 0,
  int open = 0,
  int tp = 0,
  int sl = 0,
  int expired = 0,
  int excluded = 0,
  double? meanR,
}) =>
    {
      'total': total,
      'resolved': tp + sl + expired,
      'open': open,
      'hit_rate': tp + sl == 0 ? null : tp / (tp + sl),
      'tp_hit_count': tp,
      'sl_hit_count': sl,
      'expired_count': expired,
      'excluded_count': excluded,
      'mean_realized_r': meanR,
      'mean_return_pct': null,
      'with_probability': 0,
      'mean_predicted': null,
      'brier_score': null,
      'calibration': const [],
      'by_strategy': [
        if (total > 0)
          {'source': 'ai', 'strategy_key': 'intraday', 'total': total, 'resolved': tp + sl + expired, 'hit_rate': tp + sl == 0 ? null : tp / (tp + sl)},
      ],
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

/// `TakeRead` (B10 "I took this trade")
Map<String, Object?> aiTakeJson({
  required String setupId,
  double? lots = 0.25,
  double? riskAmount = 112.5,
  double? entryPrice,
  DateTime? takenAt,
  DateTime? closedAt,
  double? realizedR,
  double? pnl,
  String? closeReason,
}) =>
    {
      'setup_id': setupId,
      'taken_at': isoZ(takenAt ?? kTestNow),
      'lots': lots,
      'risk_amount': riskAmount,
      'entry_price': entryPrice,
      'closed_at': closedAt == null ? null : isoZ(closedAt),
      'realized_r': realizedR,
      'pnl': pnl,
      'close_reason': closeReason,
    };

/// `AITradeRead` = the take + the setup now (state, prices, exit)
Map<String, Object?> aiTradeJson({
  required String setupId,
  String state = 'ACTIVE',
  String direction = 'buy',
  double? entry = 2400.5,
  double? sl = 2396.0,
  double? tp = 2407.25,
  double? lots = 0.25,
  DateTime? takenAt,
  DateTime? closedAt,
  double? realizedR,
  double? pnl,
  String instrumentId = kTestGoldId,
}) =>
    {
      ...aiTakeJson(
        setupId: setupId,
        lots: lots,
        takenAt: takenAt,
        closedAt: closedAt,
        realizedR: realizedR,
        pnl: pnl,
        closeReason: closedAt == null ? null : (realizedR != null && realizedR > 0 ? 'tp_hit' : 'sl_hit'),
      ),
      'instrument_id': instrumentId,
      'profile': 'intraday',
      'direction': direction,
      'state': state,
      'entry': entry,
      'sl': sl,
      'tp': tp,
      'exit_type': null,
      'exit_reason': null,
      'exit_label': null,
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
    Map<String, String>? setupStates,
    Map<String, Map<String, Object?>>? takes,
    List<Map<String, Object?>>? trades,
    this.tradesReply,
    this.statsReply,
  })  : predictions = predictions ?? [],
        notifications = notifications ?? [],
        follows = follows ?? {},
        details = details ?? {},
        setupStates = setupStates ?? {},
        takes = takes ?? {},
        trades = trades ?? [] {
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

  /// MOBILE-16: `/size` waits for this (the device preview shows meanwhile)
  Completer<void>? holdSize;

  /// B10: setup_id → state for take / untake (default ARMED)
  final Map<String, String> setupStates;

  /// B10: setup_id → `TakeRead` (the user's takes)
  final Map<String, Map<String, Object?>> takes;

  /// B10: `GET /me/ai/trades` items, newest first ([tradesReply] answers first)
  final List<Map<String, Object?>> trades;
  FakeReply? tradesReply;

  /// MOBILE-AI-STATS: `GET /predictions/stats` answer; null = computed from
  /// [predictions] (with `from`), like the server
  FakeReply? statsReply;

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
    if (o.method == 'GET' && path.endsWith('/predictions/stats')) {
      if (statsReply case final reply?) return reply;
      final from = q['from'] == null ? null : DateTime.parse(q['from']!);
      return FakeReply(200, predictionStatsFrom(predictions, from: from));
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
    if (path.endsWith('/take')) {
      final id = path.split('/ai/setups/').last.split('/take').first;
      final state = setupStates[id] ?? 'ARMED';
      if (o.method == 'POST') {
        if (takes[id] case final existing?) return FakeReply(200, existing);
        if (state != 'ARMED' && state != 'ACTIVE') {
          return FakeReply(409, {'detail': 'a $state setup cannot be taken (ARMED or ACTIVE)'});
        }
        final body = o.data is Map ? o.data as Map : const {};
        final take = aiTakeJson(
          setupId: id,
          lots: (body['lots'] as num?)?.toDouble() ?? 0.25,
          entryPrice: (body['entry_price'] as num?)?.toDouble(),
        );
        takes[id] = take;
        return FakeReply(201, take);
      }
      if (o.method == 'DELETE') {
        if (!takes.containsKey(id)) return const FakeReply(404, {'detail': 'You have not taken this setup'});
        if (const {'CLOSED', 'EXPIRED', 'INVALIDATED'}.contains(state)) {
          return FakeReply(409, {'detail': 'the setup is $state: its take is final'});
        }
        takes.remove(id);
        return const FakeReply(204);
      }
    }
    if (o.method == 'GET' && path.endsWith('/me/ai/trades')) {
      if (tradesReply case final reply?) return reply;
      final offset = int.tryParse(q['offset'] ?? '') ?? 0;
      final limit = int.tryParse(q['limit'] ?? '') ?? 50;
      return FakeReply(200, {
        'items': trades.skip(offset).take(limit).toList(),
        'total': trades.length,
        'limit': limit,
        'offset': offset,
      });
    }
    if (path.endsWith('/size')) {
      if (holdSize case final hold?) await hold.future;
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

/// Gold resolved + [server] as the API (+ the real socket on a fake connector)
List<Override> aiSetupsOverrides(
  FakeAiSetupsServer server, {
  Map<String, String> real = const {'XAU/USD': kTestGoldId},
  FakeRealtimeConnector? connector,
  FakeRealtimeTimers? timers,
}) =>
    [
      apiConfigProvider.overrideWithValue(const ApiConfig(baseUrl: kTestApiBaseUrl)),
      apiClientProvider.overrideWithValue(fakeApiClient(server.adapter)),
      if (connector != null) realtimeClientProvider.overrideWith(createRealtimeClient),
      instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: real)),
      if (connector != null) realtimeConnectorProvider.overrideWithValue(connector.call),
      if (timers != null) realtimeTimersProvider.overrideWithValue(timers),
      appActiveProvider.overrideWith(TestAppActive.new),
    ];
