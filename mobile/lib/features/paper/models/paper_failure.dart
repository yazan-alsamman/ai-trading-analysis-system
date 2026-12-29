import 'package:flutter/foundation.dart';

import '../../../core/network/api_error_text.dart';
import '../../../core/network/api_exception.dart';
import '../../../l10n/app_localizations.dart';

/// ليش ما انعرض حساب التدريب (عقد `/me/paper/*` + الشبكة)
enum PaperFailureKind {
  /// بلا اتصال / مهلة (بيرجع يحمّل لحالو لما يرجع الاتصال)
  offline,

  /// 401: الجلسة انتهت (الـ interceptor جرّب refresh، والتطبيق بيرجع لـ Welcome)
  sessionEnded,
  forbidden,
  notFound,

  /// 429 (+ Retry-After)
  rateLimited,

  /// 503 `not_configured`: الميزة مطفية عالخادم (رسالة هادية)
  unavailable,
  generic,
}

@immutable
final class PaperFailure {
  const PaperFailure(this.kind, {this.retryAfter});

  final PaperFailureKind kind;
  final Duration? retryAfter;

  bool get canRetry => switch (kind) {
        PaperFailureKind.sessionEnded || PaperFailureKind.forbidden => false,
        _ => true,
      };
}

/// أي خطأ تحميل → حالة الشاشة
PaperFailure paperFailureFrom(Object error) {
  if (error is PaperFailure) return error;
  if (error is! ApiException) return const PaperFailure(PaperFailureKind.generic);
  final kind = switch (error.kind) {
    ApiErrorKind.network || ApiErrorKind.timeout => PaperFailureKind.offline,
    ApiErrorKind.unauthorized => PaperFailureKind.sessionEnded,
    ApiErrorKind.forbidden => PaperFailureKind.forbidden,
    ApiErrorKind.notFound => PaperFailureKind.notFound,
    ApiErrorKind.rateLimited => PaperFailureKind.rateLimited,
    ApiErrorKind.server when error.statusCode == 503 => PaperFailureKind.unavailable,
    _ => PaperFailureKind.generic,
  };
  return PaperFailure(kind, retryAfter: error.retryAfter);
}

/// 503 = الميزة مطفية عالخادم
bool isPaperOff(Object error) => error is ApiException && error.statusCode == 503;

/// `detail.code` تبع حساب التدريب → نص (null = مش معروف)
String? paperErrorCodeText(AppLocalizations l10n, String code) => switch (code) {
      'market_closed' => l10n.paperErrMarketClosed,
      'no_price' => l10n.paperErrNoPrice,
      'too_many_positions' => l10n.paperErrTooManyPositions,
      'too_many_orders' => l10n.paperErrTooManyOrders,
      'invalid_lots' => l10n.paperErrInvalidLots,
      'invalid_price' => l10n.paperErrInvalidPrice,
      'invalid_stop_loss' => l10n.paperErrInvalidStopLoss,
      'invalid_take_profit' => l10n.paperErrInvalidTakeProfit,
      'insufficient_margin' => l10n.paperErrInsufficientMargin,
      'no_contract_spec' || 'unsupported_currency' || 'inactive_instrument' => l10n.paperErrNotTradable,
      'not_pending' => l10n.paperErrNotPending,
      'not_open' => l10n.paperErrNotOpen,
      'invalid_leverage' => l10n.paperErrInvalidLeverage,
      'not_configured' => l10n.paperUnavailableBody,
      _ => null,
    };

/// نص أي خطأ لعملية (أمر، إلغاء، سكّر، تعديل، إعادة ضبط، رافعة)
String paperErrorText(AppLocalizations l10n, Object error) {
  if (error is! ApiException) return l10n.apiErrGeneric;
  if (error.code case final code?) {
    if (paperErrorCodeText(l10n, code) case final text?) return text;
  }
  return switch (error.kind) {
    ApiErrorKind.unauthorized => l10n.paperErrSession,
    ApiErrorKind.forbidden => l10n.paperErrForbidden,
    ApiErrorKind.notFound => l10n.paperErrNotFound,
    ApiErrorKind.conflict => l10n.paperErrConflict,
    ApiErrorKind.validation => l10n.paperErrRejected,
    ApiErrorKind.server when error.statusCode == 503 => l10n.paperUnavailableBody,
    _ => apiErrorText(l10n, error),
  };
}

/// نص حالة الشاشة الكاملة
String paperFailureText(AppLocalizations l10n, PaperFailure failure) => switch (failure.kind) {
      PaperFailureKind.offline => l10n.paperOfflineBody,
      PaperFailureKind.sessionEnded => l10n.paperErrSession,
      PaperFailureKind.forbidden => l10n.paperErrForbidden,
      PaperFailureKind.notFound => l10n.paperErrNotFound,
      PaperFailureKind.rateLimited => failure.retryAfter == null || failure.retryAfter!.inSeconds <= 0
          ? l10n.apiErrRateLimited
          : l10n.apiErrRateLimitedIn(failure.retryAfter!.inSeconds),
      PaperFailureKind.unavailable => l10n.paperUnavailableBody,
      PaperFailureKind.generic => l10n.paperLoadFailed,
    };
