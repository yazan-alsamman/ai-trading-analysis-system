// FINAL-BUTTON: «تشغيل الاختبار» بمختبر الاستراتيجيات = الزر الرئيسي تبع التطبيق
// (AppButton primary → FilledButton من الثيم، لون primaryAction)، ولا شاشة
// بتكتب لون زر أبيض ثابت.
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/theme/theme_context.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/app_button.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/test_app.dart';

void main() {
  for (final mode in ['dark', 'light']) {
    testWidgets('Strategy Lab run button uses the theme primary button ($mode)', (tester) async {
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.strategyLab),
        locale: 'ar',
        prefs: {themeModeStorageKey: mode},
      ));
      for (var i = 0; i < 8; i++) {
        await tester.pump(const Duration(milliseconds: 250));
      }
      final l10n = AppLocalizations(const Locale('ar'));
      final run = find.byWidgetPredicate((w) => w is AppButton && w.label == l10n.labRun);
      await tester.scrollUntilVisible(run, 300, scrollable: find.byType(Scrollable).first);
      expect(tester.widget<AppButton>(run).variant, AppButtonVariant.primary);

      final filled = find.descendant(of: run, matching: find.byType(FilledButton));
      final button = tester.widget<FilledButton>(filled);
      // ولا لون مكتوب على الزر نفسه: اللون من filledButtonTheme
      expect(button.style?.backgroundColor, isNull);
      expect(button.style?.foregroundColor, isNull);
      final context = tester.element(filled);
      final themed = Theme.of(context).filledButtonTheme.style!.backgroundColor!.resolve(<WidgetState>{});
      expect(themed, context.colors.primaryAction);
    });
  }

  test('no screen hard-codes a white button colour', () {
    final bad = <String>[];
    for (final file in Directory('lib/features').listSync(recursive: true).whereType<File>()) {
      if (!file.path.endsWith('.dart')) continue;
      final lines = file.readAsLinesSync();
      for (final (i, line) in lines.indexed) {
        if (RegExp(r'Colors\.white\b|Color\(0x[Ff]{2}[Ff]{6}\)').hasMatch(line)) bad.add('${file.path}:${i + 1}');
      }
    }
    expect(bad, isEmpty);
  });
}
