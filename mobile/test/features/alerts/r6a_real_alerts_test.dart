// R6a: real price alerts on the real instrument (XAU/USD, /me/price-alerts),
// local alerts on the 3 simulated pairs, routed by the I1/R4 resolver. Fake Dio
// only - never the real network.

import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:trading_app/core/data/app_lifecycle.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/core/widgets/source_tag.dart';
import 'package:trading_app/features/alerts/data/alerts_repository.dart';
import 'package:trading_app/features/alerts/data/api_alerts_repository.dart';
import 'package:trading_app/features/alerts/data/hybrid_alerts_repository.dart';
import 'package:trading_app/features/alerts/models/price_alert.dart';
import 'package:trading_app/features/alerts/view_models/alerts_view_model.dart';
import 'package:trading_app/features/alerts/widgets/alerts_section.dart';
import 'package:trading_app/features/auth/auth_state.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/markets/views/market_screen.dart';
import 'package:trading_app/features/notifications/views/notifications_screen.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/models/user_model.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_instrument_resolver.dart';
import '../../helpers/test_app.dart';

const _goldId = 'srv-gold';

/// `PriceAlertRead` من الخادم
Map<String, Object?> _remote(
  String id, {
  String symbol = 'XAU/USD',
  String condition = 'crosses_above',
  double value = 2700,
  bool active = true,
  int count = 0,
  String repeat = 'once',
  DateTime? expires,
  DateTime? lastTriggered,
  String? note,
  int? window,
}) =>
    {
      'id': id,
      'instrument': {'id': symbol == 'XAU/USD' ? _goldId : 'srv-other', 'symbol': symbol},
      'condition': condition,
      'value': value,
      'window_minutes': window,
      'repeat': repeat,
      'cooldown_minutes': repeat == 'every' ? 60 : null,
      'note': note,
      'is_active': active,
      'last_triggered_at': lastTriggered?.toIso8601String(),
      'trigger_count': count,
      'expires_at': expires?.toIso8601String(),
      'created_at': kTestNow.subtract(const Duration(hours: 1)).toIso8601String(),
      'updated_at': kTestNow.toIso8601String(),
    };

/// خادم تنبيهات وهمي
final class _Server {
  _Server([List<Map<String, Object?>>? alerts]) : alerts = alerts ?? [];

  List<Map<String, Object?>> alerts;
  List<Map<String, Object?>> history = [];
  FakeReply? Function(RequestOptions o)? fail;
  var _next = 1;
  late final FakeApiAdapter adapter = FakeApiAdapter(_handle);

  List<RequestOptions> get requests => adapter.requests;
  List<RequestOptions> sent(String method, [String pathEnd = '']) =>
      [for (final r in requests) if (r.method == method && r.uri.path.endsWith(pathEnd)) r];

  FakeReply _handle(RequestOptions o) {
    if (fail?.call(o) case final reply?) return reply;
    final path = o.uri.path.replaceFirst('/api/v1', '');
    if (o.method == 'GET' && path == '/me/price-alerts/history') {
      return FakeReply(200, {'items': history, 'total': history.length, 'limit': 100, 'offset': 0});
    }
    if (o.method == 'GET' && path == '/me/price-alerts') {
      final limit = int.parse('${o.queryParameters['limit']}');
      final offset = int.parse('${o.queryParameters['offset']}');
      return FakeReply(200, {
        'items': alerts.skip(offset).take(limit).toList(),
        'total': alerts.length,
        'limit': limit,
        'offset': offset,
      });
    }
    if (o.method == 'POST' && path == '/me/price-alerts') {
      final body = o.data as Map;
      final row = {
        ..._remote('srv-new-${_next++}', value: (body['value'] as num).toDouble(), note: body['note'] as String?),
        'condition': body['condition'],
        'expires_at': body['expires_at'],
        'created_at': kTestNow.toIso8601String(),
        'current_price': 2650.0,
        'would_trigger_now': false,
      };
      alerts = [row, ...alerts];
      return FakeReply(201, row);
    }
    final id = path.split('/').last;
    final i = alerts.indexWhere((a) => a['id'] == id);
    if (o.method == 'PATCH') {
      if (i < 0) return const FakeReply(404, {'detail': 'Price alert not found'});
      alerts[i] = {...alerts[i], ...(o.data as Map).cast<String, Object?>()};
      return FakeReply(200, alerts[i]);
    }
    if (o.method == 'DELETE') {
      if (i < 0) return const FakeReply(404, {'detail': 'Price alert not found'});
      alerts.removeAt(i);
      return const FakeReply(204);
    }
    return const FakeReply(404, {'detail': 'Not found'});
  }
}

/// تنبيه محلي (محاكاة) بصيغة التخزين
Map<String, Object?> _local(String id, String symbol, {double value = 1.1}) => PriceAlertDto.toJson(PriceAlert(
      id: id,
      symbol: symbol,
      condition: AlertCondition.crossesAbove,
      value: value,
      status: AlertStatus.active,
      createdAt: kTestNow.subtract(const Duration(hours: 2)),
    ));

final class _Active extends AppActiveNotifier {
  @override
  bool build() => true;

  void set(bool value) => state = value;
}

List<Override> _realOverrides(_Server server, {Map<String, String> real = const {'XAU/USD': _goldId}}) => [
      apiConfigProvider.overrideWithValue(const ApiConfig(
        baseUrl: kTestApiBaseUrl,
        realApi: {ApiFeature.markets, ApiFeature.alerts},
      )),
      apiClientProvider.overrideWithValue(fakeApiClient(server.adapter)),
      instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: real)),
      appActiveProvider.overrideWith(_Active.new),
    ];

Future<ProviderContainer> _container(
  _Server server, {
  List<Map<String, Object?>> local = const [],
  Map<String, String> real = const {'XAU/USD': _goldId},
  FakeConnectivitySource? connectivity,
}) async {
  SharedPreferences.setMockInitialValues({LocalAlertsRepository.storageKey: jsonEncode(local)});
  FlutterSecureStorage.setMockInitialValues({'app_locale': 'en'});
  final prefs = await SharedPreferences.getInstance();
  final c = ProviderContainer(overrides: [
    sharedPreferencesProvider.overrideWithValue(prefs),
    authStateProvider.overrideWithValue(const SignedIn(UserModel(id: 'u1', email: 'trader@example.com'))),
    connectivityOverride(connectivity),
    alertsClockProvider.overrideWithValue(() => kTestNow),
    ..._realOverrides(server, real: real),
  ]);
  addTearDown(c.dispose);
  c.listen(alertsViewModelProvider, (_, __) {});
  await c.read(alertsViewModelProvider.future);
  return c;
}

AlertsViewModel _vm(ProviderContainer c) => c.read(alertsViewModelProvider.notifier);
List<PriceAlert> _alerts(ProviderContainer c) => c.read(alertsViewModelProvider).requireValue;
PriceAlert _byId(ProviderContainer c, String id) => _alerts(c).firstWhere((a) => a.id == id);

const _goldDraft = AlertDraft(symbol: 'XAU/USD', condition: AlertCondition.crossesAbove, value: 2700.5, note: 'tp1');

Future<void> _pumpNotificationsAlerts(WidgetTester tester, _Server server,
    {String locale = 'en', List<Map<String, Object?>> local = const []}) async {
  usePhoneSize(tester, height: 1400);
  await tester.pumpWidget(await testScope(
    const TestApp(home: NotificationsScreen()),
    locale: locale,
    prefs: {LocalAlertsRepository.storageKey: jsonEncode(local)},
    overrides: _realOverrides(server),
  ));
  await tester.pumpAndSettle();
  await tester.tap(find.byIcon(Icons.notifications_active_outlined).first);
  await tester.pumpAndSettle();
}

/// U3: صف التنبيه (AlertRow) يلي قاعدته فيها الرمز
Finder _rowOf(String symbol) =>
    find.ancestor(of: find.textContaining('$symbol · '), matching: find.byType(AlertRow)).first;

/// U3: نص قارئ الشاشة لصف التنبيه
String _rowLabel(WidgetTester tester, Finder row) => tester
    .widgetList<Semantics>(find.descendant(of: row, matching: find.byType(Semantics)))
    .map((s) => s.properties.label ?? '')
    .firstWhere((l) => l.isNotEmpty);

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('server alert → PriceAlert (contract fields)', () {
    PriceAlert? map(Map<String, Object?> m, [Map<String, double> prices = const {}]) =>
        remoteAlertFromJson(Json(m), now: kTestNow, triggerPrices: prices);

    test('status from is_active / repeat / trigger_count / expires_at; history price for triggered', () {
      final fired = kTestNow.subtract(const Duration(minutes: 5));
      expect(map(_remote('a'))!.status, AlertStatus.active);
      final triggered = map(_remote('t', active: false, count: 1, lastTriggered: fired), {'t': 2701.2})!;
      expect(triggered.status, AlertStatus.triggered);
      expect(triggered.triggeredPrice, 2701.2);
      expect(triggered.lastTriggeredAt, fired);
      expect(map(_remote('e', active: false, expires: kTestNow.subtract(const Duration(hours: 1))))!.status,
          AlertStatus.expired);
      expect(map(_remote('p', active: false, expires: kTestNow.add(const Duration(days: 1))))!.status, AlertStatus.paused);
      expect(map(_remote('ev', active: false, count: 3, repeat: 'every'))!.status, AlertStatus.paused,
          reason: 'a repeating alert only stops when paused');
      expect(map(_remote('a'))!.remote, isTrue);
      expect(map(_remote('a'))!.isDue(kTestNow.add(const Duration(days: 999))), isFalse, reason: 'the server expires it');
      expect(map(_remote('a'))!.reactsTo(99999), isFalse, reason: 'the server checks prices');
    });

    test('invalid rows are dropped; change_pct reads as a move (EN + AR)', () {
      expect(map({..._remote('x'), 'condition': 'sideways'}), isNull);
      expect(map({..._remote('x'), 'value': 0}), isNull);
      expect(map({..._remote('x'), 'instrument': null}), isNull);
      final pct = map(_remote('c', condition: 'change_pct', value: 2.5, window: 15))!;
      String format(double v) => v.toStringAsFixed(2);
      expect(alertRuleText(AppLocalizations(const Locale('en')), pct, format), 'Moves ±2.5% within 15 min');
      expect(alertRuleText(AppLocalizations(const Locale('ar')), pct, format), 'يتحرك ±2.5% خلال 15 دقيقة');
    });

    test('history: the newest trigger per alert wins', () {
      final prices = latestTriggerPrices({
        'items': [
          {'alert_id': 'a', 'price': 2701.0},
          {'alert_id': 'a', 'price': 2600.0},
          {'alert_id': 'b', 'price': null},
        ],
      });
      expect(prices, {'a': 2701.0});
    });
  });

  group('ApiAlertsRepository', () {
    late _Server server;
    late ApiAlertsRepository repo;

    setUp(() {
      server = _Server([
        for (var i = 0; i < 3; i++) _remote('r$i'),
      ]);
      repo = ApiAlertsRepository(
        fakeApiClient(server.adapter),
        instrumentId: (s) async => s == 'XAU/USD' ? _goldId : null,
        clock: () => kTestNow,
        pageSize: 2,
      );
    });

    test('list reads every page + the history', () async {
      final list = await repo.list();
      expect([for (final a in list) a.id], ['r0', 'r1', 'r2']);
      expect([for (final r in server.sent('GET', '/me/price-alerts')) r.queryParameters['offset']], [0, 2]);
      expect(server.sent('GET', '/history'), hasLength(1));
    });

    test('create sends the contract body with the resolver id (never a hard-coded one)', () async {
      final created = await repo.create(
        AlertDraft(symbol: 'XAU/USD', condition: AlertCondition.crossesBelow, value: 2600, note: ' n ', expiresAt: kTestNow.add(const Duration(days: 7))),
      );
      final body = server.sent('POST', '/me/price-alerts').single.data as Map;
      expect(body, {
        'instrument_id': _goldId,
        'condition': 'crosses_below',
        'value': 2600.0,
        'repeat': 'once',
        'note': 'n',
        'expires_at': kTestNow.add(const Duration(days: 7)).toIso8601String(),
      });
      expect(created.remote, isTrue);
      expect(created.status, AlertStatus.active);
      await expectLater(repo.create(const AlertDraft(symbol: 'EUR/USD', condition: AlertCondition.above, value: 1)),
          throwsStateError);
    });

    test('pause / resume = PATCH is_active; delete = DELETE (404 is fine); no restore, no client firing', () async {
      await repo.list();
      final paused = await repo.setActive('r1', active: false);
      expect(server.sent('PATCH', '/me/price-alerts/r1').single.data, {'is_active': false});
      expect(paused.status, AlertStatus.paused);
      expect((await repo.delete('r2'))!.id, 'r2');
      expect(server.sent('DELETE', '/me/price-alerts/r2'), hasLength(1));
      expect(await repo.delete('missing'), isNull);
      expect(repo.restorable('r0'), isFalse);
      expect(() => repo.restore(paused), throwsUnsupportedError);
      expect(await repo.applyPrice('r0', price: 99999, at: kTestNow), isNull);
      expect(await repo.expireDue(kTestNow.add(const Duration(days: 999))), isEmpty);
    });
  });

  group('hybrid routing by the resolver', () {
    test('XAU/USD (real) → the server; EUR/USD (simulated) → local, no request', () async {
      final server = _Server();
      final c = await _container(server);
      final local = await _vm(c).create(const AlertDraft(symbol: 'EUR/USD', condition: AlertCondition.crossesAbove, value: 1.2));
      expect(local!.remote, isFalse);
      expect(server.sent('POST'), isEmpty);
      final remote = await _vm(c).create(_goldDraft);
      expect(remote!.remote, isTrue);
      expect(server.sent('POST', '/me/price-alerts'), hasLength(1));
      expect(_alerts(c).map((a) => a.id), containsAll([local.id, remote.id]));
    });

    test('one list, never mixed: local gold alerts (pre-R6a) and server alerts off the catalog are hidden', () async {
      final server = _Server([_remote('gold-1'), _remote('btc-1', symbol: 'BTC/USDT')]);
      final c = await _container(server, local: [_local('eur-1', 'EUR/USD'), _local('old-gold', 'XAU/USD', value: 2000)]);
      final ids = {for (final a in _alerts(c)) a.id: a.remote};
      expect(ids, {'gold-1': true, 'eur-1': false});
    });

    test('no real instrument → no request at all (all local, like before)', () async {
      final server = _Server([_remote('gold-1')]);
      final c = await _container(server, real: const {}, local: [_local('gold-local', 'XAU/USD', value: 2000)]);
      expect(_alerts(c).single.id, 'gold-local');
      expect(server.requests, isEmpty);
    });

    test('a server failure after a good read keeps the last server list; the first failure is an error', () async {
      final server = _Server([_remote('gold-1')]);
      final hybrid = HybridAlertsRepository(
        real: ApiAlertsRepository(fakeApiClient(server.adapter), instrumentId: (_) async => _goldId, clock: () => kTestNow),
        local: InMemoryAlertsRepository(clock: () => kTestNow),
        resolver: FakeInstrumentResolver(real: {'XAU/USD': _goldId}),
      );
      server.fail = (o) => o.uri.path.endsWith('/me/price-alerts') ? const FakeReply(500, {'detail': 'x'}) : null;
      await expectLater(hybrid.list(), throwsA(isA<ApiException>()));
      server.fail = null;
      expect((await hybrid.list()).single.id, 'gold-1');
      server.fail = (_) => FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'down'));
      expect((await hybrid.list()).single.id, 'gold-1');
      expect(hybrid.restorable('gold-1'), isFalse);
    });

    test('the app never fires or expires a server alert (price checks skip it)', () async {
      final server = _Server([_remote('gold-1', value: 2000)]);
      final c = await _container(server);
      final triggered = await _vm(c).checkQuotes({
        'XAU/USD': Quote(symbol: 'XAU/USD', price: 2100, reference: 2000, time: kTestNow),
      });
      expect(triggered, isEmpty);
      expect(_byId(c, 'gold-1').status, AlertStatus.active);
      expect(server.sent('PATCH'), isEmpty);
    });
  });

  group('deferred delete for server alerts', () {
    test('remove hides it and sends nothing; Undo cancels for good', () async {
      final server = _Server([_remote('gold-1')]);
      final c = await _container(server);
      final removed = (await _vm(c).remove('gold-1'))!;
      expect(_alerts(c), isEmpty);
      expect(_vm(c).isRemovalPending('gold-1'), isTrue);
      await _vm(c).undoRemove(removed);
      expect(_byId(c, 'gold-1').status, AlertStatus.active);
      await _vm(c).commitPendingRemovals();
      expect(server.sent('DELETE'), isEmpty);
      expect(server.sent('POST'), isEmpty, reason: 'never re-created');
    });

    test('commit sends DELETE once; a failure brings the row back', () async {
      final server = _Server([_remote('gold-1'), _remote('gold-2')]);
      final c = await _container(server);
      await _vm(c).remove('gold-1');
      await _vm(c).commitRemove('gold-1');
      await _vm(c).commitRemove('gold-1');
      expect(server.sent('DELETE', '/gold-1'), hasLength(1));
      server.fail = (o) => o.method == 'DELETE' ? const FakeReply(500, {'detail': 'x'}) : null;
      await _vm(c).remove('gold-2');
      await expectLater(_vm(c).commitRemove('gold-2'), throwsA(isA<ApiException>()));
      expect(_alerts(c).single.id, 'gold-2');
    });

    test('background commits; a local alert is still deleted at once (restorable)', () async {
      final server = _Server([_remote('gold-1')]);
      final c = await _container(server, local: [_local('eur-1', 'EUR/USD')]);
      await _vm(c).remove('eur-1');
      expect(_vm(c).isRemovalPending('eur-1'), isFalse);
      await _vm(c).remove('gold-1');
      (c.read(appActiveProvider.notifier) as _Active).set(false);
      await Future<void>.delayed(const Duration(milliseconds: 20));
      expect(server.sent('DELETE', '/gold-1'), hasLength(1));
    });

    test('offline: server alerts need a connection (nothing changes); local alerts still work', () async {
      final connectivity = FakeConnectivitySource();
      final server = _Server([_remote('gold-1')]);
      final c = await _container(server, local: [_local('eur-1', 'EUR/USD')], connectivity: connectivity);
      c.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
      await expectLater(_vm(c).remove('gold-1'), throwsA(isA<AlertsOfflineException>()));
      await expectLater(_vm(c).create(_goldDraft), throwsA(isA<AlertsOfflineException>()));
      await expectLater(_vm(c).setActive('gold-1', active: false), throwsA(isA<AlertsOfflineException>()));
      expect(_byId(c, 'gold-1').status, AlertStatus.active);
      await _vm(c).setActive('eur-1', active: false);
      expect(_byId(c, 'eur-1').status, AlertStatus.paused);
      expect(await _vm(c).create(const AlertDraft(symbol: 'GBP/USD', condition: AlertCondition.crossesAbove, value: 1.4)),
          isNotNull);
      expect(server.sent('POST'), isEmpty);
    });
  });

  group('errors (EN + AR)', () {
    String text(String locale, Object error) =>
        alertErrorText(AppLocalizations(Locale(locale)), error, fallback: 'fallback');

    test('limit (400), rejected (422), gone (404), 429 with seconds, offline', () async {
      final server = _Server([_remote('gold-1')])
        ..fail = (o) => o.method == 'POST'
            ? const FakeReply(400, {'detail': 'At most 20 active price alerts for your role'})
            : null;
      final c = await _container(server);
      final limit = await _vm(c).create(_goldDraft).then<Object?>((_) => null, onError: (Object e) => e);
      expect(text('en', limit!), contains('limit of active alerts'));
      expect(text('ar', limit), contains('الحد الأقصى'));
      expect(_alerts(c).single.id, 'gold-1', reason: 'nothing added');

      server.fail = (o) => o.method == 'PATCH'
          ? const FakeReply(422, {'detail': [{'loc': ['body', 'expires_at'], 'msg': 'in the past', 'type': 'value_error'}]})
          : null;
      final rejected = await _vm(c).setActive('gold-1', active: false).then<Object?>((_) => null, onError: (Object e) => e);
      expect(text('en', rejected!), contains('didn’t accept'));
      expect(_byId(c, 'gold-1').status, AlertStatus.active, reason: 'the optimistic pause is undone');

      expect(text('en', const ApiException(ApiErrorKind.notFound, statusCode: 404)), contains('no longer exists'));
      expect(text('ar', const ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(seconds: 9))),
          contains('9'));
      expect(text('en', const AlertsOfflineException()), contains('offline'));
      expect(text('en', StateError('x')), 'fallback');
    });
  });

  group('UI', () {
    testWidgets('Market (XAU/USD real + alerts on): Set alert is back and creates on the server', (tester) async {
      final server = _Server();
      usePhoneSize(tester, height: 1800);
      await tester.pumpWidget(await testScope(
        const TestApp(home: MarketScreen(symbol: 'XAU/USD')),
        overrides: _realOverrides(server),
      ));
      await tester.pumpAndSettle();
      expect(find.text('Set alert'), findsOneWidget);
      expect(find.byType(AlertsSection), findsOneWidget);
      await tester.tap(find.text('Set alert'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Create alert'));
      await tester.pumpAndSettle();
      final body = server.sent('POST', '/me/price-alerts').single.data as Map;
      expect(body['instrument_id'], _goldId);
      expect(body['repeat'], 'once');
      expect(find.text('YOUR ALERTS'), findsOneWidget);
      expect(find.byType(AlertRow), findsOneWidget);
    });

    testWidgets('Set alert on the server: the limit (400) is explained and the draft stays', (tester) async {
      final server = _Server()
        ..fail = (o) => o.method == 'POST'
            ? const FakeReply(400, {'detail': 'At most 20 active price alerts for your role'})
            : null;
      usePhoneSize(tester, height: 1800);
      await tester.pumpWidget(await testScope(
        const TestApp(home: MarketScreen(symbol: 'XAU/USD')),
        locale: 'ar',
        overrides: _realOverrides(server),
      ));
      await tester.pumpAndSettle();
      await tester.tap(find.byType(FloatingActionButton));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField).last, 'ملاحظة');
      await tester.tap(find.byIcon(Icons.add_alert_outlined).last);
      await tester.pumpAndSettle();
      expect(find.textContaining('الحد الأقصى للتنبيهات النشطة'), findsOneWidget);
      expect(find.text('ملاحظة'), findsOneWidget);
    });

    // U3: real (server) alert rows carry no source tag; simulated keep "Simulated"
    testWidgets('Notifications → Alerts: real alert row has no source tag, simulated keeps "Simulated"', (tester) async {
      final server = _Server([_remote('gold-1')]);
      await _pumpNotificationsAlerts(tester, server, local: [_local('eur-1', 'EUR/USD')]);
      final gold = _rowOf('XAU/USD');
      final eur = _rowOf('EUR/USD');
      expect(find.descendant(of: gold, matching: find.byType(SourceTag)), findsNothing);
      expect(find.byWidgetPredicate((w) => w is SourceTag && w.kind == SourceKind.live), findsNothing);
      expect(find.text('Live'), findsNothing);
      expect(find.descendant(of: eur, matching: find.text('Simulated')), findsOneWidget);
      expect(find.textContaining('XAU/USD · Rises to'), findsOneWidget);
      // screen reader: real = instrument + condition + state, no "Live"
      expect(_rowLabel(tester, gold), allOf(startsWith('XAU/USD · Rises to'), isNot(contains('Live'))));
      expect(_rowLabel(tester, eur), contains('Simulated'));
    });

    testWidgets('Arabic: real alert row has no مباشر (tag or label), simulated keeps محاكاة', (tester) async {
      final server = _Server([_remote('gold-1', note: 'هدف أول')]);
      await _pumpNotificationsAlerts(tester, server, locale: 'ar', local: [_local('eur-1', 'EUR/USD')]);
      final gold = _rowOf('XAU/USD');
      expect(find.descendant(of: gold, matching: find.byType(SourceTag)), findsNothing);
      expect(find.text('مباشر'), findsNothing);
      expect(find.descendant(of: _rowOf('EUR/USD'), matching: find.text('محاكاة')), findsOneWidget);
      expect(_rowLabel(tester, gold), isNot(contains('مباشر')));
      expect(_rowLabel(tester, _rowOf('EUR/USD')), contains('محاكاة'));
    });

    for (final locale in ['en', 'ar']) {
      testWidgets('text scale 2 ($locale): real and simulated rows aligned, no gap where the tag was', (tester) async {
        useLargeText(tester);
        final server = _Server([_remote('gold-1')]);
        await _pumpNotificationsAlerts(tester, server, locale: locale, local: [_local('eur-1', 'EUR/USD')]);
        expect(tester.takeException(), isNull);
        final goldRule = find.descendant(of: _rowOf('XAU/USD'), matching: find.textContaining('XAU/USD')).first;
        final eurRule = find.descendant(of: _rowOf('EUR/USD'), matching: find.textContaining('EUR/USD')).first;
        // same start edge (left in EN, right in AR)
        if (locale == 'ar') {
          expect(tester.getTopRight(goldRule).dx, closeTo(tester.getTopRight(eurRule).dx, 0.5));
        } else {
          expect(tester.getTopLeft(goldRule).dx, closeTo(tester.getTopLeft(eurRule).dx, 0.5));
        }
        // real row: the status line sits right under the rule (only the 2 px spacer)
        final goldDetails = find.descendant(
            of: find.descendant(of: _rowOf('XAU/USD'), matching: find.byType(Flexible)).first,
            matching: find.byType(Text));
        expect(tester.getTopLeft(goldDetails).dy - tester.getBottomLeft(goldRule).dy, closeTo(2, 0.5));
      });
    }

    testWidgets('swipe a server alert: Undo = no DELETE; leaving the screen commits a second delete', (tester) async {
      final server = _Server([_remote('gold-1')]);
      await _pumpNotificationsAlerts(tester, server);
      await tester.drag(find.byType(AlertRow), const Offset(-500, 0));
      await tester.pumpAndSettle();
      expect(find.byType(AlertRow), findsNothing);
      await tester.tap(find.text('Undo'));
      await tester.pumpAndSettle();
      expect(find.byType(AlertRow), findsOneWidget);
      expect(server.sent('DELETE'), isEmpty);

      await tester.drag(find.byType(AlertRow), const Offset(-500, 0));
      await tester.pumpAndSettle();
      await tester.pumpWidget(const SizedBox());
      await tester.pumpAndSettle();
      expect(server.sent('DELETE', '/me/price-alerts/gold-1'), hasLength(1));
    });
  });
}
