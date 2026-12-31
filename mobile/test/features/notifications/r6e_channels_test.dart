// R6e: notification channels with email + Telegram enabled on the server
// (2026-12-12). Visible channels, the email address from /users/me, the
// Telegram link flow (deep link opened at once, "Waiting…" countdown, linked by
// polling every 5 s or on resume, expired, Cancel, cannot-open fallback +
// Copy), Unlink with a confirm, and "Send test" (POST /me/notifications/test:
// success per channel, Telegram 409, other errors, 30-second cooldown). Fakes
// only, never the real server.

import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/links/external_link_launcher.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/settings_group.dart';
import 'package:trading_app/features/auth/auth_state.dart';
import 'package:trading_app/features/notifications/data/notification_test_repository.dart';
import 'package:trading_app/features/notifications/data/telegram_link_repository.dart';
import 'package:trading_app/features/notifications/models/notification_preferences.dart';
import 'package:trading_app/features/notifications/view_models/notification_test_view_model.dart';
import 'package:trading_app/features/notifications/views/notification_preferences_screen.dart';
import 'package:trading_app/features/notifications/widgets/send_test_button.dart';
import 'package:trading_app/features/notifications/widgets/telegram_channel_tile.dart';
import 'package:trading_app/features/notifications/widgets/telegram_connect_sheet.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/models/user_model.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_notifications.dart';
import '../../helpers/test_app.dart';

const _code1 = 'TGK0000000000001';
const _code2 = 'TGK0000000000002';
const _link1 = 'https://t.me/TriadTestBot?start=$_code1';

final class _Launcher implements ExternalLinkLauncher {
  bool opens = true;
  final opened = <Uri>[];

  @override
  Future<bool> openExternal(Uri uri) async {
    opened.add(uri);
    return opens;
  }
}

late FakeClock _clock;
late FakeNotificationServer _server;
late FakeTelegramLinkRepository _telegram;
late FakeNotificationTestRepository _tests;
late _Launcher _launcher;

Future<void> _pump(
  WidgetTester tester, {
  bool linked = false,
  Map<String, Object?>? channels,
  String locale = 'en',
  String theme = 'light',
  double height = 1800,
  List<Override> overrides = const [],
}) async {
  // a fresh scope each time (several screens in one test)
  await tester.pumpWidget(const SizedBox());
  usePhoneSize(tester, height: height);
  _clock = FakeClock();
  _server = FakeNotificationServer(language: locale, channels: channels);
  if (linked) _server.linkTelegram();
  _telegram = FakeTelegramLinkRepository(_server, clock: _clock.call);
  _tests = FakeNotificationTestRepository(_server);
  _launcher = _Launcher();
  await tester.pumpWidget(await testScope(
    const TestApp(home: NotificationPreferencesScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      telegramClockProvider.overrideWithValue(_clock.call),
      ...notificationServerOverrides(_server, telegram: _telegram),
      notificationTestRepositoryProvider.overrideWithValue(_tests),
      externalLinkLauncherProvider.overrideWithValue(_launcher),
      ...overrides,
    ],
  ));
  await tester.pumpAndSettle();
}

Future<void> _link(WidgetTester tester, {String label = 'Link Telegram'}) async {
  await tester.ensureVisible(find.text(label));
  await tester.pumpAndSettle();
  await tester.tap(find.text(label));
  await tester.pumpAndSettle();
}

Finder get _sheet => find.byType(TelegramConnectSheet);

Finder _sendTest(NotificationChannel channel) => find.byWidgetPredicate((w) => w is SendTestButton && w.channel == channel);

ButtonStyleButton _sendTestButton(WidgetTester tester, NotificationChannel channel) => tester.widget<ButtonStyleButton>(
      find.descendant(of: _sendTest(channel), matching: find.byWidgetPredicate((w) => w is ButtonStyleButton)),
    );

/// Walks the app lifecycle like the OS (the listener asserts every step)
void _lifecycle(WidgetTester tester, List<AppLifecycleState> states) {
  for (final state in states) {
    tester.binding.handleAppLifecycleStateChanged(state);
  }
}

Future<void> _tapSendTest(WidgetTester tester, NotificationChannel channel) async {
  await tester.ensureVisible(_sendTest(channel));
  await tester.pumpAndSettle();
  await tester.tap(find.descendant(of: _sendTest(channel), matching: find.text('Send test')));
  await tester.pumpAndSettle();
}

void main() {
  // ── Channels ──────────────────────────────────────────────

  group('channels on the server', () {
    testWidgets('email + Telegram enabled → both shown with their switches; push disabled → hidden', (tester) async {
      await _pump(tester);
      expect(find.text('Email'), findsNWidgets(4), reason: 'channel row + one switch per kind');
      expect(find.text('Telegram'), findsNWidgets(4));
      expect(find.text('Push'), findsNothing);
      expect(find.byIcon(Icons.phone_iphone_rounded), findsNothing);
    });

    testWidgets('Telegram not enabled on the server → hidden; email stays', (tester) async {
      await _pump(tester, channels: channelsJson(telegramOn: false));
      expect(find.byType(TelegramChannelTile), findsOneWidget);
      expect(find.text('Link Telegram'), findsNothing);
      expect(find.text('Telegram'), findsNothing);
      expect(find.text('Email'), findsNWidgets(4));
    });

    testWidgets('the address shown is the account email from /users/me (not the channels address)', (tester) async {
      await _pump(tester, channels: channelsJson(address: 'other@example.com'));
      expect(find.text('trader@example.com'), findsOneWidget);
      expect(find.text('other@example.com'), findsNothing);
    });

    testWidgets('no account email in the app → "To your account email" (no extra call)', (tester) async {
      await _pump(tester, overrides: [
        authStateProvider.overrideWithValue(const SignedIn(UserModel(id: 'test-user', email: '', role: UserRole.trader))),
      ]);
      expect(find.text('To your account email'), findsOneWidget);
      expect(_server.channelReads, 1);
    });
  });

  // ── Telegram link flow ────────────────────────────────────

  group('Telegram link flow', () {
    testWidgets('Link → POST link → deep link opened outside the app → "Waiting for Telegram…" + countdown + Cancel',
        (tester) async {
      await _pump(tester);
      await _link(tester);
      expect(_telegram.requests, 1);
      expect(_launcher.opened.map((u) => u.toString()), [_link1]);
      expect(find.text('Waiting for Telegram… code valid for 10:00'), findsOneWidget);
      expect(find.descendant(of: _sheet, matching: find.text('Cancel')), findsOneWidget);
      _clock.advance(const Duration(minutes: 2, seconds: 15));
      await tester.pump(const Duration(seconds: 1));
      expect(find.text('Waiting for Telegram… code valid for 7:45'), findsOneWidget);
    });

    testWidgets('polling every 5 s while waiting; linked → sheet closes, "Linked as", Unlink + Send test',
        (tester) async {
      await _pump(tester);
      await _link(tester);
      final reads = _server.channelReads;
      await tester.pump(const Duration(seconds: 5));
      await tester.pump();
      expect(_server.channelReads, reads + 1);
      expect(_sheet, findsOneWidget);
      expect(find.text('Not connected yet. Send the code to the bot, then check again.'), findsNothing,
          reason: 'polling is silent');

      _server.linkTelegram();
      await tester.pump(const Duration(seconds: 5));
      await tester.pumpAndSettle();
      expect(_server.channelReads, reads + 2);
      expect(_sheet, findsNothing);
      expect(find.text('Telegram linked'), findsOneWidget);
      expect(find.text('Linked as @trader_tg'), findsOneWidget);
      expect(find.text('Unlink'), findsOneWidget);
      expect(_sendTest(NotificationChannel.telegram), findsOneWidget);
      // stopped: no more reads
      await tester.pump(const Duration(seconds: 20));
      expect(_server.channelReads, reads + 2);
    });

    testWidgets('back from Telegram (app resumed) → channels read at once → linked', (tester) async {
      await _pump(tester);
      await _link(tester);
      final reads = _server.channelReads;
      _lifecycle(tester, [AppLifecycleState.inactive, AppLifecycleState.hidden, AppLifecycleState.paused]);
      await tester.pump();
      _server.linkTelegram();
      _lifecycle(tester, [AppLifecycleState.hidden, AppLifecycleState.inactive, AppLifecycleState.resumed]);
      await tester.pumpAndSettle();
      expect(_server.channelReads, reads + 1);
      expect(_sheet, findsNothing);
      expect(find.text('Linked as @trader_tg'), findsOneWidget);
    });

    testWidgets('expired → "Code expired" + Try again, polling stops; Try again = new code, opened again',
        (tester) async {
      await _pump(tester);
      await _link(tester);
      _clock.advance(const Duration(minutes: 10));
      await tester.pump(const Duration(seconds: 1));
      expect(find.text('Code expired'), findsOneWidget);
      expect(find.text('/start $_code1'), findsNothing);
      final reads = _server.channelReads;
      await tester.pump(const Duration(seconds: 15));
      expect(_server.channelReads, reads, reason: 'no polling with an expired code');

      await tester.tap(find.descendant(of: _sheet, matching: find.text('Try again')));
      await tester.pumpAndSettle();
      expect(_telegram.requests, 2);
      expect(find.text('/start $_code2'), findsOneWidget);
      expect(_launcher.opened.last.toString(), 'https://t.me/TriadTestBot?start=$_code2');
      expect(find.text('Waiting for Telegram… code valid for 10:00'), findsOneWidget);
    });

    testWidgets('Cancel closes the sheet and stops waiting (no more reads, still not linked)', (tester) async {
      await _pump(tester);
      await _link(tester);
      final reads = _server.channelReads;
      await tester.ensureVisible(find.descendant(of: _sheet, matching: find.text('Cancel')));
      await tester.tap(find.descendant(of: _sheet, matching: find.text('Cancel')));
      await tester.pumpAndSettle();
      expect(_sheet, findsNothing);
      await tester.pump(const Duration(seconds: 30));
      expect(_server.channelReads, reads);
      expect(find.text('Link Telegram first to turn this on.'), findsOneWidget);
    });

    testWidgets('cannot open Telegram → the link as selectable text + Copy, the bot name, the message', (tester) async {
      String? copied;
      tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
        if (call.method == 'Clipboard.setData') copied = (call.arguments as Map)['text'] as String;
        return null;
      });
      addTearDown(() => tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, null));
      await _pump(tester);
      _launcher.opens = false;
      await _link(tester);
      expect(find.textContaining('Telegram didn’t open'), findsOneWidget);
      expect(tester.widgetList<SelectableText>(find.byType(SelectableText)).map((w) => w.data), contains(_link1),
          reason: 'selectable');
      expect(find.text('@TriadTestBot'), findsOneWidget);
      await tester.tap(find.bySemanticsLabel('Copy link'));
      await tester.pump();
      expect(copied, _link1);
      await tester.pump(const Duration(seconds: 3));
    });

    testWidgets('Unlink asks first, then DELETE → "Not linked" state (Link Telegram again)', (tester) async {
      await _pump(tester, linked: true);
      await tester.tap(find.text('Unlink'));
      await tester.pumpAndSettle();
      expect(find.text('Unlink Telegram?'), findsOneWidget);
      await tester.tap(find.descendant(of: find.byType(AlertDialog), matching: find.text('Unlink')));
      await tester.pumpAndSettle();
      expect(_telegram.unlinks, 1);
      expect(find.text('Telegram unlinked'), findsOneWidget);
      expect(find.text('Link Telegram'), findsOneWidget);
      expect(find.text('Link Telegram first to turn this on.'), findsOneWidget);
      expect(_sendTest(NotificationChannel.telegram), findsNothing);
    });

    test('the code and the deep link are never logged (launcher logs the error type only)', () {
      final source = File('lib/core/links/external_link_launcher.dart').readAsStringSync();
      expect(source, isNot(contains(r'failed: $error')));
      for (final path in [
        'lib/features/notifications/widgets/telegram_connect_sheet.dart',
        'lib/features/notifications/view_models/telegram_link_view_model.dart',
        'lib/features/notifications/data/telegram_link_repository.dart',
      ]) {
        final text = File(path).readAsStringSync();
        expect(text, isNot(contains('debugPrint')), reason: path);
        expect(text, isNot(contains('print(')), reason: path);
      }
    });
  });

  // ── Send test ─────────────────────────────────────────────

  group('Send test', () {
    testWidgets('email always (when enabled); Telegram only when linked', (tester) async {
      await _pump(tester);
      expect(_sendTest(NotificationChannel.email), findsOneWidget);
      expect(_sendTest(NotificationChannel.telegram), findsNothing);
      await _pump(tester, linked: true);
      expect(_sendTest(NotificationChannel.email), findsOneWidget);
      expect(_sendTest(NotificationChannel.telegram), findsOneWidget);
      await _pump(tester, channels: channelsJson(emailOn: false));
      expect(_sendTest(NotificationChannel.email), findsNothing);
    });

    testWidgets('email: POST test → "Test sent. Check your email."; every button waits 30 s', (tester) async {
      await _pump(tester, linked: true);
      await _tapSendTest(tester, NotificationChannel.email);
      expect(_tests.sent, [NotificationChannel.email]);
      expect(find.text('Test sent. Check your email.'), findsOneWidget);
      expect(_sendTestButton(tester, NotificationChannel.email).onPressed, isNull);
      expect(_sendTestButton(tester, NotificationChannel.telegram).onPressed, isNull, reason: 'after any send');
      await tester.pump(const Duration(seconds: 29));
      expect(_sendTestButton(tester, NotificationChannel.email).onPressed, isNull);
      await tester.pump(const Duration(seconds: 1));
      await tester.pump();
      expect(_sendTestButton(tester, NotificationChannel.email).onPressed, isNotNull);
      expect(_sendTestButton(tester, NotificationChannel.telegram).onPressed, isNotNull);
    });

    testWidgets('Telegram: "Test sent. Check Telegram."', (tester) async {
      await _pump(tester, linked: true);
      await _tapSendTest(tester, NotificationChannel.telegram);
      expect(_tests.sent, [NotificationChannel.telegram]);
      expect(find.text('Test sent. Check Telegram.'), findsOneWidget);
      await tester.pump(const Duration(seconds: 30));
    });

    testWidgets('Telegram 409 → "Link Telegram first." and the link state is read again', (tester) async {
      await _pump(tester, linked: true);
      // unlinked on the server (e.g. /stop in the bot) while the screen still says linked
      _server.channelsBody = channelsJson();
      final reads = _server.channelReads;
      await _tapSendTest(tester, NotificationChannel.telegram);
      expect(find.text('Link Telegram first.'), findsOneWidget);
      expect(_server.channelReads, reads + 1);
      expect(find.text('Link Telegram'), findsOneWidget);
      await tester.pump(const Duration(seconds: 30));
    });

    testWidgets('rate limit / skipped / other errors: one clear message; offline: disabled, nothing sent',
        (tester) async {
      await _pump(tester);
      _tests.failNext = const ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(seconds: 42));
      await _tapSendTest(tester, NotificationChannel.email);
      expect(find.textContaining('42'), findsOneWidget);
      await tester.pump(const Duration(seconds: 30));
      await tester.pump();

      _tests.reply = NotificationTestDelivery.skipped;
      await _tapSendTest(tester, NotificationChannel.email);
      expect(find.text('This channel can’t send right now. Try again later.'), findsOneWidget);
      await tester.pump(const Duration(seconds: 30));
      await tester.pump();

      _tests.reply = NotificationTestDelivery.queued;
      _tests.failNext = const ApiException(ApiErrorKind.server, statusCode: 503);
      await _tapSendTest(tester, NotificationChannel.email);
      expect(find.text('This channel can’t send right now. Try again later.'), findsOneWidget);
      await tester.pump(const Duration(seconds: 30));
      await tester.pump();

      _tests.failNext = const ApiException(ApiErrorKind.server, statusCode: 500);
      await _tapSendTest(tester, NotificationChannel.email);
      expect(find.text('Couldn’t send the test. Try again in a moment.'), findsOneWidget);
      await tester.pump(const Duration(seconds: 30));
      await tester.pump();

      final container = ProviderScope.containerOf(tester.element(find.byType(NotificationPreferencesScreen)));
      container.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
      await tester.pumpAndSettle();
      expect(_sendTestButton(tester, NotificationChannel.email).onPressed, isNull);
      expect(_tests.sent, hasLength(4));
    });

    test('messages EN + AR', () {
      for (final (locale, sentT, sentE, link) in [
        ('en', 'Test sent. Check Telegram.', 'Test sent. Check your email.', 'Link Telegram first.'),
        ('ar', 'أُرسلت التجربة. يُرجى التحقق من تيليغرام.', 'أُرسلت التجربة. يُرجى التحقق من بريدك.', 'يُرجى ربط تيليغرام أولًا.'),
      ]) {
        final l10n = AppLocalizations(Locale(locale));
        expect(notificationTestMessage(l10n, const NotificationTestSent(NotificationChannel.telegram)), sentT);
        expect(notificationTestMessage(l10n, const NotificationTestSent(NotificationChannel.email)), sentE);
        expect(notificationTestMessage(l10n, const NotificationTestNotLinked()), link);
      }
    });

    test('ApiNotificationTestRepository: body {"channel"}; 409 → not linked; deliveries read', () async {
      final adapter = FakeApiAdapter((o) {
        final channel = (o.data as Map)['channel'];
        return switch (channel) {
          'telegram' => const FakeReply(409, {'detail': 'Telegram is not linked'}),
          _ => const FakeReply(201, {
              'notification_id': '6f1c2b1e-0000-4000-8000-000000000001',
              'deliveries': [
                {'channel': 'email', 'target': 'trader@example.com', 'status': 'pending'},
              ],
            }),
        };
      });
      final repo = ApiNotificationTestRepository(fakeApiClient(adapter));
      expect(await repo.send(NotificationChannel.email), NotificationTestDelivery.queued);
      final request = adapter.to('/me/notifications/test').single;
      expect(request.method, 'POST');
      expect(request.data, {'channel': 'email'});
      await expectLater(repo.send(NotificationChannel.telegram), throwsA(isA<NotificationTestNotLinkedException>()));

      expect(notificationTestDeliveryFromJson({'deliveries': [{'status': 'skipped'}]}), NotificationTestDelivery.skipped);
      expect(notificationTestDeliveryFromJson({'deliveries': [{'status': 'failed'}]}), NotificationTestDelivery.failed);
      expect(notificationTestDeliveryFromJson({'deliveries': [{'status': 'sent'}]}), NotificationTestDelivery.queued);
      expect(notificationTestDeliveryFromJson({'deliveries': <Object>[]}), NotificationTestDelivery.queued);
    });
  });

  // ── Common ────────────────────────────────────────────────

  for (final locale in ['en', 'ar']) {
    for (final theme in ['light', 'dark']) {
      testWidgets('text scale 2.0 ($locale, $theme): channels + Send test + waiting sheet fit, 48 dp', (tester) async {
        useLargeText(tester);
        await _pump(tester, linked: true, locale: locale, theme: theme, height: 812);
        expect(tester.takeException(), isNull);
        for (final channel in [NotificationChannel.email, NotificationChannel.telegram]) {
          await tester.ensureVisible(_sendTest(channel));
          await tester.pumpAndSettle();
          expect(
            tester.getSize(find.descendant(of: _sendTest(channel), matching: find.byWidgetPredicate((w) => w is ButtonStyleButton))).height,
            greaterThanOrEqualTo(48),
          );
        }
        expect(tester.takeException(), isNull);

        // the waiting sheet (not linked)
        await _pump(tester, locale: locale, theme: theme, height: 812);
        await _link(tester, label: locale == 'ar' ? 'ربط تيليغرام' : 'Link Telegram');
        expect(tester.takeException(), isNull);
        expect(find.textContaining(locale == 'ar' ? 'بانتظار تيليغرام' : 'Waiting for Telegram'), findsOneWidget);
        await tester.drag(find.byType(SingleChildScrollView).last, const Offset(0, -2000));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        for (final button in find.descendant(of: _sheet, matching: find.byWidgetPredicate((w) => w is ButtonStyleButton)).evaluate()) {
          expect(tester.getSize(find.byWidget(button.widget)).height, greaterThanOrEqualTo(48));
        }
        if (locale == 'ar') {
          expect(Directionality.of(tester.element(find.textContaining('بانتظار تيليغرام'))), TextDirection.rtl);
        }
        await tester.tap(find.descendant(of: _sheet, matching: find.text(locale == 'ar' ? 'إلغاء' : 'Cancel')));
        await tester.pumpAndSettle();
      });
    }
  }

  testWidgets('reduced motion: the waiting line uses a static icon (no running animation)', (tester) async {
    tester.platformDispatcher.accessibilityFeaturesTestValue = const FakeAccessibilityFeatures(disableAnimations: true);
    addTearDown(tester.platformDispatcher.clearAccessibilityFeaturesTestValue);
    await _pump(tester);
    await _link(tester);
    expect(find.byIcon(Icons.hourglass_top_rounded), findsOneWidget);
    expect(find.byType(CircularProgressIndicator), findsNothing);
    expect(tester.hasRunningAnimations, isFalse);
  });

  testWidgets('the waiting line is spoken in minutes', (tester) async {
    final handle = tester.ensureSemantics();
    await _pump(tester);
    await _link(tester);
    expect(find.bySemanticsLabel('Waiting for Telegram. Valid for about 10 min'), findsOneWidget);
    expect(find.byType(SettingsGroup), findsWidgets);
    handle.dispose();
  });
}
