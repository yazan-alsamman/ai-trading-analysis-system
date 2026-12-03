import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../../core/network/token_store.dart';
import '../../../core/storage/preferences_provider.dart';
import '../../../models/user_model.dart';
import '../../../providers/app_providers.dart';
import '../../../services/secure_storage_service.dart';

// ═══════════════════════════════════════════════════════════
// Session Store - الجلسة المحفوظة على الجهاز (G3، R3)
// ═══════════════════════════════════════════════════════════
//
// الجلسة المحفوظة = جزئين، ولازم الاتنين يكونوا موجودين:
// - الـ tokens (access + refresh من `/auth/login`) بالتخزين الآمن (Keystore /
//   Keychain) - هنن الشي "السرّي". صالحة = refresh موجود ومش منتهي حسب `exp`
//   (opaque = منثق فيه، السيرفر بيقرّر). الـ refresh بيبدّلهن (rotation).
// - أقل بيانات للمستخدم بتحتاجها الواجهة (id، البريد، الاسم، الدور، تاريخ
//   الإنشاء، رقم واتساب) بـ SharedPreferences: مش سرّية، وبتنمسح مع حذف التطبيق
//   (الـ Keychain بـ iOS ما بينمسح، فـ tokens لحالها من تثبيت قديم ما بترجّع جلسة).
//   بعد الاستعادة المستخدم بيتحدّث من `GET /users/me` (AuthController).
// ما في كلمة مرور ولا أي سر تاني محفوظ. R3: ما في وضع محاكاة (الدخول دايمًا حقيقي).
//
// الحفظ: الـ tokens أول، بعدين المستخدم (آخر خطوة = الجلسة صارت محفوظة).
// المسح: المستخدم أول، بعدين الـ tokens. جزء ناقص أو تالف = ما في جلسة (وبينمسح).
final class SessionStore {
  SessionStore({required SecureStorageService secureStorage, required SharedPreferences preferences})
      : _secure = secureStorage,
        _tokens = TokenStore(secureStorage),
        _prefs = preferences;

  final SecureStorageService _secure;
  final TokenStore _tokens;
  final SharedPreferences _prefs;

  /// مفتاح بيانات المستخدم بـ SharedPreferences
  static const String userKey = 'auth_session_user';

  /// يحفظ الجلسة: [tokens] من استجابة الدخول، أو بدونها إذا في tokens صالحة
  /// أصلًا (تعديل البروفايل، الرقم)، غير هيك [StateError] وما بينحفظ شي.
  Future<void> save(UserModel user, {TokenPair? tokens}) async {
    if (tokens != null) {
      await _tokens.save(tokens);
    } else if (!await _tokens.hasValidSession()) {
      throw StateError('No API tokens to save the session with');
    }
    await _prefs.setString(userKey, jsonEncode(_minimal(user)));
  }

  /// الجلسة المحفوظة، أو null (ولا جزء، أو جزء ناقص / تالف / منتهي → بتنمسح)
  Future<UserModel?> read() async {
    final raw = _prefs.getString(userKey);
    final access = await _secure.readAccessToken();
    final refresh = await _secure.readRefreshToken();
    final valid = await _tokens.hasValidSession();
    if (raw == null || !valid) {
      if (raw != null || access != null || refresh != null) await clear();
      return null;
    }
    try {
      final json = jsonDecode(raw);
      if (json is! Map<String, dynamic>) throw const FormatException('not an object');
      final user = UserModel.fromJson(json);
      if (user.id.isEmpty || user.email.isEmpty) throw const FormatException('empty user');
      return user;
    } catch (_) {
      await clear();
      return null;
    }
  }

  /// يمسح الجلسة المحفوظة (تسجيل خروج / نهاية الجلسة)
  Future<void> clear() async {
    await _prefs.remove(userKey);
    await _tokens.clear();
  }

  /// بس يلي الواجهة بتستخدمه - بدون مسار الصورة (ملف مؤقت من الـ picker)
  static Map<String, dynamic> _minimal(UserModel user) => {
        'id': user.id,
        'email': user.email,
        if (user.displayName != null) 'displayName': user.displayName,
        if (user.createdAt != null) 'createdAt': user.createdAt!.toIso8601String(),
        'role': user.role.name,
        if (user.phoneE164 != null) 'phoneE164': user.phoneE164,
        if (user.phoneVerifiedAt != null) 'phoneVerifiedAt': user.phoneVerifiedAt!.toUtc().toIso8601String(),
      };
}

final sessionStoreProvider = Provider<SessionStore>(
  (ref) => SessionStore(
    secureStorage: ref.read(secureStorageServiceProvider),
    preferences: ref.read(sharedPreferencesProvider),
  ),
);
