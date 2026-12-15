import '../../core/network/api_error_text.dart';
import '../../core/network/api_exception.dart';
import '../../l10n/app_localizations.dart';
import 'post_error_text.dart';
import 'view_models/expert_subscriptions_view_model.dart';

/// رسالة وحدة لفشل فتح الدفع (R8، EN + AR فوق محلّل الأخطاء). بكل الحالات ما
/// انفتح شي وما انسحب شي.
String checkoutErrorText(AppLocalizations l10n, Object error, {required String expertName}) {
  if (error is ExpertsOfflineException) return l10n.subscribeOffline;
  if (error is! ApiException) return l10n.subscribeFailed;
  if (error.isOffline) return l10n.subscribeOffline;
  return switch (error.kind) {
    ApiErrorKind.notFound => l10n.checkoutPlanUnavailable,
    ApiErrorKind.validation when error.statusCode == 400 => l10n.checkoutOwnPlan,
    ApiErrorKind.conflict => l10n.checkoutAlreadySubscribed(expertName),
    ApiErrorKind.unauthorized => l10n.checkoutSignedOut,
    ApiErrorKind.certificate => apiErrorText(l10n, error),
    ApiErrorKind.rateLimited => switch (error.retryAfter) {
        final wait? when wait > Duration.zero => l10n.checkoutRateLimitedIn(waitText(l10n, wait)),
        _ => l10n.checkoutRateLimited,
      },
    _ => l10n.subscribeFailed,
  };
}

/// رسالة وحدة لفشل الإلغاء / الرجوع عنه (ما تغيّر شي)
String subscriptionActionErrorText(AppLocalizations l10n, Object error) {
  if (error is ExpertsOfflineException) return l10n.expertOffline;
  if (error is! ApiException) return l10n.expertActionFailed;
  if (error.isOffline) return l10n.expertOffline;
  return switch (error.kind) {
    // انتهى أو تغيّر عالخادم: الحالة انقرت من جديد
    ApiErrorKind.conflict || ApiErrorKind.notFound => l10n.subscriptionChangedOnServer,
    ApiErrorKind.rateLimited || ApiErrorKind.unauthorized || ApiErrorKind.certificate => apiErrorText(l10n, error),
    _ => l10n.expertActionFailed,
  };
}
