// اختبارات Community → Experts (Stage B، R8: خبراء حقيقيين من `GET /experts`):
// شريط News / Experts، بطاقات الخبراء (حقول الخادم بس)، زر Subscribe، والعربي.

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/community/data/experts_repository.dart';
import 'package:trading_app/features/community/models/expert.dart';
import 'package:trading_app/features/community/views/community_screen.dart';
import 'package:trading_app/features/community/widgets/expert_card.dart';

import '../../helpers/test_app.dart';

Future<void> openExperts(WidgetTester tester, {String locale = 'en', String theme = 'light', double height = 812}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(home: CommunityScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
  ));
  await settleMocks(tester);
  await tester.tap(find.text(locale == 'en' ? 'Experts' : 'الخبراء'));
  await tester.pumpAndSettle();
}

void main() {
  for (final theme in ['light', 'dark']) {
    testWidgets('Experts lists the profiles from GET /experts ($theme): server fields only, no "Simulated"',
        (tester) async {
      await openExperts(tester, theme: theme, height: 3000);
      expect(find.byType(ExpertCard), findsNWidgets(3));
      expect(find.text('Lina Haddad'), findsOneWidget);
      expect(find.text('Gold and macro analyst'), findsOneWidget);
      expect(find.text('Gold'), findsOneWidget);
      expect(find.text('From 29 USD / month'), findsOneWidget);
      // اللغات ووقت الرد بالملف بس (البطاقة مرتّبة: النبذة، الأسواق، السعر)
      expect(find.text('Arabic, English'), findsNothing);
      expect(find.text('Simulated'), findsNothing);
      // ما في تقييم ولا تخصصات (الخادم ما بيرجعهم)
      expect(find.byIcon(Icons.star_rounded), findsNothing);
      expect(tester.takeException(), isNull);
    });
  }

  testWidgets('every card opens its profile (no button on the card); the intro no longer says "simulated"',
      (tester) async {
    await openExperts(tester, height: 3000);
    expect(find.descendant(of: find.byType(ExpertCard), matching: find.byType(OutlinedButton)), findsNothing);
    expect(find.descendant(of: find.byType(ExpertCard), matching: find.byIcon(Icons.chevron_right_rounded)), findsNWidgets(3));
    expect(find.textContaining('Subscriptions are not open yet'), findsNothing);
    expect(find.textContaining('simulated'), findsNothing);
    expect(find.textContaining('not financial advice'), findsOneWidget);
  });

  testWidgets('News stays the first section', (tester) async {
    usePhoneSize(tester);
    await tester.pumpWidget(await testScope(const TestApp(home: CommunityScreen())));
    await settleMocks(tester);
    final segmented = tester.widget<SegmentedButton<CommunitySection>>(find.byType(SegmentedButton<CommunitySection>));
    expect(segmented.selected, {CommunitySection.news});
  });

  testWidgets('Arabic: market and language names translated (server names as given), RTL, largest font fits',
      (tester) async {
    useLargeText(tester);
    await openExperts(tester, locale: 'ar', theme: 'dark');
    expect(find.text('Lina Haddad'), findsOneWidget);
    expect(find.text('ذهب'), findsOneWidget);
    expect(find.textContaining('ابتداءً من'), findsWidgets);
    expect(Directionality.of(tester.element(find.byType(CommunityScreen))), TextDirection.rtl);
    await tester.drag(find.byType(ExpertCard).first, const Offset(0, -4000));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
  });

  test('expert payload: categories kept, unknown values dropped, incomplete rows rejected', () {
    final expert = expertFromJson(const Json({
      'id': 'x',
      'display_name': 'A',
      'headline': 'B',
      'markets': ['XAU/USD', 'gold', 'crypto', 'options'],
      'languages': ['ar', 'xx'],
    }));
    expect(expert?.markets, [ExpertMarket.gold, ExpertMarket.crypto]);
    expect(expert?.languages, [ExpertLanguage.ar]);
    expect(expertFromJson(const Json({'id': 'x', 'display_name': ' '})), isNull);
    expect(expertFromJson(const Json({'id': 'x', 'name': 'Old field'})), isNull);
  });
}
