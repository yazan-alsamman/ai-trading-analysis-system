import 'package:flutter/foundation.dart';

import '../../../core/database/cache_support.dart';
import '../../../core/network/api_exception.dart';

/// ليش ما انعرضت الحركة المتوقعة (كل حالة من عقد `/ai/volatility*` + الشبكة)
enum VolatilityFailureKind {
  /// بلا اتصال وما في نسخة محفوظة لليوم (بترجع تحمّل لحالها لما يرجع الاتصال)
  offline,
  timeout,

  /// 401: الجلسة انتهت (الـ interceptor جرّب refresh، والتطبيق بيرجع لـ Welcome)
  sessionEnded,
  forbidden,

  /// 404: الأداة مش معروفة عالخادم
  notFound,
  conflict,

  /// 422 (`detail.code` إذا في)
  invalid,

  /// 429 (+ Retry-After)
  rateLimited,

  /// 503: الميزة مطفية عالخادم (رسالة هادية)
  unavailable,
  generic,
}

@immutable
final class VolatilityFailure {
  const VolatilityFailure(this.kind, {this.retryAfter, this.code});

  final VolatilityFailureKind kind;
  final Duration? retryAfter;

  /// `detail.code` إذا الخادم بعت واحد
  final String? code;

  bool get canRetry => switch (kind) {
        VolatilityFailureKind.sessionEnded || VolatilityFailureKind.forbidden || VolatilityFailureKind.notFound => false,
        _ => true,
      };
}

/// أي خطأ → حالة الشاشة
VolatilityFailure volatilityFailureFrom(Object error) {
  if (error is VolatilityFailure) return error;
  if (error is NoSavedDataException) return const VolatilityFailure(VolatilityFailureKind.offline);
  if (error is! ApiException) return const VolatilityFailure(VolatilityFailureKind.generic);
  final kind = switch (error.kind) {
    ApiErrorKind.network => VolatilityFailureKind.offline,
    ApiErrorKind.timeout => VolatilityFailureKind.timeout,
    ApiErrorKind.unauthorized => VolatilityFailureKind.sessionEnded,
    ApiErrorKind.forbidden => VolatilityFailureKind.forbidden,
    ApiErrorKind.notFound => VolatilityFailureKind.notFound,
    ApiErrorKind.conflict => VolatilityFailureKind.conflict,
    ApiErrorKind.validation => VolatilityFailureKind.invalid,
    ApiErrorKind.rateLimited => VolatilityFailureKind.rateLimited,
    ApiErrorKind.server when error.statusCode == 503 => VolatilityFailureKind.unavailable,
    _ => VolatilityFailureKind.generic,
  };
  return VolatilityFailure(kind, retryAfter: error.retryAfter, code: error.code);
}
