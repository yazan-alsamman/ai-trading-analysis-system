import 'package:flutter/foundation.dart';

import '../../../core/network/api_exception.dart';

/// ليش فشل طلب الاقتراحات (العقد + الشبكة)
enum RecommendationsFailureKind {
  /// بلا اتصال
  offline,
  timeout,

  /// 401: الجلسة انتهت (الـ interceptor جرّب refresh، والتطبيق بيرجع لـ Welcome)
  sessionEnded,

  /// 403: الحساب ما إلو صلاحية
  forbidden,

  /// 404: الأداة مش معروفة (`/recommendations/strategies`)
  notFound,

  /// 409 / 422: الخادم رفض الطلب (`detail.code` إذا في)
  invalid,

  /// 429 (+ Retry-After)
  rateLimited,

  /// 503: الميزة مطفية عالخادم (رسالة هادية)
  unavailable,
  generic,
}

@immutable
final class RecommendationsFailure implements Exception {
  const RecommendationsFailure(this.kind, {this.retryAfter, this.code});

  final RecommendationsFailureKind kind;
  final Duration? retryAfter;

  /// `detail.code` إذا الخادم بعت واحد
  final String? code;

  bool get canRetry => switch (kind) {
        RecommendationsFailureKind.sessionEnded || RecommendationsFailureKind.forbidden => false,
        _ => true,
      };

  /// رسالة هادية (مش أحمر): بلا اتصال أو الميزة مطفية
  bool get isCalm => kind == RecommendationsFailureKind.offline || kind == RecommendationsFailureKind.unavailable;

  @override
  String toString() => 'RecommendationsFailure(${kind.name}${code == null ? '' : ', $code'})';
}

/// أي خطأ → حالة القسم / الشاشة
RecommendationsFailure recommendationsFailureFrom(Object error) {
  if (error is RecommendationsFailure) return error;
  if (error is! ApiException) return const RecommendationsFailure(RecommendationsFailureKind.generic);
  final kind = switch (error.kind) {
    ApiErrorKind.network => RecommendationsFailureKind.offline,
    ApiErrorKind.timeout => RecommendationsFailureKind.timeout,
    ApiErrorKind.unauthorized => RecommendationsFailureKind.sessionEnded,
    ApiErrorKind.forbidden => RecommendationsFailureKind.forbidden,
    ApiErrorKind.notFound => RecommendationsFailureKind.notFound,
    ApiErrorKind.conflict || ApiErrorKind.validation => RecommendationsFailureKind.invalid,
    ApiErrorKind.rateLimited => RecommendationsFailureKind.rateLimited,
    ApiErrorKind.server when error.statusCode == 503 => RecommendationsFailureKind.unavailable,
    _ => RecommendationsFailureKind.generic,
  };
  return RecommendationsFailure(kind, retryAfter: error.retryAfter, code: error.code);
}
