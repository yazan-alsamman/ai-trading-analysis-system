import 'package:flutter/material.dart';

import '../../../core/network/api_error_text.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../models/ai_trades_failure.dart';

/// أي طلب فشل: الأخد، التراجع، أو تحميل القائمة (409 إلو معنى مختلف بكل وحدة)
enum AiTradesAction { take, untake, load }

/// النص المعروض لخطأ (رمز الخادم المعروف أولًا)
String aiTradesFailureText(AppLocalizations l10n, Object error, AiTradesAction action) {
  final failure = aiTradesFailureFrom(error);
  if (failure.code case final code?) {
    if (apiErrorCodeText(l10n, code) case final known?) return known;
  }
  return switch (failure.kind) {
    AiTradesFailureKind.offline => action == AiTradesAction.load ? l10n.aiTrOfflineBody : l10n.aiTrErrOffline,
    AiTradesFailureKind.timeout => l10n.apiErrTimeout,
    AiTradesFailureKind.sessionEnded => l10n.aiTrErrSession,
    AiTradesFailureKind.forbidden => l10n.aiTrErrForbidden,
    AiTradesFailureKind.notFound => l10n.aiTrErrNotFound,
    AiTradesFailureKind.conflict => switch (action) {
        AiTradesAction.take => l10n.aiTrErrTakeConflict,
        AiTradesAction.untake => l10n.aiTrErrUndoConflict,
        AiTradesAction.load => l10n.aiTrErrConflict,
      },
    AiTradesFailureKind.invalid => l10n.aiTrErrInvalid,
    AiTradesFailureKind.rateLimited => switch (failure.retryAfter) {
        final wait? when wait.inSeconds > 0 => l10n.apiErrRateLimitedIn(wait.inSeconds),
        _ => l10n.apiErrRateLimited,
      },
    AiTradesFailureKind.unavailable => l10n.aiTrUnavailableBody,
    AiTradesFailureKind.generic => action == AiTradesAction.load ? l10n.aiTrLoadError : l10n.aiTrErrAction,
  };
}

/// حالة الخطأ بشاشة القائمة: offline و503 هادية (ولا مرة أحمر)، الباقي
/// ErrorState مع "حاول مجددًا" لما في معنى
class AiTradesFailureView extends StatelessWidget {
  const AiTradesFailureView({super.key, required this.error, required this.onRetry});

  final Object error;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final failure = aiTradesFailureFrom(error);
    final text = aiTradesFailureText(l10n, failure, AiTradesAction.load);
    return switch (failure.kind) {
      AiTradesFailureKind.offline => EmptyState(
          illustrated: true,
          icon: Icons.cloud_off_outlined,
          title: l10n.offlineBannerTitle,
          message: text,
          actionLabel: l10n.tryAgain,
          onAction: onRetry,
        ),
      AiTradesFailureKind.unavailable => EmptyState(
          icon: Icons.menu_book_outlined,
          title: l10n.aiTrUnavailableTitle,
          message: text,
          actionLabel: l10n.tryAgain,
          onAction: onRetry,
        ),
      _ => ErrorState(message: text, onRetry: failure.canRetry ? onRetry : null),
    };
  }
}
