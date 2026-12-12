// R8: خبراء حقيقيين + حالة الاشتراك + الدفع بـ WebView. قائمة كسولة بصفحات،
// ملف الخبير (كل الخطط، بدون تقييم / تخصصات، بدون Subscribe لملفك)، أسطر
// الحالة (تجربة / تجديد / ينتهي / مشكلة دفع / منتهي)، سياسة التنقّل بصفحة الدفع
// (المضيف نفسه بس)، خطأ التحميل + Try again، ولا رابط دفع بالسجلات، تحديث
// الحالة عند الرجوع للتطبيق، وزر Subscribe بالمنشور المقفول (بس مع تطابق أكيد).

import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_page.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/community/data/expert_subscriptions_repository.dart';
import 'package:trading_app/features/community/data/experts_repository.dart';
import 'package:trading_app/features/community/data/posts_repository.dart';
import 'package:trading_app/features/community/models/expert.dart';
import 'package:trading_app/features/community/views/checkout_screen.dart';
import 'package:trading_app/features/community/views/community_screen.dart';
import 'package:trading_app/features/community/views/expert_detail_screen.dart';
import 'package:trading_app/models/user_model.dart';
import 'package:trading_app/features/community/views/expert_dashboard_screen.dart';
import 'package:trading_app/features/community/widgets/checkout_web_page.dart';
import 'package:trading_app/features/community/widgets/expert_card.dart';
import 'package:trading_app/features/community/widgets/post_card.dart';

import '../../helpers/fake_checkout_web_page.dart';
import '../../helpers/fake_experts.dart';
import '../../helpers/fake_posts_repository.dart';
import '../../helpers/test_app.dart';

late FakeExpertsRepository experts;
late FakeExpertSubscriptionsRepository subs;
late FakeCheckoutPages pages;

Future<void> pumpCommunity(
  WidgetTester tester, {
  FakeExpertsRepository? expertsRepo,
  FakeExpertSubscriptionsRepository? server,
  FakePostsRepository? posts,
  String locale = 'en',
  String theme = 'light',
  double height = 3000,
  UserRole role = UserRole.trader,
}) async {
  experts = expertsRepo ?? FakeExpertsRepository();
  subs = server ?? FakeExpertSubscriptionsRepository();
  pages = FakeCheckoutPages();
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(home: CommunityScreen()),
    locale: locale,
    role: role,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      expertsRepositoryProvider.overrideWithValue(experts),
      expertSubscriptionsRepositoryProvider.overrideWithValue(subs),
      checkoutWebPageFactoryProvider.overrideWithValue(pages.create),
      if (posts != null) postsRepositoryProvider.overrideWithValue(posts),
    ],
  ));
  await settleMocks(tester);
}

Future<void> openTab(WidgetTester tester, String label) async {
  await tester.tap(find.text(label));
  await tester.pumpAndSettle();
}

Finder cardOf(String name) => find.ancestor(of: find.text(name), matching: find.byType(ExpertCard));

/// بطاقة [name] بالقائمة → الملف → زر الخطة ([button]) → الـ sheet
Future<void> subscribeFromProfile(WidgetTester tester, String name, String button) async {
  await tester.tap(find.text(name));
  await tester.pumpAndSettle();
  await tester.tap(find.text(button));
  await tester.pumpAndSettle();
}

String doneUrl(String status) =>
    'https://$kTestCheckoutHost/api/v1/pay/demo/chk-1/done?checkout_id=chk-1&status=$status';

/// الصفحة التانية بتفشل مرة وحدة
class _FailingNextPage extends FakeExpertsRepository {
  _FailingNextPage({super.rows}) : super(pageSize: 2);

  var _failed = false;

  @override
  Future<ApiPage<Expert>> page({required int offset}) {
    if (offset > 0 && !_failed) {
      _failed = true;
      pageOffsets.add(offset);
      return Future.error(const SocketException('offline'));
    }
    return super.page(offset: offset);
  }
}

/// Subscribe → صفحة الدفع → رابط ممنوع → نجاح
Future<void> _payOnce(WidgetTester tester) async {
  await pumpCommunity(tester);
  await openTab(tester, 'Experts');
  await subscribeFromProfile(tester, 'Lina Haddad', 'Subscribe · 29 USD / month');
  await tester.tap(find.text('Continue to payment'));
  await tester.pumpAndSettle();
  pages.single.finish();
  pages.single.navigate('https://evil.example/x?token=secret');
  subs.grant(kLinaId);
  pages.single.navigate(doneUrl('succeeded'));
  await tester.pumpAndSettle();
}

void main() {
  group('Experts list (GET /experts, lazy, paged)', () {
    testWidgets('nothing is requested until Experts opens; then one page; more pages while scrolling', (tester) async {
      await pumpCommunity(
        tester,
        expertsRepo: FakeExpertsRepository(rows: [
          for (var i = 0; i < 25; i++) fakeExpertRow(id: 'e-$i', name: 'Expert $i', plans: [fakePlanRow(id: 'p-$i', expertId: 'e-$i', name: 'Plan $i')]),
        ], pageSize: 10),
        height: 812,
      );
      expect(experts.pageOffsets, isEmpty);
      final reads = subs.mineCalls;
      await openTab(tester, 'Experts');
      expect(experts.pageOffsets, [0]);
      expect(subs.mineCalls, greaterThan(reads), reason: 'opening Experts re-reads /me/subscriptions');
      await tester.scrollUntilVisible(find.text('Expert 24'), 400, scrollable: find.byType(Scrollable).last);
      await tester.pumpAndSettle();
      expect(experts.pageOffsets, [0, 10, 20]);
      expect(find.text('Expert 24'), findsOneWidget);
    });

    testWidgets('a failed next page says so with Try again; the loaded cards stay', (tester) async {
      await pumpCommunity(
        tester,
        expertsRepo: _FailingNextPage(rows: [for (var i = 0; i < 4; i++) fakeExpertRow(id: 'e-$i', name: 'Expert $i')]),
      );
      await openTab(tester, 'Experts');
      expect(experts.pageOffsets, [0, 2]);
      expect(find.text('More experts could not be loaded.'), findsOneWidget);
      expect(find.text('Expert 1'), findsOneWidget);
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(experts.pageOffsets, [0, 2, 2]);
      expect(find.text('Expert 3'), findsOneWidget);
      expect(find.text('More experts could not be loaded.'), findsNothing);
    });

    testWidgets('first page offline → a clear state with Try again, nothing crashes', (tester) async {
      await pumpCommunity(tester);
      experts.failNext = const SocketException('offline');
      await openTab(tester, 'Experts');
      expect(find.byType(ExpertCard), findsNothing);
      expect(find.text('Try again'), findsOneWidget);
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(find.byType(ExpertCard), findsNWidgets(3));
    });
  });

  group('Expert profile (GET /experts/{id})', () {
    testWidgets('all active plans (cheapest first), markets, languages; no rating or specialties', (tester) async {
      await pumpCommunity(tester);
      await openTab(tester, 'Experts');
      await tester.tap(find.text('Sara Nassar'));
      await tester.pumpAndSettle();
      expect(find.byType(ExpertDetailScreen), findsOneWidget);
      expect(experts.detailIds, contains(kSaraId));
      expect(find.text('Plans'), findsOneWidget);
      final monthly = tester.getTopLeft(find.text('Monthly'));
      final yearly = tester.getTopLeft(find.text('Yearly'));
      expect(monthly.dy, lessThan(yearly.dy));
      expect(find.text('Subscribe · 15 USD / month'), findsOneWidget);
      expect(find.text('Subscribe · 150 USD / year'), findsOneWidget);
      expect(find.text('English, French'), findsOneWidget);
      expect(find.text('Indices'), findsOneWidget);
      expect(find.byIcon(Icons.star_rounded), findsNothing);
      expect(find.text('Chat'), findsNothing);
    });

    testWidgets('your own expert profile (R6c: via the dashboard → "See your page as traders see it"): the note, '
        'plans without buttons, no status card', (tester) async {
      await pumpCommunity(
        tester,
        role: UserRole.expert,
        expertsRepo: FakeExpertsRepository(rows: [
          fakeExpertRow(id: 'test-user', name: 'Me Myself', plans: [fakePlanRow(id: 'p-me', expertId: 'test-user', name: 'My plan')]),
          ...fakeExpertRows(),
        ]),
      );
      await openTab(tester, 'Experts');
      expect(find.descendant(of: cardOf('Me Myself'), matching: find.text('Subscribed')), findsNothing);
      await tester.tap(find.text('Me Myself'));
      await tester.pumpAndSettle();
      expect(find.byType(ExpertDashboardScreen), findsOneWidget);
      await tester.tap(find.text('See your page as traders see it'));
      await tester.pumpAndSettle();
      expect(find.byType(ExpertDetailScreen), findsOneWidget);
      expect(find.text('This is how traders see your profile.'), findsOneWidget);
      expect(find.text('My plan'), findsOneWidget, reason: 'traders see the plans');
      expect(find.byType(FilledButton), findsNothing);
      expect(find.byType(OutlinedButton), findsNothing);
      expect(find.textContaining('Subscribe ·'), findsNothing);
      expect(find.textContaining('Subscribed'), findsNothing);
      expect(find.text('Cancel subscription'), findsNothing);
    });

    testWidgets('an expert that no longer exists: a clear state, no crash', (tester) async {
      await pumpCommunity(tester);
      testRouter(tester).push<void>(AppRoutes.expertDetail('missing'));
      await tester.pumpAndSettle();
      expect(find.text('This expert is no longer listed'), findsOneWidget);
    });

    testWidgets('app back in the foreground while a profile is open → /me/subscriptions again (no polling)',
        (tester) async {
      await pumpCommunity(tester);
      await openTab(tester, 'Experts');
      await tester.tap(find.text('Lina Haddad'));
      await tester.pumpAndSettle();
      final reads = subs.mineCalls;
      await tester.pump(const Duration(minutes: 5));
      expect(subs.mineCalls, reads, reason: 'no polling');
      for (final state in [AppLifecycleState.inactive, AppLifecycleState.hidden, AppLifecycleState.paused]) {
        tester.binding.handleAppLifecycleStateChanged(state);
      }
      await tester.pump();
      expect(subs.mineCalls, reads);
      subs.grant(kLinaId);
      for (final state in [AppLifecycleState.hidden, AppLifecycleState.inactive, AppLifecycleState.resumed]) {
        tester.binding.handleAppLifecycleStateChanged(state);
      }
      await tester.pumpAndSettle();
      expect(subs.mineCalls, greaterThan(reads));
      expect(find.text('Subscribed · Gold desk'), findsOneWidget);
    });

    testWidgets('pull to refresh on Experts re-reads /me/subscriptions', (tester) async {
      await pumpCommunity(tester);
      await openTab(tester, 'Experts');
      final reads = subs.mineCalls;
      subs.grant(kOmarId, expertName: 'Omar Saleh', planId: 'plan-omar');
      await tester.drag(find.text('Lina Haddad'), const Offset(0, 1200)); // ربع الارتفاع (3000) على الأقل
      await tester.pump();
      await tester.pump(const Duration(seconds: 1));
      await tester.pumpAndSettle();
      expect(subs.mineCalls, greaterThan(reads));
      expect(find.descendant(of: cardOf('Omar Saleh'), matching: find.text('Subscribed')), findsOneWidget);
    });
  });

  group('Subscription status card (profile) + Subscribed pill (list)', () {
    for (final (name, row, line) in [
      ('trialing', fakeSubscriptionRow(status: 'trialing'), 'Trial ends Jan 12, 2027'),
      ('active', fakeSubscriptionRow(), 'Renews Jan 12, 2027'),
      ('canceled at period end', fakeSubscriptionRow(cancelAtPeriodEnd: true), 'Ends Jan 12, 2027'),
      (
        'past_due (3 days grace)',
        fakeSubscriptionRow(status: 'past_due', graceEndsAt: DateTime.utc(2026, 12, 14, 12)),
        'Payment problem: the last renewal failed. Access continues until Dec 14, 2026.',
      ),
    ]) {
      testWidgets('$name → "Subscribed · Gold desk" + "$line" above the plans; "Your plan"; no plan buttons',
          (tester) async {
        await pumpCommunity(tester, server: FakeExpertSubscriptionsRepository(rows: [row]));
        await openTab(tester, 'Experts');
        expect(find.descendant(of: cardOf('Lina Haddad'), matching: find.text('Subscribed')), findsOneWidget);
        expect(find.descendant(of: cardOf('Omar Saleh'), matching: find.text('Subscribed')), findsNothing);
        await tester.tap(find.text('Lina Haddad'));
        await tester.pumpAndSettle();
        expect(find.text('Subscribed · Gold desk'), findsOneWidget);
        expect(find.text(line), findsOneWidget);
        expect(tester.getTopLeft(find.text(line)).dy, lessThan(tester.getTopLeft(find.text('Plans')).dy));
        expect(find.text('Your plan'), findsOneWidget);
        expect(find.textContaining('Subscribe ·'), findsNothing);
        expect(
          find.text(row['cancel_at_period_end'] == true ? 'Resume subscription' : 'Cancel subscription'),
          findsOneWidget,
        );
      });
    }

    testWidgets('subscribed to one plan of two: "Your plan" on it, the other plan has no button (409 otherwise)',
        (tester) async {
      await pumpCommunity(
        tester,
        server: FakeExpertSubscriptionsRepository(rows: [
          fakeSubscriptionRow(expertId: kSaraId, expertName: 'Sara Nassar', planId: 'plan-sara-year', planName: 'Yearly'),
        ]),
      );
      await openTab(tester, 'Experts');
      await tester.tap(find.text('Sara Nassar'));
      await tester.pumpAndSettle();
      final yourPlan = find.text('Your plan');
      expect(yourPlan, findsOneWidget);
      expect(tester.getTopLeft(yourPlan).dy, greaterThan(tester.getTopLeft(find.text('Yearly')).dy));
      // R6c: الزر الوحيد = "Chat" (الخطة فيها `chat`)، ولا زر اشتراك
      expect(find.byType(FilledButton), findsOneWidget);
      expect(find.descendant(of: find.byType(FilledButton), matching: find.text('Chat')), findsOneWidget);
      expect(find.textContaining('Subscribe ·'), findsNothing);
    });

    for (final status in ['canceled', 'expired']) {
      testWidgets('$status (ended) → no pill, plan buttons again', (tester) async {
        await pumpCommunity(tester, server: FakeExpertSubscriptionsRepository(rows: [fakeSubscriptionRow(status: status)]));
        await openTab(tester, 'Experts');
        expect(find.descendant(of: cardOf('Lina Haddad'), matching: find.text('Subscribed')), findsNothing);
        await tester.tap(find.text('Lina Haddad'));
        await tester.pumpAndSettle();
        expect(find.text('Subscribe · 29 USD / month'), findsOneWidget);
        expect(find.text('Your plan'), findsNothing);
      });
    }

    testWidgets('Arabic, dark, text scale 2.0: profile with a subscription fits, 48 dp targets', (tester) async {
      useLargeText(tester);
      await pumpCommunity(
        tester,
        server: FakeExpertSubscriptionsRepository(rows: [fakeSubscriptionRow(cancelAtPeriodEnd: true)]),
        locale: 'ar',
        theme: 'dark',
        height: 812,
      );
      await openTab(tester, 'الخبراء');
      await tester.tap(find.text('Lina Haddad'));
      await tester.pumpAndSettle();
      // R6c: تبويبين فوق الملف → بطاقة الحالة أوطى، منسكرول لعندها
      await tester.scrollUntilVisible(find.text('مشترك · Gold desk'), 300, scrollable: find.byType(Scrollable).last);
      expect(find.text('مشترك · Gold desk'), findsOneWidget);
      expect(find.textContaining('استئناف'), findsWidgets);
      expect(tester.takeException(), isNull);
      await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
      await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
    });
  });

  group('Checkout page: navigation policy', () {
    final start = Uri.parse('https://$kTestCheckoutHost/api/v1/pay/demo/chk-1');
    final policy = CheckoutNavigationPolicy(start: start, checkoutId: 'chk-1');

    test('the checkout host is allowed (form post); anything else is blocked', () {
      expect(policy.decide('https://$kTestCheckoutHost/api/v1/pay/demo/chk-1/confirm'), isA<CheckoutAllow>());
      expect(policy.decide('http://$kTestCheckoutHost/api/v1/pay/demo/chk-1'), isA<CheckoutAllow>());
      for (final url in [
        'https://evil.example/phish',
        'https://pay.test.invalid.evil.example/x',
        'javascript:alert(1)',
        'intent://scan#Intent;end',
        'file:///etc/passwd',
        'tel:123',
        'data:text/html,hi',
        'not a url',
      ]) {
        expect(policy.decide(url), isA<CheckoutBlock>(), reason: url);
      }
    });

    test('S2: triad.blog (also the API host) is allowed; other hosts stay blocked', () {
      final triad = CheckoutNavigationPolicy(
        start: Uri.parse('https://triad.blog/api/v1/pay/demo/chk-9'),
        checkoutId: 'chk-9',
      );
      expect(triad.decide('https://triad.blog/api/v1/pay/demo/chk-9'), isA<CheckoutAllow>());
      expect(triad.decide('https://TRIAD.blog/api/v1/pay/demo/chk-9/confirm'), isA<CheckoutAllow>());
      expect(triad.showsCheckout('https://triad.blog/api/v1/pay/demo/chk-9'), isTrue);
      expect(triad.decide('https://triad.blog/api/v1/pay/demo/chk-9/done?status=succeeded'), isA<CheckoutFinish>());
      for (final url in [
        'https://evil.example/phish',
        'https://www.triad.blog/api/v1/pay/demo/chk-9',
        'https://triad.blog.evil.example/x',
        'https://eviltriad.blog/x',
        'http://187.127.76.76:8080/api/v1/pay/demo/chk-9',
        'javascript:alert(1)',
      ]) {
        expect(triad.decide(url), isA<CheckoutBlock>(), reason: url);
      }
      expect(triad.showsCheckout('https://evil.example/phish'), isFalse);
    });

    test('S2: checkout_path on the HTTPS API base → https://triad.blog (no port)', () {
      expect(
        checkoutUriFrom(const Json({'checkout_path': '/api/v1/pay/demo/chk-9'}), apiBaseUrl: 'https://triad.blog/api/v1'),
        Uri.parse('https://triad.blog/api/v1/pay/demo/chk-9'),
      );
    });

    test('finish: /done or status=succeeded|failed; another checkout id is not ours', () {
      CheckoutOutcome? outcome(String url) => switch (policy.decide(url)) {
            CheckoutFinish(:final outcome) => outcome,
            _ => null,
          };
      expect(outcome(doneUrl('succeeded')), CheckoutOutcome.succeeded);
      expect(outcome(doneUrl('failed')), CheckoutOutcome.failed);
      expect(outcome('https://$kTestCheckoutHost/api/v1/pay/demo/chk-1/done'), CheckoutOutcome.finished);
      // PAYMENT_RETURN_URL عالخادم: مضيف تاني بس نتيجة جلستنا
      expect(outcome('https://triad.blog/paid?checkout_id=chk-1&status=succeeded'), CheckoutOutcome.succeeded);
      expect(outcome('https://triad.blog/paid?checkout_id=chk-9&status=succeeded'), isNull);
      expect(outcome('https://$kTestCheckoutHost/api/v1/pay/demo/chk-1?status=pending'), isNull);
    });

    testWidgets('on the screen: links to other hosts open nothing and the page stays', (tester) async {
      await pumpCommunity(tester);
      await openTab(tester, 'Experts');
      await subscribeFromProfile(tester, 'Lina Haddad', 'Subscribe · 29 USD / month');
      await tester.tap(find.text('Continue to payment'));
      await tester.pumpAndSettle();
      final page = pages.single;
      expect(page.navigate('https://evil.example/x'), isA<CheckoutBlock>());
      expect(page.navigate('market://details?id=x'), isA<CheckoutBlock>());
      await tester.pumpAndSettle();
      expect(page.blocked, hasLength(2));
      expect(find.byType(CheckoutScreen), findsOneWidget);
      await tester.tap(find.byTooltip('Close payment page'));
      await tester.pumpAndSettle();
    });

    testWidgets('the page fails to load → error with Try again (loads again); progress while loading', (tester) async {
      await pumpCommunity(tester);
      await openTab(tester, 'Experts');
      await subscribeFromProfile(tester, 'Lina Haddad', 'Subscribe · 29 USD / month');
      pages.autoFinish = false;
      await tester.tap(find.text('Continue to payment'));
      for (var i = 0; i < 5; i++) {
        await tester.pump(const Duration(milliseconds: 100));
      }
      expect(find.byType(CheckoutScreen), findsOneWidget);
      expect(find.byType(LinearProgressIndicator), findsOneWidget);
      final page = pages.single;
      page.failMainFrame();
      await tester.pump();
      await tester.pumpAndSettle();
      expect(find.text('The payment page didn’t load'), findsOneWidget);
      expect(find.text('Nothing was charged. Check your connection and try again.'), findsOneWidget);
      await tester.tap(find.text('Try again'));
      await tester.pump();
      expect(page.loads, hasLength(2));
      expect(find.text('The payment page didn’t load'), findsNothing);
      page.finish();
      await tester.pumpAndSettle();
      expect(find.byType(LinearProgressIndicator), findsNothing);
      await tester.tap(find.byTooltip('Close payment page'));
      await tester.pumpAndSettle();
    });

    testWidgets('no checkout URL (or card data) ever reaches the logs', (tester) async {
      final logs = <String>[];
      final original = debugPrint;
      debugPrint = (String? message, {int? wrapWidth}) => logs.add(message ?? '');
      try {
        await _payOnce(tester);
      } finally {
        debugPrint = original;
      }
      expect(find.text('Subscribed to Lina Haddad.'), findsOneWidget);
      for (final line in logs) {
        expect(line, isNot(contains(kTestCheckoutHost)));
        expect(line, isNot(contains('pay/demo')));
        expect(line, isNot(contains('token=')));
        expect(line, isNot(contains('4242')));
      }
    });
  });

  group('Locked posts → Subscribe (author id = expert id)', () {
    FakePostsRepository postsBy({required String authorId, String role = 'expert'}) =>
        FakePostsRepository(clock: () => kTestNow, posts: [
          fakePostRow(
            id: 'locked',
            name: 'Lina Haddad',
            authorId: authorId,
            role: role,
            title: 'Gold weekly plan',
            body: 'Entry zone and targets for the week',
            createdAt: kTestNow,
            locked: true,
            visibility: 'subscribers',
          ),
        ]);

    Finder lockedCard() => find.ancestor(of: find.text('Gold weekly plan'), matching: find.byType(PostCard));

    testWidgets('a real expert profile with plans → Subscribe opens it; after paying the feed reloads', (tester) async {
      final posts = postsBy(authorId: kLinaId);
      await pumpCommunity(tester, posts: posts);
      await openTab(tester, 'Posts');
      final button = find.descendant(of: lockedCard(), matching: find.text('Subscribe'));
      expect(button, findsOneWidget);
      await tester.tap(button);
      await tester.pumpAndSettle();
      expect(find.byType(ExpertDetailScreen), findsOneWidget);

      final feedReads = posts.pageOffsets.length;
      await tester.tap(find.text('Subscribe · 29 USD / month'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Continue to payment'));
      await tester.pumpAndSettle();
      subs.grant(kLinaId);
      pages.single.navigate(doneUrl('succeeded'));
      await tester.pumpAndSettle();
      expect(find.text('Subscribed to Lina Haddad.'), findsOneWidget);
      expect(posts.pageOffsets.length, greaterThan(feedReads), reason: 'the server decides what unlocks');
    });

    for (final (name, authorId, role) in [
      ('no expert profile for the author', 'someone-else', 'expert'),
      ('author is not an expert', kLinaId, 'trader'),
    ]) {
      testWidgets('$name → no Subscribe button (R6b behaviour)', (tester) async {
        await pumpCommunity(tester, posts: postsBy(authorId: authorId, role: role));
        await openTab(tester, 'Posts');
        expect(find.descendant(of: lockedCard(), matching: find.text('Subscribe')), findsNothing);
        expect(find.descendant(of: lockedCard(), matching: find.text('For subscribers')), findsOneWidget);
      });
    }

    testWidgets('an expert profile with no plans → no button', (tester) async {
      experts = FakeExpertsRepository(rows: [fakeExpertRow(id: kLinaId, name: 'Lina Haddad', plans: const [])]);
      await pumpCommunity(tester, expertsRepo: experts, posts: postsBy(authorId: kLinaId));
      await openTab(tester, 'Posts');
      expect(find.descendant(of: lockedCard(), matching: find.text('Subscribe')), findsNothing);
    });
  });

  test('nothing in lib/ references the deleted simulated experts / local subscriptions', () {
    final offenders = <String>[];
    for (final file in Directory('lib').listSync(recursive: true).whereType<File>()) {
      if (!file.path.endsWith('.dart')) continue;
      final source = file.readAsStringSync();
      for (final name in ['SimulatedExpertsRepository', 'LocalExpertSubscriptionsRepository', 'expertSubscriptionToJson']) {
        if (source.contains(name)) offenders.add('${file.path}: $name');
      }
    }
    expect(offenders, isEmpty);
  });
}
