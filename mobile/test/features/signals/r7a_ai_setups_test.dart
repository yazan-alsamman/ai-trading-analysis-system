// R7a: real AI setups (XAU/USD): parsing, follow, the Signals section, the
// setup detail, the Market chart, the Home badge, notifications and live frames.
// Fake Dio + fake realtime connector only (test/helpers); never the network.

import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/clock.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/database/app_database_holder.dart';
import 'package:trading_app/core/database/database_providers.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/auth/auth_state.dart';
import 'package:trading_app/features/markets/widgets/price_chart.dart';
import 'package:trading_app/features/notifications/data/notifications_repository.dart';
import 'package:trading_app/features/notifications/models/app_notification.dart';
import 'package:trading_app/features/signals/data/ai_setups_repository.dart';
import 'package:trading_app/features/signals/models/ai_setup.dart';
import 'package:trading_app/core/widgets/direction_badge.dart';
import 'package:trading_app/features/signals/view_models/ai_setups_view_model.dart';
import 'package:trading_app/features/signals/views/ai_setup_detail_screen.dart';
import 'package:trading_app/features/signals/widgets/ai_setup_widgets.dart';
import 'package:trading_app/features/signals/widgets/ai_setups_section.dart';
import 'package:trading_app/models/user_model.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_notifications.dart';
import '../../helpers/fake_realtime.dart';
import '../../helpers/fake_risk_profile.dart';
import '../../helpers/test_app.dart';

const _liveId = 'xauusd-intraday-buy:1h:low:202610211400:2400.5';
const _tpId = 'xauusd-intraday-buy:1h:low:202610201000:2391.2';
const _sl1Id = 'xauusd-intraday-sell:1h:low:202610191200:2405.0';
const _sl2Id = 'xauusd-intraday-buy:1h:low:202610181500:2380.4';

/// The 3 setups the user saw on the server (1 tp_hit +0.41 R, 2 sl_hit)
List<Map<String, Object?>> _pastThree() => [
      predictionJson(
        setupId: _tpId,
        realizedR: 0.41,
        generatedAt: kTestNow.subtract(const Duration(days: 1)),
        resolvedAt: kTestNow.subtract(const Duration(hours: 20)),
      ),
      predictionJson(
        setupId: _sl1Id,
        direction: 'sell',
        outcome: 'sl_hit',
        realizedR: -1.02,
        generatedAt: kTestNow.subtract(const Duration(days: 2)),
        resolvedAt: kTestNow.subtract(const Duration(days: 2, hours: -3)),
      ),
      predictionJson(
        setupId: _sl2Id,
        outcome: 'sl_hit',
        realizedR: -1.01,
        generatedAt: kTestNow.subtract(const Duration(days: 3)),
        resolvedAt: kTestNow.subtract(const Duration(days: 3, hours: -2)),
      ),
    ];

Map<String, Object?> _armed({
  String id = _liveId,
  Duration validFor = const Duration(hours: 2),
  String state = 'ARMED',
  double? probability,
  String? grade,
  Object? reason,
  bool late = false,
}) =>
    aiNotificationJson(
      'n-$id-$state',
      aiSetupData(
        setupId: id,
        state: state,
        validUntil: kTestNow.add(validFor),
        probability: probability,
        grade: grade,
        reason: reason,
        late: late,
      ),
    );

/// Section titles (Eyebrow) are upper case in English
Finder _eyebrow(String text) => find.text(text.toUpperCase());

class _Offline extends NetworkStatusViewModel {
  @override
  NetworkStatus build() => NetworkStatus.offline;
}

Future<FakeAiSetupsServer> _pump(
  WidgetTester tester,
  String route, {
  FakeAiSetupsServer? server,
  String locale = 'en',
  String theme = 'light',
  Map<String, Object> prefs = const {},
  List<Override> extra = const [],
  bool aiSetups = true,
  double height = 2400,
}) async {
  usePhoneSize(tester, height: height);
  final s = server ?? FakeAiSetupsServer();
  await tester.pumpWidget(await testScope(
    TestApp(initialRoute: route),
    locale: locale,
    prefs: {themeModeStorageKey: theme, ...prefs},
    overrides: [...aiSetupsOverrides(s, real: aiSetups ? const {'XAU/USD': kTestGoldId} : const <String, String>{}), ...extra],
  ));
  await tester.pumpAndSettle();
  return s;
}

/// A container on the fake server (provider tests)
Future<ProviderContainer> _container(
  FakeAiSetupsServer server, {
  bool offline = false,
  FakeRealtimeConnector? connector,
  FakeRealtimeTimers? timers,
}) async {
  SharedPreferences.setMockInitialValues({});
  FlutterSecureStorage.setMockInitialValues({'app_locale': 'en', 'auth_token': 'access-1', 'auth_refresh_token': 'r1'});
  final prefs = await SharedPreferences.getInstance();
  final c = ProviderContainer(overrides: [
    sharedPreferencesProvider.overrideWithValue(prefs),
    authStateProvider.overrideWithValue(const SignedIn(UserModel(id: 'u1', email: 'trader@example.com'))),
    connectivityOverride(),
    clockProvider.overrideWith((ref) => Stream.value(kTestNow)),
    appDatabaseProvider.overrideWith((ref) {
      final holder = AppDatabaseHolder.memory();
      ref.onDispose(holder.close);
      return holder;
    }),
    if (offline) networkStatusProvider.overrideWith(_Offline.new),
    ...aiSetupsOverrides(server, connector: connector, timers: timers),
  ]);
  addTearDown(c.dispose);
  c.listen(clockProvider, (_, __) {});
  c.listen(networkStatusProvider, (_, __) {});
  c.listen(aiSetupSymbolsProvider, (_, __) {});
  await c.read(clockProvider.future);
  // the resolver first (the real instruments + their server ids)
  await c.read(aiInstrumentIdProvider('XAU/USD').future);
  await pumpEventQueue();
  return c;
}

final class _OneNotification implements NotificationsRepository {
  _OneNotification(this.item);

  final AppNotification item;

  @override
  Future<List<AppNotification>> list({required String languageCode}) async => [item];
  @override
  Future<NotificationsPage> page({required String languageCode, required int offset}) async =>
      NotificationsPage(items: offset == 0 ? [item] : const [], hasMore: false, nextOffset: 1);
  @override
  Future<int?> unreadCount() async => null;
  @override
  Future<void> setRead(String id, {required bool read}) async {}
  @override
  Future<void> markAllRead() async {}
  @override
  Future<void> delete(String id) async {}
}

void main() {
  // ── Parsing ─────────────────────────────────────────────────

  group('parsing', () {
    test('predictions: every outcome, signed R, prediction id ai:<setup_id> → setup id; unknown outcome kept', () {
      AiSetup parse(Map<String, Object?> j) => aiSetupFromPrediction(Json(j))!;
      final tp = parse(predictionJson(setupId: _tpId));
      expect(tp.setupId, _tpId);
      expect(tp.predictionId, 'ai:$_tpId');
      expect(tp.direction, SignalDirection.long);
      expect(tp.outcome, AiSetupOutcome.tpHit);
      expect(tp.state, AiSetupState.closed);
      expect(tp.realizedR, 0.41);
      expect(tp.riskReward, 1.5);
      expect(tp.probability, isNull);
      expect(tp.symbol, 'XAU/USD');
      expect(tp.instrumentId, kTestGoldId);

      final sl = parse(predictionJson(setupId: _sl1Id, direction: 'sell', outcome: 'sl_hit', realizedR: -1.02));
      expect((sl.direction, sl.outcome, sl.realizedR), (SignalDirection.short, AiSetupOutcome.slHit, -1.02));
      final expired = parse(predictionJson(setupId: 'e', outcome: 'expired', realizedR: null));
      expect((expired.outcome, expired.state), (AiSetupOutcome.expired, AiSetupState.expired));
      final open = parse(predictionJson(setupId: 'o', outcome: 'open', realizedR: null));
      expect(open.outcome, AiSetupOutcome.open);
      final odd = parse(predictionJson(setupId: 'x', outcome: 'cancelled_by_admin'));
      expect(odd.outcome, AiSetupOutcome.unknown);
      expect(odd.outcomeRaw, 'cancelled_by_admin');
    });

    test('predictions: invalid items are dropped (other source, bad direction, no id)', () {
      expect(aiSetupFromPrediction(Json(predictionJson(setupId: 'a', source: 'expert'))), isNull);
      expect(aiSetupFromPrediction(Json(predictionJson(setupId: 'a', direction: 'sideways'))), isNull);
      expect(aiSetupFromPrediction(const Json({'source': 'ai', 'direction': 'buy'})), isNull);
    });

    test('prediction detail: the ai object adds state, prices, grade and validity', () {
      final detail = predictionDetailJson(predictionJson(setupId: _tpId), grade: 'A', validUntil: kTestNow);
      final s = aiSetupFromPredictionDetail(Json(detail))!;
      expect((s.state, s.entry, s.sl, s.tp, s.grade), (AiSetupState.closed, 2400.5, 2396.0, 2407.25, 'A'));
      expect(s.validUntil, kTestNow);
    });

    test('ai_setup notification data: every state, nulls, reasons, size, explanation; invalid dropped', () {
      for (final (raw, state) in [
        ('DEVELOPING', AiSetupState.developing),
        ('ARMED', AiSetupState.armed),
        ('ACTIVE', AiSetupState.active),
        ('CLOSED', AiSetupState.closed),
        ('EXPIRED', AiSetupState.expired),
        ('INVALIDATED', AiSetupState.invalidated),
        ('PAUSED_BY_OPS', AiSetupState.unknown),
      ]) {
        final s = aiSetupFromNotificationData(Json(aiSetupData(setupId: 'a', state: raw)))!;
        expect(s.state, state, reason: raw);
        expect(s.stateRaw, raw);
      }
      final bare = aiSetupFromNotificationData(Json(aiSetupData(setupId: 'a', entry: null, sl: null, tp: null)))!;
      expect((bare.entry, bare.sl, bare.tp, bare.probability, bare.grade, bare.explanation, bare.size),
          (null, null, null, null, null, null, null));
      expect(bare.reasons, isEmpty);
      expect(bare.hasLevels, isFalse);

      final one = aiSetupFromNotificationData(Json(aiSetupData(setupId: 'a', reason: 'Breakout above the range')))!;
      expect(one.reasons, ['Breakout above the range']);
      final many = aiSetupFromNotificationData(Json(aiSetupData(setupId: 'a', reason: ['r1', ' ', 'r2'])))!;
      expect(many.reasons, ['r1', 'r2']);

      final full = aiSetupFromNotificationData(Json(aiSetupData(
        setupId: 'a',
        probability: 0.74,
        grade: 'B',
        late: true,
        explanation: 'Price broke the range.',
        size: {'lots': 0.12, 'risk_amount': 50, 'currency': 'USD', 'feasible': true, 'warnings': ['Spread is wide']},
        validUntil: kTestNow,
      )))!;
      expect((full.probability, full.grade, full.late, full.explanation), (0.74, 'B', true, 'Price broke the range.'));
      expect((full.size!.lots, full.size!.riskAmount, full.size!.currency), (0.12, 50.0, 'USD'));
      expect(full.size!.warnings, ['Spread is wide']);
      expect(full.symbol, 'XAU/USD');
      expect(full.instrumentId, kTestGoldId);

      expect(aiSetupFromNotificationData(Json(aiSetupData(setupId: 'a', size: {'error': 'no profile'})))!.size, isNull);
      expect(aiSetupFromNotificationData(Json(aiSetupData(setupId: ' '))), isNull);
      expect(aiSetupFromNotificationData(Json(aiSetupData(setupId: 'a', direction: '?'))), isNull);
      expect(aiSetupFromNotification(Json(notificationJson(id: 'x'))), isNull, reason: 'not an ai_setup');
    });

    test('live frame: transition.to wins over setup.state; other frames ignored; newest per setup', () {
      final s = aiSetupFromFrame(aiSetupFrame(setupId: 'a', from: 'ARMED', to: 'ACTIVE'), instrumentId: kTestGoldId)!;
      expect((s.state, s.instrumentId, s.entry), (AiSetupState.active, kTestGoldId, 2400.5));
      expect(aiSetupFromFrame({'type': 'candle'}), isNull);

      final newestFirst = [
        aiSetupFromNotificationData(Json(aiSetupData(setupId: 'a', state: 'ACTIVE', entry: null)))!,
        aiSetupFromNotificationData(Json(aiSetupData(setupId: 'a', state: 'ARMED')))!,
      ];
      final merged = latestPerSetup(newestFirst).single;
      expect(merged.state, AiSetupState.active);
      expect(merged.entry, 2400.5, reason: 'the older ARMED fills what the newer one lacks');
    });

    test('history summary counts the loaded history only; small sample under 10', () {
      final items = [for (final j in _pastThree()) aiSetupFromPrediction(Json(j))!];
      final s = AiSetupHistorySummary.of(items);
      expect((s.total, s.targetHits, s.stopHits, s.expired, s.isSmallSample), (3, 1, 2, 0, true));
    });

    test('notification DTO keeps data.setup_id (tap opens the setup)', () {
      final n = NotificationDto(Json(_armed())).toDomain()!;
      expect(n.type, 'ai_setup');
      expect(n.setupId, _liveId);
      expect(n.withRead(true).setupId, _liveId);
    });
  });

  // ── Data + view models ───────────────────────────────────────

  group('repository + view models', () {
    test('gold not listed by the server → no AI instrument, nothing requested', () async {
      final server = FakeAiSetupsServer(predictions: _pastThree());
      SharedPreferences.setMockInitialValues({});
      final prefs = await SharedPreferences.getInstance();
      final c = ProviderContainer(overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        authStateProvider.overrideWithValue(const SignedIn(UserModel(id: 'u1', email: 'a@b.c'))),
        connectivityOverride(),
        ...aiSetupsOverrides(server, real: const {}),
      ]);
      addTearDown(c.dispose);
      expect(c.read(aiSetupSymbolsProvider), isEmpty);
      expect(server.adapter.requests, isEmpty);
    });

    test('history: source=ai + the resolver id + paging; dedupe on load more', () async {
      final many = [
        for (var i = 0; i < 25; i++)
          predictionJson(setupId: 's$i', outcome: i.isEven ? 'tp_hit' : 'sl_hit', realizedR: i.isEven ? 1.0 : -1.0),
      ];
      final server = FakeAiSetupsServer(predictions: many);
      final c = await _container(server);
      c.listen(aiSetupHistoryViewModelProvider('XAU/USD'), (_, __) {});
      final first = await c.read(aiSetupHistoryViewModelProvider('XAU/USD').future);
      expect(first.items, hasLength(20));
      expect(first.hasMore, isTrue);
      final q = server.sent('GET', '/predictions').single.uri.queryParameters;
      expect(q['source'], 'ai');
      expect(q['instrument_id'], kTestGoldId, reason: 'from the resolver, never hard-coded');
      expect(q['limit'], '20');

      await c.read(aiSetupHistoryViewModelProvider('XAU/USD').notifier).loadMore();
      final all = c.read(aiSetupHistoryViewModelProvider('XAU/USD')).value!;
      expect(all.items, hasLength(25));
      expect(all.hasMore, isFalse);
      expect(server.sent('GET', '/predictions').last.uri.queryParameters['offset'], '20');
      expect(all.summary.isSmallSample, isFalse);
    });

    test('follow: optimistic on, server PUT on the resolver id; off = DELETE', () async {
      final server = FakeAiSetupsServer()..holdFollow = Completer<void>();
      final c = await _container(server);
      final p = aiFollowViewModelProvider('XAU/USD');
      c.listen(p, (_, __) {});
      expect(await c.read(p.future), isFalse);

      final pending = c.read(p.notifier).setFollowing(true);
      await pumpEventQueue();
      expect(c.read(p).value, isTrue, reason: 'optimistic');
      server.holdFollow!.complete();
      await pending;
      expect(server.sent('PUT', '/me/ai/follows/$kTestGoldId/intraday'), hasLength(1));
      expect(server.follows, {kTestGoldId});

      server.holdFollow = null;
      await c.read(p.notifier).setFollowing(false);
      expect(c.read(p).value, isFalse);
      expect(server.sent('DELETE', '/me/ai/follows/$kTestGoldId/intraday'), hasLength(1));
    });

    test('follow: a failure reverts and reports; offline throws without a request', () async {
      final server = FakeAiSetupsServer()..fail = (o) => o.method == 'PUT' ? const FakeReply(500, {'detail': 'x'}) : null;
      final c = await _container(server);
      final p = aiFollowViewModelProvider('XAU/USD');
      c.listen(p, (_, __) {});
      await c.read(p.future);
      await expectLater(c.read(p.notifier).setFollowing(true), throwsA(anything));
      expect(c.read(p).value, isFalse, reason: 'reverted');

      final offlineServer = FakeAiSetupsServer();
      final o = await _container(offlineServer, offline: true);
      o.listen(p, (_, __) {});
      await o.read(p.future);
      await expectLater(o.read(p.notifier).setFollowing(true), throwsA(isA<AiSetupsOfflineException>()));
      expect(offlineServer.sent('PUT', '/intraday'), isEmpty);
      expect(o.read(p).value, isFalse);
    });

    test('current setup: ARMED / ACTIVE before valid_until only', () async {
      final server = FakeAiSetupsServer(notifications: [
        _armed(id: 'gone', validFor: const Duration(minutes: -1)),
        _armed(id: 'closed', state: 'CLOSED'),
      ]);
      final c = await _container(server);
      c.listen(aiSetupsStoreProvider, (_, __) {});
      await c.read(aiSetupsStoreProvider.future);
      expect(c.read(currentAiSetupProvider('XAU/USD')), isNull);
      expect(server.sent('GET', '/me/notifications').single.uri.queryParameters['type'], 'ai_setup');

      final armed = aiSetupFromNotification(Json(_armed()))!;
      expect(c.read(aiSetupsStoreProvider.notifier).applyLive(armed), isTrue);
      expect(c.read(currentAiSetupProvider('XAU/USD'))?.setupId, _liveId);
      // the same setup + state again: once only; an older state never wins
      expect(c.read(aiSetupsStoreProvider.notifier).applyLive(armed), isFalse);
      final active = aiSetupFromNotification(Json(_armed(state: 'ACTIVE')))!;
      expect(c.read(aiSetupsStoreProvider.notifier).applyLive(active), isTrue);
      expect(c.read(aiSetupsStoreProvider.notifier).applyLive(armed), isFalse);
      expect(c.read(currentAiSetupProvider('XAU/USD'))?.state, AiSetupState.active);
      expect(c.read(currentAiSetupProvider('EUR/USD')), isNull);
    });

    test('size from the server; 422 → the server reason + needs a risk profile; 409 → not available', () async {
      final server = FakeAiSetupsServer(
        sizeReply: const FakeReply(200, {
          'setup_id': _liveId,
          'lots': 0.25,
          'risk_amount': 100,
          'margin_required': 450.5,
          'feasible': false,
          'warnings': ['Below the broker minimum'],
          'inputs': {'balance': 10000, 'currency': 'USD'},
        }),
      );
      final c = await _container(server);
      final p = aiSetupSizeProvider(_liveId);
      c.listen(p, (_, __) {});
      final ready = await c.read(p.future) as AiSizeReady;
      expect((ready.size.lots, ready.size.riskAmount, ready.size.currency, ready.size.marginRequired, ready.size.feasible),
          (0.25, 100.0, 'USD', 450.5, false));
      expect(server.sent('GET', '/ai/setups/$_liveId/size'), hasLength(1));

      server.sizeReply = const FakeReply(422, {'detail': 'Your risk profile has no balance'});
      c.invalidate(p);
      final needs = await c.read(p.future) as AiSizeUnavailable;
      expect(needs.message, 'Your risk profile has no balance');
      expect(needs.needsRiskProfile, isTrue);

      server.sizeReply = null;
      c.invalidate(p);
      final notNow = await c.read(p.future) as AiSizeUnavailable;
      expect(notNow.needsRiskProfile, isFalse);
    });

    test('explanation in the app language; unavailable or an error → null', () async {
      final server = FakeAiSetupsServer(explanation: {'ar': 'السعر كسر النطاق.', 'en': null});
      final c = await _container(server);
      final ar = aiSetupExplanationProvider((setupId: _liveId, language: 'ar'));
      final en = aiSetupExplanationProvider((setupId: _liveId, language: 'en'));
      c.listen(ar, (_, __) {});
      c.listen(en, (_, __) {});
      expect(await c.read(ar.future), 'السعر كسر النطاق.');
      expect(await c.read(en.future), isNull);
      expect(server.sent('GET', '/explanation').map((r) => r.uri.queryParameters['lang']), containsAll(['ar', 'en']));

      server.fail = (o) => o.uri.path.endsWith('/explanation') ? const FakeReply(500, {'detail': 'x'}) : null;
      c.invalidate(ar);
      expect(await c.read(ar.future), isNull);
    });

    test('live: subscribe ai_setups with the resolver id while watched; a frame updates once; resync reloads',
        () async {
      final timers = FakeRealtimeTimers();
      final connector = FakeRealtimeConnector(timers: timers);
      final server = FakeAiSetupsServer();
      final c = await _container(server, connector: connector, timers: timers);
      c.listen(aiSetupsStoreProvider, (_, __) {});
      await c.read(aiSetupsStoreProvider.future);
      final sub = c.listen(aiSetupsLiveProvider('XAU/USD'), (_, __) {});
      await flushRealtime();
      await flushRealtime();
      final subscribe = connector.last.ops.where((o) => o['op'] == 'subscribe').single;
      expect(subscribe, {'op': 'subscribe', 'topic': 'ai_setups', 'instrument_id': kTestGoldId});

      var changes = 0;
      c.listen(currentAiSetupProvider('XAU/USD'), (_, __) => changes++);
      final frame = aiSetupFrame(setupId: _liveId, validUntil: kTestNow.add(const Duration(hours: 1)));
      connector.last
        ..push(frame)
        ..push(frame);
      await flushRealtime();
      final current = c.read(currentAiSetupProvider('XAU/USD'))!;
      expect((current.setupId, current.symbol, current.state), (_liveId, 'XAU/USD', AiSetupState.armed));
      expect(changes, 1, reason: 'dedupe by setup_id + state');

      // a dropped socket: reconnect, subscribe again, reload the list once
      final before = server.sent('GET', '/me/notifications').length;
      connector.last.serverClose(1011);
      await flushRealtime();
      await timers.elapse(const Duration(seconds: 40));
      await flushRealtime();
      await flushRealtime();
      expect(connector.channels, hasLength(2));
      expect(connector.last.ops.where((o) => o['op'] == 'subscribe' && o['topic'] == 'ai_setups'), hasLength(1));
      await pumpEventQueue(times: 50);
      expect(server.sent('GET', '/me/notifications').length, before + 1);

      sub.close();
      await pumpEventQueue(times: 50);
      await flushRealtime();
      expect(connector.last.ops.where((o) => o['op'] == 'unsubscribe' && o['topic'] == 'ai_setups'), hasLength(1));
    });
  });

  // ── Signals tab ─────────────────────────────────────────────

  group('Signals section', () {
    testWidgets('not following: title, switch, one hint line; past setups with signed R and the summary',
        (tester) async {
      await _pump(tester, AppRoutes.signals, server: FakeAiSetupsServer(predictions: _pastThree()));
      // R7a2: the gold header card replaces the "AI setups · XAU/USD · 15m" title
      expect(find.text('AI setups · 15m'), findsOneWidget);
      expect(find.text('Notify me of new gold setups'), findsOneWidget);
      expect(tester.widget<SwitchListTile>(find.byType(SwitchListTile)).value, isFalse);
      expect(find.text('Follow to get new setups when the AI finds one.'), findsOneWidget);
      expect(find.textContaining('The AI checks gold every 15 minutes'), findsNothing);
      expect(find.byType(AiSetupCard), findsNothing);
      expect(find.text('No current setup. New setups reach only people who follow gold.'), findsOneWidget);

      expect(_eyebrow('Past setups'), findsOneWidget);
      // R7a2: the summary line became the "AI performance" tiles
      expect(_eyebrow('AI performance'), findsOneWidget);
      expect(find.bySemanticsLabel('3 setups'), findsOneWidget);
      expect(find.bySemanticsLabel('1 hit the target'), findsOneWidget);
      expect(find.bySemanticsLabel('2 hit the stop'), findsOneWidget);
      expect(find.text('Small sample'), findsOneWidget);
      expect(find.text('Past results only, not a promise of future results.'), findsOneWidget);
      expect(find.byType(AiPastSetupCard), findsNWidgets(3));
      expect(find.text('+0.41 R'), findsOneWidget);
      expect(find.text('−1.02 R'), findsOneWidget);
      expect(find.text('−1.01 R'), findsOneWidget);
      expect(find.text('Target hit'), findsOneWidget);
      expect(find.text('Stop hit'), findsNWidgets(2));
      // R read with sign words; direction never colour only
      expect(find.bySemanticsLabel(RegExp(r'Long, Target hit, plus 0\.41 R')), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp(r'Short, Stop hit, minus 1\.02 R')), findsOneWidget);
    });

    testWidgets('following + no current setup: the rare-setups empty state', (tester) async {
      await _pump(tester, AppRoutes.signals, server: FakeAiSetupsServer(follows: {kTestGoldId}));
      expect(tester.widget<SwitchListTile>(find.byType(SwitchListTile)).value, isTrue);
      expect(find.text('Follow to get new setups when the AI finds one.'), findsNothing);
      expect(
        find.text('The AI checks gold every 15 minutes while the market is open. '
            'Setups are rare; you’ll be notified when one appears.'),
        findsOneWidget,
      );
      expect(find.text('No past setups yet.'), findsOneWidget);
    });

    testWidgets('current ARMED setup: card with direction, state, levels, R:R, validity, late; tap opens it',
        (tester) async {
      await _pump(
        tester,
        AppRoutes.signals,
        server: FakeAiSetupsServer(follows: {kTestGoldId}, notifications: [_armed(late: true)]),
      );
      expect(_eyebrow('Current setup'), findsOneWidget);
      expect(find.text('Armed'), findsOneWidget);
      expect(find.text('2400.50'), findsOneWidget);
      expect(find.text('2396.00'), findsOneWidget);
      expect(find.text('2407.25'), findsOneWidget);
      expect(find.text('1 : 1.5'), findsOneWidget);
      // R7a2: time left instead of "Valid until <time>"
      expect(find.text('Valid for 2 h'), findsOneWidget);
      expect(find.text('Late notice: the price may have moved since.'), findsOneWidget);
      expect(find.textContaining('The AI checks gold'), findsNothing);

      await tester.tap(find.text('View setup'));
      await tester.pumpAndSettle();
      expect(find.byType(AiSetupDetailScreen), findsOneWidget);
    });

    testWidgets('a setup past valid_until or closed is not current', (tester) async {
      await _pump(
        tester,
        AppRoutes.signals,
        server: FakeAiSetupsServer(follows: {kTestGoldId}, notifications: [
          _armed(validFor: const Duration(minutes: -5)),
          _armed(id: 'other', state: 'CLOSED'),
        ]),
      );
      expect(find.byType(AiSetupCard), findsNothing);
      expect(find.textContaining('The AI checks gold'), findsOneWidget);
    });

    testWidgets('the follow switch: PUT on tap; a failure reverts with a message', (tester) async {
      final server = await _pump(tester, AppRoutes.signals);
      await tester.tap(find.byType(SwitchListTile));
      await tester.pumpAndSettle();
      expect(server.sent('PUT', '/me/ai/follows/$kTestGoldId/intraday'), hasLength(1));
      expect(tester.widget<SwitchListTile>(find.byType(SwitchListTile)).value, isTrue);

      server.fail = (o) => o.method == 'DELETE' ? const FakeReply(503, {'detail': 'busy'}) : null;
      await tester.tap(find.byType(SwitchListTile));
      await tester.pumpAndSettle();
      expect(tester.widget<SwitchListTile>(find.byType(SwitchListTile)).value, isTrue, reason: 'reverted');
      expect(find.text('That could not be changed. Try again.'), findsOneWidget);
    });

    testWidgets('offline: the switch is disabled with a reason', (tester) async {
      await _pump(tester, AppRoutes.signals, extra: [networkStatusProvider.overrideWith(_Offline.new)]);
      expect(tester.widget<SwitchListTile>(find.byType(SwitchListTile)).onChanged, isNull);
      expect(find.text('Following needs a connection.'), findsOneWidget);
    });

    // R7a2: the Signals tab is real data only (user decision 2026-12-12): a saved
    // strategy still never hides AI setups, and no simulated pair shows here.
    testWidgets('strategy filters never hide AI setups; no simulated pair in the Signals tab', (tester) async {
      final profile = {
        'method_id': 'trend_following',
        'symbols': ['EUR/USD'],
        'timeframes': ['1h'],
        'directions': ['long', 'short'],
        'min_probability': 0.5,
        'min_risk_reward': 1.0,
        'require_risk_fit': false,
      };
      await _pump(
        tester,
        AppRoutes.signals,
        server: FakeAiSetupsServer(predictions: _pastThree(), notifications: [_armed()]),
        // G1: a strategy left on the device (old key) is never read
        prefs: {'signal_profile': jsonEncode(profile)},
      );
      expect(find.text('AI setups · 15m'), findsOneWidget);
      expect(find.byType(AiSetupCard), findsOneWidget);
      expect(find.byType(AiPastSetupCard), findsNWidgets(3));
      expect(find.text('Simulated'), findsNothing);
      expect(find.text('EUR/USD'), findsNothing);
    });

    testWidgets('gold not listed: no AI setups, a calm empty state (never a simulated AI setup)', (tester) async {
      await _pump(tester, AppRoutes.signals, aiSetups: false);
      expect(find.byType(AiSetupsSection), findsOneWidget);
      expect(find.text('AI setups · 15m'), findsNothing);
      expect(_eyebrow('Past setups'), findsNothing);
      // R7a2: a calm empty state instead (never a simulated signal)
      expect(find.text('AI setups are not available'), findsOneWidget);
      expect(find.text('Simulated'), findsNothing);
    });

    testWidgets('history error → retry; load more pages', (tester) async {
      final many = [for (var i = 0; i < 22; i++) predictionJson(setupId: 'p$i', realizedR: 0.5)];
      final server = FakeAiSetupsServer(predictions: many)
        ..fail = (o) => o.uri.path.endsWith('/predictions') ? const FakeReply(500, {'detail': 'x'}) : null;
      await _pump(tester, AppRoutes.signals, server: server, height: 6000);
      expect(find.text('Past setups could not be loaded.'), findsOneWidget);
      server.fail = null;
      await tester.tap(find.text('Try again').last);
      await tester.pumpAndSettle();
      expect(find.byType(AiPastSetupCard), findsNWidgets(20));
      await tester.tap(find.text('Show more'));
      await tester.pumpAndSettle();
      expect(find.byType(AiPastSetupCard), findsNWidgets(22));
      expect(find.text('Show more'), findsNothing);
      expect(find.text('Small sample'), findsNothing);
    });
  });

  // ── Detail ──────────────────────────────────────────────────

  group('setup detail', () {
    Future<FakeAiSetupsServer> open(
      WidgetTester tester, {
      Map<String, Object?>? notification,
      FakeAiSetupsServer? server,
      String id = _liveId,
      String locale = 'en',
      String theme = 'light',
      FakeRiskProfileServer? risk,
    }) =>
        _pump(
          tester,
          AppRoutes.aiSetup(id),
          server: server ?? FakeAiSetupsServer(notifications: [notification ?? _armed()]),
          locale: locale,
          theme: theme,
          height: 3200,
          extra: [if (risk != null) riskServerOverride(risk)],
        );

    testWidgets('current setup: header, plan, chart with real levels; no Confidence / grade / reasons / explanation '
        'when the server has none', (tester) async {
      await open(tester);
      expect(find.byType(AiSetupDetailScreen), findsOneWidget);
      expect(find.text('XAU/USD'), findsWidgets);
      expect(find.text('Long'), findsOneWidget);
      expect(find.text('Armed'), findsOneWidget);
      expect(_eyebrow('The plan'), findsOneWidget);
      expect(find.text('2400.50'), findsOneWidget);
      final chart = tester.widget<PriceChart>(find.byType(PriceChart));
      expect(chart.levels, const ChartLevels(entry: 2400.5, stop: 2396.0, target: 2407.25));

      expect(_eyebrow('Confidence'), findsNothing);
      expect(find.textContaining('Grade'), findsNothing);
      expect(_eyebrow('Reasons'), findsNothing);
      expect(_eyebrow('Explanation'), findsNothing);
      expect(_eyebrow('Size this trade'), findsOneWidget);
      expect(find.text('A size is not available for this setup.'), findsNothing);
      expect(find.textContaining('Analysis only'), findsOneWidget);
    });

    testWidgets('Confidence + grade only when the server sends them (wording: probability, never guaranteed)',
        (tester) async {
      await open(tester, notification: _armed(probability: 0.74, grade: 'A'));
      expect(_eyebrow('Confidence'), findsOneWidget);
      expect(find.text('74%'), findsOneWidget);
      expect(find.text('High probability'), findsOneWidget);
      expect(find.textContaining('guarantee'), findsNothing);
      expect(find.text('Grade A'), findsOneWidget);
    });

    testWidgets('Reasons: one string → one reason', (tester) async {
      await open(tester, notification: _armed(reason: 'Price broke above the 1h range.'));
      expect(_eyebrow('Reasons'), findsOneWidget);
      expect(find.text('Price broke above the 1h range.'), findsOneWidget);
      expect(find.textContaining('More reasons'), findsNothing);
    });

    testWidgets('Reasons: a list → top 3 + More reasons', (tester) async {
      await open(tester, notification: _armed(reason: ['r1', 'r2', 'r3', 'r4', 'r5']));
      expect(find.text('r3'), findsOneWidget);
      expect(find.text('r4'), findsNothing);
      await tester.tap(find.text('More reasons (2)'));
      await tester.pumpAndSettle();
      expect(find.text('r5'), findsOneWidget);
    });

    testWidgets('Explanation shown with text; hidden when unavailable or on error', (tester) async {
      await open(
        tester,
        server: FakeAiSetupsServer(notifications: [_armed()], explanation: {'en': 'Gold broke its morning range.'}),
      );
      expect(_eyebrow('Explanation'), findsOneWidget);
      expect(find.text('Gold broke its morning range.'), findsOneWidget);
      expect(find.text('Loading the explanation…'), findsNothing);
    });

    testWidgets('Explanation hidden on a server error', (tester) async {
      final server = FakeAiSetupsServer(notifications: [_armed()], explanation: {'en': 'x'})
        ..fail = (o) => o.uri.path.endsWith('/explanation') ? const FakeReply(500, {'detail': 'x'}) : null;
      await open(tester, server: server);
      expect(_eyebrow('Explanation'), findsNothing);
    });

    // R9: رقم الخادم + المدخلات + "تقدير مش نصيحة" + "Edit my limits"؛ الهامش وتحذيرات
    // الخادم الإنجليزية مش معروضة
    testWidgets('Size from the server (limits set): lots, risk, inputs, estimate note, Edit my limits', (tester) async {
      await open(
        tester,
        risk: FakeRiskProfileServer(profile: setRiskProfileJson()),
        server: FakeAiSetupsServer(
          notifications: [_armed()],
          sizeReply: const FakeReply(200, {
            'setup_id': _liveId,
            'lots': 0.25,
            'risk_amount': 100,
            'margin_required': 450.5,
            'feasible': true,
            'warnings': ['Spread is wide right now'],
            'inputs': {'currency': 'USD', 'balance': 10000, 'risk_per_trade_pct': 1},
          }),
        ),
      );
      expect(find.text('Lots'), findsOneWidget);
      expect(find.text('0.25'), findsOneWidget);
      expect(find.text('Risk at the stop'), findsOneWidget);
      expect(find.text('100 USD'), findsOneWidget);
      expect(find.text('1% of 10,000 USD, stop 4.5 USD away'), findsOneWidget);
      expect(find.text('Estimate from your risk limits, not advice'), findsOneWidget);
      expect(find.text('Edit my limits'), findsOneWidget);
      expect(find.text('Margin needed'), findsNothing);
      expect(find.text('Spread is wide right now'), findsNothing);
    });

    testWidgets('Size: a 422 (profile cannot be used) shows the call-to-action line', (tester) async {
      await open(
        tester,
        risk: FakeRiskProfileServer(profile: setRiskProfileJson()),
        server: FakeAiSetupsServer(
          notifications: [_armed()],
          sizeReply: const FakeReply(422, {'detail': 'Set a balance in your risk profile'}),
        ),
      );
      expect(find.text('Set a balance in your risk profile'), findsNothing);
      expect(find.textContaining('Set your risk limits to see a position size for this setup'), findsOneWidget);
    });

    testWidgets('past setup (history): read-only, outcome + signed R + dates; no Size, no Confidence, no chart',
        (tester) async {
      final item = _pastThree().first;
      await open(
        tester,
        id: _tpId,
        server: FakeAiSetupsServer(
          predictions: _pastThree(),
          details: {'ai:$_tpId': predictionDetailJson(item)},
        ),
      );
      expect(_eyebrow('Outcome'), findsOneWidget);
      expect(find.text('Target hit'), findsOneWidget);
      expect(find.text('+0.41 R'), findsOneWidget);
      expect(find.textContaining('Published'), findsOneWidget);
      // R7a2: outcome card says when it opened and closed
      expect(find.textContaining(RegExp(r'^Opened .+')), findsOneWidget);
      expect(find.textContaining(RegExp(r'^Closed .+')), findsOneWidget);
      expect(find.text('This setup has ended. Its details are kept for reference only.'), findsOneWidget);
      expect(_eyebrow('Size this trade'), findsNothing);
      expect(_eyebrow('Confidence'), findsNothing);
      expect(find.byType(PriceChart), findsNothing);
      expect(find.text('2400.50'), findsOneWidget, reason: 'the levels from GET /predictions/ai:<id>');
    });

    testWidgets('unknown setup → not found', (tester) async {
      await open(tester, id: 'nope', server: FakeAiSetupsServer());
      expect(find.text('This setup was not found.'), findsOneWidget);
    });
  });

  // ── Market, Home, notifications ─────────────────────────────

  group('Home chart + AI setup line, notification tap', () {
    // G2: Home is the gold screen; its chart draws the current setup's levels
    testWidgets('Home chart: the current setup draws its levels; the AI setup line opens it', (tester) async {
      await _pump(
        tester,
        AppRoutes.home,
        server: FakeAiSetupsServer(notifications: [_armed()]),
        height: 3000,
      );
      final chart = tester.widget<PriceChart>(find.byType(PriceChart).first);
      expect(chart.levels, const ChartLevels(entry: 2400.5, stop: 2396.0, target: 2407.25));
      expect(find.text('AI setup: Buy gold'), findsOneWidget);
      await tester.tap(find.text('AI setup: Buy gold'));
      await tester.pumpAndSettle();
      expect(find.byType(AiSetupDetailScreen), findsOneWidget);
    });

    testWidgets('Home chart without a current setup: no levels, no AI setup line', (tester) async {
      await _pump(
        tester,
        AppRoutes.home,
        server: FakeAiSetupsServer(notifications: [_armed(state: 'CLOSED')], predictions: _pastThree()),
        height: 3000,
      );
      expect(tester.widget<PriceChart>(find.byType(PriceChart).first).levels, isNull);
      expect(find.textContaining('AI setup'), findsNothing);
    });

    testWidgets('Home: an expired setup shows no AI setup line', (tester) async {
      await _pump(tester, AppRoutes.home, server: FakeAiSetupsServer(notifications: [_armed(state: 'EXPIRED')]));
      expect(find.textContaining('AI setup'), findsNothing);
    });

    testWidgets('tapping an ai_setup notification opens that setup', (tester) async {
      final n = NotificationDto(Json(_armed())).toDomain()!;
      await _pump(
        tester,
        AppRoutes.notifications,
        server: FakeAiSetupsServer(notifications: [_armed()]),
        extra: [notificationsRepositoryProvider.overrideWithValue(_OneNotification(n))],
      );
      await tester.tap(find.text(n.title));
      await tester.pumpAndSettle();
      expect(find.byType(AiSetupDetailScreen), findsOneWidget);
      expect(find.text('Armed'), findsOneWidget);
    });
  });

  // ── Locales, themes, largest text ───────────────────────────

  group('EN + AR, light + dark, text scale 2.0', () {
    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('Signals section + card ($locale, $theme, 2.0)', (tester) async {
          useLargeText(tester);
          await _pump(
            tester,
            AppRoutes.signals,
            server: FakeAiSetupsServer(predictions: _pastThree(), notifications: [_armed(late: true)]),
            locale: locale,
            theme: theme,
            height: 6000,
          );
          expect(tester.takeException(), isNull);
          expect(find.byType(AiPastSetupCard), findsNWidgets(3));
          if (locale == 'ar') {
            expect(Directionality.of(tester.element(find.byType(AiSetupsSection))), TextDirection.rtl);
            expect(find.text('أعلمني بفرص الذهب الجديدة'), findsOneWidget);
          }
          final row = tester.getSize(find.byType(AiPastSetupCard).first);
          expect(row.height, greaterThanOrEqualTo(48));
        });

        testWidgets('setup detail ($locale, $theme, 2.0)', (tester) async {
          useLargeText(tester);
          await _pump(
            tester,
            AppRoutes.aiSetup(_liveId),
            server: FakeAiSetupsServer(
              notifications: [_armed(probability: 0.65, grade: 'B', reason: ['r1', 'r2', 'r3', 'r4'])],
              explanation: {'en': 'Text', 'ar': 'نص'},
              sizeReply: const FakeReply(422, {'detail': 'No balance'}),
            ),
            locale: locale,
            theme: theme,
            height: 6000,
          );
          expect(tester.takeException(), isNull);
          expect(find.byType(AiSetupDetailScreen), findsOneWidget);
          expect(find.text(locale == 'ar' ? 'نص' : 'Text'), findsOneWidget);
        });
      }
    }
  });
}
