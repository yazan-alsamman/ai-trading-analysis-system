// R4: real gold (XAU/USD) prices and candles on the hybrid catalog. Fake Dio /
// fake repositories only - never the real network.

import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/database/app_database_holder.dart';
import 'package:trading_app/core/data/clock.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/core/widgets/source_tag.dart';
import 'package:trading_app/features/alerts/widgets/alerts_section.dart';
import 'package:trading_app/features/forecast/widgets/forecast_toggle.dart';
import 'package:trading_app/features/home/widgets/watchlist_row.dart';
import 'package:trading_app/features/markets/data/api_market_data_repository.dart';
import 'package:trading_app/features/markets/data/caching_market_data_repository.dart';
import 'package:trading_app/features/markets/data/hybrid_market_data_repository.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/markets/data/market_cache.dart';
import 'package:trading_app/features/markets/data/market_data_repository.dart';
import 'package:trading_app/features/markets/data/market_providers.dart';
import 'package:trading_app/features/markets/data/market_status.dart';
import 'package:trading_app/features/markets/data/simulated_market_source.dart';
import 'package:trading_app/features/markets/models/instrument_catalog.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/markets/views/market_screen.dart';
import 'package:trading_app/features/markets/widgets/feed_status_pill.dart';
import 'package:trading_app/features/markets/widgets/instrument_source_tag.dart';
import 'package:trading_app/features/markets/widgets/last_updated_line.dart';
import 'package:trading_app/features/markets/widgets/market_hero.dart';
import 'package:trading_app/features/markets/widgets/market_status_pill.dart';
import 'package:trading_app/features/markets/widgets/price_chart.dart';
import 'package:trading_app/features/markets/widgets/signal_summary.dart';
import 'package:trading_app/features/signals/data/signals_repository.dart';
import 'package:trading_app/features/signals/models/opportunity.dart';
import 'package:trading_app/features/signals/view_models/signals_feed_view_model.dart';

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
  bool get isSimulated => false;

  @override
  Future<List<Instrument>> instruments() async => const [];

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

/// Gold real (fake server id), the 3 pairs simulated, on the hybrid repository.
/// R7a3: Saturday 17 Oct 2026 12:00 UTC: gold's session is closed (local rule)
final _weekend = DateTime.utc(2026, 10, 17, 12);

MarketStatus? _status(WidgetTester tester) =>
    tester.widgetList<MarketStatusPill>(find.byType(MarketStatusPill)).map((p) => p.status).firstOrNull;

List<Override> _hybridOverrides({DateTime? lastBar, DateTime? marketNow}) {
  final resolver = FakeInstrumentResolver(real: {'XAU/USD': _goldId});
  final source = SimulatedMarketSource(clock: () => kTestNow);
  return [
    instrumentResolverProvider.overrideWithValue(resolver),
    simulatedMarketSourceProvider.overrideWithValue(source),
    marketDataRepositoryProvider.overrideWithValue(HybridMarketDataRepository(
      real: _FakeRealGold(lastBar: lastBar ?? DateTime.utc(2026, 10, 21, 14)),
      simulated: SimulatedMarketDataRepository(source: source),
      resolver: resolver,
    )),
    if (marketNow != null) marketNowProvider.overrideWithValue(() => marketNow),
  ];
}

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

final class _FixedFeed extends SignalsFeedViewModel {
  _FixedFeed(this.list);

  final List<Opportunity> list;

  @override
  Future<List<Opportunity>> build() async => list;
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

    test('a simulated symbol is never sent to the server', () async {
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

  group('resolver + fallback on the app providers (markets flag on, fake Dio)', () {
    // the auth interceptor reads the (empty) token store on every request
    setUp(() => FlutterSecureStorage.setMockInitialValues({}));

    ProviderContainer container(FakeApiAdapter adapter) {
      final c = ProviderContainer(overrides: [
        connectivityOverride(),
        apiConfigProvider.overrideWithValue(const ApiConfig(baseUrl: kTestApiBaseUrl, realApi: {ApiFeature.markets})),
        apiHttpAdapterProvider.overrideWithValue(adapter),
        simulatedMarketSourceProvider.overrideWithValue(SimulatedMarketSource(clock: () => kTestNow)),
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

    test('found: gold from the server (by its id), the 3 pairs from the simulation', () async {
      final adapter = server(instruments: [_goldRow()]);
      final c = container(adapter);
      final repo = c.read(marketSourceRepositoryProvider);
      expect(repo, isA<HybridMarketDataRepository>());
      final quotes = {for (final q in await repo.quotes()) q.symbol: q};
      expect(quotes['XAU/USD']!.price, 2624);
      expect(quotes.keys, containsAll(['EUR/USD', 'GBP/USD', 'USD/JPY']));
      expect(adapter.to('/market/instruments/$_goldId/candles'), hasLength(1));
      expect(c.read(instrumentSourceProvider('XAU/USD')), InstrumentSource.real);
      expect(c.read(showsSimulatedOutputProvider('XAU/USD')), isFalse);
      expect(c.read(showsSimulatedOutputProvider('EUR/USD')), isTrue);
      expect(c.read(realSymbolsProvider), {'XAU/USD'});
    });

    test('not found: the server does not list gold → gold simulated, no candle request', () async {
      final adapter = server(instruments: const []);
      final c = container(adapter);
      final gold = (await c.read(marketSourceRepositoryProvider).quotes()).firstWhere((q) => q.symbol == 'XAU/USD');
      expect(gold.price, lessThan(2300), reason: 'the simulation (≈2045), not the server');
      expect(adapter.to('/candles'), isEmpty);
      expect(c.read(instrumentSourceProvider('XAU/USD')), InstrumentSource.simulated);
      expect(c.read(showsSimulatedOutputProvider('XAU/USD')), isTrue);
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

    test('resolution fails (server error) → that instrument falls back to simulated, never half-real', () async {
      final adapter = server(instruments: [_goldRow()], status: 500);
      final c = container(adapter);
      final repo = c.read(marketSourceRepositoryProvider);
      final gold = (await repo.quotes()).firstWhere((q) => q.symbol == 'XAU/USD');
      final candles = await repo.candles('XAU/USD', Timeframe.h1, limit: 5);
      expect(gold.price, lessThan(2300));
      expect(candles.last.close, lessThan(2300), reason: 'price and chart from the same (simulated) source');
      expect(adapter.to('/candles'), isEmpty);
      expect(c.read(instrumentSourceProvider('XAU/USD')), InstrumentSource.simulated);
      expect(adapter.to('/market/instruments'), hasLength(1), reason: 'one answer per session until a retry');
    });

    test('markets flag off → no request at all, everything simulated and shown with its model output', () async {
      final adapter = server(instruments: [_goldRow()]);
      final c = ProviderContainer(overrides: [connectivityOverride(), apiHttpAdapterProvider.overrideWithValue(adapter)]);
      addTearDown(c.dispose);
      expect(c.read(marketSourceRepositoryProvider), isA<SimulatedMarketDataRepository>());
      expect(c.read(showsSimulatedOutputProvider('XAU/USD')), isTrue);
      expect(c.read(realSymbolsProvider), isEmpty);
      expect(adapter.requests, isEmpty);
    });

    test('while the server list is loading the source is unknown → no simulated output shown', () {
      final c = container(server(instruments: [_goldRow()]));
      expect(c.read(instrumentSourceKnownProvider('XAU/USD')), isNull);
      expect(c.read(showsSimulatedOutputProvider('EUR/USD')), isFalse);
      expect(c.read(instrumentSourcesKnownProvider), isFalse);
    });
  });

  group('offline cache keyed by source', () {
    late AppDatabaseHolder db;

    setUp(() {
      db = AppDatabaseHolder.memory();
      addTearDown(db.close);
    });

    CachingMarketDataRepository caching(MarketDataRepository source, Map<String, InstrumentSource> sources,
            {bool offline = false}) =>
        CachingMarketDataRepository(
          source: source,
          cache: MarketCache(db),
          isOffline: () => offline,
          sources: () async => sources,
          clock: () => kTestNow,
        );

    final realGold = {'XAU/USD': InstrumentSource.real};
    final simGold = {'XAU/USD': InstrumentSource.simulated};

    test('real gold is saved as real:XAU/USD, the pairs as sim:', () async {
      final r = caching(_FakeRealGold(lastBar: DateTime.utc(2026, 10, 21, 14)), realGold);
      await r.quotes();
      await r.candles('XAU/USD', Timeframe.h1);
      await r.flushWrites();
      expect((await MarketCache(db).readQuotes())!.value.single.symbol, 'real:XAU/USD');
      expect(await MarketCache(db).readCandles('real:XAU/USD', Timeframe.h1), isNotNull);
      expect(await MarketCache(db).readCandles('XAU/USD', Timeframe.h1), isNull);
    });

    test('a cached REAL gold is never shown as simulated (and offline with it real → shown)', () async {
      final online = caching(_FakeRealGold(lastBar: DateTime.utc(2026, 10, 21, 14)), realGold);
      await online.quotes();
      await online.candles('XAU/USD', Timeframe.h1);
      await online.flushWrites();

      final asSimulated = caching(SimulatedMarketDataRepository(), simGold, offline: true);
      await expectLater(asSimulated.quotes(), throwsA(isA<MarketOfflineException>()));
      await expectLater(asSimulated.candles('XAU/USD', Timeframe.h1), throwsA(isA<MarketOfflineException>()));

      final asReal = caching(_FakeRealGold(lastBar: DateTime.utc(2026, 10, 21, 14)), realGold, offline: true);
      expect((await asReal.quotes()).single.price, 2624);
      expect(asReal.servingCache.value, isTrue, reason: 'Offline pill + "Last updated"');
      expect(await asReal.candles('XAU/USD', Timeframe.h1), isNotEmpty);
    });

    test('a cached SIMULATED gold is never shown as real', () async {
      final sim = caching(SimulatedMarketDataRepository(source: SimulatedMarketSource(clock: () => kTestNow)), simGold);
      await sim.quotes();
      await sim.candles('XAU/USD', Timeframe.h1);
      await sim.flushWrites();

      final asReal = caching(_FakeRealGold(lastBar: DateTime.utc(2026, 10, 21, 14)), realGold, offline: true);
      final shown = await asReal.quotes();
      expect(shown.map((q) => q.symbol), isNot(contains('XAU/USD')));
      await expectLater(asReal.candles('XAU/USD', Timeframe.h1), throwsA(isA<MarketOfflineException>()));
    });

    test('rows saved before R4 (no source in the key) are never read', () async {
      await MarketCache(db).saveQuotes([Quote(symbol: 'XAU/USD', price: 2045, reference: 2040, time: kTestNow)], kTestNow);
      final r = caching(SimulatedMarketDataRepository(), simGold, offline: true);
      await expectLater(r.quotes(), throwsA(isA<MarketOfflineException>()));
    });

    test('key helpers round-trip', () {
      expect(MarketCache.key(InstrumentSource.real, 'XAU/USD'), 'real:XAU/USD');
      expect(MarketCache.parseKey('sim:EUR/USD'), (InstrumentSource.simulated, 'EUR/USD'));
      expect(MarketCache.parseKey('EUR/USD'), isNull);
    });
  });

  group('signals list + assistant: no simulated model reads on the real instrument', () {
    Future<List<Opportunity>> feedWithGold() async {
      final repo = SimulatedSignalsRepository(source: SimulatedMarketSource(clock: () => kTestNow));
      return [...await repo.opportunities('EUR/USD'), ...await repo.opportunities('XAU/USD')];
    }

    ProviderContainer container(List<Opportunity> feed, InstrumentResolver resolver) {
      final c = ProviderContainer(overrides: [
        connectivityOverride(),
        clockProvider.overrideWith((ref) => Stream.value(kTestNow)),
        instrumentResolverProvider.overrideWithValue(resolver),
        signalsFeedViewModelProvider.overrideWith(() => _FixedFeed(feed)),
      ]);
      addTearDown(c.dispose);
      return c;
    }

    Future<List<Opportunity>> visible(ProviderContainer c) async {
      c.listen(visibleSignalsProvider, (_, __) {});
      await c.read(signalsFeedViewModelProvider.future);
      await c.read(resolvedInstrumentsProvider.future);
      await c.read(clockProvider.future);
      return c.read(visibleSignalsProvider).requireValue;
    }

    test('gold real → its simulated signals are left out; the pairs stay', () async {
      final feed = await feedWithGold();
      final shown = await visible(container(feed, FakeInstrumentResolver(real: {'XAU/USD': _goldId})));
      expect(shown.where((o) => o.symbol == 'XAU/USD'), isEmpty);
      final all = await visible(container(feed, const SimulatedInstrumentResolver()));
      expect(shown.length, all.where((o) => o.symbol != 'XAU/USD').length);
      expect(all.where((o) => o.symbol == 'XAU/USD'), isNotEmpty, reason: 'flag off: gold simulated, listed');
    });

    test('the model-read provider gives nothing for the real instrument', () async {
      final c = container(const [], FakeInstrumentResolver(real: {'XAU/USD': _goldId}));
      await c.read(resolvedInstrumentsProvider.future);
      expect(await c.read(opportunitiesProvider('XAU/USD').future), isEmpty);
    });
  });

  group('screens: hidden elements on the real instrument', () {
    testWidgets('Market (gold real, R7a3 no socket = Delayed, never Live): real price, chart; no model read, plan bands, forecast, sizing, alerts',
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
      expect(tester.widget<PriceChart>(find.byType(PriceChart)).read, isNull);
      expect(tester.widget<PriceChart>(find.byType(PriceChart)).forecast, isNull);
      expect(find.byType(SignalSummary), findsNothing);
      expect(find.text('Size this trade'), findsNothing);
      expect(find.byType(ForecastToggle), findsNothing);
      expect(find.byType(AlertsSection), findsNothing);
      expect(find.text('Set alert'), findsNothing);
      expect(tester.takeException(), isNull);
      semantics.dispose();
    });

    testWidgets('U1/R7a3: real instrument = market status pill and no source tag; simulated = feed pill + Simulated tag',
        (tester) async {
      final semantics = tester.ensureSemantics();
      await _pumpMarket(tester, 'XAU/USD');
      expect(find.byType(FeedStatusPill), findsNothing);
      expect(find.byType(MarketStatusPill), findsOneWidget);
      expect(tester.widget<MarketStatusPill>(find.byType(MarketStatusPill)).realSource, isTrue);
      expect(find.byType(InstrumentSourceTag), findsNothing);
      expect(find.byType(SourceTag), findsNothing);

      await tester.pumpWidget(const SizedBox()); // شجرة جديدة للأداة التانية
      await _pumpMarket(tester, 'EUR/USD');
      expect(find.byType(FeedStatusPill), findsOneWidget);
      expect(find.byType(MarketStatusPill), findsNothing);
      expect(tester.widget<FeedStatusPill>(find.byType(FeedStatusPill)).realSource, isFalse);
      expect(find.byType(InstrumentSourceTag), findsOneWidget);
      expect(find.descendant(of: find.byType(InstrumentSourceTag), matching: _sourceTag(SourceKind.demo)), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp('live market data')), findsNothing);
      semantics.dispose();
    });

    testWidgets('Market (EUR/USD simulated beside real gold): Simulated tag + its model read and Set alert',
        (tester) async {
      await _pumpMarket(tester, 'EUR/USD');
      expect(_sourceTag(SourceKind.demo), findsWidgets);
      expect(_sourceTag(SourceKind.live), findsNothing);
      expect(find.byType(SignalSummary), findsOneWidget);
      expect(find.byType(ForecastToggle), findsOneWidget);
      expect(find.text('Set alert'), findsOneWidget);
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

    testWidgets('Home: per-row source tags; gold row = no tag (U2), real price and no model read', (tester) async {
      usePhoneSize(tester, height: 1800);
      await tester.pumpWidget(await testScope(const TestApp(), overrides: _hybridOverrides()));
      await tester.pumpAndSettle();
      expect(find.descendant(of: _row('XAU/USD'), matching: find.byType(SourceTag)), findsNothing);
      expect(find.descendant(of: _row('XAU/USD'), matching: find.text('2624.00')), findsOneWidget);
      expect(find.descendant(of: _row('XAU/USD'), matching: find.textContaining('setup')), findsNothing);
      expect(
        find.descendant(
            of: _row('XAU/USD'), matching: find.byWidgetPredicate((w) => w.runtimeType.toString() == '_ModelReadLine')),
        findsNothing,
      );
      expect(
        find.descendant(
            of: _row('EUR/USD'), matching: find.byWidgetPredicate((w) => w.runtimeType.toString() == '_ModelReadLine')),
        findsOneWidget,
      );
      for (final s in ['EUR/USD', 'GBP/USD', 'USD/JPY']) {
        expect(find.descendant(of: _row(s), matching: _sourceTag(SourceKind.demo)), findsOneWidget, reason: s);
      }
      expect(find.text('Simulated'), findsNWidgets(3), reason: 'no list-wide tag above mixed rows');
      expect(tester.takeException(), isNull);
    });

    // U2: صف الذهب بالـ Home بدون شارة مصدر؛ الأزواج المحاكاة بتضل "Simulated"
    for (final (locale, simulated, live) in [('en', 'Simulated', 'Live'), ('ar', 'محاكاة', 'مباشر')]) {
      testWidgets('U2 ($locale): the real Home row has no source tag, simulated rows keep "$simulated"',
          (tester) async {
        final semantics = tester.ensureSemantics();
        usePhoneSize(tester, height: 1800);
        await tester.pumpWidget(await testScope(const TestApp(), locale: locale, overrides: _hybridOverrides()));
        await tester.pumpAndSettle();
        final gold = _row('XAU/USD');
        expect(find.descendant(of: gold, matching: find.byType(SourceTag)), findsNothing);
        expect(find.descendant(of: gold, matching: find.byType(InstrumentSourceTag)), findsNothing);
        expect(find.descendant(of: gold, matching: find.text(live)), findsNothing);
        expect(_sourceTag(SourceKind.live), findsNothing);
        for (final s in ['EUR/USD', 'GBP/USD', 'USD/JPY']) {
          expect(find.descendant(of: _row(s), matching: find.text(simulated)), findsOneWidget, reason: s);
        }
        expect(find.text(simulated), findsNWidgets(3));
        // الوصف الصوتي متل الشكل: الذهب بلا كلمة مصدر، المحاكى بيقول "Simulated"
        final goldLabel = tester.getSemantics(gold).label;
        expect(goldLabel, isNot(contains(live)));
        expect(goldLabel, isNot(contains(simulated)));
        expect(tester.getSemantics(_row('EUR/USD')).label, contains(simulated));
        expect(tester.takeException(), isNull);
        semantics.dispose();
      });
    }

    testWidgets('U2 text scale 2.0: the gold symbol lines up with the simulated rows, no gap where the tag was',
        (tester) async {
      usePhoneSize(tester, height: 2400);
      useLargeText(tester);
      await tester.pumpWidget(await testScope(const TestApp(), overrides: _hybridOverrides()));
      await tester.pumpAndSettle();
      Finder hero(String s) => find.descendant(of: _row(s), matching: find.byType(MarketSymbolHero));
      Finder wrap(String s) => find.descendant(of: _row(s), matching: find.byType(Wrap)).first;
      final goldStart = tester.getTopLeft(hero('XAU/USD')).dx;
      for (final s in ['EUR/USD', 'GBP/USD', 'USD/JPY']) {
        expect(tester.getTopLeft(hero(s)).dx, goldStart, reason: s);
        expect(find.descendant(of: _row(s), matching: _sourceTag(SourceKind.demo)), findsOneWidget, reason: s);
      }
      // السطر فيه الرمز بس: ما في ولد فاضي ولا مسافة بعده
      expect(tester.widget<Wrap>(wrap('XAU/USD')).children, hasLength(1));
      expect(tester.getSize(wrap('XAU/USD')).width, tester.getSize(hero('XAU/USD')).width);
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
