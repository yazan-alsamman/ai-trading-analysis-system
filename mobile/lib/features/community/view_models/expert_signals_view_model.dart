import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../data/expert_signals_repository.dart';
import '../models/expert_signal.dart';

@immutable
final class ExpertSignalsState {
  const ExpertSignalsState({
    this.items = const [],
    this.hasMore = false,
    this.nextOffset = 0,
    this.loadingMore = false,
    this.moreFailed = false,
    this.locked = false,
  });

  /// 403 (مش مشترك بـ `signals_feed`): الحالة المقفولة
  const ExpertSignalsState.locked() : this(locked: true);

  final List<ExpertSignal> items;
  final bool hasMore;
  final int nextOffset;
  final bool loadingMore;

  /// الصفحة الجاية فشلت: "Try again" تحت (ولا إعادة تلقائية)
  final bool moreFailed;
  final bool locked;

  ExpertSignalsState copyWith({
    List<ExpertSignal>? items,
    bool? hasMore,
    int? nextOffset,
    bool? loadingMore,
    bool? moreFailed,
  }) =>
      ExpertSignalsState(
        items: items ?? this.items,
        hasMore: hasMore ?? this.hasMore,
        nextOffset: nextOffset ?? this.nextOffset,
        loadingMore: loadingMore ?? this.loadingMore,
        moreFailed: moreFailed ?? this.moreFailed,
        locked: locked,
      );
}

/// تبويب "Signals" بملف الخبير (R6c): أول صفحة لما ينفتح التبويب، الجاية لما
/// توصل لآخر القائمة (طلب واحد بنفس الوقت، بلا تكرار)، والسحب = من الأول.
/// 403 = [ExpertSignalsState.locked]. ما في كاش offline (الخطأ = حالة offline).
class ExpertSignalsViewModel extends AutoDisposeFamilyAsyncNotifier<ExpertSignalsState, String> {
  Future<void>? _more;

  @override
  Future<ExpertSignalsState> build(String expertId) async {
    _more = null;
    try {
      final page = await ref.watch(expertSignalsRepositoryProvider).page(expertId, offset: 0);
      return ExpertSignalsState(items: page.items, hasMore: page.hasMore, nextOffset: page.nextOffset);
    } on ExpertSignalsLockedException {
      return const ExpertSignalsState.locked();
    }
  }

  Future<void> loadMore() {
    final current = state.valueOrNull;
    if (current == null || current.locked || !current.hasMore || current.moreFailed) return Future.value();
    return _more ??= _loadMore(current).whenComplete(() => _more = null);
  }

  Future<void> retryMore() {
    final current = state.valueOrNull;
    if (current == null || !current.moreFailed) return Future.value();
    state = AsyncData(current.copyWith(moreFailed: false));
    return loadMore();
  }

  Future<void> _loadMore(ExpertSignalsState current) async {
    state = AsyncData(current.copyWith(loadingMore: true));
    try {
      final page = await ref.read(expertSignalsRepositoryProvider).page(arg, offset: current.nextOffset);
      final known = {for (final s in current.items) s.id};
      state = AsyncData(current.copyWith(
        items: [...current.items, for (final s in page.items) if (!known.contains(s.id)) s],
        hasMore: page.hasMore && page.items.isNotEmpty,
        nextOffset: page.nextOffset,
        loadingMore: false,
      ));
    } on ExpertSignalsLockedException {
      state = const AsyncData(ExpertSignalsState.locked());
    } catch (_) {
      state = AsyncData(current.copyWith(loadingMore: false, moreFailed: true));
    }
  }
}

final expertSignalsViewModelProvider =
    AsyncNotifierProvider.autoDispose.family<ExpertSignalsViewModel, ExpertSignalsState, String>(
        ExpertSignalsViewModel.new);
