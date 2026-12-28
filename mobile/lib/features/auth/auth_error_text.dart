import '../../core/network/api_error_text.dart';
import '../../core/network/api_exception.dart';
import '../../l10n/app_localizations.dart';

// ═══════════════════════════════════════════════════════════
// نص أخطاء الحسابات (R3) - فوق apiErrorText (R2)
// ═══════════════════════════════════════════════════════════
//
// حسب العملية (نفس الرمز إلو معنى مختلف):
// - login: 401 = بريد أو كلمة سر غلط؛ 429 = حد الدخول (5 بالدقيقة لكل بريد) أو
//   القفل بعد محاولات فاشلة كتير → "حاول بعد {الوقت}" من Retry-After.
// - register: 409 = البريد مستعمل.
// - password: 400 = الحالية غلط.
// - loginCode (دخول بكود واتساب): 401 = الكود مش صالح؛ 429 = "حاول بعد"؛ 503 (الخدمة
//   مطفية بالخادم) = رسالة هادية بتدلّ على الدخول بالبريد وكلمة السر.
// - 403 = حساب معطّل، 422 = حقول (كلمة السر / البريد / الاسم)، رمز معروف
//   (`detail.code`) = نصّه المترجم، ما في نت = authOffline.
// ما في نص إنجليزي من السيرفر لمستخدم عربي إلا لرمز مش معروف (apiErrorText).

enum AuthAction { login, register, password, profile, phone, loginCode }

String authErrorText(AppLocalizations l10n, Object? error, AuthAction action) {
  if (error is! ApiException) return _generic(l10n, action);
  if (error.isOffline) return l10n.authOffline;

  final code = error.code;
  if (action == AuthAction.loginCode &&
      (code == 'otp_not_configured' || code == 'otp_unavailable' || error.statusCode == 503)) {
    return l10n.otpLoginUnavailable;
  }
  if (code != null) {
    final known = apiErrorCodeText(l10n, code);
    if (known != null) return known;
  }

  switch (error.kind) {
    case ApiErrorKind.unauthorized when action == AuthAction.loginCode:
      return l10n.apiErrInvalidCode;
    case ApiErrorKind.unauthorized when action == AuthAction.login:
      return l10n.authErrWrongCredentials;
    case ApiErrorKind.conflict when action == AuthAction.register:
      return l10n.authErrEmailTaken;
    case ApiErrorKind.validation when action == AuthAction.password && error.statusCode == 400:
      return l10n.authErrCurrentPassword;
    case ApiErrorKind.forbidden:
      return l10n.authErrInactive;
    case ApiErrorKind.validation when error.statusCode == 422:
      return _fieldText(l10n, error.fieldErrors);
    case ApiErrorKind.rateLimited:
      final wait = error.retryAfter;
      if (action == AuthAction.login || action == AuthAction.register || action == AuthAction.loginCode) {
        return wait == null || wait.inSeconds <= 0
            ? l10n.authErrTooManyAttemptsLater
            : l10n.authErrTooManyAttempts(waitText(l10n, wait));
      }
      return apiErrorText(l10n, error);
    case ApiErrorKind.server when error.statusCode == 503:
      return l10n.apiErrServiceUnavailable;
    case ApiErrorKind.server || ApiErrorKind.unknown || ApiErrorKind.notFound:
      return _generic(l10n, action);
    default:
      return apiErrorText(l10n, error);
  }
}

/// 45 ث / 15 د (تقريب لفوق للدقيقة من 60 ث وطالع)
String waitText(AppLocalizations l10n, Duration wait) {
  final seconds = wait.inSeconds;
  if (seconds < 60) return l10n.authWaitSeconds('${seconds < 1 ? 1 : seconds}');
  return l10n.authWaitMinutes('${(seconds / 60).ceil()}');
}

String _fieldText(AppLocalizations l10n, Map<String, String> fields) {
  final names = fields.keys.toSet();
  if (names.contains('password') || names.contains('new_password')) return l10n.authErrWeakPassword;
  if (names.contains('email')) return l10n.enterValidEmail;
  if (names.contains('phone')) return l10n.phoneInvalid;
  return l10n.authErrCheckDetails;
}

String _generic(AppLocalizations l10n, AuthAction action) => switch (action) {
      AuthAction.login || AuthAction.loginCode => l10n.loginFailed,
      AuthAction.register => l10n.registerFailed,
      AuthAction.password => l10n.couldNotUpdatePassword,
      AuthAction.profile => l10n.couldNotSaveChanges,
      AuthAction.phone => l10n.apiErrGeneric,
    };
