import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';

// ═══════════════════════════════════════════════════════════
// R10a: تسجيل الجهاز للـ Push (docs/notifications.md § Push، openapi
// `DeviceCreate` / `DeviceRead`, origin/main d1b558f)
// ═══════════════════════════════════════════════════════════
//
// `POST /me/devices` body بالضبط `{token, platform, app_version, locale}`
// (`additionalProperties: false`): 201 أول مرة، 200 لـ token معروف (بيتحدّث،
// وإذا كان لحساب تاني بينتقل لهالحساب). الجواب `DeviceRead` = `{id, platform,
// token_suffix, app_version, locale, last_seen_at, created_at}` (ما فيه الـ token).
// `DELETE /me/devices/{id}` عند تسجيل الخروج: 204 (404 = مش موجود، منعتبرو انحذف).

/// body طلب التسجيل (الاختبارات بتفحصو حرفيًا)
@immutable
final class PushDeviceRegistration {
  const PushDeviceRegistration({
    required this.token,
    required this.platform,
    required this.appVersion,
    required this.locale,
  });

  final String token;

  /// `android` | `ios` | `web`
  final String platform;
  final String appVersion;

  /// لغة التطبيق (`ar` | `en`)
  final String locale;

  Map<String, Object?> toJson() => {
        'token': token,
        'platform': platform,
        'app_version': appVersion,
        'locale': locale,
      };

  @override
  bool operator ==(Object other) =>
      other is PushDeviceRegistration &&
      other.token == token &&
      other.platform == platform &&
      other.appVersion == appVersion &&
      other.locale == locale;

  @override
  int get hashCode => Object.hash(token, platform, appVersion, locale);

  // الـ token ما بيطلع بأي نص (لوغ، رسالة خطأ)
  @override
  String toString() => 'PushDeviceRegistration($platform, $appVersion, $locale)';
}

abstract interface class PushDeviceRepository {
  /// بيرجّع `id` الجهاز عالخادم (للحذف عند الخروج)
  Future<String> register(PushDeviceRegistration registration);

  /// 404 = منيح (مش موجود أصلًا)
  Future<void> unregister(String deviceId);
}

/// `DeviceRead` → `id` (بلا id = جواب غلط)
String pushDeviceIdFromJson(Object? raw) {
  final id = Json.from(raw)?.string('id')?.trim();
  if (id == null || id.isEmpty) throw const FormatException('me/devices: no id');
  return id;
}

final class ApiPushDeviceRepository implements PushDeviceRepository {
  const ApiPushDeviceRepository(this._client);

  static const path = '/me/devices';

  final ApiClient _client;

  @override
  Future<String> register(PushDeviceRegistration registration) =>
      _client.post(path, body: registration.toJson(), decode: pushDeviceIdFromJson);

  @override
  Future<void> unregister(String deviceId) async {
    try {
      await _client.delete('$path/${Uri.encodeComponent(deviceId)}', decode: (_) {});
    } on ApiException catch (e) {
      if (e.kind != ApiErrorKind.notFound) rethrow;
    }
  }
}

final pushDeviceRepositoryProvider = Provider<PushDeviceRepository>(
  (ref) => ApiPushDeviceRepository(ref.watch(apiClientProvider)),
);
