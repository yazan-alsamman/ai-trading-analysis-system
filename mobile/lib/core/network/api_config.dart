import 'package:flutter/foundation.dart';

// ═══════════════════════════════════════════════════════════
// API Config - إعدادات الاتصال بالـ backend (E1، R2، HANDOFF §6e (c))
// ═══════════════════════════════════════════════════════════
//
// كل شي بينضبط وقت البناء بـ --dart-define، وما في ولا سر بالكود:
//   API_BASE_URL   عنوان الـ REST. R10b: الافتراضي = السيرفر الحقيقي
//                  (https://triad.blog/api/v1) بكل أنواع البناء، فـ `flutter run`
//                  لحالو بيكفي. الاختبارات ما بتلمس السيرفر: testScope بيبدّل
//                  العنوان والـ adapter، و test/flutter_test_config.dart بيمنع أي اتصال.
// G1 (2026-12-13): التطبيق ذهب بس وكل شي حقيقي دايمًا: ما عاد في USE_REAL_API
// (اسم قديم بالأمر بيتجاهل بهدوء).
//
// السيرفر (S2: HTTPS على triad.blog، الـ WebSocket بيصير wss://triad.blog/ws/market):
//   flutter run      (= flutter run --dart-define=API_BASE_URL=https://triad.blog/api/v1)
// release: flutter build apk --release (نفس الافتراضي).
// بديل طوارئ بالـ debug بس (HTTP عالـ IP، release بيمنعه):
//   flutter run --dart-define=API_BASE_URL=http://187.127.76.76:8080/api/v1
// backend محلي (docker compose) من محاكي Android (debug بس):
//   flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000/api/v1
// الـ WebSocket بينحسب من نفس العنوان ([webSocketUrl]).

@immutable
final class ApiConfig {
  const ApiConfig({
    required this.baseUrl,
    this.connectTimeout = const Duration(seconds: 10),
    this.sendTimeout = const Duration(seconds: 20),
    this.receiveTimeout = const Duration(seconds: 20),
  });

  /// السيرفر الحقيقي بـ HTTPS (S2، docs/https.md) - الافتراضي من R10b
  static const String serverBaseUrl = 'https://triad.blog/api/v1';

  /// نفس السيرفر عالـ IP بـ HTTP: **بديل طوارئ بالـ debug بس** (cleartext مسموح
  /// بس بـ src/debug؛ release و profile بيمنعوه)
  static const String legacyDebugIpBaseUrl = 'http://187.127.76.76:8080/api/v1';

  /// من --dart-define (API_BASE_URL)؛ بدونو السيرفر الحقيقي ([serverBaseUrl])
  factory ApiConfig.fromEnvironment() => const ApiConfig(
        baseUrl: String.fromEnvironment('API_BASE_URL', defaultValue: serverBaseUrl),
      );

  final String baseUrl;
  final Duration connectTimeout;
  final Duration sendTimeout;
  final Duration receiveTimeout;


  /// عنوان الـ WebSocket من نفس العنوان: http → ws، https → wss، /api/v1 → /ws/market
  String get webSocketUrl => webSocketUrlFor(baseUrl);

  static String webSocketUrlFor(String baseUrl) {
    final uri = Uri.parse(baseUrl.trim());
    final scheme = uri.scheme == 'https' ? 'wss' : 'ws';
    final apiPrefix = RegExp(r'/api/v1/?$');
    final path = apiPrefix.hasMatch(uri.path)
        ? uri.path.replaceFirst(apiPrefix, '/ws/market')
        : '${uri.path.replaceFirst(RegExp(r'/$'), '')}/ws/market';
    return uri.replace(scheme: scheme, path: path).toString();
  }
}
