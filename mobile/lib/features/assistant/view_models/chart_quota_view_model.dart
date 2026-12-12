import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/clock.dart';
import '../../../core/database/user_cache_guard.dart';
import '../data/assistant_repository.dart';
import '../data/chart_analysis_repository.dart';
import '../models/usage_quota.dart';

/// R7b: حصة يومية من الخادم (تحليل الصور أو الشات)، لكل حساب. ما انقرت =
/// null = ما في سطر حصة (ما منخمّن رقم). بتتحدّث بعد كل طلب.
abstract class UsageQuotaNotifier extends AsyncNotifier<UsageQuota?> {
  Future<UsageQuota> load();

  @override
  Future<UsageQuota?> build() async {
    ref.watch(cacheOwnerProvider);
    try {
      return await load();
    } catch (_) {
      return null;
    }
  }

  void set(UsageQuota quota) => state = AsyncData(quota);

  /// 429 `quota_exceeded`: صفر لحد [resetAt] (إذا الحد معروف)، وبعدين من الخادم
  void exhausted(DateTime? resetAt) {
    final known = state.valueOrNull;
    if (known != null) state = AsyncData(known.exhausted(resetAt: resetAt));
    refresh();
  }

  /// قراءة جديدة من الخادم؛ فشل = بيضل الرقم القديم (إذا لسّا صالح)
  Future<void> refresh() async {
    try {
      final next = await load();
      state = AsyncData(next);
    } catch (_) {
      // بيضل القديم: السطر بينخفى لحاله بعد وقت الرجوع (quotaNow)
    }
  }
}

class ChartQuotaNotifier extends UsageQuotaNotifier {
  @override
  Future<UsageQuota> load() => ref.read(chartAnalysisRepositoryProvider).quota();
}

class ChatQuotaNotifier extends UsageQuotaNotifier {
  @override
  Future<UsageQuota> load() => ref.read(assistantRepositoryProvider).quota();
}

/// `GET /analysis/chart-image/quota` (trader: 5 باليوم)
final chartQuotaProvider = AsyncNotifierProvider<ChartQuotaNotifier, UsageQuota?>(ChartQuotaNotifier.new);

/// `GET /ai/chat/quota` + `quota` بكل جواب (trader: 30 باليوم)
final chatQuotaProvider = AsyncNotifierProvider<ChatQuotaNotifier, UsageQuota?>(ChatQuotaNotifier.new);

/// الحصة كما بتنعرض هلّق: null = مش معروفة، أو قديمة (عدّى وقت الرجوع ولسّا
/// ما رجعت القراءة الجديدة) - ما منعرض رقم مش أكيد.
UsageQuota? _now(Ref ref, UsageQuota? quota) {
  if (quota == null) return null;
  final now = ref.watch(clockProvider).valueOrNull ?? DateTime.now();
  return now.isBefore(quota.resetsAt) ? quota : null;
}

final chartQuotaNowProvider =
    Provider.autoDispose<UsageQuota?>((ref) => _now(ref, ref.watch(chartQuotaProvider).valueOrNull));

final chatQuotaNowProvider =
    Provider.autoDispose<UsageQuota?>((ref) => _now(ref, ref.watch(chatQuotaProvider).valueOrNull));

/// الحصة عدّى وقت رجوعها؟ (الشاشة بتطلب قراءة جديدة)
bool quotaStale(UsageQuota? quota, DateTime now) => quota != null && !now.isBefore(quota.resetsAt);
