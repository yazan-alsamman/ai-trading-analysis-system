// R6e: the backend owner's answers of 2026-12-12. Posting for every role
// ("Subscribers only" for experts only, 422 / 403 keep the draft and the
// button), and the expert's subscribers list (`GET /me/subscribers`: request,
// parsing, paging, filters, date lines, no email, 403). Fakes only, never the
// real server.

import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/feedback_states.dart';
import 'package:trading_app/features/auth/auth_state.dart';
import 'package:trading_app/features/community/data/expert_studio_repository.dart';
import 'package:trading_app/features/community/data/expert_subscribers_repository.dart';
import 'package:trading_app/features/community/data/experts_repository.dart';
import 'package:trading_app/features/community/models/expert_plan.dart';
import 'package:trading_app/features/community/models/expert_subscriber.dart';
import 'package:trading_app/features/community/models/expert_subscription.dart';
import 'package:trading_app/features/community/post_error_text.dart';
import 'package:trading_app/features/community/views/expert_dashboard_screen.dart';
import 'package:trading_app/features/community/views/expert_subscribers_screen.dart';
import 'package:trading_app/features/community/widgets/new_post_sheet.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/models/user_model.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_chat.dart' show kTestUserId;
import '../../helpers/fake_expert_studio.dart';
import '../../helpers/fake_expert_subscribers.dart';
import '../../helpers/fake_experts.dart';
import '../../helpers/fake_posts_repository.dart';
import '../../helpers/test_app.dart';
import 'posts_test.dart' show openComposer, openPosts, postButton, sheetField;

AppLocalizations _l10n(String locale) => AppLocalizations(Locale(locale));

Override _signedInAs(UserRole role) => authStateProvider.overrideWithValue(
      SignedIn(UserModel(id: 'test-user', email: 'maya@example.com', displayName: 'Maya Nasser', role: role)),
    );

/// 422 like the server's `_check_visibility` (loc body.visibility)
const _visibility422 = ApiException(
  ApiErrorKind.validation,
  statusCode: 422,
  message: 'only experts can publish subscriber posts',
  fieldErrors: {'visibility': 'only experts can publish subscriber posts'},
);

/// The signed-in expert (id = testScope user) with [subscribers] in the count
FakeExpertsRepository _me({int subscribers = 3}) {
  final repo = FakeExpertsRepository();
  repo.rows.insert(0, {
    ...fakeExpertRow(id: kTestUserId, name: 'Rami Expert', plans: [fakePlanRow(id: 'plan-me', expertId: kTestUserId, name: 'Starter')]),
    'subscribers_count': subscribers,
  });
  return repo;
}

/// A mixed list: 2 active (one canceling), 1 trialing, 1 past due, 1 canceled, 1 expired
List<Map<String, Object?>> _mixed() => [
      fakeSubscriberRow(id: 's1', name: 'Omar Trader'),
      fakeSubscriberRow(id: 's2', name: 'Lina Haddad', cancelAtPeriodEnd: true),
      fakeSubscriberRow(id: 's3', name: 'Sami Noor', status: 'trialing', price: '0.00'),
      fakeSubscriberRow(id: 's4', name: 'Hadi K', status: 'past_due', pastDueSince: '2026-12-09T09:00:00Z'),
      fakeSubscriberRow(id: 's5', name: 'Rana Z', status: 'canceled', endedAt: '2026-12-01T09:00:00Z'),
      fakeSubscriberRow(id: 's6', name: 'Yara M', status: 'expired', endedAt: null),
    ];

late FakeExpertSubscribersRepository _repo;

Future<void> _pumpSubscribers(
  WidgetTester tester, {
  List<Map<String, Object?>>? rows,
  String locale = 'en',
  String theme = 'light',
  double height = 1800,
  void Function(FakeExpertSubscribersRepository repo)? setup,
}) async {
  await tester.pumpWidget(const SizedBox());
  _repo = FakeExpertSubscribersRepository(rows: rows ?? _mixed());
  setup?.call(_repo);
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(home: ExpertSubscribersScreen()),
    role: UserRole.expert,
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [expertSubscribersRepositoryProvider.overrideWithValue(_repo)],
  ));
  await tester.pumpAndSettle();
}

Future<void> _chip(WidgetTester tester, String label) async {
  final chip = find.widgetWithText(ChoiceChip, label);
  await tester.ensureVisible(chip);
  await tester.tap(chip);
  await tester.pumpAndSettle();
}

void main() {
  // ── A) Posting ────────────────────────────────────────────

  group('posting (R6e)', () {
    test('"Subscribers only" roles = experts only (contract: analyst and admin get 422)', () {
      expect(kSubscriberPostRoles, {UserRole.expert});
      expect(canPostForSubscribers(UserRole.expert), isTrue);
      for (final role in [UserRole.trader, UserRole.analyst, UserRole.admin, null]) {
        expect(canPostForSubscribers(role), isFalse, reason: '$role');
      }
    });

    testWidgets('a trader sees New post, can post, and never sees "Subscribers only"', (tester) async {
      final repo = FakePostsRepository(clock: () => kTestNow, author: () => 'Maya Nasser');
      await openPosts(tester, repo: repo, overrides: [_signedInAs(UserRole.trader)]);
      expect(find.widgetWithText(FloatingActionButton, 'New post'), findsOneWidget);
      await openComposer(tester);
      expect(find.text('Subscribers only'), findsNothing);
      expect(find.byType(SwitchListTile), findsNothing, reason: 'not even shown disabled');
      await tester.enterText(sheetField, 'Trader idea');
      await tester.pump();
      await tester.ensureVisible(postButton);
      await tester.tap(postButton);
      await tester.pumpAndSettle();
      expect(repo.createdBodies.single['visibility'], 'public');
    });

    for (final role in UserRole.values) {
      testWidgets('${role.name}: "Subscribers only" ${role == UserRole.expert ? 'shown' : 'hidden'}', (tester) async {
        await openPosts(tester, overrides: [_signedInAs(role)]);
        await openComposer(tester);
        expect(find.text('Subscribers only'), role == UserRole.expert ? findsOneWidget : findsNothing);
      });
    }

    for (final (name, error, en, ar) in <(String, Object, String, String)>[
      ('422 on visibility', _visibility422,
          '“Subscribers only” is for expert accounts. Turn it off to post for everyone. Your text is kept.',
          'خيار «للمشتركين فقط» لحسابات الخبراء. أطفئه لتنشر للجميع. نصّك محفوظ.'),
      ('403', const ApiException(ApiErrorKind.forbidden, statusCode: 403),
          'You can’t post from this account right now. Your text is kept.',
          'لا يمكنك النشر من هذا الحساب الآن. نصّك محفوظ.'),
    ]) {
      test('$name: one clear message EN + AR', () {
        expect(postErrorText(_l10n('en'), error, creating: true), en);
        expect(postErrorText(_l10n('ar'), error, creating: true), ar);
      });

      testWidgets('$name keeps the draft, the sheet and the New post button', (tester) async {
        final repo = FakePostsRepository(clock: () => kTestNow)..failures['create'] = error;
        await openPosts(tester, repo: repo, overrides: [_signedInAs(UserRole.expert)]);
        await openComposer(tester);
        await tester.enterText(sheetField, 'Members idea');
        await tester.pump();
        await tester.tap(find.text('Subscribers only'));
        await tester.pump();
        await tester.ensureVisible(postButton);
        await tester.tap(postButton);
        await tester.pumpAndSettle();
        expect(find.text(en), findsOneWidget);
        expect(tester.widget<TextField>(sheetField).controller!.text, 'Members idea');
        expect(repo.createdBodies.single['visibility'], 'subscribers');
        // close the sheet: the button is still there
        await tester.tapAt(const Offset(10, 10));
        await tester.pumpAndSettle();
        expect(find.widgetWithText(FloatingActionButton, 'New post'), findsOneWidget);
      });
    }

    test('lib/ keeps no trader-posting doubt (TODO(B02) removed)', () {
      final source = StringBuffer();
      for (final path in ['lib/features/community/post_error_text.dart', 'lib/features/community/widgets/new_post_sheet.dart']) {
        source.write(File(path).readAsStringSync());
      }
      expect(source.toString(), isNot(contains('TODO(B02)')));
    });
  });

  // ── B) Subscribers: data ──────────────────────────────────

  group('subscribers request + parsing', () {
    test('query: status only with a filter, limit 50 (1–100), offset ≥ 0', () {
      expect(expertSubscribersQuery(status: SubscriptionStatus.active, limit: 50, offset: 0),
          {'status': 'active', 'limit': 50, 'offset': 0});
      expect(expertSubscribersQuery(limit: 50, offset: 50), {'limit': 50, 'offset': 50}, reason: 'All sends no status');
      expect(expertSubscribersQuery(status: SubscriptionStatus.pastDue, limit: 500, offset: -3),
          {'status': 'past_due', 'limit': 100, 'offset': 0});
    });

    test('ApiExpertSubscribersRepository: GET /me/subscribers with the query; 403 → forbidden', () async {
      final adapter = FakeApiAdapter((o) => o.uri.queryParameters['status'] == 'expired'
          ? const FakeReply(403, {'detail': 'Experts only'})
          : FakeReply(200, {'items': [fakeSubscriberRow(id: 's1')], 'total': 1, 'limit': 50, 'offset': 0}));
      final repo = ApiExpertSubscribersRepository(fakeApiClient(adapter));
      final page = await repo.page(status: SubscriptionStatus.trialing, offset: 0);
      expect(page.items.single.id, 's1');
      expect(page.hasMore, isFalse);
      final request = adapter.to('/me/subscribers').single;
      expect(request.method, 'GET');
      expect(request.uri.queryParameters, {'status': 'trialing', 'limit': '50', 'offset': '0'});

      await repo.page(offset: 50);
      expect(adapter.requests.last.uri.queryParameters, {'limit': '50', 'offset': '50'});
      await expectLater(repo.page(status: SubscriptionStatus.expired, offset: 0),
          throwsA(isA<ExpertSubscribersForbiddenException>()));
    });

    test('parsing: every field; null dates stay null; never an email; bad rows dropped', () {
      final full = expertSubscriberFromJson(Json(fakeSubscriberRow(id: 's1', cancelAtPeriodEnd: true)))!;
      expect(full.name, 'Omar Trader');
      expect(full.planName, 'Gold Pro');
      expect(full.status, SubscriptionStatus.active);
      expect(full.price, 29.0);
      expect(full.currency, 'USD');
      expect(full.interval, PlanInterval.month);
      expect(full.currentPeriodEnd, DateTime.utc(2027, 1, 10, 9));
      expect(full.cancelAtPeriodEnd, isTrue);
      expect(full.createdAt, DateTime.utc(2026, 11, 10, 9));

      final sparse = expertSubscriberFromJson(Json({
        ...fakeSubscriberRow(id: 's2', status: 'expired', periodEnd: null),
        'email': 'leak@example.com',
        'subscriber': {'id': 'u', 'display_name': null, 'role': 'trader'},
        'plan': null,
        'price': null,
      }))!;
      expect(sparse.name, '');
      expect(sparse.planName, '');
      expect(sparse.price, isNull);
      expect(sparse.currency, isNull);
      expect(sparse.currentPeriodEnd, isNull);
      expect(sparse.pastDueSince, isNull);
      expect(sparse.endedAt, isNull);

      final page = expertSubscribersPageFromJson({
        'items': [
          fakeSubscriberRow(id: 'ok'),
          {...fakeSubscriberRow(id: 'bad'), 'status': 'paused'},
          {...fakeSubscriberRow(id: 'bad2'), 'created_at': null},
        ],
        'total': 120,
        'limit': 50,
        'offset': 50,
      })!;
      expect(page.items.map((s) => s.id), ['ok']);
      expect(page.nextOffset, 53, reason: 'counted from the raw rows, so nothing is asked twice');
      expect(page.hasMore, isTrue);
    });

    group('date line', () {
      final l10n = _l10n('en');
      String fmt(DateTime d) => '${d.year}-${d.month}-${d.day}';
      ExpertSubscriber row(Map<String, Object?> json) => expertSubscriberFromJson(Json(json))!;

      test('active → Renews / Ends (cancel at period end)', () {
        expect(subscriberDateLine(l10n, row(fakeSubscriberRow(id: 'a')), fmt), 'Renews 2027-1-10');
        expect(subscriberDateLine(l10n, row(fakeSubscriberRow(id: 'a', cancelAtPeriodEnd: true)), fmt), 'Ends 2027-1-10');
      });

      test('trialing → Trial ends <current_period_end> (docs: first charge at current_period_end)', () {
        expect(subscriberDateLine(l10n, row(fakeSubscriberRow(id: 't', status: 'trialing')), fmt), 'Trial ends 2027-1-10');
      });

      test('past_due → Payment overdue since <past_due_since>', () {
        expect(
          subscriberDateLine(
              l10n, row(fakeSubscriberRow(id: 'p', status: 'past_due', pastDueSince: '2026-12-09T09:00:00Z')), fmt),
          'Payment overdue since 2026-12-9',
        );
      });

      test('canceled / expired → Ended <ended_at>', () {
        for (final status in ['canceled', 'expired']) {
          expect(
            subscriberDateLine(l10n, row(fakeSubscriberRow(id: 'e', status: status, endedAt: '2026-12-01T09:00:00Z')), fmt),
            'Ended 2026-12-1',
          );
        }
      });

      test('a missing date = no line (never "null")', () {
        final cases = [
          fakeSubscriberRow(id: '1', periodEnd: null),
          fakeSubscriberRow(id: '2', periodEnd: null, cancelAtPeriodEnd: true),
          fakeSubscriberRow(id: '3', status: 'trialing', periodEnd: null),
          fakeSubscriberRow(id: '4', status: 'past_due'),
          fakeSubscriberRow(id: '5', status: 'canceled'),
          fakeSubscriberRow(id: '6', status: 'expired'),
        ];
        for (final c in cases) {
          expect(subscriberDateLine(l10n, row(c), fmt), isNull, reason: '${c['id']}');
        }
      });

      test('Arabic texts', () {
        final ar = _l10n('ar');
        expect(subscriberDateLine(ar, row(fakeSubscriberRow(id: 'a')), fmt), 'يتجدّد في 2027-1-10');
        expect(
          subscriberDateLine(ar, row(fakeSubscriberRow(id: 'p', status: 'past_due', pastDueSince: '2026-12-09T09:00:00Z')),
              fmt),
          'الدفعة متأخرة منذ 2026-12-9',
        );
      });
    });
  });

  // ── B) Subscribers: screen ────────────────────────────────

  group('subscribers screen', () {
    testWidgets('opens on Active: cards with name, plan, status word + icon, price, date line, since; no email',
        (tester) async {
      await _pumpSubscribers(tester);
      expect(_repo.calls.first, (SubscriptionStatus.active, 0));
      expect(find.byType(SubscriberCard), findsNWidgets(2));
      expect(find.text('Omar Trader'), findsOneWidget);
      expect(find.text('Gold Pro'), findsNWidgets(2));
      expect(find.text('Active'), findsWidgets);
      expect(find.byIcon(Icons.check_circle_outline_rounded), findsNWidgets(2));
      expect(find.text('29 USD / month'), findsNWidgets(2));
      expect(find.textContaining('Renews '), findsOneWidget);
      expect(find.textContaining('Ends '), findsOneWidget);
      expect(find.textContaining('Subscribed since '), findsNWidgets(2));
      expect(find.textContaining('@'), findsNothing, reason: 'no email anywhere');
      expect(find.textContaining('null'), findsNothing);
      // not tappable, not styled as tappable
      expect(find.descendant(of: find.byType(SubscriberCard), matching: find.byIcon(Icons.chevron_right_rounded)),
          findsNothing);
      final ink = tester.widget<InkWell>(find.descendant(of: find.byType(SubscriberCard).first, matching: find.byType(InkWell)));
      expect(ink.onTap, isNull);
    });

    testWidgets('each card is one semantics node: name, plan, status, price, date, since', (tester) async {
      final handle = tester.ensureSemantics();
      await _pumpSubscribers(tester);
      final node = tester.getSemantics(find.byType(SubscriberCard).first);
      expect(node.label, matches(RegExp(r'^Omar Trader\. Plan Gold Pro\. Active\. 29 USD / month\. Renews .+\. Subscribed since .+$')));
      expect(node, isSemantics(isButton: false));
      handle.dispose();
    });

    testWidgets('each filter asks the server with its status; All sends none; empty text per filter', (tester) async {
      await _pumpSubscribers(tester, rows: const []);
      final cases = {
        'Trialing': (SubscriptionStatus.trialing, 'No one is on a free trial'),
        'Past due': (SubscriptionStatus.pastDue, 'No overdue payments'),
        'Canceled': (SubscriptionStatus.canceled, 'No canceled subscriptions'),
        'Expired': (SubscriptionStatus.expired, 'No expired subscriptions'),
        'All': (null, 'No subscribers yet'),
      };
      expect(find.text('No active subscribers'), findsOneWidget);
      expect(find.text('Try another filter.'), findsOneWidget);
      for (final MapEntry(key: label, value: (status, empty)) in cases.entries) {
        await _chip(tester, label);
        expect(_repo.calls.last, (status, 0), reason: label);
        expect(find.text(empty), findsOneWidget, reason: label);
      }
      expect(find.text('When traders subscribe to your plans, they appear here.'), findsOneWidget);
    });

    testWidgets('filters show the right rows and date lines', (tester) async {
      await _pumpSubscribers(tester);
      await _chip(tester, 'Trialing');
      expect(find.text('Sami Noor'), findsOneWidget);
      expect(find.textContaining('Trial ends '), findsOneWidget);
      await _chip(tester, 'Past due');
      expect(find.textContaining('Payment overdue since '), findsOneWidget);
      await _chip(tester, 'Canceled');
      expect(find.textContaining('Ended '), findsOneWidget);
      await _chip(tester, 'Expired');
      expect(find.text('Yara M'), findsOneWidget);
      expect(find.textContaining('Ended '), findsNothing, reason: 'ended_at null → no date line');
      await _chip(tester, 'All');
      expect(find.byType(SubscriberCard), findsNWidgets(6));
    });

    testWidgets('paging: 50 first, the next page near the end (one request at a time, no duplicates)', (tester) async {
      final rows = [for (var i = 0; i < 120; i++) fakeSubscriberRow(id: 's$i', name: 'Trader $i')];
      await _pumpSubscribers(tester, rows: rows, height: 900);
      expect(_repo.calls, [(SubscriptionStatus.active, 0)]);
      await tester.scrollUntilVisible(find.text('Trader 49'), 400, scrollable: find.byType(Scrollable).last);
      await tester.pumpAndSettle();
      expect(_repo.calls, [(SubscriptionStatus.active, 0), (SubscriptionStatus.active, 50)]);
      await tester.scrollUntilVisible(find.text('Trader 119'), 600, scrollable: find.byType(Scrollable).last);
      await tester.pumpAndSettle();
      expect(_repo.calls.map((c) => c.$2), [0, 50, 100]);
      expect(find.text('Trader 119'), findsOneWidget);
    });

    testWidgets('pull to refresh asks the first page again', (tester) async {
      await _pumpSubscribers(tester);
      _repo.rows.insert(0, fakeSubscriberRow(id: 'new', name: 'New Member'));
      await tester.fling(find.byType(SubscriberCard).first, const Offset(0, 500), 1000);
      await tester.pumpAndSettle();
      expect(_repo.calls.where((c) => c.$2 == 0), hasLength(2));
      expect(find.text('New Member'), findsOneWidget);
    });

    testWidgets('error → Try again; offline → its own state', (tester) async {
      await _pumpSubscribers(tester,
          setup: (repo) => repo.failNext = const ApiException(ApiErrorKind.server, statusCode: 500));
      expect(find.text('Couldn’t load your subscribers.'), findsOneWidget);
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(find.byType(SubscriberCard), findsNWidgets(2));

      await _pumpSubscribers(tester, setup: (repo) => repo.failNext = const ApiException(ApiErrorKind.network));
      expect(find.text('You’re offline'), findsOneWidget);
      expect(find.byIcon(Icons.cloud_off_rounded), findsOneWidget);
    });

    testWidgets('skeletons while loading', (tester) async {
      final handle = tester.ensureSemantics();
      _repo = FakeExpertSubscribersRepository(rows: _mixed());
      usePhoneSize(tester);
      final gate = _repo.gate = Completer<void>();
      await tester.pumpWidget(await testScope(
        const TestApp(home: ExpertSubscribersScreen()),
        role: UserRole.expert,
        overrides: [expertSubscribersRepositoryProvider.overrideWithValue(_repo)],
      ));
      await tester.pump();
      expect(find.bySemanticsLabel(RegExp('Loading subscribers')), findsOneWidget);
      expect(find.byType(Skeleton), findsNWidgets(4));
      gate.complete();
      await tester.pumpAndSettle();
      expect(find.byType(SubscriberCard), findsNWidgets(2));
      handle.dispose();
    });

    testWidgets('403 on the open screen: a calm message, no filters', (tester) async {
      await _pumpSubscribers(tester, setup: (repo) => repo.forbidden = true);
      expect(find.text('Subscribers are for expert accounts'), findsOneWidget);
      expect(find.byType(ChoiceChip), findsNothing);
      expect(find.text('Try again'), findsNothing);
    });

    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('text scale 2.0 ($locale, $theme): no overflow, chips 48 dp', (tester) async {
          useLargeText(tester);
          await _pumpSubscribers(tester, locale: locale, theme: theme, height: 812);
          expect(tester.takeException(), isNull);
          for (final chip in find.byType(ChoiceChip).evaluate()) {
            expect(tester.getSize(find.byWidget(chip.widget)).height, greaterThanOrEqualTo(48));
          }
          await tester.drag(find.byType(Scrollable).last, const Offset(0, -2000));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);
          if (locale == 'ar') {
            expect(find.text('فعّال'), findsWidgets);
            expect(Directionality.of(tester.element(find.byType(SubscriberCard).first)), TextDirection.rtl);
          }
        });
      }
    }
  });

  // ── B) Dashboard entry ────────────────────────────────────

  group('dashboard entry', () {
    Future<void> pumpDashboard(WidgetTester tester, FakeExpertSubscribersRepository repo, {int count = 3}) async {
      usePhoneSize(tester, height: 2400);
      await tester.pumpWidget(await testScope(
        TestApp(initialRoute: AppRoutes.expertDashboard()),
        role: UserRole.expert,
        overrides: [
          expertsRepositoryProvider.overrideWithValue(_me(subscribers: count)),
          expertStudioRepositoryProvider.overrideWithValue(FakeExpertStudioRepository()),
          expertSubscribersRepositoryProvider.overrideWithValue(repo),
        ],
      ));
      await tester.pumpAndSettle();
    }

    testWidgets('the Subscribers tile keeps its count and opens the list', (tester) async {
      final handle = tester.ensureSemantics();
      final repo = FakeExpertSubscribersRepository(rows: _mixed());
      await pumpDashboard(tester, repo, count: 4);
      expect(find.byType(ExpertDashboardScreen), findsOneWidget);
      final tile = find.bySemanticsLabel('4 subscribers');
      expect(tile, findsOneWidget, reason: 'count from subscribers_count, unchanged');
      expect(tester.getSemantics(tile), isSemantics(isButton: true));
      await tester.tap(tile);
      await tester.pumpAndSettle();
      expect(find.byType(ExpertSubscribersScreen), findsOneWidget);
      expect(find.byType(SubscriberCard), findsNWidgets(2));
      handle.dispose();
    });

    testWidgets('403 hides the entry: back on the dashboard the tile is a number only', (tester) async {
      final handle = tester.ensureSemantics();
      final repo = FakeExpertSubscribersRepository(rows: _mixed())..forbidden = true;
      await pumpDashboard(tester, repo);
      await tester.tap(find.bySemanticsLabel('3 subscribers'));
      await tester.pumpAndSettle();
      expect(find.text('Subscribers are for expert accounts'), findsOneWidget);
      await tester.pageBack();
      await tester.pumpAndSettle();
      final tile = find.bySemanticsLabel('3 subscribers');
      expect(tester.getSemantics(tile), isSemantics(isButton: false));
      await tester.tap(tile);
      await tester.pumpAndSettle();
      expect(find.byType(ExpertSubscribersScreen), findsNothing);
      handle.dispose();
    });
  });
}
