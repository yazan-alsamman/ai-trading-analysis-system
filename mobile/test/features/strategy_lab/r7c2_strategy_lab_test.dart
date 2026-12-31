// R7c2: تلميع مختبر الاستراتيجيات بعد تجربة الهاتف: نوع حقل الإعداد من وصف
// الخادم، نصوص EN + AR بمفاتيحنا (وغير المعروف = نص الخادم)، وحدة "المتوسط لكل
// صفقة"، تسميات منحنى رأس المال، صف الفترات، الطابور الطويل (ساعة وهمية)، كلمات
// نتيجة إشارة الاستراتيجية، والإشارة الحالية (فشل = مخفية). ولا خادم حقيقي.

import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/database/user_cache_guard.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/markets/data/market_status.dart';
import 'package:trading_app/features/markets/widgets/price_chart.dart';
import 'package:trading_app/features/signals/models/ai_setup.dart';
import 'package:trading_app/features/signals/widgets/ai_setup_widgets.dart';
import 'package:trading_app/features/strategy_lab/models/strategy_lab_models.dart';
import 'package:trading_app/features/strategy_lab/view_models/strategy_lab_providers.dart';
import 'package:trading_app/features/strategy_lab/views/strategy_lab_screen.dart';
import 'package:trading_app/features/strategy_lab/widgets/strategy_lab_text.dart';
import 'package:trading_app/features/strategy_lab/widgets/strategy_lab_widgets.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_strategy_lab.dart';
import '../../helpers/test_app.dart';

final _lastBar = DateTime.utc(2026, 10, 21, 13); // kTestNow 14:05 → آخر شمعة 1h مغلقة
final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));

Finder _eyebrow(String text) => find.text(text.toUpperCase());

Future<FakeStrategyLabRepository> _pump(
  WidgetTester tester,
  String route, {
  FakeStrategyLabRepository? repo,
  String locale = 'en',
  String theme = 'light',
  Map<String, Object> prefs = const {},
  List<Override> extra = const [],
  double height = 4000,
}) async {
  final r = repo ?? FakeStrategyLabRepository();
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    TestApp(initialRoute: route),
    locale: locale,
    prefs: {themeModeStorageKey: theme, ...prefs},
    overrides: [
      ...aiSetupsOverrides(FakeAiSetupsServer(), real: const {'XAU/USD': kTestGoldId}),
      ...strategyLabOverrides(r),
      ...extra,
    ],
  ));
  await tester.pumpAndSettle();
  return r;
}

FakeStrategyLabRepository _repo() => FakeStrategyLabRepository(previewReply: previewJson(lastBar: _lastBar));

Map<String, Object> _select(String key) => {kStrategyLabPrefsKey: jsonEncode({'strategy_key': key})};

StrategyParamSpec _spec(String name, String type, num min, num max, String title) => StrategyParamSpec.fromJson(
      Json({'name': name, 'type': type, 'default': min, 'min': min, 'max': max, 'title': title}),
    )!;

EquityPainter _equityPainter(WidgetTester tester) => tester
    .widget<CustomPaint>(find.descendant(of: find.byType(EquityCurve), matching: find.byType(CustomPaint)).first)
    .painter! as EquityPainter;

void main() {
  // ── 1) نوع حقل الإعداد ───────────────────────────────────────

  group('parameter kinds from the server spec (R7c2)', () {
    test('int 0..1 = switch; "0 = off" number = zero-off; the rest = number (never by name)', () {
      final server = [for (final j in serverCatalogJson()) StrategyInfo.fromJson(Json(j))!];
      final ma = server.first, macd = server.last;
      expect(macd.param('zero_filter')!.kind, StrategyParamKind.toggle);
      expect(ma.param('adx_min')!.kind, StrategyParamKind.zeroOff);
      expect(ma.param('fast')!.kind, StrategyParamKind.number);
      // الاسم ما إلو دخل: مفتاح غريب 0..1 = مفتاح؛ "0 = off" بلا 0 مسموح = رقم
      expect(_spec('my_switch', 'int', 0, 1, 'Anything').kind, StrategyParamKind.toggle);
      expect(_spec('adx_min', 'float', 0, 100, 'Minimum ADX').kind, StrategyParamKind.number);
      expect(_spec('threshold', 'float', 1, 9, 'Threshold (0 = off)').kind, StrategyParamKind.number);
      expect(_spec('vol', 'float', 0, 5, 'Volume filter (0 = OFF)').kind, StrategyParamKind.zeroOff);
      expect(_spec('flag', 'int', 0, 2, 'Mode').kind, StrategyParamKind.number);
    });

    test('the local table gives the same kinds as the server titles (B3)', () {
      final kinds = {
        for (final s in kLocalStrategyCatalog)
          for (final p in s.params)
            if (p.kind != StrategyParamKind.number) '${s.key}.${p.name}': p.kind,
      };
      expect(kinds, {
        'ma_crossover.adx_min': StrategyParamKind.zeroOff,
        'macd_cross.zero_filter': StrategyParamKind.toggle,
        'donchian_breakout.volume_factor': StrategyParamKind.zeroOff,
      });
    });

    testWidgets('"0 = off" number: helper line + "Off" next to the field at 0; other fields unchanged', (tester) async {
      await _pump(tester, AppRoutes.strategyLab, repo: _repo());
      final adx = find.widgetWithText(TextField, 'Minimum ADX');
      expect(adx, findsOneWidget);
      expect(find.descendant(of: adx, matching: find.textContaining('0 turns this filter off')), findsOneWidget);
      expect(find.descendant(of: adx, matching: find.text('Off')), findsOneWidget);
      final fast = find.widgetWithText(TextField, 'Fast EMA');
      expect(find.descendant(of: fast, matching: find.textContaining('turns this filter off')), findsNothing);
      expect(find.descendant(of: fast, matching: find.text('Off')), findsNothing);
      await tester.enterText(adx, '20');
      await tester.pumpAndSettle();
      expect(find.descendant(of: adx, matching: find.text('Off')), findsNothing);
      expect(find.descendant(of: adx, matching: find.textContaining('0 turns this filter off')), findsOneWidget);
      // الحدود ما تغيّرت
      await tester.enterText(adx, '101');
      await tester.pumpAndSettle();
      expect(find.text('Must be between 0 and 100'), findsOneWidget);
    });

    testWidgets('0..1 int: a switch with its explanation (spoken together); saved as 1 / 0', (tester) async {
      await _pump(tester, AppRoutes.strategyLab, repo: _repo(), prefs: _select('macd_cross'));
      final tile = find.widgetWithText(SwitchListTile, 'Zero-line filter');
      expect(tile, findsOneWidget);
      expect(find.text('Only keep buys below the zero line and sells above it, turns after a real move'), findsOneWidget);
      expect(find.widgetWithText(TextField, 'Zero-line filter'), findsNothing);
      expect(find.bySemanticsLabel(RegExp(r'Zero-line filter\s+Only keep buys below the zero line')), findsOneWidget);
      await tester.tap(find.byType(Switch));
      await tester.pumpAndSettle();
      final prefs = ProviderScope.containerOf(tester.element(find.byType(StrategyLabScreen))).read(sharedPreferencesProvider);
      expect(jsonDecode(prefs.getString(kStrategyLabPrefsKey)!)['params']['zero_filter'], 1.0);
      // fast < slow ما زال متحقّق منها
      await tester.enterText(find.widgetWithText(TextField, 'Fast EMA'), '40');
      await tester.pumpAndSettle();
      expect(find.text('Fast must be smaller than slow'), findsOneWidget);
    });

    testWidgets('Arabic, local table (catalog offline): helper and "Off" in Arabic', (tester) async {
      final repo = FakeStrategyLabRepository(
        catalogError: const ApiException(ApiErrorKind.network),
        previewReply: previewJson(lastBar: _lastBar),
      );
      await _pump(tester, AppRoutes.strategyLab, repo: repo, locale: 'ar', prefs: _select('donchian_breakout'));
      expect(find.widgetWithText(TextField, 'معامل الحجم'), findsOneWidget);
      expect(find.textContaining('القيمة 0 توقف هذا الفلتر'), findsOneWidget);
      expect(find.text('متوقف'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  });

  // ── 2) النصوص ───────────────────────────────────────────────

  group('EN + AR texts by strategy key (R7c2)', () {
    test('the 6 keys: name, description, category and every param title in both languages', () {
      for (final s in kLocalStrategyCatalog) {
        final pairs = [
          (strategyPlainName(_en, s.key), strategyPlainName(_ar, s.key)),
          (strategyDescription(_en, s), strategyDescription(_ar, s)),
          (strategyCategory(_en, s), strategyCategory(_ar, s)),
          for (final p in s.params) (paramLabel(_en, s.key, p), paramLabel(_ar, s.key, p)),
        ];
        for (final (en, ar) in pairs) {
          expect(en, isNotEmpty, reason: s.key);
          expect(ar, isNot(en), reason: '${s.key}: $en has an Arabic text');
          expect(en, isNot(contains('0 = off')), reason: 'the helper line says it now');
        }
      }
      expect(strategyCategory(_en, kLocalStrategyCatalog.first), 'Trend following');
      expect(strategyCategory(_ar, kLocalStrategyCatalog[2]), 'الزخم');
      expect(paramToggleHelp(_ar, 'macd_cross', kLocalStrategyCatalog[2].param('zero_filter')!), contains('خط الصفر'));
    });

    test('unknown key or param: the server text as sent (both languages)', () {
      final unknown = StrategyInfo(
        key: 'vwap_bounce',
        title: 'VWAP Bounce',
        description: 'Buys a bounce off VWAP.',
        category: 'mean_reversion',
        params: [_spec('band', 'float', 0, 5, 'Band width'), _spec('fast', 'int', 1, 50, 'Quick EMA')],
      );
      for (final l10n in [_en, _ar]) {
        expect(strategyPlainName(l10n, unknown.key, serverTitle: unknown.title), 'VWAP Bounce');
        expect(strategyDisplayName(l10n, unknown, const {}), 'VWAP Bounce');
        expect(strategyDescription(l10n, unknown), 'Buys a bounce off VWAP.');
        expect(strategyCategory(l10n, unknown), 'mean_reversion');
        expect(paramLabel(l10n, unknown.key, unknown.params[0]), 'Band width');
        // اسم معروف (fast) باستراتيجية مش معروفة = نص الخادم
        expect(paramLabel(l10n, unknown.key, unknown.params[1]), 'Quick EMA');
        // إعداد جديد باستراتيجية معروفة = نص الخادم
        expect(paramLabel(l10n, 'ma_crossover', _spec('atr_min', 'float', 0, 9, 'Minimum ATR')), 'Minimum ATR');
        expect(paramToggleHelp(l10n, unknown.key, _spec('flag', 'int', 0, 1, 'Flag (0 = off, 1 = on)')), isNull);
      }
    });

    testWidgets('a new server strategy shows in English in the Arabic picker; known ones in Arabic', (tester) async {
      final catalog = serverCatalogJson()
        ..add({
          'key': 'vwap_bounce',
          'title': 'VWAP Bounce',
          'description': 'Buys a bounce off VWAP.',
          'category': 'mean_reversion',
          'params': [
            {'name': 'band', 'type': 'float', 'default': 1.0, 'min': 0.0, 'max': 5.0, 'title': 'Band width'},
          ],
        });
      await _pump(tester, AppRoutes.strategyLab, repo: FakeStrategyLabRepository(catalogJson: catalog), locale: 'ar');
      expect(find.text('تتبّع الاتجاه'), findsOneWidget, reason: 'category on the strategy card');
      await tester.tap(find.text('تقاطع المتوسطات المتحركة (EMA 9 / 21)'));
      await tester.pumpAndSettle();
      expect(find.text('VWAP Bounce'), findsOneWidget);
      expect(find.text('mean_reversion · Buys a bounce off VWAP.'), findsOneWidget);
      expect(find.text('تقاطع إشارة MACD'), findsOneWidget);
      await tester.tap(find.text('VWAP Bounce'));
      await tester.pumpAndSettle();
      expect(find.widgetWithText(TextField, 'Band width'), findsOneWidget);
    });
  });

  // ── 3) وحدة المتوسط لكل صفقة ─────────────────────────────────

  group('average per trade unit (R7c2)', () {
    test('USD (quote currency) only when the config has no conversion', () {
      BacktestRun run(Map<String, Object?>? config) => BacktestRun.fromJson(backtestJson(metrics: fullMetrics, config: config))!;
      expect(run(const {'initial_capital': 10000.0}).moneyCurrency, 'USD');
      expect(run(const {'conversion': {'type': 'fixed', 'rate': 0.92}}).moneyCurrency, isNull);
      expect(run(null).moneyCurrency, isNull, reason: 'no config (list summary) = not confirmed');
      final noInstrument = backtestJson(metrics: fullMetrics)..remove('instrument');
      expect(BacktestRun.fromJson(noInstrument)!.moneyCurrency, isNull);
    });

    testWidgets('tile = "−52.15 USD", label "Average per trade"; unknown unit = tile hidden', (tester) async {
      final repo = _repo()
        ..runs['bt-7'] = [backtestJson(id: 'bt-7', metrics: {...fullMetrics, 'expectancy': -52.15})]
        ..runs['bt-8'] = [
          backtestJson(id: 'bt-8', metrics: {...fullMetrics, 'expectancy': -52.15}, config: const {'conversion': {'type': 'inverse_price'}}),
        ];
      await _pump(tester, AppRoutes.backtestResult('bt-7'), repo: repo, height: 3000);
      expect(find.text('−52.15 USD'), findsOneWidget);
      expect(find.text('Average per trade'), findsOneWidget);
      expect(find.bySemanticsLabel('Average per trade −52.15 USD'), findsOneWidget);
      testRouter(tester).push(AppRoutes.backtestResult('bt-8'));
      await tester.pumpAndSettle();
      expect(find.text('Average per trade'), findsNothing);
      expect(find.textContaining('52.15'), findsNothing);
      expect(find.text('+12.3%'), findsOneWidget, reason: 'the other tiles stay');
    });
  });

  // ── 4) منحنى رأس المال ───────────────────────────────────────

  group('equity curve labels (R7c2)', () {
    final points = [
      (DateTime.utc(2026, 9, 14, 12), 10000.0),
      (DateTime.utc(2026, 11, 24, 12), 9080.0),
      (DateTime.utc(2026, 12, 1, 12), 9630.0),
    ];

    testWidgets('start / end values, high / low marked, start / end dates, spoken summary', (tester) async {
      final repo = _repo()..runs['bt-7'] = [backtestJson(id: 'bt-7', metrics: fullMetrics, equity: points)];
      await _pump(tester, AppRoutes.backtestResult('bt-7'), repo: repo, height: 3000);
      expect(find.text('Start 10,000'), findsOneWidget);
      expect(find.text('End 9,630'), findsOneWidget);
      final painter = _equityPainter(tester);
      expect(painter.highLabel, 'High 10,000');
      expect(painter.lowLabel, 'Low 9,080');
      final ctx = tester.element(find.byType(EquityCurve));
      final ml = MaterialLocalizations.of(ctx);
      expect(find.text(ml.formatShortDate(points.first.$1.toLocal())), findsOneWidget);
      expect(find.text(ml.formatShortDate(points.last.$1.toLocal())), findsOneWidget);
      String day(DateTime t) => ml.formatShortMonthDay(t.toLocal());
      expect(
        find.bySemanticsLabel('Equity curve. Equity from 10,000 on ${day(points[0].$1)} to 9,630 on ${day(points[2].$1)}. '
            'Lowest 9,080 on ${day(points[1].$1)}, highest 10,000 on ${day(points[0].$1)}.'),
        findsOneWidget,
      );
      expect(day(points[1].$1), 'Nov 24');
    });

    testWidgets('flat curve: no high / low marks', (tester) async {
      final flat = [(DateTime.utc(2026, 9, 14, 12), 10000.0), (DateTime.utc(2026, 10, 14, 12), 10000.0)];
      final repo = _repo()..runs['bt-7'] = [backtestJson(id: 'bt-7', metrics: fullMetrics, equity: flat)];
      await _pump(tester, AppRoutes.backtestResult('bt-7'), repo: repo, height: 3000);
      expect(_equityPainter(tester).highLabel, isNull);
      expect(_equityPainter(tester).lowLabel, isNull);
    });

    for (final theme in ['light', 'dark']) {
      testWidgets('Arabic at text 2.0 ($theme): labels + summary in Arabic, no overflow', (tester) async {
        useLargeText(tester);
        final repo = _repo()..runs['bt-7'] = [backtestJson(id: 'bt-7', metrics: fullMetrics, equity: points)];
        await _pump(tester, AppRoutes.backtestResult('bt-7'), repo: repo, locale: 'ar', theme: theme, height: 6000);
        // R9b: الرقم معزول LRI … PDI جوّا التسمية العربية
        String iso(String v) => '\u2066$v\u2069';
        expect(find.text('البداية ${iso('10,000')}'), findsOneWidget);
        expect(find.text('النهاية ${iso('9,630')}'), findsOneWidget);
        expect(_equityPainter(tester).lowLabel, 'الأدنى ${iso('9,080')}');
        expect(find.bySemanticsLabel(RegExp(r'^منحنى رأس المال\. رأس المال من 10,000 في ')), findsOneWidget);
        expect(tester.takeException(), isNull);
      });
    }
  });

  // ── 5) صف الفترات ───────────────────────────────────────────

  group('period chips on one row (R7c2)', () {
    for (final (locale, scale) in [('en', 1.0), ('en', 2.0), ('ar', 1.0), ('ar', 2.0)]) {
      testWidgets('$locale at text $scale: 1 / 3 / 6 months / 1 year on one row', (tester) async {
        if (scale != 1.0) useLargeText(tester, scale: scale);
        await _pump(tester, AppRoutes.strategyLab, repo: _repo(), locale: locale, height: 6000);
        final labels = locale == 'ar' ? ['شهر', '3 أشهر', '6 أشهر', 'سنة'] : ['1 month', '3 months', '6 months', '1 year'];
        final tops = {for (final l in labels) tester.getTopLeft(find.widgetWithText(ChoiceChip, l)).dy};
        expect(tops, hasLength(1), reason: 'one row, "1 year" never wraps alone');
        final tfTops = {for (final tf in ['15m', '1h', '4h', '1D']) tester.getTopLeft(find.widgetWithText(ChoiceChip, tf)).dy};
        expect(tfTops, hasLength(1));
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('the row scrolls sideways at text 2.0 and a chip can still be picked', (tester) async {
      useLargeText(tester);
      await _pump(tester, AppRoutes.strategyLab, repo: _repo(), height: 6000);
      final chip = find.widgetWithText(ChoiceChip, '1 year');
      await tester.ensureVisible(chip);
      await tester.pumpAndSettle();
      await tester.tap(chip);
      await tester.pumpAndSettle();
      final c = ProviderScope.containerOf(tester.element(find.byType(StrategyLabScreen)));
      expect(c.read(strategyLabSettingsProvider).range, BacktestRange.y1);
    });
  });

  // ── 6) الطابور الطويل ───────────────────────────────────────

  group('long queue (R7c2, fake clock)', () {
    testWidgets('provider: none → long at 60 s → given up at 5 min; polling stops then', (tester) async {
      final clock = FakeClock();
      final repo = FakeStrategyLabRepository(runs: {
        'bt-1': [backtestJson(status: 'queued', progress: 0)],
      });
      final c = ProviderContainer(overrides: [...strategyLabOverrides(repo), marketNowProvider.overrideWithValue(clock.call)]);
      final job = c.listen(backtestJobProvider('bt-1'), (_, __) {});
      final wait = c.listen(backtestQueueWaitProvider('bt-1'), (_, __) {});
      await tester.pump();
      Future<void> tick(int seconds) async {
        for (var i = 0; i < seconds; i++) {
          clock.advance(const Duration(seconds: 1));
          await tester.pump(const Duration(seconds: 1));
        }
      }

      expect(c.read(backtestQueueWaitProvider('bt-1')), BacktestQueueWait.none);
      await tick(59);
      expect(c.read(backtestQueueWaitProvider('bt-1')), BacktestQueueWait.none);
      await tick(1);
      expect(c.read(backtestQueueWaitProvider('bt-1')), BacktestQueueWait.long);
      c.read(backtestQueueWaitProvider('bt-1').notifier).keepWaiting();
      expect(c.read(backtestQueueWaitProvider('bt-1')), BacktestQueueWait.keptWaiting);
      final readsAt60 = repo.reads('bt-1');
      await tick(239);
      expect(repo.reads('bt-1'), greaterThan(readsAt60), reason: 'still polling while kept waiting');
      expect(c.read(backtestQueueWaitProvider('bt-1')), BacktestQueueWait.keptWaiting);
      await tick(1);
      expect(c.read(backtestQueueWaitProvider('bt-1')), BacktestQueueWait.gaveUp);
      final readsAt300 = repo.reads('bt-1');
      await tick(600);
      expect(repo.reads('bt-1'), readsAt300, reason: 'no polling after 5 minutes queued');
      expect(c.read(backtestJobProvider('bt-1')).value!.status, BacktestStatus.queued, reason: 'the job is kept');
      job.close();
      wait.close();
      c.dispose();
      await tester.pump(const Duration(milliseconds: 1));
    });

    testWidgets('running before 60 s = no message, the queue clock is cleared', (tester) async {
      final clock = FakeClock();
      final repo = FakeStrategyLabRepository(runs: {
        'bt-1': [backtestJson(status: 'queued', progress: 0), backtestJson(status: 'running', progress: 30)],
      });
      final c = ProviderContainer(overrides: [...strategyLabOverrides(repo), marketNowProvider.overrideWithValue(clock.call)]);
      final job = c.listen(backtestJobProvider('bt-1'), (_, __) {});
      final wait = c.listen(backtestQueueWaitProvider('bt-1'), (_, __) {});
      await tester.pump();
      clock.advance(const Duration(seconds: 2));
      await tester.pump(const Duration(seconds: 2));
      expect(c.read(backtestJobProvider('bt-1')).value!.status, BacktestStatus.running);
      expect(c.read(backtestQueueClockProvider).since, isEmpty);
      clock.advance(const Duration(minutes: 10));
      await tester.pump(const Duration(seconds: 70));
      expect(c.read(backtestQueueWaitProvider('bt-1')), BacktestQueueWait.none);
      job.close();
      wait.close();
      c.dispose();
      await tester.pump(const Duration(milliseconds: 1));
    });

    testWidgets('lab: 60 s message with Keep waiting + Cancel; 5 min "try again later", Run free again', (tester) async {
      final clock = FakeClock();
      final repo = _repo()..runs['bt-1'] = [backtestJson(status: 'queued', progress: 0)];
      await _pump(tester, AppRoutes.strategyLab, repo: repo, extra: [marketNowProvider.overrideWithValue(clock.call)], height: 5000);
      await tester.tap(find.text('Run backtest'));
      await tester.pump();
      await tester.pump();
      Future<void> tick(int seconds) async {
        for (var i = 0; i < seconds; i++) {
          clock.advance(const Duration(seconds: 1));
          await tester.pump(const Duration(seconds: 1));
        }
      }

      await tick(59);
      expect(find.text('Waiting for the server to start this backtest…'), findsNothing);
      expect(find.text('Queued'), findsOneWidget);
      await tick(2);
      expect(find.text('Waiting for the server to start this backtest…'), findsOneWidget);
      expect(find.text('Keep waiting'), findsOneWidget);
      expect(find.text('Cancel backtest'), findsOneWidget);
      expect(find.bySemanticsLabel('Queued. Waiting for the server to start this backtest…'), findsOneWidget);
      await tester.tap(find.text('Keep waiting'));
      await tester.pump();
      expect(find.text('Waiting for the server to start this backtest…'), findsNothing);
      expect(find.text('The server is testing. You can leave this screen; the test keeps running.'), findsOneWidget);
      FilledButton run() => tester.widget<FilledButton>(find.ancestor(of: find.text('Run backtest'), matching: find.byType(FilledButton)));
      expect(run().onPressed, isNull);
      await tick(240);
      expect(find.text('The server hasn’t started it yet. Try again later.'), findsOneWidget);
      expect(find.text('It stays in Past backtests.'), findsOneWidget);
      expect(find.text('Keep waiting'), findsNothing);
      expect(find.text('Cancel backtest'), findsOneWidget);
      expect(run().onPressed, isNotNull, reason: 'polling stopped; the server answers 429 if two are queued');
      final reads = repo.reads('bt-1');
      await tick(120);
      expect(repo.reads('bt-1'), reads);
      // Cancel لسا بيشتغل (DELETE بيلغي الـ queued)
      await tester.tap(find.text('Cancel backtest'));
      await tester.pumpAndSettle();
      expect(repo.calls, contains('cancel:bt-1'));
      expect(find.text('Backtest cancelled'), findsOneWidget);
    });

    testWidgets('result screen (from Past backtests) shows the same long-queue message (AR, text 2.0)', (tester) async {
      useLargeText(tester);
      final clock = FakeClock();
      final repo = _repo()..runs['bt-5'] = [backtestJson(id: 'bt-5', status: 'queued', progress: 0)];
      await _pump(tester, AppRoutes.backtestResult('bt-5'),
          repo: repo, locale: 'ar', extra: [marketNowProvider.overrideWithValue(clock.call)], height: 4000);
      for (var i = 0; i < 61; i++) {
        clock.advance(const Duration(seconds: 1));
        await tester.pump(const Duration(seconds: 1));
      }
      expect(find.text('بانتظار أن يبدأ الخادم هذا الاختبار…'), findsOneWidget);
      expect(find.text('متابعة الانتظار'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  });

  // ── 7) كلمات نتيجة إشارة الاستراتيجية ─────────────────────────

  test('strategy signal outcome = "Right / Wrong after 10 candles"; AI setups keep Target / Stop hit (R7c2)', () {
    expect(PredictionSource.fromApi('strategy'), PredictionSource.strategy);
    expect(PredictionSource.fromApi('ai'), PredictionSource.ai);
    expect(predictionOutcomeLabel(_en, PredictionSource.strategy, AiSetupOutcome.tpHit), 'Right after 10 candles');
    expect(predictionOutcomeLabel(_en, PredictionSource.strategy, AiSetupOutcome.slHit), 'Wrong after 10 candles');
    expect(predictionOutcomeLabel(_ar, PredictionSource.strategy, AiSetupOutcome.tpHit), 'صحيحة بعد 10 شموع');
    expect(predictionOutcomeLabel(_ar, PredictionSource.strategy, AiSetupOutcome.slHit), 'خاطئة بعد 10 شموع');
    expect(predictionOutcomeLabel(_en, PredictionSource.strategy, AiSetupOutcome.expired), 'Expired');
    expect(predictionOutcomeLabel(_en, PredictionSource.ai, AiSetupOutcome.tpHit), 'Target hit');
    expect(predictionOutcomeLabel(_en, PredictionSource.ai, AiSetupOutcome.slHit), 'Stop hit');
    expect(predictionOutcomeLabel(_ar, PredictionSource.ai, AiSetupOutcome.tpHit), 'بلغت الهدف');
    for (final o in AiSetupOutcome.values) {
      expect(predictionOutcomeLabel(_en, PredictionSource.strategy, o), isNot(anyOf('Target hit', 'Stop hit')));
    }
  });

  // ── 8) الإشارة الحالية ──────────────────────────────────────

  group('current signal (R7c2)', () {
    testWidgets('the server\'s "no signal" is real data: shown as "No signal · Nothing on the last closed candle"', (tester) async {
      await _pump(tester, AppRoutes.strategyLab, repo: _repo());
      expect(_eyebrow('Current signal'), findsOneWidget);
      expect(find.text('No signal'), findsOneWidget);
      expect(find.text('Nothing on the last closed candle'), findsOneWidget);
    });

    for (final kind in [ApiErrorKind.server, ApiErrorKind.network, ApiErrorKind.notFound]) {
      testWidgets('preview failure ($kind) hides the whole current-signal card; the rest of the lab stays', (tester) async {
        await _pump(tester, AppRoutes.strategyLab, repo: FakeStrategyLabRepository(previewError: ApiException(kind)));
        expect(_eyebrow('Current signal'), findsNothing);
        expect(find.text('No signal'), findsNothing);
        expect(find.byType(PriceChart), findsNothing);
        expect(find.textContaining('Couldn’t load the current signal'), findsNothing);
        expect(find.textContaining('signal needs a connection'), findsNothing);
        expect(find.text('Run backtest'), findsOneWidget);
        expect(_eyebrow('Past backtests'), findsOneWidget);
      });
    }

    testWidgets('invalid params still say "Fix the parameters" (not a failure)', (tester) async {
      await _pump(tester, AppRoutes.strategyLab, repo: _repo());
      await tester.enterText(find.widgetWithText(TextField, 'Fast EMA'), '30');
      await tester.pumpAndSettle();
      expect(_eyebrow('Current signal'), findsOneWidget);
      expect(find.text('Fix the parameters to see the signal and run a test.'), findsOneWidget);
    });
  });
}
