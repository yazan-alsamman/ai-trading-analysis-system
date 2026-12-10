import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../providers/app_providers.dart';
import '../data/app_lifecycle.dart';
import '../data/network_status.dart';
import '../database/user_cache_guard.dart';
import 'api_client.dart';
import 'api_config.dart';
import 'auth_interceptor.dart';
import 'latency_interceptor.dart';
import '../data/low_data_mode.dart';
import 'realtime_client.dart';
import 'token_store.dart';

// ═══════════════════════════════════════════════════════════
// Network Providers (E1)
// ═══════════════════════════════════════════════════════════

/// الإعدادات من --dart-define (الاختبارات بتعمل override)
final apiConfigProvider = Provider<ApiConfig>((ref) => ApiConfig.fromEnvironment());

/// نقطة التبديل لكل ميزة: الـ API الحقيقي ولا المحاكاة (USE_REAL_API)
final useRealApiProvider = Provider.family<bool, ApiFeature>(
  (ref, feature) => ref.watch(apiConfigProvider).usesRealApi(feature),
);

/// الـ access + refresh tokens بالتخزين الآمن
final tokenStoreProvider = Provider<TokenStore>((ref) => TokenStore(ref.watch(secureStorageServiceProvider)));

/// للاختبارات بس: adapter وهمي بدل الشبكة (null = الشبكة الحقيقية)
final apiHttpAdapterProvider = Provider<HttpClientAdapter?>((ref) => null);

/// العميل الوحيد للـ backend: token عكل طلب، refresh مرة وحدة عند 401،
/// وإذا الـ refresh انرفض → AuthController.endSession (Welcome، الجلسة انمسحت)
final apiClientProvider = Provider<ApiClient>((ref) {
  final client = ApiClient(config: ref.watch(apiConfigProvider), adapter: ref.watch(apiHttpAdapterProvider));
  // refresh مرفوض → endSession: الجلسة المحفوظة بتنمسح و authStateProvider = SignedOut.
  // نفس الـ refresh للـ WebSocket (4401): ref.read(apiClientProvider).refreshTokens()
  client.useAuth(AuthInterceptor(
    dio: client.dio,
    tokens: ref.watch(tokenStoreProvider),
    onSessionExpired: () => ref.read(authControllerProvider).endSession(),
  ));
  // H5b: مدة كل طلب → اقتراح الـ Low data mode على اتصال بطيء
  client.dio.interceptors.add(LatencyInterceptor(ref.read(slowConnectionProvider.notifier).record));
  ref.onDispose(client.close);
  return client;
});

/// المكان الوحيد بكل ملف providers يلي بيختار المصدر:
///
///   final alertsRepositoryProvider = Provider<AlertsRepository>((ref) => apiSource(
///         ref, ApiFeature.alerts,
///         simulated: () => InMemoryAlertsRepository(),
///         // real: () => ApiAlertsRepository(ref.watch(apiClientProvider)),  ← مرحلة الربط
///       ));
///
/// ميزة مفعّلة بـ USE_REAL_API وما إلها [real] لسّا → بتضل محاكاة (مع تحذير).
T apiSource<T>(Ref ref, ApiFeature feature, {required T Function() simulated, T Function()? real}) {
  if (!ref.watch(useRealApiProvider(feature))) return simulated();
  if (real == null) {
    debugPrint('apiSource: ${feature.name} has no real repository yet, using the simulated one');
    return simulated();
  }
  return real();
}

// ═══════════════════════════════════════════════════════════
// R5: الـ WebSocket الوحيد ([RealtimeClient])
// ═══════════════════════════════════════════════════════════

/// فتح الـ socket (الاختبارات: fake، ولا مرة الشبكة)
final realtimeConnectorProvider = Provider<RealtimeConnector>((ref) => connectIoWebSocket);

/// مؤقّتات الـ socket (الاختبارات: ساعة وهمية)
final realtimeTimersProvider = Provider<RealtimeTimers>((ref) => const SystemRealtimeTimers());

/// الـ socket الوحيد: موجود بس إذا `realtime` بـ USE_REAL_API **و** في حساب داخل
/// (null غير هيك = ولا تحديث حي، متل R4). حساب تاني / خروج → نسخة جديدة (القديمة
/// بتتسكّر). بالخلفية أو بلا نت بيتسكّر، وبيرجع يتصل لما يرجعوا.
/// 4401 → نفس refresh الـ REST (واحد بنفس الوقت، الزوج الجديد بينحفظ)؛ refresh
/// مرفوض (400/401) → AuthController.endSession متل الـ REST.
final realtimeClientProvider = Provider<RealtimeClient?>((ref) {
  if (!ref.watch(useRealApiProvider(ApiFeature.realtime))) return null;
  if (ref.watch(cacheOwnerProvider).isEmpty) return null;
  final tokens = ref.watch(tokenStoreProvider);
  final client = RealtimeClient(
    url: ref.watch(apiConfigProvider).webSocketUrl,
    connector: ref.watch(realtimeConnectorProvider),
    accessToken: tokens.accessToken,
    refreshTokens: (rejected) => ref.read(apiClientProvider).refreshTokens(rejectedAccessToken: rejected),
    timers: ref.watch(realtimeTimersProvider),
  );
  var foreground = ref.read(appActiveProvider);
  var online = ref.read(networkStatusProvider) != NetworkStatus.offline;
  client.setActive(foreground && online);
  ref.listen<bool>(appActiveProvider, (_, next) {
    foreground = next;
    client.setActive(foreground && online);
  });
  ref.listen<NetworkStatus>(networkStatusProvider, (_, next) {
    online = next != NetworkStatus.offline;
    client.setActive(foreground && online);
  });
  ref.onDispose(client.dispose);
  return client;
});

/// حالة الـ socket للشارة (null = ما في WebSocket)
final realtimeStateProvider = Provider<RealtimeState?>((ref) {
  final client = ref.watch(realtimeClientProvider);
  if (client == null) return null;
  void changed() => ref.invalidateSelf();
  client.state.addListener(changed);
  ref.onDispose(() => client.state.removeListener(changed));
  return client.state.value;
});
