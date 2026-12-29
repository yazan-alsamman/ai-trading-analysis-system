// R10a: real push notifications (FCM) on Android: payload parsing, device
// registration, permission, foreground rule vs the WebSocket, tap routing,
// Notification preferences. Fakes only: no Firebase, no server.

import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:trading_app/app/router/app_navigator.dart';
import 'package:trading_app/core/app_info.dart';
import 'package:trading_app/core/data/app_lifecycle.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/settings_group.dart';
import 'package:trading_app/features/alerts/data/alerts_repository.dart';
import 'package:trading_app/features/auth/auth_state.dart';
import 'package:trading_app/features/community/data/expert_chat_repository.dart';
import 'package:trading_app/features/notifications/data/notification_permission_service.dart';
import 'package:trading_app/features/notifications/data/notification_test_repository.dart';
import 'package:trading_app/features/notifications/data/notifications_repository.dart';
import 'package:trading_app/features/notifications/data/push_device_repository.dart';
import 'package:trading_app/features/notifications/data/push_platform.dart';
import 'package:trading_app/features/notifications/models/app_notification.dart';
import 'package:trading_app/features/notifications/models/notification_preferences.dart';
import 'package:trading_app/features/notifications/models/push_message.dart';
import 'package:trading_app/features/notifications/view_models/notification_test_view_model.dart';
import 'package:trading_app/features/notifications/view_models/notifications_live.dart';
import 'package:trading_app/features/notifications/view_models/notifications_view_model.dart';
import 'package:trading_app/features/notifications/view_models/push_messages.dart';
import 'package:trading_app/features/notifications/view_models/push_permission_view_model.dart';
import 'package:trading_app/features/notifications/views/notification_preferences_screen.dart';
import 'package:trading_app/features/notifications/widgets/push_channel_tile.dart';
import 'package:trading_app/features/notifications/widgets/send_test_button.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/models/user_model.dart';
import 'package:trading_app/providers/locale_provider.dart';

import '../../helpers/fake_alerts.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_chat.dart';
import '../../helpers/fake_notifications.dart';
import '../../helpers/fake_push.dart';
import '../../helpers/fake_realtime.dart';
import '../../helpers/test_app.dart';

Future<void> flush() async {
  for (var i = 0; i < 8; i++) {
    await Future<void>.delayed(Duration.zero);
  }
}

final class _Active extends AppActiveNotifier {
  @override
  bool build() => true;

  void set(bool value) => state = value;
}

/// Records every "mark read" (unread-count calls: inherited `unreadCalls`)
class _InboxSpy extends FakeNotificationsRepository {
  _InboxSpy() : super(clock: () => kTestNow, unread: 2);

  final List<String> markedRead = [];

  @override
  Future<void> setRead(String id, {required bool read}) async {
    if (read) markedRead.add(id);
  }
}

/// A launch of the app in a container (signed in as u1 by default)
final class Launch {
  late ProviderContainer c;
  late FakePushPlatform push;
  late FakePushDeviceRepository devices;
  late FakeConnectivitySource network;
  late StateProvider<AuthState> auth;
  late SharedPreferences prefs;
}

Future<Launch> launch({
  Map<String, Object> prefs = const {},
  FakePushPlatform? push,
  FakePushDeviceRepository? devices,
  NetworkStatus status = NetworkStatus.online,
  bool signedIn = true,
  List<Override> overrides = const [],
}) async {
  SharedPreferences.setMockInitialValues(prefs);
  FlutterSecureStorage.setMockInitialValues({'app_locale': 'en'});
  final l = Launch()
    ..prefs = await SharedPreferences.getInstance()
    ..push = push ?? FakePushPlatform()
    ..devices = devices ?? FakePushDeviceRepository()
    ..network = FakeConnectivitySource(status)
    ..auth = StateProvider<AuthState>(
      (ref) => signedIn ? const SignedIn(UserModel(id: 'u1', email: 'a@b.c')) : const SignedOut(),
    );
  l.c = ProviderContainer(overrides: [
    sharedPreferencesProvider.overrideWithValue(l.prefs),
    connectivityOverride(l.network),
    authStateProvider.overrideWith((ref) => ref.watch(l.auth)),
    pushPlatformProvider.overrideWithValue(l.push),
    pushDeviceRepositoryProvider.overrideWithValue(l.devices),
    appActiveProvider.overrideWith(_Active.new),
    realtimeClientProvider.overrideWithValue(null),
    ...overrides,
  ]);
  addTearDown(l.c.dispose);
  l.c.listen(networkStatusProvider, (_, __) {});
  l.c.listen(pushRegistrationProvider, (_, __) {});
  await flush();
  return l;
}

const _token = 'fcm-token-1';

void main() {
  // ── Secrets: google-services.json never in git ──────────────

  group('secret safety (.gitignore + Gradle)', () {
    test('.gitignore lists google-services.json and the other Firebase / signing secrets', () {
      final lines = File('.gitignore').readAsLinesSync().map((l) => l.trim()).toSet();
      for (final pattern in [
        'android/app/google-services.json',
        'ios/Runner/GoogleService-Info.plist',
        'android/key.properties',
        '*.keystore',
        '*.jks',
        '*adminsdk*.json',
      ]) {
        expect(lines, contains(pattern), reason: pattern);
      }
    });

    test('Gradle applies the google-services plugin; the manifest names the channel "signals" and asks POST_NOTIFICATIONS', () {
      expect(File('android/settings.gradle.kts').readAsStringSync(), contains('id("com.google.gms.google-services") version'));
      expect(File('android/app/build.gradle.kts').readAsStringSync(), contains('id("com.google.gms.google-services")'));
      final manifest = File('android/app/src/main/AndroidManifest.xml').readAsStringSync();
      expect(manifest, contains('android.permission.POST_NOTIFICATIONS'));
      expect(manifest, contains('default_notification_channel_id'));
      expect(manifest, contains('android:value="$kPushChannelId"'));
      expect(kPushChannelId, 'signals');
    });

    test('no source file under lib/ logs a token or reads google-services.json', () {
      for (final f in Directory('lib').listSync(recursive: true).whereType<File>().where((f) => f.path.endsWith('.dart'))) {
        final text = f.readAsStringSync();
        expect(text, isNot(contains('google-services.json\')')), reason: f.path);
        expect(RegExp(r'debugPrint\([^)]*\$token').hasMatch(text), isFalse, reason: f.path);
      }
    });
  });

  // ── Payload ─────────────────────────────────────────────────

  group('payload parsing (docs/notifications.md § Push)', () {
    test('fromRemote keeps non-empty strings only; ids, type and screen read from data', () {
      final m = PushMessage.fromRemote(
        messageId: 'm1',
        title: 'T',
        data: const {'notification_id': 'n1', 'type': 'signal', 'screen': 'signal', 'signal_id': 's1', 'count': 3, 'x': '  '},
      );
      expect(m.data, {'notification_id': 'n1', 'type': 'signal', 'screen': 'signal', 'signal_id': 's1'});
      expect(m.notificationId, 'n1');
      expect(m.type, 'signal');
      expect(m.screen, 'signal');
      expect(m.dedupeKey, 'n1');
      expect(m.pushOnly, isFalse);
    });

    test('a digest (no stored notification) is push-only; its dedupe key is the FCM message id', () {
      final digest = pushOf({'type': 'digest', 'screen': 'notifications', 'count': '3'}, messageId: 'fcm-9');
      expect(digest.pushOnly, isTrue);
      expect(digest.dedupeKey, 'fcm:fcm-9');
      expect(pushOf({'type': 'system'}).pushOnly, isTrue, reason: 'no notification_id');
      expect(pushOf({'type': 'system'}).dedupeKey, isNull);
    });

    test('every documented screen maps to the inbox rule', () {
      final cases = <Map<String, String>, NotificationTarget>{
        {'notification_id': 'n', 'type': 'ai_setup', 'screen': 'ai_setup', 'setup_id': 'st1', 'state': 'ARMED', 'instrument_id': 'g'}:
            const AiSetupTarget('st1'),
        {'notification_id': 'n', 'type': 'chat_message', 'screen': 'chat', 'conversation_id': 'c1'}: const ChatTarget('c1'),
        {'notification_id': 'n', 'type': 'price_alert', 'screen': 'price_alert', 'alert_id': 'a1', 'instrument_id': 'g'}:
            const GoldTarget(),
        // MOBILE-07: إشارة استراتيجية مفعّلة → «إشارات استراتيجياتي»
        {'notification_id': 'n', 'type': 'signal', 'screen': 'signal', 'signal_id': 's'}: const StrategySignalTarget('s'),
        {'notification_id': 'n', 'type': 'backtest_completed', 'screen': 'backtest', 'backtest_id': 'b'}: const InboxTarget(),
        {'notification_id': 'n', 'type': 'security', 'screen': 'security'}: const InboxTarget(),
        {'notification_id': 'n', 'type': 'system', 'screen': 'notifications'}: const InboxTarget(),
        {'type': 'digest', 'screen': 'notifications', 'count': '4'}: const InboxTarget(),
        {'notification_id': 'n', 'type': 'new_post', 'screen': 'post', 'post_id': 'p'}: const InboxTarget(),
        {'notification_id': 'n', 'type': 'comment_reply', 'screen': 'post', 'post_id': 'p', 'comment_id': 'c'}:
            const InboxTarget(),
        {'notification_id': 'n', 'type': 'subscription_started', 'screen': 'subscription', 'subscription_id': 's'}:
            const InboxTarget(),
        {'notification_id': 'n', 'type': 'new_subscriber', 'screen': 'earnings', 'subscription_id': 's'}:
            const InboxTarget(),
      };
      for (final MapEntry(key: data, value: target) in cases.entries) {
        expect(pushTarget(pushOf(data)), target, reason: data['screen']);
      }
    });

    test('unknown type / screen → the inbox; missing ids → the inbox; no screen → by type', () {
      expect(pushTarget(pushOf({'notification_id': 'n', 'type': 'brand_new', 'screen': 'somewhere'})), const InboxTarget());
      expect(pushTarget(pushOf({'notification_id': 'n'})), const InboxTarget());
      expect(pushTarget(pushOf({'notification_id': 'n', 'screen': 'ai_setup'})), const InboxTarget());
      expect(pushTarget(pushOf({'notification_id': 'n', 'screen': 'chat'})), const InboxTarget());
      expect(pushTarget(pushOf({'notification_id': 'n', 'type': 'ai_setup', 'setup_id': 'x'})), const AiSetupTarget('x'));
      expect(pushTarget(pushOf({'notification_id': 'n', 'type': 'price_alert'})), const GoldTarget());
    });

    test('the inbox row rule is the same function (chat, setup, price alert, gold symbol, other)', () {
      expect(notificationTarget(type: 'chat_message', conversationId: 'c'), const ChatTarget('c'));
      expect(notificationTarget(type: 'chat_message'), const InboxTarget());
      expect(notificationTarget(type: 'ai_setup', setupId: 's'), const AiSetupTarget('s'));
      expect(notificationTarget(type: 'ai_setup', goldSymbol: true), const GoldTarget());
      expect(notificationTarget(type: 'price_alert'), const InboxTarget(), reason: 'inbox: outside the catalog = nothing');
      expect(notificationTarget(type: 'price_alert', goldSymbol: true), const GoldTarget());
      expect(notificationTarget(type: 'system', goldSymbol: true), const GoldTarget());
      expect(notificationTarget(type: 'system'), const InboxTarget());
    });

    test('RecentIds keeps the newest ids only', () {
      final ids = RecentIds(2);
      expect(ids.add('a'), isTrue);
      expect(ids.add('a'), isFalse);
      ids
        ..add('b')
        ..add('c');
      expect(ids.contains('a'), isFalse);
      expect(ids.contains('c'), isTrue);
      expect(ids.add(null), isFalse);
    });
  });

  // ── Device repository ───────────────────────────────────────

  group('ApiPushDeviceRepository (POST / DELETE /me/devices)', () {
    test('register sends exactly {token, platform, app_version, locale} and returns the device id', () async {
      final adapter = FakeApiAdapter((o) => const FakeReply(201, {
            'id': 'dev-7',
            'platform': 'android',
            'token_suffix': 'n-1',
            'app_version': '1.0.0',
            'locale': 'ar',
            'last_seen_at': '2026-12-14T10:00:00Z',
            'created_at': '2026-12-14T10:00:00Z',
          }));
      final repo = ApiPushDeviceRepository(fakeApiClient(adapter));
      final id = await repo.register(
        const PushDeviceRegistration(token: _token, platform: 'android', appVersion: '1.0.0', locale: 'ar'),
      );
      expect(id, 'dev-7');
      final request = adapter.to('/me/devices').single;
      expect(request.method, 'POST');
      expect(request.data, {'token': _token, 'platform': 'android', 'app_version': '1.0.0', 'locale': 'ar'});
    });

    test('a 200 for a known token is the same; a body without id is an error', () async {
      final repo = ApiPushDeviceRepository(fakeApiClient(FakeApiAdapter((o) => const FakeReply(200, {'id': 'dev-1'}))));
      expect(
        await repo.register(const PushDeviceRegistration(token: _token, platform: 'android', appVersion: '1', locale: 'en')),
        'dev-1',
      );
      final bad = ApiPushDeviceRepository(fakeApiClient(FakeApiAdapter((o) => const FakeReply(201, {'platform': 'android'}))));
      await expectLater(
        bad.register(const PushDeviceRegistration(token: _token, platform: 'android', appVersion: '1', locale: 'en')),
        throwsA(isA<ApiException>()),
      );
    });

    test('unregister = DELETE /me/devices/{id}; 404 counts as done; 500 is an error', () async {
      var status = 204;
      final adapter = FakeApiAdapter((o) => FakeReply(status, status == 204 ? null : {'detail': 'x'}));
      final repo = ApiPushDeviceRepository(fakeApiClient(adapter));
      await repo.unregister('dev-7');
      expect(adapter.requests.single.method, 'DELETE');
      expect(adapter.requests.single.uri.path, endsWith('/me/devices/dev-7'));
      status = 404;
      await repo.unregister('dev-7');
      status = 500;
      await expectLater(repo.unregister('dev-7'), throwsA(isA<ApiException>()));
    });

    test('the registration never prints its token', () {
      const r = PushDeviceRegistration(token: _token, platform: 'android', appVersion: '1.0.0', locale: 'en');
      expect(r.toString(), isNot(contains(_token)));
    });
  });

  // ── Registration ────────────────────────────────────────────

  group('device registration (sign-in, every launch, token refresh, offline, sign-out)', () {
    test('signed in + allowed: one POST with the exact body; the device id is kept for sign-out', () async {
      final l = await launch();
      expect(l.devices.registered, [
        const PushDeviceRegistration(token: _token, platform: 'android', appVersion: AppInfo.version, locale: 'en'),
      ]);
      expect(l.devices.registered.single.toJson(), {
        'token': _token,
        'platform': 'android',
        'app_version': AppInfo.version,
        'locale': 'en',
      });
      expect(l.c.read(pushRegistrationProvider), PushRegistration.registered);
      expect(l.prefs.getString(PushRegistrationController.deviceIdKey), 'device-1');
      expect(l.prefs.getString(PushRegistrationController.deviceOwnerKey), 'u1');
    });

    test('every launch registers again (idempotent on the server); the same launch does not repeat', () async {
      final first = await launch();
      await first.c.read(pushRegistrationProvider.notifier).sync();
      expect(first.devices.registered, hasLength(1));
      final devices = FakePushDeviceRepository();
      await launch(prefs: {PushRegistrationController.deviceIdKey: 'device-1'}, devices: devices);
      expect(devices.registered, hasLength(1), reason: 'next launch');
    });

    test('sign-in registers (signed out → nothing; signing in → one POST)', () async {
      final l = await launch(signedIn: false);
      expect(l.devices.registered, isEmpty);
      expect(l.c.read(pushRegistrationProvider), PushRegistration.off);
      l.c.read(l.auth.notifier).state = const SignedIn(UserModel(id: 'u2', email: 'b@c.d'));
      await flush();
      expect(l.devices.registered, hasLength(1));
      expect(l.prefs.getString(PushRegistrationController.deviceOwnerKey), 'u2');
    });

    test('onTokenRefresh registers the new token at once', () async {
      final l = await launch();
      l.push.rotate('fcm-token-2');
      await flush();
      expect(l.devices.registered.map((r) => r.token), [_token, 'fcm-token-2']);
    });

    test('a language change re-registers with the new locale', () async {
      final l = await launch();
      await l.c.read(localeProvider.notifier).setLocale(const Locale('ar'));
      await flush();
      expect(l.devices.registered.last.locale, 'ar');
      expect(l.devices.registered.last.token, _token);
    });

    test('offline: no request, one attempt when back online; a failure waits for the next reconnect', () async {
      final l = await launch(status: NetworkStatus.offline);
      expect(l.devices.registered, isEmpty);
      expect(l.c.read(pushRegistrationProvider), PushRegistration.pending);
      l.devices.failNext = const ApiException(ApiErrorKind.server, statusCode: 503);
      l.network.emit(NetworkStatus.online);
      await flush();
      expect(l.devices.registered, hasLength(1));
      expect(l.c.read(pushRegistrationProvider), PushRegistration.pending);
      await flush();
      expect(l.devices.registered, hasLength(1), reason: 'no retry loop');
      l.network
        ..emit(NetworkStatus.offline)
        ..emit(NetworkStatus.online);
      await flush();
      expect(l.devices.registered, hasLength(2));
      expect(l.c.read(pushRegistrationProvider), PushRegistration.registered);
      l.network
        ..emit(NetworkStatus.offline)
        ..emit(NetworkStatus.online);
      await flush();
      expect(l.devices.registered, hasLength(2), reason: 'registered: a reconnect sends nothing');
    });

    test('not allowed / not asked / no Firebase: no registration; allowed later (resume) → registers', () async {
      final push = FakePushPlatform(allowed: false);
      final l = await launch(push: push);
      expect(l.devices.registered, isEmpty);
      expect(l.c.read(pushRegistrationProvider), PushRegistration.off);
      push.allowed = true; // turned on in the phone's Settings
      final active = l.c.read(appActiveProvider.notifier) as _Active;
      active.set(false);
      await flush();
      active.set(true);
      await flush();
      expect(l.devices.registered, hasLength(1));

      final none = await launch(push: FakePushPlatform(isAvailable: false));
      expect(none.devices.registered, isEmpty);
      expect(none.c.read(pushRegistrationProvider), PushRegistration.off);
    });

    test('a failure is logged by kind only (never the token)', () async {
      final logs = <String>[];
      final original = debugPrint;
      debugPrint = (String? message, {int? wrapWidth}) => logs.add(message ?? '');
      addTearDown(() => debugPrint = original);
      final devices = FakePushDeviceRepository()..failNext = const ApiException(ApiErrorKind.validation, statusCode: 422);
      await launch(devices: devices);
      expect(logs.join('\n'), contains('Push: device registration failed (validation)'));
      expect(logs.join('\n'), isNot(contains(_token)));
    });

    test('log out: DELETE /me/devices/{id} first, then any sign-out drops the FCM token', () async {
      final l = await launch();
      l.c.listen(pushSignOutGuardProvider, (_, __) {});
      await l.c.read(pushRegistrationProvider.notifier).unregister();
      expect(l.devices.unregistered, ['device-1']);
      expect(l.prefs.getString(PushRegistrationController.deviceIdKey), isNull);
      l.c.read(l.auth.notifier).state = const SignedOut();
      await flush();
      expect(l.push.deletes, 1);
      expect(l.c.read(pushRegistrationProvider), PushRegistration.off);
    });

    test('session ended by the server (no DELETE possible): the token is dropped and the stored id cleared', () async {
      final l = await launch();
      l.c.listen(pushSignOutGuardProvider, (_, __) {});
      l.c.read(l.auth.notifier).state = const SignedOut();
      await flush();
      expect(l.devices.unregistered, isEmpty);
      expect(l.push.deletes, 1);
      expect(l.prefs.getString(PushRegistrationController.deviceIdKey), isNull);
    });

    test('log out offline or after a failed DELETE: sign-out still goes on (no throw)', () async {
      final offline = await launch();
      offline.network.emit(NetworkStatus.offline);
      await flush();
      await offline.c.read(pushRegistrationProvider.notifier).unregister();
      expect(offline.devices.unregistered, isEmpty);

      final failing = await launch();
      failing.devices.unregisterError = const ApiException(ApiErrorKind.server, statusCode: 500);
      await failing.c.read(pushRegistrationProvider.notifier).unregister();
      expect(failing.devices.unregistered, ['device-1']);
    });
  });

  // ── Permission ──────────────────────────────────────────────

  group('permission (asked once after sign-in, explained first, no nagging)', () {
    Future<Launch> perm({bool allowed = false, bool answer = true, Map<String, Object> prefs = const {}}) =>
        launch(push: FakePushPlatform(allowed: allowed, answer: answer), prefs: prefs);

    test('status: allowed → granted; not allowed + never asked → notAsked; asked → denied; no Firebase → unavailable', () async {
      expect(await (await perm(allowed: true)).c.read(pushPermissionProvider.future), PushPermission.granted);
      expect(await (await perm()).c.read(pushPermissionProvider.future), PushPermission.notAsked);
      expect(
        await (await perm(prefs: {PlatformNotificationPermissionService.askedKey: true})).c.read(pushPermissionProvider.future),
        PushPermission.denied,
      );
      final none = await launch(push: FakePushPlatform(isAvailable: false));
      expect(await none.c.read(pushPermissionProvider.future), PushPermission.unavailable);
    });

    test('after sign-in: explanation first → Continue → system asks once → granted; never again', () async {
      final l = await perm();
      var explained = 0;
      final result = await l.c.read(pushPermissionProvider.notifier).askAfterSignIn(explain: () async {
        explained++;
        return true;
      });
      expect(result, PushPermission.granted);
      expect(explained, 1);
      expect(l.push.requests, 1);
      await flush();
      expect(l.devices.registered, hasLength(1), reason: 'registers once allowed');
      expect(await l.c.read(pushPermissionProvider.notifier).askAfterSignIn(explain: () async => throw StateError('no')), isNull);
    });

    test('"Not now": no system prompt and no automatic ask again (next launch too)', () async {
      final l = await perm();
      await l.c.read(pushPermissionProvider.notifier).askAfterSignIn(explain: () async => false);
      expect(l.push.requests, 0);
      expect(l.prefs.getBool(PushPermissionViewModel.promptDoneKey), isTrue);
      final next = await perm(prefs: {PushPermissionViewModel.promptDoneKey: true});
      expect(await next.c.read(pushPermissionProvider.notifier).askAfterSignIn(explain: () async => throw StateError('no')), isNull);
      expect(next.push.requests, 0);
    });

    test('denied: Allow from preferences asks nothing (Open settings instead); Android 9 allowed: no sheet, no prompt', () async {
      final denied = await perm(answer: false);
      expect(await denied.c.read(pushPermissionProvider.notifier).askAfterSignIn(explain: () async => true), PushPermission.denied);
      expect(await denied.c.read(pushPermissionProvider.notifier).allow(explain: () async => true), isNull);
      expect(denied.push.requests, 1);
      expect(await denied.c.read(pushPermissionProvider.notifier).openSettings(), isTrue);
      expect(denied.push.settingsOpened, 1);

      final android9 = await perm(allowed: true);
      expect(await android9.c.read(pushPermissionProvider.notifier).askAfterSignIn(explain: () async => throw StateError('no')), isNull);
      expect(android9.push.requests, 0);
    });

    test('a double tap on Allow asks the system once', () async {
      final l = await perm();
      final vm = l.c.read(pushPermissionProvider.notifier);
      final results = await Future.wait([vm.allow(explain: () async => true), vm.allow(explain: () async => true)]);
      expect(results.whereType<PushPermission>(), hasLength(1));
      expect(l.push.requests, 1);
    });
  });

  // ── Foreground vs the WebSocket ─────────────────────────────

  group('foreground: no second notification for what the WebSocket delivers', () {
    late _InboxSpy inbox;

    Future<Launch> fg() async {
      inbox = _InboxSpy();
      final l = await launch(overrides: [notificationsRepositoryProvider.overrideWithValue(inbox)]);
      l.c.listen(pushForegroundProvider, (_, __) {});
      l.c.listen(notificationsViewModelProvider, (_, __) {});
      await l.c.read(notificationsViewModelProvider.future);
      await flush();
      inbox.unreadCalls = 0;
      return l;
    }

    test('already delivered on the WebSocket (same notification id) → nothing at all', () async {
      final l = await fg();
      l.c.read(liveNotificationIdsProvider).add('n-1');
      l.push.receive(pushOf({'notification_id': 'n-1', 'type': 'price_alert', 'screen': 'price_alert'}));
      await flush();
      expect(l.c.read(pushForegroundProvider), isNull);
      expect(inbox.unreadCalls, 0);
    });

    test('not on the socket yet and the socket is down → the bell count once, no in-app message', () async {
      final l = await fg();
      final m = pushOf({'notification_id': 'n-2', 'type': 'signal', 'screen': 'signal'});
      l.push
        ..receive(m)
        ..receive(m);
      await flush();
      expect(l.c.read(pushForegroundProvider), isNull);
      expect(inbox.unreadCalls, 1, reason: 'deduped by notification id');
    });

    test('a digest (never on the socket) → one in-app message with its target; the same message twice → once', () async {
      final l = await fg();
      final digest = pushOf({'type': 'digest', 'screen': 'notifications', 'count': '3'}, title: '3 notifications', messageId: 'd1');
      l.push.receive(digest);
      await flush();
      final shown = l.c.read(pushForegroundProvider);
      expect(shown, isA<PushNotice>());
      expect((shown! as PushNotice).title, '3 notifications');
      expect((shown as PushNotice).target, const InboxTarget());
      l.c.read(pushForegroundProvider.notifier).shown();
      l.push.receive(digest);
      await flush();
      expect(l.c.read(pushForegroundProvider), isNull);
      l.push.receive(pushOf({'type': 'digest'}, title: ' ', messageId: 'd2'));
      await flush();
      expect(l.c.read(pushForegroundProvider), isNull, reason: 'nothing to show without a title');
    });

    test('"Send test" for push: the test push arriving in the foreground confirms once (2 min window, system type)', () async {
      final l = await fg();
      final vm = l.c.read(pushForegroundProvider.notifier);
      final sent = DateTime.utc(2026, 12, 14, 10);
      vm.expectTestPush(sent);
      vm.handle(pushOf({'notification_id': 'p1', 'type': 'price_alert'}), now: sent.add(const Duration(seconds: 2)));
      expect(l.c.read(pushForegroundProvider), isNull);
      vm.handle(pushOf({'notification_id': 't1', 'type': 'system', 'screen': 'notifications'}), now: sent.add(const Duration(seconds: 3)));
      expect(l.c.read(pushForegroundProvider), isA<PushTestArrived>());
      vm.shown();
      vm.handle(pushOf({'notification_id': 't2', 'type': 'system'}), now: sent.add(const Duration(seconds: 4)));
      expect(l.c.read(pushForegroundProvider), isNull, reason: 'once');
      vm.expectTestPush(sent);
      vm.handle(pushOf({'notification_id': 't3', 'type': 'system'}), now: sent.add(const Duration(minutes: 3)));
      expect(l.c.read(pushForegroundProvider), isNull, reason: 'outside the window');
    });

    test('Send test (push) arms the confirmation (a foreground system push then confirms)', () async {
      final server = FakeNotificationServer(channels: channelsJson(pushOn: true));
      final l = await launch(overrides: [
        notificationTestRepositoryProvider.overrideWithValue(FakeNotificationTestRepository(server)),
      ]);
      l.c.listen(pushForegroundProvider, (_, __) {});
      l.c.listen(notificationTestProvider, (_, __) {});
      final outcome = await l.c.read(notificationTestProvider.notifier).send(NotificationChannel.push);
      expect(outcome, isA<NotificationTestSent>());
      l.c.read(pushForegroundProvider.notifier).handle(pushOf({'notification_id': 'x', 'type': 'system'}));
      expect(l.c.read(pushForegroundProvider), isA<PushTestArrived>());
    });

    test('the live WebSocket frame records its id, so the same push afterwards adds nothing', () async {
      SharedPreferences.setMockInitialValues({});
      FlutterSecureStorage.setMockInitialValues({'auth_token': 'access-1', 'auth_refresh_token': 'r1', 'app_locale': 'en'});
      final prefs = await SharedPreferences.getInstance();
      final timers = FakeRealtimeTimers();
      final connector = FakeRealtimeConnector(timers: timers);
      final spy = _InboxSpy();
      final push = FakePushPlatform();
      final c = ProviderContainer(overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        connectivityOverride(),
        apiConfigProvider.overrideWithValue(const ApiConfig(baseUrl: kTestApiBaseUrl)),
        authStateProvider.overrideWithValue(const SignedIn(UserModel(id: 'u1', email: 'a@b.c'))),
        realtimeConnectorProvider.overrideWithValue(connector.call),
        realtimeTimersProvider.overrideWithValue(timers),
        appActiveProvider.overrideWith(_Active.new),
        notificationsRepositoryProvider.overrideWithValue(spy),
        alertsRepositoryProvider.overrideWithValue(FakeAlertsRepository()),
        pushPlatformProvider.overrideWithValue(push),
        pushDeviceRepositoryProvider.overrideWithValue(FakePushDeviceRepository()),
      ]);
      addTearDown(c.dispose);
      c.listen(networkStatusProvider, (_, __) {});
      c.listen(notificationsLiveProvider, (_, __) {});
      c.listen(pushForegroundProvider, (_, __) {});
      c.listen(notificationsViewModelProvider, (_, __) {});
      await flushRealtime();
      await c.read(notificationsViewModelProvider.future);
      await flushRealtime();
      connector.last.push({
        'type': 'notification',
        'topic': 'user:u1',
        'notification': notificationJson(id: 'live-9', title: 'Gold crossed 2400', createdAt: kTestNow.toUtc()),
      });
      await flushRealtime();
      expect(c.read(liveNotificationIdsProvider).contains('live-9'), isTrue);
      spy.unreadCalls = 0;
      push.receive(pushOf({'notification_id': 'live-9', 'type': 'price_alert', 'screen': 'price_alert'}));
      await flushRealtime();
      expect(c.read(pushForegroundProvider), isNull);
      expect(spy.unreadCalls, 0);
      expect(c.read(notificationsViewModelProvider).requireValue.where((n) => n.id == 'live-9'), hasLength(1));
    });
  });

  // ── Taps ────────────────────────────────────────────────────

  group('tap routing (background + terminated, same screens as the inbox)', () {
    late FakePushPlatform push;
    late _InboxSpy inbox;

    Future<void> pumpApp(
      WidgetTester tester, {
      String route = AppRoutes.home,
      bool? signedIn = true,
      PushMessage? initial,
      List<Override> overrides = const [],
    }) async {
      usePhoneSize(tester);
      push = FakePushPlatform()..initial = initial;
      inbox = _InboxSpy();
      await tester.pumpWidget(await testScope(
        TestApp(initialRoute: route),
        signedIn: signedIn,
        overrides: [
          pushPlatformProvider.overrideWithValue(push),
          notificationsRepositoryProvider.overrideWithValue(inbox),
          ...overrides,
        ],
      ));
      await tester.pumpAndSettle();
    }

    String path(WidgetTester tester) => testRouter(tester).state.uri.path;

    testWidgets('terminated: getInitialMessage (price alert) → Home, marked read', (tester) async {
      await pumpApp(
        tester,
        route: AppRoutes.profile,
        initial: pushOf({'notification_id': 'n-5', 'type': 'price_alert', 'screen': 'price_alert', 'alert_id': 'a'}),
      );
      expect(path(tester), AppRoutes.home);
      expect(inbox.markedRead, ['n-5']);
    });

    testWidgets('background: onMessageOpenedApp (AI setup) → the setup detail', (tester) async {
      await pumpApp(tester);
      push.tap(pushOf({'notification_id': 'n-6', 'type': 'ai_setup', 'screen': 'ai_setup', 'setup_id': 'setup-1', 'state': 'ARMED'}));
      await tester.pumpAndSettle();
      expect(path(tester), AppRoutes.aiSetup('setup-1', tab: ShellTab.home));
      expect(inbox.markedRead, ['n-6']);
    });

    testWidgets('expert chat → the conversation (still yours); not yours → the inbox', (tester) async {
      final chat = FakeChatServer()..addConversation(fakeConversationRow(id: 'conv-1', expertId: 'expert-1'));
      await pumpApp(tester, overrides: [expertChatRepositoryProvider.overrideWithValue(chat)]);
      push.tap(pushOf({'notification_id': 'n-7', 'type': 'chat_message', 'screen': 'chat', 'conversation_id': 'conv-1'}));
      await tester.pumpAndSettle();
      expect(path(tester), AppRoutes.conversation('conv-1'));

      testRouter(tester).go(AppRoutes.home);
      await tester.pumpAndSettle();
      push.tap(pushOf({'notification_id': 'n-8', 'type': 'chat_message', 'screen': 'chat', 'conversation_id': 'gone'}));
      await tester.pumpAndSettle();
      expect(path(tester), AppRoutes.notifications);
    });

    testWidgets('unknown type, and types without a screen in the app → the inbox', (tester) async {
      await pumpApp(tester, route: AppRoutes.community);
      push.tap(pushOf({'notification_id': 'n-9', 'type': 'brand_new', 'screen': 'mystery'}));
      await tester.pumpAndSettle();
      expect(path(tester), AppRoutes.notifications);
      testRouter(tester).go(AppRoutes.profile);
      await tester.pumpAndSettle();
      push.tap(pushOf({'type': 'digest', 'screen': 'notifications', 'count': '2'}, messageId: 'dg'));
      await tester.pumpAndSettle();
      expect(path(tester), AppRoutes.notifications);
      expect(inbox.markedRead, ['n-9'], reason: 'a digest has no inbox row');
    });

    testWidgets('the same notification from getInitialMessage and onMessageOpenedApp opens once', (tester) async {
      final m = pushOf({'notification_id': 'n-10', 'type': 'system', 'screen': 'notifications'});
      await pumpApp(tester, route: AppRoutes.profile, initial: m);
      expect(path(tester), AppRoutes.notifications);
      testRouter(tester).go(AppRoutes.profile);
      await tester.pumpAndSettle();
      push.tap(m);
      await tester.pumpAndSettle();
      expect(path(tester), AppRoutes.profile);
      expect(inbox.markedRead, ['n-10']);
    });

    testWidgets('signed out: a tapped push opens nothing (stays on Welcome)', (tester) async {
      await pumpApp(
        tester,
        route: AppRoutes.welcome,
        signedIn: false,
        initial: pushOf({'notification_id': 'n-11', 'type': 'price_alert', 'screen': 'price_alert'}),
      );
      expect(path(tester), AppRoutes.welcome);
      expect(inbox.markedRead, isEmpty);
    });
  });

  // ── In-app messages + the ask after sign-in ────────────────

  group('in the shell: the ask after sign-in and foreground messages', () {
    testWidgets('signed in, not asked yet: "Why we ask" once ("Get alerts and AI setups…"); Continue → system prompt', (tester) async {
      usePhoneSize(tester);
      final push = FakePushPlatform(allowed: false);
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.home),
        overrides: [pushPlatformProvider.overrideWithValue(push)],
      ));
      await tester.pumpAndSettle();
      expect(find.byType(PushExplanationSheet), findsOneWidget);
      expect(find.text('Get alerts and AI setups even when the app is closed.'), findsOneWidget);
      await tester.tap(find.text('Continue'));
      await tester.pumpAndSettle();
      expect(push.requests, 1);
      expect(find.byType(PushExplanationSheet), findsNothing);
    });

    testWidgets('"Not now" closes it and it never comes back on the next launch', (tester) async {
      usePhoneSize(tester);
      final push = FakePushPlatform(allowed: false);
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.home),
        overrides: [pushPlatformProvider.overrideWithValue(push)],
      ));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Not now'));
      await tester.pumpAndSettle();
      expect(push.requests, 0);
      await tester.pumpWidget(const SizedBox());
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.home),
        prefs: {PushPermissionViewModel.promptDoneKey: true},
        overrides: [pushPlatformProvider.overrideWithValue(FakePushPlatform(allowed: false))],
      ));
      await tester.pumpAndSettle();
      expect(find.byType(PushExplanationSheet), findsNothing);
    });

    testWidgets('the Android channel "signals" is created with the app language (EN, then AR)', (tester) async {
      usePhoneSize(tester);
      final push = FakePushPlatform();
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.home),
        overrides: [pushPlatformProvider.overrideWithValue(push)],
      ));
      await tester.pumpAndSettle();
      expect(push.channels, [('Alerts and AI setups', 'Price alerts, AI setups, messages and account notices.')]);
      final container = ProviderScope.containerOf(tester.element(find.byType(Scaffold).first));
      await container.read(localeProvider.notifier).setLocale(const Locale('ar'));
      await tester.pumpAndSettle();
      expect(push.channels.last.$1, 'التنبيهات وفرص الذكاء الاصطناعي');
    });

    testWidgets('a foreground digest shows one SnackBar; "Open" → the inbox', (tester) async {
      usePhoneSize(tester);
      final push = FakePushPlatform();
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.profile),
        overrides: [pushPlatformProvider.overrideWithValue(push)],
      ));
      await tester.pumpAndSettle();
      push.receive(pushOf({'type': 'digest', 'screen': 'notifications', 'count': '3'}, title: '3 notifications', body: null, messageId: 'd'));
      await tester.pumpAndSettle();
      expect(find.text('3 notifications'), findsOneWidget);
      await tester.tap(find.text('Open'));
      await tester.pumpAndSettle();
      expect(testRouter(tester).state.uri.path, AppRoutes.notifications);
    });

    testWidgets('a foreground push for a stored notification shows nothing extra', (tester) async {
      usePhoneSize(tester);
      final push = FakePushPlatform();
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.profile),
        overrides: [pushPlatformProvider.overrideWithValue(push)],
      ));
      await tester.pumpAndSettle();
      push.receive(pushOf({'notification_id': 'n-1', 'type': 'price_alert', 'screen': 'price_alert'}, title: 'Gold crossed'));
      await tester.pumpAndSettle();
      expect(find.byType(SnackBar), findsNothing);
      expect(find.text('Gold crossed'), findsNothing);
    });
  });

  // ── Notification preferences ────────────────────────────────

  group('Notification preferences: the Push channel', () {
    late FakeNotificationServer server;
    late FakeNotificationTestRepository tests;
    late FakePushPlatform push;

    Future<void> pumpPrefs(
      WidgetTester tester, {
      bool pushOn = true,
      bool allowed = true,
      bool asked = false,
      String locale = 'en',
      bool dark = false,
    }) async {
      usePhoneSize(tester, height: 2400);
      server = FakeNotificationServer(language: locale, channels: channelsJson(pushOn: pushOn, devices: 1));
      tests = FakeNotificationTestRepository(server);
      push = FakePushPlatform(allowed: allowed, answer: true);
      await tester.pumpWidget(await testScope(
        const TestApp(home: NotificationPreferencesScreen()),
        locale: locale,
        prefs: {
          PushPermissionViewModel.promptDoneKey: true,
          if (asked) PlatformNotificationPermissionService.askedKey: true,
          if (dark) themeModeStorageKey: 'dark',
        },
        overrides: [
          ...notificationServerOverrides(server),
          notificationTestRepositoryProvider.overrideWithValue(tests),
          pushPlatformProvider.overrideWithValue(push),
        ],
      ));
      await tester.pumpAndSettle();
    }

    testWidgets('push not enabled on the server: no Push row and no Push switches', (tester) async {
      await pumpPrefs(tester, pushOn: false);
      expect(find.byType(PushChannelTile), findsNothing);
      expect(find.text('Push'), findsNothing);
    });

    testWidgets('enabled + allowed: Push row "On this phone" + Send test, and a Push switch per kind', (tester) async {
      await pumpPrefs(tester);
      expect(find.byType(PushChannelTile), findsOneWidget);
      expect(find.text('On this phone'), findsOneWidget);
      expect(find.descendant(of: find.byType(PushChannelTile), matching: find.byType(SendTestButton)), findsOneWidget);
      // 3 kinds × (push, email, telegram)
      expect(find.widgetWithText(SettingsSwitchTile, 'Push'), findsNWidgets(NotificationKind.values.length));
    });

    testWidgets('a Push switch writes matrix.*.push', (tester) async {
      await pumpPrefs(tester);
      final before = server.writes.length;
      final first = find.widgetWithText(SettingsSwitchTile, 'Push').first;
      final wasOn = tester.widget<SettingsSwitchTile>(first).value;
      await tester.tap(first);
      await tester.pump(const Duration(milliseconds: 700));
      await tester.pumpAndSettle();
      expect(server.writes.length, greaterThan(before));
      final matrix = server.writes.last['matrix']! as Map;
      expect(matrix.values.whereType<Map>().any((m) => m['push'] == !wasOn), isTrue);
    });

    testWidgets('Send test (push) posts {"channel": "push"} and says so (EN)', (tester) async {
      await pumpPrefs(tester);
      await tester.tap(find.descendant(of: find.byType(PushChannelTile), matching: find.byType(SendTestButton)));
      await tester.pumpAndSettle();
      expect(tests.sent, [NotificationChannel.push]);
      expect(find.text('Test sent. It appears on this phone in a moment.'), findsOneWidget);
      await tester.pump(kNotificationTestCooldown);
    });

    testWidgets('Send test (push) in Arabic: label + message', (tester) async {
      await pumpPrefs(tester, locale: 'ar');
      final button = find.descendant(of: find.byType(PushChannelTile), matching: find.byType(SendTestButton));
      expect(tester.getSemantics(button), matchesSemantics(label: 'إرسال إشعار تجريبي إلى هذا الهاتف', isButton: true, isEnabled: true, hasEnabledState: true, hasTapAction: true));
      await tester.tap(button);
      await tester.pumpAndSettle();
      expect(find.text('أُرسلت التجربة. ستظهر على هذا الهاتف بعد لحظات.'), findsOneWidget);
      await tester.pump(kNotificationTestCooldown);
    });

    testWidgets('not asked yet: "Allow" → Why we ask → Continue → allowed → Send test appears', (tester) async {
      await pumpPrefs(tester, allowed: false);
      expect(find.text('Allow notifications to get them on this phone.'), findsOneWidget);
      expect(find.byType(SendTestButton), findsNWidgets(1), reason: 'email only');
      await tester.tap(find.text('Allow'));
      await tester.pumpAndSettle();
      expect(find.byType(PushExplanationSheet), findsOneWidget);
      await tester.tap(find.text('Continue'));
      await tester.pumpAndSettle();
      expect(push.requests, 1);
      expect(find.text('On this phone'), findsOneWidget);
      expect(find.descendant(of: find.byType(PushChannelTile), matching: find.byType(SendTestButton)), findsOneWidget);
    });

    testWidgets('denied: one-line hint + "Open settings" (no prompt); settings fail → one message', (tester) async {
      await pumpPrefs(tester, allowed: false, asked: true);
      expect(find.text('Notifications are off for this app on this phone.'), findsOneWidget);
      expect(find.text('Allow'), findsNothing);
      await tester.tap(find.text('Open settings'));
      await tester.pumpAndSettle();
      expect(push.settingsOpened, 1);
      expect(push.requests, 0);
      expect(find.byType(SnackBar), findsNothing);
      push.settingsOpen = false;
      await tester.tap(find.text('Open settings'));
      await tester.pumpAndSettle();
      expect(find.text('Couldn’t open Settings. Turn on notifications for this app in your phone’s Settings.'), findsOneWidget);
    });

    testWidgets('back from the phone settings with notifications on → the row updates by itself', (tester) async {
      await pumpPrefs(tester, allowed: false, asked: true);
      push.allowed = true;
      final container = ProviderScope.containerOf(tester.element(find.byType(NotificationPreferencesScreen)));
      await container.read(pushPermissionProvider.notifier).reload();
      await tester.pumpAndSettle();
      expect(find.text('On this phone'), findsOneWidget);
    });

    for (final locale in ['en', 'ar']) {
      for (final dark in [false, true]) {
        for (final (allowed, asked) in [(true, false), (false, false), (false, true)]) {
          testWidgets('Push row at text scale 2.0 ($locale, ${dark ? 'dark' : 'light'}, allowed=$allowed asked=$asked): '
              'no overflow, buttons ≥ 48 dp', (tester) async {
            useLargeText(tester);
            await pumpPrefs(tester, locale: locale, dark: dark, allowed: allowed, asked: asked);
            expect(tester.takeException(), isNull);
            final tile = find.byType(PushChannelTile);
            expect(tile, findsOneWidget);
            for (final b in find.descendant(of: tile, matching: find.byType(ButtonStyleButton)).evaluate()) {
              expect(tester.getSize(find.byWidget(b.widget)).height, greaterThanOrEqualTo(48));
            }
            if (locale == 'ar') {
              expect(Directionality.of(tester.element(tile)), TextDirection.rtl);
            }
            await tester.pump(kNotificationTestCooldown);
          });
        }
      }
    }

    test('every new string exists in EN and AR', () {
      final en = AppLocalizations(const Locale('en'));
      final ar = AppLocalizations(const Locale('ar'));
      for (final get in <String Function(AppLocalizations)>[
        (l) => l.pushAllowHint,
        (l) => l.pushAllow,
        (l) => l.pushDeniedHint,
        (l) => l.pushOpenSettings,
        (l) => l.pushOpenSettingsFailed,
        (l) => l.notifSendTestPush,
        (l) => l.notifTestSentPush,
        (l) => l.pushTestArrived,
        (l) => l.pushNoticeOpen,
        (l) => l.pushChannelName,
        (l) => l.pushChannelDescription,
        (l) => l.pushWhyBody,
      ]) {
        expect(get(en), isNotEmpty);
        expect(get(ar), isNotEmpty);
        expect(get(ar), isNot(get(en)));
      }
      expect(en.pushWhyBody, 'Get alerts and AI setups even when the app is closed.');
      expect(notificationTestMessage(en, const NotificationTestSent(NotificationChannel.push)), en.notifTestSentPush);
    });
  });
}
