// زرّين الـ Home العائمين (ضبط تنبيه + أمر تدريبي): نفس الحجم، دائريين، أيقونة
// بس، tooltip + اسم لقارئ الشاشة EN / AR، التدريبي مخفي لما الميزة مطفية، وآخر
// كرت بيطلع كامل فوقهم. وسطر كرت التقويم: الساعة و"ص / م" ما بينفصلوا (خط عادي
// و 2.0)، والاسم بس بيتقصّر.

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/widgets/round_icon_fab.dart';
import 'package:trading_app/features/calendar/data/calendar_repository.dart';
import 'package:trading_app/features/calendar/widgets/calendar_home_card.dart';
import 'package:trading_app/features/calendar/widgets/calendar_labels.dart';
import 'package:trading_app/features/home/views/home_screen.dart';
import 'package:trading_app/features/paper/data/paper_repository.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_calendar.dart';
import '../../helpers/fake_paper.dart';
import '../../helpers/test_app.dart';

final en = AppLocalizations(const Locale('en'));
final ar = AppLocalizations(const Locale('ar'));

/// بكرا الساعة 22:00 بتوقيت الجهاز (بعد kTestNow أكيد، وضمن الأسبوع)
DateTime _tomorrowAt22() {
  final l = kTestNow.toLocal();
  return DateTime(l.year, l.month, l.day + 1, 22).toUtc();
}

Future<void> _pump(
  WidgetTester tester, {
  String locale = 'en',
  bool paper = true,
  double height = 812,
  double? width,
  String title = 'FOMC Meeting Minutes',
}) async {
  await tester.pumpWidget(const SizedBox());
  usePhoneSize(tester, height: height);
  // خط الاختبار كل حرف فيه بعرض مربّع: [width] أعرض حتى يتسع الاسم جنب الوقت
  if (width != null) tester.view.physicalSize = Size(width, height);
  await tester.pumpWidget(await testScope(
    const TestApp(),
    locale: locale,
    overrides: [
      if (paper) paperRepositoryProvider.overrideWithValue(FakePaperServer(account: paperAccountJson())),
      calendarRepositoryProvider.overrideWithValue(
        FakeCalendarRepository(rows: [calendarEventJson(key: 'fomc', title: title, at: _tomorrowAt22())]),
      ),
    ],
  ));
  await tester.pumpAndSettle();
}

/// الأسطر اللي بيرسمها جزء [part] من النص (كل الصناديق بنفس السطر = سطر وحد)
Set<double> _lineTopsOf(WidgetTester tester, String part) {
  final paragraphs = tester
      .renderObjectList<RenderParagraph>(find.byType(RichText))
      .where((p) => p.text.toPlainText().contains(part))
      .toList();
  expect(paragraphs, isNotEmpty, reason: '"$part" is on screen');
  final tops = <double>{};
  for (final p in paragraphs) {
    final start = p.text.toPlainText().indexOf(part);
    final boxes = p.getBoxesForSelection(TextSelection(baseOffset: start, extentOffset: start + part.length));
    tops.addAll(boxes.map((b) => b.top.roundToDouble()));
  }
  return tops;
}

void main() {
  group('Home floating buttons', () {
    for (final (locale, l10n) in [('en', en), ('ar', ar)]) {
      testWidgets('same size, round, icon only, tooltips + semantics ($locale)', (tester) async {
        await _pump(tester, locale: locale);
        final alert = find.byTooltip(l10n.setAlert);
        final paper = find.byTooltip(l10n.paperHomeOrder);
        expect(alert, findsOneWidget);
        expect(paper, findsOneWidget);
        expect(find.byType(RoundIconFab), findsNWidgets(2));

        final a = tester.getRect(find.descendant(of: alert, matching: find.byType(FloatingActionButton)));
        final p = tester.getRect(find.descendant(of: paper, matching: find.byType(FloatingActionButton)));
        expect(a.width, closeTo(p.width, 0.01));
        expect(a.height, closeTo(p.height, 0.01));
        expect(a.width, closeTo(a.height, 0.01), reason: 'round: as wide as tall');
        expect(a.width, greaterThanOrEqualTo(48));
        expect(a.top, closeTo(p.top, 0.01), reason: 'side by side');
        for (final fab in tester.widgetList<FloatingActionButton>(find.byType(FloatingActionButton))) {
          expect(fab.shape, isA<CircleBorder>());
          expect(fab.elevation, isNull, reason: 'shadow from the theme, the same for both');
          expect(fab.child, isA<Icon>());
        }

        // بلا نص ظاهر
        expect(find.text(l10n.setAlert), findsNothing);
        expect(find.text(l10n.paperHomeOrder), findsNothing);
        expect(find.descendant(of: find.byType(FloatingActionButton), matching: find.byType(Text)), findsNothing);

        // اسم لقارئ الشاشة + tooltip بالضغط المطوّل
        final semantics = tester.ensureSemantics();
        expect(find.bySemanticsLabel(l10n.setAlert), findsOneWidget);
        expect(find.bySemanticsLabel(l10n.paperHomeOrder), findsOneWidget);
        semantics.dispose();
        await tester.longPress(alert);
        await tester.pumpAndSettle();
        expect(find.text(l10n.setAlert), findsOneWidget, reason: 'the tooltip shows on long-press');
        await tester.pump(const Duration(seconds: 3));
        await tester.pumpAndSettle();
      });
    }

    test('labels in both languages', () {
      expect(en.setAlert, 'Set alert');
      expect(ar.setAlert, 'ضبط تنبيه');
      expect(en.paperHomeOrder, 'New practice order');
      expect(ar.paperHomeOrder, 'أمر تدريبي جديد');
    });

    testWidgets('practice feature off: only Set alert', (tester) async {
      await _pump(tester, paper: false);
      expect(find.byTooltip(en.paperHomeOrder), findsNothing);
      expect(find.byTooltip(en.setAlert), findsOneWidget);
      expect(find.byType(RoundIconFab), findsOneWidget);
    });

    testWidgets('the practice button keeps its tap action (the ticket)', (tester) async {
      await _pump(tester);
      await tester.tap(find.byTooltip(en.paperHomeOrder));
      await tester.pumpAndSettle();
      expect(find.text(en.paperTicketTitle), findsOneWidget);
    });

    for (final scale in [1.0, 2.0]) {
      testWidgets('the last card scrolls fully above the buttons (text $scale)', (tester) async {
        if (scale != 1) useLargeText(tester, scale: scale);
        await _pump(tester);
        await tester.drag(find.byType(CustomScrollView).first, const Offset(0, -6000));
        await tester.pumpAndSettle();
        final card = tester.getRect(find.byType(CalendarHomeCard));
        final buttonsTop = [
          for (final e in find.byType(FloatingActionButton).evaluate()) tester.getRect(find.byWidget(e.widget)).top,
        ].reduce((x, y) => x < y ? x : y);
        expect(card.bottom, lessThanOrEqualTo(buttonsTop), reason: 'nothing hides under the buttons');
        expect(card.bottom, lessThanOrEqualTo(buttonsTop - HomeScreen.fabClearance + 1));
        expect(tester.takeException(), isNull);
      });
    }
  });

  group('calendar home card: time stays together', () {
    test('the clock uses a no-break space', () {
      expect(keepClockTogether('10:00 م'), '10:00\u00A0م');
      expect(keepClockTogether('10:00 PM'), '10:00\u00A0PM');
    });

    for (final (locale, clock) in [('ar', '10:00\u00A0م'), ('en', '10:00\u00A0PM')]) {
      for (final scale in [1.0, 2.0]) {
        testWidgets('"$clock" on one line ($locale, text $scale)', (tester) async {
          if (scale != 1) useLargeText(tester, scale: scale);
          await _pump(tester, locale: locale, height: 1400);
          await tester.ensureVisible(find.byType(CalendarHomeCard));
          await tester.pumpAndSettle();
          expect(find.byType(CalendarNextLine), findsOneWidget);
          expect(_lineTopsOf(tester, clock), hasLength(1), reason: 'the time never splits from its AM / PM');
          expect(tester.takeException(), isNull);
        });
      }
    }

    testWidgets('a long name is shortened, the time stays whole (ar)', (tester) async {
      await _pump(
        tester,
        locale: 'ar',
        height: 1400,
        width: 600,
        title: 'FOMC Meeting Minutes and Federal Funds Rate Projections Statement',
      );
      await tester.ensureVisible(find.byType(CalendarHomeCard));
      await tester.pumpAndSettle();
      final name = tester
          .widgetList<Text>(find.descendant(of: find.byType(CalendarNextLine), matching: find.byType(Text)))
          .firstWhere((t) => t.data!.contains('FOMC'));
      expect(name.overflow, TextOverflow.ellipsis);
      expect(name.maxLines, 1);
      final time = tester
          .widgetList<Text>(find.descendant(of: find.byType(CalendarNextLine), matching: find.byType(Text)))
          .firstWhere((t) => t.data!.contains('10:00'));
      expect(time.overflow, isNot(TextOverflow.ellipsis));
      expect(_lineTopsOf(tester, '10:00\u00A0م'), hasLength(1));
      // قارئ الشاشة بيسمع الاسم كامل
      final semantics = tester.ensureSemantics();
      expect(find.bySemanticsLabel(RegExp('Projections Statement')), findsOneWidget);
      semantics.dispose();
      expect(tester.takeException(), isNull);
    });
  });
}
