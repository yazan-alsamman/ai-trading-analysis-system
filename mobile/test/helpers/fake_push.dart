import 'dart:async';

import 'package:trading_app/features/notifications/data/push_device_repository.dart';
import 'package:trading_app/features/notifications/data/push_platform.dart';
import 'package:trading_app/features/notifications/models/push_message.dart';

/// R10a: FCM + permission + channel in memory (no Firebase, no platform channel).
/// [allowed] = the phone allows notifications; [answer] = the system prompt's answer.
class FakePushPlatform implements PushPlatform {
  FakePushPlatform({this.allowed = true, this.answer = true, this.tokenValue = 'fcm-token-1', this.isAvailable = true});

  bool allowed;
  bool answer;
  String? tokenValue;
  bool isAvailable;
  PushMessage? initial;
  bool settingsOpen = true;

  int requests = 0;
  int deletes = 0;
  int settingsOpened = 0;
  final List<(String, String)> channels = [];

  final _refresh = StreamController<String>.broadcast();
  final _foreground = StreamController<PushMessage>.broadcast();
  final _opened = StreamController<PushMessage>.broadcast();

  /// FCM rotated the token
  void rotate(String next) {
    tokenValue = next;
    _refresh.add(next);
  }

  void receive(PushMessage message) => _foreground.add(message);

  void tap(PushMessage message) => _opened.add(message);

  @override
  bool get available => isAvailable;

  @override
  Future<String?> token() async => tokenValue;

  @override
  Stream<String> get onTokenRefresh => _refresh.stream;

  @override
  Stream<PushMessage> get onForegroundMessage => _foreground.stream;

  @override
  Stream<PushMessage> get onMessageOpenedApp => _opened.stream;

  @override
  Future<PushMessage?> initialMessage() async => initial;

  @override
  Future<void> deleteToken() async => deletes++;

  @override
  Future<bool> notificationsAllowed() async => allowed;

  @override
  Future<bool> requestPermission() async {
    requests++;
    allowed = answer;
    return allowed;
  }

  @override
  Future<bool> openNotificationSettings() async {
    settingsOpened++;
    return settingsOpen;
  }

  @override
  Future<void> ensureChannel({required String name, required String description}) async =>
      channels.add((name, description));
}

/// `POST /me/devices` / `DELETE /me/devices/{id}` in memory
class FakePushDeviceRepository implements PushDeviceRepository {
  final List<PushDeviceRegistration> registered = [];
  final List<String> unregistered = [];
  Object? failNext;
  Object? unregisterError;
  String deviceId = 'device-1';

  @override
  Future<String> register(PushDeviceRegistration registration) async {
    registered.add(registration);
    if (failNext case final e?) {
      failNext = null;
      throw e;
    }
    return deviceId;
  }

  @override
  Future<void> unregister(String deviceId) async {
    unregistered.add(deviceId);
    if (unregisterError case final e?) throw e;
  }
}

/// A push as the server sends it (`data` strings only)
PushMessage pushOf(Map<String, String> data, {String title = 'Title', String? body = 'Body', String? messageId}) =>
    PushMessage.fromRemote(messageId: messageId, title: title, body: body, data: data);
