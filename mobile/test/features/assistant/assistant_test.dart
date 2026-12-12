// R7b: الشات حقيقي دايمًا (`POST /api/v1/ai/chat`، docs/ai-chat.md). بناء
// الطلب (أسماء الحقول من openapi `AIChatRequest`)، قراءة الجواب والحصة، كل
// خطأ موثّق بنصه، الإرسال + مؤشّر الكتابة (ما في streaming)، Try again، Stop،
// محادثة جديدة + Undo، المحادثة للجلسة بس (ما في endpoints تاريخ)، EN/AR،
// light/dark، الخط 2.0. خوادم وهمية بس (FakeApiAdapter / بالذاكرة).

import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/format/simple_markdown.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/not_advice_notice.dart';
import 'package:trading_app/features/assistant/data/assistant_repository.dart';
import 'package:trading_app/features/assistant/models/assistant_models.dart';
import 'package:trading_app/features/assistant/models/usage_quota.dart';
import 'package:trading_app/features/assistant/view_models/assistant_view_model.dart';
import 'package:trading_app/features/assistant/view_models/chart_quota_view_model.dart';
import 'package:trading_app/features/assistant/views/assistant_screen.dart';
import 'package:trading_app/features/assistant/widgets/chat_messages.dart';
import 'package:trading_app/features/assistant/widgets/quota_line.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_ai_setups.dart' show kTestGoldId;
import '../../helpers/fake_api.dart';
import '../../helpers/fake_assistant.dart';
import '../../helpers/fake_instrument_resolver.dart';
import '../../helpers/test_app.dart';

final _reset = nextUtcMidnight(kTestNow);
UsageQuota _quota({int limit = 30, int used = 4}) =>
    UsageQuota(limit: limit, used: used, remaining: limit - used, resetsAt: _reset);

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));

Future<ProviderContainer> _pump(
  WidgetTester tester, {
  FakeAssistantRepository? chat,
  String locale = 'en',
  String theme = 'light',
  List<Override> overrides = const [],
}) async {
  usePhoneSize(tester);
  await tester.pumpWidget(await testScope(
    const TestApp(home: AssistantScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: {'XAU/USD': kTestGoldId})),
      ...assistantOverrides(chat: chat ?? FakeAssistantRepository(quotaValue: _quota())),
      ...overrides,
    ],
  ));
  await tester.pumpAndSettle();
  return ProviderScope.containerOf(tester.element(find.byType(AssistantScreen)));
}

/// النقاط بتلف (الحلقة الوحيدة) فما في pumpAndSettle وهي ظاهرة
Future<void> _settleReply(WidgetTester tester) async {
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 50));
  await tester.pumpAndSettle();
}

Future<void> _type(WidgetTester tester, String text) async {
  await tester.enterText(find.byType(TextField), text);
  await tester.pump();
}

Future<void> _send(WidgetTester tester, String text) async {
  await _type(tester, text);
  // الزر بالأيقونة (التلميح مترجم)
  await tester.tap(find.byIcon(Icons.arrow_upward_rounded));
  await _settleReply(tester);
}

void main() {
  // ── Request building (openapi AIChatRequest) ───────────────────

  group('request building', () {
    test('field names: messages[{role, content}], language, instrument_id only when known', () {
      final body = ApiAssistantRepository.requestBody(
        turns: const [ChatTurn.user('Hi'), ChatTurn.assistant('Hello'), ChatTurn.user('Gold?')],
        language: 'ar',
        instrumentId: kTestGoldId,
      );
      expect(body.keys, unorderedEquals(['messages', 'language', 'instrument_id']));
      expect(body['messages'], [
        {'role': 'user', 'content': 'Hi'},
        {'role': 'assistant', 'content': 'Hello'},
        {'role': 'user', 'content': 'Gold?'},
      ]);
      expect(body['language'], 'ar');
      expect(body['instrument_id'], kTestGoldId);

      final general = ApiAssistantRepository.requestBody(turns: const [ChatTurn.user('Hi')], language: 'en');
      expect(general.containsKey('instrument_id'), isFalse);
    });

    test('at most the last 20 turns, each at most 2000 characters (server limits)', () {
      final turns = [
        for (var i = 0; i < 25; i++) i.isEven ? ChatTurn.user('q$i') : ChatTurn.assistant('a' * 2500),
      ];
      final messages = ApiAssistantRepository.requestBody(turns: turns, language: 'en')['messages']! as List;
      expect(messages, hasLength(20));
      expect((messages.last as Map)['content'], 'q24');
      for (final m in messages.cast<Map<String, Object?>>()) {
        expect((m['content']! as String).length, lessThanOrEqualTo(2000));
      }
    });

    test('turnsFor: only answered questions and their replies, then the new question', () {
      final history = <ChatMessage>[
        UserText(id: '1', createdAt: kTestNow, text: 'first', status: ChatSendStatus.sent),
        AssistantReply(id: '2', createdAt: kTestNow, text: 'reply one'),
        UserText(
          id: '3',
          createdAt: kTestNow,
          text: 'failed',
          status: ChatSendStatus.failed,
          failure: const ChatFailure(ChatFailureKind.timeout),
        ),
        UserImage(id: '4', createdAt: kTestNow, path: '/x.png'),
        ChartResultMessage(id: '5', createdAt: kTestNow, result: chartResult()),
      ];
      final turns = AssistantViewModel.turnsFor(history, 'next');
      expect([for (final t in turns) (t.role, t.content)], [
        ('user', 'first'),
        ('assistant', 'reply one'),
        ('user', 'next'),
      ]);
    });

    test('end to end: POST /ai/chat with the JSON body, GET /ai/chat/quota', () async {
      final adapter = FakeApiAdapter((o) {
        if (o.path.endsWith('/ai/chat/quota')) return FakeReply(200, quotaJson(limit: 30, used: 3));
        return FakeReply(200, chatReplyJson(quota: quotaJson(limit: 30, used: 4)));
      });
      final repo = ApiAssistantRepository(fakeApiClient(adapter));
      final q = await repo.quota();
      expect((q.limit, q.used, q.remaining), (30, 3, 27));
      final answer = await repo.ask(turns: const [ChatTurn.user('Gold?')], language: 'en', instrumentId: kTestGoldId);
      expect(answer.reply, 'Gold is up 0.4% today.');
      expect(answer.quota!.remaining, 26);
      final post = adapter.to('/ai/chat').single;
      expect(post.method, 'POST');
      final sent = post.data is String ? jsonDecode(post.data as String) : post.data;
      expect((sent as Map)['messages'], [
        {'role': 'user', 'content': 'Gold?'},
      ]);
      expect(sent['language'], 'en');
      expect(sent['instrument_id'], kTestGoldId);
    });
  });

  // ── Response parsing ─────────────────────────────────────────

  group('response parsing', () {
    test('reply, disclaimer and quota; the Markdown is kept for the renderer (R7b2)', () {
      final a = ApiAssistantRepository.answerFromJson(
        chatReplyJson(reply: '**Gold** is _up_.', quota: quotaJson(limit: 30, used: 10)),
      );
      expect(a.reply, '**Gold** is _up_.');
      expect(plainMarkdown(a.reply), 'Gold is up.');
      expect(a.disclaimer, 'Not financial advice.');
      expect(a.quota, UsageQuota(limit: 30, used: 10, remaining: 20, resetsAt: _reset));
    });

    test('missing quota and disclaimer = null (no quota line, the app notice instead)', () {
      final a = ApiAssistantRepository.answerFromJson(chatReplyJson(disclaimer: null));
      expect(a.quota, isNull);
      expect(a.disclaimer, isNull);
    });

    test('no reply = an error, never an empty bubble', () {
      expect(() => ApiAssistantRepository.answerFromJson({'language': 'en'}), throwsA(isA<ApiException>()));
    });

    test('UsageQuota.fromJson: incomplete = null; remaining never above the limit', () {
      expect(UsageQuota.fromJson(const Json({'limit': 30})), isNull);
      expect(UsageQuota.fromJson(null), isNull);
      final q = UsageQuota.fromJson(Json(quotaJson(limit: 30, used: 0, remaining: 99)))!;
      expect(q.remaining, 30);
      expect(q.reached, isFalse);
      expect(q.exhausted().reached, isTrue);
    });
  });

  // ── Errors ───────────────────────────────────────────────────

  group('errors', () {
    final cases = <(ApiException, ChatFailureKind, String)>[
      (apiError(429, 'quota_exceeded', resetAt: _reset), ChatFailureKind.quota, _en.chatErrQuota),
      (apiError(503, 'not_configured'), ChatFailureKind.unavailable, _en.chatErrUnavailable),
      (apiError(503, 'model_busy'), ChatFailureKind.busy, _en.chatErrBusy),
      (apiError(503, 'model_unavailable', retryAfter: const Duration(seconds: 30)), ChatFailureKind.busy,
          _en.chatErrBusyIn('30')),
      (apiError(503, 'timeout'), ChatFailureKind.busy, _en.chatErrBusy),
      (apiError(422, 'blocked'), ChatFailureKind.blocked, _en.apiErrBlocked),
      (apiError(422, 'empty_answer'), ChatFailureKind.rephrase, _en.apiErrRephrase),
      (apiError(422, 'could_not_answer'), ChatFailureKind.rephrase, _en.apiErrRephrase),
      (apiError(422, null), ChatFailureKind.invalid, _en.chatErrInvalid),
      (apiError(404, null), ChatFailureKind.unknownInstrument, _en.chatErrUnknownInstrument),
      (apiError(429, null), ChatFailureKind.rateLimited, _en.apiErrRateLimited),
      (const ApiException(ApiErrorKind.network), ChatFailureKind.offline, _en.chatErrOffline),
      (const ApiException(ApiErrorKind.timeout), ChatFailureKind.timeout, _en.chatErrTimeout),
    ];
    for (final (error, kind, text) in cases) {
      test('${error.statusCode ?? error.kind.name} ${error.code ?? ''} → ${kind.name}', () {
        final failure = chatFailureFrom(error);
        expect(failure.kind, kind);
        expect(chatFailureText(_en, failure, now: kTestNow), startsWith(text));
      });
    }

    test('quota reached says when it resets, in the device time zone', () {
      final failure = chatFailureFrom(apiError(429, 'quota_exceeded', resetAt: _reset));
      final text = chatFailureText(_en, failure, now: kTestNow);
      expect(text, contains(_en.chatErrQuota));
      expect(text, contains(quotaResetText(_en, _reset, kTestNow)));
    });

    test('a real 429 with Retry-After maps end to end (reset = now + Retry-After)', () async {
      final adapter = FakeApiAdapter(
        (_) => const FakeReply(
          429,
          {
            'detail': {'code': 'quota_exceeded', 'message': 'Daily chat limit reached', 'limit': 30},
          },
          {'Retry-After': '35700'},
        ),
      );
      final repo = ApiAssistantRepository(fakeApiClient(adapter, now: () => kTestNow));
      final error = await repo
          .ask(turns: const [ChatTurn.user('x')], language: 'en')
          .then<Object?>((_) => null, onError: (Object e) => e);
      expect(error, isA<ChatFailure>().having((f) => f.kind, 'kind', ChatFailureKind.quota));
      expect((error! as ChatFailure).resetAt, kTestNow.add(const Duration(seconds: 35700)));
    });
  });

  // ── View model ───────────────────────────────────────────────

  group('AssistantViewModel: chat', () {
    Future<ProviderContainer> container(FakeAssistantRepository chat) async {
      final c = await vmContainer([
        instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: {'XAU/USD': kTestGoldId})),
        assistantRepositoryProvider.overrideWithValue(chat),
      ]);
      return c;
    }

    test('send: sending → sent + reply; the instrument id and language go with it; quota from the answer', () async {
      final chat = FakeAssistantRepository(quotaValue: _quota(used: 4));
      final c = await container(chat);
      final vm = c.read(assistantViewModelProvider.notifier);
      final future = vm.send('  What is moving gold?  ');
      expect(c.read(assistantViewModelProvider).replying, isTrue);
      expect((c.read(assistantViewModelProvider).messages.single as UserText).status, ChatSendStatus.sending);
      await future;
      final s = c.read(assistantViewModelProvider);
      expect(s.replying, isFalse);
      expect((s.messages.first as UserText).text, 'What is moving gold?');
      expect((s.messages.first as UserText).status, ChatSendStatus.sent);
      expect(s.messages.last, isA<AssistantReply>().having((r) => r.symbol, 'symbol', 'XAU/USD'));
      expect(chat.asked.single.instrumentId, kTestGoldId);
      expect(chat.asked.single.language, 'en');
      expect(c.read(chatQuotaProvider).valueOrNull!.remaining, 25);
    });

    test('No instrument: no instrument_id is sent', () async {
      final chat = FakeAssistantRepository();
      final c = await container(chat);
      final vm = c.read(assistantViewModelProvider.notifier)..setContext(null);
      await vm.send('General question');
      expect(chat.asked.single.instrumentId, isNull);
    });

    test('history goes with the next question (stateless server)', () async {
      final chat = FakeAssistantRepository();
      final c = await container(chat);
      final vm = c.read(assistantViewModelProvider.notifier);
      await vm.send('one');
      await vm.send('two');
      expect([for (final t in chat.asked.last.turns) t.role], ['user', 'assistant', 'user']);
      expect(chat.asked.last.turns.last.content, 'two');
    });

    test('a failure marks the question failed with the reason; Try again sends it once more', () async {
      final chat = FakeAssistantRepository()..nextError = apiError(503, 'model_busy');
      final c = await container(chat);
      final vm = c.read(assistantViewModelProvider.notifier);
      await vm.send('Gold?');
      final failed = c.read(assistantViewModelProvider).messages.single as UserText;
      expect(failed.status, ChatSendStatus.failed);
      expect(failed.failure!.kind, ChatFailureKind.busy);
      await vm.retry(failed.id);
      final s = c.read(assistantViewModelProvider);
      expect(s.messages, hasLength(2));
      expect((s.messages.first as UserText).status, ChatSendStatus.sent);
      expect(chat.asked, hasLength(2));
    });

    test('quota reached: the line drops to 0 with the server reset', () async {
      final chat = FakeAssistantRepository(quotaValue: _quota(used: 29));
      final c = await container(chat);
      await c.read(chatQuotaProvider.future);
      chat
        ..nextError = apiError(429, 'quota_exceeded', resetAt: _reset)
        ..quotaValue = null;
      await c.read(assistantViewModelProvider.notifier).send('Gold?');
      expect(c.read(chatQuotaProvider).valueOrNull!.reached, isTrue);
    });

    test('Stop: the late answer is dropped and the question can be sent again', () async {
      final chat = FakeAssistantRepository()..gate = Completer<void>();
      final c = await container(chat);
      final vm = c.read(assistantViewModelProvider.notifier);
      final future = vm.send('Gold?');
      await Future<void>.delayed(Duration.zero);
      vm.stop();
      chat.gate!.complete();
      await future;
      final s = c.read(assistantViewModelProvider);
      expect(s.messages.single, isA<UserText>().having((m) => m.failure?.kind, 'failure', ChatFailureKind.stopped));
      expect(s.replying, isFalse);
    });

    test('a second send while replying is ignored (one request)', () async {
      final chat = FakeAssistantRepository()..gate = Completer<void>();
      final c = await container(chat);
      final vm = c.read(assistantViewModelProvider.notifier);
      final first = vm.send('one');
      await vm.send('two');
      chat.gate!.complete();
      await first;
      expect(chat.asked, hasLength(1));
    });

    test('New conversation clears and Undo restores; the quota is kept', () async {
      final chat = FakeAssistantRepository(quotaValue: _quota());
      final c = await container(chat);
      final vm = c.read(assistantViewModelProvider.notifier);
      await vm.send('one');
      final previous = vm.clear();
      expect(c.read(assistantViewModelProvider).messages, isEmpty);
      vm.restore(previous);
      expect(c.read(assistantViewModelProvider).messages, hasLength(2));
      expect(c.read(chatQuotaProvider).valueOrNull, isNotNull);
    });

    test('quota not reported (GET fails) = null, never a guessed number', () async {
      final c = await container(FakeAssistantRepository());
      expect(await c.read(chatQuotaProvider.future), isNull);
      expect(c.read(chatQuotaNowProvider), isNull);
    });

    test('a quota past its reset time is hidden until the server answers again', () {
      expect(quotaStale(_quota(), kTestNow), isFalse);
      expect(quotaStale(_quota(), _reset), isTrue);
      expect(quotaStale(null, _reset), isFalse);
    });
  });

  // ── Screen ───────────────────────────────────────────────────

  group('Assistant screen', () {
    for (final theme in ['light', 'dark']) {
      testWidgets('empty: context chip (gold), chart action, three real suggestions, session note ($theme)',
          (tester) async {
        await _pump(tester, theme: theme);
        expect(find.textContaining('XAU/USD'), findsWidgets);
        expect(find.text('Ask about XAU/USD'), findsOneWidget);
        await scrollTo(tester, find.text(_en.asstSuggestNews));
        expect(find.text(_en.asstSuggestMoving('XAU/USD')), findsOneWidget);
        expect(find.text(_en.asstSuggestEvents), findsOneWidget);
        expect(find.text(_en.asstSessionNote), findsOneWidget);
        expect(find.byTooltip(_en.asstNewChat), findsNothing);
        expect(find.text('Simulated'), findsNothing);
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('quota line shown when the server reports it', (tester) async {
      await _pump(tester);
      expect(find.text(_en.chatQuotaLeft('26', '30')), findsOneWidget);
    });

    testWidgets('quota line hidden when the server does not report it', (tester) async {
      await _pump(tester, chat: FakeAssistantRepository());
      expect(find.byType(QuotaLine), findsNothing);
      expect(find.textContaining('questions left today'), findsNothing);
      expect(find.textContaining('analyses left today'), findsNothing);
    });

    testWidgets('send: user bubble, typing indicator (not streaming), then a selectable AI reply', (tester) async {
      final chat = FakeAssistantRepository(quotaValue: _quota())..gate = Completer<void>();
      await _pump(tester, chat: chat);
      await _type(tester, 'What is moving gold?');
      await tester.tap(find.byTooltip('Send'));
      await tester.pump();
      expect(find.byType(UserBubble), findsOneWidget);
      expect(find.byType(TypingIndicator), findsOneWidget);
      expect(find.byTooltip('Stop'), findsOneWidget);
      chat.gate!.complete();
      await _settleReply(tester);
      expect(find.byType(TypingIndicator), findsNothing);
      expect(find.byType(AssistantBubble), findsOneWidget);
      expect(find.descendant(of: find.byType(SelectionArea), matching: find.text('Gold is up 0.4% today.')), findsOneWidget);
      expect(find.text('Not financial advice.'), findsOneWidget);
      expect(find.text(_en.chatQuotaLeft('25', '30')), findsOneWidget);
      expect(find.byTooltip(_en.asstNewChat), findsOneWidget);
    });

    testWidgets('a reply without a server disclaimer shows the app NotAdviceNotice', (tester) async {
      final chat = FakeAssistantRepository(disclaimer: null);
      await _pump(tester, chat: chat);
      await _send(tester, 'Gold?');
      expect(find.descendant(of: find.byType(AssistantBubble), matching: find.byType(NotAdviceNotice)), findsOneWidget);
    });

    testWidgets('each message is one semantics node with sender and time', (tester) async {
      final handle = tester.ensureSemantics();
      await _pump(tester);
      await _send(tester, 'Gold?');
      expect(find.bySemanticsLabel(RegExp(r'^You, \d{2}:\d{2}: Gold\?')), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp(r'^AI assistant · XAU/USD, \d{2}:\d{2}: Gold is up')), findsOneWidget);
      handle.dispose();
    });

    testWidgets('a suggestion sends its question directly', (tester) async {
      final chat = FakeAssistantRepository();
      await _pump(tester, chat: chat);
      await scrollTo(tester, find.text(_en.asstSuggestEvents));
      await tester.tap(find.text(_en.asstSuggestEvents));
      await _settleReply(tester);
      expect(chat.asked.single.turns.single.content, _en.asstSuggestEvents);
    });

    testWidgets('failed message: reason + Try again; Try again sends it again', (tester) async {
      final chat = FakeAssistantRepository()..nextError = apiError(503, 'model_unavailable');
      await _pump(tester, chat: chat);
      await _send(tester, 'Gold?');
      expect(find.textContaining(_en.asstNotSent), findsOneWidget);
      expect(find.text(_en.chatErrBusy), findsOneWidget);
      await tester.tap(find.text(_en.tryAgain));
      await _settleReply(tester);
      expect(find.byType(AssistantBubble), findsOneWidget);
      expect(find.text(_en.chatErrBusy), findsNothing);
      expect(chat.asked, hasLength(2));
    });

    testWidgets('quota reached: Send disabled, the line says when it resets', (tester) async {
      await _pump(tester, chat: FakeAssistantRepository(quotaValue: _quota(used: 30)));
      await _type(tester, 'Gold?');
      final send = tester.widget<IconButton>(find.widgetWithIcon(IconButton, Icons.arrow_upward_rounded));
      expect(send.onPressed, isNull);
      expect(find.textContaining('No questions left today.'), findsOneWidget);
      expect(find.textContaining(quotaResetText(_en, _reset, kTestNow)), findsWidgets);
    });

    testWidgets('New conversation: "will be cleared" with Undo; Undo keeps the messages', (tester) async {
      await _pump(tester);
      await _send(tester, 'Gold?');
      await tester.tap(find.byTooltip(_en.asstNewChat));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 500));
      expect(find.text(_en.asstWillClear), findsOneWidget);
      expect(find.byType(UserBubble), findsOneWidget);
      await tester.tap(find.text(_en.undo));
      await tester.pumpAndSettle();
      expect(find.byType(UserBubble), findsOneWidget);
      expect(find.byType(AssistantBubble), findsOneWidget);
    });

    testWidgets('context chip: real instruments only, and "No instrument"', (tester) async {
      final chat = FakeAssistantRepository();
      await _pump(tester, chat: chat);
      await tester.tap(find.bySemanticsLabel(RegExp('^Context: XAU/USD')).first);
      await tester.pumpAndSettle();
      expect(find.text('EUR/USD'), findsNothing);
      expect(find.text('XAU/USD'), findsWidgets);
      await tester.tap(find.text(_en.asstContextNone));
      await tester.pumpAndSettle();
      expect(find.text(_en.asstEmptyTitleGeneral), findsOneWidget);
      await _send(tester, 'General');
      expect(chat.asked.single.instrumentId, isNull);
    });

    testWidgets('offline: composer and suggestions disabled with a note; nothing is sent', (tester) async {
      final source = FakeConnectivitySource(NetworkStatus.offline);
      final chat = FakeAssistantRepository();
      await _pump(tester, chat: chat, overrides: [connectivityOverride(source)]);
      expect(find.text(_en.asstOffline), findsOneWidget);
      expect(tester.widget<TextField>(find.byType(TextField)).enabled, isFalse);
      await scrollTo(tester, find.text(_en.asstSuggestNews));
      await tester.tap(find.text(_en.asstSuggestNews));
      await tester.pumpAndSettle();
      expect(chat.asked, isEmpty);
    });

    testWidgets('reduced motion: the typing indicator is still text, no moving dots', (tester) async {
      final chat = FakeAssistantRepository()..gate = Completer<void>();
      tester.platformDispatcher.accessibilityFeaturesTestValue = const FakeAccessibilityFeatures(disableAnimations: true);
      addTearDown(tester.platformDispatcher.clearAccessibilityFeaturesTestValue);
      await _pump(tester, chat: chat);
      await _type(tester, 'Gold?');
      await tester.tap(find.byTooltip('Send'));
      await tester.pumpAndSettle();
      expect(find.descendant(of: find.byType(TypingIndicator), matching: find.text('…')), findsOneWidget);
      chat.gate!.complete();
      await tester.pumpAndSettle();
    });

    testWidgets('long replies: the list is lazy (only visible items are built)', (tester) async {
      final chat = FakeAssistantRepository(reply: List.filled(400, 'Gold moved on the dollar.').join(' '));
      await _pump(tester, chat: chat);
      for (var i = 0; i < 6; i++) {
        await _send(tester, 'Question $i');
      }
      expect(find.byType(AssistantBubble).evaluate().length, lessThan(6));
      expect(tester.takeException(), isNull);
    });

    testWidgets('Arabic: RTL, translated texts, the app language is sent', (tester) async {
      final chat = FakeAssistantRepository(quotaValue: _quota());
      await _pump(tester, chat: chat, locale: 'ar');
      expect(Directionality.of(tester.element(find.byType(AssistantScreen))), TextDirection.rtl);
      expect(find.text(_ar.chatQuotaLeft('26', '30')), findsOneWidget);
      await _send(tester, 'الذهب؟');
      expect(chat.asked.single.language, 'ar');
      expect(find.byType(AssistantBubble), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    for (final (locale, theme) in [('en', 'light'), ('ar', 'dark'), ('en', 'dark'), ('ar', 'light')]) {
      testWidgets('text scale 2.0 ($locale, $theme): empty state, a failed and an answered message fit, 48 dp',
          (tester) async {
        useLargeText(tester);
        final chat = FakeAssistantRepository(quotaValue: _quota())..nextError = apiError(503, 'model_busy');
        await _pump(tester, chat: chat, locale: locale, theme: theme);
        await tester.drag(find.byType(ListView).first, const Offset(0, -3000));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        await _send(tester, 'Gold?');
        await _send(tester, 'Gold again?');
        expect(tester.takeException(), isNull);
        for (final button in tester.widgetList<IconButton>(find.byType(IconButton))) {
          expect(button.constraints?.minHeight ?? 48, greaterThanOrEqualTo(48));
        }
        await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
      });
    }
  });

  // ── No simulated code left ───────────────────────────────────

  test('no simulated chat or chart analysis left in lib/ (and no USE_REAL_API flag)', () {
    final hits = <String>[];
    final banned = RegExp(
      r'RuleBasedAssistantRepository|SimulatedChartAnalysisRepository|ReplyKind|AssistantContext|'
      r'chartReadingText|ChartImageAnalysis\b|ApiFeature\.assistant|ApiFeature\.chartAnalysis|PictureTrend',
    );
    for (final file in Directory('lib').listSync(recursive: true).whereType<File>()) {
      if (!file.path.endsWith('.dart')) continue;
      final lines = file.readAsLinesSync();
      for (final (i, line) in lines.indexed) {
        if (banned.hasMatch(line)) hits.add('${file.path}:${i + 1}');
      }
    }
    expect(hits, isEmpty);
    expect(ApiFeature.values.map((f) => f.name), isNot(contains('assistant')));
    expect(ApiFeature.values.map((f) => f.name), isNot(contains('chartAnalysis')));
    // the old flag names in a run command are ignored quietly
    expect(ApiConfig.parseRealApi('assistant,chartAnalysis,markets'), {ApiFeature.markets});
  });

  test('nothing in the assistant feature logs a message, a reply, an image or a URL', () {
    final hits = <String>[];
    for (final file in Directory('lib/features/assistant').listSync(recursive: true).whereType<File>()) {
      for (final (i, line) in file.readAsLinesSync().indexed) {
        if (RegExp(r'\b(print|debugPrint|log)\(').hasMatch(line)) hits.add('${file.path}:${i + 1}');
      }
    }
    expect(hits, isEmpty);
  });

  test('assistant requests do not use dio LogInterceptor bodies', () {
    // ApiClient بلا LogInterceptor: ما في جسم طلب / جواب بالسجل
    final client = fakeApiClient(FakeApiAdapter((_) => const FakeReply(200, {})));
    expect(client.dio.interceptors.whereType<LogInterceptor>(), isEmpty);
  });
}
