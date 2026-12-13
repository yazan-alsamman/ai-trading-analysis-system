import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_exception.dart';
import '../../strategy_lab/view_models/strategy_lab_providers.dart';
import '../data/risk_profile_repository.dart';
import '../models/risk_profile.dart';

// ═══════════════════════════════════════════════════════════
// R9: حدود المخاطرة من الخادم، لكل حساب، طول الجلسة (آخر نسخة انحمّلت بتضل
// بالذاكرة). قاعدة R7c3: بلا اتصال = ولا طلب (القراءة والحفظ)؛ رجوع الاتصال /
// التطبيق (epoch بعد المهلة) = طلب واحد بهدوء (آخر نسخة بتضل إذا فشل).
// ═══════════════════════════════════════════════════════════

/// "بلا اتصال" بلا طلب (نفس نوع خطأ الشبكة)
const ApiException kRiskOffline = ApiException(ApiErrorKind.network);

class RiskProfileNotifier extends AsyncNotifier<RiskProfile> {
  bool get _online => ref.read(labConnectionProvider).online;

  RiskProfileRepository get _repo => ref.read(riskProfileRepositoryProvider);

  @override
  Future<RiskProfile> build() async {
    // حساب تاني = ملف تاني
    ref.watch(cacheOwnerProvider);
    ref.listen<int>(labConnectionProvider.select((c) => c.epoch), (_, __) => _refreshQuietly());
    if (!_online) throw kRiskOffline;
    return ref.watch(riskProfileRepositoryProvider).read();
  }

  Future<void> _refreshQuietly() async {
    if (!_online) return;
    if (!state.hasValue) {
      ref.invalidateSelf();
      return;
    }
    try {
      state = AsyncData(await _repo.read());
    } on Object {
      // آخر نسخة بتضل
    }
  }

  /// "Try again"
  void retry() {
    if (_online) ref.invalidateSelf();
  }

  /// `PUT` بالقيم الصالحة ([validateRiskLimits]). بلا اتصال = [kRiskOffline] بلا
  /// طلب؛ 422 = [ApiException] (الشاشة بتربطه بالحقل)؛ النجاح بيحدّث الكل.
  Future<RiskProfile> save(RiskLimitsInput input) async {
    if (!_online) throw kRiskOffline;
    final base = state.valueOrNull;
    if (base == null) throw StateError('risk profile not loaded');
    final saved = await _repo.save(input.toPutBody(base));
    state = AsyncData(saved);
    return saved;
  }
}

final riskProfileProvider = AsyncNotifierProvider<RiskProfileNotifier, RiskProfile>(RiskProfileNotifier.new);
