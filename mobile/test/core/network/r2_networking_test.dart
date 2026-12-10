// R2: أساس الشبكة للـ backend الحقيقي - أشكال الأخطاء الأربعة، الـ refresh
// (rotation، واحد بنفس الوقت، الشبكة بتخلّي الـ tokens، الرفض بيطلّع المستخدم)،
// 429 بدون إعادة، multipart، نصوص الأخطاء (EN + AR)، الصفحات والأوقات.
// كل شي على adapter وهمي: ولا طلب بيوصل للشبكة.

import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_client.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_error_text.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/api_page.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/core/network/api_time.dart';
import 'package:trading_app/core/network/auth_interceptor.dart';
import 'package:trading_app/core/network/token_store.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/features/auth/auth_state.dart';
import 'package:trading_app/l10n/app_localizations.dart';
import 'package:trading_app/models/user_model.dart';
import 'package:trading_app/providers/app_providers.dart';
import 'package:trading_app/services/secure_storage_service.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/test_app.dart';

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));

/// سيرفر وهمي مع rotation: كل refresh بيرجّع زوج جديد (a1/r1 → a2/r2 → ...)
/// وبيرفض أي refresh token قديم؛ الطلبات العادية مقبولة بس بالـ access الحالي
final class _RotatingServer {
  int generation = 1;
  Completer<void>? refreshGate;
  FakeReply? refreshOverride;
  final usedRefreshTokens = <String>[];

  late final adapter = FakeApiAdapter(_handle);

  Future<FakeReply> _handle(RequestOptions o) async {
    if (o.uri.path.endsWith('/auth/refresh')) {
      if (refreshGate case final gate?) await gate.future;
      if (refreshOverride case final reply?) return reply;
      final sent = (o.data as Map)['refresh_token'] as String;
      usedRefreshTokens.add(sent);
      if (sent != 'r$generation') return const FakeReply(401, {'detail': 'Refresh token reused'});
      generation++;
      return FakeReply(200, tokenPairJson('a$generation', 'r$generation'));
    }
    return o.headers['Authorization'] == 'Bearer a$generation'
        ? FakeReply(200, {'path': o.uri.path, 'contentType': o.headers[Headers.contentTypeHeader]})
        : const FakeReply(401, {'detail': 'Could not validate credentials'});
  }

  int get refreshes => adapter.to('/auth/refresh').length;
}

void main() {
  late SecureStorageService secure;
  late TokenStore tokens;
  late _RotatingServer server;
  late ApiClient client;
  late int expired;

  /// المحفوظ: a0 (منتهي، السيرفر على a1) و r1 → أول طلب بيرجع 401 وبيعمل refresh
  Future<void> setUpWith({Map<String, String> stored = const {'auth_token': 'a0', 'auth_refresh_token': 'r1'}}) async {
    FlutterSecureStorage.setMockInitialValues({...stored});
    secure = SecureStorageService();
    tokens = TokenStore(secure);
    server = _RotatingServer();
    expired = 0;
    client = fakeApiClient(server.adapter, tokens: tokens, onSessionExpired: () async => expired++);
  }

  Future<Object?> get(String path) => client.get(path, decode: passJson);

  group('SecureStorageService: both tokens', () {
    test('saveTokens / readAccessToken / readRefreshToken / clearTokens', () async {
      FlutterSecureStorage.setMockInitialValues({});
      final s = SecureStorageService();
      await s.saveTokens('acc', 'ref');
      expect(await s.readAccessToken(), 'acc');
      expect(await s.readRefreshToken(), 'ref');
      // جلسة المحاكاة: access بس، والـ refresh القديم بينمسح
      await s.saveTokens('mock_token_u1', null);
      expect(await s.readAccessToken(), 'mock_token_u1');
      expect(await s.readRefreshToken(), isNull);
      await s.saveTokens('a', 'r');
      await s.clearTokens();
      expect(await s.readAccessToken(), isNull);
      expect(await s.readRefreshToken(), isNull);
    });

    test('same keys as G3 / E1, so saved sessions survive the update', () {
      expect(SecureStorageService.accessTokenKey, 'auth_token');
      expect(SecureStorageService.refreshTokenKey, 'auth_refresh_token');
    });
  });

  group('the four FastAPI error shapes (one parser)', () {
    test('coded: {"detail": {"code", "message"}}', () {
      final e = ApiException.fromResponse(400, body: const {
        'detail': {'code': 'invalid_code', 'message': 'Wrong or expired code'},
      });
      expect(e.kind, ApiErrorKind.validation);
      expect(e.statusCode, 400);
      expect(e.code, 'invalid_code');
      expect(e.message, 'Wrong or expired code');
      expect(e.fieldErrors, isEmpty);
    });

    test('plain: {"detail": "..."}', () {
      final e = ApiException.fromResponse(409, body: const {'detail': 'Email already registered'});
      expect(e.kind, ApiErrorKind.conflict);
      expect(e.code, isNull);
      expect(e.message, 'Email already registered');
    });

    test('validation 422: field errors by the last loc segment', () {
      final e = ApiException.fromResponse(422, body: const {
        'detail': [
          {'loc': ['body', 'email'], 'msg': 'value is not a valid email address', 'type': 'value_error'},
          {'loc': ['body', 'profile', 'full_name'], 'msg': 'too long', 'type': 'string_too_long'},
        ],
      });
      expect(e.kind, ApiErrorKind.validation);
      expect(e.fieldErrors, {'email': 'value is not a valid email address', 'full_name': 'too long'});
      expect(e.message, 'value is not a valid email address');
      expect(e.code, isNull);
    });

    test('429: {"detail", "retry_after"} + Retry-After header', () async {
      await setUpWith(stored: {'auth_token': 'a1', 'auth_refresh_token': 'r1'});
      server.adapter.handler = (_) => const FakeReply(429, {'detail': 'Rate limit exceeded', 'retry_after': 12}, {'Retry-After': '12'});
      final error = await get('/news').then<ApiException?>((_) => null, onError: (Object e) => e as ApiException);
      expect(error!.kind, ApiErrorKind.rateLimited);
      expect(error.retryAfter, const Duration(seconds: 12));
      expect(error.message, 'Rate limit exceeded');
      expect(error.code, isNull);
    });

    test('coded 429 keeps both the code and Retry-After (OTP resend wait)', () {
      final e = ApiException.fromResponse(429, body: const {
        'detail': {'code': 'otp_resend_wait', 'message': 'Wait before asking again'},
      });
      expect(e.code, 'otp_resend_wait');
      expect(e.retryAfter, isNull, reason: 'no header and no body retry_after');
    });
  });

  group('refresh with rotation', () {
    test('401 → one refresh → the request is retried once with the new token', () async {
      await setUpWith();
      expect(await get('/users/me'), containsPair('path', '/api/v1/users/me'));
      expect(server.refreshes, 1);
      expect(server.adapter.to('/users/me'), hasLength(2), reason: 'the original + one retry');
      expect(server.adapter.to('/users/me').last.headers['Authorization'], 'Bearer a2');
    });

    test('rotation: the new pair is stored, and the next refresh uses the NEW refresh token', () async {
      await setUpWith();
      await get('/users/me');
      expect(await secure.readAccessToken(), 'a2');
      expect(await secure.readRefreshToken(), 'r2');
      // السيرفر بيقلب الـ access مرة تانية (انتهى)
      server.generation = 2;
      server.adapter.handler = (o) async {
        if (o.uri.path.endsWith('/auth/refresh')) return server._handle(o);
        return o.headers['Authorization'] == 'Bearer a3'
            ? const FakeReply(200, {'ok': true})
            : const FakeReply(401, {'detail': 'expired'});
      };
      await get('/me/notifications');
      expect(server.usedRefreshTokens, ['r1', 'r2'], reason: 'the old refresh token is never sent again');
      expect(await secure.readRefreshToken(), 'r3');
      expect(expired, 0);
    });

    test('concurrent 401s share ONE refresh (an old refresh token is never reused)', () async {
      await setUpWith();
      server.refreshGate = Completer<void>();
      final calls = [for (final p in ['/a', '/b', '/c', '/d']) get(p)];
      await Future<void>.delayed(const Duration(milliseconds: 20));
      server.refreshGate!.complete();
      final results = await Future.wait(calls);
      expect(results, hasLength(4));
      expect(server.refreshes, 1);
      expect(server.usedRefreshTokens, ['r1']);
      expect(expired, 0);
    });

    test('refreshTokens() (the WebSocket 4401 path) joins a refresh already in flight', () async {
      await setUpWith();
      server.refreshGate = Completer<void>();
      final request = get('/users/me');
      await Future<void>.delayed(const Duration(milliseconds: 20));
      final ws = client.refreshTokens(rejectedAccessToken: 'a0');
      server.refreshGate!.complete();
      expect(await ws, RefreshResult.refreshed);
      await request;
      expect(server.refreshes, 1);
    });

    test('refreshTokens() with nothing in flight forces one refresh and stores the new pair', () async {
      await setUpWith(stored: {'auth_token': 'a1', 'auth_refresh_token': 'r1'});
      expect(await client.refreshTokens(), RefreshResult.refreshed);
      expect(await secure.readRefreshToken(), 'r2');
      // الـ token يلي انرفض مش هو المحفوظ (refresh تاني خلص) → ما في refresh جديد
      expect(await client.refreshTokens(rejectedAccessToken: 'a1'), RefreshResult.refreshed);
      expect(server.refreshes, 1);
    });

    test('network failure during refresh keeps the tokens and the session', () async {
      await setUpWith();
      server.refreshOverride = FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'offline'));
      final error = await get('/users/me').then<ApiException?>((_) => null, onError: (Object e) => e as ApiException);
      expect(error!.isOffline, isTrue);
      expect(expired, 0);
      expect(await secure.readAccessToken(), 'a0');
      expect(await secure.readRefreshToken(), 'r1');
      expect(await client.refreshTokens(), RefreshResult.unavailable);
    });

    // R3: بس 400 / 401 من الـ refresh نفسه = الـ refresh token مرفوض → خروج
    test('refresh 400 or 401 clears the tokens and ends the session once', () async {
      for (final status in [400, 401]) {
        await setUpWith();
        server.refreshOverride = FakeReply(status, const {'detail': 'Invalid refresh token'});
        await expectLater(Future.wait([get('/a'), get('/b')]), throwsA(isA<ApiException>()));
        expect(expired, 1, reason: 'status $status');
        expect(await secure.readAccessToken(), isNull);
        expect(await secure.readRefreshToken(), isNull);
      }
    });

    test('refresh 403 / 500 / 502 / 503 keeps the tokens and the session; the caller gets that error', () async {
      for (final status in [403, 500, 502, 503]) {
        await setUpWith();
        server.refreshOverride = FakeReply(status, const {'detail': 'down'});
        final error = await get('/a').then<ApiException?>((_) => null, onError: (Object e) => e as ApiException);
        expect(error!.statusCode, status);
        expect(expired, 0, reason: 'status $status');
        expect(await secure.readAccessToken(), 'a0');
        expect(await secure.readRefreshToken(), 'r1');
      }
    });

    test('a 200 refresh without a token pair keeps the tokens (server oddity, not a rejection)', () async {
      await setUpWith();
      server.refreshOverride = const FakeReply(200, {'access_token': 'only-access'});
      await expectLater(get('/a'), throwsA(isA<ApiException>()));
      expect(expired, 0);
      expect(await secure.readRefreshToken(), 'r1');
    });

    test('refresh 429: tokens kept, Retry-After respected (no refresh until it passes), then one refresh', () async {
      var now = DateTime.utc(2026, 12, 3, 12);
      FlutterSecureStorage.setMockInitialValues({'auth_token': 'a0', 'auth_refresh_token': 'r1'});
      secure = SecureStorageService();
      tokens = TokenStore(secure);
      server = _RotatingServer();
      expired = 0;
      client = fakeApiClient(server.adapter, tokens: tokens, onSessionExpired: () async => expired++, now: () => now);
      server.refreshOverride = const FakeReply(429, {'detail': 'Rate limit exceeded', 'retry_after': 30}, {'Retry-After': '30'});

      var error = await get('/a').then<ApiException?>((_) => null, onError: (Object e) => e as ApiException);
      expect(error!.kind, ApiErrorKind.rateLimited);
      expect(error.retryAfter, const Duration(seconds: 30));
      expect(server.refreshes, 1);

      // 10 ث بعدين: 401 تاني → ولا refresh (لسّا جوّا الـ Retry-After)، نفس الـ 429
      now = now.add(const Duration(seconds: 10));
      error = await get('/b').then<ApiException?>((_) => null, onError: (Object e) => e as ApiException);
      expect(error!.kind, ApiErrorKind.rateLimited);
      expect(server.refreshes, 1, reason: 'blocked by Retry-After');
      expect(await client.refreshTokens(), RefreshResult.unavailable);
      expect(server.refreshes, 1);

      // بعد الـ 30 ث: refresh واحد، الزوج الجديد انحفظ
      now = now.add(const Duration(seconds: 21));
      server.refreshOverride = null;
      expect(await get('/c'), isNotNull);
      expect(server.refreshes, 2);
      expect(await secure.readRefreshToken(), 'r2');
      expect(expired, 0);
    });

    test('refresh 401 signs the user out through authStateProvider (real app wiring)', () async {
      final saved = SavedSession(user: const UserModel(id: 'u1', email: 'real@example.com'));
      SharedPreferences.setMockInitialValues(saved.prefs);
      FlutterSecureStorage.setMockInitialValues({
        'auth_token': 'a0',
        'auth_refresh_token': fakeJwt(expires: DateTime.now().add(const Duration(days: 1))),
      });
      final prefs = await SharedPreferences.getInstance();
      final adapter = FakeApiAdapter((o) => o.uri.path.endsWith('/auth/refresh')
          ? const FakeReply(401, {'detail': 'Token has expired'})
          : const FakeReply(401, {'detail': 'Could not validate credentials'}));
      final c = ProviderContainer(overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        apiConfigProvider.overrideWithValue(const ApiConfig(baseUrl: kTestApiBaseUrl, realApi: {ApiFeature.auth})),
        apiHttpAdapterProvider.overrideWithValue(adapter),
      ]);
      addTearDown(c.dispose);
      expect(await c.read(authControllerProvider).restoreSession(), isTrue);
      expect(c.read(authStateProvider), isA<SignedIn>());

      await expectLater(
        c.read(apiClientProvider).get('/users/me', decode: passJson),
        throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.unauthorized)),
      );
      expect(c.read(authStateProvider), isA<SignedOut>());
      expect(await const FlutterSecureStorage().read(key: 'auth_refresh_token'), isNull);
    });
  });

  group('429: never retried blindly', () {
    test('one request only, retryAfter surfaced to the caller, no refresh', () async {
      await setUpWith(stored: {'auth_token': 'a1', 'auth_refresh_token': 'r1'});
      server.adapter.handler = (_) => const FakeReply(429, {'detail': 'Rate limit exceeded', 'retry_after': 7}, {'Retry-After': '7'});
      final error = await get('/news').then<ApiException?>((_) => null, onError: (Object e) => e as ApiException);
      expect(error!.retryAfter, const Duration(seconds: 7));
      expect(server.adapter.requests, hasLength(1));
      expect(server.refreshes, 0);
    });
  });

  group('multipart', () {
    final image = ApiFile(field: 'image', bytes: List<int>.filled(64, 7), fileName: 'chart.png', contentType: 'image/png');

    test('sends multipart/form-data with fields + file; 60 s timeout on this request only', () async {
      await setUpWith(stored: {'auth_token': 'a1', 'auth_refresh_token': 'r1'});
      final body = await client.multipart(
        '/analysis/chart-image',
        fields: {'language': 'ar', 'symbol': 'XAU/USD', 'timeframe': null},
        files: [image],
        timeout: ApiClient.longRequestTimeout,
        decode: passJson,
      );
      expect((body! as Map)['contentType'], startsWith('multipart/form-data; boundary='));
      final sent = server.adapter.requests.single;
      expect(sent.method, 'POST');
      expect(sent.sendTimeout, const Duration(seconds: 60));
      expect(sent.receiveTimeout, const Duration(seconds: 60));
      final form = sent.data as FormData;
      expect({for (final f in form.fields) f.key: f.value}, {'language': 'ar', 'symbol': 'XAU/USD'});
      expect(form.files.single.key, 'image');
      expect(form.files.single.value.filename, 'chart.png');
      expect(client.dio.options.receiveTimeout, const Duration(seconds: 20), reason: 'other requests unchanged');
    });

    test('401 → refresh → the upload is sent again (a fresh copy of the form)', () async {
      await setUpWith();
      final body = await client.multipart('/analysis/chart-image', files: [image], decode: passJson);
      expect((body! as Map)['path'], '/api/v1/analysis/chart-image');
      expect(server.refreshes, 1);
      final uploads = server.adapter.to('/analysis/chart-image');
      expect(uploads, hasLength(2));
      expect(identical(uploads.first.data, uploads.last.data), isFalse);
    });

    test('errors map like every other request (coded 413, 429 quota with Retry-After)', () async {
      await setUpWith(stored: {'auth_token': 'a1', 'auth_refresh_token': 'r1'});
      server.adapter.handler = (_) => const FakeReply(413, {
            'detail': {'code': 'image_too_large', 'message': 'Image is larger than 5 MB'},
          });
      var error = await client
          .multipart('/analysis/chart-image', files: [image], decode: passJson)
          .then<ApiException?>((_) => null, onError: (Object e) => e as ApiException);
      expect(error!.statusCode, 413);
      expect(error.code, 'image_too_large');
      expect(apiErrorText(_ar, error), _ar.apiErrImageTooLarge);

      server.adapter.handler = (_) => const FakeReply(429, {
            'detail': {'code': 'quota_exceeded', 'message': 'Daily limit reached'},
          }, {'Retry-After': '3600'});
      error = await client
          .multipart('/analysis/chart-image', files: [image], decode: passJson)
          .then<ApiException?>((_) => null, onError: (Object e) => e as ApiException);
      expect(error!.kind, ApiErrorKind.rateLimited);
      expect(error.code, 'quota_exceeded');
      expect(error.retryAfter, const Duration(hours: 1));

      server.adapter.handler = (o) => FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'offline'));
      error = await client
          .multipart('/analysis/chart-image', files: [image], decode: passJson)
          .then<ApiException?>((_) => null, onError: (Object e) => e as ApiException);
      expect(error!.isOffline, isTrue);
    });
  });

  group('error text (EN + AR)', () {
    test('a known code is translated; Arabic never gets the English server text', () {
      const e = ApiException(ApiErrorKind.validation, statusCode: 400, code: 'invalid_code', message: 'Wrong or expired code');
      expect(apiErrorText(_en, e), _en.apiErrInvalidCode);
      expect(apiErrorText(_ar, e), _ar.apiErrInvalidCode);
      expect(apiErrorText(_ar, e), isNot(contains('Wrong')));
    });

    test('every seeded guide code has EN and AR text', () {
      const codes = [
        'invalid_code', 'phone_taken', 'invalid_phone', 'otp_resend_wait', 'otp_too_many', 'otp_busy',
        'otp_not_configured', 'otp_unavailable', 'image_too_large', 'unsupported_image', 'image_too_small',
        'invalid_image', 'not_a_chart', 'blocked', 'could_not_analyse', 'quota_exceeded', 'not_configured',
        'busy', 'model_busy', 'model_unavailable', 'timeout', 'empty_answer', 'could_not_answer',
      ];
      for (final code in codes) {
        final en = apiErrorCodeText(_en, code);
        final ar = apiErrorCodeText(_ar, code);
        expect(en, isNotNull, reason: code);
        expect(ar, isNotNull, reason: code);
        expect(ar, isNot(en), reason: '$code has its own Arabic text');
        expect(en, isNot(startsWith('apiErr')), reason: '$code key exists');
      }
    });

    test('unknown code → the server message; offline, timeout and 429 have their own text', () {
      expect(apiErrorText(_ar, const ApiException(ApiErrorKind.conflict, code: 'new_code', message: 'Server says')), 'Server says');
      expect(apiErrorText(_ar, const ApiException(ApiErrorKind.network)), _ar.apiErrOffline);
      expect(apiErrorText(_en, const ApiException(ApiErrorKind.timeout)), _en.apiErrTimeout);
      expect(
        apiErrorText(_en, const ApiException(ApiErrorKind.rateLimited, message: 'Rate limit exceeded', retryAfter: Duration(seconds: 12))),
        _en.apiErrRateLimitedIn(12),
      );
      expect(_en.apiErrRateLimitedIn(12), contains('12'));
      expect(apiErrorText(_ar, const ApiException(ApiErrorKind.rateLimited)), _ar.apiErrRateLimited);
      expect(apiErrorText(_en, const ApiException(ApiErrorKind.server)), _en.apiErrGeneric);
      expect(apiErrorText(_en, StateError('x')), _en.apiErrGeneric);
    });
  });

  group('ApiPage<T>', () {
    String? name(Json item) => item.string('name');

    test('{items, total, limit, offset}; unreadable items dropped; next offset', () {
      final page = ApiPage.fromJson<String>({
        'items': [{'name': 'a'}, {'nope': 1}, 'junk', {'name': 'b'}],
        'total': 10,
        'limit': 4,
        'offset': 0,
      }, name)!;
      expect(page.items, ['a', 'b']);
      expect(page.total, 10);
      expect(page.nextOffset, 2);
      expect(page.hasMore, isTrue);
    });

    test('guide exceptions: {items, total} (/predictions), a plain list, events key', () {
      final predictions = ApiPage.fromJson<String>({'items': [{'name': 'p'}], 'total': 1}, name)!;
      expect([predictions.limit, predictions.offset, predictions.hasMore], [1, 0, false]);
      final follows = ApiPage.fromList<String>([{'name': 'f1'}, {'name': 'f2'}], name)!;
      expect([follows.items.length, follows.total, follows.hasMore], [2, 2, false]);
      final events = ApiPage.fromJson<String>({'events': [{'name': 'e'}]}, name, itemsKey: 'events')!;
      expect(events.items, ['e']);
      expect(ApiPage.fromJson<String>({'detail': 'x'}, name), isNull);
      expect(ApiPage.fromList<String>({'items': []}, name), isNull);
    });
  });

  group('times', () {
    test('unix seconds (candles, WebSocket) ↔ UTC', () {
      final t = fromUnixSeconds(1763332200)!;
      expect(t, DateTime.utc(2025, 11, 16, 22, 30));
      expect(t.isUtc, isTrue);
      expect(fromUnixSeconds('1763332200'), t);
      expect(fromUnixSeconds(null), isNull);
      expect(fromUnixSeconds('x'), isNull);
      expect(toUnixSeconds(DateTime.utc(2025, 11, 16, 22, 30, 0, 999)), 1763332200);
    });

    test('ISO-8601 UTC ↔ DateTime (a value without a zone is UTC, not device time)', () {
      expect(fromIsoUtc('2026-11-16T22:30:00Z'), DateTime.utc(2026, 11, 16, 22, 30));
      expect(fromIsoUtc('2026-11-16T22:30:00'), DateTime.utc(2026, 11, 16, 22, 30));
      expect(fromIsoUtc('2026-11-17T01:30:00+03:00'), DateTime.utc(2026, 11, 16, 22, 30));
      expect(fromIsoUtc(''), isNull);
      expect(fromIsoUtc(12), isNull);
      expect(toIsoUtc(DateTime.utc(2026, 11, 16, 22, 30)), '2026-11-16T22:30:00.000Z');
    });
  });
}
