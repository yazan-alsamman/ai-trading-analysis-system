import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/app_lifecycle.dart';
import '../../../core/data/deferred_commits.dart';
import '../../../core/data/network_status.dart';
import '../../../providers/locale_provider.dart';
import '../../community/data/posts_repository.dart';
import '../../community/view_models/posts_view_model.dart';
import '../../news/data/news_repository.dart';
import '../../news/view_models/news_view_models.dart';
import '../data/comments_source.dart';
import '../models/comment.dart';

/// بدون اتصال: التعليقات بتحتاج الخادم (H5b: مش محفوظة، وما في طابور مخفي)
final class CommentsOfflineException implements Exception {
  const CommentsOfflineException();
}

/// تعليقات سلسلة وحدة (خبر أو منشور) - الـ sheet نفسه للاتنين.
/// الإضافة والحذف متفائلين، والحذف بيرجع بالـ Undo. العدد بيتحدّث بالقائمة
/// يلي فاتحة السلسلة (بطاقة الخبر / المنشور) فورًا.
///
/// H5b: بدون اتصال ما في طلب: التحميل بيطلع حالة الـ offline (وبيرجع يحمّل
/// لحالو لما يرجع الاتصال)، والإضافة / الحذف بيقولوا إنهن بدهن اتصال
/// ([CommentsOfflineException]) والمسودة بتضل بالخانة.
///
/// R6a-news: مصدر [ThreadedCommentsSource] (الأخبار) = صفحات + رد + تعديل.
/// حذف بدون route استرجاع (الخادم) = [DeferredCommits]: الصف بيختفي هلق،
/// الـ DELETE بيستنّى إغلاق الـ snackbar / إغلاق الـ sheet / الخلفية، والـ
/// Undo بيلغيه (ما منعيد النشر أبدًا). المنشورات (R6b) متل ما كانت بالزبط.
class CommentsViewModel extends AutoDisposeFamilyAsyncNotifier<List<Comment>, CommentThread> {
  bool _sending = false;
  late CommentsSource _source;
  final DeferredCommits _pendingDeletes = DeferredCommits();
  bool _hasMore = false;
  int _nextOffset = 0;
  bool _loadingMore = false;
  bool _disposed = false;

  ThreadedCommentsSource? get _threaded => switch (_source) {
        final ThreadedCommentsSource t => t,
        _ => null,
      };

  @override
  Future<List<Comment>> build(CommentThread thread) async {
    _disposed = false;
    final language = ref.watch(localeProvider.select((l) => l.languageCode));
    _source = switch (thread.target) {
      CommentTarget.article => ref.watch(newsRepositoryProvider),
      CommentTarget.post => ref.watch(postsRepositoryProvider),
    };
    ref.listen(networkStatusProvider, (_, status) {
      if (status == NetworkStatus.online && state.error is CommentsOfflineException) ref.invalidateSelf();
    });
    // الحذف المأجّل: التطبيق بالخلفية / الـ sheet انسكّر (أو تحميل من جديد) → بينبعت هلق
    ref.listen<bool>(appActiveProvider, (_, active) {
      if (!active) commitPendingRemovals();
    });
    ref.onDispose(() {
      _disposed = true;
      _pendingDeletes.commitAll();
    });
    _requireOnline();
    final threaded = _threaded;
    if (threaded == null) return _source.comments(thread.id, languageCode: language);
    final page = await threaded.commentsPage(thread.id, languageCode: language, offset: 0);
    _hasMore = page.hasMore;
    _nextOffset = page.nextOffset;
    return [for (final c in page.items) if (!_pendingDeletes.isPending(c.id)) c];
  }

  void _requireOnline() {
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) throw const CommentsOfflineException();
  }

  bool get isSending => _sending;

  /// في صفحة تعليقات كمان ("Show more")
  bool get hasMore => _hasMore;

  bool get isLoadingMore => _loadingMore;

  /// رد وتعديل (الأخبار بس؛ المنشورات لسّا لأ)
  bool get supportsThreads => _threaded != null;

  /// أقصى طول (الأخبار 2000 من الخادم؛ المنشورات 1000 متل قبل)
  int get maxLength => _threaded?.maxCommentLength ?? 1000;

  /// الصفحة الجاية (المكرّر بينشال). الخطأ بيوصل للمنادي.
  Future<void> loadMore() async {
    final threaded = _threaded;
    final current = state.valueOrNull;
    if (threaded == null || current == null || !_hasMore || _loadingMore) return;
    _requireOnline();
    _loadingMore = true;
    try {
      final page = await threaded.commentsPage(
        arg.id,
        languageCode: ref.read(localeProvider).languageCode,
        offset: _nextOffset,
      );
      if (_disposed) return;
      _hasMore = page.hasMore;
      _nextOffset = page.nextOffset;
      final list = state.valueOrNull ?? current;
      final ids = {for (final c in list) c.id};
      state = AsyncData([
        ...list,
        for (final c in page.items)
          if (ids.add(c.id) && !_pendingDeletes.isPending(c.id)) c,
      ]);
    } finally {
      _loadingMore = false;
    }
  }

  /// false = فاضي أو في إرسال جاري (ضغطة مزدوجة). الخطأ بيوصل للمنادي.
  /// [parentId] = رد (الأخبار بس).
  Future<bool> add(String body, {String? parentId}) async {
    if (_sending || body.trim().isEmpty) return false;
    _requireOnline();
    _sending = true;
    try {
      final threaded = _threaded;
      if (threaded == null) {
        final comment = await _source.addComment(arg.id, body);
        _set([comment, ...?state.valueOrNull]);
        return true;
      }
      final comment = await threaded.postComment(arg.id, body, parentId: parentId);
      if (_disposed) return true;
      _nextOffset++;
      state = AsyncData([comment, ...?state.valueOrNull?.where((c) => c.id != comment.id)]);
      if (!comment.hidden) _adjustCount(1);
      return true;
    } finally {
      _sending = false;
    }
  }

  /// تعديل تعليق بيسمح فيه الخادم (`can_edit`). الخطأ بيوصل للمنادي.
  Future<bool> edit(String commentId, String body) async {
    final threaded = _threaded;
    if (threaded == null || _sending || body.trim().isEmpty) return false;
    _requireOnline();
    _sending = true;
    try {
      final updated = await threaded.editComment(arg.id, commentId, body);
      if (_disposed) return true;
      state = AsyncData([
        for (final c in state.valueOrNull ?? const <Comment>[]) c.id == commentId ? updated : c,
      ]);
      return true;
    } finally {
      _sending = false;
    }
  }

  Future<Comment?> remove(String commentId) async {
    final current = state.valueOrNull ?? const <Comment>[];
    final index = current.indexWhere((c) => c.id == commentId);
    if (index < 0) return null;
    _requireOnline();
    final removed = current[index];
    final threaded = _threaded;
    if (threaded == null) {
      _set([...current]..removeAt(index));
      try {
        await _source.deleteComment(arg.id, commentId);
        return removed;
      } catch (_) {
        _set([...current]);
        rethrow;
      }
    }
    state = AsyncData([...current]..removeAt(index));
    final counted = !removed.hidden;
    if (counted) _adjustCount(-1);
    if (threaded.supportsRestore) {
      try {
        await threaded.deleteComment(arg.id, commentId);
        return removed;
      } catch (_) {
        _insert(removed);
        if (counted) _adjustCount(1);
        rethrow;
      }
    }
    _pendingDeletes.add(commentId, () async {
      try {
        await threaded.deleteComment(arg.id, commentId);
        if (_nextOffset > 0) _nextOffset--;
      } catch (_) {
        // ما انحذف: بيرجع مكانه (إذا الـ sheet لسّا مفتوح)
        if (!_disposed) {
          _insert(removed);
          if (counted) _adjustCount(1);
        }
        rethrow;
      }
    });
    return removed;
  }

  /// R6a-news: الـ snackbar تسكّرت بدون Undo → الـ DELETE هلق. الفشل بيرجّع
  /// التعليق وبيوصل للمنادي (رسالة).
  Future<void> commitRemove(String commentId) => _pendingDeletes.commit(commentId);

  /// الـ sheet انسكّر / التطبيق بالخلفية → كل حذف مأجّل بينبعت هلق
  Future<void> commitPendingRemovals() => _pendingDeletes.commitAll();

  Future<void> undoRemove(Comment comment) async {
    final threaded = _threaded;
    if (threaded == null) {
      await _source.restoreComment(arg.id, comment.id);
      final current = [...?state.valueOrNull]..removeWhere((c) => c.id == comment.id);
      final at = current.indexWhere((c) => c.createdAt.isBefore(comment.createdAt));
      current.insert(at < 0 ? current.length : at, comment);
      _set(current);
      return;
    }
    if (_pendingDeletes.cancel(comment.id)) {
      // ما انبعت شي: التعليق بيرجع بس
      _insert(comment);
      if (!comment.hidden) _adjustCount(1);
      return;
    }
    // انبعت للخادم: ما في استرجاع، وما منعيد نشره كتعليق جديد
    if (!threaded.supportsRestore) return;
    await threaded.restoreComment(arg.id, comment.id);
    _insert(comment);
    if (!comment.hidden) _adjustCount(1);
  }

  void _insert(Comment comment) {
    final current = [...?state.valueOrNull]..removeWhere((c) => c.id == comment.id);
    final at = current.indexWhere((c) => c.createdAt.isBefore(comment.createdAt));
    current.insert(at < 0 ? current.length : at, comment);
    state = AsyncData(current);
  }

  /// عدد تعليقات الخبر (القائمة + صفحة الخبر) بالفرق، مش بطول القائمة المحمّلة
  void _adjustCount(int delta) {
    if (_disposed || arg.target != CommentTarget.article) return;
    ref.read(newsViewModelProvider.notifier).adjustCommentsCount(arg.id, delta);
    final detail = newsArticleDetailProvider(arg.id);
    if (ref.exists(detail)) ref.read(detail.notifier).adjustCommentsCount(delta);
  }

  /// المنشورات (متل قبل): العدد = طول القائمة
  void _set(List<Comment> comments) {
    state = AsyncData(comments);
    switch (arg.target) {
      case CommentTarget.article:
        break;
      case CommentTarget.post:
        ref.read(postsViewModelProvider.notifier).setCommentsCount(arg.id, comments.length);
    }
  }
}

final commentsViewModelProvider =
    AsyncNotifierProvider.autoDispose.family<CommentsViewModel, List<Comment>, CommentThread>(CommentsViewModel.new);
