// R8 (بدل اختبارات T2 المحاكاة): واجهة الخبراء الحقيقية - بطاقة الخبير (حالة
// الاشتراك من `GET /me/subscriptions`، بدون Chat لحد R6c)، الإلغاء بآخر الفترة +
// Resume بملف الخبير، sheet الاشتراك (خطة، تجربة، "مش نصيحة مالية"، دفع تجريبي)
// → صفحة الدفع (WebView وهمي) → الحالة من جديد. شاشة المحادثة (R6c، محاكاة)
// بتضل مختبرة مباشرة: مقفولة بدون اشتراك، إرسال وحالاته، بدون اتصال، RTL، 2.0.

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_navigator.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/community/data/expert_chat_repository.dart';
import 'package:trading_app/features/community/data/expert_subscriptions_repository.dart';
import 'package:trading_app/features/community/models/chat_message.dart';
import 'package:trading_app/features/community/view_models/expert_subscriptions_view_model.dart';
import 'package:trading_app/features/community/views/checkout_screen.dart';
import 'package:trading_app/features/community/views/community_screen.dart';
import 'package:trading_app/features/community/views/expert_chat_screen.dart';
import 'package:trading_app/features/community/views/expert_detail_screen.dart';
import 'package:trading_app/features/community/widgets/chat_bubble.dart';
import 'package:trading_app/features/community/widgets/checkout_web_page.dart';
import 'package:trading_app/features/community/widgets/expert_card.dart';
import 'package:trading_app/features/community/widgets/subscribe_sheet.dart';

import '../../helpers/fake_checkout_web_page.dart';
import '../../helpers/fake_experts.dart';
import '../../helpers/test_app.dart';

/// رابط النتيجة تبع الخادم (بدون return_url)
String doneUrl(String status) =>
    'https://$kTestCheckoutHost/api/v1/pay/demo/chk-1/done?checkout_id=chk-1&status=$status';

/// محادثة بتفشل أول [failures] إرسالات
class FlakyChatRepository extends SimulatedExpertChatRepository {
  FlakyChatRepository({required super.hasChatAccess, this.failures = 1})
      : super(userId: () => 'test-user', languageCode: () => 'en', latency: const Duration(milliseconds: 100));

  int failures;

  @override
  Future<ChatMessage> send(ChatConversation conversation, {required String body, required String clientId}) async {
    if (failures > 0) {
      failures--;
      await Future<void>.delayed(const Duration(milliseconds: 100));
      throw const ChatSendException();
    }
    return super.send(conversation, body: body, clientId: clientId);
  }
}

Override flakyChat() => expertChatRepositoryProvider.overrideWith((ref) {
      final repo = FlakyChatRepository(
        hasChatAccess: (id) async =>
            (await ref.read(expertSubscriptionsRepositoryProvider).mine()).any((s) => s.expertId == id && s.allowsChat),
      );
      ref.onDispose(repo.dispose);
      return repo;
    });

/// اشتراك فعّال عند لينا (فيه `chat`) عالخادم
FakeExpertSubscriptionsRepository subscribedToLina() => FakeExpertSubscriptionsRepository(rows: [fakeSubscriptionRow()]);

/// كل اختبار: خادم اشتراكات وهمي + صفحات دفع وهمية
late FakeExpertSubscriptionsRepository subs;
late FakeCheckoutPages pages;

Future<void> openExpertsTab(
  WidgetTester tester, {
  FakeExpertSubscriptionsRepository? server,
  String locale = 'en',
  String theme = 'light',
  List<Override> overrides = const [],
}) async {
  subs = server ?? FakeExpertSubscriptionsRepository();
  pages = FakeCheckoutPages();
  usePhoneSize(tester, height: 3000);
  await tester.pumpWidget(await testScope(
    const TestApp(home: CommunityScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      expertSubscriptionsRepositoryProvider.overrideWithValue(subs),
      checkoutWebPageFactoryProvider.overrideWithValue(pages.create),
      ...overrides,
    ],
  ));
  await settleMocks(tester);
  await tester.tap(find.text(locale == 'en' ? 'Experts' : 'الخبراء'));
  await tester.pumpAndSettle();
}

Finder cardOf(String name) => find.ancestor(of: find.text(name), matching: find.byType(ExpertCard));

/// شاشة المحادثة مباشرة (R6c: المسار نفسه مقفول للخبراء الحقيقيين)
Future<void> openChat(
  WidgetTester tester, {
  bool subscribed = true,
  String locale = 'en',
  String theme = 'light',
  List<Override> overrides = const [],
  double height = 812,
}) async {
  subs = subscribed ? subscribedToLina() : FakeExpertSubscriptionsRepository();
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(home: ExpertChatScreen(expertId: kLinaId)),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [expertSubscriptionsRepositoryProvider.overrideWithValue(subs), ...overrides],
  ));
  await waitFor(tester);
}

/// مهلات المحاكاة (فتح المحادثة، الإرسال) بتخلص
Future<void> waitFor(WidgetTester tester, [Duration duration = const Duration(milliseconds: 1200)]) async {
  await tester.pump();
  await tester.pump(duration);
  await tester.pumpAndSettle();
}

Future<void> typeAndSend(WidgetTester tester, String text, {String send = 'Send'}) async {
  await tester.enterText(find.byType(TextField), text);
  await tester.pump();
  await tester.tap(find.byTooltip(send).hitTestable());
  await tester.pump();
}

/// زر خطة بالملف: "Subscribe · …" / "Start …-day free trial" (EN) أو "اشترك · …" / "ابدأ …" (AR)
final Finder planButton = find.textContaining(RegExp(r'^(Subscribe · |Start \d+-day|اشترك · |ابدأ )'));

/// بطاقة [name] → الملف
Future<void> openProfile(WidgetTester tester, [String name = 'Lina Haddad']) async {
  await tester.tap(find.text(name));
  await tester.pumpAndSettle();
}

/// بطاقة [name] → الملف → زر الخطة الأولى → الـ sheet
Future<void> openSheet(WidgetTester tester, [String name = 'Lina Haddad']) async {
  await openProfile(tester, name);
  await tester.tap(planButton.first);
  await tester.pumpAndSettle();
}

/// الـ sheet → "Continue to payment" → شاشة الدفع
Future<void> continueToPayment(WidgetTester tester) async {
  await tester.tap(find.text('Continue to payment'));
  await tester.pumpAndSettle();
}

void main() {
  group('Expert card', () {
    testWidgets('not subscribed: "From 29 USD / month" + chevron, no button on the card, no Chat', (tester) async {
      await openExpertsTab(tester);
      final lina = cardOf('Lina Haddad');
      expect(find.descendant(of: lina, matching: find.text('From 29 USD / month')), findsOneWidget);
      expect(find.descendant(of: lina, matching: find.byIcon(Icons.chevron_right_rounded)), findsOneWidget);
      expect(find.descendant(of: lina, matching: find.byType(OutlinedButton)), findsNothing);
      expect(find.descendant(of: lina, matching: find.byType(FilledButton)), findsNothing);
      expect(find.text('Chat'), findsNothing);
      expect(find.text('Subscribed'), findsNothing);
      expect(find.text('Simulated'), findsNothing);
    });

    testWidgets('subscribed (from /me/subscriptions): "Subscribed" pill on the card, status card on the profile',
        (tester) async {
      final semantics = tester.ensureSemantics();
      await openExpertsTab(tester, server: subscribedToLina());
      final lina = cardOf('Lina Haddad');
      expect(find.descendant(of: lina, matching: find.byIcon(Icons.check_circle_rounded)), findsOneWidget);
      expect(find.descendant(of: lina, matching: find.text('Subscribed')), findsOneWidget);
      // باقي الخبراء مش مشتركين
      expect(find.text('Subscribed'), findsOneWidget);
      await openProfile(tester);
      expect(find.text('Subscribed · Gold desk'), findsOneWidget);
      expect(find.text('Renews Jan 12, 2027'), findsOneWidget);
      expect(
        find.bySemanticsLabel(RegExp(r'^Subscribed to Lina Haddad\. Plan: Gold desk\. Renews Jan 12, 2027$')),
        findsOneWidget,
      );
      expect(planButton, findsNothing);
      expect(find.text('Chat'), findsNothing);
      semantics.dispose();
    });

    testWidgets('no Chat for a real expert even with the chat perk; the chat route opens the profile instead',
        (tester) async {
      expect(kExpertChatConnected, isFalse);
      await openExpertsTab(tester, server: subscribedToLina());
      expect(find.text('Chat'), findsNothing);
      testRouter(tester).push<void>(AppRoutes.expertChat(kLinaId));
      await tester.pumpAndSettle();
      expect(find.byType(ExpertChatScreen), findsNothing);
      expect(find.byType(ExpertDetailScreen), findsOneWidget);
      expect(find.text('Chat'), findsNothing);
    });

    testWidgets('Cancel (on the profile): confirmation, then "Ends on …" + Resume; no Undo snackbar', (tester) async {
      await openExpertsTab(tester, server: subscribedToLina());
      await tester.tap(find.text('Lina Haddad'));
      await tester.pumpAndSettle();
      expect(find.byType(ExpertDetailScreen), findsOneWidget);
      expect(find.text('Subscribed · Gold desk'), findsOneWidget);
      await tester.tap(find.text('Cancel subscription'));
      await tester.pumpAndSettle();
      expect(find.text('Cancel your subscription to Lina Haddad?'), findsOneWidget);
      expect(find.text('You keep access until Jan 12, 2027. You can resume before then.'), findsOneWidget);
      await tester.tap(find.descendant(of: find.byType(AlertDialog), matching: find.text('Cancel subscription')));
      await tester.pumpAndSettle();
      expect(subs.cancelIds, ['sub-$kLinaId']);
      expect(find.text('Subscription canceled. It ends on Jan 12, 2027.'), findsOneWidget);
      expect(find.text('Undo'), findsNothing);
      expect(find.text('Ends Jan 12, 2027'), findsOneWidget);
      expect(find.text('Subscribed · Gold desk'), findsOneWidget, reason: 'access continues to the period end');

      await tester.tap(find.text('Resume subscription'));
      await tester.pumpAndSettle();
      expect(subs.resumeIds, hasLength(1));
      expect(find.text('Subscription resumed.'), findsOneWidget);
      expect(find.text('Renews Jan 12, 2027'), findsOneWidget);
      expect(find.text('Cancel subscription'), findsOneWidget);
    });

    testWidgets('Cancel dialog → Keep subscription changes nothing', (tester) async {
      await openExpertsTab(tester, server: subscribedToLina());
      await tester.tap(find.text('Lina Haddad'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Cancel subscription'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Keep subscription'));
      await tester.pumpAndSettle();
      expect(subs.cancelIds, isEmpty);
      expect(find.text('Renews Jan 12, 2027'), findsOneWidget);
    });

    for (final locale in ['en', 'ar']) {
      testWidgets('$locale: a failed cancel (409: already ended) says so and shows the fresh status', (tester) async {
        await openExpertsTab(tester, server: subscribedToLina(), locale: locale);
        subs.changeError = const ApiException(ApiErrorKind.conflict, statusCode: 409);
        await tester.tap(find.text('Lina Haddad'));
        await tester.pumpAndSettle();
        final cancel = locale == 'en' ? 'Cancel subscription' : 'إلغاء الاشتراك';
        await tester.tap(find.text(cancel));
        await tester.pumpAndSettle();
        subs.rows.first['status'] = 'canceled'; // انتهى عالخادم
        await tester.tap(find.descendant(of: find.byType(AlertDialog), matching: find.text(cancel)));
        await tester.pumpAndSettle();
        expect(
          find.text(locale == 'en'
              ? 'This subscription has already changed. Its status is up to date now.'
              : 'تغيّر هذا الاشتراك مسبقًا. حالته محدّثة الآن.'),
          findsOneWidget,
        );
        expect(planButton, findsOneWidget, reason: 'ended: the plan button is back');
      });
    }
  });

  group('Subscribe sheet', () {
    testWidgets('plan, price, perks, "Cancel any time", the not-advice note and "demo payments"; no card fields',
        (tester) async {
      await openExpertsTab(tester);
      await openSheet(tester);
      final sheet = find.byType(SubscribeSheet);
      expect(sheet, findsOneWidget);
      Finder inSheet(String text) => find.descendant(of: sheet, matching: find.text(text));
      expect(inSheet('Subscribe to Lina Haddad'), findsOneWidget);
      expect(inSheet('Gold desk'), findsOneWidget);
      expect(inSheet('29 USD / month'), findsOneWidget);
      expect(find.descendant(of: sheet, matching: find.textContaining('Free for')), findsNothing, reason: 'no trial');
      expect(inSheet('What you get'), findsOneWidget);
      expect(inSheet('Subscriber posts'), findsOneWidget);
      expect(inSheet('Private chat'), findsOneWidget);
      expect(inSheet('Expert signals'), findsNothing, reason: 'signals_feed is false on this plan');
      expect(inSheet('Cancel any time'), findsOneWidget);
      expect(find.descendant(of: sheet, matching: find.textContaining('not financial advice')), findsOneWidget);
      expect(find.descendant(of: sheet, matching: find.textContaining('No real money: demo payments')), findsOneWidget);
      expect(inSheet('Simulated'), findsNothing);
      expect(find.descendant(of: sheet, matching: find.byType(TextField)), findsNothing, reason: 'no card data');
      expect(inSheet('Continue to payment'), findsOneWidget);
      expect(inSheet('Cancel'), findsOneWidget);
    });

    testWidgets('a plan with trial_days > 0: "From … · 7-day free trial", "Start 7-day free trial", "Free for 7 days, then …"',
        (tester) async {
      await openExpertsTab(tester);
      expect(find.descendant(of: cardOf('Omar Saleh'), matching: find.text('From 19 USD / month · 7-day free trial')),
          findsOneWidget);
      await openProfile(tester, 'Omar Saleh');
      expect(find.text('Start 7-day free trial'), findsOneWidget);
      expect(find.text('7 days free'), findsOneWidget);
      await tester.tap(find.text('Start 7-day free trial'));
      await tester.pumpAndSettle();
      expect(find.descendant(of: find.byType(SubscribeSheet), matching: find.text('Free for 7 days, then 19 USD / month')),
          findsOneWidget);
    });

    testWidgets('Cancel closes the sheet and sends nothing', (tester) async {
      await openExpertsTab(tester);
      await openSheet(tester);
      await tester.tap(find.descendant(of: find.byType(SubscribeSheet), matching: find.text('Cancel')));
      await tester.pumpAndSettle();
      expect(find.byType(SubscribeSheet), findsNothing);
      expect(subs.checkoutPlanIds, isEmpty);
      expect(pages.pages, isEmpty);
    });

    testWidgets('confirm → payment page (full screen, plan name) → succeeded: status re-read, "Subscribed"',
        (tester) async {
      await openExpertsTab(tester);
      final reads = subs.mineCalls;
      await openSheet(tester);
      await continueToPayment(tester);
      expect(subs.checkoutPlanIds, ['plan-lina']);
      expect(find.byType(SubscribeSheet), findsNothing);
      expect(find.byType(CheckoutScreen), findsOneWidget);
      expect(find.text('Payment'), findsOneWidget);
      expect(find.text('Gold desk'), findsOneWidget);
      expect(find.byKey(FakeCheckoutWebPage.viewKey), findsOneWidget);
      expect(find.byType(NavigationBar), findsNothing);
      expect(pages.single.loads.single, Uri.parse('https://$kTestCheckoutHost/api/v1/pay/demo/chk-1'));

      subs.grant(kLinaId); // الـ webhook عالخادم
      pages.single.navigate(doneUrl('succeeded'));
      await tester.pumpAndSettle();
      expect(find.byType(CheckoutScreen), findsNothing);
      expect(subs.mineCalls, greaterThan(reads));
      expect(find.text('Subscribed to Lina Haddad.'), findsOneWidget);
      expect(find.text('Subscribed · Gold desk'), findsOneWidget);
      expect(find.text('Your plan'), findsOneWidget);
    });

    testWidgets('a trial plan → "Trial ends …" from the server status', (tester) async {
      await openExpertsTab(tester);
      await openSheet(tester, 'Omar Saleh');
      await continueToPayment(tester);
      expect(subs.checkoutPlanIds, ['plan-omar']);
      subs.grant(kOmarId, status: 'trialing', expertName: 'Omar Saleh', planId: 'plan-omar');
      pages.single.navigate(doneUrl('succeeded'));
      await tester.pumpAndSettle();
      expect(find.text('Trial ends Jan 12, 2027'), findsOneWidget);
    });

    testWidgets('succeeded in the URL but not on the server: no "Subscribed" (the server decides)', (tester) async {
      await openExpertsTab(tester);
      await openSheet(tester);
      await continueToPayment(tester);
      pages.single.navigate(doneUrl('succeeded'));
      await tester.pumpAndSettle();
      expect(find.text('Your payment is being confirmed. Pull down to refresh in a moment.'), findsOneWidget);
      expect(find.text('Subscribed'), findsNothing);
    });

    testWidgets('failed: "Payment failed. Nothing was charged." + Try again reopens the sheet', (tester) async {
      await openExpertsTab(tester);
      final reads = subs.mineCalls;
      await openSheet(tester);
      await continueToPayment(tester);
      pages.single.navigate(doneUrl('failed'));
      await tester.pumpAndSettle();
      expect(find.byType(CheckoutScreen), findsNothing);
      expect(subs.mineCalls, greaterThan(reads));
      expect(find.text('Payment failed. Nothing was charged.'), findsOneWidget);
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(find.byType(SubscribeSheet), findsOneWidget);
    });

    testWidgets('closed by the user: status re-read, "Nothing was changed"', (tester) async {
      await openExpertsTab(tester);
      final reads = subs.mineCalls;
      await openSheet(tester);
      await continueToPayment(tester);
      await tester.tap(find.byTooltip('Close payment page'));
      await tester.pumpAndSettle();
      expect(find.byType(CheckoutScreen), findsNothing);
      expect(subs.mineCalls, greaterThan(reads));
      expect(find.text('Payment closed. Nothing was changed.'), findsOneWidget);
      expect(find.text('Subscribed'), findsNothing);
    });

    testWidgets('closed after paying (no redirect seen): the server status still shows "Subscribed"', (tester) async {
      await openExpertsTab(tester);
      await openSheet(tester);
      await continueToPayment(tester);
      subs.grant(kLinaId);
      await tester.binding.handlePopRoute(); // Back تبع النظام
      await tester.pumpAndSettle();
      expect(find.text('Subscribed to Lina Haddad.'), findsOneWidget);
    });

    testWidgets('expired (expires_at passed): closes by itself, status re-read, nothing changed', (tester) async {
      await openExpertsTab(tester);
      final reads = subs.mineCalls;
      await openSheet(tester);
      await continueToPayment(tester);
      pages.single.finish();
      await tester.pump(const Duration(minutes: 31));
      await tester.pumpAndSettle();
      expect(find.byType(CheckoutScreen), findsNothing);
      expect(subs.mineCalls, greaterThan(reads));
      expect(find.text('The payment page expired. Nothing was changed.'), findsOneWidget);
    });

    testWidgets('409 (already subscribed): the sheet closes, the status is re-read and shown', (tester) async {
      await openExpertsTab(tester);
      await openSheet(tester);
      subs.checkoutError = const ApiException(ApiErrorKind.conflict, statusCode: 409);
      subs.grant(kLinaId);
      await continueToPayment(tester);
      expect(find.byType(SubscribeSheet), findsNothing);
      expect(find.byType(CheckoutScreen), findsNothing);
      expect(find.text('You’re already subscribed to Lina Haddad.'), findsOneWidget);
      expect(find.text('Subscribed · Gold desk'), findsOneWidget);
    });

    for (final (status, message) in [
      (404, 'This plan is no longer available. Nothing was charged.'),
      (400, 'You can’t subscribe to your own plan.'),
      (429, 'Too many attempts. Try again in a moment.'),
      (401, 'Your session has ended. Log in again to subscribe.'),
    ]) {
      testWidgets('$status: says why in the sheet, nothing is opened', (tester) async {
        await openExpertsTab(tester);
        await openSheet(tester);
        subs.checkoutError = ApiException(
          switch (status) {
            404 => ApiErrorKind.notFound,
            400 => ApiErrorKind.validation,
            401 => ApiErrorKind.unauthorized,
            _ => ApiErrorKind.rateLimited,
          },
          statusCode: status,
        );
        await continueToPayment(tester);
        expect(find.text(message), findsOneWidget);
        expect(find.byType(SubscribeSheet), findsOneWidget);
        expect(pages.pages, isEmpty);
      });
    }

    testWidgets('a double tap on Subscribe opens one sheet; a double tap on Continue sends one checkout', (tester) async {
      await openExpertsTab(tester);
      await openProfile(tester);
      final subscribe = planButton.first;
      await tester.tap(subscribe);
      await tester.tap(subscribe, warnIfMissed: false);
      await tester.pumpAndSettle();
      expect(find.byType(SubscribeSheet), findsOneWidget);
      await tester.tap(find.text('Continue to payment'));
      await tester.tap(find.text('Continue to payment'), warnIfMissed: false);
      await tester.pumpAndSettle();
      expect(subs.checkoutPlanIds, hasLength(1));
      expect(pages.pages, hasLength(1));
      await tester.tap(find.byTooltip('Close payment page'));
      await tester.pumpAndSettle();
    });

    testWidgets('offline: says why, sends nothing, keeps the sheet open', (tester) async {
      await openExpertsTab(tester);
      final container = ProviderScope.containerOf(tester.element(find.byType(CommunityScreen)));
      container.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
      await openSheet(tester);
      await continueToPayment(tester);
      expect(find.text('You’re offline. Nothing was sent. Try again when you’re connected.'), findsOneWidget);
      expect(find.byType(SubscribeSheet), findsOneWidget);
      expect(subs.checkoutPlanIds, isEmpty);
    });

    testWidgets('reduced motion: the sheet opens with no animation', (tester) async {
      tester.platformDispatcher.accessibilityFeaturesTestValue = const FakeAccessibilityFeatures(disableAnimations: true);
      addTearDown(tester.platformDispatcher.clearAccessibilityFeaturesTestValue);
      await openExpertsTab(tester);
      await openProfile(tester);
      await tester.tap(planButton.first);
      await tester.pump();
      await tester.pump();
      expect(find.byType(SubscribeSheet).hitTestable(), findsOneWidget);
    });

    testWidgets('Arabic, dark, text scale 2.0: the sheet and the payment page fit with 48 dp targets', (tester) async {
      useLargeText(tester);
      await openExpertsTab(tester, locale: 'ar', theme: 'dark');
      await openSheet(tester);
      expect(find.text('الاشتراك مع Lina Haddad'), findsOneWidget);
      expect(find.textContaining('لا أموال حقيقية: مدفوعات تجريبية'), findsOneWidget);
      expect(tester.takeException(), isNull);
      await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
      await tester.tap(find.text('متابعة إلى الدفع'));
      await tester.pumpAndSettle();
      expect(find.text('الدفع'), findsOneWidget);
      expect(find.byTooltip('إغلاق صفحة الدفع'), findsOneWidget);
      expect(tester.takeException(), isNull);
      await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
      await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
      await tester.tap(find.byTooltip('إغلاق صفحة الدفع'));
      await tester.pumpAndSettle();
    });
  });

  group('Chat screen (R6c, simulated; never reached for a real expert)', () {
    testWidgets('without a subscription: "Subscribe to chat", not the chat; a subscription opens it', (tester) async {
      await openChat(tester, subscribed: false);
      expect(find.text('Subscribe to chat with Lina Haddad'), findsOneWidget);
      expect(find.byType(TextField), findsNothing);
      expect(find.byTooltip('Send'), findsNothing);
      expect(find.text('Experts share opinions, not financial advice. Not a broker.'), findsOneWidget);
      // اشتراك صار عالخادم → الحالة من جديد → المحادثة بتنفتح
      subs.grant(kLinaId);
      final container = ProviderScope.containerOf(tester.element(find.byType(ExpertChatScreen)));
      await container.read(expertSubscriptionsProvider.notifier).refresh();
      await waitFor(tester);
      expect(find.text('Start the conversation'), findsOneWidget);
      expect(find.byType(TextField), findsOneWidget);
    });

    testWidgets('empty state hint, then send → Sending → Sent, and a reply labelled Simulated', (tester) async {
      final semantics = tester.ensureSemantics();
      await openChat(tester);
      expect(find.text('Start the conversation'), findsOneWidget);
      expect(find.textContaining('Replies here are simulated'), findsOneWidget);
      expect(find.text('Simulated'), findsOneWidget);

      await typeAndSend(tester, 'Hello there');
      expect(find.bySemanticsLabel(RegExp(r'^You, \d\d:\d\d: Hello there\. Sending$')), findsOneWidget);
      expect(tester.widget<TextField>(find.byType(TextField)).controller!.text, isEmpty);
      await waitFor(tester, const Duration(milliseconds: 600));
      expect(find.bySemanticsLabel(RegExp(r'^You, \d\d:\d\d: Hello there\. Sent$')), findsOneWidget);
      expect(find.byIcon(Icons.done_rounded), findsOneWidget);

      await waitFor(tester, const Duration(seconds: 2));
      expect(find.byType(ChatBubble), findsNWidgets(2));
      expect(find.bySemanticsLabel(RegExp(r'^Lina Haddad, \d\d:\d\d: Thanks.*Simulated reply$')), findsOneWidget);
      expect(find.textContaining('Simulated reply'), findsOneWidget);
      semantics.dispose();
    });

    testWidgets('offline: says why, Send is off, nothing is sent and the draft stays', (tester) async {
      await openChat(tester);
      final container = ProviderScope.containerOf(tester.element(find.byType(ExpertChatScreen)));
      container.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
      await tester.pump();
      await tester.enterText(find.byType(TextField), 'My draft');
      await tester.pump();
      expect(find.text('You’re offline. Messages can’t be sent, and your draft stays here.'), findsOneWidget);
      final send = tester.widget<IconButton>(find.widgetWithIcon(IconButton, Icons.send_rounded));
      expect(send.onPressed, isNull);
      expect(find.byType(ChatBubble), findsNothing);
      expect(tester.widget<TextField>(find.byType(TextField)).controller!.text, 'My draft');
      container.read(networkStatusProvider.notifier).set(NetworkStatus.online);
      await tester.pump();
      expect(find.textContaining('You’re offline'), findsNothing);
      expect(tester.widget<IconButton>(find.widgetWithIcon(IconButton, Icons.send_rounded)).onPressed, isNotNull);
    });

    testWidgets('a failed message says "Not sent" (icon + word) and Try again sends it', (tester) async {
      await openChat(tester, overrides: [flakyChat()]);
      await typeAndSend(tester, 'Will fail once');
      await waitFor(tester, const Duration(milliseconds: 300));
      expect(find.text('Not sent'), findsOneWidget);
      expect(find.byIcon(Icons.error_outline_rounded), findsOneWidget);
      await tester.tap(find.text('Try again'));
      await waitFor(tester, const Duration(milliseconds: 300));
      expect(find.text('Not sent'), findsNothing);
      expect(find.text('Sent'), findsOneWidget);
      expect(find.text('Will fail once'), findsOneWidget);
      await waitFor(tester, const Duration(seconds: 2));
    });

    testWidgets('a double tap on Send sends one message', (tester) async {
      await openChat(tester);
      await tester.enterText(find.byType(TextField), 'Only once');
      await tester.pump();
      final send = find.byTooltip('Send');
      await tester.tap(send);
      await tester.tap(send, warnIfMissed: false);
      await waitFor(tester, const Duration(seconds: 3));
      expect(find.text('Only once'), findsOneWidget);
      expect(find.byType(ChatBubble), findsNWidgets(2), reason: 'one message + one reply');
    });

    testWidgets('RTL: your bubbles sit on the left, the expert on the right', (tester) async {
      await openChat(tester, locale: 'ar');
      await typeAndSend(tester, 'مرحبا', send: 'إرسال');
      await waitFor(tester, const Duration(seconds: 3));
      final width = tester.view.physicalSize.width;
      final mine = tester.getRect(find.text('مرحبا'));
      final reply = tester.getRect(find.textContaining('شكرًا'));
      expect(mine.right, lessThan(width / 2), reason: 'mine at the end = left in RTL');
      expect(reply.right, greaterThan(width * 0.75), reason: 'expert at the start = right in RTL');
      expect(find.text('الخبراء يشاركون آراءهم، وليست نصيحة مالية. لسنا وسيطًا.'), findsOneWidget);
    });

    testWidgets('the composer limits the length and shows a counter near the limit', (tester) async {
      await openChat(tester);
      await tester.enterText(find.byType(TextField), 'a' * (kChatMessageMaxLength + 50));
      await tester.pump();
      final controller = tester.widget<TextField>(find.byType(TextField)).controller!;
      expect(controller.text.length, kChatMessageMaxLength);
      expect(find.text('1000 of 1000 characters'), findsOneWidget);
    });

    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('$locale, $theme, text scale 2.0: long messages wrap, nothing overflows, 48 dp targets',
            (tester) async {
          useLargeText(tester);
          await openChat(tester, locale: locale, theme: theme);
          final long = List.filled(60, locale == 'en' ? 'gold' : 'ذهب').join(' ');
          await tester.enterText(find.byType(TextField), long);
          await tester.pump();
          await tester.tap(find.byTooltip(locale == 'en' ? 'Send' : 'إرسال').hitTestable());
          await waitFor(tester, const Duration(milliseconds: 600));
          expect(tester.takeException(), isNull);
          final bubble = tester.getRect(find.text(long));
          expect(bubble.width, lessThanOrEqualTo(tester.view.physicalSize.width * 0.82));
          await waitFor(tester, const Duration(seconds: 2));
          expect(tester.takeException(), isNull);
          await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
          await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
        });
      }
    }

    testWidgets('unknown expert id: a clear "not listed" state', (tester) async {
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(const TestApp(home: ExpertChatScreen(expertId: 'nobody'))));
      await waitFor(tester);
      expect(find.text('This expert is no longer listed'), findsOneWidget);
      expect(find.byType(TextField), findsNothing);
    });
  });
}
