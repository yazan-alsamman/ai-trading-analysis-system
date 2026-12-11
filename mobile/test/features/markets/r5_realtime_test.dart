// R5: live prices over the WebSocket for the REAL instrument (XAU/USD) only.
// Fake socket, fake Dio and a manual clock: no network, no real wait.

import 'dart:async';

import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/data/app_lifecycle.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/core/network/realtime_client.dart';
import 'package:trading_app/features/auth/auth_state.dart';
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
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/markets/views/market_screen.dart';
import 'package:trading_app/features/markets/widgets/feed_status_pill.dart';
import 'package:trading_app/features/markets/widgets/market_status_pill.dart';
import 'package:trading_app/core/database/app_database_holder.dart';
import 'package:trading_app/core/database/database_providers.dart';
import 'package:trading_app/features/markets/models/instrument_catalog.dart';
import 'package:trading_app/models/user_model.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_instrument_resolver.dart';
import '../../helpers/fake_realtime.dart';
import '../../helpers/test_app.dart';

const _goldId = 'srv-gold';
final _lastHour = DateTime.utc(2026, 10, 21, 14); // kTestNow = 14:05

Candle _bar(DateTime t, double close) =>
    Candle(time: t, open: close - 0.5, high: close + 1, low: close - 1, close: close, volume: 10);

/// 25 hourly bars ending with the 14:00 bar: closes 2600 … 2624 (reference 2600)
List<Candle> _hourly([DateTime? last]) => [
      for (var i = 0; i < 25; i++) _bar((last ?? _lastHour).subtract(Duration(hours: 24 - i)), 2600.0 + i),
    ];

Map<String, Object?> _series(List<Candle> candles, String tf) => {
      'instrument_id': _goldId,
      'timeframe': tf,
      'candles': [
        for (final c in candles)
          {
            'time': c.time.millisecondsSinceEpoch ~/ 1000,
            'open': c.open,
            'high': c.high,
            'low': c.low,
            'close': c.close,
            'volume': c.volume,
          },
      ],
    };

FakeApiAdapter _goldServer([DateTime? last]) =>
    FakeApiAdapter((o) => FakeReply(200, _series(_hourly(last), o.uri.queryParameters['timeframe'] ?? '1h')));

RealtimeClient _client(FakeRealtimeConnector connector, FakeRealtimeTimers timers) => RealtimeClient(
      url: 'ws://test/ws/market',
      connector: connector.call,
      accessToken: () async => 'access-1',
      refreshTokens: (_) async => throw StateError('no refresh expected'),
      timers: timers,
      random: const FixedRandom(),
      log: (_) {},
    );

/// A real-side fake for the chart notifier: counted candle loads + a manual live stream.
final class _LiveRepo implements MarketDataRepository {
  List<Candle> series = _hourly();
  int candleLoads = 0;
  final live = StreamController<Candle>.broadcast();
  final liveAsked = <String>[];

  @override
  bool get isSimulated => false;

  @override
  Future<List<Instrument>> instruments() async => const [];

  @override
  Future<List<Candle>> candles(String symbol, Timeframe timeframe, {int limit = 300}) async {
    candleLoads++;
    return series;
  }

  @override
  Future<List<Quote>> quotes() async => [quoteFromHourlyCandles('XAU/USD', series, now: kTestNow)!];

  @override
  Stream<List<Quote>> ticks() => const Stream.empty();

  @override
  Stream<Candle> liveCandles(String symbol, Timeframe timeframe) {
    liveAsked.add('$symbol ${timeframe.apiValue}');
    return live.stream;
  }
}

/// Event-loop turns with no real wait (Dio answers on the event loop, not as a microtask).
Future<void> _turns() async {
  for (var i = 0; i < 10; i++) {
    await Future<void>.delayed(Duration.zero);
    await flushRealtime();
  }
}

/// A Drift call inside testWidgets' fake time: pump until it is done (as in
/// market_offline_test; `runAsync` hangs with Drift).
Future<T> _settle<T>(WidgetTester tester, Future<T> future) async {
  var done = false;
  late T value;
  Object? error;
  future.then((v) {
    value = v;
    done = true;
  }, onError: (Object e) {
    error = e;
    done = true;
  });
  for (var i = 0; i < 200 && !done; i++) {
    await tester.pump(const Duration(milliseconds: 10));
  }
  if (!done) fail('Drift call did not finish');
  if (error != null) throw error!;
  return value;
}

final _fakeRealtimeState = StateProvider<RealtimeState?>((ref) => null);

final class _Active extends AppActiveNotifier {
  @override
  bool build() => true;

  void set(bool value) => state = value;
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('ApiMarketDataRepository + WebSocket (fake socket, fake Dio)', () {
    late FakeRealtimeTimers timers;
    late FakeRealtimeConnector connector;
    late RealtimeClient client;
    late FakeApiAdapter adapter;
    late DateTime now;

    ApiMarketDataRepository repo({bool realtime = true}) => ApiMarketDataRepository(
          fakeApiClient(adapter, now: () => now),
          resolver: FakeInstrumentResolver(real: {'XAU/USD': _goldId}),
          now: () => now,
          realtime: realtime ? client : null,
        );

    setUp(() {
      now = kTestNow;
      timers = FakeRealtimeTimers();
      connector = FakeRealtimeConnector(timers: timers);
      client = _client(connector, timers);
      adapter = _goldServer();
      addTearDown(client.dispose);
    });

    test('a 1m candle → live price = its close, 24h change vs the existing 24h reference', () async {
      final r = repo();
      final first = (await r.quotes()).single;
      expect(first.price, 2624);
      expect(first.reference, 2600);
      final got = <Quote>[];
      r.ticks().listen((b) => got.addAll(b));
      await flushRealtime();
      expect(connector.last.opsOf('subscribe'), ['candles:srv-gold:1m']);

      connector.last.push(candleFrame(_goldId, '1m', DateTime.utc(2026, 10, 21, 14, 5), 2650));
      await flushRealtime();
      final tick = got.single;
      expect(tick.symbol, 'XAU/USD');
      expect(tick.price, 2650);
      expect(tick.reference, 2600);
      expect(tick.changePercent, closeTo(50 / 2600 * 100, 1e-9));
      expect(tick.closed, isFalse);
      expect(tick.time, now);
    });

    test('no 24h reference yet → no invented change: the reference is loaded once, then ticks flow', () async {
      final r = repo();
      final got = <Quote>[];
      r.ticks().listen((b) => got.addAll(b));
      await flushRealtime();
      connector.last.push(candleFrame(_goldId, '1m', DateTime.utc(2026, 10, 21, 14, 5), 2650));
      connector.last.push(candleFrame(_goldId, '1m', DateTime.utc(2026, 10, 21, 14, 5), 2651));
      await _turns();
      expect(got, isEmpty);
      expect(adapter.requests, hasLength(1), reason: 'one 1h × 25 request for the reference');
      connector.last.push(candleFrame(_goldId, '1m', DateTime.utc(2026, 10, 21, 14, 5), 2652));
      await flushRealtime();
      expect(got.single.price, 2652);
      expect(got.single.reference, 2600);
    });

    test('market closed: an old snapshot is not a live price; the first live candle clears "closed"', () async {
      now = DateTime.utc(2026, 10, 21, 16); // the last 1h bar ended at 15:00 → closed
      final r = repo();
      expect((await r.quotes()).single.closed, isTrue);
      final got = <Quote>[];
      r.ticks().listen((b) => got.addAll(b));
      await flushRealtime();
      connector.last.push(candleFrame(_goldId, '1m', DateTime.utc(2026, 10, 21, 14, 59), 2624, type: 'snapshot'));
      await flushRealtime();
      expect(got, isEmpty);
      connector.last.push(candleFrame(_goldId, '1m', DateTime.utc(2026, 10, 21, 16), 2630));
      await flushRealtime();
      expect(got.single.closed, isFalse);
      expect(got.single.price, 2630);
    });

    test('invalid candle frames are dropped (no tick, no error)', () async {
      final r = repo();
      await r.quotes();
      final got = <Quote>[];
      r.ticks().listen((b) => got.addAll(b), onError: (Object e) => fail('error $e'));
      await flushRealtime();
      final s = connector.last;
      s.push({'type': 'snapshot', 'topic': 'candles:srv-gold:1m', 'candle': null});
      s.push({'type': 'candle', 'topic': 'candles:srv-gold:1m', 'candle': 'x'});
      s.push({
        'type': 'candle',
        'topic': 'candles:srv-gold:1m',
        'candle': {'time': 1, 'open': 2, 'high': 1, 'low': 3, 'close': 2, 'volume': 1},
      });
      s.push({
        'type': 'candle',
        'topic': 'candles:srv-gold:1m',
        'candle': {'time': 1760000000, 'open': 2},
      });
      s.push({'type': 'subscribed', 'topic': 'candles:srv-gold:1m'});
      await flushRealtime();
      expect(got, isEmpty);
    });

    test("liveCandles: the screen's own timeframe from the server; a simulated symbol never subscribes", () async {
      final r = repo();
      final got = <Candle>[];
      r.liveCandles('XAU/USD', Timeframe.h1).listen(got.add);
      final none = await r.liveCandles('EUR/USD', Timeframe.h1).toList();
      await flushRealtime();
      expect(none, isEmpty);
      expect(connector.last.opsOf('subscribe'), ['candles:srv-gold:1h']);
      connector.last.push(candleFrame(_goldId, '1h', _lastHour, 2650, high: 2655, low: 2620, open: 2624));
      await flushRealtime();
      expect(got.single, Candle(time: _lastHour, open: 2624, high: 2655, low: 2620, close: 2650, volume: 1));
    });

    test('price and a 1m chart share one topic on one socket; cancelling both unsubscribes', () async {
      final r = repo();
      await r.quotes();
      final a = r.ticks().listen((_) {});
      final b = r.liveCandles('XAU/USD', Timeframe.m1).listen((_) {});
      final c = r.liveCandles('XAU/USD', Timeframe.h4).listen((_) {});
      await flushRealtime();
      expect(connector.channels, hasLength(1));
      expect(connector.last.opsOf('subscribe'), ['candles:srv-gold:1m', 'candles:srv-gold:4h']);
      await a.cancel();
      await flushRealtime();
      expect(connector.last.opsOf('unsubscribe'), isEmpty);
      await b.cancel();
      await c.cancel();
      await flushRealtime();
      expect(connector.last.opsOf('unsubscribe'), ['candles:srv-gold:1m', 'candles:srv-gold:4h']);
    });

    test('realtime off → no socket, no tick (as in R4)', () async {
      final r = repo(realtime: false);
      expect(await r.ticks().toList(), isEmpty);
      expect(await r.liveCandles('XAU/USD', Timeframe.h1).toList(), isEmpty);
      expect(connector.uris, isEmpty);
    });
  });

  group('mergeLiveCandle (server candles)', () {
    final t = _lastHour;
    final candles = [_bar(t.subtract(const Duration(hours: 1)), 1), _bar(t, 2)];

    test('same time → the server candle replaces the last one (open / high / low / close)', () {
      final live = Candle(time: t, open: 1.5, high: 9, low: 0.5, close: 3, volume: 4);
      final merged = mergeLiveCandle(candles, live, Timeframe.h1)!;
      expect(merged, hasLength(2));
      expect(merged.last, live);
    });

    test('unchanged or older → the same list (no rebuild)', () {
      expect(identical(mergeLiveCandle(candles, candles.last, Timeframe.h1), candles), isTrue);
      expect(identical(mergeLiveCandle(candles, _bar(t.subtract(const Duration(hours: 5)), 7), Timeframe.h1), candles),
          isTrue);
    });

    test('the next bucket → the server candle is appended (capped at maxLength)', () {
      final next = _bar(t.add(const Duration(hours: 1)), 5);
      expect(mergeLiveCandle(candles, next, Timeframe.h1)!.last, next);
      final capped = mergeLiveCandle(candles, next, Timeframe.h1, maxLength: 2)!;
      expect(capped.map((c) => c.time), [t, next.time]);
    });

    test('a gap (missed buckets) → null: reload from the server', () {
      expect(mergeLiveCandle(candles, _bar(t.add(const Duration(hours: 3)), 5), Timeframe.h1), isNull);
    });
  });

  group('chart notifier (real gold)', () {
    late _LiveRepo repo;
    late ProviderContainer container;

    setUp(() async {
      repo = _LiveRepo();
      container = ProviderContainer(overrides: [
        connectivityOverride(),
        instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: {'XAU/USD': _goldId})),
        marketDataRepositoryProvider.overrideWithValue(repo),
      ]);
      addTearDown(container.dispose);
      await container.read(resolvedInstrumentsProvider.future);
    });

    Future<List<Candle>> open(Timeframe tf) async {
      container.listen(liveCandlesProvider(('XAU/USD', tf)), (_, __) {});
      return container.read(liveCandlesProvider(('XAU/USD', tf)).future);
    }

    List<Candle> current(Timeframe tf) => container.read(liveCandlesProvider(('XAU/USD', tf))).requireValue;

    test('subscribes to its own timeframe; the open candle follows the server', () async {
      await open(Timeframe.h1);
      expect(repo.liveAsked, ['XAU/USD 1h']);
      repo.live.add(Candle(time: _lastHour, open: 2623.5, high: 2660, low: 2620, close: 2655, volume: 3));
      await flushRealtime();
      expect(current(Timeframe.h1).last.close, 2655);
      expect(current(Timeframe.h1).last.high, 2660);
      expect(current(Timeframe.h1).last.open, 2623.5);
      expect(repo.candleLoads, 1);
    });

    test('the next bucket from the server is appended with no extra request', () async {
      await open(Timeframe.h1);
      final next = _bar(_lastHour.add(const Duration(hours: 1)), 2630);
      repo.live.add(next);
      await flushRealtime();
      expect(current(Timeframe.h1).last, next);
      expect(repo.candleLoads, 1);
    });

    test('a gap → the timeframe is reloaded ONCE; still missing after it → the real candle is appended', () async {
      await open(Timeframe.h1);
      final later = _bar(_lastHour.add(const Duration(hours: 3)), 2640);
      repo.live.add(later);
      await flushRealtime();
      await container.read(liveCandlesProvider(('XAU/USD', Timeframe.h1)).future);
      await flushRealtime();
      expect(repo.candleLoads, 2);
      // the reload did not bring it (server behind): no second reload, no invented candles
      repo.live.add(later);
      await flushRealtime();
      expect(repo.candleLoads, 2);
      expect(current(Timeframe.h1).last, later);
      expect(current(Timeframe.h1), hasLength(26));
    });

    test('a simulated instrument keeps the simulated tick merge (no live candle stream)', () async {
      container.listen(liveCandlesProvider(('EUR/USD', Timeframe.h1)), (_, __) {});
      await container.read(liveCandlesProvider(('EUR/USD', Timeframe.h1)).future);
      expect(repo.liveAsked, isEmpty);
    });
  });

  group('hybrid routing (no mixing)', () {
    test('liveCandles: gold → the real side only; EUR/USD → the simulated side (none)', () async {
      final real = _LiveRepo();
      final hybrid = HybridMarketDataRepository(
        real: real,
        simulated: SimulatedMarketDataRepository(source: SimulatedMarketSource(clock: () => kTestNow)),
        resolver: FakeInstrumentResolver(real: {'XAU/USD': _goldId}),
      );
      expect(await hybrid.liveCandles('EUR/USD', Timeframe.h1).toList(), isEmpty);
      expect(real.liveAsked, isEmpty);
      final sub = hybrid.liveCandles('XAU/USD', Timeframe.h1).listen((_) {});
      await flushRealtime();
      expect(real.liveAsked, ['XAU/USD 1h']);
      await sub.cancel();
    });

    test('ticks: real gold ticks never carry a simulated symbol and vice versa', () async {
      final timers = FakeRealtimeTimers();
      final connector = FakeRealtimeConnector(timers: timers);
      final client = _client(connector, timers);
      addTearDown(client.dispose);
      final resolver = FakeInstrumentResolver(real: {'XAU/USD': _goldId});
      final api = ApiMarketDataRepository(fakeApiClient(_goldServer()), resolver: resolver, now: () => kTestNow, realtime: client);
      final hybrid = HybridMarketDataRepository(
        real: api,
        simulated: SimulatedMarketDataRepository(
          source: SimulatedMarketSource(clock: () => kTestNow),
          tickInterval: const Duration(milliseconds: 1),
        ),
        resolver: resolver,
      );
      await hybrid.quotes();
      final batches = <List<Quote>>[];
      final sub = hybrid.ticks().listen(batches.add);
      await flushRealtime();
      connector.last.push(candleFrame(_goldId, '1m', DateTime.utc(2026, 10, 21, 14, 5), 2650));
      await Future<void>.delayed(const Duration(milliseconds: 5));
      await sub.cancel();
      final gold = [for (final b in batches) for (final q in b) if (q.symbol == 'XAU/USD') q];
      expect(gold.map((q) => q.price), [2650], reason: 'gold only from the socket, never simulated');
      expect(batches.expand((b) => b).where((q) => q.symbol != 'XAU/USD'), isNotEmpty);
      // the socket only ever carries the real instrument
      expect(connector.last.opsOf('subscribe'), ['candles:srv-gold:1m']);
    });
  });

  group('gate: realtime flag + signed in', () {
    late FakeRealtimeConnector connector;
    late FakeRealtimeTimers timers;
    late StateProvider<AuthState> auth;

    ProviderContainer build(Set<ApiFeature> features) {
      FlutterSecureStorage.setMockInitialValues({'auth_token': 'access-1', 'auth_refresh_token': 'r1'});
      timers = FakeRealtimeTimers();
      connector = FakeRealtimeConnector(timers: timers);
      auth = StateProvider<AuthState>((ref) => const SignedIn(UserModel(id: 'u1', email: 'a@b.c')));
      final c = ProviderContainer(overrides: [
        connectivityOverride(),
        apiConfigProvider.overrideWithValue(ApiConfig(baseUrl: kTestApiBaseUrl, realApi: features)),
        authStateProvider.overrideWith((ref) => ref.watch(auth)),
        realtimeConnectorProvider.overrideWithValue(connector.call),
        realtimeTimersProvider.overrideWithValue(timers),
        appActiveProvider.overrideWith(_Active.new),
      ]);
      addTearDown(c.dispose);
      return c;
    }

    test('flag off → no WebSocket at all', () {
      final c = build({ApiFeature.auth, ApiFeature.markets});
      expect(c.read(realtimeClientProvider), isNull);
      expect(c.read(realtimeStateProvider), isNull);
    });

    test('flag on but signed out → none; signed in → one client; logout closes it', () async {
      final c = build({ApiFeature.auth, ApiFeature.markets, ApiFeature.realtime});
      c.listen(realtimeStateProvider, (_, __) {});
      final client = c.read(realtimeClientProvider)!;
      client.topic(RealtimeTopic.candles(_goldId, '1m')).listen((_) {});
      await flushRealtime();
      await flushRealtime();
      expect(connector.last.uri.queryParameters['token'], 'access-1');
      expect(c.read(realtimeStateProvider), RealtimeState.connected);

      c.read(auth.notifier).state = const SignedOut();
      expect(c.read(realtimeClientProvider), isNull);
      await flushRealtime();
      expect(client.state.value, RealtimeState.closed);
      expect(connector.last.closedByClient, isTrue);
    });

    test('background and offline pause the socket; back → a fresh connection', () async {
      final c = build({ApiFeature.markets, ApiFeature.realtime});
      final client = c.read(realtimeClientProvider)!;
      client.topic(RealtimeTopic.candles(_goldId, '1m')).listen((_) {});
      await flushRealtime();
      await flushRealtime();
      expect(connector.channels, hasLength(1));

      (c.read(appActiveProvider.notifier) as _Active).set(false);
      await flushRealtime();
      expect(connector.last.closedByClient, isTrue);
      expect(client.state.value, RealtimeState.idle);
      (c.read(appActiveProvider.notifier) as _Active).set(true);
      await flushRealtime();
      await flushRealtime();
      expect(connector.channels, hasLength(2));
      expect(connector.last.opsOf('subscribe'), ['candles:srv-gold:1m']);

      c.read(simulatedOfflineProvider.notifier).state = true;
      await flushRealtime();
      expect(connector.last.closedByClient, isTrue);
      await timers.elapse(const Duration(minutes: 2));
      expect(connector.channels, hasLength(2));
      c.read(simulatedOfflineProvider.notifier).state = false;
      await flushRealtime();
      await flushRealtime();
      expect(connector.channels, hasLength(3));
    });
  });

  group('status pill', () {
    late ProviderContainer container;

    setUp(() async {
      container = ProviderContainer(overrides: [
        connectivityOverride(),
        instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: {'XAU/USD': _goldId})),
        marketDataRepositoryProvider.overrideWithValue(_LiveRepo()),
        realtimeStateProvider.overrideWith((ref) => ref.watch(_fakeRealtimeState)),
      ]);
      addTearDown(container.dispose);
      await container.read(resolvedInstrumentsProvider.future);
      container.listen(liveQuotesProvider, (_, __) {});
      await container.read(liveQuotesProvider.future);
    });

    FeedStatus gold() => container.read(instrumentFeedStatusProvider('XAU/USD'));

    test('connecting / reconnecting / connected+ticking = Connecting / Reconnecting / Live', () {
      final state = container.read(_fakeRealtimeState.notifier);
      state.state = RealtimeState.connecting;
      expect(gold(), FeedStatus.connecting);
      state.state = RealtimeState.reconnecting;
      expect(gold(), FeedStatus.reconnecting);
      state.state = RealtimeState.connected;
      expect(gold(), FeedStatus.live);
      state.state = null; // realtime off (R4)
      expect(gold(), FeedStatus.live);
    });

    test('offline wins over the socket state', () {
      container.read(_fakeRealtimeState.notifier).state = RealtimeState.reconnecting;
      container.read(simulatedOfflineProvider.notifier).state = true;
      expect(gold(), FeedStatus.offline);
    });

    test('a simulated instrument ignores the socket state', () {
      container.read(_fakeRealtimeState.notifier).state = RealtimeState.reconnecting;
      expect(container.read(instrumentFeedStatusProvider('EUR/USD')), FeedStatus.live);
    });
  });

  group('screens (real gold on the hybrid repository, fake socket)', () {
    late FakeRealtimeTimers timers;
    late FakeRealtimeConnector connector;
    late RealtimeClient client;

    List<Override> overrides({DateTime? lastBar, AppDatabaseHolder? db}) {
      timers = FakeRealtimeTimers();
      connector = FakeRealtimeConnector(timers: timers);
      client = _client(connector, timers);
      final resolver = FakeInstrumentResolver(real: {'XAU/USD': _goldId});
      final source = SimulatedMarketSource(clock: () => kTestNow);
      final hybrid = HybridMarketDataRepository(
        real: ApiMarketDataRepository(
          fakeApiClient(_goldServer(lastBar), now: () => kTestNow),
          resolver: resolver,
          now: () => kTestNow,
          realtime: client,
        ),
        simulated: SimulatedMarketDataRepository(source: source),
        resolver: resolver,
      );
      return [
        instrumentResolverProvider.overrideWithValue(resolver),
        simulatedMarketSourceProvider.overrideWithValue(source),
        realtimeClientProvider.overrideWithValue(client),
        if (db == null)
          marketDataRepositoryProvider.overrideWithValue(hybrid)
        else ...[
          appDatabaseProvider.overrideWithValue(db),
          marketCacheEnabledProvider.overrideWithValue(true),
          marketCacheClockProvider.overrideWithValue(() => kTestNow),
          marketSourceRepositoryProvider.overrideWithValue(hybrid),
          marketDataRepositoryProvider.overrideWith(createMarketDataRepository),
        ],
      ];
    }

    FeedStatus pill(WidgetTester tester) => tester.widget<FeedStatusPill>(find.byType(FeedStatusPill)).status;
    // R7a3: real gold shows the market status (session + socket + price age)
    MarketStatus status(WidgetTester tester) => tester.widget<MarketStatusPill>(find.byType(MarketStatusPill)).status;

    testWidgets('Market (gold): live price + 24h change from the tick, chart candle from its 1h stream, pill states',
        (tester) async {
      usePhoneSize(tester, height: 1800);
      await tester.pumpWidget(await testScope(
        const TestApp(home: MarketScreen(symbol: 'XAU/USD')),
        overrides: overrides(),
      ));
      await tester.pumpAndSettle();
      addTearDown(client.dispose);
      expect(find.text('2624.00'), findsOneWidget);
      expect(connector.last.opsOf('subscribe'), containsAll(['candles:srv-gold:1m', 'candles:srv-gold:1h']));
      expect(status(tester), MarketStatus.live);

      connector.last.push(candleFrame(_goldId, '1m', DateTime.utc(2026, 10, 21, 14, 5), 2650.5));
      connector.last.push(candleFrame(_goldId, '1h', _lastHour, 2650.5, open: 2623.5, high: 2652, low: 2620));
      await tester.pumpAndSettle();
      expect(find.text('2650.50'), findsOneWidget);
      expect(find.textContaining('1.94%'), findsOneWidget, reason: '(2650.5 − 2600) / 2600');
      final container = ProviderScope.containerOf(tester.element(find.byType(MarketScreen)));
      final candles = container.read(liveCandlesProvider(('XAU/USD', Timeframe.h1))).requireValue;
      expect(candles.last.close, 2650.5);
      expect(candles.last.high, 2652);

      connector.last.serverClose(1006);
      await tester.pump();
      await tester.pump();
      // R7a3: socket down on an open market = Delayed (never Live)
      expect(status(tester), MarketStatus.delayed);
      expect(find.text('Delayed'), findsOneWidget);
      expect(find.text('Live'), findsNothing);
      await timers.elapse(const Duration(seconds: 1));
      await tester.pump();
      expect(status(tester), MarketStatus.live);
      expect(connector.last.opsOf('subscribe'), containsAll(['candles:srv-gold:1m', 'candles:srv-gold:1h']));
      expect(tester.takeException(), isNull);
    });

    testWidgets('R7a3: old prices on an open session = Delayed (old snapshot too); the first real tick = Live',
        (tester) async {
      usePhoneSize(tester, height: 1800);
      await tester.pumpWidget(await testScope(
        const TestApp(home: MarketScreen(symbol: 'XAU/USD')),
        overrides: overrides(lastBar: DateTime.utc(2026, 10, 16, 20)),
      ));
      await tester.pumpAndSettle();
      addTearDown(client.dispose);
      expect(status(tester), MarketStatus.delayed);
      connector.last.push(candleFrame(_goldId, '1m', DateTime.utc(2026, 10, 16, 20, 59), 2624, type: 'snapshot'));
      await tester.pumpAndSettle();
      expect(status(tester), MarketStatus.delayed, reason: 'an old snapshot is not a tick');
      connector.last.push(candleFrame(_goldId, '1m', DateTime.utc(2026, 10, 21, 14, 5), 2630));
      await tester.pumpAndSettle();
      expect(status(tester), MarketStatus.live);
      expect(find.text('2630.00'), findsOneWidget);
    });

    testWidgets('Market (EUR/USD simulated): never on the socket, simulated pill unaffected by its state',
        (tester) async {
      usePhoneSize(tester, height: 1800);
      await tester.pumpWidget(await testScope(
        const TestApp(home: MarketScreen(symbol: 'EUR/USD')),
        overrides: overrides(),
      ));
      await tester.pumpAndSettle();
      addTearDown(client.dispose);
      // only the Home-wide price feed (gold 1m) is on the socket; no EUR/USD topic
      for (final socket in connector.channels) {
        expect(socket.opsOf('subscribe').where((t) => !t.contains(_goldId)), isEmpty);
        expect(socket.opsOf('subscribe'), isNot(contains('candles:srv-gold:1h')));
      }
      connector.last.serverClose(1006);
      await tester.pump();
      expect(pill(tester), FeedStatus.live);
    });

    testWidgets('Home: the gold row follows the tick; ticks update the cached real quote (throttled write)',
        (tester) async {
      usePhoneSize(tester, height: 1800);
      final db = AppDatabaseHolder.memory();
      addTearDown(() => unawaited(db.close()));
      await tester.pumpWidget(await testScope(const TestApp(), overrides: overrides(db: db)));
      await tester.pumpAndSettle();
      addTearDown(client.dispose);
      final row = find.byWidgetPredicate((w) => w is WatchlistRow && w.instrument.symbol == 'XAU/USD');
      expect(find.descendant(of: row, matching: find.text('2624.00')), findsOneWidget);
      connector.last.push(candleFrame(_goldId, '1m', DateTime.utc(2026, 10, 21, 14, 5), 2648.25));
      await tester.pumpAndSettle();
      expect(find.descendant(of: row, matching: find.text('2648.25')), findsOneWidget);

      final container = ProviderScope.containerOf(tester.element(find.byType(TestApp)));
      final repo = container.read(marketDataRepositoryProvider) as CachingMarketDataRepository;
      await _settle(tester, repo.flushWrites());
      final saved = await _settle(tester, container.read(marketCacheProvider).readQuotes());
      final gold = saved!.value.where((q) => q.symbol == MarketCache.key(InstrumentSource.real, 'XAU/USD')).single;
      expect(gold.price, 2648.25);
    });

    testWidgets('Arabic: the reconnecting pill reads جارٍ إعادة الاتصال', (tester) async {
      await tester.pumpWidget(await testScope(
        const TestApp(home: Center(child: FeedStatusPill(status: FeedStatus.reconnecting))),
        locale: 'ar',
      ));
      await tester.pumpAndSettle();
      expect(find.text('جارٍ إعادة الاتصال'), findsOneWidget);
    });
  });
}
