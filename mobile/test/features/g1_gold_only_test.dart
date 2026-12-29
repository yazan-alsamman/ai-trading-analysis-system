// G1 (2026-12-13): التطبيق ذهب بس. ما في أزواج محاكاة ولا شارة "Simulated"
// بأي شاشة، الشاشات الأساسية بتشتغل بالذهب لحاله، أداة الذهب بتنحل من
// `GET /market/instruments` (provider واحد، ولا شاشة بتكتب الرمز)، تنظيف بقايا
// `sim:` مرة وحدة، مسارات Workspaces / Insights / Backtest القديمة ما بتطيّح
// التطبيق، والتشغيل بلا flags.

import 'dart:async';
import 'dart:io';

import 'package:drift/drift.dart' show driftRuntimeOptions;
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:trading_app/app/app.dart';
import 'package:trading_app/app/router/app_router.dart';
import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/database/app_database_holder.dart';
import 'package:trading_app/core/database/database_providers.dart';
import 'package:trading_app/core/database/user_cache_guard.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/features/home/views/home_screen.dart';
import 'package:trading_app/features/home/widgets/gold_header_card.dart';
import 'package:trading_app/features/markets/data/api_market_data_repository.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/markets/data/market_cache.dart';
import 'package:trading_app/features/markets/data/market_providers.dart';
import 'package:trading_app/features/markets/models/instrument_catalog.dart';
import 'package:trading_app/features/markets/models/market_models.dart';

import '../helpers/fake_ai_setups.dart';
import '../helpers/fake_instrument_resolver.dart';
import '../helpers/test_app.dart';

/// الخادم ما بيرد (خطأ 500) على قائمة الأدوات
final class _FailingResolver implements InstrumentResolver {
  @override
  Future<List<ResolvedInstrument>> resolve() async => throw const ApiException(ApiErrorKind.server, statusCode: 500);
}

/// السوق متل التطبيق: مستودع الـ API تحت الحلّ (بلا كاش)، الحلّ من [resolver]
List<Override> _realMarket(InstrumentResolver resolver) => [
      instrumentResolverProvider.overrideWithValue(resolver),
      marketCacheEnabledProvider.overrideWithValue(false),
      marketDataRepositoryProvider.overrideWith(createMarketDataRepository),
    ];

final _pairs = RegExp(r'EUR/USD|GBP/USD|USD/JPY|EURUSD|GBPUSD|USDJPY');

/// ولا زوج محاكى ولا كلمة "Simulated" / "محاكاة" (شارة المصدر القديمة) على الشاشة
void _expectGoldOnly(String where) {
  expect(find.textContaining(_pairs, findRichText: true), findsNothing, reason: '$where: a simulated pair');
  expect(find.text('Simulated'), findsNothing, reason: '$where: a Simulated tag');
  expect(find.text('محاكاة'), findsNothing, reason: '$where: a Simulated tag (AR)');
}

Quote _quote(String key, double price) => Quote(symbol: key, price: price, reference: price, time: kTestNow);

List<Candle> _candles(double close) => [
      for (var i = 0; i < 3; i++)
        Candle(
          time: kTestNow.subtract(Duration(hours: 3 - i)),
          open: close,
          high: close + 1,
          low: close - 1,
          close: close,
          volume: 1,
        ),
    ];

Future<int> _signalRows(AppDatabaseHolder db) =>
    db.run((d) async => (await d.customSelect('SELECT COUNT(*) AS n FROM cached_signals').getSingle()).read<int>('n'));

Future<void> _seedLegacyRows(AppDatabaseHolder db) async {
  final cache = MarketCache(db);
  await cache.saveQuotes([_quote('sim:EUR/USD', 1.08), _quote('sim:XAU/USD', 2045), _quote('real:XAU/USD', 2650)], kTestNow);
  await cache.saveCandles('sim:EUR/USD', Timeframe.h1, _candles(1.08), kTestNow);
  await cache.saveCandles('real:XAU/USD', Timeframe.h1, _candles(2650), kTestNow);
  await db.run((d) => d.customStatement(
        'INSERT INTO cached_signals (scope, owner, id, position, payload, saved_at, valid_until) '
        "VALUES ('feed', 'u1', 's1', 0, '{}', 0, 0)",
      ));
}

void main() {
  driftRuntimeOptions.dontWarnAboutMultipleDatabases = true;

  group('screens: gold only, no simulated pair or Simulated tag', () {
    for (final (name, route) in [
      ('Home', AppRoutes.home),
      ('Signals', AppRoutes.signals),
      ('Assistant', AppRoutes.assistant),
      ('Community', AppRoutes.community),
      ('Profile', AppRoutes.profile),
      ('Alerts (inbox)', AppRoutes.notifications),
      ('Old Market link → Home (G2)', '/home/market/XAU%2FUSD'),
    ]) {
      for (final locale in ['en', 'ar']) {
        testWidgets('$name ($locale) renders with gold only', (tester) async {
          usePhoneSize(tester, height: 2400);
          await tester.pumpWidget(await testScope(TestApp(initialRoute: route), locale: locale));
          await settleMocks(tester);
          expect(tester.takeException(), isNull);
          _expectGoldOnly('$name $locale');
          if (route == AppRoutes.home || route.contains('/market/')) {
            expect(find.byType(GoldHeaderCard), findsOneWidget, reason: 'one gold header, no other instrument');
            expect(
              find.byWidgetPredicate((w) => w is GoldHeaderCard && w.instrument.symbol == kGoldSymbol),
              findsOneWidget,
            );
          }
        });
      }
    }

    testWidgets('Home alerts (G2): "Set alert" on gold, the sheet has no instrument picker', (tester) async {
      usePhoneSize(tester, height: 2400);
      await tester.pumpWidget(await testScope(const TestApp(home: HomeScreen())));
      await settleMocks(tester);
      await scrollTo(tester, find.byTooltip('Set alert'));
      await tester.tap(find.byTooltip('Set alert'));
      await tester.pumpAndSettle();
      expect(find.byType(DropdownButton<String>), findsNothing);
      expect(find.byType(DropdownMenu<String>), findsNothing);
      _expectGoldOnly('alert sheet');
    });
  });

  group('the gold instrument provider', () {
    test('success: gold with its server id (from the resolver, never written by a screen)', () async {
      final c = ProviderContainer(overrides: [
        connectivityOverride(),
        instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: const {kGoldSymbol: 'srv-gold'})),
      ]);
      addTearDown(c.dispose);
      final gold = await c.read(goldInstrumentProvider.future);
      expect(gold!.symbol, kGoldSymbol);
      expect(gold.id, 'srv-gold');
      expect(c.read(goldSymbolProvider), kGoldSymbol);
    });

    test('the server lists no active gold → null (not a crash), no symbol', () async {
      final c = ProviderContainer(overrides: [
        connectivityOverride(),
        instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver()),
      ]);
      addTearDown(c.dispose);
      expect(await c.read(goldInstrumentProvider.future), isNull);
      expect(c.read(goldSymbolProvider), isNull);
      expect(c.read(realSymbolsProvider), isEmpty);
    });

    test('the server cannot be read → an error value (the screens show their error state)', () async {
      final c = ProviderContainer(overrides: [
        connectivityOverride(),
        instrumentResolverProvider.overrideWithValue(_FailingResolver()),
      ]);
      addTearDown(c.dispose);
      await expectLater(c.read(goldInstrumentProvider.future), throwsA(isA<ApiException>()));
      expect(c.read(goldSymbolProvider), isNull);
    });

    testWidgets('Home with no instrument: a calm "not available" state with Try again, no empty section',
        (tester) async {
      usePhoneSize(tester, height: 2000);
      final resolver = FakeInstrumentResolver();
      await tester.pumpWidget(await testScope(const TestApp(home: HomeScreen()), overrides: _realMarket(resolver)));
      await settleMocks(tester);
      expect(tester.takeException(), isNull);
      expect(find.text('Gold isn’t available right now'), findsOneWidget);
      expect(find.text('Try again'), findsOneWidget);
      expect(find.byType(GoldHeaderCard), findsNothing);
      _expectGoldOnly('Home without gold');

      // الخادم صار يعرض الذهب: Try again بيجيبه
      resolver.real = const {kGoldSymbol: kTestGoldId};
      await tester.tap(find.text('Try again'));
      await settleMocks(tester);
      expect(find.text('Gold isn’t available right now'), findsNothing);
    });

    testWidgets('Home when the instrument list fails: the error state with Retry, no crash', (tester) async {
      usePhoneSize(tester, height: 2000);
      await tester.pumpWidget(
          await testScope(const TestApp(home: HomeScreen()), overrides: _realMarket(_FailingResolver())));
      await settleMocks(tester);
      expect(tester.takeException(), isNull);
      expect(find.text('Prices could not be loaded.'), findsOneWidget);
    });

    test('the market source is the API repository on the resolved gold (no hybrid, no simulation)', () {
      final c = ProviderContainer(overrides: [connectivityOverride()]);
      addTearDown(c.dispose);
      expect(c.read(marketSourceRepositoryProvider), isA<ApiMarketDataRepository>());
      expect(c.read(instrumentResolverProvider), isA<ApiInstrumentResolver>());
    });

    test('no screen hard-codes the gold symbol or a pair (grep of lib/)', () {
      // instrument_catalog = مصدر الرمز الوحيد (kGoldSymbol)؛ coach (ما بينلمس)
      // وصفحة التصميم (dev) خارج الشاشات
      final allowed = {
        'lib/features/markets/models/instrument_catalog.dart',
        'lib/dev/design_system_screen.dart',
      };
      final offenders = <String>[];
      for (final entity in Directory('lib').listSync(recursive: true)) {
        if (entity is! File || !entity.path.endsWith('.dart')) continue;
        final path = entity.path.replaceAll(r'\', '/');
        if (allowed.contains(path) || path.startsWith('lib/features/coach/')) continue;
        final code = entity.readAsLinesSync().where((l) => !l.trimLeft().startsWith('//')).join('\n');
        if (RegExp(r'''['"]XAU/USD['"]''').hasMatch(code) || _pairs.hasMatch(code)) offenders.add(path);
      }
      expect(offenders, isEmpty);
    });
  });

  group('sim: cache cleanup (once, on app start)', () {
    late AppDatabaseHolder db;

    setUp(() {
      db = AppDatabaseHolder.memory();
      addTearDown(db.close);
    });

    Future<ProviderContainer> container(Map<String, Object> prefs) async {
      SharedPreferences.setMockInitialValues(prefs);
      final shared = await SharedPreferences.getInstance();
      final c = ProviderContainer(overrides: [
        sharedPreferencesProvider.overrideWithValue(shared),
        appDatabaseProvider.overrideWithValue(db),
      ]);
      addTearDown(c.dispose);
      return c;
    }

    test('deletes the sim: rows, the saved simulated signals and the dropped features\' keys; keeps the rest',
        () async {
      await _seedLegacyRows(db);
      final c = await container({
        'signal_profile': '{"symbols":["EUR/USD"]}',
        'workspaces': '[]',
        'workspaces_active': 'w1',
        'price_alerts': '[]',
        'theme_mode': 'dark',
      });
      await c.read(legacySimCleanupProvider.future);

      final quotes = (await MarketCache(db).readQuotes())!.value;
      expect(quotes.map((q) => q.symbol), ['real:XAU/USD']);
      expect(await MarketCache(db).readCandles('sim:EUR/USD', Timeframe.h1), isNull);
      expect(await MarketCache(db).readCandles('real:XAU/USD', Timeframe.h1), isNotNull);
      expect(await _signalRows(db), 0);
      final prefs = c.read(sharedPreferencesProvider);
      for (final key in kLegacyG1Keys) {
        expect(prefs.containsKey(key), isFalse, reason: key);
      }
      expect(prefs.getString('theme_mode'), 'dark', reason: 'device settings stay');
      expect(prefs.getBool(kG1CleanupDoneKey), isTrue);
    });

    test('runs once: with the marker set nothing is touched again', () async {
      await _seedLegacyRows(db);
      final c = await container({kG1CleanupDoneKey: true, 'workspaces': '[]'});
      await c.read(legacySimCleanupProvider.future);
      expect((await MarketCache(db).readQuotes())!.value, hasLength(3));
      expect(await _signalRows(db), 1);
      expect(c.read(sharedPreferencesProvider).containsKey('workspaces'), isTrue);
    });

    test('nothing to clean (fresh install): no error, the marker is set', () async {
      final c = await container(const {});
      await c.read(legacySimCleanupProvider.future);
      expect(c.read(sharedPreferencesProvider).getBool(kG1CleanupDoneKey), isTrue);
      expect(await MarketCache(db).readQuotes(), isNull);
    });

    testWidgets('TradingApp runs it at start', (tester) async {
      final app = AppDatabaseHolder.memory();
      addTearDown(() => unawaited(app.close()));
      await tester.pumpWidget(await testScope(
        const TradingApp(),
        signedIn: null,
        sessionRestored: false,
        prefs: const {'workspaces': '[]', 'signal_profile': '{}'},
        overrides: [appDatabaseProvider.overrideWithValue(app)],
      ));
      for (var i = 0; i < 20; i++) {
        await tester.pump(const Duration(milliseconds: 100));
      }
      await settleMocks(tester);
      final prefs = await SharedPreferences.getInstance();
      expect(prefs.getBool(kG1CleanupDoneKey), isTrue);
      expect(prefs.containsKey('workspaces'), isFalse);
      expect(prefs.containsKey('signal_profile'), isFalse);
    });
  });

  group('old routes are gone and never crash', () {
    for (final route in [
      '/signals/insights',
      '/signals/ai-insights',
      '/signals/backtest',
      '/signals/s1',
      '/home/signal/s1',
      '/home/workspaces',
      '/workspaces',
    ]) {
      testWidgets('$route → the "route not found" screen', (tester) async {
        usePhoneSize(tester);
        await tester.pumpWidget(await testScope(TestApp(initialRoute: route)));
        await settleMocks(tester);
        expect(tester.takeException(), isNull);
        expect(find.byType(UnknownRouteScreen), findsOneWidget);
      });
    }
  });

  group('run configuration: no flags', () {
    test('ApiConfig from the environment has only the base URL', () {
      final config = ApiConfig.fromEnvironment();
      // R10b: بلا dart-define = السيرفر الحقيقي (الاختبارات ما بتوصلو: testScope +
      // flutter_test_config.dart)، ولا flag تاني
      expect(config.baseUrl, ApiConfig.serverBaseUrl);
    });

    test('lib/ never reads USE_REAL_API (only API_BASE_URL is a dart-define)', () {
      final defines = <String>{};
      for (final entity in Directory('lib').listSync(recursive: true)) {
        if (entity is! File || !entity.path.endsWith('.dart')) continue;
        for (final m in RegExp(r'''fromEnvironment\(\s*['"]([A-Z_]+)['"]''').allMatches(entity.readAsStringSync())) {
          defines.add(m.group(1)!);
        }
      }
      expect(defines, isNot(contains('USE_REAL_API')));
      expect(defines, contains('API_BASE_URL'));
    });
  });
}
