import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../models/signal_check.dart';
import 'signal_detector_dto.dart';

/// فحص توصية (docs/signal-detector.md): `POST /ai/signal-detector` (JWT).
/// Stateless: الخادم ما بيحفظ شي، والتطبيق كمان (ولا قرص، ولا سجل). ما منسجّل
/// نص الرسالة أبدًا.
abstract interface class SignalDetectorRepository {
  /// بيرمي [SignalCheckFailure]
  Future<SignalCheck> check(String text);
}

final class ApiSignalDetectorRepository implements SignalDetectorRepository {
  ApiSignalDetectorRepository(this._client);

  final ApiClient _client;

  static const String path = '/ai/signal-detector';

  /// `SIGNAL_MAX_CHARS` بالخادم
  static const int maxChars = 800;

  /// الخادم بيسأل النموذج (وبيرجع للقواعد إذا طوّل): متل الشات
  static const Duration receiveTimeout = Duration(seconds: 90);

  /// `SignalDetectorRequest` (`extra="forbid"`): `live_price` null = الخادم
  /// بيستعمل سعر الذهب تبعه
  static Map<String, Object?> requestBody(String text) => {'text': text, 'live_price': null};

  @override
  Future<SignalCheck> check(String text) async {
    try {
      return await _client.post<SignalCheck>(
        path,
        body: requestBody(text),
        options: Options(receiveTimeout: receiveTimeout),
        decode: (raw) =>
            signalCheckFromJson(Json.from(raw)) ??
            (throw const ApiException(ApiErrorKind.server, message: 'Signal check response not readable')),
      );
    } catch (e) {
      throw signalFailureFrom(e);
    }
  }
}

/// خطأ الـ API → خطأ الفحص
SignalCheckFailure signalFailureFrom(Object error) {
  if (error is SignalCheckFailure) return error;
  if (error is! ApiException) return const SignalCheckFailure(SignalCheckFailureKind.generic);
  final kind = switch (error.kind) {
    ApiErrorKind.network => SignalCheckFailureKind.offline,
    ApiErrorKind.timeout => SignalCheckFailureKind.timeout,
    ApiErrorKind.unauthorized => SignalCheckFailureKind.unauthorized,
    ApiErrorKind.forbidden => SignalCheckFailureKind.forbidden,
    ApiErrorKind.notFound => SignalCheckFailureKind.notFound,
    ApiErrorKind.conflict => SignalCheckFailureKind.conflict,
    ApiErrorKind.validation =>
      error.fieldErrors.containsKey('text') ? SignalCheckFailureKind.invalidText : SignalCheckFailureKind.invalid,
    ApiErrorKind.rateLimited => SignalCheckFailureKind.rateLimited,
    ApiErrorKind.server when error.statusCode == 503 => SignalCheckFailureKind.busy,
    ApiErrorKind.server => SignalCheckFailureKind.server,
    _ => SignalCheckFailureKind.generic,
  };
  return SignalCheckFailure(kind, code: error.code, retryAfter: error.retryAfter, serverMessage: error.message);
}

final signalDetectorRepositoryProvider = Provider<SignalDetectorRepository>(
  (ref) => ApiSignalDetectorRepository(ref.watch(apiClientProvider)),
);
