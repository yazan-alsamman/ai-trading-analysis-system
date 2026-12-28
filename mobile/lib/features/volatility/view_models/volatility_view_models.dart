import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/app_lifecycle.dart';
import '../../../core/data/network_status.dart';
import '../../markets/data/instrument_resolver.dart';
import '../data/volatility_repository.dart';
import '../models/volatility_models.dart';

/// not_received: منرجع نسأل كل 5 دقايق طالما الكرت ظاهر
const Duration kVolatilityRecheck = Duration(minutes: 5);

/// بلا اتصال → رجع الاتصال، أو التطبيق رجع من الخلفية: تحميل من جديد (القيمة
/// المحفوظة لنفس اليوم ما بتعمل طلب)
void _reloadOnReturn(Ref ref) {
  ref.listen<NetworkStatus>(networkStatusProvider, (previous, next) {
    if (previous == NetworkStatus.offline && next == NetworkStatus.online) ref.invalidateSelf();
  });
  ref.listen<bool>(appActiveProvider, (previous, next) {
    if (previous == false && next) ref.invalidateSelf();
  });
}

/// إيمتى منرجع نسأل: يوم جاهز = لما يبلّش يوم التداول الجاي (17:00 نيويورك)؛
/// قبل النافذة / عطلة = لما تفتح النافذة؛ ما وصل = بعد [kVolatilityRecheck]
@visibleForTesting
Duration nextVolatilityCheck(VolatilityToday answer, DateTime now) {
  final at = switch (answer) {
    VolatilityReady(:final day) => tradingDayEnds(day),
    VolatilityPending(:final expectedAt?) => expectedAt,
    VolatilityPending() => now.add(kVolatilityRecheck),
  };
  final wait = at.difference(now);
  // ساعة الهاتف مش دقيقة / الخادم متأخر شوي: أقل شي دقيقة
  return wait < const Duration(minutes: 1) ? const Duration(minutes: 1) : wait;
}

/// قيمة اليوم للذهب. null = الذهب مش معروض عالخادم (الكرت بيختفي).
class VolatilityTodayViewModel extends AutoDisposeAsyncNotifier<VolatilityToday?> {
  Timer? _next;

  @override
  Future<VolatilityToday?> build() async {
    _reloadOnReturn(ref);
    ref.onDispose(() => _next?.cancel());
    final gold = await ref.watch(goldInstrumentProvider.future);
    if (gold == null) return null;
    final answer = await ref.watch(volatilityRepositoryProvider).today(gold.id);
    _schedule(answer);
    return answer;
  }

  void _schedule(VolatilityToday answer) {
    _next?.cancel();
    final now = ref.read(volatilityClockProvider)().toUtc();
    _next = Timer(nextVolatilityCheck(answer, now), ref.invalidateSelf);
  }

  /// السحب للتحديث: اسأل الخادم. الفشل بيخلّي القيمة القديمة (إذا في) وبيوصل للمنادي.
  Future<void> refresh() async {
    final previous = state.valueOrNull;
    try {
      final gold = await ref.read(goldInstrumentProvider.future);
      if (gold == null) {
        state = const AsyncData(null);
        return;
      }
      final repo = ref.read(volatilityRepositoryProvider);
      final answer = repo is CachingVolatilityRepository ? await repo.refreshToday(gold.id) : await repo.today(gold.id);
      _schedule(answer);
      state = AsyncData(answer);
    } catch (error, stack) {
      if (previous == null) state = AsyncError(error, stack);
      rethrow;
    }
  }
}

final volatilityTodayProvider =
    AsyncNotifierProvider.autoDispose<VolatilityTodayViewModel, VolatilityToday?>(VolatilityTodayViewModel.new);

@immutable
final class VolatilityHistoryState {
  const VolatilityHistoryState({
    this.items = const [],
    this.total = 0,
    this.nextOffset = 0,
    this.hasMore = false,
    this.loadingMore = false,
    this.moreFailed = false,
  });

  /// الأحدث أول
  final List<VolatilityDay> items;
  final int total;
  final int nextOffset;
  final bool hasMore;
  final bool loadingMore;

  /// الصفحة الجاية فشلت: "حاول مجددًا" تحت (ولا إعادة تلقائية)
  final bool moreFailed;

  VolatilityHistoryState copyWith({
    List<VolatilityDay>? items,
    int? total,
    int? nextOffset,
    bool? hasMore,
    bool? loadingMore,
    bool? moreFailed,
  }) =>
      VolatilityHistoryState(
        items: items ?? this.items,
        total: total ?? this.total,
        nextOffset: nextOffset ?? this.nextOffset,
        hasMore: hasMore ?? this.hasMore,
        loadingMore: loadingMore ?? this.loadingMore,
        moreFailed: moreFailed ?? this.moreFailed,
      );
}

/// سجل الأيام (صفحات بـ [historyPageSize]): أول صفحة لما تنفتح الشاشة، الجاية
/// لما توصل لآخر القائمة (طلب واحد بنفس الوقت، بلا تكرار)، السحب = من الأول.
class VolatilityHistoryViewModel extends AutoDisposeAsyncNotifier<VolatilityHistoryState> {
  Future<void>? _more;
  String? _instrumentId;

  VolatilityRepository get _repo => ref.read(volatilityRepositoryProvider);

  @override
  Future<VolatilityHistoryState> build() async {
    _reloadOnReturn(ref);
    ref.watch(volatilityRepositoryProvider);
    _more = null;
    return _first();
  }

  Future<VolatilityHistoryState> _first() async {
    final gold = await ref.read(goldInstrumentProvider.future);
    _instrumentId = gold?.id;
    if (gold == null) return const VolatilityHistoryState();
    final page = await _repo.history(gold.id);
    return VolatilityHistoryState(items: page.items, total: page.total, nextOffset: page.nextOffset, hasMore: page.hasMore);
  }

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
    if (current == null || !current.hasMore || current.moreFailed || _instrumentId == null) return Future.value();
    return _more ??= _loadMore(current, _instrumentId!).whenComplete(() => _more = null);
  }

  Future<void> retryMore() {
    final current = state.valueOrNull;
    if (current == null || !current.moreFailed) return Future.value();
    state = AsyncData(current.copyWith(moreFailed: false));
    return loadMore();
  }

  Future<void> _loadMore(VolatilityHistoryState current, String instrumentId) async {
    state = AsyncData(current.copyWith(loadingMore: true));
    try {
      final page = await _repo.history(instrumentId, offset: current.nextOffset);
      final known = {for (final d in current.items) d.day};
      state = AsyncData(current.copyWith(
        items: [...current.items, for (final d in page.items) if (!known.contains(d.day)) d],
        total: page.total,
        nextOffset: page.nextOffset,
        hasMore: page.hasMore && page.nextOffset > current.nextOffset,
        loadingMore: false,
      ));
    } catch (_) {
      state = AsyncData(current.copyWith(loadingMore: false, moreFailed: true));
    }
  }
}

final volatilityHistoryProvider =
    AsyncNotifierProvider.autoDispose<VolatilityHistoryViewModel, VolatilityHistoryState>(VolatilityHistoryViewModel.new);
