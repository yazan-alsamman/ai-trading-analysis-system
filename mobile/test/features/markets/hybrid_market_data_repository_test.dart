import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/features/markets/data/hybrid_market_data_repository.dart';
import 'package:trading_app/features/markets/data/market_data_repository.dart';
import 'package:trading_app/features/markets/data/simulated_market_source.dart';
import 'package:trading_app/features/markets/models/market_models.dart';

import '../../helpers/fake_instrument_resolver.dart';
import '../../helpers/test_app.dart';

/// "Real" side stand-in: records calls; gold at 2650 (the simulation is ≈2045).
final class _RealFake implements MarketDataRepository {
  final calls = <String>[];
  final ticksController = StreamController<List<Quote>>.broadcast();

  static Quote quote(String symbol, double price) =>
      Quote(symbol: symbol, price: price, reference: price, time: kTestNow);

  @override
  bool get isSimulated => false;

  @override
  Future<List<Instrument>> instruments() async {
    calls.add('instruments');
    return const [];
  }

  @override
  Future<List<Candle>> candles(String symbol, Timeframe timeframe, {int limit = 300}) async {
    calls.add('candles $symbol');
    return [Candle(time: kTestNow, open: 2650, high: 2651, low: 2649, close: 2650, volume: 1)];
  }

  @override
  Future<List<Quote>> quotes() async {
    calls.add('quotes');
    // a real source may answer more than asked: only its real symbols pass
    return [quote('XAU/USD', 2650), quote('EUR/USD', 9.99)];
  }

  @override
  Stream<List<Quote>> ticks() {
    calls.add('ticks');
    return ticksController.stream;
  }

  final liveController = StreamController<Candle>.broadcast();

  @override
  Stream<Candle> liveCandles(String symbol, Timeframe timeframe) {
    calls.add('live $symbol ${timeframe.apiValue}');
    return liveController.stream;
  }
}

void main() {
  late _RealFake real;
  late SimulatedMarketDataRepository simulated;

  setUp(() {
    real = _RealFake();
    simulated = SimulatedMarketDataRepository(
      source: SimulatedMarketSource(clock: () => kTestNow),
      tickInterval: const Duration(milliseconds: 5),
    );
  });

  HybridMarketDataRepository hybrid(Map<String, String> realIds, {Map<String, int> precision = const {}}) =>
      HybridMarketDataRepository(
        real: real,
        simulated: simulated,
        resolver: FakeInstrumentResolver(real: realIds, precision: precision),
      );

  test('instruments: catalog order; gold from the resolver (server id + precision), the rest simulated', () async {
    final repo = hybrid({'XAU/USD': 'srv-gold'}, precision: {'XAU/USD': 3});
    final list = await repo.instruments();
    expect(list.map((i) => i.symbol), kProductSymbols);
    final gold = list.firstWhere((i) => i.symbol == 'XAU/USD');
    expect(gold.id, 'srv-gold');
    expect(gold.precision, 3);
    expect(gold.kind, MarketKind.commodity);
    expect(list.where((i) => i.symbol != 'XAU/USD').every((i) => i.id == null), isTrue);
  });

  test('candles: a real instrument only from the real side, a simulated one only from the simulation', () async {
    final repo = hybrid({'XAU/USD': 'srv-gold'});
    expect((await repo.candles('XAU/USD', Timeframe.h1, limit: 10)).single.close, 2650);
    final eur = await repo.candles('EUR/USD', Timeframe.h1, limit: 10);
    expect(eur, hasLength(10));
    expect(eur.last.close, closeTo(1.08, 0.1));
    expect(real.calls, ['candles XAU/USD']);
  });

  test('candles: not resolved as real (offline / not found) → simulated for that instrument', () async {
    final repo = hybrid(const {});
    final gold = await repo.candles('XAU/USD', Timeframe.h1, limit: 5);
    expect(gold.last.close, isNot(2650));
    expect(real.calls, isEmpty);
  });

  test('quotes: each symbol only from its own source, never mixed; catalog order', () async {
    final repo = hybrid({'XAU/USD': 'srv-gold'});
    final quotes = await repo.quotes();
    expect(quotes.map((q) => q.symbol), kProductSymbols);
    expect(quotes.firstWhere((q) => q.symbol == 'XAU/USD').price, 2650);
    expect(quotes.firstWhere((q) => q.symbol == 'EUR/USD').price, isNot(9.99), reason: 'EUR/USD is simulated');
  });

  test('quotes: nothing real → the real side is never asked', () async {
    final quotes = await hybrid(const {}).quotes();
    expect(quotes.map((q) => q.symbol), kProductSymbols);
    expect(real.calls, isEmpty);
  });

  test('ticks: real batches pass only real symbols, simulated batches only simulated ones', () async {
    final repo = hybrid({'XAU/USD': 'srv-gold'});
    final batches = <List<Quote>>[];
    final sub = repo.ticks().listen(batches.add);
    await Future<void>.delayed(const Duration(milliseconds: 20));
    real.ticksController.add([_RealFake.quote('XAU/USD', 2651), _RealFake.quote('GBP/USD', 9.99)]);
    await Future<void>.delayed(const Duration(milliseconds: 20));
    await sub.cancel();

    final gold = [for (final b in batches) ...b.where((q) => q.symbol == 'XAU/USD')];
    expect(gold.map((q) => q.price), [2651], reason: 'gold only from the real side');
    final gbp = [for (final b in batches) ...b.where((q) => q.symbol == 'GBP/USD')];
    expect(gbp, isNotEmpty);
    expect(gbp.every((q) => q.price != 9.99), isTrue, reason: 'GBP/USD only from the simulation');
    expect(batches.expand((b) => b).every((q) => kProductSymbols.contains(q.symbol)), isTrue);
  });

  test('ticks: nothing real → the real stream is never opened; cancel stops everything', () async {
    final repo = hybrid(const {});
    final batch = await repo.ticks().first;
    expect(batch.map((q) => q.symbol), kProductSymbols);
    expect(real.calls, isEmpty);
  });

  test('no real repository given → the real branch falls back to the simulation (routing-only setup)', () async {
    final repo = HybridMarketDataRepository(
      simulated: simulated,
      resolver: FakeInstrumentResolver(real: {'XAU/USD': 'srv-gold'}),
    );
    expect(repo.real, same(simulated));
    final gold = await repo.candles('XAU/USD', Timeframe.h1, limit: 3);
    expect(gold, await simulated.candles('XAU/USD', Timeframe.h1, limit: 3));
  });

  test('the list still holds simulated instruments → the repository says so', () {
    expect(hybrid({'XAU/USD': 'srv-gold'}).isSimulated, isTrue);
  });
}
