import 'package:flutter/foundation.dart';

import '../../../core/database/cache_support.dart';
import '../../../core/network/api_exception.dart';

/// ليش ما انعرض التقويم (كل حالة من عقد `/calendar/*` + الشبكة)
enum CalendarFailureKind {
  /// بلا اتصال وما في نسخة محفوظة (بترجع تحمّل لحالها لما يرجع الاتصال)
  offline,

  /// المهلة خلصت
  timeout,

  /// 401: الجلسة انتهت (الـ interceptor جرّب refresh، والتطبيق بيرجع لـ Welcome)
  sessionEnded,

  /// 403
  forbidden,

  /// 404 (حدث مش معروف)
  notFound,

  /// 409
  conflict,

  /// 422: الفترة مرفوضة (أكتر من 31 يوم، النهاية قبل البداية)
  invalidRange,

  /// 429 (+ Retry-After)
  rateLimited,

  /// 503: الميزة مطفية / مش متاحة عالخادم (رسالة هادية)
  unavailable,

  /// 5xx تاني، جواب ما بينقرا، أي شي تاني
  generic,
}

@immutable
final class CalendarFailure {
  const CalendarFailure(this.kind, {this.retryAfter, this.code});

  final CalendarFailureKind kind;

  /// 429 / 503: بعد قديش منجرّب
  final Duration? retryAfter;

  /// `detail.code` إذا الخادم بعت واحد (apiErrorCodeText)
  final String? code;

  bool get canRetry => switch (kind) {
        CalendarFailureKind.sessionEnded || CalendarFailureKind.forbidden || CalendarFailureKind.notFound => false,
        _ => true,
      };
}

/// أي خطأ → حالة الشاشة. الرمز (`detail.code`) بينحفظ، الحالة حسب رمز HTTP.
CalendarFailure calendarFailureFrom(Object error) {
  if (error is CalendarFailure) return error;
  if (error is NoSavedDataException) return const CalendarFailure(CalendarFailureKind.offline);
  if (error is! ApiException) return const CalendarFailure(CalendarFailureKind.generic);
  final kind = switch (error.kind) {
    ApiErrorKind.network => CalendarFailureKind.offline,
    ApiErrorKind.timeout => CalendarFailureKind.timeout,
    ApiErrorKind.unauthorized => CalendarFailureKind.sessionEnded,
    ApiErrorKind.forbidden => CalendarFailureKind.forbidden,
    ApiErrorKind.notFound => CalendarFailureKind.notFound,
    ApiErrorKind.conflict => CalendarFailureKind.conflict,
    ApiErrorKind.validation => CalendarFailureKind.invalidRange,
    ApiErrorKind.rateLimited => CalendarFailureKind.rateLimited,
    ApiErrorKind.server when error.statusCode == 503 => CalendarFailureKind.unavailable,
    _ => CalendarFailureKind.generic,
  };
  return CalendarFailure(kind, retryAfter: error.retryAfter, code: error.code);
}
