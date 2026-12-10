import '../../core/network/api_error_text.dart';
import '../../core/network/api_exception.dart';
import '../../l10n/app_localizations.dart';
import 'models/comment.dart';
import 'view_models/comments_view_model.dart';

/// رسالة وحدة لفشل أي عملية تعليق (إرسال، رد، تعديل، حذف، "Show more")، EN + AR
/// فوق محلّل الأخطاء (R2). المسودة بتضل بالخانة بكل الحالات.
/// 401 بيمرّ أول على الـ refresh المشترك (إذا انرفض → تسجيل خروج، R2/R3).
String commentErrorText(AppLocalizations l10n, Object error) {
  if (error is CommentsOfflineException) return l10n.commentsOfflineAction;
  if (error is! ApiException) return l10n.commentActionFailed;
  if (error.isOffline) return l10n.commentsOfflineAction;
  if (error.code != null && apiErrorCodeText(l10n, error.code!) != null) return apiErrorText(l10n, error);
  return switch (error.kind) {
    ApiErrorKind.forbidden => l10n.commentForbidden,
    ApiErrorKind.notFound => l10n.commentGone,
    ApiErrorKind.validation => l10n.commentRejected,
    // 429 (مع الثواني من Retry-After)، 409، 5xx، ...
    _ => apiErrorText(l10n, error),
  };
}

/// R6b: نفس [commentErrorText]، بس 403 على تعليقات منشور = منشور للمشتركين
/// (التعليق مسكّر للي مش مشترك).
String commentErrorTextFor(AppLocalizations l10n, Object error, CommentTarget target) {
  if (target == CommentTarget.post && isCommentsLockedError(error)) return l10n.postCommentsLocked;
  return commentErrorText(l10n, error);
}

/// 403 = التعليقات مسكّرة (منشور مقفول)
bool isCommentsLockedError(Object? error) => error is ApiException && error.kind == ApiErrorKind.forbidden;
