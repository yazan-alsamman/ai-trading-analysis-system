// اختبارات تبويب Signals (Stage B): سطر دقة النموذج + "Strategy" (الفلتر
// المحفوظ)، بالثيمين وبالعربي وبالخط الكبير.

import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/signals/views/signals_screen.dart';

import '../../helpers/test_app.dart';

void main() {
  for (final mode in ['light', 'dark']) {
    for (final locale in ['en', 'ar']) {
      // R7a2 / G1: the Signals tab is real gold data only; the simulated list,
      // the strategy card, the accuracy line and Request analysis are deleted.
      testWidgets('Signals tab: no accuracy line, no strategy card, no simulated list ($mode, $locale)',
          (tester) async {
        usePhoneSize(tester);
        await tester.pumpWidget(await testScope(
          const TestApp(home: SignalsScreen()),
          prefs: {themeModeStorageKey: mode},
          locale: locale,
        ));
        await tester.pumpAndSettle();
        expect(find.text(locale == 'en' ? 'Strategy' : 'الاستراتيجية'), findsNothing);
        expect(find.textContaining(locale == 'en' ? 'Model accuracy' : 'دقة النموذج'), findsNothing);
        expect(find.text(locale == 'en' ? 'Simulated' : 'محاكاة'), findsNothing);
        expect(find.text(locale == 'en' ? 'Request analysis' : 'طلب تحليل'), findsNothing);
        for (final pair in ['EUR/USD', 'GBP/USD', 'USD/JPY']) {
          expect(find.textContaining(pair), findsNothing, reason: pair);
        }
        expect(tester.takeException(), isNull);
      });
    }
  }
}
