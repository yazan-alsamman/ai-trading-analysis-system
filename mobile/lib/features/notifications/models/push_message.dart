import 'package:flutter/foundation.dart';

// ═══════════════════════════════════════════════════════════
// R10a: رسالة FCM (docs/notifications.md § Push، origin/main d1b558f)
// ═══════════════════════════════════════════════════════════
//
// الخادم بيبعت `notification {title, body}` (النظام بيعرضها لحالو بالخلفية
// وبالتطبيق المسكّر، على القناة `signals`) + `data` (كلها نصوص):
// `notification_id`، `type`، `screen` + معرّف حسب الشاشة:
//   signal → signal_id · backtest → backtest_id · security · notifications
//   (system + digest مع `count`) · post → post_id (+ comment_id) ·
//   price_alert → alert_id + instrument_id · chat → conversation_id ·
//   subscription / earnings → subscription_id · ai_setup → setup_id + state +
//   instrument_id.
// ما في ولا قيمة شخصية بتنكتب باللوغ من هون (ولا token ولا نص).

/// قناة Android يلي الخادم بيبعت عليها (`android.notification.channel_id`)
const kPushChannelId = 'signals';

/// R10b: أيقونة الإشعار الصغيرة (res/drawable/ic_stat_notify.xml، شعار التطبيق
/// أبيض على شفاف؛ نفسها بالـ manifest لـ FCM)
const kPushSmallIcon = 'ic_stat_notify';

/// رسالة Push وحدة (من الواجهة، أو ضغطة من الخلفية / التطبيق المسكّر)
@immutable
final class PushMessage {
  const PushMessage({this.messageId, this.title, this.body, this.data = const {}});

  /// من `RemoteMessage`: `data` بتجي `Map<String, dynamic>`؛ بناخد النصوص بس
  factory PushMessage.fromRemote({String? messageId, String? title, String? body, Map<String, Object?>? data}) {
    final clean = <String, String>{};
    data?.forEach((key, value) {
      if (value is String && value.trim().isNotEmpty) clean[key] = value.trim();
    });
    return PushMessage(messageId: messageId, title: title, body: body, data: clean);
  }

  /// معرّف FCM (احتياط للـ dedupe لما ما في `notification_id`، متل الـ digest)
  final String? messageId;
  final String? title;
  final String? body;
  final Map<String, String> data;

  /// معرّف الإشعار بالصندوق (`POST /me/notifications/{id}/read`)؛ الـ digest ما إلو
  String? get notificationId => data['notification_id'];
  String? get type => data['type'];
  String? get screen => data['screen'];

  /// مفتاح الـ dedupe: معرّف الإشعار، وإلا معرّف FCM
  String? get dedupeKey => notificationId ?? (messageId == null ? null : 'fcm:$messageId');

  /// نوع ما بيوصل عالـ WebSocket (كل إشعار انحفظ بيوصل عليه، الـ digest لأ لأنو
  /// مش إشعار محفوظ؛ ورسالة بلا `notification_id` منعاملها متلو)
  bool get pushOnly => type == 'digest' || notificationId == null;
}

/// وين بتفتح الضغطة (نفس ضغطة الصف بصندوق الإشعارات)
sealed class NotificationTarget {
  const NotificationTarget();
}

/// `ai_setup` → تفاصيل الـ setup
final class AiSetupTarget extends NotificationTarget {
  const AiSetupTarget(this.setupId);

  final String setupId;

  @override
  bool operator ==(Object other) => other is AiSetupTarget && other.setupId == setupId;

  @override
  int get hashCode => setupId.hashCode;
}

/// MOBILE-07: `signal` (إشارة استراتيجية مفعّلة) → «إشارات استراتيجياتي» مع تمييزها
final class StrategySignalTarget extends NotificationTarget {
  const StrategySignalTarget(this.signalId);

  final String signalId;

  @override
  bool operator ==(Object other) => other is StrategySignalTarget && other.signalId == signalId;

  @override
  int get hashCode => Object.hash('signal', signalId);
}

/// `chat_message` → المحادثة (إذا لسّا إلك)
final class ChatTarget extends NotificationTarget {
  const ChatTarget(this.conversationId);

  final String conversationId;

  @override
  bool operator ==(Object other) => other is ChatTarget && other.conversationId == conversationId;

  @override
  int get hashCode => conversationId.hashCode;
}

/// MOBILE-PAPER: `paper_trade` (تنفيذ / رفض / وقف / هدف) → حساب التدريب، على
/// الصفقة ([positionId]) أو الأمر ([orderId]) إذا معروفين
final class PaperTradeTarget extends NotificationTarget {
  const PaperTradeTarget({this.positionId, this.orderId});

  final String? positionId;
  final String? orderId;

  @override
  bool operator ==(Object other) => other is PaperTradeTarget && other.positionId == positionId && other.orderId == orderId;

  @override
  int get hashCode => Object.hash(positionId, orderId);
}

/// تنبيه سعر (أو أداة من الكتالوج) → Home (شاشة الذهب، G2)
final class GoldTarget extends NotificationTarget {
  const GoldTarget();

  @override
  bool operator ==(Object other) => other is GoldTarget;

  @override
  int get hashCode => 0;
}

/// `apex_signal` → مركز GOLD APEX v5.06
final class ApexTarget extends NotificationTarget {
  const ApexTarget();

  @override
  bool operator ==(Object other) => other is ApexTarget;

  @override
  int get hashCode => 2;
}

/// ما في شاشة إلها: بالصندوق = بس مقروء؛ من Push = صندوق الإشعارات
final class InboxTarget extends NotificationTarget {
  const InboxTarget();

  @override
  bool operator ==(Object other) => other is InboxTarget;

  @override
  int get hashCode => 1;
}

/// القاعدة الوحدة للصندوق والـ Push (R6a / R6c / R7a / G2 / MOBILE-07):
/// `chat_message` + محادثة → المحادثة؛ `ai_setup` + setup → التفاصيل؛
/// `signal` + إشارة → «إشارات استراتيجياتي»؛ أداة
/// بالكتالوج ([goldSymbol]، متل تنبيه سعر الذهب) → Home؛ غير هيك → [InboxTarget].
NotificationTarget notificationTarget({
  String? type,
  String? conversationId,
  String? setupId,
  String? signalId,
  String? positionId,
  String? orderId,
  bool goldSymbol = false,
}) {
  if (type == 'paper_trade') return PaperTradeTarget(positionId: positionId, orderId: orderId);
  if (type == 'chat_message' || type == 'chat') {
    return conversationId == null ? const InboxTarget() : ChatTarget(conversationId);
  }
  if (type == 'ai_setup' && setupId != null) return AiSetupTarget(setupId);
  if (type == 'apex_signal') return const ApexTarget();
  if (type == 'signal' && signalId != null) return StrategySignalTarget(signalId);
  if (goldSymbol) return const GoldTarget();
  return const InboxTarget();
}

/// هدف رسالة Push: `screen` أول (هو يلي الخادم بيقول وين تفتح)، وإلا `type`.
/// نوع / شاشة مش معروفة → الصندوق.
NotificationTarget pushTarget(PushMessage message) {
  final data = message.data;
  return switch (message.screen) {
    'ai_setup' => notificationTarget(type: 'ai_setup', setupId: data['setup_id']),
    'apex' || 'apex_signal' => const ApexTarget(),
    'chat' => notificationTarget(type: 'chat_message', conversationId: data['conversation_id']),
    'price_alert' => const GoldTarget(),
    'signal' => notificationTarget(type: 'signal', signalId: data['signal_id']),
    'paper_trade' => PaperTradeTarget(positionId: data['position_id'], orderId: data['order_id']),
    // تنبيه سعر من Push = الذهب (التطبيق ذهب بس، G1؛ الـ payload ما فيه رمز)
    null => notificationTarget(
        type: message.type,
        conversationId: data['conversation_id'],
        setupId: data['setup_id'],
        signalId: data['signal_id'],
        positionId: data['position_id'],
        orderId: data['order_id'],
        goldSymbol: message.type == 'price_alert',
      ),
    _ => const InboxTarget(),
  };
}

/// آخر المعرّفات يلي شفناها (محدودة؛ الأقدم بيطلع)
final class RecentIds {
  RecentIds([this.capacity = 200]);

  final int capacity;
  final _ids = <String>{};

  bool contains(String? id) => id != null && _ids.contains(id);

  /// true = جديد (انضاف)
  bool add(String? id) {
    if (id == null || _ids.contains(id)) return false;
    _ids.add(id);
    if (_ids.length > capacity) _ids.remove(_ids.first);
    return true;
  }

  void clear() => _ids.clear();
}
