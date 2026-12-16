import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../models/notification_preferences.dart';

// ═══════════════════════════════════════════════════════════
// R6e: "Send test" - `POST /me/notifications/test {"channel"}`
// ═══════════════════════════════════════════════════════════
//
// العقد (openapi `TestRequest` / `TestResponse`، docs/notifications.md): 201
// `{notification_id, deliveries [{channel, target, status}]}`، status =
// pending | sent | failed | skipped (القناة مطفية عالخادم = `skipped`، مش خطأ).
// telegram بلا ربط → 409؛ ما انعمل الاختبار → 503؛ كلفته 5 من حدّ الطلبات.
// التطبيق بيبعت `telegram` و `email` بس (Push مخفي لحد R10).

/// telegram مش مربوط (409)
final class NotificationTestNotLinkedException implements Exception {
  const NotificationTestNotLinkedException();
}

/// شو صار بالقناة حسب الخادم
enum NotificationTestDelivery {
  /// انبعت أو بالطريق (pending / sent)
  queued,

  /// القناة مطفية عالخادم (`skipped`)
  skipped,

  /// الإرسال فشل (`failed`)
  failed,
}

abstract interface class NotificationTestRepository {
  Future<NotificationTestDelivery> send(NotificationChannel channel);
}

/// `TestResponse` → نتيجة وحدة: أي توصيل بالطريق = queued؛ وإلا failed إذا في
/// فاشل؛ وإلا skipped. ما في توصيلات (in_app) = queued.
NotificationTestDelivery notificationTestDeliveryFromJson(Object? raw) {
  final json = Json.from(raw);
  if (json == null) throw const FormatException('notifications/test: not an object');
  final statuses = [for (final d in json.objects('deliveries')) d.string('status')?.trim().toLowerCase()];
  if (statuses.isEmpty || statuses.any((s) => s == 'pending' || s == 'sent')) return NotificationTestDelivery.queued;
  if (statuses.contains('failed')) return NotificationTestDelivery.failed;
  if (statuses.contains('skipped')) return NotificationTestDelivery.skipped;
  return NotificationTestDelivery.queued;
}

final class ApiNotificationTestRepository implements NotificationTestRepository {
  const ApiNotificationTestRepository(this._client);

  static const path = '/me/notifications/test';

  final ApiClient _client;

  @override
  Future<NotificationTestDelivery> send(NotificationChannel channel) async {
    try {
      return await _client.post(path, body: {'channel': channel.apiName}, decode: notificationTestDeliveryFromJson);
    } on ApiException catch (e) {
      if (e.kind == ApiErrorKind.conflict && channel == NotificationChannel.telegram) {
        throw const NotificationTestNotLinkedException();
      }
      rethrow;
    }
  }
}

final notificationTestRepositoryProvider = Provider<NotificationTestRepository>(
  (ref) => ApiNotificationTestRepository(ref.watch(apiClientProvider)),
);
