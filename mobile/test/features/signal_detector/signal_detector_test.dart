// فحص توصية (`POST /api/v1/ai/signal-detector`، docs/signal-detector.md): الطلب،
// قراءة الجواب (كامل وناقص)، كل رمز خطأ، ترتيب العلامات، شاشة الإدخال (العدّاد،
// الزر المعطّل، لصق، أمثلة، الحصة، غير متصل، رسائل 422 / 503)، شاشة النتيجة لكل
// حكم بالعربي والإنجليزي، ملاحظة القواعد، آخر الفحوص بالجلسة، كرت الأداة
// بالمساعد، تطابق النصوص، والخط 2.0. خوادم وهمية بس.

import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/app_button.dart';
import 'package:trading_app/core/widgets/not_advice_notice.dart';
import 'package:trading_app/features/assistant/models/usage_quota.dart';
import 'package:trading_app/features/assistant/views/assistant_screen.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/signal_detector/data/signal_detector_dto.dart';
import 'package:trading_app/features/signal_detector/data/signal_detector_repository.dart';
import 'package:trading_app/features/signal_detector/models/signal_check.dart';
import 'package:trading_app/features/signal_detector/view_models/signal_detector_view_model.dart';
import 'package:trading_app/features/signal_detector/views/signal_check_result_screen.dart';
import 'package:trading_app/features/signal_detector/views/signal_detector_screen.dart';
import 'package:trading_app/features/signal_detector/widgets/signal_detector_labels.dart';
import 'package:trading_app/features/signal_detector/widgets/signal_detector_tool_card.dart';
import 'package:trading_app/features/signal_detector/widgets/signal_result_parts.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_assistant.dart';
import '../../helpers/fake_instrument_resolver.dart';
import '../../helpers/fake_signal_detector.dart';
import '../../helpers/test_app.dart';

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));
AppLocalizations _l(String locale) => locale == 'ar' ? _ar : _en;

final _reset = nextUtcMidnight(kTestNow);
UsageQuota _quota({int used = 3, int limit = 30}) =>
    UsageQuota(limit: limit, used: used, remaining: limit - used, resetsAt: _reset);

const _validText = 'XAUUSD BUY @ 4120\nSL: 4118\nTP1: 4126';

Future<ProviderContainer> _pumpInput(
  WidgetTester tester, {
  FakeSignalDetectorRepository? repo,
  UsageQuota? quota,
  String locale = 'en',
  String theme = 'light',
  List<Override> overrides = const [],
  double height = 2400,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(home: SignalDetectorScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: {'XAU/USD': kTestGoldId})),
      signalDetectorRepositoryProvider.overrideWithValue(repo ?? FakeSignalDetectorRepository()),
      ...assistantOverrides(chat: FakeAssistantRepository(quotaValue: quota)),
      ...overrides,
    ],
  ));
  await tester.pumpAndSettle();
  return ProviderScope.containerOf(tester.element(find.byType(SignalDetectorScreen)));
}

Finder get _field => find.byType(TextFormField);

Future<void> _enter(WidgetTester tester, String text) async {
  await tester.enterText(_field, text);
  await tester.pumpAndSettle();
}

/// الزر الرئيسي مفعّل؟
bool _checkEnabled(WidgetTester tester, AppLocalizations l10n) {
  final button = tester.widget<ButtonStyleButton>(
    find.ancestor(of: find.text(l10n.sdCheck), matching: find.bytype<ButtonStyleButton>()).first,
  );
  return button.onPressed != null;
}

Future<void> _tapCheck(WidgetTester tester, AppLocalizations l10n) async {
  await scrollTo(tester, find.text(l10n.sdCheck));
  await tester.tap(find.text(l10n.sdCheck));
  await tester.pumpAndSettle();
}

extension on CommonFinders {
  Finder bytype<T>() => byWidgetPredicate((w) => w is T);
}

void main() {
  // ── الطلب والجواب ─────────────────────────────────────────

  group('repository', () {
    test('POST /ai/signal-detector with {text, live_price: null} and a full answer parses', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, signalCheckJson()));
      final repo = ApiSignalDetectorRepository(fakeApiClient(adapter));
      final r = await repo.check(_validText);
      final req = adapter.requests.single;
      expect(req.method, 'POST');
      expect(req.uri.path, endsWith('/ai/signal-detector'));
      expect(req.data, {'text': _validText, 'live_price': null});
      expect(r.score, 100);
      expect(r.verdict, SignalVerdict.professionalSetup);
      expect(r.extraction.symbol, 'XAUUSD');
      expect(r.extraction.direction, SignalDirection.buy);
      expect(r.extraction.takeProfits, [4126.0, 4130.0]);
      expect(r.metrics.riskRewardFormatted, '1 : 3.00');
      expect(r.metrics.liveDeviation, -0.5);
      expect(r.meta.method, SignalReadMethod.model);
      expect(r.meta.priceSource, SignalPriceSource.market);
      expect(r.meta.priceAt, DateTime.utc(2026, 10, 21, 14));
      expect(r.disclaimer, isNotNull);
    });

    test('missing optional fields become null; a zone and an unknown flag severity', () {
      final json = signalCheckJson(
        score: 30,
        verdict: 'LIKELY_BS_TRAP',
        priceSource: null,
        priceAt: null,
        model: null,
        flags: [flagJson('MISSING_STOP_LOSS', 'critical', 40), flagJson('X', 'odd', 5)],
        extraction: {
          'entry_price': null,
          'entry_zone': [4110.0, 4115.0],
          'stop_loss': null,
          'direction': 'WHAT'
        },
        metrics: {'sl_points': null, 'risk_reward_ratio': null, 'risk_reward_formatted': null, 'live_price': null},
      );
      (json['metrics']! as Map).remove('tp1_points');
      final r = parseSignalCheck(json);
      expect(r.extraction.entryPrice, isNull);
      expect(r.extraction.entryZone, (4110.0, 4115.0));
      expect(r.extraction.direction, SignalDirection.unknown);
      expect(r.metrics.slPoints, isNull);
      expect(r.metrics.tp1Points, isNull);
      expect(r.metrics.livePrice, isNull);
      expect(r.meta.priceSource, isNull);
      expect(r.meta.model, isNull);
      expect(r.flags.map((f) => f.code), ['MISSING_STOP_LOSS']);
    });

    test('an answer without score, verdict, explanation or meta is not readable', () {
      for (final key in ['credibility_score', 'verdict', 'explanation', 'meta']) {
        final json = signalCheckJson()..remove(key);
        expect(signalCheckFromJson(Json(json)), isNull, reason: key);
      }
      expect(signalCheckFromJson(Json(signalCheckJson(score: 101))), isNull);
      expect(signalCheckFromJson(Json(signalCheckJson(verdict: 'MAYBE'))), isNull);
    });

    test('an unreadable 200 is a server error', () async {
      final repo = ApiSignalDetectorRepository(fakeApiClient(FakeApiAdapter((_) => const FakeReply(200, {'x': 1}))));
      await expectLater(
        repo.check('x'),
        throwsA(isA<SignalCheckFailure>().having((f) => f.kind, 'kind', SignalCheckFailureKind.server)),
      );
    });

    final cases = <(String, FakeReply, SignalCheckFailureKind)>[
      ('401', const FakeReply(401, {'detail': 'Not authenticated'}), SignalCheckFailureKind.unauthorized),
      ('403', const FakeReply(403, {'detail': 'Forbidden'}), SignalCheckFailureKind.forbidden),
      ('404', const FakeReply(404, {'detail': 'Not Found'}), SignalCheckFailureKind.notFound),
      (
        '409',
        const FakeReply(409, {
          'detail': {'code': 'busy', 'message': 'busy'},
        }),
        SignalCheckFailureKind.conflict,
      ),
      (
        '422 text',
        const FakeReply(422, {
          'detail': [
            {
              'loc': ['body', 'text'],
              'msg': 'String should have at most 800 characters',
              'type': 'string_too_long'
            },
          ],
        }),
        SignalCheckFailureKind.invalidText,
      ),
      (
        '422 other',
        const FakeReply(422, {
          'detail': [
            {
              'loc': ['body', 'extra'],
              'msg': 'Extra inputs are not permitted',
              'type': 'extra_forbidden'
            },
          ],
        }),
        SignalCheckFailureKind.invalid,
      ),
      (
        '429',
        const FakeReply(429, {'detail': 'Rate limit exceeded'}, {'Retry-After': '12'}),
        SignalCheckFailureKind.rateLimited
      ),
      ('503', const FakeReply(503, {'detail': 'unavailable'}), SignalCheckFailureKind.busy),
      ('500', const FakeReply(500, {'detail': 'boom'}), SignalCheckFailureKind.server),
      (
        'offline',
        FakeReply.fail((o) => DioException(requestOptions: o, type: DioExceptionType.connectionError)),
        SignalCheckFailureKind.offline,
      ),
      (
        'timeout',
        FakeReply.fail((o) => DioException(requestOptions: o, type: DioExceptionType.receiveTimeout)),
        SignalCheckFailureKind.timeout,
      ),
    ];
    for (final (name, reply, kind) in cases) {
      test('$name → ${kind.name}', () async {
        final repo = ApiSignalDetectorRepository(fakeApiClient(FakeApiAdapter((_) => reply), now: () => kTestNow));
        final error = await repo.check(_validText).then<Object?>((_) => null, onError: (Object e) => e);
        expect(error, isA<SignalCheckFailure>().having((f) => f.kind, 'kind', kind));
        if (name == '429') expect((error! as SignalCheckFailure).retryAfter, const Duration(seconds: 12));
      });
    }

    test('error texts: every kind has an en and ar message; a known code wins; 429 shows the seconds', () {
      for (final kind in SignalCheckFailureKind.values) {
        for (final l10n in [_en, _ar]) {
          final text = signalFailureText(l10n, SignalCheckFailure(kind));
          expect(text, isNotEmpty);
          expect(text.startsWith('sd'), isFalse, reason: 'missing key for ${kind.name}');
        }
      }
      expect(
        signalFailureText(_en, const SignalCheckFailure(SignalCheckFailureKind.conflict, code: 'busy')),
        _en.apiErrBusy,
      );
      expect(
        signalFailureText(
            _ar, const SignalCheckFailure(SignalCheckFailureKind.rateLimited, retryAfter: Duration(seconds: 9))),
        _ar.sdErrRateLimitedIn('9'),
      );
      expect(
        signalFailureText(_ar, const SignalCheckFailure(SignalCheckFailureKind.invalidText)),
        'يجب أن يكون النص بين 1 و800 حرف وألا يكون فراغات فقط.',
      );
    });

    test('a 401 from the server never shows a raw English message in Arabic', () {
      final failure = signalFailureFrom(
          const ApiException(ApiErrorKind.unauthorized, statusCode: 401, message: 'Not authenticated'));
      expect(signalFailureText(_ar, failure), _ar.sdErrSession);
    });
  });

  group('model', () {
    test('flags sort critical → high → warning → info, server order within a severity', () {
      final r = parseSignalCheck(signalCheckJson(flags: [
        flagJson('HYPE_PHRASE', 'warning', 10),
        flagJson('NO_TAKE_PROFIT', 'info', 0),
        flagJson('RR_TRAP', 'high', 35),
        flagJson('MISSING_STOP_LOSS', 'critical', 40),
        flagJson('WIDE_STOP_LOSS', 'warning', 20),
      ]));
      expect(r.flags.first.code, 'HYPE_PHRASE');
      expect(r.flagsBySeverity.map((f) => f.code), [
        'MISSING_STOP_LOSS',
        'RR_TRAP',
        'HYPE_PHRASE',
        'WIDE_STOP_LOSS',
        'NO_TAKE_PROFIT',
      ]);
    });

    test('canSend: 1–800 characters after trimming, never blank', () {
      expect(SignalDetectorViewModel.canSend(''), isFalse);
      expect(SignalDetectorViewModel.canSend('   \n '), isFalse);
      expect(SignalDetectorViewModel.canSend('a'), isTrue);
      expect(SignalDetectorViewModel.canSend('${'a' * 800}   '), isTrue);
      expect(SignalDetectorViewModel.canSend('a' * 801), isFalse);
    });

    test('examples are the web presets around the live price (4120 without one)', () {
      final ex = signalExamples(_en, null);
      expect(ex.map((e) => e.label), [_en.sdExPro, _en.sdExSlTrap, _en.sdExNoStop, _en.sdExVipAd]);
      expect(ex[0].text, 'XAUUSD BUY @ 4120\nSL: 4118\nTP1: 4126\nTP2: 4130\nRisk 1% per trade.');
      expect(ex[1].text, 'GOLD SELL 4122\nTP 4121.85\nSL 4130\nEasy money, sure shot!');
      expect(signalExamples(_en, 4380.4)[0].text, startsWith('XAUUSD BUY @ 4380\nSL: 4378'));
      for (final e in ex) {
        expect(e.text.length, lessThanOrEqualTo(ApiSignalDetectorRepository.maxChars));
      }
    });

    test('routes', () {
      expect(AppRoutes.signalCheck, '/assistant/signal-check');
      expect(AppRoutes.signalCheckResult('a b'), '/assistant/signal-check/a%20b');
    });
  });

  // ── شاشة الإدخال ───────────────────────────────────────────

  group('input screen', () {
    testWidgets('empty or blank text: the button is disabled and nothing is sent', (tester) async {
      final repo = FakeSignalDetectorRepository();
      await _pumpInput(tester, repo: repo);
      expect(find.text(_en.sdTitle), findsOneWidget);
      expect(_checkEnabled(tester, _en), isFalse);
      await _enter(tester, '   \n  ');
      expect(_checkEnabled(tester, _en), isFalse);
      await tester.tap(find.text(_en.sdCheck), warnIfMissed: false);
      await tester.pumpAndSettle();
      expect(repo.sent, isEmpty);
      expect(find.text('0 / 800'), findsOneWidget);
    });

    testWidgets('the counter counts trimmed characters; over 800 shows the limit and disables', (tester) async {
      await _pumpInput(tester);
      await _enter(tester, '  hello  ');
      expect(find.text('5 / 800'), findsOneWidget);
      expect(_checkEnabled(tester, _en), isTrue);
      await _enter(tester, 'a' * 801);
      expect(find.text('801 / 800'), findsOneWidget);
      expect(find.text(_en.sdTooLong('800')), findsOneWidget);
      expect(_checkEnabled(tester, _en), isFalse);
    });

    testWidgets('Paste puts the clipboard text in the field; an empty clipboard says so', (tester) async {
      String? clip = _validText;
      tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
        if (call.method == 'Clipboard.getData') return clip == null ? null : {'text': clip};
        return null;
      });
      addTearDown(() => tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, null));
      await _pumpInput(tester);
      await tester.tap(find.text(_en.sdPaste));
      await tester.pumpAndSettle();
      expect(tester.widget<TextFormField>(_field).controller!.text, _validText);
      await _enter(tester, '');
      clip = null;
      await tester.tap(find.text(_en.sdPaste));
      await tester.pumpAndSettle();
      expect(find.text(_en.sdPasteEmpty), findsOneWidget);
    });

    testWidgets('Examples sheet: picking one fills the field (no request until Check)', (tester) async {
      final repo = FakeSignalDetectorRepository();
      await _pumpInput(tester, repo: repo, locale: 'ar');
      await tester.tap(find.text(_ar.sdExamples));
      await tester.pumpAndSettle();
      expect(find.text(_ar.sdExNoStop), findsOneWidget);
      await tester.tap(find.text(_ar.sdExNoStop));
      await tester.pumpAndSettle();
      expect(tester.widget<TextFormField>(_field).controller!.text, startsWith('الذهب شراء الآن'));
      expect(repo.sent, isEmpty);
      expect(_checkEnabled(tester, _ar), isTrue);
    });

    testWidgets('quota line: left today, and used up = rules only', (tester) async {
      await _pumpInput(tester, quota: _quota());
      expect(find.text(_en.sdQuotaLeft('27', '30')), findsOneWidget);
    });

    testWidgets('quota used up: the check still works with the rules and says so', (tester) async {
      await _pumpInput(tester, quota: _quota(used: 30), locale: 'ar');
      expect(find.textContaining('انتهت حصة الذكاء الاصطناعي لهذا اليوم، لذا يتم الفحص بالقواعد فقط.'), findsOneWidget);
      await _enter(tester, _validText);
      expect(_checkEnabled(tester, _ar), isTrue);
    });

    testWidgets('offline: a calm line and the button is disabled', (tester) async {
      final repo = FakeSignalDetectorRepository();
      await _pumpInput(tester, repo: repo, overrides: offlineFromStart());
      expect(find.text(_en.sdOfflineLine), findsOneWidget);
      await _enter(tester, _validText);
      expect(_checkEnabled(tester, _en), isFalse);
      expect(repo.sent, isEmpty);
    });

    for (final (name, error, text) in [
      (
        '422',
        const ApiException(ApiErrorKind.validation, statusCode: 422, fieldErrors: {'text': 'too long'}),
        (AppLocalizations l) => l.sdErrInvalidText,
      ),
      ('503', const ApiException(ApiErrorKind.server, statusCode: 503), (AppLocalizations l) => l.sdErrBusy),
      ('offline', const ApiException(ApiErrorKind.network), (AppLocalizations l) => l.sdErrOffline),
      (
        '429',
        const ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(seconds: 20)),
        (AppLocalizations l) => l.sdErrRateLimitedIn('20'),
      ),
    ]) {
      for (final locale in ['en', 'ar']) {
        testWidgets('$name ($locale): the message shows, the text stays, retry works', (tester) async {
          final repo = FakeSignalDetectorRepository()..nextError = error;
          await _pumpInput(tester, repo: repo, locale: locale);
          final l10n = _l(locale);
          await _enter(tester, _validText);
          await _tapCheck(tester, l10n);
          expect(find.text(text(l10n)), findsOneWidget);
          expect(tester.widget<TextFormField>(_field).controller!.text, _validText);
          expect(find.byType(SignalCheckResultScreen), findsNothing);
          await _tapCheck(tester, l10n);
          expect(find.byType(SignalCheckResultScreen), findsOneWidget);
        });
      }
    }

    testWidgets('while checking: the button says so and a second tap sends nothing', (tester) async {
      final repo = FakeSignalDetectorRepository()..gate = Completer<void>();
      await _pumpInput(tester, repo: repo);
      await _enter(tester, _validText);
      await scrollTo(tester, find.text(_en.sdCheck));
      await tester.tap(find.text(_en.sdCheck));
      await tester.pump();
      expect(find.byType(CircularProgressIndicator), findsWidgets);
      await tester.tap(find.byType(AppButton).last, warnIfMissed: false);
      await tester.pump();
      expect(repo.sent, hasLength(1));
      repo.gate!.complete();
      await tester.pumpAndSettle();
      expect(find.byType(SignalCheckResultScreen), findsOneWidget);
    });

    testWidgets('recent checks: session only, newest first, open the result again', (tester) async {
      final repo = FakeSignalDetectorRepository();
      final container = await _pumpInput(tester, repo: repo);
      await _enter(tester, 'first signal\nmore');
      await _tapCheck(tester, _en);
      await tester.tap(find.byType(BackButton));
      await tester.pumpAndSettle();
      repo.result = parseSignalCheck(signalCheckJson(score: 30, verdict: 'LIKELY_BS_TRAP'));
      await _enter(tester, 'second signal');
      await _tapCheck(tester, _en);
      await tester.tap(find.byType(BackButton));
      await tester.pumpAndSettle();
      expect(repo.sent, ['first signal\nmore', 'second signal']);
      await _enter(tester, '');
      await scrollTo(tester, find.text('first signal'));
      expect(find.text('first signal'), findsOneWidget);
      expect(find.text('second signal'), findsOneWidget);
      final recent = container.read(signalDetectorViewModelProvider).recent;
      expect(recent.map((e) => e.preview), ['second signal', 'first signal']);
      await tester.tap(find.text('first signal'));
      await tester.pumpAndSettle();
      expect(find.text(_en.sdVerdictPro), findsOneWidget);
    });
  });

  // ── شاشة النتيجة ───────────────────────────────────────────

  group('result screen', () {
    Future<void> openResult(
      WidgetTester tester,
      Map<String, Object?> json, {
      String locale = 'en',
      String theme = 'light',
      double height = 4000,
    }) async {
      await _pumpInput(
        tester,
        repo: FakeSignalDetectorRepository(result: parseSignalCheck(json)),
        locale: locale,
        theme: theme,
        height: height,
      );
      await _enter(tester, _validText);
      await _tapCheck(tester, _l(locale));
      expect(find.byType(SignalCheckResultScreen), findsOneWidget);
    }

    for (final (verdict, score, title) in [
      ('PROFESSIONAL_SETUP', 100, (AppLocalizations l) => l.sdVerdictPro),
      ('HIGH_RISK_CAUTION', 60, (AppLocalizations l) => l.sdVerdictHighRisk),
      ('LIKELY_BS_TRAP', 20, (AppLocalizations l) => l.sdVerdictTrap),
    ]) {
      for (final locale in ['en', 'ar']) {
        testWidgets('$verdict ($locale): gauge color + verdict title + score', (tester) async {
          await openResult(tester, signalCheckJson(score: score, verdict: verdict), locale: locale);
          final l10n = _l(locale);
          expect(find.text(title(l10n)), findsOneWidget);
          expect(find.text('$score'), findsOneWidget);
          final ctx = tester.element(find.byType(SignalScoreCard));
          final ring = tester.widget<CircularProgressIndicator>(
            find.descendant(of: find.byType(SignalScoreCard), matching: find.byType(CircularProgressIndicator)),
          );
          final v = SignalVerdict.parse(verdict)!;
          expect(ring.color, verdictColor(Theme.of(ctx).extension()!, v));
          expect(ring.value, closeTo(score / 100, 0.001));
        });
      }
    }

    testWidgets('Arabic verdict titles are the agreed wording', (tester) async {
      expect(_ar.sdVerdictPro, 'إعداد احترافي');
      expect(_ar.sdVerdictHighRisk, 'مخاطرة عالية: يُنصح بالحذر');
      expect(_ar.sdVerdictTrap, 'على الأرجح فخ مضلل');
    });

    for (final locale in ['en', 'ar']) {
      testWidgets('flags ($locale): server text as-is, sorted by severity, penalties as numbers', (tester) async {
        await openResult(
          tester,
          signalCheckJson(score: 15, verdict: 'LIKELY_BS_TRAP', flags: [
            flagJson('HYPE_PHRASE', 'warning', 10,
                titleEn: 'Hype phrase', titleAr: 'عبارة ترويجية', en: 'Says "sure shot".', ar: 'يقول "sure shot".'),
            flagJson('NO_TAKE_PROFIT', 'info', 0, titleEn: 'No target', titleAr: 'لا يوجد هدف'),
            flagJson('MISSING_STOP_LOSS', 'critical', 40, titleEn: 'No stop loss', titleAr: 'لا يوجد وقف خسارة'),
            flagJson('RR_TRAP', 'high', 35, titleEn: 'R:R trap', titleAr: 'فخ العائد'),
          ]),
          locale: locale,
        );
        final l10n = _l(locale);
        final titles = locale == 'en'
            ? ['No stop loss', 'R:R trap', 'Hype phrase', 'No target']
            : ['لا يوجد وقف خسارة', 'فخ العائد', 'عبارة ترويجية', 'لا يوجد هدف'];
        final ys = [for (final t in titles) tester.getTopLeft(find.text(t)).dy];
        expect(ys, orderedEquals([...ys]..sort()));
        expect(find.text('−40'), findsOneWidget);
        expect(find.text('−35'), findsOneWidget);
        expect(find.text('−10'), findsOneWidget);
        expect(find.text('−0'), findsNothing);
        expect(find.text(l10n.sdSevCritical), findsOneWidget);
        expect(find.text(l10n.sdSevInfo), findsOneWidget);
        expect(find.text(locale == 'en' ? 'Says "sure shot".' : 'يقول "sure shot".'), findsOneWidget);
      });
    }

    testWidgets('no flags: the "none" line', (tester) async {
      await openResult(tester, signalCheckJson());
      expect(find.text(_en.sdNoFlags), findsOneWidget);
    });

    testWidgets('explanation in the screen language (Arabic)', (tester) async {
      await openResult(tester, signalCheckJson(), locale: 'ar');
      expect(find.textContaining('إعداد احترافي: درجة المصداقية'), findsOneWidget);
      expect(find.textContaining('Professional setup: credibility'), findsNothing);
    });

    testWidgets('levels table, R:R and the live price distance with a Western-digit time', (tester) async {
      await openResult(tester, signalCheckJson(), locale: 'ar');
      expect(find.text(_ar.sdExtracted), findsOneWidget);
      expect(find.text('XAUUSD'), findsOneWidget);
      expect(find.text(_ar.sdDirBuy), findsOneWidget);
      expect(find.text('4,120.00'), findsWidgets);
      expect(find.text('4,126.00, 4,130.00'), findsOneWidget);
      expect(find.textContaining('1 : 3.00'), findsWidgets);
      expect(find.text('4,120.50'), findsOneWidget);
      final source = tester
          .widgetList<Text>(find.byType(Text))
          .map((t) => t.data ?? '')
          .firstWhere((t) => t.startsWith('مصدر السعر الحي'));
      expect(source, contains('سوق المنصة'));
      expect(RegExp('[\u0660-\u0669\u06F0-\u06F9]').hasMatch(source), isFalse);
      expect(RegExp(r'\d{1,2}:\d{2}').hasMatch(source), isTrue);
    });

    testWidgets('rules fallback: "analysed with rules only" + the server note', (tester) async {
      await openResult(
        tester,
        signalCheckJson(
            method: 'rules',
            model: null,
            note: 'The daily AI quota is used up.',
            score: 55,
            verdict: 'HIGH_RISK_CAUTION'),
        locale: 'ar',
      );
      expect(find.text('تم التحليل بالقواعد فقط'), findsOneWidget);
      expect(find.text('The daily AI quota is used up.'), findsOneWidget);
    });

    testWidgets('model read: the model name, no rules note', (tester) async {
      await openResult(tester, signalCheckJson());
      expect(find.text(_en.sdReadByModelNamed('gemini-2.5-flash')), findsOneWidget);
      expect(find.text(_en.sdRulesOnly), findsNothing);
    });

    testWidgets('the server disclaimer (en) and the not-advice notice', (tester) async {
      await openResult(tester, signalCheckJson());
      expect(find.text('Educational risk analysis only, not financial advice.'), findsOneWidget);
      expect(find.byType(NotAdviceNotice), findsOneWidget);
    });

    testWidgets('sections follow the web order', (tester) async {
      await openResult(tester, signalCheckJson(flags: [flagJson('RR_TRAP', 'high', 35)]));
      double y(Type t) => tester.getTopLeft(find.byType(t)).dy;
      final order = [
        SignalScoreCard,
        SignalRiskRewardCard,
        SignalFlagsCard,
        SignalExplanationCard,
        SignalLevelsCard,
        SignalMethodNote,
        SignalDisclaimer,
        NotAdviceNotice,
      ].map(y).toList();
      expect(order, orderedEquals([...order]..sort()));
    });

    testWidgets('an unknown id (not in this session): calm empty state', (tester) async {
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(const TestApp(home: SignalCheckResultScreen(checkId: 'gone'))));
      await tester.pumpAndSettle();
      expect(find.text(_en.sdNotFoundTitle), findsOneWidget);
    });

    for (final (locale, theme) in [('en', 'light'), ('en', 'dark'), ('ar', 'light'), ('ar', 'dark')]) {
      testWidgets('text scale 2.0 ($locale, $theme): input and result fit, 48 dp', (tester) async {
        useLargeText(tester);
        await openResult(
          tester,
          signalCheckJson(
            score: 20,
            verdict: 'LIKELY_BS_TRAP',
            method: 'rules',
            note: 'The model is off.',
            flags: [flagJson('MISSING_STOP_LOSS', 'critical', 40), flagJson('HYPE_PHRASE', 'warning', 10)],
          ),
          locale: locale,
          theme: theme,
          height: 9000,
        );
        expect(tester.takeException(), isNull);
        await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
        await tester.tap(find.byType(BackButton));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
      });
    }
  });

  // ── المدخل بالمساعد ───────────────────────────────────────

  group('assistant entry', () {
    for (final locale in ['en', 'ar']) {
      testWidgets('tool card under chart analysis opens the input screen ($locale)', (tester) async {
        usePhoneSize(tester, height: 1600);
        await tester.pumpWidget(await testScope(
          const TestApp(home: AssistantScreen()),
          locale: locale,
          overrides: [
            instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: {'XAU/USD': kTestGoldId})),
            ...assistantOverrides(chart: FakeChartAnalysisRepository(quotaValue: _quota(limit: 5, used: 1))),
          ],
        ));
        await tester.pumpAndSettle();
        final l10n = _l(locale);
        expect(find.byType(SignalDetectorToolCard), findsOneWidget);
        expect(find.text(l10n.sdToolTitle), findsOneWidget);
        expect(find.text(l10n.sdToolHint), findsOneWidget);
        expect(
          tester.getTopLeft(find.byType(SignalDetectorToolCard)).dy,
          greaterThan(tester.getTopLeft(find.text(l10n.chartActionTitle)).dy),
        );
        await tester.tap(find.byType(SignalDetectorToolCard));
        await tester.pumpAndSettle();
        expect(find.byType(SignalDetectorScreen), findsOneWidget);
        expect(find.text(l10n.sdTitle), findsOneWidget);
      });
    }

    test('Arabic entry wording', () {
      expect(_ar.sdToolTitle, 'فحص توصية');
      expect(_ar.sdToolHint, 'الصق توصية من قناة لمعرفة مدى مصداقيتها');
      expect(_ar.sdTitle, 'فحص مصداقية توصية');
      expect(_ar.sdCheck, 'افحص التوصية');
      expect(_ar.sdPaste, 'لصق');
      expect(_ar.sdExamples, 'أمثلة');
      expect(_ar.sdRulesOnly, 'تم التحليل بالقواعد فقط');
    });
  });

  // ── النصوص ─────────────────────────────────────────────────

  group('l10n', () {
    test('every sd key exists in en and ar with the same placeholders, Western digits, no "BS"', () {
      final en = AppLocalizations.keysFor('en').where((k) => k.startsWith('sd')).toSet();
      final ar = AppLocalizations.keysFor('ar').where((k) => k.startsWith('sd')).toSet();
      expect(en, isNotEmpty);
      expect(ar, en);
      final eastern = RegExp('[\u0660-\u0669\u06F0-\u06F9]');
      final ph = RegExp(r'\{(\w+)\}');
      for (final k in en) {
        final e = _en.engineText(k)!, a = _ar.engineText(k)!;
        expect(ph.allMatches(a).map((m) => m[1]).toSet(), ph.allMatches(e).map((m) => m[1]).toSet(), reason: k);
        expect(eastern.hasMatch(a), isFalse, reason: k);
        expect(RegExp(r'\bBS\b').hasMatch(e) || RegExp(r'\bBS\b').hasMatch(a), isFalse, reason: k);
      }
    });
  });
}
