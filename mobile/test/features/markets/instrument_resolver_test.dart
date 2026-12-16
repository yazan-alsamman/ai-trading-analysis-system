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
    test('found: gold with the server id and precision; nothing else (G1: gold only)', () {
      final list = resolveCatalog(_dtos([_row('XAU/USD', id: 'srv-gold', market: 'commodity', precision: 3)]));
      expect(list.map((r) => r.symbol), [kGoldSymbol]);
      expect(_of(list, 'XAU/USD'), const ResolvedInstrument(symbol: 'XAU/USD', id: 'srv-gold', precision: 3));
    });

    test('server precision missing → the catalog default', () {
      final list = resolveCatalog(_dtos([_row('XAU/USD', id: 'g', market: 'commodity')]));
      expect(_of(list, 'XAU/USD').precision, 2);
    });

    test('not found: nothing listed → nothing resolved (no simulated fallback)', () {
      expect(resolveCatalog(const []), isEmpty);
    });

    test('duplicate symbol with two sources → the fxpro row wins', () {
      for (final rows in [
        [_row('XAU/USD', id: 'other', source: 'ctrader', market: 'commodity'), _gold],
        [_gold, _row('XAU/USD', id: 'other', source: 'ctrader', market: 'commodity')],
      ]) {
        expect(_of(resolveCatalog(_dtos(rows)), 'XAU/USD').id, 'srv-gold');
      }
    });

    test('a non-fxpro source alone, an inactive row, crypto or a missing id → not resolved', () {
      for (final row in [
        _row('XAU/USD', id: 'x', source: 'ctrader', market: 'commodity'),
        _row('XAU/USD', id: 'x', market: 'commodity', active: false),
        _row('XAU/USD', id: 'x', market: 'crypto'),
        _row('XAU/USD', id: '', market: 'commodity'),
      ]) {
        expect(resolveCatalog(_dtos([row])), isEmpty, reason: '$row');
      }
    });

    test('a pair the server lists (EUR/USD) or one outside the catalog is ignored', () {
      final list = resolveCatalog(_dtos([_row('EUR/USD', id: 'srv-eur'), _row('USD/CHF', id: 'srv-chf'), _gold]));
      expect(list.map((r) => r.symbol), [kGoldSymbol]);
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
    });

    test('offline → the error reaches the caller (no simulated answer), and the next call tries again', () async {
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
      await expectLater(resolver.resolve(), throwsA(isA<ApiException>()));

      online = true;
      expect(_of(await resolver.resolve(), 'XAU/USD').id, 'srv-gold');
    });

    test('a server error is rethrown; a list without gold is asked again next time', () async {
      var calls = 0;
      final failing = ApiInstrumentResolver(() async => throw const ApiException(ApiErrorKind.server, statusCode: 500));
      await expectLater(failing.resolve(), throwsA(isA<ApiException>()));
      final empty = ApiInstrumentResolver(() async {
        calls++;
        return const <InstrumentDto>[];
      });
      expect(await empty.resolve(), isEmpty);
      expect(await empty.resolve(), isEmpty);
      expect(calls, 2);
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
    test('G1: no flag: the app resolver is always the server one', () {
      final c = ProviderContainer(overrides: [connectivityOverride()]);
      addTearDown(c.dispose);
      expect(c.read(instrumentResolverProvider), isA<ApiInstrumentResolver>());
    });

    test('the server list → gold with its server id, one request; the gold providers follow', () async {
      FlutterSecureStorage.setMockInitialValues({});
      final adapter = FakeApiAdapter((o) => FakeReply(200, {
            'items': [_gold],
          }));
      final c = ProviderContainer(overrides: [
        connectivityOverride(),
        apiConfigProvider.overrideWithValue(const ApiConfig(baseUrl: kTestApiBaseUrl)),
        apiHttpAdapterProvider.overrideWithValue(adapter),
      ]);
      addTearDown(c.dispose);
      final resolved = await c.read(resolvedInstrumentsProvider.future);
      expect(resolved, {'XAU/USD': const ResolvedInstrument(symbol: 'XAU/USD', id: 'srv-gold', precision: 2)});
      expect((await c.read(goldInstrumentProvider.future))!.id, 'srv-gold');
      expect(c.read(goldSymbolProvider), kGoldSymbol);
      await c.read(resolvedInstrumentsProvider.future);
      expect(adapter.to('/market/instruments'), hasLength(1));
      expect(adapter.requests.single.uri.queryParameters, {'limit': '100', 'is_active': 'true'});
    });

    test('realSymbols: empty while loading, gold once resolved', () async {
      final c = ProviderContainer(overrides: [
        connectivityOverride(),
        instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: {'XAU/USD': 'srv-gold'})),
      ]);
      addTearDown(c.dispose);
      expect(c.read(realSymbolsProvider), isEmpty, reason: 'still loading');
      await c.read(resolvedInstrumentsProvider.future);
      expect(c.read(realSymbolsProvider), {kGoldSymbol});
    });
  });
}
