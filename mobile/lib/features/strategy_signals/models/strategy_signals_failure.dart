import 'package:flutter/foundation.dart';

import '../../../core/network/api_exception.dart';

/// ليش فشل طلب التفعيلات / الإشارات / الخطط (العقد + الشبكة)
enum StrategySignalsFailureKind {
  /// بلا اتصال (ما انبعت شي، أو الطلب ما وصل)
  offline,
  timeout,

  /// 401: الجلسة انتهت (الـ interceptor جرّب refresh، والتطبيق بيرجع لـ Welcome)
  sessionEnded,

  /// 403: الحساب ما إلو صلاحية (`signals:read` / `strategies:read`)
  forbidden,

  /// 404: التفعيل مش موجود (انحذف من جهاز تاني)
  notFound,

  /// 409: نفس الاستراتيجية بنفس الإعدادات عالسوق والإطار نفسهم (الخادم بيبعت نص بلا رمز)
  duplicate,

  /// 400: وصل لحد التفعيلات (20)
  limitReached,

  /// 422: الأداة مش فعّالة، أو الاستراتيجية المخصّصة ما بتشتغل (`detail.code` إذا في)
  invalid,

  /// 429 (+ Retry-After)
  rateLimited,

  /// 503: الميزة مطفية عالخادم (رسالة هادية)
  unavailable,
  generic,
}

@immutable
final class StrategySignalsFailure implements Exception {
  const StrategySignalsFailure(this.kind, {this.retryAfter, this.code});

  final StrategySignalsFailureKind kind;
  final Duration? retryAfter;

  /// `detail.code` إذا الخادم بعت واحد
  final String? code;

  bool get canRetry => switch (kind) {
        StrategySignalsFailureKind.sessionEnded ||
        StrategySignalsFailureKind.forbidden ||
        StrategySignalsFailureKind.notFound =>
          false,
        _ => true,
      };

  bool get isOffline => kind == StrategySignalsFailureKind.offline;

  @override
  String toString() => 'StrategySignalsFailure(${kind.name}${code == null ? '' : ', $code'})';
}

/// أي خطأ → حالة الشاشة / الـ sheet
StrategySignalsFailure strategySignalsFailureFrom(Object error) {
  if (error is StrategySignalsFailure) return error;
  if (error is! ApiException) return const StrategySignalsFailure(StrategySignalsFailureKind.generic);
  final kind = switch (error.kind) {
    ApiErrorKind.network => StrategySignalsFailureKind.offline,
    ApiErrorKind.timeout => StrategySignalsFailureKind.timeout,
    ApiErrorKind.unauthorized => StrategySignalsFailureKind.sessionEnded,
    ApiErrorKind.forbidden => StrategySignalsFailureKind.forbidden,
    ApiErrorKind.notFound => StrategySignalsFailureKind.notFound,
    ApiErrorKind.conflict => StrategySignalsFailureKind.duplicate,
    ApiErrorKind.validation when error.statusCode == 400 => StrategySignalsFailureKind.limitReached,
    ApiErrorKind.validation => StrategySignalsFailureKind.invalid,
    ApiErrorKind.rateLimited => StrategySignalsFailureKind.rateLimited,
    ApiErrorKind.server when error.statusCode == 503 => StrategySignalsFailureKind.unavailable,
    _ => StrategySignalsFailureKind.generic,
  };
  return StrategySignalsFailure(kind, retryAfter: error.retryAfter, code: error.code);
}
