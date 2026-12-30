import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_exception.dart';
import '../../markets/data/instrument_resolver.dart';
import '../../risk/models/position_size.dart';
import '../../risk/models/risk_profile.dart';
import '../../risk/view_models/risk_profile_providers.dart';
import '../../strategy_lab/view_models/strategy_lab_providers.dart';
import 'ai_setups_view_model.dart';

// ═══════════════════════════════════════════════════════════
// R9: قسم "Size" بتفاصيل الـ AI setup (USER DECISION 2026-12-13):
// - بلا دخول أو وقف = مخفي.
// - الحدود مش محددة (أو ما انحمّلت بلا اتصال) = سطر "Set your risk limits … · Set".
// - متصل: رقم الخادم (`GET /ai/setups/{id}/size`) دايمًا؛ ما جاوب (409 / 5xx /
//   خطأ) = نفس معادلة الخادم على الجهاز إذا في مواصفات.
// - بلا اتصال: آخر حدود انحمّلت + نفس المعادلة (ولا طلب).
// - MOBILE-16 (USER DECISION 2026-12-30): رقم الجهاز معاينة فورية بدل "Loading"
//   (مع مؤشّر صغير) لحد ما يجاوب الخادم؛ الرقم الأخير دايمًا من
//   `GET /ai/setups/{id}/size` (مش `/risk/position-size`: هيداك بلا حدود الخسارة
//   اليومية / التراجع وبرسوم القواعد، فبيختلف عن حجم الـ setup بالخادم).
// ═══════════════════════════════════════════════════════════

/// مفتاح القسم: الـ setup بالأسعار يلي بتلزم (record = مساواة بالقيم)
typedef SetupSizeKey = ({String setupId, double? entry, double? stop, bool buy});

sealed class SetupSizeView {
  const SetupSizeView();
}

/// ما في دخول أو وقف: القسم مخفي
final class SetupSizeHidden extends SetupSizeView {
  const SetupSizeHidden();
}

/// سطر الدعوة: الحدود مش محددة
final class SetupSizeNeedsLimits extends SetupSizeView {
  const SetupSizeNeedsLimits();
}

final class SetupSizeLoading extends SetupSizeView {
  const SetupSizeLoading();
}

/// ما في رقم (الخادم ما جاوب وما في مواصفات / بلا اتصال بلا مواصفات)
final class SetupSizeFailed extends SetupSizeView {
  const SetupSizeFailed({required this.offline, required this.canRetry});

  final bool offline;
  final bool canRetry;
}

/// مصدر الرقم المعروض
enum SetupSizeSource {
  /// `GET /ai/setups/{id}/size`
  server,

  /// نفس المعادلة على الجهاز، بلا اتصال
  offline,

  /// نفس المعادلة على الجهاز: الخادم لسّا ما جاوب ([SetupSizeShown.pending]) أو ما قدر
  device,
}

/// الحجم + المدخلات يلي انحسب فيها
@immutable
final class SetupSizeShown extends SetupSizeView {
  const SetupSizeShown({
    required this.lots,
    required this.riskAmount,
    required this.currency,
    required this.balance,
    required this.riskPct,
    required this.stopDistance,
    required this.feasible,
    required this.source,
    this.pending = false,
    this.belowMinimum = false,
    this.dailyLossReached = false,
    this.drawdownReached = false,
  });

  final double lots;
  final double riskAmount;
  final String currency;
  final double balance;
  final double riskPct;

  /// |الدخول − الوقف| بوحدة السعر (USD للذهب)
  final double stopDistance;
  final bool feasible;
  final bool belowMinimum;
  final bool dailyLossReached;
  final bool drawdownReached;

  final SetupSizeSource source;

  /// معاينة الجهاز والخادم لسّا عم يحسب (الرقم رح يتبدّل)
  final bool pending;

  /// رقم الخادم (وإلا محسوب على الجهاز بنفس المعادلة)
  bool get fromServer => source == SetupSizeSource.server;
}

String _display(String? currency) {
  final c = (currency ?? kRiskAccountCurrency).trim().toUpperCase();
  return kUsdAliases.contains(c) ? kRiskAccountCurrency : c;
}

final setupSizeViewProvider = Provider.autoDispose.family<SetupSizeView, SetupSizeKey>((ref, key) {
  final entry = key.entry;
  final stop = key.stop;
  if (entry == null || stop == null || entry == stop) return const SetupSizeHidden();

  final profileState = ref.watch(riskProfileProvider);
  final profile = profileState.valueOrNull;
  if (profile == null) {
    if (profileState.isLoading) return const SetupSizeLoading();
    final error = profileState.error;
    // ما انحمّلت أبدًا وبلا اتصال: سطر الدعوة ("Set" بيفتح الشاشة بحالة بلا اتصال)
    if (error is ApiException && error.isOffline) return const SetupSizeNeedsLimits();
    return const SetupSizeFailed(offline: false, canRetry: true);
  }
  if (!profile.isSet) return const SetupSizeNeedsLimits();

  final stopDistance = (entry - stop).abs();
  SetupSizeView local({required bool offline, bool pending = false}) {
    final spec = ref.watch(goldInstrumentProvider).valueOrNull?.spec;
    final estimate = spec == null
        ? null
        : estimatePositionSize(
            spec: spec,
            balance: profile.accountSize,
            riskPct: profile.riskPerTradePct,
            accountCurrency: profile.currency,
            buy: key.buy,
            entry: entry,
            stop: stop,
          );
    if (estimate == null) {
      return pending ? const SetupSizeLoading() : SetupSizeFailed(offline: offline, canRetry: !offline);
    }
    return SetupSizeShown(
      lots: estimate.lots,
      riskAmount: estimate.riskAmount,
      currency: profile.displayCurrency,
      balance: profile.accountSize,
      riskPct: profile.riskPerTradePct,
      stopDistance: stopDistance,
      feasible: estimate.feasible,
      belowMinimum: estimate.belowMinimum,
      source: offline ? SetupSizeSource.offline : SetupSizeSource.device,
      pending: pending,
    );
  }

  if (!ref.watch(labConnectionProvider.select((c) => c.online))) return local(offline: true);

  final server = ref.watch(aiSetupSizeProvider(key.setupId));
  return server.when(
    skipLoadingOnRefresh: true,
    loading: () => local(offline: false, pending: true),
    error: (error, _) => local(offline: error is ApiException && error.isOffline),
    data: (result) => switch (result) {
      AiSizeReady(:final size) => SetupSizeShown(
          lots: size.lots,
          riskAmount: size.riskAmount,
          currency: _display(size.currency ?? profile.currency),
          balance: size.balance ?? profile.accountSize,
          riskPct: size.riskPerTradePct ?? profile.riskPerTradePct,
          stopDistance: stopDistance,
          feasible: size.feasible,
          belowMinimum: size.belowMinimum,
          dailyLossReached: size.dailyLossReached,
          drawdownReached: size.drawdownReached,
          source: SetupSizeSource.server,
        ),
      // 422: الخادم ما بيقدر يستعمل الملف = متل "مش محدد"
      AiSizeUnavailable(needsRiskProfile: true) => const SetupSizeNeedsLimits(),
      AiSizeUnavailable() => local(offline: false),
    },
  );
});

/// "Try again" بالقسم: الحدود (إذا ما انحمّلت) وحجم الخادم
void retrySetupSize(WidgetRef ref, String setupId) {
  if (ref.read(riskProfileProvider).hasError) ref.read(riskProfileProvider.notifier).retry();
  ref.invalidate(aiSetupSizeProvider(setupId));
}
