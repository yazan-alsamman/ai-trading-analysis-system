// R7b2: إصلاحات من الموبايل بعد R7b. Markdown صغير وآمن لنصوص الذكاء الاصطناعي
// (عريض / مائل / نقاط / أرقام / عناوين / كود، والباقي نص عادي، ولا رابط بينفتح)،
// اتجاه كل رسالة وفقرة من أول حرف قوي فيها (مش لغة التطبيق) + حقل الكتابة،
// "New conversation" (قرار المستخدم 2026-12-12: الرسائل ظاهرة طول الـ snackbar)،
// تنبيه واحد بشاشة التحليل، أسماء الأشكال الفنية مترجمة، وتعريف تغيّر 24 ساعة.

import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/format/simple_markdown.dart';
import 'package:trading_app/core/format/text_direction.dart';
import 'package:trading_app/core/theme/app_typography.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/markdown_text.dart';
import 'package:trading_app/core/widgets/not_advice_notice.dart';
import 'package:trading_app/features/assistant/models/assistant_models.dart';
import 'package:trading_app/features/assistant/models/chart_analysis.dart';
import 'package:trading_app/features/assistant/models/usage_quota.dart';
import 'package:trading_app/features/assistant/view_models/assistant_view_model.dart';
import 'package:trading_app/features/assistant/views/assistant_screen.dart';
import 'package:trading_app/features/assistant/views/chart_analysis_screen.dart';
import 'package:trading_app/features/assistant/widgets/chart_result_parts.dart';
import 'package:trading_app/features/assistant/widgets/chat_messages.dart';
import 'package:trading_app/features/assistant/widgets/quota_line.dart';
import 'package:trading_app/features/markets/data/api_market_data_repository.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_ai_setups.dart' show kTestGoldId;
import '../../helpers/fake_assistant.dart';
import '../../helpers/fake_instrument_resolver.dart';
import '../../helpers/test_app.dart';

final _reset = nextUtcMidnight(kTestNow);
UsageQuota _quota({int limit = 30, int used = 4}) =>
    UsageQuota(limit: limit, used: used, remaining: limit - used, resetsAt: _reset);

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));

const _arabicReply = 'الذهب ارتفع +1.04% اليوم مقابل XAU/USD.\n\nThe dollar is weaker.';

Future<ProviderContainer> _pumpChat(
  WidgetTester tester, {
  FakeAssistantRepository? chat,
  String locale = 'en',
  String theme = 'light',
}) async {
  usePhoneSize(tester);
  await tester.pumpWidget(await testScope(
    const TestApp(home: AssistantScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: {'XAU/USD': kTestGoldId})),
      ...assistantOverrides(chat: chat ?? FakeAssistantRepository(quotaValue: _quota())),
    ],
  ));
  await tester.pumpAndSettle();
  return ProviderScope.containerOf(tester.element(find.byType(AssistantScreen)));
}

Future<void> _send(WidgetTester tester, String text) async {
  await tester.enterText(find.byType(TextField), text);
  await tester.pump();
  await tester.tap(find.byIcon(Icons.arrow_upward_rounded));
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 50));
  await tester.pumpAndSettle();
}

Future<void> _pumpMarkdown(WidgetTester tester, String source, {String locale = 'en', double scale = 1}) async {
  usePhoneSize(tester);
  await tester.pumpWidget(await testScope(
    TestApp(
      home: Scaffold(
        body: MediaQuery.withClampedTextScaling(
          minScaleFactor: scale,
          maxScaleFactor: scale,
          child: SingleChildScrollView(child: MarkdownText(source)),
        ),
      ),
    ),
    locale: locale,
  ));
  await tester.pumpAndSettle();
}

Future<void> _pumpResult(
  WidgetTester tester,
  ChartAnalysisResult r, {
  String locale = 'en',
  String theme = 'light',
  double height = 2400,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    TestApp(home: ChartAnalysisScreen(analysisId: r.id)),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: assistantOverrides(chart: FakeChartAnalysisRepository(quotaValue: _quota(limit: 5, used: 2))..stored[r.id] = r),
  ));
  await tester.pumpAndSettle();
}

/// كل الـ Text.rich جوّا [of] يلي نصها فيه [contains]
Text _textWith(WidgetTester tester, String contains, {Finder? of}) => tester
    .widgetList<Text>(of == null ? find.byType(Text) : find.descendant(of: of, matching: find.byType(Text)))
    .firstWhere((t) => (t.data ?? t.textSpan?.toPlainText() ?? '').contains(contains));

/// القطع (TextSpan) يلي بتبلّش بـ [text]
TextSpan _spanOf(WidgetTester tester, String text) {
  final rich = _textWith(tester, text);
  TextSpan? found;
  rich.textSpan!.visitChildren((s) {
    if (s is TextSpan && (s.text ?? '').contains(text)) {
      found = s;
      return false;
    }
    return true;
  });
  return found!;
}

void main() {
  // ── Renderer: parsing ────────────────────────────────────────

  group('Markdown parsing', () {
    List<MdSpan> one(String s) => parseMarkdown(s).single.spans;

    test('**bold**, *italic* and _italic_; the markers are gone', () {
      expect(one('Gold is **up** today'), const [
        MdSpan('Gold is '),
        MdSpan('up', bold: true),
        MdSpan(' today'),
      ]);
      expect(one('*This is not financial advice.*'), const [MdSpan('This is not financial advice.', italic: true)]);
      expect(one('a _soft_ dollar'), const [MdSpan('a '), MdSpan('soft', italic: true), MdSpan(' dollar')]);
      expect(one('**bold *both***')[1], const MdSpan('both', bold: true, italic: true));
      expect(plainMarkdown('**الذهب** _ارتفع_'), 'الذهب ارتفع');
    });

    test('asterisks inside numbers or words are not formatting', () {
      for (final s in ['5*3', '5*3*2', '2 * 3 = 6', 'snake_case_name', 'a*b', '__init__', '***x***', '* not closed', '**open']) {
        expect(plainMarkdown(s), s.startsWith('* ') ? '• not closed' : s, reason: s);
      }
      expect(one('5*3'), const [MdSpan('5*3')]);
    });

    test('bullets (-, *, •) and numbered lines', () {
      final blocks = parseMarkdown('- one\n* two\n• three\n1. first\n2) second');
      expect(blocks.map((b) => b.kind), [
        MdBlockKind.bullet,
        MdBlockKind.bullet,
        MdBlockKind.bullet,
        MdBlockKind.numbered,
        MdBlockKind.numbered,
      ]);
      expect(blocks.map((b) => b.text), ['one', 'two', 'three', 'first', 'second']);
      expect(blocks[3].marker, '1.');
      expect(blocks[4].marker, '2)');
      expect(plainMarkdown('- one\n1. first'), '• one\n1. first');
      // "-5%" مش نقطة
      expect(parseMarkdown('-5% today').single.kind, MdBlockKind.paragraph);
    });

    test('headings #, ##, ### (bold text); #### and #tag stay plain', () {
      final blocks = parseMarkdown('# Outlook\n## Levels ##\n### Risks\n#### Deep\n#tag');
      expect(blocks.take(3).map((b) => b.kind), everyElement(MdBlockKind.heading));
      expect(blocks.take(3).map((b) => b.text), ['Outlook', 'Levels', 'Risks']);
      expect(blocks[3].kind, MdBlockKind.paragraph);
      expect(blocks[3].text, '#### Deep\n#tag');
    });

    test('`inline code` is its own span; formatting inside it is kept literally', () {
      expect(one('use `XAU/USD **raw**` here'), const [
        MdSpan('use '),
        MdSpan('XAU/USD **raw**', code: true),
        MdSpan(' here'),
      ]);
    });

    test('paragraphs split on blank lines; single line breaks stay', () {
      final blocks = parseMarkdown('line one\nline two\n\nsecond paragraph');
      expect(blocks, hasLength(2));
      expect(blocks.first.text, 'line one\nline two');
    });

    test('unknown syntax stays plain text (links, images, quotes, fences, strike)', () {
      const src = '[site](https://example.com) ![x](a.png) > quote ~~old~~ ```';
      expect(plainMarkdown(src), src);
      expect(plainMarkdown('```\ncode\n```'), '```\ncode\n```');
    });
  });

  // ── Renderer: widget ─────────────────────────────────────────

  group('MarkdownText', () {
    testWidgets('bold, italic, heading (bold, same size), monospace code; selectable', (tester) async {
      await _pumpMarkdown(tester, '# Outlook\n\nGold is **up** and *calm*, see `RSI`.');
      expect(find.byType(SelectionArea), findsOneWidget);
      expect(_spanOf(tester, 'up').style!.fontWeight, FontWeight.w700);
      expect(_spanOf(tester, 'calm').style!.fontStyle, FontStyle.italic);
      expect(_spanOf(tester, 'RSI').style!.fontFamily, AppFonts.mono);
      final heading = _spanOf(tester, 'Outlook').style!;
      final body = _spanOf(tester, 'Gold is ').style!;
      expect(heading.fontWeight, FontWeight.w700);
      expect(heading.fontSize, body.fontSize);
      expect(find.textContaining('**'), findsNothing);
      expect(find.textContaining('`'), findsNothing);
    });

    testWidgets('bullets and numbers are shown with their marker', (tester) async {
      await _pumpMarkdown(tester, '- one\n- two\n1. first');
      expect(find.text('•'), findsNWidgets(2));
      expect(find.text('1.'), findsOneWidget);
      expect(find.textContaining('- one'), findsNothing);
    });

    testWidgets('a URL is plain selectable text: no recognizer, nothing opens', (tester) async {
      await _pumpMarkdown(tester, 'See https://example.com and [x](https://evil.example).');
      final span = _textWith(tester, 'https://example.com').textSpan!;
      var recognizers = 0;
      span.visitChildren((s) {
        if (s is TextSpan && s.recognizer != null) recognizers++;
        return true;
      });
      expect(recognizers, 0);
      await tester.tap(find.textContaining('https://example.com'));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(find.byType(SelectionArea), findsOneWidget);
    });

    testWidgets('semantics: one node without Markdown symbols', (tester) async {
      final handle = tester.ensureSemantics();
      await _pumpMarkdown(tester, '**Gold** is *up*\n- one');
      expect(find.bySemanticsLabel('Gold is up\n• one'), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp(r'\*')), findsNothing);
      handle.dispose();
    });

    testWidgets('text scale 2.0: a long mixed reply fits', (tester) async {
      await _pumpMarkdown(
        tester,
        '## العنوان\n\n${List.filled(6, '- **نقطة** طويلة جدًا مع XAU/USD و +1.04% و `RSI 14`').join('\n')}\n\n1. Long English line ${'word ' * 20}',
        scale: 2,
      );
      expect(tester.takeException(), isNull);
    });
  });

  // ── Direction ────────────────────────────────────────────────

  group('text direction', () {
    test('first strong character decides; digits / symbols alone decide nothing', () {
      expect(firstStrongDirection('الذهب XAU/USD'), TextDirection.rtl);
      expect(firstStrongDirection('Gold الذهب'), TextDirection.ltr);
      expect(firstStrongDirection('+1.04% الذهب'), TextDirection.rtl);
      expect(firstStrongDirection('3,641.36 - 3,740.04'), isNull);
      expect(textDirectionFor('123', TextDirection.rtl), TextDirection.rtl);
      expect(firstStrongDirection('**الذهب**'), TextDirection.rtl);
    });

    test('signed numbers are isolated only inside RTL text', () {
      expect(isolateNumbersForRtl('ارتفع +1.04% و -0.5', TextDirection.rtl), 'ارتفع $kLri+1.04%$kPdi و $kLri-0.5$kPdi');
      expect(isolateNumbersForRtl('3641-3740 XAU/USD 25%', TextDirection.rtl), '3641-3740 XAU/USD 25%');
      expect(isolateNumbersForRtl('up +1.04%', TextDirection.ltr), 'up +1.04%');
    });

    testWidgets('an Arabic reply in the English app is RTL; its English paragraph stays LTR', (tester) async {
      await _pumpChat(tester, chat: FakeAssistantRepository(quotaValue: _quota(), reply: _arabicReply));
      await _send(tester, 'Gold?');
      final bubble = find.byType(AssistantBubble);
      final arabic = _textWith(tester, 'الذهب', of: bubble);
      expect(arabic.textDirection, TextDirection.rtl);
      expect(arabic.textSpan!.toPlainText(), contains('$kLri+1.04%$kPdi'));
      expect(arabic.textSpan!.toPlainText(), contains('XAU/USD'));
      expect(_textWith(tester, 'The dollar', of: bubble).textDirection, TextDirection.ltr);
      // الرسالة نفسها (المستخدم) LTR
      expect(_textWith(tester, 'Gold?', of: find.byType(UserBubble)).textDirection, TextDirection.ltr);
    });

    testWidgets('an English reply in the Arabic app is LTR; an Arabic question is RTL', (tester) async {
      await _pumpChat(
        tester,
        locale: 'ar',
        chat: FakeAssistantRepository(quotaValue: _quota(), reply: 'Gold is **up** 0.4% today.'),
      );
      await _send(tester, 'شو صار بالذهب؟');
      expect(_textWith(tester, 'Gold is', of: find.byType(AssistantBubble)).textDirection, TextDirection.ltr);
      expect(_textWith(tester, 'الذهب', of: find.byType(UserBubble)).textDirection, TextDirection.rtl);
      expect(tester.takeException(), isNull);
    });

    testWidgets('the input field takes the direction of what is typed', (tester) async {
      await _pumpChat(tester);
      TextDirection? fieldDirection() => tester.widget<TextField>(find.byType(TextField)).textDirection;
      expect(fieldDirection(), TextDirection.ltr);
      await tester.enterText(find.byType(TextField), 'كم سعر الذهب؟');
      await tester.pump();
      expect(fieldDirection(), TextDirection.rtl);
      await tester.enterText(find.byType(TextField), 'Gold price?');
      await tester.pump();
      expect(fieldDirection(), TextDirection.ltr);
    });

    testWidgets('the chat semantics node reads the reply without Markdown symbols', (tester) async {
      final handle = tester.ensureSemantics();
      await _pumpChat(tester, chat: FakeAssistantRepository(quotaValue: _quota(), reply: '**Gold** is *up*.'));
      await _send(tester, 'Gold?');
      expect(find.bySemanticsLabel(RegExp(r'^AI assistant · XAU/USD, \d{2}:\d{2}: Gold is up\.')), findsOneWidget);
      handle.dispose();
    });

    testWidgets('chart analysis: Arabic summary is RTL in the English app', (tester) async {
      await _pumpResult(tester, chartResult(result: {'summary': 'السعر **فوق** الدعم عند 2650.'}));
      final summary = _textWith(tester, 'السعر');
      expect(summary.textDirection, TextDirection.rtl);
      expect(summary.textSpan!.toPlainText(), isNot(contains('**')));
    });
  });

  // ── New conversation (user decision 2026-12-12) ──────────────

  group('New conversation', () {
    testWidgets('messages stay visible during the snackbar; cleared when it ends; quota unchanged', (tester) async {
      final c = await _pumpChat(tester);
      await _send(tester, 'Gold?');
      final quotaBefore = tester.widget<QuotaLine>(find.byType(QuotaLine)).quota;
      await tester.tap(find.byTooltip(_en.asstNewChat));
      await tester.pump();
      await tester.pump(const Duration(seconds: 1));
      expect(find.text(_en.asstWillClear), findsOneWidget);
      expect(find.text(_en.undo), findsOneWidget);
      expect(find.byType(UserBubble), findsOneWidget);
      expect(find.byType(AssistantBubble), findsOneWidget);
      // الـ snackbar بيخلص لحاله ([kNewChatUndoWindow])
      await tester.pump(kNewChatUndoWindow + const Duration(seconds: 1));
      await tester.pumpAndSettle();
      expect(find.text(_en.asstWillClear), findsNothing);
      expect(find.byType(UserBubble), findsNothing);
      expect(find.byType(AssistantBubble), findsNothing);
      expect(c.read(assistantViewModelProvider).messages, isEmpty);
      expect(tester.widget<QuotaLine>(find.byType(QuotaLine)).quota, quotaBefore);
    });

    testWidgets('Undo keeps them, also after the snackbar time', (tester) async {
      final c = await _pumpChat(tester);
      await _send(tester, 'Gold?');
      await tester.tap(find.byTooltip(_en.asstNewChat));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 500));
      await tester.tap(find.text(_en.undo));
      await tester.pump(kNewChatUndoWindow + const Duration(seconds: 1));
      await tester.pumpAndSettle();
      expect(find.byType(UserBubble), findsOneWidget);
      expect(find.byType(AssistantBubble), findsOneWidget);
      expect(c.read(assistantViewModelProvider).messages, hasLength(2));
    });

    testWidgets('Arabic snackbar text', (tester) async {
      await _pumpChat(tester, locale: 'ar');
      await _send(tester, 'الذهب؟');
      await tester.tap(find.byTooltip(_ar.asstNewChat));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 500));
      expect(find.text('سيتم مسح المحادثة'), findsOneWidget);
      expect(find.text(_ar.undo), findsOneWidget);
    });

    test('a question asked during the snackbar is kept; the old ones go', () async {
      final chat = FakeAssistantRepository(quotaValue: _quota());
      final c = await vmContainer([
        instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: {'XAU/USD': kTestGoldId})),
        ...assistantOverrides(chat: chat),
      ]);
      final vm = c.read(assistantViewModelProvider.notifier);
      await vm.send('old');
      final ids = {for (final m in c.read(assistantViewModelProvider).messages) m.id};
      await vm.send('new');
      vm.clearMessages(ids);
      final left = c.read(assistantViewModelProvider).messages;
      expect(left, hasLength(2));
      expect((left.first as UserText).text, 'new');
    });
  });

  // ── Chart analysis: one notice + pattern labels ──────────────

  group('chart analysis screen', () {
    testWidgets('server disclaimer sent: only it, once, at the end', (tester) async {
      await _pumpResult(tester, chartResult());
      expect(find.byType(NotAdviceNotice), findsNothing);
      expect(find.text('Educational analysis, not financial advice.'), findsOneWidget);
      expect(find.text(_en.chartNotAdvice), findsNothing);
      expect(find.text(_en.notAdviceNotice), findsNothing);
      expect(find.byType(ChartDisclaimer), findsOneWidget);
    });

    for (final (locale, l10n) in [('en', _en), ('ar', _ar)]) {
      testWidgets('no server disclaimer: the app analysis notice ($locale)', (tester) async {
        await _pumpResult(tester, chartResult(result: {'disclaimer': null}), locale: locale);
        expect(find.text(l10n.chartNotAdvice), findsOneWidget);
        expect(find.text(l10n.notAdviceNotice), findsNothing);
        expect(find.byType(NotAdviceNotice), findsNothing);
      });
    }

    test('pattern labels: documented values localized, unknown capitalised, never dropped', () {
      expect(chartPatternLabel(_en, 'range'), 'Range');
      expect(chartPatternLabel(_ar, 'range'), 'نطاق عرضي');
      expect(chartPatternLabel(_en, 'double_top'), 'Double top');
      expect(chartPatternLabel(_ar, 'Ascending Triangle'), 'مثلث صاعد');
      expect(chartPatternLabel(_ar, 'head and shoulders'), 'رأس وكتفين');
      expect(chartPatternLabel(_ar, 'flag'), 'علم');
      expect(chartPatternLabel(_en, 'cup with handle'), 'Cup with handle');
      expect(chartPatternLabel(_ar, 'cup with handle'), 'Cup with handle');
      expect(chartPatternLabel(_ar, 'مثلث صاعد'), 'مثلث صاعد');
    });

    for (final (locale, label) in [('en', 'Range'), ('ar', 'نطاق عرضي')]) {
      testWidgets('patterns card: "range" shown as $label with its confidence', (tester) async {
        await _pumpResult(
          tester,
          chartResult(result: {
            'patterns': [
              {'name': 'range', 'confidence': 0.55, 'description': 'Price between **2650** and 2680.'},
              {'name': 'wedge_ish', 'confidence': 0.3, 'description': 'Loose.'},
            ],
          }),
          locale: locale,
        );
        expect(find.text(label), findsOneWidget);
        expect(find.text('range'), findsNothing);
        expect(find.text('Wedge ish'), findsOneWidget);
        expect(find.text('55%'), findsOneWidget);
        expect(find.textContaining('**'), findsNothing);
      });
    }

    for (final (locale, theme) in [('en', 'dark'), ('ar', 'light')]) {
      testWidgets('text scale 2.0 ($locale, $theme): Markdown sections and the notice fit', (tester) async {
        useLargeText(tester);
        await _pumpResult(
          tester,
          chartResult(result: {
            'summary': '## Outlook\n\n**Gold** holds *above* support.\n- one\n- two',
            'disclaimer': null,
            'triad': {'verdict': 'NO_TRADE', 'text': '1. Wait for **15m** close.'},
          }),
          locale: locale,
          theme: theme,
          height: 6000,
        );
        expect(tester.takeException(), isNull);
        expect(find.byType(ChartDisclaimer), findsOneWidget);
      });
    }
  });

  // ── 24h change: one definition, no server field (VERIFY) ─────

  group('24h change', () {
    Candle bar(DateTime t, double close) => Candle(time: t, open: close, high: close, low: close, close: close, volume: 0);

    test('app definition: the hourly close 24 h of wall time before the last bar (the gap is not counted as a bar)', () {
      // جمعة 21:00 آخر شمعة؛ الخميس 22:00 ناقصة (استراحة 21:55-23:00)
      final last = DateTime.utc(2026, 12, 11, 21);
      final bars = <Candle>[
        for (var h = 25; h >= 0; h--)
          if (last.subtract(Duration(hours: h)) != DateTime.utc(2026, 12, 10, 22))
            bar(last.subtract(Duration(hours: h)), 100 + (25 - h).toDouble()),
      ];
      final hourly = bars.sublist(bars.length - kQuoteHourlyCandles);
      final q = quoteFromHourlyCandles('XAU/USD', hourly, now: last.add(const Duration(hours: 30)))!;
      // المرجع = شمعة الخميس 21:00 (24 ساعة ساعة حائط)، مش أول شمعة من الـ 25
      final thu21 = hourly.firstWhere((c) => c.time == DateTime.utc(2026, 12, 10, 21));
      expect(q.reference, thu21.close);
      expect(hourly.first.time, DateTime.utc(2026, 12, 10, 20));
      expect(q.reference, isNot(hourly.first.close));
      expect(q.closed, isTrue);
    });

    test('Home row, Market screen and Signals header read the same Quote.changePercent', () {
      for (final path in [
        'lib/features/home/widgets/watchlist_row.dart',
        'lib/features/markets/views/market_screen.dart',
        'lib/features/signals/widgets/ai_setups_section.dart',
      ]) {
        expect(File(path).readAsStringSync(), contains('quote.changePercent'), reason: path);
      }
    });
  });
}
