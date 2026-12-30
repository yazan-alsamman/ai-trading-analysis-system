import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/clock.dart';
import '../../../core/data/network_status.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_exception.dart';
import '../../markets/data/instrument_resolver.dart';
import '../../markets/models/instrument_catalog.dart';
import '../../risk/view_models/risk_profile_providers.dart';
import '../data/ai_setups_repository.dart';
import '../models/ai_setup.dart';
import '../models/ai_setup_stats.dart';

// ═══════════════════════════════════════════════════════════
// R7a: حالة الـ AI setups (Signals، شاشة الأداة، Home، التفاصيل)
// ═══════════════════════════════════════════════════════════
//
// - الأدوات: الحقيقية بس (الحلّ)، و `aiSetups` مفعّل. ولا setup محاكى أبدًا.
// - الحالي: [aiSetupsStoreProvider] (إشعارات `ai_setup` مرة وحدة لكل حساب + الحي من
//   topic `ai_setups` ومن topic المستخدم)، dedupe بـ setup_id + الحالة.
// - المتابعة: متفائلة، بترجع لو فشلت؛ بلا اتصال = ما في تبديل.
// - التاريخ: `/predictions` صفحات 20، طلب واحد بنفس الوقت.

/// الأدوات يلي إلها AI setups (المحلولة من الخادم، بترتيب الكتالوج: الذهب، G1)
final aiSetupSymbolsProvider = Provider<List<String>>((ref) {
  final real = ref.watch(realSymbolsProvider);
  return [
    for (final c in kInstrumentCatalog)
      if (real.contains(c.symbol)) c.symbol,
  ];
});

/// للأداة AI setups؟
final aiSetupsAvailableProvider = Provider.family<bool, String>(
  (ref, symbol) => ref.watch(aiSetupSymbolsProvider).contains(symbol),
);

/// معرّف الخادم للأداة الحقيقية (من الحلّ بس، ولا مرة مكتوب)
final aiInstrumentIdProvider = FutureProvider.family<String?, String>((ref, symbol) async {
  return (await ref.watch(resolvedInstrumentsProvider.future))[symbol]?.id;
});

/// الوقت الحالي (ساعة التطبيق، دقيقة بدقيقة)
DateTime _now(Ref ref) => ref.watch(clockProvider).valueOrNull ?? DateTime.now();

// ── الحالي (من الإشعارات + الحي) ─────────────────────────────

/// آخر حالة لكل setup (لكل حساب). القائمة بتتحمّل مرة لما حدا يطلبها.
class AiSetupsStore extends AsyncNotifier<Map<String, AiSetup>> {
  /// حي وصل قبل ما يخلص التحميل: بينضاف بعده
  final Map<String, AiSetup> _pending = {};

  @override
  Future<Map<String, AiSetup>> build() async {
    ref.watch(cacheOwnerProvider);
    final repo = ref.watch(aiSetupsRepositoryProvider);
    final list = await repo.fromNotifications();
    final map = {for (final s in list) s.setupId: s};
    for (final s in _pending.values) {
      map[s.setupId] = map[s.setupId]?.mergedWith(s) ?? s;
    }
    _pending.clear();
    return map;
  }

  /// تحديث حي (frame أو إشعار): مرة وحدة لكل setup_id + حالة. true = تغيّر شي.
  bool applyLive(AiSetup setup) {
    final current = state.valueOrNull;
    if (current == null) {
      final p = _pending[setup.setupId];
      _pending[setup.setupId] = p?.mergedWith(setup) ?? setup;
      return false;
    }
    final existing = current[setup.setupId];
    if (existing != null) {
      // نفس الحالة (أو أقدم) = مكرّر: ولا تحديث
      if (existing.state == setup.state && existing.stateRaw == setup.stateRaw) return false;
      if (setup.state.rank >= 0 && setup.state.rank < existing.state.rank) return false;
    }
    state = AsyncData({...current, setup.setupId: existing?.mergedWith(setup) ?? setup});
    return true;
  }

  /// بعد انقطاع / سحب للتحديث: القائمة من جديد (الفشل بيخلّي القديمة)
  Future<void> refresh() async {
    final repo = ref.read(aiSetupsRepositoryProvider);
    final list = await repo.fromNotifications();
    final current = state.valueOrNull ?? const {};
    final next = Map<String, AiSetup>.of(current);
    for (final s in list) {
      next[s.setupId] = next[s.setupId]?.mergedWith(s) ?? s;
    }
    state = AsyncData(next);
  }
}

final aiSetupsStoreProvider = AsyncNotifierProvider<AiSetupsStore, Map<String, AiSetup>>(AiSetupsStore.new);

/// الـ setup الحالي لأداة (ARMED / ACTIVE وقبل `valid_until`)، الأحدث. null = ولا واحد.
final currentAiSetupProvider = Provider.family<AiSetup?, String>((ref, symbol) {
  if (!ref.watch(aiSetupsAvailableProvider(symbol))) return null;
  final all = ref.watch(aiSetupsStoreProvider).valueOrNull;
  if (all == null) return null;
  final id = ref.watch(aiInstrumentIdProvider(symbol)).valueOrNull;
  final now = _now(ref);
  AiSetup? best;
  for (final s in all.values) {
    final mine = s.symbol == symbol || (id != null && s.instrumentId == id);
    if (!mine || !s.isCurrentAt(now)) continue;
    if (best == null || (s.updatedAt ?? DateTime(0)).isAfter(best.updatedAt ?? DateTime(0))) best = s;
  }
  return best;
});

/// الاشتراك الحي بـ topic `ai_setups` للأداة، طول ما في شاشة بتراقبه (Signals،
/// شاشة الأداة). بعد انقطاع: القائمة من جديد مرة وحدة.
final aiSetupsLiveProvider = Provider.autoDispose.family<void, String>((ref, symbol) {
  final repo = ref.watch(aiSetupsRepositoryProvider);
  if (!ref.watch(aiSetupsAvailableProvider(symbol))) return;
  final id = ref.watch(aiInstrumentIdProvider(symbol)).valueOrNull;
  if (id == null) return;
  final subscription = repo.live(id).listen((event) {
    final store = ref.read(aiSetupsStoreProvider.notifier);
    switch (event) {
      case AiSetupLiveUpdate(:final setup):
        store.applyLive(setup.symbol == null ? setup.withSymbol(symbol) : setup);
      case AiSetupLiveResync():
        unawaited(store.refresh().catchError((Object _) {}));
    }
  });
  ref.onDispose(subscription.cancel);
});

// ── المتابعة ─────────────────────────────────────────────────

/// العملية ما مسموحة بلا اتصال
final class AiSetupsOfflineException implements Exception {
  const AiSetupsOfflineException();
}

/// "Notify me of new … setups": true = متابَع (من `GET /me/ai/follows`)
class AiFollowViewModel extends AutoDisposeFamilyAsyncNotifier<bool, String> {
  bool _busy = false;

  @override
  Future<bool> build(String symbol) async {
    ref.watch(cacheOwnerProvider);
    final repo = ref.watch(aiSetupsRepositoryProvider);
    final id = await ref.watch(aiInstrumentIdProvider(symbol).future);
    if (id == null) return false;
    return (await repo.follows()).contains(id);
  }

  /// متفائل: الحالة بتتبدّل فورًا وبترجع إذا الطلب فشل (والخطأ بيرجع للمتصل).
  /// بلا اتصال → [AiSetupsOfflineException] بلا طلب. طلب واحد بنفس الوقت.
  Future<void> setFollowing(bool on) async {
    final previous = state.valueOrNull;
    if (_busy || previous == null || previous == on) return;
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) throw const AiSetupsOfflineException();
    final repo = ref.read(aiSetupsRepositoryProvider);
    final id = await ref.read(aiInstrumentIdProvider(arg).future);
    if (id == null) return;
    _busy = true;
    state = AsyncData(on);
    try {
      on ? await repo.follow(id) : await repo.unfollow(id);
    } catch (_) {
      state = AsyncData(previous);
      rethrow;
    } finally {
      _busy = false;
    }
  }
}

final aiFollowViewModelProvider =
    AsyncNotifierProvider.autoDispose.family<AiFollowViewModel, bool, String>(AiFollowViewModel.new);

// ── التاريخ ──────────────────────────────────────────────────

@immutable
final class AiSetupHistoryState {
  const AiSetupHistoryState({
    required this.items,
    required this.hasMore,
    required this.nextOffset,
    this.loadingMore = false,
    this.loadMoreFailed = false,
  });

  final List<AiSetup> items;
  final bool hasMore;
  final int nextOffset;
  final bool loadingMore;
  final bool loadMoreFailed;

  AiSetupHistorySummary get summary => AiSetupHistorySummary.of(items);

  AiSetupHistoryState copyWith({
    List<AiSetup>? items,
    bool? hasMore,
    int? nextOffset,
    bool? loadingMore,
    bool? loadMoreFailed,
  }) =>
      AiSetupHistoryState(
        items: items ?? this.items,
        hasMore: hasMore ?? this.hasMore,
        nextOffset: nextOffset ?? this.nextOffset,
        loadingMore: loadingMore ?? this.loadingMore,
        loadMoreFailed: loadMoreFailed ?? this.loadMoreFailed,
      );
}

/// "Past setups" لأداة: الصفحة الأولى، وبعدها "Show more" (طلب واحد بنفس الوقت)
class AiSetupHistoryViewModel extends AutoDisposeFamilyAsyncNotifier<AiSetupHistoryState, String> {
  static const int pageSize = 20;

  @override
  Future<AiSetupHistoryState> build(String symbol) async {
    ref.watch(cacheOwnerProvider);
    final repo = ref.watch(aiSetupsRepositoryProvider);
    final id = await ref.watch(aiInstrumentIdProvider(symbol).future);
    if (id == null) return const AiSetupHistoryState(items: [], hasMore: false, nextOffset: 0);
    final page = await repo.history(instrumentId: id, limit: pageSize);
    _remember(page.items);
    return AiSetupHistoryState(items: page.items, hasMore: page.hasMore, nextOffset: page.nextOffset);
  }

  void _remember(List<AiSetup> items) => ref.read(aiKnownSetupsProvider.notifier).addAll(items);

  Future<void> loadMore() async {
    final current = state.valueOrNull;
    if (current == null || !current.hasMore || current.loadingMore) return;
    final repo = ref.read(aiSetupsRepositoryProvider);
    final id = await ref.read(aiInstrumentIdProvider(arg).future);
    if (id == null) return;
    state = AsyncData(current.copyWith(loadingMore: true, loadMoreFailed: false));
    try {
      final page = await repo.history(instrumentId: id, offset: current.nextOffset, limit: pageSize);
      final seen = {for (final s in current.items) s.setupId};
      final fresh = [for (final s in page.items) if (!seen.contains(s.setupId)) s];
      _remember(fresh);
      state = AsyncData(current.copyWith(
        items: [...current.items, ...fresh],
        hasMore: page.hasMore,
        nextOffset: page.nextOffset,
        loadingMore: false,
      ));
    } catch (_) {
      state = AsyncData(current.copyWith(loadingMore: false, loadMoreFailed: true));
    }
  }

  Future<void> refresh() async {
    ref.invalidateSelf();
    await future;
  }
}

final aiSetupHistoryViewModelProvider = AsyncNotifierProvider.autoDispose
    .family<AiSetupHistoryViewModel, AiSetupHistoryState, String>(AiSetupHistoryViewModel.new);

/// setups شافها التطبيق بالتاريخ (التفاصيل بتطلع فورًا قبل ما يوصل الخادم)
class AiKnownSetups extends Notifier<Map<String, AiSetup>> {
  @override
  Map<String, AiSetup> build() {
    ref.watch(cacheOwnerProvider);
    return const {};
  }

  void addAll(Iterable<AiSetup> items) {
    if (items.isEmpty) return;
    state = {...state, for (final s in items) s.setupId: s};
  }
}

final aiKnownSetupsProvider = NotifierProvider<AiKnownSetups, Map<String, AiSetup>>(AiKnownSetups.new);

// ── الأداء (إحصاءات الخادم) ───────────────────────────────────

/// فترة "AI performance" لأداة (30 / 90 يوم / الكل). بتضل طول الجلسة، لكل حساب.
class AiStatsPeriodNotifier extends FamilyNotifier<AiStatsPeriod, String> {
  @override
  AiStatsPeriod build(String symbol) {
    ref.watch(cacheOwnerProvider);
    return AiStatsPeriod.all;
  }

  void select(AiStatsPeriod period) => state = period;
}

final aiStatsPeriodProvider =
    NotifierProvider.family<AiStatsPeriodNotifier, AiStatsPeriod, String>(AiStatsPeriodNotifier.new);

/// `GET /predictions/stats` لأداة بالفترة المختارة (null = الأداة مش محلولة).
/// تغيير الفترة = طلب جديد (القيمة القديمة بتضل ظاهرة لحد ما يوصل).
final aiSetupStatsProvider = FutureProvider.autoDispose.family<AiSetupStats?, String>((ref, symbol) async {
  ref.watch(cacheOwnerProvider);
  final period = ref.watch(aiStatsPeriodProvider(symbol));
  final repo = ref.watch(aiSetupsRepositoryProvider);
  final id = await ref.watch(aiInstrumentIdProvider(symbol).future);
  if (id == null) return null;
  // ساعة التطبيق مرة وحدة (مش watch: ولا طلب جديد كل دقيقة)
  final now = ref.read(clockProvider).valueOrNull ?? DateTime.now();
  return repo.stats(instrumentId: id, from: period.fromAt(now));
});

// ── التفاصيل ─────────────────────────────────────────────────

/// `GET /predictions/ai:<id>` مرة وحدة لكل فتحة
final _aiPredictionProvider = FutureProvider.autoDispose.family<AiSetup?, String>((ref, setupId) async {
  final repo = ref.watch(aiSetupsRepositoryProvider);
  return repo.prediction(setupId);
});

/// setup واحد: المعروف من التاريخ ← الخادم (`/predictions`) ← الحي (الأحدث بيربح،
/// الحالة ما بترجع لورا). null = مش موجود.
final aiSetupDetailProvider = Provider.autoDispose.family<AsyncValue<AiSetup?>, String>((ref, setupId) {
  final known = ref.watch(aiKnownSetupsProvider)[setupId];
  final live = ref.watch(aiSetupsStoreProvider).valueOrNull?[setupId];
  final server = ref.watch(_aiPredictionProvider(setupId));
  AiSetup? combine(AiSetup? fromServer) {
    AiSetup? out;
    for (final s in [known, fromServer, live]) {
      if (s == null) continue;
      out = out == null ? s : out.mergedWith(s);
    }
    return out;
  }

  return server.when(
    skipLoadingOnRefresh: true,
    data: (s) => AsyncData(combine(s)),
    loading: () => known != null || live != null ? AsyncData(combine(null)) : const AsyncLoading(),
    error: (e, st) => known != null || live != null ? AsyncData(combine(null)) : AsyncError(e, st),
  );
});

/// "Try again" بالتفاصيل
void retryAiSetupDetail(WidgetRef ref, String setupId) => ref.invalidate(_aiPredictionProvider(setupId));

/// حجم الصفقة من الخادم
sealed class AiSizeResult {
  const AiSizeResult();
}

final class AiSizeReady extends AiSizeResult {
  const AiSizeReady(this.size);

  final AiSetupSize size;
}

/// الخادم رفض (4xx): رسالته كما هي ([message] ممكن null)، و[needsRiskProfile] =
/// ملف المخاطرة ناقص (422) → تلميح الإعدادات
final class AiSizeUnavailable extends AiSizeResult {
  const AiSizeUnavailable({this.message, this.needsRiskProfile = false, this.statusCode, this.code});

  final String? message;
  final bool needsRiskProfile;

  /// رمز حالة الخادم (409 / 403 / 404 / 422...)
  final int? statusCode;

  /// `detail.code` إذا موجود
  final String? code;
}

final aiSetupSizeProvider = FutureProvider.autoDispose.family<AiSizeResult, String>((ref, setupId) async {
  // R9: حدود جديدة محفوظة = حجم جديد (الخادم بيعيد الحساب لما تتغيّر المدخلات)
  ref.watch(riskProfileProvider.select((p) => p.valueOrNull?.updatedAt));
  final repo = ref.watch(aiSetupsRepositoryProvider);
  try {
    return AiSizeReady(await repo.size(setupId));
  } on ApiException catch (e) {
    final status = e.statusCode ?? 0;
    if (e.isOffline || status >= 500 || status == 0 || status == 401 || status == 429) rethrow;
    return AiSizeUnavailable(
      message: e.message,
      needsRiskProfile: status == 422 || e.kind == ApiErrorKind.validation,
      statusCode: e.statusCode,
      code: e.code,
    );
  }
});

/// الشرح بلغة التطبيق؛ null = غير متاح (القسم بينخفى، وكمان عند أي خطأ)
final aiSetupExplanationProvider =
    FutureProvider.autoDispose.family<String?, ({String setupId, String language})>((ref, key) async {
  final repo = ref.watch(aiSetupsRepositoryProvider);
  try {
    return await repo.explanation(key.setupId, language: key.language);
  } catch (_) {
    return null;
  }
});
