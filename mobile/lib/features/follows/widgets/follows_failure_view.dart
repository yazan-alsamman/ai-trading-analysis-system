import 'package:flutter/material.dart';

import '../../../core/network/api_error_text.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../models/follows_failure.dart';

/// نص فشل متابعة / تحميل (رمز الخادم المعروف أولًا)
String followsFailureText(AppLocalizations l10n, Object error) {
  final failure = followsFailureFrom(error);
  if (failure.code case final code?) {
    if (apiErrorCodeText(l10n, code) case final known?) return known;
  }
  return switch (failure.kind) {
    FollowsFailureKind.offline => l10n.followErrOffline,
    FollowsFailureKind.timeout => l10n.apiErrTimeout,
    FollowsFailureKind.sessionEnded => l10n.followErrSession,
    FollowsFailureKind.forbidden => l10n.followErrForbidden,
    FollowsFailureKind.notFound => l10n.followErrNotFound,
    FollowsFailureKind.notFollowable => l10n.followErrNotFollowable,
    FollowsFailureKind.rejected => switch (failure.message?.trim()) {
        final m? when m.isNotEmpty => m,
        _ => l10n.followErrFailed,
      },
    FollowsFailureKind.rateLimited => switch (failure.retryAfter) {
        final wait? when wait.inSeconds > 0 => l10n.apiErrRateLimitedIn(wait.inSeconds),
        _ => l10n.apiErrRateLimited,
      },
    FollowsFailureKind.unavailable => l10n.followUnavailableBody,
    FollowsFailureKind.generic => l10n.followErrFailed,
  };
}

/// حالة خطأ تحميل (ملف / قائمة / منشورات): بلا اتصال و503 هادية (ولا مرة
/// أحمر)، 404 = "غير متاح"، الباقي ErrorState مع "حاول مجددًا" لما في معنى.
class FollowsFailureView extends StatelessWidget {
  const FollowsFailureView({super.key, required this.error, required this.onRetry, required this.loadError});

  final Object error;
  final VoidCallback onRetry;

  /// نص الفشل العام لهالشاشة ("تعذّر تحميل …")
  final String loadError;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final failure = followsFailureFrom(error);
    return switch (failure.kind) {
      FollowsFailureKind.offline => EmptyState(
          illustrated: true,
          icon: Icons.cloud_off_outlined,
          title: l10n.offlineBannerTitle,
          message: l10n.followOfflineBody,
          actionLabel: l10n.tryAgain,
          onAction: onRetry,
        ),
      FollowsFailureKind.unavailable => EmptyState(
          icon: Icons.pause_circle_outline_rounded,
          title: l10n.followUnavailableTitle,
          message: l10n.followUnavailableBody,
          actionLabel: l10n.tryAgain,
          onAction: onRetry,
        ),
      FollowsFailureKind.notFound => EmptyState(
          icon: Icons.person_off_outlined,
          title: l10n.followProfileGoneTitle,
          message: l10n.followProfileGoneBody,
        ),
      FollowsFailureKind.generic => ErrorState(message: loadError, onRetry: onRetry),
      _ => ErrorState(message: followsFailureText(l10n, failure), onRetry: failure.canRetry ? onRetry : null),
    };
  }
}
