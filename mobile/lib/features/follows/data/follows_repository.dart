import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../../../models/user_model.dart';
import '../../community/data/posts_repository.dart';
import '../models/follow_models.dart';

// ═══════════════════════════════════════════════════════════
// المتابعة والملفات العامة (docs/news-posts.md "Follows and profiles"،
// backend/app/api/v1/posts.py + schemas/posts.py)
// ═══════════════════════════════════════════════════════════
//
//   POST   /users/{id}/follow    → FollowState {following, followers_count} (idempotent؛
//                                   400 = حالك / مش محلل ولا خبير، 404 = مش موجود)
//   DELETE /users/{id}/follow    → FollowState (idempotent؛ 404 = مش موجود)
//   GET    /users/{id}/profile   → ProfileRead (404 = مش موجود / موقوف)
//   GET    /me/following         → Page[FollowRead] (limit 1–100، الأحدث أول)
//   GET    /me/followers         → Page[FollowRead]
//   GET    /posts?scope=all&author_id=  → Page[PostRead] (منشورات شخص)
//
// المتابعة مجانية ومنفصلة عن اشتراك الخبراء المدفوع (subscriptions).

/// `FollowState` → حالة. جسم ناقص → [ApiException] (server).
FollowStatus followStatusFromJson(Object? raw) {
  final json = Json.from(raw);
  final following = json?.boolean('following');
  final count = json?.integer('followers_count');
  if (following == null || count == null) {
    throw const ApiException(ApiErrorKind.server, message: 'Follow response not readable');
  }
  return FollowStatus(following: following, followersCount: count < 0 ? 0 : count);
}

int _count(Json json, String key) => switch (json.integer(key)) { final n? when n > 0 => n, _ => 0 };

/// `ProfileRead` → ملف. بلا id / اسم → null. [meId] = الحساب الحالي (منشوراته = إلك).
PublicProfile? publicProfileFromJson(Object? raw, {String? meId}) {
  final json = Json.from(raw);
  if (json == null) return null;
  final id = json.string('id');
  final name = json.string('display_name')?.trim();
  if (id == null || id.isEmpty || name == null || name.isEmpty) return null;
  return PublicProfile(
    id: id,
    displayName: name,
    role: userRoleFromApi(json.string('role')),
    memberSince: json.dateTime('member_since'),
    postsCount: _count(json, 'posts_count'),
    followersCount: _count(json, 'followers_count'),
    followingCount: _count(json, 'following_count'),
    followable: json.boolean('followable') ?? false,
    isFollowing: json.boolean('is_following') ?? false,
    recentPosts: [
      for (final p in json.objects('recent_posts'))
        if (postFromJson(p, meId: meId) case final post?) post,
    ],
  );
}

/// `FollowRead` → صف (بلا معرّف / اسم / تاريخ → null)
FollowEntry? followEntryFromJson(Json json) {
  final user = json.object('user');
  final id = user?.string('id');
  final name = user?.string('display_name')?.trim();
  final since = json.dateTime('since');
  if (id == null || id.isEmpty || name == null || name.isEmpty || since == null) return null;
  return FollowEntry(userId: id, displayName: name, role: userRoleFromApi(user?.string('role')), since: since);
}

/// `Page[FollowRead]` → صفحة. مش صفحة → [FormatException].
FollowPage parseFollowPage(Object? raw, {required int requestedOffset}) {
  final json = Json.from(raw);
  final rawItems = json?.raw['items'];
  if (json == null || rawItems is! List) throw const FormatException('Not a page');
  final items = [
    for (final item in rawItems)
      if (Json.from(item) case final entry?)
        if (followEntryFromJson(entry) case final e?) e,
  ];
  final offset = json.integer('offset') ?? requestedOffset;
  final next = offset + rawItems.length;
  final total = json.integer('total') ?? next;
  return FollowPage(items: items, hasMore: rawItems.isNotEmpty && next < total, nextOffset: next, total: total);
}

abstract interface class FollowsRepository {
  Future<PublicProfile> profile(String userId);
  Future<FollowStatus> follow(String userId);
  Future<FollowStatus> unfollow(String userId);
  Future<FollowPage> list(FollowListKind kind, {required int offset});

  /// منشورات شخص (الأحدث أول؛ يلي للمتابعين بس بتطلع بعد المتابعة)
  Future<PostsPage> authorPosts(String userId, {required int offset});
}

class ApiFollowsRepository implements FollowsRepository {
  ApiFollowsRepository(this._client, {this.currentUserId, this.pageSize = 30, this.postsPageSize = 20});

  final ApiClient _client;
  final String? currentUserId;

  /// صفوف بكل صفحة من القائمتين (الخادم: 1–100)
  final int pageSize;

  /// منشورات بكل صفحة (الخادم: 1–50)
  final int postsPageSize;

  static String _id(String id) => Uri.encodeComponent(id);

  @override
  Future<PublicProfile> profile(String userId) => _client.get<PublicProfile>(
        '/users/${_id(userId)}/profile',
        decode: (raw) {
          final profile = publicProfileFromJson(raw, meId: currentUserId);
          if (profile == null) throw const ApiException(ApiErrorKind.server, message: 'Profile response not readable');
          return profile;
        },
      );

  @override
  Future<FollowStatus> follow(String userId) =>
      _client.post<FollowStatus>('/users/${_id(userId)}/follow', decode: followStatusFromJson);

  @override
  Future<FollowStatus> unfollow(String userId) =>
      _client.delete<FollowStatus>('/users/${_id(userId)}/follow', decode: followStatusFromJson);

  @override
  Future<FollowPage> list(FollowListKind kind, {required int offset}) {
    final from = offset < 0 ? 0 : offset;
    return _client.get<FollowPage>(
      '/me/${kind.path}',
      query: {'limit': pageSize, 'offset': from},
      decode: (raw) => parseFollowPage(raw, requestedOffset: from),
    );
  }

  @override
  Future<PostsPage> authorPosts(String userId, {required int offset}) {
    final from = offset < 0 ? 0 : offset;
    return _client.get<PostsPage>(
      '/posts',
      query: {'scope': 'all', 'author_id': userId, 'limit': postsPageSize, 'offset': from},
      decode: (raw) => parsePostsPage(raw, requestedOffset: from, meId: currentUserId),
    );
  }
}

/// حساب تاني = مستودع جديد
final followsRepositoryProvider = Provider<FollowsRepository>((ref) {
  final me = ref.watch(cacheOwnerProvider);
  return ApiFollowsRepository(ref.watch(apiClientProvider), currentUserId: me.isEmpty ? null : me);
});
