// FINAL-DIGITS: الأرقام دايمًا لاتينية بالواجهة العربية. الاختبار بيفتح الشاشات
// الرئيسية بالعربي، بينزل لآخرها، وبيفحص كل نص مرسوم: ولا رقم هندي
// (U+0660–U+0669 / U+06F0–U+06F9) لازم يطلع.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/format/western_digits.dart';

import '../../helpers/test_app.dart';

final _indic = RegExp('[\u0660-\u0669\u06F0-\u06F9]');

/// كل النصوص المبنية حاليًا (Text / RichText / حقول الإدخال)
Iterable<String> _renderedTexts(WidgetTester tester) sync* {
  for (final w in tester.allWidgets) {
    if (w is Text) {
      yield w.data ?? w.textSpan?.toPlainText() ?? '';
    } else if (w is RichText) {
      yield w.text.toPlainText();
    } else if (w is EditableText) {
      yield w.controller.text;
    }
  }
}

Future<void> _settle(WidgetTester tester) async {
  for (var i = 0; i < 8; i++) {
    await tester.pump(const Duration(milliseconds: 250));
  }
}

void main() {
  test('Arabic MaterialLocalizations dates use Western digits through the app delegate', () async {
    final ml = await const WesternDigitsMaterialLocalizationsDelegate().load(const Locale('ar'));
    final day = DateTime(2026, 12, 15, 14, 5);
    for (final text in [
      ml.formatShortDate(day),
      ml.formatShortMonthDay(day),
      ml.formatMediumDate(day),
      ml.formatFullDate(day),
      ml.formatMonthYear(day),
      ml.formatYear(day),
      ml.formatTimeOfDay(const TimeOfDay(hour: 14, minute: 5)),
    ]) {
      expect(_indic.hasMatch(text), isFalse, reason: text);
    }
    expect(ml.formatShortMonthDay(day), contains('15'));
    expect(westernDigits('١٥ ديسمبر ٢٠٢٦ ۳'), '15 ديسمبر 2026 3');
  });

  const routes = [
    AppRoutes.home,
    AppRoutes.signals,
    AppRoutes.strategyLab,
    AppRoutes.communityStrategies,
    AppRoutes.recommendations,
    AppRoutes.myTrades,
    AppRoutes.paper,
    AppRoutes.coach,
    AppRoutes.triad,
    AppRoutes.assistant,
    AppRoutes.community,
    AppRoutes.calendar,
    AppRoutes.notifications,
    AppRoutes.profile,
    AppRoutes.security,
    AppRoutes.apiKeys,
  ];

  for (final route in routes) {
    testWidgets('no Arabic-Indic digits on $route (ar)', (tester) async {
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(TestApp(initialRoute: route), locale: 'ar'));
      await _settle(tester);
      final seen = <String>{..._renderedTexts(tester)};
      // نازلين لآخر الشاشة (القوائم الكسولة بتبني عناصرها وقت تظهر)
      final scrollables = find.byType(Scrollable);
      for (var i = 0; i < 12 && scrollables.evaluate().isNotEmpty; i++) {
        await tester.drag(scrollables.first, const Offset(0, -500), warnIfMissed: false);
        await _settle(tester);
        seen.addAll(_renderedTexts(tester));
      }
      final bad = seen.where(_indic.hasMatch).toList();
      expect(bad, isEmpty, reason: 'Arabic-Indic digits on $route: $bad');
      expect(tester.takeException(), isNull);
    });
  }
}
