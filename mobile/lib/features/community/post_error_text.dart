import '../../core/network/api_error_text.dart';
import '../../core/network/api_exception.dart';
import '../../l10n/app_localizations.dart';
import 'view_models/posts_view_model.dart';

/// رسالة وحدة لفشل عملية منشور (R6b)، EN + AR فوق محلّل الأخطاء (R2).
/// [creating] = النشر من الـ composer (المسودة بتضل بالخانة بكل الحالات).
/// 401 بيمرّ أول على الـ refresh المشترك (إذا انرفض → تسجيل خروج، R2/R3).
String postErrorText(AppLocalizations l10n, Object error, {bool creating = false}) {
  final offline = creating ? l10n.postOffline : l10n.postsOfflineAction;
  if (error is PostsOfflineException) return offline;
  if (error is! ApiException) return creating ? l10n.postFailed : l10n.postActionFailed;
  if (error.isOffline) return offline;
  if (error.code != null && apiErrorCodeText(l10n, error.code!) != null) return apiErrorText(l10n, error);
  return switch (error.kind) {
    // TODO(B02): النشر للمتداول بيحتاج تغيير الخادم (D0b)؛ إذا صاحب الـ backend
    // رفض: "New post" بينخفى للمتداول (D6 5). لهلق: 403 = رسالة والمسودة بتضل.
    ApiErrorKind.forbidden => creating ? l10n.postForbidden : l10n.postNotAllowed,
    ApiErrorKind.notFound => l10n.postGone,
    ApiErrorKind.validation => creating ? l10n.postRejected : l10n.postActionFailed,
    // الحدّ اليومي للنشر (Retry-After)؛ باقي الـ 429 بالثواني متل كل التطبيق
    ApiErrorKind.rateLimited when creating => switch (error.retryAfter) {
        final wait? when wait > Duration.zero => l10n.postDailyLimit(waitText(l10n, wait)),
        _ => l10n.postDailyLimitLater,
      },
    _ => apiErrorText(l10n, error),
  };
}

/// مدة الانتظار مقرّبة لفوق: ساعات / دقايق / ثواني
String waitText(AppLocalizations l10n, Duration wait) {
  final seconds = wait.inSeconds;
  if (seconds >= 3600) return l10n.waitHours('${(seconds / 3600).ceil()}');
  if (seconds >= 60) return l10n.authWaitMinutes('${(seconds / 60).ceil()}');
  return l10n.authWaitSeconds('$seconds');
}
