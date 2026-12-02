import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/features/ai_insights/views/ai_insights_screen.dart';

import '../../helpers/test_app.dart';

/// شاشة AI insights على بيانات العرض: الأقسام التلاتة، وبدون نسبة نجاح أو
/// "أعلى/أدنى متوقع" (قواعد التسميات).
void main() {
  for (final locale in ['en', 'ar']) {
    testWidgets('three sections, no win rate wording ($locale)', (tester) async {
      usePhoneSize(tester, height: 2400);
      await tester.pumpWidget(await testScope(const TestApp(home: AiInsightsScreen()), locale: locale));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      final texts = tester.widgetList<Text>(find.byType(Text)).map((t) => t.data ?? '').join('\n').toLowerCase();
      if (locale == 'en') {
        expect(texts, contains('today’s typical range'));
        expect(texts, contains('rule-based setups'));
        expect(texts, contains('triad signals'));
        expect(texts, contains('not an expected high or low'));
        expect(texts, isNot(contains('win rate:')));
      } else {
        expect(texts, contains('النطاق المعتاد لليوم'));
        expect(texts, contains('إشارات triad'));
      }
    });
  }
}
