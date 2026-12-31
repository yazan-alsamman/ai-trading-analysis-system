// R6b: المنشورات حقيقية دايمًا + الأدوار (D6 1-4). الشبكة وهمية (FakeApiAdapter)
// أو FakePostsRepository، ولا مرة الخادم الحقيقي.

import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:trading_app/controllers/auth_controller.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/token_store.dart';
import 'package:trading_app/features/auth/auth_state.dart';
import 'package:trading_app/features/auth/data/auth_api.dart';
import 'package:trading_app/features/auth/data/session_store.dart';
import 'package:trading_app/features/comments/data/comments_source.dart';
import 'package:trading_app/features/community/data/posts_repository.dart';
import 'package:trading_app/features/community/models/post.dart';
import 'package:trading_app/features/community/post_error_text.dart';
import 'package:trading_app/features/community/view_models/posts_view_model.dart';
import 'package:trading_app/features/community/views/community_screen.dart';
import 'package:trading_app/features/community/widgets/author_role_badge.dart';
import 'package:trading_app/features/community/widgets/post_card.dart';
import 'package:trading_app/features/profile/widgets/profile_identity_card.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/models/user_model.dart';
import 'package:trading_app/providers/app_providers.dart';
import 'package:trading_app/services/secure_storage_service.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_auth_api.dart';
import '../../helpers/fake_posts_repository.dart';
import '../../helpers/test_app.dart';
import 'posts_test.dart' show feedOf, goldReal, noInstrument, openComposer, openPosts, sheetField;

AppLocalizations l10nFor(String locale) => AppLocalizations(Locale(locale));

Map<String, Object?> _row(String id, {String role = 'trader', String? authorId, bool locked = false, String? body}) =>
    fakePostRow(
      id: id,
      name: 'Author $id',
      role: role,
      authorId: authorId,
      body: body ?? 'Body of $id',
      createdAt: kTestNow.subtract(const Duration(hours: 1)),
      locked: locked,
      visibility: locked ? 'subscribers' : 'public',
    );

/// خادم وهمي للمنشورات (fake Dio): بيرجّع ردود حسب المسار ويسجّل الطلبات
FakeApiAdapter _server({List<Map<String, Object?>>? posts, Map<String, FakeReply> overrides = const {}}) {
  final list = posts ?? [_row('p1'), _row('p2')];
  return FakeApiAdapter((o) {
    final key = '${o.method} ${o.uri.path.replaceFirst('/api/v1', '')}';
    if (overrides[key] case final reply?) return reply;
    return switch (key) {
      'GET /posts' => FakeReply(200, {'items': list, 'total': list.length, 'limit': 20, 'offset': 0}),
      'POST /posts' => FakeReply(201, {...(_row('new', authorId: 'me')), 'title': (o.data as Map)['title'], 'body': (o.data as Map)['body']}),
      'POST /posts/p1/like' => const FakeReply(200, {'liked': true, 'likes_count': 6}),
      'DELETE /posts/p1/like' => const FakeReply(200, {'liked': false, 'likes_count': 5}),
      'DELETE /posts/p1' => const FakeReply(204),
      'POST /reports' => const FakeReply(201, {'id': 'r1'}),
      'GET /posts/p1/comments' => const FakeReply(200, {
          'items': [
            {
              'id': 'c1', 'post_id': 'p1', 'parent_id': null,
              'author': {'id': 'u9', 'display_name': 'Omar', 'role': 'trader'},
              'body': 'Top', 'status': 'published', 'created_at': '2026-10-21T10:00:00Z', 'edited_at': null,
              'can_edit': false, 'replies_count': 1, 'more_replies': false,
              'replies': [
                {
                  'id': 'c2', 'post_id': 'p1', 'parent_id': 'c1',
                  'author': {'id': 'me', 'display_name': 'Me', 'role': 'trader'},
                  'body': 'Mine', 'status': 'published', 'created_at': '2026-10-21T10:05:00Z',
                  'edited_at': null, 'can_edit': true,
                },
              ],
            },
            {
              'id': 'c3', 'post_id': 'p1', 'parent_id': null, 'author': null, 'body': null, 'status': 'deleted',
              'created_at': '2026-10-21T10:10:00Z', 'edited_at': null, 'can_edit': false,
              'replies_count': 1, 'more_replies': false,
              'replies': [
                {
                  'id': 'c4', 'post_id': 'p1', 'parent_id': 'c3',
                  'author': {'id': 'u8', 'display_name': 'Sara', 'role': 'trader'},
                  'body': 'Orphan', 'status': 'published', 'created_at': '2026-10-21T10:12:00Z',
                  'edited_at': null, 'can_edit': false,
                },
              ],
            },
          ],
          'total': 2, 'limit': 50, 'offset': 0,
        }),
      'POST /posts/p1/comments' => FakeReply(201, {
          'id': 'c9', 'post_id': 'p1', 'parent_id': (o.data as Map)['parent_id'],
          'author': {'id': 'me', 'display_name': 'Me', 'role': 'trader'},
          'body': (o.data as Map)['body'], 'status': 'published', 'created_at': '2026-10-21T11:00:00Z',
          'edited_at': null, 'can_edit': true,
        }),
      'PATCH /comments/c2' => FakeReply(200, {
          'id': 'c2', 'post_id': 'p1', 'parent_id': 'c1',
          'author': {'id': 'me', 'display_name': 'Me', 'role': 'trader'},
          'body': (o.data as Map)['body'], 'status': 'published', 'created_at': '2026-10-21T10:05:00Z',
          'edited_at': '2026-10-21T11:00:00Z', 'can_edit': true,
        }),
      'DELETE /comments/c2' => const FakeReply(204),
      _ => const FakeReply(404, {'detail': 'Not Found'}),
    };
  });
}

ApiPostsRepository _repo(FakeApiAdapter adapter) => ApiPostsRepository(fakeApiClient(adapter), currentUserId: 'me');

void main() {
  // ═══════════════════════════════════════════════════════════
  // Part A: الأدوار
  // ═══════════════════════════════════════════════════════════
  group('roles', () {
    test('backend role → UserRole: all four, unknown / missing → trader', () {
      expect(userRoleFromApi('trader'), UserRole.trader);
      expect(userRoleFromApi('analyst'), UserRole.analyst);
      expect(userRoleFromApi('expert'), UserRole.expert);
      expect(userRoleFromApi('admin'), UserRole.admin);
      expect(userRoleFromApi('moderator'), UserRole.trader);
      expect(userRoleFromApi(null), UserRole.trader);
      final user = AuthApi.userFromJson({'id': 'u1', 'email': 'a@example.com', 'role': 'analyst'});
      expect(user.role, UserRole.analyst);
      expect(AuthApi.userFromJson({'id': 'u1', 'email': 'a@example.com'}).role, UserRole.trader);
    });

    test('the saved session keeps analyst', () async {
      SharedPreferences.setMockInitialValues({});
      FlutterSecureStorage.setMockInitialValues({});
      final store = SessionStore(secureStorage: SecureStorageService(), preferences: await SharedPreferences.getInstance());
      await store.save(
        const UserModel(id: 'u1', email: 'a@example.com', role: UserRole.analyst),
        tokens: TokenPair(accessToken: 'a1', refreshToken: fakeJwt(expires: DateTime.now().add(const Duration(days: 1)))),
      );
      expect((await store.read())!.role, UserRole.analyst);
    });

    test('GET /users/me at app start updates a role changed on the web (and saves it)', () async {
      SharedPreferences.setMockInitialValues({});
      FlutterSecureStorage.setMockInitialValues({});
      final prefs = await SharedPreferences.getInstance();
      final store = SessionStore(secureStorage: SecureStorageService(), preferences: prefs);
      final api = FakeAuthApi(latency: Duration.zero);
      final account = api.addAccount('lina@example.com', 'research42', name: 'Lina');
      final auth = AuthController(sessionStore: store, authApi: () => api);
      await auth.login(email: 'lina@example.com', password: 'research42');
      expect(auth.currentUser!.role, UserRole.trader);

      // المدير غيّر الدور عالويب؛ التطبيق انفتح من جديد
      api.accounts['lina@example.com'] = (user: account.copyWith(role: UserRole.expert), password: 'research42');
      final restarted = AuthController(sessionStore: store, authApi: () => api);
      final container = ProviderContainer(overrides: [authControllerProvider.overrideWith((ref) => restarted)]);
      addTearDown(container.dispose);
      expect(await restarted.restoreSession(), isTrue);
      expect(container.read(currentUserRoleProvider), UserRole.trader, reason: 'the saved session first');
      await restarted.refreshProfile();
      expect(restarted.currentUser!.role, UserRole.expert);
      expect(container.read(currentUserRoleProvider), UserRole.expert);
      expect(jsonDecode(prefs.getString(SessionStore.userKey)!)['role'], 'expert');
    });

    for (final locale in ['en', 'ar']) {
      testWidgets('Profile identity card shows the role label for every role ($locale)', (tester) async {
        final labels = locale == 'en'
            ? {UserRole.trader: 'Trader', UserRole.analyst: 'Analyst', UserRole.expert: 'Expert', UserRole.admin: 'Admin'}
            : {UserRole.trader: 'متداول', UserRole.analyst: 'محلل', UserRole.expert: 'خبير', UserRole.admin: 'مسؤول'};
        for (final role in UserRole.values) {
          await tester.pumpWidget(const SizedBox());
          await tester.pumpWidget(await testScope(
            TestApp(
              home: Scaffold(
                body: ProfileIdentityCard(name: 'Lina', email: 'l@example.com', avatarPath: null, role: role, onTap: () {}),
              ),
            ),
            locale: locale,
          ));
          await tester.pumpAndSettle();
          expect(find.text(labels[role]!), findsOneWidget, reason: '$locale ${role.name}');
        }
      });
    }

    for (final locale in ['en', 'ar']) {
      testWidgets('post author badge: Analyst / Expert only, icon + text, spoken with the name ($locale)', (tester) async {
        final semantics = tester.ensureSemantics();
        await openPosts(tester, locale: locale, height: 3000);
        final en = locale == 'en';
        expect(find.byType(AuthorRoleBadge), findsNWidgets(2)); // Lina (Analyst) + Omar (Expert) بس
        expect(find.byIcon(Icons.insights_rounded), findsOneWidget); // Analyst
        expect(find.byIcon(Icons.verified_rounded), findsOneWidget); // Expert
        expect(find.text(en ? 'Analyst' : 'محلل'), findsOneWidget);
        expect(find.text(en ? 'Expert' : 'خبير'), findsOneWidget);
        expect(find.text(en ? 'Trader' : 'متداول'), findsNothing);
        expect(find.text(en ? 'Admin' : 'مسؤول'), findsNothing);
        expect(find.bySemanticsLabel(en ? 'Lina Haddad, Analyst' : 'Lina Haddad، محلل'), findsOneWidget);
        expect(find.bySemanticsLabel(en ? 'Omar Saleh, Expert' : 'Omar Saleh، خبير'), findsOneWidget);
        expect(find.bySemanticsLabel('Sara Mansour'), findsOneWidget); // admin: الاسم بس
        semantics.dispose();
      });
    }
  });

  // ═══════════════════════════════════════════════════════════
  // Part B: المستودع الحقيقي على fake Dio
  // ═══════════════════════════════════════════════════════════
  group('ApiPostsRepository (fake Dio)', () {
    test('feed: GET /posts?scope=all&limit&offset; invalid items dropped; offset counts them', () async {
      final adapter = _server(posts: [
        _row('p1', role: 'expert'),
        {'id': 'broken'},
        _row('p2', authorId: 'me'),
        {..._row('p3'), 'status': 'hidden'},
      ]);
      final page = await _repo(adapter).page(offset: 0);
      final request = adapter.to('/posts').single;
      expect(request.uri.queryParameters, {'scope': 'all', 'limit': '20', 'offset': '0'});
      expect(page.items.map((p) => p.id), ['p1', 'p2']);
      expect(page.items.first.authorRole, UserRole.expert);
      expect(page.items.last.isOwn, isTrue);
      expect((page.nextOffset, page.hasMore), (4, false));
    });

    test('create: POST /posts {title = first line ≤ 140, body, instrument_id, visibility}', () async {
      final adapter = _server();
      final repo = _repo(adapter);
      final long = 'x' * 150;
      final post = await repo.create(
        body: '$long\nSecond line',
        instrumentId: 'gold-uuid-from-resolver',
        visibility: PostVisibility.subscribers,
      );
      final body = adapter.to('/posts').single.data as Map;
      expect((body['title'] as String).length, 140);
      expect(body['body'], '$long\nSecond line');
      expect(body['instrument_id'], 'gold-uuid-from-resolver');
      expect(body['visibility'], 'subscribers');
      expect(body.containsKey('direction'), isFalse, reason: 'the composer has no direction control');
      expect(post.isOwn, isTrue);
      await repo.create(body: 'Plain');
      final second = adapter.requests.last.data as Map;
      expect(second.containsKey('instrument_id'), isFalse);
      expect(second['visibility'], 'public');
    });

    test('like / unlike / delete / report: routes and bodies', () async {
      final adapter = _server();
      final repo = _repo(adapter);
      expect(await repo.like('p1'), (liked: true, likesCount: 6));
      expect(await repo.unlike('p1'), (liked: false, likesCount: 5));
      await repo.delete('p1');
      await repo.delete('gone'); // 404 = انحذف أصلًا
      await repo.report('p2', ReportReason.abusive);
      expect(adapter.requests.map((r) => '${r.method} ${r.uri.path.replaceFirst('/api/v1', '')}'), [
        'POST /posts/p1/like',
        'DELETE /posts/p1/like',
        'DELETE /posts/p1',
        'DELETE /posts/gone',
        'POST /reports',
      ]);
      expect(adapter.requests.last.data, {'target_type': 'post', 'target_id': 'p2', 'reason': 'abusive or hateful'});
      // الأسباب الأربعة → نص `reason` (3–500 حرف بالـ openapi)
      for (final r in ReportReason.values) {
        expect(r.apiReason.length, inInclusiveRange(3, 500));
      }
    });

    test('comments: threads flattened (replies, a deleted parent promotes its replies), reply / edit / delete routes',
        () async {
      final adapter = _server();
      final repo = _repo(adapter);
      final page = await repo.commentsPage('p1', languageCode: 'en', offset: 0);
      expect(adapter.requests.single.uri.queryParameters, {'limit': '50', 'offset': '0'});
      expect(page.items.map((c) => (c.id, c.parentId, c.isOwn, c.canEdit)), [
        ('c1', null, false, false),
        ('c2', 'c1', true, true),
        ('c4', null, false, false),
      ]);
      expect((page.hasMore, page.nextOffset), (false, 2));
      final reply = await repo.postComment('p1', ' Thanks ', parentId: 'c1');
      expect(adapter.requests.last.data, {'body': 'Thanks', 'parent_id': 'c1'});
      expect((reply.parentId, reply.isOwn), ('c1', true));
      final edited = await repo.editComment('p1', 'c2', 'Edited');
      expect((edited.body, edited.edited), ('Edited', true));
      await repo.deleteComment('p1', 'c2');
      expect(adapter.requests.skip(1).map((r) => '${r.method} ${r.uri.path.replaceFirst('/api/v1', '')}'), [
        'POST /posts/p1/comments',
        'PATCH /comments/c2',
        'DELETE /comments/c2',
      ]);
      expect(repo.supportsRestore, isFalse);
      expect(repo.maxCommentLength, 2000);
    });
  });

  // ═══════════════════════════════════════════════════════════
  // الـ feed: صفحات، نص عادي، مقفول
  // ═══════════════════════════════════════════════════════════
  group('feed', () {
    List<Map<String, Object?>> many(int n) => [
          for (var i = 0; i < n; i++)
            fakePostRow(
              id: 'p$i',
              name: 'Writer $i',
              body: 'Post number $i',
              createdAt: kTestNow.subtract(Duration(minutes: i)),
            ),
        ];

    testWidgets('lazy list: only visible cards are built; the next page is requested once near the end',
        (tester) async {
      final repo = FakePostsRepository(clock: () => kTestNow, posts: many(45));
      final container = await openPosts(tester, repo: repo);
      expect(repo.pageOffsets, [0]);
      expect(find.byType(PostCard, skipOffstage: false).evaluate().length, lessThan(20));
      // لآخر القائمة: طلب واحد للصفحة التانية، حتى مع كذا بناء
      await tester.fling(find.byType(RefreshIndicator), const Offset(0, -20000), 5000);
      await tester.pumpAndSettle();
      await tester.fling(find.byType(RefreshIndicator), const Offset(0, -500), 1000);
      await tester.pumpAndSettle();
      expect(repo.pageOffsets.where((o) => o == 20), hasLength(1));
      expect(feedOf(container).length, greaterThanOrEqualTo(40));
      // كل الصفحات خلصت → ما في طلب زيادة
      for (var i = 0; i < 3; i++) {
        await tester.fling(find.byType(RefreshIndicator), const Offset(0, -20000), 5000);
        await tester.pumpAndSettle();
      }
      expect(repo.pageOffsets, [0, 20, 40]);
      expect(feedOf(container), hasLength(45));
      expect({for (final p in feedOf(container)) p.id}, hasLength(45), reason: 'no duplicates');
    });

    testWidgets('loadMore twice at once = one request; a failed page shows Try again (no automatic retry)',
        (tester) async {
      final repo = FakePostsRepository(clock: () => kTestNow, posts: many(25));
      final container = await openPosts(tester, repo: repo);
      final vm = container.read(postsViewModelProvider.notifier);
      repo.gate = Completer<void>();
      final a = vm.loadMore();
      final b = vm.loadMore();
      repo.gate!.complete();
      repo.gate = null;
      await Future.wait([a, b]);
      expect(repo.pageOffsets, [0, 20]);

      await tester.pumpWidget(const SizedBox());
      final failing = FakePostsRepository(clock: () => kTestNow, posts: many(25));
      final c2 = await openPosts(tester, repo: failing);
      failing.failures['page'] = const ApiException(ApiErrorKind.server, statusCode: 500);
      await c2.read(postsViewModelProvider.notifier).loadMore();
      await tester.pumpAndSettle();
      await tester.fling(find.byType(RefreshIndicator), const Offset(0, -20000), 5000);
      await tester.pumpAndSettle();
      expect(find.text('More posts could not be loaded.'), findsOneWidget);
      expect(failing.pageOffsets, [0, 20], reason: 'no automatic retry loop');
      failing.failures.clear();
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(failing.pageOffsets, [0, 20, 20]);
      expect(feedOf(c2), hasLength(25));
    });

    testWidgets('a like rebuilds only its own card: other posts keep identity, the list version is unchanged',
        (tester) async {
      final container = await openPosts(tester);
      final before = container.read(postsViewModelProvider).value!;
      await container.read(postsViewModelProvider.notifier).toggleLike('post-gold-breakout');
      final after = container.read(postsViewModelProvider).value!;
      expect(after.version, before.version);
      expect(identical(after.byId('post-eurusd-range'), before.byId('post-eurusd-range')), isTrue);
      expect(identical(after.byId('post-gold-breakout'), before.byId('post-gold-breakout')), isFalse);
    });

    test('Markdown is shown as plain text (no markup, links not clickable)', () {
      expect(
        plainPostText('## Plan\n\nWatching **64k** and `RSI`.\n- one\n> quote\n[the chart](https://x.test) ![img](y.png)\n```\ncode\n```'),
        'Plan\n\nWatching 64k and RSI.\n• one\nquote\nthe chart img\ncode',
      );
    });

    testWidgets('card: title + plain body, no Markdown marks, no link widget; long text has Read more', (tester) async {
      final long = 'Long analysis. ' * 60;
      final repo = FakePostsRepository(clock: () => kTestNow, posts: [
        fakePostRow(
          id: 'md',
          name: 'Omar',
          title: 'EUR/USD plan',
          body: 'Watching **1.0850**, see [chart](https://evil.test).',
          createdAt: kTestNow,
        ),
        fakePostRow(id: 'long', name: 'Lina', body: long, createdAt: kTestNow),
      ]);
      await openPosts(tester, repo: repo, height: 3000);
      expect(find.text('EUR/USD plan'), findsOneWidget);
      expect(find.text('Watching 1.0850, see chart.'), findsOneWidget);
      expect(find.textContaining('**'), findsNothing);
      expect(find.textContaining('https://'), findsNothing);
      expect(find.text('Read more'), findsOneWidget);
      await tester.tap(find.text('Read more'));
      await tester.pumpAndSettle();
      expect(find.text(long.trim()), findsOneWidget);
      expect(find.text('Show less'), findsOneWidget);
    });

    for (final locale in ['en', 'ar']) {
      testWidgets('locked post: lock + "For subscribers", title, author + badge, teaser; no comments, no Subscribe ($locale)',
          (tester) async {
        final en = locale == 'en';
        final repo = FakePostsRepository(clock: () => kTestNow, posts: [
          fakePostRow(
            id: 'locked',
            name: 'Omar Saleh',
            role: 'expert',
            title: 'Gold weekly plan',
            body: '${'Entry zone and targets for the week ' * 5}…',
            createdAt: kTestNow,
            comments: 7,
            locked: true,
            visibility: 'subscribers',
          ),
          fakePostRow(id: 'open', name: 'Lina', body: 'Open post', createdAt: kTestNow, comments: 1),
        ]);
        useLargeText(tester);
        await openPosts(tester, repo: repo, locale: locale, height: 3000);
        final locked = find.ancestor(of: find.text('Gold weekly plan'), matching: find.byType(PostCard));
        expect(find.descendant(of: locked, matching: find.text(en ? 'For subscribers' : 'للمشتركين')), findsOneWidget);
        expect(find.descendant(of: locked, matching: find.byIcon(Icons.lock_outline_rounded)), findsNWidgets(2));
        expect(find.descendant(of: locked, matching: find.text(en ? 'Expert' : 'خبير')), findsOneWidget);
        expect(find.descendant(of: locked, matching: find.textContaining('Entry zone')), findsOneWidget);
        expect(
          find.descendant(of: locked, matching: find.text(en ? 'Comments are for subscribers' : 'التعليقات للمشتركين')),
          findsOneWidget,
        );
        expect(find.descendant(of: locked, matching: find.byIcon(Icons.mode_comment_outlined)), findsNothing);
        expect(find.textContaining(en ? 'Subscribe' : 'الاشتراك'), findsNothing);
        expect(find.descendant(of: locked, matching: find.text(en ? 'Read more' : 'قراءة المزيد')), findsNothing);
        // غير مقفول: عادي (زر التعليقات موجود)
        final open = find.ancestor(of: find.text('Open post'), matching: find.byType(PostCard));
        expect(find.descendant(of: open, matching: find.byIcon(Icons.mode_comment_outlined)), findsOneWidget);
        expect(find.descendant(of: open, matching: find.byIcon(Icons.lock_outline_rounded)), findsNothing);
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('403 on comments = "Comments are for subscribers": no composer; posting 403 says the same',
        (tester) async {
      final repo = FakePostsRepository(clock: () => kTestNow)
        ..failures['comments'] = const ApiException(ApiErrorKind.forbidden, statusCode: 403);
      await openPosts(tester, repo: repo);
      await tester.tap(find.bySemanticsLabel('Comments · 3').first);
      await tester.pumpAndSettle();
      final sheet = find.byType(BottomSheet);
      expect(find.descendant(of: sheet, matching: find.text('Comments are for subscribers')), findsOneWidget);
      expect(find.descendant(of: sheet, matching: find.byType(TextField)), findsNothing);
      await tester.tapAt(const Offset(10, 10));
      await tester.pumpAndSettle();

      repo.failures
        ..remove('comments')
        ..['comment'] = const ApiException(ApiErrorKind.forbidden, statusCode: 403);
      await tester.tap(find.bySemanticsLabel('Comments · 3').first);
      await tester.pumpAndSettle();
      await tester.enterText(find.widgetWithText(TextField, 'Add a comment'), 'Draft stays');
      await tester.pump();
      await tester.tap(find.byTooltip('Post comment'));
      await tester.pumpAndSettle();
      expect(find.text('Comments are for subscribers'), findsOneWidget);
      expect(find.text('Draft stays'), findsOneWidget);
    });
  });

  // ═══════════════════════════════════════════════════════════
  // النشر: الأدوات الحقيقية، الأخطاء، المسودة
  // ═══════════════════════════════════════════════════════════
  group('composer', () {
    testWidgets('instrument picker offers only real instruments (none real = no picker)', (tester) async {
      await openPosts(tester, overrides: [goldReal()]);
      await openComposer(tester);
      final sheet = find.byType(BottomSheet);
      expect(find.descendant(of: sheet, matching: find.text('Instrument (optional)')), findsOneWidget);
      expect(find.descendant(of: sheet, matching: find.byType(ChoiceChip)), findsOneWidget);
      expect(find.descendant(of: sheet, matching: find.text('XAU/USD')), findsOneWidget);
      for (final simulated in ['EUR/USD', 'GBP/USD', 'USD/JPY']) {
        expect(find.descendant(of: sheet, matching: find.text(simulated)), findsNothing, reason: simulated);
      }

      await tester.pumpWidget(const SizedBox());
      await openPosts(tester, overrides: [noInstrument()]); // G1: الخادم ما بيعرض الذهب: ما في أداة
      await openComposer(tester);
      expect(find.text('Instrument (optional)'), findsNothing);
      expect(find.byType(ChoiceChip), findsNothing);
    });

    final cases = <(String, Object, String, String)>[
      ('403', const ApiException(ApiErrorKind.forbidden, statusCode: 403),
          'You can’t post from this account right now. Your text is kept.', 'لا يمكنك النشر من هذا الحساب الآن. نصّك محفوظ.'),
      ('429', const ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(minutes: 90)),
          'You’ve reached today’s post limit. Try again in 2 h.', 'بلغت حدّ المنشورات اليوم. يُرجى المحاولة مجددًا بعد 2 س.'),
      ('422', const ApiException(ApiErrorKind.validation, statusCode: 422),
          'This post can’t be shared as written. Check the text and links, then try again.',
          'لا يمكن نشر هذا المنشور كما هو. يُرجى مراجعة النص والروابط ثم المحاولة مجددًا.'),
      ('offline', const ApiException(ApiErrorKind.network), 'You’re offline. Your post was not sent.',
          'أنت غير متصل. لم يُرسَل منشورك.'),
    ];
    for (final (name, error, en, ar) in cases) {
      for (final locale in ['en', 'ar']) {
        testWidgets('create $name: one clear message, the draft is kept ($locale)', (tester) async {
          final repo = FakePostsRepository(clock: () => kTestNow)..failures['create'] = error;
          final container = await openPosts(tester, repo: repo, locale: locale);
          await tester.tap(find.byType(FloatingActionButton));
          await tester.pumpAndSettle();
          await tester.enterText(sheetField, 'My draft');
          await tester.pump();
          final button = find.descendant(of: find.byType(BottomSheet), matching: find.byType(FilledButton));
          await tester.ensureVisible(button);
          await tester.tap(button);
          await tester.pumpAndSettle();
          expect(find.text(locale == 'en' ? en : ar), findsOneWidget);
          expect(tester.widget<TextField>(sheetField).controller!.text, 'My draft');
          expect(find.byType(BottomSheet), findsOneWidget);
          expect(feedOf(container), hasLength(5));
        });
      }
    }

    test('error texts: 404 / like 403 / Retry-After units, EN + AR', () {
      final en = l10nFor('en');
      final ar = l10nFor('ar');
      const gone = ApiException(ApiErrorKind.notFound, statusCode: 404);
      expect(postErrorText(en, gone), 'This post no longer exists.');
      expect(postErrorText(ar, gone), 'لم يعد هذا المنشور موجودًا.');
      const forbidden = ApiException(ApiErrorKind.forbidden, statusCode: 403);
      expect(postErrorText(en, forbidden), 'You can’t do that with this post.');
      expect(postErrorText(en, const PostsOfflineException()), 'You’re offline. Try again when you’re connected.');
      expect(waitText(en, const Duration(seconds: 42)), '42 s');
      expect(waitText(en, const Duration(seconds: 61)), '2 min');
      expect(waitText(ar, const Duration(hours: 3)), '3 س');
      const limitNoTime = ApiException(ApiErrorKind.rateLimited, statusCode: 429);
      expect(postErrorText(en, limitNoTime, creating: true), 'You’ve reached today’s post limit. Try again later.');
      expect(postErrorText(en, limitNoTime), 'Too many requests. Wait a moment and try again.');
    });
  });

  // ═══════════════════════════════════════════════════════════
  // التعليقات والحذف المأجّل
  // ═══════════════════════════════════════════════════════════
  group('comments + deletes', () {
    testWidgets('post comments: create, reply, edit, delete with deferred Undo (DELETE only when the snackbar closes)',
        (tester) async {
      final repo = FakePostsRepository(clock: () => kTestNow);
      final container = await openPosts(tester, repo: repo);
      await tester.tap(find.bySemanticsLabel('Comments · 3').first);
      await tester.pumpAndSettle();
      final field = find.widgetWithText(TextField, 'Add a comment');
      await tester.enterText(field, 'Mine');
      await tester.pump();
      await tester.tap(find.byTooltip('Post comment'));
      await tester.pumpAndSettle();
      expect(find.text('Mine'), findsOneWidget);
      expect(feedOf(container).first.commentsCount, 4);

      // رد على أول تعليق
      await tester.tap(find.text('Reply').first);
      await tester.pumpAndSettle();
      expect(find.textContaining('Replying to'), findsOneWidget);
      await tester.enterText(find.byType(TextField).last, 'A reply');
      await tester.pump();
      await tester.tap(find.byTooltip('Post comment'));
      await tester.pumpAndSettle();
      expect(find.text('A reply'), findsOneWidget);
      expect(feedOf(container).first.commentsCount, 5);

      // تعديل تعليقك
      await tester.tap(find.text('Edit').first);
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField).last, 'Mine, edited');
      await tester.pump();
      await tester.tap(find.byTooltip('Save changes'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Mine, edited'), findsOneWidget);

      // حذف + Undo: ما بينبعت شي
      await tester.tap(find.byTooltip('Delete comment').first);
      await tester.pumpAndSettle();
      expect(feedOf(container).first.commentsCount, 4);
      await tester.tap(find.text('Undo'));
      await tester.pumpAndSettle();
      expect(repo.deletedComments, isEmpty);
      expect(feedOf(container).first.commentsCount, 5);

      // حذف وسكّرت الـ snackbar → DELETE
      await tester.tap(find.byTooltip('Delete comment').first);
      await tester.pumpAndSettle();
      ScaffoldMessenger.of(tester.element(field)).hideCurrentSnackBar();
      await tester.pumpAndSettle();
      expect(repo.deletedComments, hasLength(1));
    });

    testWidgets('own post: a failed DELETE brings it back with a message', (tester) async {
      final repo = FakePostsRepository(clock: () => kTestNow, posts: [
        fakePostRow(id: 'mine', name: 'Me', authorId: 'test-user', body: 'Mine', createdAt: kTestNow),
      ])..failures['delete'] = const ApiException(ApiErrorKind.server, statusCode: 500, message: 'Server error');
      await openPosts(tester, repo: repo);
      await tester.tap(find.byTooltip('Post options'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Delete post'));
      await tester.pumpAndSettle();
      expect(find.text('Mine'), findsNothing);
      ScaffoldMessenger.of(tester.element(find.byType(CommunityScreen))).hideCurrentSnackBar();
      await tester.pumpAndSettle();
      expect(find.text('Mine'), findsOneWidget);
      expect(find.text('Server error'), findsOneWidget);
    });

    testWidgets('app to background sends pending post deletes at once', (tester) async {
      final repo = FakePostsRepository(clock: () => kTestNow, posts: [
        fakePostRow(id: 'mine', name: 'Me', authorId: 'test-user', body: 'Mine', createdAt: kTestNow),
      ]);
      final container = await openPosts(tester, repo: repo);
      container.read(postsViewModelProvider.notifier).remove('mine');
      expect(repo.deletedPosts, isEmpty);
      await container.read(postsViewModelProvider.notifier).commitPendingRemovals();
      expect(repo.deletedPosts, ['mine']);
    });

    testWidgets('offline: report and delete say they need a connection', (tester) async {
      final repo = FakePostsRepository(clock: () => kTestNow, posts: [
        fakePostRow(id: 'mine', name: 'Me', authorId: 'test-user', body: 'Mine', createdAt: kTestNow),
      ]);
      final container = await openPosts(tester, repo: repo);
      container.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
      await tester.pump();
      await tester.tap(find.byTooltip('Post options'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Delete post'));
      await tester.pumpAndSettle();
      expect(find.text('You’re offline. Try again when you’re connected.'), findsOneWidget);
      expect(find.text('Mine'), findsOneWidget);
    });
  });

  // ═══════════════════════════════════════════════════════════
  // التنظيف: ما في محاكاة منشورات / تعليقات بـ lib/
  // ═══════════════════════════════════════════════════════════
  test('nothing in lib/ references SimulatedPostsRepository or a simulated CommentsSource', () {
    final offenders = <String>[];
    for (final file in Directory('lib').listSync(recursive: true).whereType<File>()) {
      if (!file.path.endsWith('.dart')) continue;
      final text = file.readAsStringSync();
      if (text.contains('SimulatedPostsRepository')) offenders.add('${file.path}: SimulatedPostsRepository');
      final simulatedSource = RegExp(r'class\s+(Simulated|Fake|Mock)\w*\s[^{]*(CommentsSource|PostsRepository|NewsRepository)');
      if (simulatedSource.hasMatch(text)) offenders.add('${file.path}: simulated comments source');
      if (text.contains('ApiFeature.posts')) offenders.add('${file.path}: reads ApiFeature.posts');
    }
    expect(offenders, isEmpty);
    // الواجهة نفسها لسّا موجودة (الأخبار والمنشورات بينفّذوها)
    expect(ThreadedCommentsSource, isNotNull);
  });
}
