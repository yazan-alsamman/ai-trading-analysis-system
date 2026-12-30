// R6b: منشورات وهمية للاختبارات بس (D0 2: المحاكاة انحذفت من lib/، المنشورات
// حقيقية دايمًا). 5 منشورات ثابتة بأدوار مختلفة، تعليقات بشكل `ThreadRead`،
// ومنشورات / تعليقات / إعجابات المستخدم بالذاكرة. كل شي بيمرق بالـ parsers
// الحقيقية (`parsePostsPage`, `parsePostThreadsPage`) بشكل الخادم بالزبط.

import 'dart:async';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/comments/data/comments_source.dart';
import 'package:trading_app/features/comments/models/comment.dart';
import 'package:trading_app/features/community/data/posts_repository.dart';
import 'package:trading_app/features/community/models/post.dart';

/// منشور ثابت (`PostRead` بلا الحقول المحسوبة)
Map<String, Object?> fakePostRow({
  required String id,
  required String name,
  String role = 'trader',
  String? authorId,
  String? title,
  required String body,
  String? symbol,
  required DateTime createdAt,
  int likes = 0,
  int comments = 0,
  bool locked = false,
  String visibility = 'public',
  String status = 'published',
}) =>
    {
      'id': id,
      'author': {'id': authorId ?? 'author-$id', 'display_name': name, 'role': role},
      'title': title ?? postTitleFrom(body),
      'body': body,
      'locked': locked,
      'instrument': symbol == null ? null : {'id': 'instrument-$symbol', 'symbol': symbol},
      'timeframe': null,
      'direction': null,
      'attachments': const [],
      'visibility': visibility,
      'status': status,
      'comments_count': comments,
      'likes_count': likes,
      'liked_by_me': false,
      'can_edit': false,
      'edited_at': null,
      'created_at': createdAt.toUtc().toIso8601String(),
    };

class FakePostsRepository implements PostsRepository {
  FakePostsRepository({
    DateTime Function()? clock,
    String Function()? author,
    this.meId = 'test-user',
    this.pageSize = 20,
    List<Map<String, Object?>>? posts,
  })  : _clock = clock ?? DateTime.now,
        _author = author ?? (() => 'You') {
    final created = _clock().toUtc();
    _rows.addAll(posts ?? _seed(created));
    for (final row in _rows) {
      final id = row['id']! as String;
      final count = row['comments_count']! as int;
      _threads[id] = [
        for (var i = 0; i < count; i++)
          _commentRow(
            id: '$id-c$i',
            postId: id,
            authorId: 'reply-$i',
            name: _replyAuthors[i % _replyAuthors.length],
            body: _replies[i % _replies.length],
            at: created.subtract(const Duration(hours: 1)).add(Duration(minutes: i)),
          ),
      ];
    }
  }

  final DateTime Function() _clock;
  final String Function() _author;

  /// الحساب الحالي (`author.id` = منشوره)
  final String? meId;
  final int pageSize;

  final List<Map<String, Object?>> _rows = [];

  /// `ThreadRead` لكل منشور (الرئيسية الأقدم أول، الردود جوّاتها)
  final Map<String, List<Map<String, Object?>>> _threads = {};
  final Map<String, bool> _liked = {};
  var _nextId = 1;

  // ── سجلّ الطلبات للاختبارات ──
  final pageOffsets = <int>[];
  final pageScopes = <PostsScope>[];

  /// `author.id` يلي بتتابعهم (لـ `scope=following`)
  final followedAuthors = <String>{};
  final createdBodies = <Map<String, Object?>>[];
  final deletedPosts = <String>[];

  /// جسم كل PATCH /posts/{id} (`{'id': …, ...changes}`)
  final updates = <Map<String, Object?>>[];
  final deletedComments = <String>[];
  final reports = <Map<String, Object?>>[];
  var likeCalls = 0;

  /// كل طلب بيستنّى هالـ gate إذا موجود (سباقات)
  Completer<void>? gate;

  /// خطأ للعملية التالية بهالاسم (`page`, `create`, `like`, `delete`, `report`, `comments`, `comment`, ...)
  final failures = <String, Object>{};

  Future<void> _pass(String op) async {
    if (gate case final g?) await g.future;
    final failure = failures[op];
    if (failure != null) throw failure;
  }

  static List<Map<String, Object?>> _seed(DateTime now) => [
        fakePostRow(
          id: 'post-gold-breakout',
          name: 'Lina Haddad',
          role: 'analyst',
          symbol: 'XAU/USD',
          createdAt: now.subtract(const Duration(minutes: 50)),
          likes: 24,
          comments: 3,
          body: 'Gold is holding above last week’s high. I’m watching the 1h close: a close back below it would '
              'cancel the breakout idea.',
        ),
        fakePostRow(
          id: 'post-eurusd-range',
          name: 'Omar Saleh',
          role: 'expert',
          symbol: 'EUR/USD',
          createdAt: now.subtract(const Duration(hours: 3)),
          likes: 15,
          comments: 2,
          title: 'EUR/USD: a tight range',
          body: 'EUR/USD has moved less than **20 pips** in five hours. I wait for the London and New York '
              'overlap before reading anything into it.',
        ),
        fakePostRow(
          id: 'post-risk-week',
          name: 'Rami Khoury',
          symbol: 'BTC/USDT',
          createdAt: now.subtract(const Duration(hours: 4)),
          likes: 9,
          comments: 1,
          body: 'First week with a fixed 1% risk per trade. Fewer trades, and much calmer evenings.',
        ),
        fakePostRow(
          id: 'post-cpi-question',
          name: 'Sara Mansour',
          role: 'admin',
          createdAt: now.subtract(const Duration(hours: 6)),
          likes: 4,
          comments: 2,
          body: 'Question for everyone here: do you size down before CPI, or just stay out until the release?',
        ),
        fakePostRow(
          id: 'post-uk-data',
          name: 'Nadia Farouk',
          symbol: 'GBP/USD',
          createdAt: now.subtract(const Duration(hours: 9)),
          likes: 31,
          body: 'UK data is out tomorrow at 07:00 GMT. Spreads usually widen around the release, so plan entries '
              'away from it.',
        ),
      ];

  static const _replyAuthors = ['Ahmad_Trader', 'Omar Saleh', 'GoldBull22'];
  static const _replies = [
    'Same read here, waiting for the close.',
    'Thanks, a useful level to watch.',
    'Which timeframe are you using for this?',
  ];

  Map<String, Object?> _commentRow({
    required String id,
    required String postId,
    required String authorId,
    required String name,
    required String body,
    required DateTime at,
    String? parentId,
  }) =>
      {
        'id': id,
        'post_id': postId,
        'parent_id': parentId,
        'author': {'id': authorId, 'display_name': name, 'role': 'trader'},
        'body': body,
        'status': 'published',
        'created_at': at.toUtc().toIso8601String(),
        'edited_at': null,
        'can_edit': authorId == meId,
        if (parentId == null) ...{'replies': <Map<String, Object?>>[], 'replies_count': 0, 'more_replies': false},
      };

  Map<String, Object?>? _row(String id) {
    for (final r in _rows) {
      if (r['id'] == id) return r;
    }
    return null;
  }

  Map<String, Object?> _withState(Map<String, Object?> row) {
    final id = row['id']! as String;
    final liked = _liked[id];
    final base = row['likes_count']! as int;
    final wasLiked = row['liked_by_me']! as bool;
    final locked = row['locked'] == true;
    return {
      ...row,
      'liked_by_me': liked ?? wasLiked,
      'likes_count': base + switch ((wasLiked, liked)) { (false, true) => 1, (true, false) => -1, _ => 0 },
      'comments_count': locked ? row['comments_count'] : _visibleComments(id),
      // الكاتب خلال 24 ساعة من النشر (متل الخادم)
      'can_edit': (row['author']! as Map)['id'] == meId &&
          _clock().toUtc().difference(DateTime.parse(row['created_at']! as String)) <= kPostEditWindow,
    };
  }

  int _visibleComments(String postId) {
    var n = 0;
    for (final t in _threads[postId] ?? const <Map<String, Object?>>[]) {
      if (t['status'] == 'published') n++;
      for (final r in (t['replies']! as List).cast<Map<String, Object?>>()) {
        if (r['status'] == 'published') n++;
      }
    }
    return n;
  }

  @override
  Future<PostsPage> page({required int offset, PostsScope scope = PostsScope.all}) async {
    pageOffsets.add(offset);
    pageScopes.add(scope);
    await _pass('page');
    // `following`: كتّاب [followedAuthors] بس (متل الخادم)
    final rows = scope == PostsScope.following
        ? [for (final r in _rows) if (followedAuthors.contains((r['author']! as Map)['id'])) r]
        : _rows;
    final items = rows.skip(offset).take(pageSize).map(_withState).toList();
    return parsePostsPage(
      {'items': items, 'total': rows.length, 'limit': pageSize, 'offset': offset},
      requestedOffset: offset,
      meId: meId,
    );
  }

  @override
  Future<Post> create({required String body, String? instrumentId, PostVisibility visibility = PostVisibility.public}) async {
    final trimmed = body.trim();
    if (trimmed.isEmpty || trimmed.length > kPostMaxLength) throw ArgumentError.value(body, 'body');
    final request = {
      'title': postTitleFrom(trimmed),
      'body': trimmed,
      if (instrumentId != null) 'instrument_id': instrumentId,
      'visibility': visibility.api,
    };
    createdBodies.add(request);
    await _pass('create');
    final id = 'own-post-${_nextId++}';
    final row = fakePostRow(
      id: id,
      name: _author(),
      authorId: meId,
      body: trimmed,
      symbol: instrumentId?.replaceFirst('instrument-', ''),
      createdAt: _clock().add(Duration(seconds: _nextId)),
      visibility: visibility.api,
    );
    _rows.insert(0, row);
    _threads[id] = [];
    return postFromJson(Json(_withState(row)), meId: meId)!;
  }

  @override
  Future<Post> update(String postId, PostChanges changes) async {
    final body = changes.toJson();
    updates.add({'id': postId, ...body});
    await _pass('update');
    final row = _row(postId);
    if (row == null) throw const ApiException(ApiErrorKind.notFound, statusCode: 404);
    if (_withState(row)['can_edit'] != true) {
      throw const ApiException(ApiErrorKind.forbidden, statusCode: 403, message: 'Posts can be edited within 24 hours');
    }
    for (final MapEntry(:key, :value) in body.entries) {
      if (key == 'instrument_id') {
        final symbol = (value as String?)?.replaceFirst('instrument-', '');
        row['instrument'] = symbol == null ? null : {'id': value, 'symbol': symbol};
      } else {
        row[key] = value;
      }
    }
    row['edited_at'] = _clock().toUtc().toIso8601String();
    return postFromJson(Json(_withState(row)), meId: meId)!;
  }

  @override
  Future<void> delete(String postId) async {
    await _pass('delete');
    deletedPosts.add(postId);
    _rows.removeWhere((r) => r['id'] == postId);
  }

  LikeState _likeState(String postId) {
    final row = _withState(_row(postId)!);
    return (liked: row['liked_by_me']! as bool, likesCount: row['likes_count']! as int);
  }

  @override
  Future<LikeState> like(String postId) async {
    likeCalls++;
    await _pass('like');
    _liked[postId] = true;
    return _likeState(postId);
  }

  @override
  Future<LikeState> unlike(String postId) async {
    likeCalls++;
    await _pass('like');
    _liked[postId] = false;
    return _likeState(postId);
  }

  @override
  Future<void> report(String postId, ReportReason reason) async {
    await _pass('report');
    final row = _row(postId);
    if (row != null && (row['author']! as Map)['id'] == meId) {
      throw const ApiException(ApiErrorKind.validation, statusCode: 400, message: 'own content');
    }
    reports.add({'target_type': 'post', 'target_id': postId, 'reason': reason.apiReason});
  }

  // ── التعليقات (ThreadRead) ──

  @override
  bool get supportsRestore => false;

  @override
  int get maxCommentLength => 2000;

  bool _locked(String postId) => _row(postId)?['locked'] == true;

  @override
  Future<List<Comment>> comments(String postId, {required String languageCode}) async =>
      (await commentsPage(postId, languageCode: languageCode, offset: 0)).items;

  @override
  Future<CommentsPage> commentsPage(String postId, {required String languageCode, required int offset}) async {
    await _pass('comments');
    // مقفول: صفحة فاضية (docs/news-posts.md)
    final threads = _locked(postId) ? const <Map<String, Object?>>[] : _threads[postId] ?? const [];
    return parsePostThreadsPage(
      {'items': threads.skip(offset).take(50).toList(), 'total': threads.length, 'limit': 50, 'offset': offset},
      requestedOffset: offset,
      meId: meId,
    );
  }

  @override
  Future<Comment> addComment(String postId, String body) => postComment(postId, body);

  @override
  Future<Comment> postComment(String postId, String body, {String? parentId}) async {
    await _pass('comment');
    if (_locked(postId)) throw const ApiException(ApiErrorKind.forbidden, statusCode: 403);
    final threads = _threads[postId] ??= [];
    // رد على رد → تحت الرئيسي (مستويين)
    String? top;
    if (parentId != null) {
      for (final t in threads) {
        final replies = (t['replies']! as List).cast<Map<String, Object?>>();
        if (t['id'] == parentId || replies.any((r) => r['id'] == parentId)) top = t['id']! as String;
      }
    }
    final row = _commentRow(
      id: 'own-comment-${_nextId++}',
      postId: postId,
      authorId: meId ?? 'me',
      name: _author(),
      body: body.trim(),
      at: _clock().add(Duration(seconds: _nextId)),
      parentId: top,
    );
    if (top == null) {
      threads.add(row);
    } else {
      (threads.firstWhere((t) => t['id'] == top)['replies']! as List).add(row);
    }
    return parsePostThreadsPage({'items': [row], 'total': 1}, requestedOffset: 0, meId: meId).items.first;
  }

  Map<String, Object?>? _comment(String commentId) {
    for (final threads in _threads.values) {
      for (final t in threads) {
        if (t['id'] == commentId) return t;
        for (final r in (t['replies']! as List).cast<Map<String, Object?>>()) {
          if (r['id'] == commentId) return r;
        }
      }
    }
    return null;
  }

  @override
  Future<Comment> editComment(String postId, String commentId, String body) async {
    await _pass('comment');
    final row = _comment(commentId)!;
    row['body'] = body.trim();
    row['edited_at'] = DateTime.now().toUtc().toIso8601String();
    return commentFromJson(Json({...row, 'is_own': true}))!;
  }

  @override
  Future<void> deleteComment(String postId, String commentId) async {
    await _pass('delete comment');
    deletedComments.add(commentId);
    final row = _comment(commentId);
    if (row == null) return;
    row
      ..['status'] = 'deleted'
      ..['author'] = null
      ..['body'] = null;
  }

  @override
  Future<void> restoreComment(String postId, String commentId) async =>
      throw UnsupportedError('The server has no restore route');
}
