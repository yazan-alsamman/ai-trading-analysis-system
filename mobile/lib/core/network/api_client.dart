import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';

import 'api_config.dart';
import 'api_exception.dart';
import 'auth_interceptor.dart';

// ═══════════════════════════════════════════════════════════
// ApiClient - كل طلبات الـ backend بتمرّ من هون (dio)
// ═══════════════════════════════════════════════════════════
//
// - العنوان والمهل من [ApiConfig] (--dart-define، ما في أسرار بالكود).
// - JSON بالاتجاهين (`Accept` + `Content-Type: application/json`).
// - أي فشل بيطلع [ApiException] بس (ولا مرة DioException).
// - الـ token والـ refresh: [AuthInterceptor] ([useAuth]، بيضيفه apiClientProvider).
// - ملفات (multipart): [multipart] - نفس الـ token والـ refresh والأخطاء، ومهلة
//   اختيارية (Y2: 150 ث إرسال واستلام لتحليل صورة الشارت) و[CancelToken] اختياري.
// - 429 ما بينعاد أبدًا: ApiException(rateLimited) فيها retryAfter للمتّصل.
// - الـ repositories بتاخد [ApiClient] وبتحوّل الـ JSON لـ models (متل الـ DTOs
//   الموجودة). [decode] بيرمي → ApiException(server): استجابة ما بتنفهم.

typedef JsonDecoder<T> = T Function(Object? json);

/// ملف لطلب multipart (bytes بالذاكرة، فبينعاد بعد refresh بدون مشكلة)
@immutable
final class ApiFile {
  const ApiFile({required this.field, required this.bytes, required this.fileName, this.contentType});

  /// اسم الحقل بالـ form (مثلًا `image`)
  final String field;
  final List<int> bytes;
  final String fileName;

  /// مثلًا `image/png`؛ null = dio بيحط application/octet-stream
  final String? contentType;
}

final class ApiClient {
  ApiClient({required ApiConfig config, HttpClientAdapter? adapter, DateTime Function()? now})
      : _now = now ?? DateTime.now,
        dio = Dio(
          BaseOptions(
            baseUrl: config.baseUrl,
            connectTimeout: config.connectTimeout,
            sendTimeout: config.sendTimeout,
            receiveTimeout: config.receiveTimeout,
            contentType: Headers.jsonContentType,
            responseType: ResponseType.json,
            headers: const {Headers.acceptHeader: Headers.jsonContentType},
          ),
        ) {
    if (adapter != null) dio.httpClientAdapter = adapter;
  }

  /// مهلة الطلبات الطويلة (تحليل صورة: 5–30 ث بالسيرفر)
  static const Duration longRequestTimeout = Duration(seconds: 60);

  /// الـ Dio نفسه (للـ interceptors والاختبارات - الـ repositories بتستخدم الدوال تحت)
  final Dio dio;
  final DateTime Function() _now;
  AuthInterceptor? _auth;

  /// يركّب الـ token + الـ refresh (مرة وحدة لكل عميل)
  void useAuth(AuthInterceptor auth) {
    assert(_auth == null, 'ApiClient already has an AuthInterceptor');
    _auth = auth;
    dio.interceptors.add(auth);
  }

  /// نفس الـ refresh المشترك تبع الـ 401 (للـ WebSocket لما يتسكّر بـ 4401).
  /// بدون [useAuth] = [RefreshResult.sessionEnded] (ما في جلسة).
  Future<RefreshResult> refreshTokens({String? rejectedAccessToken}) =>
      _auth?.refreshTokens(rejectedAccessToken: rejectedAccessToken) ?? Future.value(RefreshResult.sessionEnded);

  Future<T> get<T>(String path, {Map<String, Object?>? query, required JsonDecoder<T> decode, Options? options}) =>
      _send(() => dio.get<Object?>(path, queryParameters: query, options: options), decode);

  Future<T> post<T>(String path, {Object? body, Map<String, Object?>? query, required JsonDecoder<T> decode, Options? options}) =>
      _send(() => dio.post<Object?>(path, data: body, queryParameters: query, options: options), decode);

  /// متل [post] + رمز الحالة (مثلًا 201 = انعمل هلق، 200 = كان موجود من قبل)
  Future<({T data, int status})> postWithStatus<T>(String path, {Object? body, required JsonDecoder<T> decode}) async {
    var status = 0;
    final data = await _send(() async {
      final response = await dio.post<Object?>(path, data: body);
      status = response.statusCode ?? 0;
      return response;
    }, decode);
    return (data: data, status: status);
  }

  Future<T> put<T>(String path, {Object? body, required JsonDecoder<T> decode, Options? options}) =>
      _send(() => dio.put<Object?>(path, data: body, options: options), decode);

  Future<T> patch<T>(String path, {Object? body, required JsonDecoder<T> decode, Options? options}) =>
      _send(() => dio.patch<Object?>(path, data: body, options: options), decode);

  /// 204 بدون جسم → [decode] بياخد null
  Future<T> delete<T>(String path, {Object? body, required JsonDecoder<T> decode, Options? options}) =>
      _send(() => dio.delete<Object?>(path, data: body, options: options), decode);

  /// `multipart/form-data` ([fields] نصوص، [files] ملفات). [timeout] بيغيّر
  /// مهلة الإرسال والاستلام لهالطلب بس (مثلًا [longRequestTimeout]).
  /// [onSendProgress]: تقدّم الرفع (MOBILE-TRADER-REPORT: "جارٍ الرفع" ← "جارٍ التحليل").
  Future<T> multipart<T>(
    String path, {
    Map<String, Object?> fields = const {},
    List<ApiFile> files = const [],
    String method = 'POST',
    Duration? timeout,
    required JsonDecoder<T> decode,
    Options? options,
    CancelToken? cancelToken,
    ProgressCallback? onSendProgress,
  }) {
    final form = FormData();
    for (final entry in fields.entries) {
      if (entry.value != null) form.fields.add(MapEntry(entry.key, '${entry.value}'));
    }
    for (final file in files) {
      form.files.add(MapEntry(
        file.field,
        MultipartFile.fromBytes(
          file.bytes,
          filename: file.fileName,
          contentType: file.contentType == null ? null : DioMediaType.parse(file.contentType!),
        ),
      ));
    }
    final base = options ?? Options();
    final opts = base.copyWith(
      method: method,
      sendTimeout: timeout ?? base.sendTimeout,
      receiveTimeout: timeout ?? base.receiveTimeout,
    );
    return _send(
      () => dio.request<Object?>(path, data: form, options: opts, cancelToken: cancelToken, onSendProgress: onSendProgress),
      decode,
    );
  }

  Future<T> _send<T>(Future<Response<Object?>> Function() request, JsonDecoder<T> decode) async {
    final Response<Object?> response;
    try {
      response = await request();
    } on DioException catch (e) {
      throw ApiException.fromDio(e, now: _now);
    }
    try {
      return decode(response.data);
    } on ApiException {
      rethrow;
    } catch (e) {
      throw ApiException(
        ApiErrorKind.server,
        statusCode: response.statusCode,
        message: 'Unexpected response: $e',
        requestId: response.headers.value('x-request-id'),
      );
    }
  }

  void close() => dio.close(force: true);
}
