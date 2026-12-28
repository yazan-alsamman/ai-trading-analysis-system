import 'package:flutter/foundation.dart';

import '../../../core/network/api_exception.dart';

/// ليش فشل طلب "I took this trade" / "AI trades I took" (العقد + الشبكة)
enum AiTradesFailureKind {
  /// بلا اتصال (ما في طلب، أو الطلب ما وصل)
  offline,
  timeout,

  /// 401: الجلسة انتهت (الـ interceptor جرّب refresh، والتطبيق بيرجع لـ Welcome)
  sessionEnded,
  forbidden,

  /// 404: الـ setup مش موجود / مش إلك
  notFound,

  /// 409: الـ setup مش ARMED / ACTIVE (أخد)، أو خلص (تراجع)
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
final class AiTradesFailure implements Exception {
  const AiTradesFailure(this.kind, {this.retryAfter, this.code});

  final AiTradesFailureKind kind;
  final Duration? retryAfter;

  /// `detail.code` إذا الخادم بعت واحد
  final String? code;

  bool get canRetry => switch (kind) {
        AiTradesFailureKind.sessionEnded || AiTradesFailureKind.forbidden || AiTradesFailureKind.notFound => false,
        _ => true,
      };

  @override
  String toString() => 'AiTradesFailure(${kind.name}${code == null ? '' : ', $code'})';
}

/// أي خطأ → حالة الشاشة / الـ sheet
AiTradesFailure aiTradesFailureFrom(Object error) {
  if (error is AiTradesFailure) return error;
  if (error is! ApiException) return const AiTradesFailure(AiTradesFailureKind.generic);
  final kind = switch (error.kind) {
    ApiErrorKind.network => AiTradesFailureKind.offline,
    ApiErrorKind.timeout => AiTradesFailureKind.timeout,
    ApiErrorKind.unauthorized => AiTradesFailureKind.sessionEnded,
    ApiErrorKind.forbidden => AiTradesFailureKind.forbidden,
    ApiErrorKind.notFound => AiTradesFailureKind.notFound,
    ApiErrorKind.conflict => AiTradesFailureKind.conflict,
    ApiErrorKind.validation => AiTradesFailureKind.invalid,
    ApiErrorKind.rateLimited => AiTradesFailureKind.rateLimited,
    ApiErrorKind.server when error.statusCode == 503 => AiTradesFailureKind.unavailable,
    _ => AiTradesFailureKind.generic,
  };
  return AiTradesFailure(kind, retryAfter: error.retryAfter, code: error.code);
}
