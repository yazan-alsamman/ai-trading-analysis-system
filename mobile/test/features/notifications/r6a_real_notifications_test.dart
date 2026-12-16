// R6a: the real notifications inbox (/me/notifications). Fake Dio only - never
// the real network, never POST /me/notifications/test.

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:trading_app/core/data/app_lifecycle.dart';
import 'package:trading_app/core/data/deferred_commits.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/database/app_database_holder.dart';
import 'package:trading_app/core/database/cache_support.dart';
import 'package:trading_app/core/database/database_providers.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_error_text.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/core/network/token_store.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/features/auth/auth_state.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/markets/data/market_providers.dart';
import 'package:trading_app/features/home/views/home_screen.dart';
import 'package:trading_app/features/notifications/data/api_notifications_repository.dart';
import 'package:trading_app/features/notifications/data/caching_notifications_repository.dart';
import 'package:trading_app/features/notifications/data/notifications_repository.dart';
import 'package:trading_app/features/notifications/models/app_notification.dart';
import 'package:trading_app/features/notifications/view_models/notifications_view_model.dart';
import 'package:trading_app/features/notifications/views/notifications_screen.dart';
import 'package:trading_app/features/notifications/widgets/notification_row.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/models/user_model.dart';
import 'package:trading_app/services/secure_storage_service.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_instrument_resolver.dart';
import '../../helpers/fake_notifications.dart';
import '../../helpers/test_app.dart';

const _goldId = 'srv-gold';

/// `NotificationRead` من الخادم
Map<String, Object?> _n(
  String id, {
  String type = 'system',
  String title = 'Title',
  String body = 'Body',
  bool read = false,
  int minutesAgo = 1,
  Map<String, Object?> data = const {},
}) =>
    {
      'id': id,
      'type': type,
      'title': '$title $id',
      'body': body,
      'data': data,
      'severity': 'info',
      'created_at': kTestNow.subtract(Duration(minutes: minutesAgo)).toIso8601String(),
      'read_at': read ? kTestNow.toIso8601String() : null,
    };

/// خادم إشعارات وهمي بالذاكرة (الطلبات بتنسجّل)
final class _Inbox {
  _Inbox(this.items, {this.unread});

  List<Map<String, Object?>> items;

  /// null = بيعدّ من [items]
  int? unread;
  FakeReply? Function(RequestOptions o)? fail;
  late final FakeApiAdapter adapter = FakeApiAdapter(_handle);
  final connectivity = FakeConnectivitySource();

  List<RequestOptions> get requests => adapter.requests;
  List<RequestOptions> sent(String method, String pathEnd) =>
      [for (final r in requests) if (r.method == method && r.uri.path.endsWith(pathEnd)) r];

  FakeReply _handle(RequestOptions o) {
    if (fail?.call(o) case final reply?) return reply;
    final path = o.uri.path.replaceFirst('/api/v1', '');
    if (o.method == 'GET' && path == '/me/notifications') {
      final limit = int.parse('${o.queryParameters['limit'] ?? 30}');
      final offset = int.parse('${o.queryParameters['offset'] ?? 0}');
      return FakeReply(200, {
        'items': items.skip(offset).take(limit).toList(),
        'total': items.length,
        'limit': limit,
        'offset': offset,
      });
    }
    if (o.method == 'GET' && path == '/me/notifications/unread-count') {
      return FakeReply(200, {'count': unread ?? items.where((n) => n['read_at'] == null).length});
    }
    if (o.method == 'POST' && path == '/me/notifications/read-all') return const FakeReply(204);
    if (o.method == 'POST' && path.endsWith('/read')) return const FakeReply(204);
    if (o.method == 'DELETE' && path.startsWith('/me/notifications/')) {
      items = [for (final n in items) if (!path.endsWith('/${n['id']}')) n];
      return const FakeReply(204);
    }
    return const FakeReply(404, {'detail': 'Not found'});
  }
}

final class _Active extends AppActiveNotifier {
  @override
  bool build() => true;

  void set(bool value) => state = value;
}

/// الإشعارات + السوق + التنبيهات على الخادم (الذهب حقيقي)
List<Override> _realOverrides(_Inbox server) => [
      apiConfigProvider.overrideWithValue(const ApiConfig(
        baseUrl: kTestApiBaseUrl,
      )),
      apiClientProvider.overrideWithValue(fakeApiClient(server.adapter)),
      instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: {'XAU/USD': _goldId})),
      // testScope بيحط المحاكاة: هون المنطق الحقيقي (المصدر + الكاش)
      notificationsSourceRepositoryProvider.overrideWith((ref) => ApiNotificationsRepository(ref.watch(apiClientProvider))),
      notificationsRepositoryProvider.overrideWith(createNotificationsRepository),
      appActiveProvider.overrideWith(_Active.new),
    ];

Future<ProviderContainer> _container(_Inbox server, {AppDatabaseHolder? db, List<Override> extra = const []}) async {
  SharedPreferences.setMockInitialValues({});
  FlutterSecureStorage.setMockInitialValues({'app_locale': 'en'});
  final prefs = await SharedPreferences.getInstance();
  final holder = db ?? AppDatabaseHolder.memory();
  if (db == null) addTearDown(holder.close);
  final c = ProviderContainer(overrides: [
    sharedPreferencesProvider.overrideWithValue(prefs),
    authStateProvider.overrideWithValue(const SignedIn(UserModel(id: 'u1', email: 'trader@example.com'))),
    connectivityOverride(server.connectivity),
    appDatabaseProvider.overrideWithValue(holder),
    marketCacheClockProvider.overrideWithValue(() => kTestNow),
    ..._realOverrides(server),
    ...extra,
  ]);
  addTearDown(c.dispose);
  c.listen(notificationsViewModelProvider, (_, __) {});
  c.listen(unreadNotificationsProvider, (_, __) {});
  return c;
}

NotificationsViewModel _vm(ProviderContainer c) => c.read(notificationsViewModelProvider.notifier);
List<String> _ids(ProviderContainer c) => [for (final n in c.read(notificationsViewModelProvider).requireValue) n.id];

Future<void> _pumpScreen(WidgetTester tester, _Inbox server, {String locale = 'en', double height = 1400}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(home: NotificationsScreen()),
    locale: locale,
    overrides: _realOverrides(server),
  ));
  await tester.pumpAndSettle();
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('parsing (Page[NotificationRead])', () {
    test('invalid items are dropped, unknown types are kept as System with the server text', () {
      final page = parseNotificationsPage({
        'items': [
          _n('a', type: 'price_alert', data: {
            'instrument': {'id': _goldId, 'symbol': 'XAU/USD', 'price_precision': 2},
          }),
          {'id': 'no-title', 'type': 'system', 'title': '', 'created_at': kTestNow.toIso8601String()},
          {'id': 'no-date', 'type': 'system', 'title': 'T'},
          'not a map',
          _n('b', type: 'brand_new_type', title: 'تنبيه جديد'),
          _n('c', type: 'ai_setup', data: {'instrument': {'symbol': 'xau/usd'}, 'setup_id': 's1'}),
          _n('d', type: 'subscription_started'),
        ],
        'total': 12,
        'limit': 7,
        'offset': 0,
      }, requestedOffset: 0);
      expect([for (final n in page.items) n.id], ['a', 'b', 'c', 'd']);
      expect(page.items[0].kind, NotificationKind.priceAlert);
      expect(page.items[0].symbol, 'XAU/USD');
      expect(page.items[1].kind, NotificationKind.system);
      expect(page.items[1].type, 'brand_new_type');
      expect(page.items[1].title, 'تنبيه جديد b', reason: 'shown as the server wrote it');
      expect(page.items[2].kind, NotificationKind.opportunity);
      expect(page.items[2].symbol, 'XAU/USD');
      expect(page.items[3].kind, NotificationKind.system);
      expect(page.nextOffset, 7, reason: 'counts the dropped rows too');
      expect(page.hasMore, isTrue);
    });

    test('the last page has no more; a body that is not a page is a server error', () async {
      expect(parseNotificationsPage({'items': [_n('a')], 'total': 1, 'offset': 0}, requestedOffset: 0).hasMore, isFalse);
      final server = _Inbox([])..fail = (_) => const FakeReply(200, {'detail': 'odd'});
      final repo = ApiNotificationsRepository(fakeApiClient(server.adapter));
      await expectLater(
        repo.page(languageCode: 'en', offset: 0),
        throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.server)),
      );
    });
  });

  group('ApiNotificationsRepository routes', () {
    late _Inbox server;
    late ApiNotificationsRepository repo;

    setUp(() {
      server = _Inbox([for (var i = 0; i < 3; i++) _n('n$i', minutesAgo: i + 1)], unread: 9);
      repo = ApiNotificationsRepository(fakeApiClient(server.adapter));
    });

    test('list pages with limit + offset; unread count from its own route', () async {
      final first = await repo.page(languageCode: 'ar', offset: 0);
      expect(first.items, hasLength(3));
      final get = server.sent('GET', '/me/notifications').single;
      expect(get.queryParameters, {'limit': 50, 'offset': 0});
      expect(get.queryParameters.containsKey('language'), isFalse, reason: 'no language parameter');
      expect(await repo.unreadCount(), 9);
    });

    test('mark read / read all / delete hit the contract routes; mark unread sends nothing', () async {
      await repo.setRead('n1', read: true);
      await repo.setRead('n1', read: false);
      await repo.markAllRead();
      await repo.delete('n2');
      expect(server.sent('POST', '/me/notifications/n1/read'), hasLength(1));
      expect(server.sent('POST', '/me/notifications/read-all'), hasLength(1));
      expect(server.sent('DELETE', '/me/notifications/n2'), hasLength(1));
      expect(server.requests, hasLength(3));
    });

    test('delete of a missing row (404) is fine; a 500 is an error; the app never creates notifications', () async {
      server.fail = (o) => o.method == 'DELETE' ? const FakeReply(404, {'detail': 'Not found'}) : null;
      await repo.delete('gone');
      server.fail = (o) => o.method == 'DELETE' ? const FakeReply(500, {'detail': 'boom'}) : null;
      await expectLater(repo.delete('n0'), throwsA(isA<ApiException>()));
      // R6d: ما في restore ولا إشعار محلي بالواجهة أصلًا (انشالوا من NotificationsRepository)
      expect(server.sent('POST', '/me/notifications/test'), isEmpty);
      expect(server.requests.where((r) => r.method == 'POST' && !r.uri.path.endsWith('/read')), isEmpty);
    });

    test('429 carries the wait (EN + AR text); offline is an offline error', () async {
      server.fail = (_) => const FakeReply(429, {'detail': 'Rate limit exceeded', 'retry_after': 12});
      final error = await repo.list(languageCode: 'en').then<Object?>((_) => null, onError: (Object e) => e);
      expect(error, isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.rateLimited));
      expect(apiErrorText(AppLocalizations(const Locale('en')), error!), contains('12'));
      expect(apiErrorText(AppLocalizations(const Locale('ar')), error), contains('12'));
      server.fail = (_) => FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'down'));
      final offline = await repo.list(languageCode: 'en').then<Object?>((_) => null, onError: (Object e) => e);
      expect(offline, isA<ApiException>().having((e) => e.isOffline, 'offline', isTrue));
    });

    test('401 → one refresh; refused → the session ends (sign-out rule), no retry loop', () async {
      FlutterSecureStorage.setMockInitialValues({'auth_token': 'a0', 'auth_refresh_token': 'r1'});
      var expired = 0;
      server.fail = (o) => o.uri.path.endsWith('/auth/refresh')
          ? const FakeReply(401, {'detail': 'Invalid refresh token'})
          : const FakeReply(401, {'detail': 'Not authenticated'});
      final authed = ApiNotificationsRepository(fakeApiClient(
        server.adapter,
        tokens: TokenStore(SecureStorageService()),
        onSessionExpired: () async => expired++,
      ));
      await expectLater(
        authed.list(languageCode: 'en'),
        throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.unauthorized)),
      );
      expect(expired, 1);
      expect(server.sent('POST', '/auth/refresh'), hasLength(1));
    });
  });

  group('inbox view model (real source)', () {
    test('first load = list + unread count; the badge is the server count', () async {
      final server = _Inbox([_n('a'), _n('b', read: true)], unread: 7);
      final c = await _container(server);
      await c.read(notificationsViewModelProvider.future);
      expect(_ids(c), ['a', 'b']);
      expect(c.read(unreadNotificationsProvider), 7);
      expect(server.sent('GET', '/me/notifications'), hasLength(1));
      expect(server.sent('GET', '/unread-count'), hasLength(1));
    });

    test('a failed count falls back to the loaded list', () async {
      final server = _Inbox([_n('a'), _n('b'), _n('c', read: true)])
        ..fail = (o) => o.uri.path.endsWith('unread-count') ? const FakeReply(500, {'detail': 'x'}) : null;
      final c = await _container(server);
      await c.read(notificationsViewModelProvider.future);
      expect(c.read(unreadNotificationsProvider), 2);
    });

    test('mark read / mark all read move the badge; a failure puts it back', () async {
      final server = _Inbox([_n('a'), _n('b')], unread: 5);
      final c = await _container(server);
      await c.read(notificationsViewModelProvider.future);
      await _vm(c).setRead('a', read: true);
      expect(c.read(unreadNotificationsProvider), 4);
      await _vm(c).setRead('a', read: false);
      expect(server.sent('POST', '/read'), hasLength(1), reason: 'no mark-unread on the server');
      server.fail = (o) => o.method == 'POST' ? const FakeReply(500, {'detail': 'x'}) : null;
      await expectLater(_vm(c).markAllRead(), throwsA(isA<ApiException>()));
      expect(c.read(unreadNotificationsProvider), 4);
      server.fail = null;
      await _vm(c).markAllRead();
      expect(c.read(unreadNotificationsProvider), 0);
      expect(server.sent('POST', '/read-all'), hasLength(2));
    });

    test('paging: Show more appends the next page once, without duplicates', () async {
      final server = _Inbox([for (var i = 0; i < 60; i++) _n('n$i', minutesAgo: i + 1)]);
      final c = await _container(server);
      await c.read(notificationsViewModelProvider.future);
      expect(_ids(c), hasLength(50));
      expect(_vm(c).hasMore, isTrue);
      await Future.wait([_vm(c).loadMore(), _vm(c).loadMore()]);
      expect(_ids(c), hasLength(60));
      expect(_ids(c).toSet(), hasLength(60));
      expect(_vm(c).hasMore, isFalse);
      final pages = server.sent('GET', '/me/notifications');
      expect(pages, hasLength(2));
      expect(pages.last.queryParameters['offset'], 50);
    });

    test('paging after a committed delete asks from the shifted offset (nothing skipped)', () async {
      final server = _Inbox([for (var i = 0; i < 60; i++) _n('n$i', minutesAgo: i + 1)]);
      final c = await _container(server);
      await c.read(notificationsViewModelProvider.future);
      await _vm(c).remove('n0');
      await _vm(c).commitRemove('n0');
      await _vm(c).loadMore();
      expect(server.sent('GET', '/me/notifications').last.queryParameters['offset'], 49);
      expect(_ids(c), hasLength(59));
      expect(_ids(c), contains('n50'));
    });
  });

  group('deferred delete (no restore route)', () {
    test('DeferredCommits: cancel = never sent; commit once; commitAll swallows errors', () async {
      final commits = DeferredCommits();
      var sent = 0;
      commits.add('a', () async => sent++);
      expect(commits.cancel('a'), isTrue);
      await commits.commit('a');
      expect(sent, 0);
      commits.add('b', () async => sent++);
      await commits.commit('b');
      await commits.commit('b');
      expect(sent, 1);
      commits.add('c', () async => throw StateError('x'));
      commits.add('d', () async => sent++);
      await commits.commitAll();
      expect(sent, 2);
      expect(commits.length, 0);
    });

    test('remove hides the row at once and sends nothing; Undo cancels it for good', () async {
      final server = _Inbox([_n('a'), _n('b', minutesAgo: 2)], unread: 2);
      final c = await _container(server);
      await c.read(notificationsViewModelProvider.future);
      final removed = (await _vm(c).remove('a'))!;
      expect(_ids(c), ['b']);
      expect(c.read(unreadNotificationsProvider), 1);
      expect(_vm(c).isRemovalPending('a'), isTrue);
      expect(server.sent('DELETE', '/a'), isEmpty);
      await _vm(c).undoRemove(removed);
      expect(_ids(c), ['a', 'b']);
      expect(c.read(unreadNotificationsProvider), 2);
      await _vm(c).commitPendingRemovals();
      expect(server.sent('DELETE', '/a'), isEmpty, reason: 'Undo means it is never sent');
    });

    test('the snackbar closing commits once; a failure brings the row back', () async {
      final server = _Inbox([_n('a'), _n('b')]);
      final c = await _container(server);
      await c.read(notificationsViewModelProvider.future);
      await _vm(c).remove('a');
      await _vm(c).commitRemove('a');
      await _vm(c).commitRemove('a');
      expect(server.sent('DELETE', '/me/notifications/a'), hasLength(1));
      server.fail = (o) => o.method == 'DELETE' ? const FakeReply(500, {'detail': 'x'}) : null;
      await _vm(c).remove('b');
      await expectLater(_vm(c).commitRemove('b'), throwsA(isA<ApiException>()));
      expect(_ids(c), ['b']);
    });

    test('the app going to the background commits every pending delete', () async {
      final server = _Inbox([_n('a'), _n('b'), _n('c')]);
      final c = await _container(server);
      await c.read(notificationsViewModelProvider.future);
      await _vm(c).remove('a');
      await _vm(c).remove('b');
      (c.read(appActiveProvider.notifier) as _Active).set(false);
      await Future<void>.delayed(const Duration(milliseconds: 20));
      expect(server.sent('DELETE', '/a'), hasLength(1));
      expect(server.sent('DELETE', '/b'), hasLength(1));
      expect(_ids(c), ['c']);
    });

    test('a refresh while a delete waits does not bring the row back', () async {
      final server = _Inbox([_n('a'), _n('b')]);
      final c = await _container(server);
      await c.read(notificationsViewModelProvider.future);
      await _vm(c).remove('a');
      await _vm(c).refresh();
      expect(_ids(c), ['b']);
    });
  });

  group('offline cache keyed by source', () {
    test('real rows go under real:<lang>; simulated rows are never read while the server is on', () async {
      final db = AppDatabaseHolder.memory();
      addTearDown(db.close);
      // صفوف محاكاة محفوظة قبل R6d (نفس الحساب)
      final simulated = await FakeNotificationsRepository(clock: () => kTestNow).list(languageCode: 'en');
      await NotificationsCache(db).save('u1', 'sim:en', simulated, kTestNow);
      await NotificationsCache(db).save('u1', 'en', simulated, kTestNow); // قبل R6a: بدون بادئة

      final server = _Inbox([_n('real-1')]);
      server.connectivity.status = NetworkStatus.offline;
      final c = await _container(server, db: db);
      c.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
      c.invalidate(notificationsViewModelProvider);
      await expectLater(c.read(notificationsViewModelProvider.future), throwsA(isA<NoSavedDataException>()));

      // أونلاين: الخادم بينحفظ تحت real:en
      server.connectivity.emit(NetworkStatus.online);
      c.read(networkStatusProvider.notifier).set(NetworkStatus.online);
      c.invalidate(notificationsViewModelProvider);
      await c.read(notificationsViewModelProvider.future);
      final repo = c.read(notificationsRepositoryProvider) as CachingNotificationsRepository;
      await repo.flushWrites();
      expect((await NotificationsCache(db).read('u1', 'real:en'))!.value.single.id, 'real-1');
      expect((await NotificationsCache(db).read('u1', 'sim:en'))!.value.map((n) => n.id), isNot(contains('real-1')));

      // offline تاني: النسخة الحقيقية بس
      c.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
      c.invalidate(notificationsViewModelProvider);
      expect([for (final n in await c.read(notificationsViewModelProvider.future)) n.id], ['real-1']);
    });

    test('R6d: the cache key is real:<lang> by default; legacy sim: / unprefixed rows are never read', () async {
      final db = AppDatabaseHolder.memory();
      addTearDown(db.close);
      final legacy =
          [AppNotification(id: 'legacy', kind: NotificationKind.system, title: 'S', body: '', createdAt: kTestNow)];
      await NotificationsCache(db).save('u1', 'sim:en', legacy, kTestNow);
      await NotificationsCache(db).save('u1', 'en', legacy, kTestNow);
      final repo = CachingNotificationsRepository(
        source: FakeNotificationsRepository(clock: () => kTestNow),
        cache: NotificationsCache(db),
        isOffline: () => true,
        owner: 'u1',
        clock: () => kTestNow,
      );
      expect(repo.cacheLanguage('en'), 'real:en');
      await expectLater(repo.list(languageCode: 'en'), throwsA(isA<NoSavedDataException>()));
    });

    test('a cached unknown type stays unknown (System), not rewritten', () {
      final n = NotificationDto(Json(notificationToJson(AppNotification(
        id: 'x',
        kind: NotificationKind.system,
        title: 'T',
        body: '',
        createdAt: kTestNow,
        type: 'brand_new_type',
      ))))
          .toDomain()!;
      expect(n.type, 'brand_new_type');
      expect(n.kind, NotificationKind.system);
    });
  });

  group('Notifications screen (real source)', () {
    List<Map<String, Object?>> seed() => [
          _n('gold', type: 'price_alert', title: 'Price alert: XAU/USD', data: {
            'instrument': {'id': _goldId, 'symbol': 'XAU/USD'},
          }),
          _n('btc', type: 'price_alert', title: 'Price alert: BTC/USDT', minutesAgo: 2, data: {
            'instrument': {'symbol': 'BTC/USDT'},
          }),
          _n('new', type: 'brand_new_type', title: 'إشعار جديد', minutesAgo: 3),
          _n('old', read: true, minutesAgo: 4),
        ];

    testWidgets('first open = one load (no double request); unknown types shown as given', (tester) async {
      final server = _Inbox(seed(), unread: 3);
      await _pumpScreen(tester, server);
      expect(server.sent('GET', '/me/notifications'), hasLength(1));
      expect(find.byType(NotificationRow), findsNWidgets(4));
      expect(find.text('إشعار جديد new'), findsOneWidget);
      expect(find.text('Inbox · 3'), findsOneWidget);
      expect(find.text('Simulated'), findsNothing);
      expect(find.text('Show more'), findsNothing);
      expect(tester.takeException(), isNull);
    });

    testWidgets('bell loaded on app open → opening the screen refreshes (list + count), no polling',
        (tester) async {
      final server = _Inbox(seed(), unread: 3);
      usePhoneSize(tester, height: 1400);
      await tester.pumpWidget(await testScope(
        TestApp(home: Consumer(builder: (context, ref, _) {
          final unread = ref.watch(unreadNotificationsProvider);
          return Scaffold(
            body: TextButton(
              onPressed: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const NotificationsScreen())),
              child: Text('bell $unread'),
            ),
          );
        })),
        overrides: _realOverrides(server),
      ));
      await tester.pumpAndSettle();
      expect(find.text('bell 3'), findsOneWidget);
      expect(server.sent('GET', '/me/notifications'), hasLength(1));
      await tester.pump(const Duration(minutes: 5));
      expect(server.sent('GET', '/me/notifications'), hasLength(1), reason: 'no timer polling');
      server.unread = 4;
      await tester.tap(find.text('bell 3'));
      await tester.pumpAndSettle();
      expect(server.sent('GET', '/me/notifications'), hasLength(2));
      expect(server.sent('GET', '/unread-count'), hasLength(2));
      expect(find.text('Inbox · 4'), findsOneWidget);
    });

    testWidgets('G2: a gold price alert opens Home (the gold screen); one outside the catalog does nothing visible',
        (tester) async {
      final server = _Inbox(seed());
      await _pumpScreen(tester, server);
      await tester.tap(find.text('Price alert: BTC/USDT btc'));
      await tester.pumpAndSettle();
      expect(find.byType(HomeScreen), findsNothing);
      expect(find.byType(NotificationsScreen), findsOneWidget);
      expect(server.sent('POST', '/me/notifications/btc/read'), hasLength(1));
      await tester.tap(find.text('Price alert: XAU/USD gold'));
      await tester.pumpAndSettle();
      expect(find.byType(HomeScreen), findsOneWidget);
      expect(find.byType(NotificationsScreen), findsNothing);
      expect(find.text('Route not found'), findsNothing);
    });

    testWidgets('swipe delete: gone at once, Undo cancels (no DELETE), closing the snackbar sends it',
        (tester) async {
      final server = _Inbox(seed());
      await _pumpScreen(tester, server);
      await tester.drag(find.byType(NotificationRow).first, const Offset(-500, 0));
      await tester.pumpAndSettle();
      expect(find.byType(NotificationRow), findsNWidgets(3));
      expect(server.sent('DELETE', '/gold'), isEmpty);
      await tester.tap(find.text('Undo'));
      await tester.pumpAndSettle();
      expect(find.byType(NotificationRow), findsNWidgets(4));
      expect(server.sent('DELETE', '/gold'), isEmpty);

      await tester.drag(find.byType(NotificationRow).first, const Offset(-500, 0));
      await tester.pumpAndSettle();
      ScaffoldMessenger.of(tester.element(find.byType(NotificationsScreen))).hideCurrentSnackBar();
      await tester.pumpAndSettle();
      await tester.pump(const Duration(milliseconds: 10)); // dio's own zero timer
      expect(server.sent('DELETE', '/me/notifications/gold'), hasLength(1));
    });

    testWidgets('leaving the screen commits a pending delete', (tester) async {
      final server = _Inbox(seed());
      await _pumpScreen(tester, server);
      await tester.drag(find.byType(NotificationRow).first, const Offset(-500, 0));
      await tester.pumpAndSettle();
      await tester.pumpWidget(const SizedBox());
      await tester.pumpAndSettle();
      expect(server.sent('DELETE', '/me/notifications/gold'), hasLength(1));
    });

    testWidgets('a read server notification has no "Mark as unread" (swipe or screen reader)', (tester) async {
      final semantics = tester.ensureSemantics();
      final server = _Inbox(seed());
      await _pumpScreen(tester, server);
      final read = find.byWidgetPredicate((w) => w is NotificationRow && w.notification.id == 'old');
      final labels = tester
          .getSemantics(read)
          .getSemanticsData()
          .customSemanticsActionIds!
          .map((id) => CustomSemanticsAction.getAction(id)!.label);
      expect(labels, ['Delete']);
      await tester.drag(read, const Offset(500, 0));
      await tester.pumpAndSettle();
      expect(server.sent('POST', '/read'), isEmpty);
      semantics.dispose();
    });

    testWidgets('Show more loads the next page (EN), "عرض المزيد" (AR), text scale 2 without overflow',
        (tester) async {
      useLargeText(tester);
      final server = _Inbox([for (var i = 0; i < 55; i++) _n('n$i', title: 'إشعار', minutesAgo: i + 1)]);
      await _pumpScreen(tester, server, locale: 'ar', height: 900);
      for (var i = 0; i < 60 && find.text('عرض المزيد').evaluate().isEmpty; i++) {
        await tester.drag(find.byType(ListView).first, const Offset(0, -600));
        await tester.pump();
      }
      await tester.ensureVisible(find.text('عرض المزيد'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('عرض المزيد'));
      await tester.pumpAndSettle();
      expect(server.sent('GET', '/me/notifications').last.queryParameters['offset'], 50);
      expect(find.text('عرض المزيد'), findsNothing);
      expect(tester.takeException(), isNull);
      expect(AppLocalizations(const Locale('en')).notifShowMore, 'Show more');
    });

    testWidgets('429 on open: the error state with Try again, nothing invented', (tester) async {
      final server = _Inbox(seed())..fail = (_) => const FakeReply(429, {'detail': 'Rate limit exceeded'});
      await _pumpScreen(tester, server);
      expect(find.byType(NotificationRow), findsNothing);
      expect(find.text('Try again'), findsOneWidget);
      server.fail = null;
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(find.byType(NotificationRow), findsNWidgets(4));
    });
  });
}

