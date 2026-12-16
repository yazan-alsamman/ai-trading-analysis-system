import 'package:flutter/foundation.dart';

import '../models/comment.dart';

/// مصدر تعليقات سلسلة وحدة. `NewsRepository` (`/news/{id}/comments`) و
/// `PostsRepository` (`/posts/{id}/comments`) بينفّذوه، فالـ sheet والـ
/// ViewModel نفسهن للاتنين.
abstract interface class CommentsSource {
  /// الأحدث أول
  Future<List<Comment>> comments(String threadId, {required String languageCode});
  Future<Comment> addComment(String threadId, String body);
  Future<void> deleteComment(String threadId, String commentId);

  /// يرجّع تعليق انحذف (Undo)
  Future<void> restoreComment(String threadId, String commentId);
}

/// صفحة تعليقات (`Page[NewsCommentRead]`)؛ [nextOffset] بيحسب يلي انرمى كمان
@immutable
final class CommentsPage {
  const CommentsPage({required this.items, required this.hasMore, required this.nextOffset});

  final List<Comment> items;
  final bool hasMore;
  final int nextOffset;
}

/// R6a-news: تعليقات الأخبار (docs/news-comments.md): صفحات، رد (مستويين)،
/// تعديل، والحذف حسب [supportsRestore]: false (الخادم) = ما في استرجاع →
/// الحذف بيتأجّل (`DeferredCommits`) والـ Undo بيلغيه، ما منعيد النشر أبدًا.
/// R6b: المنشورات كمان (`/posts/{id}/comments`، الرئيسية الأقدم أول). ما في مصدر محاكاة.
abstract interface class ThreadedCommentsSource implements CommentsSource {
  /// true = [restoreComment] بيرجّع المحذوف (محاكاة)
  bool get supportsRestore;

  /// أقصى طول للتعليق (الخادم: 1–2000)
  int get maxCommentLength;

  Future<CommentsPage> commentsPage(String threadId, {required String languageCode, required int offset});

  /// [parentId] = رد (الخادم بيحطّ رد الرد تحت التعليق الرئيسي)
  Future<Comment> postComment(String threadId, String body, {String? parentId});

  Future<Comment> editComment(String threadId, String commentId, String body);
}
