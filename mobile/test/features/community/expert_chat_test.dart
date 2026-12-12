// R6c (بدل اختبارات المحادثة المحاكاة T2): المحادثة الحقيقية - DTO (`ConversationRead`
// / `MessageRead` / `MessagePage`)، `ApiExpertChatRepository` على fake Dio (المسارات،
// الأجسام، 403 → مقفولة)، UUID v4، أحداث الـ WebSocket، والـ ViewModel: قاعدة الوصول،
// فتح / إنشاء، صفحات الأقدم (مرة وحدة)، إرسال + إعادة بنفس `client_id`، بدون اتصال،
// تعديل / حذف، حي (إضافة مرة وحدة، إعادة اتصال = جلب واحد، "عم يكتب" + تقنين 3 ث، Read).

import 'dart:math';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/data/uuid.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/core/network/realtime_client.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/features/community/data/expert_chat_repository.dart';
import 'package:trading_app/features/community/data/expert_subscriptions_repository.dart';
import 'package:trading_app/features/community/data/experts_repository.dart';
import 'package:trading_app/features/community/models/chat_message.dart';
import 'package:trading_app/features/community/view_models/expert_chat_view_model.dart';
import 'package:trading_app/features/community/view_models/expert_subscriptions_view_model.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_chat.dart';
import '../../helpers/fake_experts.dart';
import '../../helpers/fake_realtime.dart';
import '../../helpers/test_app.dart';

final _uuid = RegExp(r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$');
final _now = DateTime.utc(2026, 12, 11, 12);
const _conv = 'conv-expert-1';

void main() {
  group('DTOs', () {
    test('ConversationRead → domain: my id from my_role; incomplete → null', () {
      final sub = chatConversationFromJson(Json(fakeConversationRow(
        id: 'c1',
        expertId: 'e1',
        userId: 'u1',
        unread: 3,
        lastExcerpt: 'Here is the plan',
        lastSenderId: 'e1',
        lastAt: _now,
        otherLastReadAt: _now,
      )))!;
      expect((sub.id, sub.myRole, sub.myId, sub.otherName, sub.unread), ('c1', ChatRole.subscriber, 'u1', 'Lina Haddad', 3));
      expect((sub.lastMessageExcerpt, sub.lastMessageIsMine, sub.lastMessageAt, sub.otherLastReadAt),
          ('Here is the plan', false, _now, _now));
      final expert = chatConversationFromJson(Json(fakeConversationRow(id: 'c2', expertId: 'e1', myRole: 'expert')))!;
      expect(expert.myId, 'e1');
      final readOnly = chatConversationFromJson(Json(fakeConversationRow(id: 'c3', expertId: 'e1', canSend: false)))!;
      expect(readOnly.canSend, isFalse);
      expect(chatConversationFromJson(const Json({'id': 'c1'})), isNull);
    });

    test('MessageRead: mine vs other by sender_id; tombstone kept as deleted; edited; incomplete → null', () {
      Map<String, Object?> row({String sender = 'me', String body = 'Hi', bool deleted = false, DateTime? edited}) =>
          fakeMessageRow(id: 'm1', conversationId: 'c1', senderId: sender, body: body, at: _now, clientId: 'abc', editedAt: edited, deleted: deleted);
      final mine = chatMessageFromJson(Json(row()), myUserId: 'me')!;
      expect((mine.fromMe, mine.clientId, mine.status, mine.createdAt, mine.edited), (true, 'abc', ChatMessageStatus.sent, _now, false));
      expect(chatMessageFromJson(Json(row(sender: 'expert-1')), myUserId: 'me')!.fromMe, isFalse);
      final tomb = chatMessageFromJson(Json(row(deleted: true)), myUserId: 'me')!;
      expect((tomb.deleted, tomb.body, tomb.edited), (true, '', false));
      expect(chatMessageFromJson(Json(row(edited: _now)), myUserId: 'me')!.edited, isTrue);
      expect(chatMessageFromJson(Json(row(body: '   ')), myUserId: 'me'), isNull);
      expect(chatMessageFromJson(Json({...row(), 'created_at': null}), myUserId: 'me'), isNull);
    });

    test('MessagePage (newest first) → oldest first + next_before', () {
      final page = chatMessagePageFromJson({
        'items': [
          fakeMessageRow(id: 'm2', conversationId: 'c', senderId: 'e', body: 'B', at: _now),
          fakeMessageRow(id: 'm1', conversationId: 'c', senderId: 'e', body: 'A', at: _now.subtract(const Duration(minutes: 1))),
        ],
        'next_before': 'm1',
      }, myUserId: 'me')!;
      expect(page.items.map((m) => m.id), ['m1', 'm2']);
      expect(page.nextBefore, 'm1');
      expect(chatMessagePageFromJson({'items': [], 'next_before': null}, myUserId: 'me')!.nextBefore, isNull);
      expect(chatMessagePageFromJson({'nope': 1}, myUserId: 'me'), isNull);
    });

    test('uuidV4: version 4 / variant bits, unique, from a secure random by default', () {
      final ids = {for (var i = 0; i < 200; i++) uuidV4()};
      expect(ids, hasLength(200));
      expect(ids.every(_uuid.hasMatch), isTrue);
      expect(uuidV4(Random(1)), uuidV4(Random(1)));
    });

    test('WebSocket frames → events; another conversation and unknown types are ignored', () {
      final c = chatConversationFromJson(Json(fakeConversationRow(id: _conv, expertId: 'expert-1')))!;
      final msg = fakeMessageRow(id: 'm1', conversationId: _conv, senderId: 'expert-1', body: 'Hi', at: _now);
      expect(chatEventFromFrame({'type': 'chat_message', 'conversation_id': _conv, 'message': msg}, c), isA<ChatMessageEvent>());
      expect(chatEventFromFrame({'type': 'chat_message_updated', 'conversation_id': _conv, 'message': msg}, c),
          isA<ChatMessageUpdatedEvent>());
      final read = chatEventFromFrame(
          {'type': 'chat_read', 'conversation_id': _conv, 'user_id': 'expert-1', 'read_at': _now.toIso8601String()}, c);
      expect((read! as ChatReadEvent).readAt, _now);
      expect((chatEventFromFrame({'type': 'chat_typing', 'conversation_id': _conv, 'user_id': 'expert-1'}, c)! as ChatTypingEvent).userId,
          'expert-1');
      expect(chatEventFromFrame({'type': kRealtimeResubscribed}, c), isA<ChatResubscribedEvent>());
      expect(chatEventFromFrame({'type': 'chat_message', 'conversation_id': 'other', 'message': msg}, c), isNull);
      expect(chatEventFromFrame({'type': 'candle', 'conversation_id': _conv}, c), isNull);
    });
  });

  group('ApiExpertChatRepository (fake Dio)', () {
    late FakeApiAdapter adapter;
    late ApiExpertChatRepository repo;
    final c = chatConversationFromJson(Json(fakeConversationRow(id: _conv, expertId: 'expert-1')))!;

    setUp(() {
      adapter = FakeApiAdapter((_) => const FakeReply(500));
      repo = ApiExpertChatRepository(fakeApiClient(adapter));
    });

    test('paths and bodies follow docs/chat.md', () async {
      final msg = fakeMessageRow(id: 'm1', conversationId: _conv, senderId: kTestUserId, body: 'Hi', at: _now, clientId: 'cid');
      adapter.handler = (o) => switch ((o.method, o.uri.path)) {
            ('GET', '/api/v1/conversations') => FakeReply(200, [fakeConversationRow(id: _conv, expertId: 'expert-1'), {'broken': true}]),
            ('POST', '/api/v1/conversations') => FakeReply(201, fakeConversationRow(id: _conv, expertId: 'expert-1')),
            ('GET', '/api/v1/conversations/$_conv') => FakeReply(200, fakeConversationRow(id: _conv, expertId: 'expert-1')),
            ('GET', '/api/v1/conversations/$_conv/messages') => FakeReply(200, {'items': [msg], 'next_before': null}),
            ('POST', '/api/v1/conversations/$_conv/messages') => FakeReply(201, msg),
            ('PATCH', '/api/v1/messages/m1') => FakeReply(200, {...msg, 'body': 'Edited', 'edited_at': _now.toIso8601String()}),
            ('DELETE', '/api/v1/messages/m1') => const FakeReply(204),
            ('POST', '/api/v1/conversations/$_conv/read') => const FakeReply(200, {'ok': true}),
            _ => const FakeReply(404, {'detail': 'nope'}),
          };
      expect(await repo.conversations(), hasLength(1));
      expect((await repo.open('expert-1')).id, _conv);
      expect(adapter.requests.last.data, {'expert_id': 'expert-1'});
      expect((await repo.conversation(_conv))!.id, _conv);
      final page = await repo.messages(c, before: 'm9', limit: 50);
      expect(page.items.single.fromMe, isTrue);
      expect(adapter.requests.last.uri.queryParameters, {'limit': '50', 'before': 'm9'});
      expect((await repo.send(c, body: 'Hi', clientId: 'cid')).clientId, 'cid');
      expect(adapter.requests.last.data, {'body': 'Hi', 'client_id': 'cid'});
      expect((await repo.edit(c, 'm1', 'Edited')).edited, isTrue);
      expect(adapter.requests.last.data, {'body': 'Edited'});
      await repo.delete('m1');
      expect(adapter.requests.last.method, 'DELETE');
      await repo.markRead(_conv, messageId: 'm1');
      expect(adapter.requests.last.data, {'message_id': 'm1'});
    });

    test('a 403 from any call → ChatAccessDeniedException; an unknown conversation → null', () async {
      adapter.handler = (o) => o.uri.path.endsWith('/missing')
          ? const FakeReply(404, {'detail': 'Conversation not found'})
          : const FakeReply(403, {'detail': 'No chat perk'});
      await expectLater(repo.open('expert-1'), throwsA(isA<ChatAccessDeniedException>()));
      await expectLater(repo.messages(c), throwsA(isA<ChatAccessDeniedException>()));
      await expectLater(repo.send(c, body: 'Hi', clientId: 'x'), throwsA(isA<ChatAccessDeniedException>()));
      await expectLater(repo.edit(c, 'm1', 'x'), throwsA(isA<ChatAccessDeniedException>()));
      expect(await repo.conversation('missing'), isNull);
    });
  });

  group('ExpertChatViewModel', () {
    late ProviderContainer container;
    late FakeChatServer server;
    late FakeExpertSubscriptionsRepository subscriptions;
    late FakeExpertsRepository experts;
    late FakeChatSocket socket;
    late DateTime clock;
    const lina = ChatTarget.expert(kLinaId);

    setUp(() async {
      SharedPreferences.setMockInitialValues({});
      FlutterSecureStorage.setMockInitialValues({});
      final prefs = await SharedPreferences.getInstance();
      clock = _now;
      server = FakeChatServer(clock: () => clock);
      subscriptions = FakeExpertSubscriptionsRepository();
      experts = FakeExpertsRepository();
      socket = FakeChatSocket();
      container = ProviderContainer(overrides: [
        connectivityOverride(),
        sharedPreferencesProvider.overrideWithValue(prefs),
        expertsRepositoryProvider.overrideWithValue(experts),
        expertSubscriptionsRepositoryProvider.overrideWithValue(subscriptions),
        expertChatRepositoryProvider.overrideWithValue(server),
        chatRealtimeProvider.overrideWithValue(ChatRealtime(socket.client)),
        realtimeTimersProvider.overrideWithValue(socket.timers),
        chatClockProvider.overrideWithValue(() => clock),
      ]);
      addTearDown(() {
        container.dispose();
        socket.dispose();
      });
    });

    /// اشتراك فعّال عند لينا فيه `chat` (الخادم بيسمح بالفتح)
    Future<void> subscribe({String status = 'active'}) async {
      subscriptions.grant(kLinaId, status: status);
      server.openAllowed.add(kLinaId);
      await container.read(expertSubscriptionsProvider.notifier).refresh();
    }

    Future<ProviderSubscription<AsyncValue<ExpertChatState>>> open([ChatTarget target = lina]) async {
      final sub = container.listen(expertChatViewModelProvider(target), (_, __) {});
      await container.read(expertChatViewModelProvider(target).future);
      await flushRealtime();
      return sub;
    }

    ExpertChatViewModel vm([ChatTarget target = lina]) => container.read(expertChatViewModelProvider(target).notifier);
    ExpertChatState state([ChatTarget target = lina]) => container.read(expertChatViewModelProvider(target)).requireValue;
    List<ChatMessage> messages([ChatTarget target = lina]) => state(target).messages;

    group('access', () {
      test('chat perk + chat_enabled → open: one POST /conversations, history loaded', () async {
        await subscribe();
        server.addConversation(fakeConversationRow(id: _conv, expertId: kLinaId), server.history(_conv, kLinaId, 2));
        await open();
        expect(state().access, ChatAccess.open);
        expect(server.openCalls, 1);
        expect(messages().map((m) => m.body), ['Message 0', 'Message 1']);
      });

      test('no subscription with the chat perk → locked, nothing opened, nothing sent', () async {
        await open();
        expect(state().access, ChatAccess.locked);
        expect(server.openCalls, 0);
        expect(vm().send('Hi'), ChatSendResult.locked);
        expect(server.sentClientIds, isEmpty);
      });

      test('a plan without the chat perk → locked', () async {
        subscriptions.rows.add(fakeSubscriptionRow(perks: const {'premium_posts': true, 'chat': false, 'signals_feed': false}));
        server.openAllowed.add(kLinaId);
        await open();
        expect(state().access, ChatAccess.locked);
        expect(server.openCalls, 0);
      });

      test('chat turned off by the expert (chat_enabled false) → locked even with the perk', () async {
        experts.rows.first['chat_enabled'] = false;
        await subscribe();
        await open();
        expect(state().access, ChatAccess.locked);
        expect(server.openCalls, 0);
      });

      test('the subscription ended: the existing conversation opens READ-ONLY with its history', () async {
        subscriptions.rows.add(fakeSubscriptionRow(status: 'expired'));
        server.addConversation(fakeConversationRow(id: _conv, expertId: kLinaId, canSend: false), server.history(_conv, kLinaId, 3));
        await open();
        expect(state().access, ChatAccess.readOnly);
        expect(messages(), hasLength(3));
        expect(vm().send('Still there?'), ChatSendResult.locked);
        expect(server.sentClientIds, isEmpty);
      });

      test('a 403 from every chat call → locked, never an error', () async {
        await subscribe();
        server.forbidAll = true;
        await open();
        expect(container.read(expertChatViewModelProvider(lina)).hasError, isFalse);
        expect(state().access, ChatAccess.locked);
      });

      test('open by conversation id (dashboard, notification); unknown or 403 → locked', () async {
        server.addConversation(
          fakeConversationRow(id: 'conv-x', expertId: 'test-user', userId: 'trader-9', myRole: 'expert', otherName: 'Omar Trader'),
          server.history('conv-x', 'trader-9', 1),
        );
        const target = ChatTarget.conversation('conv-x');
        await open(target);
        expect(state(target).access, ChatAccess.open);
        expect(state(target).conversation!.myRole, ChatRole.expert);
        expect(messages(target).single.fromMe, isFalse);
        const missing = ChatTarget.conversation('missing');
        await open(missing);
        expect(state(missing).access, ChatAccess.locked);
      });

      test('offline on the first load → offline error; back online reloads by itself', () async {
        await subscribe();
        container.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
        container.listen(expertChatViewModelProvider(lina), (_, __) {});
        await expectLater(container.read(expertChatViewModelProvider(lina).future), throwsA(isA<ChatOfflineException>()));
        container.read(networkStatusProvider.notifier).set(NetworkStatus.online);
        await container.read(expertChatViewModelProvider(lina).future);
        expect(state().access, ChatAccess.open);
      });
    });

    group('history', () {
      test('newest page first; older loaded once (no duplicate in-flight request, no loop)', () async {
        await subscribe();
        server.addConversation(fakeConversationRow(id: _conv, expertId: kLinaId), server.history(_conv, kLinaId, 120));
        await open();
        expect(messages(), hasLength(50));
        expect(messages().last.body, 'Message 119');
        expect(state().hasOlder, isTrue);
        await Future.wait([vm().loadOlder(), vm().loadOlder(), vm().loadOlder()]);
        expect(server.messagesBefore, [null, 'h$_conv-70']);
        expect(messages(), hasLength(100));
        expect(messages().first.body, 'Message 20');
        await vm().loadOlder();
        expect(messages(), hasLength(120));
        expect(state().hasOlder, isFalse);
        expect(messages().map((m) => m.id).toSet(), hasLength(120), reason: 'no duplicates');
        await vm().loadOlder();
        expect(server.messagesBefore, hasLength(3), reason: 'at the start: no more requests');
      });

      test('a failed older page shows "Try again" and never retries by itself', () async {
        await subscribe();
        server.addConversation(fakeConversationRow(id: _conv, expertId: kLinaId), server.history(_conv, kLinaId, 60));
        await open();
        server.messagesError = const ApiException(ApiErrorKind.network);
        await vm().loadOlder();
        expect(state().olderFailed, isTrue);
        await vm().loadOlder();
        expect(server.messagesBefore, hasLength(2));
        await vm().retryOlder();
        expect(state().olderFailed, isFalse);
        expect(messages(), hasLength(60));
      });
    });

    group('send', () {
      setUp(() async {
        await subscribe();
        server.addConversation(fakeConversationRow(id: _conv, expertId: kLinaId));
      });

      test('"Sending" at once, then "Sent"; client_id is a UUID v4; a double tap sends one message', () async {
        await open();
        expect(vm().send('  How do you read gold today?  '), ChatSendResult.accepted);
        expect(vm().send('How do you read gold today?'), ChatSendResult.ignored);
        expect(messages().single.status, ChatMessageStatus.sending);
        expect(messages().single.body, 'How do you read gold today?');
        await vm().idle;
        expect(messages().single.status, ChatMessageStatus.sent);
        expect(server.sentClientIds.single, matches(_uuid));
        expect(messages().single.clientId, server.sentClientIds.single);
      });

      test('failure → "Not sent"; Try again reuses the same client_id; the server keeps one message', () async {
        await open();
        server.sendFailures = 1;
        vm().send('Hello');
        await vm().idle;
        final failed = messages().single;
        expect(failed.status, ChatMessageStatus.failed);
        expect(vm().retry(failed.clientId!), ChatSendResult.accepted);
        await vm().idle;
        expect(messages().single.status, ChatMessageStatus.sent);
        expect(server.sentClientIds, [failed.clientId, failed.clientId]);
        expect(server.messageRows[_conv], hasLength(1));
      });

      test('offline: nothing is sent and nothing is added (the screen keeps the draft); retry offline is refused', () async {
        await open();
        server.sendFailures = 1;
        vm().send('Will fail');
        await vm().idle;
        container.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
        expect(vm().send('Hi'), ChatSendResult.offline);
        expect(vm().retry(messages().single.clientId!), ChatSendResult.offline);
        expect(messages().single.status, ChatMessageStatus.failed);
        expect(server.sentClientIds, hasLength(1));
      });

      test('empty or longer than the server limit (4000) → ignored', () async {
        await open();
        expect(vm().send('   '), ChatSendResult.ignored);
        expect(vm().send('a' * (kChatMessageMaxLength + 1)), ChatSendResult.ignored);
        expect(kChatMessageMaxLength, 4000);
        expect(server.sentClientIds, isEmpty);
      });

      test('a 403 while sending (subscription ended) → "Not sent" and the chat becomes read-only', () async {
        await open();
        server.sendForbidden.add(_conv);
        vm().send('Hello');
        await vm().idle;
        expect(messages().single.status, ChatMessageStatus.failed);
        expect(state().access, ChatAccess.readOnly);
      });
    });

    group('edit / delete', () {
      setUp(() async {
        await subscribe();
        server.addConversation(fakeConversationRow(id: _conv, expertId: kLinaId));
      });

      test('edit within 15 minutes → "Edited"; after the window → not allowed, nothing sent', () async {
        await open();
        vm().send('Frist try');
        await vm().idle;
        final id = messages().single.id;
        expect(vm().canEdit(messages().single), isTrue);
        expect(await vm().edit(id, 'First try'), ChatActionResult.done);
        expect(messages().single.body, 'First try');
        expect(messages().single.edited, isTrue);
        clock = clock.add(const Duration(minutes: 15));
        expect(vm().canEdit(messages().single), isFalse);
        expect(await vm().edit(id, 'Too late'), ChatActionResult.notAllowed);
        expect(server.editedIds, [id]);
      });

      test('delete → tombstone ("Message deleted"), the request is sent once', () async {
        await open();
        vm().send('Oops');
        await vm().idle;
        final id = messages().single.id;
        expect(await vm().delete(id), ChatActionResult.done);
        expect(messages().single.deleted, isTrue);
        expect(server.deletedIds, [id]);
        expect(await vm().delete(id), ChatActionResult.notAllowed, reason: 'already deleted');
      });

      test('offline: edit and delete are refused, nothing changes', () async {
        await open();
        vm().send('Hello');
        await vm().idle;
        container.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
        expect(await vm().edit(messages().single.id, 'Changed'), ChatActionResult.offline);
        expect(await vm().delete(messages().single.id), ChatActionResult.offline);
        expect(messages().single.body, 'Hello');
      });
    });

    group('realtime', () {
      setUp(() async {
        await subscribe();
        server.addConversation(fakeConversationRow(id: _conv, expertId: kLinaId), server.history(_conv, kLinaId, 1));
      });

      test('subscribes to chat:<id> only while the chat is open', () async {
        final sub = await open();
        expect(socket.topics, {'chat:$_conv'});
        expect(socket.channel.ops.where((o) => o['op'] == 'subscribe').single,
            {'op': 'subscribe', 'topic': 'chat', 'conversation_id': _conv});
        sub.close();
        // autoDispose بيصير بدورة الـ event loop الجاية
        await Future<void>.delayed(Duration.zero);
        await flushRealtime();
        expect(socket.topics, isEmpty);
        expect(socket.channel.ops.last, {'op': 'unsubscribe', 'topic': 'chat', 'conversation_id': _conv});
      });

      test('an incoming message is appended once (same id twice, own echo by client_id) and marked read', () async {
        await open();
        final row = server.serverMessage(_conv, kLinaId, 'Gold looks heavy today');
        await socket.message(_conv, row);
        await socket.message(_conv, row);
        expect(messages().where((m) => m.body == 'Gold looks heavy today'), hasLength(1));
        expect(server.readCalls.last, (_conv, row['id']));
        vm().send('Thanks!');
        await vm().idle;
        final mine = server.messageRows[_conv]!.last;
        await socket.message(_conv, mine);
        expect(messages().where((m) => m.body == 'Thanks!'), hasLength(1));
      });

      test('an edit / delete event updates the message in place', () async {
        await open();
        final row = Map<String, Object?>.of(server.messageRows[_conv]!.first);
        await socket.message(_conv, {...row, 'body': 'Changed', 'edited_at': _now.toIso8601String()}, type: 'chat_message_updated');
        expect(messages().single.body, 'Changed');
        expect(messages().single.edited, isTrue);
        await socket.message(_conv, {...row, 'body': null, 'deleted': true}, type: 'chat_message_updated');
        expect(messages().single.deleted, isTrue);
      });

      test('reconnect → exactly one catch-up fetch of the latest page; missed messages appear once', () async {
        await open();
        expect(server.messagesBefore, [null]);
        server.serverMessage(_conv, kLinaId, 'Sent while you were away');
        await socket.dropAndReconnect();
        await flushRealtime();
        expect(server.messagesBefore, [null, null]);
        expect(messages().map((m) => m.body), ['Message 0', 'Sent while you were away']);
        expect(socket.channel.ops.where((o) => o['op'] == 'subscribe'), hasLength(1), reason: 'resubscribed on the new socket');
      });

      test('typing in: "typing…" shows, hides after 5 s; my own typing is ignored', () async {
        await open();
        await socket.typing(_conv, kTestUserId);
        expect(state().otherTyping, isFalse);
        await socket.typing(_conv, kLinaId);
        expect(state().otherTyping, isTrue);
        await socket.timers.elapse(const Duration(seconds: 4));
        expect(state().otherTyping, isTrue);
        await socket.timers.elapse(const Duration(seconds: 2));
        expect(state().otherTyping, isFalse);
      });

      test('typing out: at most one {"op":"typing"} per 3 s', () async {
        await open();
        vm().typing();
        vm().typing();
        clock = clock.add(const Duration(seconds: 2));
        vm().typing();
        expect(socket.typingOps, [{'op': 'typing', 'conversation_id': _conv}]);
        clock = clock.add(const Duration(seconds: 1));
        vm().typing();
        expect(socket.typingOps, hasLength(2));
      });

      test('"Read" only from the contract: other_last_read_at / chat_read on my last message', () async {
        await open();
        vm().send('Did you see this?');
        await vm().idle;
        final mine = state().lastSentByMe!;
        expect(state().isReadByOther(mine), isFalse);
        await socket.read(_conv, kTestUserId, _now.add(const Duration(minutes: 1)));
        expect(state().isReadByOther(mine), isFalse, reason: 'my own read marker');
        await socket.read(_conv, kLinaId, _now.add(const Duration(minutes: 1)));
        expect(state().isReadByOther(mine), isTrue);
      });
    });
  });
}
