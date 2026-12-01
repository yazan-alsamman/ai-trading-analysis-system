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
  AuthApi(this._client);

  final ApiClient _client;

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
