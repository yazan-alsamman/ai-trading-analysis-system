import '../../core/network/api_error_text.dart';
import '../../core/network/api_exception.dart';
import '../../l10n/app_localizations.dart';
import 'view_models/posts_view_model.dart';

/// رسالة وحدة لفشل عملية منشور (R6b)، EN + AR فوق محلّل الأخطاء (R2).
/// [creating] = النشر من الـ composer (المسودة بتضل بالخانة بكل الحالات).
/// 401 بيمرّ أول على الـ refresh المشترك (إذا انرفض → تسجيل خروج، R2/R3).
///
/// [editing] = حفظ تعديل منشورك: 403 = انتهت مدة التعديل (رسالة هادية، مش خطأ أحمر).
String postErrorText(AppLocalizations l10n, Object error, {bool creating = false, bool editing = false}) {
  if (editing) return _editErrorText(l10n, error);
  final offline = creating ? l10n.postOffline : l10n.postsOfflineAction;
  if (error is PostsOfflineException) return offline;
  if (error is! ApiException) return creating ? l10n.postFailed : l10n.postActionFailed;
  if (error.isOffline) return offline;
  if (error.code != null && apiErrorCodeText(l10n, error.code!) != null) return apiErrorText(l10n, error);
  return switch (error.kind) {
    // R6e (2026-12-12): كل الأدوار بتنشر (المتداول كمان). 403 = الحساب ممنوع هلق:
    // رسالة والمسودة بتضل، وزر "New post" ما بينخفى أبدًا بسبب خطأ.
    ApiErrorKind.forbidden => creating ? l10n.postForbidden : l10n.postNotAllowed,
    ApiErrorKind.notFound => l10n.postGone,
    // 422 على `visibility`: "Subscribers only" للخبير بس (الخادم بيرفضها لغيره)
    ApiErrorKind.validation when creating && error.fieldErrors.containsKey('visibility') =>
      l10n.postVisibilityRejected,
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

/// تعديل منشور: النص بيضل بالخانة بكل الحالات
String _editErrorText(AppLocalizations l10n, Object error) {
  if (error is PostsOfflineException) return l10n.postEditOffline;
  if (error is! ApiException) return l10n.postActionFailed;
  if (error.isOffline) return l10n.postEditOffline;
  if (isPostEditExpired(error)) return l10n.postEditExpired;
  if (error.code != null && apiErrorCodeText(l10n, error.code!) != null) return apiErrorText(l10n, error);
  return switch (error.kind) {
    ApiErrorKind.notFound => l10n.postGone,
    ApiErrorKind.validation => l10n.postEditRejected,
    _ => apiErrorText(l10n, error),
  };
}

/// 403 على PATCH /posts/{id}: الخادم ما بيبعت `detail.code` (مدة الـ 24 ساعة خلصت
/// أو المنشور مخفي)، فكل 403 = "انتهت مدة التعديل"
bool isPostEditExpired(Object error) => error is ApiException && error.kind == ApiErrorKind.forbidden;
