// اختبارات Settings (Stage B): المظهر، اللغة، Developer، وتفضيلات الإشعارات
// (R9: صارت بمجموعة "Trading" بـ Profile، متل حدود المخاطرة).

import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/settings_group.dart';
import 'package:trading_app/features/notifications/models/notification_preferences.dart';
import 'package:trading_app/features/notifications/views/notification_preferences_screen.dart';
import 'package:trading_app/features/profile/views/profile_screen.dart';
import 'package:trading_app/features/settings/views/settings_screen.dart';
import 'package:trading_app/providers/locale_provider.dart';

import '../../helpers/fake_notifications.dart';
import '../../helpers/test_app.dart';

Future<void> pumpSettings(
  WidgetTester tester, {
  Map<String, Object> prefs = const {},
  String locale = 'en',
  double height = 812,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(const TestApp(home: SettingsScreen()), prefs: prefs, locale: locale));
  await tester.pumpAndSettle();
}

ProviderContainer containerOf(WidgetTester tester) =>
    ProviderScope.containerOf(tester.element(find.byType(SettingsScreen)));

void main() {
  for (final mode in ['light', 'dark']) {
    for (final locale in ['en', 'ar']) {
      testWidgets('renders every group ($mode, $locale)', (tester) async {
        await pumpSettings(tester, prefs: {themeModeStorageKey: mode}, locale: locale, height: 1400);
        expect(find.byType(SettingsScreen), findsOneWidget);
        // R9: حدود المخاطرة وتفضيلات الإشعارات بـ Profile → Trading بس (ولا نسخة هون)
        for (final gone in locale == 'en'
            ? ['Risk limits', 'Capital & risk limits', 'Notification preferences']
            : ['حدود المخاطرة', 'تفضيلات الإشعارات']) {
          expect(find.text(gone), findsNothing, reason: gone);
        }
        // R10b: "Simulate offline" انحذف؛ Developer (debug) فيه "Clear saved market data" بس
        expect(find.text(locale == 'en' ? 'Simulate offline' : 'محاكاة عدم الاتصال'), findsNothing);
        expect(find.text(locale == 'en' ? 'DEVELOPER' : 'المطوّر'), findsOneWidget);
        expect(tester.takeException(), isNull);
      });
    }
  }

  testWidgets('largest font: no overflow', (tester) async {
    useLargeText(tester);
    await pumpSettings(tester);
    await tester.drag(find.byType(CustomScrollView), const Offset(0, -3000));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
  });

  testWidgets('Appearance applies and saves the theme', (tester) async {
    await pumpSettings(tester);
    await tester.tap(find.text('Dark'));
    await tester.pumpAndSettle();

    expect(containerOf(tester).read(themeModeProvider), ThemeMode.dark);
    final prefs = await SharedPreferences.getInstance();
    expect(prefs.getString(themeModeStorageKey), 'dark');
    expect(Theme.of(tester.element(find.byType(SettingsScreen))).brightness, Brightness.dark);
  });

  testWidgets('Language sheet switches to Arabic (RTL)', (tester) async {
    await pumpSettings(tester);
    await tester.tap(find.text('Language'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('العربية').last);
    await tester.pumpAndSettle();

    expect(containerOf(tester).read(localeProvider).languageCode, 'ar');
    expect(find.text('الإعدادات'), findsOneWidget);
    expect(Directionality.of(tester.element(find.byType(SettingsScreen))), TextDirection.rtl);
    expect(tester.takeException(), isNull);
  });

  // R6d: التفضيلات على الخادم (الوهمي بـ testScope)؛ بلا "In the app" وبلا Push
  group('Notification preferences', () {
    testWidgets('opens from Profile → Trading with the channels and the three kinds (no promotions, no Push, no In the app)',
        (tester) async {
      usePhoneSize(tester, height: 1600);
      await tester.pumpWidget(await testScope(const TestApp(home: ProfileScreen())));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Notification preferences'));
      await tester.pumpAndSettle();
      expect(find.byType(NotificationPreferencesScreen), findsOneWidget);
      for (final label in ['Price alerts', 'Opportunities', 'System', 'Channels']) {
        expect(find.byWidgetPredicate((w) => w is SettingsGroup && w.title == label), findsOneWidget, reason: label);
      }
      // البريد: صف القناة + مفتاح لكل نوع
      expect(find.text('Email'), findsNWidgets(4));
      expect(find.text('Push'), findsNothing);
      expect(find.text('In the app'), findsNothing);
      expect(find.textContaining('Promotion'), findsNothing);
    });

    testWidgets('a toggle applies at once and is saved on the server (one PUT after the pause)', (tester) async {
      final server = FakeNotificationServer();
      usePhoneSize(tester, height: 1600);
      await tester.pumpWidget(await testScope(
        const TestApp(home: NotificationPreferencesScreen()),
        overrides: notificationServerOverrides(server),
      ));
      await tester.pumpAndSettle();

      final systemEmail = find.descendant(
        of: find.byWidgetPredicate((w) => w is SettingsGroup && w.title == 'System'),
        matching: find.byType(SettingsSwitchTile),
      );
      expect(tester.widget<SettingsSwitchTile>(systemEmail.first).value, isTrue, reason: 'security / subscriptions: email on');
      await tester.tap(systemEmail.first);
      await tester.pump();
      expect(tester.widget<SettingsSwitchTile>(systemEmail.first).value, isFalse);
      expect(server.writes, isEmpty);
      await tester.pump(const Duration(milliseconds: 700));
      await tester.pumpAndSettle();
      expect(server.writes, hasLength(1));
      expect(server.stored('security', 'email'), isFalse);
      expect(server.stored('price_alert', 'email'), isFalse);
    });

    testWidgets('the inbox note replaces the old "every channel off" warning', (tester) async {
      usePhoneSize(tester, height: 1600);
      await tester.pumpWidget(await testScope(const TestApp(home: NotificationPreferencesScreen())));
      await tester.pumpAndSettle();
      expect(find.textContaining('every channel off'), findsNothing);
      await scrollTo(tester, find.text('Every notification also appears in your inbox in the app.'));
      expect(find.text('Every notification also appears in your inbox in the app.'), findsOneWidget);
    });

    testWidgets('largest font in Arabic: no overflow', (tester) async {
      useLargeText(tester);
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(const TestApp(home: NotificationPreferencesScreen()), locale: 'ar'));
      await tester.pumpAndSettle();
      await tester.drag(find.byType(ListView), const Offset(0, -3000));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
    });
  });

  test('server preferences: a body without a matrix is a server error; the PUT keeps every known field', () {
    expect(() => NotificationPreferences.fromJson(const {'language': 'en'}), throwsFormatException);
    final doc = NotificationPreferences.fromJson(jsonDecode(jsonEncode(preferencesJson(
      language: 'en',
      quietHours: {'start': '23:00', 'end': '07:00', 'tz': 'Asia/Damascus'},
    ))));
    final body = doc.toPutBody();
    expect(body.keys, unorderedEquals(NotificationPreferences.putFields));
    expect(body['quiet_hours'], {'start': '23:00', 'end': '07:00', 'tz': 'Asia/Damascus'});
    expect(body.containsKey('updated_at'), isFalse);
  });
}
