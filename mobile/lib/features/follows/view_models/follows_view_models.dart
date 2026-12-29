import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_exception.dart';
import '../../community/data/posts_repository.dart';
import '../../community/models/post.dart';
import '../../community/view_models/posts_view_model.dart';
import '../data/follows_repository.dart';
import '../models/follow_models.dart';

/// ما في اتصال: ما منبعت طلب (نفس شكل خطأ الشبكة، فالرسائل وحدة)
void _requireOnline(Ref ref) {
  if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
    throw const ApiException(ApiErrorKind.network, message: 'Offline');
  }
}

// ── الملف العام ───────────────────────────────────────────

/// `GET /users/{id}/profile`
final publicProfileProvider = FutureProvider.autoDispose.family<PublicProfile, String>((ref, userId) async {
  final repo = ref.watch(followsRepositoryProvider);
  _requireOnline(ref);
  return repo.profile(userId);
});

/// هالمعرّف = الحساب الداخل؟ (ملفك: بلا زر متابعة، الخادم بيرجع 400)
final isMeProvider = Provider.autoDispose.family<bool, String>(
  (ref, userId) => ref.watch(cacheOwnerProvider) == userId,
);

// ── حالة المتابعة (متفائلة) ───────────────────────────────

/// حالة المتابعة لكل شخص غيّرتها بهالجلسة (فوق قيمة الملف): الملف العام
/// وملف الخبير بيقروا من هون، فالزر نفسه بالشاشتين. حساب تاني = فاضي.
///
/// [toggle] متفائل: الزر والعدد بيتغيّروا فورًا، والخطأ بيرجّع القديم
/// وبيوصل للمنادي (snackbar). ضغطة تانية والطلب ماشي بتنتجاهل.
class FollowStatesNotifier extends Notifier<Map<String, FollowStatus>> {
  final Set<String> _pending = {};

  @override
  Map<String, FollowStatus> build() {
    ref.watch(cacheOwnerProvider);
    _pending.clear();
    return const {};
  }

  bool isPending(String userId) => _pending.contains(userId);

  /// false = في طلب ماشي لهالشخص (ما انبعت شي)
  Future<bool> toggle(String userId, FollowStatus current) async {
    if (_pending.contains(userId)) return false;
    _requireOnline(ref);
    final repo = ref.read(followsRepositoryProvider);
    final previous = state[userId];
    final follow = !current.following;
    _pending.add(userId);
    _set(userId, FollowStatus(
      following: follow,
      followersCount: (current.followersCount + (follow ? 1 : -1)).clamp(0, 1 << 31),
    ));
    try {
      final result = follow ? await repo.follow(userId) : await repo.unfollow(userId);
      _set(userId, result);
      // العدّادات بتبويب حسابي + "أتابعهم" + منشورات المتابعين بس
      ref
        ..invalidate(myFollowCountsProvider)
        ..invalidate(followListProvider(FollowListKind.following))
        ..invalidate(authorPostsProvider(userId));
      if (ref.read(postsScopeProvider) == PostsScope.following) ref.invalidate(postsViewModelProvider);
      return true;
    } catch (_) {
      final next = {...state};
      if (previous == null) {
        next.remove(userId);
      } else {
        next[userId] = previous;
      }
      state = next;
      rethrow;
    } finally {
      _pending.remove(userId);
    }
  }

  void _set(String userId, FollowStatus status) => state = {...state, userId: status};
}

final followStatesProvider =
    NotifierProvider<FollowStatesNotifier, Map<String, FollowStatus>>(FollowStatesNotifier.new);

/// الحالة المعروضة لشخص: يلي غيّرتها بهالجلسة، وإلا من [base] (الملف)
FollowStatus? watchFollowStatus(WidgetRef ref, String userId, FollowStatus? base) =>
    ref.watch(followStatesProvider.select((states) => states[userId])) ?? base;

// ── عدّاداتي (تبويب حسابي) ───────────────────────────────

/// "أتابعهم N" و"يتابعونني N": من ملفك العام (`GET /users/{me}/profile`)
typedef MyFollowCounts = ({int following, int followers});

final myFollowCountsProvider = FutureProvider.autoDispose<MyFollowCounts>((ref) async {
  final me = ref.watch(cacheOwnerProvider);
  final repo = ref.watch(followsRepositoryProvider);
  if (me.isEmpty) throw const ApiException(ApiErrorKind.unauthorized);
  _requireOnline(ref);
  final profile = await repo.profile(me);
  return (following: profile.followingCount, followers: profile.followersCount);
});

// ── القائمتين (صفحات) ─────────────────────────────────────

@immutable
final class FollowListState {
  const FollowListState({
    required this.items,
    required this.hasMore,
    required this.nextOffset,
    required this.total,
    this.loadingMore = false,
    this.loadMoreFailed = false,
  });

  final List<FollowEntry> items;
  final bool hasMore;
  final int nextOffset;
  final int total;
  final bool loadingMore;
  final bool loadMoreFailed;

  FollowListState copyWith({
    List<FollowEntry>? items,
    bool? hasMore,
    int? nextOffset,
    int? total,
    bool? loadingMore,
    bool? loadMoreFailed,
  }) =>
      FollowListState(
        items: items ?? this.items,
        hasMore: hasMore ?? this.hasMore,
        nextOffset: nextOffset ?? this.nextOffset,
        total: total ?? this.total,
        loadingMore: loadingMore ?? this.loadingMore,
        loadMoreFailed: loadMoreFailed ?? this.loadMoreFailed,
      );
}

/// "أتابعهم" / "يتابعونني": صفحات (طلب واحد بالمرة؛ الفشل = زر "حاول مجددًا")
class FollowListViewModel extends AutoDisposeFamilyAsyncNotifier<FollowListState, FollowListKind> {
  var _generation = 0;

  @override
  Future<FollowListState> build(FollowListKind kind) async {
    final repo = ref.watch(followsRepositoryProvider);
    ++_generation;
    _requireOnline(ref);
    final page = await repo.list(kind, offset: 0);
    return FollowListState(items: page.items, hasMore: page.hasMore, nextOffset: page.nextOffset, total: page.total);
  }

  Future<void> refresh() async {
    _requireOnline(ref);
    final generation = ++_generation;
    final page = await ref.read(followsRepositoryProvider).list(arg, offset: 0);
    if (generation != _generation) return;
    state = AsyncData(
      FollowListState(items: page.items, hasMore: page.hasMore, nextOffset: page.nextOffset, total: page.total),
    );
  }

  Future<void> loadMore() async {
    final current = state.valueOrNull;
    if (current == null || !current.hasMore || current.loadingMore) return;
    final generation = _generation;
    state = AsyncData(current.copyWith(loadingMore: true, loadMoreFailed: false));
    try {
      _requireOnline(ref);
      final page = await ref.read(followsRepositoryProvider).list(arg, offset: current.nextOffset);
      if (generation != _generation) return;
      final ids = {for (final e in current.items) e.userId};
      state = AsyncData(current.copyWith(
        items: [...current.items, for (final e in page.items) if (ids.add(e.userId)) e],
        hasMore: page.hasMore,
        nextOffset: page.nextOffset,
        total: page.total,
        loadingMore: false,
        loadMoreFailed: false,
      ));
    } catch (_) {
      if (generation != _generation) return;
      state = AsyncData(current.copyWith(loadingMore: false, loadMoreFailed: true));
    }
  }
}

final followListProvider =
    AsyncNotifierProvider.autoDispose.family<FollowListViewModel, FollowListState, FollowListKind>(
  FollowListViewModel.new,
);

// ── منشورات شخص (الملف العام) ─────────────────────────────

/// منشورات شخص (`GET /posts?author_id=`): صفحات + إعجاب متفائل بيرجع لو فشل.
/// نفس شكل [PostsFeed] تبع الـ feed.
class AuthorPostsViewModel extends AutoDisposeFamilyAsyncNotifier<PostsFeed, String> {
  var _generation = 0;
  final Set<String> _liking = {};

  @override
  Future<PostsFeed> build(String userId) async {
    final repo = ref.watch(followsRepositoryProvider);
    ++_generation;
    _requireOnline(ref);
    final page = await repo.authorPosts(userId, offset: 0);
    return PostsFeed(items: page.items, hasMore: page.hasMore, nextOffset: page.nextOffset);
  }

  Future<void> loadMore() async {
    final feed = state.valueOrNull;
    if (feed == null || !feed.hasMore || feed.loadingMore) return;
    final generation = _generation;
    state = AsyncData(feed.copyWith(loadingMore: true, loadMoreFailed: false));
    try {
      _requireOnline(ref);
      final page = await ref.read(followsRepositoryProvider).authorPosts(arg, offset: feed.nextOffset);
      if (generation != _generation) return;
      final current = state.valueOrNull ?? feed;
      final ids = {for (final p in current.items) p.id};
      final added = [for (final p in page.items) if (ids.add(p.id)) p];
      state = AsyncData(current.copyWith(
        items: added.isEmpty ? null : [...current.items, ...added],
        listChanged: added.isNotEmpty,
        hasMore: page.hasMore,
        nextOffset: page.nextOffset,
        loadingMore: false,
      ));
    } catch (_) {
      if (generation != _generation) return;
      final current = state.valueOrNull ?? feed;
      state = AsyncData(current.copyWith(loadingMore: false, loadMoreFailed: true));
    }
  }

  Future<void> toggleLike(String postId) async {
    final post = state.valueOrNull?.byId(postId);
    if (post == null || _liking.contains(postId)) return;
    _requireOnline(ref);
    final repo = ref.read(postsRepositoryProvider);
    _liking.add(postId);
    final liked = !post.likedByMe;
    _replace(post.copyWith(likedByMe: liked, likesCount: (post.likesCount + (liked ? 1 : -1)).clamp(0, 1 << 31)));
    try {
      final result = liked ? await repo.like(postId) : await repo.unlike(postId);
      final current = state.valueOrNull?.byId(postId);
      if (current != null) _replace(current.copyWith(likedByMe: result.liked, likesCount: result.likesCount));
    } catch (_) {
      final current = state.valueOrNull?.byId(postId);
      if (current != null) _replace(current.copyWith(likedByMe: post.likedByMe, likesCount: post.likesCount));
      rethrow;
    } finally {
      _liking.remove(postId);
    }
  }

  void _replace(Post post) {
    final feed = state.valueOrNull;
    if (feed == null) return;
    state = AsyncData(feed.copyWith(items: [for (final p in feed.items) p.id == post.id ? post : p]));
  }
}

final authorPostsProvider = AsyncNotifierProvider.autoDispose.family<AuthorPostsViewModel, PostsFeed, String>(
  AuthorPostsViewModel.new,
);
