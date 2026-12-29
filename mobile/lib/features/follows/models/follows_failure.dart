import 'package:flutter/foundation.dart';

import '../../../core/network/api_exception.dart';

/// ليش فشل طلب متابعة / ملف عام / قائمة (العقد + الشبكة)
enum FollowsFailureKind {
  /// بلا اتصال (ما في طلب، أو الطلب ما وصل)
  offline,
  timeout,

  /// 401: الجلسة انتهت (الـ interceptor جرّب refresh، والتطبيق بيرجع لـ Welcome)
  sessionEnded,
  forbidden,

  /// 404: الحساب مش موجود / موقوف
  notFound,

  /// 400: ما بتقدر تتابع هالحساب (حالك، أو مش محلل ولا خبير)
  notFollowable,

  /// 409 / 422 (`detail.code` إذا في)
  rejected,

  /// 429 (+ Retry-After)
  rateLimited,

  /// 503: الميزة مطفية عالخادم (رسالة هادية)
  unavailable,
  generic,
}

@immutable
final class FollowsFailure implements Exception {
  const FollowsFailure(this.kind, {this.retryAfter, this.code, this.message});

  final FollowsFailureKind kind;
  final Duration? retryAfter;

  /// `detail.code` إذا الخادم بعت واحد
  final String? code;

  /// نص الخادم (لـ 409 / 422 بلا رمز معروف)
  final String? message;

  bool get canRetry => switch (kind) {
        FollowsFailureKind.sessionEnded ||
        FollowsFailureKind.forbidden ||
        FollowsFailureKind.notFound ||
        FollowsFailureKind.notFollowable =>
          false,
        _ => true,
      };

  @override
  String toString() => 'FollowsFailure(${kind.name}${code == null ? '' : ', $code'})';
}

/// أي خطأ → حالة الشاشة / الرسالة
FollowsFailure followsFailureFrom(Object error) {
  if (error is FollowsFailure) return error;
  if (error is! ApiException) return const FollowsFailure(FollowsFailureKind.generic);
  final kind = switch (error.kind) {
    ApiErrorKind.network || ApiErrorKind.certificate => FollowsFailureKind.offline,
    ApiErrorKind.timeout => FollowsFailureKind.timeout,
    ApiErrorKind.unauthorized => FollowsFailureKind.sessionEnded,
    ApiErrorKind.forbidden => FollowsFailureKind.forbidden,
    ApiErrorKind.notFound => FollowsFailureKind.notFound,
    ApiErrorKind.validation when error.statusCode == 400 => FollowsFailureKind.notFollowable,
    ApiErrorKind.conflict || ApiErrorKind.validation => FollowsFailureKind.rejected,
    ApiErrorKind.rateLimited => FollowsFailureKind.rateLimited,
    ApiErrorKind.server when error.statusCode == 503 => FollowsFailureKind.unavailable,
    _ => FollowsFailureKind.generic,
  };
  return FollowsFailure(kind, retryAfter: error.retryAfter, code: error.code, message: error.message);
}
