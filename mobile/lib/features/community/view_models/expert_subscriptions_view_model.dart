import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/network/api_exception.dart';
import '../data/expert_subscriptions_repository.dart';
import '../models/expert_plan.dart';
import '../models/expert_subscription.dart';

/// الطلب ما انبعت لأنو الجهاز بدون اتصال - ما تغيّر شي
final class ExpertsOfflineException implements Exception {
  const ExpertsOfflineException();
}

/// اشتراكاتك عند الخبراء (R8): آخر اشتراك لكل خبير (`expertId` → اشتراك)، من
/// `GET /me/subscriptions` بس.
///
/// - مش autoDispose: البطاقات والتفاصيل والمنشورات المقفولة بيقروا نفس الحالة.
/// - [refresh]: لما تنفتح Experts، بعد ما تتسكّر صفحة الدفع، لما يرجع التطبيق
///   من الخلفية وشاشة خبير مفتوحة، وبالسحب للتحديث. ولا polling. طلبين بنفس
///   الوقت = طلب واحد.
/// - إلغاء / رجوع / دفع: ضغطتين لنفس الخبير = طلب واحد؛ بدون اتصال ما في طلب.
class ExpertSubscriptionsViewModel extends AsyncNotifier<Map<String, ExpertSubscription>> {
  final Set<String> _busy = {};
  Future<bool>? _refreshing;

  ExpertSubscriptionsRepository get _repo => ref.read(expertSubscriptionsRepositoryProvider);

  static Map<String, ExpertSubscription> _byExpert(List<ExpertSubscription> list) {
    // القائمة الأحدث أول: أول اشتراك لكل خبير هو الحالي
    final out = <String, ExpertSubscription>{};
    for (final s in list) {
      out.putIfAbsent(s.expertId, () => s);
    }
    return out;
  }

  @override
  Future<Map<String, ExpertSubscription>> build() async {
    _busy.clear();
    return _byExpert(await ref.watch(expertSubscriptionsRepositoryProvider).mine());
  }

  bool isBusy(String expertId) => _busy.contains(expertId);

  void _requireOnline() {
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) throw const ExpertsOfflineException();
  }

  void _put(ExpertSubscription s) {
    state = AsyncData({...?state.valueOrNull, s.expertId: s});
  }

  /// يقرأ الحالة من جديد. true = انقرت. فشل مع حالة قديمة = القديمة بتضل
  /// (بلا خطأ عالشاشة)؛ بدون حالة = حالة الخطأ (Try again).
  Future<bool> refresh() => _refreshing ??= _refresh().whenComplete(() => _refreshing = null);

  Future<bool> _refresh() async {
    // أول تحميل لسّا ماشي: نفس الجواب (ما في طلب تاني)
    if (state.isLoading && !state.hasValue) {
      try {
        await future;
        return true;
      } catch (_) {
        return false;
      }
    }
    try {
      state = AsyncData(_byExpert(await _repo.mine()));
      return true;
    } catch (e, st) {
      if (!state.hasValue) state = AsyncError<Map<String, ExpertSubscription>>(e, st);
      return false;
    }
  }

  /// بيفتح جلسة دفع لـ [plan] عند [expertId]. null = في طلب ماشي لنفس الخبير.
  /// 409 (مشترك أصلًا) → الحالة بتنقرا من جديد قبل ما يطلع الخطأ.
  Future<CheckoutSession?> checkout(String expertId, ExpertPlan plan) async {
    if (_busy.contains(expertId)) return null;
    _requireOnline();
    _busy.add(expertId);
    try {
      return await _repo.checkout(plan.id);
    } on ApiException catch (e) {
      if (e.kind == ApiErrorKind.conflict) await refresh();
      rethrow;
    } finally {
      _busy.remove(expertId);
    }
  }

  /// إلغاء بآخر الفترة. null = مش مشترك / ملغى أصلًا / في طلب ماشي.
  Future<ExpertSubscription?> cancel(String expertId) =>
      _change(expertId, (s) => !s.cancelAtPeriodEnd, (s) => _repo.cancel(s.id));

  /// رجوع عن الإلغاء. null = مش ملغى / في طلب ماشي.
  Future<ExpertSubscription?> resume(String expertId) =>
      _change(expertId, (s) => s.cancelAtPeriodEnd, (s) => _repo.resume(s.id));

  Future<ExpertSubscription?> _change(
    String expertId,
    bool Function(ExpertSubscription s) applies,
    Future<ExpertSubscription> Function(ExpertSubscription s) send,
  ) async {
    final current = state.valueOrNull?[expertId];
    if (current == null || !current.isEntitled || !applies(current) || _busy.contains(expertId)) return null;
    _requireOnline();
    _busy.add(expertId);
    try {
      final updated = await send(current);
      _put(updated);
      return updated;
    } on ApiException catch (e) {
      // انتهى أو تغيّر عالخادم: الحالة الصح بتنقرا
      if (e.kind == ApiErrorKind.conflict || e.kind == ApiErrorKind.notFound) await refresh();
      rethrow;
    } finally {
      _busy.remove(expertId);
    }
  }
}

final expertSubscriptionsProvider =
    AsyncNotifierProvider<ExpertSubscriptionsViewModel, Map<String, ExpertSubscription>>(
        ExpertSubscriptionsViewModel.new);

/// اشتراكك الحالي عند خبير (null = ما في). تحميل / خطأ متل [expertSubscriptionsProvider].
final expertSubscriptionProvider = Provider.autoDispose.family<AsyncValue<ExpertSubscription?>, String>(
  (ref, expertId) => ref.watch(expertSubscriptionsProvider).whenData((m) => m[expertId]),
);
