import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/app_lifecycle.dart';
import '../../../core/data/network_status.dart';
import '../../../core/network/api_page.dart';
import '../data/paper_repository.dart';
import '../models/paper_failure.dart';
import '../models/paper_models.dart';
import '../models/paper_ticket.dart';

/// المحرّك عالخادم بيشتغل كل دقيقة (أوامر معلّقة، وقف / هدف): منعيد التحميل
/// بهدوء بنفس الإيقاع طالما الشاشة مفتوحة
const Duration kPaperAutoRefresh = Duration(minutes: 1);

/// كل شي بالشاشة: الملخّص، المفتوحة، المعلّقة، وسجل المسكّرة بصفحات
@immutable
final class PaperPortfolio {
  const PaperPortfolio({
    required this.account,
    required this.fetchedAt,
    this.open = const [],
    this.pending = const [],
    this.closed = const [],
    this.closedTotal = 0,
    this.closedNextOffset = 0,
    this.closedHasMore = false,
    this.loadingMore = false,
    this.moreFailed = false,
  });

  final PaperAccount account;

  /// وقت آخر تحميل: سعر حي أحدث منه بيغلب رقم الخادم للربح المفتوح
  final DateTime fetchedAt;
  final List<PaperPosition> open;
  final List<PaperOrder> pending;

  /// الأحدث أول
  final List<PaperPosition> closed;
  final int closedTotal;
  final int closedNextOffset;
  final bool closedHasMore;
  final bool loadingMore;
  final bool moreFailed;

  PaperPortfolio copyWith({
    List<PaperPosition>? closed,
    int? closedTotal,
    int? closedNextOffset,
    bool? closedHasMore,
    bool? loadingMore,
    bool? moreFailed,
  }) =>
      PaperPortfolio(
        account: account,
        fetchedAt: fetchedAt,
        open: open,
        pending: pending,
        closed: closed ?? this.closed,
        closedTotal: closedTotal ?? this.closedTotal,
        closedNextOffset: closedNextOffset ?? this.closedNextOffset,
        closedHasMore: closedHasMore ?? this.closedHasMore,
        loadingMore: loadingMore ?? this.loadingMore,
        moreFailed: moreFailed ?? this.moreFailed,
      );
}

/// الشاشة: تحميل أول، السحب للتحديث، صفحات السجل، وكل عملية (بعدها منرجع
/// نقرأ من الخادم: هو الحقيقة). العمليات بترمي الخطأ للمنادي (النص بمكانه).
class PaperPortfolioViewModel extends AutoDisposeAsyncNotifier<PaperPortfolio> {
  Timer? _timer;
  Future<void>? _more;

  PaperRepository get _repo => ref.read(paperRepositoryProvider);

  @override
  Future<PaperPortfolio> build() async {
    ref.listen<NetworkStatus>(networkStatusProvider, (previous, next) {
      if (previous == NetworkStatus.offline && next == NetworkStatus.online) ref.invalidateSelf();
    });
    ref.listen<bool>(appActiveProvider, (previous, next) {
      if (previous == false && next) _quiet();
    });
    ref.watch(paperRepositoryProvider);
    ref.onDispose(() => _timer?.cancel());
    _more = null;
    final first = await _load();
    _schedule();
    return first;
  }

  void _schedule() {
    _timer?.cancel();
    _timer = Timer.periodic(kPaperAutoRefresh, (_) => _quiet());
  }

  Future<PaperPortfolio> _load() async {
    final repo = _repo;
    // بالتوازي؛ أول خطأ بيوصل (الشاشة بتعرف 503 / بلا اتصال منه)
    final results = await Future.wait<Object>([
      repo.account(),
      repo.positions(open: true, limit: paperFullPage),
      repo.orders(status: PaperOrderStatus.pending, limit: paperFullPage),
      repo.positions(open: false),
    ]);
    final account = results[0] as PaperAccount;
    final open = results[1] as ApiPage<PaperPosition>;
    final pending = results[2] as ApiPage<PaperOrder>;
    final closed = results[3] as ApiPage<PaperPosition>;
    return PaperPortfolio(
      account: account,
      fetchedAt: ref.read(paperClockProvider)().toUtc(),
      open: open.items,
      pending: pending.items,
      closed: closed.items,
      closedTotal: closed.total,
      closedNextOffset: closed.nextOffset,
      closedHasMore: closed.hasMore,
    );
  }

  /// تحديث بالخلفية: الفشل بيخلّي يلي ظاهر (ولا رسالة)
  Future<void> _quiet() async {
    if (state.valueOrNull == null) return;
    try {
      final next = await _load();
      state = AsyncData(next);
    } catch (_) {}
  }

  /// السحب للتحديث: الفشل والقديم ظاهر بيوصل للمنادي (سناك بار)
  Future<void> refresh() async {
    _more = null;
    final previous = state.valueOrNull;
    try {
      state = AsyncData(await _load());
      _schedule();
    } catch (error, stack) {
      if (previous == null) state = AsyncError(error, stack);
      rethrow;
    }
  }

  Future<void> loadMore() {
    final current = state.valueOrNull;
    if (current == null || !current.closedHasMore || current.moreFailed || current.loadingMore) return Future.value();
    return _more ??= _loadMore(current).whenComplete(() => _more = null);
  }

  Future<void> retryMore() {
    final current = state.valueOrNull;
    if (current == null || !current.moreFailed) return Future.value();
    state = AsyncData(current.copyWith(moreFailed: false));
    return loadMore();
  }

  Future<void> _loadMore(PaperPortfolio current) async {
    state = AsyncData(current.copyWith(loadingMore: true));
    try {
      final page = await _repo.positions(open: false, offset: current.closedNextOffset);
      final latest = state.valueOrNull ?? current;
      final known = {for (final p in latest.closed) p.id};
      state = AsyncData(latest.copyWith(
        closed: [...latest.closed, for (final p in page.items) if (!known.contains(p.id)) p],
        closedTotal: page.total,
        closedNextOffset: page.nextOffset,
        closedHasMore: page.hasMore && page.nextOffset > current.closedNextOffset,
        loadingMore: false,
      ));
    } catch (_) {
      state = AsyncData((state.valueOrNull ?? current).copyWith(loadingMore: false, moreFailed: true));
    }
  }

  /// بعد عملية نجحت: من الخادم من جديد (فشل القراءة ما بيلغي العملية)
  Future<void> _afterAction() async {
    try {
      state = AsyncData(await _load());
    } catch (_) {}
  }

  Future<T> _act<T>(Future<T> Function(PaperRepository repo) action) async {
    final result = await action(_repo);
    await _afterAction();
    return result;
  }

  Future<PaperOrder> placeOrder(PaperOrderDraft draft) => _act((r) => r.placeOrder(draft));

  Future<PaperOrder> cancelOrder(String id) => _act((r) => r.cancelOrder(id));

  Future<PaperPosition> closePosition(String id) => _act((r) => r.closePosition(id));

  Future<PaperPosition> updateLevels(String id, {double? stopLoss, double? takeProfit}) =>
      _act((r) => r.updateLevels(id, stopLoss: stopLoss, takeProfit: takeProfit));

  Future<PaperAccount> setLeverage(int leverage) => _act((r) => r.setLeverage(leverage));

  Future<PaperAccount> reset({double? initialBalance}) => _act((r) => r.reset(initialBalance: initialBalance));

  /// إشعار عن أمر مش موجود بالقوائم (مرفوض / ملغى): من الخادم
  Future<PaperOrder?> findOrder(String id) async {
    final page = await _repo.orders(limit: paperFullPage);
    for (final o in page.items) {
      if (o.id == id) return o;
    }
    return null;
  }
}

final paperPortfolioProvider =
    AsyncNotifierProvider.autoDispose<PaperPortfolioViewModel, PaperPortfolio>(PaperPortfolioViewModel.new);

/// مداخل حساب التدريب (Signals، Profile، زر الـ Home): مخفية بس لما الخادم
/// يقول الميزة مطفية (503). خطأ تاني (بلا اتصال...) = ظاهرة، والشاشة بتعرض حالتها.
final paperAvailableProvider = FutureProvider.autoDispose<bool>((ref) async {
  try {
    await ref.watch(paperRepositoryProvider).account();
    return true;
  } catch (error) {
    return !isPaperOff(error);
  }
});
