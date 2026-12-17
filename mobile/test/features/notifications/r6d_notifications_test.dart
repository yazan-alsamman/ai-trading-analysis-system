// R6d: notification preferences on the server (kinds ↔ types, read-modify-write,
// debounce + one PUT in flight + revert), channel availability (Email / Telegram,
// Push hidden, no "In the app"), the notification language, live user frames on
// the one WebSocket (`notification`, `price_alert`, reconnect), the expert
// dashboard tiles, and nothing simulated left in lib/. Never the real network.

import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:trading_app/core/data/app_lifecycle.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/links/external_link_launcher.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/auth_interceptor.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/core/network/realtime_client.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/app_card.dart';
import 'package:trading_app/core/widgets/settings_group.dart';
import 'package:trading_app/features/alerts/data/alerts_repository.dart';
import 'package:trading_app/features/alerts/models/price_alert.dart';
import 'package:trading_app/features/alerts/view_models/alerts_view_model.dart';
import 'package:trading_app/features/auth/auth_state.dart';
import 'package:trading_app/features/community/data/expert_chat_repository.dart';
import 'package:trading_app/features/community/data/expert_studio_repository.dart';
import 'package:trading_app/features/community/data/experts_repository.dart';
import 'package:trading_app/features/community/views/expert_dashboard_screen.dart';
import 'package:trading_app/features/notifications/data/notifications_repository.dart';
import 'package:trading_app/features/notifications/models/app_notification.dart';
import 'package:trading_app/features/notifications/models/notification_preferences.dart';
import 'package:trading_app/features/notifications/view_models/notification_preferences_view_model.dart';
import 'package:trading_app/features/notifications/view_models/notifications_live.dart';
import 'package:trading_app/features/notifications/view_models/notifications_view_model.dart';
import 'package:trading_app/features/notifications/views/notification_preferences_screen.dart';
import 'package:trading_app/models/user_model.dart';
import 'package:trading_app/providers/locale_provider.dart';

import '../../helpers/fake_alerts.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_chat.dart';
import '../../helpers/fake_expert_studio.dart';
import '../../helpers/fake_experts.dart';
import '../../helpers/fake_notifications.dart';
import '../../helpers/fake_realtime.dart';
import '../../helpers/test_app.dart';

final class _Active extends AppActiveNotifier {
  @override
  bool build() => true;

  void set(bool value) => state = value;
}

final class _Launcher implements ExternalLinkLauncher {
  @override
  Future<bool> openExternal(Uri uri) async => true;
}

/// Alerts "server" that counts `list()` (the refresh after `price_alert`)
class _CountingAlerts extends FakeAlertsRepository {
  _CountingAlerts() : super(clock: () => kTestNow);

  int lists = 0;

  @override
  Future<List<PriceAlert>> list() {
    lists++;
    return super.list();
  }
}

const _debounce = Duration(milliseconds: 20);

Future<void> _wait([Duration by = const Duration(milliseconds: 60)]) => Future<void>.delayed(by);

void main() {
  // ── Preferences: kinds ↔ server types ─────────────────────

  group('preferences mapping (same kinds as the inbox chips)', () {
    final doc = NotificationPreferences.fromJson(preferencesJson(
      language: 'en',
      matrix: {...defaultMatrix(), 'future_type': {'telegram': true, 'email': false, 'push': true, 'sms': true}},
    ));

    test('price_alert → Price alerts; signal + ai_setup → Opportunities; every other type → System', () {
      expect(doc.typesOf(NotificationKind.priceAlert), ['price_alert']);
      expect(doc.typesOf(NotificationKind.opportunity).toSet(), {'signal', 'ai_setup'});
      final system = doc.typesOf(NotificationKind.system).toSet();
      expect(system, containsAll(['system', 'security', 'chat_message', 'paper_trade', 'new_subscriber', 'future_type']));
      expect(system.intersection({'price_alert', 'signal', 'ai_setup'}), isEmpty);
    });

    test('reading: on if any of its types is on for that channel (mixed = on)', () {
      expect(doc.isOn(NotificationKind.priceAlert, NotificationChannel.email), isFalse);
      expect(doc.isOn(NotificationKind.priceAlert, NotificationChannel.telegram), isTrue);
      expect(doc.isOn(NotificationKind.opportunity, NotificationChannel.email), isFalse);
      // System email: security on, system off → mixed → on
      expect(doc.isOn(NotificationKind.system, NotificationChannel.email), isTrue);
      expect(doc.isOn(NotificationKind.system, NotificationChannel.telegram), isTrue);
    });

    test('writing: one System switch writes all of its types the same; nothing else changes', () {
      final off = doc.withKind(NotificationKind.system, NotificationChannel.email, false);
      final matrix = off.toPutBody()['matrix']! as Map;
      for (final type in doc.typesOf(NotificationKind.system)) {
        expect((matrix[type] as Map)['email'], isFalse, reason: type);
      }
      expect(off.isOn(NotificationKind.system, NotificationChannel.email), isFalse);
      // the other channels and kinds stay as they were
      expect((matrix['security'] as Map)['push'], isFalse);
      expect((matrix['system'] as Map)['telegram'], isTrue);
      expect((matrix['price_alert'] as Map)['telegram'], isTrue);
      expect((matrix['future_type'] as Map)['sms'], isTrue, reason: 'unknown channels kept');

      final mixedOn = doc.withKind(NotificationKind.system, NotificationChannel.email, true);
      final on = mixedOn.toPutBody()['matrix']! as Map;
      for (final type in doc.typesOf(NotificationKind.system)) {
        expect((on[type] as Map)['email'], isTrue, reason: type);
      }
    });

    test('opportunities write signal + ai_setup together; price alerts only price_alert', () {
      final next = doc
          .withKind(NotificationKind.opportunity, NotificationChannel.email, true)
          .withKind(NotificationKind.priceAlert, NotificationChannel.telegram, false);
      final m = next.toPutBody()['matrix']! as Map;
      expect((m['signal'] as Map)['email'], isTrue);
      expect((m['ai_setup'] as Map)['email'], isTrue);
      expect((m['price_alert'] as Map)['telegram'], isFalse);
      expect((m['chat_message'] as Map)['telegram'], isTrue);
    });

    test('PUT body: every field the app does not show is sent back unchanged; updated_at is not sent', () {
      final full = NotificationPreferences.fromJson(preferencesJson(
        language: 'ar',
        quietHours: {'start': '22:30', 'end': '06:00', 'tz': 'Asia/Damascus'},
        extra: {
          'min_signal_strength': 0.7,
          'only_valid_plans': true,
          'max_per_hour': {'telegram': 5, 'email': 2, 'push': 9},
          'beta_flag': true,
        },
      ));
      final body = full.withKind(NotificationKind.priceAlert, NotificationChannel.email, true).toPutBody();
      expect(body['quiet_hours'], {'start': '22:30', 'end': '06:00', 'tz': 'Asia/Damascus'});
      expect(body['min_signal_strength'], 0.7);
      expect(body['only_valid_plans'], isTrue);
      expect(body['max_per_hour'], {'telegram': 5, 'email': 2, 'push': 9});
      expect(body['language'], 'ar');
      expect(body.containsKey('updated_at'), isFalse);
      // PreferencesIn: additionalProperties false → an unknown top-level key would be a 422
      expect(body.containsKey('beta_flag'), isFalse);
      expect(body.keys.toSet(), NotificationPreferences.putFields.toSet());
    });

    test('language: only en / ar; quiet_hours null stays null', () {
      expect(doc.withLanguage('ar').language, 'ar');
      expect(doc.toPutBody()['quiet_hours'], isNull);
      expect(doc.toPutBody().containsKey('quiet_hours'), isTrue);
    });

    test('channels: usable only when enabled on the server (Telegram also linked); Push never', () {
      final none = NotificationChannels.fromJson(channelsJson(emailOn: false));
      expect(none.usable(NotificationChannel.email), isFalse);
      expect(none.usable(NotificationChannel.telegram), isFalse, reason: 'not linked');
      expect(none.telegramConfigured, isTrue);
      expect(none.usable(NotificationChannel.push), isFalse);
      final linked = NotificationChannels.fromJson(channelsJson(linked: true, username: 'tg'));
      expect(linked.usable(NotificationChannel.telegram), isTrue);
      expect(linked.usable(NotificationChannel.email), isTrue);
      expect(NotificationChannels.fromJson(channelsJson(telegramOn: false)).telegramConfigured, isFalse);
    });
  });

  // ── Preferences view model (debounce, one PUT in flight, revert) ──

  group('preferences saving', () {
    late FakeNotificationServer server;
    late FakeConnectivitySource network;

    Future<ProviderContainer> start({NetworkStatus status = NetworkStatus.online}) async {
      SharedPreferences.setMockInitialValues({});
      FlutterSecureStorage.setMockInitialValues({'app_locale': 'en'});
      final prefs = await SharedPreferences.getInstance();
      server = FakeNotificationServer();
      network = FakeConnectivitySource(status);
      final c = ProviderContainer(overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        connectivityOverride(network),
        notificationPrefsDebounceProvider.overrideWithValue(_debounce),
        ...notificationServerOverrides(server),
      ]);
      addTearDown(c.dispose);
      c.listen(networkStatusProvider, (_, __) {});
      c.listen(notificationPreferencesProvider, (_, __) {});
      await c.read(notificationPreferencesProvider.future);
      await _wait(Duration.zero);
      return c;
    }

    bool on(ProviderContainer c, NotificationKind kind, NotificationChannel channel) =>
        c.read(notificationPreferencesProvider).requireValue.isOn(kind, channel);

    test('the server is the source: one GET, no local storage', () async {
      final c = await start();
      expect(server.reads, 1);
      final prefs = c.read(sharedPreferencesProvider);
      expect(prefs.getKeys(), isEmpty);
    });

    test('quick changes → one PUT after the pause with the latest state', () async {
      final c = await start();
      final vm = c.read(notificationPreferencesProvider.notifier);
      expect(vm.setKind(NotificationKind.priceAlert, NotificationChannel.email, true), isTrue);
      vm.setKind(NotificationKind.opportunity, NotificationChannel.email, true);
      vm.setKind(NotificationKind.priceAlert, NotificationChannel.email, false);
      expect(on(c, NotificationKind.priceAlert, NotificationChannel.email), isFalse, reason: 'applies at once');
      expect(server.writes, isEmpty);
      await _wait();
      expect(server.writes, hasLength(1));
      expect(server.stored('signal', 'email'), isTrue);
      expect(server.stored('price_alert', 'email'), isFalse);
    });

    test('on then off before the pause → nothing is sent', () async {
      final c = await start();
      final vm = c.read(notificationPreferencesProvider.notifier);
      vm.setKind(NotificationKind.priceAlert, NotificationChannel.email, true);
      vm.setKind(NotificationKind.priceAlert, NotificationChannel.email, false);
      await _wait();
      expect(server.writes, isEmpty);
    });

    test('one PUT in flight; changes meanwhile go in ONE next PUT (the latest wins)', () async {
      final c = await start();
      final vm = c.read(notificationPreferencesProvider.notifier);
      server.writeGate = Completer<void>();
      vm.setKind(NotificationKind.priceAlert, NotificationChannel.email, true);
      await _wait();
      expect(server.writes, hasLength(1));
      vm.setKind(NotificationKind.opportunity, NotificationChannel.email, true);
      await _wait();
      vm.setKind(NotificationKind.system, NotificationChannel.telegram, false);
      await _wait();
      expect(server.writes, hasLength(1), reason: 'still waiting for the first');
      server.releaseWrite();
      await _wait();
      expect(server.writes, hasLength(2));
      expect(server.maxInFlight, 1);
      final last = server.writes.last['matrix']! as Map;
      expect((last['signal'] as Map)['email'], isTrue);
      expect((last['chat_message'] as Map)['telegram'], isFalse);
      expect(vm.saving, isFalse);
      expect(on(c, NotificationKind.system, NotificationChannel.telegram), isFalse);
    });

    test('failure → the switch goes back to what the server has + one message', () async {
      final c = await start();
      final vm = c.read(notificationPreferencesProvider.notifier);
      server.writeError = const ApiException(ApiErrorKind.server, statusCode: 500);
      vm.setKind(NotificationKind.priceAlert, NotificationChannel.email, true);
      expect(on(c, NotificationKind.priceAlert, NotificationChannel.email), isTrue);
      await _wait();
      expect(on(c, NotificationKind.priceAlert, NotificationChannel.email), isFalse);
      expect(c.read(notificationPrefsSaveFailureProvider), isNotNull);
      expect(server.stored('price_alert', 'email'), isFalse);
      // the next change saves normally
      vm.setKind(NotificationKind.priceAlert, NotificationChannel.email, true);
      await _wait();
      expect(server.stored('price_alert', 'email'), isTrue);
    });

    test('offline → no change at all (the screen disables the switches)', () async {
      final c = await start(status: NetworkStatus.offline);
      final vm = c.read(notificationPreferencesProvider.notifier);
      expect(vm.setKind(NotificationKind.priceAlert, NotificationChannel.email, true), isFalse);
      expect(on(c, NotificationKind.priceAlert, NotificationChannel.email), isFalse);
      await _wait();
      expect(server.writes, isEmpty);
    });

    test('a saved document keeps the hidden fields of the GET (read-modify-write)', () async {
      SharedPreferences.setMockInitialValues({});
      final c = await start();
      server.prefs = preferencesJson(
        language: 'en',
        quietHours: {'start': '23:00', 'end': '07:00', 'tz': 'UTC'},
        extra: {'max_per_hour': {'telegram': 3, 'email': 1, 'push': 4}, 'min_signal_strength': 0.5},
      );
      c.invalidate(notificationPreferencesProvider);
      await c.read(notificationPreferencesProvider.future);
      c.read(notificationPreferencesProvider.notifier).setKind(NotificationKind.system, NotificationChannel.email, false);
      await _wait();
      final body = server.writes.single;
      expect(body['quiet_hours'], {'start': '23:00', 'end': '07:00', 'tz': 'UTC'});
      expect(body['max_per_hour'], {'telegram': 3, 'email': 1, 'push': 4});
      expect(body['min_signal_strength'], 0.5);
      expect(body['only_valid_plans'], isFalse);
      expect(body.containsKey('updated_at'), isFalse);
    });
  });

  // ── The screen ─────────────────────────────────────────────

  group('preferences screen', () {
    Future<FakeNotificationServer> pump(
      WidgetTester tester, {
      FakeNotificationServer? server,
      String locale = 'en',
      List<Override> overrides = const [],
      double height = 1600,
    }) async {
      final s = server ?? FakeNotificationServer(language: locale);
      usePhoneSize(tester, height: height);
      await tester.pumpWidget(await testScope(
        const TestApp(home: NotificationPreferencesScreen()),
        locale: locale,
        overrides: [...notificationServerOverrides(s), ...overrides],
      ));
      await tester.pumpAndSettle();
      return s;
    }

    List<SettingsSwitchTile> switches(WidgetTester tester, String title) => [
          for (final t in tester.widgetList<SettingsSwitchTile>(find.byType(SettingsSwitchTile)))
            if (t.title == title) t,
        ];

    SettingsSwitchTile switchIn(WidgetTester tester, String group, String title) => tester.widget<SettingsSwitchTile>(
          find.descendant(
            of: find.byWidgetPredicate((w) => w is SettingsGroup && w.title == group),
            matching: find.byWidgetPredicate((w) => w is SettingsSwitchTile && w.title == title),
          ),
        );

    testWidgets('one switch per kind for Email and Telegram; no Push, no "In the app"', (tester) async {
      await pump(tester, server: FakeNotificationServer()..linkTelegram());
      expect(switches(tester, 'Email'), hasLength(3));
      expect(switches(tester, 'Telegram'), hasLength(3));
      expect(find.byType(SettingsSwitchTile), findsNWidgets(6));
      expect(find.text('Push'), findsNothing);
      expect(find.text('In the app'), findsNothing);
      // reading from the server (mixed = on)
      expect(switchIn(tester, 'Price alerts', 'Email').value, isFalse);
      expect(switchIn(tester, 'Price alerts', 'Telegram').value, isTrue);
      expect(switchIn(tester, 'System', 'Email').value, isTrue);
      expect(switchIn(tester, 'Opportunities', 'Email').value, isFalse);
    });

    // R6e (user decision): a channel with no server support is hidden, row and switches
    testWidgets('Email not available on the server: its row and switches are hidden', (tester) async {
      await pump(tester, server: FakeNotificationServer(channels: channelsJson(emailOn: false, linked: true)));
      expect(find.text('Email is not available'), findsNothing);
      expect(find.text('trader@example.com'), findsNothing);
      expect(switches(tester, 'Email'), isEmpty);
      expect(switches(tester, 'Telegram').every((s) => s.onChanged != null), isTrue);
    });

    testWidgets('Telegram not linked: its switches disabled + "Link Telegram first"', (tester) async {
      await pump(tester);
      expect(find.text('Link Telegram first to turn this on.'), findsOneWidget);
      expect(switches(tester, 'Telegram').every((s) => s.onChanged == null), isTrue);
      expect(switches(tester, 'Email').every((s) => s.onChanged != null), isTrue);
      expect(find.text('trader@example.com'), findsOneWidget);
    });

    testWidgets('a switch saves after ~600 ms (not before); failure → back + one message', (tester) async {
      final server = await pump(tester);
      await tester.tap(find.byWidgetPredicate((w) => w is SettingsSwitchTile && w.title == 'Email').first);
      await tester.pump(const Duration(milliseconds: 300));
      expect(server.writes, isEmpty);
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pumpAndSettle();
      expect(server.writes, hasLength(1));
      expect(switchIn(tester, 'Price alerts', 'Email').value, isTrue);

      server.writeError = const ApiException(ApiErrorKind.network);
      await tester.tap(find.byWidgetPredicate((w) => w is SettingsSwitchTile && w.title == 'Email').first);
      await tester.pump();
      expect(switchIn(tester, 'Price alerts', 'Email').value, isFalse);
      await tester.pump(const Duration(milliseconds: 700));
      await tester.pumpAndSettle();
      expect(switchIn(tester, 'Price alerts', 'Email').value, isTrue, reason: 'went back');
      expect(find.byType(SnackBar), findsOneWidget);
      await tester.pump(const Duration(seconds: 5));
      await tester.pumpAndSettle();
    });

    testWidgets('offline: every switch disabled + the offline line; nothing is sent', (tester) async {
      final source = FakeConnectivitySource(NetworkStatus.offline);
      final server = await pump(tester, overrides: [connectivityOverride(source)]);
      ProviderScope.containerOf(tester.element(find.byType(NotificationPreferencesScreen))).read(networkStatusProvider);
      await tester.pumpAndSettle();
      expect(find.byType(SettingsSwitchTile), findsNWidgets(6));
      expect(tester.widgetList<SettingsSwitchTile>(find.byType(SettingsSwitchTile)).every((s) => s.onChanged == null),
          isTrue);
      expect(find.text('You’re offline. Check your connection and try again.'), findsOneWidget);
      await tester.tap(find.byType(SettingsSwitchTile).first, warnIfMissed: false);
      await tester.pump(const Duration(seconds: 1));
      expect(server.writes, isEmpty);
    });

    testWidgets('load error → message + Try again', (tester) async {
      final server = FakeNotificationServer()..readError = const ApiException(ApiErrorKind.server, statusCode: 500);
      await pump(tester, server: server);
      expect(find.byType(SettingsSwitchTile), findsNothing);
      expect(find.text('Try again'), findsOneWidget);
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(find.byType(SettingsSwitchTile), findsNWidgets(6));
    });

    for (final locale in ['en', 'ar']) {
      for (final dark in [false, true]) {
        testWidgets('text scale 2.0 ($locale, ${dark ? 'dark' : 'light'}): fits, 48 dp switches, labelled',
            (tester) async {
          useLargeText(tester);
          final handle = tester.ensureSemantics();
          usePhoneSize(tester);
          await tester.pumpWidget(await testScope(
            const TestApp(home: NotificationPreferencesScreen()),
            locale: locale,
            prefs: {if (dark) themeModeStorageKey: ThemeMode.dark.name},
          ));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);
          for (var i = 0; i < 6; i++) {
            await tester.drag(find.byType(ListView), const Offset(0, -500));
            await tester.pumpAndSettle();
            expect(tester.takeException(), isNull);
            for (final e in find.byType(SettingsSwitchTile).hitTestable().evaluate()) {
              expect(tester.getSize(find.byWidget(e.widget)).height, greaterThanOrEqualTo(48));
            }
          }
          expect(find.text(locale == 'ar' ? 'داخل التطبيق' : 'In the app'), findsNothing);
          handle.dispose();
        });
      }
    }
  });

  // ── Notification language ──────────────────────────────────

  group('notification language = app language', () {
    late FakeNotificationServer server;
    late StateProvider<AuthState> auth;
    late FakeConnectivitySource network;

    Future<ProviderContainer> start({
      String app = 'en',
      String serverLanguage = 'ar',
      bool signedIn = true,
      NetworkStatus status = NetworkStatus.online,
      Object? writeError,
    }) async {
      SharedPreferences.setMockInitialValues({});
      FlutterSecureStorage.setMockInitialValues({'app_locale': app});
      final prefs = await SharedPreferences.getInstance();
      server = FakeNotificationServer(language: serverLanguage)..writeError = writeError;
      network = FakeConnectivitySource(status);
      auth = StateProvider<AuthState>(
        (ref) => signedIn ? const SignedIn(UserModel(id: 'u1', email: 'a@b.c')) : const SignedOut(),
      );
      final c = ProviderContainer(overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        connectivityOverride(network),
        authStateProvider.overrideWith((ref) => ref.watch(auth)),
        notificationPrefsDebounceProvider.overrideWithValue(_debounce),
        ...notificationServerOverrides(server),
      ]);
      addTearDown(c.dispose);
      c.listen(networkStatusProvider, (_, __) {});
      c.listen(localeProvider, (_, __) {});
      await _wait(Duration.zero);
      c.listen(notificationLanguageSyncProvider, (_, __) {});
      await _wait();
      return c;
    }

    test('after sign-in, server language differs → one PUT with the app language (the rest unchanged)', () async {
      await start(app: 'en', serverLanguage: 'ar');
      expect(server.writes, hasLength(1));
      expect(server.writes.single['language'], 'en');
      expect(server.writes.single['matrix'], defaultMatrix());
    });

    test('same language → no PUT', () async {
      await start(app: 'en', serverLanguage: 'en');
      expect(server.writes, isEmpty);
    });

    test('signed out → nothing; signing in → compared once', () async {
      final c = await start(signedIn: false);
      expect(server.reads, 0);
      expect(server.writes, isEmpty);
      c.read(auth.notifier).state = const SignedIn(UserModel(id: 'u1', email: 'a@b.c'));
      await _wait();
      expect(server.writes.single['language'], 'en');
    });

    test('changing the app language → PUT with the new language', () async {
      final c = await start(app: 'en', serverLanguage: 'en');
      await c.read(localeProvider.notifier).setLocale(const Locale('ar'));
      await _wait();
      expect(server.writes.single['language'], 'ar');
      expect(c.read(localeProvider).languageCode, 'ar');
    });

    test('failure is silent and never blocks the language change; retried at the next start', () async {
      final c = await start(app: 'en', serverLanguage: 'en');
      server.writeError = const ApiException(ApiErrorKind.server, statusCode: 500);
      await c.read(localeProvider.notifier).setLocale(const Locale('ar'));
      expect(c.read(localeProvider).languageCode, 'ar');
      await _wait();
      expect(server.writes, hasLength(1));
      expect(server.stored('price_alert', 'telegram'), isTrue);
      expect(c.read(notificationPrefsSaveFailureProvider), isNull, reason: 'no message for the language');
      expect(server.prefs['language'], 'en');

      // next app start (stored locale ar, server still en) → sent again
      final again = await start(app: 'ar', serverLanguage: 'en');
      expect(again.read(localeProvider).languageCode, 'ar');
      expect(server.writes.single['language'], 'ar');
    });

    test('offline → nothing sent (no error)', () async {
      await start(app: 'en', serverLanguage: 'ar', status: NetworkStatus.offline);
      expect(server.writes, isEmpty);
    });

    test('a failing GET is silent too', () async {
      SharedPreferences.setMockInitialValues({});
      FlutterSecureStorage.setMockInitialValues({'app_locale': 'en'});
      final prefs = await SharedPreferences.getInstance();
      final failing = FakeNotificationServer(language: 'ar')..readError = Exception('down');
      final c = ProviderContainer(overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        connectivityOverride(),
        authStateProvider.overrideWith((ref) => const SignedIn(UserModel(id: 'u1', email: 'a@b.c'))),
        notificationPrefsDebounceProvider.overrideWithValue(_debounce),
        ...notificationServerOverrides(failing),
      ]);
      addTearDown(c.dispose);
      c.listen(notificationLanguageSyncProvider, (_, __) {});
      await _wait();
      expect(failing.writes, isEmpty);
      expect(c.read(notificationPrefsSaveFailureProvider), isNull);
    });
  });

  // ── Live user frames on the one WebSocket ──────────────────

  group('live notifications (one socket, user topic)', () {
    late FakeRealtimeConnector connector;
    late FakeRealtimeTimers timers;
    late StateProvider<AuthState> auth;
    late FakeNotificationsRepository inbox;
    late _CountingAlerts alerts;

    Future<ProviderContainer> build({bool live = true}) async {
      SharedPreferences.setMockInitialValues({});
      FlutterSecureStorage.setMockInitialValues({'auth_token': 'access-1', 'auth_refresh_token': 'r1', 'app_locale': 'en'});
      final prefs = await SharedPreferences.getInstance();
      timers = FakeRealtimeTimers();
      connector = FakeRealtimeConnector(timers: timers);
      auth = StateProvider<AuthState>((ref) => const SignedIn(UserModel(id: 'u1', email: 'a@b.c')));
      inbox = FakeNotificationsRepository(clock: () => kTestNow, unread: 3);
      alerts = _CountingAlerts();
      final c = ProviderContainer(overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        connectivityOverride(),
        apiConfigProvider.overrideWithValue(
          const ApiConfig(baseUrl: kTestApiBaseUrl),
        ),
        authStateProvider.overrideWith((ref) => ref.watch(auth)),
        realtimeConnectorProvider.overrideWithValue(connector.call),
        realtimeTimersProvider.overrideWithValue(timers),
        appActiveProvider.overrideWith(_Active.new),
        notificationsRepositoryProvider.overrideWithValue(inbox),
        alertsRepositoryProvider.overrideWithValue(alerts),
      ]);
      addTearDown(c.dispose);
      c.listen(networkStatusProvider, (_, __) {});
      if (live) c.listen(notificationsLiveProvider, (_, __) {});
      await flushRealtime();
      await flushRealtime();
      return c;
    }

    Future<void> loadInbox(ProviderContainer c) async {
      c.listen(notificationsViewModelProvider, (_, __) {});
      c.listen(unreadNotificationsProvider, (_, __) {});
      await c.read(notificationsViewModelProvider.future);
      await flushRealtime();
    }

    Map<String, Object?> frame(String id, {bool read = false, String title = 'Gold crossed 2400'}) => {
          'type': 'notification',
          'topic': 'user:u1',
          'notification': notificationJson(id: id, title: title, read: read, createdAt: kTestNow.toUtc()),
        };

    test('signed in + foreground + online: the socket opens for the user topic alone (no subscribe frame)', () async {
      final c = await build();
      expect(c.read(realtimeClientProvider), isNotNull);
      expect(connector.channels, hasLength(1));
      expect(connector.last.ops.where((o) => o['op'] == 'subscribe'), isEmpty);
    });

    test('without the live listener (before R6d: no market / chat topic) no socket opens', () async {
      await build(live: false);
      expect(connector.channels, isEmpty);
    });

    test('background closes it; foreground opens a fresh one; signing out closes it for good', () async {
      final c = await build();
      (c.read(appActiveProvider.notifier) as _Active).set(false);
      await flushRealtime();
      expect(connector.last.closedByClient, isTrue);
      (c.read(appActiveProvider.notifier) as _Active).set(true);
      await flushRealtime();
      await flushRealtime();
      expect(connector.channels, hasLength(2));

      c.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
      await flushRealtime();
      expect(connector.last.closedByClient, isTrue);
      c.read(networkStatusProvider.notifier).set(NetworkStatus.online);
      await flushRealtime();
      await flushRealtime();
      expect(connector.channels, hasLength(3));

      c.read(auth.notifier).state = const SignedOut();
      await flushRealtime();
      expect(c.read(realtimeClientProvider), isNull);
      expect(connector.last.closedByClient, isTrue);
      await timers.elapse(const Duration(minutes: 5));
      expect(connector.channels, hasLength(3));
    });

    test('a notification frame inserts the row at the top once and the badge goes up once', () async {
      final c = await build();
      await loadInbox(c);
      expect(c.read(unreadNotificationsProvider), 3);
      final before = c.read(notificationsViewModelProvider).requireValue.length;
      connector.last
        ..push(frame('live-1'))
        ..push(frame('live-1'));
      await flushRealtime();
      final list = c.read(notificationsViewModelProvider).requireValue;
      expect(list, hasLength(before + 1));
      expect(list.first.id, 'live-1');
      expect(list.first.title, 'Gold crossed 2400');
      expect(c.read(unreadNotificationsProvider), 4);

      // already read on the server: inserted, no badge change
      connector.last.push(frame('live-2', read: true));
      await flushRealtime();
      expect(c.read(notificationsViewModelProvider).requireValue.first.id, 'live-2');
      expect(c.read(unreadNotificationsProvider), 4);
    });

    test('a frame before the inbox is loaded changes nothing and loads nothing', () async {
      final c = await build();
      connector.last.push(frame('live-1'));
      await flushRealtime();
      expect(c.exists(notificationsViewModelProvider), isFalse);
      expect(inbox.unreadCalls, 0);
    });

    test('a broken frame is ignored', () async {
      final c = await build();
      await loadInbox(c);
      final before = c.read(notificationsViewModelProvider).requireValue.length;
      connector.last
        ..push({'type': 'notification', 'topic': 'user:u1', 'notification': 'nope'})
        ..push({'type': 'notification', 'topic': 'user:u1'})
        ..push('not json');
      await flushRealtime();
      expect(c.read(notificationsViewModelProvider).requireValue, hasLength(before));
    });

    test('price_alert → the alerts list is fetched again once (only when loaded)', () async {
      final c = await build();
      connector.last.push({'type': 'price_alert', 'notification_id': 'n1', 'alert_id': 'a1', 'price': 2400.5});
      await flushRealtime();
      expect(alerts.lists, 0, reason: 'not loaded: nothing fetched');

      c.listen(alertsViewModelProvider, (_, __) {});
      await c.read(alertsViewModelProvider.future);
      final lists = alerts.lists;
      connector.last.push({
        'type': 'price_alert',
        'topic': 'user:u1',
        'notification_id': 'n1',
        'alert_id': 'a1',
        'instrument': 'XAU/USD',
        'condition': 'above',
        'value': 2400,
        'price': 2400.5,
      });
      await flushRealtime();
      expect(alerts.lists, lists + 1);
      connector.last.push({'type': 'price_alert', 'topic': 'user:u1'});
      await flushRealtime();
      expect(alerts.lists, lists + 1, reason: 'no alert_id → ignored');
    });

    test('after a reconnect the unread count is fetched once (no polling)', () async {
      final c = await build();
      await loadInbox(c);
      final calls = inbox.unreadCalls;
      // a healthy socket (frames arriving) never fetches the count on a timer
      for (var i = 0; i < 5; i++) {
        await timers.elapse(const Duration(seconds: 30));
        connector.last.push({'type': 'pong'});
        await flushRealtime();
      }
      expect(connector.channels, hasLength(1));
      expect(inbox.unreadCalls, calls, reason: 'no polling');

      inbox.unread = 9;
      connector.last.serverClose(1006);
      await flushRealtime();
      await timers.elapse(const Duration(seconds: 5));
      expect(connector.channels, hasLength(2));
      expect(inbox.unreadCalls, calls + 1);
      expect(c.read(unreadNotificationsProvider), 9);
      await timers.elapse(const Duration(seconds: 30));
      expect(inbox.unreadCalls, calls + 1);
    });
  });

  group('RealtimeClient: the user topic', () {
    late FakeRealtimeTimers timers;
    late FakeRealtimeConnector connector;
    late String token;
    late List<String?> refreshCalls;

    RealtimeClient build() {
      final client = RealtimeClient(
        url: 'wss://example.test/ws/market',
        connector: connector.call,
        accessToken: () async => token,
        refreshTokens: (rejected) async {
          refreshCalls.add(rejected);
          token = 'access-${refreshCalls.length + 1}';
          return RefreshResult.refreshed;
        },
        timers: timers,
        random: const FixedRandom(),
        log: (_) {},
      );
      addTearDown(client.dispose);
      return client;
    }

    setUp(() {
      timers = FakeRealtimeTimers();
      connector = FakeRealtimeConnector(timers: timers);
      token = 'access-1';
      refreshCalls = [];
    });

    test('frames on user:<id> (or of a user type without a topic) reach the user topic; no subscribe ever', () async {
      final client = build();
      final got = <Map<String, Object?>>[];
      final sub = client.topic(RealtimeTopic.user).listen(got.add);
      await flushRealtime();
      connector.last
        ..push({'type': 'notification', 'topic': 'user:7f1c', 'notification': {'id': 'n1'}})
        ..push({'type': 'price_alert', 'alert_id': 'a1'})
        ..push({'type': 'candle', 'topic': 'candles:x:1m'});
      await flushRealtime();
      expect(got.map((f) => f['type']), ['notification', 'price_alert']);
      await sub.cancel();
      await flushRealtime();
      expect(connector.last.ops.where((o) => o['op'] == 'subscribe' || o['op'] == 'unsubscribe'), isEmpty);
      await timers.elapse(client.idleDisconnectAfter);
      expect(connector.last.closedByClient, isTrue, reason: 'no listener left → closed after the idle wait');
    });

    test('4401 path unchanged: one refresh, reconnect at once with the new token, the user topic keeps working',
        () async {
      final client = build();
      final got = <Map<String, Object?>>[];
      client.topic(RealtimeTopic.user).listen(got.add);
      await flushRealtime();
      connector.last.serverClose(kRealtimeUnauthorized);
      await flushRealtime();
      expect(refreshCalls, ['access-1']);
      expect(connector.channels, hasLength(2));
      expect(connector.last.uri.queryParameters['token'], 'access-2');
      expect(got.single['type'], kRealtimeResubscribed);
      connector.last.push({'type': 'notification', 'topic': 'user:u1', 'notification': {'id': 'n2'}});
      await flushRealtime();
      expect(got.last['type'], 'notification');
    });
  });

  // ── Expert dashboard tiles ─────────────────────────────────

  group('expert dashboard: the 3 stats tiles have the same height', () {
    for (final locale in ['en', 'ar']) {
      for (final scale in [1.0, 2.0]) {
        testWidgets('$locale, text scale $scale', (tester) async {
          if (scale != 1.0) useLargeText(tester, scale: scale);
          usePhoneSize(tester, height: 2400);
          final experts = FakeExpertsRepository();
          experts.rows.insert(0, {
            ...fakeExpertRow(
              id: kTestUserId,
              name: 'Rami Expert',
              headline: 'Gold scalping',
              plans: [fakePlanRow(id: 'plan-me', expertId: kTestUserId, name: 'Starter')],
            ),
            'subscribers_count': 12,
          });
          await tester.pumpWidget(await testScope(
            const TestApp(home: ExpertDashboardScreen()),
            role: UserRole.expert,
            locale: locale,
            overrides: [
              expertsRepositoryProvider.overrideWithValue(experts),
              expertChatRepositoryProvider.overrideWithValue(FakeChatServer(clock: () => DateTime.now().toUtc())),
              expertStudioRepositoryProvider.overrideWithValue(FakeExpertStudioRepository(rows: [
                fakePlanRow(id: 'p1', expertId: kTestUserId, name: 'Starter'),
              ])),
              externalLinkLauncherProvider.overrideWithValue(_Launcher()),
            ],
          ));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);
          final labels = locale == 'ar' ? ['المشتركون', 'رسائل جديدة', 'الخطط'] : ['Subscribers', 'New messages', 'Plans'];
          final cards = [
            for (final label in labels) find.ancestor(of: find.text(label), matching: find.byType(AppCard)).first,
          ];
          final heights = [for (final card in cards) tester.getSize(card).height];
          expect(heights.toSet(), hasLength(1), reason: '$heights');
          final rows = {for (final card in cards) tester.getTopLeft(card).dy};
          expect(rows, hasLength(scale > 1.3 ? 3 : 1), reason: 'one row, or one tile per row at 2.0');
        });
      }
    }

    testWidgets('a label that wraps makes every tile in its row taller (narrow screen, Arabic)', (tester) async {
      tester.view.physicalSize = const Size(280, 2400);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      useLargeText(tester, scale: 1.3);
      final experts = FakeExpertsRepository();
      experts.rows.insert(0, {
        ...fakeExpertRow(id: kTestUserId, name: 'Rami Expert', headline: 'Gold', plans: const []),
        'subscribers_count': 3,
      });
      await tester.pumpWidget(await testScope(
        const TestApp(home: ExpertDashboardScreen()),
        role: UserRole.expert,
        locale: 'ar',
        overrides: [
          expertsRepositoryProvider.overrideWithValue(experts),
          expertChatRepositoryProvider.overrideWithValue(FakeChatServer(clock: () => DateTime.now().toUtc())),
          expertStudioRepositoryProvider.overrideWithValue(FakeExpertStudioRepository(rows: const [])),
          externalLinkLauncherProvider.overrideWithValue(_Launcher()),
        ],
      ));
      await tester.pumpAndSettle();
      final heights = {
        for (final label in ['المشتركون', 'رسائل جديدة', 'الخطط'])
          tester.getSize(find.ancestor(of: find.text(label), matching: find.byType(AppCard)).first).height,
      };
      expect(heights, hasLength(1));
      expect(tester.takeException(), isNull);
    });
  });

  // ── Nothing simulated left in lib/ ─────────────────────────

  test('lib/ has no simulated notifications source, local preferences storage or simulated Telegram link', () {
    const banned = [
      'SimulatedNotificationsRepository',
      'SimulatedTelegramLinkRepository',
      'LocalNotificationPreferencesRepository',
      'NotificationPreferencesNotifier',
      'notificationsRealProvider',
      'notifSimulated',
      'channelInApp',
      'addPriceAlert',
      'telegramRestoredSnack',
      'ApiFeature.notifications)',
      'ApiFeature.notificationPreferences)',
      'ApiFeature.telegramLink)',
    ];
    final hits = <String>[];
    for (final file in Directory('lib').listSync(recursive: true).whereType<File>()) {
      if (!file.path.endsWith('.dart')) continue;
      final text = file.readAsStringSync();
      for (final name in banned) {
        if (text.contains(name)) hits.add('${file.path}: $name');
      }
    }
    expect(hits, isEmpty);
  });
}
