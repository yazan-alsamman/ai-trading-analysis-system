import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_exception.dart';
import '../../markets/data/instrument_resolver.dart';
import '../../signals/view_models/ai_setups_view_model.dart';
import '../data/ai_trades_repository.dart';
import '../models/ai_trade.dart';
import '../models/ai_trades_failure.dart';

// ═══════════════════════════════════════════════════════════
// B10: حالة "I took this trade" (تفاصيل الـ setup) و"AI trades I took" (الشاشة)
// ═══════════════════════════════════════════════════════════
//
// - المعروف عن كل setup بهالجلسة: [aiTakesStoreProvider] (من الأخد / التراجع /
//   القائمة)، وإلا `taken` من `GET /ai/setups/{id}/size` (للحالي بس).
// - الأخد والتراجع: طلب واحد بنفس الوقت، بلا اتصال = ولا طلب.
// - القائمة: صفحات 20، "Show more"، طلب واحد بنفس الوقت.

// ── المعروف ─────────────────────────────────────────────────

/// setup_id → الأخد (null = معروف إنو مش مأخود؛ المفتاح ناقص = مش معروف). لكل حساب.
class AiTakesStore extends Notifier<Map<String, AiTake?>> {
  @override
  Map<String, AiTake?> build() {
    ref.watch(cacheOwnerProvider);
    return const {};
  }

  void record(String setupId, AiTake? take) => state = {...state, setupId: take};

  void recordAll(Iterable<AiTrade> trades) {
    if (trades.isEmpty) return;
    state = {...state, for (final t in trades) t.setupId: t.take};
  }
}

final aiTakesStoreProvider = NotifierProvider<AiTakesStore, Map<String, AiTake?>>(AiTakesStore.new);

/// [taken] null = مش معروف (الزر بيطلع: الأخد مرة تانية = 200 بلا تغيير)
typedef AiTakeStatus = ({bool? taken, AiTake? take});

/// أخد المستخدم لـ setup: المعروف بهالجلسة أولًا، وإلا `taken` من `/size` **إذا
/// قسم الحجم طلبه أصلًا** ([live] بس؛ ولا طلب زيادة: بلا حدود / بلا وقف = ولا
/// `/size`). دالة بالـ build (مش provider): بتنعاد مع كل بناء للتفاصيل، فبتلحق
/// طلب الحجم لما يبلّش بعدين.
AiTakeStatus aiTakeStatus(WidgetRef ref, String setupId, {required bool live}) {
  final store = ref.watch(aiTakesStoreProvider);
  if (store.containsKey(setupId)) {
    final take = store[setupId];
    return (taken: take != null, take: take);
  }
  if (!live || !ref.exists(aiSetupSizeProvider(setupId))) return (taken: null, take: null);
  final size = ref.watch(aiSetupSizeProvider(setupId)).valueOrNull;
  if (size is AiSizeReady && size.size.taken != null) return (taken: size.size.taken, take: null);
  return (taken: null, take: null);
}

// ── الأخد والتراجع ───────────────────────────────────────────

/// الحالة = مشغول (طلب ماشي). كل فشل بيطلع [AiTradesFailure].
class AiTakeActions extends AutoDisposeFamilyNotifier<bool, String> {
  @override
  bool build(String setupId) => false;

  void _ensureOnline() {
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
      throw const AiTradesFailure(AiTradesFailureKind.offline);
    }
  }

  /// null = طلب تاني ماشي (الضغطة بتنتجاهل)
  Future<AiTakeResult?> take({double? lots, double? entryPrice}) async {
    if (state) return null;
    _ensureOnline();
    state = true;
    try {
      final result = await ref.read(aiTradesRepositoryProvider).take(arg, lots: lots, entryPrice: entryPrice);
      ref.read(aiTakesStoreProvider.notifier).record(arg, result.take);
      ref.invalidate(aiTradesViewModelProvider);
      return result;
    } catch (error) {
      throw aiTradesFailureFrom(error);
    } finally {
      state = false;
    }
  }

  /// true = انشال، false = أصلًا مش مأخود (404). null = طلب تاني ماشي.
  Future<bool?> untake() async {
    if (state) return null;
    _ensureOnline();
    state = true;
    try {
      final removed = await ref.read(aiTradesRepositoryProvider).untake(arg);
      ref.read(aiTakesStoreProvider.notifier).record(arg, null);
      ref.invalidate(aiTradesViewModelProvider);
      return removed;
    } catch (error) {
      throw aiTradesFailureFrom(error);
    } finally {
      state = false;
    }
  }
}

final aiTakeActionsProvider = NotifierProvider.autoDispose.family<AiTakeActions, bool, String>(AiTakeActions.new);

// ── القائمة ──────────────────────────────────────────────────

@immutable
final class AiTradesState {
  const AiTradesState({
    required this.items,
    required this.total,
    required this.hasMore,
    required this.nextOffset,
    this.loadingMore = false,
    this.loadMoreError,
  });

  factory AiTradesState.first(AiTradesPage page) =>
      AiTradesState(items: page.items, total: page.total, hasMore: page.hasMore, nextOffset: page.nextOffset);

  final List<AiTrade> items;
  final int total;
  final bool hasMore;
  final int nextOffset;
  final bool loadingMore;

  /// آخر "Show more" فشل (null = ما فشل)
  final Object? loadMoreError;

  /// من المحمّل بس (الخادم ما بيبعت ملخّص)
  AiTradesSummary get summary => AiTradesSummary.of(items);

  AiTradesState copyWith({
    List<AiTrade>? items,
    int? total,
    bool? hasMore,
    int? nextOffset,
    bool? loadingMore,
    Object? loadMoreError,
    bool clearLoadMoreError = false,
  }) =>
      AiTradesState(
        items: items ?? this.items,
        total: total ?? this.total,
        hasMore: hasMore ?? this.hasMore,
        nextOffset: nextOffset ?? this.nextOffset,
        loadingMore: loadingMore ?? this.loadingMore,
        loadMoreError: clearLoadMoreError ? null : (loadMoreError ?? this.loadMoreError),
      );
}

class AiTradesViewModel extends AutoDisposeAsyncNotifier<AiTradesState> {
  static const int pageSize = 20;

  @override
  Future<AiTradesState> build() async {
    ref.watch(cacheOwnerProvider);
    final page = await ref.watch(aiTradesRepositoryProvider).trades(limit: pageSize);
    _remember(page.items);
    return AiTradesState.first(page);
  }

  void _remember(List<AiTrade> items) => ref.read(aiTakesStoreProvider.notifier).recordAll(items);

  Future<void> loadMore() async {
    final current = state.valueOrNull;
    if (current == null || !current.hasMore || current.loadingMore) return;
    state = AsyncData(current.copyWith(loadingMore: true, clearLoadMoreError: true));
    try {
      final page = await ref.read(aiTradesRepositoryProvider).trades(offset: current.nextOffset, limit: pageSize);
      final seen = {for (final t in current.items) t.setupId};
      final fresh = [for (final t in page.items) if (!seen.contains(t.setupId)) t];
      _remember(fresh);
      state = AsyncData(current.copyWith(
        items: [...current.items, ...fresh],
        total: page.total,
        hasMore: page.hasMore,
        nextOffset: page.nextOffset,
        loadingMore: false,
      ));
    } catch (error) {
      state = AsyncData(current.copyWith(loadingMore: false, loadMoreError: error));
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
    final page = await ref.read(aiTradesRepositoryProvider).trades(limit: pageSize);
    _remember(page.items);
    state = AsyncData(AiTradesState.first(page));
  }
}

final aiTradesViewModelProvider =
    AsyncNotifierProvider.autoDispose<AiTradesViewModel, AiTradesState>(AiTradesViewModel.new);

/// instrument_id → الرمز (من الحلّ؛ ولا مرة مكتوب)
final aiSymbolByInstrumentIdProvider = Provider<Map<String, String>>((ref) {
  final resolved = ref.watch(resolvedInstrumentsProvider).valueOrNull ?? const {};
  return {for (final r in resolved.values) r.id: r.symbol};
});

/// خطأ "غير متصل" (للـ snackbar بعد سحب للتحديث)
bool aiTradesIsOffline(Object error) =>
    (error is ApiException && error.isOffline) ||
    (error is AiTradesFailure && error.kind == AiTradesFailureKind.offline);
