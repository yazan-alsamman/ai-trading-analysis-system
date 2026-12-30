import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../data/expert_chat_repository.dart';
import '../models/chat_message.dart';

/// محادثات المشتركين مع الخبير الداخل (لوحة الخبير + شارة "Expert dashboard"
/// بالـ Profile). `GET /conversations` (بلا صفحات بالعقد: كل القائمة، الأحدث
/// أول)، بس يلي دورك فيها `expert` (محادثاتك كمشترك عند خبير تاني مش هون).
///
/// - مش autoDispose: الشارة واللوحة بيقروا نفس الحالة؛ حساب تاني = مستودع جديد
///   = بناء جديد.
/// - [refresh]: السحب للتحديث، فتح اللوحة، إعادة اتصال الـ socket. طلبين بنفس
///   الوقت = طلب واحد. فشل مع قائمة قديمة = القديمة بتضل.
/// - حي (واللوحة مفتوحة بس، [expertConversationsLiveProvider]): رسالة جديدة بتحدّث
///   سطرها (آخر رسالة، الوقت، غير المقروء) وبتطلّعه لفوق.
class ExpertConversationsViewModel extends AsyncNotifier<List<ChatConversation>> {
  Future<void>? _refreshing;

  static List<ChatConversation> _mine(List<ChatConversation> all) => [
        for (final c in all)
          if (c.myRole == ChatRole.expert) c,
      ];

  @override
  Future<List<ChatConversation>> build() async => _mine(await ref.watch(expertChatRepositoryProvider).conversations());

  Future<void> refresh() => _refreshing ??= _refresh().whenComplete(() => _refreshing = null);

  Future<void> _refresh() async {
    if (state.isLoading && !state.hasValue) {
      try {
        await future;
      } catch (_) {}
      return;
    }
    try {
      state = AsyncData(_mine(await ref.read(expertChatRepositoryProvider).conversations()));
    } catch (e, st) {
      if (!state.hasValue) state = AsyncError<List<ChatConversation>>(e, st);
    }
  }

  /// المحادثة انفتحت / انقرت: ما في غير مقروء (الخادم تحرّك مؤشره)
  void markReadLocally(String conversationId) {
    final list = state.valueOrNull;
    if (list == null) return;
    if (!list.any((c) => c.id == conversationId && c.unread > 0)) return;
    state = AsyncData([
      for (final c in list) c.id == conversationId ? c.copyWith(unread: 0) : c,
    ]);
  }

  /// المحادثة تغيّرت من شاشتها (حظر / إلغاء): سطرها بياخد الحالة الجديدة
  void replaceLocally(ChatConversation conversation) {
    final list = state.valueOrNull;
    if (list == null || !list.any((c) => c.id == conversation.id)) return;
    state = AsyncData([
      for (final c in list)
        c.id == conversation.id
            ? ChatConversation(
                id: c.id,
                expertId: c.expertId,
                userId: c.userId,
                myRole: c.myRole,
                otherId: c.otherId,
                otherName: c.otherName,
                canSend: conversation.canSend,
                readOnlyReason: conversation.readOnlyReason,
                unread: c.unread,
                lastMessageExcerpt: c.lastMessageExcerpt,
                lastMessageSenderId: c.lastMessageSenderId,
                lastMessageAt: c.lastMessageAt,
                otherLastReadAt: c.otherLastReadAt,
                blocked: conversation.blocked,
                blockedByMe: conversation.blockedByMe,
              )
            : c,
    ]);
  }

  /// رسالة حيّة بـ [conversationId]: سطرها بيتحدّث وبيطلع أول القائمة
  void applyMessage(String conversationId, ChatMessage message) {
    final list = state.valueOrNull;
    if (list == null) return;
    final i = list.indexWhere((c) => c.id == conversationId);
    if (i < 0) return;
    final row = list[i];
    // نفس الرسالة مرتين (حدث + إعادة) ما بتعدّ مرتين
    final known = row.lastMessageAt != null && !message.createdAt.isAfter(row.lastMessageAt!);
    if (known) return;
    final updated = row.copyWith(
      lastMessageExcerpt: message.deleted ? null : message.body,
      clearExcerpt: message.deleted,
      lastMessageSenderId: message.senderId,
      lastMessageAt: message.createdAt,
      unread: message.fromMe ? row.unread : row.unread + 1,
    );
    state = AsyncData([updated, for (final (j, c) in list.indexed) if (j != i) c]);
  }
}

final expertConversationsProvider =
    AsyncNotifierProvider<ExpertConversationsViewModel, List<ChatConversation>>(ExpertConversationsViewModel.new);

/// مجموع الرسائل غير المقروءة (null = لسّا ما انقرت / فشلت)
final expertUnreadCountProvider = Provider<int?>((ref) {
  final list = ref.watch(expertConversationsProvider).valueOrNull;
  if (list == null) return null;
  return list.fold<int>(0, (sum, c) => sum + c.unread);
});

/// أكتر عدد محادثات بيتسمعلها حي من اللوحة (السيرفر: 50 topic لكل اتصال)
const int kExpertDashboardLiveConversations = 20;

/// حي واللوحة مفتوحة: اشتراك `chat` لأحدث [kExpertDashboardLiveConversations]
/// محادثة. رسالة جديدة → [ExpertConversationsViewModel.applyMessage]؛ إعادة اتصال
/// → [ExpertConversationsViewModel.refresh] مرة وحدة. بيتسكّر مع اللوحة.
final expertConversationsLiveProvider = Provider.autoDispose<void>((ref) {
  final realtime = ref.watch(chatRealtimeProvider);
  if (realtime == null) return;
  final subscriptions = <String, StreamSubscription<ChatEvent>>{};
  var refreshQueued = false;

  void sync(List<ChatConversation> list) {
    final wanted = {for (final c in list.take(kExpertDashboardLiveConversations)) c.id: c};
    for (final id in subscriptions.keys.toList()) {
      if (!wanted.containsKey(id)) subscriptions.remove(id)?.cancel();
    }
    for (final c in wanted.values) {
      subscriptions.putIfAbsent(
        c.id,
        () => realtime.events(c).listen((event) {
          final vm = ref.read(expertConversationsProvider.notifier);
          switch (event) {
            case ChatMessageEvent(:final message):
              vm.applyMessage(c.id, message);
            case ChatResubscribedEvent():
              // كل المحادثات بتوصلها بنفس اللحظة: قراءة وحدة
              if (refreshQueued) return;
              refreshQueued = true;
              scheduleMicrotask(() {
                refreshQueued = false;
                vm.refresh();
              });
            default:
              break;
          }
        }),
      );
    }
  }

  ref.listen<AsyncValue<List<ChatConversation>>>(
    expertConversationsProvider,
    (_, next) {
      if (next.valueOrNull case final list?) sync(list);
    },
    fireImmediately: true,
  );
  ref.onDispose(() {
    for (final s in subscriptions.values) {
      s.cancel();
    }
    subscriptions.clear();
  });
});
