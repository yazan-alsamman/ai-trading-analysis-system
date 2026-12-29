import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_error_text.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../../calendar/widgets/calendar_labels.dart' show calendarClock, calendarShortDate;
import '../../markets/data/instrument_resolver.dart';
import '../../strategy_lab/models/custom_strategy_models.dart';
import '../../strategy_lab/view_models/custom_strategies_providers.dart';
import '../../strategy_lab/widgets/strategy_lab_text.dart';
import '../models/strategy_signals_failure.dart';
import '../models/strategy_signals_models.dart';

// MOBILE-07: نصوص مشتركة (أسماء الاستراتيجيات، الأخطاء، حالة الخطأ بالشاشات).

/// اسم الاستراتيجية بلا إعدادات: الجاهزة بترجمتنا، المخصّصة باسمها من "استراتيجياتي"
String liveStrategyName(AppLocalizations l10n, WidgetRef ref, String strategyKey) {
  if (!isCustomStrategyKey(strategyKey)) return strategyPlainName(l10n, strategyKey);
  return ref.watch(myStrategyByKeyProvider(strategyKey))?.name ?? l10n.customStrategyFallbackName;
}

/// عنوان التفعيل: اسمه إذا في، وإلا اسم الاستراتيجية
String activationTitle(AppLocalizations l10n, WidgetRef ref, StrategyActivation a) =>
    a.name ?? liveStrategyName(l10n, ref, a.strategyKey);

/// instrument_id → الرمز (من الحلّ؛ ولا مرة مكتوب)
final liveSymbolByInstrumentIdProvider = Provider<Map<String, String>>((ref) {
  final resolved = ref.watch(resolvedInstrumentsProvider).valueOrNull ?? const {};
  return {for (final r in resolved.values) r.id: r.symbol};
});

/// instrument_id → دقة الأسعار (2 إذا مش معروف: التطبيق ذهب بس)
final livePrecisionByInstrumentIdProvider = Provider<Map<String, int>>((ref) {
  final resolved = ref.watch(resolvedInstrumentsProvider).valueOrNull ?? const {};
  return {for (final r in resolved.values) r.id: r.precision};
});

/// أي طلب فشل (409 / 400 إلهم معنى بالتفعيل بس)
enum LiveAction { activate, change, load }

String strategySignalsFailureText(AppLocalizations l10n, Object error, LiveAction action) {
  final failure = strategySignalsFailureFrom(error);
  if (failure.code case final code?) {
    if (apiErrorCodeText(l10n, code) case final known?) return known;
  }
  return switch (failure.kind) {
    StrategySignalsFailureKind.offline => action == LiveAction.load ? l10n.ssOfflineBody : l10n.ssErrOffline,
    StrategySignalsFailureKind.timeout => l10n.apiErrTimeout,
    StrategySignalsFailureKind.sessionEnded => l10n.ssErrSession,
    StrategySignalsFailureKind.forbidden => l10n.ssErrForbidden,
    StrategySignalsFailureKind.notFound => l10n.ssErrNotFound,
    StrategySignalsFailureKind.duplicate => l10n.ssErrDuplicate,
    StrategySignalsFailureKind.limitReached => l10n.ssErrLimit,
    StrategySignalsFailureKind.invalid => l10n.ssErrInvalid,
    StrategySignalsFailureKind.rateLimited => switch (failure.retryAfter) {
        final wait? when wait.inSeconds > 0 => l10n.apiErrRateLimitedIn(wait.inSeconds),
        _ => l10n.apiErrRateLimited,
      },
    StrategySignalsFailureKind.unavailable => l10n.ssUnavailableBody,
    StrategySignalsFailureKind.generic => action == LiveAction.load ? l10n.ssSignalsLoadError : l10n.ssErrAction,
  };
}

/// حالة الخطأ بشاشة قائمة: offline و503 هادية (ولا مرة أحمر)، الباقي ErrorState
/// مع "حاول مجددًا" لما في معنى. [loadError] = نص الفشل العام للشاشة.
class StrategySignalsFailureView extends StatelessWidget {
  const StrategySignalsFailureView({super.key, required this.error, required this.onRetry, required this.loadError});

  final Object error;
  final VoidCallback onRetry;
  final String loadError;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final failure = strategySignalsFailureFrom(error);
    final text = failure.kind == StrategySignalsFailureKind.generic
        ? loadError
        : strategySignalsFailureText(l10n, failure, LiveAction.load);
    return switch (failure.kind) {
      StrategySignalsFailureKind.offline => EmptyState(
          illustrated: true,
          icon: Icons.cloud_off_outlined,
          title: l10n.offlineBannerTitle,
          message: text,
          actionLabel: l10n.tryAgain,
          onAction: onRetry,
        ),
      StrategySignalsFailureKind.unavailable => EmptyState(
          icon: Icons.notifications_paused_outlined,
          title: l10n.ssUnavailableTitle,
          message: text,
          actionLabel: l10n.tryAgain,
          onAction: onRetry,
        ),
      _ => ErrorState(message: text, onRetry: failure.canRetry ? onRetry : null),
    };
  }
}

/// سبب إنو الخطة ما بتنفع (`invalid_reason`)
String planInvalidText(AppLocalizations l10n, String reason) => switch (reason) {
      'stop_unavailable' => l10n.ssInvalidStop,
      'stop_wrong_side' => l10n.ssInvalidStopSide,
      'atr_unavailable' => l10n.ssInvalidAtr,
      'no_equity' => l10n.ssInvalidEquity,
      'size_below_min' => l10n.ssInvalidMinSize,
      _ => l10n.ssInvalidOther,
    };

/// وقت الإشارة بتوقيت الجهاز وبأرقام لاتينية: اليوم = الساعة بس (12 / 24 حسب
/// الهاتف)، وإلا "21 أكتوبر 13:00" / "Oct 21 1:00 PM". فيه كلمة الشهر بالعربي،
/// فبينعرض بخط النص (مش خط الأرقام).
String liveSignalTime(BuildContext context, DateTime utc, {DateTime? now}) {
  final local = utc.toLocal();
  final today = (now ?? DateTime.now()).toLocal();
  final sameDay = local.year == today.year && local.month == today.month && local.day == today.day;
  final clock = calendarClock(context, utc);
  return sameDay ? clock : '${calendarShortDate(context, local)} $clock';
}
