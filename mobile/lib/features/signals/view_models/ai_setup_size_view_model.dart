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
// - PR #184 (USER DECISION 2026-12-30): رفض الخادم لحارس مخاطرة (409، أو أي 4xx
//   جسمه / رمزه بيذكر الخسارة اليومية / التراجع / guard) = رسالة الحارس بس، بلا
//   رقم ولا تقدير جهاز (ولا تعبئة مسبقة من المعاينة). تقدير الجهاز بس لما الخادم ما
//   انوصل: بلا اتصال / مهلة = "Estimate (offline)"، 5xx = "Estimate on this device
//   (couldn't reach the server)". باقي 4xx (403 / 404) = رسالة هادية بلا تقدير.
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

/// سبب رفض الخادم ([SetupSizeRefused])
enum SetupSizeRefusal {
  /// حد الخسارة اليومي
  dailyLoss,

  /// أقصى تراجع
  drawdown,

  /// حارس تاني / 409 بلا سبب معروف
  guard,

  /// 403 / 404 / 401 / 429...: مش حارس، رسالة هادية
  unavailable,
}

/// الخادم رفض: بلا رقم أبدًا (ولا تقدير جهاز)
@immutable
final class SetupSizeRefused extends SetupSizeView {
  const SetupSizeRefused(this.reason);

  final SetupSizeRefusal reason;

  /// رفض حارس مخاطرة (بأسلوب ملاحظة الحارس)
  bool get isGuard => reason != SetupSizeRefusal.unavailable;
}

/// يقرأ سبب الحارس من رمز / نص الخادم (null = ما في سبب حارس)
SetupSizeRefusal? guardRefusalOf({String? code, String? message}) {
  final text = '${code ?? ''} ${message ?? ''}'.toLowerCase();
  if (text.contains('daily_loss') || text.contains('daily loss')) return SetupSizeRefusal.dailyLoss;
  if (text.contains('drawdown')) return SetupSizeRefusal.drawdown;
  if (text.contains('guard')) return SetupSizeRefusal.guard;
  return null;
}

/// مصدر الرقم المعروض
enum SetupSizeSource {
  /// `GET /ai/setups/{id}/size`
  server,

  /// نفس المعادلة على الجهاز، بلا اتصال
  offline,

  /// نفس المعادلة على الجهاز: الخادم لسّا ما جاوب ([SetupSizeShown.pending]) أو ما
  /// انوصل (5xx)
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
    error: (error, _) {
      if (error is ApiException) {
        if (error.isOffline) return local(offline: true);
        final status = error.statusCode ?? 0;
        // 4xx يلي انرمى (401 / 429): رفض مش انقطاع = بلا تقدير
        if (status >= 400 && status < 500) {
          final guard = guardRefusalOf(code: error.code, message: error.message);
          return SetupSizeRefused(guard ?? SetupSizeRefusal.unavailable);
        }
      }
      // 5xx / ما في رمز (الخادم ما انوصل): تقدير الجهاز
      return local(offline: false);
    },
    data: (result) => switch (result) {
      // 200 بحارس (0 لوت): نفس رسالة الحارس بس، بلا رقم
      AiSizeReady(:final size) when size.dailyLossReached => const SetupSizeRefused(SetupSizeRefusal.dailyLoss),
      AiSizeReady(:final size) when size.drawdownReached => const SetupSizeRefused(SetupSizeRefusal.drawdown),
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
      final AiSizeUnavailable refused => _refused(refused),
    },
  );
});

/// الخادم جاوب برفض (4xx): أبدًا ما في تقدير جهاز
SetupSizeView _refused(AiSizeUnavailable r) {
  final guard = guardRefusalOf(code: r.code, message: r.message);
  if (guard != null) return SetupSizeRefused(guard);
  // 409 = الخادم رفض يحسب هالصفقة: متل الحارس (بلا رقم)
  if (r.statusCode == 409) return const SetupSizeRefused(SetupSizeRefusal.guard);
  // 422: الخادم ما بيقدر يستعمل الملف = متل "مش محدد"
  if (r.needsRiskProfile) return const SetupSizeNeedsLimits();
  return const SetupSizeRefused(SetupSizeRefusal.unavailable);
}

/// "Try again" بالقسم: الحدود (إذا ما انحمّلت) وحجم الخادم
void retrySetupSize(WidgetRef ref, String setupId) {
  if (ref.read(riskProfileProvider).hasError) ref.read(riskProfileProvider.notifier).retry();
  ref.invalidate(aiSetupSizeProvider(setupId));
}
