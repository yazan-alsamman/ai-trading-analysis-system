// R4: real gold (XAU/USD) prices and candles on the hybrid catalog. Fake Dio /
// fake repositories only - never the real network.

import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/database/app_database_holder.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/core/widgets/source_tag.dart';
import 'package:trading_app/features/home/widgets/watchlist_row.dart';
import 'package:trading_app/features/markets/data/api_market_data_repository.dart';
import 'package:trading_app/features/markets/data/caching_market_data_repository.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/markets/data/market_cache.dart';
import 'package:trading_app/features/markets/data/market_data_repository.dart';
import 'package:trading_app/features/markets/data/market_providers.dart';
import 'package:trading_app/features/markets/data/market_status.dart';
import '../../helpers/fake_market.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/markets/views/market_screen.dart';
import 'package:trading_app/features/markets/widgets/feed_status_pill.dart';
import 'package:trading_app/features/markets/widgets/last_updated_line.dart';
import 'package:trading_app/features/markets/widgets/market_hero.dart';
import 'package:trading_app/features/markets/widgets/market_status_pill.dart';
import 'package:trading_app/features/markets/widgets/price_chart.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_instrument_resolver.dart';
import '../../helpers/test_app.dart';

const _goldId = 'srv-gold';

Map<String, Object?> _goldRow({String source = 'fxpro', String id = _goldId}) => {
      'id': id,
      'symbol': 'XAU/USD',
      'source': source,
      'market': 'commodity',
      'base_asset': 'XAU',
      'quote_asset': 'USD',
      'price_precision': 2,
      'is_active': true,
    };

Candle _bar(DateTime time, double close) =>
    Candle(time: time, open: close - 0.5, high: close + 1, low: close - 1, close: close, volume: 10);

/// [n] hourly bars ending with the bar that starts at [last], closes 2600, 2601, ...
List<Candle> _hourly(DateTime last, int n) => [
      for (var i = 0; i < n; i++) _bar(last.subtract(Duration(hours: n - 1 - i)), 2600.0 + i),
    ];

Map<String, Object?> _seriesJson(List<Object?> candles) =>
    {'instrument_id': _goldId, 'timeframe': '1h', 'candles': candles};

Map<String, Object?> _candleJson(DateTime t, double close) => {
      'time': t.millisecondsSinceEpoch ~/ 1000,
      'open': close - 0.5,
      'high': close + 1,
      'low': close - 1,
      'close': close,
      'volume': 10,
    };

/// The real side for widget tests: gold candles ending at [lastBar] (no network).
final class _FakeRealGold implements MarketDataRepository {
  _FakeRealGold({required this.lastBar});

  final DateTime lastBar;


  @override
  Future<List<Instrument>> instruments() async =>
      const [Instrument(symbol: 'XAU/USD', kind: MarketKind.commodity, precision: 2)];

  @override
  Future<List<Candle>> candles(String symbol, Timeframe timeframe, {int limit = 300}) async {
    final n = limit < 60 ? limit : 60;
    final last = timeframe.bucketStart(lastBar);
    return [for (var i = 0; i < n; i++) _bar(last.subtract(timeframe.duration * (n - 1 - i)), 2600.0 + i)];
  }

  @override
  Future<List<Quote>> quotes() async => [
        quoteFromHourlyCandles('XAU/USD', await candles('XAU/USD', Timeframe.h1, limit: kQuoteHourlyCandles),
            now: kTestNow)!,
      ];

  @override
  Stream<List<Quote>> ticks() => const Stream.empty();

  @override
  Stream<Candle> liveCandles(String symbol, Timeframe timeframe) => const Stream.empty();
}

/// R7a3: Saturday 17 Oct 2026 12:00 UTC: gold's session is closed (local rule)
final _weekend = DateTime.utc(2026, 10, 17, 12);

MarketStatus? _status(WidgetTester tester) =>
    tester.widgetList<MarketStatusPill>(find.byType(MarketStatusPill)).map((p) => p.status).firstOrNull;

/// Gold (fake server id) on the real-side fake (G1: no hybrid, no simulated pairs)
List<Override> _hybridOverrides({DateTime? lastBar, DateTime? marketNow}) => [
      instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: {'XAU/USD': _goldId})),
      marketDataRepositoryProvider
          .overrideWithValue(_FakeRealGold(lastBar: lastBar ?? DateTime.utc(2026, 10, 21, 14))),
      if (marketNow != null) marketNowProvider.overrideWithValue(() => marketNow),
    ];

Finder _sourceTag(SourceKind kind) => find.byWidgetPredicate((w) => w is SourceTag && w.kind == kind);

Finder _row(String symbol) => find.byWidgetPredicate((w) => w is WatchlistRow && w.instrument.symbol == symbol);

Future<void> _pumpMarket(WidgetTester tester, String symbol, {DateTime? lastBar, DateTime? marketNow}) async {
  usePhoneSize(tester, height: 1800);
  await tester.pumpWidget(await testScope(
    TestApp(home: MarketScreen(symbol: symbol)),
    overrides: _hybridOverrides(lastBar: lastBar, marketNow: marketNow),
  ));
  await tester.pumpAndSettle();
}

void main() {
  group('quote math (price = last 1h close, 24h change vs the close 24 hours earlier)', () {
    final last = DateTime.utc(2026, 10, 21, 14);

    test('25 continuous bars: reference = the first close; open bar → time = now, not closed', () {
      final q = quoteFromHourlyCandles('XAU/USD', _hourly(last, 25), now: last.add(const Duration(minutes: 20)))!;
      expect(q.price, 2624);
      expect(q.reference, 2600);
      expect(q.changePercent, closeTo(24 / 2600 * 100, 1e-9));
      expect(q.time, last.add(const Duration(minutes: 20)));
      expect(q.closed, isFalse);
    });

    test('a missing hour (daily break) → still the bar exactly 24 hours earlier', () {
      final bars = _hourly(last, 26)..removeAt(10);
      final q = quoteFromHourlyCandles('XAU/USD', bars, now: last)!;
      final dayBefore = bars.firstWhere((c) => c.time == last.subtract(const Duration(hours: 24)));
      expect(q.reference, dayBefore.close);
    });

    test('after a weekend: the newest bar at or before 24 hours earlier (Friday close)', () {
      final friday = [for (var h = 5; h <= 20; h++) _bar(DateTime.utc(2026, 10, 16, h), 2500.0 + h)];
      final monday = [
        _bar(DateTime.utc(2026, 10, 18, 22), 2531),
        _bar(DateTime.utc(2026, 10, 18, 23), 2532),
        _bar(DateTime.utc(2026, 10, 19), 2533),
        _bar(DateTime.utc(2026, 10, 19, 1), 2534),
      ];
      final q = quoteFromHourlyCandles('XAU/USD', [...friday, ...monday], now: DateTime.utc(2026, 10, 19, 1, 30))!;
      expect(q.price, 2534);
      expect(q.reference, 2520, reason: 'Friday 20:00 close');
      expect(q.closed, isFalse);
    });

    test('less than 24 hours of history → no invented change (0%)', () {
      final q = quoteFromHourlyCandles('XAU/USD', _hourly(last, 5), now: last)!;
      expect(q.reference, q.price);
      expect(q.changePercent, 0);
    });

    test('market closed: the last bar ended long before → closed, time = end of the last bar', () {
      final friday = DateTime.utc(2026, 10, 16, 20);
      final q = quoteFromHourlyCandles('XAU/USD', _hourly(friday, 25), now: DateTime.utc(2026, 10, 17, 12))!;
      expect(q.closed, isTrue);
      expect(q.time, DateTime.utc(2026, 10, 16, 21));
      expect(q.price, 2624);
    });

    test('the daily break (last bar ended 20 minutes ago) is not "closed"; 31 minutes is', () {
      final bars = _hourly(DateTime.utc(2026, 10, 21, 20), 25);
      expect(quoteFromHourlyCandles('XAU/USD', bars, now: DateTime.utc(2026, 10, 21, 21, 20))!.closed, isFalse);
      expect(quoteFromHourlyCandles('XAU/USD', bars, now: DateTime.utc(2026, 10, 21, 21, 31))!.closed, isTrue);
    });

    test('no candles → no quote', () {
      expect(quoteFromHourlyCandles('XAU/USD', const [], now: last), isNull);
    });
  });

  group('ApiMarketDataRepository (fake Dio)', () {
    late DateTime now;
    late FakeApiAdapter adapter;
    late ApiMarketDataRepository repo;

    ApiMarketDataRepository build(FakeApiAdapter a) => ApiMarketDataRepository(
          fakeApiClient(a, now: () => now),
          resolver: FakeInstrumentResolver(real: {'XAU/USD': _goldId}),
          now: () => now,
        );

    setUp(() {
      now = DateTime.utc(2026, 10, 21, 14, 20);
      adapter = FakeApiAdapter((o) => FakeReply(200, _seriesJson([
            for (final c in _hourly(DateTime.utc(2026, 10, 21, 14), 25)) _candleJson(c.time, c.close),
          ])));
      repo = build(adapter);
    });

    test('candle DTO parsing: invalid items dropped, sorted ascending, duplicate time → the later one', () async {
      final t = DateTime.utc(2026, 10, 21, 10);
      adapter.handler = (o) => FakeReply(200, _seriesJson([
            _candleJson(t.add(const Duration(hours: 2)), 2602),
            _candleJson(t, 2600),
            {'time': t.millisecondsSinceEpoch ~/ 1000 + 3600, 'open': 2601, 'high': 2602, 'low': 2600}, // no close
            {..._candleJson(t.add(const Duration(hours: 3)), 2603), 'high': 2590}, // high < low
            {..._candleJson(t.add(const Duration(hours: 4)), 2604), 'open': -1}, // price ≤ 0
            {..._candleJson(t.add(const Duration(hours: 5)), 2605), 'time': 'not a time'},
            'not an object',
            _candleJson(t.add(const Duration(hours: 2)), 2612), // same time again: the later item wins
          ]));
      final candles = await repo.candles('XAU/USD', Timeframe.h1, limit: 10);
      expect(candles.map((c) => c.time), [t, t.add(const Duration(hours: 2))]);
      expect(candles.last.close, 2612);
      expect(adapter.requests.single.uri.path, endsWith('/market/instruments/$_goldId/candles'));
      expect(adapter.requests.single.uri.queryParameters, {'timeframe': '1h', 'limit': '10'});
    });

    test('a body that is not a CandleSeries → empty (no crash)', () async {
      adapter.handler = (o) => const FakeReply(200, ['x']);
      expect(await repo.candles('XAU/USD', Timeframe.m15), isEmpty);
    });

    test('every app timeframe maps 1:1 to the server value (1m 15m 1h 4h 1d)', () async {
      for (final tf in Timeframe.values) {
        await repo.candles('XAU/USD', tf, limit: 5);
      }
      expect([for (final r in adapter.requests) r.uri.queryParameters['timeframe']], ['1m', '15m', '1h', '4h', '1d']);
    });

    test('quotes: gold only, price + 24h change from 1h × 25 candles', () async {
      final quotes = await repo.quotes();
      expect(quotes.single.symbol, 'XAU/USD');
      expect(quotes.single.price, 2624);
      expect(quotes.single.reference, 2600);
      expect(adapter.requests.single.uri.queryParameters, {'timeframe': '1h', 'limit': '25'});
    });

    test('a symbol the server did not list (old EUR/USD) is never sent to the server', () async {
      await expectLater(repo.candles('EUR/USD', Timeframe.h1), throwsA(isA<ApiException>()));
      expect(adapter.requests, isEmpty);
    });

    test('identical in-flight requests are sent once (price + sparkline = one 1h × 25 call)', () async {
      await Future.wait([repo.quotes(), repo.candles('XAU/USD', Timeframe.h1, limit: 25), repo.quotes()]);
      expect(adapter.requests, hasLength(1));
    });

    test('per-(instrument, timeframe) results are reused; a bigger window, expire() or 60 s ask again', () async {
      await repo.quotes();
      expect((await repo.candles('XAU/USD', Timeframe.h1, limit: 10)), hasLength(10));
      expect(adapter.requests, hasLength(1), reason: 'reused');
      await repo.candles('XAU/USD', Timeframe.h1, limit: 300);
      expect(adapter.requests, hasLength(2), reason: 'bigger window');
      await repo.candles('XAU/USD', Timeframe.h1, limit: 25);
      expect(adapter.requests, hasLength(2), reason: 'the 300 result covers 25');
      repo.requests.expire(); // pull-to-refresh
      await repo.quotes();
      expect(adapter.requests, hasLength(3));
      now = now.add(const Duration(seconds: 61));
      await repo.quotes();
      expect(adapter.requests, hasLength(4));
    });

    test('429: Retry-After is respected (no request until it passes), then works again', () async {
      var limited = true;
      adapter.handler = (o) => limited
          ? const FakeReply(429, {'detail': 'Too many requests'}, {'Retry-After': '30'})
          : FakeReply(200, _seriesJson([_candleJson(DateTime.utc(2026, 10, 21, 14), 2650)]));
      final first = await repo.candles('XAU/USD', Timeframe.h1).then<Object?>((_) => null, onError: (Object e) => e);
      expect(first, isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.rateLimited));
      expect((first! as ApiException).retryAfter, const Duration(seconds: 30));
      limited = false;
      now = now.add(const Duration(seconds: 10));
      await expectLater(
        repo.quotes(),
        throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.rateLimited)),
      );
      expect(adapter.requests, hasLength(1), reason: 'nothing sent while waiting');
      now = now.add(const Duration(seconds: 21));
      expect((await repo.candles('XAU/USD', Timeframe.h1)).single.close, 2650);
      expect(adapter.requests, hasLength(2));
    });

    test('no polling: ticks() never emits and never requests', () async {
      expect(await repo.ticks().toList(), isEmpty);
      expect(adapter.requests, isEmpty);
    });
  });

  group('resolver on the app providers (G1: always real, fake Dio)', () {
    // the auth interceptor reads the (empty) token store on every request
    setUp(() => FlutterSecureStorage.setMockInitialValues({}));

    ProviderContainer container(FakeApiAdapter adapter) {
      final c = ProviderContainer(overrides: [
        connectivityOverride(),
        apiConfigProvider.overrideWithValue(const ApiConfig(baseUrl: kTestApiBaseUrl)),
        apiHttpAdapterProvider.overrideWithValue(adapter),
      ]);
      addTearDown(c.dispose);
      return c;
    }

    FakeApiAdapter server({required List<Map<String, Object?>> instruments, int status = 200}) => FakeApiAdapter((o) {
          if (o.uri.path.endsWith('/market/instruments')) return FakeReply(status, {'items': instruments, 'total': 1});
          return FakeReply(200, _seriesJson([
            for (final c in _hourly(DateTime.utc(2026, 10, 21, 14), 25)) _candleJson(c.time, c.close),
          ]));
        });

    test('found: gold from the server (by its id); nothing else', () async {
      final adapter = server(instruments: [_goldRow()]);
      final c = container(adapter);
      final repo = c.read(marketSourceRepositoryProvider);
      expect(repo, isA<ApiMarketDataRepository>());
      final quotes = {for (final q in await repo.quotes()) q.symbol: q};
      expect(quotes['XAU/USD']!.price, 2624);
      expect(quotes.keys, ['XAU/USD']);
      expect(adapter.to('/market/instruments/$_goldId/candles'), hasLength(1));
      expect(c.read(realSymbolsProvider), {'XAU/USD'});
      expect((await c.read(goldInstrumentProvider.future))!.id, _goldId);
    });

    test('not found: the server does not list gold → no gold at all (calm "not available"), no candle request', () async {
      final adapter = server(instruments: const []);
      final c = container(adapter);
      expect(await c.read(marketSourceRepositoryProvider).quotes(), isEmpty);
      expect(adapter.to('/candles'), isEmpty);
      expect(await c.read(goldInstrumentProvider.future), isNull);
      expect(c.read(goldSymbolProvider), isNull);
      expect(c.read(realSymbolsProvider), isEmpty);
    });

    test('duplicate source: a non-fxpro row is ignored, the fxpro row (its id) is used', () async {
      final adapter = server(instruments: [_goldRow(source: 'oanda', id: 'other'), _goldRow()]);
      final c = container(adapter);
      final resolved = await c.read(resolvedInstrumentsProvider.future);
      expect(resolved['XAU/USD']!.id, _goldId);
      await c.read(marketSourceRepositoryProvider).candles('XAU/USD', Timeframe.h4);
      expect(adapter.to('/market/instruments/$_goldId/candles'), hasLength(1));
      expect(adapter.to('/market/instruments/other/candles'), isEmpty);
    });

    test('resolution fails (server error) → an error (never simulated prices), one request until a retry', () async {
      final adapter = server(instruments: [_goldRow()], status: 500);
      final c = container(adapter);
      final repo = c.read(marketSourceRepositoryProvider);
      await expectLater(repo.quotes(), throwsA(anything));
      expect(adapter.to('/candles'), isEmpty);
      await expectLater(c.read(goldInstrumentProvider.future), throwsA(anything));
      expect(adapter.to('/market/instruments'), hasLength(1), reason: 'one answer per session until a retry');
    });

    test('G1: no flag: the market source is always the API repository under the cache', () async {
      final adapter = server(instruments: [_goldRow()]);
      final c = container(adapter);
      expect(c.read(marketSourceRepositoryProvider), isA<ApiMarketDataRepository>());
      expect(c.read(marketDataRepositoryProvider), isA<CachingMarketDataRepository>());
    });

    test('while the server list is loading no instrument is known (no symbol shown, nothing simulated)', () {
      final c = container(server(instruments: [_goldRow()]));
      expect(c.read(realSymbolsProvider), isEmpty);
      expect(c.read(goldSymbolProvider), isNull);
      expect(c.read(goldInstrumentProvider).isLoading, isTrue);
    });
  });

  group('offline cache keyed by source', () {
    late AppDatabaseHolder db;

    setUp(() {
      db = AppDatabaseHolder.memory();
      addTearDown(db.close);
    });

    CachingMarketDataRepository caching(MarketDataRepository source, {bool offline = false}) =>
        CachingMarketDataRepository(
          source: source,
          cache: MarketCache(db),
          isOffline: () => offline,
          clock: () => kTestNow,
        );

    test('gold is saved as real:XAU/USD (G1: no sim: key is written)', () async {
      final r = caching(_FakeRealGold(lastBar: DateTime.utc(2026, 10, 21, 14)));
      await r.quotes();
      await r.candles('XAU/USD', Timeframe.h1);
      await r.flushWrites();
      expect((await MarketCache(db).readQuotes())!.value.single.symbol, 'real:XAU/USD');
      expect(await MarketCache(db).readCandles('real:XAU/USD', Timeframe.h1), isNotNull);
      expect(await MarketCache(db).readCandles('XAU/USD', Timeframe.h1), isNull);
    });

    test('offline: the cached real gold is shown (Offline pill + "Last updated")', () async {
      final online = caching(_FakeRealGold(lastBar: DateTime.utc(2026, 10, 21, 14)));
      await online.quotes();
      await online.candles('XAU/USD', Timeframe.h1);
      await online.flushWrites();

      final offline = caching(_FakeRealGold(lastBar: DateTime.utc(2026, 10, 21, 14)), offline: true);
      expect((await offline.quotes()).single.price, 2624);
      expect(offline.servingCache.value, isTrue, reason: 'Offline pill + "Last updated"');
      expect(await offline.candles('XAU/USD', Timeframe.h1), isNotEmpty);
    });

    test('a pre-G1 SIMULATED gold row (sim:XAU/USD) is never read', () async {
      await MarketCache(db).saveQuotes([Quote(symbol: 'sim:XAU/USD', price: 2045, reference: 2040, time: kTestNow)], kTestNow);
      await MarketCache(db).saveCandles('sim:XAU/USD', Timeframe.h1, _hourly(DateTime.utc(2026, 10, 21, 14), 3), kTestNow);
      final offline = caching(_FakeRealGold(lastBar: DateTime.utc(2026, 10, 21, 14)), offline: true);
      await expectLater(offline.quotes(), throwsA(isA<MarketOfflineException>()));
      await expectLater(offline.candles('XAU/USD', Timeframe.h1), throwsA(isA<MarketOfflineException>()));
    });

    test('rows saved before R4 (no source in the key) are never read', () async {
      await MarketCache(db).saveQuotes([Quote(symbol: 'XAU/USD', price: 2045, reference: 2040, time: kTestNow)], kTestNow);
      final r = caching(FakeMarketDataRepository(), offline: true);
      await expectLater(r.quotes(), throwsA(isA<MarketOfflineException>()));
    });

    test('key helpers round-trip', () {
      expect(MarketCache.key('XAU/USD'), 'real:XAU/USD');
      expect(MarketCache.parseKey('real:XAU/USD'), 'XAU/USD');
      expect(MarketCache.parseKey('sim:EUR/USD'), isNull, reason: 'pre-G1 simulated rows are never read');
      expect(MarketCache.parseKey('EUR/USD'), isNull);
    });
  });

  group('screens: hidden elements on the real instrument', () {
    testWidgets('Market (gold, R7a3 no socket = Delayed, never Live): real price, chart, Set alert; no model read, forecast or sizing',
        (tester) async {
      final semantics = tester.ensureSemantics();
      await _pumpMarket(tester, 'XAU/USD');
      expect(find.text('2624.00'), findsOneWidget, reason: 'the last close of the 1h × 25 series');
      // U1: المصدر الحقيقي بوصف الشارة الصوتي بدل شارة "Live" تانية
      expect(_sourceTag(SourceKind.live), findsNothing);
      // R7a3: سوق مفتوح بلا WebSocket (R4) = Delayed، مش Live
      expect(find.text('Live'), findsNothing);
      expect(find.text('Delayed'), findsOneWidget);
      expect(find.bySemanticsLabel('Delayed, Source: live market data'), findsOneWidget);
      expect(find.text('Simulated'), findsNothing);
      expect(_status(tester), MarketStatus.delayed);
      expect(find.byType(FeedStatusPill), findsNothing);
      expect(find.byType(PriceChart), findsOneWidget);
      expect(find.text('Size this trade'), findsNothing);
      expect(find.text('Forecast'), findsNothing);
      expect(find.text('Request analysis'), findsNothing);
      // G1: alerts are always real (on the server) → Set alert on gold
      expect(find.text('Set alert'), findsOneWidget);
      expect(tester.takeException(), isNull);
      semantics.dispose();
    });

    testWidgets('U1/R7a3: gold = market status pill and no source tag; an old pair link = no tag, no feed pill',
        (tester) async {
      final semantics = tester.ensureSemantics();
      await _pumpMarket(tester, 'XAU/USD');
      expect(find.byType(FeedStatusPill), findsNothing);
      expect(find.byType(MarketStatusPill), findsOneWidget);
      expect(tester.widget<MarketStatusPill>(find.byType(MarketStatusPill)).realSource, isTrue);
      expect(find.byType(SourceTag), findsNothing);

      await tester.pumpWidget(const SizedBox()); // شجرة جديدة للأداة التانية
      await _pumpMarket(tester, 'EUR/USD');
      expect(find.byType(FeedStatusPill), findsNothing);
      expect(find.byType(SourceTag), findsNothing);
      expect(find.text('Simulated'), findsNothing);
      expect(tester.takeException(), isNull);
      semantics.dispose();
    });

    testWidgets('G1: an old EUR/USD link shows no simulated tag, model read, forecast or Set alert',
        (tester) async {
      await _pumpMarket(tester, 'EUR/USD');
      expect(find.text('Simulated'), findsNothing);
      expect(_sourceTag(SourceKind.live), findsNothing);
      expect(find.text('Forecast'), findsNothing);
      expect(find.text('Request analysis'), findsNothing);
      expect(find.text('Set alert'), findsNothing, reason: 'not an instrument the server lists');
    });

    testWidgets('Market closed: last price with its time and the "Market closed" pill, no endless loading',
        (tester) async {
      await _pumpMarket(tester, 'XAU/USD', lastBar: DateTime.utc(2026, 10, 16, 20), marketNow: _weekend);
      expect(_status(tester), MarketStatus.closed(opensAt: DateTime.utc(2026, 10, 18, 22)));
      expect(find.text('Market closed'), findsOneWidget);
      expect(find.text('2624.00'), findsOneWidget);
      expect(tester.widget<LastUpdatedLine>(find.byType(LastUpdatedLine)).updatedAt, DateTime.utc(2026, 10, 16, 21));
      expect(find.byType(PriceChart), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('Home: one gold row, no source tag (U2), real price, no model read, no simulated pair', (tester) async {
      usePhoneSize(tester, height: 1800);
      await tester.pumpWidget(await testScope(const TestApp(), overrides: _hybridOverrides()));
      await tester.pumpAndSettle();
      expect(find.byType(WatchlistRow), findsOneWidget);
      expect(find.descendant(of: _row('XAU/USD'), matching: find.byType(SourceTag)), findsNothing);
      expect(find.descendant(of: _row('XAU/USD'), matching: find.text('2624.00')), findsOneWidget);
      expect(find.descendant(of: _row('XAU/USD'), matching: find.textContaining('setup')), findsNothing);
      expect(
        find.descendant(
            of: _row('XAU/USD'), matching: find.byWidgetPredicate((w) => w.runtimeType.toString() == '_ModelReadLine')),
        findsNothing,
      );
      for (final s in ['EUR/USD', 'GBP/USD', 'USD/JPY']) {
        expect(_row(s), findsNothing, reason: s);
      }
      expect(find.text('Simulated'), findsNothing);
      expect(tester.takeException(), isNull);
    });

    // U2 / G1: the gold row has no source tag, and nothing says Simulated
    for (final (locale, simulated, live) in [('en', 'Simulated', 'Live'), ('ar', 'محاكاة', 'مباشر')]) {
      testWidgets('U2 ($locale): the gold Home row has no source tag; no "$simulated" anywhere',
          (tester) async {
        final semantics = tester.ensureSemantics();
        usePhoneSize(tester, height: 1800);
        await tester.pumpWidget(await testScope(const TestApp(), locale: locale, overrides: _hybridOverrides()));
        await tester.pumpAndSettle();
        final gold = _row('XAU/USD');
        expect(find.descendant(of: gold, matching: find.byType(SourceTag)), findsNothing);
        expect(find.descendant(of: gold, matching: find.text(live)), findsNothing);
        expect(_sourceTag(SourceKind.live), findsNothing);
        expect(find.text(simulated), findsNothing);
        final goldLabel = tester.getSemantics(gold).label;
        expect(goldLabel, isNot(contains(live)));
        expect(goldLabel, isNot(contains(simulated)));
        expect(tester.takeException(), isNull);
        semantics.dispose();
      });
    }

    testWidgets('U2 text scale 2.0: the gold symbol line holds the symbol only, no gap where the tag was',
        (tester) async {
      usePhoneSize(tester, height: 2400);
      useLargeText(tester);
      await tester.pumpWidget(await testScope(const TestApp(), overrides: _hybridOverrides()));
      await tester.pumpAndSettle();
      // G1: السطر فيه الرمز بس (ما عاد في شارة ولا Wrap حواليه)
      expect(find.descendant(of: _row('XAU/USD'), matching: find.byType(MarketSymbolHero)), findsOneWidget);
      expect(find.descendant(of: _row('XAU/USD'), matching: find.byType(Wrap)), findsNothing);
      expect(find.descendant(of: _row('XAU/USD'), matching: find.byType(SourceTag)), findsNothing);
      expect(tester.takeException(), isNull);
    });

    testWidgets('Home with the market closed: gold row shows the Market closed pill', (tester) async {
      usePhoneSize(tester, height: 1800);
      await tester.pumpWidget(
        await testScope(
          const TestApp(),
          overrides: _hybridOverrides(lastBar: DateTime.utc(2026, 10, 16, 20), marketNow: _weekend),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.descendant(of: _row('XAU/USD'), matching: find.text('Market closed')), findsOneWidget);
    });

    testWidgets('text scale 2.0: gold row (Market closed) and the gold Market screen fit', (tester) async {
      usePhoneSize(tester, height: 2400);
      useLargeText(tester);
      await tester.pumpWidget(
        await testScope(
          const TestApp(),
          overrides: _hybridOverrides(lastBar: DateTime.utc(2026, 10, 16, 20), marketNow: _weekend),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.descendant(of: _row('XAU/USD'), matching: find.text('Market closed')), findsOneWidget);
      expect(tester.takeException(), isNull);
      await tester.tap(_row('XAU/USD'));
      await tester.pumpAndSettle();
      expect(find.byType(MarketScreen), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('Arabic (R7a3): the real Market screen without the socket reads متأخر, never مباشر, and says the source',
        (tester) async {
      final semantics = tester.ensureSemantics();
      usePhoneSize(tester, height: 1800);
      await tester.pumpWidget(await testScope(
        const TestApp(home: MarketScreen(symbol: 'XAU/USD')),
        locale: 'ar',
        overrides: _hybridOverrides(),
      ));
      await tester.pumpAndSettle();
      expect(find.descendant(of: find.byType(MarketStatusPill), matching: find.text('متأخر')), findsOneWidget);
      expect(find.text('مباشر'), findsNothing);
      expect(_sourceTag(SourceKind.live), findsNothing);
      expect(find.bySemanticsLabel('متأخر, المصدر: بيانات سوق مباشرة'), findsOneWidget);
      expect(find.text('محاكاة'), findsNothing);
      semantics.dispose();
    });
  });
}
