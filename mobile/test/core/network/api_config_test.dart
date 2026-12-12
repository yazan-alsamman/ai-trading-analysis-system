// E1: الإعدادات (API_BASE_URL / USE_REAL_API) ونقطة التبديل لكل ميزة.

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/core/network/auth_interceptor.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/features/alerts/data/alerts_repository.dart';
import 'package:trading_app/features/alerts/data/api_alerts_repository.dart';
import 'package:trading_app/features/alerts/data/hybrid_alerts_repository.dart';
import 'package:trading_app/features/notifications/data/api_notifications_repository.dart';
import 'package:trading_app/features/notifications/data/notifications_repository.dart';
import 'package:trading_app/features/markets/data/api_market_data_repository.dart';
import 'package:trading_app/features/markets/data/hybrid_market_data_repository.dart';
import 'package:trading_app/features/markets/data/caching_market_data_repository.dart';
import 'package:trading_app/features/markets/data/market_data_repository.dart';
import 'package:trading_app/features/markets/data/market_providers.dart';

final _probe = Provider.family<String, bool>(
  (ref, withReal) => apiSource(
    ref,
    ApiFeature.news,
    simulated: () => 'simulated',
    real: withReal ? () => 'real' : null,
  ),
);

ProviderContainer _container(Set<ApiFeature> real, [List<Override> extra = const []]) {
  final c = ProviderContainer(overrides: [
    apiConfigProvider.overrideWithValue(ApiConfig(baseUrl: 'https://api.test.invalid/api/v1', realApi: real)),
    ...extra,
  ]);
  addTearDown(c.dispose);
  return c;
}

void main() {
  test('default config: clearly fake dev URL, every feature simulated', () {
    final config = ApiConfig.fromEnvironment();
    expect(config.baseUrl, ApiConfig.fakeDevBaseUrl);
    expect(Uri.parse(config.baseUrl).host, endsWith('.invalid'));
    expect(config.realApi, isEmpty);
    expect(config.connectTimeout, const Duration(seconds: 10));
  });

  test('USE_REAL_API parsing: names, spaces, unknown names ignored', () {
    expect(ApiConfig.parseRealApi(''), isEmpty);
    expect(ApiConfig.parseRealApi('auth, markets ,nope,'), {ApiFeature.auth, ApiFeature.markets});
  });

  test('R2: the §6e feature names parse (realtime, aiSetups); the demo list works', () {
    expect(
      ApiConfig.parseRealApi('auth,markets,realtime,aiSetups'),
      {ApiFeature.auth, ApiFeature.markets, ApiFeature.realtime, ApiFeature.aiSetups},
    );
    // R7b: chartAnalysis / assistant انشالوا (حقيقيين دايمًا) - الاسم القديم بيتجاهل
    expect(ApiConfig.parseRealApi('chartAnalysis,assistant'), isEmpty);
    expect(ApiConfig.parseRealApi(' , ,'), isEmpty, reason: 'empty value = everything simulated');
    expect(ApiConfig.parseRealApi('true'), isEmpty, reason: 'not a feature name: ignored, nothing turned on');
    expect(ApiConfig.parseRealApi('Auth,MARKETS,ai_setups'), isEmpty, reason: 'names are exact (camelCase)');
  });

  test('R2: the default base URL never reaches a real server; the server URL is only a dart-define', () {
    expect(ApiConfig.fakeDevBaseUrl, endsWith('.invalid/api/v1'));
    expect(ApiConfig.fromEnvironment().baseUrl, isNot(ApiConfig.serverBaseUrl));
  });

  test('S2: the server constant is HTTPS on triad.blog; the IP is only a named debug fallback', () {
    expect(ApiConfig.serverBaseUrl, 'https://triad.blog/api/v1');
    expect(Uri.parse(ApiConfig.serverBaseUrl).scheme, 'https');
    expect(ApiConfig.legacyDebugIpBaseUrl, 'http://187.127.76.76:8080/api/v1');
    expect(ApiConfig.fromEnvironment().baseUrl, isNot(ApiConfig.legacyDebugIpBaseUrl));
    expect(Uri.parse(ApiConfig.fromEnvironment().baseUrl).host, 'api.trading-app.invalid',
        reason: 'tests stay offline: the default is still the fake .invalid host');
  });

  test('S2: WebSocket over HTTPS = wss://triad.blog/ws/market (no port, no /api/v1)', () {
    expect(const ApiConfig(baseUrl: ApiConfig.serverBaseUrl).webSocketUrl, 'wss://triad.blog/ws/market');
    expect(ApiConfig.webSocketUrlFor('https://triad.blog/api/v1/'), 'wss://triad.blog/ws/market');
    expect(ApiConfig.webSocketUrlFor(ApiConfig.legacyDebugIpBaseUrl), 'ws://187.127.76.76:8080/ws/market');
  });

  test('R2: WebSocket URL from the base URL (http→ws, https→wss, /api/v1→/ws/market)', () {
    expect(const ApiConfig(baseUrl: 'http://187.127.76.76:8080/api/v1').webSocketUrl, 'ws://187.127.76.76:8080/ws/market');
    expect(ApiConfig.webSocketUrlFor('https://trading.yazanalsamman.com/api/v1'), 'wss://trading.yazanalsamman.com/ws/market');
    expect(ApiConfig.webSocketUrlFor('http://10.0.2.2:8000/api/v1/'), 'ws://10.0.2.2:8000/ws/market');
    expect(ApiConfig.webSocketUrlFor('http://localhost:8000'), 'ws://localhost:8000/ws/market');
    expect(ApiConfig.fromEnvironment().webSocketUrl, 'wss://api.trading-app.invalid/ws/market');
  });

  test('apiSource: simulated by default; real only when the flag is on and a real repository exists', () {
    expect(_container({}).read(_probe(true)), 'simulated');
    expect(_container({ApiFeature.news}).read(_probe(true)), 'real');
    expect(_container({ApiFeature.news}).read(_probe(false)), 'simulated', reason: 'not built yet → stays simulated');
    expect(_container({ApiFeature.auth}).read(_probe(true)), 'simulated', reason: 'another feature’s flag');
  });

  test('feature providers go through the switch: still-simulated ones stay simulated, connected ones go real', () async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    final c = _container(ApiFeature.values.toSet(), [sharedPreferencesProvider.overrideWithValue(prefs)]);
    // H4a: simulated alerts are stored locally (LocalAlertsRepository extends the in-memory one).
    // R6a: alerts flag on → hybrid per instrument: the server for real ones, local for simulated
    final alerts = c.read(alertsRepositoryProvider);
    expect(alerts, isA<HybridAlertsRepository>());
    expect((alerts as HybridAlertsRepository).real, isA<ApiAlertsRepository>());
    expect(alerts.local, isA<LocalAlertsRepository>());
    expect(
      _container({}, [sharedPreferencesProvider.overrideWithValue(prefs)]).read(alertsRepositoryProvider),
      isA<LocalAlertsRepository>(),
    );
    // R6d: the inbox is always the server (the `notifications` flag is no longer read)
    expect(c.read(notificationsSourceRepositoryProvider), isA<ApiNotificationsRepository>());
    expect(
      _container({}, [sharedPreferencesProvider.overrideWithValue(prefs)]).read(notificationsSourceRepositoryProvider),
      isA<ApiNotificationsRepository>(),
    );
    // H5a: the switch is on the source; the offline cache sits on top of it
    // markets is connected: the real source sits under the cache
    // R4: per instrument: real ones from the API, the rest simulated
    expect(c.read(marketSourceRepositoryProvider), isA<HybridMarketDataRepository>());
    expect((c.read(marketSourceRepositoryProvider) as HybridMarketDataRepository).real, isA<ApiMarketDataRepository>());
    expect(_container({}).read(marketSourceRepositoryProvider), isA<SimulatedMarketDataRepository>());
    final market = c.read(marketDataRepositoryProvider);
    expect(market, isA<CachingMarketDataRepository>());
    expect((market as CachingMarketDataRepository).source, same(c.read(marketSourceRepositoryProvider)));
  });

  test('apiClientProvider: base URL and timeouts from the config, auth interceptor installed', () {
    final client = _container({}).read(apiClientProvider);
    expect(client.dio.options.baseUrl, 'https://api.test.invalid/api/v1');
    expect(client.dio.options.receiveTimeout, const Duration(seconds: 20));
    expect(client.dio.interceptors.whereType<AuthInterceptor>(), hasLength(1));
  });
}
