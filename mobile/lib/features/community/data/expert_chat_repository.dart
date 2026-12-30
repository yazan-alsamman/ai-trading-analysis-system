import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../../../core/network/realtime_client.dart';
import '../models/chat_message.dart';

// ═══════════════════════════════════════════════════════════
// محادثة الخبير (R6c): الخادم دايمًا (docs/chat.md، docs/websocket.md)
// ═══════════════════════════════════════════════════════════
//
// REST للإرسال والتاريخ، والـ WebSocket الوحيد (R5 [RealtimeClient]) للتسليم الحي.
// - `GET /conversations` (تبعك، الأحدث أول، **بلا صفحات** بالعقد)،
//   `POST /conversations {expert_id}` (201 جديدة / 200 موجودة؛ 403 بلا ميزة `chat`
//   أو المحادثة مطفية عند الخبير)، `GET /conversations/{id}`.
// - `GET /conversations/{id}/messages?before&limit` (الأحدث أول، `next_before`).
// - `POST /conversations/{id}/messages {body, client_id}` (نفس `client_id` = نفس
//   الرسالة، 200)؛ `PATCH /messages/{id} {body}` (15 دقيقة)؛ `DELETE /messages/{id}`
//   (tombstone)؛ `POST /conversations/{id}/read {message_id?}`.
// - `POST /conversations/{id}/block` · `/unblock` → `ConversationRead` (أي طرف بيحظر؛
//   يلي حظر بس بيلغي، غيره 403). الإرسال لمحادثة محظورة = 403 بلا `detail.code`.
// - أي 403 = [ChatAccessDeniedException] (مقفولة / للقراءة بس)، ولا مرة crash.
// المحادثة المحاكاة (ردود جاهزة) انحذفت من lib/ (R6c).

/// 403 من أي طلب محادثة: ما في ميزة `chat`، الاشتراك خلص، محظورة، أو أدمن
final class ChatAccessDeniedException implements Exception {
  const ChatAccessDeniedException();
}

abstract interface class ExpertChatRepository {
  /// محادثاتك (كمشترك أو كخبير)، الأحدث أول
  Future<List<ChatConversation>> conversations();

  /// بيفتح (أو بيرجّع) محادثتك مع [expertId]
  Future<ChatConversation> open(String expertId);

  /// محادثة وحدة. null = مش موجودة أو مش إلك (404)
  Future<ChatConversation?> conversation(String conversationId);

  /// صفحة رسائل: الأحدث ([before] null) أو الأقدم من [before]
  Future<ChatMessagePage> messages(ChatConversation conversation, {String? before, int limit = 50});

  /// إرسال. نفس [clientId] مرتين = رسالة وحدة (إعادة المحاولة آمنة)
  Future<ChatMessage> send(ChatConversation conversation, {required String body, required String clientId});

  /// تعديل رسالتك (بالمدة بس، 403 بعدها)
  Future<ChatMessage> edit(ChatConversation conversation, String messageId, String body);

  /// حذف رسالتك (tombstone)
  Future<void> delete(String messageId);

  /// بيحرّك مؤشر قراءتك (لـ [messageId] أو لهلق)
  Future<void> markRead(String conversationId, {String? messageId});

  /// حظر المحادثة (أي طرف) → المحادثة بعد الحظر
  Future<ChatConversation> block(String conversationId);

  /// إلغاء الحظر (يلي حظر بس؛ غيره [ChatAccessDeniedException]) → المحادثة بعده
  Future<ChatConversation> unblock(String conversationId);
}

/// `ConversationRead` → domain (null لو ناقص)
ChatConversation? chatConversationFromJson(Json json) {
  final id = json.string('id');
  final expertId = json.string('expert_id');
  final userId = json.string('user_id');
  final role = ChatRole.fromApi(json.string('my_role'));
  if (id == null || id.isEmpty || expertId == null || userId == null || role == null) return null;
  final other = json.object('other');
  final last = json.object('last_message');
  final excerpt = last?.string('excerpt')?.trim();
  return ChatConversation(
    id: id,
    expertId: expertId,
    userId: userId,
    myRole: role,
    otherId: other?.string('id') ?? '',
    otherName: other?.string('display_name')?.trim() ?? '',
    canSend: json.boolean('can_send') ?? false,
    readOnlyReason: json.string('read_only_reason'),
    unread: (json.integer('unread') ?? 0).clamp(0, 1 << 30),
    lastMessageExcerpt: excerpt == null || excerpt.isEmpty ? null : excerpt,
    lastMessageSenderId: last?.string('sender_id'),
    lastMessageAt: json.dateTime('last_message_at') ?? last?.dateTime('created_at'),
    otherLastReadAt: json.dateTime('other_last_read_at'),
    blocked: json.string('status') == 'blocked',
    blockedByMe: json.string('status') == 'blocked' && (json.boolean('blocked_by_me') ?? false),
  );
}

/// `MessageRead` → domain (null لو ناقص). محذوفة = tombstone ([ChatMessage.deleted]).
ChatMessage? chatMessageFromJson(Json json, {required String myUserId}) {
  final id = json.string('id');
  final conversationId = json.string('conversation_id');
  final senderId = json.string('sender_id');
  final createdAt = json.dateTime('created_at');
  if (id == null || conversationId == null || senderId == null || createdAt == null) return null;
  final deleted = json.boolean('deleted') ?? false;
  final body = json.string('body')?.trim() ?? '';
  if (!deleted && body.isEmpty) return null;
  return ChatMessage(
    id: id,
    conversationId: conversationId,
    senderId: senderId,
    body: deleted ? '' : body,
    createdAt: createdAt,
    fromMe: senderId == myUserId,
    clientId: json.string('client_id'),
    editedAt: json.dateTime('edited_at'),
    deleted: deleted,
  );
}

/// `MessagePage` (الأحدث أول) → صفحة الأقدم أول (null = مش صفحة)
ChatMessagePage? chatMessagePageFromJson(Object? raw, {required String myUserId}) {
  final json = Json.from(raw);
  if (json == null || json.raw['items'] is! List) return null;
  final items = mapValid(json.objects('items'), (j) => chatMessageFromJson(j, myUserId: myUserId));
  final next = json.string('next_before');
  return ChatMessagePage(items: items.reversed.toList(), nextBefore: next == null || next.isEmpty ? null : next);
}

final class ApiExpertChatRepository implements ExpertChatRepository {
  ApiExpertChatRepository(this._client);

  final ApiClient _client;

  static Never _unreadable(String what) => throw ApiException(ApiErrorKind.server, message: '$what not readable');

  /// 403 → [ChatAccessDeniedException]، غيره كما هو
  static Future<T> _guard<T>(Future<T> Function() call) async {
    try {
      return await call();
    } on ApiException catch (e) {
      if (e.kind == ApiErrorKind.forbidden) throw const ChatAccessDeniedException();
      rethrow;
    }
  }

  static String _seg(String id) => Uri.encodeComponent(id);

  ChatConversation _conversation(Object? raw) =>
      switch (Json.from(raw)) { final json? => chatConversationFromJson(json), null => null } ??
      _unreadable('Conversation');

  ChatMessage _message(Object? raw, ChatConversation c) =>
      switch (Json.from(raw)) { final json? => chatMessageFromJson(json, myUserId: c.myId), null => null } ??
      _unreadable('Message');

  @override
  Future<List<ChatConversation>> conversations() => _guard(() => _client.get<List<ChatConversation>>(
        '/conversations',
        decode: (raw) => raw is List
            ? mapValid([for (final r in raw) if (Json.from(r) case final j?) j], chatConversationFromJson)
            : _unreadable('Conversations'),
      ));

  @override
  Future<ChatConversation> open(String expertId) => _guard(() => _client.post<ChatConversation>(
        '/conversations',
        body: {'expert_id': expertId},
        decode: _conversation,
      ));

  @override
  Future<ChatConversation?> conversation(String conversationId) async {
    try {
      return await _guard(() => _client.get<ChatConversation>('/conversations/${_seg(conversationId)}', decode: _conversation));
    } on ApiException catch (e) {
      // 404 = مش موجودة أو مش إلك؛ 422 = معرّف مش UUID
      if (e.kind == ApiErrorKind.notFound || e.statusCode == 422) return null;
      rethrow;
    }
  }

  @override
  Future<ChatMessagePage> messages(ChatConversation conversation, {String? before, int limit = 50}) =>
      _guard(() => _client.get<ChatMessagePage>(
            '/conversations/${_seg(conversation.id)}/messages',
            query: {'limit': limit.clamp(1, 100), if (before != null) 'before': before},
            decode: (raw) => chatMessagePageFromJson(raw, myUserId: conversation.myId) ?? _unreadable('Messages'),
          ));

  @override
  Future<ChatMessage> send(ChatConversation conversation, {required String body, required String clientId}) =>
      _guard(() => _client.post<ChatMessage>(
            '/conversations/${_seg(conversation.id)}/messages',
            body: {'body': body, 'client_id': clientId},
            decode: (raw) => _message(raw, conversation),
          ));

  @override
  Future<ChatMessage> edit(ChatConversation conversation, String messageId, String body) =>
      _guard(() => _client.patch<ChatMessage>(
            '/messages/${_seg(messageId)}',
            body: {'body': body},
            decode: (raw) => _message(raw, conversation),
          ));

  @override
  Future<void> delete(String messageId) =>
      _guard(() => _client.delete<void>('/messages/${_seg(messageId)}', decode: (_) {}));

  @override
  Future<void> markRead(String conversationId, {String? messageId}) => _guard(() => _client.post<void>(
        '/conversations/${_seg(conversationId)}/read',
        body: {if (messageId != null) 'message_id': messageId},
        decode: (_) {},
      ));

  @override
  Future<ChatConversation> block(String conversationId) => _guard(() => _client.post<ChatConversation>(
        '/conversations/${_seg(conversationId)}/block',
        decode: _conversation,
      ));

  @override
  Future<ChatConversation> unblock(String conversationId) => _guard(() => _client.post<ChatConversation>(
        '/conversations/${_seg(conversationId)}/unblock',
        decode: _conversation,
      ));
}

/// حساب تاني = مستودع جديد. دايمًا الخادم (`expertChat` بـ USE_REAL_API ما عاد بينقرا).
final expertChatRepositoryProvider = Provider<ExpertChatRepository>((ref) {
  ref.watch(cacheOwnerProvider);
  return ApiExpertChatRepository(ref.watch(apiClientProvider));
});

// ── التسليم الحي (WebSocket، topic `chat`) ─────────────────────

/// حدث من topic `chat:<id>` (docs/chat.md "WebSocket")
sealed class ChatEvent {
  const ChatEvent();
}

/// `chat_message` (رسالة جديدة، رسالتك كمان من جهاز تاني)
final class ChatMessageEvent extends ChatEvent {
  const ChatMessageEvent(this.message);
  final ChatMessage message;
}

/// `chat_message_updated` (تعديل، أو tombstone)
final class ChatMessageUpdatedEvent extends ChatEvent {
  const ChatMessageUpdatedEvent(this.message);
  final ChatMessage message;
}

/// `chat_read`: [userId] حرّك مؤشر قراءته لـ [readAt]
final class ChatReadEvent extends ChatEvent {
  const ChatReadEvent(this.userId, this.readAt);
  final String userId;
  final DateTime readAt;
}

/// `chat_typing` من [userId] (الطرفين بيوصلهم: تبعك بيتنجاهل)
final class ChatTypingEvent extends ChatEvent {
  const ChatTypingEvent(this.userId);
  final String userId;
}

/// اشتراك جديد بعد انقطاع: يلي انبعت بالنص ضاع → جيب آخر صفحة مرة وحدة
final class ChatResubscribedEvent extends ChatEvent {
  const ChatResubscribedEvent();
}

/// frame من الـ socket → حدث (null = مش لهالمحادثة أو شكل غلط)
@visibleForTesting
ChatEvent? chatEventFromFrame(Map<String, Object?> frame, ChatConversation conversation) {
  final type = frame['type'];
  if (type == kRealtimeResubscribed) return const ChatResubscribedEvent();
  final json = Json(frame);
  final id = json.string('conversation_id');
  if (id != null && id != conversation.id) return null;
  switch (type) {
    case 'chat_message' || 'chat_message_updated':
      final raw = json.object('message');
      final message = raw == null ? null : chatMessageFromJson(raw, myUserId: conversation.myId);
      if (message == null || message.conversationId != conversation.id) return null;
      return type == 'chat_message' ? ChatMessageEvent(message) : ChatMessageUpdatedEvent(message);
    case 'chat_read':
      final user = json.string('user_id');
      final at = json.dateTime('read_at');
      return user == null || at == null ? null : ChatReadEvent(user, at);
    case 'chat_typing':
      final user = json.string('user_id');
      return user == null ? null : ChatTypingEvent(user);
  }
  return null;
}

/// المحادثات الحية فوق [RealtimeClient]: الاستماع = اشتراك بالـ topic (ref-count)،
/// الإلغاء = إلغاؤه. بيتسمع بس وشاشة المحادثة (أو لوحة الخبير) مفتوحة.
class ChatRealtime {
  ChatRealtime(this._client);

  final RealtimeClient _client;

  Stream<ChatEvent> events(ChatConversation conversation) => _client
      .topic(RealtimeTopic.chat(conversation.id))
      .map((frame) => chatEventFromFrame(frame, conversation))
      .where((e) => e != null)
      .cast<ChatEvent>();

  /// `{"op":"typing"}` (التقنين عند المتصل). false = ما انبعت (ما في اتصال)
  bool typing(String conversationId) => _client.sendTyping(conversationId);
}

/// null = ما في WebSocket (`realtime` مش مفعّل أو ما في حساب): ولا تحديث حي، ولا polling
final chatRealtimeProvider = Provider<ChatRealtime?>((ref) {
  final client = ref.watch(realtimeClientProvider);
  return client == null ? null : ChatRealtime(client);
});
