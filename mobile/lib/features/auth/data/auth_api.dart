import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../../../core/network/auth_interceptor.dart';
import '../../../core/network/token_store.dart';
import '../../../models/user_model.dart';

// ═══════════════════════════════════════════════════════════
// AuthApi - الحسابات بالخادم الحقيقي (R3: دايمًا حقيقي، ما في محاكاة)
// ═══════════════════════════════════════════════════════════
//
// العقد: docs/api/openapi.json (بيغلب BACKEND_GUIDE).
// - `POST /auth/register` {email, password, full_name?} → 201 UserRead (بدون
//   tokens) → بعدها دخول عادي.
// - `POST /auth/login` {email, password} → TokenPair، بعدين `GET /users/me` بنفس
//   الـ access token (لسّا ما انحفظ، فبينبعت بالـ header مباشرة).
// - `POST /auth/logout` {refresh_token} → 204.
// - `GET` / `PATCH /users/me` {full_name}.
// - `POST /users/me/password` → 204 وكل الجلسات بتخلص (المتحكّم بيرجع يفوت).
// - واتساب: `POST /users/me/phone` {phone} → 202 {expires_in, resend_in}،
//   `POST /users/me/phone/verify` {phone, code} → UserRead، `DELETE /users/me/phone`.
// - دخول بكود واتساب (بدون كلمة سر، لرقم متحقَّق منه): `POST /auth/otp/request`
//   {phone} → 202 {expires_in, resend_in} (نفس الجواب لرقم مش مسجّل: ما منقول
//   أبدًا "الرقم مش موجود")، `POST /auth/otp/login` {phone, code} → TokenPair
//   متل `/auth/login`، بعدين `/users/me`.
// الدور `analyst` ما إله مقابل بالتطبيق → trader (بدون صلاحيات زيادة).
// الاختبارات بتبدّل [authApiProvider] بنسخة بالذاكرة (test/helpers/fake_auth_api.dart).

/// نتيجة دخول ناجح: الـ tokens + المستخدم من السيرفر
typedef LoginResult = ({TokenPair tokens, UserModel user});

/// الرمز انبعت على واتساب (`OtpSent`)
@immutable
final class OtpSent {
  const OtpSent({required this.expiresIn, required this.resendIn});

  final Duration expiresIn;

  /// بعد قديش بينفع نطلب رمز جديد
  final Duration resendIn;
}

class AuthApi {
  AuthApi(this._client, {TokenStore? tokens}) : _tokens = tokens;

  final ApiClient _client;

  /// الـ refresh token المحفوظ (لـ `/auth/logout`)؛ null = ما منبعت logout للخادم
  final TokenStore? _tokens;

  /// `POST /auth/register` (بدون tokens) وبعدها دخول عادي.
  /// 409 = البريد مستعمل، 422 = كلمة سر ضعيفة أو بريد غلط.
  Future<LoginResult> register({required String fullName, required String email, required String password}) async {
    await _client.post<void>(
      '/auth/register',
      body: {
        'email': email.trim(),
        'password': password,
        if (fullName.trim().isNotEmpty) 'full_name': fullName.trim(),
      },
      options: Options(extra: {AuthInterceptor.skipAuth: true}),
      decode: (_) {},
    );
    return login(email: email, password: password);
  }

  /// `POST /auth/logout`: بيسكّر جلسة هالجهاز بالخادم. فشل الشبكة ما بيوقف الخروج المحلي.
  Future<void> logout() async {
    final refresh = await _tokens?.refreshToken();
    if (refresh == null || refresh.isEmpty) return;
    await _client.post<void>('/auth/logout', body: {'refresh_token': refresh}, decode: (_) {});
  }

  /// `GET /users/me` (بالـ token المحفوظ؛ 401 → refresh مرة وحدة بالـ interceptor)
  Future<UserModel> me() => _client.get<UserModel>('/users/me', decode: userFromJson);

  /// `PATCH /users/me` {full_name} → المستخدم بعد التعديل
  Future<UserModel> updateName(String fullName) => _client.patch<UserModel>(
        '/users/me',
        body: {'full_name': fullName.trim()},
        decode: userFromJson,
      );

  /// `POST /users/me/password` → 204. الخادم بيسكّر كل الجلسات بعدها: المتّصل
  /// لازم يرجع يفوت بكلمة السر الجديدة ([login]).
  /// 400 = كلمة السر الحالية غلط، 422 = الجديدة ضعيفة.
  Future<void> changePassword({required String currentPassword, required String newPassword}) => _client.post<void>(
        '/users/me/password',
        body: {'current_password': currentPassword, 'new_password': newPassword},
        decode: (_) {},
      );

  Future<LoginResult> login({required String email, required String password}) => _tokensThenUser(
        '/auth/login',
        {'email': email.trim(), 'password': password},
      );

  /// `POST /auth/otp/request` → كود دخول على واتساب (202). نفس الجواب لرقم ما إلو
  /// حساب. أخطاء بـ `detail.code`: 422 `invalid_phone`، 429 `otp_resend_wait` /
  /// `otp_too_many` / `otp_busy` (Retry-After)، 503 `otp_not_configured` / `otp_unavailable`.
  Future<OtpSent> requestLoginCode(String phoneE164) => _client.post<OtpSent>(
        '/auth/otp/request',
        body: {'phone': phoneE164},
        options: Options(extra: {AuthInterceptor.skipAuth: true}),
        decode: _otpSentFromJson,
      );

  /// `POST /auth/otp/login` → TokenPair (متل [login]) بعدين `/users/me`.
  /// 400 `invalid_code` = غلط / منتهي / محاولات كتير (لازم كود جديد).
  Future<LoginResult> loginWithCode({required String phoneE164, required String code}) => _tokensThenUser(
        '/auth/otp/login',
        {'phone': phoneE164, 'code': code},
      );

  /// TokenPair من [path]، بعدين `GET /users/me` بنفس الـ access token (لسّا ما انحفظ)
  Future<LoginResult> _tokensThenUser(String path, Map<String, Object?> body) async {
    final tokens = await _client.post<TokenPair>(
      path,
      body: body,
      options: Options(extra: {AuthInterceptor.skipAuth: true}),
      decode: (json) {
        final pair = TokenPair.tryParse(json);
        if (pair == null) throw const ApiException(ApiErrorKind.server, message: 'Login response without tokens');
        return pair;
      },
    );
    final user = await _client.get<UserModel>(
      '/users/me',
      options: Options(
        extra: {AuthInterceptor.skipAuth: true},
        headers: {'Authorization': 'Bearer ${tokens.accessToken}'},
      ),
      decode: userFromJson,
    );
    return (tokens: tokens, user: user);
  }

  /// `POST /users/me/phone` → الرمز انبعت على واتساب. أخطاء بـ `detail.code`:
  /// 409 `phone_taken`، 422 `invalid_phone`، 429 `otp_resend_wait` / `otp_too_many`
  /// (Retry-After)، 503 `otp_not_configured` / `otp_unavailable`.
  Future<OtpSent> requestPhoneCode(String phoneE164) => _client.post<OtpSent>(
        '/users/me/phone',
        body: {'phone': phoneE164},
        decode: _otpSentFromJson,
      );

  /// `OtpSent` (الافتراضي = قواعد الخادم: 300 ث صلاحية، 60 ث بين كودين)
  static OtpSent _otpSentFromJson(Object? raw) {
    final json = Json.from(raw);
    return OtpSent(
      expiresIn: Duration(seconds: json?.integer('expires_in') ?? 300),
      resendIn: Duration(seconds: json?.integer('resend_in') ?? 60),
    );
  }

  /// `POST /users/me/phone/verify` → المستخدم بالرقم المتحقَّق منه.
  /// 400 `invalid_code` = رمز غلط أو منتهي.
  Future<UserModel> verifyPhone({required String phoneE164, required String code}) => _client.post<UserModel>(
        '/users/me/phone/verify',
        body: {'phone': phoneE164, 'code': code},
        decode: userFromJson,
      );

  /// `DELETE /users/me/phone` (idempotent)
  Future<void> removePhone() => _client.delete<void>('/users/me/phone', decode: (_) {});

  /// `UserRead` → [UserModel]
  static UserModel userFromJson(Object? raw) {
    final json = Json.from(raw);
    final id = json?.string('id');
    final email = json?.string('email');
    if (json == null || id == null || email == null) {
      throw const ApiException(ApiErrorKind.server, message: 'User response without id or email');
    }
    final name = json.string('full_name')?.trim();
    final phone = json.string('phone_e164')?.trim();
    return UserModel(
      id: id,
      email: email,
      displayName: name == null || name.isEmpty ? null : name,
      createdAt: json.dateTime('created_at'),
      // R6b (D6 1): `analyst` دور لحاله؛ مش معروف / ناقص = متداول
      role: userRoleFromApi(json.string('role')),
      phoneE164: phone == null || phone.isEmpty ? null : phone,
      phoneVerifiedAt: json.dateTime('phone_verified_at'),
    );
  }
}

/// الـ AuthApi الوحيد (الاختبارات بتعمل override بنسخة بالذاكرة)
final authApiProvider = Provider<AuthApi>(
  (ref) => AuthApi(ref.watch(apiClientProvider), tokens: ref.watch(tokenStoreProvider)),
);
