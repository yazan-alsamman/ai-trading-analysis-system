import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../../core/storage/preferences_provider.dart';
import 'push_platform.dart';

/// إذن الإشعارات بالهاتف (R10a):
/// - [notAsked]: مش مسموح ولسّا ما سألنا (Android 13+ قبل أول سؤال)
/// - [granted]: مسموح (Android 9 مثلًا: مسموح من الأول، ما في سؤال)
/// - [denied]: مش مسموح بعد ما سألنا، أو مطفي من إعدادات الهاتف: ما منلحّ،
///   سطر واحد + "Open settings" بتفضيلات الإشعارات
/// - [unavailable]: Push مش شغّال على هالبناء (ما في Firebase)
enum PushPermission { notAsked, granted, denied, unavailable }

/// الإذن من النظام - واجهة حتى الاختبارات ما تلمس المنصة
abstract interface class NotificationPermissionService {
  Future<PushPermission> status();

  /// سؤال النظام (مرة)؛ بيرجّع الحالة الجديدة
  Future<PushPermission> request();

  /// إعدادات إشعارات التطبيق بالهاتف
  Future<bool> openSettings();
}

/// فوق [PushPlatform]. النظام ما بيفرّق "ما انسأل" عن "انرفض"، فمنحفظ إنّا
/// سألنا ([askedKey]).
final class PlatformNotificationPermissionService implements NotificationPermissionService {
  const PlatformNotificationPermissionService(this._platform, this._prefs);

  static const askedKey = 'push_permission_asked';

  final PushPlatform _platform;
  final SharedPreferences _prefs;

  @override
  Future<PushPermission> status() async {
    if (!_platform.available) return PushPermission.unavailable;
    if (await _platform.notificationsAllowed()) return PushPermission.granted;
    return _prefs.getBool(askedKey) == true ? PushPermission.denied : PushPermission.notAsked;
  }

  @override
  Future<PushPermission> request() async {
    if (!_platform.available) return PushPermission.unavailable;
    await _prefs.setBool(askedKey, true);
    return await _platform.requestPermission() ? PushPermission.granted : PushPermission.denied;
  }

  @override
  Future<bool> openSettings() => _platform.openNotificationSettings();
}

final notificationPermissionServiceProvider = Provider<NotificationPermissionService>(
  (ref) => PlatformNotificationPermissionService(ref.watch(pushPlatformProvider), ref.watch(sharedPreferencesProvider)),
);
