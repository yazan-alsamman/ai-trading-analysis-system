// R7c3: أسماء الشريط السفلي سطر واحد بأي حجم خط (1.0 / 1.3 / 2.0)، EN + AR،
// ولا كلمة بتنكسر ("Commun / ity")، ولا overflow، الأيقونات والـ 48 dp متل ما هنن،
// والـ semantics فيها الاسم الكامل. باقي التطبيق بيكبر الخط عادي.

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/shell/nav_label_scale.dart';
import 'package:trading_app/core/theme/theme_context.dart';
import 'package:trading_app/features/home/views/home_screen.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../helpers/test_app.dart';

List<String> _labels(String locale) {
  final l10n = AppLocalizations(Locale(locale));
  return [l10n.navHome, l10n.navSignals, l10n.navAssistant, l10n.navCommunity, l10n.navProfile];
}

/// عدد أسطر نص مرسوم (من مربعات التحديد: كل سطر إلو top مختلف)
int _lines(RenderParagraph p) {
  final length = p.text.toPlainText().length;
  final boxes = p.getBoxesForSelection(TextSelection(baseOffset: 0, extentOffset: length));
  return {for (final b in boxes) b.top.round()}.length;
}

void main() {
  for (final locale in ['en', 'ar']) {
    for (final scale in [1.0, 1.3, 2.0]) {
      testWidgets('bottom bar labels one line at text $scale ($locale): no broken word, no overflow, full semantics', (tester) async {
        // Huawei الضيق (360 dp) = أصعب حالة
        tester.view.physicalSize = const Size(360, 800);
        tester.view.devicePixelRatio = 1;
        addTearDown(tester.view.reset);
        useLargeText(tester, scale: scale);
        final semantics = tester.ensureSemantics();
        await tester.pumpWidget(await testScope(const TestApp(), locale: locale));
        await settleMocks(tester);

        final bar = find.byType(NavigationBar);
        final destinations = find.descendant(of: bar, matching: find.byType(NavigationDestination));
        expect(destinations, findsNWidgets(5));
        final labels = _labels(locale);
        for (var i = 0; i < labels.length; i++) {
          final label = find.descendant(of: destinations.at(i), matching: find.text(labels[i]));
          expect(label, findsOneWidget);
          final paragraph = tester.renderObject<RenderParagraph>(label);
          expect(_lines(paragraph), 1, reason: '"${labels[i]}" must stay on one line');
          final slot = tester.getSize(destinations.at(i));
          expect(paragraph.size.width, lessThanOrEqualTo(slot.width), reason: '"${labels[i]}" fits its slot');
          expect(paragraph.textScaler.scale(10), lessThanOrEqualTo(10 * kNavLabelMaxScale + 0.001));
          expect(slot.height, greaterThanOrEqualTo(48));
          // الأيقونة ما بتتأثّر بحجم الخط
          final icon = find.descendant(of: destinations.at(i), matching: find.byType(Icon));
          expect(tester.getSize(icon.first).width, AppSizes.iconLg);
          // الاسم الكامل بالـ semantics
          expect(tester.getSemantics(label).label, contains(labels[i]));
        }
        expect(tester.takeException(), isNull);

        // باقي التطبيق بيكبر الخط كامل (الحد بالشريط بس)
        final body = tester.element(find.byType(HomeScreen));
        expect(MediaQuery.textScalerOf(body).scale(10), closeTo(10 * scale, 0.001));
        semantics.dispose();
      });
    }
  }

  test('label scale: user scale up to 1.3 when the labels fit; smaller (never wrapped) when they do not', () {
    const style = TextStyle(fontSize: 12);
    final wide = navLabelTextScaler(
      userScaler: const TextScaler.linear(2),
      labels: const ['Home'],
      style: style,
      textDirection: TextDirection.ltr,
      slotWidth: 400,
    );
    expect(wide.scale(10), closeTo(13, 0.001));

    final normal = navLabelTextScaler(
      userScaler: TextScaler.noScaling,
      labels: const ['Home'],
      style: style,
      textDirection: TextDirection.ltr,
      slotWidth: 400,
    );
    expect(normal.scale(10), closeTo(10, 0.001), reason: 'text 1.0 stays 1.0');

    final narrow = navLabelTextScaler(
      userScaler: const TextScaler.linear(2),
      labels: const ['Home', 'Community'],
      style: style,
      textDirection: TextDirection.ltr,
      slotWidth: 72,
    );
    expect(narrow.scale(10), lessThan(13));
    final painter = TextPainter(
      text: const TextSpan(text: 'Community', style: style),
      textDirection: TextDirection.ltr,
      textScaler: narrow,
    )..layout();
    expect(painter.width, lessThanOrEqualTo(72));
    expect(painter.computeLineMetrics(), hasLength(1));
    painter.dispose();
  });
}
