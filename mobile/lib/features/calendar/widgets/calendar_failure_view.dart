import 'package:flutter/material.dart';

import '../../../core/network/api_error_text.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../models/calendar_failure.dart';

/// النص المعروض لخطأ (رمز الخادم المعروف أولًا)
String calendarFailureText(AppLocalizations l10n, CalendarFailure failure) {
  if (failure.code case final code?) {
    if (apiErrorCodeText(l10n, code) case final known?) return known;
  }
  return switch (failure.kind) {
    CalendarFailureKind.offline => l10n.calOfflineNoCache,
    CalendarFailureKind.timeout => l10n.apiErrTimeout,
    CalendarFailureKind.sessionEnded => l10n.calErrSession,
    CalendarFailureKind.forbidden => l10n.calErrForbidden,
    CalendarFailureKind.notFound => l10n.calNotFoundBody,
    CalendarFailureKind.conflict => l10n.calErrConflict,
    CalendarFailureKind.invalidRange => l10n.calErrRange,
    CalendarFailureKind.rateLimited => switch (failure.retryAfter) {
        final wait? when wait.inSeconds > 0 => l10n.apiErrRateLimitedIn(wait.inSeconds),
        _ => l10n.apiErrRateLimited,
      },
    CalendarFailureKind.unavailable => l10n.calUnavailableBody,
    CalendarFailureKind.generic => l10n.calLoadError,
  };
}

/// حالة الخطأ بالشاشة: offline و503 و404 حالات هادية (ولا مرة أحمر)، الباقي
/// ErrorState مع "حاول مجددًا" لما في معنى. [onChangeFilters]: 422 → "تغيير التصفية".
class CalendarFailureView extends StatelessWidget {
  const CalendarFailureView({super.key, required this.error, required this.onRetry, this.onChangeFilters});

  final Object error;
  final VoidCallback onRetry;
  final VoidCallback? onChangeFilters;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final failure = calendarFailureFrom(error);
    final text = calendarFailureText(l10n, failure);
    return switch (failure.kind) {
      CalendarFailureKind.offline => EmptyState(
          illustrated: true,
          icon: Icons.cloud_off_outlined,
          title: l10n.offlineBannerTitle,
          message: text,
        ),
      CalendarFailureKind.unavailable => EmptyState(
          icon: Icons.event_busy_outlined,
          title: l10n.calUnavailableTitle,
          message: text,
          actionLabel: l10n.tryAgain,
          onAction: onRetry,
        ),
      CalendarFailureKind.notFound => EmptyState(
          icon: Icons.event_busy_outlined,
          title: l10n.calNotFoundTitle,
          message: text,
        ),
      CalendarFailureKind.invalidRange when onChangeFilters != null => EmptyState(
          icon: Icons.date_range_rounded,
          title: l10n.calLoadError,
          message: text,
          actionLabel: l10n.calChangeFilters,
          onAction: onChangeFilters,
        ),
      _ => ErrorState(message: text, onRetry: failure.canRetry ? onRetry : null),
    };
  }
}
