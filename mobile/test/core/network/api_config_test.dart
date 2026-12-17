// E1: الإعدادات (API_BASE_URL). G1: ما عاد في USE_REAL_API: كل ميزة حقيقية دايمًا.

import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/core/network/auth_interceptor.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/features/alerts/data/alerts_repository.dart';
import 'package:trading_app/features/alerts/data/api_alerts_repository.dart';
import 'package:trading_app/features/notifications/data/api_notifications_repository.dart';
import 'package:trading_app/features/notifications/data/notifications_repository.dart';
import 'package:trading_app/features/markets/data/api_market_data_repository.dart';
import 'package:trading_app/features/markets/data/caching_market_data_repository.dart';
import 'package:trading_app/features/markets/data/market_providers.dart';

ProviderContainer _container([List<Override> extra = const []]) {
  final c = ProviderContainer(overrides: [
    apiConfigProvider.overrideWithValue(const ApiConfig(baseUrl: 'https://api.test.invalid/api/v1')),
    ...extra,
  ]);
  addTearDown(c.dispose);
  return c;
}

void main() {
  test('R10b: without API_BASE_URL the default is the real server (every build mode)', () {
    final config = ApiConfig.fromEnvironment();
    expect(config.baseUrl, ApiConfig.serverBaseUrl);
    expect(config.baseUrl, 'https://triad.blog/api/v1');
    expect(config.connectTimeout, const Duration(seconds: 10));
  });

  test('R10b: tests still never reach a server (flutter_test_config.dart refuses every real connection)', () async {
    expect(HttpOverrides.current, isNotNull);
    final client = HttpClient();
    addTearDown(() => client.close(force: true));
    try {
      final response = await (await client.getUrl(Uri.parse('${ApiConfig.serverBaseUrl}/health'))).close();
      // اختبار هيّأ TestWidgetsFlutterBinding: client Flutter الوهمي (كل طلب = 400)
      expect(response.statusCode, HttpStatus.badRequest);
    } on SocketException catch (e) {
      expect(e.message, contains('Tests never reach a server'));
    }
  });

  test('S2: the server constant is HTTPS on triad.blog; the IP is only a named debug fallback', () {
    expect(ApiConfig.serverBaseUrl, 'https://triad.blog/api/v1');
    expect(Uri.parse(ApiConfig.serverBaseUrl).scheme, 'https');
    expect(ApiConfig.legacyDebugIpBaseUrl, 'http://187.127.76.76:8080/api/v1');
    expect(ApiConfig.fromEnvironment().baseUrl, isNot(ApiConfig.legacyDebugIpBaseUrl));
    expect(Uri.parse(ApiConfig.fromEnvironment().baseUrl).host, 'triad.blog');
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
    expect(ApiConfig.fromEnvironment().webSocketUrl, 'wss://triad.blog/ws/market');
  });

  test('G1: every feature provider is real (no flag); the offline cache sits on the real market source', () async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    final c = _container([sharedPreferencesProvider.overrideWithValue(prefs)]);
    expect(c.read(alertsRepositoryProvider), isA<ApiAlertsRepository>());
    expect(c.read(notificationsSourceRepositoryProvider), isA<ApiNotificationsRepository>());
    expect(c.read(marketSourceRepositoryProvider), isA<ApiMarketDataRepository>());
    final market = c.read(marketDataRepositoryProvider);
    expect(market, isA<CachingMarketDataRepository>());
    expect((market as CachingMarketDataRepository).source, same(c.read(marketSourceRepositoryProvider)));
  });

  test('apiClientProvider: base URL and timeouts from the config, auth interceptor installed', () {
    final client = _container().read(apiClientProvider);
    expect(client.dio.options.baseUrl, 'https://api.test.invalid/api/v1');
    expect(client.dio.options.receiveTimeout, const Duration(seconds: 20));
    expect(client.dio.interceptors.whereType<AuthInterceptor>(), hasLength(1));
  });
}
