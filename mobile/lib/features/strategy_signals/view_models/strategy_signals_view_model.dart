import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/database/user_cache_guard.dart';
import '../data/strategy_signals_repository.dart';
import '../models/strategy_signals_failure.dart';
import '../models/strategy_signals_models.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-07: "إشارات استراتيجياتي" (الأحدث أول) + خطة كل إشارة إذا في
// ═══════════════════════════════════════════════════════════
//
// الإشارات صفحات 20 (`/signals?mine=true`). الخطط (`/me/signal-plans`) مرتّبة
// بنفس الترتيب (وقت الشمعة، الأحدث أول)، فمنمشي فيها مع الإشارات: بعد كل صفحة
// إشارات منجيب خطط لحد ما نوصل لأقدم شمعة بالصفحة (100 بالطلب، 3 طلبات أقصى).
// الخادم ما عندو فلتر `signal_id` / `until` (Backend ask بالـ PR).
// فشل الخطط ما بيوقّع القائمة: الإشارات بتنعرض بلا خطط + سطر هادي.

/// أقصى طلبات خطط لكل صفحة إشارات
const int kPlanRequestsPerPage = 3;

@immutable
final class StrategySignalsState {
  const StrategySignalsState({
    required this.items,
    required this.plans,
    required this.total,
    required this.nextOffset,
    this.plansFailed = false,
    this.loadingMore = false,
    this.loadMoreError,
  });

  final List<LiveSignal> items;

  /// signal_id → خطط الإشارة (وحدة لكل تفعيل)
  final Map<String, List<SignalPlan>> plans;
  final int total;
  final int nextOffset;

  /// الخطط ما انحمّلت (الإشارات ظاهرة بلاها)
  final bool plansFailed;
  final bool loadingMore;
  final Object? loadMoreError;

  bool get hasMore => nextOffset < total;

  SignalPlan? planFor(String signalId) => plans[signalId]?.firstOrNull;

  StrategySignalsState copyWith({
    List<LiveSignal>? items,
    Map<String, List<SignalPlan>>? plans,
    int? total,
    int? nextOffset,
    bool? plansFailed,
    bool? loadingMore,
    Object? loadMoreError,
    bool clearLoadMoreError = false,
  }) =>
      StrategySignalsState(
        items: items ?? this.items,
        plans: plans ?? this.plans,
        total: total ?? this.total,
        nextOffset: nextOffset ?? this.nextOffset,
        plansFailed: plansFailed ?? this.plansFailed,
        loadingMore: loadingMore ?? this.loadingMore,
        loadMoreError: clearLoadMoreError ? null : (loadMoreError ?? this.loadMoreError),
      );
}

class StrategySignalsViewModel extends AutoDisposeAsyncNotifier<StrategySignalsState> {
  // مكان الخطط (بيتصفّر مع كل صفحة أولى)
  int _plansOffset = 0;
  bool _plansDone = false;
  DateTime? _plansOldest;

  StrategySignalsRepository get _repo => ref.read(strategySignalsRepositoryProvider);

  @override
  Future<StrategySignalsState> build() async {
    ref.watch(cacheOwnerProvider);
    return _first(ref.watch(strategySignalsRepositoryProvider));
  }

  Future<StrategySignalsState> _first(StrategySignalsRepository repo) async {
    _plansOffset = 0;
    _plansDone = false;
    _plansOldest = null;
    final LivePage<LiveSignal> page;
    try {
      page = await repo.signals();
    } catch (error) {
      throw strategySignalsFailureFrom(error);
    }
    final plans = <String, List<SignalPlan>>{};
    final ok = await _fillPlans(repo, page.items, plans);
    return StrategySignalsState(
      items: page.items,
      plans: plans,
      total: page.total,
      nextOffset: page.nextOffset,
      plansFailed: !ok,
    );
  }

  /// خطط لحد أقدم شمعة بـ [signals]. false = فشل طلب (الموجود بيضل).
  Future<bool> _fillPlans(StrategySignalsRepository repo, List<LiveSignal> signals, Map<String, List<SignalPlan>> into) async {
    if (signals.isEmpty) return true;
    final oldest = signals.map((s) => s.barTime).reduce((a, b) => a.isBefore(b) ? a : b);
    var requests = 0;
    while (!_plansDone && requests < kPlanRequestsPerPage) {
      if (_plansOldest case final seen? when seen.isBefore(oldest)) break;
      final LivePage<SignalPlan> page;
      try {
        page = await repo.plans(offset: _plansOffset);
      } catch (_) {
        return false;
      }
      requests++;
      for (final plan in page.items) {
        final list = into.putIfAbsent(plan.signal.id, () => []);
        if (!list.any((p) => p.id == plan.id)) list.add(plan);
      }
      _plansOffset = page.nextOffset;
      _plansDone = !page.hasMore || page.items.isEmpty;
      if (page.items.isNotEmpty) _plansOldest = page.items.last.signal.barTime;
    }
    return true;
  }

  Future<void> loadMore() async {
    final current = state.valueOrNull;
    if (current == null || !current.hasMore || current.loadingMore) return;
    state = AsyncData(current.copyWith(loadingMore: true, clearLoadMoreError: true));
    try {
      final page = await _repo.signals(offset: current.nextOffset);
      final seen = {for (final s in current.items) s.id};
      final fresh = [for (final s in page.items) if (!seen.contains(s.id)) s];
      final plans = {for (final e in current.plans.entries) e.key: [...e.value]};
      final ok = await _fillPlans(_repo, fresh, plans);
      state = AsyncData(current.copyWith(
        items: [...current.items, ...fresh],
        plans: plans,
        total: page.total,
        nextOffset: page.nextOffset,
        plansFailed: current.plansFailed || !ok,
        loadingMore: false,
      ));
    } catch (error) {
      state = AsyncData(current.copyWith(loadingMore: false, loadMoreError: strategySignalsFailureFrom(error)));
    }
  }

  /// السحب للتحديث: الصفحة الأولى من جديد. فشل مع قائمة ظاهرة = القائمة بتضل
  /// والخطأ بيرجع للمتصل (snackbar)؛ بلا قائمة = حالة الخطأ بالشاشة.
  Future<void> refresh() async {
    if (!state.hasValue) {
      ref.invalidateSelf();
      await future.then((_) {}, onError: (Object _) {});
      return;
    }
    state = AsyncData(await _first(_repo));
  }
}

final strategySignalsViewModelProvider =
    AsyncNotifierProvider.autoDispose<StrategySignalsViewModel, StrategySignalsState>(StrategySignalsViewModel.new);
