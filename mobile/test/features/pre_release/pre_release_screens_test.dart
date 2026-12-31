import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/format/unit_text.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/connectivity_source.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/not_advice_notice.dart';
import 'package:trading_app/features/calendar/data/calendar_repository.dart';
import 'package:trading_app/features/calendar/views/calendar_screen.dart';
import 'package:trading_app/features/calendar/widgets/calendar_event_row.dart';
import 'package:trading_app/features/calendar/widgets/calendar_home_card.dart';
import 'package:trading_app/features/home/views/home_screen.dart';
import 'package:trading_app/features/markets/widgets/price_chart.dart';
import 'package:trading_app/features/pre_release/data/pre_release_repository.dart';
import 'package:trading_app/features/pre_release/widgets/pre_release_banner.dart';
import 'package:trading_app/features/pre_release/widgets/pre_release_calendar_line.dart';
import 'package:trading_app/features/pre_release/widgets/pre_release_help_sheet.dart';
import 'package:trading_app/features/volatility/widgets/expected_move_card.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_calendar.dart';
import '../../helpers/fake_pre_release.dart';
import '../../helpers/test_app.dart';

// MOBILE-PRE-RELEASE: تنبيه الـ Home (المكان، الرسم ما بيصغر، كل حالة = مخفي بلا
// مسافة، التوقيت، التحديث كل 5 دقايق، الخلفية)، الشرح، وسطور التقويم - بالفاتح
// والغامق، بالعربي (RTL)، وبخط ×2. kTestNow = 14:05 UTC، الخبر 16:30 UTC.

final _releaseAt = DateTime.utc(2026, 10, 21, 16, 30);

Future<FakePreReleaseRepository> _pump(
  WidgetTester tester,
  FakePreReleaseRepository repo, {
  Widget? home,
  String locale = 'en',
  String theme = 'light',
  double height = 1200,
  DateTime Function()? clock,
  List<Override> overrides = const [],
}) async {
  await tester.pumpWidget(const SizedBox());
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    TestApp(home: home),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      preReleaseRepositoryProvider.overrideWithValue(repo),
      if (clock != null) preReleaseClockProvider.overrideWithValue(clock),
      ...overrides,
    ],
  ));
  await tester.pumpAndSettle();
  return repo;
}

/// كل نصوص [finder] بلا علامات العزل
String _texts(WidgetTester tester, Finder finder) => stripBidiIsolates([
      for (final t in tester.widgetList<Text>(find.descendant(of: finder, matching: find.byType(Text), skipOffstage: false)))
        t.data ?? t.textSpan!.toPlainText(),
    ].join('\n'));

String _banner(WidgetTester tester) => _texts(tester, find.byType(PreReleaseBanner, skipOffstage: false));

void _expectHidden(WidgetTester tester, {String? reason}) {
  final banner = find.byType(PreReleaseBanner, skipOffstage: false);
  expect(_banner(tester), isEmpty, reason: reason);
  expect(tester.getSize(banner).height, 0, reason: reason);
}

void _go(WidgetTester tester, List<AppLifecycleState> states) =>
    states.forEach(tester.binding.handleAppLifecycleStateChanged);

FakeCalendarRepository _calendar() => FakeCalendarRepository(rows: [
      calendarEventJson(key: 'cpi', title: 'CPI m/m', at: _releaseAt),
      calendarEventJson(key: 'core', title: 'Core CPI m/m', at: _releaseAt),
      calendarEventJson(key: 'other', title: 'Retail Sales m/m', at: _releaseAt),
      calendarEventJson(key: 'later', title: 'CPI m/m', at: DateTime.utc(2026, 10, 22, 12, 30)),
    ]);

void main() {
  final en = AppLocalizations(const Locale('en'));

  group('Home banner', () {
    testWidgets('chart → banner → expected move → calendar; the chart keeps its height', (tester) async {
      await _pump(tester, FakePreReleaseRepository());
      final chartBefore = tester.getSize(find.byType(PriceChart)).height;

      await _pump(tester, FakePreReleaseRepository(preReleaseJson()));
      final chart = tester.getRect(find.byType(PriceChart));
      expect(chart.height, chartBefore);
      await tester.ensureVisible(find.byType(PreReleaseBanner));
      await tester.pumpAndSettle();
      double top(Type t) => tester.getRect(find.byType(t, skipOffstage: false)).top;
      double bottom(Type t) => tester.getRect(find.byType(t, skipOffstage: false)).bottom;
      expect(top(PreReleaseBanner), greaterThanOrEqualTo(bottom(PriceChart) - 1));
      expect(top(ExpectedMoveCard), greaterThanOrEqualTo(bottom(PreReleaseBanner) - 1));
      expect(top(CalendarHomeCard), greaterThanOrEqualTo(bottom(ExpectedMoveCard) - 1));

      final text = _banner(tester);
      expect(text, contains('Core CPI m/m at '));
      expect(text, contains('Gold usually moves 8.4–21 USD in the hour after (typical 13 USD).'));
      expect(text, contains(en.preRelNoDirection));
      expect(text, contains(en.preRelProvisional));
    });

    testWidgets('status ok: no "may change" note', (tester) async {
      await _pump(tester, FakePreReleaseRepository(preReleaseJson(clusters: [preReleaseClusterJson(status: 'ok')])));
      expect(_banner(tester), contains('21 USD'));
      expect(_banner(tester), isNot(contains(en.preRelProvisional)));
    });

    for (final status in ['disabled', 'not_ready', 'something_new']) {
      testWidgets('$status: no banner and no space', (tester) async {
        final repo = await _pump(tester, FakePreReleaseRepository(preReleaseJson(status: status)));
        expect(repo.calls, 1);
        _expectHidden(tester);
        expect(tester.takeException(), isNull);
      });
    }

    for (final status in ['hidden_coverage', 'no_lead', 'no_bars']) {
      testWidgets('cluster $status: no banner, no numbers', (tester) async {
        await _pump(tester, FakePreReleaseRepository(preReleaseJson(clusters: [preReleaseClusterJson(status: status)])));
        _expectHidden(tester);
      });
    }

    testWidgets('errors: hidden without a message', (tester) async {
      for (final error in <Object>[
        const ApiException(ApiErrorKind.server, statusCode: 503),
        const ApiException(ApiErrorKind.server, statusCode: 500),
        const ApiException(ApiErrorKind.forbidden, statusCode: 403),
        const ApiException(ApiErrorKind.notFound, statusCode: 404),
        const ApiException(ApiErrorKind.network),
        const ApiException(ApiErrorKind.timeout),
      ]) {
        await _pump(tester, FakePreReleaseRepository(preReleaseJson())..error = error);
        _expectHidden(tester, reason: '$error');
        expect(tester.takeException(), isNull);
      }
    });

    testWidgets('timing: appears within 6 hours, disappears a minute after the release', (tester) async {
      var now = _releaseAt.subtract(const Duration(hours: 6, minutes: 3));
      final repo = await _pump(tester, FakePreReleaseRepository(preReleaseJson()), clock: () => now);
      _expectHidden(tester, reason: 'more than 6 hours away');

      now = now.add(const Duration(minutes: 5));
      await tester.pump(const Duration(minutes: 5));
      await tester.pumpAndSettle();
      expect(_banner(tester), contains('21 USD'));
      expect(repo.calls, 2);

      now = _releaseAt.subtract(const Duration(minutes: 1));
      await tester.pump(const Duration(minutes: 5));
      await tester.pumpAndSettle();
      expect(_banner(tester), contains('21 USD'));
      // الخبر بيخلص قبل الخمس دقايق الجاية: الكرت بيختفي بوقته
      now = _releaseAt.add(const Duration(minutes: 1));
      await tester.pump(const Duration(minutes: 2));
      await tester.pumpAndSettle();
      _expectHidden(tester, reason: 'released');
    });

    testWidgets('refreshes every 5 minutes; a 503 hides the old numbers and the next try brings them back', (tester) async {
      var now = kTestNow;
      final repo = await _pump(tester, FakePreReleaseRepository(preReleaseJson()), clock: () => now);
      Future<void> pass(Duration d) async {
        now = now.add(d);
        await tester.pump(d);
        await tester.pumpAndSettle();
      }

      await pass(const Duration(minutes: 4));
      expect(repo.calls, 1);
      repo.error = const ApiException(ApiErrorKind.server, statusCode: 503);
      await pass(const Duration(minutes: 1));
      expect(repo.calls, 2);
      _expectHidden(tester);
      repo.error = null;
      await pass(const Duration(minutes: 5));
      expect(repo.calls, 3);
      expect(_banner(tester), contains('21 USD'));
    });

    testWidgets('429: waits for a longer Retry-After', (tester) async {
      final repo = await _pump(
        tester,
        FakePreReleaseRepository(preReleaseJson())
          ..error = const ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(minutes: 8)),
      );
      await tester.pump(const Duration(minutes: 6));
      expect(repo.calls, 1);
      await tester.pump(const Duration(minutes: 2));
      expect(repo.calls, 2);
    });

    testWidgets('background: no polling; resume asks again', (tester) async {
      final repo = await _pump(tester, FakePreReleaseRepository(preReleaseJson()));
      _go(tester, const [AppLifecycleState.inactive, AppLifecycleState.hidden, AppLifecycleState.paused]);
      await tester.pump(const Duration(minutes: 20));
      expect(repo.calls, 1);
      _go(tester, const [AppLifecycleState.hidden, AppLifecycleState.inactive, AppLifecycleState.resumed]);
      await tester.pumpAndSettle();
      expect(repo.calls, 2);
      expect(_banner(tester), contains('21 USD'));
    });

    testWidgets('another tab: no polling; back within 5 minutes reuses the answer', (tester) async {
      var now = kTestNow;
      final repo = await _pump(tester, FakePreReleaseRepository(preReleaseJson()), clock: () => now);
      Future<void> tab(String label) async {
        await tester.tap(find.descendant(of: find.byType(NavigationBar), matching: find.text(label)));
        await tester.pumpAndSettle();
      }

      await tab(en.navProfile);
      expect(find.byType(HomeScreen), findsNothing);
      await tab(en.navHome);
      expect(repo.calls, 1);
      expect(_banner(tester), contains('21 USD'));

      await tab(en.navProfile);
      now = now.add(const Duration(minutes: 20));
      await tester.pump(const Duration(minutes: 20));
      expect(repo.calls, 1);
      await tab(en.navHome);
      expect(repo.calls, 2);
    });

    testWidgets('offline: no request, hidden; loads when back online', (tester) async {
      final device = FakeConnectivitySource(NetworkStatus.offline);
      final repo = await _pump(
        tester,
        FakePreReleaseRepository(preReleaseJson()),
        home: const Scaffold(body: PreReleaseBanner()),
        overrides: [
          connectivitySourceProvider.overrideWithValue(device),
          networkStatusProvider.overrideWith(() => NetworkStatusViewModel(initial: NetworkStatus.offline)),
        ],
      );
      expect(repo.calls, 0);
      _expectHidden(tester);
      device.emit(NetworkStatus.online);
      await tester.pumpAndSettle();
      expect(repo.calls, 1);
      expect(_banner(tester), contains('21 USD'));
    });

    testWidgets('one screen-reader button; tap opens the help sheet with the server label', (tester) async {
      final handle = tester.ensureSemantics();
      await _pump(tester, FakePreReleaseRepository(preReleaseJson()), home: const Scaffold(body: PreReleaseBanner()));
      final node = find.bySemanticsLabel(RegExp(r'Core CPI m/m at .*8\.4–21 USD.*No direction'));
      expect(node, findsOneWidget);
      expect(tester.getSize(find.byType(PreReleaseBanner)).height, greaterThanOrEqualTo(48));
      handle.dispose();

      await tester.tap(find.byType(PreReleaseBanner));
      await tester.pumpAndSettle();
      final sheet = find.byType(PreReleaseHelpSheet);
      expect(sheet, findsOneWidget);
      final text = _texts(tester, sheet);
      expect(text, contains(kPreReleaseServerLabel));
      expect(text, contains('Released together:\nCore CPI m/m\nCPI m/m'));
      expect(text, contains(en.preRelDirectionExplain));
      expect(text, contains(en.preRelProvisionalExplain));
      expect(find.descendant(of: sheet, matching: find.byType(NotAdviceNotice)), findsOneWidget);
      await tester.tap(find.byIcon(Icons.close_rounded));
      await tester.pumpAndSettle();
      expect(sheet, findsNothing);
    });

    testWidgets('Arabic: natural copy, Western digits', (tester) async {
      await _pump(tester, FakePreReleaseRepository(preReleaseJson()), locale: 'ar');
      final text = _banner(tester);
      expect(text, contains('Core CPI m/m الساعة '));
      expect(text, contains('يتحرك الذهب عادةً بين 8.4 و21 دولارًا خلال الساعة التالية للخبر (المعتاد 13 دولارًا).'));
      expect(text, contains('دون تحديد الاتجاه.'));
      expect(RegExp('[\u0660-\u0669\u06F0-\u06F9]').hasMatch(text), isFalse);
    });
  });

  group('Calendar rows', () {
    Future<FakePreReleaseRepository> pumpCalendar(WidgetTester tester, FakePreReleaseRepository repo, {String locale = 'en'}) =>
        _pump(
          tester,
          repo,
          home: const CalendarScreen(),
          locale: locale,
          height: 1800,
          overrides: [calendarRepositoryProvider.overrideWithValue(_calendar())],
        );

    testWidgets('only rows with the same minute and title get the range; one note at the end', (tester) async {
      final handle = tester.ensureSemantics();
      await pumpCalendar(tester, FakePreReleaseRepository(preReleaseJson()));
      expect(find.byType(CalendarEventRow), findsNWidgets(4));
      expect(find.byType(PreReleaseCalendarLine), findsNWidgets(2));
      for (final line in find.byType(PreReleaseCalendarLine).evaluate()) {
        final text = _texts(tester, find.byWidget(line.widget));
        expect(text, contains('8.4–21 USD'));
        expect(text, contains(en.preRelProvisional));
      }
      expect(find.bySemanticsLabel(RegExp(r'Core CPI m/m.*8\.4–21 USD', dotAll: true)), findsOneWidget);
      expect(find.byType(PreReleaseCalendarNote), findsOneWidget);
      expect(find.byType(NotAdviceNotice), findsOneWidget);
      handle.dispose();
    });

    testWidgets('disabled, hidden cluster or 503: rows as before, no note', (tester) async {
      for (final repo in [
        FakePreReleaseRepository(),
        FakePreReleaseRepository(preReleaseJson(status: 'not_ready')),
        FakePreReleaseRepository(preReleaseJson(clusters: [preReleaseClusterJson(status: 'hidden_coverage')])),
        FakePreReleaseRepository(preReleaseJson())..error = const ApiException(ApiErrorKind.server, statusCode: 503),
      ]) {
        await pumpCalendar(tester, repo);
        expect(find.byType(CalendarEventRow), findsNWidgets(4));
        expect(find.byType(PreReleaseCalendarLine), findsNothing);
        expect(find.byType(PreReleaseCalendarNote), findsNothing);
        expect(tester.takeException(), isNull);
      }
    });
  });

  group('themes, languages, text scale 2.0', () {
    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('$locale $theme: banner, sheet and calendar without overflow', (tester) async {
          tester.platformDispatcher.textScaleFactorTestValue = 2;
          addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
          final repo = FakePreReleaseRepository(preReleaseJson());
          await _pump(tester, repo, home: const Scaffold(body: SingleChildScrollView(child: PreReleaseBanner())), locale: locale, theme: theme);
          expect(_banner(tester), contains('21'));
          await tester.tap(find.byType(PreReleaseBanner));
          await tester.pumpAndSettle();
          expect(find.byType(PreReleaseHelpSheet), findsOneWidget);
          expect(tester.takeException(), isNull);

          await _pump(
            tester,
            repo,
            home: const CalendarScreen(),
            locale: locale,
            theme: theme,
            height: 4000,
            overrides: [calendarRepositoryProvider.overrideWithValue(_calendar())],
          );
          expect(find.byType(PreReleaseCalendarLine), findsNWidgets(2));
          expect(tester.takeException(), isNull);
        });
      }
    }
  });

  test('every pre-release key exists in English and Arabic', () {
    Set<String> keys(String code) => AppLocalizations.keysFor(code).where((k) => k.startsWith('preRel')).toSet();
    expect(keys('en'), hasLength(11));
    expect(keys('ar'), keys('en'));
  });
}
