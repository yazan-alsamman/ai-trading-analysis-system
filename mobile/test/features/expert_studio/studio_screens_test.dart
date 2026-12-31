import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/expert_studio/data/studio_repository.dart';
import 'package:trading_app/features/expert_studio/models/studio_models.dart';
import 'package:trading_app/features/expert_studio/views/expert_studio_screen.dart';
import 'package:trading_app/features/expert_studio/views/studio_earnings_screen.dart';
import 'package:trading_app/features/expert_studio/views/studio_plans_screen.dart';
import 'package:trading_app/features/expert_studio/views/studio_profile_screen.dart';
import 'package:trading_app/features/profile/views/profile_screen.dart';
import 'package:trading_app/models/user_model.dart';

import '../../helpers/fake_studio.dart';
import '../../helpers/test_app.dart';

Future<void> _pump(
  WidgetTester tester,
  Widget home, {
  FakeStudioServer? server,
  String locale = 'en',
  UserRole role = UserRole.expert,
  String theme = 'light',
}) async {
  usePhoneSize(tester, height: 2400);
  await tester.pumpWidget(await testScope(
    TestApp(home: home),
    role: role,
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [if (server != null) studioRepositoryProvider.overrideWith((ref) => server)],
  ));
  await tester.pumpAndSettle();
}

const _profile = ExpertOwnProfile(headline: 'Gold swing trader', bio: 'Hello **traders**', markets: ['gold'], languages: ['en']);

void main() {
  group('role gating', () {
    testWidgets('expert: Profile → «Expert studio» row opens the native studio (3 rows + Open on web)', (tester) async {
      await _pump(tester, const ProfileScreen());
      await scrollTo(tester, find.text('Expert studio'));
      await tester.tap(find.text('Expert studio'));
      await tester.pumpAndSettle();
      expect(find.byType(ExpertStudioScreen), findsOneWidget);
      expect(find.text('Profile'), findsOneWidget);
      expect(find.text('Subscription plans'), findsOneWidget);
      expect(find.text('Earnings'), findsOneWidget);
      expect(find.text('Open on web'), findsOneWidget);
      expect(find.text('Demo payments'), findsOneWidget);
    });

    testWidgets('trader: no studio row on Profile, and the route goes back to Profile', (tester) async {
      await _pump(tester, const ProfileScreen(), role: UserRole.trader);
      expect(find.text('Expert studio'), findsNothing);

      usePhoneSize(tester, height: 2400);
      await tester.pumpWidget(await testScope(const TestApp(initialRoute: '/profile/expert-studio/plans'), role: UserRole.trader));
      await tester.pumpAndSettle();
      expect(find.byType(StudioPlansScreen), findsNothing);
      expect(find.byType(ProfileScreen), findsOneWidget);
    });
  });

  group('profile editor', () {
    for (final locale in ['en', 'ar']) {
      final ar = locale == 'ar';
      testWidgets('404 → «Create profile» → PUT with every field ($locale)', (tester) async {
        final server = FakeStudioServer();
        await _pump(tester, const StudioProfileScreen(), server: server, locale: locale);
        expect(find.text(ar ? 'لا يوجد ملف تعريفي بعد' : 'No expert profile yet'), findsOneWidget);
        await tester.tap(find.text(ar ? 'إنشاء الملف التعريفي' : 'Create profile'));
        await tester.pumpAndSettle();
        // counter «N / 120» in Western digits
        expect(find.text('0 / 120'), findsOneWidget);
        expect(find.text('0 / 5000'), findsOneWidget);
        await tester.enterText(find.byType(TextFormField).first, 'Gold swing trader');
        await tester.pumpAndSettle();
        expect(find.text('17 / 120'), findsOneWidget);
        await tester.tap(find.text(ar ? 'ذهب' : 'Gold'));
        await tester.pumpAndSettle();
        await scrollTo(tester, find.text(ar ? 'إظهار الملف في قائمة الخبراء' : 'Show the profile in the experts list'));
        await tester.tap(find.text(ar ? 'إظهار الملف في قائمة الخبراء' : 'Show the profile in the experts list'));
        await tester.pumpAndSettle();
        await scrollTo(tester, find.text(ar ? 'إنشاء الملف التعريفي' : 'Create profile').last);
        await tester.tap(find.text(ar ? 'إنشاء الملف التعريفي' : 'Create profile').last);
        await tester.pumpAndSettle();
        expect(server.profilePuts.single, {
          'headline': 'Gold swing trader',
          'bio': '',
          'markets': ['gold'],
          'languages': <String>[],
          'chat_enabled': true,
          'response_time_hint': null,
          'is_listed': false,
        });
        expect(find.text(ar ? 'تم الحفظ.' : 'Saved.'), findsOneWidget);
      });
    }

    testWidgets('existing profile: filled, headline required, bio preview toggle, 422 shows a calm line', (tester) async {
      final server = FakeStudioServer(storedProfile: _profile);
      await _pump(tester, const StudioProfileScreen(), server: server);
      expect(find.text('Gold swing trader'), findsOneWidget);
      expect(find.text('17 / 120'), findsOneWidget);
      await tester.tap(find.text('Preview'));
      await tester.pumpAndSettle();
      expect(find.text('Edit'), findsOneWidget);
      await tester.tap(find.text('Edit'));
      await tester.pumpAndSettle();

      await tester.enterText(find.byType(TextFormField).first, '');
      await tester.pumpAndSettle();
      await scrollTo(tester, find.text('Save'));
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      expect(find.text('Enter a headline.'), findsOneWidget);
      expect(server.profilePuts, isEmpty);

      await tester.enterText(find.byType(TextFormField).first, 'New headline');
      server.failNext = const ApiException(ApiErrorKind.validation, statusCode: 422, fieldErrors: {'headline': 'bad markdown'});
      await scrollTo(tester, find.text('Save'));
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      expect(find.text('Some details weren’t accepted. Please check them.'), findsOneWidget);
      expect(find.text('bad markdown'), findsOneWidget);
    });

    for (final (name, error, text) in [
      ('offline', const ApiException(ApiErrorKind.network), 'You’re offline'),
      ('403', const ApiException(ApiErrorKind.forbidden, statusCode: 403), 'Expert studio is for expert accounts only.'),
      ('503', const ApiException(ApiErrorKind.server, statusCode: 503), 'This service isn’t available right now. Try again later.'),
      ('429', const ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(seconds: 30)), null),
    ]) {
      testWidgets('load problem: $name', (tester) async {
        final server = FakeStudioServer(storedProfile: _profile)..failAlways = error;
        await _pump(tester, const StudioProfileScreen(), server: server);
        if (text != null) expect(find.text(text), findsOneWidget);
        expect(find.byType(TextFormField), findsNothing);
        expect(tester.takeException(), isNull);
      });
    }
  });

  group('plans', () {
    FakeStudioServer threeActive() => FakeStudioServer(storedProfile: _profile, plans: [
          fakePlanRow(id: 'a', name: 'Starter', price: '9.99', trialDays: 7),
          fakePlanRow(id: 'b', name: 'Pro', price: '29.00'),
          fakePlanRow(id: 'c', name: 'Desk', price: '49.00'),
          fakePlanRow(id: 'd', name: 'Old', price: '5.00', active: false),
        ]);

    testWidgets('list with «3 of 3 active»; a new plan starts paused; 409 shows the Arabic limit text', (tester) async {
      final server = threeActive();
      await _pump(tester, const StudioPlansScreen(), server: server, locale: 'ar');
      expect(find.text('المفعّلة: 3 من 3'), findsOneWidget);
      expect(find.text('Starter'), findsOneWidget);
      expect(find.text('متوقفة'), findsOneWidget);
      await scrollTo(tester, find.text('خطة جديدة'));
      await tester.tap(find.text('خطة جديدة'));
      await tester.pumpAndSettle();
      expect(find.byType(StudioPlanEditorScreen), findsOneWidget);
      // the limit is shown on the active switch before saving
      expect(find.text('يمكن تفعيل 3 خطط كحد أقصى'), findsOneWidget);

      final fields = find.byType(TextFormField);
      await tester.enterText(fields.at(0), 'Weekly');
      await tester.enterText(fields.at(2), '15');
      await tester.pumpAndSettle();
      // the server still says 409 (another device activated one): the Arabic text, no crash
      server.failNext = const ApiException(ApiErrorKind.conflict, statusCode: 409, message: 'At most 3 active plans');
      await scrollTo(tester, find.text('حفظ'));
      await tester.tap(find.text('حفظ'));
      await tester.pumpAndSettle();
      expect(find.text('يمكن تفعيل 3 خطط كحد أقصى'), findsNWidgets(2));

      await tester.tap(find.text('حفظ'));
      await tester.pumpAndSettle();
      expect(server.creates.last['price'], '15.00');
      expect(server.creates.last['is_active'], false);
      expect(find.byType(StudioPlansScreen), findsOneWidget);
      expect(find.text('Weekly'), findsOneWidget);
    });

    testWidgets('edit: currency and interval read-only, PATCH has only the change; «Stop plan» asks first', (tester) async {
      final server = threeActive();
      await _pump(tester, const StudioPlansScreen(), server: server);
      await tester.tap(find.text('Pro'));
      await tester.pumpAndSettle();
      expect(find.text('Edit plan'), findsOneWidget);
      expect(find.byType(SegmentedButton<String>), findsNothing);
      expect(find.text('USD'), findsOneWidget);
      expect(find.text('Monthly'), findsOneWidget);
      expect(find.text('Currency and billing period can’t be changed after the plan is created.'), findsOneWidget);

      await tester.enterText(find.byType(TextFormField).at(2), '35');
      await tester.pumpAndSettle();
      await scrollTo(tester, find.text('Save'));
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      expect(server.patches.single.$1, 'b');
      expect(server.patches.single.$2, {'price': '35.00'});

      await tester.tap(find.text('Starter'));
      await tester.pumpAndSettle();
      await scrollTo(tester, find.text('Stop plan'));
      await tester.tap(find.text('Stop plan'));
      await tester.pumpAndSettle();
      expect(find.text('Stop this plan?'), findsOneWidget);
      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();
      expect(server.deactivated, isEmpty);
      await tester.tap(find.text('Stop plan'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Stop plan').last);
      await tester.pumpAndSettle();
      expect(server.deactivated, ['a']);
      expect(find.text('Plan stopped.'), findsOneWidget);
      expect(find.text('2 of 3 active'), findsOneWidget);
    });

    testWidgets('create without a profile (404) → «Create your expert profile first»', (tester) async {
      final server = FakeStudioServer();
      await _pump(tester, const StudioPlansScreen(), server: server);
      expect(find.text('No plans yet'), findsOneWidget);
      await tester.tap(find.text('New plan'));
      await tester.pumpAndSettle();
      final fields = find.byType(TextFormField);
      await tester.enterText(fields.at(0), 'Monthly');
      await tester.enterText(fields.at(2), '10');
      await scrollTo(tester, find.text('Save'));
      await tester.tap(find.text('Save'));
      await tester.pumpAndSettle();
      expect(find.text('Create your expert profile first.'), findsOneWidget);
    });
  });

  group('earnings', () {
    for (final locale in ['en', 'ar']) {
      testWidgets('summary is labelled demo payments, Western digits ($locale)', (tester) async {
        await _pump(tester, const StudioEarningsScreen(), server: FakeStudioServer(), locale: locale);
        final ar = locale == 'ar';
        expect(find.text(ar ? 'مدفوعات تجريبية' : 'Demo payments'), findsOneWidget);
        expect(find.textContaining('40'), findsWidgets);
        expect(find.text(ar ? 'رسوم المنصة: 20%' : 'Platform fee: 20%'), findsOneWidget);
        expect(find.text('Omar Trader'), findsOneWidget);
        expect(find.textContaining(RegExp('[٠-٩]')), findsNothing);
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('empty earnings → calm empty state', (tester) async {
      final server = FakeStudioServer(earningsJson: {
        'currency': 'USD', 'platform_fee_pct': 20.0, 'active_subscribers': 0, 'by_status': {},
        'mrr': '0.00', 'churn_30d_pct': null, 'ended_30d': 0, 'months': [], 'recent_invoices': [],
      });
      await _pump(tester, const StudioEarningsScreen(), server: server);
      expect(find.text('No payments yet'), findsOneWidget);
    });
  });

  group('layout', () {
    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('text scale 2.0, $locale, $theme: every studio screen without overflow', (tester) async {
          useLargeText(tester);
          for (final screen in <Widget>[
            const ExpertStudioScreen(),
            const StudioProfileScreen(),
            const StudioPlansScreen(),
            const StudioPlanEditorScreen(planId: 'a'),
            const StudioPlanEditorScreen(),
            const StudioEarningsScreen(),
          ]) {
            await _pump(
              tester,
              screen,
              locale: locale,
              theme: theme,
              server: FakeStudioServer(storedProfile: _profile, plans: [fakePlanRow(id: 'a', trialDays: 7)]),
            );
            expect(tester.takeException(), isNull, reason: '$screen');
            await tester.pumpWidget(const SizedBox());
          }
        });
      }
    }
  });
}
