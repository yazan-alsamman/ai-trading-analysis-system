// E1: networkStatusProvider من مصدر الاتصال الحقيقي (connectivity_plus، هون
// وهمي)، "Simulate offline" (debug) بيفرض offline فوقه، وخطأ network / timeout
// من الـ API بيطلع حالة الـ offline الموجودة بالشاشة.

import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/data/network_status.dart';
import 'package:dio/dio.dart';
import 'package:trading_app/core/network/connectivity_source.dart';
import 'package:trading_app/core/widgets/offline_banner.dart';
import 'package:trading_app/app/router/app_routes.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/test_app.dart';

final class _FailingSource implements ConnectivitySource {
  @override
  Future<NetworkStatus> current() => Future.error(StateError('no plugin'));

  @override
  Stream<NetworkStatus> changes() => Stream.error(StateError('no plugin'));
}

void main() {
  test('connectivity results → status: any network = online, none / nothing = offline', () {
    expect(networkStatusFrom([ConnectivityResult.wifi]), NetworkStatus.online);
    expect(networkStatusFrom([ConnectivityResult.mobile, ConnectivityResult.vpn]), NetworkStatus.online);
    expect(networkStatusFrom([ConnectivityResult.none, ConnectivityResult.ethernet]), NetworkStatus.online);
    expect(networkStatusFrom([ConnectivityResult.none]), NetworkStatus.offline);
    expect(networkStatusFrom(const []), NetworkStatus.offline);
  });

  group('networkStatusProvider', () {
    (ProviderContainer, FakeConnectivitySource) setUpWith(NetworkStatus initial) {
      final device = FakeConnectivitySource(initial);
      final container = ProviderContainer(overrides: [connectivityOverride(device)]);
      addTearDown(container.dispose);
      container.listen(networkStatusProvider, (_, __) {});
      return (container, device);
    }

    test('reads the device state at start (online until the first read)', () async {
      final (c, _) = setUpWith(NetworkStatus.offline);
      expect(c.read(networkStatusProvider), NetworkStatus.online);
      await pumpEventQueue();
      expect(c.read(networkStatusProvider), NetworkStatus.offline);
    });

    test('follows device changes', () async {
      final (c, device) = setUpWith(NetworkStatus.online);
      await pumpEventQueue();
      device.emit(NetworkStatus.offline);
      await pumpEventQueue();
      expect(c.read(networkStatusProvider), NetworkStatus.offline);
      device.emit(NetworkStatus.online);
      await pumpEventQueue();
      expect(c.read(networkStatusProvider), NetworkStatus.online);
    });

    test('debug "Simulate offline" forces offline over the device; off returns to the device state', () async {
      final (c, device) = setUpWith(NetworkStatus.online);
      await pumpEventQueue();
      c.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
      expect(c.read(networkStatusProvider), NetworkStatus.offline);
      expect(c.read(simulatedOfflineProvider), isTrue);
      device.emit(NetworkStatus.online);
      await pumpEventQueue();
      expect(c.read(networkStatusProvider), NetworkStatus.offline, reason: 'still forced');

      device.emit(NetworkStatus.offline);
      await pumpEventQueue();
      c.read(networkStatusProvider.notifier).set(NetworkStatus.online);
      expect(c.read(networkStatusProvider), NetworkStatus.offline, reason: 'the device itself is offline');
      device.emit(NetworkStatus.online);
      await pumpEventQueue();
      expect(c.read(networkStatusProvider), NetworkStatus.online);
    });

    test('a source that fails (no plugin) leaves the app online, no crash', () async {
      final c = ProviderContainer(overrides: [connectivitySourceProvider.overrideWithValue(_FailingSource())]);
      addTearDown(c.dispose);
      c.listen(networkStatusProvider, (_, __) {});
      await pumpEventQueue();
      expect(c.read(networkStatusProvider), NetworkStatus.online);
    });
  });

  group('on screen', () {
    testWidgets('the offline banner follows the device connection', (tester) async {
      final device = FakeConnectivitySource();
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(const TestApp(), overrides: [connectivityOverride(device)]));
      await settleMocks(tester);
      final banner = find.descendant(
        of: find.byType(OfflineBanner),
        matching: find.textContaining('Showing the last received data.', findRichText: true),
      );
      expect(banner, findsNothing);

      device.emit(NetworkStatus.offline);
      await tester.pumpAndSettle();
      expect(banner, findsOneWidget);

      device.emit(NetworkStatus.online);
      await tester.pumpAndSettle();
      expect(banner, findsNothing);
    });

    testWidgets('an API network error shows the screen’s existing offline state', (tester) async {
      // G1: the Signals tab (real AI setups); the past setups request fails with a network error
      final server = FakeAiSetupsServer()
        ..fail = (o) => o.uri.path.endsWith('/predictions')
            ? FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'down'))
            : null;
      usePhoneSize(tester, height: 2400);
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.signals),
        overrides: aiSetupsOverrides(server),
      ));
      await settleMocks(tester);
      expect(server.sent('GET', '/predictions'), isNotEmpty);
      expect(find.text('You’re offline. Check your connection and try again.'), findsOneWidget);
      expect(find.text('Past setups could not be loaded.'), findsNothing);
    });
  });
}
