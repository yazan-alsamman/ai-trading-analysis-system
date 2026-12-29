import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../community/data/expert_chat_repository.dart';
import '../../community/models/chat_message.dart';
import '../models/push_message.dart';

/// R10a: وين بتفتح ضغطة إشعار - نفس القاعدة لصف الصندوق ولإشعار الهاتف:
/// - [AiSetupTarget] → تفاصيل الـ setup (R7a)
/// - [StrategySignalTarget] → «إشارات استراتيجياتي» مع تمييز الإشارة (MOBILE-07)
/// - [ChatTarget] → المحادثة إذا لسّا إلك (`GET /conversations/{id}`، R6c)
/// - [PaperTradeTarget] → حساب التدريب على الصفقة / الأمر (MOBILE-PAPER)
/// - [GoldTarget] → تبويب Home (شاشة الذهب، G2)
/// - [InboxTarget] → من الصندوق: ولا شي (بس مقروء)؛ من Push ([fromPush]):
///   صندوق الإشعارات. محادثة ما بتنفتح من Push → الصندوق كمان.
Future<void> openNotificationTarget(
  BuildContext context,
  WidgetRef ref,
  NotificationTarget target, {
  bool fromPush = false,
}) async {
  switch (target) {
    case AiSetupTarget(:final setupId):
      await context.pushAiSetup(setupId);
    case ApexTarget():
      await context.pushApex();
    case StrategySignalTarget(:final signalId):
      context.goToStrategySignal(signalId);
    case ChatTarget(:final conversationId):
      final opened = await _openChat(context, ref, conversationId);
      if (!opened && fromPush && context.mounted) context.goToNotifications();
    case PaperTradeTarget(:final positionId, :final orderId):
      await context.pushPaper(positionId: positionId, orderId: orderId);
    case GoldTarget():
      context.goToGold();
    case InboxTarget():
      if (fromPush) context.goToNotifications();
  }
}

Future<bool> _openChat(BuildContext context, WidgetRef ref, String conversationId) async {
  ChatConversation? conversation;
  try {
    conversation = await ref.read(expertChatRepositoryProvider).conversation(conversationId);
  } catch (_) {
    conversation = null; // 403 / مش موجودة / ما في اتصال: بس مقروء
  }
  if (conversation == null || !context.mounted) return false;
  await context.pushConversation(conversation.id);
  return true;
}
