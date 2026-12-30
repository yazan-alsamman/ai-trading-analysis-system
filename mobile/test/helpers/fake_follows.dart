// Prompt 11: خادم متابعة وملفات عامة بالذاكرة (للاختبارات بس؛ بلا محاكاة بـ lib/).
// كل شي بيمرق بالـ parsers الحقيقية (`publicProfileFromJson`, `parseFollowPage`,
// `followStatusFromJson`, `parsePostsPage`) بشكل الخادم بالزبط، وبنفس قواعده:
// متابعة حالك أو متداول = 400، حساب مش موجود = 404، المتابعة idempotent.

import 'dart:async';

import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/community/data/posts_repository.dart';
import 'package:trading_app/features/follows/data/follows_repository.dart';
import 'package:trading_app/features/follows/models/follow_models.dart';

import 'fake_posts_repository.dart';

/// شخص بالخادم الوهمي
final class FakeFollowUser {
  const FakeFollowUser({required this.id, required this.name, this.role = 'analyst', this.posts = 0});

  final String id;
  final String name;
  final String role;
  final int posts;
}

const kFakeMeId = 'test-user';

class FakeFollowsRepository implements FollowsRepository {
  FakeFollowsRepository({
    this.meId = kFakeMeId,
    List<FakeFollowUser>? users,
    Set<String>? following,
    List<String>? followers,
    this.pageSize = 30,
    this.postsPageSize = 20,
    Map<String, int>? followerCounts,
  }) {
    for (final u in users ?? defaultUsers) {
      _users[u.id] = u;
    }
    _users.putIfAbsent(meId, () => FakeFollowUser(id: meId, name: 'Test User', role: 'trader'));
    _following.addAll(following ?? const {});
    _followers.addAll(followers ?? const []);
    _followerCounts.addAll(followerCounts ?? const {});
  }

  static const defaultUsers = [
    FakeFollowUser(id: 'analyst-1', name: 'Lina Haddad', role: 'analyst', posts: 2),
    FakeFollowUser(id: 'expert-1', name: 'Omar Saleh', role: 'expert', posts: 1),
    FakeFollowUser(id: 'trader-1', name: 'Rami Khoury', role: 'trader'),
  ];

  final String meId;
  final int pageSize;
  final int postsPageSize;
  final Map<String, FakeFollowUser> _users = {};

  /// يلي إنت بتتابعهم (الأحدث آخر)
  final List<String> _following = [];

  /// يلي بيتابعوك (معرّفات)
  final List<String> _followers = [];

  /// عدد متابعين كل شخص غيرك (بدون متابعتك)
  final Map<String, int> _followerCounts = {};

  // ── سجلّ الطلبات للاختبارات ──
  final profileCalls = <String>[];
  final followCalls = <String>[];
  final unfollowCalls = <String>[];
  final listCalls = <(FollowListKind, int)>[];
  final authorPostsCalls = <(String, int)>[];

  /// كل طلب بيستنّى هالـ gate إذا موجود (سباقات / حالة متفائلة)
  Completer<void>? gate;

  /// خطأ للعملية التالية بهالاسم (`profile`, `follow`, `unfollow`, `list`, `authorPosts`)
  final failures = <String, Object>{};

  Future<void> _pass(String op) async {
    if (gate case final g?) await g.future;
    final failure = failures[op];
    if (failure != null) throw failure;
  }

  bool isFollowing(String id) => _following.contains(id);

  static const _since = '2026-12-20T10:00:00Z';

  int _followersOf(String id) =>
      id == meId ? _followers.length : (_followerCounts[id] ?? 0) + (_following.contains(id) ? 1 : 0);

  static ApiException _status(int status, String message) => ApiException(
        status == 404 ? ApiErrorKind.notFound : ApiErrorKind.validation,
        statusCode: status,
        message: message,
      );

  FakeFollowUser _known(String id) => _users[id] ?? (throw _status(404, 'User not found'));

  Map<String, Object?> _author(FakeFollowUser u) => {'id': u.id, 'display_name': u.name, 'role': u.role};

  List<Map<String, Object?>> _postRows(FakeFollowUser u) => [
        for (var i = 0; i < u.posts; i++)
          fakePostRow(
            id: '${u.id}-post-$i',
            name: u.name,
            role: u.role,
            authorId: u.id,
            body: 'Post $i by ${u.name}',
            createdAt: DateTime.utc(2026, 12, 28, 10).subtract(Duration(hours: i)),
          ),
      ];

  @override
  Future<PublicProfile> profile(String userId) async {
    profileCalls.add(userId);
    await _pass('profile');
    final u = _known(userId);
    final rows = _postRows(u);
    return publicProfileFromJson({
      'id': u.id,
      'display_name': u.name,
      'role': u.role,
      'member_since': '2026-09-01T10:00:00Z',
      'posts_count': rows.length,
      'followers_count': _followersOf(u.id),
      'following_count': u.id == meId ? _following.length : 0,
      'followable': (u.role == 'analyst' || u.role == 'expert') && u.id != meId,
      'is_following': _following.contains(u.id),
      'recent_posts': rows.take(5).toList(),
      'public_strategies': const [],
    }, meId: meId)!;
  }

  void _checkFollowable(String userId) {
    final u = _known(userId);
    if (userId == meId) throw _status(400, 'You cannot follow yourself');
    if (u.role != 'analyst' && u.role != 'expert') throw _status(400, 'Only analysts and experts can be followed');
  }

  @override
  Future<FollowStatus> follow(String userId) async {
    followCalls.add(userId);
    await _pass('follow');
    _checkFollowable(userId);
    if (!_following.contains(userId)) _following.add(userId);
    return followStatusFromJson({'following': true, 'followers_count': _followersOf(userId)});
  }

  @override
  Future<FollowStatus> unfollow(String userId) async {
    unfollowCalls.add(userId);
    await _pass('unfollow');
    _known(userId);
    _following.remove(userId);
    return followStatusFromJson({'following': false, 'followers_count': _followersOf(userId)});
  }

  @override
  Future<FollowPage> list(FollowListKind kind, {required int offset}) async {
    listCalls.add((kind, offset));
    await _pass('list');
    final ids = kind == FollowListKind.following ? _following.reversed.toList() : _followers;
    final rows = [
      for (final id in ids.skip(offset).take(pageSize))
        {'user': _author(_users[id] ?? FakeFollowUser(id: id, name: 'User $id', role: 'trader')), 'since': _since},
    ];
    return parseFollowPage(
      {'items': rows, 'total': ids.length, 'limit': pageSize, 'offset': offset},
      requestedOffset: offset,
    );
  }

  @override
  Future<PostsPage> authorPosts(String userId, {required int offset}) async {
    authorPostsCalls.add((userId, offset));
    await _pass('authorPosts');
    final rows = _users[userId] == null ? const <Map<String, Object?>>[] : _postRows(_users[userId]!);
    return parsePostsPage(
      {'items': rows.skip(offset).take(postsPageSize).toList(), 'total': rows.length, 'limit': postsPageSize, 'offset': offset},
      requestedOffset: offset,
      meId: meId,
    );
  }
}
