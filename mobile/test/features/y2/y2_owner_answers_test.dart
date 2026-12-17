// Y2: the backend owner's answers of 2026-12-13 (live after PR 140 is deployed).
// Chart-image analysis timeouts + "Check result", the server 24h quote with the
// old-server fallback, the 7-day news mood, backtest periods on 1m and the gold
// data start. (The Plans removal is in router_test / profile_screen_test.)
// Fakes only: no live server.

import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/app_lifecycle.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/data/sha256.dart';
import 'package:trading_app/core/format/unit_text.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/realtime_client.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/direction_text.dart';
import 'package:trading_app/features/assistant/data/chart_analysis_dto.dart';
import 'package:trading_app/features/assistant/data/chart_analysis_repository.dart';
import 'package:trading_app/features/assistant/models/chart_analysis.dart';
import 'package:trading_app/features/assistant/models/usage_quota.dart';
import 'package:trading_app/features/assistant/views/assistant_screen.dart';
import 'package:trading_app/features/assistant/widgets/chat_messages.dart';
import 'package:trading_app/features/home/views/home_screen.dart';
import 'package:trading_app/features/home/widgets/gold_header_card.dart';
import 'package:trading_app/features/markets/data/api_market_data_repository.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/markets/data/market_providers.dart';
import 'package:trading_app/features/markets/data/market_status.dart';
import 'package:trading_app/features/markets/data/server_quote.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/markets/widgets/market_status_pill.dart';
import 'package:trading_app/features/news/data/news_repository.dart';
import 'package:trading_app/features/news/models/news_models.dart';
import 'package:trading_app/features/news/widgets/news_section.dart';
import 'package:trading_app/features/strategy_lab/models/strategy_lab_models.dart' hide nextUtcMidnight;
import 'package:trading_app/features/strategy_lab/view_models/strategy_lab_providers.dart';
import 'package:trading_app/features/strategy_lab/views/strategy_lab_screen.dart';
import 'package:trading_app/features/strategy_lab/widgets/strategy_lab_text.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_assistant.dart';
import '../../helpers/fake_instrument_resolver.dart';
import '../../helpers/fake_market.dart';
import '../../helpers/fake_realtime.dart';
import '../../helpers/fake_strategy_lab.dart';
import '../../helpers/test_app.dart';

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));

const _goldId = 'srv-gold';

// ── B: chart-image analysis ──────────────────────────────────

UsageQuota _quota({int used = 2}) =>
    UsageQuota(limit: 5, used: used, remaining: 5 - used, resetsAt: nextUtcMidnight(kTestNow));

Future<ProviderContainer> _pumpAssistant(
  WidgetTester tester,
  FakeChartAnalysisRepository chart, {
  String locale = 'en',
  String theme = 'light',
  double height = 812,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(home: AssistantScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: {'XAU/USD': kTestGoldId})),
      ...assistantOverrides(chart: chart),
    ],
  ));
  await tester.pumpAndSettle();
  return ProviderScope.containerOf(tester.element(find.byType(AssistantScreen)));
}

Future<void> _pickAndSend(WidgetTester tester, AppLocalizations l10n) async {
  final action = find.widgetWithText(FilledButton, l10n.chartActionTitle).first;
  await scrollTo(tester, action);
  await tester.tap(action);
  await tester.pumpAndSettle();
  await tester.tap(find.text(l10n.chooseFromGallery));
  await tester.pumpAndSettle();
  // the preview replaces the action (above): back to the top of the list
  await tester.drag(find.byType(ListView).first, const Offset(0, 3000));
  await tester.pumpAndSettle();
  await scrollTo(tester, find.text(l10n.asstSend));
  await tester.tap(find.text(l10n.asstSend));
}

ChartAnalysisResult _saved({required String sha256, String language = 'en', DateTime? at, String id = 'ca-saved'}) =>
    chartAnalysisFromJson(Json.from(chartAnalysisJson(id: id, sha256: sha256, language: language, createdAt: at)))!;

// ── C: quote endpoint ─────────────────────────────────────────

Map<String, Object?> _quoteJson({
  Object? price = 2624.0,
  Object? ref = 2600.0,
  double change = 1.25,
  double changeAbs = 32.4,
  double? high = 2631.5,
  double? low = 2588.25,
  bool? closed = false,
}) =>
    {
      'instrument_id': _goldId,
      'price': price,
      'change_24h': change,
      'change_24h_abs': changeAbs,
      'ref_price': ref,
      'ref_ts': '2026-10-20T14:04:00Z',
      if (high != null) 'high_24h': high,
      if (low != null) 'low_24h': low,
      if (closed != null) 'market_closed': closed,
    };

Map<String, Object?> _hourlySeries() => {
      'instrument_id': _goldId,
      'timeframe': '1h',
      'candles': [
        for (var i = 0; i < 25; i++)
          {
            'time': DateTime.utc(2026, 10, 21, 14).subtract(Duration(hours: 24 - i)).millisecondsSinceEpoch ~/ 1000,
            'open': 2600.0 + i,
            'high': 2601.0 + i,
            'low': 2599.0 + i,
            'close': 2600.0 + i,
            'volume': 10,
          },
      ],
    };

/// Fake server: `/quote` answers [quote] (status + body), candles = 25 hourly bars
FakeApiAdapter _quoteServer({int status = 200, Object? body}) => FakeApiAdapter((o) {
      if (o.uri.path.endsWith('/quote')) return FakeReply(status, body ?? _quoteJson());
      return FakeReply(200, _hourlySeries());
    });

/// Home with a counted real-side fake: quotes = the server quote parsed by the app
final class _ServerGold extends FakeMarketDataRepository {
  _ServerGold(this.json);

  Map<String, Object?> json;
  int quoteCalls = 0;

  @override
  Future<List<Quote>> quotes() async {
    quoteCalls++;
    return [quoteFromServerJson('XAU/USD', json, now: kTestNow)];
  }

  @override
  Stream<List<Quote>> ticks() => const Stream.empty();
}

final class _Active extends AppActiveNotifier {
  @override
  bool build() => true;

  void set(bool value) => state = value;
}

Future<ProviderContainer> _pumpHome(
  WidgetTester tester,
  _ServerGold repo, {
  String locale = 'en',
  String theme = 'light',
  List<Override> overrides = const [],
}) async {
  usePhoneSize(tester, height: 1800);
  await tester.pumpWidget(await testScope(
    const TestApp(home: HomeScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      marketDataRepositoryProvider.overrideWithValue(repo),
      appActiveProvider.overrideWith(_Active.new),
      ...overrides,
    ],
  ));
  await tester.pumpAndSettle();
  return ProviderScope.containerOf(tester.element(find.byType(HomeScreen)));
}

DirectionText _headerChange(WidgetTester tester) =>
    tester.widget<DirectionText>(find.descendant(of: find.byType(GoldHeaderCard), matching: find.byType(DirectionText)));

// ── D: news mood ──────────────────────────────────────────────

Map<String, Object?> _sentiment(String window, int p, int n, int neg) => {
      'window': window,
      'overall': {
        'articles': p + n + neg,
        'scored': p + n + neg,
        'positive': p,
        'neutral': n,
        'negative': neg,
        'mean_score': p + n + neg == 0 ? null : 0.2,
      },
      'instruments': const [],
    };

Future<void> _pumpMood(WidgetTester tester, MarketMood mood, {String locale = 'en', String theme = 'light'}) async {
  usePhoneSize(tester);
  await tester.pumpWidget(await testScope(
    TestApp(home: Scaffold(body: Padding(padding: const EdgeInsets.all(16), child: MoodLine(mood: mood)))),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
  ));
  await tester.pumpAndSettle();
}

// ── E: strategy lab ───────────────────────────────────────────

Future<FakeStrategyLabRepository> _pumpLab(
  WidgetTester tester, {
  FakeStrategyLabRepository? repo,
  String locale = 'en',
  String theme = 'light',
}) async {
  final r = repo ?? FakeStrategyLabRepository();
  usePhoneSize(tester, height: 5000);
  await tester.pumpWidget(await testScope(
    const TestApp(initialRoute: AppRoutes.strategyLab),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      ...aiSetupsOverrides(FakeAiSetupsServer(), real: const {'XAU/USD': kTestGoldId}),
      ...strategyLabOverrides(r),
    ],
  ));
  await tester.pumpAndSettle();
  return r;
}

/// the chip rows scroll sideways: bring the chip into view first
Future<void> _tapChip(WidgetTester tester, String label) async {
  final chip = find.widgetWithText(ChoiceChip, label);
  await tester.ensureVisible(chip);
  await tester.pumpAndSettle();
  await tester.tap(chip);
}

ChoiceChip _chip(WidgetTester tester, String label) =>
    tester.widget<ChoiceChip>(find.widgetWithText(ChoiceChip, label));

const _tooManyBars = ApiException(
  ApiErrorKind.validation,
  statusCode: 422,
  message: 'The range has 352,000 1m bars; at most 200,000 per backtest (shorten the range or use a higher timeframe)',
);

void main() {
  // ═══════════════════════════ B ═══════════════════════════
  group('B: chart-image analysis (150 s, still analysing, Check result)', () {
    test('the upload request: send / receive 150 s, connect timeout unchanged; other requests keep the defaults',
        () async {
      final adapter = FakeApiAdapter((o) => o.method == 'POST'
          ? FakeReply(200, chartAnalysisJson())
          : const FakeReply(200, {'limit': 5, 'used': 1, 'remaining': 4, 'resets_at': '2026-10-22T00:00:00Z'}));
      final client = fakeApiClient(adapter);
      final repo = ApiChartAnalysisRepository(client);
      await repo.analyze(
        ChartImageUpload(bytes: pngBytes(), fileName: 'chart.png', type: ChartImageType.png),
        language: 'en',
      );
      final upload = adapter.requests.single;
      expect(upload.sendTimeout, const Duration(seconds: 150));
      expect(upload.receiveTimeout, const Duration(seconds: 150));
      expect(upload.connectTimeout, client.dio.options.connectTimeout);
      await repo.quota();
      expect(adapter.requests.last.receiveTimeout, client.dio.options.receiveTimeout);
      expect(client.dio.options.receiveTimeout, isNot(const Duration(seconds: 150)));
    });

    test('history match: same sha256 + language, at or after the attempt; newest first; sha256 case-insensitive', () {
      final t = DateTime.utc(2026, 10, 21, 14);
      expect(chartAnalysisFromJson(Json.from(chartAnalysisJson(sha256: 'ABC')))!.imageSha256, 'abc');
      final items = [
        _saved(sha256: 'other', at: t.add(const Duration(minutes: 3)), id: 'x'),
        _saved(sha256: 'abc', language: 'ar', at: t.add(const Duration(minutes: 2)), id: 'ar'),
        _saved(sha256: 'abc', at: t.add(const Duration(minutes: 1)), id: 'hit'),
        _saved(sha256: 'abc', at: t.subtract(const Duration(minutes: 1)), id: 'old'),
      ];
      expect(matchRecent(items, sha256: 'ABC', language: 'en', since: t)?.id, 'hit');
      expect(matchRecent(items, sha256: 'abc', language: 'ar', since: t)?.id, 'ar');
      expect(matchRecent(items, sha256: 'abc', language: 'en', since: t.add(const Duration(minutes: 5))), isNull);
      expect(matchRecent(items, sha256: 'nope', language: 'en', since: t), isNull);
    });

    test('GET /analysis/chart-image (limit 5) → the match; an error → null (re-send instead)', () async {
      final sha = sha256Hex(pngBytes());
      final adapter = FakeApiAdapter((o) => FakeReply(200, {
            'items': [chartAnalysisJson(id: 'srv-1', sha256: sha, createdAt: DateTime.utc(2026, 10, 21, 14, 1))],
            'total': 1,
            'limit': 5,
            'offset': 0,
          }));
      final repo = ApiChartAnalysisRepository(fakeApiClient(adapter));
      final hit = await repo.recentFor(sha256: sha, language: 'en', since: DateTime.utc(2026, 10, 21, 14));
      expect(hit?.id, 'srv-1');
      expect(adapter.requests.single.method, 'GET');
      expect(adapter.requests.single.uri.queryParameters, {'limit': '5', 'offset': '0'});
      adapter.handler = (o) => const FakeReply(500, {'detail': 'boom'});
      expect(await repo.recentFor(sha256: sha, language: 'en', since: DateTime.utc(2026)), isNull);
    });

    testWidgets('after 20 s: "Still analysing…" (announced) and Cancel stays; Cancel aborts the upload', (tester) async {
      final chart = FakeChartAnalysisRepository(quotaValue: _quota())..gate = Completer<void>();
      await _pumpAssistant(tester, chart);
      await _pickAndSend(tester, _en);
      await tester.pump();
      final still = _en.chartStillAnalysing(UnitText(_en).minutes(2));
      expect(still, 'Still analysing, this can take up to 2 minutes');
      await tester.pump(const Duration(seconds: 19));
      expect(find.text(still), findsNothing);
      await tester.pump(const Duration(seconds: 1));
      expect(find.text(still), findsOneWidget);
      expect(find.text(_en.cancel), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp('Still analysing')), findsWidgets);
      final quotaBefore = chart.quotaCalls;
      await tester.tap(find.text(_en.cancel));
      await tester.pump();
      expect(chart.lastCancelToken!.isCancelled, isTrue, reason: 'the attempt returns to the quota on the server');
      chart.gate!.complete();
      await tester.pumpAndSettle();
      expect(find.text(still), findsNothing);
      expect(chart.quotaCalls, greaterThan(quotaBefore), reason: 'quota line refreshed after cancel');
    });

    for (final error in [const ApiException(ApiErrorKind.timeout), const ApiException(ApiErrorKind.network)]) {
      testWidgets('${error.kind.name}: "taking longer" + Check result re-sends the SAME bytes (no new pick); quota refreshed',
          (tester) async {
        final chart = FakeChartAnalysisRepository(quotaValue: _quota())..nextError = error;
        final picker = FakeChartImagePicker();
        usePhoneSize(tester);
        await tester.pumpWidget(await testScope(
          const TestApp(home: AssistantScreen()),
          overrides: [
            instrumentResolverProvider.overrideWithValue(FakeInstrumentResolver(real: {'XAU/USD': kTestGoldId})),
            ...assistantOverrides(chart: chart, picker: picker),
          ],
        ));
        await tester.pumpAndSettle();
        await _pickAndSend(tester, _en);
        await tester.pumpAndSettle();
        expect(find.text(_en.chartTakingLong), findsOneWidget);
        expect(find.text(_en.chartCheckResult), findsOneWidget);
        expect(find.text(_en.tryAgain), findsNothing);
        final quotaAfterFailure = chart.quotaCalls;
        expect(quotaAfterFailure, greaterThanOrEqualTo(2), reason: 'first read + refresh after the outcome');
        final picks = picker.calls;
        await tester.tap(find.text(_en.chartCheckResult));
        await tester.pumpAndSettle();
        expect(picker.calls, picks, reason: 'never picks a new image');
        expect(chart.historyCalls, 1);
        expect(chart.uploads, hasLength(2));
        expect(chart.uploads.last.image.bytes, same(chart.uploads.first.image.bytes));
        expect(find.byType(ChartResultCard), findsOneWidget);
        expect(chart.quotaCalls, greaterThan(quotaAfterFailure));
      });
    }

    testWidgets('Check result: a saved result in the history (same image, after the attempt) is shown without a re-send',
        (tester) async {
      final chart = FakeChartAnalysisRepository(quotaValue: _quota())..nextError = const ApiException(ApiErrorKind.timeout);
      await _pumpAssistant(tester, chart);
      await _pickAndSend(tester, _en);
      await tester.pumpAndSettle();
      chart.history = [_saved(sha256: sha256Hex(pngBytes()), at: DateTime.now().toUtc())];
      await tester.tap(find.text(_en.chartCheckResult));
      await tester.pumpAndSettle();
      expect(chart.uploads, hasLength(1), reason: 'the history had it');
      expect(find.byType(ChartResultCard), findsOneWidget);
    });

    for (final (locale, theme) in [('ar', 'dark'), ('en', 'dark')]) {
      testWidgets('"taking longer" + Check result in $locale / $theme at text scale 2.0: no overflow, 48 dp', (tester) async {
        final l10n = AppLocalizations(Locale(locale));
        useLargeText(tester);
        final chart = FakeChartAnalysisRepository(quotaValue: _quota())..nextError = const ApiException(ApiErrorKind.timeout);
        await _pumpAssistant(tester, chart, locale: locale, theme: theme);
        await _pickAndSend(tester, l10n);
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        final check = find.text(l10n.chartCheckResult);
        expect(check, findsOneWidget);
        await scrollTo(tester, check);
        expect(tester.getSize(find.ancestor(of: check, matching: find.byWidgetPredicate((w) => w is ButtonStyleButton)).first).height,
            greaterThanOrEqualTo(48));
        if (locale == 'ar') {
          expect(Directionality.of(tester.element(check)), TextDirection.rtl);
          expect(l10n.chartStillAnalysing(UnitText(l10n).minutes(2)), contains('دقائق'));
        }
      });
    }
  });

  // ═══════════════════════════ C ═══════════════════════════
  group('C: server 24h quote (GET /market/instruments/{id}/quote)', () {
    test('parsing: server change, abs change, ref_price, 24h range, market_closed; open market = fetch time', () {
      final q = quoteFromServerJson('XAU/USD', _quoteJson(), now: kTestNow);
      expect(q.price, 2624);
      expect(q.reference, 2600);
      expect(q.changePercent, 1.25, reason: 'the server number, not (2624 − 2600) / 2600');
      expect(q.changeAbs, 32.4);
      expect(q.high24h, 2631.5);
      expect(q.low24h, 2588.25);
      expect(q.hasRange, isTrue);
      expect(q.marketClosed, isFalse);
      expect(q.closed, isFalse);
      expect(q.time, kTestNow);
    });

    test('market_closed true → closed, time = end of the last 1-minute candle (ref_ts + 24 h + 1 min)', () {
      final q = quoteFromServerJson('XAU/USD', _quoteJson(closed: true), now: kTestNow);
      expect(q.closed, isTrue);
      expect(q.marketClosed, isTrue);
      expect(q.time, DateTime.utc(2026, 10, 21, 14, 5));
    });

    test('bad shape: missing / non-positive price or ref_price, not an object → UnexpectedQuoteShape', () {
      for (final raw in [
        _quoteJson(price: null),
        _quoteJson(ref: 0),
        _quoteJson(price: 'x'),
        ['not', 'an', 'object'],
        null,
      ]) {
        expect(() => quoteFromServerJson('XAU/USD', raw, now: kTestNow), throwsA(isA<UnexpectedQuoteShape>()));
      }
      final noRange = quoteFromServerJson('XAU/USD', _quoteJson(high: null, low: null, closed: null), now: kTestNow);
      expect(noRange.hasRange, isFalse);
      expect(noRange.marketClosed, isNull);
    });

    ApiMarketDataRepository repo(FakeApiAdapter adapter, QuoteEndpointGate gate, {RealtimeClient? realtime}) =>
        ApiMarketDataRepository(
          fakeApiClient(adapter, now: () => kTestNow),
          resolver: FakeInstrumentResolver(real: {'XAU/USD': _goldId}),
          now: () => kTestNow,
          quoteGate: gate,
          realtime: realtime,
        );

    test('one quote request for gold (server id), no candle request; values from the server', () async {
      final adapter = _quoteServer();
      final gate = QuoteEndpointGate();
      final q = (await repo(adapter, gate).quotes()).single;
      expect(adapter.requests.single.uri.path, endsWith('/market/instruments/$_goldId/quote'));
      expect(q.changePercent, 1.25);
      expect(gate.unsupported, isFalse);
    });

    test('one request at a time: two quotes() calls together share one request', () async {
      final gate = Completer<void>();
      final adapter = FakeApiAdapter((o) async {
        await gate.future;
        return FakeReply(200, _quoteJson());
      });
      final r = repo(adapter, QuoteEndpointGate());
      final a = r.quotes();
      final b = r.quotes();
      gate.complete();
      await Future.wait([a, b]);
      expect(adapter.to('/quote'), hasLength(1));
    });

    for (final (name, status, body) in [
      ('404 (old server)', 404, {'detail': 'Not Found'}),
      ('405', 405, {'detail': 'Method Not Allowed'}),
      ('unexpected shape', 200, {'something': 'else'}),
    ]) {
      test('$name → the old calculation (hourly candles), no error; retried only after resume', () async {
        final adapter = _quoteServer(status: status, body: body);
        final gate = QuoteEndpointGate();
        final r = repo(adapter, gate);
        final q = (await r.quotes()).single;
        expect(q.price, 2624);
        expect(q.reference, 2600);
        expect(q.changePercent, closeTo(24 / 2600 * 100, 1e-9));
        expect(q.hasRange, isFalse);
        expect(gate.unsupported, isTrue);
        await r.quotes();
        expect(adapter.to('/quote'), hasLength(1), reason: 'not asked again until resume');
        gate.retry();
        await r.quotes();
        expect(adapter.to('/quote'), hasLength(2));
      });
    }

    test('a network / 5xx error → candles this time, the endpoint stays on', () async {
      final adapter = _quoteServer(status: 503, body: {'detail': 'busy'});
      final gate = QuoteEndpointGate();
      final q = (await repo(adapter, gate).quotes()).single;
      expect(q.price, 2624);
      expect(gate.unsupported, isFalse);
    });

    test('live price between fetches: change = (live − ref_price) / ref_price; the range follows the price', () async {
      final timers = FakeRealtimeTimers();
      final connector = FakeRealtimeConnector(timers: timers);
      final client = RealtimeClient(
        url: 'ws://test/ws/market',
        connector: connector.call,
        accessToken: () async => 'access-1',
        refreshTokens: (_) async => throw StateError('no refresh expected'),
        timers: timers,
        random: const FixedRandom(),
        log: (_) {},
      );
      addTearDown(client.dispose);
      final r = repo(_quoteServer(), QuoteEndpointGate(), realtime: client);
      expect((await r.quotes()).single.changePercent, 1.25);
      final got = <Quote>[];
      r.ticks().listen(got.addAll);
      await flushRealtime();
      connector.last.push(candleFrame(_goldId, '1m', DateTime.utc(2026, 10, 21, 14, 5), 2640));
      await flushRealtime();
      final tick = got.single;
      expect(tick.price, 2640);
      expect(tick.reference, 2600);
      expect(tick.changePercent, closeTo(40 / 2600 * 100, 1e-9));
      expect(tick.high24h, 2640, reason: 'a new high extends the 24h range');
      expect(tick.low24h, 2588.25);
    });

    testWidgets('Home header: the server change + "24h range L – H" (in the screen-reader label)', (tester) async {
      await _pumpHome(tester, _ServerGold(_quoteJson()));
      expect(_headerChange(tester).value, 1.25);
      final range = goldRangeText(_en, const Instrument(symbol: 'XAU/USD', kind: MarketKind.commodity, precision: 2),
          quoteFromServerJson('XAU/USD', _quoteJson(), now: kTestNow))!;
      expect(range, contains('24h range'));
      expect(find.text(range), findsOneWidget);
      final node = tester.getSemantics(find.descendant(of: find.byType(GoldHeaderCard), matching: find.byType(MarketStatusPill)));
      expect(node.label, contains('24h range'));
    });

    testWidgets('no high / low from the server → no range line', (tester) async {
      await _pumpHome(tester, _ServerGold(_quoteJson(high: null, low: null)));
      expect(find.textContaining('24h range'), findsNothing);
    });

    testWidgets('market_closed overrides the session calendar (Wednesday = open locally)', (tester) async {
      final c = await _pumpHome(tester, _ServerGold(_quoteJson(closed: true)));
      expect(c.read(marketStatusProvider('XAU/USD')), const MarketStatus.closed());
    });

    for (final closed in [false, null]) {
      testWidgets('market_closed $closed → the usual status (not closed)', (tester) async {
        final c = await _pumpHome(tester, _ServerGold(_quoteJson(closed: closed)));
        expect(c.read(marketStatusProvider('XAU/USD')), isNot(const MarketStatus.closed()));
      });
    }

    testWidgets('refresh: on load, every 5 min while visible, on resume (endpoint retried); none in the background or offline',
        (tester) async {
      final repo = _ServerGold(_quoteJson());
      final gate = QuoteEndpointGate()..markUnsupported();
      final net = FakeConnectivitySource();
      final c = await _pumpHome(tester, repo,
          overrides: [quoteEndpointGateProvider.overrideWithValue(gate), connectivityOverride(net)]);
      expect(repo.quoteCalls, 1);
      await tester.pump(kQuoteRefreshEvery);
      await tester.pump();
      expect(repo.quoteCalls, 2);
      final active = c.read(appActiveProvider.notifier) as _Active;
      active.set(false);
      await tester.pump(kQuoteRefreshEvery);
      await tester.pump();
      expect(repo.quoteCalls, 2, reason: 'no request in the background');
      expect(gate.unsupported, isTrue);
      active.set(true);
      await tester.pump();
      await tester.pump();
      expect(repo.quoteCalls, 3, reason: 'one read on resume');
      expect(gate.unsupported, isFalse, reason: 'the endpoint is tried again on resume');
      net.emit(NetworkStatus.offline);
      await tester.pump();
      await tester.pump(kQuoteRefreshEvery);
      await tester.pump();
      expect(repo.quoteCalls, 3, reason: 'no request offline');
      net.emit(NetworkStatus.online);
      await tester.pump();
      await tester.pump();
      expect(repo.quoteCalls, 4, reason: 'one refresh on reconnect');
    });

    testWidgets('Home header in AR / dark at text scale 2.0 with the range line: no overflow, RTL', (tester) async {
      useLargeText(tester);
      await _pumpHome(tester, _ServerGold(_quoteJson()), locale: 'ar', theme: 'dark');
      expect(tester.takeException(), isNull);
      expect(find.textContaining('نطاق 24 ساعة'), findsOneWidget);
      expect(Directionality.of(tester.element(find.byType(GoldHeaderCard))), TextDirection.rtl);
    });
  });

  // ═══════════════════════════ D ═══════════════════════════
  group('D: news mood (24 h → 7 days → "No gold news right now")', () {
    test('24 h with news → one request (window=24h)', () async {
      final adapter = FakeApiAdapter((o) => FakeReply(200, _sentiment('24h', 3, 1, 1)));
      final mood = await ApiNewsRepository(fakeApiClient(adapter)).mood();
      expect(mood.window, MoodWindow.day);
      expect(adapter.requests.single.uri.queryParameters['window'], '24h');
    });

    test('24 h all zero → the 7-day window is requested', () async {
      final adapter = FakeApiAdapter((o) => FakeReply(
          200, o.uri.queryParameters['window'] == '7d' ? _sentiment('7d', 4, 2, 1) : _sentiment('24h', 0, 0, 0)));
      final mood = await ApiNewsRepository(fakeApiClient(adapter)).mood();
      expect([for (final r in adapter.requests) r.uri.queryParameters['window']], ['24h', '7d']);
      expect(mood.window, MoodWindow.week);
      expect(mood.scored, 7);
    });

    test('7 days zero too → zero mood (shown as "No gold news"); a 7-day error → the 24 h zero, no error', () async {
      final adapter = FakeApiAdapter((o) => FakeReply(200, _sentiment(o.uri.queryParameters['window']!, 0, 0, 0)));
      expect((await ApiNewsRepository(fakeApiClient(adapter)).mood()).scored, 0);
      adapter.handler = (o) =>
          o.uri.queryParameters['window'] == '7d' ? const FakeReply(500, {'detail': 'x'}) : FakeReply(200, _sentiment('24h', 0, 0, 0));
      final mood = await ApiNewsRepository(fakeApiClient(adapter)).mood();
      expect(mood.scored, 0);
      expect(mood.window, MoodWindow.day);
    });

    test('the cached mood keeps its window', () {
      final json = marketMoodFromJson(Json(_sentiment('7d', 1, 0, 0)))!;
      expect(json.window, MoodWindow.week);
      expect(MoodWindow.fromApi(null), MoodWindow.day);
    });

    for (final locale in ['en', 'ar']) {
      final l10n = AppLocalizations(Locale(locale));
      final lastWeek = l10n.moodTitleWindow(l10n.moodLastPeriod(UnitText(l10n).days(7)));

      testWidgets('$locale: 7-day mood is labelled "Last 7 days"', (tester) async {
        await _pumpMood(tester, const MarketMood(positive: 4, neutral: 2, negative: 1, meanScore: 0.2, window: MoodWindow.week), locale: locale);
        expect(find.textContaining(lastWeek), findsOneWidget);
        expect(find.textContaining(l10n.moodCounts('4', '2', '1')), findsOneWidget);
        if (locale == 'en') expect(lastWeek, 'Market mood · Last 7 days');
      });

      testWidgets('$locale: zero → "No gold news right now", never 0 / 0 / 0', (tester) async {
        await _pumpMood(tester, const MarketMood(positive: 0, neutral: 0, negative: 0, meanScore: null, window: MoodWindow.week), locale: locale);
        expect(find.text(l10n.moodNoGoldNews), findsOneWidget);
        expect(find.textContaining(l10n.moodCounts('0', '0', '0')), findsNothing);
        expect(find.bySemanticsLabel('${l10n.moodNoGoldNews}.'), findsOneWidget);
      });
    }

    for (final empty in [false, true]) {
      testWidgets('AR / dark at text scale 2.0: the ${empty ? 'empty' : '7-day'} line fits', (tester) async {
        useLargeText(tester);
        await _pumpMood(
          tester,
          empty
              ? const MarketMood(positive: 0, neutral: 0, negative: 0, meanScore: null)
              : const MarketMood(positive: 4, neutral: 2, negative: 1, meanScore: 0.2, window: MoodWindow.week),
          locale: 'ar',
          theme: 'dark',
        );
        expect(tester.takeException(), isNull);
        expect(find.text(_ar.moodNoGoldNews), empty ? findsOneWidget : findsNothing);
      });
    }
  });

  // ═══════════════════════════ E ═══════════════════════════
  group('E: backtest periods (1 year not on 1m, gold data from 2025-10-26)', () {
    test('1 year is the only period not on 1m; fitFor = 6 months there', () {
      for (final r in BacktestRange.values) {
        expect(r.availableOn(Timeframe.m1), r != BacktestRange.y1);
        for (final tf in kLabTimeframes.where((t) => t != Timeframe.m1)) {
          expect(r.availableOn(tf), isTrue);
        }
      }
      expect(BacktestRange.y1.fitFor(Timeframe.m1), BacktestRange.m6);
      expect(BacktestRange.y1.fitFor(Timeframe.h1), BacktestRange.y1);
      expect(kLabTimeframes, contains(Timeframe.m1));
    });

    test('range start is clamped to 2025-10-26 (UTC); later starts unchanged', () {
      BacktestRequest req(BacktestRange range, DateTime now) => BacktestRequest.forRange(
            instrumentId: kTestGoldId,
            timeframe: Timeframe.h1,
            strategyKey: 'ma_crossover',
            params: const {},
            range: range,
            now: now,
          );
      expect(req(BacktestRange.y1, kTestNow).start, DateTime.utc(2025, 10, 26));
      expect(req(BacktestRange.m6, DateTime.utc(2026, 3, 1)).start, DateTime.utc(2025, 10, 26));
      expect(req(BacktestRange.m3, kTestNow).start, DateTime.utc(2026, 7, 23, 14, 5));
    });

    test('saved settings: 1m + 1 year → 6 months; 1h + 1 year kept', () {
      expect(StrategyLabSettings.fromJson({'timeframe': '1m', 'range_days': 365}).range, BacktestRange.m6);
      expect(StrategyLabSettings.fromJson({'timeframe': '1h', 'range_days': 365}).range, BacktestRange.y1);
    });

    testWidgets('1m: "1 year" disabled with the hint; switching to 1m from 1 year → 6 months + a notice', (tester) async {
      await _pumpLab(tester);
      final labels = (y1: _en.labRange1y, m6: _en.labRange6m);
      await _tapChip(tester, labels.y1);
      await tester.pumpAndSettle();
      expect(_chip(tester, labels.y1).selected, isTrue);
      expect(find.text(labYearNotOn1mText(_en)), findsNothing);
      await _tapChip(tester, Timeframe.m1.label);
      await tester.pumpAndSettle();
      expect(_chip(tester, labels.m6).selected, isTrue);
      expect(_chip(tester, labels.y1).onSelected, isNull);
      expect(find.text('1 year: Not available on 1-minute candles'), findsOneWidget);
      expect(find.text("1 year isn't available on 1-minute candles, so the period is now 6 months."), findsOneWidget);
      // back to 1h: 1 year can be picked again, no hint
      await _tapChip(tester, Timeframe.h1.label);
      await tester.pumpAndSettle();
      expect(_chip(tester, labels.y1).onSelected, isNotNull);
      expect(find.text(labYearNotOn1mText(_en)), findsNothing);
      final settings = ProviderScope.containerOf(tester.element(find.byType(StrategyLabScreen))).read(strategyLabSettingsProvider);
      expect(settings.range, BacktestRange.m6, reason: 'the switch is not undone');
    });

    testWidgets('setRange(1 year) is ignored while on 1m (no 422 request possible)', (tester) async {
      await _pumpLab(tester);
      final c = ProviderScope.containerOf(tester.element(find.byType(StrategyLabScreen)));
      final vm = c.read(strategyLabSettingsProvider.notifier);
      expect(vm.setTimeframe(Timeframe.m1), isFalse, reason: '3 months is fine on 1m');
      vm.setRange(BacktestRange.y1);
      expect(c.read(strategyLabSettingsProvider).range, BacktestRange.m3);
    });

    for (final locale in ['en', 'ar']) {
      testWidgets('$locale: "Gold data starts on …" (device date format)', (tester) async {
        await _pumpLab(tester, locale: locale);
        final l10n = AppLocalizations(Locale(locale));
        final ctx = tester.element(find.byType(StrategyLabScreen));
        final date = MaterialLocalizations.of(ctx).formatShortDate(DateTime(2025, 10, 26));
        expect(find.text(l10n.labGoldDataStarts(date)), findsOneWidget);
        if (locale == 'en') expect(find.text('Gold data starts on Oct 26, 2025'), findsOneWidget);
      });
    }

    testWidgets('1 year run: the request starts on 2025-10-26', (tester) async {
      final repo = await _pumpLab(tester);
      await _tapChip(tester, _en.labRange1y);
      await tester.pumpAndSettle();
      await tester.tap(find.text(_en.labRun));
      await tester.pump();
      await tester.pump();
      expect(repo.created.single.toJson()['start'], '2025-10-26T00:00:00.000Z');
    });

    testWidgets('422 too many candles → the same clear message', (tester) async {
      final repo = FakeStrategyLabRepository()..createError = _tooManyBars;
      await _pumpLab(tester, repo: repo);
      await tester.tap(find.text(_en.labRun));
      await tester.pumpAndSettle();
      expect(find.text(labYearNotOn1mText(_en)), findsOneWidget);
      expect(find.textContaining('352,000'), findsNothing);
      expect(isTooManyCandles(_tooManyBars), isTrue);
      expect(isTooManyCandles(const ApiException(ApiErrorKind.validation, statusCode: 422, message: 'bad params')), isFalse);
    });

    testWidgets('AR / dark at text scale 2.0 on 1m: hint + data line fit, no overflow', (tester) async {
      useLargeText(tester);
      await _pumpLab(tester, locale: 'ar', theme: 'dark');
      await _tapChip(tester, Timeframe.m1.label);
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(find.text(labYearNotOn1mText(_ar)), findsOneWidget);
      final chip = find.widgetWithText(ChoiceChip, _ar.labRange1y);
      expect(tester.getSize(chip).height, greaterThanOrEqualTo(48));
    });
  });
}
