import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_client.dart';
import '../../../core/network/api_providers.dart';
import '../models/notification_preferences.dart';

// ═══════════════════════════════════════════════════════════
// R6d: تفضيلات الإشعارات والقنوات - الخادم بس (ما في تخزين محلي)
// ═══════════════════════════════════════════════════════════
//
//   GET /me/notification-preferences   (بينعمل بالافتراضي أول قراءة)
//   PUT /me/notification-preferences   المستند كلو (حقل ناقص = الافتراضي)
//   GET /me/notifications/channels     شو بتقدر كل قناة (مضبوطة، مربوطة، العنوان)
// متل الأخبار والمنشورات والخبراء: حقيقي دايمًا (`notificationPreferences`
// بـ USE_REAL_API ما عاد بينقرا).

abstract interface class NotificationPreferencesRepository {
  Future<NotificationPreferences> read();

  /// بيرجّع المستند كما حفظه الخادم
  Future<NotificationPreferences> write(NotificationPreferences preferences);

  Future<NotificationChannels> channels();
}

class ApiNotificationPreferencesRepository implements NotificationPreferencesRepository {
  const ApiNotificationPreferencesRepository(this._client);

  static const path = '/me/notification-preferences';
  static const channelsPath = '/me/notifications/channels';

  final ApiClient _client;

  @override
  Future<NotificationPreferences> read() => _client.get(path, decode: NotificationPreferences.fromJson);

  @override
  Future<NotificationPreferences> write(NotificationPreferences preferences) =>
      _client.put(path, body: preferences.toPutBody(), decode: NotificationPreferences.fromJson);

  @override
  Future<NotificationChannels> channels() => _client.get(channelsPath, decode: NotificationChannels.fromJson);
}

final notificationPreferencesRepositoryProvider = Provider<NotificationPreferencesRepository>(
  (ref) => ApiNotificationPreferencesRepository(ref.watch(apiClientProvider)),
);
