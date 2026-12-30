// "أثر عنوان على الذهب" (`POST /news/sentiment/classify`, docs/news-nlp.md):
// قراءة الجواب، الطلب وأخطاؤه، حدود الخادم قبل الإرسال (32 عنوان، 1000 حرف)،
// الكرت والنافذة (التصنيف بالكلمة + اسم النموذج + "تقدير من نموذج لغوي"،
// بلا نسبة)، 503 = الكرت بيختفي، عربي / داكن / الخط الكبير، وبدون اتصال.

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/app_button.dart';
import 'package:trading_app/core/widgets/not_advice_notice.dart';
import 'package:trading_app/features/assistant/data/headline_check_repository.dart';
import 'package:trading_app/features/assistant/models/headline_check.dart';
import 'package:trading_app/features/assistant/view_models/headline_check_view_model.dart';
import 'package:trading_app/features/assistant/views/assistant_screen.dart';
import 'package:trading_app/features/assistant/widgets/headline_check_card.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_ai_setups.dart' show kTestGoldId;
import '../../helpers/fake_api.dart';
import '../../helpers/fake_headline_check.dart';
import '../../helpers/fake_instrument_resolver.dart';
import '../../helpers/test_app.dart';

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));

Map<String, Object?> _body(List<String> labels) => {
      'model': 'finbert-gold-v1',
      'results': [
        for (final l in labels)
          {
            'text': 'x',
            'label': l,
            'probabilities': {'negative': 0.1, 'neutral': 0.1, 'positive': 0.8},
            'score': 0.7
          },
      ],
      'note': 'Sentiment toward gold.',
    };

Future<ProviderContainer> _pump(
  WidgetTester tester, {
  required FakeHeadlineCheck fake,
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
      headlineCheckRepositoryProvider.overrideWithValue(fake),
      ...overrides,
    ],
  ));
  await tester.pumpAndSettle();
  return ProviderScope.containerOf(tester.element(find.byType(AssistantScreen)));
}

Future<void> _open(WidgetTester tester) async {
  await scrollTo(tester, find.byType(HeadlineCheckCard));
  await tester.tap(find.byType(HeadlineCheckCard));
  await tester.pumpAndSettle();
}

Finder get _field => find.descendant(of: find.byType(HeadlineCheckSheet), matching: find.byType(TextField));

AppButton _checkButton(WidgetTester tester, AppLocalizations l10n) =>
    tester.widget<AppButton>(find.widgetWithText(AppButton, l10n.headlineCheck));

Future<void> _paste(WidgetTester tester, String text) async {
  await tester.enterText(_field, text);
  await tester.pump();
}

Future<void> _check(WidgetTester tester, AppLocalizations l10n) async {
  await tester.ensureVisible(find.widgetWithText(AppButton, l10n.headlineCheck));
  await tester.tap(find.widgetWithText(AppButton, l10n.headlineCheck));
  await tester.pumpAndSettle();
}

void main() {
  group('parsing and limits', () {
    test('label per headline, in order; the model name as the server sent it', () {
      final r = parseHeadlineCheck(_body(['positive', 'negative', 'neutral']), ['a', 'b', 'c']);
      expect(r.model, 'finbert-gold-v1');
      expect([for (final v in r.verdicts) v.impact], [GoldImpact.positive, GoldImpact.negative, GoldImpact.neutral]);
      expect([for (final v in r.verdicts) v.text], ['a', 'b', 'c']);
    });

    test('a result count that does not match, an unknown label or no model → format error', () {
      expect(() => parseHeadlineCheck(_body(['positive']), ['a', 'b']), throwsFormatException);
      expect(() => parseHeadlineCheck(_body(['bullish']), ['a']), throwsFormatException);
      expect(() => parseHeadlineCheck({'results': []}, const []), throwsFormatException);
    });

    test('one headline per line, blank lines dropped; 32 headlines and 1000 characters at most', () {
      expect(splitHeadlines(' Gold rises \n\n  \nDollar falls'), ['Gold rises', 'Dollar falls']);
      expect(headlineInputIssue(List.filled(32, 'x')), isNull);
      expect(headlineInputIssue(List.filled(33, 'x')), isA<TooManyHeadlines>());
      expect(headlineInputIssue(['ok', 'y' * 1001]), isA<HeadlineTooLong>().having((i) => i.line, 'line', 2));
      expect(headlineInputIssue(['y' * 1000]), isNull);
    });
  });

  test('l10n parity: every new key in en and ar, none blank', () {
    bool mine(String k) => k.startsWith('headline') || k.startsWith('newsSource') || k == 'newsAllSources';
    final en = AppLocalizations.keysFor('en').where(mine).toSet();
    final ar = AppLocalizations.keysFor('ar').where(mine).toSet();
    expect(en, isNotEmpty);
    expect(ar, en);
  });

  group('API repository', () {
    test('POST /news/sentiment/classify with {texts}; result parsed', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, _body(['positive', 'neutral'])));
      final repo = ApiHeadlineCheckRepository(fakeApiClient(adapter));
      final result = await repo.classify(['Gold rises', 'Markets wait']);
      final request = adapter.to('/news/sentiment/classify').single;
      expect(request.method, 'POST');
      expect(request.data, {
        'texts': ['Gold rises', 'Markets wait']
      });
      expect(result.verdicts.first.impact, GoldImpact.positive);
    });

    test('over the limits: nothing is sent', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, _body(const [])));
      final repo = ApiHeadlineCheckRepository(fakeApiClient(adapter));
      expect(() => repo.classify(List.filled(33, 'x')), throwsArgumentError);
      expect(() => repo.classify(['y' * 1001]), throwsArgumentError);
      expect(() => repo.classify(const []), throwsArgumentError);
      expect(adapter.requests, isEmpty);
    });

    for (final (status, kind) in [
      (401, ApiErrorKind.unauthorized),
      (403, ApiErrorKind.forbidden),
      (422, ApiErrorKind.validation),
      (429, ApiErrorKind.rateLimited),
      (503, ApiErrorKind.server),
    ]) {
      test('$status → $kind', () async {
        final repo = ApiHeadlineCheckRepository(fakeApiClient(FakeApiAdapter(
          (_) => FakeReply(status, {'detail': 'x'}, status == 429 ? {'Retry-After': '12'} : const {}),
        )));
        await expectLater(
          repo.classify(['Gold rises']),
          throwsA(
              isA<ApiException>().having((e) => e.kind, 'kind', kind).having((e) => e.statusCode, 'status', status)),
        );
      });
    }

    test('an unreadable body is a server error', () async {
      final repo = ApiHeadlineCheckRepository(fakeApiClient(FakeApiAdapter((_) => const FakeReply(200, {'x': 1}))));
      await expectLater(
        repo.classify(['Gold rises']),
        throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.server)),
      );
    });
  });

  group('screen', () {
    testWidgets('one card under the chart action; it opens the paste sheet', (tester) async {
      await _pump(tester, fake: FakeHeadlineCheck());
      expect(find.byType(HeadlineCheckCard), findsOneWidget);
      expect(find.text(_en.headlineTitle), findsOneWidget);
      await _open(tester);
      expect(find.byType(HeadlineCheckSheet), findsOneWidget);
      expect(find.text(_en.headlineHint), findsWidgets);
      expect(_checkButton(tester, _en).onPressed, isNull); // nothing pasted yet
    });

    testWidgets('results: the word per headline, model name, model-estimate note, no percentage', (tester) async {
      final fake = FakeHeadlineCheck();
      await _pump(tester, fake: fake);
      await _open(tester);
      await _paste(tester, 'Gold rises on weak dollar\n\nStocks fall\nMarkets wait');
      expect(find.text(_en.headlineCounter('3', '32')), findsOneWidget);
      await _check(tester, _en);
      expect(fake.calls.single, ['Gold rises on weak dollar', 'Stocks fall', 'Markets wait']);
      expect(find.text(_en.headlinePositive), findsOneWidget);
      expect(find.text(_en.headlineNegative), findsOneWidget);
      expect(find.text(_en.headlineNeutral), findsOneWidget);
      expect(find.text(_en.headlineModel('finbert-gold-v1')), findsOneWidget);
      expect(find.widgetWithText(NotAdviceNotice, _en.headlineModelNote), findsOneWidget);
      expect(find.textContaining('%'), findsNothing);
    });

    testWidgets('more than 32 headlines: counter flags it, the button is disabled', (tester) async {
      final fake = FakeHeadlineCheck();
      await _pump(tester, fake: fake);
      await _open(tester);
      await _paste(tester, List.generate(33, (i) => 'Headline $i').join('\n'));
      expect(find.text(_en.headlineCounter('33', '32')), findsOneWidget);
      expect(find.text(_en.headlineTooMany('32')), findsOneWidget);
      expect(_checkButton(tester, _en).onPressed, isNull);
      expect(fake.calls, isEmpty);
    });

    testWidgets('a line over 1000 characters: which line, button disabled', (tester) async {
      await _pump(tester, fake: FakeHeadlineCheck());
      await _open(tester);
      await _paste(tester, 'Fine\n${'y' * 1001}');
      expect(find.text(_en.headlineTooLong('2', '1000')), findsOneWidget);
      expect(_checkButton(tester, _en).onPressed, isNull);
    });

    testWidgets('503: the sheet closes, a calm note, the card is gone for the session', (tester) async {
      final container = await _pump(tester, fake: FakeHeadlineCheck(unavailable: true));
      await _open(tester);
      await _paste(tester, 'Gold rises');
      await _check(tester, _en);
      expect(find.byType(HeadlineCheckSheet), findsNothing);
      expect(find.byType(HeadlineCheckCard), findsNothing);
      expect(find.text(_en.headlineUnavailable), findsOneWidget);
      expect(container.read(headlineCheckAvailableProvider), isFalse);
    });

    testWidgets('429 with Retry-After: the wait shown under the button, the card stays', (tester) async {
      final fake = FakeHeadlineCheck(
        error: const ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(seconds: 12)),
      );
      await _pump(tester, fake: fake);
      await _open(tester);
      await _paste(tester, 'Gold rises');
      await _check(tester, _en);
      expect(find.text(_en.apiErrRateLimitedIn(12)), findsOneWidget);
      expect(find.byType(HeadlineCheckSheet), findsOneWidget);
    });

    testWidgets('offline: the button is disabled', (tester) async {
      await _pump(
        tester,
        fake: FakeHeadlineCheck(),
        overrides: [connectivityOverride(FakeConnectivitySource(NetworkStatus.offline))],
      );
      await _open(tester);
      await _paste(tester, 'Gold rises');
      expect(_checkButton(tester, _en).onPressed, isNull);
    });

    testWidgets('Clear removes the results', (tester) async {
      await _pump(tester, fake: FakeHeadlineCheck());
      await _open(tester);
      await _paste(tester, 'Gold rises');
      await _check(tester, _en);
      await tester.ensureVisible(find.text(_en.headlineClear));
      await tester.tap(find.text(_en.headlineClear));
      await tester.pumpAndSettle();
      expect(find.text(_en.headlinePositive), findsNothing);
    });

    for (final theme in ['light', 'dark']) {
      testWidgets('Arabic ($theme): RTL, Arabic labels and note', (tester) async {
        await _pump(tester, fake: FakeHeadlineCheck(), locale: 'ar', theme: theme);
        expect(find.text('أثر عنوان على الذهب'), findsOneWidget);
        await _open(tester);
        await _paste(tester, 'الذهب يرتفع\nالدولار ينخفض');
        await _check(tester, _ar);
        expect(find.text('إيجابي للذهب'), findsOneWidget);
        expect(find.text('سلبي للذهب'), findsOneWidget);
        expect(find.text('تقدير من نموذج لغوي، وليس نصيحة استثمارية.'), findsOneWidget);
        expect(Directionality.of(tester.element(find.text('إيجابي للذهب'))), TextDirection.rtl);
      });
    }

    testWidgets('text scale 2.0: card and sheet without overflow', (tester) async {
      useLargeText(tester);
      await _pump(tester, fake: FakeHeadlineCheck(), locale: 'ar');
      await _open(tester);
      await _paste(tester, 'الذهب يرتفع');
      await _check(tester, _ar);
      expect(tester.takeException(), isNull);
      expect(find.text('إيجابي للذهب'), findsOneWidget);
    });
  });
}
