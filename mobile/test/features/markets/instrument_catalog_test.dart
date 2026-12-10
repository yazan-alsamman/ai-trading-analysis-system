import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/features/markets/data/market_data_repository.dart';
import 'package:trading_app/features/markets/data/simulated_market_source.dart';
import 'package:trading_app/features/markets/models/instrument_catalog.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/signals/models/signal_profile.dart';

import '../../helpers/test_app.dart';

const _removed = ['USD/CHF', 'AUD/USD', 'USD/CAD', 'NZD/USD'];

void main() {
  group('catalog (I1)', () {
    test('4 instruments in display order: EUR/USD, XAU/USD, GBP/USD, USD/JPY', () {
      expect(kInstrumentCatalog.map((c) => c.symbol), ['EUR/USD', 'XAU/USD', 'GBP/USD', 'USD/JPY']);
    });

    test('precision: pairs 5, JPY 3, gold 2; kind forex / commodity', () {
      final bySymbol = {for (final c in kInstrumentCatalog) c.symbol: c};
      expect(bySymbol['EUR/USD']!.precision, 5);
      expect(bySymbol['GBP/USD']!.precision, 5);
      expect(bySymbol['USD/JPY']!.precision, 3);
      expect(bySymbol['XAU/USD']!.precision, 2);
      expect(bySymbol['XAU/USD']!.kind, MarketKind.commodity);
      for (final s in ['EUR/USD', 'GBP/USD', 'USD/JPY']) {
        expect(bySymbol[s]!.kind, MarketKind.forex, reason: s);
      }
    });

    test('real data available only for XAU/USD', () {
      expect([for (final c in kInstrumentCatalog) if (c.realDataAvailable) c.symbol], ['XAU/USD']);
    });

    test('kProductSymbols is derived from the catalog (one place)', () {
      expect(kProductSymbols, [for (final c in kInstrumentCatalog) c.symbol]);
      expect(() => kProductSymbols.add('USD/CHF'), throwsUnsupportedError);
    });

    test('catalogInstrument: case-insensitive lookup, null outside the catalog', () {
      expect(catalogInstrument(' xau/usd ')?.symbol, 'XAU/USD');
      for (final s in _removed) {
        expect(catalogInstrument(s), isNull, reason: s);
      }
      expect(catalogInstrument('BTC/USD'), isNull);
    });
  });

  group('hidden instruments (hide list (g))', () {
    test('the simulated market lists only the catalog; the removed specs stay in the code', () async {
      final source = SimulatedMarketSource(clock: () => kTestNow);
      final repo = SimulatedMarketDataRepository(source: source);
      expect((await repo.instruments()).map((i) => i.symbol), kProductSymbols);
      expect((await repo.quotes()).map((q) => q.symbol), kProductSymbols);
      expect(SimulatedMarketSource.listed.map((s) => s.symbol), kProductSymbols);
      for (final s in _removed) {
        expect(source.spec(s), isNotNull, reason: '$s code kept until D0 2 deletes it');
      }
    });

    test('a ticks batch carries only the catalog', () async {
      final repo = SimulatedMarketDataRepository(
        source: SimulatedMarketSource(clock: () => kTestNow),
        tickInterval: const Duration(milliseconds: 1),
      );
      final batch = await repo.ticks().first;
      expect(batch.map((q) => q.symbol), kProductSymbols);
    });

    test('a saved strategy with removed instruments keeps its other choices (migration)', () {
      final profile = SignalProfile.fromJson(const Json({
        'method_id': 'rsi_reversal',
        'symbols': ['USD/CHF', 'GBP/USD', 'NZD/USD'],
        'timeframes': ['1h'],
        'directions': ['long'],
        'min_probability': 0.7,
        'min_risk_reward': 2,
        'require_risk_fit': false,
      }));
      expect(profile.symbols, {'GBP/USD'});
      expect(profile.methodId, 'rsi_reversal');
      expect(profile.timeframes, {Timeframe.h1});
      expect(profile.minProbability, 0.7);
    });

    test('a saved strategy with only removed instruments → the default instruments, other choices kept', () {
      final profile = SignalProfile.fromJson(const Json({
        'method_id': 'ma_crossover',
        'symbols': ['USD/CHF', 'AUD/USD'],
        'timeframes': ['4h'],
        'directions': ['short'],
        'min_probability': 0.5,
        'min_risk_reward': 1,
        'require_risk_fit': true,
      }));
      expect(profile.symbols, kProductSymbols.toSet());
      expect(profile.timeframes, {Timeframe.h4});
    });
  });
}
