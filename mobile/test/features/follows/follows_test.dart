// Prompt 11: المتابعة + الملفات العامة + نطاق الـ feed.
// - المستودع على Dio وهمي: المسارات، القراءة، وكل رمز خطأ (400 / 401 / 403 / 404 /
//   409 / 422 / 429 / 503 / بلا اتصال).
// - الحالة المتفائلة مع الرجوع، والقائمتين بصفحات.
// - الشاشات: الملف العام (محلل / خبير / متداول / ملفك / 404 / 503 / بلا اتصال)،
//   "أتابعهم" / "يتابعونني"، عدّادات حسابي، و"الكل" / "من أتابعهم" بالـ feed (EN + AR).

import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/community/data/posts_repository.dart';
import 'package:trading_app/features/community/models/post.dart';
import 'package:trading_app/features/community/view_models/posts_view_model.dart';
import 'package:trading_app/features/community/views/community_screen.dart';
import 'package:trading_app/features/follows/data/follows_repository.dart';
import 'package:trading_app/features/follows/models/follow_models.dart';
import 'package:trading_app/features/follows/models/follows_failure.dart';
import 'package:trading_app/features/follows/view_models/follows_view_models.dart';
import 'package:trading_app/features/follows/views/follow_list_screen.dart';
import 'package:trading_app/features/follows/views/public_profile_screen.dart';
import 'package:trading_app/features/follows/widgets/follows_failure_view.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/models/user_model.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_follows.dart';
import '../../helpers/fake_posts_repository.dart';
import '../../helpers/test_app.dart';

final _en = AppLocalizations(const Locale('en'));

class _Online extends NetworkStatusViewModel {
  @override
  NetworkStatus build() => NetworkStatus.online;
}

class _Offline extends NetworkStatusViewModel {
  @override
  NetworkStatus build() => NetworkStatus.offline;
}

/// خادم وهمي: [replies] لكل "METHOD path" (آخر جزء من المسار)
FakeApiAdapter _server(Map<String, FakeReply> replies) => FakeApiAdapter((options) {
      for (final entry in replies.entries) {
        final [method, path] = entry.key.split(' ');
        if (options.method == method && options.uri.path.endsWith(path)) return entry.value;
      }
      return const FakeReply(404, {'detail': 'Not Found'});
    });

ApiFollowsRepository _repo(FakeApiAdapter adapter, {int pageSize = 30}) =>
    ApiFollowsRepository(fakeApiClient(adapter), currentUserId: 'me', pageSize: pageSize);

Map<String, Object?> _profileJson({String role = 'analyst', bool following = false, int followers = 8}) => {
      'id': 'u1',
      'display_name': 'Lina Analyst',
      'role': role,
      'member_since': '2026-09-01T10:00:00Z',
      'posts_count': 14,
      'followers_count': followers,
      'following_count': 2,
      'followable': role != 'trader',
      'is_following': following,
      'recent_posts': [
        fakePostRow(id: 'p1', name: 'Lina Analyst', authorId: 'u1', body: 'Hello', createdAt: DateTime.utc(2026, 12, 1)),
      ],
      'public_strategies': const [],
    };

Future<FollowsFailure> _failureOf(Future<Object?> Function() call) async {
  try {
    await call();
  } catch (e) {
    return followsFailureFrom(e);
  }
  fail('expected an error');
}

Future<ProviderContainer> _open(
  WidgetTester tester,
  String route, {
  FakeFollowsRepository? follows,
  FakePostsRepository? posts,
  String locale = 'en',
  List<Override> overrides = const [],
}) async {
  usePhoneSize(tester);
  await tester.pumpWidget(await testScope(
    TestApp(initialRoute: route),
    locale: locale,
    overrides: [
      followsRepositoryProvider.overrideWithValue(follows ?? FakeFollowsRepository()),
      if (posts != null) postsRepositoryProvider.overrideWithValue(posts),
      ...overrides,
    ],
  ));
  await settleMocks(tester);
  return ProviderScope.containerOf(tester.element(find.byType(Navigator).first));
}

Finder _button(String label) =>
    find.ancestor(of: find.text(label), matching: find.byWidgetPredicate((w) => w is ButtonStyleButton)).first;

void main() {
  // ═══════════════════════════════════════════════════════════
  group('ApiFollowsRepository (fake Dio)', () {
    test('profile: GET /users/{id}/profile → PublicProfile (+ recent posts, own posts marked)', () async {
      final adapter = _server({'GET /users/u1/profile': FakeReply(200, _profileJson(following: true))});
      final p = await _repo(adapter).profile('u1');
      expect(p.displayName, 'Lina Analyst');
      expect(p.role, UserRole.analyst);
      expect(p.memberSince, DateTime.utc(2026, 9, 1, 10));
      expect((p.postsCount, p.followersCount, p.followingCount), (14, 8, 2));
      expect((p.followable, p.isFollowing), (true, true));
      expect(p.recentPosts.single.id, 'p1');
    });

    test('follow / unfollow: POST / DELETE /users/{id}/follow → FollowState', () async {
      final adapter = _server({
        'POST /users/u1/follow': const FakeReply(200, {'following': true, 'followers_count': 9}),
        'DELETE /users/u1/follow': const FakeReply(200, {'following': false, 'followers_count': 8}),
      });
      final repo = _repo(adapter);
      expect(await repo.follow('u1'), const FollowStatus(following: true, followersCount: 9));
      expect(await repo.unfollow('u1'), const FollowStatus(following: false, followersCount: 8));
      expect(adapter.requests.map((r) => r.method), ['POST', 'DELETE']);
    });

    test('an unreadable FollowState is a server error (no silent success)', () async {
      final adapter = _server({'POST /users/u1/follow': const FakeReply(200, {'following': true})});
      final failure = await _failureOf(() => _repo(adapter).follow('u1'));
      expect(failure.kind, FollowsFailureKind.generic);
    });

    test('every error code maps to a kind and a message', () async {
      Future<FollowsFailure> withReply(FakeReply reply) =>
          _failureOf(() => _repo(_server({'POST /users/u1/follow': reply})).follow('u1'));

      final cases = <FakeReply, (FollowsFailureKind, String)>{
        const FakeReply(400, {'detail': 'You cannot follow yourself'}):
            (FollowsFailureKind.notFollowable, _en.followErrNotFollowable),
        const FakeReply(401, {'detail': 'Not authenticated'}): (FollowsFailureKind.sessionEnded, _en.followErrSession),
        const FakeReply(403, {'detail': 'Forbidden'}): (FollowsFailureKind.forbidden, _en.followErrForbidden),
        const FakeReply(404, {'detail': 'User not found'}): (FollowsFailureKind.notFound, _en.followErrNotFound),
        const FakeReply(409, {'detail': 'Already changing'}): (FollowsFailureKind.rejected, 'Already changing'),
        const FakeReply(422, {
          'detail': {'code': 'quota_exceeded', 'message': 'x'},
        }): (FollowsFailureKind.rejected, _en.apiErrQuotaExceeded),
        const FakeReply(429, {'detail': 'Slow down'}, {'Retry-After': '30'}):
            (FollowsFailureKind.rateLimited, _en.apiErrRateLimitedIn(30)),
        const FakeReply(503, {'detail': 'Feature disabled'}): (FollowsFailureKind.unavailable, _en.followUnavailableBody),
        FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'offline')):
            (FollowsFailureKind.offline, _en.followErrOffline),
      };
      for (final MapEntry(key: reply, value: (kind, text)) in cases.entries) {
        final failure = await withReply(reply);
        expect(failure.kind, kind, reason: 'status ${reply.status}');
        expect(followsFailureText(_en, failure), text, reason: 'status ${reply.status}');
      }
    });

    test('lists: GET /me/following|followers?limit&offset → pages (bad rows dropped, offset counts them)', () async {
      Map<String, Object?> row(String id) => {
            'user': {'id': id, 'display_name': 'User $id', 'role': 'expert'},
            'since': '2026-12-20T10:00:00Z',
          };
      final adapter = _server({
        'GET /me/following': FakeReply(200, {
          'items': [row('a'), {'user': {}}, row('b')],
          'total': 5,
          'limit': 3,
          'offset': 0,
        }),
        'GET /me/followers': const FakeReply(200, {'items': [], 'total': 0, 'limit': 3, 'offset': 0}),
      });
      final repo = _repo(adapter, pageSize: 3);
      final page = await repo.list(FollowListKind.following, offset: 0);
      expect(adapter.to('/me/following').single.uri.queryParameters, {'limit': '3', 'offset': '0'});
      expect(page.items.map((e) => e.userId), ['a', 'b']);
      expect(page.items.first.role, UserRole.expert);
      expect((page.nextOffset, page.hasMore, page.total), (3, true, 5));
      final empty = await repo.list(FollowListKind.followers, offset: 0);
      expect(empty.items, isEmpty);
      expect(empty.hasMore, isFalse);
    });

    test('author posts: GET /posts?scope=all&author_id=', () async {
      final adapter = _server({
        'GET /posts': FakeReply(200, {
          'items': [fakePostRow(id: 'p1', name: 'Lina', authorId: 'u1', body: 'Hi', createdAt: DateTime.utc(2026))],
          'total': 1,
          'limit': 20,
          'offset': 0,
        }),
      });
      final page = await _repo(adapter).authorPosts('u1', offset: 0);
      expect(adapter.to('/posts').single.uri.queryParameters, {'scope': 'all', 'author_id': 'u1', 'limit': '20', 'offset': '0'});
      expect(page.items.single.id, 'p1');
    });

    test('feed scope: GET /posts?scope=following', () async {
      final adapter = _server({'GET /posts': const FakeReply(200, {'items': [], 'total': 0, 'limit': 20, 'offset': 0})});
      await ApiPostsRepository(fakeApiClient(adapter)).page(offset: 0, scope: PostsScope.following);
      expect(adapter.to('/posts').single.uri.queryParameters['scope'], 'following');
    });
  });

  // ═══════════════════════════════════════════════════════════
  group('follow state (optimistic)', () {
    ProviderContainer container(FakeFollowsRepository repo, {NetworkStatus network = NetworkStatus.online}) {
      final c = ProviderContainer(overrides: [
        followsRepositoryProvider.overrideWithValue(repo),
        networkStatusProvider.overrideWith(network == NetworkStatus.offline ? _Offline.new : _Online.new),
      ]);
      addTearDown(c.dispose);
      return c;
    }

    const base = FollowStatus(following: false, followersCount: 4);

    test('follow shows at once, then the server value', () async {
      final repo = FakeFollowsRepository(followerCounts: {'analyst-1': 4})..gate = Completer<void>();
      final c = container(repo);
      final done = c.read(followStatesProvider.notifier).toggle('analyst-1', base);
      expect(c.read(followStatesProvider)['analyst-1'], const FollowStatus(following: true, followersCount: 5));
      // ضغطة تانية والطلب ماشي: بتنتجاهل
      expect(await c.read(followStatesProvider.notifier).toggle('analyst-1', base), isFalse);
      repo.gate!.complete();
      expect(await done, isTrue);
      expect(c.read(followStatesProvider)['analyst-1'], const FollowStatus(following: true, followersCount: 5));
      expect(repo.followCalls, ['analyst-1']);
    });

    test('a failure rolls back to the previous state and reaches the caller (400)', () async {
      final repo = FakeFollowsRepository();
      final c = container(repo);
      await expectLater(c.read(followStatesProvider.notifier).toggle('trader-1', base), throwsA(isA<ApiException>()));
      expect(c.read(followStatesProvider).containsKey('trader-1'), isFalse);

      // متابَع قبل → فشل الإلغاء بيرجّع "متابَع"
      await c.read(followStatesProvider.notifier).toggle('analyst-1', base);
      repo.failures['unfollow'] = const ApiException(ApiErrorKind.server, statusCode: 503);
      final following = c.read(followStatesProvider)['analyst-1']!;
      await expectLater(c.read(followStatesProvider.notifier).toggle('analyst-1', following), throwsA(isA<ApiException>()));
      expect(c.read(followStatesProvider)['analyst-1'], following);
    });

    test('offline: nothing is sent', () async {
      final repo = FakeFollowsRepository();
      final c = container(repo, network: NetworkStatus.offline);
      await expectLater(c.read(followStatesProvider.notifier).toggle('analyst-1', base), throwsA(isA<ApiException>()));
      expect(repo.followCalls, isEmpty);
      expect(c.read(followStatesProvider), isEmpty);
    });

    test('lists page: next offset, no duplicates, a failed page keeps the items', () async {
      final repo = FakeFollowsRepository(
        pageSize: 2,
        followers: ['analyst-1', 'expert-1', 'trader-1'],
      );
      final c = container(repo);
      final sub = c.listen(followListProvider(FollowListKind.followers), (_, __) {});
      addTearDown(sub.close);
      final first = await c.read(followListProvider(FollowListKind.followers).future);
      expect((first.items.length, first.hasMore, first.nextOffset), (2, true, 2));

      repo.failures['list'] = const ApiException(ApiErrorKind.network);
      await c.read(followListProvider(FollowListKind.followers).notifier).loadMore();
      var state = c.read(followListProvider(FollowListKind.followers)).value!;
      expect((state.items.length, state.loadMoreFailed), (2, true));

      repo.failures.remove('list');
      await c.read(followListProvider(FollowListKind.followers).notifier).loadMore();
      state = c.read(followListProvider(FollowListKind.followers)).value!;
      expect(state.items.map((e) => e.userId), ['analyst-1', 'expert-1', 'trader-1']);
      expect((state.hasMore, state.loadMoreFailed), (false, false));
      expect(repo.listCalls.map((c) => c.$2), [0, 2, 2]);
    });
  });

  // ═══════════════════════════════════════════════════════════
  group('Public profile screen', () {
    testWidgets('analyst: follow is optimistic; unfollow asks first', (tester) async {
      final repo = FakeFollowsRepository(followerCounts: {'analyst-1': 11});
      await _open(tester, '/community/users/analyst-1', follows: repo);
      expect(find.text('Lina Haddad'), findsWidgets);
      expect(find.text('Joined Sep 1, 2026'), findsOneWidget);
      expect(find.text('11'), findsOneWidget);
      expect(find.text('Post 0 by Lina Haddad'), findsOneWidget);
      expect(find.text('View expert plans'), findsNothing);

      await tester.tap(_button('Follow'));
      await tester.pumpAndSettle();
      expect(find.text('Following'), findsOneWidget);
      expect(find.text('12'), findsOneWidget);
      expect(repo.isFollowing('analyst-1'), isTrue);

      await tester.tap(_button('Following'));
      await tester.pumpAndSettle();
      expect(find.text('Unfollow?'), findsOneWidget);
      await tester.tap(find.text('Keep following'));
      await tester.pumpAndSettle();
      expect(repo.unfollowCalls, isEmpty);

      await tester.tap(_button('Following'));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(TextButton, 'Unfollow'));
      await tester.pumpAndSettle();
      expect(find.text('Follow'), findsOneWidget);
      expect(find.text('11'), findsOneWidget);
      expect(repo.unfollowCalls, ['analyst-1']);
    });

    testWidgets('a failed follow rolls back and shows the reason', (tester) async {
      final repo = FakeFollowsRepository()
        ..failures['follow'] = const ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(seconds: 20));
      await _open(tester, '/community/users/analyst-1', follows: repo);
      await tester.tap(_button('Follow'));
      await tester.pumpAndSettle();
      expect(find.text(_en.apiErrRateLimitedIn(20)), findsOneWidget);
      expect(find.text('Follow'), findsOneWidget);
      expect(find.text('Following'), findsNothing);
    });

    testWidgets('expert: follow + a light link to the plans (no subscribe here)', (tester) async {
      await _open(tester, '/community/users/expert-1');
      expect(find.text('Follow'), findsOneWidget);
      expect(find.text('View expert plans'), findsOneWidget);
      expect(find.textContaining('Subscribe'), findsNothing);
    });

    testWidgets('trader: no follow button (the server answers 400)', (tester) async {
      await _open(tester, '/community/users/trader-1');
      expect(find.text('Rami Khoury'), findsOneWidget);
      expect(find.text('Follow'), findsNothing);
      expect(find.text(_en.postsEmptyTitle), findsOneWidget);
    });

    testWidgets('own profile: a note and no follow button', (tester) async {
      await _open(tester, '/community/users/$kFakeMeId');
      expect(find.text(_en.followOwnNote), findsOneWidget);
      expect(find.text('Follow'), findsNothing);
    });

    testWidgets('404: "Profile not available"', (tester) async {
      await _open(tester, '/community/users/nobody');
      expect(find.text(_en.followProfileGoneTitle), findsOneWidget);
    });

    testWidgets('503 is a calm "paused" state', (tester) async {
      final paused = FakeFollowsRepository()
        ..failures['profile'] = const ApiException(ApiErrorKind.server, statusCode: 503);
      await _open(tester, '/community/users/analyst-1', follows: paused);
      expect(find.text(_en.followUnavailableTitle), findsOneWidget);
    });

    testWidgets('offline: calm state, Try again loads', (tester) async {
      final offline = FakeFollowsRepository()..failures['profile'] = const ApiException(ApiErrorKind.network);
      await _open(tester, '/community/users/analyst-1', follows: offline);
      expect(find.text(_en.followOfflineBody), findsOneWidget);
      offline.failures.remove('profile');
      await tester.tap(find.text(_en.tryAgain));
      await tester.pumpAndSettle();
      expect(find.text('Lina Haddad'), findsWidgets);
    });

    testWidgets('Arabic: «متابعة» → «تتم المتابعة», Western digits', (tester) async {
      await _open(tester, '/community/users/analyst-1', locale: 'ar',
          follows: FakeFollowsRepository(followerCounts: {'analyst-1': 1234}));
      expect(find.text('متابعة'), findsOneWidget);
      expect(find.text('1,234'), findsOneWidget);
      expect(find.textContaining('اشتراك'), findsNothing);
      await tester.tap(_button('متابعة'));
      await tester.pumpAndSettle();
      expect(find.text('تتم المتابعة'), findsOneWidget);
      expect(find.text('1,235'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('a post author opens the public profile', (tester) async {
      final posts = FakePostsRepository(posts: [
        fakePostRow(id: 'p1', name: 'Lina Haddad', role: 'analyst', authorId: 'analyst-1', body: 'Gold note',
            createdAt: kTestNow.subtract(const Duration(hours: 1))),
      ]);
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: '/community'),
        overrides: [postsRepositoryProvider.overrideWithValue(posts)],
      ));
      await settleMocks(tester);
      await tester.tap(find.text('Posts'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Lina Haddad').first);
      await tester.pumpAndSettle();
      expect(find.byType(PublicProfileScreen), findsOneWidget);
    });
  });

  // ═══════════════════════════════════════════════════════════
  group('Lists and Profile tab', () {
    testWidgets('Profile tab: «Following N» and «Followers N» open the lists', (tester) async {
      final repo = FakeFollowsRepository(following: {'analyst-1', 'expert-1'}, followers: ['trader-1']);
      await _open(tester, '/profile', follows: repo);
      expect(find.bySemanticsLabel('Following: 2'), findsOneWidget);
      expect(find.bySemanticsLabel('Followers: 1'), findsOneWidget);

      await tester.tap(find.bySemanticsLabel('Following: 2'));
      await tester.pumpAndSettle();
      expect(find.byType(FollowListScreen), findsOneWidget);
      expect(find.text('Omar Saleh'), findsOneWidget);
      expect(find.text('Lina Haddad'), findsOneWidget);

      await tester.tap(find.text('Omar Saleh'));
      await tester.pumpAndSettle();
      expect(find.byType(PublicProfileScreen), findsOneWidget);
      expect(find.text('Following'), findsWidgets);
    });

    testWidgets('lists: empty states', (tester) async {
      await _open(tester, '/profile/follows/followers');
      expect(find.text(_en.followFollowersEmptyTitle), findsOneWidget);
    });

    testWidgets('lists: paging near the end', (tester) async {
      final many = [
        for (var i = 0; i < 12; i++) FakeFollowUser(id: 'u$i', name: 'Person $i', role: 'trader'),
      ];
      final repo = FakeFollowsRepository(users: many, followers: [for (final u in many) u.id], pageSize: 5);
      await _open(tester, '/profile/follows/followers', follows: repo);
      await tester.drag(find.byType(ListView), const Offset(0, -2000));
      await tester.pumpAndSettle();
      await tester.drag(find.byType(ListView), const Offset(0, -2000));
      await tester.pumpAndSettle();
      expect(repo.listCalls.map((c) => c.$2), [0, 5, 10]);
      expect(find.text('Person 11'), findsOneWidget);
    });
  });

  // ═══════════════════════════════════════════════════════════
  group('Feed scope', () {
    testWidgets('All / Following switches scope; empty Following offers "Show all posts"', (tester) async {
      final posts = FakePostsRepository(clock: () => kTestNow);
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(
        const TestApp(home: CommunityScreen()),
        overrides: [postsRepositoryProvider.overrideWithValue(posts)],
      ));
      await settleMocks(tester);
      await tester.tap(find.text('Posts'));
      await tester.pumpAndSettle();
      expect(posts.pageScopes.last, PostsScope.all);

      await tester.tap(find.text('Following'));
      await tester.pumpAndSettle();
      expect(posts.pageScopes.last, PostsScope.following);
      expect(find.text(_en.postsFollowingEmptyTitle), findsOneWidget);

      posts.followedAuthors.add('author-post-gold-breakout');
      await tester.tap(find.text('All'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Following'));
      await tester.pumpAndSettle();
      final c = ProviderScope.containerOf(tester.element(find.byType(CommunityScreen)));
      expect(c.read(postsViewModelProvider).value!.items.map((p) => p.id), ['post-gold-breakout']);

      posts.followedAuthors.clear();
      await tester.tap(find.text('All'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Following'));
      await tester.pumpAndSettle();
      await tester.tap(find.text(_en.postsShowAll));
      await tester.pumpAndSettle();
      expect(c.read(postsScopeProvider), PostsScope.all);
      expect(c.read(postsViewModelProvider).value!.items.length, 5);
    });
  });
}
