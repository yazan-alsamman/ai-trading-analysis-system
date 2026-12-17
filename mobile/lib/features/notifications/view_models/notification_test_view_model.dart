import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_exception.dart';
import '../data/notification_test_repository.dart';
import '../models/notification_preferences.dart';
import 'notification_preferences_view_model.dart';
import 'push_messages.dart';

/// بعد أي إرسال: كل أزرار "Send test" معطّلة هالمدة (الطلب كلفته 5 من الحدّ)
const kNotificationTestCooldown = Duration(seconds: 30);

/// نتيجة "Send test" (الشاشة بتحوّلها لرسالة وحدة EN + AR)
sealed class NotificationTestOutcome {
  const NotificationTestOutcome();
}

/// انبعت (أو بالطريق): "Test sent. Check Telegram / your email."
final class NotificationTestSent extends NotificationTestOutcome {
  const NotificationTestSent(this.channel);

  final NotificationChannel channel;
}

/// telegram 409: "Link Telegram first."
final class NotificationTestNotLinked extends NotificationTestOutcome {
  const NotificationTestNotLinked();
}

/// القناة مطفية عالخادم (`skipped`) أو الخادم ما قدر يعمل الاختبار (503)
final class NotificationTestUnavailable extends NotificationTestOutcome {
  const NotificationTestUnavailable();
}

/// بدون اتصال: ما انبعت شي (وما في انتظار 30 ثانية)
final class NotificationTestOffline extends NotificationTestOutcome {
  const NotificationTestOffline();
}

/// غير هيك (429 مع وقت الانتظار، فشل التوصيل، ...): [error] للرسالة
final class NotificationTestFailed extends NotificationTestOutcome {
  const NotificationTestFailed([this.error]);

  final Object? error;
}

@immutable
final class NotificationTestState {
  const NotificationTestState({this.sending, this.coolingDown = false});

  /// القناة يلي طلبها شغّال هلق
  final NotificationChannel? sending;

  /// 30 ثانية بعد آخر إرسال
  final bool coolingDown;

  bool get canSend => sending == null && !coolingDown;
}

/// "Send test" (R6e): طلب واحد بنفس الوقت، وبعد كل إرسال وصل للخادم كل الأزرار
/// بتستنّى [kNotificationTestCooldown]. لكل حساب (حساب تاني = من جديد).
class NotificationTestController extends Notifier<NotificationTestState> {
  Timer? _cooldown;

  @override
  NotificationTestState build() {
    ref.watch(cacheOwnerProvider);
    ref.onDispose(() => _cooldown?.cancel());
    _cooldown?.cancel();
    _cooldown = null;
    return const NotificationTestState();
  }

  Future<NotificationTestOutcome?> send(NotificationChannel channel) async {
    if (!state.canSend) return null;
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) return const NotificationTestOffline();
    state = NotificationTestState(sending: channel);
    NotificationTestOutcome outcome;
    var reachedServer = true;
    try {
      final delivery = await ref.read(notificationTestRepositoryProvider).send(channel);
      outcome = switch (delivery) {
        NotificationTestDelivery.queued => NotificationTestSent(channel),
        NotificationTestDelivery.skipped => const NotificationTestUnavailable(),
        NotificationTestDelivery.failed => const NotificationTestFailed(),
      };
    } on NotificationTestNotLinkedException {
      outcome = const NotificationTestNotLinked();
      // حالة الربط عالشاشة قديمة: قراية وحدة للقنوات
      unawaited(ref.read(notificationChannelsProvider.notifier).refresh().then<void>((_) {}, onError: (Object _) {}));
    } on ApiException catch (e) {
      reachedServer = !e.isOffline;
      outcome = switch (e) {
        _ when e.isOffline => const NotificationTestOffline(),
        ApiException(kind: ApiErrorKind.server, statusCode: 503) => const NotificationTestUnavailable(),
        _ => NotificationTestFailed(e),
      };
    } catch (e) {
      outcome = NotificationTestFailed(e);
    }
    _startCooldown(reachedServer);
    // R10a: الـ Push التجريبي وصل والشاشة مفتوحة = تأكيد بالتطبيق (الواجهة ما بتعرض إشعار نظام)
    if (outcome is NotificationTestSent && channel == NotificationChannel.push && ref.exists(pushForegroundProvider)) {
      ref.read(pushForegroundProvider.notifier).expectTestPush();
    }
    return outcome;
  }

  void _startCooldown(bool start) {
    _cooldown?.cancel();
    if (!start) {
      _cooldown = null;
      state = const NotificationTestState();
      return;
    }
    state = const NotificationTestState(coolingDown: true);
    _cooldown = Timer(kNotificationTestCooldown, () {
      _cooldown = null;
      state = const NotificationTestState();
    });
  }
}

final notificationTestProvider =
    NotifierProvider<NotificationTestController, NotificationTestState>(NotificationTestController.new);
