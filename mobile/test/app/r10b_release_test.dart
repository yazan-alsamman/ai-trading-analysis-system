// R10b: نسخة Android جاهزة للنشر: اسم التطبيق (EN / AR من لغة الهاتف)، أيقونة
// التطبيق والإشعار من شعار Welcome، السيرفر الافتراضي، النسخة من pubspec، أدوات
// التطوير بالـ debug بس، "Simulate offline" محذوف، التوقيع برّا الـ repo، ولا
// cleartext ولا logs بالـ release.

import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_router.dart';
import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/app_info.dart';
import 'package:trading_app/core/debug_tools.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/dev/design_system_screen.dart';
import 'package:trading_app/features/notifications/models/push_message.dart';
import 'package:trading_app/features/settings/views/settings_screen.dart';

import '../../tool/launcher_icon/icon_geometry.dart';
import '../helpers/test_app.dart';

const _res = 'android/app/src/main/res';

String _read(String path) => File(path).readAsStringSync().replaceAll('\r\n', '\n');

/// عرض وطول PNG من الـ header (IHDR)
(int, int) _pngSize(String path) {
  final b = File(path).readAsBytesSync();
  int be(int o) => (b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3];
  expect(b.sublist(1, 4), 'PNG'.codeUnits, reason: path);
  return (be(16), be(20));
}

Future<void> _pumpSettings(WidgetTester tester, {required bool debugTools, String locale = 'en'}) async {
  usePhoneSize(tester, height: 1600);
  await tester.pumpWidget(await testScope(
    const TestApp(home: SettingsScreen()),
    locale: locale,
    overrides: [debugToolsEnabledProvider.overrideWithValue(debugTools)],
  ));
  await tester.pumpAndSettle();
}

void main() {
  group('Developer section: debug builds only', () {
    test('the switch follows the build mode (debug in tests)', () {
      final c = ProviderContainer();
      addTearDown(c.dispose);
      expect(c.read(debugToolsEnabledProvider), kDebugMode);
    });

    for (final (locale, developer, clear) in [
      ('en', 'Developer', 'Clear saved market data'),
      ('ar', 'المطوّر', 'مسح بيانات السوق المحفوظة'),
    ]) {
      testWidgets('release ($locale): no Developer section, no Clear saved market data', (tester) async {
        await _pumpSettings(tester, debugTools: false, locale: locale);
        expect(find.byType(SettingsScreen), findsOneWidget);
        expect(find.text(developer.toUpperCase()), findsNothing);
        expect(find.text(developer), findsNothing);
        expect(find.text(clear), findsNothing);
        expect(tester.takeException(), isNull);
      });

      testWidgets('debug ($locale): Developer has only Clear saved market data', (tester) async {
        await _pumpSettings(tester, debugTools: true, locale: locale);
        // Eyebrow بالإنجليزي بأحرف كبيرة
        expect(find.text(locale == 'en' ? developer.toUpperCase() : developer), findsOneWidget);
        expect(find.byIcon(Icons.delete_sweep_outlined), findsOneWidget);
        expect(find.byIcon(Icons.cloud_off_rounded), findsNothing, reason: 'Simulate offline is gone');
      });
    }

    testWidgets('release: the design gallery route does not exist (unknown route)', (tester) async {
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.designSystem),
        overrides: [debugToolsEnabledProvider.overrideWithValue(false)],
      ));
      await settleMocks(tester);
      expect(find.byType(DesignSystemScreen), findsNothing);
      expect(find.byType(UnknownRouteScreen), findsOneWidget);
    });

    testWidgets('debug: the design gallery route still opens', (tester) async {
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.designSystem),
        overrides: [debugToolsEnabledProvider.overrideWithValue(true)],
      ));
      await settleMocks(tester);
      expect(find.byType(DesignSystemScreen), findsOneWidget);
    });
  });

  group('"Simulate offline" is gone', () {
    test('no provider, toggle, strings or TODO(B12) left in lib/', () {
      for (final f in Directory('lib').listSync(recursive: true).whereType<File>()) {
        if (!f.path.endsWith('.dart')) continue;
        final text = f.readAsStringSync();
        for (final gone in ['simulatedOfflineProvider', 'simulateOffline', 'setSimulatedOffline', 'TODO(B12)']) {
          expect(text, isNot(contains(gone)), reason: '${f.path}: $gone');
        }
      }
    });
  });

  group('release logging', () {
    test('outside debug, debugPrint writes nothing', () {
      final original = debugPrint;
      addTearDown(() => debugPrint = original);
      final lines = <String?>[];
      debugPrint = (String? message, {int? wrapWidth}) => lines.add(message);

      silenceDebugLogsOutsideDebug(debug: true);
      debugPrint('kept in debug');
      expect(lines, ['kept in debug']);

      silenceDebugLogsOutsideDebug(debug: false);
      debugPrint('token=secret https://triad.blog/api/v1/users/me');
      expect(lines, ['kept in debug'], reason: 'release / profile: nothing reaches logcat');
    });

    test('main() silences the logs first; lib/ has no print()', () {
      expect(File('lib/main.dart').readAsStringSync(), contains('silenceDebugLogsOutsideDebug();'));
      final bare = RegExp(r'(^|[^\w.])print\(');
      for (final f in Directory('lib').listSync(recursive: true).whereType<File>()) {
        if (!f.path.endsWith('.dart')) continue;
        for (final line in f.readAsLinesSync()) {
          if (line.trimLeft().startsWith('//')) continue;
          expect(bare.hasMatch(line), isFalse, reason: '${f.path}: $line');
        }
      }
    });
  });

  group('default server + version', () {
    test('no dart-define: the app talks to https://triad.blog/api/v1 (the override still works)', () {
      final c = ProviderContainer();
      addTearDown(c.dispose);
      expect(c.read(apiConfigProvider).baseUrl, 'https://triad.blog/api/v1');
      expect(c.read(apiConfigProvider).webSocketUrl, 'wss://triad.blog/ws/market');
      expect(File('lib/core/network/api_config.dart').readAsStringSync(),
          contains("String.fromEnvironment('API_BASE_URL', defaultValue: serverBaseUrl)"));
    });

    test('AppInfo (sent as app_version to /me/devices) = pubspec version, at least 1.0.0+1', () {
      final line = File('pubspec.yaml').readAsLinesSync().firstWhere((l) => l.startsWith('version:'));
      final m = RegExp(r'^version:\s*(\d+)\.(\d+)\.(\d+)\+(\d+)\s*$').firstMatch(line)!;
      expect('${m[1]}.${m[2]}.${m[3]}', AppInfo.version);
      expect(m[4], AppInfo.build);
      final parts = [for (var i = 1; i <= 4; i++) int.parse(m[i]!)];
      expect(parts[0] >= 1 && parts[3] >= 1, isTrue, reason: 'never below 1.0.0+1');
      expect(AppInfo.version.length, lessThanOrEqualTo(32), reason: 'DeviceCreate.app_version ≤ 32');
    });
  });

  group('Android: app name + icons', () {
    final manifest = _read('android/app/src/main/AndroidManifest.xml');

    test('label from string resources: "AI Trading" / Arabic phone "التداول الذكي"', () {
      expect(manifest, contains('android:label="@string/app_name"'));
      expect(_read('$_res/values/strings.xml'), contains('<string name="app_name">AI Trading</string>'));
      expect(_read('$_res/values-ar/strings.xml'), contains('<string name="app_name">التداول الذكي</string>'));
    });

    test('adaptive icon (foreground + background + monochrome) and the round icon', () {
      expect(manifest, contains('android:icon="@mipmap/ic_launcher"'));
      expect(manifest, contains('android:roundIcon="@mipmap/ic_launcher_round"'));
      for (final name in ['ic_launcher', 'ic_launcher_round']) {
        final xml = _read('$_res/mipmap-anydpi-v26/$name.xml');
        expect(xml, contains('@drawable/ic_launcher_background'));
        expect(xml, contains('@drawable/ic_launcher_foreground'));
        expect(xml, contains('@drawable/ic_launcher_monochrome'));
      }
    });

    test('generated vectors are up to date with the Welcome logo geometry (tool/launcher_icon)', () {
      expect(_read('$_res/drawable/ic_launcher_background.xml'), backgroundVector());
      expect(_read('$_res/drawable/ic_launcher_foreground.xml'), foregroundVector());
      expect(_read('$_res/drawable/ic_launcher_monochrome.xml'), monochromeVector());
      expect(_read('$_res/drawable/ic_stat_notify.xml'), notifyVector());
      expect(_read('$_res/mipmap-anydpi-v26/ic_launcher.xml'), adaptiveIconXml());
      // ألوان الشعار: ذهبي للشموع، بنفسجي للتوقّع، بلاطة الثيم الغامق
      expect(foregroundVector(), allOf(contains('#FFE2BD72'), contains('#FFB9A0FF')));
      expect(backgroundVector(), contains('#FF13131A'));
    });

    test('the logo stays inside the 66 dp safe zone of the 108 dp icon', () {
      final r = maxRadiusFromCentre() * kAdaptivePlacement.scale;
      expect(r, lessThanOrEqualTo(kSafeZoneRadius));
      expect(r, greaterThan(24), reason: 'not lost in the middle either');
      final centre = kAdaptivePlacement.map(glyphBounds().center);
      expect((centre - const Offset(54, 54)).distance, lessThan(0.01));
    });

    test('legacy PNGs at every density (48 dp), square + round', () {
      for (final (density, px) in [('mdpi', 48), ('hdpi', 72), ('xhdpi', 96), ('xxhdpi', 144), ('xxxhdpi', 192)]) {
        for (final name in ['ic_launcher', 'ic_launcher_round']) {
          expect(_pngSize('$_res/mipmap-$density/$name.png'), (px, px), reason: '$density $name');
        }
      }
    });

    test('notification small icon: white logo silhouette, FCM default + flutter_local_notifications', () {
      final icon = _read('$_res/drawable/ic_stat_notify.xml');
      final colours = RegExp(r'android:(fill|stroke)Color="(#[0-9A-F]{8})"').allMatches(icon).map((m) => m[2]).toSet();
      expect(colours, {'#FFFFFFFF'}, reason: 'one colour, the system tints it');
      expect(File('$_res/drawable/ic_stat_notification.xml').existsSync(), isFalse, reason: 'old bell removed');
      expect(manifest, contains('android:resource="@drawable/ic_stat_notify"'));
      expect(kPushSmallIcon, 'ic_stat_notify');
      // N2: الإعدادات بملف واحد، والتنفيذ الحقيقي بيستعملها
      expect(File('lib/features/notifications/data/local_push_notifications.dart').readAsStringSync(),
          contains('AndroidInitializationSettings(kPushSmallIcon)'));
      expect(File('lib/features/notifications/data/firebase_push_platform.dart').readAsStringSync(),
          contains('settings: pushInitializationSettings'));
    });

    test('notification colour = brand gold #E2BD72 everywhere (N2: no light / dark split)', () {
      expect(manifest, contains('android:resource="@color/notification_accent"'));
      expect(_read('$_res/values/colors.xml'), contains('<color name="notification_accent">#E2BD72</color>'));
      expect(File('$_res/values-night/colors.xml').existsSync(), isFalse);
    });
  });

  group('Android: release signing + hardening', () {
    test('release signs with android/key.properties, else the debug key + one warning line', () {
      final gradle = _read('android/app/build.gradle.kts');
      expect(gradle, contains('rootProject.file("key.properties")'));
      for (final key in ['storeFile', 'storePassword', 'keyAlias', 'keyPassword']) {
        expect(gradle, contains('keyProperty("$key")'));
      }
      expect(gradle, contains('signingConfigs.getByName(if (hasReleaseKey) "release" else "debug")'));
      expect(gradle, contains('release signed with the DEBUG key: create android/key.properties'));
      expect(gradle, isNot(contains('storePassword = "')), reason: 'no password in the repo');
    });

    test('.gitignore keeps every signing secret out of git', () {
      final lines = File('.gitignore').readAsLinesSync().map((l) => l.trim()).toSet();
      for (final pattern in ['android/key.properties', '*.jks', '*.keystore', 'android/app/google-services.json']) {
        expect(lines, contains(pattern), reason: pattern);
      }
    });

    test('release: no cleartext, no debug-only permission in the main manifest', () {
      final manifest = _read('android/app/src/main/AndroidManifest.xml');
      final config = _read('$_res/xml/network_security_config.xml');
      expect(config, contains('<base-config cleartextTrafficPermitted="false" />'));
      expect(config, isNot(contains('domain-config')));
      expect(manifest, isNot(contains('usesCleartextTraffic')));
      final permissions = RegExp(r'uses-permission android:name="([^"]+)"').allMatches(manifest).map((m) => m[1]).toSet();
      expect(permissions, {'android.permission.INTERNET', 'android.permission.POST_NOTIFICATIONS'});
    });

    test('the server is HTTPS only', () {
      expect(Uri.parse(ApiConfig.serverBaseUrl).scheme, 'https');
    });
  });
}
