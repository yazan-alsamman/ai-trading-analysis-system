import 'dart:convert';

import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/painting.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';

import '../../../core/debug_tools.dart';
import '../../../l10n/app_localizations.dart';
import '../models/push_message.dart';

// ═══════════════════════════════════════════════════════════
// N2: شكل الإشعار يلي بيبنيه التطبيق بنفسو (flutter_local_notifications)
// ═══════════════════════════════════════════════════════════
//
// اليوم الخادم بيبعت `notification {title, body}` (docs/notifications.md)،
// فـ Android بيعرضو لحالو بالخلفية / التطبيق المسكّر: أيقونة صغيرة + لون من
// الـ manifest، وما في أيقونة كبيرة (التطبيق ما بيقدر يحطها). هاد المسار ما
// تغيّر.
//
// إذا الخادم صار يبعت رسائل data-only (`data.title` + `data.body`، بلا
// `notification`)، التطبيق بيبني الإشعار بنفسو هون: نفس الأيقونة الصغيرة،
// نفس اللون، الأيقونة الكبيرة (أيقونة التطبيق)، القناة `signals` بصوت، والضغطة
// بتروح بنفس قاعدة الصندوق ([pushTarget]). بالواجهة ولا إشعار (قاعدة R10a).

/// N2: الأيقونة الكبيرة (res/drawable-nodpi/ic_notify_large.png، 192 px، أيقونة
/// التطبيق: بلاطة غامقة + توهّج + الشموع الذهبية + النقطة البنفسجية).
/// بتنولد من tool/launcher_icon (ما بتنعدّل باليد).
const kPushLargeIcon = 'ic_notify_large';

/// N2: لون الإشعار الوحيد (الأيقونة الصغيرة + اسم التطبيق) = ذهبي الثيم
/// الغامق. نفس `@color/notification_accent` (res/values/colors.xml) يلي FCM
/// بياخدو من الـ manifest؛ ما في فاتح / غامق.
const kPushAccentColor = Color(0xFFE2BD72);

/// تفاصيل Android لكل إشعار بيبنيه التطبيق
AndroidNotificationDetails pushNotificationDetails({required String channelName, String? channelDescription}) =>
    AndroidNotificationDetails(
      kPushChannelId,
      channelName,
      channelDescription: channelDescription,
      icon: kPushSmallIcon,
      color: kPushAccentColor,
      largeIcon: const DrawableResourceAndroidBitmap(kPushLargeIcon),
      importance: Importance.high,
      priority: Priority.high,
      playSound: true,
    );

/// رسالة data-only بتنعرض؟ لأ إذا فيها `notification` (Android عرضها) أو ما
/// فيها لا عنوان ولا نص.
PushMessage? dataOnlyPush({String? messageId, required bool hasNotificationBlock, Map<String, Object?>? data}) {
  if (hasNotificationBlock) return null;
  final message = PushMessage.fromRemote(messageId: messageId, data: data);
  final title = message.data['title'];
  final body = message.data['body'];
  if (title == null && body == null) return null;
  return PushMessage(messageId: messageId, title: title, body: body, data: message.data);
}

/// الـ payload يلي بيرجع مع الضغطة: معرّف FCM + `data` (نصوص بس، ولا token)
String encodePushPayload(PushMessage message) =>
    jsonEncode({if (message.messageId != null) 'id': message.messageId, 'data': message.data});

/// ضغطة إشعار محلي → نفس [PushMessage] (null = مش إلنا / خربان)
PushMessage? decodePushPayload(String? payload) {
  if (payload == null || payload.isEmpty) return null;
  try {
    final json = jsonDecode(payload);
    if (json is! Map<String, Object?>) return null;
    final data = json['data'];
    if (data is! Map<String, Object?>) return null;
    final id = json['id'];
    return PushMessage.fromRemote(messageId: id is String ? id : null, data: data);
  } catch (_) {
    return null;
  }
}

/// رقم ثابت للإشعار (نفس الرسالة مرتين = نفس الإشعار، ما بيتكرر)
int pushNotificationId(PushMessage message) {
  final key = message.dedupeKey ?? '${message.title}|${message.body}';
  var hash = 0x811C9DC5;
  for (final unit in key.codeUnits) {
    hash = ((hash ^ unit) * 0x01000193) & 0x7FFFFFFF;
  }
  return hash;
}

/// إعدادات التهيئة (الأيقونة الصغيرة الافتراضية)
const pushInitializationSettings = InitializationSettings(android: AndroidInitializationSettings(kPushSmallIcon));

/// بيعرض رسالة data-only. true = انعرضت.
Future<bool> showDataOnlyPush(
  FlutterLocalNotificationsPlugin local, {
  String? messageId,
  required bool hasNotificationBlock,
  Map<String, Object?>? data,
}) async {
  final message = dataOnlyPush(messageId: messageId, hasNotificationBlock: hasNotificationBlock, data: data);
  if (message == null) return false;
  // القناة بيعملها الـ shell قبل أي تسجيل جهاز (فالاسم الحقيقي موجود)؛ هاد
  // الاسم احتياط بس إذا القناة مش موجودة.
  final l10n = AppLocalizations(const Locale('en'));
  await local.show(
    id: pushNotificationId(message),
    title: message.title,
    body: message.body,
    notificationDetails: NotificationDetails(
      android: pushNotificationDetails(channelName: l10n.pushChannelName, channelDescription: l10n.pushChannelDescription),
    ),
    payload: encodePushPayload(message),
  );
  return true;
}

/// N2: رسائل الخلفية / التطبيق المسكّر (isolate لحالو). رسالة فيها
/// `notification` = ولا شي (Android عرضها، متل قبل). data-only = إشعار محلي.
@pragma('vm:entry-point')
Future<void> firebaseBackgroundMessageHandler(RemoteMessage message) async {
  silenceDebugLogsOutsideDebug();
  if (message.notification != null) return;
  try {
    final local = FlutterLocalNotificationsPlugin();
    await local.initialize(settings: pushInitializationSettings);
    await showDataOnlyPush(local, messageId: message.messageId, hasNotificationBlock: false, data: message.data);
  } catch (e) {
    debugPrint('Push: background notification failed (${e.runtimeType})');
  }
}
