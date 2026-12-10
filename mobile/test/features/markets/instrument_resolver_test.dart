import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/markets/data/market_dtos.dart';
import 'package:trading_app/features/markets/models/instrument_catalog.dart';
import 'package:trading_app/features/markets/models/market_models.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_instrument_resolver.dart';
import '../../helpers/test_app.dart';

Map<String, Object?> _row(String symbol, {String id = 'uuid-x', String source = 'fxpro', String market = 'forex', int? precision, bool active = true}) => {
      'id': id,
      'symbol': symbol,
      'source': source,
      'market': market,
      'base_asset': symbol.split('/').first,
      'quote_asset': symbol.split('/').last,
      'price_precision': precision,
      'is_active': active,
    };

List<InstrumentDto> _dtos(List<Map<String, Object?>> rows) => [for (final r in rows) InstrumentDto.fromJson(Json(r))];

final _gold = _row('XAU/USD', id: 'srv-gold', market: 'commodity', precision: 2);

ResolvedInstrument _of(List<ResolvedInstrument> list, String symbol) => list.firstWhere((r) => r.symbol == symbol);

void main() {
  group('resolveCatalog', () {
    test('found: gold real with the server id and precision; the 3 pairs simulated', () {
      final list = resolveCatalog(_dtos([_row('XAU/USD', id: 'srv-gold', market: 'commodity', precision: 3)]));
      expect(list.map((r) => r.symbol), kProductSymbols);
      expect(_of(list, 'XAU/USD'), const ResolvedInstrument(symbol: 'XAU/USD', id: 'srv-gold', precision: 3, isReal: true));
      for (final s in ['EUR/USD', 'GBP/USD', 'USD/JPY']) {
        final r = _of(list, s);
        expect(r.isReal, isFalse, reason: s);
        expect(r.id, isNull, reason: 'a simulated instrument never carries an id');
        expect(r.source, InstrumentSource.simulated);
      }
      expect(_of(list, 'USD/JPY').precision, 3);
    });

    test('server precision missing → the catalog default', () {
      final list = resolveCatalog(_dtos([_row('XAU/USD', id: 'g', market: 'commodity')]));
      expect(_of(list, 'XAU/USD').precision, 2);
    });

    test('not found: nothing listed → every instrument simulated', () {
      final list = resolveCatalog(const []);
      expect(list.every((r) => !r.isReal && r.id == null), isTrue);
      expect(list.map((r) => r.precision), [5, 2, 5, 3]);
    });

    test('duplicate symbol with two sources → the fxpro row wins', () {
      for (final rows in [
        [_row('XAU/USD', id: 'other', source: 'ctrader', market: 'commodity'), _gold],
        [_gold, _row('XAU/USD', id: 'other', source: 'ctrader', market: 'commodity')],
      ]) {
        expect(_of(resolveCatalog(_dtos(rows)), 'XAU/USD').id, 'srv-gold');
      }
    });

    test('a non-fxpro source alone, an inactive row, crypto or a missing id stay simulated', () {
      for (final row in [
        _row('XAU/USD', id: 'x', source: 'ctrader', market: 'commodity'),
        _row('XAU/USD', id: 'x', market: 'commodity', active: false),
        _row('XAU/USD', id: 'x', market: 'crypto'),
        _row('XAU/USD', id: '', market: 'commodity'),
      ]) {
        expect(_of(resolveCatalog(_dtos([row])), 'XAU/USD').isReal, isFalse, reason: '$row');
      }
    });

    test('a pair the server lists stays simulated while its catalog flag is off; outside the catalog is ignored', () {
      final list = resolveCatalog(_dtos([_row('EUR/USD', id: 'srv-eur'), _row('USD/CHF', id: 'srv-chf'), _gold]));
      expect(_of(list, 'EUR/USD').isReal, isFalse);
      expect(list.map((r) => r.symbol), isNot(contains('USD/CHF')));
      expect(_of(list, 'XAU/USD').isReal, isTrue);
    });

    test('symbols are matched case-insensitively', () {
      expect(_of(resolveCatalog(_dtos([_row(' xau/usd ', id: 'g', market: 'commodity')])), 'XAU/USD').id, 'g');
    });
  });

  group('ApiInstrumentResolver', () {
    test('GET /market/instruments?is_active=true&limit=100 once; the result is kept', () async {
      final adapter = FakeApiAdapter((o) => FakeReply(200, {
            'items': [_gold, _row('BTC/USD', id: 'btc', market: 'crypto')],
            'total': 2,
            'limit': 100,
            'offset': 0,
          }));
      final resolver = ApiInstrumentResolver.client(fakeApiClient(adapter));
      final list = await resolver.resolve();
      expect(_of(list, 'XAU/USD').id, 'srv-gold');
      await resolver.resolve();
      expect(adapter.to('/market/instruments'), hasLength(1));
      expect(adapter.requests.single.uri.queryParameters, {'limit': '100', 'is_active': 'true'});
      expect(resolver.lastFailed, isFalse);
    });

    test('offline → all simulated, never throws, and the next call tries again', () async {
      var online = false;
      final adapter = FakeApiAdapter((o) {
        if (!online) {
          return FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'offline'));
        }
        return FakeReply(200, {
          'items': [_gold],
        });
      });
      final resolver = ApiInstrumentResolver.client(fakeApiClient(adapter));
      final first = await resolver.resolve();
      expect(first.every((r) => !r.isReal), isTrue);
      expect(resolver.lastFailed, isTrue);

      online = true;
      expect(_of(await resolver.resolve(), 'XAU/USD').isReal, isTrue);
      expect(resolver.lastFailed, isFalse);
    });

    test('a server error answers simulated too', () async {
      final resolver = ApiInstrumentResolver(() async => throw const ApiException(ApiErrorKind.server, statusCode: 500));
      expect((await resolver.resolve()).any((r) => r.isReal), isFalse);
    });

    test('concurrent callers share one request', () async {
      var calls = 0;
      final resolver = ApiInstrumentResolver(() async {
        calls++;
        return _dtos([_gold]);
      });
      final results = await Future.wait([resolver.resolve(), resolver.resolve()]);
      expect(calls, 1);
      expect(results.first, results.last);
    });
  });

  group('providers', () {
    test('markets flag off → simulated resolver, every tag simulated, no network', () async {
      final c = ProviderContainer(overrides: [connectivityOverride()]);
      addTearDown(c.dispose);
      expect(c.read(instrumentResolverProvider), isA<SimulatedInstrumentResolver>());
      await c.read(resolvedInstrumentsProvider.future);
      for (final s in kProductSymbols) {
        expect(c.read(instrumentSourceProvider(s)), InstrumentSource.simulated, reason: s);
      }
    });

    test('markets flag on (R4) → the server list: gold real with its server id, one request', () async {
      FlutterSecureStorage.setMockInitialValues({});
      final adapter = FakeApiAdapter((o) => FakeReply(200, {
            'items': [_gold],
          }));
      final c = ProviderContainer(overrides: [
        connectivityOverride(),
        apiConfigProvider.overrideWithValue(const ApiConfig(baseUrl: kTestApiBaseUrl, realApi: {ApiFeature.markets})),
        apiHttpAdapterProvider.overrideWithValue(adapter),
      ]);
      addTearDown(c.dispose);
      expect(c.read(instrumentResolverProvider), isA<ApiInstrumentResolver>());
      final resolved = await c.read(resolvedInstrumentsProvider.future);
      expect(resolved['XAU/USD'], const ResolvedInstrument(symbol: 'XAU/USD', id: 'srv-gold', precision: 2, isReal: true));
      expect(resolved.values.where((r) => r.isReal), hasLength(1));
      expect(c.read(instrumentSourceProvider('XAU/USD')), InstrumentSource.real);
      expect(c.read(instrumentSourceProvider('EUR/USD')), InstrumentSource.simulated);
      await c.read(resolvedInstrumentsProvider.future);
      expect(adapter.to('/market/instruments'), hasLength(1));
      expect(adapter.requests.single.uri.queryParameters, {'limit': '100', 'is_active': 'true'});
    });

    test('per-instrument tag: gold real, the rest simulated; loading or unknown → simulated', () async {
      final c = ProviderContainer(overrides: [
        connectivityOverride(),
        instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: {'XAU/USD': 'srv-gold'})),
      ]);
      addTearDown(c.dispose);
      expect(c.read(instrumentSourceProvider('XAU/USD')), InstrumentSource.simulated, reason: 'still loading');
      await c.read(resolvedInstrumentsProvider.future);
      expect(c.read(instrumentSourceProvider('XAU/USD')), InstrumentSource.real);
      expect(c.read(instrumentSourceProvider('xau/usd')), InstrumentSource.real);
      expect(c.read(instrumentSourceProvider('EUR/USD')), InstrumentSource.simulated);
      expect(c.read(instrumentSourceProvider('USD/CHF')), InstrumentSource.simulated);
    });
  });
}
