import 'package:flutter/foundation.dart';

// ═══════════════════════════════════════════════════════════
// API Config - إعدادات الاتصال بالـ backend (E1، R2، HANDOFF §6e (c))
// ═══════════════════════════════════════════════════════════
//
// كل شي بينضبط وقت البناء بـ --dart-define، وما في ولا سر بالكود:
//   API_BASE_URL   عنوان الـ REST. الافتراضي وهمي (.invalid ما بيوصل لأي مكان)،
//                  فالاختبارات ما بتلمس سيرفر حقيقي أبدًا.
//   USE_REAL_API   قائمة أسماء [ApiFeature] مفصولة بفواصل؛ فاضية = كل شي محاكاة.
//
// السيرفر (S2: HTTPS على triad.blog، الـ WebSocket بيصير wss://triad.blog/ws/market):
//   flutter run --dart-define=USE_REAL_API=auth,markets,realtime,alerts,notifications \
//               --dart-define=API_BASE_URL=https://triad.blog/api/v1
// release: flutter build apk --release مع نفس الـ dart-defines.
// بديل طوارئ بالـ debug بس (HTTP عالـ IP، release بيمنعه):
//   flutter run --dart-define=USE_REAL_API=… --dart-define=API_BASE_URL=http://187.127.76.76:8080/api/v1
// backend محلي (docker compose) من محاكي Android (debug بس):
//   flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000/api/v1 --dart-define=USE_REAL_API=auth
// الـ WebSocket بينحسب من نفس العنوان ([webSocketUrl]).

/// كل ميزة إلها repository بخريطة الـ API (HANDOFF §6e) - الاسم هو يلي
/// بينكتب بـ USE_REAL_API
enum ApiFeature {
  auth,
  markets,
  signals,
  forecast,
  insights,
  backtest,
  signalProfile,
  workspaces,
  alerts,
  riskLimits,
  notificationPreferences, // R6d: ما عاد بينقرا (التفضيلات حقيقية دايمًا)
  notifications, // R6d: ما عاد بينقرا (الصندوق حقيقي دايمًا)
  telegramLink, // R6d: ما عاد بينقرا (ربط Telegram حقيقي دايمًا)
  pushDevices,
  news, // N1: ما عاد بينقرا (الأخبار حقيقية دايمًا)
  posts, // R6b: ما عاد بينقرا (المنشورات حقيقية دايمًا)
  experts,
  expertSubscriptions,
  expertChat, // R6c: ما عاد بينقرا (المحادثة حقيقية دايمًا)
  membership,
  // R7b: `assistant` و `chartAnalysis` انشالوا - الشات وتحليل الصور حقيقيين
  // دايمًا (اسم قديم بالأمر بيتجاهل بهدوء، parseRealApi)

  /// R5: الـ WebSocket الوحيد (أسعار وشموع حيّة للأدوات الحقيقية بس). مطفي = متل
  /// R4 (ولا polling: سعر وشموع من الـ REST لما تنفتح الشاشة أو بالسحب للتحديث)
  realtime,

  /// R2 (§6e): AI setups كـ Signals (R7)
  aiSetups,
}

@immutable
final class ApiConfig {
  const ApiConfig({
    required this.baseUrl,
    this.connectTimeout = const Duration(seconds: 10),
    this.sendTimeout = const Duration(seconds: 20),
    this.receiveTimeout = const Duration(seconds: 20),
    this.realApi = const {},
  });

  /// عنوان وهمي واضح - طلب عليه بيفشل كـ network (ما بيوصل لحدا)
  static const String fakeDevBaseUrl = 'https://api.trading-app.invalid/api/v1';

  /// السيرفر الحقيقي بـ HTTPS (S2، docs/https.md) - بينبعت بـ --dart-define، مش افتراضي
  static const String serverBaseUrl = 'https://triad.blog/api/v1';

  /// نفس السيرفر عالـ IP بـ HTTP: **بديل طوارئ بالـ debug بس** (cleartext مسموح
  /// بس بـ src/debug؛ release و profile بيمنعوه)
  static const String legacyDebugIpBaseUrl = 'http://187.127.76.76:8080/api/v1';

  /// من --dart-define (API_BASE_URL و USE_REAL_API)
  factory ApiConfig.fromEnvironment() => ApiConfig(
        baseUrl: const String.fromEnvironment('API_BASE_URL', defaultValue: fakeDevBaseUrl),
        realApi: parseRealApi(const String.fromEnvironment('USE_REAL_API')),
      );

  final String baseUrl;
  final Duration connectTimeout;
  final Duration sendTimeout;
  final Duration receiveTimeout;

  /// الميزات يلي بتستخدم الـ API الحقيقي (الباقي محاكاة) - افتراضيًا ولا وحدة
  final Set<ApiFeature> realApi;

  bool usesRealApi(ApiFeature feature) => realApi.contains(feature);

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

  /// "auth, markets" → {auth, markets}؛ اسم غلط بيتجاهل (مع تحذير بالـ debug)
  static Set<ApiFeature> parseRealApi(String raw) {
    final result = <ApiFeature>{};
    for (final part in raw.split(',')) {
      final name = part.trim();
      if (name.isEmpty) continue;
      final feature = ApiFeature.values.where((f) => f.name == name).firstOrNull;
      if (feature == null) {
        debugPrint('ApiConfig: unknown USE_REAL_API feature "$name" ignored');
      } else {
        result.add(feature);
      }
    }
    return result;
  }
}
