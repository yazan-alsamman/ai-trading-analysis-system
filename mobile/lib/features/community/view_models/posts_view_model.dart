import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/shell/shell_tab.dart';
import '../../../core/data/app_lifecycle.dart';
import '../../../core/data/deferred_commits.dart';
import '../../../core/data/low_data_mode.dart';
import '../../../core/data/network_status.dart';
import '../../../core/network/api_exception.dart';
import '../data/posts_repository.dart';
import '../models/post.dart';

/// الطلب ما انبعت لأنو الجهاز بدون اتصال (تحميل، نشر، إعجاب، حذف، بلاغ)
final class PostsOfflineException implements Exception {
  const PostsOfflineException();
}

/// الـ feed المحمّل: المنشورات + الصفحات. [version] بيزيد بس لما تتغيّر
/// القائمة نفسها (إضافة / حذف / ترتيب)، مش لما يتغيّر منشور واحد (إعجاب،
/// عدد تعليقات): القائمة ما بتنبنى كلها، البطاقة المتغيّرة بس ([byId]).
final class PostsFeed {
  PostsFeed({
    required this.items,
    required this.hasMore,
    required this.nextOffset,
    this.version = 0,
    this.loadingMore = false,
    this.loadMoreFailed = false,
  });

  final List<Post> items;
  final bool hasMore;
  final int nextOffset;
  final int version;
  final bool loadingMore;

  /// آخر "صفحة كمان" فشلت: ما في طلب تلقائي تاني، زر "Try again" بس
  final bool loadMoreFailed;

  late final Map<String, Post> _byId = {for (final p in items) p.id: p};

  Post? byId(String id) => _byId[id];

  PostsFeed copyWith({
    List<Post>? items,
    bool? hasMore,
    int? nextOffset,
    bool listChanged = false,
    bool? loadingMore,
    bool? loadMoreFailed,
  }) =>
      PostsFeed(
        items: items ?? this.items,
        hasMore: hasMore ?? this.hasMore,
        nextOffset: nextOffset ?? this.nextOffset,
        version: listChanged ? version + 1 : version,
        loadingMore: loadingMore ?? this.loadingMore,
        loadMoreFailed: loadMoreFailed ?? this.loadMoreFailed,
      );
}

/// ViewModel قسم Posts بتبويب Community (R6b: الخادم دايمًا).
///
/// - صفحات: [loadMore] قرب آخر القائمة، طلب واحد بنفس الوقت (المكرّر بينشال)؛
///   سحب للتحديث مرتين ورا بعض: الأقدم بينرمى.
/// - الإعجاب متفائل وبيرجع لو فشل؛ ضغطة تانية والطلب الأول ماشي بتنتجاهل.
/// - حذف منشورك = [DeferredCommits]: بيختفي فورًا، الـ DELETE بيستنّى إغلاق
///   الـ snackbar / الخلفية، والـ Undo بيلغيه (ما منعيد النشر أبدًا).
/// - البلاغ مرة وحدة لكل منشور.
/// - بدون اتصال: ما في طلب ([PostsOfflineException])، المنشورات مش محفوظة
///   (H5b): أول تحميل بيطلع حالة "offline"، وبيرجع يحمّل لحالو.
class PostsViewModel extends AsyncNotifier<PostsFeed> {
  var _generation = 0;
  var _scope = PostsScope.all;
  final Set<String> _liking = {};
  final Set<String> _reporting = {};
  bool _creating = false;
  final Set<String> _editing = {};
  final DeferredCommits _pendingDeletes = DeferredCommits();

  /// مكان كل منشور محذوف لسّا ما انبعت (للـ Undo)
  final Map<String, int> _removedAt = {};

  PostsRepository get _repo => ref.read(postsRepositoryProvider);

  @override
  Future<PostsFeed> build() async {
    final repo = ref.watch(postsRepositoryProvider);
    // نطاق الـ feed ("الكل" / "من أتابعهم"): تبديله = تحميل من جديد
    _scope = ref.watch(postsScopeProvider);
    // H5b: بالـ Low data mode بيستنّى لحد ما تبويب Community يبيّن
    reloadWhenBackOnline(
      ref,
      tab: ShellTab.community,
      needed: () => state.error is PostsOfflineException,
      reload: ref.invalidateSelf,
    );
    // الحذف المأجّل: التطبيق بالخلفية / حساب تاني / إعادة بناء → بينبعت هلق
    ref.listen<bool>(appActiveProvider, (_, active) {
      if (!active) commitPendingRemovals();
    });
    ref.onDispose(_pendingDeletes.commitAll);
    ++_generation;
    _requireOnline();
    final page = await repo.page(offset: 0, scope: _scope);
    return PostsFeed(items: _visible(page.items), hasMore: page.hasMore, nextOffset: page.nextOffset);
  }

  List<Post> _visible(Iterable<Post> posts) => [for (final p in posts) if (!_pendingDeletes.isPending(p.id)) p];

  void _requireOnline() {
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) throw const PostsOfflineException();
  }

  Future<void> refresh() async {
    _requireOnline();
    final generation = ++_generation;
    final page = await _repo.page(offset: 0, scope: _scope);
    if (generation != _generation) return;
    state = AsyncData(PostsFeed(
      items: _visible(page.items),
      hasMore: page.hasMore,
      nextOffset: page.nextOffset,
      version: (state.valueOrNull?.version ?? 0) + 1,
    ));
  }

  /// الصفحة الجاية (مرة وحدة بنفس الوقت). صفحة كل عناصرها انرمت → الجاية
  /// فورًا (لحد 3). الفشل = [PostsFeed.loadMoreFailed] (ما في محاولة تلقائية تانية).
  Future<void> loadMore() async {
    final feed = state.valueOrNull;
    if (feed == null || !feed.hasMore || feed.loadingMore) return;
    final generation = _generation;
    state = AsyncData(feed.copyWith(loadingMore: true, loadMoreFailed: false));
    try {
      _requireOnline();
      var offset = feed.nextOffset;
      for (var attempt = 0; attempt < 3; attempt++) {
        final page = await _repo.page(offset: offset, scope: _scope);
        if (generation != _generation) return;
        final current = state.valueOrNull ?? feed;
        final ids = {for (final p in current.items) p.id};
        final added = [for (final p in _visible(page.items)) if (ids.add(p.id)) p];
        offset = page.nextOffset;
        final done = added.isNotEmpty || !page.hasMore || attempt == 2;
        state = AsyncData(current.copyWith(
          items: added.isEmpty ? null : [...current.items, ...added],
          listChanged: added.isNotEmpty,
          hasMore: page.hasMore,
          nextOffset: page.nextOffset,
          loadingMore: !done,
        ));
        if (done) return;
      }
    } catch (_) {
      if (generation != _generation) return;
      final current = state.valueOrNull ?? feed;
      state = AsyncData(current.copyWith(loadingMore: false, loadMoreFailed: true));
    }
  }

  bool get isCreating => _creating;

  /// false = فاضي / أطول من الحد / في نشر جاري. بدون اتصال: [PostsOfflineException].
  /// أي فشل تاني (403 / 429 / 422) بيوصل للمنادي (الـ sheet بيعرضه وبيخلّي النص).
  Future<bool> create(String body, {String? instrumentId, PostVisibility visibility = PostVisibility.public}) async {
    final trimmed = body.trim();
    if (_creating || trimmed.isEmpty || trimmed.length > kPostMaxLength) return false;
    _requireOnline();
    _creating = true;
    try {
      final post = await _repo.create(body: trimmed, instrumentId: instrumentId, visibility: visibility);
      final feed = state.valueOrNull;
      if (feed != null) {
        state = AsyncData(feed.copyWith(
          items: [post, ...feed.items.where((p) => p.id != post.id)],
          nextOffset: feed.nextOffset + 1,
          listChanged: true,
        ));
      }
      return true;
    } finally {
      _creating = false;
    }
  }

  /// تعديل منشورك: [changes] بس. فاضي = ما في طلب (بيرجّع المنشور كما هو).
  /// النجاح بيبدّل المنشور بالـ feed (وبيحافظ عـ "Reported" المحلي). 403 (انتهت
  /// المدة / مخفي) = `canEdit` بيصير false فالبند بيختفي، والخطأ بيوصل للمنادي.
  /// null = مش موجود / مش إلك / في تعديل جاري. بدون اتصال: [PostsOfflineException].
  Future<Post?> edit(String postId, PostChanges changes) async {
    final post = _find(postId);
    if (post == null || !post.isOwn || _editing.contains(postId)) return null;
    if (changes.isEmpty) return post;
    _requireOnline();
    _editing.add(postId);
    try {
      final updated = await _repo.update(postId, changes);
      final current = _find(postId);
      final merged = updated.copyWith(reportedByMe: current?.reportedByMe ?? post.reportedByMe);
      if (current != null) _replace(merged);
      return merged;
    } on ApiException catch (e) {
      if (e.kind == ApiErrorKind.forbidden) {
        final current = _find(postId);
        if (current != null) _replace(current.copyWith(canEdit: false));
      }
      rethrow;
    } finally {
      _editing.remove(postId);
    }
  }

  Future<void> toggleLike(String postId) async {
    final post = _find(postId);
    if (post == null || _liking.contains(postId)) return;
    _requireOnline();
    _liking.add(postId);
    final liked = !post.likedByMe;
    _replace(post.copyWith(likedByMe: liked, likesCount: (post.likesCount + (liked ? 1 : -1)).clamp(0, 1 << 31)));
    try {
      final result = liked ? await _repo.like(postId) : await _repo.unlike(postId);
      final current = _find(postId);
      if (current != null) _replace(current.copyWith(likedByMe: result.liked, likesCount: result.likesCount));
    } catch (_) {
      final current = _find(postId);
      if (current != null) _replace(current.copyWith(likedByMe: post.likedByMe, likesCount: post.likesCount));
      rethrow;
    } finally {
      _liking.remove(postId);
    }
  }

  /// منشورك بيختفي هلق والـ DELETE بيستنّى ([commitRemove] / الخلفية).
  /// null = مش موجود أو مش إلك.
  Post? remove(String postId) {
    final feed = state.valueOrNull;
    final index = feed?.items.indexWhere((p) => p.id == postId) ?? -1;
    if (feed == null || index < 0 || !feed.items[index].isOwn) return null;
    _requireOnline();
    final removed = feed.items[index];
    final repo = _repo;
    state = AsyncData(feed.copyWith(items: [...feed.items]..removeAt(index), listChanged: true));
    _removedAt[postId] = index;
    _pendingDeletes.add(postId, () async {
      _removedAt.remove(postId);
      try {
        await repo.delete(postId);
        final current = state.valueOrNull;
        if (current != null && current.nextOffset > 0) state = AsyncData(current.copyWith(nextOffset: current.nextOffset - 1));
      } catch (_) {
        // ما انحذف: بيرجع مكانه
        _insert(removed, index);
        rethrow;
      }
    });
    return removed;
  }

  /// الـ snackbar تسكّرت بدون Undo → الـ DELETE هلق. الفشل بيرجّع المنشور
  /// وبيوصل للمنادي (رسالة).
  Future<void> commitRemove(String postId) => _pendingDeletes.commit(postId);

  /// التطبيق بالخلفية → كل حذف مأجّل بينبعت هلق
  Future<void> commitPendingRemovals() => _pendingDeletes.commitAll();

  /// Undo: إذا الـ DELETE لسّا ما انبعت بيرجع المنشور (وما بينبعت شي).
  /// بعد ما انبعت ما في استرجاع، وما منعيد نشره.
  bool undoRemove(Post post) {
    final index = _removedAt.remove(post.id);
    if (!_pendingDeletes.cancel(post.id)) return false;
    _insert(post, index ?? 0);
    return true;
  }

  void _insert(Post post, int index) {
    final feed = state.valueOrNull;
    if (feed == null) return;
    final items = [...feed.items]..removeWhere((p) => p.id == post.id);
    items.insert(index.clamp(0, items.length), post);
    state = AsyncData(feed.copyWith(items: items, listChanged: true));
  }

  /// بلاغ عن منشور غيرك. false = منشورك / بلّغت قبل / في بلاغ جاري.
  Future<bool> report(String postId, ReportReason reason) async {
    final post = _find(postId);
    if (post == null || post.isOwn || post.reportedByMe || !_reporting.add(postId)) return false;
    try {
      _requireOnline();
      await _repo.report(postId, reason);
      final current = _find(postId);
      if (current != null) _replace(current.copyWith(reportedByMe: true));
      return true;
    } finally {
      _reporting.remove(postId);
    }
  }

  /// عدد التعليقات بالفرق بعد إضافة / حذف من sheet التعليقات (مش طول القائمة المحمّلة)
  void adjustCommentsCount(String postId, int delta) {
    final post = _find(postId);
    if (post != null) _replace(post.copyWith(commentsCount: (post.commentsCount + delta).clamp(0, 1 << 31)));
  }

  Post? _find(String id) => state.valueOrNull?.byId(id);

  void _replace(Post post) {
    final feed = state.valueOrNull;
    if (feed == null) return;
    state = AsyncData(feed.copyWith(items: [for (final p in feed.items) p.id == post.id ? post : p]));
  }
}

/// نطاق الـ feed المختار: بالذاكرة بس لهالجلسة (ما في تخزين). الافتراضي "الكل".
final postsScopeProvider = StateProvider<PostsScope>((ref) => PostsScope.all);

final postsViewModelProvider = AsyncNotifierProvider<PostsViewModel, PostsFeed>(PostsViewModel.new);

/// منشور واحد من الـ feed - البطاقة بتسمع هون بس، فتغيير منشور بيعيد بناء بطاقته بس
final postByIdProvider = Provider.autoDispose.family<Post?, String>(
  (ref, id) => ref.watch(postsViewModelProvider.select((feed) => feed.valueOrNull?.byId(id))),
);
