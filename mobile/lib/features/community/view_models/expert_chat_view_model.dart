import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../../../core/data/uuid.dart';
import '../data/expert_chat_repository.dart';
import '../data/experts_repository.dart';
import '../models/chat_message.dart';
import 'expert_conversations_view_model.dart';
import 'expert_subscriptions_view_model.dart';

/// أول تحميل للمحادثة بدون اتصال - بترجع تحمّل لحالها لما يرجع
final class ChatOfflineException implements Exception {
  const ChatOfflineException();
}

/// منين انفتحت المحادثة: ملف خبير (المشترك: `POST /conversations`) أو محادثة
/// معروفة (لوحة الخبير، إشعار `chat_message`: `GET /conversations/{id}`)
@immutable
final class ChatTarget {
  const ChatTarget.expert(String this.expertId) : conversationId = null;
  const ChatTarget.conversation(String this.conversationId) : expertId = null;

  final String? expertId;
  final String? conversationId;

  @override
  bool operator ==(Object other) =>
      other is ChatTarget && other.expertId == expertId && other.conversationId == conversationId;

  @override
  int get hashCode => Object.hash(expertId, conversationId);

  @override
  String toString() => expertId != null ? 'ChatTarget.expert($expertId)' : 'ChatTarget.conversation($conversationId)';
}

/// مفتوحة (إرسال)، للقراءة بس (الاشتراك خلص / `can_send` false)، أو مقفولة
/// (ما في محادثة ولا وصول، أو 403)
enum ChatAccess { open, readOnly, locked }

/// نتيجة "Send" / "Try again": [accepted] = الحقل بيفضى؛ غير هيك المسودة بتضل
enum ChatSendResult { accepted, ignored, offline, locked }

/// نتيجة تعديل / حذف / حظر / إلغاء حظر
enum ChatActionResult { done, offline, notAllowed, failed }

@immutable
final class ExpertChatState {
  const ExpertChatState({
    required this.access,
    this.conversation,
    this.messages = const [],
    this.hasOlder = false,
    this.loadingOlder = false,
    this.olderFailed = false,
    this.otherTyping = false,
  });

  const ExpertChatState.locked() : this(access: ChatAccess.locked);

  final ChatAccess access;
  final ChatConversation? conversation;

  /// الأقدم أول
  final List<ChatMessage> messages;

  /// في رسائل أقدم عالخادم (`next_before`)
  final bool hasOlder;
  final bool loadingOlder;

  /// تحميل الأقدم فشل: سطر "Try again" فوق (ولا إعادة تلقائية)
  final bool olderFailed;

  /// الطرف التاني عم يكتب (`chat_typing`، بيختفي بعد 5 ث)
  final bool otherTyping;

  /// آخر رسالة إلك وصلت للخادم - عليها بس "Read" (من `other_last_read_at` / `chat_read`)
  ChatMessage? get lastSentByMe {
    for (final m in messages.reversed) {
      if (m.fromMe && !m.deleted && m.status == ChatMessageStatus.sent) return m;
    }
    return null;
  }

  bool isReadByOther(ChatMessage message) {
    final at = conversation?.otherLastReadAt;
    return at != null && !at.toUtc().isBefore(message.createdAt.toUtc());
  }

  ExpertChatState copyWith({
    ChatAccess? access,
    ChatConversation? conversation,
    List<ChatMessage>? messages,
    bool? hasOlder,
    bool? loadingOlder,
    bool? olderFailed,
    bool? otherTyping,
  }) =>
      ExpertChatState(
        access: access ?? this.access,
        conversation: conversation ?? this.conversation,
        messages: messages ?? this.messages,
        hasOlder: hasOlder ?? this.hasOlder,
        loadingOlder: loadingOlder ?? this.loadingOlder,
        olderFailed: olderFailed ?? this.olderFailed,
        otherTyping: otherTyping ?? this.otherTyping,
      );
}

/// ساعة المحادثة (مدة التعديل، تقنين "عم يكتب")؛ الاختبارات بتحط ساعة ثابتة
final chatClockProvider = Provider<DateTime Function()>((ref) => DateTime.now);

/// ViewModel محادثة خبير (instance لكل [ChatTarget]، بينحذف لما الشاشة تتسكّر).
///
/// - الوصول (المشترك): اشتراك مش منتهي فيه `chat` + `chat_enabled` عند الخبير →
///   `POST /conversations`. بدونه: محادثة قديمة (من `GET /conversations`) بتنفتح
///   للقراءة بس؛ ما في → مقفولة. أي 403 = مقفولة / للقراءة بس، ولا مرة crash.
/// - التاريخ: آخر 50، والأقدم مرة وحدة لما توصل لفوق (طلب واحد بنفس الوقت).
/// - الإرسال: فورًا "Sending" → "Sent" أو "Not sent" + إعادة بنفس `client_id`.
///   بدون اتصال ما في شي بينبعت والمسودة بتضل.
/// - حي (WebSocket، بس والشاشة مفتوحة): رسالة جديدة بتنضاف مرة وحدة (id /
///   `client_id`)، تعديل / حذف، "Read"، "عم يكتب"؛ بعد إعادة الاتصال آخر صفحة
///   مرة وحدة. ولا polling.
class ExpertChatViewModel extends AutoDisposeFamilyAsyncNotifier<ExpertChatState, ChatTarget> {
  Object? _token;
  StreamSubscription<ChatEvent>? _live;
  final Set<Future<void>> _deliveries = {};
  Future<void>? _olderInFlight;
  Future<void>? _catchUpInFlight;
  Timer? _typingTimer;
  DateTime? _lastTypingSent;

  /// "عم يكتب" بيختفي بعد هالمدة بلا حدث جديد (docs/chat.md: ~5 ث)
  static const Duration typingVisibleFor = Duration(seconds: 5);

  /// أقل مدة بين `typing` وتاني (السيرفر بيرمي الأكتر)
  static const Duration typingThrottle = Duration(seconds: 3);

  static const int pageSize = 50;

  ExpertChatRepository get _repo => ref.read(expertChatRepositoryProvider);

  @override
  Future<ExpertChatState> build(ChatTarget target) async {
    final token = Object();
    _token = token;
    ref.onDispose(() {
      if (_token == token) _token = null;
      _live?.cancel();
      _live = null;
      _typingTimer?.cancel();
      _typingTimer = null;
    });
    final repo = ref.watch(expertChatRepositoryProvider);
    ref.listen(networkStatusProvider, (_, status) {
      if (status == NetworkStatus.online && state.error is ChatOfflineException) ref.invalidateSelf();
    });

    ChatConversation? conversation;
    if (target.expertId case final expertId?) {
      // بيعيد البناء بس لما الوصول يتغيّر (مش مع كل قراءة للاشتراكات)
      final enabled = await ref.watch(expertDetailProvider(expertId).selectAsync((e) => e?.chatEnabled ?? false));
      final perk =
          await ref.watch(expertSubscriptionsProvider.selectAsync((m) => m[expertId]?.allowsChat ?? false));
      if (_token != token) return const ExpertChatState.locked();
      _requireOnline();
      if (enabled && perk) {
        try {
          conversation = await repo.open(expertId);
        } on ChatAccessDeniedException {
          conversation = null;
        }
      }
      // الاشتراك خلص (أو ما في ميزة): محادثة موجودة بتنفتح للقراءة بس
      if (conversation == null) {
        try {
          for (final c in await repo.conversations()) {
            if (c.expertId == expertId && c.myRole == ChatRole.subscriber) {
              conversation = c;
              break;
            }
          }
        } on ChatAccessDeniedException {
          conversation = null;
        }
      }
    } else {
      _requireOnline();
      try {
        conversation = await repo.conversation(target.conversationId!);
      } on ChatAccessDeniedException {
        conversation = null;
      }
    }
    if (conversation == null || _token != token) return const ExpertChatState.locked();

    final ChatMessagePage page;
    try {
      page = await repo.messages(conversation, limit: pageSize);
    } on ChatAccessDeniedException {
      return const ExpertChatState.locked();
    }
    if (_token != token) return const ExpertChatState.locked();

    _nextBefore = page.nextBefore;
    _listenLive(conversation);
    if (conversation.unread > 0 && page.items.isNotEmpty) _markRead(conversation, page.items.last.id);
    return ExpertChatState(
      access: conversation.canSend ? ChatAccess.open : ChatAccess.readOnly,
      conversation: conversation,
      messages: page.items,
      hasOlder: page.nextBefore != null,
    );
  }

  String? _nextBefore;

  void _requireOnline() {
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) throw const ChatOfflineException();
  }

  bool get _offline => ref.read(networkStatusProvider) == NetworkStatus.offline;
  DateTime _now() => ref.read(chatClockProvider)();

  /// كل الإرسالات الجارية خلصت (للاختبارات)
  @visibleForTesting
  Future<void> get idle => Future.wait(_deliveries.toList());

  // ── حي ────────────────────────────────────────────────────

  void _listenLive(ChatConversation conversation) {
    _live?.cancel();
    final realtime = ref.read(chatRealtimeProvider);
    if (realtime == null) return;
    _live = realtime.events(conversation).listen(_onEvent);
  }

  void _onEvent(ChatEvent event) {
    final current = state.valueOrNull;
    final conversation = current?.conversation;
    if (current == null || conversation == null) return;
    switch (event) {
      case ChatMessageEvent(:final message):
        _merge([message]);
        if (!message.fromMe) {
          _setTyping(false);
          _markRead(conversation, message.id);
        }
      case ChatMessageUpdatedEvent(:final message):
        _merge([message]);
      case ChatReadEvent(:final userId, :final readAt):
        if (userId == conversation.myId) return;
        final before = conversation.otherLastReadAt;
        if (before != null && !readAt.isAfter(before)) return;
        state = AsyncData(current.copyWith(conversation: conversation.copyWith(otherLastReadAt: readAt)));
      case ChatTypingEvent(:final userId):
        if (userId != conversation.myId) _setTyping(true);
      case ChatResubscribedEvent():
        _catchUp(conversation);
    }
  }

  void _setTyping(bool typing) {
    _typingTimer?.cancel();
    _typingTimer = null;
    final current = state.valueOrNull;
    if (current == null) return;
    if (typing) {
      _typingTimer = ref.read(realtimeTimersProvider).after(typingVisibleFor, () => _setTyping(false));
    }
    if (current.otherTyping != typing) state = AsyncData(current.copyWith(otherTyping: typing));
  }

  /// بعد إعادة الاتصال: آخر صفحة مرة وحدة (طلب واحد بنفس الوقت)، بلا تكرار
  void _catchUp(ChatConversation conversation) {
    if (_catchUpInFlight != null) return;
    final token = _token;
    _catchUpInFlight = () async {
      try {
        final page = await _repo.messages(conversation, limit: pageSize);
        if (token == null || _token != token) return;
        _merge(page.items);
        final last = page.items.isEmpty ? null : page.items.last;
        if (last != null && !last.fromMe) _markRead(conversation, last.id);
      } on ChatAccessDeniedException {
        if (token != null && _token == token) _toReadOnly();
      } catch (_) {
        // الصفحة الجاية / الحدث الجاي بيكمّل
      } finally {
        _catchUpInFlight = null;
      }
    }();
  }

  void _markRead(ChatConversation conversation, String messageId) {
    _repo.markRead(conversation.id, messageId: messageId).catchError((Object _) {});
    if (ref.exists(expertConversationsProvider)) {
      ref.read(expertConversationsProvider.notifier).markReadLocally(conversation.id);
    }
  }

  /// "عم يكتب" من عندك: `typing` مرة كل 3 ث على الأكتر، والمحادثة مفتوحة للإرسال
  void typing() {
    final current = state.valueOrNull;
    final conversation = current?.conversation;
    if (current == null || conversation == null || current.access != ChatAccess.open) return;
    final now = _now();
    final last = _lastTypingSent;
    if (last != null && now.difference(last) < typingThrottle) return;
    if (ref.read(chatRealtimeProvider)?.typing(conversation.id) ?? false) _lastTypingSent = now;
  }

  // ── الأقدم ────────────────────────────────────────────────

  /// الصفحة الأقدم مرة وحدة (طلب ماشي = ما في تاني؛ فشل = "Try again" بس)
  Future<void> loadOlder() {
    final current = state.valueOrNull;
    final conversation = current?.conversation;
    if (current == null || conversation == null || !current.hasOlder || current.olderFailed) {
      return Future.value();
    }
    return _olderInFlight ??= _loadOlder(conversation).whenComplete(() => _olderInFlight = null);
  }

  /// "Try again" بعد فشل الأقدم
  Future<void> retryOlder() {
    final current = state.valueOrNull;
    if (current == null || !current.olderFailed) return Future.value();
    state = AsyncData(current.copyWith(olderFailed: false));
    return loadOlder();
  }

  Future<void> _loadOlder(ChatConversation conversation) async {
    final token = _token;
    final before = _nextBefore;
    state = AsyncData(state.requireValue.copyWith(loadingOlder: true));
    try {
      final page = await _repo.messages(conversation, before: before, limit: pageSize);
      if (token == null || _token != token) return;
      _nextBefore = page.nextBefore;
      final current = state.requireValue;
      final known = {for (final m in current.messages) m.id};
      final older = [for (final m in page.items) if (!known.contains(m.id)) m];
      state = AsyncData(current.copyWith(
        messages: [...older, ...current.messages],
        hasOlder: page.nextBefore != null,
        loadingOlder: false,
      ));
    } catch (_) {
      if (token == null || _token != token) return;
      state = AsyncData(state.requireValue.copyWith(loadingOlder: false, olderFailed: true));
    }
  }

  // ── الإرسال ───────────────────────────────────────────────

  ChatSendResult send(String text) {
    final current = state.valueOrNull;
    final conversation = current?.conversation;
    if (current == null || conversation == null || current.access != ChatAccess.open) return ChatSendResult.locked;
    final body = text.trim();
    if (body.isEmpty || body.length > kChatMessageMaxLength) return ChatSendResult.ignored;
    // ضغطة تانية والأولى لسّا عم تنبعت بنفس النص = نفس الرسالة
    if (current.messages.any((m) => m.fromMe && m.status == ChatMessageStatus.sending && m.body == body)) {
      return ChatSendResult.ignored;
    }
    if (_offline) return ChatSendResult.offline;
    final clientId = uuidV4();
    final pending = ChatMessage(
      id: 'local-$clientId',
      conversationId: conversation.id,
      senderId: conversation.myId,
      body: body,
      createdAt: _now().toUtc(),
      fromMe: true,
      clientId: clientId,
      status: ChatMessageStatus.sending,
    );
    state = AsyncData(current.copyWith(messages: [...current.messages, pending]));
    _deliver(conversation, pending);
    return ChatSendResult.accepted;
  }

  /// "Try again" على رسالة ما انبعتت - نفس `client_id`
  ChatSendResult retry(String clientId) {
    final current = state.valueOrNull;
    final conversation = current?.conversation;
    if (current == null || conversation == null || current.access != ChatAccess.open) return ChatSendResult.locked;
    ChatMessage? failed;
    for (final m in current.messages) {
      if (m.clientId == clientId && m.status == ChatMessageStatus.failed) failed = m;
    }
    if (failed == null) return ChatSendResult.ignored;
    if (_offline) return ChatSendResult.offline;
    _replace(failed.withStatus(ChatMessageStatus.sending));
    _deliver(conversation, failed);
    return ChatSendResult.accepted;
  }

  void _deliver(ChatConversation conversation, ChatMessage pending) {
    final token = _token;
    late final Future<void> delivery;
    delivery = () async {
      try {
        final sent = await _repo.send(conversation, body: pending.body, clientId: pending.clientId!);
        if (token != null && _token == token) _merge([sent.keepingClientId(pending.clientId)]);
      } on ChatAccessDeniedException {
        // الاشتراك خلص بالنص، أو المحادثة انحظرت: للقراءة بس، ورسالتك "Not sent".
        // الـ 403 ما بيقول ليش: المحادثة بتنقرا من جديد (بانر "محظورة" إذا انحظرت)
        if (token != null && _token == token) {
          _markFailed(pending.clientId!);
          _toReadOnly();
          _reloadConversation(conversation.id);
        }
      } on Object {
        if (token != null && _token == token) _markFailed(pending.clientId!);
      } finally {
        _deliveries.remove(delivery);
      }
    }();
    _deliveries.add(delivery);
  }

  /// `GET /conversations/{id}` بعد 403: الحالة الحقيقية (محظورة / الاشتراك خلص).
  /// فشل = بتضل للقراءة بس.
  void _reloadConversation(String conversationId) {
    final token = _token;
    _repo.conversation(conversationId).then((fresh) {
      if (fresh != null && token != null && _token == token) _applyConversation(fresh);
    }, onError: (Object _) {});
  }

  /// محادثة جديدة من الخادم (حظر / إلغاء / إعادة قراءة): الوصول من `can_send`،
  /// و"Read" ما بيرجع لورا
  void _applyConversation(ChatConversation fresh) {
    final current = state.valueOrNull;
    final old = current?.conversation;
    if (current == null || old == null || current.access == ChatAccess.locked) return;
    final readAt = old.otherLastReadAt;
    final merged = readAt != null && (fresh.otherLastReadAt == null || fresh.otherLastReadAt!.isBefore(readAt))
        ? fresh.copyWith(otherLastReadAt: readAt)
        : fresh;
    state = AsyncData(current.copyWith(
      conversation: merged,
      access: merged.canSend ? ChatAccess.open : ChatAccess.readOnly,
      otherTyping: merged.blocked ? false : null,
    ));
    if (ref.exists(expertConversationsProvider)) {
      ref.read(expertConversationsProvider.notifier).replaceLocally(merged);
    }
  }

  // ── حظر ───────────────────────────────────────────────────

  /// حظر المحادثة (بعد التأكيد بالشاشة). محظورة أصلًا = ما في طلب.
  Future<ChatActionResult> block() => _setBlocked(true);

  /// إلغاء الحظر: إنت يلي حظرت بس. الطرف التاني حظر = [ChatActionResult.notAllowed]
  /// بلا طلب؛ الخادم رفض (403) = المحادثة بتنقرا من جديد.
  Future<ChatActionResult> unblock() => _setBlocked(false);

  bool _blocking = false;

  Future<ChatActionResult> _setBlocked(bool on) async {
    final current = state.valueOrNull;
    final conversation = current?.conversation;
    if (current == null || conversation == null || current.access == ChatAccess.locked) return ChatActionResult.failed;
    if (conversation.myRole == ChatRole.admin) return ChatActionResult.notAllowed;
    if (on && conversation.blocked) return conversation.blockedByMe ? ChatActionResult.done : ChatActionResult.notAllowed;
    if (!on && !conversation.blocked) return ChatActionResult.done;
    if (!on && !conversation.blockedByMe) return ChatActionResult.notAllowed;
    if (_blocking) return ChatActionResult.failed;
    if (_offline) return ChatActionResult.offline;
    final token = _token;
    _blocking = true;
    try {
      final fresh = on ? await _repo.block(conversation.id) : await _repo.unblock(conversation.id);
      if (token != null && _token == token) _applyConversation(fresh);
      return ChatActionResult.done;
    } on ChatAccessDeniedException {
      if (token != null && _token == token) _reloadConversation(conversation.id);
      return ChatActionResult.notAllowed;
    } on ApiException catch (e) {
      return e.isOffline ? ChatActionResult.offline : ChatActionResult.failed;
    } catch (_) {
      return ChatActionResult.failed;
    } finally {
      _blocking = false;
    }
  }

  void _toReadOnly() {
    final current = state.valueOrNull;
    if (current == null || current.access != ChatAccess.open) return;
    state = AsyncData(current.copyWith(access: ChatAccess.readOnly));
  }

  // ── تعديل / حذف ───────────────────────────────────────────

  bool canEdit(ChatMessage message) => message.canEditAt(_now());

  Future<ChatActionResult> edit(String messageId, String text) async {
    final current = state.valueOrNull;
    final conversation = current?.conversation;
    final message = current?.messages.where((m) => m.id == messageId).firstOrNull;
    if (current == null || conversation == null || message == null) return ChatActionResult.failed;
    final body = text.trim();
    if (body.isEmpty || body.length > kChatMessageMaxLength) return ChatActionResult.failed;
    if (!canEdit(message)) return ChatActionResult.notAllowed;
    if (body == message.body) return ChatActionResult.done;
    if (_offline) return ChatActionResult.offline;
    final token = _token;
    try {
      final updated = await _repo.edit(conversation, messageId, body);
      if (token != null && _token == token) _merge([updated.keepingClientId(message.clientId)]);
      return ChatActionResult.done;
    } on ChatAccessDeniedException {
      return ChatActionResult.notAllowed;
    } on ApiException catch (e) {
      return e.isOffline ? ChatActionResult.offline : ChatActionResult.failed;
    } catch (_) {
      return ChatActionResult.failed;
    }
  }

  Future<ChatActionResult> delete(String messageId) async {
    final current = state.valueOrNull;
    final message = current?.messages.where((m) => m.id == messageId).firstOrNull;
    if (current == null || message == null || !message.canDelete) return ChatActionResult.notAllowed;
    if (_offline) return ChatActionResult.offline;
    final token = _token;
    try {
      await _repo.delete(messageId);
      if (token != null && _token == token) {
        _replace(ChatMessage(
          id: message.id,
          conversationId: message.conversationId,
          senderId: message.senderId,
          body: '',
          createdAt: message.createdAt,
          fromMe: message.fromMe,
          clientId: message.clientId,
          deleted: true,
        ));
      }
      return ChatActionResult.done;
    } on ChatAccessDeniedException {
      return ChatActionResult.notAllowed;
    } on ApiException catch (e) {
      return e.isOffline ? ChatActionResult.offline : ChatActionResult.failed;
    } catch (_) {
      return ChatActionResult.failed;
    }
  }

  // ── القائمة ───────────────────────────────────────────────

  /// رسائل جديدة أو محدّثة: نفس الـ id أو نفس `client_id` = نفس الرسالة (ولا
  /// مرة مكرّرة)، والترتيب بالوقت
  void _merge(List<ChatMessage> incoming) {
    final current = state.valueOrNull;
    if (current == null || current.conversation == null || incoming.isEmpty) return;
    final list = [...current.messages];
    for (final message in incoming) {
      final i = list.indexWhere(
        (m) => m.id == message.id || (message.clientId != null && m.clientId == message.clientId),
      );
      if (i >= 0) {
        list[i] = message.keepingClientId(list[i].clientId);
      } else {
        list.add(message);
      }
    }
    list.sort((a, b) => a.createdAt.compareTo(b.createdAt));
    state = AsyncData(current.copyWith(messages: list));
  }

  void _replace(ChatMessage message) {
    final current = state.valueOrNull;
    if (current == null) return;
    state = AsyncData(current.copyWith(messages: [
      for (final m in current.messages)
        m.id == message.id || (message.clientId != null && m.clientId == message.clientId) ? message : m,
    ]));
  }

  void _markFailed(String clientId) {
    final current = state.valueOrNull;
    if (current == null || current.conversation == null) return;
    state = AsyncData(current.copyWith(messages: [
      for (final m in current.messages)
        m.clientId == clientId && m.status == ChatMessageStatus.sending ? m.withStatus(ChatMessageStatus.failed) : m,
    ]));
  }
}

final expertChatViewModelProvider =
    AsyncNotifierProvider.autoDispose.family<ExpertChatViewModel, ExpertChatState, ChatTarget>(ExpertChatViewModel.new);
