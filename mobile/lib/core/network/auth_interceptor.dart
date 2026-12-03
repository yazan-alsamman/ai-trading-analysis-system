import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';

import 'api_exception.dart';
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
// - R3: الجلسة بتخلص **بس** إذا طلب الـ refresh نفسه رجع 400 أو 401 (الـ refresh
//   token مرفوض): الـ tokens بتنمسح و[onSessionExpired] (AuthController.endSession
//   → authStateProvider SignedOut، الـ router → Welcome). نفس الشي إذا ما في refresh
//   token أبدًا، أو إذا الطلب المُعاد رجع 401 كمان.
// - غير هيك الـ tokens والجلسة بيضلّوا والطلب الأصلي بيفشل بالخطأ: ما في نت /
//   مهلة (حالة offline)، 5xx، 403، 200 بجسم ناقص، و429. بعد 429 ما في refresh
//   جديد لحد ما يخلص الـ Retry-After (كل 401 بهالوقت بياخد نفس الـ 429).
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
    DateTime Function()? now,
  })  : _dio = dio,
        _tokens = tokens,
        _onSessionExpired = onSessionExpired,
        _now = now ?? DateTime.now;

  /// `Options(extra: {AuthInterceptor.skipAuth: true})`: بدون token وبدون refresh
  /// (تسجيل الدخول، إنشاء حساب، الـ refresh نفسه)
  static const String skipAuth = 'auth.skip';
  static const String _retried = 'auth.retried';
  static const String _sentToken = 'auth.sentToken';

  final Dio _dio;
  final TokenStore _tokens;
  final Future<void> Function() _onSessionExpired;
  final String refreshPath;
  final DateTime Function() _now;

  /// آخر 429 على الـ refresh: لحد [_blockedUntil] ما منبعت refresh (Retry-After)
  DioException? _rateLimited;
  DateTime? _blockedUntil;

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

  Future<_Refresh> _refreshFor(String? sentToken, {bool force = false}) {
    final until = _blockedUntil;
    if (until != null && _now().isBefore(until)) {
      return Future.value((result: RefreshResult.unavailable, error: _rateLimited));
    }
    return _refreshing ??= _refresh(sentToken, force: force).whenComplete(() => _refreshing = null);
  }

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
        // رد غريب من السيرفر (مش رفض): منحتفظ بالـ tokens
        debugPrint('AuthInterceptor: refresh answered ${response.statusCode} without a token pair');
        return (result: RefreshResult.unavailable, error: null);
      }
      // المستخدم طلع أثناء الـ refresh: ما منرجّع tokens انمسحت
      if (await _tokens.refreshToken() != refreshToken) return _ended;
      // الزوج الجديد دايمًا (الـ refresh القديم صار ملغى بالسيرفر)
      await _tokens.save(pair);
      return _ok;
    } on DioException catch (e) {
      final status = e.response?.statusCode;
      // الـ refresh token انرفض → نهاية الجلسة
      if (status == 400 || status == 401) {
        await _expire();
        return _ended;
      }
      // 429: ولا refresh لحد ما يخلص الـ Retry-After (ما منعيد بشكل أعمى)
      if (status == 429) {
        final wait = ApiException.fromDio(e, now: _now).retryAfter ?? const Duration(seconds: 1);
        _rateLimited = e;
        _blockedUntil = _now().add(wait);
      }
      // ما في نت / مهلة / 5xx / 403 / 429 = الـ tokens والجلسة بيضلّوا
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
