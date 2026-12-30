// R6c: an in-memory chat server for tests (the simulated chat with canned
// replies is deleted from lib/). Rows have the exact server shape
// (`ConversationRead` / `MessageRead` / `MessagePage`, docs/chat.md) and pass
// through the real parsers. Never the real network.

import 'dart:async';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/realtime_client.dart';
import 'package:trading_app/features/community/data/expert_chat_repository.dart';
import 'package:trading_app/features/community/models/chat_message.dart';

import 'fake_realtime.dart';

/// The signed-in user in `testScope`
const kTestUserId = 'test-user';

/// `ConversationRead`
Map<String, Object?> fakeConversationRow({
  required String id,
  required String expertId,
  String userId = kTestUserId,
  String myRole = 'subscriber',
  String otherName = 'Lina Haddad',
  bool canSend = true,
  int unread = 0,
  String? lastExcerpt,
  String? lastSenderId,
  DateTime? lastAt,
  DateTime? otherLastReadAt,
  bool blocked = false,
  bool blockedByMe = false,
}) =>
    {
      'id': id,
      'expert_id': expertId,
      'user_id': userId,
      'other': {
        'id': myRole == 'expert' ? userId : expertId,
        'display_name': otherName,
        'role': myRole == 'expert' ? 'trader' : 'expert',
      },
      'my_role': myRole,
      'status': blocked ? 'blocked' : 'open',
      'blocked_by_me': blocked && blockedByMe,
      'can_send': canSend && !blocked,
      'read_only_reason': blocked
          ? 'the conversation is blocked'
          : canSend
              ? null
              : 'your subscription with chat has ended (read only)',
      'unread': unread,
      'last_message': lastAt == null
          ? null
          : {'id': 'last-$id', 'sender_id': lastSenderId ?? expertId, 'excerpt': lastExcerpt, 'created_at': lastAt.toIso8601String()},
      'last_message_at': lastAt?.toIso8601String(),
      'other_last_read_at': otherLastReadAt?.toIso8601String(),
      'created_at': '2026-12-01T00:00:00Z',
    };

/// `MessageRead`
Map<String, Object?> fakeMessageRow({
  required String id,
  required String conversationId,
  required String senderId,
  required String body,
  required DateTime at,
  String? clientId,
  DateTime? editedAt,
  bool deleted = false,
}) =>
    {
      'id': id,
      'conversation_id': conversationId,
      'sender_id': senderId,
      'body': deleted ? null : body,
      'attachments': const <Object?>[],
      'client_id': clientId,
      'edited_at': editedAt?.toIso8601String(),
      'deleted': deleted,
      'created_at': at.toUtc().toIso8601String(),
    };

/// The chat server in memory: conversations, messages, access rules, call counters.
class FakeChatServer implements ExpertChatRepository {
  FakeChatServer({DateTime Function()? clock}) : clock = clock ?? (() => DateTime.utc(2026, 12, 11, 12));

  DateTime Function() clock;

  /// id → `ConversationRead`
  final Map<String, Map<String, Object?>> conversationRows = {};

  /// conversation id → `MessageRead` rows, oldest first
  final Map<String, List<Map<String, Object?>>> messageRows = {};

  /// Experts whose chat the user may open (`POST /conversations`); others → 403
  final Set<String> openAllowed = {};

  /// Every call → 403
  bool forbidAll = false;

  /// Sending in a conversation → 403 (subscription ended mid-chat)
  final Set<String> sendForbidden = {};

  int sendFailures = 0;
  Object sendError = const ApiException(ApiErrorKind.network);
  Completer<void>? sendGate;
  Completer<void>? messagesGate;
  Object? messagesError;
  Object? conversationsError;
  Completer<void>? conversationsGate;

  int openCalls = 0;
  int conversationsCalls = 0;
  final List<String?> messagesBefore = [];
  final List<String> sentClientIds = [];
  final List<String> sentBodies = [];
  final List<(String, String?)> readCalls = [];
  final List<String> editedIds = [];
  final List<String> deletedIds = [];

  /// `block` / `unblock` calls, in order (`'block:<id>'`, `'unblock:<id>'`)
  final List<String> blockCalls = [];

  /// The next block / unblock fails with this
  Object? blockError;
  var _next = 1;

  void _guard() {
    if (forbidAll) throw const ChatAccessDeniedException();
  }

  /// Adds a conversation (and its messages, oldest first)
  Map<String, Object?> addConversation(Map<String, Object?> row, [List<Map<String, Object?>> messages = const []]) {
    conversationRows[row['id']! as String] = row;
    messageRows[row['id']! as String] = [...messages];
    return row;
  }

  /// [count] messages from the expert, one minute apart, ending at [end]
  List<Map<String, Object?>> history(String conversationId, String senderId, int count, {DateTime? end}) {
    final last = end ?? clock().subtract(const Duration(minutes: 1));
    return [
      for (var i = 0; i < count; i++)
        fakeMessageRow(
          id: 'h$conversationId-$i',
          conversationId: conversationId,
          senderId: senderId,
          body: 'Message $i',
          at: last.subtract(Duration(minutes: count - 1 - i)),
        ),
    ];
  }

  /// A new message written on the server (the other side), returned as a row for a WS frame
  Map<String, Object?> serverMessage(String conversationId, String senderId, String body, {DateTime? at}) {
    final row = fakeMessageRow(
      id: 'srv-${_next++}',
      conversationId: conversationId,
      senderId: senderId,
      body: body,
      at: at ?? clock(),
    );
    messageRows.putIfAbsent(conversationId, () => []).add(row);
    return row;
  }

  ChatConversation _conv(Map<String, Object?> row) => chatConversationFromJson(Json(row))!;

  @override
  Future<List<ChatConversation>> conversations() async {
    conversationsCalls++;
    _guard();
    if (conversationsGate case final g?) await g.future;
    if (conversationsError case final e?) {
      conversationsError = null;
      throw e;
    }
    return [for (final r in conversationRows.values) _conv(r)];
  }

  @override
  Future<ChatConversation> open(String expertId) async {
    openCalls++;
    _guard();
    if (!openAllowed.contains(expertId)) throw const ChatAccessDeniedException();
    for (final r in conversationRows.values) {
      if (r['expert_id'] == expertId && r['my_role'] == 'subscriber') return _conv(r);
    }
    return _conv(addConversation(fakeConversationRow(id: 'conv-$expertId', expertId: expertId)));
  }

  @override
  Future<ChatConversation?> conversation(String conversationId) async {
    _guard();
    final row = conversationRows[conversationId];
    return row == null ? null : _conv(row);
  }

  @override
  Future<ChatMessagePage> messages(ChatConversation conversation, {String? before, int limit = 50}) async {
    messagesBefore.add(before);
    _guard();
    if (messagesGate case final g?) await g.future;
    if (messagesError case final e?) {
      messagesError = null;
      throw e;
    }
    final all = messageRows[conversation.id] ?? const [];
    var end = all.length;
    if (before != null) {
      final i = all.indexWhere((m) => m['id'] == before);
      end = i < 0 ? 0 : i;
    }
    final start = end - limit < 0 ? 0 : end - limit;
    final newestFirst = all.sublist(start, end).reversed.toList();
    return chatMessagePageFromJson(
      {'items': newestFirst, 'next_before': start > 0 ? all[start]['id'] : null},
      myUserId: conversation.myId,
    )!;
  }

  @override
  Future<ChatMessage> send(ChatConversation conversation, {required String body, required String clientId}) async {
    sentClientIds.add(clientId);
    sentBodies.add(body);
    _guard();
    if (sendGate case final g?) await g.future;
    if (sendFailures > 0) {
      sendFailures--;
      throw sendError;
    }
    if (sendForbidden.contains(conversation.id)) throw const ChatAccessDeniedException();
    // blocked: no new messages from anyone (403, no detail.code)
    if (conversationRows[conversation.id]?['status'] == 'blocked') throw const ChatAccessDeniedException();
    final rows = messageRows.putIfAbsent(conversation.id, () => []);
    for (final r in rows) {
      // the same client_id again = the first message (idempotent, 200)
      if (r['client_id'] == clientId) return chatMessageFromJson(Json(r), myUserId: conversation.myId)!;
    }
    final row = fakeMessageRow(
      id: 'sent-${_next++}',
      conversationId: conversation.id,
      senderId: conversation.myId,
      body: body.trim(),
      at: clock(),
      clientId: clientId,
    );
    rows.add(row);
    return chatMessageFromJson(Json(row), myUserId: conversation.myId)!;
  }

  Map<String, Object?> _row(String messageId) {
    for (final rows in messageRows.values) {
      for (final r in rows) {
        if (r['id'] == messageId) return r;
      }
    }
    throw const ApiException(ApiErrorKind.notFound, statusCode: 404);
  }

  @override
  Future<ChatMessage> edit(ChatConversation conversation, String messageId, String body) async {
    editedIds.add(messageId);
    _guard();
    final row = _row(messageId);
    final at = DateTime.parse(row['created_at']! as String);
    if (clock().difference(at) >= kChatEditWindow) throw const ChatAccessDeniedException();
    row['body'] = body.trim();
    row['edited_at'] = clock().toIso8601String();
    return chatMessageFromJson(Json(row), myUserId: conversation.myId)!;
  }

  @override
  Future<void> delete(String messageId) async {
    deletedIds.add(messageId);
    _guard();
    final row = _row(messageId);
    row['deleted'] = true;
    row['body'] = null;
  }

  /// The other side blocks the conversation on the server (no event reaches the app)
  void blockByOther(String conversationId) => conversationRows[conversationId]!
    ..['status'] = 'blocked'
    ..['blocked_by_me'] = false
    ..['can_send'] = false
    ..['read_only_reason'] = 'the conversation is blocked';

  Map<String, Object?> _blockable(String conversationId) {
    _guard();
    if (blockError case final e?) {
      blockError = null;
      throw e;
    }
    return conversationRows[conversationId] ?? (throw const ApiException(ApiErrorKind.notFound, statusCode: 404));
  }

  @override
  Future<ChatConversation> block(String conversationId) async {
    blockCalls.add('block:$conversationId');
    final row = _blockable(conversationId)
      ..['status'] = 'blocked'
      ..['blocked_by_me'] = true
      ..['can_send'] = false
      ..['read_only_reason'] = 'the conversation is blocked';
    return _conv(row);
  }

  @override
  Future<ChatConversation> unblock(String conversationId) async {
    blockCalls.add('unblock:$conversationId');
    final row = _blockable(conversationId);
    if (row['status'] != 'blocked') return _conv(row);
    // only the side that blocked unblocks
    if (row['blocked_by_me'] != true) throw const ChatAccessDeniedException();
    row
      ..['status'] = 'open'
      ..['blocked_by_me'] = false
      ..['can_send'] = true
      ..['read_only_reason'] = null;
    return _conv(row);
  }

  @override
  Future<void> markRead(String conversationId, {String? messageId}) async {
    readCalls.add((conversationId, messageId));
    final row = conversationRows[conversationId];
    if (row != null) row['unread'] = 0;
  }
}

/// A real [RealtimeClient] on a fake socket and a manual clock (R5 fakes)
final class FakeChatSocket {
  FakeChatSocket() {
    client = RealtimeClient(
      url: 'wss://api.test.invalid/ws/market',
      connector: connector.call,
      accessToken: () async => 'access-token',
      refreshTokens: (_) async => throw StateError('no refresh in chat tests'),
      timers: timers,
      random: const FixedRandom(),
      log: (_) {},
    );
  }

  final FakeRealtimeTimers timers = FakeRealtimeTimers();
  late final FakeRealtimeConnector connector = FakeRealtimeConnector(timers: timers);
  late final RealtimeClient client;

  FakeRealtimeChannel get channel => connector.last;

  /// The topics the app subscribed to on the live socket (`chat:<id>`)
  Set<String> get topics => client.activeTopics;

  /// A frame from the server on the current socket
  Future<void> push(Map<String, Object?> frame) async {
    channel.push(frame);
    await flushRealtime();
  }

  Future<void> message(String conversationId, Map<String, Object?> row, {String type = 'chat_message'}) => push({
        'type': type,
        'topic': 'chat:$conversationId',
        'conversation_id': conversationId,
        'message': row,
      });

  Future<void> typing(String conversationId, String userId) => push({
        'type': 'chat_typing',
        'topic': 'chat:$conversationId',
        'conversation_id': conversationId,
        'user_id': userId,
      });

  Future<void> read(String conversationId, String userId, DateTime at) => push({
        'type': 'chat_read',
        'topic': 'chat:$conversationId',
        'conversation_id': conversationId,
        'user_id': userId,
        'read_at': at.toUtc().toIso8601String(),
      });

  /// The `typing` ops the app sent
  List<Map<String, Object?>> get typingOps => [
        for (final c in connector.channels)
          for (final o in c.ops)
            if (o['op'] == 'typing') o,
      ];

  /// The server drops the socket; the client reconnects after its backoff
  Future<void> dropAndReconnect() async {
    channel.serverClose(1006);
    await flushRealtime();
    await timers.elapse(const Duration(seconds: 2));
  }

  void dispose() => client.dispose();
}
