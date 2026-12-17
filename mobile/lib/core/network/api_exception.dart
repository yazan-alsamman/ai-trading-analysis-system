import 'dart:io' show TlsException;

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';

// ═══════════════════════════════════════════════════════════
// ApiException - خطأ واحد مفهوم لكل طلب فشل
// ═══════════════════════════════════════════════════════════
//
// الـ repositories ما بتشوف DioException أبدًا: ApiClient بيحوّلها لهون حسب
// نوع الفشل ورمز الحالة وجسم الخطأ تبع الـ backend (FastAPI)، بأشكاله الأربعة
// (BACKEND_GUIDE §2.4) - محلّل واحد ([ApiException.fromResponse]):
//   {"detail": {"code": "...", "message": "..."}}    ← مع رمز (OTP، تحليل الصور، الشات...)
//   {"detail": "نص"}                                 ← أغلب الأخطاء
//   {"detail": [{"loc": [...], "msg": "..."}]}       ← 422 (حقول، بآخر جزء من loc)
//   {"detail": "Rate limit exceeded", "retry_after": N} + Retry-After / RateLimit-Reset ← 429
// النص للمستخدم: apiErrorText (api_error_text.dart) - الرمز المعروف بيترجم.

enum ApiErrorKind {
  /// ما في وصول للسيرفر (ما في نت، DNS، الاتصال انقطع)
  network,

  /// الطلب طوّل أكتر من المهلة
  timeout,

  /// 401 - الجلسة مش صالحة (الـ interceptor بيجرّب refresh مرة قبلها)
  unauthorized,

  /// 403
  forbidden,

  /// 404
  notFound,

  /// 409 (اسم مكرّر، نسخة أقدم من يلي عالسيرفر...)
  conflict,

  /// 400 / 422 - البيانات المرسلة مرفوضة
  validation,

  /// 429 - [ApiException.resetAt] إذا الاستجابة فيها وقت
  rateLimited,

  /// 5xx، أو استجابة ما بتنفهم
  server,

  /// AUD1a: شهادة مرفوضة / مصافحة TLS فشلت (غالبًا تاريخ الجهاز غلط).
  /// مش "غير متصل": الشاشة بتعرض "Check your phone's date and time" + Try again
  certificate,

  /// أي شي تاني (طلب انلغى، رمز غير متوقّع)
  unknown,
}

@immutable
final class ApiException implements Exception {
  const ApiException(
    this.kind, {
    this.statusCode,
    this.message,
    this.code,
    this.fieldErrors = const {},
    this.fieldPaths = const {},
    this.retryAfter,
    this.resetAt,
    this.requestId,
  });

  final ApiErrorKind kind;
  final int? statusCode;

  /// نص الخادم: `detail` (نص) أو `detail.message` (مع رمز) أو أول خطأ حقل.
  /// إنجليزي غالبًا: للعرض بس إذا ما في [code] معروف (apiErrorText)
  final String? message;

  /// `detail.code` (مثلًا `invalid_code`، `quota_exceeded`) - null بباقي الأشكال
  final String? code;

  /// 422: اسم الحقل (آخر جزء من `loc`) → الرسالة
  final Map<String, String> fieldErrors;

  /// R7d: 422: المسار الكامل من `loc` بلا `body` (`definition.buy.all[2].right`،
  /// `name`) → الرسالة (لنربط الخطأ بالحقل الصح بالمحرّرات المتداخلة)
  final Map<String, String> fieldPaths;

  /// 429 / 503: بعد قديش منجرّب (ما في إعادة تلقائية: المتّصل بيقرّر وبيعرضها)
  final Duration? retryAfter;

  /// 429: إيمتى بينفتح الحد من جديد (وقت الجهاز)
  final DateTime? resetAt;

  /// `X-Request-ID` - للدعم والسجلات
  final String? requestId;

  /// ما في اتصال أو طوّل: الشاشات بتعرض حالة "غير متصل" يلي عندها
  bool get isOffline => kind == ApiErrorKind.network || kind == ApiErrorKind.timeout;

  /// يحوّل خطأ dio لـ [ApiException] ([now] للاختبارات - وقت حساب [resetAt])
  factory ApiException.fromDio(DioException error, {DateTime Function() now = DateTime.now}) {
    final inner = error.error;
    if (inner is ApiException) return inner;
    // الشهادة ما بتنقبل أبدًا: منسمّي الخطأ بس (بدون نص: ممكن فيه العنوان)
    if (isCertificateFailure(inner)) {
      return const ApiException(ApiErrorKind.certificate);
    }
    switch (error.type) {
      case DioExceptionType.connectionTimeout:
      case DioExceptionType.sendTimeout:
      case DioExceptionType.receiveTimeout:
      case DioExceptionType.transformTimeout:
        return const ApiException(ApiErrorKind.timeout);
      case DioExceptionType.connectionError:
        return const ApiException(ApiErrorKind.network);
      case DioExceptionType.badCertificate:
        return const ApiException(ApiErrorKind.certificate);
      case DioExceptionType.cancel:
        return ApiException(ApiErrorKind.unknown, message: error.message);
      case DioExceptionType.badResponse:
        final response = error.response;
        if (response == null) return const ApiException(ApiErrorKind.server);
        return ApiException.fromResponse(
          response.statusCode ?? 0,
          body: response.data,
          headers: response.headers,
          now: now,
        );
      case DioExceptionType.unknown:
        // SocketException / HandshakeException وصلوا هون بدون نوع: ما في وصول
        return ApiException(ApiErrorKind.network, message: inner?.toString());
    }
  }

  /// AUD1a: فشل TLS (HandshakeException / TlsException، أو نص BoringSSL
  /// `CERTIFICATE_VERIFY_FAILED` لما الخطأ واصل ملفوف)
  static bool isCertificateFailure(Object? error) {
    if (error == null) return false;
    if (error is TlsException) return true;
    final text = error.toString();
    return text.contains('CERTIFICATE_VERIFY_FAILED') || text.contains('HandshakeException');
  }

  /// من رمز الحالة + جسم الخطأ + الـ headers
  factory ApiException.fromResponse(
    int status, {
    Object? body,
    Headers? headers,
    DateTime Function() now = DateTime.now,
  }) {
    final detail = body is Map ? body['detail'] : null;
    final coded = detail is Map ? detail : null;
    final code = coded?['code'] is String && (coded!['code'] as String).isNotEmpty ? coded['code'] as String : null;
    final codedMessage = coded?['message'];
    final message = detail is String
        ? detail
        : codedMessage is String && codedMessage.isNotEmpty
            ? codedMessage
            : null;
    final requestId = headers?.value('x-request-id');
    // FastAPI بيرجّع الحقول بـ 422 (وأحيانًا 400 من validators خاصة)
    final fields = _fieldErrors(detail);
    final retryAfter = (status == 429 || status == 503) ? _retryAfter(body, headers, now()) : null;

    final kind = switch (status) {
      401 => ApiErrorKind.unauthorized,
      403 => ApiErrorKind.forbidden,
      404 => ApiErrorKind.notFound,
      409 => ApiErrorKind.conflict,
      400 || 422 => ApiErrorKind.validation,
      429 => ApiErrorKind.rateLimited,
      >= 500 && < 600 => ApiErrorKind.server,
      _ => ApiErrorKind.unknown,
    };
    return ApiException(
      kind,
      statusCode: status,
      message: message ?? (fields.isNotEmpty ? fields.values.first : null),
      code: code,
      fieldErrors: fields,
      fieldPaths: _fieldPaths(detail),
      retryAfter: retryAfter,
      resetAt: kind == ApiErrorKind.rateLimited && retryAfter != null ? now().add(retryAfter) : null,
      requestId: requestId,
    );
  }

  /// 422 تبع FastAPI: [{"loc": ["body", "email"], "msg": "..."}]
  static Map<String, String> _fieldErrors(Object? detail) {
    if (detail is! List) return const {};
    final result = <String, String>{};
    for (final item in detail) {
      if (item is! Map) continue;
      final loc = item['loc'];
      final msg = item['msg'];
      if (msg is! String) continue;
      final field = loc is List && loc.isNotEmpty ? '${loc.last}' : '';
      result.putIfAbsent(field, () => msg);
    }
    return result;
  }

  /// R7d: `loc` كامل → مسار (`["body", "definition", "buy", "all", 2]` =
  /// `definition.buy.all[2]`)
  static Map<String, String> _fieldPaths(Object? detail) {
    if (detail is! List) return const {};
    final result = <String, String>{};
    for (final item in detail) {
      if (item is! Map) continue;
      final loc = item['loc'];
      final msg = item['msg'];
      if (msg is! String || loc is! List) continue;
      final out = StringBuffer();
      for (final (i, part) in loc.indexed) {
        if (i == 0 && part == 'body') continue;
        if (part is int) {
          out.write('[$part]');
        } else {
          if (out.isNotEmpty) out.write('.');
          out.write('$part');
        }
      }
      result.putIfAbsent(out.toString(), () => msg);
    }
    return result;
  }

  /// الترتيب: Retry-After (ثواني أو تاريخ HTTP)، بعدين `retry_after` بالجسم،
  /// بعدين RateLimit-Reset (ثواني لحد ما ينفتح الحد)
  static Duration? _retryAfter(Object? body, Headers? headers, DateTime now) {
    final header = headers?.value('retry-after')?.trim();
    if (header != null && header.isNotEmpty) {
      final seconds = int.tryParse(header);
      if (seconds != null && seconds >= 0) return Duration(seconds: seconds);
      final date = _httpDate(header);
      if (date != null) {
        final wait = date.difference(now.toUtc());
        return wait.isNegative ? Duration.zero : wait;
      }
    }
    final fromBody = body is Map ? body['retry_after'] : null;
    if (fromBody is num && fromBody >= 0) return Duration(milliseconds: (fromBody * 1000).round());
    final reset = int.tryParse(headers?.value('ratelimit-reset')?.trim() ?? '');
    if (reset != null && reset >= 0) return Duration(seconds: reset);
    return null;
  }

  static DateTime? _httpDate(String value) {
    try {
      return parseHttpDate(value);
    } catch (_) {
      return null;
    }
  }

  @override
  String toString() =>
      'ApiException(${kind.name}${statusCode == null ? '' : ', $statusCode'}${code == null ? '' : ', $code'}${message == null ? '' : ', $message'})';
}

/// تحويل network / timeout لاستثناء "غير متصل" تبع الميزة، حتى الشاشة تعرض
/// حالة الـ offline يلي عندها (ومتل ما هي بترجع تحمّل لما يرجع الاتصال):
///   repo.signals().offlineAs(() => const SignalsOfflineException())
extension ApiOfflineMapping<T> on Future<T> {
  Future<T> offlineAs(Object Function() offline) => catchError(
        (Object _) => throw offline(),
        test: (error) => error is ApiException && error.isOffline,
      );
}

/// تواريخ HTTP (RFC 7231): "Wed, 21 Oct 2026 14:05:00 GMT" → UTC (بدون dart:io)
@visibleForTesting
DateTime parseHttpDate(String value) {
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  final match = RegExp(r'^\w{3}, (\d{2}) (\w{3}) (\d{4}) (\d{2}):(\d{2}):(\d{2}) GMT$').firstMatch(value.trim());
  if (match == null) throw FormatException('Not an HTTP date', value);
  final month = months.indexOf(match.group(2)!) + 1;
  if (month == 0) throw FormatException('Bad month', value);
  return DateTime.utc(
    int.parse(match.group(3)!),
    month,
    int.parse(match.group(1)!),
    int.parse(match.group(4)!),
    int.parse(match.group(5)!),
    int.parse(match.group(6)!),
  );
}
