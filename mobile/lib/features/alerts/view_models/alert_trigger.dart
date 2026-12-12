import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/app_lifecycle.dart';
import '../../markets/data/market_providers.dart';
import '../../markets/models/market_models.dart';
import 'alerts_view_model.dart';

/// فاحص التنبيهات (H4a, محاكاة): بيشتغل من مصدر الأسعار الموجود (بدون أي
/// مؤقّت زيادة)، ولما التطبيق يرجع للواجهة بيقارن آخر سعر بالمستوى، فتنبيه
/// انعبر والتطبيق بالخلفية بيشتغل مرة وحدة عند الرجوع.
///
/// التنبيه المحلي (الأزواج المحاكاة التلاتة، D0 10) بيصير Triggered وبيروح
/// للسجل، وما بيعمل ولا صف بالصندوق (R6d: الصندوق من الخادم دايمًا، والتطبيق
/// ما بيكتب فيه). تنبيهات الخادم بيفحصها الخادم (`price_alert` عالـ WebSocket).
/// بيتفعّل من الـ shell (المستخدم داخل).
final alertTriggerProvider = Provider<void>((ref) {
  var disposed = false;
  ref.onDispose(() => disposed = true);

  Future<void> check(Map<String, Quote> quotes) async {
    try {
      if (disposed) return;
      await ref.read(alertsViewModelProvider.notifier).checkQuotes(quotes);
    } catch (_) {
      // الفحص الجاي (النبضة التالية) بيعيد المحاولة على النسخة المحفوظة
    }
  }

  ref.listen<AsyncValue<Map<String, Quote>>>(
    liveQuotesProvider,
    (_, next) {
      if (next.valueOrNull case final quotes?) check(quotes);
    },
    fireImmediately: true,
  );

  // رجوع من الخلفية: آخر سعر من المصدر (مش اللقطة القديمة) مقابل المستوى
  ref.listen<bool>(appActiveProvider, (previous, active) async {
    if (previous != false || !active) return;
    try {
      final fresh = await ref.read(marketDataRepositoryProvider).quotes();
      if (!disposed) await check({for (final q in fresh) q.symbol: q});
    } catch (_) {
      // بدون اتصال: النبضات لما ترجع بتفحص
    }
  });
});
