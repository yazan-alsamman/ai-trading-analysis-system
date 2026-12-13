import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/database/user_cache_guard.dart';
import '../data/expert_subscribers_repository.dart';
import '../models/expert_subscriber.dart';
import '../models/expert_subscription.dart';

/// فلاتر شاشة المشتركين (R6e). Active أول (الافتراضي)؛ All = ما في `status`.
enum SubscribersFilter {
  active(SubscriptionStatus.active),
  trialing(SubscriptionStatus.trialing),
  pastDue(SubscriptionStatus.pastDue),
  canceled(SubscriptionStatus.canceled),
  expired(SubscriptionStatus.expired),
  all(null);

  const SubscribersFilter(this.status);

  /// null = الكل
  final SubscriptionStatus? status;
}

/// الفلتر المختار (لكل حساب؛ فتح الشاشة من جديد = Active)
final subscribersFilterProvider = StateProvider.autoDispose<SubscribersFilter>((ref) {
  ref.watch(cacheOwnerProvider);
  return SubscribersFilter.active;
});

/// الخادم قال 403 لـ `/me/subscribers` (ما عاد خبير): مدخل الشاشة بينخفى
/// بلوحة الخبير. لكل حساب.
final expertSubscribersForbiddenProvider = StateProvider<bool>((ref) {
  ref.watch(cacheOwnerProvider);
  return false;
});

@immutable
final class ExpertSubscribersState {
  const ExpertSubscribersState({
    this.items = const [],
    this.total = 0,
    this.nextOffset = 0,
    this.hasMore = false,
    this.loadingMore = false,
    this.moreFailed = false,
    this.forbidden = false,
  });

  const ExpertSubscribersState.forbidden() : this(forbidden: true);

  final List<ExpertSubscriber> items;
  final int total;
  final int nextOffset;
  final bool hasMore;
  final bool loadingMore;

  /// الصفحة الجاية فشلت: "Try again" تحت (ولا إعادة تلقائية)
  final bool moreFailed;

  /// 403: رسالة هادية بالشاشة
  final bool forbidden;

  ExpertSubscribersState copyWith({
    List<ExpertSubscriber>? items,
    int? total,
    int? nextOffset,
    bool? hasMore,
    bool? loadingMore,
    bool? moreFailed,
  }) =>
      ExpertSubscribersState(
        items: items ?? this.items,
        total: total ?? this.total,
        nextOffset: nextOffset ?? this.nextOffset,
        hasMore: hasMore ?? this.hasMore,
        loadingMore: loadingMore ?? this.loadingMore,
        moreFailed: moreFailed ?? this.moreFailed,
        forbidden: forbidden,
      );
}

/// قائمة مشتركين لفلتر واحد (R6e): أول صفحة (50) لما ينفتح الفلتر، الجاية لما
/// توصل لآخر القائمة (طلب واحد بنفس الوقت، بلا تكرار)، السحب = من الأول.
/// 403 = [ExpertSubscribersState.forbidden] + [expertSubscribersForbiddenProvider].
class ExpertSubscribersViewModel extends AutoDisposeFamilyAsyncNotifier<ExpertSubscribersState, SubscribersFilter> {
  Future<void>? _more;

  ExpertSubscribersRepository get _repo => ref.read(expertSubscribersRepositoryProvider);

  @override
  Future<ExpertSubscribersState> build(SubscribersFilter filter) {
    ref.watch(expertSubscribersRepositoryProvider);
    _more = null;
    return _first();
  }

  Future<ExpertSubscribersState> _first() async {
    try {
      final page = await _repo.page(status: arg.status, offset: 0);
      return ExpertSubscribersState(
        items: page.items,
        total: page.total,
        nextOffset: page.nextOffset,
        hasMore: page.hasMore,
      );
    } on ExpertSubscribersForbiddenException {
      ref.read(expertSubscribersForbiddenProvider.notifier).state = true;
      return const ExpertSubscribersState.forbidden();
    }
  }

  /// السحب: أول صفحة من جديد. الفشل بيخلّي القائمة القديمة (إذا في) وبيوصل للمنادي.
  Future<void> refresh() async {
    _more = null;
    final previous = state.valueOrNull;
    try {
      state = AsyncData(await _first());
    } catch (error, stack) {
      if (previous == null) state = AsyncError(error, stack);
      rethrow;
    }
  }

  Future<void> loadMore() {
    final current = state.valueOrNull;
    if (current == null || current.forbidden || !current.hasMore || current.moreFailed) return Future.value();
    return _more ??= _loadMore(current).whenComplete(() => _more = null);
  }

  Future<void> retryMore() {
    final current = state.valueOrNull;
    if (current == null || !current.moreFailed) return Future.value();
    state = AsyncData(current.copyWith(moreFailed: false));
    return loadMore();
  }

  Future<void> _loadMore(ExpertSubscribersState current) async {
    state = AsyncData(current.copyWith(loadingMore: true));
    try {
      final page = await _repo.page(status: arg.status, offset: current.nextOffset);
      final known = {for (final s in current.items) s.id};
      state = AsyncData(current.copyWith(
        items: [...current.items, for (final s in page.items) if (!known.contains(s.id)) s],
        total: page.total,
        nextOffset: page.nextOffset,
        hasMore: page.hasMore && page.nextOffset > current.nextOffset,
        loadingMore: false,
      ));
    } on ExpertSubscribersForbiddenException {
      ref.read(expertSubscribersForbiddenProvider.notifier).state = true;
      state = const AsyncData(ExpertSubscribersState.forbidden());
    } catch (_) {
      state = AsyncData(current.copyWith(loadingMore: false, moreFailed: true));
    }
  }
}

final expertSubscribersViewModelProvider =
    AsyncNotifierProvider.autoDispose.family<ExpertSubscribersViewModel, ExpertSubscribersState, SubscribersFilter>(
        ExpertSubscribersViewModel.new);
