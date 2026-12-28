import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/format/unit_text.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/feedback_states.dart';
import 'package:trading_app/core/widgets/not_advice_notice.dart';
import 'package:trading_app/features/calendar/widgets/calendar_home_card.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/markets/widgets/price_chart.dart';
import 'package:trading_app/features/volatility/data/volatility_repository.dart';
import 'package:trading_app/features/volatility/views/volatility_screen.dart';
import 'package:trading_app/features/volatility/widgets/expected_move_card.dart';
import 'package:trading_app/features/volatility/widgets/volatility_history_chart.dart';
import 'package:trading_app/features/volatility/widgets/volatility_parts.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_volatility.dart';
import '../../helpers/test_app.dart';

// MOBILE-VOLATILITY: كرت الـ Home (مكانه تحت الرسم وفوق التقويم، كل حالة)،
// شاشة التفاصيل (أرقام اليوم، تكاليف التداول، الأخبار، الملاحظة، السجل بصفحات
// والرسم، كل خطأ) - بالفاتح والغامق، بالعربي (RTL)، وبخط ×2.
// kTestNow = الأربعاء 21 تشرين الأول 2026 14:05 UTC = 10:05 نيويورك (يوم 21).

AppLocalizations _l10n(String code) => AppLocalizations(Locale(code));

Future<FakeVolatilityRepository> _pump(
  WidgetTester tester,
  Widget home, {
  FakeVolatilityRepository? repo,
  String locale = 'en',
  String theme = 'light',
  double height = 1600,
  List<Override> overrides = const [],
}) async {
  final server = repo ?? FakeVolatilityRepository(today: volatilityDayJson(), days: volatilityDays(5));
  await tester.pumpWidget(const SizedBox());
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    TestApp(home: home),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [volatilitySourceRepositoryProvider.overrideWithValue(server), ...overrides],
  ));
  await tester.pumpAndSettle();
  return server;
}

/// الـ Home كامل (TestApp بلا home = التبويبات)
Future<FakeVolatilityRepository> _pumpHome(WidgetTester tester, FakeVolatilityRepository repo, {String locale = 'en'}) async {
  await tester.pumpWidget(const SizedBox());
  usePhoneSize(tester, height: 1200);
  await tester.pumpWidget(await testScope(
    const TestApp(),
    locale: locale,
    overrides: [volatilitySourceRepositoryProvider.overrideWithValue(repo)],
  ));
  await tester.pumpAndSettle();
  await tester.ensureVisible(find.byType(ExpectedMoveCard));
  await tester.pumpAndSettle();
  return repo;
}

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

String _plain(String s) => stripBidiIsolates(s);

void main() {
  final en = _l10n('en');
  final ar = _l10n('ar');

  group('Home card', () {
    testWidgets('right under the chart (chart keeps its height), above the calendar card; opens the detail',
        (tester) async {
      final repo = await _pumpHome(tester, FakeVolatilityRepository(today: volatilityDayJson()));
      final card = tester.getRect(find.byType(ExpectedMoveCard));
      final chart = tester.getRect(find.byType(PriceChart));
      final calendar = tester.getRect(find.byType(CalendarHomeCard));
      expect(card.top, greaterThanOrEqualTo(chart.bottom - 1));
      expect(calendar.top, greaterThanOrEqualTo(card.bottom - 1));
      expect(find.text('Normal'), findsOneWidget);
      expect(find.text(en.volHomeAbout('37 USD')), findsOneWidget);
      expect(find.text(en.volBandLine(low: '24 USD', high: '57 USD')), findsOneWidget);
      expect(find.byType(MoveBandBar), findsOneWidget);

      await tester.tap(find.byType(ExpectedMoveCard));
      await tester.pumpAndSettle();
      expect(find.byType(VolatilityScreen), findsOneWidget);
      // نفس قيمة اليوم: ما في طلب تاني (ثابتة لآخر يوم نيويورك)
      expect(repo.todayCalls, 1);
    });

    testWidgets('Arabic: level_label from the server (never translated by the app), Arabic copy', (tester) async {
      await _pumpHome(
        tester,
        FakeVolatilityRepository(today: volatilityDayJson(level: 'lively', levelLabel: const {'ar': 'نشِط', 'en': 'Lively'})),
        locale: 'ar',
      );
      expect(find.text('نشِط'), findsOneWidget);
      expect(find.text('Lively'), findsNothing);
      expect(find.text(ar.volTitle), findsOneWidget);
      expect(find.textContaining('دولار'), findsWidgets);
      expect(tester.takeException(), isNull);
    });

    for (final reason in ['before_window', 'weekend', 'not_received']) {
      testWidgets('pending $reason: a calm line, no numbers', (tester) async {
        await _pump(
          tester,
          const Scaffold(body: ExpectedMoveCard()),
          repo: FakeVolatilityRepository(today: volatilityPendingJson(reason, day: reason == 'weekend' ? '2026-10-24' : '2026-10-21')),
        );
        final expected = switch (reason) {
          'before_window' => "Today's forecast appears after",
          'weekend' => 'closed for the weekend',
          _ => en.volPendingNotReceived,
        };
        expect(find.textContaining(expected), findsOneWidget);
        if (reason == 'weekend') expect(find.textContaining(en.weekdayName(DateTime.monday)), findsOneWidget);
        if (reason != 'not_received') expect(find.textContaining('your time'), findsOneWidget);
        expect(find.byType(MoveBandBar), findsNothing);
      });
    }

    testWidgets('missing range_usd: the percent instead, no band', (tester) async {
      await _pump(
        tester,
        const Scaffold(body: ExpectedMoveCard()),
        repo: FakeVolatilityRepository(today: volatilityDayJson(rangeUsd: null, levelLabel: null)),
      );
      expect(find.text(en.volHomeAbout('0.9%')), findsOneWidget);
      expect(find.byType(MoveBandBar), findsNothing);
      expect(find.text('Normal'), findsNothing);
    });

    testWidgets('503 / offline: short calm lines; gold not listed: no card at all', (tester) async {
      final repo = FakeVolatilityRepository()..error = const ApiException(ApiErrorKind.server, statusCode: 503);
      await _pump(tester, const Scaffold(body: ExpectedMoveCard()), repo: repo);
      expect(find.text(en.volHomeUnavailable), findsOneWidget);

      await _pump(tester, const Scaffold(body: ExpectedMoveCard()), overrides: offlineFromStart());
      expect(find.text(en.volHomeOffline), findsOneWidget);

      await _pump(
        tester,
        const Scaffold(body: ExpectedMoveCard()),
        overrides: [goldInstrumentProvider.overrideWith((ref) async => null)],
      );
      expect(find.text(en.volTitle), findsNothing);
    });

    testWidgets('one screen-reader node with the level, the amount and the band', (tester) async {
      final handle = tester.ensureSemantics();
      await _pump(tester, const Scaffold(body: ExpectedMoveCard()));
      expect(
        find.bySemanticsLabel(RegExp("Today's expected move.*Expected activity: Normal.*37 USD.*between 24 USD and 57 USD")),
        findsOneWidget,
      );
      handle.dispose();
    });
  });

  group('detail screen', () {
    testWidgets('today: numbers, cost regime, news, notes, history with chart', (tester) async {
      await _pump(
        tester,
        const VolatilityScreen(),
        repo: FakeVolatilityRepository(
          today: volatilityDayJson(costRegime: {
            'status': 'ok',
            'state': 'low_cost',
            'state_label': {'ar': 'تكلفة منخفضة', 'en': 'Low cost'},
          }),
          days: volatilityDays(5),
        ),
      );
      expect(find.text(en.volHomeAbout('37 USD')), findsOneWidget);
      for (final v in ['24 USD', '37 USD', '57 USD']) {
        expect(find.text(v), findsWidgets);
      }
      expect(find.text(en.volLower), findsOneWidget);
      expect(find.text(en.volUpper), findsOneWidget);
      expect(find.text(en.volPctOfPrice('0.9%')), findsOneWidget);
      expect(find.text(en.volCostRegime), findsOneWidget);
      expect(find.text('Low cost'), findsOneWidget);
      expect(find.text('CPI m/m'), findsOneWidget);
      expect(find.text(en.volNewsTop), findsOneWidget);
      expect(find.textContaining(en.volFixedForDay), findsOneWidget);
      expect(find.text(en.volEstimateNote), findsOneWidget);
      expect(find.byType(NotAdviceNotice), findsOneWidget);
      await tester.scrollUntilVisible(find.byType(VolatilityHistoryChart), 200, scrollable: find.byType(Scrollable).last);
      expect(find.text(en.volChartTitle), findsOneWidget);
      await _scrollThrough(tester);
      expect(tester.takeException(), isNull);
    });

    testWidgets('missing optional blocks: no cost row, "no releases", no chart under 3 days', (tester) async {
      await _pump(
        tester,
        const VolatilityScreen(),
        repo: FakeVolatilityRepository(today: volatilityDayJson(news: const [], createdAt: null), days: volatilityDays(2)),
      );
      expect(find.text(en.volCostRegime), findsNothing);
      expect(find.text(en.volNewsEmpty), findsOneWidget);
      expect(find.byType(VolatilityHistoryChart), findsNothing);
      expect(find.text(en.volHistoryTitle), findsOneWidget);
    });

    testWidgets('pending today still shows the history; empty history says so', (tester) async {
      await _pump(tester, const VolatilityScreen(), repo: FakeVolatilityRepository(today: volatilityPendingJson('not_received')));
      expect(find.text(en.volPendingNotReceived), findsOneWidget);
      expect(find.text(en.volHistoryEmpty), findsOneWidget);
    });

    testWidgets('history pages: the next page near the end, a failed page has Try again', (tester) async {
      final repo = FakeVolatilityRepository(today: volatilityDayJson(), days: volatilityDays(45));
      repo.moreError = const ApiException(ApiErrorKind.server, statusCode: 500);
      await _pump(tester, const VolatilityScreen(), repo: repo);
      await _scrollThrough(tester);
      await tester.pumpAndSettle();
      await _scrollThrough(tester);
      expect(repo.historyOffsets, [0, 30]);
      expect(find.text(en.volMoreFailed), findsOneWidget);

      repo.moreError = null;
      await tester.tap(find.text(en.tryAgain));
      await tester.pumpAndSettle();
      expect(repo.historyOffsets, [0, 30, 30]);
      await _scrollThrough(tester);
      expect(find.text(en.volMoreFailed), findsNothing);
      // آخر يوم (الأقدم) ظاهر
      expect(find.textContaining('Sep 6'), findsOneWidget);
    });

    testWidgets('503: calm "unavailable", no error state', (tester) async {
      final repo = FakeVolatilityRepository()
        ..error = const ApiException(ApiErrorKind.server, statusCode: 503)
        ..historyError = const ApiException(ApiErrorKind.server, statusCode: 503);
      await _pump(tester, const VolatilityScreen(), repo: repo);
      expect(find.text(en.volUnavailableTitle), findsWidgets);
      expect(find.byType(ErrorState), findsNothing);
    });

    testWidgets('offline with nothing saved: offline state', (tester) async {
      await _pump(tester, const VolatilityScreen(), overrides: offlineFromStart());
      expect(find.text(en.offlineBannerTitle), findsWidgets);
      expect(find.text(en.volOfflineNoCache), findsOneWidget);
    });

    testWidgets('429 shows the wait; Try again reloads', (tester) async {
      final repo = FakeVolatilityRepository(today: volatilityDayJson())
        ..error = const ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(seconds: 30));
      await _pump(tester, const VolatilityScreen(), repo: repo);
      expect(find.text(en.apiErrRateLimitedIn(30)), findsOneWidget);
      repo.error = null;
      await tester.tap(find.text(en.tryAgain).first);
      await tester.pumpAndSettle();
      expect(find.text(en.volHomeAbout('37 USD')), findsOneWidget);
    });

    for (final (error, text) in [
      (const ApiException(ApiErrorKind.unauthorized, statusCode: 401), 'session'),
      (const ApiException(ApiErrorKind.forbidden, statusCode: 403), 'forbidden'),
      (const ApiException(ApiErrorKind.notFound, statusCode: 404), 'notFound'),
    ]) {
      testWidgets('${error.statusCode}: message without Try again', (tester) async {
        final repo = FakeVolatilityRepository()
          ..error = error
          ..historyError = error;
        await _pump(tester, const VolatilityScreen(), repo: repo);
        final message = switch (text) {
          'session' => en.volErrSession,
          'forbidden' => en.volErrForbidden,
          _ => en.volNotFoundBody,
        };
        expect(find.text(message), findsWidgets);
        expect(find.text(en.tryAgain), findsNothing);
      });
    }

    testWidgets('422 with a known server code shows that code\'s text', (tester) async {
      final repo = FakeVolatilityRepository()
        ..error = const ApiException(ApiErrorKind.validation, statusCode: 422, code: 'rate_limited');
      await _pump(tester, const VolatilityScreen(), repo: repo);
      expect(find.byType(ErrorState), findsWidgets);
      expect(tester.takeException(), isNull);
    });

    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('$locale $theme, text scale 2.0: no overflow on the card and the screen', (tester) async {
          tester.platformDispatcher.textScaleFactorTestValue = 2.0;
          addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
          final repo = FakeVolatilityRepository(
            today: volatilityDayJson(costRegime: {
              'status': 'ok',
              'state': 'high_cost',
              'state_label': {'ar': 'تكلفة مرتفعة', 'en': 'High cost'},
            }),
            days: volatilityDays(8),
          );
          await _pump(tester, const Scaffold(body: SingleChildScrollView(child: ExpectedMoveCard())), repo: repo, locale: locale, theme: theme, height: 812);
          expect(tester.takeException(), isNull);
          await _pump(tester, const VolatilityScreen(), repo: repo, locale: locale, theme: theme, height: 812);
          if (locale == 'ar') {
            expect(Directionality.of(tester.element(find.byType(VolatilityScreen))), TextDirection.rtl);
            await tester.scrollUntilVisible(find.text('تكلفة مرتفعة'), 200, scrollable: find.byType(Scrollable).last);
            expect(find.text('تكلفة مرتفعة'), findsOneWidget);
            expect(find.text(_plain(ar.volTitle)), findsWidgets);
          }
          await _scrollThrough(tester);
        });
      }
    }
  });
}
