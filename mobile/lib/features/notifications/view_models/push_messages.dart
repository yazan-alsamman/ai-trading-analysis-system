import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_providers.dart';
import '../../../core/network/realtime_client.dart';
import '../../../core/storage/preferences_provider.dart';
import '../../auth/auth_state.dart';
import '../data/notifications_repository.dart';
import '../data/push_platform.dart';
import '../models/push_message.dart';
import 'notifications_view_model.dart';
import 'push_permission_view_model.dart';

// ═══════════════════════════════════════════════════════════
// R10a: رسائل Push: الضغطة، الواجهة، الخروج
// ═══════════════════════════════════════════════════════════
//
// - ضغطة إشعار (من الخلفية `onMessageOpenedApp` أو التطبيق المسكّر
//   `getInitialMessage`) → [pushTapProvider] بيحفظ الهدف، والـ shell (المستخدم
//   داخل) بيفتحو مرة وحدة: نفس شاشة ضغطة الصف بالصندوق. طالع = ما في شي.
// - رسالة والتطبيق بالواجهة: النظام ما بيعرضها؛ كل إشعار محفوظ بيوصل عالـ
//   WebSocket (R6d، الصندوق + الجرس) فما في إشعار تاني. بس النوع يلي ما بيوصل
//   عالـ socket (الـ digest) بيطلع رسالة داخل التطبيق مرة وحدة (حسب المعرّف).

/// معرّفات الإشعارات يلي وصلت عالـ WebSocket (R6d) - الـ Push بيشيك عليها
final liveNotificationIdsProvider = Provider<RecentIds>((ref) {
  ref.watch(cacheOwnerProvider);
  return RecentIds();
});

// ── الضغطة ───────────────────────────────────────────────────

/// ضغطة إشعار بانتظار الـ shell: الهدف + معرّف الإشعار (للـ "مقروء")
@immutable
final class PendingPushTap {
  const PendingPushTap(this.target, {this.notificationId});

  final NotificationTarget target;
  final String? notificationId;
}

/// عايش مع التطبيق (`TradingApp`). بيسمع الضغطات من أول الإقلاع (قبل ما تنقرأ
/// الجلسة)؛ طالع (بعد ما انقرت الجلسة) = الضغطة بتنرمى.
class PushTapController extends Notifier<PendingPushTap?> {
  final _seen = RecentIds(50);

  @override
  PendingPushTap? build() {
    final platform = ref.watch(pushPlatformProvider);
    final sub = platform.onMessageOpenedApp.listen(accept);
    ref.onDispose(sub.cancel);
    unawaited(platform.initialMessage().then((m) {
      if (m != null) accept(m);
    }));
    // طلع من الحساب: ولا ضغطة قديمة بتفتح لحساب تاني
    ref.listen<String>(cacheOwnerProvider, (previous, next) {
      if (next.isEmpty && (previous?.isNotEmpty ?? false)) state = null;
    });
    return null;
  }

  void accept(PushMessage message) {
    // نفس الإشعار مرتين (initial + opened) = مرة
    if (message.dedupeKey case final key? when !_seen.add(key)) return;
    if (ref.read(sessionRestoredProvider) && ref.read(cacheOwnerProvider).isEmpty) return;
    state = PendingPushTap(pushTarget(message), notificationId: message.notificationId);
  }

  /// الـ shell بياخدها (مرة وحدة)
  PendingPushTap? take() {
    final tap = state;
    state = null;
    return tap;
  }

  /// "مقروء" عالخادم (متل ضغطة الصف)؛ الفشل ما بيهم. الصف محمّل بالصندوق =
  /// عن طريقو (الجرس بيتحدّث)؛ غير هيك الطلب مباشرة، بعدين عدد غير المقروء.
  void markRead(String id) {
    final loaded = ref.exists(notificationsViewModelProvider);
    final vm = loaded ? ref.read(notificationsViewModelProvider.notifier) : null;
    final inList = loaded && (ref.read(notificationsViewModelProvider).valueOrNull?.any((n) => n.id == id) ?? false);
    if (vm != null && inList) {
      vm.setRead(id, read: true).ignore();
      return;
    }
    ref.read(notificationsRepositoryProvider).setRead(id, read: true).then((_) => vm?.refreshUnreadCount()).ignore();
  }
}

final pushTapProvider = NotifierProvider<PushTapController, PendingPushTap?>(PushTapController.new);

// ── الواجهة ──────────────────────────────────────────────────

/// رسالة داخل التطبيق من Push (مرة وحدة)
sealed class PushInAppMessage {
  const PushInAppMessage();
}

/// نوع ما بيوصل عالـ WebSocket (digest): العنوان + "Open"
final class PushNotice extends PushInAppMessage {
  const PushNotice({required this.title, this.body, required this.target});

  final String title;
  final String? body;
  final NotificationTarget target;
}

/// Push تجريبي ("Send test" للـ Push) وصل وهالشاشة مفتوحة: تأكيد إنو الهاتف استلم
final class PushTestArrived extends PushInAppMessage {
  const PushTestArrived();
}

/// كم بنستنّى الـ Push التجريبي بعد "Send test"
const kPushTestWindow = Duration(minutes: 2);

/// الرسائل والتطبيق بالواجهة (حي مع الـ shell، المستخدم داخل)
class PushForegroundController extends Notifier<PushInAppMessage?> {
  final _handled = RecentIds();
  DateTime? _testSentAt;

  @override
  PushInAppMessage? build() {
    ref.watch(cacheOwnerProvider);
    final sub = ref.watch(pushPlatformProvider).onForegroundMessage.listen(handle);
    ref.onDispose(sub.cancel);
    return null;
  }

  /// "Send test" للـ Push انبعت: أول Push نظام بالدقيقتين الجايين = تأكيد
  void expectTestPush([DateTime? now]) => _testSentAt = now ?? DateTime.now();

  void handle(PushMessage message, {DateTime? now}) {
    final key = message.dedupeKey;
    if (key != null && !_handled.add(key)) return;
    final sentAt = _testSentAt;
    if (sentAt != null &&
        message.type == 'system' &&
        (now ?? DateTime.now()).difference(sentAt) <= kPushTestWindow) {
      _testSentAt = null;
      state = const PushTestArrived();
      return;
    }
    if (message.pushOnly) {
      final title = message.title?.trim();
      if (title == null || title.isEmpty) return;
      state = PushNotice(title: title, body: message.body, target: pushTarget(message));
      return;
    }
    // إشعار محفوظ: الـ WebSocket بيجيبو (الصندوق + الجرس). إذا ما وصل والـ socket
    // مش متصل هلق: عدد غير المقروء مرة (الجرس صح)، ولا إشعار تاني.
    if (ref.read(liveNotificationIdsProvider).contains(message.notificationId)) return;
    final client = ref.read(realtimeClientProvider);
    if (client != null && client.state.value == RealtimeState.connected) return;
    if (ref.exists(notificationsViewModelProvider)) {
      unawaited(ref.read(notificationsViewModelProvider.notifier).refreshUnreadCount());
    }
  }

  /// الشاشة عرضت الرسالة
  void shown() => state = null;
}

final pushForegroundProvider =
    NotifierProvider<PushForegroundController, PushInAppMessage?>(PushForegroundController.new);

// ── الخروج ───────────────────────────────────────────────────

/// عايش مع التطبيق (`TradingApp`). أي طلعة (تسجيل خروج، أو الجلسة خلصت والخادم
/// ما عاد يقبل الـ token فما منقدر نحذف الجهاز): الـ token بيبطل
/// (`deleteToken`)، فالحساب القديم ما عاد يوصلو شي على هالجهاز؛ الدخول الجاي
/// بياخد token جديد ويسجّلو. `id` الجهاز المحفوظ بينمسح.
final pushSignOutGuardProvider = Provider<void>((ref) {
  ref.listen<String>(cacheOwnerProvider, (previous, next) {
    if (next.isNotEmpty || previous == null || previous.isEmpty) return;
    try {
      final prefs = ref.read(sharedPreferencesProvider);
      unawaited(prefs.remove(PushRegistrationController.deviceIdKey));
      unawaited(prefs.remove(PushRegistrationController.deviceOwnerKey));
    } on Object {
      // container بلا تخزين (اختبارات)
    }
    unawaited(ref.read(pushPlatformProvider).deleteToken());
  });
});
