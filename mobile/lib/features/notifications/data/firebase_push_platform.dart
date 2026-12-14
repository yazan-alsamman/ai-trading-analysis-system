import 'dart:async';

import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';

import '../models/push_message.dart';
import 'local_push_notifications.dart';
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

  /// N2: رسالة data-only ما فيها `notification`، فالعنوان والنص من `data`
  @visibleForTesting
  static PushMessage messageOf(RemoteMessage m) => PushMessage.fromRemote(
        messageId: m.messageId,
        title: m.notification?.title ?? _text(m.data['title']),
        body: m.notification?.body ?? _text(m.data['body']),
        data: m.data,
      );

  static String? _text(Object? value) => value is String && value.trim().isNotEmpty ? value.trim() : null;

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
  Stream<PushMessage> get onForegroundMessage => FirebaseMessaging.onMessage.map(messageOf);

  /// N2: ضغطة إشعار FCM (Android عرضو) أو إشعار بناه التطبيق (data-only)
  @override
  Stream<PushMessage> get onMessageOpenedApp {
    unawaited(_ensureLocal());
    return Stream.multi((controller) {
      final fcm = FirebaseMessaging.onMessageOpenedApp.map(messageOf).listen(controller.add, onError: controller.addError);
      final local = _localTaps.stream.listen(controller.add);
      controller.onCancel = () {
        unawaited(fcm.cancel());
        unawaited(local.cancel());
      };
    });
  }

  @override
  Future<PushMessage?> initialMessage() async {
    try {
      final m = await _messaging.getInitialMessage();
      if (m != null) return messageOf(m);
    } catch (e) {
      _log('initial message', e);
    }
    return _localLaunchMessage();
  }

  /// N2: التطبيق انفتح من إشعار محلي (data-only) وهو مسكّر. مرة وحدة بس متل
  /// `getInitialMessage` (تفاصيل الإطلاق بتضل طول عمر العملية).
  Future<PushMessage?> _localLaunchMessage() async {
    if (_launchRead) return null;
    _launchRead = true;
    try {
      await _ensureLocal();
      final details = await _local.getNotificationAppLaunchDetails();
      if (details == null || !details.didNotificationLaunchApp) return null;
      return decodePushPayload(details.notificationResponse?.payload);
    } catch (e) {
      _log('local launch details', e);
      return null;
    }
  }

  bool _launchRead = false;
  final _localTaps = StreamController<PushMessage>.broadcast();

  void _onLocalTap(NotificationResponse response) {
    if (decodePushPayload(response.payload) case final message?) _localTaps.add(message);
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

  Future<void>? _initialized;

  /// R10b: أيقونة الإشعار الصغيرة نفسها لأي إشعار من flutter_local_notifications
  /// (FCM بياخدها من الـ manifest: default_notification_icon). N2: + ضغطة الإشعار
  /// المحلي. مرة وحدة؛ فشلها ما بيوقّف شي.
  Future<void> _ensureLocal() => _initialized ??= () async {
        try {
          await _local.initialize(
            settings: pushInitializationSettings,
            onDidReceiveNotificationResponse: _onLocalTap,
          );
        } catch (e) {
          _log('local notifications init', e);
        }
      }();

  @override
  Future<void> ensureChannel({required String name, required String description}) async {
    await _ensureLocal();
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
