import 'package:flutter_test/flutter_test.dart';
import '../../helpers/fake_market.dart';
import 'package:trading_app/features/markets/models/instrument_catalog.dart';
import 'package:trading_app/features/markets/models/market_models.dart';

import '../../helpers/test_app.dart';

// G1: the pairs removed in I1 and the ones removed in G1
const _removed = ['EUR/USD', 'GBP/USD', 'USD/JPY', 'USD/CHF', 'AUD/USD', 'USD/CAD', 'NZD/USD'];

void main() {
  group('catalog (I1)', () {
    test('G1: one instrument, gold (XAU/USD)', () {
      expect(kInstrumentCatalog.map((c) => c.symbol), [kGoldSymbol]);
      expect(kGoldSymbol, 'XAU/USD');
    });

    test('precision: gold 2; kind commodity', () {
      final gold = kInstrumentCatalog.single;
      expect(gold.precision, 2);
      expect(gold.kind, MarketKind.commodity);
    });

    test('G1: no simulated pair anywhere in the catalog', () {
      for (final s in _removed) {
        expect(kInstrumentCatalog.where((c) => c.symbol == s), isEmpty, reason: s);
      }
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
    test('the fake market lists only the catalog (gold); no removed pair', () async {
      final source = FakeMarketSource(clock: () => kTestNow);
      final repo = FakeMarketDataRepository(source: source);
      expect((await repo.instruments()).map((i) => i.symbol), kProductSymbols);
      expect((await repo.quotes()).map((q) => q.symbol), kProductSymbols);
      expect(FakeMarketSource.listed.map((s) => s.symbol), kProductSymbols);
      for (final s in _removed) {
        expect(source.spec(s), isNull, reason: s);
      }
    });

    test('a ticks batch carries only the catalog', () async {
      final repo = FakeMarketDataRepository(
        source: FakeMarketSource(clock: () => kTestNow),
        tickInterval: const Duration(milliseconds: 1),
      );
      final batch = await repo.ticks().first;
      expect(batch.map((q) => q.symbol), kProductSymbols);
    });
  });
}
