import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/app_info.dart';
import '../../../core/data/app_lifecycle.dart';
import '../../../core/data/network_status.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/storage/preferences_provider.dart';
import '../../../providers/locale_provider.dart';
import '../data/notification_permission_service.dart';
import '../data/push_device_repository.dart';
import '../data/push_platform.dart';

// ═══════════════════════════════════════════════════════════
// R10a: إذن الإشعارات + تسجيل الجهاز (FCM)
// ═══════════════════════════════════════════════════════════

/// إذن الإشعارات. بيرجع يقرأ لما التطبيق يرجع للواجهة (المستخدم ممكن غيّرو من
/// إعدادات الهاتف).
class PushPermissionViewModel extends AsyncNotifier<PushPermission> {
  /// "Why we ask" انعرض مرة (بعد الدخول)؛ ما منرجع نسأل لحالنا أبدًا
  static const promptDoneKey = 'push_prompt_done';

  var _busy = false;

  NotificationPermissionService get _service => ref.read(notificationPermissionServiceProvider);

  @override
  Future<PushPermission> build() {
    ref.listen<bool>(appActiveProvider, (previous, active) {
      if (previous == false && active) unawaited(reload());
    });
    return ref.watch(notificationPermissionServiceProvider).status();
  }

  Future<void> reload() async {
    final next = await AsyncValue.guard(_service.status);
    if (next.hasValue && next.value != state.valueOrNull) state = next;
  }

  /// بعد الدخول، مرة وحدة عالجهاز: إذا لسّا ما انسأل → [explain] ("Why we ask")
  /// → Continue = سؤال النظام. Not now / مسموح أصلًا / مرفوض = ولا شي، وما منرجع
  /// نسأل لحالنا (من التفضيلات بس). null = ما انعرض شي.
  Future<PushPermission?> askAfterSignIn({required Future<bool> Function() explain}) async {
    final prefs = ref.read(sharedPreferencesProvider);
    if (_busy || prefs.getBool(promptDoneKey) == true) return null;
    final permission = state.valueOrNull ?? await future;
    if (permission == PushPermission.unavailable) return null;
    await prefs.setBool(promptDoneKey, true);
    if (permission != PushPermission.notAsked) return null;
    return _ask(explain);
  }

  /// من صف Push بالتفضيلات ("Allow"): نفس الشرح أول، بعدين النظام. مرفوض =
  /// ما في سؤال (زر "Open settings" بدالو). ضغطة مكرّرة = null.
  Future<PushPermission?> allow({required Future<bool> Function() explain}) async {
    final permission = state.valueOrNull ?? await future;
    if (permission != PushPermission.notAsked) return null;
    return _ask(explain);
  }

  Future<PushPermission?> _ask(Future<bool> Function() explain) async {
    if (_busy) return null;
    _busy = true;
    try {
      if (!await explain()) return state.valueOrNull;
      final next = await _service.request();
      state = AsyncData(next);
      return next;
    } finally {
      _busy = false;
    }
  }

  Future<bool> openSettings() => _service.openSettings();
}

final pushPermissionProvider =
    AsyncNotifierProvider<PushPermissionViewModel, PushPermission>(PushPermissionViewModel.new);

// ── تسجيل الجهاز ─────────────────────────────────────────────

enum PushRegistration {
  /// ما في حدا داخل، أو الإشعارات مش مسموحة، أو ما في Firebase: ولا محاولة
  off,

  /// بانتظار اتصال (أو فشل): محاولة وحدة لما يرجع الاتصال
  pending,

  /// انبعت بهالتشغيل
  registered,
}

/// `android` | `ios` (العقد بيقبل `web` كمان؛ التطبيق ما بيشتغل عالويب)
String pushPlatformName() => defaultTargetPlatform == TargetPlatform.iOS ? 'ios' : 'android';

/// بيسجّل الجهاز (`POST /me/devices`) بعد الدخول، وبكل تشغيل والمستخدم داخل،
/// ولما FCM يبدّل الـ token (ولما تتغيّر لغة التطبيق: `locale` بالـ body). بس لما
/// الإشعارات مسموحة. بدون اتصال: ولا طلب، محاولة وحدة لما يرجع (قاعدة R7c3).
/// الـ token ما بينكتب ولا بينحفظ (بس `id` الجهاز، للحذف عند الخروج).
class PushRegistrationController extends Notifier<PushRegistration> {
  static const deviceIdKey = 'push_device_id';
  static const deviceOwnerKey = 'push_device_owner';

  /// شو انبعت بهالتشغيل (حساب + token + لغة)؛ بالذاكرة بس، فكل تشغيل بيبعت
  String? _sentKey;
  var _running = false;
  var _again = false;

  @override
  PushRegistration build() {
    final owner = ref.watch(cacheOwnerProvider);
    _sentKey = null;
    if (owner.isEmpty) return PushRegistration.off;
    final platform = ref.watch(pushPlatformProvider);
    ref.listen<AsyncValue<PushPermission>>(pushPermissionProvider, (_, __) => unawaited(sync()));
    ref.listen(localeProvider, (_, __) => unawaited(sync()));
    ref.listen<NetworkStatus>(networkStatusProvider, (previous, next) {
      if (next == NetworkStatus.online && previous != next && state == PushRegistration.pending) unawaited(sync());
    });
    final refresh = platform.onTokenRefresh.listen((_) => unawaited(sync()));
    ref.onDispose(refresh.cancel);
    scheduleMicrotask(() => unawaited(sync()));
    return PushRegistration.off;
  }

  /// فحص واحد بنفس الوقت؛ تغيير بالنص بيعيد الفحص بعدو
  Future<void> sync() async {
    if (_running) {
      _again = true;
      return;
    }
    _running = true;
    try {
      do {
        _again = false;
        await _syncOnce();
      } while (_again);
    } finally {
      _running = false;
    }
  }

  Future<void> _syncOnce() async {
    final owner = ref.read(cacheOwnerProvider);
    final platform = ref.read(pushPlatformProvider);
    if (owner.isEmpty || !platform.available) {
      state = PushRegistration.off;
      return;
    }
    // القيمة الحالية أول (الـ listener بيوصل قبل ما يتحدّث `.future`)
    final permission = ref.read(pushPermissionProvider).valueOrNull ??
        await ref.read(pushPermissionProvider.future).catchError((Object _) => PushPermission.denied);
    if (permission != PushPermission.granted) {
      state = PushRegistration.off;
      return;
    }
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
      state = PushRegistration.pending;
      return;
    }
    final token = await platform.token();
    if (token == null || token.isEmpty) {
      // FCM ما عطى token (بلا نت حقيقي مثلًا): محاولة لما يرجع الاتصال
      state = PushRegistration.pending;
      return;
    }
    final registration = PushDeviceRegistration(
      token: token,
      platform: pushPlatformName(),
      appVersion: AppInfo.version,
      locale: ref.read(localeProvider).languageCode,
    );
    final key = '$owner|${registration.hashCode}';
    if (_sentKey == key) {
      state = PushRegistration.registered;
      return;
    }
    try {
      final id = await ref.read(pushDeviceRepositoryProvider).register(registration);
      // الحساب تغيّر بالنص: الـ build الجديد بيعيد
      if (ref.read(cacheOwnerProvider) != owner) return;
      final prefs = ref.read(sharedPreferencesProvider);
      await prefs.setString(deviceIdKey, id);
      await prefs.setString(deviceOwnerKey, owner);
      _sentKey = key;
      state = PushRegistration.registered;
    } on ApiException catch (e) {
      // النوع بس (ولا token ولا URL)
      debugPrint('Push: device registration failed (${e.kind.name})');
      state = PushRegistration.pending;
    } catch (e) {
      debugPrint('Push: device registration failed (${e.runtimeType})');
      state = PushRegistration.pending;
    }
  }

  /// تسجيل الخروج (قبل ما تنمسح الـ tokens): `DELETE /me/devices/{id}` إذا في
  /// اتصال، مهلة قصيرة، الفشل ما بيوقف الخروج. بعدها (أي طلعة) [pushSignOutGuardProvider]
  /// بيبطّل الـ token.
  Future<void> unregister() async {
    final prefs = ref.read(sharedPreferencesProvider);
    final owner = ref.read(cacheOwnerProvider);
    final id = prefs.getString(deviceIdKey);
    if (id == null || prefs.getString(deviceOwnerKey) != owner) return;
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) return;
    try {
      await ref.read(pushDeviceRepositoryProvider).unregister(id).timeout(const Duration(seconds: 5));
      await prefs.remove(deviceIdKey);
      await prefs.remove(deviceOwnerKey);
    } catch (e) {
      debugPrint('Push: device unregister failed (${e.runtimeType})');
    }
  }
}

final pushRegistrationProvider =
    NotifierProvider<PushRegistrationController, PushRegistration>(PushRegistrationController.new);
