// H4b → R6d: Telegram is real (server code + channels), Push is hidden until
// R10 (its permission / device code stays, tested on its own here).

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/links/external_link_launcher.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/settings_group.dart';
import 'package:trading_app/features/notifications/data/notification_permission_service.dart';
import 'package:trading_app/features/notifications/data/notifications_repository.dart';
import 'package:trading_app/features/notifications/data/push_device_repository.dart';
import 'package:trading_app/features/notifications/data/telegram_link_repository.dart';
import 'package:trading_app/features/notifications/models/app_notification.dart' as app;
import 'package:trading_app/features/notifications/models/telegram_link.dart';
import 'package:trading_app/features/notifications/view_models/notification_preferences_view_model.dart';
import 'package:trading_app/features/notifications/view_models/notifications_view_model.dart';
import 'package:trading_app/features/notifications/view_models/push_permission_view_model.dart';
import 'package:trading_app/features/notifications/view_models/telegram_link_view_model.dart';
import 'package:trading_app/features/notifications/views/notification_preferences_screen.dart';
import 'package:trading_app/features/notifications/widgets/push_channel_tile.dart';
import 'package:trading_app/features/notifications/widgets/telegram_connect_sheet.dart';

import '../../helpers/fake_notifications.dart';
import '../../helpers/test_app.dart';

Future<void> flush() async {
  for (var i = 0; i < 5; i++) {
    await Future<void>.delayed(Duration.zero);
  }
}

/// "Open Telegram" without a platform channel
final class FakeLauncher implements ExternalLinkLauncher {
  FakeLauncher({this.opens = true});

  bool opens;
  final List<Uri> opened = [];

  @override
  Future<bool> openExternal(Uri uri) async {
    opened.add(uri);
    return opens;
  }
}

class _OptedIn extends PushOptInNotifier {
  @override
  bool build() => true;
}

const _code1 = 'TGK0000000000001';
const _code2 = 'TGK0000000000002';

void main() {
  late FakeClock clock;
  late FakeNotificationServer server;
  late FakeTelegramLinkRepository repo;
  late FakeConnectivitySource network;

  Future<ProviderContainer> container({NetworkStatus status = NetworkStatus.online, bool linked = false}) async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    network = FakeConnectivitySource(status);
    server = FakeNotificationServer();
    if (linked) server.linkTelegram();
    repo = FakeTelegramLinkRepository(server, clock: clock.call);
    final c = ProviderContainer(overrides: [
      sharedPreferencesProvider.overrideWithValue(prefs),
      connectivityOverride(network),
      telegramClockProvider.overrideWithValue(clock.call),
      ...notificationServerOverrides(server, telegram: repo),
    ]);
    addTearDown(c.dispose);
    c.listen(networkStatusProvider, (_, __) {});
    c.listen(notificationChannelsProvider, (_, __) {});
    c.listen(telegramCodeProvider, (_, __) {});
    c.listen(telegramDisconnectProvider, (_, __) {});
    await c.read(notificationChannelsProvider.future);
    await flush();
    return c;
  }

  setUp(() => clock = FakeClock());

  group('Telegram link: code and countdown', () {
    test('a code is valid for expires_in (10 min), counts down, 16 characters, deep link to t.me only', () async {
      final c = await container();
      await c.read(telegramCodeProvider.notifier).requestCode();
      final code = c.read(telegramCodeProvider).code!;
      expect(code.code, _code1);
      expect(code.code, hasLength(16));
      expect(code.startMessage, '/start $_code1');
      expect(code.botUsername, 'TriadTestBot');
      expect(code.deepLink.toString(), 'https://t.me/TriadTestBot?start=$_code1');
      expect(code.remaining(clock()), const Duration(minutes: 10));
      clock.advance(const Duration(minutes: 9, seconds: 59));
      expect(code.isExpiredAt(clock()), isFalse);
      clock.advance(const Duration(seconds: 1));
      expect(code.isExpiredAt(clock()), isTrue);
      expect(code.remaining(clock()), Duration.zero);
    });

    test('only https://t.me deep links are opened; anything else keeps the code + Copy only', () {
      expect(safeTelegramDeepLink('https://t.me/Bot?start=abc'), isNotNull);
      for (final bad in [
        null,
        '',
        'http://t.me/Bot?start=abc',
        'https://evil.example/t.me',
        'https://t.me.evil.example/Bot',
        'https://user@t.me/Bot',
        'tg://resolve?domain=Bot',
        'javascript:alert(1)',
        'https://t.me/Bot?start=a b',
      ]) {
        expect(safeTelegramDeepLink(bad), isNull, reason: '$bad');
      }
    });

    test('controller: expired code → check sends nothing, "Get a new code" gives a new one', () async {
      final c = await container();
      final vm = c.read(telegramCodeProvider.notifier);
      await vm.requestCode();
      final reads = server.channelReads;
      clock.advance(const Duration(minutes: 11));
      await vm.check();
      expect(c.read(telegramCodeProvider).issue, TelegramCodeIssue.expired);
      expect(server.channelReads, reads);
      await vm.requestCode();
      expect(c.read(telegramCodeProvider).code!.code, _code2);
      expect(c.read(telegramCodeProvider).issue, isNull);
    });

    test('409 (no bot on the server) → the sheet state says unavailable and Telegram is hidden', () async {
      final c = await container();
      repo.configured = false;
      await c.read(telegramCodeProvider.notifier).requestCode();
      expect(c.read(telegramCodeProvider).issue, TelegramCodeIssue.unavailable);
      expect(c.read(telegramLinkProvider).valueOrNull, isNull, reason: 'null = the row is hidden');
    });
  });

  group('Telegram link: connect / disconnect', () {
    test('Check = one channels call: not linked yet → "not yet"; linked → connected with the handle', () async {
      final c = await container();
      final vm = c.read(telegramCodeProvider.notifier);
      await vm.requestCode();
      final reads = server.channelReads;
      await vm.check();
      expect(server.channelReads, reads + 1);
      expect(c.read(telegramCodeProvider).issue, TelegramCodeIssue.notYet);

      server.linkTelegram();
      await vm.check();
      expect(server.channelReads, reads + 2);
      expect(c.read(telegramCodeProvider).linked, const TelegramLinked(handle: '@trader_tg'));
      expect(c.read(telegramLinkProvider).valueOrNull, const TelegramLinked(handle: '@trader_tg'));
    });

    test('a double tap on Check acts once', () async {
      final c = await container();
      final vm = c.read(telegramCodeProvider.notifier);
      await vm.requestCode();
      final reads = server.channelReads;
      await Future.wait([vm.check(), vm.check()]);
      expect(server.channelReads, reads + 1);
    });

    test('no timer polling: nothing is asked again without a tap', () async {
      final c = await container();
      await c.read(telegramCodeProvider.notifier).requestCode();
      final reads = server.channelReads;
      clock.advance(const Duration(minutes: 5));
      await Future<void>.delayed(const Duration(milliseconds: 50));
      expect(server.channelReads, reads);
    });

    test('offline: no code request, no check, no disconnect, and it says why', () async {
      final c = await container(status: NetworkStatus.offline, linked: true);
      await c.read(telegramCodeProvider.notifier).requestCode();
      expect(c.read(telegramCodeProvider).issue, TelegramCodeIssue.offline);
      expect(repo.requests, 0);
      await expectLater(
        c.read(telegramDisconnectProvider.notifier).disconnect(),
        throwsA(isA<TelegramOfflineException>()),
      );
      expect(repo.unlinks, 0);
    });

    test('disconnect = DELETE, then not linked (no Undo, nothing restored)', () async {
      final c = await container(linked: true);
      expect(c.read(telegramLinkProvider).valueOrNull, isA<TelegramLinked>());
      expect(await c.read(telegramDisconnectProvider.notifier).disconnect(), isTrue);
      expect(repo.unlinks, 1);
      expect(c.read(telegramLinkProvider).valueOrNull, const TelegramNotLinked());
      expect(server.telegramLinked, isFalse);
    });

    test('a double tap on Disconnect sends one request; a failed DELETE keeps the link', () async {
      final c = await container(linked: true);
      final vm = c.read(telegramDisconnectProvider.notifier);
      final results = await Future.wait([vm.disconnect(), vm.disconnect()]);
      expect(results.where((r) => r), hasLength(1));
      expect(repo.unlinks, 1);

      final again = await container(linked: true);
      repo.unlinkError = Exception('boom');
      await expectLater(again.read(telegramDisconnectProvider.notifier).disconnect(), throwsException);
      expect(again.read(telegramLinkProvider).valueOrNull, isA<TelegramLinked>());
    });
  });

  group('Notification permission (Push hidden until R10; the code stays)', () {
    Future<(ProviderContainer, SimulatedNotificationPermissionService)> permissionContainer({bool allow = true}) async {
      SharedPreferences.setMockInitialValues({});
      final p = await SharedPreferences.getInstance();
      final service = SimulatedNotificationPermissionService(p, allow: allow);
      final c = ProviderContainer(overrides: [
        sharedPreferencesProvider.overrideWithValue(p),
        connectivityOverride(),
        notificationPermissionServiceProvider.overrideWithValue(service),
      ]);
      addTearDown(c.dispose);
      await c.read(pushPermissionProvider.future);
      return (c, service);
    }

    test('first turn-on shows "Why we ask" once; Continue → system asks → granted → Push on', () async {
      final (c, service) = await permissionContainer();
      expect(c.read(pushPermissionProvider).requireValue, PushPermission.notAsked);
      expect(c.read(pushChannelActiveProvider), isFalse);
      var explained = 0;
      final result = await c.read(pushPermissionProvider.notifier).enable(explain: () async {
        explained++;
        return true;
      });
      expect(result, PushPermission.granted);
      expect(explained, 1);
      expect(service.requests, 1);
      expect(c.read(pushChannelActiveProvider), isTrue);

      await c.read(pushPermissionProvider.notifier).disable();
      expect(c.read(pushChannelActiveProvider), isFalse);
      await c.read(pushPermissionProvider.notifier).enable(explain: () async => throw StateError('no explain'));
      expect(service.requests, 1);
      expect(c.read(pushChannelActiveProvider), isTrue);
    });

    test('"Not now" asks nothing and keeps Push off', () async {
      final (c, service) = await permissionContainer();
      final result = await c.read(pushPermissionProvider.notifier).enable(explain: () async => false);
      expect(result, PushPermission.notAsked);
      expect(service.requests, 0);
      expect(c.read(pushOptInProvider), isFalse);
    });

    test('denied → asked again (no explanation) → blocked → never asked again', () async {
      final (c, service) = await permissionContainer(allow: false);
      final vm = c.read(pushPermissionProvider.notifier);
      expect(await vm.enable(explain: () async => true), PushPermission.denied);
      expect(c.read(pushChannelActiveProvider), isFalse);
      expect(await vm.enable(explain: () async => throw StateError('shown only the first time')), PushPermission.blocked);
      expect(await vm.enable(explain: () async => true), PushPermission.blocked);
      expect(service.requests, 2);
      expect(c.read(pushOptInProvider), isFalse);
    });

    test('a double tap on the Push toggle asks once', () async {
      final (c, service) = await permissionContainer();
      final vm = c.read(pushPermissionProvider.notifier);
      final results = await Future.wait([vm.enable(explain: () async => true), vm.enable(explain: () async => true)]);
      expect(results.whereType<PushPermission>(), hasLength(1));
      expect(service.requests, 1);
    });
  });

  group('Device token registration (unused until R10)', () {
    late SimulatedPushDeviceRepository devices;
    late SimulatedPushTokenSource tokens;
    late SharedPreferences prefs;

    Future<ProviderContainer> start({
      PushPermission permission = PushPermission.granted,
      Map<String, Object> values = const {},
      NetworkStatus status = NetworkStatus.online,
      bool optedIn = true,
    }) async {
      SharedPreferences.setMockInitialValues(values);
      final p = await SharedPreferences.getInstance();
      devices = SimulatedPushDeviceRepository();
      tokens = SimulatedPushTokenSource();
      network = FakeConnectivitySource(status);
      final c = ProviderContainer(overrides: [
        sharedPreferencesProvider.overrideWithValue(p),
        connectivityOverride(network),
        notificationPermissionServiceProvider.overrideWithValue(SimulatedNotificationPermissionService(p, initial: permission)),
        pushDeviceRepositoryProvider.overrideWithValue(devices),
        pushTokenSourceProvider.overrideWithValue(tokens),
        if (optedIn) pushOptInProvider.overrideWith(_OptedIn.new),
      ]);
      addTearDown(c.dispose);
      prefs = p;
      c.listen(networkStatusProvider, (_, __) {});
      c.listen(pushRegistrationProvider, (_, __) {});
      await c.read(pushPermissionProvider.future);
      await flush();
      return c;
    }

    test('Push on + allowed → registerDeviceToken called once per token', () async {
      final c = await start();
      expect(devices.registered, ['simulated-device-token-1']);
      expect(c.read(pushRegistrationProvider), PushRegistration.registered);
      await c.read(pushRegistrationProvider.notifier).sync();
      await c.read(pushRegistrationProvider.notifier).sync();
      expect(devices.registered, hasLength(1));
      tokens.value = 'simulated-device-token-2';
      await c.read(pushRegistrationProvider.notifier).sync();
      expect(devices.registered, ['simulated-device-token-1', 'simulated-device-token-2']);
    });

    test('already registered before a restart → not sent again', () async {
      await start(values: {PushRegistrationController.registeredKey: 'simulated-device-token-1'});
      expect(devices.registered, isEmpty);
    });

    test('offline → kept pending (stored), sent once when back online', () async {
      final c = await start(status: NetworkStatus.offline);
      expect(devices.registered, isEmpty);
      expect(c.read(pushRegistrationProvider), PushRegistration.pending);
      expect(prefs.getString(PushRegistrationController.pendingKey), 'simulated-device-token-1');
      network.emit(NetworkStatus.online);
      await flush();
      expect(devices.registered, ['simulated-device-token-1']);
      expect(prefs.getString(PushRegistrationController.pendingKey), isNull);
      network
        ..emit(NetworkStatus.offline)
        ..emit(NetworkStatus.online);
      await flush();
      expect(devices.registered, hasLength(1));
    });

    test('Push off (the default today), or not allowed → no registration attempted', () async {
      await start(optedIn: false);
      expect(devices.registered, isEmpty);
      for (final permission in [PushPermission.notAsked, PushPermission.denied, PushPermission.blocked]) {
        final c = await start(permission: permission);
        expect(devices.registered, isEmpty, reason: permission.name);
        expect(c.read(pushRegistrationProvider), PushRegistration.off);
      }
    });

    test('turning Push on later registers then (once)', () async {
      final c = await start(optedIn: false);
      c.read(pushOptInProvider.notifier).set(true);
      await flush();
      expect(devices.registered, hasLength(1));
    });
  });

  group('The inbox is never filtered by the preferences (R6d)', () {
    test('every kind arrives even with every channel off on the server', () async {
      SharedPreferences.setMockInitialValues({});
      FlutterSecureStorage.setMockInitialValues({'app_locale': 'en'});
      final p = await SharedPreferences.getInstance();
      final off = {
        for (final e in defaultMatrix().entries) e.key: {for (final ch in e.value.keys) ch: false},
      };
      final c = ProviderContainer(overrides: [
        sharedPreferencesProvider.overrideWithValue(p),
        connectivityOverride(),
        notificationsRepositoryProvider.overrideWithValue(FakeNotificationsRepository(clock: () => kTestNow)),
        ...notificationServerOverrides(FakeNotificationServer(preferences: preferencesJson(language: 'en', matrix: off))),
      ]);
      addTearDown(c.dispose);
      await c.read(notificationPreferencesProvider.future);
      final all = await c.read(notificationsViewModelProvider.future);
      expect(all.map((n) => n.kind).toSet(), app.NotificationKind.values.toSet());
      expect(all, hasLength(6));
    });
  });

  // ── Widgets ────────────────────────────────────────────────

  group('Notification preferences screen: Telegram', () {
    late FakeClock widgetClock;
    late FakeNotificationServer widgetServer;
    late FakeTelegramLinkRepository widgetRepo;
    late FakeLauncher launcher;

    Future<void> pump(
      WidgetTester tester, {
      Map<String, Object> values = const {},
      String locale = 'en',
      List<Override> overrides = const [],
      double height = 1600,
      bool linked = false,
      void Function(FakeNotificationServer server)? setup,
    }) async {
      usePhoneSize(tester, height: height);
      widgetClock = FakeClock();
      widgetServer = FakeNotificationServer(language: locale);
      if (linked) widgetServer.linkTelegram();
      setup?.call(widgetServer);
      widgetRepo = FakeTelegramLinkRepository(widgetServer, clock: widgetClock.call);
      launcher = FakeLauncher();
      await tester.pumpWidget(await testScope(
        const TestApp(home: NotificationPreferencesScreen()),
        prefs: values,
        locale: locale,
        overrides: [
          telegramClockProvider.overrideWithValue(widgetClock.call),
          ...notificationServerOverrides(widgetServer, telegram: widgetRepo),
          externalLinkLauncherProvider.overrideWithValue(launcher),
          ...overrides,
        ],
      ));
      await tester.pumpAndSettle();
    }

    /// The Telegram switches of the three kinds
    List<Switch> telegramSwitches(WidgetTester tester) => [
          for (final tile in tester.widgetList<SettingsSwitchTile>(find.byType(SettingsSwitchTile)))
            if (tile.title == 'Telegram' || tile.title == 'تيليغرام')
              Switch(value: tile.value, onChanged: tile.onChanged),
        ];

    Future<void> openSheet(WidgetTester tester, {String label = 'Link Telegram'}) async {
      await tester.ensureVisible(find.text(label));
      await tester.tap(find.text(label));
      await tester.pumpAndSettle();
    }

    testWidgets('not connected: Telegram switches disabled with one reason line; Connect opens the sheet with a code',
        (tester) async {
      await pump(tester);
      expect(find.text('Link Telegram first to turn this on.'), findsOneWidget);
      final switches = telegramSwitches(tester);
      expect(switches, hasLength(3));
      expect(switches.every((s) => s.onChanged == null), isTrue);

      await openSheet(tester);
      expect(find.byType(TelegramConnectSheet), findsOneWidget);
      expect(find.text('/start $_code1'), findsOneWidget);
      expect(find.text('@TriadTestBot'), findsOneWidget);
      expect(find.text('Open Telegram'), findsOneWidget);
      expect(find.text('Waiting for Telegram… code valid for 10:00'), findsOneWidget);
      expect(find.text('Check connection'), findsOneWidget);
      expect(find.text('Simulated'), findsNothing);
    });

    testWidgets('Link opens the deep link outside the app at once; Open Telegram opens it again; if it cannot, '
        'the link + Copy, the bot name and the message stay', (tester) async {
      await pump(tester);
      await openSheet(tester);
      // R6e: POST link → deep_link opened at once (external application)
      expect(launcher.opened.map((u) => u.toString()), ['https://t.me/TriadTestBot?start=$_code1']);
      expect(find.textContaining('Telegram didn’t open'), findsNothing);
      await tester.tap(find.text('Open Telegram'));
      await tester.pumpAndSettle();
      expect(launcher.opened, hasLength(2));

      launcher.opens = false;
      await tester.tap(find.text('Open Telegram'));
      await tester.pumpAndSettle();
      expect(
        find.text('Telegram didn’t open. Copy the link and open it on a device with Telegram, or send the message below to the bot.'),
        findsOneWidget,
      );
      expect(find.text('https://t.me/TriadTestBot?start=$_code1'), findsOneWidget);
      expect(find.bySemanticsLabel('Copy link'), findsOneWidget);
      expect(find.text('@TriadTestBot'), findsOneWidget);
      expect(find.text('/start $_code1'), findsOneWidget);
      expect(find.bySemanticsLabel('Copy code'), findsOneWidget);
    });

    testWidgets('no safe deep link from the server → no Open Telegram button, the code + Copy only', (tester) async {
      await pump(tester);
      widgetRepo.deepLinks = false;
      await openSheet(tester);
      expect(launcher.opened, isEmpty);
      expect(find.text('Open Telegram'), findsNothing);
      expect(find.text('/start $_code1'), findsOneWidget);
    });

    testWidgets('countdown ticks, then "Code expired" → "Get a new code" gives a new code', (tester) async {
      await pump(tester);
      await openSheet(tester);
      widgetClock.advance(const Duration(minutes: 8, seconds: 30));
      await tester.pump(const Duration(seconds: 1));
      expect(find.text('Waiting for Telegram… code valid for 1:30'), findsOneWidget);
      expect(find.bySemanticsLabel('Waiting for Telegram. Valid for about 2 min'), findsOneWidget, reason: 'spoken in minutes, not seconds');

      widgetClock.advance(const Duration(minutes: 1, seconds: 30));
      await tester.pump(const Duration(seconds: 1));
      expect(find.text('Code expired'), findsOneWidget);
      expect(find.text('/start $_code1'), findsNothing);
      expect(find.text('Check connection'), findsNothing);
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(find.text('/start $_code2'), findsOneWidget);
      expect(find.text('Waiting for Telegram… code valid for 10:00'), findsOneWidget);
    });

    testWidgets('Check connection: one channels call per tap; linked → sheet closes, snackbar, handle, switches on',
        (tester) async {
      await pump(tester);
      await openSheet(tester);
      final reads = widgetServer.channelReads;
      await tester.tap(find.text('Check connection'));
      await tester.pumpAndSettle();
      expect(widgetServer.channelReads, reads + 1);
      expect(find.text('Not connected yet. Send the code to the bot, then check again.'), findsOneWidget);

      widgetServer.linkTelegram();
      await tester.tap(find.text('Check connection'));
      await tester.pumpAndSettle();
      expect(widgetServer.channelReads, reads + 2);
      expect(find.byType(TelegramConnectSheet), findsNothing);
      expect(find.text('Telegram linked'), findsOneWidget);
      expect(find.text('Linked as @trader_tg'), findsOneWidget);
      expect(telegramSwitches(tester).every((s) => s.onChanged != null), isTrue);
      expect(find.text('Unlink'), findsOneWidget);
    });

    testWidgets('Disconnect asks first; Cancel keeps it; Disconnect sends DELETE (no Undo)', (tester) async {
      await pump(tester, linked: true);
      expect(find.text('Linked as @trader_tg'), findsOneWidget);
      await tester.tap(find.text('Unlink'));
      await tester.pumpAndSettle();
      expect(find.text('Unlink Telegram?'), findsOneWidget);
      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();
      expect(widgetRepo.unlinks, 0);

      await tester.tap(find.text('Unlink'));
      await tester.pumpAndSettle();
      await tester.tap(find.descendant(of: find.byType(AlertDialog), matching: find.text('Unlink')));
      await tester.pumpAndSettle();
      expect(widgetRepo.unlinks, 1);
      expect(find.text('Telegram unlinked'), findsOneWidget);
      expect(find.text('Undo'), findsNothing);
      expect(find.text('Link Telegram'), findsOneWidget);
      expect(telegramSwitches(tester).every((s) => s.onChanged == null), isTrue);
    });

    testWidgets('a double tap on Connect opens one sheet and requests one code', (tester) async {
      await pump(tester);
      await tester.ensureVisible(find.text('Link Telegram'));
      await tester.tap(find.text('Link Telegram'));
      await tester.tap(find.text('Link Telegram'), warnIfMissed: false);
      await tester.pumpAndSettle();
      expect(find.byType(TelegramConnectSheet), findsOneWidget);
      expect(widgetRepo.requests, 1);
    });

    testWidgets('closing the sheet drops the code: nothing else is sent, still not connected', (tester) async {
      await pump(tester);
      await openSheet(tester);
      final reads = widgetServer.channelReads;
      await tester.tap(find.byTooltip('Close'));
      await tester.pumpAndSettle();
      await tester.pump(const Duration(minutes: 1));
      await tester.pumpAndSettle();
      expect(widgetServer.channelReads, reads);
      expect(widgetRepo.requests, 1);
      expect(find.text('Link Telegram first to turn this on.'), findsOneWidget);
    });

    testWidgets('offline: the sheet says why and requests nothing; Try again works when back online',
        (tester) async {
      final source = FakeConnectivitySource(NetworkStatus.offline);
      await pump(tester, overrides: [connectivityOverride(source)]);
      ProviderScope.containerOf(tester.element(find.byType(NotificationPreferencesScreen))).read(networkStatusProvider);
      await tester.pumpAndSettle();
      await openSheet(tester);
      expect(find.text('You’re offline, so nothing was sent. Try again when you’re online.'), findsOneWidget);
      expect(widgetRepo.requests, 0);
      source.emit(NetworkStatus.online);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(find.text('/start $_code1'), findsOneWidget);
    });

    testWidgets('Copy puts "/start <code>" on the clipboard; it reads left-to-right in Arabic', (tester) async {
      String? copied;
      tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
        if (call.method == 'Clipboard.setData') copied = (call.arguments as Map)['text'] as String;
        return null;
      });
      addTearDown(() => tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, null));
      await pump(tester, locale: 'ar');
      await openSheet(tester, label: 'ربط تيليغرام');
      final code = find.text('/start $_code1');
      expect(code, findsOneWidget);
      expect(Directionality.of(tester.element(code)), TextDirection.ltr);
      expect(Directionality.of(tester.element(find.text('التحقق من الربط'))), TextDirection.rtl);
      await tester.tap(find.bySemanticsLabel('نسخ الرمز'));
      await tester.pump();
      expect(copied, '/start $_code1');
      expect(find.text('تم النسخ'), findsOneWidget);
      await tester.pump(const Duration(seconds: 3));
    });

    testWidgets('Telegram status error → Try again', (tester) async {
      await pump(tester, setup: (server) => server.channelsError = Exception('channels failed'));
      expect(find.text('Couldn’t check your Telegram connection.'), findsOneWidget);
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(find.text('Link Telegram'), findsOneWidget);
    });

    testWidgets('409 when asking for a code: the sheet closes, the Telegram row and switches disappear, no error',
        (tester) async {
      await pump(tester);
      widgetRepo.configured = false;
      await openSheet(tester);
      expect(find.byType(TelegramConnectSheet), findsNothing);
      expect(find.text('Link Telegram'), findsNothing);
      expect(telegramSwitches(tester), isEmpty);
      expect(find.text('Something went wrong. Please try again.'), findsNothing);
    });

    testWidgets('Telegram not configured on the server: no row, no switches', (tester) async {
      await pump(tester, setup: (server) => server.channelsBody = channelsJson(telegramOn: false));
      expect(find.text('Link Telegram'), findsNothing);
      expect(telegramSwitches(tester), isEmpty);
      expect(find.text('Email'), findsNWidgets(4));
    });

    for (final locale in ['en', 'ar']) {
      for (final dark in [false, true]) {
        testWidgets('text scale 2.0 ($locale, ${dark ? 'dark' : 'light'}): screen + sheet fit, 48 dp, labelled',
            (tester) async {
          useLargeText(tester);
          final handle = tester.ensureSemantics();
          await pump(
            tester,
            locale: locale,
            height: 812,
            values: {if (dark) themeModeStorageKey: ThemeMode.dark.name},
          );
          expect(tester.takeException(), isNull);
          await tester.drag(find.byType(ListView), const Offset(0, -3000));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);

          final connect = find.text(locale == 'ar' ? 'ربط تيليغرام' : 'Link Telegram');
          await tester.ensureVisible(connect);
          await tester.pumpAndSettle();
          expect(tester.getSize(find.ancestor(of: connect, matching: find.byType(OutlinedButton))).height,
              greaterThanOrEqualTo(48));
          await tester.tap(connect);
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);
          await tester.drag(find.byType(SingleChildScrollView).last, const Offset(0, -2000));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);
          final check = find.text(locale == 'ar' ? 'التحقق من الربط' : 'Check connection');
          expect(check, findsOneWidget);
          expect(tester.getSize(find.ancestor(of: check, matching: find.byType(FilledButton))).height,
              greaterThanOrEqualTo(48));
          expect(find.bySemanticsLabel(locale == 'ar' ? 'نسخ الرمز' : 'Copy code'), findsOneWidget);
          for (final button in find.byType(ButtonStyleButton).evaluate()) {
            expect(tester.getSize(find.byWidget(button.widget)).height, greaterThanOrEqualTo(48));
          }
          await tester.tap(find.byTooltip(locale == 'ar' ? 'إغلاق' : 'Close'));
          await tester.pumpAndSettle();
          handle.dispose();
        });
      }
    }

    testWidgets('reduced motion: the sheet is fully open on the next frame', (tester) async {
      tester.platformDispatcher.accessibilityFeaturesTestValue = const FakeAccessibilityFeatures(disableAnimations: true);
      addTearDown(tester.platformDispatcher.clearAccessibilityFeaturesTestValue);
      await pump(tester);
      await tester.ensureVisible(find.text('Link Telegram'));
      await tester.tap(find.text('Link Telegram'));
      await tester.pump();
      await tester.pump();
      final opened = tester.getTopLeft(find.byType(TelegramConnectSheet)).dy;
      await tester.pump(const Duration(milliseconds: 100));
      expect(tester.getTopLeft(find.byType(TelegramConnectSheet)).dy, opened, reason: 'no slide-in');
      expect(tester.hasRunningAnimations, isFalse);
    });
  });

  // Push is hidden on the screen until R10; its tile stays tested on its own
  group('Push tile (TODO(R10), not on the screen)', () {
    Future<void> pumpTile(WidgetTester tester, {required PushPermission permission, String locale = 'en'}) async {
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(
        const TestApp(home: Scaffold(body: SafeArea(child: SingleChildScrollView(child: PushChannelTile())))),
        locale: locale,
        prefs: {SimulatedNotificationPermissionService.storageKey: permission.name},
      ));
      await tester.pumpAndSettle();
    }

    Finder pushSwitch() => find.byType(Switch);

    testWidgets('the preferences screen has no Push row and no Push switch', (tester) async {
      usePhoneSize(tester, height: 1600);
      await tester.pumpWidget(await testScope(const TestApp(home: NotificationPreferencesScreen())));
      await tester.pumpAndSettle();
      expect(find.byType(PushChannelTile), findsNothing);
      expect(find.text('Push'), findsNothing);
    });

    testWidgets('not asked: first turn-on shows "Why we ask"; Continue → on', (tester) async {
      await pumpTile(tester, permission: PushPermission.notAsked);
      expect(tester.widget<Switch>(pushSwitch()).value, isFalse);
      await tester.tap(find.text('Push'));
      await tester.pumpAndSettle();
      expect(find.byType(PushExplanationSheet), findsOneWidget);
      expect(find.textContaining('guarantee'), findsNothing);
      await tester.tap(find.text('Continue'));
      await tester.pumpAndSettle();
      expect(find.byType(PushExplanationSheet), findsNothing);
      expect(tester.widget<Switch>(pushSwitch()).value, isTrue);
    });

    testWidgets('"Not now" keeps it off', (tester) async {
      await pumpTile(tester, permission: PushPermission.notAsked);
      await tester.tap(find.text('Push'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Not now'));
      await tester.pumpAndSettle();
      expect(tester.widget<Switch>(pushSwitch()).value, isFalse);
    });

    testWidgets('denied: short state + settings hint, toggle usable; blocked: only the hint, disabled', (tester) async {
      await pumpTile(tester, permission: PushPermission.denied);
      expect(find.text('Not allowed on this phone'), findsOneWidget);
      expect(find.text('To use Push, allow notifications for this app in your phone’s Settings.'), findsOneWidget);
      expect(tester.widget<Switch>(pushSwitch()).onChanged, isNotNull);

      await pumpTile(tester, permission: PushPermission.blocked);
      expect(find.text('Not allowed on this phone'), findsNothing);
      expect(find.text('To use Push, allow notifications for this app in your phone’s Settings.'), findsOneWidget);
      expect(tester.widget<Switch>(pushSwitch()).onChanged, isNull);
    });

    for (final locale in ['en', 'ar']) {
      testWidgets('"Why we ask" at text scale 2.0 ($locale): fits, buttons 48 dp', (tester) async {
        useLargeText(tester);
        await pumpTile(tester, permission: PushPermission.notAsked, locale: locale);
        await tester.tap(find.byType(PushChannelTile));
        await tester.pumpAndSettle();
        expect(find.byType(PushExplanationSheet), findsOneWidget);
        expect(tester.takeException(), isNull);
        await tester.drag(find.byType(SingleChildScrollView).last, const Offset(0, -2000));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        for (final button
            in find.descendant(of: find.byType(PushExplanationSheet), matching: find.byType(ButtonStyleButton)).evaluate()) {
          expect(tester.getSize(find.byWidget(button.widget)).height, greaterThanOrEqualTo(48));
        }
      });
    }
  });
}
