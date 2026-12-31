// R6c: لوحة الخبير (للخبير بس: صف Profile + ملفه من Community، الأرقام، آخر 3
// محادثات + View all، تحديث حي، عدد المشتركين بلا قائمة، الخطط للقراءة + رابط
// الويب، "See your page as traders see it"، قسم فاشل ما بيخبّي الباقي، EN/AR،
// فاتح/غامق، 2.0)، تبويب "Signals" بملف الخبير (مفتوح للمشترك بـ `signals_feed`،
// صفحات، الخطة، القوة كلمة مش نسبة، مقفول للباقي وعلى 403، ولا مرة بقائمة إشارات
// الـ AI)، وإشعار `chat_message` (بيفتح المحادثة أو بس مقروء). ولا مرة الشبكة.

import 'dart:io';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/features/expert_studio/views/expert_studio_screen.dart';
import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/links/external_link_launcher.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/community/data/expert_chat_repository.dart';
import 'package:trading_app/features/community/data/expert_signals_repository.dart';
import 'package:trading_app/features/community/data/expert_studio_repository.dart';
import 'package:trading_app/features/community/data/expert_subscriptions_repository.dart';
import 'package:trading_app/features/community/data/experts_repository.dart';
import 'package:trading_app/features/community/models/expert_signal.dart';
import 'package:trading_app/features/community/views/expert_chat_screen.dart';
import 'package:trading_app/features/community/views/expert_dashboard_screen.dart';
import 'package:trading_app/features/community/views/expert_detail_screen.dart';
import 'package:trading_app/features/community/widgets/expert_signals_tab.dart';
import 'package:trading_app/features/notifications/data/api_notifications_repository.dart';
import 'package:trading_app/features/notifications/data/notifications_repository.dart';
import 'package:trading_app/features/notifications/views/notifications_screen.dart';
import 'package:trading_app/features/signals/views/signals_screen.dart';
import 'package:trading_app/models/user_model.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_chat.dart';
import '../../helpers/fake_expert_studio.dart';
import '../../helpers/fake_experts.dart';
import '../../helpers/fake_realtime.dart';
import '../../helpers/test_app.dart';

final class _Launcher implements ExternalLinkLauncher {
  final opened = <Uri>[];

  @override
  Future<bool> openExternal(Uri uri) async {
    opened.add(uri);
    return true;
  }
}

/// الخبير الداخل (id = المستخدم الداخل بـ testScope) + الخبراء التانيين
FakeExpertsRepository _expertsWithMe({int subscribers = 12}) {
  final repo = FakeExpertsRepository();
  repo.rows.insert(
    0,
    {
      ...fakeExpertRow(
        id: kTestUserId,
        name: 'Rami Expert',
        headline: 'Gold scalping, step by step',
        plans: [fakePlanRow(id: 'plan-me', expertId: kTestUserId, name: 'Starter')],
      ),
      'subscribers_count': subscribers,
    },
  );
  return repo;
}

/// خططي (`GET /me/plans`): وحدة مفعّلة بتجربة، وحدة متوقفة
FakeExpertStudioRepository _myPlans() => FakeExpertStudioRepository(rows: [
      fakePlanRow(id: 'p1', expertId: kTestUserId, name: 'Starter', price: '9.99', trialDays: 7),
      fakePlanRow(id: 'p2', expertId: kTestUserId, name: 'Pro desk', price: '29.00', isActive: false),
    ]);

/// محادثات الخبير: [count] مشترك، الأحدث أول
FakeChatServer _inbox({int count = 4}) {
  final server = FakeChatServer(clock: () => DateTime.now().toUtc());
  final now = DateTime.now().toUtc();
  for (var i = 0; i < count; i++) {
    server.addConversation(fakeConversationRow(
      id: 'c$i',
      expertId: kTestUserId,
      userId: 'trader-$i',
      myRole: 'expert',
      otherName: 'Trader $i',
      unread: i == 0 ? 2 : 0,
      lastExcerpt: 'Question $i',
      lastSenderId: 'trader-$i',
      lastAt: now.subtract(Duration(minutes: i * 10 + 1)),
    ));
  }
  return server;
}

late _Launcher launcher; // ignore: library_private_types_in_public_api

Future<void> _pumpDashboard(
  WidgetTester tester, {
  FakeChatServer? chat,
  FakeExpertsRepository? experts,
  FakeExpertStudioRepository? plans,
  String locale = 'en',
  String theme = 'light',
  List<Override> overrides = const [],
  double height = 2400,
}) async {
  launcher = _Launcher();
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(home: ExpertDashboardScreen()),
    role: UserRole.expert,
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      expertsRepositoryProvider.overrideWithValue(experts ?? _expertsWithMe()),
      expertChatRepositoryProvider.overrideWithValue(chat ?? _inbox()),
      expertStudioRepositoryProvider.overrideWithValue(plans ?? _myPlans()),
      externalLinkLauncherProvider.overrideWithValue(launcher),
      ...overrides,
    ],
  ));
  await tester.pumpAndSettle();
}

/// ملف لينا (تبويب الإشارات) لمتداول؛ [entitled] = `entitlements.signals_feed`
Future<FakeExpertSignalsRepository> _pumpSignals(
  WidgetTester tester, {
  bool entitled = true,
  List<Map<String, Object?>>? rows,
  FakeExpertSignalsRepository? server,
  String locale = 'en',
  double height = 1600,
}) async {
  final experts = FakeExpertsRepository();
  final lina = experts.rows.first;
  lina['entitlements'] = {'premium_posts': entitled, 'chat': entitled, 'signals_feed': entitled};
  lina['plans'] = [
    fakePlanRow(id: 'plan-lina', expertId: kLinaId, name: 'Gold Starter'),
    fakePlanRow(
      id: 'plan-lina-pro',
      expertId: kLinaId,
      name: 'Gold Pro',
      price: '49.00',
      perks: const {'premium_posts': true, 'chat': true, 'signals_feed': true},
    ),
  ];
  final signals = server ?? FakeExpertSignalsRepository(rows: rows ?? [fakeExpertSignalRow(id: 's1')]);
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(home: ExpertDetailScreen(expertId: kLinaId)),
    locale: locale,
    overrides: [
      expertsRepositoryProvider.overrideWithValue(experts),
      expertSignalsRepositoryProvider.overrideWithValue(signals),
    ],
  ));
  await tester.pumpAndSettle();
  await tester.tap(find.text(locale == 'en' ? 'Signals' : 'الإشارات'));
  await tester.pumpAndSettle();
  return signals;
}

void main() {
  group('Expert dashboard: who sees it', () {
    testWidgets('Profile shows "Expert dashboard" with the unread badge for an Expert, and opens it', (tester) async {
      final semantics = tester.ensureSemantics();
      usePhoneSize(tester, height: 2400);
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.profile),
        role: UserRole.expert,
        overrides: [
          expertsRepositoryProvider.overrideWithValue(_expertsWithMe()),
          expertChatRepositoryProvider.overrideWithValue(_inbox()),
          expertStudioRepositoryProvider.overrideWithValue(_myPlans()),
        ],
      ));
      await settleMocks(tester);
      expect(find.text('Expert dashboard'), findsOneWidget);
      expect(find.text('2'), findsOneWidget, reason: 'unread badge');
      expect(find.bySemanticsLabel(RegExp('Expert dashboard.*2 new messages', dotAll: true)), findsOneWidget);
      await tester.tap(find.text('Expert dashboard'));
      await tester.pumpAndSettle();
      expect(find.byType(ExpertDashboardScreen), findsOneWidget);
      semantics.dispose();
    });

    for (final role in [UserRole.trader, UserRole.analyst, UserRole.admin]) {
      testWidgets('${role.name}: no dashboard row in Profile, and the route sends them back', (tester) async {
        final chat = _inbox();
        usePhoneSize(tester, height: 2400);
        await tester.pumpWidget(await testScope(
          const TestApp(initialRoute: AppRoutes.profile),
          role: role,
          overrides: [expertChatRepositoryProvider.overrideWithValue(chat)],
        ));
        await settleMocks(tester);
        expect(find.text('Expert dashboard'), findsNothing);
        expect(chat.conversationsCalls, 0, reason: 'nothing loaded for other roles');
        testRouter(tester).push<void>(AppRoutes.expertDashboard());
        await settleMocks(tester);
        expect(find.byType(ExpertDashboardScreen), findsNothing);
      });
    }

    testWidgets('an Expert opening their own card in Community → Experts gets the dashboard', (tester) async {
      usePhoneSize(tester, height: 3000);
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.community),
        role: UserRole.expert,
        overrides: [
          expertsRepositoryProvider.overrideWithValue(_expertsWithMe()),
          expertChatRepositoryProvider.overrideWithValue(_inbox()),
          expertStudioRepositoryProvider.overrideWithValue(_myPlans()),
        ],
      ));
      await settleMocks(tester);
      await tester.tap(find.text('Experts'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Rami Expert'));
      await tester.pumpAndSettle();
      expect(find.byType(ExpertDashboardScreen), findsOneWidget);
      expect(find.byType(ExpertDetailScreen), findsNothing);
      // خبير تاني = الملف العادي
      await tester.pageBack();
      await tester.pumpAndSettle();
      await tester.tap(find.text('Lina Haddad'));
      await tester.pumpAndSettle();
      expect(find.byType(ExpertDetailScreen), findsOneWidget);
    });
  });

  group('Expert dashboard: content', () {
    testWidgets('header, stats tiles (one node each), latest 3 conversations + View all, plans, link, preview',
        (tester) async {
      final semantics = tester.ensureSemantics();
      final chat = _inbox();
      await _pumpDashboard(tester, chat: chat);
      expect(find.text('Rami Expert'), findsWidgets);
      expect(find.text('Gold scalping, step by step'), findsOneWidget);
      expect(find.text('Expert'), findsWidgets);
      expect(find.bySemanticsLabel('12 subscribers'), findsOneWidget);
      expect(find.bySemanticsLabel('2 new messages'), findsOneWidget);
      expect(find.bySemanticsLabel('1 plan'), findsOneWidget, reason: 'active plans only');
      // آخر 3
      expect(find.byType(ConversationRow), findsNWidgets(3));
      expect(find.text('Trader 3'), findsNothing);
      expect(find.bySemanticsLabel(RegExp(r'^Trader 0\. Question 0\. .*2 unread$')), findsOneWidget);
      // ما في قائمة مشتركين (العقد ما فيه مسار)
      expect(find.text('Subscribers'), findsOneWidget, reason: 'the stats tile only');
      // الخطط
      expect(find.text('Starter'), findsOneWidget);
      expect(find.text('9.99 USD / month'), findsOneWidget);
      expect(find.text('7 days free'), findsOneWidget);
      expect(find.text('Active'), findsOneWidget);
      expect(find.text('Pro desk'), findsOneWidget);
      expect(find.text('Paused'), findsOneWidget);
      expect(find.text('Subscribe'), findsNothing, reason: 'read-only');
      // MOBILE-EXPERT-STUDIO: the edit button opens the native studio; "Open on web" stays inside it
      await tester.tap(find.text('Edit your profile and plans'));
      await tester.pumpAndSettle();
      expect(find.byType(ExpertStudioScreen), findsOneWidget);
      await tester.tap(find.text('Open on web'));
      await tester.pumpAndSettle();
      expect(launcher.opened.single.path, '/expert-studio');
      expect(launcher.opened.single.scheme, 'https');
      await tester.tap(find.byType(BackButton));
      await tester.pumpAndSettle();

      await tester.tap(find.text('View all'));
      await tester.pumpAndSettle();
      expect(find.byType(ExpertConversationsScreen), findsOneWidget);
      expect(find.byType(ConversationRow), findsNWidgets(4));
      await tester.tap(find.text('Trader 2'));
      await tester.pumpAndSettle();
      expect(find.byType(ExpertChatScreen), findsOneWidget);
      expect(find.byType(TextField), findsOneWidget, reason: 'the expert can always reply');
      semantics.dispose();
    });

    testWidgets('"See your page as traders see it" → own profile, no Subscribe, the own-profile note', (tester) async {
      await _pumpDashboard(tester);
      await tester.tap(find.text('See your page as traders see it'));
      await tester.pumpAndSettle();
      expect(find.byType(ExpertDetailScreen), findsOneWidget);
      expect(find.textContaining(RegExp(r'^(Subscribe ·|Start \d+-day)')), findsNothing);
      expect(find.text('This is how traders see your profile.'), findsOneWidget);
    });

    testWidgets('no conversations → "No messages yet"', (tester) async {
      await _pumpDashboard(tester, chat: _inbox(count: 0));
      expect(find.text('No messages yet'), findsOneWidget);
      expect(find.text('View all'), findsNothing);
    });

    testWidgets('one failing section keeps the others (messages fail, plans offline, profile fine)', (tester) async {
      final chat = _inbox()..conversationsError = const ApiException(ApiErrorKind.server, statusCode: 500);
      final plans = _myPlans()..failNext = const ApiException(ApiErrorKind.network);
      await _pumpDashboard(tester, chat: chat, plans: plans);
      expect(find.text('Messages couldn’t be loaded.'), findsOneWidget);
      expect(find.text('You’re offline. This loads when you’re back online.'), findsOneWidget);
      expect(find.text('Gold scalping, step by step'), findsOneWidget);
      expect(find.text('See your page as traders see it'), findsOneWidget);
      await tester.tap(find.text('Try again').first);
      await tester.pumpAndSettle();
      expect(find.byType(ConversationRow), findsNWidgets(3));
    });

    testWidgets('live: a new message updates its row while the dashboard is open', (tester) async {
      final socket = FakeChatSocket();
      addTearDown(socket.dispose);
      final chat = _inbox();
      await _pumpDashboard(tester, chat: chat, overrides: [
        chatRealtimeProvider.overrideWithValue(ChatRealtime(socket.client)),
        realtimeTimersProvider.overrideWithValue(socket.timers),
      ]);
      await tester.runAsync(flushRealtime);
      await tester.pump();
      expect(socket.topics, containsAll(['chat:c0', 'chat:c1', 'chat:c2', 'chat:c3']));
      final row = chat.serverMessage('c2', 'trader-2', 'Is silver next?');
      await tester.runAsync(() async {
        await socket.message('c2', row);
        await socket.message('c2', row);
      });
      await tester.pumpAndSettle();
      expect(find.text('Is silver next?'), findsOneWidget);
      expect(find.bySemanticsLabel('3 new messages'), findsOneWidget, reason: 'counted once');
    });

    testWidgets('pull-to-refresh reloads every section', (tester) async {
      final chat = _inbox();
      final plans = _myPlans();
      await _pumpDashboard(tester, chat: chat, plans: plans);
      final before = (chat.conversationsCalls, plans.calls);
      await tester.fling(find.byType(ListView).first, const Offset(0, 600), 1500);
      await tester.pumpAndSettle();
      expect(chat.conversationsCalls, greaterThan(before.$1));
      expect(plans.calls, greaterThan(before.$2));
    });

    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('$locale, $theme, text scale 2.0: tiles wrap, nothing overflows, 48 dp targets', (tester) async {
          useLargeText(tester);
          await _pumpDashboard(tester, locale: locale, theme: theme, height: 4000);
          expect(tester.takeException(), isNull);
          expect(find.text(locale == 'en' ? 'Expert dashboard' : 'لوحة الخبير'), findsOneWidget);
          await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
          await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
        });
      }
    }
  });

  group('Expert Signals tab', () {
    testWidgets('entitled: "The expert\'s own signals", a row with Long + arrow, price, reason, strength as a word',
        (tester) async {
      final semantics = tester.ensureSemantics();
      await _pumpSignals(tester);
      expect(find.text('The expert’s own signals'), findsOneWidget);
      expect(find.text('Made by Lina Haddad, not by the AI model.'), findsOneWidget);
      expect(find.text('Long'), findsOneWidget);
      expect(find.byIcon(Icons.arrow_upward_rounded), findsOneWidget);
      expect(find.text('Breakout above the range high'), findsOneWidget);
      expect(find.text('Strong'), findsOneWidget);
      expect(find.text('Strength'), findsOneWidget);
      expect(find.textContaining('%'), findsNothing, reason: 'never a probability');
      expect(find.textContaining('0.8'), findsNothing);
      expect(find.bySemanticsLabel(RegExp(r'Long.*Strength: Strong', dotAll: true)), findsOneWidget);
      semantics.dispose();
    });

    testWidgets('a plan: entry, stop, targets with R and close %, risk; no plan → no plan block', (tester) async {
      await _pumpSignals(tester, rows: [
        fakeExpertSignalRow(id: 's1', plan: fakeExpertSignalPlan()),
        fakeExpertSignalRow(id: 's2', side: 'sell', strength: 0.2, reason: 'Fade'),
      ]);
      expect(find.text('Entry'), findsOneWidget);
      expect(find.text('Stop'), findsOneWidget);
      expect(find.text('Target 1'), findsOneWidget);
      expect(find.text('Target 2'), findsOneWidget);
      expect(find.textContaining('1 R'), findsOneWidget);
      expect(find.textContaining('close 50%'), findsNWidgets(2));
      expect(find.text('Risk'), findsOneWidget);
      expect(find.text('Short'), findsOneWidget);
      expect(find.text('Weak'), findsOneWidget);
    });

    testWidgets('paging: the next page loads once at the end of the list', (tester) async {
      final server = await _pumpSignals(tester, rows: [for (var i = 0; i < 25; i++) fakeExpertSignalRow(id: 's$i')], height: 800);
      expect(server.calls, [(kLinaId, 0)]);
      await tester.fling(find.byType(ListView).last, const Offset(0, -20000), 5000);
      await tester.pumpAndSettle();
      await tester.fling(find.byType(ListView).last, const Offset(0, -20000), 5000);
      await tester.pumpAndSettle();
      expect(server.calls, [(kLinaId, 0), (kLinaId, 20)]);
    });

    testWidgets('not entitled: locked "Signals are for subscribers of Gold Pro", nothing requested; See plans → plans',
        (tester) async {
      final server = await _pumpSignals(tester, entitled: false);
      expect(find.text('Signals are for subscribers of Gold Pro.'), findsOneWidget);
      expect(server.calls, isEmpty);
      await tester.tap(find.text('See plans'));
      await tester.pumpAndSettle();
      expect(find.text('Plans'), findsWidgets);
      expect(find.text('Gold Starter'), findsWidgets);
    });

    testWidgets('a 403 from the server → the same locked state', (tester) async {
      final server = FakeExpertSignalsRepository()..locked = true;
      await _pumpSignals(tester, server: server);
      expect(find.text('Signals are for subscribers of Gold Pro.'), findsOneWidget);
    });

    testWidgets('Arabic: Long/Short words, RTL, nothing overflows at text scale 2.0', (tester) async {
      useLargeText(tester);
      await _pumpSignals(tester, locale: 'ar', rows: [fakeExpertSignalRow(id: 's1', plan: fakeExpertSignalPlan())], height: 3000);
      expect(tester.takeException(), isNull);
      expect(find.text('إشارات الخبير الخاصة'), findsOneWidget);
    });

    test('strength buckets are words, never numbers', () {
      expect(ExpertSignalStrength.fromValue(0.1), ExpertSignalStrength.weak);
      expect(ExpertSignalStrength.fromValue(0.5), ExpertSignalStrength.moderate);
      expect(ExpertSignalStrength.fromValue(0.9), ExpertSignalStrength.strong);
      expect(ExpertSignalStrength.fromValue(null), isNull);
    });

    test('parsing: buy/sell → Long/Short, plan targets, an item without a symbol is dropped', () {
      final s = expertSignalFromJson(Json(fakeExpertSignalRow(id: 'a', side: 'sell', plan: fakeExpertSignalPlan())))!;
      expect(s.direction.name, 'short');
      expect(s.plan!.targets.map((t) => (t.price, t.r, t.closePct)), [(2660.8, 1.0, 50.0), (2671.2, 2.0, 50.0)]);
      expect(s.plan!.riskPct, 1.0);
      expect(expertSignalFromJson(Json({...fakeExpertSignalRow(id: 'b'), 'instrument': null})), isNull);
      expect(expertSignalFromJson(Json(fakeExpertSignalRow(id: 'c')))!.plan, isNull);
    });

    testWidgets('the AI Signals screen never shows the expert\'s signals', (tester) async {
      final server = FakeExpertSignalsRepository(rows: [fakeExpertSignalRow(id: 's1', reason: 'EXPERT-ONLY reason')]);
      usePhoneSize(tester, height: 2400);
      await tester.pumpWidget(await testScope(
        const TestApp(home: SignalsScreen()),
        overrides: [expertSignalsRepositoryProvider.overrideWithValue(server)],
      ));
      await settleMocks(tester);
      expect(find.text('EXPERT-ONLY reason'), findsNothing);
      expect(find.byType(ExpertSignalRow), findsNothing);
      expect(server.calls, isEmpty);
    });
  });

  group('chat_message notification', () {
    late FakeApiAdapter adapter;

    Future<FakeChatServer> pumpInbox(WidgetTester tester, {required bool access}) async {
      adapter = FakeApiAdapter((RequestOptions o) {
        final path = o.uri.path.replaceFirst('/api/v1', '');
        if (o.method == 'GET' && path == '/me/notifications') {
          return FakeReply(200, {
            'items': [
              {
                'id': 'n1',
                'type': 'chat_message',
                'title': 'New message from Lina Haddad',
                'body': 'Gold looks heavy',
                'data': {
                  'conversation_id': 'conv-lina',
                  'message_id': 'm1',
                  'sender_id': kLinaId,
                  'sender_name': 'Lina Haddad',
                  'excerpt': 'Gold looks heavy',
                  'count': 1,
                },
                'severity': 'info',
                'created_at': kTestNow.subtract(const Duration(minutes: 2)).toIso8601String(),
                'read_at': null,
              },
            ],
            'total': 1,
            'limit': 30,
            'offset': 0,
          });
        }
        if (o.method == 'GET' && path == '/me/notifications/unread-count') return const FakeReply(200, {'count': 1});
        if (o.method == 'POST' && path.endsWith('/read')) return const FakeReply(204);
        return const FakeReply(404, {'detail': 'Not found'});
      });
      final chat = FakeChatServer(clock: () => DateTime.now().toUtc());
      if (access) {
        chat.addConversation(
          fakeConversationRow(id: 'conv-lina', expertId: kLinaId),
          [fakeMessageRow(id: 'm1', conversationId: 'conv-lina', senderId: kLinaId, body: 'Gold looks heavy', at: DateTime.now().toUtc())],
        );
      }
      usePhoneSize(tester, height: 1400);
      await tester.pumpWidget(await testScope(
        const TestApp(home: NotificationsScreen()),
        overrides: [
          apiConfigProvider.overrideWithValue(const ApiConfig(
            baseUrl: kTestApiBaseUrl,
          )),
          apiClientProvider.overrideWithValue(fakeApiClient(adapter)),
          notificationsSourceRepositoryProvider.overrideWith((ref) => ApiNotificationsRepository(ref.watch(apiClientProvider))),
          notificationsRepositoryProvider.overrideWith(createNotificationsRepository),
          expertChatRepositoryProvider.overrideWithValue(chat),
          expertSubscriptionsRepositoryProvider.overrideWithValue(FakeExpertSubscriptionsRepository()),
        ],
      ));
      await tester.pumpAndSettle();
      return chat;
    }

    testWidgets('with access: tapping it marks it read and opens that conversation', (tester) async {
      await pumpInbox(tester, access: true);
      await tester.tap(find.textContaining('New message from Lina Haddad'));
      await tester.pumpAndSettle();
      expect(adapter.requests.where((r) => r.method == 'POST' && r.uri.path.endsWith('/n1/read')), hasLength(1));
      expect(find.byType(ExpertChatScreen), findsOneWidget);
      expect(find.text('Gold looks heavy'), findsWidgets);
    });

    testWidgets('without access (404 / 403): it is only marked read, nothing opens', (tester) async {
      await pumpInbox(tester, access: false);
      await tester.tap(find.textContaining('New message from Lina Haddad'));
      await tester.pumpAndSettle();
      expect(adapter.requests.where((r) => r.method == 'POST' && r.uri.path.endsWith('/n1/read')), hasLength(1));
      expect(find.byType(ExpertChatScreen), findsNothing);
      expect(find.byType(NotificationsScreen), findsOneWidget);
    });
  });

  test('nothing in lib/ references a simulated chat source (R6c: list (h) expert chat = deleted)', () {
    final hits = <String>[];
    for (final f in Directory('lib').listSync(recursive: true).whereType<File>()) {
      if (!f.path.endsWith('.dart')) continue;
      final text = f.readAsStringSync();
      for (final needle in ['SimulatedExpertChatRepository', 'kExpertChatConnected', 'chatSimulatedReply']) {
        if (text.contains(needle)) hits.add('${f.path}: $needle');
      }
    }
    expect(hits, isEmpty);
  });
}
