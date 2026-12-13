import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../models/push_message.dart';

/// R10a: كل شي بيلمس المنصة للـ Push (FCM + إذن الإشعارات + قناة Android) ورا
/// واجهة وحدة، فالاختبارات بتستعمل نسخة وهمية وما في Firebase حقيقي ولا شبكة.
/// التنفيذ الحقيقي `FirebasePushPlatform` (firebase_push_platform.dart)، بينحط
/// بـ main.dart بس إذا `Firebase.initializeApp` نجح.
abstract interface class PushPlatform {
  /// Firebase جاهز؟ لأ = ولا تسجيل ولا سؤال إذن (Push مش شغّال على هالبناء)
  bool get available;

  /// token الجهاز (null = مش متاح هلق). ما بينكتب باللوغ أبدًا.
  Future<String?> token();

  /// FCM بدّل الـ token
  Stream<String> get onTokenRefresh;

  /// رسالة وصلت والتطبيق بالواجهة (النظام ما بيعرضها)
  Stream<PushMessage> get onForegroundMessage;

  /// المستخدم ضغط إشعار والتطبيق بالخلفية
  Stream<PushMessage> get onMessageOpenedApp;

  /// الإشعار يلي فتح التطبيق من مسكّر (مرة وحدة)
  Future<PushMessage?> initialMessage();

  /// بيبطّل الـ token (تسجيل الخروج: الحساب القديم ما عاد يوصلو شي على هالجهاز)
  Future<void> deleteToken();

  /// الإشعارات مسموحة لهالتطبيق على الهاتف؟
  Future<bool> notificationsAllowed();

  /// سؤال النظام (Android 13+ `POST_NOTIFICATIONS`؛ أقدم = بيرجّع الحالة بلا سؤال)
  Future<bool> requestPermission();

  /// إعدادات إشعارات التطبيق بالهاتف
  Future<bool> openNotificationSettings();

  /// قناة Android [kPushChannelId] بصوت (إعادة الإنشاء بتحدّث الاسم بس)
  Future<void> ensureChannel({required String name, required String description});
}

/// بلا Firebase (الاختبارات، بناء بلا google-services): ولا شي بيصير
final class DisabledPushPlatform implements PushPlatform {
  const DisabledPushPlatform();

  @override
  bool get available => false;

  @override
  Future<String?> token() async => null;

  @override
  Stream<String> get onTokenRefresh => const Stream.empty();

  @override
  Stream<PushMessage> get onForegroundMessage => const Stream.empty();

  @override
  Stream<PushMessage> get onMessageOpenedApp => const Stream.empty();

  @override
  Future<PushMessage?> initialMessage() async => null;

  @override
  Future<void> deleteToken() async {}

  @override
  Future<bool> notificationsAllowed() async => false;

  @override
  Future<bool> requestPermission() async => false;

  @override
  Future<bool> openNotificationSettings() async => false;

  @override
  Future<void> ensureChannel({required String name, required String description}) async {}
}

/// main.dart بيبدّلها بـ `FirebasePushPlatform` إذا Firebase اشتغل
final pushPlatformProvider = Provider<PushPlatform>((ref) => const DisabledPushPlatform());
