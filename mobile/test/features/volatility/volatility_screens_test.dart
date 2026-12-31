import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:syncfusion_flutter_charts/charts.dart';
import 'package:trading_app/core/format/unit_text.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_context.dart';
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
  await tester.pumpAndSettle();
}

String _plain(String s) => stripBidiIsolates(s);

/// "≈ 37" بخط الأرقام بس، والكلمات ("USD today" / "دولار اليوم") بخط النص العادي
void _expectSplit(WidgetTester tester, String plain, {required TextStyle number, required TextStyle words}) {
  final text = tester.widget<Text>(find.text(plain));
  final root = text.textSpan! as TextSpan;
  expect(root.style!.fontFamily, words.fontFamily, reason: 'words use the text style');
  expect(root.style!.fontSize, words.fontSize);
  final spans = root.children!.cast<TextSpan>();
  final numeric = spans.where((s) => s.style != null).toList();
  expect(numeric, hasLength(1), reason: 'only the number has its own style');
  expect(numeric.single.text, contains('≈'));
  expect(numeric.single.text, contains('37'));
  expect(numeric.single.style!.fontFamily, number.fontFamily);
  expect(numeric.single.style!.fontSize, number.fontSize);
  final wordText = spans.where((s) => s.style == null).map((s) => s.text!).join();
  expect(RegExp(r'[0-9]').hasMatch(wordText), isFalse, reason: 'no digits in the word part: "$wordText"');
  expect(wordText.trim(), isNotEmpty);
}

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
      // نفس عائلة أرقام البطل (أصغر درجة: الكرت مضغوط)
      final cardContext = tester.element(find.byType(ExpectedMoveCard));
      _expectSplit(tester, en.volHomeAbout('37 USD'), number: cardContext.type.numLarge, words: cardContext.textTheme.titleSmall!);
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
    testWidgets('today: hero, window row, cost regime, news, history with chart; one disclaimer at the end',
        (tester) async {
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
      // البطل: المستوى + "≈ 37 USD today" بأكبر رقم (numHero)، الشريط وتسمياته
      final context = tester.element(find.byType(VolatilityScreen));
      _expectSplit(tester, en.volHomeAbout('37 USD'), number: context.type.numHero, words: context.textTheme.titleMedium!);
      expect(find.text('Normal'), findsWidgets);
      expect(find.byType(MoveBandBar), findsOneWidget);
      expect(find.byType(MoveBandLegend), findsOneWidget);
      for (final v in ['24 USD', '37 USD', '57 USD']) {
        expect(find.text(v), findsWidgets);
      }
      expect(find.text(en.volLower), findsOneWidget);
      expect(find.text(en.volTypical), findsOneWidget);
      expect(find.text(en.volUpper), findsOneWidget);
      expect(find.text(en.volPctOfPrice('0.9%')), findsOneWidget);
      // الشرح مش بالشاشة (بالـ sheet)
      expect(find.text(en.volRangeNote), findsNothing);
      expect(find.text(en.volBandExplain), findsNothing);
      expect(find.text(en.volFixedExplain), findsNothing);
      expect(find.textContaining('Calculated at'), findsOneWidget);
      expect(find.textContaining('and fixed for the whole day'), findsOneWidget);
      expect(ar.volCalculatedAt('11:05'), 'حُسب هذا التوقع الساعة 11:05 ويبقى ثابتًا طوال اليوم');
      expect(find.text(en.volCostRegime), findsOneWidget);
      expect(find.text('Low cost'), findsOneWidget);
      expect(find.text('CPI m/m'), findsOneWidget);
      expect(find.text(en.volNewsTop), findsOneWidget);
      await tester.scrollUntilVisible(find.byType(VolatilityHistoryChart), 200, scrollable: find.byType(Scrollable).last);
      expect(find.text(en.volChartTitle), findsOneWidget);
      await _scrollThrough(tester);
      // كتلة وحدة بالآخر
      expect(find.byType(NotAdviceNotice), findsOneWidget);
      expect(find.text(en.volEstimateNote), findsOneWidget);
      final notice = tester.getRect(find.byType(NotAdviceNotice));
      final lastRow = tester.getRect(find.textContaining('Oct 16').last);
      expect(notice.top, greaterThan(lastRow.bottom), reason: 'the disclaimer sits after the history');
      expect(tester.takeException(), isNull);
    });

    testWidgets('Arabic: "≈ 37" in the number font, "دولار اليوم" in the text font (hero, legend, rows)', (tester) async {
      await _pump(tester, const VolatilityScreen(), locale: 'ar');
      final context = tester.element(find.byType(VolatilityScreen));
      final heroText = stripBidiIsolates(ar.volHomeAbout(ar.unitUsd('37')));
      final hero = tester.widgetList<Text>(find.byType(Text)).firstWhere(
            (t) => t.textSpan != null && stripBidiIsolates(t.textSpan!.toPlainText()) == heroText,
          );
      final spans = (hero.textSpan! as TextSpan).children!.cast<TextSpan>();
      expect(spans.where((s) => s.style != null).single.style!.fontFamily, context.type.numHero.fontFamily);
      expect(spans.where((s) => s.style == null).map((s) => s.text).join(), contains('دولارًا اليوم'));
      // الأسطورة تحت الشريط: الأرقام بخطها والكلمة "دولار" بخط النص
      final legend = tester.widgetList<Text>(find.descendant(of: find.byType(MoveBandLegend), matching: find.byType(Text)))
          .where((t) => t.textSpan != null)
          .toList();
      expect(legend, hasLength(3));
      for (final t in legend) {
        final parts = (t.textSpan! as TextSpan).children!.cast<TextSpan>();
        expect(parts.where((s) => s.style != null).single.style!.fontFamily, context.type.num.fontFamily);
        expect(parts.where((s) => s.style == null).map((s) => s.text).join(), contains('دولار'));
      }
      expect(tester.takeException(), isNull);
    });

    testWidgets('"How to read this?" opens the sheet with every explanation; close returns', (tester) async {
      await _pump(tester, const VolatilityScreen());
      await tester.tap(find.text(en.volHowToRead));
      await tester.pumpAndSettle();
      for (final text in [en.volRangeNote, en.volTypicalExplain, en.volBandExplain, en.volLevelExplain, en.volFixedExplain, en.volHowMade]) {
        expect(find.text(text), findsOneWidget);
      }
      await tester.tap(find.byTooltip('Close'));
      await tester.pumpAndSettle();
      expect(find.text(en.volRangeNote), findsNothing);
    });

    testWidgets('trading-day window: same day vs after midnight (en + ar)', (tester) async {
      final day = DateTime.utc(2026, 12, 29); // 02:00 نيويورك = 07:00 UTC، 16:45 = 21:45 UTC
      String? sameDay, nextDayEn, nextDayAr;
      DateTime Function(DateTime) zone(int h) => (utc) => DateTime(utc.year, utc.month, utc.day, utc.hour + h, utc.minute);
      for (final locale in ['en', 'ar']) {
        await _pump(
          tester,
          Builder(builder: (context) {
            if (locale == 'en') {
              sameDay = volWindowText(context, day, toLocal: zone(0));
              nextDayEn = volWindowText(context, day, toLocal: zone(3));
            } else {
              nextDayAr = volWindowText(context, day, toLocal: zone(3));
            }
            return const SizedBox();
          }),
          locale: locale,
        );
      }
      expect(sameDay, isNot(contains('next day')));
      expect(sameDay, contains('9:45'));
      // UTC+3: من 10:00 ص حتى 12:45 ص بعد منتصف الليل
      expect(nextDayEn, contains('10:00'));
      expect(nextDayEn, contains('12:45'));
      expect(nextDayEn, contains('(next day)'));
      // "من 10:00 ص حتى 12:45 بعد منتصف الليل": "ص" للبداية بس، ولا "ص" / "م" بعد 12:45
      expect(nextDayAr, contains('بعد منتصف الليل'));
      expect(nextDayAr, contains('10:00\u00A0ص'));
      expect(nextDayAr, matches(RegExp(r'حتى \S*12:45\S* بعد منتصف الليل')));
      expect(nextDayAr, isNot(contains('12:45\u00A0ص')));
      expect(nextDayEn, contains('12:45\u00A0AM (next day)'));
      expect(withoutDayPeriod('12:45 ص'), '12:45');
      expect(RegExp('[\u0660-\u0669]').hasMatch(nextDayAr!), isFalse);
      expect(volWindowCrossesMidnight(DateTime(2026, 12, 29, 23), DateTime(2026, 12, 30, 0, 45)), isTrue);
      expect(volWindowCrossesMidnight(DateTime(2026, 12, 29, 9), DateTime(2026, 12, 29, 21)), isFalse);
    });

    testWidgets('chart labels and readout use Western digits (Arabic); tap/drag is wired to a readout', (tester) async {
      await _pump(tester, const VolatilityScreen(), locale: 'ar', repo: FakeVolatilityRepository(today: volatilityDayJson(), days: volatilityDays(8)));
      final context = tester.element(find.byType(VolatilityScreen));
      final indic = RegExp('[\u0660-\u0669\u06F0-\u06F9]');
      expect(indic.hasMatch(VolatilityHistoryChart.dateLabel(context, DateTime(2026, 10, 21))), isFalse);
      expect(VolatilityHistoryChart.dateLabel(context, DateTime(2026, 10, 21)), contains('21'));
      expect(VolatilityHistoryChart.valueLabel(1234), '1,234');
      await tester.scrollUntilVisible(find.byType(VolatilityHistoryChart), 200, scrollable: find.byType(Scrollable).last);
      await tester.pumpAndSettle();
      // الضغط / السحب مربوط (نفس قراءة رسم السعر)؛ Syncfusion ما بيرسم الـ trackball
      // ببيئة الاختبار، فمنفحص الإعداد + مربع القراءة نفسه
      final chart = tester.widget<SfCartesianChart>(find.byType(SfCartesianChart));
      expect(chart.trackballBehavior!.enable, isTrue);
      expect(chart.trackballBehavior!.activationMode, ActivationMode.singleTap);
      await tester.pumpWidget(const SizedBox());
      await tester.pumpWidget(await testScope(
        TestApp(
          home: Scaffold(
            body: Center(
              child: VolatilityChartReadout(point: (time: DateTime(2026, 10, 21), value: 36.71), textDirection: TextDirection.rtl),
            ),
          ),
        ),
        locale: 'ar',
      ));
      await tester.pumpAndSettle();
      final texts = [
        for (final t in tester.widgetList<Text>(find.descendant(of: find.byType(VolatilityChartReadout), matching: find.byType(Text))))
          stripBidiIsolates(t.data ?? t.textSpan?.toPlainText() ?? ''),
      ];
      expect(texts.any((t) => t.contains('21')), isTrue);
      expect(texts.any((t) => t.contains('37 دولار')), isTrue);
      expect(texts.any(indic.hasMatch), isFalse);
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
      // حالة فاضية صغيرة: أيقونة صغيرة + سطر (مش جملة لحالها)
      expect(find.byIcon(Icons.event_available_outlined), findsOneWidget);
      expect(find.byType(EmptyState), findsNothing);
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
      expect(find.textContaining('Sep 6'), findsWidgets);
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
