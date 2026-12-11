import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../providers/locale_provider.dart';
import '../data/notification_preferences_repository.dart';
import '../models/app_notification.dart';
import '../models/notification_preferences.dart';

/// R6d: كم بيستنّى الحفظ بعد آخر مفتاح (ضغطات ورا بعض = PUT واحد)
final notificationPrefsDebounceProvider = Provider<Duration>((ref) => const Duration(milliseconds: 600));

/// الحفظ فشل والمفاتيح رجعت (الشاشة بتعرض رسالة وحدة). نسخة جديدة كل مرة.
@immutable
final class NotificationPrefsSaveFailure {
  const NotificationPrefsSaveFailure(this.error);

  final Object error;
}

final notificationPrefsSaveFailureProvider = StateProvider<NotificationPrefsSaveFailure?>((ref) => null);

/// تفضيلات الإشعارات (R6d): الخادم هو المرجع الوحيد.
/// - كل مفتاح بيتطبّق عالشاشة فورًا، والحفظ بعد [notificationPrefsDebounceProvider]
///   بـ PUT واحد للمستند كلو (قراءة - تعديل - كتابة: الحقول المخفية ما بتتغيّر).
/// - PUT واحد بنفس الوقت؛ تغيير وهو شغّال = PUT تاني بعدو بآخر حالة (الأخير بيربح).
/// - فشل = المفاتيح بترجع لآخر نسخة حفظها الخادم + رسالة وحدة
///   ([notificationPrefsSaveFailureProvider])؛ فشل حفظ اللغة لحالها ساكت.
/// - بدون اتصال: ما في تغيير (الشاشة بتعطّل المفاتيح).
class NotificationPreferencesViewModel extends AsyncNotifier<NotificationPreferences> {
  Timer? _timer;
  var _inFlight = false;
  var _dirty = false;
  var _userChange = false;
  var _disposed = false;
  var _generation = 0;
  NotificationPreferences? _confirmed;

  NotificationPreferencesRepository get _repo => ref.read(notificationPreferencesRepositoryProvider);

  /// في حفظ لسّا ما خلص؟ (الاختبارات)
  bool get saving => _inFlight || _timer != null || _dirty;

  @override
  Future<NotificationPreferences> build() async {
    // لكل حساب: حساب تاني = نسخة جديدة من الخادم
    ref.watch(cacheOwnerProvider);
    _disposed = false;
    _generation++;
    ref.onDispose(() {
      _disposed = true;
      _timer?.cancel();
      _timer = null;
    });
    _inFlight = false;
    _dirty = false;
    _userChange = false;
    final doc = await ref.watch(notificationPreferencesRepositoryProvider).read();
    _confirmed = doc;
    return doc;
  }

  bool get _offline => ref.read(networkStatusProvider) == NetworkStatus.offline;

  /// مفتاح نوع × قناة. false = ما تغيّر شي (بدون اتصال، أو لسّا ما انقرت).
  bool setKind(NotificationKind kind, NotificationChannel channel, bool on) {
    final current = state.valueOrNull;
    if (current == null || _offline) return false;
    state = AsyncData(current.withKind(kind, channel, on));
    _userChange = true;
    _schedule();
    return true;
  }

  /// لغة نصوص الإشعارات (`language`)، من لغة التطبيق. الفشل ساكت.
  void setLanguage(String code) {
    final current = state.valueOrNull;
    if (current == null || !NotificationPreferences.languages.contains(code) || current.language == code) return;
    state = AsyncData(current.withLanguage(code));
    _schedule();
  }

  void _schedule() {
    _dirty = true;
    _timer?.cancel();
    _timer = Timer(ref.read(notificationPrefsDebounceProvider), () {
      _timer = null;
      unawaited(_flush());
    });
  }

  Future<void> _flush() async {
    if (_disposed || _inFlight || !_dirty) return;
    final doc = state.valueOrNull;
    if (doc == null) return;
    _dirty = false;
    final user = _userChange;
    _userChange = false;
    // رجع متل المحفوظ (on ثم off): ما في شي ينبعت
    if (doc == _confirmed) return;
    _inFlight = true;
    final generation = _generation;
    bool stale() => _disposed || generation != _generation;
    try {
      final saved = await _repo.write(doc);
      if (stale()) return;
      _confirmed = saved;
      // ما في تغيير جديد: نسخة الخادم (بالحقول يلي هو صحّحها)
      if (!_dirty && _timer == null) state = AsyncData(saved);
    } catch (error) {
      if (stale()) return;
      // المفاتيح بترجع لآخر نسخة حفظها الخادم (حتى التغييرات يلي إجت بالنص)
      final showMessage = user || _userChange;
      _timer?.cancel();
      _timer = null;
      _dirty = false;
      _userChange = false;
      if (_confirmed case final confirmed?) state = AsyncData(confirmed);
      if (showMessage) {
        ref.read(notificationPrefsSaveFailureProvider.notifier).state = NotificationPrefsSaveFailure(error);
      }
    } finally {
      if (!stale()) {
        _inFlight = false;
        if (_dirty && _timer == null) unawaited(_flush());
      }
    }
  }
}

final notificationPreferencesProvider =
    AsyncNotifierProvider<NotificationPreferencesViewModel, NotificationPreferences>(
  NotificationPreferencesViewModel.new,
);

/// `GET /me/notifications/channels` (R6d): بينقرا كل مرة الشاشة بتنفتح
/// (autoDispose)؛ "Check connection" = [NotificationChannelsViewModel.refresh] (طلب واحد).
class NotificationChannelsViewModel extends AutoDisposeAsyncNotifier<NotificationChannels> {
  @override
  Future<NotificationChannels> build() {
    ref.watch(cacheOwnerProvider);
    return ref.watch(notificationPreferencesRepositoryProvider).channels();
  }

  /// طلب واحد. الفشل بيخلّي آخر قيمة وبيوصل للمنادي.
  Future<NotificationChannels> refresh() async {
    final next = await ref.read(notificationPreferencesRepositoryProvider).channels();
    state = AsyncData(next);
    return next;
  }

  /// بعد `DELETE /me/notifications/telegram` (204)
  void telegramUnlinked() {
    final current = state.valueOrNull;
    if (current == null) return;
    state = AsyncData(current.withTelegram(ChannelInfo(enabledOnServer: current.telegram.enabledOnServer, linked: false)));
  }

  /// 409 من طلب الكود: الخادم ما عندو بوت → صف Telegram بيختفي
  void telegramNotConfigured() {
    final current = state.valueOrNull;
    if (current == null) return;
    state = AsyncData(current.withTelegram(ChannelInfo.unavailable));
  }
}

final notificationChannelsProvider =
    AsyncNotifierProvider.autoDispose<NotificationChannelsViewModel, NotificationChannels>(
  NotificationChannelsViewModel.new,
);

/// R6d: لغة نصوص الإشعارات = لغة التطبيق. بيشتغل مع الـ shell (المستخدم داخل):
/// مرة بعد الدخول / فتح التطبيق (إذا لغة الخادم غير)، وكل ما تتغيّر لغة التطبيق.
/// الفشل ساكت (بينعاد بالتشغيل الجاي) وما بيوقف تبديل اللغة أبدًا.
final notificationLanguageSyncProvider = Provider<void>((ref) {
  // حساب تاني = مقارنة من جديد (بعد الدخول)؛ ما في حدا داخل = ولا شي
  if (ref.watch(cacheOwnerProvider).isEmpty) return;
  var disposed = false;
  var running = false;
  var again = false;
  ref.onDispose(() => disposed = true);

  Future<void> once() async {
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) return;
    final language = ref.read(localeProvider).languageCode;
    if (!NotificationPreferences.languages.contains(language)) return;
    try {
      final doc = await ref.read(notificationPreferencesProvider.future);
      if (disposed) return;
      if (doc.language != language) ref.read(notificationPreferencesProvider.notifier).setLanguage(language);
    } catch (_) {
      // ساكت: بالتشغيل الجاي
    }
  }

  Future<void> sync() async {
    if (running) {
      again = true;
      return;
    }
    running = true;
    try {
      do {
        again = false;
        await once();
      } while (again && !disposed);
    } finally {
      running = false;
    }
  }

  ref.listen<String>(localeProvider.select((l) => l.languageCode), (previous, next) {
    if (previous != next) unawaited(sync());
  });
  scheduleMicrotask(() {
    if (!disposed) unawaited(sync());
  });
});
