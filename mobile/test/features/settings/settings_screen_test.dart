// اختبارات Settings (Stage B): المظهر، اللغة، رأس المال والحدود، Developer،
// وتفضيلات الإشعارات.

import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/settings_group.dart';
import 'package:trading_app/features/notifications/models/notification_preferences.dart';
import 'package:trading_app/features/notifications/views/notification_preferences_screen.dart';
import 'package:trading_app/features/risk/data/risk_limits_repository.dart';
import 'package:trading_app/features/risk/models/risk_limits.dart';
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
        expect(find.text(locale == 'en' ? 'Capital & risk limits' : 'رأس المال وحدود المخاطرة'), findsOneWidget);
        // "Simulate offline" باقي لحد B12 (debug بس)
        expect(find.text(locale == 'en' ? 'Simulate offline' : 'محاكاة عدم الاتصال'), findsOneWidget);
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

  group('Capital & risk limits', () {
    testWidgets('summary says the capital is not set by default', (tester) async {
      await pumpSettings(tester);
      expect(find.text('Capital not set · 1% per trade · 3% a day'), findsOneWidget);
    });

    testWidgets('the sheet saves new limits, persists them and confirms', (tester) async {
      await pumpSettings(tester, height: 1400);
      await tester.tap(find.text('Capital & risk limits'));
      await tester.pumpAndSettle();

      final fields = find.byType(TextField);
      await tester.enterText(fields.at(0), '25000');
      await tester.enterText(fields.at(1), '0.5');
      await tester.enterText(fields.at(2), '2');
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();

      expect(find.text('Risk limits saved'), findsOneWidget);
      expect(find.text('USD 25,000.00 · 0.5% per trade · 2% a day'), findsOneWidget);
      final saved = containerOf(tester).read(riskLimitsProvider);
      expect(saved, const RiskLimits(capital: 25000, maxRiskPerTradePct: 0.5, dailyLossLimitPct: 2));
      final prefs = await SharedPreferences.getInstance();
      expect(jsonDecode(prefs.getString(LocalRiskLimitsRepository.storageKey)!)['capital'], 25000);
    });

    testWidgets('invalid values show errors and nothing is saved', (tester) async {
      await pumpSettings(tester, height: 1400);
      await tester.tap(find.text('Capital & risk limits'));
      await tester.pumpAndSettle();

      final fields = find.byType(TextField);
      await tester.enterText(fields.at(1), '25');
      await tester.enterText(fields.at(2), '0.1');
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();

      expect(find.text('Enter a value from 0.1% to 10%'), findsOneWidget);
      expect(find.text('Enter a value from 0.5% to 20%'), findsOneWidget);
      expect(containerOf(tester).read(riskLimitsProvider), RiskLimits.defaults);

      // الحد اليومي أصغر من مخاطرة الصفقة
      await tester.enterText(fields.at(1), '2');
      await tester.enterText(fields.at(2), '1');
      await tester.pumpAndSettle();
      expect(find.text('The daily limit must be at least the risk per trade'), findsOneWidget);
    });

    testWidgets('saved limits are read back on the next launch', (tester) async {
      await pumpSettings(tester, prefs: {
        LocalRiskLimitsRepository.storageKey:
            jsonEncode(const RiskLimits(capital: 5000, maxRiskPerTradePct: 2, dailyLossLimitPct: 6).toJson()),
      });
      expect(find.text('USD 5,000.00 · 2% per trade · 6% a day'), findsOneWidget);
    });
  });

  // R6d: التفضيلات على الخادم (الوهمي بـ testScope)؛ بلا "In the app" وبلا Push
  group('Notification preferences', () {
    testWidgets('opens from Settings with the channels and the three kinds (no promotions, no Push, no In the app)',
        (tester) async {
      await pumpSettings(tester, height: 1600);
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
