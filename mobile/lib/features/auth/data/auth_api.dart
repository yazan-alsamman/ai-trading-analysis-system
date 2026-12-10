import 'package:dio/dio.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/auth_interceptor.dart';
import '../../../core/network/token_store.dart';
import '../../../models/user_model.dart';

// ═══════════════════════════════════════════════════════════
// AuthApi - تسجيل الدخول الحقيقي (USE_REAL_API فيها auth)
// ═══════════════════════════════════════════════════════════
//
// `POST /auth/login` {email, password} → TokenPair، بعدين `GET /users/me`
// بنفس الـ access token (لسّا ما انحفظ، فبينبعت بالـ header مباشرة).
// الدور `analyst` ما إله مقابل بالتطبيق → trader (بدون صلاحيات زيادة).

/// نتيجة دخول ناجح: الـ tokens + المستخدم من السيرفر
typedef LoginResult = ({TokenPair tokens, UserModel user});

final class AuthApi {
  AuthApi(this._client, {TokenStore? tokens}) : _tokens = tokens;

  final ApiClient _client;

  /// الـ refresh token المحفوظ (لـ `/auth/logout`)؛ null = ما منبعت logout للخادم
  final TokenStore? _tokens;

  /// `POST /auth/register` (الخادم ما عنده تأكيد بريد) وبعدها دخول عادي.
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

  /// `PATCH /users/me` {full_name} → المستخدم بعد التعديل
  Future<UserModel> updateName(String fullName) => _client.patch<UserModel>(
        '/users/me',
        body: {'full_name': fullName.trim()},
        decode: userFromJson,
      );

  /// `POST /users/me/password`. الخادم بيسكّر كل الجلسات بعدها، فمنرجع
  /// نفوت بكلمة السر الجديدة (tokens جديدة لهالجهاز).
  Future<LoginResult> changePassword({
    required String email,
    required String currentPassword,
    required String newPassword,
  }) async {
    await _client.post<void>(
      '/users/me/password',
      body: {'current_password': currentPassword, 'new_password': newPassword},
      decode: (_) {},
    );
    return login(email: email, password: newPassword);
  }

  Future<LoginResult> login({required String email, required String password}) async {
    final tokens = await _client.post<TokenPair>(
      '/auth/login',
      body: {'email': email.trim(), 'password': password},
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

  /// `UserRead` → [UserModel]
  static UserModel userFromJson(Object? raw) {
    final json = Json.from(raw);
    final id = json?.string('id');
    final email = json?.string('email');
    if (json == null || id == null || email == null) {
      throw const ApiException(ApiErrorKind.server, message: 'User response without id or email');
    }
    final name = json.string('full_name')?.trim();
    return UserModel(
      id: id,
      email: email,
      displayName: name == null || name.isEmpty ? null : name,
      createdAt: json.dateTime('created_at'),
      role: switch (json.string('role')) {
        'admin' => UserRole.admin,
        'expert' => UserRole.expert,
        _ => UserRole.trader,
      },
    );
  }
}
