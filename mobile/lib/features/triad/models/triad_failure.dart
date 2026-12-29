import 'package:flutter/foundation.dart';

import '../../../core/network/api_exception.dart';

/// ليش ما انعرضت صفقات TRIAD (كل حالة من عقد `/triad/*` + الشبكة)
enum TriadFailureKind {
  offline,
  timeout,

  /// 401: الجلسة انتهت (الـ interceptor جرّب refresh، والتطبيق بيرجع لـ Welcome)
  sessionEnded,

  /// 403: القراءات للأدمن بس (`TRIAD_READS_FOR_ALL_USERS=false`): رسالة هادية
  forbidden,

  /// 404: الصفقة مش موجودة
  notFound,
  conflict,

  /// 400 / 422 (`detail.code` إذا في)
  invalid,

  /// 429 (+ Retry-After)
  rateLimited,

  /// 503: الميزة مطفية عالخادم (رسالة هادية)
  unavailable,
  generic,
}

@immutable
final class TriadFailure {
  const TriadFailure(this.kind, {this.retryAfter, this.code});

  final TriadFailureKind kind;
  final Duration? retryAfter;
  final String? code;

  bool get canRetry => switch (kind) {
        TriadFailureKind.sessionEnded || TriadFailureKind.forbidden || TriadFailureKind.notFound => false,
        _ => true,
      };

  /// قسم TRIAD بتبويب Signals بيختفي (ما في شي يعرضه لهالحساب)
  bool get hidesSection => switch (kind) {
        TriadFailureKind.sessionEnded || TriadFailureKind.forbidden || TriadFailureKind.notFound => true,
        _ => false,
      };
}

/// أي خطأ → حالة الشاشة
TriadFailure triadFailureFrom(Object error) {
  if (error is TriadFailure) return error;
  if (error is! ApiException) return const TriadFailure(TriadFailureKind.generic);
  final kind = switch (error.kind) {
    ApiErrorKind.network => TriadFailureKind.offline,
    ApiErrorKind.timeout => TriadFailureKind.timeout,
    ApiErrorKind.unauthorized => TriadFailureKind.sessionEnded,
    ApiErrorKind.forbidden => TriadFailureKind.forbidden,
    ApiErrorKind.notFound => TriadFailureKind.notFound,
    ApiErrorKind.conflict => TriadFailureKind.conflict,
    ApiErrorKind.validation => TriadFailureKind.invalid,
    ApiErrorKind.rateLimited => TriadFailureKind.rateLimited,
    ApiErrorKind.server when error.statusCode == 503 => TriadFailureKind.unavailable,
    _ => TriadFailureKind.generic,
  };
  return TriadFailure(kind, retryAfter: error.retryAfter, code: error.code);
}
