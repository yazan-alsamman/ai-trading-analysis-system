import 'package:flutter/foundation.dart';

/// أطول رسالة (العقد: `MessageCreate.body` 1–4000، docs/chat.md)
const int kChatMessageMaxLength = 4000;

/// تعديل رسالتك مسموح بس هالمدة بعد إرسالها (docs/chat.md: 15 دقيقة، بعدها 403)
const Duration kChatEditWindow = Duration(minutes: 15);

/// حالة رسالتك محليًا (رسائل الطرف التاني دايمًا [sent])
enum ChatMessageStatus { sending, sent, failed }

/// دورك بالمحادثة (`my_role`)
enum ChatRole {
  subscriber,
  expert,
  admin;

  static ChatRole? fromApi(String? value) => switch (value) {
        'subscriber' => ChatRole.subscriber,
        'expert' => ChatRole.expert,
        'admin' => ChatRole.admin,
        _ => null,
      };
}

/// محادثة خبير (`ConversationRead`، docs/chat.md). [myId] = معرّفك بالمحادثة
/// (`expert_id` إذا إنت الخبير، `user_id` إذا إنت المشترك): رسالة منه = رسالتك.
@immutable
final class ChatConversation {
  const ChatConversation({
    required this.id,
    required this.expertId,
    required this.userId,
    required this.myRole,
    this.otherId = '',
    this.otherName = '',
    this.canSend = true,
    this.readOnlyReason,
    this.unread = 0,
    this.lastMessageExcerpt,
    this.lastMessageSenderId,
    this.lastMessageAt,
    this.otherLastReadAt,
    this.blocked = false,
    this.blockedByMe = false,
  });

  final String id;
  final String expertId;

  /// المشترك
  final String userId;
  final ChatRole myRole;

  /// الطرف التاني (`other`)
  final String otherId;
  final String otherName;

  /// `can_send` (false = للقراءة بس: الاشتراك خلص، محظورة، مسكّرة، أدمن)
  final bool canSend;

  /// `read_only_reason` كما هو من الخادم (إنجليزي): للتشخيص بس، ما بينعرض
  final String? readOnlyReason;

  /// رسائل الطرف التاني بعد مؤشر قراءتك
  final int unread;

  /// `last_message.excerpt` (null = محذوفة أو ما في رسائل)
  final String? lastMessageExcerpt;
  final String? lastMessageSenderId;
  final DateTime? lastMessageAt;

  /// `other_last_read_at`: لحد وين قرأ الطرف التاني ("Read" على رسالتك)
  final DateTime? otherLastReadAt;

  /// `status == blocked`: ولا طرف بيبعت لحد ما يلي حظر يلغي
  final bool blocked;

  /// `blocked_by_me`: إنت يلي حظرت (إنت بس بتلغي)
  final bool blockedByMe;

  /// الطرف التاني حظر (ما في "Unblock" من عندك)
  bool get blockedByOther => blocked && !blockedByMe;

  String get myId => myRole == ChatRole.expert ? expertId : userId;

  bool get lastMessageIsMine => lastMessageSenderId != null && lastMessageSenderId == myId;

  ChatConversation copyWith({
    int? unread,
    String? lastMessageExcerpt,
    String? lastMessageSenderId,
    DateTime? lastMessageAt,
    DateTime? otherLastReadAt,
    bool clearExcerpt = false,
  }) =>
      ChatConversation(
        id: id,
        expertId: expertId,
        userId: userId,
        myRole: myRole,
        otherId: otherId,
        otherName: otherName,
        canSend: canSend,
        readOnlyReason: readOnlyReason,
        unread: unread ?? this.unread,
        lastMessageExcerpt: clearExcerpt ? null : (lastMessageExcerpt ?? this.lastMessageExcerpt),
        lastMessageSenderId: lastMessageSenderId ?? this.lastMessageSenderId,
        lastMessageAt: lastMessageAt ?? this.lastMessageAt,
        otherLastReadAt: otherLastReadAt ?? this.otherLastReadAt,
        blocked: blocked,
        blockedByMe: blockedByMe,
      );
}

/// رسالة بمحادثة خبير (`MessageRead`). [clientId] بيعمله التطبيق (UUID v4)،
/// وإعادة المحاولة بنفس الـ [clientId] ما بتكرر الرسالة (الخادم بيرجّع الأولى).
/// [deleted] = tombstone (الخادم بيخلّي `deleted: true`، `body: null`).
@immutable
final class ChatMessage {
  const ChatMessage({
    required this.id,
    required this.conversationId,
    required this.senderId,
    required this.body,
    required this.createdAt,
    required this.fromMe,
    this.clientId,
    this.editedAt,
    this.deleted = false,
    this.status = ChatMessageStatus.sent,
  });

  final String id;
  final String conversationId;
  final String senderId;

  /// فاضي لما [deleted]
  final String body;
  final DateTime createdAt;
  final bool fromMe;
  final String? clientId;

  /// `edited_at` (مش null = "Edited")
  final DateTime? editedAt;
  final bool deleted;
  final ChatMessageStatus status;

  bool get edited => editedAt != null && !deleted;

  /// تعديل مسموح: رسالتك، وصلت، مش محذوفة، ولسّا بالمدة
  bool canEditAt(DateTime now) =>
      fromMe && !deleted && status == ChatMessageStatus.sent && now.toUtc().difference(createdAt.toUtc()) < kChatEditWindow;

  /// حذف مسموح: رسالتك، وصلت، مش محذوفة
  bool get canDelete => fromMe && !deleted && status == ChatMessageStatus.sent;

  ChatMessage withStatus(ChatMessageStatus status) => ChatMessage(
        id: id,
        conversationId: conversationId,
        senderId: senderId,
        body: body,
        createdAt: createdAt,
        fromMe: fromMe,
        clientId: clientId,
        editedAt: editedAt,
        deleted: deleted,
        status: status,
      );

  /// نفس الرسالة بعد ما الخادم أكّدها: الـ [clientId] المحلي بيضل (الخادم ما
  /// بيرجّعه إلا للمرسل، والـ event ممكن يوصل بلاه)
  ChatMessage keepingClientId(String? local) => clientId != null || local == null
      ? this
      : ChatMessage(
          id: id,
          conversationId: conversationId,
          senderId: senderId,
          body: body,
          createdAt: createdAt,
          fromMe: fromMe,
          clientId: local,
          editedAt: editedAt,
          deleted: deleted,
          status: status,
        );
}

/// صفحة رسائل (`MessagePage`): [items] الأقدم أول، [nextBefore] = لتحميل الأقدم
/// (null = وصلنا لأول المحادثة)
@immutable
final class ChatMessagePage {
  const ChatMessagePage({required this.items, required this.nextBefore});

  final List<ChatMessage> items;
  final String? nextBefore;
}
