// R8b: صفحة الدفع البيضا (ما في صفحة فاضية بلا خطأ أبدًا) + تصميم ملف الخبير،
// بطاقات الخطط، sheet الاشتراك، وبطاقة القائمة. وهمي بالكامل (خبراء، اشتراكات،
// صفحة دفع): ولا شبكة ولا WebView حقيقي.

import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:webview_flutter/webview_flutter.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/format/unit_text.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/community/data/expert_subscriptions_repository.dart';
import 'package:trading_app/features/community/data/experts_repository.dart';
import 'package:trading_app/features/community/views/checkout_screen.dart';
import 'package:trading_app/features/community/views/community_screen.dart';
import 'package:trading_app/features/community/views/expert_detail_screen.dart';
import 'package:trading_app/features/community/widgets/checkout_web_page.dart';
import 'package:trading_app/features/community/widgets/expert_card.dart';
import 'package:trading_app/features/community/widgets/plan_card.dart';
import 'package:trading_app/features/community/widgets/subscribe_sheet.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_checkout_web_page.dart';
import '../../helpers/fake_experts.dart';
import '../../helpers/test_app.dart';

late FakeExpertsRepository experts;
late FakeExpertSubscriptionsRepository subs;
late FakeCheckoutPages pages;

/// علامات العزل LTR (من رموزها)
final lri = String.fromCharCode(0x2066);
final pdi = String.fromCharCode(0x2069);

/// خبير بخطتين: "Basic" أرخص بدون تجربة وبدون مزايا، "Pro" فيها تجربة 7 أيام
Map<String, Object?> mixedExpert() => fakeExpertRow(
      id: 'expert-9',
      name: 'Nadia Karam',
      headline: 'Swing trader',
      plans: [
        fakePlanRow(
          id: 'plan-basic',
          expertId: 'expert-9',
          name: 'Basic',
          price: '9.99',
          perks: const {'premium_posts': false, 'chat': false, 'signals_feed': false},
        ),
        fakePlanRow(
          id: 'plan-pro',
          expertId: 'expert-9',
          name: 'Pro',
          price: '19.00',
          trialDays: 7,
          perks: const {'premium_posts': true, 'chat': false, 'signals_feed': true},
          description: 'Weekly gold outlook',
        ),
      ],
    );

Future<void> pumpCommunity(
  WidgetTester tester, {
  List<Map<String, Object?>>? rows,
  FakeExpertSubscriptionsRepository? server,
  String locale = 'en',
  String theme = 'light',
  double height = 3000,
}) async {
  experts = FakeExpertsRepository(rows: rows);
  subs = server ?? FakeExpertSubscriptionsRepository();
  pages = FakeCheckoutPages();
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(home: CommunityScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      expertsRepositoryProvider.overrideWithValue(experts),
      expertSubscriptionsRepositoryProvider.overrideWithValue(subs),
      checkoutWebPageFactoryProvider.overrideWithValue(pages.create),
    ],
  ));
  await settleMocks(tester);
}

Future<void> openProfile(WidgetTester tester, String id) async {
  testRouter(tester).push<void>(AppRoutes.expertDetail(id));
  await tester.pumpAndSettle();
}

Finder cardOf(String name) => find.ancestor(of: find.text(name), matching: find.byType(ExpertCard));

/// ملف لينا → زر الخطة → "Continue to payment" (الصفحة بتضل عم تحمّل)
Future<void> openLoadingCheckout(WidgetTester tester) async {
  await pumpCommunity(tester, height: 812);
  await openProfile(tester, kLinaId);
  // Prompt 11: صف المتابعة تحت بطاقة الملف زحّ زر الخطة لتحت شوي
  await scrollTo(tester, find.text('Subscribe · 29 USD / month'));
  await tester.tap(find.text('Subscribe · 29 USD / month'));
  await tester.pumpAndSettle();
  pages.autoFinish = false;
  await tester.tap(find.text('Continue to payment'));
  for (var i = 0; i < 5; i++) {
    await tester.pump(const Duration(milliseconds: 100));
  }
  expect(find.byType(CheckoutScreen), findsOneWidget);
}

void expectCheckoutError(WidgetTester tester) {
  expect(find.text('The payment page didn’t load'), findsOneWidget);
  expect(find.text('Try again'), findsOneWidget);
  expect(find.text('Close payment page'), findsOneWidget, reason: 'Close in the error state too');
}

void main() {
  group('Checkout: never a blank page', () {
    test('JavaScript stays off on the checkout (the demo page has no scripts); the reader keeps its own setting', () {
      expect(kCheckoutJavaScriptMode, JavaScriptMode.disabled);
      final checkout = File('lib/features/community/widgets/checkout_web_page.dart').readAsStringSync();
      expect(checkout, contains('setJavaScriptMode(kCheckoutJavaScriptMode)'));
      expect(checkout, isNot(contains('addJavaScriptChannel')));
      expect(checkout, isNot(contains('JavaScriptMode.unrestricted')));
      expect(checkout, isNot(contains('setUserAgent')));
      expect(checkout, isNot(contains('headers:')), reason: 'no app tokens or cookies');
      final reader = File('lib/features/news/widgets/reader_web_page.dart').readAsStringSync();
      expect(reader, contains('setJavaScriptMode(JavaScriptMode.unrestricted)'), reason: 'N1 unchanged');
    });

    test('host rule: a finished page counts only on the checkout host (not blank, not another host)', () {
      final policy = CheckoutNavigationPolicy(
        start: Uri.parse('https://$kTestCheckoutHost/api/v1/pay/demo/chk-1'),
        checkoutId: 'chk-1',
      );
      expect(policy.showsCheckout('https://$kTestCheckoutHost/api/v1/pay/demo/chk-1'), isTrue);
      expect(policy.showsCheckout('https://$kTestCheckoutHost/api/v1/pay/demo/chk-1/confirm'), isTrue);
      for (final url in [null, '', 'about:blank', 'https://evil.example/x', 'https://www.$kTestCheckoutHost/x', 'data:,']) {
        expect(policy.showsCheckout(url), isFalse, reason: '$url');
      }
    });

    testWidgets('a redirect to a blocked host before the page loads → the error state, not a white page',
        (tester) async {
      await openLoadingCheckout(tester);
      final page = pages.single;
      expect(page.navigate('https://other-host.example/pay'), isA<CheckoutBlock>());
      await tester.pump();
      expectCheckoutError(tester);
      await tester.tap(find.text('Try again'));
      await tester.pump();
      expect(page.loads, hasLength(2));
      expect(find.text('The payment page didn’t load'), findsNothing);
      page.finish();
      await tester.pumpAndSettle();
      expect(find.text('The payment page didn’t load'), findsNothing);
      await tester.tap(find.byTooltip('Close payment page'));
      await tester.pumpAndSettle();
    });

    testWidgets('"finished" on an empty page (about:blank) → the error state', (tester) async {
      await openLoadingCheckout(tester);
      pages.single.finishBlank();
      await tester.pump();
      expectCheckoutError(tester);
      await tester.tap(find.text('Close payment page'));
      await tester.pumpAndSettle();
      expect(find.byType(CheckoutScreen), findsNothing);
      expect(find.text('Payment closed. Nothing was changed.'), findsOneWidget);
    });

    testWidgets('nothing loaded within 20 s → the error state (Try again + Close); thin progress bar meanwhile',
        (tester) async {
      await openLoadingCheckout(tester);
      final page = pages.single;
      final bar = find.byType(LinearProgressIndicator);
      expect(bar, findsOneWidget);
      expect(tester.getSize(bar).height, lessThanOrEqualTo(4));
      page.events.onProgress(5);
      await tester.pump();
      expect(tester.widget<LinearProgressIndicator>(bar).value, isNull, reason: 'moving, not a dot');
      page.events.onProgress(60);
      await tester.pump();
      expect(tester.widget<LinearProgressIndicator>(bar).value, closeTo(0.6, 0.001));
      await tester.pump(const Duration(seconds: 18));
      expect(find.text('The payment page didn’t load'), findsNothing);
      await tester.pump(const Duration(seconds: 3));
      expectCheckoutError(tester);
      expect(bar, findsNothing);
      await tester.tap(find.text('Close payment page'));
      await tester.pumpAndSettle();
      expect(find.byType(CheckoutScreen), findsNothing);
    });

    // R8c (the phone): wrong device clock → certificate error (ERR_CERT_DATE_INVALID)
    // → the WebView still reports "finished" on the checkout URL itself. That
    // finish used to clear the error → white page.
    testWidgets('R8c: an SSL / main-frame error stays even when the WebView then reports "finished" on the same URL',
        (tester) async {
      await openLoadingCheckout(tester);
      final page = pages.single;
      page.failMainFrame();
      page.finish();
      page.events.onPageStarted();
      page.finish();
      await tester.pump();
      expectCheckoutError(tester);
      await tester.pump(const Duration(seconds: 25));
      expectCheckoutError(tester);
      // Try again = a fresh load: a real finish now shows the page
      await tester.tap(find.text('Try again'));
      await tester.pump();
      expect(page.loads, hasLength(2));
      expect(find.text('The payment page didn’t load'), findsNothing);
      page.finish();
      await tester.pump(const Duration(seconds: 25));
      expect(find.text('The payment page didn’t load'), findsNothing);
      expect(find.byKey(FakeCheckoutWebPage.viewKey), findsOneWidget);
      await tester.tap(find.byTooltip('Close payment page'));
      await tester.pumpAndSettle();
    });

    test('R8c: the real WebView sends an SSL error to the error state (certificate never accepted)', () {
      final source = File('lib/features/community/widgets/checkout_web_page.dart').readAsStringSync();
      final ssl = source.substring(source.indexOf('onSslAuthError:'));
      expect(ssl.substring(0, ssl.indexOf('},')), allOf(contains('error.cancel()'), contains('onMainFrameError(kind: WebLoadError.certificate)')));
      expect(source, isNot(contains('error.proceed()')));
    });

    testWidgets('after the page loaded, a link to another host is ignored: the form stays (no error)', (tester) async {
      await openLoadingCheckout(tester);
      final page = pages.single;
      page.finish();
      await tester.pump();
      page.navigate('https://evil.example/ad');
      await tester.pump();
      expect(find.text('The payment page didn’t load'), findsNothing);
      expect(find.byKey(FakeCheckoutWebPage.viewKey), findsOneWidget);
      await tester.tap(find.byTooltip('Close payment page'));
      await tester.pumpAndSettle();
    });
  });

  group('Expert profile', () {
    testWidgets('back arrow only (no duplicated name title); the name in the card names the screen', (tester) async {
      final semantics = tester.ensureSemantics();
      await pumpCommunity(tester);
      await openProfile(tester, kLinaId);
      expect(find.text('Lina Haddad'), findsOneWidget, reason: 'once, in the profile card');
      expect(find.byType(BackButton), findsOneWidget);
      expect(
        tester.getSemantics(find.text('Lina Haddad')),
        isSemantics(label: 'Lina Haddad', isHeader: true, namesRoute: true),
      );
      semantics.dispose();
    });

    testWidgets('profile card: Expert badge, headline, bio as plain text, markets, languages, response time, subscribers',
        (tester) async {
      await pumpCommunity(tester);
      await openProfile(tester, kLinaId);
      expect(find.text('Expert'), findsOneWidget);
      expect(find.text('Gold and macro analyst'), findsOneWidget);
      expect(find.text('Bio in Markdown'), findsOneWidget, reason: 'Markdown marks removed');
      expect(find.text('Arabic, English'), findsOneWidget);
      expect(find.text('Within a day'), findsOneWidget);
      expect(find.text('2 subscribers'), findsOneWidget);
      expect(find.text('More'), findsNothing, reason: 'short bio');
    });

    testWidgets('no response time → no row; 0 subscribers → no row; a long bio folds after 4 lines with More / Less',
        (tester) async {
      final row = fakeExpertRow(id: kLinaId, name: 'Lina Haddad', plans: [
        fakePlanRow(id: 'plan-lina', expertId: kLinaId, name: 'Gold desk'),
      ])
        ..['subscribers_count'] = 0
        ..['bio'] = List.filled(40, 'I trade gold around the London open and explain every setup.').join(' ');
      await pumpCommunity(tester, rows: [row]);
      await openProfile(tester, kLinaId);
      expect(find.byIcon(Icons.schedule_rounded), findsNothing);
      expect(find.byIcon(Icons.group_outlined), findsNothing);
      final bio = find.textContaining('I trade gold');
      expect(tester.widget<Text>(bio).maxLines, 4);
      await tester.tap(find.text('More'));
      await tester.pumpAndSettle();
      expect(tester.widget<Text>(bio).maxLines, isNull);
      expect(find.text('Less'), findsOneWidget);
    });
  });

  group('Plan cards', () {
    test('price: number then currency, Western digits, no .00 for whole numbers', () {
      final u = UnitText(AppLocalizations(const Locale('en')));
      expect(u.moneyFormatted(planNumber(9.99), 'USD'), '9.99 USD');
      expect(u.moneyFormatted(planNumber(29), 'USD'), '29 USD');
      expect(u.moneyFormatted(planNumber(1200.5), 'EUR'), '1,200.50 EUR');
    });

    testWidgets('EN: one card per plan, price "9.99 USD / month", trial pill only with trial_days > 0, perks only from the server',
        (tester) async {
      await pumpCommunity(tester, rows: [mixedExpert()]);
      await openProfile(tester, 'expert-9');
      expect(find.byType(PlanCard), findsNWidgets(2));
      expect(find.text('9.99 USD / month'), findsOneWidget);
      expect(find.text('19 USD / month'), findsOneWidget);
      expect(find.text('7 days free'), findsOneWidget);
      final basic = find.ancestor(of: find.text('Basic'), matching: find.byType(PlanCard));
      final pro = find.ancestor(of: find.text('Pro'), matching: find.byType(PlanCard));
      expect(find.descendant(of: basic, matching: find.text('What you get')), findsNothing, reason: 'all perks false');
      expect(find.descendant(of: basic, matching: find.text('7 days free')), findsNothing);
      expect(find.descendant(of: pro, matching: find.text('What you get')), findsOneWidget);
      expect(find.descendant(of: pro, matching: find.text('Subscriber posts')), findsOneWidget);
      expect(find.descendant(of: pro, matching: find.text('Expert signals')), findsOneWidget);
      expect(find.descendant(of: pro, matching: find.text('Private chat')), findsNothing);
      expect(find.descendant(of: pro, matching: find.text('Weekly gold outlook')), findsOneWidget);
    });

    testWidgets('button labels; exactly one primary (the trial plan, else the cheapest)', (tester) async {
      await pumpCommunity(tester, rows: [mixedExpert(), ...fakeExpertRows()]);
      await openProfile(tester, 'expert-9');
      expect(find.byType(FilledButton), findsOneWidget);
      expect(find.widgetWithText(FilledButton, 'Start 7-day free trial'), findsOneWidget);
      expect(find.widgetWithText(OutlinedButton, 'Subscribe · 9.99 USD / month'), findsOneWidget);

      testRouter(tester).pop();
      await tester.pumpAndSettle();
      await openProfile(tester, kSaraId);
      expect(find.byType(FilledButton), findsOneWidget);
      expect(find.widgetWithText(FilledButton, 'Subscribe · 15 USD / month'), findsOneWidget, reason: 'cheapest');
      expect(find.widgetWithText(OutlinedButton, 'Subscribe · 150 USD / year'), findsOneWidget);
    });

    testWidgets('a plan without a perks field shows no "What you get" (never invented)', (tester) async {
      final row = mixedExpert();
      for (final plan in (row['plans']! as List).cast<Map<String, Object?>>()) {
        plan.remove('perks');
      }
      await pumpCommunity(tester, rows: [row]);
      await openProfile(tester, 'expert-9');
      expect(find.text('What you get'), findsNothing);
    });

    testWidgets('each plan card is one screen-reader node; the button has its own label', (tester) async {
      final semantics = tester.ensureSemantics();
      await pumpCommunity(tester, rows: [mixedExpert()]);
      await openProfile(tester, 'expert-9');
      expect(
        find.bySemanticsLabel(
            'Pro, 19 USD per month, 7 days free, includes subscriber posts, expert signals, Weekly gold outlook'),
        findsOneWidget,
      );
      expect(find.bySemanticsLabel('Basic, 9.99 USD per month'), findsOneWidget);
      expect(
        tester.getSemantics(find.widgetWithText(FilledButton, 'Start 7-day free trial')),
        isSemantics(label: 'Start 7-day free trial', hint: 'Subscribe to Nadia Karam, plan Pro', isButton: true),
      );
      semantics.dispose();
    });

    testWidgets('AR: the amount keeps a fixed left-to-right order inside Arabic text; plural days', (tester) async {
      await pumpCommunity(tester, rows: [mixedExpert()], locale: 'ar');
      await openProfile(tester, 'expert-9');
      // R9c: السعر الكبير كمان "دولار" (كان "9.99 USD")
      expect(find.text('${lri}9.99$pdi دولار / شهر'), findsOneWidget);
      expect(find.text('7 أيام مجانًا'), findsOneWidget);
      expect(find.text('بدء التجربة المجانية (7 أيام)'), findsOneWidget);
      // R9b: بالنص الجاري (الزر) = "دولار"
      expect(find.text('الاشتراك · ${lri}9.99$pdi دولار / شهر'), findsOneWidget);
      expect(find.textContaining('USD 9.99'), findsNothing);
    });
  });

  group('Arabic plurals (days)', () {
    final en = AppLocalizations(const Locale('en'));
    final ar = AppLocalizations(const Locale('ar'));

    test('1, 2, 7, 14 days', () {
      expect([1, 2, 7, 14].map(ar.dayCount), ['يوم واحد', 'يومان', '7 أيام', '14 يومًا']);
      expect([1, 2, 7, 14].map(en.dayCount), ['1 day', '2 days', '7 days', '14 days']);
      expect([1, 2, 7, 14].map(ar.planTrialPill), ['يوم واحد مجانًا', 'يومان مجانًا', '7 أيام مجانًا', '14 يومًا مجانًا']);
      expect(en.planStartTrial(1), 'Start 1-day free trial');
      expect(en.planTrialThen(14, '9.99 USD / month'), 'Free for 14 days, then 9.99 USD / month');
      expect(ar.planTrialThen(2, 'X'), 'يومان مجانًا، ثم X');
    });

    test('interval strings for the server values month / year (EN + AR)', () {
      expect([en.planPerMonth, en.planPerYear], ['/ month', '/ year']);
      expect([ar.planPerMonth, ar.planPerYear], ['/ شهر', '/ سنة']);
      expect(ar.expertSubscribers(2), 'مشتركان');
      expect(ar.expertSubscribers(11), '11 مشتركًا');
    });
  });

  group('Subscribe sheet', () {
    testWidgets('trial line, perks, "Cancel any time", demo + not-advice notes, Continue + Cancel', (tester) async {
      await pumpCommunity(tester, rows: [mixedExpert()]);
      await openProfile(tester, 'expert-9');
      await tester.tap(find.text('Start 7-day free trial'));
      await tester.pumpAndSettle();
      final sheet = find.byType(SubscribeSheet);
      Finder inSheet(String text) => find.descendant(of: sheet, matching: find.text(text));
      expect(inSheet('Pro'), findsOneWidget);
      expect(inSheet('19 USD / month'), findsOneWidget);
      expect(inSheet('Free for 7 days, then 19 USD / month'), findsOneWidget);
      expect(inSheet('What you get'), findsOneWidget);
      expect(inSheet('Expert signals'), findsOneWidget);
      expect(inSheet('Cancel any time'), findsOneWidget);
      expect(find.descendant(of: sheet, matching: find.textContaining('No real money')), findsOneWidget);
      expect(find.descendant(of: sheet, matching: find.textContaining('not financial advice')), findsOneWidget);
      expect(find.descendant(of: sheet, matching: find.widgetWithText(FilledButton, 'Continue to payment')), findsOneWidget);
      expect(find.descendant(of: sheet, matching: find.widgetWithText(TextButton, 'Cancel')), findsOneWidget);
    });

    testWidgets('no trial: the price line only (no trial line)', (tester) async {
      await pumpCommunity(tester, rows: [mixedExpert()]);
      await openProfile(tester, 'expert-9');
      await tester.tap(find.text('Subscribe · 9.99 USD / month'));
      await tester.pumpAndSettle();
      final sheet = find.byType(SubscribeSheet);
      expect(find.descendant(of: sheet, matching: find.text('9.99 USD / month')), findsOneWidget);
      expect(find.descendant(of: sheet, matching: find.textContaining('Free for')), findsNothing);
      expect(find.descendant(of: sheet, matching: find.text('What you get')), findsNothing);
    });

    testWidgets('text scale 2.0: the sheet scrolls to "Continue to payment", nothing overflows', (tester) async {
      useLargeText(tester);
      await pumpCommunity(tester, rows: [mixedExpert()], height: 812);
      await openProfile(tester, 'expert-9');
      await scrollTo(tester, find.text('Start 7-day free trial'));
      await tester.tap(find.text('Start 7-day free trial'));
      await tester.pumpAndSettle();
      final scroll = find.descendant(of: find.byType(SubscribeSheet), matching: find.byType(Scrollable)).first;
      expect(tester.state<ScrollableState>(scroll).position.maxScrollExtent, greaterThan(0));
      await tester.scrollUntilVisible(find.text('Continue to payment'), 200, scrollable: scroll);
      await tester.pumpAndSettle();
      expect(find.text('Continue to payment').hitTestable(), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  });

  group('EN + AR, light + dark, text scale 2.0', () {
    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('$locale $theme: list, profile and sheet fit; 48 dp targets', (tester) async {
          useLargeText(tester);
          await pumpCommunity(
            tester,
            rows: [mixedExpert(), ...fakeExpertRows()],
            server: FakeExpertSubscriptionsRepository(rows: [fakeSubscriptionRow()]),
            locale: locale,
            theme: theme,
            height: 812,
          );
          await tester.tap(find.text(locale == 'en' ? 'Experts' : 'الخبراء'));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);
          await expectLater(tester, meetsGuideline(androidTapTargetGuideline));

          await openProfile(tester, 'expert-9');
          expect(find.byType(ExpertDetailScreen), findsOneWidget);
          expect(tester.takeException(), isNull);
          await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
          await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
          final trial = find.text(locale == 'en' ? 'Start 7-day free trial' : 'بدء التجربة المجانية (7 أيام)');
          await scrollTo(tester, trial);
          await tester.tap(trial);
          await tester.pumpAndSettle();
          expect(find.byType(SubscribeSheet), findsOneWidget);
          expect(tester.takeException(), isNull);
          await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
          Navigator.of(tester.element(find.byType(SubscribeSheet))).pop();
          await tester.pumpAndSettle();

          testRouter(tester).pop();
          await tester.pumpAndSettle();
          await openProfile(tester, kLinaId); // مشترك: بطاقة الحالة + "Your plan"
          await scrollTo(tester, find.text(locale == 'en' ? 'Your plan' : 'خطتك'));
          expect(find.text(locale == 'en' ? 'Your plan' : 'خطتك'), findsOneWidget);
          expect(tester.takeException(), isNull);
          await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
        });
      }
    }
  });
}
