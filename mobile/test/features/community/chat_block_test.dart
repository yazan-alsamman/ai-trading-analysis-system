// حظر / إلغاء حظر محادثة الخبير (POST /conversations/{id}/block · /unblock): الـ DTO
// (`status` + `blocked_by_me`)، الـ repository على fake Dio، الـ ViewModel (حظر،
// إلغاء، الطرف التاني حظر، الإرسال لمحادثة محظورة = 403 → إعادة قراءة)، والشاشة
// (قائمة الرأس، التأكيد، البانر بدل حقل الكتابة)، و"محظورة" بسطر المحادثات.

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/community/data/expert_chat_repository.dart';
import 'package:trading_app/features/community/models/chat_message.dart';
import 'package:trading_app/features/community/view_models/expert_chat_view_model.dart';
import 'package:trading_app/features/community/views/expert_chat_screen.dart';
import 'package:trading_app/features/community/views/expert_dashboard_screen.dart';
import 'package:trading_app/features/community/widgets/chat_bubble.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_chat.dart';
import '../../helpers/fake_experts.dart';
import '../../helpers/test_app.dart';
import 'experts_chat_widgets_test.dart' show chat, openChat, typeAndSend, waitFor;

const _conv = 'conv-$kLinaId';

/// المحادثة مع لينا (مفتوحة، فيها رسالتين) قبل ما تنفتح الشاشة
Future<void> _openWith(
  WidgetTester tester, {
  bool blocked = false,
  bool blockedByMe = false,
  String locale = 'en',
  String theme = 'light',
}) async {
  await openChat(tester, history: 2, locale: locale, theme: theme);
  // الشاشة فتحت المحادثة؛ الحالة المطلوبة عالخادم وبعدين قراءة جديدة
  if (blocked) {
    if (blockedByMe) {
      await chat.block(_conv);
      chat.blockCalls.clear();
    } else {
      chat.blockByOther(_conv);
    }
    ProviderScope.containerOf(tester.element(find.byType(ExpertChatScreen)))
        .invalidate(expertChatViewModelProvider(const ChatTarget.expert(kLinaId)));
    await waitFor(tester);
  }
}

ProviderContainer _container(WidgetTester tester) =>
    ProviderScope.containerOf(tester.element(find.byType(ExpertChatScreen)));

ExpertChatState _state(WidgetTester tester) =>
    _container(tester).read(expertChatViewModelProvider(const ChatTarget.expert(kLinaId))).requireValue;

Future<void> _menuItem(WidgetTester tester, String label) async {
  await tester.tap(find.byTooltip('Chat options'));
  await tester.pumpAndSettle();
  // "Unblock" بالقائمة فوق البانر: آخر واحد = بند القائمة
  await tester.tap(find.text(label).last);
  await tester.pumpAndSettle();
}

void main() {
  final en = AppLocalizations(const Locale('en'));

  test('every block key exists in en and ar', () {
    const keys = [
      'chatOptions', 'chatBlock', 'chatUnblock', 'chatBlockTitle', 'chatBlockBody', 'chatBlockConfirm',
      'chatBlockedByMe', 'chatBlockedByOther', 'chatBlockedLabel', 'chatBlockedDone', 'chatUnblockedDone',
      'chatUnblockNotAllowed',
    ];
    for (final lang in ['en', 'ar']) {
      expect(AppLocalizations.keysFor(lang).containsAll(keys), isTrue, reason: lang);
    }
  });

  group('DTO', () {
    test('status blocked + blocked_by_me → who blocked; open ignores a stray blocked_by_me', () {
      ChatConversation parse(Map<String, Object?> extra) =>
          chatConversationFromJson(Json({...fakeConversationRow(id: 'c', expertId: 'e'), ...extra}))!;
      final mine = parse({'status': 'blocked', 'blocked_by_me': true, 'can_send': false});
      expect((mine.blocked, mine.blockedByMe, mine.blockedByOther, mine.canSend), (true, true, false, false));
      final theirs = parse({'status': 'blocked', 'blocked_by_me': false, 'can_send': false});
      expect((theirs.blocked, theirs.blockedByOther), (true, true));
      final open = parse({'status': 'open', 'blocked_by_me': true});
      expect((open.blocked, open.blockedByMe), (false, false));
    });
  });

  group('ApiExpertChatRepository (fake Dio)', () {
    test('POST /block and /unblock → the conversation; 403 on unblock → ChatAccessDeniedException', () async {
      final adapter = FakeApiAdapter((o) => switch ((o.method, o.uri.path)) {
            ('POST', '/api/v1/conversations/c1/block') => FakeReply(200, {
                ...fakeConversationRow(id: 'c1', expertId: 'e'),
                'status': 'blocked',
                'blocked_by_me': true,
                'can_send': false,
              }),
            ('POST', '/api/v1/conversations/c1/unblock') => FakeReply(200, fakeConversationRow(id: 'c1', expertId: 'e')),
            _ => const FakeReply(403, {'detail': 'Only the side that blocked can unblock'}),
          });
      final repo = ApiExpertChatRepository(fakeApiClient(adapter));
      final blocked = await repo.block('c1');
      expect((blocked.blocked, blocked.blockedByMe), (true, true));
      expect(adapter.requests.last.method, 'POST');
      final open = await repo.unblock('c1');
      expect(open.blocked, isFalse);
      await expectLater(repo.unblock('c2'), throwsA(isA<ChatAccessDeniedException>()));
    });
  });

  group('screen', () {
    testWidgets('Block: confirm dialog → banner "You blocked this chat · Unblock", no composer; Unblock restores it',
        (tester) async {
      await _openWith(tester);
      expect(find.byType(TextField), findsOneWidget);
      await _menuItem(tester, 'Block chat');
      expect(find.text('Block this chat?'), findsOneWidget);
      expect(find.text('Neither side can send messages until it is unblocked.'), findsOneWidget);
      // Cancel: ما بينبعت شي
      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();
      expect(chat.blockCalls, isEmpty);

      await _menuItem(tester, 'Block chat');
      await tester.tap(find.widgetWithText(TextButton, 'Block'));
      await waitFor(tester);
      expect(chat.blockCalls, ['block:$_conv']);
      expect(find.text('You blocked this chat'), findsOneWidget);
      expect(find.byType(TextField), findsNothing);
      expect(_state(tester).access, ChatAccess.readOnly);

      // من البانر
      await tester.tap(find.widgetWithText(TextButton, 'Unblock'));
      await waitFor(tester);
      expect(chat.blockCalls, ['block:$_conv', 'unblock:$_conv']);
      expect(find.text('You blocked this chat'), findsNothing);
      expect(find.byType(TextField), findsOneWidget);
      expect(_state(tester).access, ChatAccess.open);
    });

    testWidgets('Unblock from the header menu when you blocked', (tester) async {
      await _openWith(tester, blocked: true, blockedByMe: true);
      expect(find.text('You blocked this chat'), findsOneWidget);
      await _menuItem(tester, 'Unblock');
      expect(chat.blockCalls, ['unblock:$_conv']);
      expect(find.byType(TextField), findsOneWidget);
    });

    testWidgets('blocked by the other side: a banner without Unblock, no menu, nothing to send', (tester) async {
      await _openWith(tester, blocked: true);
      expect(find.text('This chat is blocked by the other side'), findsOneWidget);
      expect(find.widgetWithText(TextButton, 'Unblock'), findsNothing);
      expect(find.byTooltip('Chat options'), findsNothing);
      expect(find.byType(TextField), findsNothing);
      // الـ ViewModel كمان ما بيبعت إلغاء من هالطرف
      final vm = _container(tester).read(expertChatViewModelProvider(const ChatTarget.expert(kLinaId)).notifier);
      expect(await vm.unblock(), ChatActionResult.notAllowed);
      expect(chat.blockCalls, isEmpty);
    });

    testWidgets('send to a chat the other side just blocked: 403 → "Not sent", then the blocked banner', (tester) async {
      await _openWith(tester);
      chat.blockByOther(_conv);
      await typeAndSend(tester, 'Are you there?');
      await waitFor(tester);
      expect(chat.sentBodies, ['Are you there?']);
      final mine = tester.widgetList<ChatBubble>(find.byType(ChatBubble)).where((b) => b.message.fromMe).single;
      expect(mine.message.status, ChatMessageStatus.failed);
      expect(mine.onRetry, isNull, reason: 'no Try again on a blocked chat');
      expect(find.text('This chat is blocked by the other side'), findsOneWidget);
      expect(find.byType(TextField), findsNothing);
    });

    testWidgets('unblock refused by the server (403): calm snackbar, the state is re-read', (tester) async {
      await _openWith(tester, blocked: true, blockedByMe: true);
      // عالخادم الطرف التاني صار هو يلي حاظر (التطبيق لسّا ما عرف)
      chat.blockByOther(_conv);
      await tester.tap(find.widgetWithText(TextButton, 'Unblock'));
      await waitFor(tester);
      expect(find.text(en.chatUnblockNotAllowed), findsOneWidget);
      expect(find.text('This chat is blocked by the other side'), findsOneWidget);
    });

    testWidgets('offline / server error: nothing changes and a snackbar says why', (tester) async {
      await _openWith(tester);
      _container(tester).read(networkStatusProvider.notifier).set(NetworkStatus.offline);
      await tester.pump();
      await _menuItem(tester, 'Block chat');
      await tester.tap(find.widgetWithText(TextButton, 'Block'));
      await waitFor(tester);
      expect(chat.blockCalls, isEmpty);
      expect(find.text(en.chatActionOffline), findsOneWidget);

      _container(tester).read(networkStatusProvider.notifier).set(NetworkStatus.online);
      chat.blockError = const ApiException(ApiErrorKind.server, statusCode: 500);
      await tester.pump();
      await _menuItem(tester, 'Block chat');
      await tester.tap(find.widgetWithText(TextButton, 'Block'));
      await waitFor(tester);
      expect(find.text(en.chatActionFailed), findsOneWidget);
      expect(find.byType(TextField), findsOneWidget);
    });

    testWidgets('Arabic + dark + text scale 2.0: menu, dialog and banner fit', (tester) async {
      tester.platformDispatcher.textScaleFactorTestValue = 2.0;
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
      await _openWith(tester, locale: 'ar', theme: 'dark');
      await tester.tap(find.byTooltip('خيارات المحادثة'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('حظر المحادثة'));
      await tester.pumpAndSettle();
      expect(find.text('حظر هذه المحادثة؟'), findsOneWidget);
      expect(find.text('لن يتمكن أي طرف من إرسال رسائل حتى يُلغى الحظر.'), findsOneWidget);
      await tester.tap(find.widgetWithText(TextButton, 'حظر'));
      await waitFor(tester);
      expect(find.text('هذه المحادثة محظورة من جهتك'), findsOneWidget);
      expect(find.widgetWithText(TextButton, 'إلغاء الحظر'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  });

  group('conversations list', () {
    for (final locale in ['en', 'ar']) {
      testWidgets('$locale: a blocked conversation shows the small "Blocked" label (and in its semantics)',
          (tester) async {
        usePhoneSize(tester);
        ChatConversation row({bool blocked = false}) => chatConversationFromJson(Json(fakeConversationRow(
              id: blocked ? 'b' : 'o',
              expertId: 'e',
              myRole: 'expert',
              otherName: blocked ? 'Blocked One' : 'Open One',
              blocked: blocked,
              blockedByMe: blocked,
            )))!;
        await tester.pumpWidget(await testScope(
          TestApp(
            home: Scaffold(
              body: Column(children: [ConversationRow(conversation: row(blocked: true)), ConversationRow(conversation: row())]),
            ),
          ),
          locale: locale,
          prefs: {themeModeStorageKey: 'dark'},
        ));
        await tester.pumpAndSettle();
        final label = locale == 'en' ? 'Blocked' : 'محظورة';
        expect(find.text(label), findsOneWidget);
        final blocked = find.ancestor(of: find.text(label), matching: find.byType(ConversationRow));
        expect(find.descendant(of: blocked, matching: find.text('Blocked One')), findsOneWidget);
        expect(find.bySemanticsLabel(RegExp(label)), findsOneWidget);
      });
    }
  });
}
