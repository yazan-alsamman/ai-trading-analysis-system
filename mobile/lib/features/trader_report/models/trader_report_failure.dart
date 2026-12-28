import 'package:flutter/foundation.dart';

import '../../../core/network/api_exception.dart';

/// ليش ما طلع التقرير (كل رمز من عقد `POST /me/trader/evaluate` + الشبكة)
enum TraderFailureKind {
  /// 503 `not_configured`: الميزة مطفية عالخادم
  notConfigured,

  /// 400 `invalid_request`
  invalidRequest,

  /// 413 `file_too_large`
  fileTooLarge,

  /// 422 `unsupported_file`
  unsupportedFile,

  /// 429 `busy` (+ Retry-After)، أو 429 حد الطلبات
  busy,

  /// 503 `analysis_timeout`
  analysisTimeout,

  /// 502 `analysis_failed`
  analysisFailed,

  /// 503 `trader_unavailable`
  traderUnavailable,

  /// 401: الجلسة انتهت (الـ interceptor جرّب refresh)
  unauthorized,

  /// 403
  forbidden,

  /// ما في اتصال: ما انبعت شي
  offline,

  /// المهلة خلصت عالجهاز (150 ث)
  timeout,

  /// Cancel
  cancelled,

  /// جواب ما بينقرا، أو أي شي تاني
  generic,
}

@immutable
final class TraderReportFailure implements Exception {
  const TraderReportFailure(this.kind, {this.retryAfter});

  final TraderFailureKind kind;

  /// [TraderFailureKind.busy]: بعد قديش منجرّب (Retry-After)
  final Duration? retryAfter;

  /// في معنى لـ "حاول مجددًا" بنفس الملف؟
  bool get canRetry => switch (kind) {
        TraderFailureKind.busy ||
        TraderFailureKind.analysisTimeout ||
        TraderFailureKind.traderUnavailable ||
        TraderFailureKind.analysisFailed ||
        TraderFailureKind.offline ||
        TraderFailureKind.timeout ||
        TraderFailureKind.generic =>
          true,
        _ => false,
      };

  /// الملف نفسه مرفوض: "اختر ملفًا آخر"
  bool get needsAnotherFile => kind == TraderFailureKind.fileTooLarge || kind == TraderFailureKind.unsupportedFile || kind == TraderFailureKind.invalidRequest;

  @override
  String toString() => 'TraderReportFailure(${kind.name})';
}

/// خطأ الـ API → خطأ الميزة. الرمز (`detail.code`) أولًا، بعدين رمز الحالة.
TraderReportFailure traderFailureFrom(Object error) {
  if (error is TraderReportFailure) return error;
  if (error is! ApiException) return const TraderReportFailure(TraderFailureKind.generic);
  switch (error.kind) {
    case ApiErrorKind.network:
      return const TraderReportFailure(TraderFailureKind.offline);
    case ApiErrorKind.timeout:
      return const TraderReportFailure(TraderFailureKind.timeout);
    default:
      break;
  }
  // DioExceptionType.cancel → ApiException(unknown) بلا رمز حالة
  if (error.kind == ApiErrorKind.unknown && error.statusCode == null) {
    return const TraderReportFailure(TraderFailureKind.cancelled);
  }
  final kind = switch (error.code) {
    'not_configured' => TraderFailureKind.notConfigured,
    'invalid_request' => TraderFailureKind.invalidRequest,
    'file_too_large' => TraderFailureKind.fileTooLarge,
    'unsupported_file' => TraderFailureKind.unsupportedFile,
    'busy' => TraderFailureKind.busy,
    'analysis_timeout' => TraderFailureKind.analysisTimeout,
    'analysis_failed' => TraderFailureKind.analysisFailed,
    'trader_unavailable' => TraderFailureKind.traderUnavailable,
    _ => switch (error.statusCode) {
        400 => TraderFailureKind.invalidRequest,
        401 => TraderFailureKind.unauthorized,
        403 => TraderFailureKind.forbidden,
        // Nginx بيرفض الجسم الكبير قبل الخادم (بلا JSON)
        413 => TraderFailureKind.fileTooLarge,
        422 => TraderFailureKind.unsupportedFile,
        429 => TraderFailureKind.busy,
        502 => TraderFailureKind.analysisFailed,
        503 || 504 => TraderFailureKind.traderUnavailable,
        _ => TraderFailureKind.generic,
      },
  };
  return TraderReportFailure(kind, retryAfter: kind == TraderFailureKind.busy ? error.retryAfter : null);
}
