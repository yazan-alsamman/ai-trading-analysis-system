import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../../../models/user_model.dart';
import '../../auth/auth_state.dart';
import '../../comments/data/comments_source.dart';
import '../../comments/models/comment.dart';
import '../../markets/models/market_models.dart';
import '../models/post.dart';

/// `PostRead` → domain. بدون id / كاتب / تاريخ / (عنوان ونص) بينرمى؛ مخفي أو
/// محذوف بينرمى. الأداة خارج الكاتالوج = بلا شارة. [meId] = الحساب الحالي
/// (منشوره = [Post.isOwn]).
Post? postFromJson(Json json, {String? meId}) {
  final id = json.string('id');
  final author = json.object('author');
  final name = author?.string('display_name')?.trim();
  final title = json.string('title')?.trim() ?? '';
  final body = json.string('body')?.trim() ?? '';
  final createdAt = json.dateTime('created_at');
  if (id == null || id.isEmpty || name == null || name.isEmpty || createdAt == null) return null;
  if (title.isEmpty && body.isEmpty) return null;
  final status = json.string('status');
  if (status != null && status != 'published') return null;
  final symbol = json.object('instrument')?.string('symbol')?.trim().toUpperCase();
  final authorId = author?.string('id');
  int count(String key) => switch (json.integer(key)) { final n? when n > 0 => n, _ => 0 };
  return Post(
    id: id,
    authorId: authorId,
    authorName: name,
    authorRole: userRoleFromApi(author?.string('role')),
    title: title,
    body: body.isEmpty ? title : body,
    createdAt: createdAt,
    symbol: kProductSymbols.contains(symbol) ? symbol : null,
    likesCount: count('likes_count'),
    likedByMe: json.boolean('liked_by_me') ?? false,
    commentsCount: count('comments_count'),
    isOwn: meId != null && meId.isNotEmpty && authorId == meId,
    locked: json.boolean('locked') ?? false,
    instrumentId: json.object('instrument')?.string('id'),
    visibility: PostVisibility.fromApi(json.string('visibility')),
    canEdit: json.boolean('can_edit') ?? false,
    editedAt: json.dateTime('edited_at'),
  );
}

/// `title` مطلوب بـ `PostCreate` (1-140 حرف، سطر واحد) والموبايل بيكتب نص بس:
/// العنوان = أول سطر، مقصوص على 140.
String postTitleFrom(String body) {
  final firstLine = body.trim().split('\n').first.trim();
  return firstLine.length <= kPostTitleMaxLength ? firstLine : '${firstLine.substring(0, kPostTitleMaxLength - 1)}…';
}

/// صفحة منشورات (`Page[PostRead]`)؛ [nextOffset] بيحسب يلي انرمى كمان
@immutable
final class PostsPage {
  const PostsPage({required this.items, required this.hasMore, required this.nextOffset});

  final List<Post> items;
  final bool hasMore;
  final int nextOffset;
}

/// `Page[PostRead]` → صفحة. العنصر يلي ما بينقرا بينرمى (والـ offset بيحسبه).
/// جسم مش صفحة → [FormatException].
PostsPage parsePostsPage(Object? raw, {required int requestedOffset, String? meId}) {
  final json = Json.from(raw);
  final rawItems = json?.raw['items'];
  if (json == null || rawItems is! List) throw const FormatException('Not a page');
  final items = [
    for (final item in rawItems)
      if (Json.from(item) case final entry?)
        if (postFromJson(entry, meId: meId) case final p?) p,
  ];
  final offset = json.integer('offset') ?? requestedOffset;
  final next = offset + rawItems.length;
  final total = json.integer('total');
  return PostsPage(items: items, hasMore: rawItems.isNotEmpty && total != null && next < total, nextOffset: next);
}

/// `CommentRead` → [Comment]: صاحبه = `author.id` هو الحساب الحالي (ما في `is_own`)
Comment? _postComment(Json json, String? meId) {
  final authorId = json.object('author')?.string('id');
  final own = meId != null && meId.isNotEmpty && authorId == meId;
  return commentFromJson(Json({...json.raw, 'is_own': own}));
}

/// `Page[ThreadRead]` → صفحة مسطّحة: كل تعليق رئيسي (الأقدم أول) وبعده ردوده
/// (أول 20 inline). رئيسي انحذف / مخفي عنك → ردوده بتنعرض لحالها. الـ offset
/// بيعدّ الرئيسية بس (متل الخادم).
CommentsPage parsePostThreadsPage(Object? raw, {required int requestedOffset, String? meId}) {
  final json = Json.from(raw);
  final rawItems = json?.raw['items'];
  if (json == null || rawItems is! List) throw const FormatException('Not a page');
  final items = <Comment>[];
  final moreReplies = <String, int>{};
  for (final item in rawItems) {
    final thread = Json.from(item);
    if (thread == null) continue;
    final top = _postComment(thread, meId);
    if (top != null) items.add(top);
    final replies = thread.objects('replies');
    for (final reply in replies) {
      final c = _postComment(reply, meId);
      if (c != null) items.add(top == null ? c.asTopLevel() : c);
    }
    // AUD1a: أكتر من 20 رد → "Show more replies" (offset = يلي وصلوا inline)
    if (top != null && thread.boolean('more_replies') == true) moreReplies[top.id] = replies.length;
  }
  final offset = json.integer('offset') ?? requestedOffset;
  final next = offset + rawItems.length;
  final total = json.integer('total');
  return CommentsPage(
    items: items,
    hasMore: rawItems.isNotEmpty && total != null && next < total,
    nextOffset: next,
    moreReplies: moreReplies,
  );
}

/// AUD1a: `Page[CommentRead]` لردود تعليق واحد ([parentId]) → صفحة؛ الـ offset
/// بيعدّ ردود هالتعليق بس (متل الخادم)
CommentsPage parsePostRepliesPage(Object? raw, {required String parentId, required int requestedOffset, String? meId}) {
  final json = Json.from(raw);
  final rawItems = json?.raw['items'];
  if (json == null || rawItems is! List) throw const FormatException('Not a page');
  final items = <Comment>[];
  for (final item in rawItems) {
    final reply = Json.from(item);
    if (reply == null) continue;
    final c = _postComment(Json({...reply.raw, 'parent_id': parentId}), meId);
    if (c != null) items.add(c);
  }
  final offset = json.integer('offset') ?? requestedOffset;
  final next = offset + rawItems.length;
  final total = json.integer('total');
  return CommentsPage(items: items, hasMore: rawItems.isNotEmpty && total != null && next < total, nextOffset: next);
}

/// مصدر المنشورات - الخادم دايمًا (R6b، D0 2: المحاكاة انحذفت من lib/؛ اسم
/// `posts` بـ USE_REAL_API ما عاد بينقرا). التعليقات: [ThreadedCommentsSource]
/// (`/posts/{id}/comments`). الاختبارات: `test/helpers/fake_posts_repository.dart`.
abstract interface class PostsRepository implements ThreadedCommentsSource {
  /// صفحة من الـ feed (الأحدث أول). [scope] = `all` أو `following` (يلي بتتابعهم)
  Future<PostsPage> page({required int offset, PostsScope scope = PostsScope.all});

  /// `POST /posts` - [instrumentId] = UUID أداة حقيقية من الـ resolver بس
  Future<Post> create({
    required String body,
    String? instrumentId,
    PostVisibility visibility = PostVisibility.public,
  });

  /// `PATCH /posts/{id}` - [changes] بس (الكاتب خلال 24 ساعة: 403 بعدها، 404، 422)
  Future<Post> update(String postId, PostChanges changes);

  /// `DELETE /posts/{id}` (منشوراتك بس؛ ما في استرجاع → الحذف بيتأجّل)
  Future<void> delete(String postId);

  Future<LikeState> like(String postId);
  Future<LikeState> unlike(String postId);

  /// `POST /reports` (target_type = post) - منشورات غيرك بس
  Future<void> report(String postId, ReportReason reason);
}

// ═══════════════════════════════════════════════════════════
// R6b: المنشورات الحقيقية (docs/api/openapi.json + docs/news-posts.md؛
// بيربحوا على BACKEND_GUIDE)
// ═══════════════════════════════════════════════════════════
//
//   GET    /posts?scope=all|following&limit=&offset=  → Page[PostRead] (limit ≤ 50)، الأحدث أول
//   POST   /posts {title, body, instrument_id?, visibility}   → 201 (403 مش مسموح، 429 حدّ يومي + Retry-After، 422)
//   PATCH  /posts/{id} {الحقول المتغيّرة بس}     → PostRead (الكاتب خلال 24 ساعة؛ 403 بعدها / مخفي، 404، 422)
//   DELETE /posts/{id}                          → 204 (حذف ناعم، ما في استرجاع)
//   POST / DELETE /posts/{id}/like              → LikeState (idempotent)
//   GET    /posts/{id}/comments?limit=&offset=  → Page[ThreadRead] (الرئيسية الأقدم أول + 20 رد)
//   POST   /posts/{id}/comments {body, parent_id?}   → 201 (1–2000؛ مقفول = 403)
//   PATCH  /comments/{id} {body}                → صاحبه (`can_edit`)
//   DELETE /comments/{id}                       → 204 (placeholder)
//   POST   /reports {target_type: post, target_id, reason 3–500}   → 201 / 200 (بلّغت قبل)
// `direction` ما بينبعت (الـ composer ما فيه هالخيار). ما في polling.

class ApiPostsRepository implements PostsRepository, RepliesPagingSource {
  ApiPostsRepository(this._client, {this.currentUserId, this.pageSize = 20, this.commentsPageSize = 50});

  final ApiClient _client;

  /// الحساب الحالي (منشوراته وتعليقاته = "إلك")
  final String? currentUserId;

  /// منشورات بكل صفحة (الخادم: 1–50، الافتراضي 20)
  final int pageSize;

  /// تعليقات رئيسية بكل صفحة (الخادم: 1–100)
  final int commentsPageSize;

  static String _id(String id) => Uri.encodeComponent(id);

  @override
  bool get supportsRestore => false;

  @override
  int get maxCommentLength => 2000;

  @override
  Future<PostsPage> page({required int offset, PostsScope scope = PostsScope.all}) {
    final from = offset < 0 ? 0 : offset;
    return _client.get<PostsPage>(
      '/posts',
      query: {'scope': scope.api, 'limit': pageSize, 'offset': from},
      decode: (raw) => parsePostsPage(raw, requestedOffset: from, meId: currentUserId),
    );
  }

  @override
  Future<Post> create({
    required String body,
    String? instrumentId,
    PostVisibility visibility = PostVisibility.public,
  }) {
    final trimmed = body.trim();
    if (trimmed.isEmpty || trimmed.length > kPostMaxLength) throw ArgumentError.value(body, 'body');
    return _client.post<Post>(
      '/posts',
      body: {
        'title': postTitleFrom(trimmed),
        'body': trimmed,
        if (instrumentId != null) 'instrument_id': instrumentId,
        'visibility': visibility.api,
      },
      decode: _decodePost,
    );
  }

  @override
  Future<Post> update(String postId, PostChanges changes) {
    if (changes.isEmpty) throw ArgumentError.value(changes, 'changes', 'empty');
    return _client.patch<Post>('/posts/${_id(postId)}', body: changes.toJson(), decode: _decodePost);
  }

  Post _decodePost(Object? raw) {
    final json = Json.from(raw);
    final post = json == null ? null : postFromJson(json, meId: currentUserId);
    if (post == null) throw const ApiException(ApiErrorKind.server, message: 'Post response not readable');
    return post;
  }

  /// 404 = انحذف أصلًا: نفس النتيجة
  @override
  Future<void> delete(String postId) async {
    try {
      await _client.delete<void>('/posts/${_id(postId)}', decode: (_) {});
    } on ApiException catch (e) {
      if (e.kind != ApiErrorKind.notFound) rethrow;
    }
  }

  static LikeState _likeState(Object? raw) {
    final json = Json.from(raw);
    final liked = json?.boolean('liked');
    final count = json?.integer('likes_count');
    if (liked == null || count == null) throw const ApiException(ApiErrorKind.server, message: 'Like response not readable');
    return (liked: liked, likesCount: count < 0 ? 0 : count);
  }

  @override
  Future<LikeState> like(String postId) =>
      _client.post<LikeState>('/posts/${_id(postId)}/like', decode: _likeState);

  @override
  Future<LikeState> unlike(String postId) =>
      _client.delete<LikeState>('/posts/${_id(postId)}/like', decode: _likeState);

  /// 201 جديد، 200 = بلّغت قبل (نفس النتيجة)
  @override
  Future<void> report(String postId, ReportReason reason) => _client.post<void>(
        '/reports',
        body: {'target_type': 'post', 'target_id': postId, 'reason': reason.apiReason},
        decode: (_) {},
      );

  // ── التعليقات ──

  @override
  Future<List<Comment>> comments(String postId, {required String languageCode}) async =>
      (await commentsPage(postId, languageCode: languageCode, offset: 0)).items;

  @override
  Future<CommentsPage> commentsPage(String postId, {required String languageCode, required int offset}) {
    final from = offset < 0 ? 0 : offset;
    return _client.get<CommentsPage>(
      '/posts/${_id(postId)}/comments',
      query: {'limit': commentsPageSize, 'offset': from},
      decode: (raw) => parsePostThreadsPage(raw, requestedOffset: from, meId: currentUserId),
    );
  }

  /// AUD1a: باقي ردود تعليق (بعد الـ 20 inline)
  @override
  Future<CommentsPage> repliesPage(String postId, String parentId, {required int offset}) {
    final from = offset < 0 ? 0 : offset;
    return _client.get<CommentsPage>(
      '/posts/${_id(postId)}/comments',
      query: {'parent_id': parentId, 'limit': commentsPageSize, 'offset': from},
      decode: (raw) => parsePostRepliesPage(raw, parentId: parentId, requestedOffset: from, meId: currentUserId),
    );
  }

  @override
  Future<Comment> addComment(String postId, String body) => postComment(postId, body);

  @override
  Future<Comment> postComment(String postId, String body, {String? parentId}) {
    final trimmed = body.trim();
    if (trimmed.isEmpty) throw ArgumentError.value(body, 'body', 'empty');
    return _client.post<Comment>(
      '/posts/${_id(postId)}/comments',
      body: {'body': trimmed, if (parentId != null) 'parent_id': parentId},
      decode: _decodeComment,
    );
  }

  @override
  Future<Comment> editComment(String postId, String commentId, String body) {
    final trimmed = body.trim();
    if (trimmed.isEmpty) throw ArgumentError.value(body, 'body', 'empty');
    return _client.patch<Comment>(
      '/comments/${_id(commentId)}',
      body: {'body': trimmed},
      decode: _decodeComment,
    );
  }

  /// 404 = انحذف أصلًا: نفس النتيجة
  @override
  Future<void> deleteComment(String postId, String commentId) async {
    try {
      await _client.delete<void>('/comments/${_id(commentId)}', decode: (_) {});
    } on ApiException catch (e) {
      if (e.kind != ApiErrorKind.notFound) rethrow;
    }
  }

  /// ما في route: الحذف بيتأجّل (DeferredCommits)، وما منعيد نشر شي
  @override
  Future<void> restoreComment(String postId, String commentId) async =>
      throw UnsupportedError('The server has no restore route');

  Comment _decodeComment(Object? raw) {
    final json = Json.from(raw);
    final comment = json == null ? null : _postComment(json, currentUserId);
    if (comment == null) throw const ApiException(ApiErrorKind.server, message: 'Comment response not readable');
    return comment;
  }
}

/// اسم الحساب الحالي ("Posting as …" بالـ composer)
String postAuthorOf(AuthState auth) {
  if (auth is! SignedIn) return 'You';
  final user = auth.user;
  final name = user.displayName?.trim();
  return name == null || name.isEmpty ? user.email.split('@').first : name;
}

final postAuthorProvider = Provider<String>((ref) => postAuthorOf(ref.watch(authStateProvider)));

/// المنشورات: الخادم دايمًا (R6b). حساب تاني = مستودع جديد (منشوراته هو).
final postsRepositoryProvider = Provider<PostsRepository>((ref) {
  final me = ref.watch(cacheOwnerProvider);
  return ApiPostsRepository(ref.watch(apiClientProvider), currentUserId: me.isEmpty ? null : me);
});
