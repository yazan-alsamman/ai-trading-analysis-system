import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/database/user_cache_guard.dart';
import '../data/custom_strategies_repository.dart';
import '../models/custom_strategy_models.dart';
import 'custom_strategies_providers.dart';
import 'strategy_lab_providers.dart';

// ═══════════════════════════════════════════════════════════
// Prompt 15: «استراتيجيات المجتمع» (`GET /custom-strategies/public`): صفحات
// (طلب واحد بالمرة؛ فشل الصفحة التالية = زر «حاول مجددًا»)، الأحدث تعديلًا
// أولًا متل الخادم. بلا اتصال = ولا طلب (نفس قاعدة المختبر).
// ═══════════════════════════════════════════════════════════

@immutable
final class CommunityStrategiesState {
  const CommunityStrategiesState({
    required this.items,
    required this.hasMore,
    required this.nextOffset,
    required this.total,
    this.loadingMore = false,
    this.loadMoreFailed = false,
  });

  final List<PublicStrategy> items;
  final bool hasMore;
  final int nextOffset;
  final int total;
  final bool loadingMore;
  final bool loadMoreFailed;

  CommunityStrategiesState copyWith({
    List<PublicStrategy>? items,
    bool? hasMore,
    int? nextOffset,
    int? total,
    bool? loadingMore,
    bool? loadMoreFailed,
  }) =>
      CommunityStrategiesState(
        items: items ?? this.items,
        hasMore: hasMore ?? this.hasMore,
        nextOffset: nextOffset ?? this.nextOffset,
        total: total ?? this.total,
        loadingMore: loadingMore ?? this.loadingMore,
        loadMoreFailed: loadMoreFailed ?? this.loadMoreFailed,
      );

  static CommunityStrategiesState fromPage(PublicStrategyPage page) => CommunityStrategiesState(
        items: page.items,
        hasMore: page.hasMore,
        nextOffset: page.nextOffset,
        total: page.total,
      );
}

class CommunityStrategiesViewModel extends AutoDisposeAsyncNotifier<CommunityStrategiesState> {
  var _generation = 0;

  CustomStrategiesRepository get _repo => ref.read(customStrategiesRepositoryProvider);

  void _requireOnline() {
    if (!ref.read(labConnectionProvider).online) throw kCustomOffline;
  }

  @override
  Future<CommunityStrategiesState> build() async {
    ref.watch(cacheOwnerProvider);
    final repo = ref.watch(customStrategiesRepositoryProvider);
    // رجوع الاتصال / التطبيق وما في قائمة = تحميل واحد (القائمة يلي انحمّلت بتضل)
    ref.listen<int>(labConnectionProvider.select((c) => c.epoch), (_, __) {
      if (state.hasError) ref.invalidateSelf();
    });
    ++_generation;
    _requireOnline();
    return CommunityStrategiesState.fromPage(await repo.publicList());
  }

  /// سحب للتحديث: الخطأ بيوصل للمنادي (القائمة بتضل)
  Future<void> refresh() async {
    _requireOnline();
    final generation = ++_generation;
    final page = await _repo.publicList();
    if (generation != _generation) return;
    state = AsyncData(CommunityStrategiesState.fromPage(page));
  }

  Future<void> loadMore() async {
    final current = state.valueOrNull;
    if (current == null || !current.hasMore || current.loadingMore) return;
    final generation = _generation;
    state = AsyncData(current.copyWith(loadingMore: true, loadMoreFailed: false));
    try {
      _requireOnline();
      final page = await _repo.publicList(offset: current.nextOffset);
      if (generation != _generation) return;
      final ids = {for (final s in current.items) s.id};
      state = AsyncData(current.copyWith(
        items: [...current.items, for (final s in page.items) if (ids.add(s.id)) s],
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

final communityStrategiesProvider =
    AsyncNotifierProvider.autoDispose<CommunityStrategiesViewModel, CommunityStrategiesState>(
  CommunityStrategiesViewModel.new,
);

/// نسخ ماشي لهالاستراتيجية العامة (الزر بيصير «جارٍ النسخ» ومعطّل)
final cloningPublicProvider = StateProvider.autoDispose<Set<String>>((ref) => const {});
