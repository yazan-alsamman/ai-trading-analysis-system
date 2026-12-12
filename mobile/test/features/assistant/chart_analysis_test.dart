// R7b: تحليل صورة الشارت حقيقي دايمًا (`POST /api/v1/analysis/chart-image`،
// docs/chart-analysis.md + openapi `ChartAnalysisRead`). بناء الطلب (multipart:
// `image` + `language`)، فحص الحجم والنوع قبل الرفع، قراءة الجواب مع الحقول
// الناقصة (reader / reader_skipped: الموجود بينعرض والناقص بينخفى)، الحصة من
// `GET /analysis/chart-image/quota`، كل خطأ موثّق بنصه، شاشة النتيجة، EN/AR،
// light/dark، الخط 2.0. خوادم وهمية بس.

import 'dart:async';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/direction_badge.dart';
import 'package:trading_app/core/widgets/not_advice_notice.dart';
import 'package:trading_app/features/assistant/data/chart_analysis_dto.dart';
import 'package:trading_app/features/assistant/data/chart_analysis_repository.dart';
import 'package:trading_app/features/assistant/data/chart_image_picker.dart';
import 'package:trading_app/features/assistant/models/assistant_models.dart';
import 'package:trading_app/features/assistant/models/chart_analysis.dart';
import 'package:trading_app/features/assistant/models/usage_quota.dart';
import 'package:trading_app/features/assistant/view_models/assistant_view_model.dart';
import 'package:trading_app/features/assistant/view_models/chart_quota_view_model.dart';
import 'package:trading_app/features/assistant/views/assistant_screen.dart';
import 'package:trading_app/features/assistant/views/chart_analysis_screen.dart';
import 'package:trading_app/features/assistant/widgets/chat_messages.dart';
import 'package:trading_app/features/assistant/widgets/quota_line.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/markets/views/market_screen.dart';
import 'package:trading_app/features/signals/widgets/ai_setup_widgets.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_assistant.dart';
import '../../helpers/fake_instrument_resolver.dart';
import '../../helpers/test_app.dart';

final _reset = nextUtcMidnight(kTestNow);
UsageQuota _quota({int used = 2}) => UsageQuota(limit: 5, used: used, remaining: 5 - used, resetsAt: _reset);

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));

ChartAnalysisResult _parse(Map<String, Object?> json) => chartAnalysisFromJson(Json(json))!;

Future<ProviderContainer> _pumpAssistant(
  WidgetTester tester, {
  FakeChartAnalysisRepository? chart,
  FakeChartImagePicker? picker,
  String locale = 'en',
  String theme = 'light',
  List<Override> overrides = const [],
  double height = 812,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(home: AssistantScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: {'XAU/USD': kTestGoldId})),
      ...assistantOverrides(chart: chart ?? FakeChartAnalysisRepository(quotaValue: _quota()), picker: picker),
      ...overrides,
    ],
  ));
  await tester.pumpAndSettle();
  return ProviderScope.containerOf(tester.element(find.byType(AssistantScreen)));
}

Future<void> _pumpResult(
  WidgetTester tester,
  FakeChartAnalysisRepository chart, {
  String id = 'ca-1',
  String locale = 'en',
  String theme = 'light',
  List<Override> overrides = const [],
  double height = 2400,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    TestApp(home: ChartAnalysisScreen(analysisId: id)),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [...assistantOverrides(chart: chart), ...overrides],
  ));
  await tester.pumpAndSettle();
}

/// اختيار صورة من المعرض عبر الـ sheet
Future<void> _pick(WidgetTester tester, {AppLocalizations? l10n}) async {
  final t = l10n ?? _en;
  final action = find.widgetWithText(FilledButton, t.chartActionTitle).first;
  await scrollTo(tester, action);
  await tester.tap(action);
  await tester.pumpAndSettle();
  await tester.tap(find.text(t.chooseFromGallery));
  await tester.pumpAndSettle();
}

void main() {
  // ── Size / type checks before upload ─────────────────────────

  group('checks before upload', () {
    test('PNG, JPEG and WebP by their bytes; GIF and garbage are not accepted', () {
      expect(chartImageTypeOf(pngBytes()), ChartImageType.png);
      expect(chartImageTypeOf(jpegBytes()), ChartImageType.jpeg);
      expect(chartImageTypeOf(webpBytes()), ChartImageType.webp);
      expect(chartImageTypeOf(gifBytes()), isNull);
      expect(chartImageTypeOf(Uint8List.fromList([1, 2, 3])), isNull);
    });

    test('over 5 MB = too large (even before reading); wrong type; empty = unreadable', () {
      expect(validateChartImage(sizeBytes: 64, bytes: pngBytes()), isNull);
      expect(validateChartImage(sizeBytes: kChartImageMaxBytes, bytes: pngBytes()), isNull);
      expect(validateChartImage(sizeBytes: kChartImageMaxBytes + 1, bytes: pngBytes()), ChartImageProblem.tooLarge);
      expect(validateChartImage(sizeBytes: 30 << 20, bytes: null), ChartImageProblem.tooLarge);
      expect(validateChartImage(sizeBytes: 64, bytes: gifBytes()), ChartImageProblem.wrongType);
      expect(validateChartImage(sizeBytes: 0, bytes: Uint8List(0)), ChartImageProblem.unreadable);
      expect(kChartImageMaxBytes, 5242880);
    });

    test('the preview line: type and size', () {
      final draft = ChartDraft(path: '/a/b/chart.png', bytes: pngBytes(), sizeBytes: 1258291);
      expect(chartSizeText(_en, draft), 'PNG · 1.2 MB');
      expect(draft.fileName, 'chart.png');
      final gif = ChartDraft(path: 'x.gif', bytes: gifBytes(), sizeBytes: 100);
      expect(chartSizeText(_en, gif), '0.1 MB');
    });
  });

  // ── Request building ─────────────────────────────────────────

  group('request building', () {
    test('form fields: language ar / en (no symbol / timeframe hints)', () {
      expect(ApiChartAnalysisRepository.formFields(language: 'ar'), {'language': 'ar'});
      expect(ApiChartAnalysisRepository.formFields(language: 'en'), {'language': 'en'});
      expect(ApiChartAnalysisRepository.path, '/analysis/chart-image');
    });

    test('end to end: multipart POST with "image" (bytes, name, MIME) and "language"; quota GET', () async {
      final adapter = FakeApiAdapter((o) {
        if (o.path.endsWith('/quota')) return FakeReply(200, quotaJson(used: 1));
        return FakeReply(201, chartAnalysisJson());
      });
      final repo = ApiChartAnalysisRepository(fakeApiClient(adapter));
      final q = await repo.quota();
      expect((q.limit, q.remaining), (5, 4));
      final result = await repo.analyze(
        ChartImageUpload(bytes: webpBytes(), fileName: 'shot.webp', type: ChartImageType.webp),
        language: 'ar',
      );
      expect(result.id, 'ca-1');
      final post = adapter.requests.last;
      expect(post.method, 'POST');
      expect(post.uri.path, endsWith('/analysis/chart-image'));
      final form = post.data as FormData;
      expect({for (final f in form.fields) f.key: f.value}, {'language': 'ar'});
      final file = form.files.single;
      expect(file.key, 'image');
      expect(file.value.filename, 'shot.webp');
      expect(file.value.contentType.toString(), 'image/webp');
      expect(file.value.length, 64);
      expect(adapter.to('/quota').single.method, 'GET');
    });

    test('GET /{id} for a result the session no longer has; 404 = null', () async {
      final adapter = FakeApiAdapter((o) {
        if (o.path.endsWith('/ca-9')) return FakeReply(200, chartAnalysisJson(id: 'ca-9'));
        return const FakeReply(404, {
          'detail': {'code': 'not_found', 'message': 'Not found'},
        });
      });
      final repo = ApiChartAnalysisRepository(fakeApiClient(adapter));
      expect((await repo.byId('ca-9'))!.id, 'ca-9');
      expect(await repo.byId('missing'), isNull);
    });
  });

  // ── Response parsing ─────────────────────────────────────────

  group('response parsing', () {
    test('a full result', () {
      final r = _parse(chartAnalysisJson(cached: true));
      expect(r.isOk, isTrue);
      expect(r.cached, isTrue);
      expect(r.symbol, 'XAUUSD');
      expect(r.timeframe, '15m');
      expect(r.trend, ChartTrend.up);
      expect(r.trendStrength, 0.7);
      expect(r.idea!.action, ChartAction.buy);
      expect((r.idea!.entry, r.idea!.stopLoss, r.idea!.takeProfit, r.idea!.riskReward), (2662.4, 2648.0, 2690.0, 1.9));
      expect(r.idea!.hasZone, isTrue);
      expect(r.supportLevels, [2650.5, 2640.0]);
      expect(r.resistanceLevels, [2680.25]);
      expect(r.patterns.single.name, 'Ascending triangle');
      expect(r.indicators.single.reading, '58, rising');
      expect(r.reasoning, hasLength(2));
      expect(r.warnings, hasLength(1));
      expect(r.levelsSource, ChartLevelsSource.engine);
      expect(r.engine!.symbol, 'XAU/USD');
      expect(r.reader!.candles, 84);
      expect(r.readerSkipped, isNull);
      expect(r.triad, isNull);
    });

    test('reader missing and reader_skipped sent: only the reason is kept', () {
      final r = _parse(chartAnalysisJson(withReader: false));
      expect(r.reader, isNull);
      expect(r.readerSkipped, 'no_axis');
    });

    test('both reader fields missing = both null (nothing to show)', () {
      final json = chartAnalysisJson();
      (json['result']! as Map).remove('reader');
      final r = _parse(json);
      expect(r.reader, isNull);
      expect(r.readerSkipped, isNull);
    });

    test('a minimal result: every optional section is empty or null', () {
      final r = _parse(chartAnalysisJson(result: {
        'symbol_guess': null,
        'timeframe_guess': null,
        'trend': null,
        'trend_strength': null,
        'patterns': null,
        'support_levels': null,
        'resistance_levels': null,
        'indicators_seen': null,
        'idea': null,
        'summary': null,
        'reasoning': null,
        'warnings': null,
        'disclaimer': null,
        'engine': null,
        'reader': null,
        'levels_source': null,
      }));
      expect(r.isOk, isTrue);
      expect((r.symbol, r.timeframe, r.trend, r.idea, r.summary, r.engine, r.reader), (null, null, null, null, null, null, null));
      expect(r.patterns, isEmpty);
      expect(r.hasLevels, isFalse);
      expect(r.levelsSource, ChartLevelsSource.model);
    });

    test('engine idea: confidence null (never a made-up percentage); wait has no plan', () {
      final r = _parse(chartAnalysisJson(result: {
        'idea': {'action': 'wait', 'confidence': null},
      }));
      expect(r.idea!.action, ChartAction.wait);
      expect(r.idea!.confidence, isNull);
      expect(r.idea!.hasPlan, isFalse);
    });

    test('bad numbers are dropped; ratios are kept in 0..1', () {
      final r = _parse(chartAnalysisJson(result: {
        'support_levels': [-1, 0, 2650.5, 'x'],
        'trend_strength': 3,
      }));
      expect(r.supportLevels, [2650.5]);
      expect(r.trendStrength, 1.0);
    });

    test('status not ok = not a result screen; no id = unreadable', () {
      expect(_parse(chartAnalysisJson(status: 'not_chart')).isOk, isFalse);
      expect(chartAnalysisFromJson(const Json({'status': 'ok'})), isNull);
    });

    test('TRIAD verdict and text when sent', () {
      final r = _parse(chartAnalysisJson(result: {
        'triad': {'verdict': 'NO_TRADE', 'text': 'Wait for the breakout.', 'label': 'demo'},
      }));
      expect(r.triad!.verdict, 'NO_TRADE');
      expect(r.triad!.text, 'Wait for the breakout.');
    });
  });

  // ── Errors ───────────────────────────────────────────────────

  group('errors', () {
    final cases = <(ApiException, ChartFailureKind, String)>[
      (apiError(429, 'quota_exceeded', resetAt: _reset), ChartFailureKind.quota, _en.chartErrQuota),
      (apiError(413, 'image_too_large'), ChartFailureKind.tooLarge, _en.chartErrTooLarge),
      (apiError(413, null), ChartFailureKind.tooLarge, _en.chartErrTooLarge),
      (apiError(415, 'unsupported_image'), ChartFailureKind.wrongType, _en.chartErrWrongType),
      (apiError(422, 'image_too_small'), ChartFailureKind.tooSmall, _en.chartErrTooSmall),
      (apiError(422, 'image_too_many_pixels'), ChartFailureKind.tooManyPixels, _en.chartErrTooManyPixels),
      (apiError(422, 'invalid_image'), ChartFailureKind.invalidImage, _en.chartErrInvalid),
      (apiError(422, 'not_a_chart'), ChartFailureKind.notChart, _en.chartErrNotChart),
      (apiError(422, 'could_not_analyse'), ChartFailureKind.couldNotAnalyse, _en.chartErrCouldNot),
      (apiError(422, 'blocked'), ChartFailureKind.couldNotAnalyse, _en.chartErrCouldNot),
      (apiError(503, 'busy', retryAfter: const Duration(seconds: 10)), ChartFailureKind.busy, _en.chartErrBusyIn('10')),
      (apiError(503, 'model_busy'), ChartFailureKind.busy, _en.chartErrBusy),
      (apiError(503, 'timeout'), ChartFailureKind.busy, _en.chartErrBusy),
      (apiError(503, 'not_configured'), ChartFailureKind.unavailable, _en.chartErrUnavailable),
      (const ApiException(ApiErrorKind.timeout), ChartFailureKind.timeout, _en.chartErrTimeout),
      (const ApiException(ApiErrorKind.network), ChartFailureKind.offline, _en.chartOffline),
    ];
    for (final (error, kind, text) in cases) {
      test('${error.statusCode ?? error.kind.name} ${error.code ?? ''} → ${kind.name}', () {
        final failure = chartFailureFrom(error);
        expect(failure.kind, kind);
        expect(chartFailureText(_en, failure, now: kTestNow), startsWith(text));
      });
    }

    test('quota reached says when it resets (device time zone); unknown reset = no time', () {
      final withReset = chartFailureText(_en, chartFailureFrom(apiError(429, 'quota_exceeded', resetAt: _reset)), now: kTestNow);
      expect(withReset, '${_en.chartErrQuota} ${quotaResetText(_en, _reset, kTestNow)}');
      final without = chartFailureText(_en, chartFailureFrom(apiError(429, 'quota_exceeded')), now: kTestNow);
      expect(without, _en.chartErrQuota);
    });

    test('quotaResetText: today or tomorrow in the device zone', () {
      final local = _reset.toLocal();
      final sameDay = DateTime(local.year, local.month, local.day, 0, 1);
      expect(quotaResetText(_en, _reset, sameDay), startsWith('Resets at'));
      expect(quotaResetText(_en, _reset, sameDay.subtract(const Duration(days: 1))), startsWith('Resets tomorrow'));
    });

    test('a real 429 with Retry-After maps end to end', () async {
      final adapter = FakeApiAdapter(
        (_) => const FakeReply(
          429,
          {
            'detail': {'code': 'quota_exceeded', 'message': 'Daily limit reached', 'limit': 5},
          },
          {'Retry-After': '35700'},
        ),
      );
      final repo = ApiChartAnalysisRepository(fakeApiClient(adapter, now: () => kTestNow));
      final error = await repo
          .analyze(ChartImageUpload(bytes: pngBytes(), fileName: 'a.png', type: ChartImageType.png), language: 'en')
          .then<Object?>((_) => null, onError: (Object e) => e);
      expect(error, isA<ChartAnalysisFailure>().having((f) => f.kind, 'kind', ChartFailureKind.quota));
      expect((error! as ChartAnalysisFailure).resetAt, kTestNow.add(const Duration(seconds: 35700)));
    });

    test('a 200 with status not_chart is an error, not a result', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(201, chartAnalysisJson(status: 'not_chart')));
      final repo = ApiChartAnalysisRepository(fakeApiClient(adapter));
      await expectLater(
        repo.analyze(ChartImageUpload(bytes: pngBytes(), fileName: 'a.png', type: ChartImageType.png), language: 'en'),
        throwsA(isA<ChartAnalysisFailure>()),
      );
    });
  });

  // ── View model ───────────────────────────────────────────────

  group('AssistantViewModel: chart flow', () {
    Future<ProviderContainer> container(FakeChartAnalysisRepository chart, {FakeChartImagePicker? picker}) =>
        vmContainer(assistantOverrides(chart: chart, picker: picker ?? FakeChartImagePicker()));

    test('pick → preview; too large / wrong type are flagged and never sent', () async {
      final picker = FakeChartImagePicker(const ChartPicked('/p/big.png', null, sizeBytes: 9 << 20));
      final chart = FakeChartAnalysisRepository();
      final c = await container(chart, picker: picker);
      final vm = c.read(assistantViewModelProvider.notifier);
      await vm.pickChart(ChartImageSource.gallery);
      expect(c.read(assistantViewModelProvider).draft!.problem, ChartImageProblem.tooLarge);
      await vm.analyzeChart();
      expect(chart.uploads, isEmpty);

      picker.next = ChartPicked('/p/a.gif', gifBytes());
      await vm.pickChart(ChartImageSource.gallery);
      expect(c.read(assistantViewModelProvider).draft!.problem, ChartImageProblem.wrongType);
      await vm.analyzeChart();
      expect(chart.uploads, isEmpty);

      picker.next = const ChartPickFailed();
      expect(await vm.pickChart(ChartImageSource.camera), isFalse);
    });

    test('Send → image + result in the chat, draft cleared, result stored, quota re-read', () async {
      final chart = FakeChartAnalysisRepository(quotaValue: _quota(used: 1));
      final c = await container(chart);
      final vm = c.read(assistantViewModelProvider.notifier);
      await c.read(chartQuotaProvider.future);
      await vm.pickChart(ChartImageSource.gallery);
      await vm.analyzeChart();
      final s = c.read(assistantViewModelProvider);
      expect(s.draft, isNull);
      expect(s.messages.map((m) => m.runtimeType), [UserImage, ChartResultMessage]);
      expect(chart.uploads.single.image.type, ChartImageType.png);
      expect(chart.uploads.single.language, 'en');
      expect(c.read(chartResultsProvider)['ca-1'], isNotNull);
      await Future<void>.delayed(Duration.zero);
      expect(c.read(chartQuotaProvider).valueOrNull!.remaining, 3);
    });

    test('a double tap on Send uploads once', () async {
      final chart = FakeChartAnalysisRepository()..gate = Completer<void>();
      final c = await container(chart);
      final vm = c.read(assistantViewModelProvider.notifier);
      await vm.pickChart(ChartImageSource.gallery);
      final first = vm.analyzeChart();
      await vm.analyzeChart();
      chart.gate!.complete();
      await first;
      expect(chart.uploads, hasLength(1));
    });

    test('Cancel keeps the preview and drops the late result from the chat', () async {
      final chart = FakeChartAnalysisRepository()..gate = Completer<void>();
      final c = await container(chart);
      final vm = c.read(assistantViewModelProvider.notifier);
      await vm.pickChart(ChartImageSource.gallery);
      final future = vm.analyzeChart();
      vm.cancelChart();
      chart.gate!.complete();
      await future;
      final s = c.read(assistantViewModelProvider);
      expect(s.messages, isEmpty);
      expect(s.draft, isNotNull);
      expect(s.chartStatus, ChartStatus.idle);
    });

    test('offline: says why and sends nothing', () async {
      final chart = FakeChartAnalysisRepository();
      final c = await container(chart);
      final vm = c.read(assistantViewModelProvider.notifier);
      await vm.pickChart(ChartImageSource.gallery);
      c.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
      await vm.analyzeChart();
      expect(chart.uploads, isEmpty);
      expect(c.read(assistantViewModelProvider).chartFailure!.kind, ChartFailureKind.offline);
    });

    test('quota reached: failed with the reset time and the quota drops to 0; Try again works later', () async {
      final chart = FakeChartAnalysisRepository(quotaValue: _quota(used: 4))
        ..nextError = apiError(429, 'quota_exceeded', resetAt: _reset);
      final c = await container(chart);
      await c.read(chartQuotaProvider.future);
      chart.quotaValue = null;
      final vm = c.read(assistantViewModelProvider.notifier);
      await vm.pickChart(ChartImageSource.gallery);
      await vm.analyzeChart();
      final s = c.read(assistantViewModelProvider);
      expect(s.chartStatus, ChartStatus.failed);
      expect(s.chartFailure!.resetAt, _reset);
      expect(c.read(chartQuotaProvider).valueOrNull!.reached, isTrue);
      await vm.analyzeChart();
      expect(c.read(assistantViewModelProvider).messages, hasLength(2));
    });

    test('server busy → failed; Try again sends the same image again', () async {
      final chart = FakeChartAnalysisRepository()..nextError = apiError(503, 'busy');
      final c = await container(chart);
      final vm = c.read(assistantViewModelProvider.notifier);
      await vm.pickChart(ChartImageSource.gallery);
      await vm.analyzeChart();
      expect(c.read(assistantViewModelProvider).chartFailure!.kind, ChartFailureKind.busy);
      await vm.analyzeChart();
      expect(chart.uploads, hasLength(2));
      expect(identical(chart.uploads.first.image.bytes, chart.uploads.last.image.bytes), isTrue);
    });

    test('a result is never sent to the chat endpoint (separate features)', () async {
      final chart = FakeChartAnalysisRepository();
      final chat = FakeAssistantRepository();
      final c = await vmContainer(assistantOverrides(chart: chart, chat: chat, picker: FakeChartImagePicker()));
      final vm = c.read(assistantViewModelProvider.notifier);
      await vm.pickChart(ChartImageSource.gallery);
      await vm.analyzeChart();
      await vm.send('And now?');
      expect(chat.asked.single.turns, hasLength(1));
    });
  });

  // ── Assistant screen: the chart entry point ───────────────────

  group('chart entry point', () {
    testWidgets('action card with the server quota line', (tester) async {
      await _pumpAssistant(tester);
      expect(find.text(_en.chartActionTitle), findsWidgets);
      expect(find.text(_en.chartQuotaLeft('3', '5')), findsOneWidget);
    });

    testWidgets('quota not reported: no quota line, the action still works', (tester) async {
      await _pumpAssistant(tester, chart: FakeChartAnalysisRepository());
      expect(find.textContaining('analyses left today'), findsNothing);
      await _pick(tester);
      expect(find.text(_en.asstSend), findsOneWidget);
    });

    testWidgets('pick → preview with type, size, Remove and Send; Remove clears it', (tester) async {
      final handle = tester.ensureSemantics();
      await _pumpAssistant(tester);
      await _pick(tester);
      expect(find.bySemanticsLabel(_en.chartPreviewLabel), findsOneWidget);
      handle.dispose();
      expect(find.text('PNG · 0.1 MB'), findsOneWidget);
      expect(find.text(_en.asstSend), findsOneWidget);
      await tester.tap(find.text(_en.chartRemove));
      await tester.pumpAndSettle();
      expect(find.text(_en.asstSend), findsNothing);
    });

    testWidgets('over 5 MB: the error shows before sending, no Send button', (tester) async {
      final chart = FakeChartAnalysisRepository();
      await _pumpAssistant(
        tester,
        chart: chart,
        picker: FakeChartImagePicker(const ChartPicked('/p/big.png', null, sizeBytes: 7 << 20)),
      );
      await _pick(tester);
      expect(find.text(_en.chartErrTooLarge), findsOneWidget);
      expect(find.text('7 MB'), findsOneWidget);
      expect(find.text(_en.asstSend), findsNothing);
      expect(chart.uploads, isEmpty);
    });

    testWidgets('wrong type: the error shows before sending', (tester) async {
      await _pumpAssistant(tester, picker: FakeChartImagePicker(ChartPicked('/p/a.gif', gifBytes())));
      await _pick(tester);
      expect(find.text(_en.chartErrWrongType), findsOneWidget);
      expect(find.text(_en.asstSend), findsNothing);
    });

    testWidgets('a picker failure explains it in a snackbar', (tester) async {
      await _pumpAssistant(tester, picker: FakeChartImagePicker(const ChartPickFailed()));
      await _pick(tester);
      expect(find.text(_en.asstImageUnreadable), findsOneWidget);
    });

    testWidgets('Send → announced progress with Cancel → result card → View analysis opens the result screen',
        (tester) async {
      final chart = FakeChartAnalysisRepository(quotaValue: _quota())..gate = Completer<void>();
      await _pumpAssistant(tester, chart: chart);
      await _pick(tester);
      await tester.tap(find.text(_en.asstSend));
      await tester.pump();
      expect(find.text(_en.chartAnalyzing), findsOneWidget);
      expect(find.text(_en.cancel), findsOneWidget);
      chart.gate!.complete();
      await tester.pumpAndSettle();
      expect(find.byType(UserImageBubble), findsOneWidget);
      expect(find.byType(ChartResultCard), findsOneWidget);
      expect(find.descendant(of: find.byType(ChartResultCard), matching: find.byType(DirectionBadge)), findsOneWidget);
      expect(find.text('Uptrend, strength 70%'), findsOneWidget);
      await tester.tap(find.text(_en.chartViewAnalysis));
      await tester.pumpAndSettle();
      expect(find.byType(ChartAnalysisScreen), findsOneWidget);
    });

    testWidgets('Cancel stops the analysis and keeps the preview', (tester) async {
      final chart = FakeChartAnalysisRepository()..gate = Completer<void>();
      await _pumpAssistant(tester, chart: chart);
      await _pick(tester);
      await tester.tap(find.text(_en.asstSend));
      await tester.pump();
      await tester.tap(find.text(_en.cancel));
      await tester.pump();
      chart.gate!.complete();
      await tester.pumpAndSettle();
      expect(find.byType(ChartResultCard), findsNothing);
      expect(find.text(_en.asstSend), findsOneWidget);
    });

    for (final (error, text) in [
      (apiError(422, 'not_a_chart'), _en.chartErrNotChart),
      (apiError(503, 'busy', retryAfter: const Duration(seconds: 10)), _en.chartErrBusyIn('10')),
      (apiError(413, 'image_too_large'), _en.chartErrTooLarge),
      (const ApiException(ApiErrorKind.timeout), _en.chartErrTimeout),
    ]) {
      testWidgets('server error ${error.code ?? error.kind.name}: the reason and Try again', (tester) async {
        final chart = FakeChartAnalysisRepository()..nextError = error;
        await _pumpAssistant(tester, chart: chart);
        await _pick(tester);
        await tester.tap(find.text(_en.asstSend));
        await tester.pumpAndSettle();
        expect(find.text(text), findsOneWidget);
        await tester.tap(find.text(_en.tryAgain));
        await tester.pumpAndSettle();
        expect(find.byType(ChartResultCard), findsOneWidget);
      });
    }

    testWidgets('quota reached: action disabled, "no analyses left" with the reset time, chat still works',
        (tester) async {
      await _pumpAssistant(tester, chart: FakeChartAnalysisRepository(quotaValue: _quota(used: 5)));
      final button = tester.widget<FilledButton>(find.widgetWithText(FilledButton, _en.chartActionTitle).first);
      expect(button.onPressed, isNull);
      expect(find.textContaining('No analyses left today.'), findsOneWidget);
      expect(find.text(_en.chartLimitChat), findsOneWidget);
      expect(tester.widget<TextField>(find.byType(TextField)).enabled, isTrue);
    });

    testWidgets('offline: action disabled; nothing is sent', (tester) async {
      await _pumpAssistant(
        tester,
        overrides: [connectivityOverride(FakeConnectivitySource(NetworkStatus.offline))],
      );
      final button = tester.widget<FilledButton>(find.widgetWithText(FilledButton, _en.chartActionTitle).first);
      expect(button.onPressed, isNull);
    });

    testWidgets('reduced motion: progress is text only (no moving bar)', (tester) async {
      tester.platformDispatcher.accessibilityFeaturesTestValue = const FakeAccessibilityFeatures(disableAnimations: true);
      addTearDown(tester.platformDispatcher.clearAccessibilityFeaturesTestValue);
      final chart = FakeChartAnalysisRepository()..gate = Completer<void>();
      await _pumpAssistant(tester, chart: chart);
      await _pick(tester);
      await tester.tap(find.text(_en.asstSend));
      await tester.pump();
      expect(find.byType(LinearProgressIndicator), findsNothing);
      expect(find.text(_en.chartAnalyzing), findsOneWidget);
      chart.gate!.complete();
      await tester.pumpAndSettle();
    });
  });

  // ── Result screen ────────────────────────────────────────────

  group('result screen', () {
    FakeChartAnalysisRepository stored(ChartAnalysisResult r) => FakeChartAnalysisRepository(quotaValue: _quota())
      ..stored[r.id] = r;

    testWidgets('all sections in order: idea, summary, levels, patterns, indicators, why, warnings; one notice last',
        (tester) async {
      await _pumpResult(tester, stored(chartResult()));
      expect(find.text(_en.chartResultTitle), findsOneWidget);
      expect(find.byType(DirectionBadge), findsOneWidget);
      expect(find.text('Long'), findsOneWidget);
      expect(find.byType(LevelsRow), findsOneWidget);
      expect(find.text('2662.40'), findsOneWidget);
      expect(find.text('2648.00'), findsOneWidget);
      expect(find.text('2690.00'), findsOneWidget);
      expect(find.text(_en.chartEntryZone('2660.00', '2664.00')), findsOneWidget);
      expect(find.text(_en.chartConfidence('62%')), findsOneWidget);
      final titles = [
        _en.chartSummaryTitle,
        _en.chartKeyLevels,
        _en.chartPatternsTitle,
        _en.chartIndicatorsTitle,
        _en.chartReasoningTitle,
        _en.chartWarningsTitle,
      ];
      final ys = [for (final t in titles) tester.getTopLeft(_title(t)).dy];
      for (var i = 1; i < ys.length; i++) {
        expect(ys[i], greaterThan(ys[i - 1]), reason: titles[i]);
      }
      expect(find.text(_en.chartLevelsEngine('XAU/USD', '15m')), findsOneWidget);
      expect(find.text(_en.chartQuotaLeft('3', '5')), findsOneWidget);
      expect(find.text('Educational analysis, not financial advice.'), findsOneWidget);
      // R7b2: تنبيه واحد آخر شي (نص الخادم)، بدون NotAdviceNotice تبع الإشارات
      expect(find.byType(NotAdviceNotice), findsNothing);
      final notice = tester.getTopLeft(find.byType(ChartDisclaimer)).dy;
      expect(notice, greaterThan(tester.getTopLeft(find.byType(QuotaLine)).dy));
      expect(tester.takeException(), isNull);
    });

    testWidgets('sections without server data are hidden (minimal result)', (tester) async {
      final r = chartResult(result: {
        'patterns': null,
        'indicators_seen': null,
        'reasoning': null,
        'warnings': null,
        'support_levels': null,
        'resistance_levels': null,
        'idea': null,
        'reader': null,
        'summary': null,
      });
      await _pumpResult(tester, stored(r));
      for (final t in [
        _en.chartSummaryTitle,
        _en.chartKeyLevels,
        _en.chartPatternsTitle,
        _en.chartIndicatorsTitle,
        _en.chartReasoningTitle,
        _en.chartWarningsTitle,
        _en.chartTriadTitle,
      ]) {
        expect(_title(t), findsNothing, reason: t);
      }
      expect(find.byType(LevelsRow), findsNothing);
      expect(find.byType(ChartDisclaimer), findsOneWidget);
    });

    testWidgets('reader sent: its candles line; no reader_skipped line', (tester) async {
      await _pumpResult(tester, stored(chartResult(result: {'levels_source': 'reader'})));
      expect(find.text(_en.chartLevelsReaderCandles('84')), findsOneWidget);
      expect(find.textContaining('Chart reader not used'), findsNothing);
    });

    testWidgets('reader missing, reader_skipped sent: only its reason', (tester) async {
      await _pumpResult(tester, stored(chartResult(withReader: false)));
      expect(find.text(_en.chartReaderSkipped(_en.chartReaderNoAxis)), findsOneWidget);
      expect(find.textContaining('candles in the picture'), findsNothing);
    });

    testWidgets('neither reader field: no reader line at all', (tester) async {
      final json = chartAnalysisJson();
      (json['result']! as Map).remove('reader');
      await _pumpResult(tester, stored(_parse(json)));
      expect(find.textContaining('Chart reader'), findsNothing);
      expect(find.textContaining('candles in the picture'), findsNothing);
      expect(find.text(_en.chartLevelsEngine('XAU/USD', '15m')), findsOneWidget);
    });

    testWidgets('a wait idea: the Wait badge (icon + word), no plan row', (tester) async {
      final r = chartResult(result: {
        'idea': {'action': 'wait'},
      });
      await _pumpResult(tester, stored(r));
      expect(find.text(_en.chartActionWait), findsOneWidget);
      expect(find.byIcon(Icons.pause_rounded), findsOneWidget);
      expect(find.byType(LevelsRow), findsNothing);
    });

    testWidgets('cached result says it was not counted', (tester) async {
      await _pumpResult(tester, stored(chartResult(cached: true)));
      expect(find.text(_en.chartStored), findsOneWidget);
    });

    testWidgets('TRIAD verdict when sent', (tester) async {
      await _pumpResult(
        tester,
        stored(chartResult(result: {
          'triad': {'verdict': 'SIGNAL', 'text': 'Breakout confirmed.'},
        })),
      );
      expect(find.text(_en.chartTriadSignal), findsOneWidget);
      expect(find.text('Breakout confirmed.'), findsOneWidget);
    });

    testWidgets('not found → empty state with Back to the assistant', (tester) async {
      await _pumpResult(tester, FakeChartAnalysisRepository(), id: 'gone');
      expect(find.text(_en.chartResultNotFound), findsOneWidget);
      expect(find.text(_en.chartBackToAssistant), findsOneWidget);
    });

    testWidgets('offline load → offline state with Try again', (tester) async {
      final repo = FakeChartAnalysisRepository()..byIdError = const ApiException(ApiErrorKind.network);
      await _pumpResult(tester, repo, id: 'x');
      expect(find.text(_en.apiErrOffline), findsOneWidget);
      expect(find.text(_en.tryAgain), findsOneWidget);
    });

    testWidgets('server error load → error state', (tester) async {
      final repo = FakeChartAnalysisRepository()..byIdError = apiError(500, null);
      await _pumpResult(tester, repo, id: 'x');
      expect(find.text(_en.chartResultError), findsOneWidget);
    });

    testWidgets('semantics: the hero card reads idea, trend and time as one node', (tester) async {
      final handle = tester.ensureSemantics();
      await _pumpResult(tester, stored(chartResult()));
      expect(find.bySemanticsLabel(RegExp(r'^The AI’s idea: Long\. Trend: Uptrend, strength 70%\. Analysed')),
          findsOneWidget);
      handle.dispose();
    });

    testWidgets('the route: /assistant/chart-analysis/{id}', (tester) async {
      expect(AppRoutes.chartAnalysis('ca 1'), '/assistant/chart-analysis/ca%201');
    });

    for (final (locale, theme) in [('en', 'light'), ('en', 'dark'), ('ar', 'light'), ('ar', 'dark')]) {
      testWidgets('text scale 2.0 ($locale, $theme): every section fits, 48 dp', (tester) async {
        useLargeText(tester);
        await _pumpResult(
          tester,
          stored(chartResult(result: {
            'triad': {'verdict': 'NO_TRADE', 'text': 'Wait.'},
          })),
          locale: locale,
          theme: theme,
          height: 6000,
        );
        expect(tester.takeException(), isNull);
        final l10n = locale == 'en' ? _en : _ar;
        expect(find.text(l10n.chartResultTitle), findsOneWidget);
        expect(find.byType(ChartDisclaimer), findsOneWidget);
        await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
      });
    }

    for (final (locale, theme) in [('en', 'dark'), ('ar', 'light')]) {
      testWidgets('text scale 2.0 ($locale, $theme): the preview, a failure and the result card fit', (tester) async {
        useLargeText(tester);
        final chart = FakeChartAnalysisRepository(quotaValue: _quota())..nextError = apiError(503, 'busy');
        await _pumpAssistant(tester, chart: chart, locale: locale, theme: theme);
        final l10n = locale == 'en' ? _en : _ar;
        await _pick(tester, l10n: l10n);
        // المعاينة محل الزر (فوق): رجوع لأول القائمة
        await tester.drag(find.byType(ListView).first, const Offset(0, 3000));
        await tester.pumpAndSettle();
        await scrollTo(tester, find.text(l10n.asstSend));
        await tester.tap(find.text(l10n.asstSend));
        await tester.pumpAndSettle();
        expect(find.text(l10n.chartErrBusy), findsOneWidget);
        await scrollTo(tester, find.text(l10n.tryAgain));
        await tester.tap(find.text(l10n.tryAgain));
        await tester.pumpAndSettle();
        expect(find.byType(ChartResultCard), findsOneWidget);
        expect(tester.takeException(), isNull);
      });
    }
  });

  // ── Simulated pairs keep working ──────────────────────────────

  testWidgets('simulated pairs still work and stay tagged (EUR/USD Market: read, Request analysis, forecast)',
      (tester) async {
    usePhoneSize(tester, height: 3000);
    await tester.pumpWidget(await testScope(
      TestApp(initialRoute: AppRoutes.market('EUR/USD')),
      overrides: aiSetupsOverrides(FakeAiSetupsServer()),
    ));
    await tester.pumpAndSettle();
    expect(find.byType(MarketScreen), findsOneWidget);
    expect(find.text('Simulated'), findsWidgets);
    expect(find.text('Request analysis'), findsOneWidget);
    expect(find.text('Forecast'), findsOneWidget);
  });

  test('AR texts exist for every chart error', () {
    for (final t in [
      _ar.chartErrQuota,
      _ar.chartErrTooLarge,
      _ar.chartErrWrongType,
      _ar.chartErrBusy,
      _ar.chartErrTimeout,
      _ar.chartOffline,
      _ar.chatErrQuota,
      _ar.chatErrBusy,
      _ar.chatErrOffline,
    ]) {
      expect(t, isNot(isEmpty));
      expect(t, isNot(equals(_en.chartErrQuota)));
    }
  });
}

/// نص بالضبط (العناوين ممكن تكون بأحرف كبيرة: Eyebrow)
Finder _title(String text) =>
    find.byWidgetPredicate((w) => w is Text && w.data != null && w.data!.toLowerCase() == text.toLowerCase());
