import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_providers.dart';
import '../../../core/network/realtime_client.dart';
import '../../alerts/view_models/alerts_view_model.dart';
import '../../signals/data/ai_setups_repository.dart';
import '../../signals/view_models/ai_setups_view_model.dart';
import '../data/notifications_repository.dart';
import 'notifications_view_model.dart';
import 'push_messages.dart';

// ═══════════════════════════════════════════════════════════
// R6d: الإشعارات الحية (docs/websocket.md، docs/notifications.md § WebSocket)
// ═══════════════════════════════════════════════════════════
//
// topic المستخدم تلقائي (بلا subscribe): `notification` لكل إشعار انحفظ، و
// `price_alert` لتنبيه سعر اشتغل. هالمستمع عايش مع الـ shell (المستخدم داخل)،
// فالـ socket مفتوح طول ما المستخدم داخل والتطبيق بالواجهة ومع نت (نفس الـ
// reconnect / backoff / 4401). ما في polling أبدًا.
// - `notification`: الصندوق محمّل = الصف فوق مرة وحدة (حسب الـ id) + الجرس.
// - `price_alert`: قائمة التنبيهات من جديد (إذا محمّلة).
// - إعادة اتصال (`realtime_resubscribed`): عدد غير المقروء مرة وحدة.

final notificationsLiveProvider = Provider<void>((ref) {
  final client = ref.watch(realtimeClientProvider);
  if (client == null) return;
  final subscription = client.topic(RealtimeTopic.user).listen((frame) => _onUserFrame(ref, frame));
  ref.onDispose(subscription.cancel);
});

void _onUserFrame(Ref ref, Map<String, Object?> frame) {
  switch (frame['type']) {
    case 'notification':
      final json = Json.from(frame['notification']);
      // R7a: إشعار `ai_setup` (المتابِع: ARMED) → الـ setup الحالي (Signals، الرسم،
      // Home) مرة وحدة (dedupe بـ setup_id + الحالة)، إذا الحالة محمّلة / عم تتحمّل
      if (json != null && ref.exists(aiSetupsStoreProvider)) {
        if (aiSetupFromNotification(json) case final setup?) {
          ref.read(aiSetupsStoreProvider.notifier).applyLive(setup);
        }
      }
      final notification = json == null ? null : NotificationDto(json).toDomain();
      // R10a: Push نفس الإشعار والتطبيق بالواجهة = ولا إشعار تاني
      if (notification != null) ref.read(liveNotificationIdsProvider).add(notification.id);
      if (notification == null || !ref.exists(notificationsViewModelProvider)) return;
      ref.read(notificationsViewModelProvider.notifier).insertLive(notification);
    case 'price_alert':
      final alertId = frame['alert_id'];
      if (alertId is! String || alertId.isEmpty || !ref.exists(alertsViewModelProvider)) return;
      unawaited(ref.read(alertsViewModelProvider.notifier).refreshFired(alertId));
    case kRealtimeResubscribed:
      if (!ref.exists(notificationsViewModelProvider)) return;
      unawaited(ref.read(notificationsViewModelProvider.notifier).refreshUnreadCount());
  }
}
