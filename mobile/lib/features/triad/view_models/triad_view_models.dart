import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/app_lifecycle.dart';
import '../../../core/data/network_status.dart';
import '../data/triad_repository.dart';
import '../models/triad_models.dart';

/// كل قديش منرجع نسأل عن حالة الخدمة طالما شي ظاهر (الخادم: stale بعد 3 د)
const Duration kTriadStatusRecheck = Duration(minutes: 1);

/// ساعة الميزة (الوقت الباقي لوقف الوقت). الاختبارات: وقت ثابت.
final triadClockProvider = Provider<DateTime Function()>((ref) => DateTime.now);

/// بلا اتصال → رجع الاتصال، أو التطبيق رجع من الخلفية: تحميل من جديد
void _reloadOnReturn(Ref ref) {
  ref.listen<NetworkStatus>(networkStatusProvider, (previous, next) {
    if (previous == NetworkStatus.offline && next == NetworkStatus.online) ref.invalidateSelf();
  });
  ref.listen<bool>(appActiveProvider, (previous, next) {
    if (previous == false && next) ref.invalidateSelf();
  });
}

/// `GET /triad/status`: بيرجع يسأل كل [kTriadStatusRecheck] (القيمة القديمة بتضل ظاهرة)
class TriadStatusViewModel extends AutoDisposeAsyncNotifier<TriadStatus> {
  @override
  Future<TriadStatus> build() async {
    _reloadOnReturn(ref);
    final timer = Timer(kTriadStatusRecheck, ref.invalidateSelf);
    ref.onDispose(timer.cancel);
    return ref.watch(triadRepositoryProvider).status();
  }
}

final triadStatusProvider =
    AsyncNotifierProvider.autoDispose<TriadStatusViewModel, TriadStatus>(TriadStatusViewModel.new);

@immutable
final class TriadListState {
  const TriadListState({
    this.items = const [],
    this.total = 0,
    this.nextOffset = 0,
    this.hasMore = false,
    this.loadingMore = false,
    this.moreFailed = false,
    this.summary,
  });

  final List<TriadSetup> items;
  final int total;
  final int nextOffset;
  final bool hasMore;
  final bool loadingMore;

  /// الصفحة الجاية فشلت: "حاول مجددًا" تحت (ولا إعادة تلقائية)
  final bool moreFailed;

  /// المسكّرة بس (على كل يلي بيطابق المصدر)
  final TriadSummary? summary;

  TriadListState copyWith({
    List<TriadSetup>? items,
    int? total,
    int? nextOffset,
    bool? hasMore,
    bool? loadingMore,
    bool? moreFailed,
  }) =>
      TriadListState(
        items: items ?? this.items,
        total: total ?? this.total,
        nextOffset: nextOffset ?? this.nextOffset,
        hasMore: hasMore ?? this.hasMore,
        loadingMore: loadingMore ?? this.loadingMore,
        moreFailed: moreFailed ?? this.moreFailed,
        summary: summary,
      );
}

/// قائمة (المفتوحة أو مسكّرة حسب المصدر) بصفحات: أول صفحة لما تنفتح، الجاية
/// لما توصل لآخر القائمة (طلب واحد بنفس الوقت)، السحب = من الأول.
class TriadListViewModel extends AutoDisposeFamilyAsyncNotifier<TriadListState, TriadList> {
  Future<void>? _more;

  TriadRepository get _repo => ref.read(triadRepositoryProvider);

  @override
  Future<TriadListState> build(TriadList arg) async {
    _reloadOnReturn(ref);
    ref.watch(triadRepositoryProvider);
    _more = null;
    return _page(0, const TriadListState());
  }

  Future<TriadListState> _page(int offset, TriadListState current) async {
    final source = arg.sourceParam;
    final List<TriadSetup> items;
    final int total, next;
    final bool more;
    TriadSummary? summary = current.summary;
    if (source == null) {
      final page = await _repo.openSetups(offset: offset);
      (items, total, next, more) = (page.items, page.total, page.nextOffset, page.hasMore);
    } else {
      final page = await _repo.closedSetups(source: source, offset: offset);
      (items, total, next, more) = (page.items, page.total, page.nextOffset, page.hasMore);
      summary = page.summary;
    }
    final known = {for (final s in current.items) s.id};
    return TriadListState(
      items: [...current.items, for (final s in items) if (!known.contains(s.id)) s],
      total: total,
      nextOffset: next,
      hasMore: more && next > offset,
      summary: summary,
    );
  }

  Future<void> refresh() async {
    _more = null;
    final previous = state.valueOrNull;
    try {
      state = AsyncData(await _page(0, const TriadListState()));
    } catch (error, stack) {
      if (previous == null) state = AsyncError(error, stack);
      rethrow;
    }
  }

  Future<void> loadMore() {
    final current = state.valueOrNull;
    if (current == null || !current.hasMore || current.moreFailed) return Future.value();
    return _more ??= _loadMore(current).whenComplete(() => _more = null);
  }

  Future<void> retryMore() {
    final current = state.valueOrNull;
    if (current == null || !current.moreFailed) return Future.value();
    state = AsyncData(current.copyWith(moreFailed: false));
    return loadMore();
  }

  Future<void> _loadMore(TriadListState current) async {
    state = AsyncData(current.copyWith(loadingMore: true));
    try {
      state = AsyncData(await _page(current.nextOffset, current));
    } catch (_) {
      state = AsyncData(current.copyWith(loadingMore: false, moreFailed: true));
    }
  }
}

final triadListProvider = AsyncNotifierProvider.autoDispose
    .family<TriadListViewModel, TriadListState, TriadList>(TriadListViewModel.new);

/// مصدر المسكّرة المختار (الافتراضي = الحساب التجريبي، متل الخادم)
final triadClosedSourceProvider = StateProvider.autoDispose<TriadList>((ref) => TriadList.demoAccount);

/// setup واحد (شاشة التفاصيل)
final triadSetupProvider = FutureProvider.autoDispose.family<TriadSetup, String>((ref, id) {
  _reloadOnReturn(ref);
  return ref.watch(triadRepositoryProvider).setup(id);
});
