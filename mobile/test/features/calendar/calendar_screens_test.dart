import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/database/cache_support.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/feedback_states.dart';
import 'package:trading_app/features/calendar/data/calendar_repository.dart';
import 'package:trading_app/features/calendar/views/calendar_event_screen.dart';
import 'package:trading_app/features/calendar/views/calendar_screen.dart';
import 'package:trading_app/features/calendar/widgets/calendar_event_row.dart';
import 'package:trading_app/features/calendar/widgets/calendar_home_card.dart';
import 'package:trading_app/features/calendar/widgets/release_chart.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_calendar.dart';
import '../../helpers/test_app.dart';

// MOBILE-CALENDAR: القائمة (الأيام، اليوم، الأرقام)، كل حالة (فاضي، 422، 503،
// offline، 429، 401)، التصفية (بالذاكرة طول الجلسة)، تفاصيل الحدث والسجل والرسم،
// كرت الـ Home - بالفاتح والغامق، بالعربي (RTL)، وبخط ×2.

AppLocalizations _l10n(String code) => AppLocalizations(Locale(code));

/// kTestNow = الأربعاء 21 تشرين الأول 2026 14:05 UTC؛ 12:30 UTC بيضل بنفس اليوم المحلي
List<Map<String, Object?>> _week() => [
      calendarEventJson(
        key: 'retail',
        title: 'Retail Sales m/m',
        impact: 'medium',
        at: DateTime.utc(2026, 10, 20, 12, 30),
        actual: '0.5%',
        forecast: '0.3%',
        previous: '0.2%',
        actualValue: 0.5,
        forecastValue: 0.3,
        previousValue: 0.2,
      ),
      calendarEventJson(key: 'cpi', title: 'CPI m/m', at: DateTime.utc(2026, 10, 21, 12, 30), forecast: '0.2%', previous: '0.4%'),
      calendarEventJson(key: 'claims', title: 'Unemployment Claims', at: DateTime.utc(2026, 10, 22, 12, 30)),
      calendarEventJson(key: 'eur', title: 'German ifo', currency: 'EUR', at: DateTime.utc(2026, 10, 22, 8)),
      calendarEventJson(key: 'bank', title: 'Bank Holiday', impact: 'holiday', noTime: true, timeLabel: 'All Day', day: '2026-10-23'),
    ];

Future<FakeCalendarRepository> _pump(
  WidgetTester tester,
  Widget home, {
  FakeCalendarRepository? repo,
  String locale = 'en',
  String theme = 'light',
  double height = 1600,
  List<Override> overrides = const [],
}) async {
  final server = repo ?? FakeCalendarRepository(rows: _week());
  await tester.pumpWidget(const SizedBox());
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    TestApp(home: home),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [calendarRepositoryProvider.overrideWithValue(server), ...overrides],
  ));
  await tester.pumpAndSettle();
  return server;
}

/// يمرّر لآخر القائمة خطوة خطوة ويتأكد ما في استثناء (overflow مثلًا)
Future<void> _scrollThrough(WidgetTester tester) async {
  final pos = tester.state<ScrollableState>(find.byType(Scrollable).last).position;
  pos.jumpTo(0);
  await tester.pump();
  while (pos.pixels < pos.maxScrollExtent) {
    pos.jumpTo((pos.pixels + 200).clamp(0, pos.maxScrollExtent));
    await tester.pump();
    expect(tester.takeException(), isNull);
  }
}

void main() {
  final en = _l10n('en');
  final ar = _l10n('ar');

  group('calendar list', () {
    testWidgets('default filter: USD, high + medium, grouped by day with Today, figures and outcome', (tester) async {
      final repo = await _pump(tester, const CalendarScreen());

      final query = repo.queries.single;
      expect(query.currencies, 'USD');
      expect(query.minImpact.api, 'medium');

      expect(find.text('Retail Sales m/m'), findsOneWidget);
      expect(find.text('CPI m/m'), findsOneWidget);
      expect(find.text('Unemployment Claims'), findsOneWidget);
      // EUR والعطلة برّا التصفية الافتراضية
      expect(find.text('German ifo'), findsNothing);
      expect(find.text('Bank Holiday'), findsNothing);
      expect(find.textContaining(en.calToday), findsWidgets);
      expect(find.textContaining(en.calActualValue('0.5%')), findsOneWidget);
      expect(find.text(en.calAboveForecast), findsOneWidget);
      // بلا رقم فعلي: ما في حكم
      expect(find.text(en.calBelowForecast), findsNothing);
      expect(find.text(en.calImpactHigh), findsWidgets);
      expect(find.text(en.calImpactMedium), findsWidgets);
      expect(find.byTooltip(en.calJumpToday), findsOneWidget);
    });

    testWidgets('a row opens the release details', (tester) async {
      await _pump(tester, const CalendarScreen());
      await tester.tap(find.text('CPI m/m'));
      await tester.pumpAndSettle();
      expect(find.byType(CalendarEventScreen), findsOneWidget);
      expect(find.text(en.calEventTitle), findsOneWidget);
    });

    testWidgets('empty week: calm empty state with Change filters', (tester) async {
      await _pump(tester, const CalendarScreen(), repo: FakeCalendarRepository());
      expect(find.text(en.calEmptyTitle), findsOneWidget);
      await tester.tap(find.text(en.calChangeFilters));
      await tester.pumpAndSettle();
      expect(find.text(en.calApply), findsOneWidget);
    });

    testWidgets('422 range error: server dates message + Change filters', (tester) async {
      final repo = FakeCalendarRepository()
        ..error = const ApiException(ApiErrorKind.validation, statusCode: 422, message: 'at most 31 days per request');
      await _pump(tester, const CalendarScreen(), repo: repo);
      expect(find.text(en.calErrRange), findsOneWidget);
      expect(find.text(en.calChangeFilters), findsOneWidget);
    });

    testWidgets('503: calm "paused" message, no error state', (tester) async {
      final repo = FakeCalendarRepository()..error = const ApiException(ApiErrorKind.server, statusCode: 503);
      await _pump(tester, const CalendarScreen(), repo: repo);
      expect(find.text(en.calUnavailableTitle), findsOneWidget);
      expect(find.byType(ErrorState), findsNothing);
      expect(tester.takeException(), isNull);
    });

    testWidgets('offline with nothing saved: offline state', (tester) async {
      final repo = FakeCalendarRepository()..error = const NoSavedDataException();
      await _pump(tester, const CalendarScreen(), repo: repo);
      expect(find.text(en.offlineBannerTitle), findsOneWidget);
      expect(find.text(en.calOfflineNoCache), findsOneWidget);
    });

    testWidgets('429 shows the wait; Try again reloads', (tester) async {
      final repo = FakeCalendarRepository(rows: _week())
        ..error = const ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(seconds: 30));
      await _pump(tester, const CalendarScreen(), repo: repo);
      expect(find.text(en.apiErrRateLimitedIn(30)), findsOneWidget);
      repo.error = null;
      await tester.tap(find.text(en.tryAgain));
      await tester.pumpAndSettle();
      expect(find.text('CPI m/m'), findsOneWidget);
    });

    testWidgets('401 / 403: message without Try again', (tester) async {
      final repo = FakeCalendarRepository()..error = const ApiException(ApiErrorKind.unauthorized, statusCode: 401);
      await _pump(tester, const CalendarScreen(), repo: repo);
      expect(find.text(en.calErrSession), findsOneWidget);
      expect(find.text(en.tryAgain), findsNothing);

      repo.error = const ApiException(ApiErrorKind.forbidden, statusCode: 403);
      await _pump(tester, const CalendarScreen(), repo: repo);
      expect(find.text(en.calErrForbidden), findsOneWidget);
    });
  });

  group('filters', () {
    testWidgets('All currencies + holidays → new query, kept in memory for the session', (tester) async {
      final repo = await _pump(tester, const CalendarScreen());
      await tester.tap(find.byTooltip(en.calFilters));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(ChoiceChip, en.calCurrencyAll));
      await tester.tap(find.widgetWithText(FilterChip, en.calImpactHoliday));
      await tester.pump();
      await tester.ensureVisible(find.text(en.calApply));
      await tester.tap(find.text(en.calApply));
      await tester.pumpAndSettle();

      expect(repo.queries.last.currencies, 'ALL');
      expect(repo.queries.last.minImpact.api, 'holiday');
      expect(find.text('German ifo'), findsOneWidget);
      expect(find.text('Bank Holiday'), findsOneWidget);
      expect(find.text(en.calAllDay), findsOneWidget);

      // نطلع ونرجع: نفس التصفية
      testRouter(tester).go('/home/notifications');
      await tester.pumpAndSettle();
      expect(find.byType(CalendarScreen), findsNothing);
      testRouter(tester).go('/home/calendar');
      await tester.pumpAndSettle();
      expect(repo.queries.last.currencies, 'ALL');
      expect(find.text(en.calCurrencyAll), findsOneWidget);
    });

    testWidgets('the last impact level cannot be removed', (tester) async {
      await _pump(tester, const CalendarScreen());
      await tester.tap(find.byTooltip(en.calFilters));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(FilterChip, en.calImpactHigh));
      await tester.tap(find.widgetWithText(FilterChip, en.calImpactMedium));
      await tester.pump();
      expect(find.text(en.calImpactPickOne), findsOneWidget);
      final medium = tester.widget<FilterChip>(find.widgetWithText(FilterChip, en.calImpactMedium));
      expect(medium.selected, isTrue);
    });

    testWidgets('next week sends the following Monday', (tester) async {
      final repo = await _pump(tester, const CalendarScreen());
      await tester.tap(find.byTooltip(en.calFilters));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(ChoiceChip, en.calNextWeek));
      await tester.ensureVisible(find.text(en.calApply));
      await tester.tap(find.text(en.calApply));
      await tester.pumpAndSettle();
      expect(repo.queries.last.start.toLocal(), DateTime(2026, 10, 26));
      expect(find.text(en.calEmptyTitle), findsOneWidget);
      expect(find.byTooltip(en.calJumpToday), findsNothing);
    });
  });

  group('release details', () {
    Map<String, List<Map<String, Object?>>> history(int withActual) => {
          'cpi': [
            calendarEventJson(key: 'cpi', forecast: '0.2%', fetchedAt: DateTime.utc(2026, 10, 14)),
            for (var i = 0; i < withActual; i++)
              calendarEventJson(
                key: 'cpi',
                forecast: '0.2%',
                previous: '0.4%',
                actual: '0.${i + 1}%',
                actualValue: (i + 1) / 10,
                forecastValue: 0.2,
                previousValue: 0.4,
                fetchedAt: DateTime.utc(2026, 10, 21, 12, 30 + i),
              ),
          ],
        };

    testWidgets('latest version, history newest first, chart with 3 numbers', (tester) async {
      final repo = FakeCalendarRepository(rows: _week(), histories: history(3));
      await _pump(tester, const CalendarEventScreen(eventKey: 'cpi'), repo: repo);
      expect(repo.historyRequests, ['cpi']);
      expect(find.text('CPI m/m'), findsOneWidget);
      expect(find.text(en.calHistoryTitle), findsOneWidget);
      expect(find.text(en.calLatest), findsOneWidget);
      expect(find.byType(ReleaseChart), findsOneWidget);
      // 0.3 > 0.2
      expect(find.text(en.calAboveForecast), findsOneWidget);
      expect(find.textContaining(en.calActualValue('0.3%')), findsOneWidget);
    });

    testWidgets('fewer than 3 numbers: no chart', (tester) async {
      await _pump(tester, const CalendarEventScreen(eventKey: 'cpi'),
          repo: FakeCalendarRepository(rows: _week(), histories: history(2)));
      expect(find.byType(ReleaseChart), findsNothing);
      expect(find.text(en.calHistoryTitle), findsOneWidget);
    });

    testWidgets('404: event not found', (tester) async {
      final repo = FakeCalendarRepository()..historyError = const ApiException(ApiErrorKind.notFound, statusCode: 404);
      await _pump(tester, const CalendarEventScreen(eventKey: 'gone'), repo: repo);
      expect(find.text(en.calNotFoundTitle), findsOneWidget);
      expect(find.text(en.tryAgain), findsNothing);
    });

    testWidgets('no time and no figures: source label + the "no figures" line', (tester) async {
      final repo = FakeCalendarRepository(rows: [
        calendarEventJson(key: 'nfp', title: 'Non-Farm Employment Change', noTime: true, timeLabel: 'Tentative'),
      ]);
      await _pump(tester, const CalendarEventScreen(eventKey: 'nfp'), repo: repo);
      expect(find.textContaining(en.calTentative), findsWidgets);
      expect(find.text(en.calNoValue), findsNothing);
      expect(find.text(en.calNoFigures), findsOneWidget);
      expect(find.byType(ReleaseChart), findsNothing);
    });
  });

  group('Home card', () {
    testWidgets('shows the next high-impact release and opens the calendar', (tester) async {
      await tester.pumpWidget(const SizedBox());
      usePhoneSize(tester, height: 1200);
      final repo = FakeCalendarRepository(rows: _week());
      await tester.pumpWidget(await testScope(
        const TestApp(),
        overrides: [calendarRepositoryProvider.overrideWithValue(repo)],
      ));
      await tester.pumpAndSettle();

      // تحت رسم الذهب مباشرة: الرسم ما صغر، والصفحة بتنزل للكرت
      await tester.ensureVisible(find.byType(CalendarHomeCard));
      await tester.pumpAndSettle();
      expect(find.byType(CalendarHomeCard), findsOneWidget);
      expect(find.textContaining('Unemployment Claims'), findsOneWidget);
      // كرت الـ Home: دولار، مرتفع الأثر بس
      expect(repo.queries.first.minImpact.api, 'high');
      await tester.tap(find.byType(CalendarHomeCard));
      await tester.pumpAndSettle();
      expect(find.byType(CalendarScreen), findsOneWidget);
    });

    testWidgets('nothing coming up / error → the general hint', (tester) async {
      await tester.pumpWidget(const SizedBox());
      usePhoneSize(tester, height: 1200);
      await tester.pumpWidget(await testScope(const TestApp()));
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.byType(CalendarHomeCard));
      expect(find.text(en.calHomeNoneThisWeek), findsOneWidget);

      final failing = FakeCalendarRepository()..error = const ApiException(ApiErrorKind.server, statusCode: 503);
      await tester.pumpWidget(const SizedBox());
      await tester.pumpWidget(await testScope(
        const TestApp(),
        overrides: [calendarRepositoryProvider.overrideWithValue(failing)],
      ));
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.byType(CalendarHomeCard));
      expect(find.text(en.calHomeHint), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  });

  group('figures: speeches and upcoming releases', () {
    // kTestNow = الأربعاء 21 تشرين الأول 14:05 UTC
    final speech = calendarEventJson(key: 'speech', title: 'Fed Chair Powell Speaks', at: DateTime.utc(2026, 10, 21, 12, 30));
    final upcoming = calendarEventJson(
        key: 'nfp', title: 'Non-Farm Employment Change', at: DateTime.utc(2026, 10, 22, 12, 30), forecast: '180K', previous: '150K');
    final missed = calendarEventJson(key: 'old', title: 'Core PCE m/m', at: DateTime.utc(2026, 10, 20, 12, 30), forecast: '0.2%');
    FakeCalendarRepository repo() => FakeCalendarRepository(rows: [speech, upcoming, missed]);

    for (final (locale, large) in [('en', false), ('ar', false), ('en', true), ('ar', true)]) {
      final l10n = _l10n(locale);
      final tag = '$locale${large ? ', text ×2' : ''}';

      testWidgets('$tag: no figures at all → one quiet line, no "—" tiles', (tester) async {
        if (large) useLargeText(tester);
        await _pump(tester, const CalendarEventScreen(eventKey: 'speech'), repo: repo(), locale: locale);
        expect(find.text(l10n.calNoFigures), findsOneWidget);
        expect(find.text(l10n.calNoValue), findsNothing);
        expect(find.text(l10n.calActual), findsNothing);
        expect(tester.takeException(), isNull);
      });

      testWidgets('$tag: upcoming with forecast → tiles kept, "not released yet" under Actual', (tester) async {
        if (large) useLargeText(tester);
        await _pump(tester, const CalendarEventScreen(eventKey: 'nfp'), repo: repo(), locale: locale);
        expect(find.text(l10n.calNotReleasedYet), findsOneWidget);
        expect(find.text(l10n.calNoValue), findsNothing);
        expect(find.text(l10n.calActual), findsOneWidget);
        expect(find.text(l10n.calNoFigures), findsNothing);
        expect(tester.takeException(), isNull);
      });

      testWidgets('$tag: list row of a speech has no figures line', (tester) async {
        if (large) useLargeText(tester);
        await _pump(tester, const CalendarScreen(), repo: repo(), locale: locale);
        final row = find.ancestor(of: find.text('Fed Chair Powell Speaks'), matching: find.byType(CalendarEventRow));
        final texts = tester
            .widgetList<RichText>(find.descendant(of: row, matching: find.byType(RichText)))
            .map((w) => w.text.toPlainText())
            .join(' | ');
        for (final word in [l10n.calActual, l10n.calForecast, l10n.calPrevious]) {
          expect(texts.contains(word), isFalse, reason: texts);
        }
        // الحدث الجاي: المتوقع والسابق بس
        expect(find.textContaining(l10n.calForecastValue('')), findsWidgets);
        await _scrollThrough(tester);
      });
    }

    testWidgets('past release without actual keeps "—" (not "not released yet")', (tester) async {
      await _pump(tester, const CalendarEventScreen(eventKey: 'old'), repo: repo());
      expect(find.text(en.calNoValue), findsNWidgets(2));
      expect(find.text(en.calNotReleasedYet), findsNothing);
    });
  });

  group('dates in Arabic: weekday once, Western digits only', () {
    final indic = RegExp('[\u0660-\u0669\u06F0-\u06F9]');

    /// كل النصوص الظاهرة (Text و RichText)
    List<String> shownTexts(WidgetTester tester) => [
          for (final w in tester.widgetList<RichText>(find.byType(RichText))) w.text.toPlainText(),
        ];

    void expectWesternDigits(WidgetTester tester) {
      final bad = shownTexts(tester).where(indic.hasMatch).toList();
      expect(bad, isEmpty, reason: 'Arabic-Indic digits found: $bad');
    }

    // الاثنين 26 تشرين الأول 2026، 12:30 UTC (نفس اليوم المحلي بأغلب المناطق)
    final monday = DateTime.utc(2026, 10, 26, 12, 30);
    final repo = FakeCalendarRepository(
      rows: [..._week(), calendarEventJson(key: 'pmi', title: 'ISM Services PMI', at: monday)],
      histories: {
        'pmi': [
          calendarEventJson(key: 'pmi', title: 'ISM Services PMI', at: monday, forecast: '51.2', fetchedAt: DateTime.utc(2026, 10, 14, 9)),
          calendarEventJson(key: 'pmi', title: 'ISM Services PMI', at: monday, forecast: '51.5', fetchedAt: DateTime.utc(2026, 10, 19, 9)),
        ],
      },
    );

    testWidgets('detail date line shows the weekday once and Western digits', (tester) async {
      await _pump(tester, const CalendarEventScreen(eventKey: 'pmi'), repo: repo, locale: 'ar');
      final weekday = ar.weekdayName(DateTime.monday);
      final lines = shownTexts(tester).where((t) => t.contains(weekday)).toList();
      expect(lines, isNotEmpty);
      for (final line in lines) {
        expect(weekday.allMatches(line).length, 1, reason: 'weekday repeated in "$line"');
        expect(line, contains('26'));
      }
      // سجل التحديثات: "حُدّث 14 أكتوبر …" بأرقام لاتينية
      expect(shownTexts(tester).any((t) => t.contains('14')), isTrue);
      expectWesternDigits(tester);
    });

    testWidgets('list rows and day headers use Western digits', (tester) async {
      await _pump(tester, const CalendarScreen(), repo: repo, locale: 'ar');
      expect(shownTexts(tester).any((t) => t.contains('${ar.calYesterday}، 20')), isTrue);
      await _scrollThrough(tester);
      expectWesternDigits(tester);

      // فترة مخصّصة: تسمية الفترة بأرقام لاتينية كمان
      await tester.tap(find.byTooltip(ar.calFilters));
      await tester.pumpAndSettle();
      expectWesternDigits(tester);
    });

    testWidgets('Home card uses Western digits', (tester) async {
      await tester.pumpWidget(const SizedBox());
      usePhoneSize(tester, height: 1200);
      await tester.pumpWidget(await testScope(
        const TestApp(),
        locale: 'ar',
        overrides: [calendarRepositoryProvider.overrideWithValue(repo)],
      ));
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.byType(CalendarHomeCard));
      await tester.pumpAndSettle();
      final card = tester.widgetList<RichText>(find.descendant(of: find.byType(CalendarHomeCard), matching: find.byType(RichText)))
          .map((w) => w.text.toPlainText())
          .join(' ');
      expect(card, contains('Unemployment Claims'));
      expect(indic.hasMatch(card), isFalse, reason: card);
    });
  });

  group('Arabic, dark, text scale 2', () {
    for (final (locale, theme) in [('ar', 'dark'), ('en', 'dark'), ('ar', 'light')]) {
      testWidgets('$locale / $theme: list, sheet and details render without overflow', (tester) async {
        final l10n = _l10n(locale);
        useLargeText(tester);
        final repo = FakeCalendarRepository(rows: _week(), histories: {
          'cpi': [
            for (var i = 0; i < 3; i++)
              calendarEventJson(
                key: 'cpi',
                actual: '0.${i + 1}%',
                forecast: '0.2%',
                actualValue: (i + 1) / 10,
                forecastValue: 0.2,
                fetchedAt: DateTime.utc(2026, 10, 21, 12, 30 + i),
              ),
          ],
        });
        await _pump(tester, const CalendarScreen(), repo: repo, locale: locale, theme: theme, height: 1000);
        if (locale == 'ar') {
          expect(Directionality.of(tester.element(find.byType(CalendarScreen))), TextDirection.rtl);
        }
        expect(find.text(l10n.calTitle), findsOneWidget);
        await _scrollThrough(tester);
        expect(find.byType(CalendarEventRow), findsWidgets);

        await tester.tap(find.byTooltip(l10n.calFilters));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.text(l10n.calApply), findsOneWidget);
        Navigator.of(tester.element(find.text(l10n.calApply))).pop();
        await tester.pumpAndSettle();

        testRouter(tester).push('/home/calendar/cpi');
        await tester.pumpAndSettle();
        await tester.scrollUntilVisible(find.byType(ReleaseChart), 200, scrollable: find.byType(Scrollable).last);
        expect(find.byType(ReleaseChart), findsOneWidget);
        await _scrollThrough(tester);
      });
    }

    test('every calendar key exists in English and Arabic', () {
      final enKeys = AppLocalizations.keysFor('en').where((k) => k.startsWith('cal')).toSet();
      final arKeys = AppLocalizations.keysFor('ar').where((k) => k.startsWith('cal')).toSet();
      expect(enKeys, isNotEmpty);
      expect(arKeys, enKeys);
      expect(ar.calTitle, 'التقويم الاقتصادي');
    });
  });
}
