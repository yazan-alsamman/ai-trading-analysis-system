import 'package:flutter/foundation.dart';

import '../../../models/user_model.dart';
import '../../community/models/post.dart';

/// القائمتين (مجانيتين، مش اشتراك الخبراء): "أتابعهم" (`GET /me/following`)
/// و"يتابعونني" (`GET /me/followers`)
enum FollowListKind {
  following,
  followers;

  /// آخر جزء من المسار (`/me/<path>`، ومسار الشاشة كمان)
  String get path => name;

  static FollowListKind? fromPath(String? value) {
    for (final k in values) {
      if (k.path == value) return k;
    }
    return null;
  }
}

/// حالة المتابعة بعد `POST` / `DELETE /users/{id}/follow` (`FollowState`)
@immutable
final class FollowStatus {
  const FollowStatus({required this.following, required this.followersCount});

  final bool following;
  final int followersCount;

  @override
  bool operator ==(Object other) =>
      other is FollowStatus && other.following == following && other.followersCount == followersCount;

  @override
  int get hashCode => Object.hash(following, followersCount);

  @override
  String toString() => 'FollowStatus($following, $followersCount)';
}

/// الملف العام (`GET /users/{id}/profile`). ما في بريد ولا معرّفات غيره.
@immutable
final class PublicProfile {
  const PublicProfile({
    required this.id,
    required this.displayName,
    required this.role,
    required this.memberSince,
    required this.postsCount,
    required this.followersCount,
    required this.followingCount,
    required this.followable,
    required this.isFollowing,
    this.recentPosts = const [],
  });

  final String id;
  final String displayName;
  final UserRole role;

  /// UTC من الخادم (null = ما انقرا)
  final DateTime? memberSince;
  final int postsCount;
  final int followersCount;
  final int followingCount;

  /// الخادم: محلل / خبير ومش إنت (غير هيك `POST …/follow` = 400)
  final bool followable;
  final bool isFollowing;

  /// لحد 5 منشورات من الخادم (الشاشة بتجيب الصفحات بـ `author_id`)
  final List<Post> recentPosts;

  FollowStatus get followStatus => FollowStatus(following: isFollowing, followersCount: followersCount);
}

/// صف بقائمة المتابعة (`FollowRead`): الشخص + من إيمتى
@immutable
final class FollowEntry {
  const FollowEntry({required this.userId, required this.displayName, required this.role, required this.since});

  final String userId;
  final String displayName;
  final UserRole role;

  /// UTC
  final DateTime since;
}

/// صفحة من قائمة متابعة (`Page[FollowRead]`)
@immutable
final class FollowPage {
  const FollowPage({required this.items, required this.hasMore, required this.nextOffset, required this.total});

  final List<FollowEntry> items;
  final bool hasMore;
  final int nextOffset;
  final int total;
}
