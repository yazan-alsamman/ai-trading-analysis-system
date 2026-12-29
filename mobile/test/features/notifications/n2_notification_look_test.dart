// N2: notification look. One gold colour (#E2BD72) for the FCM default and every
// flutter_local_notifications notification; the app icon as the large icon on
// notifications the app builds itself; data-only messages (prepared, not sent by
// the server yet) build a notification with the same look + tap routing; the
// notification-block path (Android shows it) is unchanged. Fakes only.

import 'dart:io';

import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/material.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_navigator.dart';
import 'package:trading_app/core/theme/app_palette.dart';
import 'package:trading_app/features/notifications/data/firebase_push_platform.dart';
import 'package:trading_app/features/notifications/data/local_push_notifications.dart';
import 'package:trading_app/features/notifications/data/push_platform.dart';
import 'package:trading_app/features/notifications/models/push_message.dart';

import '../../../tool/launcher_icon/icon_geometry.dart';
import '../../helpers/fake_push.dart';
import '../../helpers/test_app.dart';

const _res = 'android/app/src/main/res';

String _read(String path) => File(path).readAsStringSync().replaceAll('\r\n', '\n');

(int, int) _pngSize(String path) {
  final b = File(path).readAsBytesSync();
  int be(int o) => (b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3];
  expect(b.sublist(1, 4), 'PNG'.codeUnits, reason: path);
  return (be(16), be(20));
}

typedef _Shown = ({int id, String? title, String? body, AndroidNotificationDetails? details, String? payload});

/// flutter_local_notifications بلا قناة منصة: بيسجّل الطلبات بس
final class _FakeLocal extends AndroidFlutterLocalNotificationsPlugin {
  final shown = <_Shown>[];
  final channels = <AndroidNotificationChannel>[];
  int inits = 0;
  AndroidInitializationSettings? settings;
  DidReceiveNotificationResponseCallback? onTap;
  NotificationAppLaunchDetails? launch;
  int launchReads = 0;

  @override
  Future<bool> initialize({
    required AndroidInitializationSettings settings,
    DidReceiveNotificationResponseCallback? onDidReceiveNotificationResponse,
    DidReceiveBackgroundNotificationResponseCallback? onDidReceiveBackgroundNotificationResponse,
  }) async {
    inits++;
    this.settings = settings;
    onTap = onDidReceiveNotificationResponse;
    return true;
  }

  @override
  Future<void> show({
    required int id,
    String? title,
    String? body,
    AndroidNotificationDetails? notificationDetails,
    String? payload,
  }) async =>
      shown.add((id: id, title: title, body: body, details: notificationDetails, payload: payload));

  @override
  Future<void> createNotificationChannel(AndroidNotificationChannel notificationChannel) async =>
      channels.add(notificationChannel);

  @override
  Future<NotificationAppLaunchDetails?> getNotificationAppLaunchDetails() async {
    launchReads++;
    return launch;
  }
}

/// FCM بلا Firebase: بس الرسالة يلي فتحت التطبيق
final class _FakeMessaging extends Fake implements FirebaseMessaging {
  RemoteMessage? initial;

  @override
  Future<RemoteMessage?> getInitialMessage() async {
    final m = initial;
    initial = null;
    return m;
  }
}

const _setupData = {
  'notification_id': 'n-1',
  'type': 'ai_setup',
  'screen': 'ai_setup',
  'setup_id': 'setup-1',
  'state': 'ARMED',
  'title': 'Gold setup armed',
  'body': 'XAU/USD long · entry 3,730',
};

void main() {
  late _FakeLocal local;

  setUp(() {
    local = _FakeLocal();
    FlutterLocalNotificationsPlatform.instance = local;
  });

  group('one notification colour = #E2BD72 (dark-theme gold)', () {
    test('Android colour resource: one value, no light / dark split; FCM meta-data uses it', () {
      expect(_read('$_res/values/colors.xml'), contains('<color name="notification_accent">#E2BD72</color>'));
      expect(File('$_res/values-night/colors.xml').existsSync(), isFalse, reason: 'no night override');
      final manifest = _read('android/app/src/main/AndroidManifest.xml');
      expect(manifest, contains('com.google.firebase.messaging.default_notification_color'));
      expect(manifest, contains('android:resource="@color/notification_accent"'));
      // ولا لون تاني للإشعار بأي ملف موارد
      final others = Directory(_res)
          .listSync(recursive: true)
          .whereType<File>()
          .where((f) => f.path.endsWith('.xml') && _read(f.path).contains('notification_accent'))
          .map((f) => f.path.replaceAll('\\', '/'))
          .toList();
      expect(others, ['$_res/values/colors.xml']);
    });

    test('flutter_local_notifications uses the same colour (= DarkPalette.accent = the generator)', () {
      expect(kPushAccentColor, const Color(0xFFE2BD72));
      expect(kPushAccentColor, DarkPalette.accent);
      expect(kNotifyAccent, kPushAccentColor);
      final details = pushNotificationDetails(channelName: 'x');
      expect(details.color, kPushAccentColor);
      expect(details.icon, kPushSmallIcon);
      // ولا لون إشعار مكتوب بمكان تاني بـ lib/
      final hits = Directory('lib')
          .listSync(recursive: true)
          .whereType<File>()
          .where((f) => f.path.endsWith('.dart'))
          .where((f) => RegExp(r'color:\s*(const\s+)?Color\(0x').hasMatch(f.readAsStringSync()) &&
              f.readAsStringSync().contains('AndroidNotificationDetails'))
          .toList();
      expect(hits, isEmpty);
    });

    test('initialization settings keep the small icon', () {
      expect(pushInitializationSettings.android?.defaultIcon, kPushSmallIcon);
      expect(File('lib/features/notifications/data/firebase_push_platform.dart').readAsStringSync(),
          contains('settings: pushInitializationSettings'));
    });
  });

  group('large icon = the launcher artwork', () {
    test('192 px PNG generated by tool/launcher_icon (drawable-nodpi)', () {
      expect(kPushLargeIcon, kNotifyLargeName);
      expect(_pngSize('$_res/drawable-nodpi/$kPushLargeIcon.png'), (kNotifyLargePx, kNotifyLargePx));
      expect(kNotifyLargePx, inInclusiveRange(96, 192));
      expect(_read('tool/launcher_icon/generate_icons_test.dart'), contains("drawable-nodpi/\$kNotifyLargeName.png"));
    });

    test('release resource shrinking keeps both icons Dart names (res/raw/keep.xml)', () {
      final keep = _read('$_res/raw/keep.xml');
      expect(keep, contains('tools:keep="@drawable/$kPushSmallIcon,@drawable/$kPushLargeIcon"'));
    });

    test('every notification the app builds sets it (+ channel signals, high, sound)', () {
      final d = pushNotificationDetails(channelName: 'Alerts');
      expect(d.largeIcon, isA<DrawableResourceAndroidBitmap>());
      expect((d.largeIcon! as DrawableResourceAndroidBitmap).data, kPushLargeIcon);
      expect(d.channelId, kPushChannelId);
      expect(d.importance, Importance.high);
      expect(d.priority, Priority.high);
      expect(d.playSound, isTrue);
    });

    test('lib/ builds no AndroidNotificationDetails outside pushNotificationDetails', () {
      final files = Directory('lib')
          .listSync(recursive: true)
          .whereType<File>()
          .where((f) => f.path.endsWith('.dart') && f.readAsStringSync().contains('AndroidNotificationDetails('))
          .map((f) => f.path.replaceAll('\\', '/'))
          .toList();
      expect(files, ['lib/features/notifications/data/local_push_notifications.dart']);
    });
  });

  group('data-only message → the app builds the notification', () {
    test('small icon, colour, large icon, channel, sound, title + body, payload', () async {
      final shown = await showDataOnlyPush(FlutterLocalNotificationsPlugin(),
          messageId: 'fcm-1', hasNotificationBlock: false, data: _setupData);
      expect(shown, isTrue);
      expect(local.shown, hasLength(1));
      final n = local.shown.single;
      expect(n.title, 'Gold setup armed');
      expect(n.body, 'XAU/USD long · entry 3,730');
      expect(n.details!.icon, kPushSmallIcon);
      expect(n.details!.color, kPushAccentColor);
      expect((n.details!.largeIcon! as DrawableResourceAndroidBitmap).data, kPushLargeIcon);
      expect(n.details!.channelId, 'signals');
      expect(n.details!.playSound, isTrue);
      expect(n.payload, isNot(contains('token')));
    });

    test('tap payload → the same target as the inbox rule', () async {
      await showDataOnlyPush(FlutterLocalNotificationsPlugin(), hasNotificationBlock: false, data: _setupData);
      final back = decodePushPayload(local.shown.single.payload)!;
      expect(back.notificationId, 'n-1');
      expect(pushTarget(back), const AiSetupTarget('setup-1'));
      for (final (data, target) in [
        ({'screen': 'chat', 'type': 'chat_message', 'conversation_id': 'c-1', 'body': 'b'}, const ChatTarget('c-1')),
        ({'screen': 'price_alert', 'type': 'price_alert', 'alert_id': 'a', 'title': 't'}, const GoldTarget()),
        // MOBILE-07: إشارة استراتيجية مفعّلة → «إشارات استراتيجياتي»
        ({'screen': 'signal', 'type': 'signal', 'signal_id': 's', 'title': 't'}, const StrategySignalTarget('s')),
      ]) {
        local.shown.clear();
        await showDataOnlyPush(FlutterLocalNotificationsPlugin(), hasNotificationBlock: false, data: data);
        expect(pushTarget(decodePushPayload(local.shown.single.payload)!), target, reason: '$data');
      }
    });

    test('same message twice = same notification id (replaced, not stacked)', () async {
      await showDataOnlyPush(FlutterLocalNotificationsPlugin(), hasNotificationBlock: false, data: _setupData);
      await showDataOnlyPush(FlutterLocalNotificationsPlugin(), hasNotificationBlock: false, data: _setupData);
      expect(local.shown[0].id, local.shown[1].id);
      expect(local.shown[0].id, greaterThanOrEqualTo(0));
    });

    test('no title and no body → nothing shown; bad payload → no tap', () async {
      expect(
          await showDataOnlyPush(FlutterLocalNotificationsPlugin(),
              hasNotificationBlock: false, data: const {'notification_id': 'n', 'type': 'signal'}),
          isFalse);
      expect(local.shown, isEmpty);
      expect(decodePushPayload(null), isNull);
      expect(decodePushPayload('not json'), isNull);
      expect(decodePushPayload('[1]'), isNull);
    });

    test('background handler: data-only → shown with the small icon set at init', () async {
      await firebaseBackgroundMessageHandler(const RemoteMessage(messageId: 'fcm-2', data: _setupData));
      expect(local.inits, 1);
      expect(local.settings?.defaultIcon, kPushSmallIcon);
      expect(local.shown.single.title, 'Gold setup armed');
    });

    test('main registers the background handler after Firebase starts; entry point kept for R8', () {
      final main = _read('lib/main.dart');
      expect(main, contains('FirebaseMessaging.onBackgroundMessage(firebaseBackgroundMessageHandler)'));
      expect(main.indexOf('Firebase.initializeApp()'), lessThan(main.indexOf('onBackgroundMessage')));
      expect(_read('lib/features/notifications/data/local_push_notifications.dart'),
          contains("@pragma('vm:entry-point')\nFuture<void> firebaseBackgroundMessageHandler"));
    });
  });

  group('notification-block path unchanged (what the server sends today)', () {
    test('background handler does nothing when the message has a notification block', () async {
      await firebaseBackgroundMessageHandler(const RemoteMessage(
        messageId: 'fcm-3',
        notification: RemoteNotification(title: 'SELL signal', body: 'Strategy …'),
        data: {'notification_id': 'n-3', 'type': 'signal', 'screen': 'signal', 'signal_id': 's'},
      ));
      expect(local.inits, 0);
      expect(local.shown, isEmpty);
      expect(
          await showDataOnlyPush(FlutterLocalNotificationsPlugin(),
              hasNotificationBlock: true, data: {..._setupData}),
          isFalse);
      expect(local.shown, isEmpty);
    });

    test('FCM message → PushMessage: notification block wins; data-only falls back to data title / body', () {
      final block = FirebasePushPlatform.messageOf(const RemoteMessage(
        messageId: 'm',
        notification: RemoteNotification(title: 'From block', body: 'Block body'),
        data: {'notification_id': 'n', 'title': 'ignored', 'body': 'ignored'},
      ));
      expect((block.title, block.body), ('From block', 'Block body'));
      final dataOnly = FirebasePushPlatform.messageOf(const RemoteMessage(messageId: 'm', data: _setupData));
      expect((dataOnly.title, dataOnly.body), ('Gold setup armed', 'XAU/USD long · entry 3,730'));
      expect(pushTarget(dataOnly), const AiSetupTarget('setup-1'));
    });

    test('FCM initial message still wins; no local launch read then', () async {
      final messaging = _FakeMessaging()
        ..initial = const RemoteMessage(messageId: 'm', data: {'notification_id': 'n-9', 'screen': 'notifications'});
      final platform = FirebasePushPlatform(messaging: messaging, local: FlutterLocalNotificationsPlugin());
      final m = await platform.initialMessage();
      expect(m?.notificationId, 'n-9');
      expect(local.launchReads, 0);
    });
  });

  group('local notification taps reach the same tap stream', () {
    test('terminated: app launched from a local notification → initialMessage (once)', () async {
      await showDataOnlyPush(FlutterLocalNotificationsPlugin(), messageId: 'fcm-4', hasNotificationBlock: false, data: _setupData);
      local.launch = NotificationAppLaunchDetails(
        true,
        notificationResponse: NotificationResponse(
          notificationResponseType: NotificationResponseType.selectedNotification,
          payload: local.shown.single.payload,
        ),
      );
      final platform = FirebasePushPlatform(messaging: _FakeMessaging(), local: FlutterLocalNotificationsPlugin());
      final m = await platform.initialMessage();
      expect(m?.notificationId, 'n-1');
      expect(m?.messageId, 'fcm-4');
      expect(pushTarget(m!), const AiSetupTarget('setup-1'));
      expect(await platform.initialMessage(), isNull, reason: 'once, like getInitialMessage');
    });

    test('launched normally → null', () async {
      local.launch = const NotificationAppLaunchDetails(false);
      final platform = FirebasePushPlatform(messaging: _FakeMessaging(), local: FlutterLocalNotificationsPlugin());
      expect(await platform.initialMessage(), isNull);
    });

    test('background: tap on a local notification → onMessageOpenedApp; init once with the channel', () async {
      final platform = FirebasePushPlatform(messaging: _FakeMessaging(), local: FlutterLocalNotificationsPlugin());
      final taps = <PushMessage>[];
      final sub = platform.onMessageOpenedApp.listen(taps.add);
      await platform.ensureChannel(name: 'Alerts and AI setups', description: 'd');
      expect(local.inits, 1);
      expect(local.channels.single.id, kPushChannelId);
      await showDataOnlyPush(FlutterLocalNotificationsPlugin(), hasNotificationBlock: false, data: _setupData);
      local.onTap!(NotificationResponse(
        notificationResponseType: NotificationResponseType.selectedNotification,
        payload: local.shown.single.payload,
      ));
      local.onTap!(const NotificationResponse(
          notificationResponseType: NotificationResponseType.selectedNotification, payload: 'garbage'));
      await Future<void>.delayed(Duration.zero);
      expect(taps.map((t) => t.notificationId), ['n-1']);
      await sub.cancel();
    });

    testWidgets('a decoded local tap opens the AI setup detail (same routing as FCM taps)', (tester) async {
      await showDataOnlyPush(FlutterLocalNotificationsPlugin(), hasNotificationBlock: false, data: _setupData);
      final payload = local.shown.single.payload;
      usePhoneSize(tester);
      final push = FakePushPlatform();
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.home),
        signedIn: true,
        overrides: [pushPlatformProvider.overrideWithValue(push)],
      ));
      await tester.pumpAndSettle();
      push.tap(decodePushPayload(payload)!);
      await tester.pumpAndSettle();
      expect(testRouter(tester).state.uri.path, AppRoutes.aiSetup('setup-1', tab: ShellTab.home));
    });
  });
}
