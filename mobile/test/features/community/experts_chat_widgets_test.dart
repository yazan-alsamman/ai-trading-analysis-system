// R8 (بدل اختبارات T2 المحاكاة): واجهة الخبراء الحقيقية - بطاقة الخبير (حالة
// الاشتراك من `GET /me/subscriptions`، بدون Chat لحد R6c)، الإلغاء بآخر الفترة +
// Resume بملف الخبير، sheet الاشتراك (خطة، تجربة، "مش نصيحة مالية"، دفع تجريبي)
// → صفحة الدفع (WebView وهمي) → الحالة من جديد. R6c: المحادثة الحقيقية (خادم
// محادثات بالذاكرة، test/helpers/fake_chat.dart): زر Chat / ملاحظة الخطط، مقفولة،
// للقراءة بس، إرسال وحالاته، بدون اتصال، تعديل / حذف، Read، "عم يكتب"، RTL، 2.0.

import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/community/data/expert_chat_repository.dart';
import 'package:trading_app/features/community/data/expert_subscriptions_repository.dart';
import 'package:trading_app/features/community/data/experts_repository.dart';
import 'package:trading_app/features/community/models/chat_message.dart';
import 'package:trading_app/features/community/view_models/expert_chat_view_model.dart';
import 'package:trading_app/features/community/view_models/expert_subscriptions_view_model.dart';
import 'package:trading_app/features/community/views/checkout_screen.dart';
import 'package:trading_app/features/community/views/community_screen.dart';
import 'package:trading_app/features/community/views/expert_chat_screen.dart';
import 'package:trading_app/features/community/views/expert_detail_screen.dart';
import 'package:trading_app/features/community/widgets/chat_bubble.dart';
import 'package:trading_app/features/community/widgets/checkout_web_page.dart';
import 'package:trading_app/features/community/widgets/expert_card.dart';
import 'package:trading_app/features/community/widgets/subscribe_sheet.dart';

import '../../helpers/fake_chat.dart';
import '../../helpers/fake_checkout_web_page.dart';
import '../../helpers/fake_experts.dart';
import '../../helpers/test_app.dart';

/// رابط النتيجة تبع الخادم (بدون return_url)
String doneUrl(String status) =>
    'https://$kTestCheckoutHost/api/v1/pay/demo/chk-1/done?checkout_id=chk-1&status=$status';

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

/// خادم المحادثات (بالذاكرة) تبع الاختبار
late FakeChatServer chat;

/// شاشة المحادثة مع لينا مباشرة. الخادم بيسمح بالفتح؛ القرار (ميزة `chat` +
/// `chat_enabled`) من الاشتراك. [history] = رسائل لينا القديمة.
Future<void> openChat(
  WidgetTester tester, {
  bool subscribed = true,
  String locale = 'en',
  String theme = 'light',
  List<Override> overrides = const [],
  double height = 812,
  int history = 0,
  ChatTarget target = const ChatTarget.expert(kLinaId),
}) async {
  subs = subscribed ? subscribedToLina() : FakeExpertSubscriptionsRepository();
  chat = FakeChatServer(clock: () => DateTime.now().toUtc());
  chat.openAllowed.add(kLinaId);
  if (history > 0) {
    chat.addConversation(
      fakeConversationRow(id: 'conv-$kLinaId', expertId: kLinaId, unread: history),
      chat.history('conv-$kLinaId', kLinaId, history),
    );
  }
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    TestApp(home: ExpertChatScreen(target: target)),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      expertSubscriptionsRepositoryProvider.overrideWithValue(subs),
      expertChatRepositoryProvider.overrideWithValue(chat),
      ...overrides,
    ],
  ));
  await waitFor(tester);
}

/// الطلبات (بالذاكرة) بتخلص
Future<void> waitFor(WidgetTester tester, [Duration duration = const Duration(milliseconds: 100)]) async {
  await tester.pump();
  await tester.pump(duration);
  await tester.pumpAndSettle();
}

/// ضغطة مطوّلة عالفقاعة → خيار من القائمة
Future<void> messageOption(WidgetTester tester, String text, String option) async {
  await tester.longPress(find.text(text));
  await tester.pumpAndSettle();
  await tester.tap(find.text(option).last);
  await tester.pumpAndSettle();
}

Future<void> typeAndSend(WidgetTester tester, String text, {String send = 'Send'}) async {
  await tester.enterText(find.byType(TextField), text);
  await tester.pump();
  await tester.tap(find.byTooltip(send).hitTestable());
  await tester.pump();
}

/// زر خطة بالملف: "Subscribe · …" / "Start …-day free trial" (EN) أو "الاشتراك · …" / "ابدأ …" (AR)
final Finder planButton = find.textContaining(RegExp(r'^(Subscribe · |Start \d+-day|الاشتراك · |ابدأ )'));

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
      // R6c: الخطة فيها `chat` والخبيرة مفعّلتها → زر Chat ببطاقة الحالة
      expect(find.text('Chat'), findsOneWidget);
      semantics.dispose();
    });

    testWidgets('R6c: chat perk + chat_enabled → Chat on the status card opens the real chat (POST /conversations)',
        (tester) async {
      final server = FakeChatServer()..openAllowed.add(kLinaId);
      await openExpertsTab(
        tester,
        server: subscribedToLina(),
        overrides: [expertChatRepositoryProvider.overrideWithValue(server)],
      );
      await openProfile(tester);
      expect(find.text('Chat is included in Gold desk.'), findsNothing);
      await tester.tap(find.text('Chat'));
      await tester.pumpAndSettle();
      expect(find.byType(ExpertChatScreen), findsOneWidget);
      expect(server.openCalls, 1);
      expect(find.byType(TextField), findsOneWidget);
    });

    testWidgets('R6c: no subscription with chat → "Chat is included in <plans>", no Chat button', (tester) async {
      await openExpertsTab(tester);
      await openProfile(tester);
      expect(find.text('Chat is included in Gold desk.'), findsOneWidget);
      expect(find.text('Chat'), findsNothing);
    });

    testWidgets('R6c: a plan without the chat perk → no Chat and no note', (tester) async {
      final experts = FakeExpertsRepository();
      (experts.rows.first['plans']! as List).cast<Map<String, Object?>>().first['perks'] =
          const {'premium_posts': true, 'chat': false, 'signals_feed': false};
      await openExpertsTab(tester, overrides: [expertsRepositoryProvider.overrideWithValue(experts)]);
      await openProfile(tester);
      expect(find.textContaining('Chat is included'), findsNothing);
      expect(find.text('Chat'), findsNothing);
    });

    testWidgets('R6c: the subscription ended → "View past chat" opens the conversation read-only', (tester) async {
      final server = FakeChatServer()
        ..addConversation(
          fakeConversationRow(id: 'conv-lina', expertId: kLinaId, canSend: false),
          [fakeMessageRow(id: 'm1', conversationId: 'conv-lina', senderId: kLinaId, body: 'Old advice', at: DateTime.utc(2026, 11, 1))],
        );
      await openExpertsTab(
        tester,
        server: FakeExpertSubscriptionsRepository(rows: [fakeSubscriptionRow(status: 'expired')]),
        overrides: [expertChatRepositoryProvider.overrideWithValue(server)],
      );
      await openProfile(tester);
      expect(find.text('Chat'), findsNothing);
      await tester.tap(find.text('View past chat'));
      await tester.pumpAndSettle();
      expect(find.text('Old advice'), findsOneWidget);
      expect(find.text('Your subscription has ended. You can read this conversation, but you can’t send messages.'),
          findsOneWidget);
      expect(find.byType(TextField), findsNothing);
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

  group('Chat screen (R6c, the real chat on an in-memory server)', () {
    testWidgets('without a subscription: locked with "Chat is included in …"; a subscription opens it', (tester) async {
      await openChat(tester, subscribed: false);
      expect(find.text('Chat with Lina Haddad isn’t open'), findsOneWidget);
      expect(find.text('Chat is included in Gold desk.'), findsOneWidget);
      expect(find.byType(TextField), findsNothing);
      expect(find.byTooltip('Send'), findsNothing);
      expect(find.text('Experts share opinions, not financial advice. Not a broker.'), findsOneWidget);
      expect(chat.openCalls, 0);
      // اشتراك صار عالخادم → الحالة من جديد → المحادثة بتنفتح
      subs.grant(kLinaId);
      final container = ProviderScope.containerOf(tester.element(find.byType(ExpertChatScreen)));
      await container.read(expertSubscriptionsProvider.notifier).refresh();
      await waitFor(tester);
      expect(find.text('Start the conversation'), findsOneWidget);
      expect(find.byType(TextField), findsOneWidget);
    });

    testWidgets('empty state, then send → Sending → Sent (one semantics node per bubble); nothing "Simulated"',
        (tester) async {
      final semantics = tester.ensureSemantics();
      await openChat(tester);
      expect(find.text('Start the conversation'), findsOneWidget);
      expect(find.text('Simulated'), findsNothing);
      chat.sendGate = Completer<void>();
      await typeAndSend(tester, 'Hello there');
      expect(find.bySemanticsLabel(RegExp(r'^You, \d\d:\d\d: Hello there\. Sending$')), findsOneWidget);
      expect(tester.widget<TextField>(find.byType(TextField)).controller!.text, isEmpty);
      chat.sendGate!.complete();
      await waitFor(tester);
      expect(find.bySemanticsLabel(RegExp(r'^You, \d\d:\d\d: Hello there\. Sent$')), findsOneWidget);
      expect(find.byIcon(Icons.done_rounded), findsOneWidget);
      expect(chat.sentClientIds, hasLength(1));
      expect(find.byType(ChatBubble), findsOneWidget, reason: 'no canned reply');
      semantics.dispose();
    });

    testWidgets('history: the expert\'s messages, one node each ("Lina Haddad, 14:05: …")', (tester) async {
      final semantics = tester.ensureSemantics();
      await openChat(tester, history: 2);
      expect(find.text('Message 1'), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp(r'^Lina Haddad, \d\d:\d\d: Message 1$')), findsOneWidget);
      expect(chat.readCalls, isNotEmpty, reason: 'unread → marked read on open');
      semantics.dispose();
    });

    testWidgets('scrolling up loads the older page once', (tester) async {
      await openChat(tester, history: 70);
      expect(chat.messagesBefore, [null]);
      await tester.drag(find.byType(ListView), const Offset(0, 6000));
      await tester.pumpAndSettle();
      await tester.drag(find.byType(ListView), const Offset(0, 6000));
      await tester.pumpAndSettle();
      expect(chat.messagesBefore, [null, 'hconv-$kLinaId-20']);
      expect(find.text('Message 0'), findsOneWidget);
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
      expect(chat.sentClientIds, isEmpty);
      container.read(networkStatusProvider.notifier).set(NetworkStatus.online);
      await tester.pump();
      expect(find.textContaining('You’re offline'), findsNothing);
      expect(tester.widget<IconButton>(find.widgetWithIcon(IconButton, Icons.send_rounded)).onPressed, isNotNull);
    });

    testWidgets('a failed message says "Not sent" (icon + word); Try again sends it with the same client_id',
        (tester) async {
      await openChat(tester);
      chat.sendFailures = 1;
      await typeAndSend(tester, 'Will fail once');
      await waitFor(tester);
      expect(find.text('Not sent'), findsOneWidget);
      expect(find.byIcon(Icons.error_outline_rounded), findsOneWidget);
      await tester.tap(find.text('Try again'));
      await waitFor(tester);
      expect(find.text('Not sent'), findsNothing);
      expect(find.text('Sent'), findsOneWidget);
      expect(find.text('Will fail once'), findsOneWidget);
      expect(chat.sentClientIds.toSet(), hasLength(1));
      expect(chat.sentClientIds, hasLength(2));
    });

    testWidgets('a double tap on Send sends one message', (tester) async {
      await openChat(tester);
      await tester.enterText(find.byType(TextField), 'Only once');
      await tester.pump();
      final send = find.byTooltip('Send');
      await tester.tap(send);
      await tester.tap(send, warnIfMissed: false);
      await waitFor(tester);
      expect(find.text('Only once'), findsOneWidget);
      expect(chat.sentClientIds, hasLength(1));
    });

    testWidgets('long-press → Edit (within 15 min) → "Edited"; Delete asks first, then "Message deleted"', (tester) async {
      await openChat(tester);
      await typeAndSend(tester, 'Frist draft');
      await waitFor(tester);
      await messageOption(tester, 'Frist draft', 'Edit');
      expect(find.text('Edit message'), findsOneWidget);
      await tester.enterText(find.byType(TextField).last, 'First draft');
      await tester.tap(find.text('Save'));
      await waitFor(tester);
      expect(find.text('First draft'), findsOneWidget);
      expect(find.text('· Edited'), findsOneWidget);

      await messageOption(tester, 'First draft', 'Delete');
      expect(find.text('Delete this message?'), findsOneWidget);
      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();
      expect(chat.deletedIds, isEmpty);
      await messageOption(tester, 'First draft', 'Delete');
      await tester.tap(find.text('Delete').last);
      await waitFor(tester);
      expect(find.text('Message deleted'), findsOneWidget);
      expect(find.text('First draft'), findsNothing);
      expect(find.text('Undo'), findsNothing);
      expect(chat.deletedIds, hasLength(1));
    });

    testWidgets('after the 15-minute window the menu offers Delete only', (tester) async {
      await openChat(tester);
      chat.messageRows['conv-$kLinaId'] = [
        fakeMessageRow(
          id: 'old',
          conversationId: 'conv-$kLinaId',
          senderId: kTestUserId,
          body: 'An old message',
          at: DateTime.now().toUtc().subtract(const Duration(minutes: 20)),
          clientId: 'c-old',
        ),
      ];
      final container = ProviderScope.containerOf(tester.element(find.byType(ExpertChatScreen)));
      container.invalidate(expertChatViewModelProvider(const ChatTarget.expert(kLinaId)));
      await waitFor(tester);
      await tester.longPress(find.text('An old message'));
      await tester.pumpAndSettle();
      expect(find.text('Edit'), findsNothing);
      expect(find.text('Delete'), findsOneWidget);
    });

    testWidgets('"Read" under my last message only when the server says the other side read it', (tester) async {
      await openChat(tester);
      await typeAndSend(tester, 'Did you see this?');
      await waitFor(tester);
      expect(find.text('Read'), findsNothing);
      expect(find.text('Sent'), findsOneWidget);
      chat.conversationRows['conv-$kLinaId']!['other_last_read_at'] =
          DateTime.now().toUtc().add(const Duration(minutes: 1)).toIso8601String();
      final container = ProviderScope.containerOf(tester.element(find.byType(ExpertChatScreen)));
      container.invalidate(expertChatViewModelProvider(const ChatTarget.expert(kLinaId)));
      await waitFor(tester);
      expect(find.text('Read'), findsOneWidget);
    });

    testWidgets('live: an incoming message appears once; "typing…" shows and hides', (tester) async {
      final socket = FakeChatSocket();
      addTearDown(socket.dispose);
      await openChat(tester, overrides: [
        chatRealtimeProvider.overrideWithValue(ChatRealtime(socket.client)),
        realtimeTimersProvider.overrideWithValue(socket.timers),
      ]);
      await tester.pumpAndSettle();
      expect(socket.topics, {'chat:conv-$kLinaId'});
      socket.channel.push({'type': 'chat_typing', 'topic': 'chat:conv-$kLinaId', 'conversation_id': 'conv-$kLinaId', 'user_id': kLinaId});
      await tester.pump();
      await tester.pump();
      expect(find.text('typing…'), findsOneWidget);
      final row = chat.serverMessage('conv-$kLinaId', kLinaId, 'Gold looks heavy today');
      for (var i = 0; i < 2; i++) {
        socket.channel.push({'type': 'chat_message', 'topic': 'chat:conv-$kLinaId', 'conversation_id': 'conv-$kLinaId', 'message': row});
      }
      await tester.pumpAndSettle();
      expect(find.text('Gold looks heavy today'), findsOneWidget);
      await socket.timers.elapse(const Duration(seconds: 6));
      await tester.pumpAndSettle();
      expect(find.text('typing…'), findsNothing);
      await tester.pumpWidget(const SizedBox());
      await tester.pumpAndSettle();
      expect(socket.topics, isEmpty, reason: 'unsubscribed when the screen closes');
    });

    testWidgets('a 403 from the server → locked, never an error', (tester) async {
      await openChat(tester, overrides: [
        expertChatRepositoryProvider.overrideWithValue(FakeChatServer()..forbidAll = true),
      ]);
      expect(find.text('Chat with Lina Haddad isn’t open'), findsOneWidget);
      expect(find.byType(TextField), findsNothing);
      expect(tester.takeException(), isNull);
    });

    testWidgets('RTL: your bubbles sit on the left, the expert on the right', (tester) async {
      await openChat(tester, locale: 'ar', history: 1);
      await typeAndSend(tester, 'مرحبا', send: 'إرسال');
      await waitFor(tester);
      final width = tester.view.physicalSize.width / tester.view.devicePixelRatio;
      final mine = tester.getRect(find.text('مرحبا'));
      final theirs = tester.getRect(find.text('Message 0'));
      expect(mine.right, lessThan(width / 2), reason: 'mine at the end = left in RTL');
      expect(theirs.right, greaterThan(width * 0.75), reason: 'expert at the start = right in RTL');
      expect(find.text('الخبراء يشاركون آراءهم، وليست نصيحة مالية. لسنا وسيطًا.'), findsOneWidget);
    });

    testWidgets('the composer limits the length to the server limit (4000) and shows a counter near it', (tester) async {
      await openChat(tester);
      await tester.enterText(find.byType(TextField), 'a' * (kChatMessageMaxLength + 50));
      await tester.pump();
      final controller = tester.widget<TextField>(find.byType(TextField)).controller!;
      expect(controller.text.length, 4000);
      expect(find.text('4000 of 4000 characters'), findsOneWidget);
    });

    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('$locale, $theme, text scale 2.0: long messages wrap, nothing overflows, 48 dp targets',
            (tester) async {
          useLargeText(tester);
          await openChat(tester, locale: locale, theme: theme, history: 1);
          final long = List.filled(60, locale == 'en' ? 'gold' : 'ذهب').join(' ');
          await tester.enterText(find.byType(TextField), long);
          await tester.pump();
          await tester.tap(find.byTooltip(locale == 'en' ? 'Send' : 'إرسال').hitTestable());
          await waitFor(tester);
          expect(tester.takeException(), isNull);
          final bubble = tester.getRect(find.text(long));
          expect(bubble.width, lessThanOrEqualTo(tester.view.physicalSize.width / tester.view.devicePixelRatio * 0.82));
          await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
          await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
        });
      }
    }

    testWidgets('unknown expert id: a clear "not listed" state', (tester) async {
      await openChat(tester, target: const ChatTarget.expert('nobody'));
      expect(find.text('This expert is no longer listed'), findsOneWidget);
      expect(find.byType(TextField), findsNothing);
    });
  });
}
