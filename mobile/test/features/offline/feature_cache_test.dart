// H5b: كاش الميزات (Drift بالذاكرة، بدون zone تبع testWidgets): ترحيل v1 → v2
// (بيانات السوق بتضل)، الكتابة عبر الطبقة والقراءة لما ما في اتصال أو المصدر
// فشل لكل ميزة، التقليم، مسح الصفوف الخاصة بالمستخدم مع تسجيل الخروج، وآثار
// الـ Low data mode (الإعداد، الاقتراح، التبويب المخفي، نافذة الشموع).

import 'dart:async';

import 'package:dio/dio.dart';
import 'package:drift/drift.dart' show driftRuntimeOptions;
import 'package:drift/native.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:trading_app/app/shell/shell_tab.dart';
import 'package:trading_app/core/data/low_data_mode.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/database/app_database.dart';
import 'package:trading_app/core/database/app_database_holder.dart';
import 'package:trading_app/core/database/cache_support.dart';
import 'package:trading_app/core/database/database_providers.dart';
import 'package:trading_app/core/database/user_cache_guard.dart';
import 'package:trading_app/core/network/latency_interceptor.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/features/auth/auth_state.dart';
import 'package:trading_app/features/calendar/data/caching_calendar_repository.dart';
import 'package:trading_app/features/markets/data/market_cache.dart';
import 'package:trading_app/features/markets/data/market_providers.dart';
import '../../helpers/fake_market.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/news/data/caching_news_repository.dart';
import 'package:trading_app/features/news/data/news_repository.dart';
import 'package:trading_app/features/news/models/news_models.dart';
import 'package:trading_app/features/notifications/data/caching_notifications_repository.dart';
import 'package:trading_app/features/notifications/data/notifications_repository.dart';
import 'package:trading_app/features/notifications/models/app_notification.dart';
import 'package:trading_app/models/user_model.dart';

import '../../helpers/fake_news_repository.dart';
import '../../helpers/fake_notifications.dart';
import '../../helpers/test_app.dart';

final class _SwitchableNews implements NewsRepository {
  _SwitchableNews(this.inner);

  final NewsRepository inner;
  bool failing = false;

  Future<T> _go<T>(Future<T> Function() call) => failing ? Future.error(StateError('server down')) : call();

  // R6a-news: الكاش بيقرأ أول صفحة
  @override
  Future<NewsPage> page({required String languageCode, required int offset, String? source}) =>
      _go(() => inner.page(languageCode: languageCode, offset: offset, source: source));
  @override
  Future<MarketMood> mood() => _go(inner.mood);
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

final class _SwitchableNotifications implements NotificationsRepository {
  _SwitchableNotifications(this.inner);

  final NotificationsRepository inner;
  bool failing = false;

  @override
  Future<List<AppNotification>> list({required String languageCode}) =>
      failing ? Future.error(StateError('server down')) : inner.list(languageCode: languageCode);
  // R6a: الكاش بيقرأ أول صفحة
  @override
  Future<NotificationsPage> page({required String languageCode, required int offset}) =>
      failing ? Future.error(StateError('server down')) : inner.page(languageCode: languageCode, offset: offset);
  @override
  Future<int?> unreadCount() => inner.unreadCount();
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

AppDatabaseHolder memoryDb() {
  final db = AppDatabaseHolder.memory();
  addTearDown(db.close);
  return db;
}

void main() {
  // appActiveProvider (LiveQuotes) بدو binding
  TestWidgetsFlutterBinding.ensureInitialized();
  // كل اختبار بيفتح قاعدة بالذاكرة لحالها (مش نفس الـ executor)
  driftRuntimeOptions.dontWarnAboutMultipleDatabases = true;

  group('migration v1 → v2', () {
    /// قاعدة v1 (H5a): نفس جداول السوق + سعر وشمعة محفوظين، user_version = 1
    AppDatabaseHolder v1Database({int version = 1}) {
      final holder = AppDatabaseHolder(
        open: () => AppDatabase(NativeDatabase.memory(setup: (raw) {
          raw.execute('CREATE TABLE cached_quotes (symbol TEXT NOT NULL, price REAL NOT NULL, change REAL NOT NULL, '
              'updated_at INTEGER NOT NULL, PRIMARY KEY (symbol))');
          raw.execute('CREATE TABLE cached_candles (id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL, '
              'timeframe TEXT NOT NULL, open_time INTEGER NOT NULL, open REAL NOT NULL, high REAL NOT NULL, '
              'low REAL NOT NULL, close REAL NOT NULL, volume REAL NOT NULL)');
          raw.execute('CREATE UNIQUE INDEX idx_cached_candles_series ON cached_candles (symbol, timeframe, open_time)');
          raw.execute('CREATE TABLE cache_meta ("key" TEXT NOT NULL, updated_at INTEGER NOT NULL, PRIMARY KEY ("key"))');
          final at = kTestNow.millisecondsSinceEpoch;
          raw.execute("INSERT INTO cached_quotes VALUES ('real:XAU/USD', 2045.5, 1.2, $at)");
          raw.execute("INSERT INTO cached_candles (symbol, timeframe, open_time, open, high, low, close, volume) "
              "VALUES ('real:XAU/USD', '1h', $at, 2040, 2050, 2035, 2045.5, 10)");
          raw.execute("INSERT INTO cache_meta VALUES ('quotes', $at)");
          raw.execute('PRAGMA user_version = $version');
        })),
      );
      addTearDown(holder.close);
      return holder;
    }

    test('market data saved by v1 survives, and the new tables work', () async {
      final db = v1Database();
      final market = MarketCache(db);
      final quotes = await market.readQuotes();
      expect(quotes!.value.single.symbol, 'real:XAU/USD');
      expect(quotes.value.single.price, 2045.5);
      expect(quotes.updatedAt, kTestNow);
      expect((await market.readCandles('real:XAU/USD', Timeframe.h1))!.value.single.close, 2045.5);
      // MOBILE-CALENDAR: الترحيل لقدّام لآخر نسخة (3: + جدول التقويم)
      expect(await db.run((d) async => (await d.customSelect('PRAGMA user_version').getSingle()).data.values.first), 3);
      await CalendarCache(db).save('events:x', const {'start': 'x'}, kTestNow);
      expect(await CalendarCache(db).read('events:x'), isNotNull);

      // الجداول الجديدة موجودة وشغّالة
      final articles = await FakeNewsRepository(clock: () => kTestNow).firstPage(languageCode: 'en');
      await NewsCache(db).saveArticles('en', articles, kTestNow);
      expect((await NewsCache(db).readArticles('en'))!.value.length, articles.length);
      expect(db.recoveries, 0);
    });

    test('an unknown (newer) version is rebuilt empty instead of crashing', () async {
      final db = v1Database(version: 7);
      expect(await MarketCache(db).readQuotes(), isNull);
      expect(await NewsCache(db).readArticles('en'), isNull);
    });
  });

  group('news cache', () {
    test('articles + mood: written through, read offline / when the source fails; per language', () async {
      final db = memoryDb();
      final source = _SwitchableNews(FakeNewsRepository(clock: () => kTestNow));
      var offline = false;
      CachingNewsRepository repo() =>
          CachingNewsRepository(source: source, cache: NewsCache(db), isOffline: () => offline, clock: () => kTestNow);

      final online = repo();
      final live = await online.firstPage(languageCode: 'en');
      final mood = await online.mood();
      await online.flushWrites();

      offline = true;
      final again = repo();
      final saved = await again.firstPage(languageCode: 'en');
      expect([for (final a in saved) a.id], [for (final a in live) a.id]);
      expect(saved.first.title, live.first.title);
      expect(saved.first.sentiment, live.first.sentiment);
      expect(saved.first.symbols, live.first.symbols);
      expect((await again.mood()).positive, mood.positive);
      expect(again.savedAt[CachingNewsRepository.articlesKey('en')], kTestNow);
      await expectLater(again.firstPage(languageCode: 'ar'), throwsA(isA<NoSavedDataException>()));

      offline = false;
      source.failing = true;
      expect(await repo().firstPage(languageCode: 'en'), hasLength(live.length));
    });

    test('pruning: a new list replaces the old one and stays bounded', () async {
      final db = memoryDb();
      final cache = NewsCache(db, maxArticles: 2);
      final articles = await FakeNewsRepository(clock: () => kTestNow).firstPage(languageCode: 'en');
      await cache.saveArticles('en', articles, kTestNow);
      await cache.saveArticles('en', articles, kTestNow);
      expect(await cache.count('en'), 2);
    });
  });

  group('notifications cache', () {
    test('the inbox is per account: written through, read offline, never by another account', () async {
      final db = memoryDb();
      final source = _SwitchableNotifications(FakeNotificationsRepository(clock: () => kTestNow));
      var offline = false;
      CachingNotificationsRepository repo(String owner) => CachingNotificationsRepository(
          source: source, cache: NotificationsCache(db), isOffline: () => offline, owner: owner, clock: () => kTestNow);

      final online = repo('u1');
      final live = await online.list(languageCode: 'en');
      await online.flushWrites();

      offline = true;
      final saved = await repo('u1').list(languageCode: 'en');
      expect([for (final n in saved) n.id], [for (final n in live) n.id]);
      expect(saved.first.kind, live.first.kind);
      expect([for (final n in saved) n.isRead], [for (final n in live) n.isRead]);
      await expectLater(repo('u2').list(languageCode: 'en'), throwsA(isA<NoSavedDataException>()));

      offline = false;
      source.failing = true;
      expect(await repo('u1').list(languageCode: 'en'), hasLength(live.length));
    });
  });

  group('sign-out', () {
    test('clears every personal row and keeps market data and news', () async {
      final db = memoryDb();
      final quotes = await FakeMarketDataRepository(source: FakeMarketSource(clock: () => kTestNow)).quotes();
      await MarketCache(db).saveQuotes(quotes, kTestNow);
      await NewsCache(db).saveArticles(
          'en', await FakeNewsRepository(clock: () => kTestNow).firstPage(languageCode: 'en'), kTestNow);
      await NotificationsCache(db).save(
          'u1', 'en', await FakeNotificationsRepository(clock: () => kTestNow).list(languageCode: 'en'), kTestNow);

      final auth = StateProvider<AuthState>(
        (ref) => const SignedIn(UserModel(id: 'u1', email: 'trader@example.com')),
      );
      final container = ProviderContainer(overrides: [
        authStateProvider.overrideWith((ref) => ref.watch(auth)),
        appDatabaseProvider.overrideWithValue(db),
        traderReportsMemoryOverride(),
      ]);
      addTearDown(container.dispose);
      container.listen(userCacheGuardProvider, (_, __) {});
      expect(container.read(cacheOwnerProvider), 'u1');

      container.read(auth.notifier).state = const SignedOut();
      container.read(userCacheGuardProvider);
      await Future<void>.delayed(const Duration(milliseconds: 50));

      expect(container.read(cacheOwnerProvider), '');
      expect(await NotificationsCache(db).count(), 0);
      expect(await NotificationsCache(db).read('u1', 'en'), isNull);
      // العام بيضل
      expect((await MarketCache(db).readQuotes())!.value, hasLength(quotes.length));
      expect((await NewsCache(db).readArticles('en'))!.value, isNotEmpty);
    });
  });

  group('low data mode', () {
    Future<ProviderContainer> container({
      Map<String, Object> prefs = const {},
      FakeConnectivitySource? connection,
      List<Override> overrides = const [],
    }) async {
      SharedPreferences.setMockInitialValues(prefs);
      final shared = await SharedPreferences.getInstance();
      final c = ProviderContainer(overrides: [
        sharedPreferencesProvider.overrideWithValue(shared),
        connectivityOverride(connection),
        ...overrides,
      ]);
      addTearDown(c.dispose);
      return c;
    }

    test('off by default; on persists across a restart; off restores every value at once', () async {
      final first = await container();
      expect(first.read(lowDataModeProvider), isFalse);
      expect(first.read(quoteUpdateIntervalProvider), Duration.zero);
      expect(first.read(candleWindowProvider), LiveCandlesNotifier.limit);
      expect(first.read(lowDataImageScaleProvider), 1);

      await first.read(lowDataModeProvider.notifier).set(true);
      expect(first.read(quoteUpdateIntervalProvider), const Duration(seconds: 5));
      expect(first.read(candleWindowProvider), kLowDataCandleWindow);
      expect(first.read(lowDataImageScaleProvider), kLowDataImageScale);
      expect(imageDecodeSize(100, 3, first.read(lowDataImageScaleProvider)), 150);

      final saved = (await SharedPreferences.getInstance()).getBool(kLowDataModeKey);
      expect(saved, isTrue);
      final restarted = await container(prefs: {kLowDataModeKey: true});
      expect(restarted.read(lowDataModeProvider), isTrue);

      await restarted.read(lowDataModeProvider.notifier).set(false);
      expect(restarted.read(quoteUpdateIntervalProvider), Duration.zero);
      expect(restarted.read(candleWindowProvider), LiveCandlesNotifier.limit);
    });

    test('candle window: the chart asks for (and keeps) fewer candles, back to the full window when off', () async {
      final c = await container(overrides: fakeMarketOverrides());
      const key = ('XAU/USD', Timeframe.h1);
      c.listen(liveCandlesProvider(key), (_, __) {});
      expect(await c.read(liveCandlesProvider(key).future), hasLength(LiveCandlesNotifier.limit));

      await c.read(lowDataModeProvider.notifier).set(true);
      expect(await c.read(liveCandlesProvider(key).future), hasLength(kLowDataCandleWindow));

      await c.read(lowDataModeProvider.notifier).set(false);
      expect(await c.read(liveCandlesProvider(key).future), hasLength(LiveCandlesNotifier.limit));
    });

    test('suggestion: on mobile data or a slow connection, never auto-enabled, dismissible and remembered', () async {
      final connection = FakeConnectivitySource(NetworkStatus.online, true);
      final c = await container(connection: connection);
      c.listen(lowDataSuggestionProvider, (_, __) {});
      await pumpEventQueue();
      expect(c.read(lowDataSuggestionProvider), LowDataReason.mobileData);
      expect(c.read(lowDataModeProvider), isFalse, reason: 'only suggested');

      connection.emitMobileData(false);
      await pumpEventQueue();
      expect(c.read(lowDataSuggestionProvider), isNull);

      for (var i = 0; i < kSlowSamples; i++) {
        c.read(slowConnectionProvider.notifier).record(const Duration(seconds: 3));
      }
      expect(c.read(lowDataSuggestionProvider), LowDataReason.slowConnection);
      c.read(slowConnectionProvider.notifier).record(const Duration(milliseconds: 200));
      expect(c.read(lowDataSuggestionProvider), isNull, reason: 'one fast request clears "slow"');

      connection.emitMobileData(true);
      await pumpEventQueue();
      connection.emit(NetworkStatus.offline);
      await pumpEventQueue();
      expect(c.read(lowDataSuggestionProvider), isNull, reason: 'no suggestion while offline');
      connection.emit(NetworkStatus.online);
      await pumpEventQueue();
      expect(c.read(lowDataSuggestionProvider), LowDataReason.mobileData);

      await c.read(lowDataSuggestionDismissedProvider.notifier).dismiss();
      expect(c.read(lowDataSuggestionProvider), isNull);
      final restarted = await container(prefs: {kLowDataSuggestionDismissedKey: true}, connection: connection);
      expect(restarted.read(lowDataSuggestionProvider), isNull);
    });

    test('the latency interceptor measures each answered request', () {
      final clock = FakeClock();
      final samples = <Duration>[];
      final interceptor = LatencyInterceptor(samples.add, clock: clock.call);
      final options = RequestOptions(path: '/x');
      interceptor.onRequest(options, RequestInterceptorHandler());
      clock.advance(const Duration(seconds: 3));
      interceptor.onResponse(Response<Object?>(requestOptions: options), ResponseInterceptorHandler());
      expect(samples, [const Duration(seconds: 3)]);
      // انقطع بدون جواب: ما بينحسب (هيداك offline)
      interceptor.onRequest(options, RequestInterceptorHandler());
      // الـ handler بيكمّل الخطأ لقدّام (مستقبل فاشل ما حدا بيسمعله هون)
      runZonedGuarded(
        () => interceptor.onError(DioException(requestOptions: options), ErrorInterceptorHandler()),
        (_, __) {},
      );
      expect(samples, hasLength(1));
    });

    test('hidden tabs do not reload by themselves; they catch up when shown (or when the mode is off)', () async {
      final connection = FakeConnectivitySource();
      var reloads = 0;
      final probe = Provider<int>((ref) {
        reloadWhenBackOnline(ref, tab: ShellTab.signals, needed: () => true, reload: () => reloads++);
        return 0;
      });
      final c = await container(connection: connection);
      c.listen(probe, (_, __) {});
      c.listen(networkStatusProvider, (_, __) {});

      // عادي: رجع الاتصال → تحميل فورًا حتى لو التبويب مخفي
      connection.emit(NetworkStatus.offline);
      await pumpEventQueue();
      connection.emit(NetworkStatus.online);
      await pumpEventQueue();
      expect(reloads, 1);

      await c.read(lowDataModeProvider.notifier).set(true);
      connection.emit(NetworkStatus.offline);
      await pumpEventQueue();
      connection.emit(NetworkStatus.online);
      await pumpEventQueue();
      expect(reloads, 1, reason: 'Signals tab hidden: waits');

      c.read(currentShellTabProvider.notifier).state = ShellTab.signals;
      await pumpEventQueue();
      expect(reloads, 2, reason: 'shown → catches up once');

      c.read(currentShellTabProvider.notifier).state = ShellTab.home;
      connection.emit(NetworkStatus.offline);
      await pumpEventQueue();
      connection.emit(NetworkStatus.online);
      await pumpEventQueue();
      expect(reloads, 2);
      await c.read(lowDataModeProvider.notifier).set(false);
      await pumpEventQueue();
      expect(reloads, 3, reason: 'turning the mode off restores the normal reload at once');
    });
  });
}
