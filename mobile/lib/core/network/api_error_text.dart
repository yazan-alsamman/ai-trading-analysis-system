import '../../l10n/app_localizations.dart';
import 'api_exception.dart';

// ═══════════════════════════════════════════════════════════
// نص الخطأ للمستخدم (R2) - المكان الوحيد يلي بيحوّل ApiException لنص
// ═══════════════════════════════════════════════════════════
//
// الترتيب:
// 1. `detail.code` معروف → نص مترجم (EN + AR). ما منعرض نص السيرفر الإنجليزي
//    لمستخدم عربي إذا الرمز معروف.
// 2. ما في اتصال / مهلة → "غير متصل" / "طوّل".
// 3. 429 بدون رمز معروف → "طلبات كتير" (مع الثواني إذا السيرفر بعتها). ما في
//    إعادة تلقائية: الشاشة بتعرض الوقت وبتخلّي المستخدم يقرّر.
// 4. غير هيك: نص السيرفر إذا موجود، وإلا نص عام.
//
// الرموز من BACKEND_GUIDE (OTP §4.2، تحليل الصور §6.7، الشات §6.13). كل ميزة
// بتضيف رموزها هون لما تنربط (وبتضيف مفاتيحها بـ app_localizations.dart).

/// الرمز → النص المترجم (null = رمز مش معروف)
String? apiErrorCodeText(AppLocalizations l10n, String code) => switch (code) {
      // OTP / واتساب
      'invalid_code' => l10n.apiErrInvalidCode,
      'phone_taken' => l10n.apiErrPhoneTaken,
      'invalid_phone' => l10n.apiErrInvalidPhone,
      'otp_resend_wait' => l10n.apiErrOtpResendWait,
      'otp_too_many' => l10n.apiErrOtpTooMany,
      'otp_busy' => l10n.apiErrBusy,
      'otp_not_configured' || 'otp_unavailable' => l10n.apiErrServiceUnavailable,
      // تحليل صورة الشارت
      'image_too_large' => l10n.apiErrImageTooLarge,
      'unsupported_image' => l10n.apiErrUnsupportedImage,
      'image_too_small' => l10n.apiErrImageTooSmall,
      'invalid_image' => l10n.apiErrInvalidImage,
      'not_a_chart' => l10n.apiErrNotAChart,
      'could_not_analyse' => l10n.apiErrCouldNotAnalyse,
      // مشتركة (تحليل الصور + الشات)
      'quota_exceeded' => l10n.apiErrQuotaExceeded,
      'blocked' => l10n.apiErrBlocked,
      'not_configured' || 'model_unavailable' => l10n.apiErrServiceUnavailable,
      'busy' || 'model_busy' => l10n.apiErrBusy,
      'timeout' => l10n.apiErrTimeout,
      // الشات
      'empty_answer' || 'could_not_answer' => l10n.apiErrRephrase,
      _ => null,
    };

/// النص يلي بينعرض للمستخدم لأي خطأ (ApiException أو غيره)
String apiErrorText(AppLocalizations l10n, Object error) {
  if (error is! ApiException) return l10n.apiErrGeneric;
  final code = error.code;
  if (code != null) {
    final known = apiErrorCodeText(l10n, code);
    if (known != null) return known;
  }
  // AUD1a: شهادة / TLS → تلميح تاريخ ووقت الجهاز
  if (error.kind == ApiErrorKind.certificate) return l10n.apiErrCertificate;
  if (error.kind == ApiErrorKind.network) return l10n.apiErrOffline;
  if (error.kind == ApiErrorKind.timeout) return l10n.apiErrTimeout;
  if (error.kind == ApiErrorKind.rateLimited && code == null) {
    final wait = error.retryAfter;
    return wait == null || wait.inSeconds <= 0 ? l10n.apiErrRateLimited : l10n.apiErrRateLimitedIn(wait.inSeconds);
  }
  final message = error.message?.trim();
  if (message != null && message.isNotEmpty) return message;
  return l10n.apiErrGeneric;
}
