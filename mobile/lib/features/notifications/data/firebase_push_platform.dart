import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';

import '../models/push_message.dart';
import 'push_platform.dart';

/// R10a: التنفيذ الحقيقي (firebase_messaging + flutter_local_notifications للقناة
/// وفتح الإعدادات). الأخطاء بتنكتب بنوعها بس (ممكن يكون فيها token).
///
/// firebase_messaging 17 علّم `getToken` / `onTokenRefresh` / `deleteToken`
/// deprecated لصالح `register()` / `onRegistered` (بيعطوا Firebase Installation ID،
/// مش registration token). عقد الخادم (docs/notifications.md) بيبعت عالـ
/// registration token (`message.token`) وبيطلب `onTokenRefresh`، فباقيين عليهن
/// لحد ما الخادم يدعم FID (VERIFY مع صاحب الـ backend).
final class FirebasePushPlatform implements PushPlatform {
  FirebasePushPlatform({FirebaseMessaging? messaging, FlutterLocalNotificationsPlugin? local})
      : _messaging = messaging ?? FirebaseMessaging.instance,
        _local = local ?? FlutterLocalNotificationsPlugin();

  final FirebaseMessaging _messaging;
  final FlutterLocalNotificationsPlugin _local;

  AndroidFlutterLocalNotificationsPlugin? get _android =>
      _local.resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>();

  static PushMessage _message(RemoteMessage m) => PushMessage.fromRemote(
        messageId: m.messageId,
        title: m.notification?.title,
        body: m.notification?.body,
        data: m.data,
      );

  static void _log(String what, Object error) => debugPrint('Push: $what failed (${error.runtimeType})');

  @override
  bool get available => true;

  @override
  Future<String?> token() async {
    try {
      // ignore: deprecated_member_use
      return await _messaging.getToken();
    } catch (e) {
      _log('token', e);
      return null;
    }
  }

  @override
  // ignore: deprecated_member_use
  Stream<String> get onTokenRefresh => _messaging.onTokenRefresh;

  @override
  Stream<PushMessage> get onForegroundMessage => FirebaseMessaging.onMessage.map(_message);

  @override
  Stream<PushMessage> get onMessageOpenedApp => FirebaseMessaging.onMessageOpenedApp.map(_message);

  @override
  Future<PushMessage?> initialMessage() async {
    try {
      final m = await _messaging.getInitialMessage();
      return m == null ? null : _message(m);
    } catch (e) {
      _log('initial message', e);
      return null;
    }
  }

  @override
  Future<void> deleteToken() async {
    try {
      // ignore: deprecated_member_use
      await _messaging.deleteToken();
    } catch (e) {
      _log('delete token', e);
    }
  }

  static bool _allowed(NotificationSettings s) =>
      s.authorizationStatus == AuthorizationStatus.authorized ||
      s.authorizationStatus == AuthorizationStatus.provisional;

  @override
  Future<bool> notificationsAllowed() async {
    try {
      return _allowed(await _messaging.getNotificationSettings());
    } catch (e) {
      _log('permission status', e);
      return false;
    }
  }

  @override
  Future<bool> requestPermission() async {
    try {
      return _allowed(await _messaging.requestPermission());
    } catch (e) {
      _log('permission request', e);
      return false;
    }
  }

  @override
  Future<bool> openNotificationSettings() async {
    try {
      return await _android?.openAppNotificationSettings() ?? false;
    } catch (e) {
      _log('open settings', e);
      return false;
    }
  }

  bool _initialized = false;

  @override
  Future<void> ensureChannel({required String name, required String description}) async {
    // R10b: أيقونة الإشعار الصغيرة نفسها لأي إشعار من flutter_local_notifications
    // (FCM بياخدها من الـ manifest: default_notification_icon). فشلها ما بيوقّف القناة.
    if (!_initialized) {
      _initialized = true;
      try {
        await _local.initialize(
          settings: const InitializationSettings(android: AndroidInitializationSettings(kPushSmallIcon)),
        );
      } catch (e) {
        _log('local notifications init', e);
      }
    }
    try {
      await _android?.createNotificationChannel(AndroidNotificationChannel(
        kPushChannelId,
        name,
        description: description,
        importance: Importance.high,
        playSound: true,
      ));
    } catch (e) {
      _log('channel', e);
    }
  }
}
