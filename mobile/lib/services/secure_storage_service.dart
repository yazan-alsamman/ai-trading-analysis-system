import 'package:flutter_secure_storage/flutter_secure_storage.dart';

// ═══════════════════════════════════════════════════════════
// Secure Storage Service - خدمة التخزين الآمن
// ═══════════════════════════════════════════════════════════

/// خدمة رفيعة (thin wrapper) فوق [FlutterSecureStorage]، مسؤوليتها
/// الوحيدة: تخزين/قراءة/حذف الـ tokens (access + refresh) بشكل مشفّر على
/// الجهاز (Keystore بأندرويد / Keychain بـ iOS)، بدل ما ينحفظوا كنص عادي.
///
/// R2: الزوج بينحفظ سوا ([saveTokens]) وبينمسح سوا ([clearTokens]). بعد كل
/// `/auth/refresh` الزوج الجديد بيتخزّن فوق القديم (الـ refresh القديم صار
/// ملغى بالسيرفر، واستعماله مرة تانية بيلغي كل الجلسة).
///
/// ⚠️ IMPORTANT: هاي الخدمة لتخزين بيانات حساسة بس (tokens، إلخ).
/// لتخزين إعدادات/تفضيلات عادية (مش حساسة) استخدم shared_preferences
/// بدلها - أخف وأسرع، ومافي داعي للتشفير فيها.
final class SecureStorageService {
  SecureStorageService({FlutterSecureStorage? storage})
      : _storage = storage ?? const FlutterSecureStorage();

  final FlutterSecureStorage _storage;

  /// مفتاح الـ access token (نفس مفتاح G3، فالجلسات المحفوظة من قبل بتضل)
  static const accessTokenKey = 'auth_token';

  /// مفتاح الـ refresh token
  static const refreshTokenKey = 'auth_refresh_token';

  /// يحفظ الزوج. الـ refresh أول: إذا انقطع الحفظ بالنص، الـ refresh الجديد
  /// (الوحيد الصالح بالسيرفر) بيضل محفوظ. [refreshToken] null = جلسة المحاكاة
  /// (ما إلها refresh): المفتاح بينمسح حتى ما يضل refresh قديم.
  Future<void> saveTokens(String accessToken, String? refreshToken) async {
    if (refreshToken == null) {
      await _storage.delete(key: refreshTokenKey);
    } else {
      await _storage.write(key: refreshTokenKey, value: refreshToken);
    }
    await _storage.write(key: accessTokenKey, value: accessToken);
  }

  /// الـ access token المحفوظ (null إذا ما في جلسة محفوظة)
  Future<String?> readAccessToken() => _storage.read(key: accessTokenKey);

  /// الـ refresh token المحفوظ (null بالمحاكاة أو بدون جلسة)
  Future<String?> readRefreshToken() => _storage.read(key: refreshTokenKey);

  /// يمسح الاتنين (تسجيل خروج / نهاية الجلسة / refresh مرفوض)
  Future<void> clearTokens() async {
    await _storage.delete(key: accessTokenKey);
    await _storage.delete(key: refreshTokenKey);
  }
}
