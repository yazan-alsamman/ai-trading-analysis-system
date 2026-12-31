// R7c: مختبر الاستراتيجيات (الخادم بيقرّر، الجهاز بيرسم). مستودع وهمي بالذاكرة
// أو FakeApiAdapter (ولا خادم حقيقي).

import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/database/user_cache_guard.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/not_advice_notice.dart';
import 'package:trading_app/features/markets/data/market_status.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/markets/widgets/price_chart.dart';
import 'package:trading_app/features/recommendations/widgets/recommendations_section.dart';
import 'package:trading_app/features/strategy_lab/data/strategy_lab_repository.dart';
import 'package:trading_app/features/strategy_lab/models/strategy_lab_models.dart';
import 'package:trading_app/features/strategy_lab/view_models/strategy_lab_providers.dart';
import 'package:trading_app/features/strategy_lab/views/backtest_result_screen.dart';
import 'package:trading_app/features/strategy_lab/views/strategy_lab_screen.dart';
import 'package:trading_app/features/strategy_lab/widgets/strategy_lab_card.dart';
import 'package:trading_app/features/strategy_lab/widgets/strategy_lab_widgets.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_strategy_lab.dart';
import '../../helpers/test_app.dart';

final _lastBar = DateTime.utc(2026, 10, 21, 13); // kTestNow 14:05 → آخر شمعة 1h مغلقة

Finder _eyebrow(String text) => find.text(text.toUpperCase());

Future<FakeStrategyLabRepository> _pump(
  WidgetTester tester,
  String route, {
  FakeStrategyLabRepository? repo,
  String locale = 'en',
  String theme = 'light',
  Map<String, Object> prefs = const {},
  List<Override> extra = const [],
  FakeAiSetupsServer? server,
  double height = 2600,
}) async {
  final r = repo ?? FakeStrategyLabRepository();
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    TestApp(initialRoute: route),
    locale: locale,
    prefs: {themeModeStorageKey: theme, ...prefs},
    overrides: [
      ...aiSetupsOverrides(server ?? FakeAiSetupsServer(), real: const {'XAU/USD': kTestGoldId}),
      ...strategyLabOverrides(r),
      ...extra,
    ],
  ));
  await tester.pumpAndSettle();
  return r;
}

ProviderContainer _container(WidgetTester tester, Type screen) => ProviderScope.containerOf(tester.element(find.byType(screen)));

FakeStrategyLabRepository _repoWithBuy() => FakeStrategyLabRepository(
      previewReply: previewJson(lastBar: _lastBar, signals: [(_lastBar, 'buy', 'ema_cross_up')]),
    );

void main() {
  // ── models ───────────────────────────────────────────────────

  group('catalog + parameters (R7c)', () {
    test('server catalog parses names, defaults, min / max and the 0..1 toggle', () {
      final list = [for (final j in serverCatalogJson()) StrategyInfo.fromJson(Json(j))!];
      expect(list.map((s) => s.key), ['ma_crossover', 'macd_cross']);
      final ma = list.first;
      expect(ma.defaults, {'fast': 9, 'slow': 21, 'adx_min': 0});
      expect(ma.param('fast')!.isInteger, isTrue);
      expect(ma.param('adx_min')!.isInteger, isFalse);
      expect(ma.param('slow')!.max, 500);
      expect(list.last.param('zero_filter')!.isToggle, isTrue);
      expect(ma.param('fast')!.isToggle, isFalse);
    });

    test('a broken param or item is dropped, never a crash', () {
      final s = StrategyInfo.fromJson(const Json({
        'key': 'x',
        'params': [
          {'name': 'a', 'type': 'int', 'default': 1, 'min': 5, 'max': 1},
          {'name': 'b', 'type': 'str', 'default': 1, 'min': 0, 'max': 2},
          {'name': 'c', 'type': 'float', 'default': 1, 'min': 0, 'max': 2},
        ],
      }))!;
      expect(s.params.map((p) => p.name), ['c']);
      expect(StrategyInfo.fromJson(const Json({'title': 'no key'})), isNull);
    });

    test('local table = the 6 server keys and B3 defaults', () {
      expect(kLocalStrategyCatalog.map((s) => s.key), StrategyKeys.all);
      final byKey = {for (final s in kLocalStrategyCatalog) s.key: s.defaults};
      expect(byKey['ma_crossover'], {'fast': 9, 'slow': 21, 'adx_min': 0});
      expect(byKey['rsi_reversal'], {'length': 14, 'oversold': 30, 'overbought': 70});
      expect(byKey['macd_cross'], {'fast': 12, 'slow': 26, 'signal': 9, 'zero_filter': 0});
      expect(byKey['bollinger_reversion'], {'length': 20, 'std': 2});
      expect(byKey['supertrend_flip'], {'length': 10, 'multiplier': 3});
      expect(byKey['donchian_breakout'], {'length': 20, 'volume_factor': 0});
    });

    test('catalog provider: server list, else the local table', () async {
      final ok = ProviderContainer(overrides: strategyLabOverrides(FakeStrategyLabRepository()));
      addTearDown(ok.dispose);
      final a = await ok.read(strategyCatalogProvider.future);
      expect(a.fromServer, isTrue);
      expect(a.strategies, hasLength(2));

      final failing = ProviderContainer(overrides: strategyLabOverrides(FakeStrategyLabRepository(catalogError: const ApiException(ApiErrorKind.network))));
      addTearDown(failing.dispose);
      final b = await failing.read(strategyCatalogProvider.future);
      expect(b.fromServer, isFalse);
      expect(b.strategies.map((s) => s.key), StrategyKeys.all);

      final empty = ProviderContainer(overrides: strategyLabOverrides(FakeStrategyLabRepository(catalogJson: const [])));
      addTearDown(empty.dispose);
      expect((await empty.read(strategyCatalogProvider.future)).fromServer, isFalse);
    });

    test('validation follows the server rules (type, range, fast < slow, oversold < overbought)', () {
      final ma = kLocalStrategyCatalog.first;
      expect(validateStrategyParams(ma, {'fast': '9', 'slow': '21', 'adx_min': '0'}), isEmpty);
      expect(validateStrategyParams(ma, {'fast': 'abc'}), {'fast': ParamErrorKind.notNumber});
      expect(validateStrategyParams(ma, {'fast': '9.5'}), {'fast': ParamErrorKind.notInteger});
      expect(validateStrategyParams(ma, {'fast': '0'}), {'fast': ParamErrorKind.outOfRange});
      expect(validateStrategyParams(ma, {'slow': '501'}), {'slow': ParamErrorKind.outOfRange});
      expect(validateStrategyParams(ma, {'fast': '30', 'slow': '21'}), {'fast': ParamErrorKind.fastNotBelowSlow});
      expect(validateStrategyParams(ma, {'adx_min': '12.5'}), isEmpty);
      final rsi = kLocalStrategyCatalog[1];
      expect(validateStrategyParams(rsi, {'oversold': '75'}), {'oversold': ParamErrorKind.oversoldNotBelowOverbought});
      // أرقام عربية وفاصلة عربية
      expect(parseParamInput('٢٥'), 25);
      expect(parseParamInput('2٫5'), 2.5);
      expect(validateStrategyParams(kLocalStrategyCatalog[3], {'std': '2,5'}), isEmpty);
    });

    test('request params: int for int params, double for the rest', () {
      final p = requestParams(kLocalStrategyCatalog.first, {'fast': 5, 'slow': 30, 'adx_min': 20});
      expect(p['fast'], isA<int>());
      expect(p['adx_min'], isA<double>());
      expect(jsonEncode(p), '{"fast":5,"slow":30,"adx_min":20.0}');
    });
  });

  group('current signal (R7c)', () {
    test('a signal on the last closed candle is the current one', () {
      final s = CurrentStrategySignal.fromPreview(StrategyPreview.fromJson(previewJson(
        lastBar: _lastBar,
        signals: [(_lastBar.subtract(const Duration(hours: 5)), 'sell', 'ema_cross_down'), (_lastBar, 'buy', 'ema_cross_up')],
      )));
      expect(s.side, StrategySide.buy);
      expect(s.lastBarTime, _lastBar);
      expect(s.latest!.reason, 'ema_cross_up');
      expect(s.markers, hasLength(2));
      expect(s.markers.first.buy, isFalse);
    });

    test('an older signal = "No signal" + the last one', () {
      final s = CurrentStrategySignal.fromPreview(StrategyPreview.fromJson(previewJson(
        lastBar: _lastBar,
        signals: [(_lastBar.subtract(const Duration(hours: 3)), 'sell', 'ema_cross_down')],
      )));
      expect(s.side, isNull);
      expect(s.latest!.side, StrategySide.sell);
      expect(CurrentStrategySignal.fromPreview(StrategyPreview.fromJson(const {})).hasSignal, isFalse);
    });

    test('the window ends at the last closed candle (no forming candle)', () {
      expect(lastClosedCandleStart(DateTime.utc(2026, 10, 21, 14, 5), Timeframe.h1), DateTime.utc(2026, 10, 21, 13));
      expect(lastClosedCandleStart(DateTime.utc(2026, 10, 21, 14, 5), Timeframe.m15), DateTime.utc(2026, 10, 21, 13, 45));
    });

    test('preview request: key, params, timeframe, end, window; cached per query', () async {
      final repo = _repoWithBuy();
      final c = ProviderContainer(overrides: [
        ...strategyLabOverrides(repo),
        ...aiSetupsOverrides(FakeAiSetupsServer(), real: const {'XAU/USD': kTestGoldId}),
        marketNowProvider.overrideWithValue(() => DateTime.utc(2026, 10, 21, 14, 5)),
      ]);
      addTearDown(c.dispose);
      const q = StrategySignalQuery('ma_crossover', Timeframe.h1, {'fast': 9, 'slow': 21, 'adx_min': 0.0});
      final sub = c.listen(strategySignalProvider(q), (_, __) {});
      final s = await c.read(strategySignalProvider(q).future);
      expect(s.side, StrategySide.buy);
      expect(repo.previews.single.key, 'ma_crossover');
      expect(repo.previews.single.end, _lastBar);
      expect(repo.previews.single.limit, kSignalWindow);
      sub.close();
      await c.read(strategySignalProvider(q).future);
      expect(repo.previews, hasLength(1), reason: 'kept for 5 minutes');
    });
  });

  group('backtest contract (R7c)', () {
    test('request = exactly the BacktestCreate fields, no config', () {
      final r = BacktestRequest.forRange(
        instrumentId: kTestGoldId,
        timeframe: Timeframe.h1,
        strategyKey: 'ma_crossover',
        params: const {'fast': 9, 'slow': 21, 'adx_min': 0.0},
        range: BacktestRange.m3,
        now: DateTime.utc(2026, 12, 13, 9, 30, 41),
      );
      expect(r.toJson(), {
        'instrument_id': kTestGoldId,
        'timeframe': '1h',
        'strategy_key': 'ma_crossover',
        'params': {'fast': 9, 'slow': 21, 'adx_min': 0.0},
        'start': '2026-09-14T09:30:00.000Z',
        'end': '2026-12-13T09:30:00.000Z',
      });
    });

    test('ApiStrategyLabRepository sends the contract paths and bodies', () async {
      final adapter = FakeApiAdapter((o) {
        final p = o.uri.path;
        if (o.method == 'POST' && p.endsWith('/backtests')) return const FakeReply(202, {'id': 'bt-9', 'status': 'queued'});
        if (p.endsWith('/preview')) return FakeReply(200, previewJson(lastBar: _lastBar));
        if (p.endsWith('/trades')) return FakeReply(200, {'items': [tradeJson(1)], 'total': 1, 'limit': 50, 'offset': 0});
        if (o.method == 'DELETE') return const FakeReply(204);
        if (p.endsWith('/backtests')) return const FakeReply(200, {'items': [], 'total': 0, 'limit': 5, 'offset': 0});
        if (p.endsWith('/strategies')) return FakeReply(200, serverCatalogJson());
        return FakeReply(200, backtestJson(id: 'bt-9', metrics: fullMetrics));
      });
      final repo = ApiStrategyLabRepository(fakeApiClient(adapter));
      expect(await repo.catalog(), hasLength(2));
      await repo.preview('ma_crossover', instrumentId: 'g', timeframe: Timeframe.m15, params: const {'fast': 9}, end: _lastBar);
      final preview = adapter.to('/strategies/ma_crossover/preview').single;
      expect(preview.data, {'instrument_id': 'g', 'timeframe': '15m', 'params': {'fast': 9}, 'end': '2026-10-21T13:00:00.000Z', 'limit': kSignalWindow});
      final id = await repo.createBacktest(BacktestRequest(
        instrumentId: 'g',
        timeframe: Timeframe.h4,
        strategyKey: 'rsi_reversal',
        params: const {'length': 14},
        start: DateTime.utc(2026, 1, 1),
        end: DateTime.utc(2026, 2, 1),
      ));
      expect(id, 'bt-9');
      final create = adapter.requests.firstWhere((o) => o.method == 'POST' && o.uri.path.endsWith('/backtests'));
      expect((create.data as Map).keys, ['instrument_id', 'timeframe', 'strategy_key', 'params', 'start', 'end']);
      expect((await repo.backtest('bt-9')).metrics!.trades, 47);
      await repo.trades('bt-9', offset: 50);
      expect(adapter.to('/backtests/bt-9/trades').single.uri.queryParameters, {'limit': '50', 'offset': '50'});
      await repo.cancelBacktest('bt-9');
      expect(adapter.requests.last.method, 'DELETE');
      expect(adapter.requests.last.uri.path, endsWith('/backtests/bt-9'));
      await repo.backtests(instrumentId: 'g');
      expect(adapter.requests.last.uri.queryParameters, {'limit': '5', 'instrument_id': 'g'});
    });

    test('results: what the server sends; missing fields stay null (hidden)', () {
      final run = BacktestRun.fromJson(backtestJson(
        metrics: const {'total_return_pct': 4.2, 'trades': 3},
        equity: [(DateTime.utc(2026, 9, 14), 10000), (DateTime.utc(2026, 10, 1), 10420)],
      ))!;
      expect(run.status, BacktestStatus.completed);
      expect(run.metrics!.totalReturnPct, 4.2);
      expect(run.metrics!.winRatePct, isNull);
      expect(run.metrics!.profitFactor, isNull);
      expect(run.costPerUnit, 0.25);
      expect(run.equity.last.value, 10420);
      expect(run.timeframe, Timeframe.h1);
      expect(run.start, DateTime.utc(2026, 9, 14, 9));
      // القائمة: headline
      final summary = BacktestRun.fromJson(backtestJson(headline: const {'win_rate_pct': 50.0}))!;
      expect(summary.metrics!.winRatePct, 50);
      expect(BacktestRun.fromJson(const {'id': 'x', 'status': 'weird'}), isNull);
    });

    test('trades: entry / exit, side, result', () {
      final t = BacktestTrade.fromJson(Json(tradeJson(2, long: false, net: -3)))!;
      expect(t.long, isFalse);
      expect(t.netPnl, -3);
      expect(t.exitReason, 'opposite_signal');
      expect(t.entryTime.isUtc, isTrue);
      expect(BacktestTrade.fromJson(const Json({'number': 1, 'side': 'up'})), isNull);
    });

    test('429: the two server limits are told apart; other 429 = not a limit', () {
      const running = ApiException(ApiErrorKind.rateLimited,
          statusCode: 429,
          message: 'You already have 2 backtest(s) queued or running (at most 2 for your role); wait for one to finish or cancel it');
      const daily = ApiException(ApiErrorKind.rateLimited,
          statusCode: 429, message: 'Daily backtest limit reached (30 per UTC day for your role); try again after 00:00 UTC');
      expect(BacktestLimit.of(running)!.kind, BacktestLimitKind.running);
      expect(BacktestLimit.of(running)!.count, 2);
      expect(BacktestLimit.of(daily)!.kind, BacktestLimitKind.daily);
      expect(BacktestLimit.of(daily)!.count, 30);
      expect(BacktestLimit.of(const ApiException(ApiErrorKind.rateLimited, message: 'Too many requests')), isNull);
      expect(nextUtcMidnight(DateTime.utc(2026, 12, 13, 22, 10)), DateTime.utc(2026, 12, 14));
    });

    test('quota: only when the server sends it', () {
      expect(BacktestList.fromJson({'items': [], 'total': 0}).quota, isNull);
      final q = BacktestList.fromJson({'items': [], 'total': 0, 'quota': {'remaining': 27, 'limit': 30}}).quota!;
      expect((q.remaining, q.limit), (27, 30));
    });
  });

  // ── polling ─────────────────────────────────────────────────

  group('backtest job polling (R7c)', () {
    ProviderContainer container(FakeStrategyLabRepository repo) {
      return ProviderContainer(overrides: strategyLabOverrides(repo));
    }

    testWidgets('polls with backoff (2, 3, 5 s …) and stops when done', (tester) async {
      final repo = FakeStrategyLabRepository(runs: {
        'bt-1': [
          backtestJson(status: 'queued', progress: 0),
          backtestJson(status: 'running', progress: 30),
          backtestJson(status: 'running', progress: 80),
          backtestJson(metrics: fullMetrics),
        ],
      });
      final c = container(repo);
      final sub = c.listen(backtestJobProvider('bt-1'), (_, __) {});
      await tester.pump();
      expect(repo.reads('bt-1'), 1);
      await tester.pump(const Duration(milliseconds: 1999));
      expect(repo.reads('bt-1'), 1);
      await tester.pump(const Duration(milliseconds: 1));
      expect(repo.reads('bt-1'), 2);
      expect(c.read(backtestJobProvider('bt-1')).value!.progress, 30);
      await tester.pump(const Duration(seconds: 3));
      expect(repo.reads('bt-1'), 3);
      await tester.pump(const Duration(seconds: 4));
      expect(repo.reads('bt-1'), 3, reason: 'third wait is 5 s');
      await tester.pump(const Duration(seconds: 1));
      expect(repo.reads('bt-1'), 4);
      expect(c.read(backtestJobProvider('bt-1')).value!.status, BacktestStatus.completed);
      await tester.pump(const Duration(minutes: 2));
      expect(repo.reads('bt-1'), 4, reason: 'no polling after completed');
      sub.close();
      c.dispose();
      await tester.pump(const Duration(milliseconds: 1));
    });

    testWidgets('stops when nobody watches (screen left) and resumes at once on return', (tester) async {
      final repo = FakeStrategyLabRepository(runs: {
        'bt-1': [backtestJson(status: 'running', progress: 30)],
      });
      final c = container(repo);
      var sub = c.listen(backtestJobProvider('bt-1'), (_, __) {});
      await tester.pump();
      await tester.pump(const Duration(seconds: 2));
      expect(repo.reads('bt-1'), 2);
      sub.close();
      await tester.pump();
      await tester.pump(const Duration(minutes: 1));
      expect(repo.reads('bt-1'), 2, reason: 'left: no polling');
      sub = c.listen(backtestJobProvider('bt-1'), (_, __) {});
      await tester.pump();
      expect(repo.reads('bt-1'), 3, reason: 'return: asked at once');
      sub.close();
      c.dispose();
      await tester.pump(const Duration(milliseconds: 1));
    });

    testWidgets('cancel = DELETE, then the cancelled status', (tester) async {
      final repo = FakeStrategyLabRepository(runs: {
        'bt-1': [backtestJson(status: 'running', progress: 30)],
      });
      final c = container(repo);
      final sub = c.listen(backtestJobProvider('bt-1'), (_, __) {});
      await tester.pump();
      await c.read(backtestJobProvider('bt-1').notifier).cancel();
      expect(repo.calls, contains('cancel:bt-1'));
      expect(c.read(backtestJobProvider('bt-1')).value!.status, BacktestStatus.cancelled);
      await tester.pump(const Duration(minutes: 1));
      expect(repo.calls.where((s) => s == 'get:bt-1'), hasLength(2), reason: 'cancelled = no more polling');
      sub.close();
      c.dispose();
      await tester.pump(const Duration(milliseconds: 1));
    });

    testWidgets('a failed poll keeps the last state and tries again later', (tester) async {
      var fail = false;
      final repo = _FlakyRepo(() => fail, runs: {
        'bt-1': [backtestJson(status: 'running', progress: 30), backtestJson(metrics: fullMetrics)],
      });
      final c = container(repo);
      final sub = c.listen(backtestJobProvider('bt-1'), (_, __) {});
      await tester.pump();
      fail = true;
      await tester.pump(const Duration(seconds: 2));
      expect(c.read(backtestJobProvider('bt-1')).value!.progress, 30);
      fail = false;
      await tester.pump(const Duration(seconds: 3));
      expect(c.read(backtestJobProvider('bt-1')).value!.status, BacktestStatus.completed);
      sub.close();
      c.dispose();
      await tester.pump(const Duration(milliseconds: 1));
    });
  });

  group('remembered settings (R7c)', () {
    test('strategy, parameters, timeframe and period are saved on the device', () async {
      SharedPreferences.setMockInitialValues({});
      final prefs = await SharedPreferences.getInstance();
      final repo = FakeStrategyLabRepository(catalogError: const ApiException(ApiErrorKind.network));
      ProviderContainer make() => ProviderContainer(overrides: [
            sharedPreferencesProvider.overrideWithValue(prefs),
            cacheOwnerProvider.overrideWithValue('u1'),
            ...strategyLabOverrides(repo),
          ]);
      final a = make();
      a.read(strategyLabSettingsProvider.notifier)
        ..selectStrategy('rsi_reversal')
        ..setParams({'length': 10, 'oversold': 25, 'overbought': 75})
        ..setTimeframe(Timeframe.h4)
        ..setRange(BacktestRange.y1);
      a.dispose();
      expect(jsonDecode(prefs.getString(kStrategyLabPrefsKey)!), {
        'strategy_key': 'rsi_reversal',
        'params': {'length': 10.0, 'oversold': 25.0, 'overbought': 75.0},
        'timeframe': '4h',
        'range_days': 365,
      });
      final b = make();
      addTearDown(b.dispose);
      await b.read(strategyCatalogProvider.future);
      final sel = b.read(selectedStrategyProvider).value!;
      expect(sel.strategy.key, 'rsi_reversal');
      expect(sel.values, {'length': 10, 'oversold': 25, 'overbought': 75});
      expect(sel.timeframe, Timeframe.h4);
      expect(sel.range, BacktestRange.y1);
      expect(sel.requestParams, {'length': 10, 'oversold': 25.0, 'overbought': 75.0});
    });

    test('a saved value the server no longer accepts = defaults; unknown key = first strategy', () async {
      SharedPreferences.setMockInitialValues({
        kStrategyLabPrefsKey: jsonEncode({'strategy_key': 'ma_crossover', 'params': {'fast': 40, 'slow': 21}, 'timeframe': '5m'}),
      });
      final prefs = await SharedPreferences.getInstance();
      final c = ProviderContainer(overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        cacheOwnerProvider.overrideWithValue('u1'),
        ...strategyLabOverrides(FakeStrategyLabRepository()),
      ]);
      addTearDown(c.dispose);
      await c.read(strategyCatalogProvider.future);
      final sel = c.read(selectedStrategyProvider).value!;
      expect(sel.values, {'fast': 9, 'slow': 21, 'adx_min': 0});
      expect(sel.timeframe, Timeframe.h1, reason: '1m is not offered in the lab');
      c.read(strategyLabSettingsProvider.notifier).selectStrategy('gone');
      expect(c.read(selectedStrategyProvider).value!.strategy.key, 'ma_crossover');
    });

    test('the lab key is a per-account key (cleared with the account)', () {
      expect(kAccountPrefsKeys, contains(kStrategyLabPrefsKey));
    });
  });

  // ── Signals tab ─────────────────────────────────────────────

  group('Signals tab: Strategy lab section (R7c)', () {
    final past = [
      predictionJson(setupId: 'p1', realizedR: 0.41, generatedAt: kTestNow.subtract(const Duration(days: 1))),
    ];

    testWidgets('directly under AI performance, neutral, "Rule-based · not AI", current signal + last backtest', (tester) async {
      final repo = _repoWithBuy()
        ..list.add(backtestJson(headline: const {'total_return_pct': 12.3, 'win_rate_pct': 38.3, 'trades': 47, 'profit_factor': 1.4}));
      await _pump(tester, AppRoutes.signals, repo: repo, server: FakeAiSetupsServer(predictions: past));
      final perf = tester.getTopLeft(_eyebrow('AI performance')).dy;
      final lab = tester.getTopLeft(_eyebrow('Strategy lab')).dy;
      final pastTitle = tester.getTopLeft(_eyebrow('Past setups')).dy;
      expect(perf < lab && lab < pastTitle, isTrue);
      // «مقترحات لك» between AI performance and the lab; one lab entry in the tab
      final reco = tester.getTopLeft(find.byType(RecommendationsSection, skipOffstage: false)).dy;
      expect(perf < reco && reco < lab, isTrue);
      expect(find.byType(StrategyLabSection), findsOneWidget);
      expect(find.text('Rule-based · not AI'), findsOneWidget);
      expect(find.text('Moving average crossover (EMA 9 / 21)'), findsOneWidget);
      expect(find.text('Buy'), findsOneWidget);
      expect(find.text('Last backtest'), findsOneWidget);
      expect(find.text('+12.3%'), findsOneWidget);
      expect(find.text('38.3%'), findsOneWidget);
      expect(find.text('47'), findsOneWidget);
      expect(find.text('1.40'), findsNothing, reason: 'up to 3 stats on the card');
      expect(find.bySemanticsLabel(RegExp(r'Current signal: Buy')), findsOneWidget);
      expect(find.bySemanticsLabel('Total return +12.3%'), findsOneWidget);
    });

    testWidgets('no AI history: the section follows the current setup without a gap; no backtest = no stats', (tester) async {
      await _pump(tester, AppRoutes.signals, repo: _repoWithBuy());
      expect(_eyebrow('AI performance'), findsNothing);
      expect(_eyebrow('Strategy lab'), findsOneWidget);
      expect(find.text('Last backtest'), findsNothing);
    });

    testWidgets('market closed: "based on the last closed candle"', (tester) async {
      await _pump(
        tester,
        AppRoutes.signals,
        repo: FakeStrategyLabRepository(previewReply: previewJson(lastBar: _lastBar)),
        extra: [marketStatusProvider.overrideWith((ref, symbol) => const MarketStatus.closed())],
      );
      expect(find.text('No signal'), findsOneWidget);
      expect(find.text('Market closed · based on the last closed candle'), findsOneWidget);
    });

    testWidgets('signal error (R7c2): the card shows only "Open strategy lab"; refresh brings the signal back', (tester) async {
      final repo = FakeStrategyLabRepository(previewError: const ApiException(ApiErrorKind.server))
        ..list.add(backtestJson(headline: const {'total_return_pct': 12.3}));
      await _pump(tester, AppRoutes.signals, repo: repo);
      final card = find.byType(StrategyLabSection);
      expect(find.descendant(of: card, matching: find.text('Open strategy lab')), findsOneWidget);
      expect(find.descendant(of: card, matching: find.text('Rule-based · not AI')), findsNothing);
      expect(find.descendant(of: card, matching: find.text('Moving average crossover (EMA 9 / 21)')), findsNothing);
      expect(find.descendant(of: card, matching: find.text('Last backtest')), findsNothing);
      expect(find.textContaining('Couldn’t load'), findsNothing);
      expect(find.byTooltip('Try again'), findsNothing);
      repo
        ..previewError = null
        ..previewReply = previewJson(lastBar: _lastBar, signals: [(_lastBar, 'sell', 'ema_cross_down')]);
      ProviderScope.containerOf(tester.element(card)).invalidate(strategySignalProvider);
      await tester.pumpAndSettle();
      expect(find.text('Sell'), findsOneWidget);
    });

    testWidgets('offline signal (R7c2): no error text, only "Open strategy lab"', (tester) async {
      await _pump(tester, AppRoutes.signals, repo: FakeStrategyLabRepository(previewError: const ApiException(ApiErrorKind.network)));
      expect(find.textContaining('offline'), findsNothing);
      expect(find.descendant(of: find.byType(StrategyLabSection), matching: find.text('Open strategy lab')), findsOneWidget);
    });

    testWidgets('"Open strategy lab" opens the lab', (tester) async {
      await _pump(tester, AppRoutes.signals, repo: _repoWithBuy());
      // MOBILE-08: the empty «For you» card has its own "Open strategy lab" too
      final open = find.descendant(of: find.byType(StrategyLabSection), matching: find.text('Open strategy lab'));
      await scrollTo(tester, open);
      await tester.tap(open);
      await tester.pumpAndSettle();
      expect(find.byType(StrategyLabScreen), findsOneWidget);
    });

    for (final (locale, theme) in [('en', 'light'), ('en', 'dark'), ('ar', 'light'), ('ar', 'dark')]) {
      testWidgets('card at text 2.0 ($locale, $theme): no overflow', (tester) async {
        useLargeText(tester);
        final repo = _repoWithBuy()..list.add(backtestJson(headline: const {'total_return_pct': -2.5, 'win_rate_pct': 40.0, 'trades': 12}));
        await _pump(tester, AppRoutes.signals, repo: repo, locale: locale, theme: theme, height: 6000);
        expect(find.byType(StrategyLabSection), findsOneWidget);
        expect(find.text(locale == 'ar' ? 'قواعد ثابتة · ليس ذكاءً اصطناعيًا' : 'Rule-based · not AI'), findsOneWidget);
        expect(tester.takeException(), isNull);
      });
    }
  });

  // ── lab screen ──────────────────────────────────────────────

  group('Strategy lab screen (R7c)', () {
    testWidgets('layout: picker, parameters, timeframe, signal + chart markers, backtest, past; notice last', (tester) async {
      final repo = _repoWithBuy();
      await _pump(tester, AppRoutes.strategyLab, repo: repo, height: 4000);
      expect(find.text('Moving average crossover (EMA 9 / 21)'), findsOneWidget);
      expect(find.widgetWithText(TextField, 'Fast EMA'), findsOneWidget);
      expect(find.text('Between 1 and 500'), findsWidgets);
      for (final tf in ['15m', '1h', '4h', '1D']) {
        expect(find.widgetWithText(ChoiceChip, tf), findsOneWidget);
      }
      expect(find.text('Buy'), findsOneWidget);
      final chart = tester.widget<PriceChart>(find.byType(PriceChart));
      expect(chart.markers, [ChartMarker(time: _lastBar, buy: true)]);
      expect(find.bySemanticsLabel(RegExp('1 signals marked on the chart')), findsOneWidget);
      expect(find.text('Run backtest'), findsOneWidget);
      expect(find.textContaining('gold cost 0.25 per unit'), findsOneWidget);
      expect(find.text('Past results, not a promise'), findsOneWidget);
      expect(find.text('No backtests yet.'), findsOneWidget);
      final notice = tester.getTopLeft(find.byType(NotAdviceNotice)).dy;
      expect(notice > tester.getTopLeft(_eyebrow('Past backtests')).dy, isTrue);
    });

    testWidgets('invalid parameter: inline error, no signal, Run disabled; valid = saved', (tester) async {
      await _pump(tester, AppRoutes.strategyLab, repo: _repoWithBuy(), height: 4000);
      await tester.enterText(find.widgetWithText(TextField, 'Fast EMA'), '30');
      await tester.pumpAndSettle();
      expect(find.text('Fast must be smaller than slow'), findsOneWidget);
      expect(find.text('Fix the parameters to see the signal and run a test.'), findsOneWidget);
      final run = tester.widget<FilledButton>(find.ancestor(of: find.text('Run backtest'), matching: find.byType(FilledButton)));
      expect(run.onPressed, isNull);
      await tester.enterText(find.widgetWithText(TextField, 'Fast EMA'), '5');
      await tester.pumpAndSettle();
      expect(find.text('Moving average crossover (EMA 5 / 21)'), findsOneWidget);
      final prefs = _container(tester, StrategyLabScreen).read(sharedPreferencesProvider);
      expect(jsonDecode(prefs.getString(kStrategyLabPrefsKey)!)['params'], {'fast': 5.0, 'slow': 21.0, 'adx_min': 0.0});
      await tester.tap(find.text('Reset to defaults'));
      await tester.pumpAndSettle();
      expect(find.text('Moving average crossover (EMA 9 / 21)'), findsOneWidget);
    });

    testWidgets('picking another strategy from the sheet; toggle param = a switch', (tester) async {
      await _pump(tester, AppRoutes.strategyLab, repo: _repoWithBuy(), height: 4000);
      await tester.tap(find.text('Moving average crossover (EMA 9 / 21)'));
      await tester.pumpAndSettle();
      expect(find.text('Choose a strategy'), findsOneWidget);
      await tester.tap(find.text('MACD signal cross'));
      await tester.pumpAndSettle();
      expect(find.text('MACD signal cross (12 / 26 / 9)'), findsOneWidget);
      expect(find.widgetWithText(SwitchListTile, 'Zero-line filter'), findsOneWidget);
    });

    testWidgets('Run → exact request → queued / running with Cancel → results, equity summary, trades', (tester) async {
      final repo = _repoWithBuy()
        ..runs['bt-1'] = [
          backtestJson(status: 'queued', progress: 0),
          backtestJson(status: 'running', progress: 30),
          backtestJson(
            metrics: const {'total_return_pct': 12.3, 'trades': 47, 'win_rate_pct': 38.3, 'expectancy': 26.1, 'max_drawdown_pct': -8.1},
            equity: [(DateTime.utc(2026, 9, 14), 10000), (DateTime.utc(2026, 10, 1), 9500), (DateTime.utc(2026, 12, 1), 11230)],
          ),
        ];
      await _pump(tester, AppRoutes.strategyLab, repo: repo, height: 5000);
      await tester.tap(find.text('3 months'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Run backtest'));
      await tester.pump();
      await tester.pump();
      final req = repo.created.single.toJson();
      expect(req['instrument_id'], kTestGoldId);
      expect(req['timeframe'], '1h');
      expect(req['strategy_key'], 'ma_crossover');
      expect(req['params'], {'fast': 9, 'slow': 21, 'adx_min': 0.0});
      expect(req['end'], '2026-10-21T14:05:00.000Z');
      expect(req['start'], '2026-07-23T14:05:00.000Z');
      expect(find.text('Queued'), findsOneWidget);
      expect(find.text('Cancel backtest'), findsOneWidget);
      await tester.pump(const Duration(seconds: 2));
      await tester.pump();
      expect(find.text('Running · 30%'), findsOneWidget);
      await tester.pump(const Duration(seconds: 3));
      await tester.pumpAndSettle();
      expect(find.text('Cancel backtest'), findsNothing);
      expect(find.text('+12.3%'), findsOneWidget);
      expect(find.text('47'), findsOneWidget);
      expect(find.text('38.3%'), findsOneWidget);
      expect(find.text('+26.1 USD'), findsOneWidget);
      expect(find.text('Average per trade'), findsOneWidget);
      expect(find.text('−8.1%'), findsOneWidget);
      expect(find.text('Profit factor'), findsNothing, reason: 'not sent = hidden');
      expect(find.byType(EquityCurve), findsOneWidget);
      expect(
        find.bySemanticsLabel(RegExp(r'^Equity curve\. Equity from 10,000 on .+ to 11,230 on .+\. Lowest 9,500 on .+, highest 11,230 on .+\.$')),
        findsOneWidget,
      );
      expect(find.bySemanticsLabel(RegExp(r'^Trade 1, Long, Win \+1\.3%')), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp(r'^Trade 2, Short, Loss −0\.5%')), findsOneWidget);
      expect(find.text('Show more trades'), findsNothing);
    });

    testWidgets('Cancel while running', (tester) async {
      final repo = _repoWithBuy()..runs['bt-1'] = [backtestJson(status: 'running', progress: 30)];
      await _pump(tester, AppRoutes.strategyLab, repo: repo, height: 4000);
      await tester.tap(find.text('Run backtest'));
      await tester.pump();
      await tester.pump();
      await tester.tap(find.text('Cancel backtest'));
      await tester.pumpAndSettle();
      expect(repo.calls, contains('cancel:bt-1'));
      expect(find.text('Backtest cancelled'), findsOneWidget);
    });

    testWidgets('leaving the lab stops polling; coming back resumes', (tester) async {
      final repo = _repoWithBuy()..runs['bt-1'] = [backtestJson(status: 'running', progress: 30)];
      await _pump(tester, AppRoutes.strategyLab, repo: repo, height: 4000);
      await tester.tap(find.text('Run backtest'));
      await tester.pump();
      await tester.pump();
      expect(repo.reads('bt-1'), 1);
      testRouter(tester).pop();
      await tester.pumpAndSettle();
      await tester.pump(const Duration(minutes: 1));
      expect(repo.reads('bt-1'), 1);
      testRouter(tester).push(AppRoutes.strategyLab);
      await tester.pump();
      await tester.pump();
      expect(repo.reads('bt-1'), 2);
      expect(find.text('Running · 30%'), findsOneWidget);
    });

    testWidgets('429 daily limit: clear message with the reset time', (tester) async {
      final repo = _repoWithBuy()
        ..createError = const ApiException(ApiErrorKind.rateLimited,
            statusCode: 429, message: 'Daily backtest limit reached (30 per UTC day for your role); try again after 00:00 UTC');
      await _pump(tester, AppRoutes.strategyLab, repo: repo, height: 4000);
      await tester.tap(find.text('Run backtest'));
      await tester.pumpAndSettle();
      final ctx = tester.element(find.byType(StrategyLabScreen));
      final reset = MaterialLocalizations.of(ctx).formatShortMonthDay(DateTime.utc(2026, 10, 22).toLocal());
      expect(find.textContaining('Daily limit reached (30 backtests). Try again after $reset'), findsOneWidget);
    });

    testWidgets('429 two running: clear message', (tester) async {
      final repo = _repoWithBuy()
        ..createError = const ApiException(ApiErrorKind.rateLimited,
            statusCode: 429,
            message: 'You already have 2 backtest(s) queued or running (at most 2 for your role); wait for one to finish or cancel it');
      await _pump(tester, AppRoutes.strategyLab, repo: repo, height: 4000);
      await tester.tap(find.text('Run backtest'));
      await tester.pumpAndSettle();
      expect(find.text('You already have 2 backtests running. Wait for one to finish or cancel it.'), findsOneWidget);
    });

    testWidgets('quota line shown only when the server reports it', (tester) async {
      await _pump(tester, AppRoutes.strategyLab, repo: _repoWithBuy()..quota = {'remaining': 27, 'limit': 30}, height: 4000);
      expect(find.text('27 of 30 backtests left today'), findsOneWidget);
    });

    testWidgets('no quota from the server = no quota line (never guessed)', (tester) async {
      await _pump(tester, AppRoutes.strategyLab, repo: _repoWithBuy(), height: 4000);
      expect(find.textContaining('backtests left today'), findsNothing);
    });

    testWidgets('past backtests: status + return; a row opens its result', (tester) async {
      final repo = _repoWithBuy()
        ..list.addAll([
          backtestJson(id: 'bt-7', headline: const {'total_return_pct': 4.0}),
          backtestJson(id: 'bt-8', status: 'failed', progress: 30, error: 'Time limit exceeded'),
        ])
        ..runs['bt-7'] = [backtestJson(id: 'bt-7', metrics: fullMetrics)];
      await _pump(tester, AppRoutes.strategyLab, repo: repo, height: 4000);
      expect(find.text('Completed · Total return +4.0%'), findsOneWidget);
      expect(find.text('Failed'), findsOneWidget);
      await tester.tap(find.text('Completed · Total return +4.0%'));
      await tester.pumpAndSettle();
      expect(find.byType(BacktestResultScreen), findsOneWidget);
      expect(find.text('Profit factor'), findsOneWidget);
      expect(find.text('Moving average crossover (EMA 9 / 21)'), findsOneWidget);
    });

    testWidgets('result screen: failed shows the server reason', (tester) async {
      final repo = _repoWithBuy()..runs['bt-8'] = [backtestJson(id: 'bt-8', status: 'failed', error: 'Time limit exceeded')];
      await _pump(tester, AppRoutes.backtestResult('bt-8'), repo: repo, height: 3000);
      expect(find.text('The backtest failed.'), findsOneWidget);
      expect(find.text('Time limit exceeded'), findsOneWidget);
    });

    testWidgets('result screen: a load error = message + Try again', (tester) async {
      await _pump(tester, AppRoutes.backtestResult('missing'), repo: _repoWithBuy(), height: 3000);
      expect(find.text('Try again'), findsOneWidget);
    });

    testWidgets('trades are paged: Show more loads the next page', (tester) async {
      final repo = _repoWithBuy()
        ..tradesTotal = 60
        ..runs['bt-7'] = [backtestJson(id: 'bt-7', metrics: fullMetrics)];
      await _pump(tester, AppRoutes.backtestResult('bt-7'), repo: repo, height: 3000);
      await scrollTo(tester, find.text('Show more trades'));
      await tester.tap(find.text('Show more trades'));
      await tester.pumpAndSettle();
      expect(repo.calls, contains('trades:50'));
      expect(find.text('Show more trades'), findsNothing);
    });

    testWidgets('gold not listed: calm state + Try again', (tester) async {
      usePhoneSize(tester, height: 2000);
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.strategyLab),
        overrides: [
          ...aiSetupsOverrides(FakeAiSetupsServer(), real: const <String, String>{}),
          ...strategyLabOverrides(_repoWithBuy()),
        ],
      ));
      await tester.pumpAndSettle();
      expect(find.text('Gold isn’t available right now'), findsOneWidget);
      expect(find.text('Try again'), findsOneWidget);
    });

    testWidgets('catalog offline: local strategies still listed; past backtests error has Try again', (tester) async {
      final repo = _ListFailRepo(catalogError: const ApiException(ApiErrorKind.network), previewReply: previewJson(lastBar: _lastBar));
      await _pump(tester, AppRoutes.strategyLab, repo: repo, height: 4000);
      expect(find.text('Moving average crossover (EMA 9 / 21)'), findsOneWidget);
      expect(find.text('Couldn’t load your past backtests.'), findsOneWidget);
      expect(find.widgetWithText(TextButton, 'Try again'), findsOneWidget);
    });

    for (final (locale, theme) in [('en', 'light'), ('en', 'dark'), ('ar', 'light'), ('ar', 'dark')]) {
      testWidgets('lab + results at text 2.0 ($locale, $theme): no overflow', (tester) async {
        useLargeText(tester);
        final repo = _repoWithBuy()
          ..list.add(backtestJson(id: 'bt-7', headline: const {'total_return_pct': 4.0}))
          ..runs['bt-1'] = [
            backtestJson(metrics: fullMetrics, equity: [(DateTime.utc(2026, 9, 14), 10000), (DateTime.utc(2026, 12, 1), 11230)]),
          ];
        await _pump(tester, AppRoutes.strategyLab, repo: repo, locale: locale, theme: theme, height: 9000);
        await tester.tap(find.text(locale == 'ar' ? 'تشغيل الاختبار' : 'Run backtest'));
        await tester.pumpAndSettle();
        expect(find.byType(EquityCurve), findsOneWidget);
        expect(tester.takeException(), isNull);
        if (locale == 'ar') {
          expect(find.text('تقاطع المتوسطات المتحركة (EMA 9 / 21)'), findsOneWidget);
          expect(Directionality.of(tester.element(find.byType(StrategyLabScreen))), TextDirection.rtl);
        }
      });
    }
  });

  test('EN + AR: every R7c key exists in both languages', () {
    final en = AppLocalizations(const Locale('en'));
    final ar = AppLocalizations(const Locale('ar'));
    expect(en.labRuleBased, 'Rule-based · not AI');
    expect(ar.labRuleBased, isNot(en.labRuleBased));
    expect(ar.labRules('0.25'), contains('0.25'));
    expect(ar.stratMaCrossover('9', '21'), contains('EMA 9 / 21'));
    expect(ar.labQuota('1', '30'), contains('30'));
  });
}

final class _FlakyRepo extends FakeStrategyLabRepository {
  _FlakyRepo(this.failing, {super.runs});

  final bool Function() failing;

  @override
  Future<BacktestRun> backtest(String id) {
    if (failing()) throw DioException(requestOptions: RequestOptions());
    return super.backtest(id);
  }
}

final class _ListFailRepo extends FakeStrategyLabRepository {
  _ListFailRepo({super.catalogError, super.previewReply});

  @override
  Future<BacktestList> backtests({String? instrumentId, int limit = kPastBacktestsShown}) async =>
      throw const ApiException(ApiErrorKind.server);
}
