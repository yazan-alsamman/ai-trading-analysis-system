import 'package:trading_app/core/theme/app_theme.dart';
import 'package:trading_app/features/apex/widgets/experimental_notice.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  for (final arabic in [true, false]) {
    testWidgets('experimental notice fits a small phone (arabic: $arabic)', (tester) async {
      tester.view.physicalSize = const Size(320, 568);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      await tester.pumpWidget(
        MaterialApp(
          theme: AppTheme.light(arabic: arabic),
          home: Directionality(
            textDirection: arabic ? TextDirection.rtl : TextDirection.ltr,
            child: Scaffold(body: ApexExperimentalNotice(arabic: arabic)),
          ),
        ),
      );
      expect(
        find.textContaining(arabic ? 'إشارات تجريبية' : 'Experimental signals'),
        findsOneWidget,
      );
      expect(tester.takeException(), isNull);
    });
  }
}
