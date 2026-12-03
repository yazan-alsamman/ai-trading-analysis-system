import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';

import 'token_store.dart';

// ═══════════════════════════════════════════════════════════
// Auth Interceptor - الـ token عكل طلب + refresh مرة وحدة عند 401
// ═══════════════════════════════════════════════════════════
//
// - كل طلب بياخد `Authorization: Bearer <access>` من التخزين الآمن.
// - 401 → refresh واحد بس بنفس الوقت (`POST /auth/refresh`): الطلبات التانية
//   يلي رجعت 401 بتستنّى نفس الـ refresh، والطلبات الجديدة بتستنّاه قبل ما
//   تنبعت، بعدين كل طلب بيتعاد **مرة وحدة** بالـ token الجديد.
// - Rotation (BACKEND_GUIDE §2.3): كل refresh بيرجّع زوج جديد والـ refresh القديم
//   بيصير ملغى؛ استعماله مرة تانية = سرقة → السيرفر بيلغي كل الجلسة. لهيك:
//   الزوج الجديد بينحفظ دايمًا، وما في غير refresh واحد بنفس الوقت ([refreshTokens]
//   كمان للـ WebSocket لما يتسكّر بـ 4401).
// - طلب الـ refresh نفسه ما بيمرّ من هالمنطق (skipAuth: ولا token ولا 401 logic)،
//   والطلب المُعاد ما بيعمل refresh تاني (ما في حلقات).
// - الـ refresh رجع أي رد غير 200 (أو 200 بجسم ناقص) = نهاية الجلسة: الـ tokens
//   بتنمسح و[onSessionExpired] (AuthController.endSession → authStateProvider
//   SignedOut، الـ router → Welcome). نفس الشي إذا الطلب المُعاد رجع 401.
// - ما وصلنا للسيرفر أبدًا (ما في نت، مهلة) = الـ tokens بتضل والجلسة بتضل،
//   والطلب الأصلي بيفشل بخطأ الاتصال (الشاشة بتعرض حالة offline).
// - 429 ما بينعاد تلقائيًا أبدًا: بيطلع للمتّصل مع retryAfter.

/// نتيجة [AuthInterceptor.refreshTokens]
enum RefreshResult {
  /// في زوج جديد محفوظ (أو كان في واحد أحدث من يلي انرفض)
  refreshed,

  /// الجلسة خلصت: الـ tokens انمسحت والمستخدم طلع
  sessionEnded,

  /// ما وصلنا للسيرفر: الـ tokens متل ما هي، جرّب بعدين
  unavailable,
}

typedef _Refresh = ({RefreshResult result, DioException? error});

const _Refresh _ok = (result: RefreshResult.refreshed, error: null);
const _Refresh _ended = (result: RefreshResult.sessionEnded, error: null);

class AuthInterceptor extends Interceptor {
  AuthInterceptor({
    required Dio dio,
    required TokenStore tokens,
    required Future<void> Function() onSessionExpired,
    this.refreshPath = '/auth/refresh',
  })  : _dio = dio,
        _tokens = tokens,
        _onSessionExpired = onSessionExpired;

  /// `Options(extra: {AuthInterceptor.skipAuth: true})`: بدون token وبدون refresh
  /// (تسجيل الدخول، إنشاء حساب، الـ refresh نفسه)
  static const String skipAuth = 'auth.skip';
  static const String _retried = 'auth.retried';
  static const String _sentToken = 'auth.sentToken';

  final Dio _dio;
  final TokenStore _tokens;
  final Future<void> Function() _onSessionExpired;
  final String refreshPath;

  /// الـ refresh الجاري (واحد بس بنفس الوقت)
  Future<_Refresh>? _refreshing;
  Future<void>? _expiring;

  /// للاختبارات: هل في refresh جاري؟
  @visibleForTesting
  bool get isRefreshing => _refreshing != null;

  /// refresh واحد مشترك (نفس يلي بيستعمله الـ 401): الـ WebSocket بيناديه لما
  /// يتسكّر بـ 4401. [rejectedAccessToken] = الـ token يلي انرفض؛ إذا المحفوظ
  /// صار غيره (refresh تاني خلص) ما منعمل refresh جديد.
  Future<RefreshResult> refreshTokens({String? rejectedAccessToken}) async =>
      (await _refreshFor(rejectedAccessToken, force: rejectedAccessToken == null)).result;

  @override
  Future<void> onRequest(RequestOptions options, RequestInterceptorHandler handler) async {
    if (options.extra[skipAuth] == true) return handler.next(options);
    try {
      // طلب جديد أثناء refresh: بيستنّى حتى ينبعت بالـ token الجديد
      final pending = _refreshing;
      if (pending != null) await pending;
      final token = await _tokens.accessToken();
      if (token != null && token.isNotEmpty) {
        options.headers['Authorization'] = 'Bearer $token';
      } else {
        options.headers.remove('Authorization');
      }
      options.extra[_sentToken] = token;
      handler.next(options);
    } catch (error, stack) {
      handler.reject(DioException(requestOptions: options, error: error, stackTrace: stack));
    }
  }

  @override
  Future<void> onError(DioException err, ErrorInterceptorHandler handler) async {
    final options = err.requestOptions;
    if (err.response?.statusCode != 401 || options.extra[skipAuth] == true) return handler.next(err);

    if (options.extra[_retried] == true) {
      // حتى الـ token الجديد انرفض: الجلسة خلصت (بدون refresh تاني)
      await _expire();
      return handler.next(err);
    }

    final refresh = await _refreshFor(options.extra[_sentToken] as String?);
    if (refresh.result != RefreshResult.refreshed) {
      final cause = refresh.error;
      return handler.next(cause == null
          ? err
          : DioException(
              requestOptions: options,
              response: cause.response,
              type: cause.type,
              error: cause.error,
              message: cause.message,
            ));
    }

    try {
      final data = options.data;
      final retry = await _dio.fetch<dynamic>(options.copyWith(
        // FormData بينبعت مرة وحدة بس (dio): نسخة جديدة للإعادة (multipart)
        data: data is FormData ? data.clone() : data,
        extra: {...options.extra, _retried: true},
      ));
      handler.resolve(retry);
    } on DioException catch (e) {
      handler.next(e);
    } catch (error, stack) {
      handler.next(DioException(requestOptions: options, error: error, stackTrace: stack));
    }
  }

  Future<_Refresh> _refreshFor(String? sentToken, {bool force = false}) =>
      _refreshing ??= _refresh(sentToken, force: force).whenComplete(() => _refreshing = null);

  Future<_Refresh> _refresh(String? sentToken, {required bool force}) async {
    final String? refreshToken;
    try {
      // 401 لطلب انبعت قبل refresh خلص: الـ token تغيّر، بس منعيد الطلب
      final current = await _tokens.accessToken();
      if (!force && current != null && current.isNotEmpty && current != sentToken) return _ok;
      refreshToken = await _tokens.refreshToken();
    } catch (error) {
      debugPrint('AuthInterceptor: could not read tokens: $error');
      return (result: RefreshResult.unavailable, error: null);
    }
    if (refreshToken == null || refreshToken.isEmpty) {
      await _expire();
      return _ended;
    }

    try {
      final response = await _dio.post<Object?>(
        refreshPath,
        data: {'refresh_token': refreshToken},
        options: Options(extra: {skipAuth: true}),
      );
      final pair = response.statusCode == 200 ? TokenPair.tryParse(response.data) : null;
      if (pair == null) {
        await _expire();
        return _ended;
      }
      // المستخدم طلع أثناء الـ refresh: ما منرجّع tokens انمسحت
      if (await _tokens.refreshToken() != refreshToken) return _ended;
      // الزوج الجديد دايمًا (الـ refresh القديم صار ملغى بالسيرفر)
      await _tokens.save(pair);
      return _ok;
    } on DioException catch (e) {
      // في رد من السيرفر (4xx / 5xx / 429) = الـ refresh انرفض → نهاية الجلسة.
      // ما في رد (ما في نت، مهلة، انلغى) = الـ tokens بتضل.
      if (e.response != null) {
        await _expire();
        return _ended;
      }
      return (result: RefreshResult.unavailable, error: e);
    } catch (error) {
      debugPrint('AuthInterceptor: refresh failed: $error');
      return (result: RefreshResult.unavailable, error: null);
    }
  }

  /// نهاية الجلسة مرة وحدة حتى لو كذا طلب فشل سوا
  Future<void> _expire() => _expiring ??= _runExpire().whenComplete(() => _expiring = null);

  Future<void> _runExpire() async {
    try {
      await _tokens.clear();
    } catch (error) {
      debugPrint('AuthInterceptor: could not clear tokens: $error');
    }
    await _onSessionExpired();
  }
}
