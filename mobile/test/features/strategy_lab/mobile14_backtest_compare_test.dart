// MOBILE-14: compare backtests (selection mode in the lab, compare screen) and export trades
// as CSV. In-memory repository or FakeApiAdapter only; the share sheet is a fake.

import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:syncfusion_flutter_charts/charts.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/strategy_lab/data/strategy_lab_repository.dart';
import 'package:trading_app/features/strategy_lab/data/trades_csv_sharer.dart';
import 'package:trading_app/features/strategy_lab/models/backtest_compare.dart';
import 'package:trading_app/features/strategy_lab/models/strategy_lab_models.dart';
import 'package:trading_app/features/strategy_lab/views/backtest_compare_screen.dart';
import 'package:trading_app/features/strategy_lab/views/strategy_lab_screen.dart';
import 'package:trading_app/features/strategy_lab/widgets/backtest_compare_widgets.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_strategy_lab.dart';
import '../../helpers/test_app.dart';

final _t0 = DateTime.utc(2026, 9, 14, 9);

Map<String, Object?> _run(String id, {String status = 'completed', double ret = 12.3, double dd = -8.1, double win = 38.3, String key = 'ma_crossover', int trades = 47, double? avg}) =>
    backtestJson(
      id: id,
      status: status,
      progress: status == 'completed' ? 100 : 40,
      strategyKey: key,
      headline: status == 'completed'
          ? {'total_return_pct': ret, 'max_drawdown_pct': dd, 'trades': trades, 'win_rate_pct': win}
          : null,
      metrics: status == 'completed'
          ? {
              ...fullMetrics,
              'total_return_pct': ret,
              'max_drawdown_pct': dd,
              'win_rate_pct': win,
              'trades': trades,
              if (avg != null) 'expectancy': avg,
            }
          : null,
      equity: [
        (_t0, 10000.0),
        (_t0.add(const Duration(days: 30)), 10000 * (1 + ret / 200)),
        (_t0.add(const Duration(days: 60)), 10000 * (1 + ret / 100)),
      ],
    );

BacktestRun _parsed(Map<String, Object?> json) => BacktestRun.fromJson(json)!;

FakeStrategyLabRepository _repo(List<Map<String, Object?>> runs) => FakeStrategyLabRepository(
      list: runs,
      runs: {for (final r in runs) r['id']! as String: [r]},
    );

Future<FakeStrategyLabRepository> _pump(
  WidgetTester tester,
  String route, {
  required FakeStrategyLabRepository repo,
  FakeTradesCsvSharer? sharer,
  FakeConnectivitySource? net,
  String locale = 'en',
  String theme = 'light',
  double height = 4200,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    TestApp(initialRoute: route),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      ...aiSetupsOverrides(FakeAiSetupsServer(), real: const {'XAU/USD': kTestGoldId}),
      ...strategyLabOverrides(repo, sharer: sharer),
      if (net != null) connectivityOverride(net),
    ],
  ));
  await tester.pumpAndSettle();
  return repo;
}

ButtonStyleButton _button(WidgetTester tester, String label) => tester.widget<ButtonStyleButton>(
    find.ancestor(of: find.text(label), matching: find.byWidgetPredicate((w) => w is ButtonStyleButton)).last);

Future<void> _enterCompare(WidgetTester tester) async {
  await tester.ensureVisible(find.text('Compare').first);
  await tester.tap(find.text('Compare').first);
  await tester.pumpAndSettle();
}

void main() {
  group('selection rules', () {
    final done = [for (var i = 0; i < 7; i++) _parsed(_run('bt-$i'))];
    final running = _parsed(_run('bt-run', status: 'running'));

    test('only completed are picked; at most 6; tapping again removes; order kept', () {
      var picked = <String>{};
      picked = toggleCompare(picked, running);
      expect(picked, isEmpty);
      for (final r in done) {
        picked = toggleCompare(picked, r);
      }
      expect(picked.length, kCompareMax);
      expect(picked.contains('bt-6'), isFalse, reason: 'a 7th is refused');
      picked = toggleCompare(picked, done[2]);
      expect(picked.toList(), ['bt-0', 'bt-1', 'bt-3', 'bt-4', 'bt-5']);
    });

    test('Compare is enabled for 2–6 only', () {
      expect([for (final n in [0, 1, 2, 6, 7]) canCompare(n)], [false, false, true, true, false]);
    });

    test('best per row: higher wins, drawdown closest to 0 wins, ties all win, equal / one value / trades = none', () {
      expect(bestIndexes([1, 3, 2], higherIsBetter: true), {1});
      expect(bestIndexes([8.1, 3.0, 20], higherIsBetter: false), {1});
      expect(bestIndexes([3, 1, 3], higherIsBetter: true), {0, 2});
      expect(bestIndexes([2, 2], higherIsBetter: true), isEmpty);
      expect(bestIndexes([null, 4], higherIsBetter: true), isEmpty);
      expect(bestIndexes([1, 9], higherIsBetter: null), isEmpty);
      final runs = [_parsed(_run('a', dd: -20)), _parsed(_run('b', dd: -5))];
      expect(bestOf(CompareMetric.maxDrawdown, runs), {1});
      expect(bestOf(CompareMetric.trades, runs), isEmpty);
    });
  });

  group('POST /backtests/compare + GET trades.csv', () {
    test('compare: exact body and path; items in the request order with equity from 100', () async {
      final a = compareItemJson(_run('a', ret: 10));
      final b = compareItemJson(_run('b', ret: -5));
      final adapter = FakeApiAdapter((o) => FakeReply(200, {'items': [b, a]}));
      final repo = ApiStrategyLabRepository(fakeApiClient(adapter));
      final runs = await repo.compare(['b', 'a']);
      final req = adapter.requests.single;
      expect((req.method, req.uri.path.endsWith('/api/v1/backtests/compare')), ('POST', true));
      expect(req.data, {
        'ids': ['b', 'a'],
      });
      expect(runs.map((r) => r.id), ['b', 'a']);
      expect(runs.every((r) => r.status == BacktestStatus.completed), isTrue);
      expect(runs.last.equity.first.value, 100);
      expect(runs.last.equity.last.value, closeTo(110, 1e-9));
      expect(runs.first.metrics!.totalReturnPct, -5);
    });

    test('compare errors keep their status (403, 404, 422, 429 with Retry-After, 503); fewer than 2 items is unreadable',
        () async {
      var reply = const FakeReply(404, {'detail': 'Backtest(s) not found: x'});
      final repo = ApiStrategyLabRepository(fakeApiClient(FakeApiAdapter((_) => reply)));
      Future<ApiException> fails() =>
          repo.compare(['a', 'b']).then<ApiException>((_) => throw StateError('no error'), onError: (Object e) => e as ApiException);
      for (final status in [403, 404, 422, 503]) {
        reply = FakeReply(status, const {'detail': 'x'});
        expect((await fails()).statusCode, status);
      }
      reply = const FakeReply(429, {'detail': 'slow down'}, {'retry-after': '12'});
      expect((await fails()).retryAfter, const Duration(seconds: 12));
      reply = FakeReply(200, {'items': [compareItemJson(_run('a'))]});
      expect((await fails()).kind, ApiErrorKind.server);
    });

    test('trades.csv: GET as bytes with Accept text/csv; the bytes come back unchanged', () async {
      final csv = utf8.encode(kTestTradesCsv);
      final adapter = FakeApiAdapter((o) => const FakeReply(200, kTestTradesCsv, {'content-type': 'text/csv; charset=utf-8'}));
      final repo = ApiStrategyLabRepository(fakeApiClient(adapter));
      final bytes = await repo.tradesCsv('bt-1');
      final req = adapter.requests.single;
      expect(req.uri.path, endsWith('/api/v1/backtests/bt-1/trades.csv'));
      expect(req.responseType, ResponseType.bytes);
      expect(req.headers['Accept'] ?? req.headers['accept'], 'text/csv');
      expect(bytes, csv);
      expect(utf8.decode(bytes), contains('2026-10-01T09:00:00+00:00'));
    });

    test('trades.csv errors: 404 / 403 / 429 / 503 keep their status', () async {
      for (final status in [403, 404, 429, 503]) {
        final repo = ApiStrategyLabRepository(fakeApiClient(FakeApiAdapter((_) => FakeReply(status, const {'detail': 'x'}))));
        final e = await repo.tradesCsv('bt-1').then<ApiException>((_) => throw StateError('no error'), onError: (Object e) => e as ApiException);
        expect(e.statusCode, status);
      }
    });

    test('file name: backtest-<id>-trades.csv, unsafe characters replaced', () {
      expect(tradesCsvFileName('4b1f-9c'), 'backtest-4b1f-9c-trades.csv');
      expect(tradesCsvFileName('a/b c'), 'backtest-a_b_c-trades.csv');
    });
  });

  group('lab: Compare mode', () {
    testWidgets('Compare → checkboxes; running ones disabled; bar "N of 6"; Compare enabled at 2; Cancel leaves',
        (tester) async {
      final repo = await _pump(
        tester,
        AppRoutes.strategyLab,
        repo: _repo([_run('bt-1'), _run('bt-2', ret: -3, key: 'rsi_reversal'), _run('bt-3', status: 'running')]),
      );
      expect(find.byType(Checkbox), findsNothing);
      await _enterCompare(tester);
      expect(repo.listLimits.last, kCompareCandidatesShown, reason: 'a longer list in compare mode');
      expect(find.byType(Checkbox), findsNWidgets(3));
      expect(find.text('0 of 6 selected'), findsOneWidget);
      expect(find.text('Choose 2 to 6 completed backtests.'), findsOneWidget);
      expect(find.text('Only completed backtests can be compared'), findsOneWidget);
      expect(_button(tester, 'Compare').enabled, isFalse);

      // the running one cannot be picked
      final runningBox = find.descendant(of: find.byType(PastBacktestRow).at(2), matching: find.byType(Checkbox));
      expect(tester.widget<Checkbox>(runningBox).onChanged, isNull);

      await tester.tap(find.byType(PastBacktestRow).at(0));
      await tester.pump();
      expect(find.text('1 of 6 selected'), findsOneWidget);
      expect(_button(tester, 'Compare').enabled, isFalse);
      await tester.tap(find.byType(PastBacktestRow).at(1));
      await tester.pump();
      expect(find.text('2 of 6 selected'), findsOneWidget);
      expect(_button(tester, 'Compare').enabled, isTrue);

      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();
      expect(find.byType(Checkbox), findsNothing);
      expect(find.text('2 of 6 selected'), findsNothing);
      expect(repo.calls.where((c) => c == 'compare'), isEmpty);
    });

    testWidgets('a 7th completed cannot be picked once 6 are chosen', (tester) async {
      await _pump(tester, AppRoutes.strategyLab, repo: _repo([for (var i = 0; i < 7; i++) _run('bt-$i', ret: i.toDouble())]));
      await _enterCompare(tester);
      for (var i = 0; i < 6; i++) {
        await tester.ensureVisible(find.byType(PastBacktestRow).at(i));
        await tester.tap(find.byType(PastBacktestRow).at(i));
        await tester.pump();
      }
      expect(find.text('6 of 6 selected'), findsOneWidget);
      final seventh = find.descendant(of: find.byType(PastBacktestRow).at(6), matching: find.byType(Checkbox));
      expect(tester.widget<Checkbox>(seventh).onChanged, isNull);
      expect(_button(tester, 'Compare').enabled, isTrue);
    });

    testWidgets('Compare opens «Compare backtests» with both, in the order picked; back keeps the mode', (tester) async {
      final repo = await _pump(
        tester,
        AppRoutes.strategyLab,
        repo: _repo([_run('bt-1', ret: 4), _run('bt-2', ret: 9, key: 'rsi_reversal')]),
      );
      await _enterCompare(tester);
      await tester.tap(find.byType(PastBacktestRow).at(1));
      await tester.tap(find.byType(PastBacktestRow).at(0));
      await tester.pump();
      await tester.tap(find.text('Compare').last);
      await tester.pumpAndSettle();
      expect(find.byType(BacktestCompareScreen), findsOneWidget);
      expect(repo.compared.single, ['bt-2', 'bt-1']);
      expect(find.text('Compare backtests'), findsOneWidget);
      await tester.pageBack();
      await tester.pumpAndSettle();
      expect(find.text('2 of 6 selected'), findsOneWidget);
    });

    testWidgets('the system back in compare mode leaves the mode, not the lab', (tester) async {
      await _pump(tester, AppRoutes.strategyLab, repo: _repo([_run('bt-1'), _run('bt-2')]));
      await _enterCompare(tester);
      final navigator = tester.state<NavigatorState>(find.byType(Navigator).last);
      await navigator.maybePop();
      await tester.pumpAndSettle();
      expect(find.byType(StrategyLabScreen), findsOneWidget);
      expect(find.byType(Checkbox), findsNothing);
    });

    testWidgets('offline: no Compare action', (tester) async {
      final net = FakeConnectivitySource();
      await _pump(tester, AppRoutes.strategyLab, repo: _repo([_run('bt-1'), _run('bt-2')]), net: net);
      expect(find.text('Compare'), findsOneWidget);
      net.emit(NetworkStatus.offline);
      await tester.pump();
      await tester.pump();
      expect(find.text('Compare'), findsNothing);
    });
  });

  group('Compare screen', () {
    String route(List<String> ids) => AppRoutes.backtestCompareOf(ids);

    testWidgets('chart with one line per backtest + legend; table with the best value marked (icon + bold)', (tester) async {
      await _pump(
        tester,
        route(['bt-1', 'bt-2']),
        repo: _repo([_run('bt-1', ret: 4, dd: -20, win: 50), _run('bt-2', ret: 9, dd: -5, win: 40, key: 'rsi_reversal')]),
      );
      expect(find.byType(CompareEquityChart), findsOneWidget);
      expect(find.byType(CompareSwatch), findsNWidgets(4), reason: 'legend + column headers');
      expect(find.text('+9.0%'), findsOneWidget);
      expect(find.text('+4.0%'), findsOneWidget);
      // best: return bt-2, drawdown bt-2, win rate bt-1, (trades: none)
      expect(find.byIcon(Icons.star_rounded), findsNWidgets(3));
      expect(find.bySemanticsLabel(RegExp(r'^Total return, .*: \+9\.0%, best in this row$')), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp(r'^Total return, .*: \+4\.0%$')), findsOneWidget);
      final bold = tester.widget<Text>(find.text('+9.0%'));
      expect(bold.style!.fontWeight, FontWeight.w700);
      expect(find.text('Settings'), findsOneWidget);
      expect(find.text('Period'), findsOneWidget);
    });

    for (final (status, message, retry) in [
      (422, 'One of these backtests is not completed yet. Please choose completed ones only.', false),
      (404, 'One of these backtests is no longer available.', false),
      (403, 'One of these backtests is no longer available.', false),
      (503, 'Backtests are not available on the server right now.', true),
      (500, 'The comparison could not be loaded.', true),
    ]) {
      testWidgets('$status: a calm message${retry ? ' with Try again' : ''}', (tester) async {
        final repo = _repo([_run('bt-1'), _run('bt-2')])..compareError = ApiException(ApiErrorKind.server, statusCode: status);
        await _pump(tester, route(['bt-1', 'bt-2']), repo: repo);
        expect(find.text(message), findsOneWidget);
        expect(find.text('Try again'), retry ? findsOneWidget : findsNothing);
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('429: the wait is shown; Try again re-asks', (tester) async {
      final repo = _repo([_run('bt-1'), _run('bt-2')])
        ..compareError = const ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(seconds: 30));
      await _pump(tester, route(['bt-1', 'bt-2']), repo: repo);
      expect(find.textContaining('30'), findsWidgets);
      repo.compareError = null;
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(find.byType(CompareMetricsTable), findsOneWidget);
    });

    testWidgets('connection lost: the calm offline state with Try again (no red error)', (tester) async {
      final repo = _repo([_run('bt-1'), _run('bt-2')])..compareError = const ApiException(ApiErrorKind.network);
      await _pump(tester, route(['bt-1', 'bt-2']), repo: repo);
      expect(find.byIcon(Icons.cloud_off_rounded), findsOneWidget);
      repo.compareError = null;
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(find.byType(CompareMetricsTable), findsOneWidget);
    });

    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('text scale 2.0 ($locale, $theme): chart, legend, table fit; long names ellipsize; RTL', (tester) async {
          useLargeText(tester);
          await _pump(
            tester,
            route(['bt-1', 'bt-2', 'bt-3', 'bt-4', 'bt-5', 'bt-6']),
            repo: _repo([for (var i = 1; i <= 6; i++) _run('bt-$i', ret: i * 1.5, key: i.isEven ? 'rsi_reversal' : 'ma_crossover')]),
            locale: locale,
            theme: theme,
            height: 3200,
          );
          expect(tester.takeException(), isNull);
          expect(find.byType(CompareSwatch), findsNWidgets(12));
          await tester.drag(find.byType(SingleChildScrollView).last, const Offset(-600, 0));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);
          if (locale == 'ar') {
            expect(find.text('مقارنة الاختبارات'), findsOneWidget);
            expect(Directionality.of(tester.element(find.byType(CompareMetricsTable))), TextDirection.rtl);
          }
        });
      }
    }
  });

  group('phone-test fixes', () {
    String route(List<String> ids) => AppRoutes.backtestCompareOf(ids);
    final table = find.byType(CompareMetricsTable);
    Finder inTable(Finder f) => find.descendant(of: table, matching: f);

    test('0 trades: no best in any row, even where 0% would win', () {
      final runs = [
        _parsed(_run('bt-0', ret: 0, dd: 0, win: 0, trades: 0)),
        _parsed(_run('bt-1', ret: -5, dd: -9)),
        _parsed(_run('bt-2', ret: -2, dd: -4)),
      ];
      expect(hasNoTrades(runs[0]), isTrue);
      expect(hasNoTrades(runs[1]), isFalse);
      for (final metric in CompareMetric.values) {
        expect(bestOf(metric, runs).contains(0), isFalse, reason: '$metric');
        if (metric != CompareMetric.trades) expect(metric.of(runs[0]), isNull, reason: '$metric');
      }
      expect(bestOf(CompareMetric.totalReturn, runs), {2});
      expect(bestOf(CompareMetric.maxDrawdown, runs), {2});
      // two runs where one has no trades → only one value → no ★ at all
      expect(bestOf(CompareMetric.totalReturn, runs.sublist(0, 2)), isEmpty);
    });

    for (final locale in ['en', 'ar']) {
      testWidgets('0 trades ($locale): «No trades» under the name, «—» values, never ★ in that column', (tester) async {
        await _pump(
          tester,
          route(['bt-0', 'bt-1', 'bt-2']),
          repo: _repo([
            _run('bt-0', ret: 0, dd: 0, win: 0, trades: 0),
            _run('bt-1', ret: -5, dd: -9),
            _run('bt-2', ret: -2, dd: -4)
          ]),
          locale: locale,
        );
        final noTrades = inTable(find.text(locale == 'ar' ? 'لا توجد صفقات' : 'No trades'));
        expect(noTrades, findsOneWidget);
        final column = tester.getRect(find.ancestor(of: noTrades, matching: find.byType(SizedBox)).first);
        bool inColumn(Rect r) => r.center.dx > column.left && r.center.dx < column.right;
        final stars = inTable(find.byIcon(Icons.star_rounded));
        expect(stars, findsWidgets);
        for (final e in stars.evaluate()) {
          expect(inColumn(tester.getRect(find.byWidget(e.widget))), isFalse, reason: 'no ★ for a run without trades');
        }
        final dashes =
            inTable(find.text('—')).evaluate().where((e) => inColumn(tester.getRect(find.byWidget(e.widget))));
        expect(dashes.length, greaterThanOrEqualTo(3), reason: 'return, drawdown, win rate… shown as —');
        expect(tester.takeException(), isNull);
      });
    }

    for (final (locale, dir) in [('en', -1.0), ('ar', 1.0)]) {
      testWidgets('labels stay pinned while all rows scroll together ($locale)', (tester) async {
        await _pump(
          tester,
          route(['bt-1', 'bt-2', 'bt-3', 'bt-4', 'bt-5', 'bt-6']),
          repo: _repo([for (var i = 1; i <= 6; i++) _run('bt-$i', ret: i * 1.5)]),
          locale: locale,
        );
        final label = inTable(find.text(locale == 'ar' ? 'العائد الكلي' : 'Total return'));
        final trades = inTable(find.text(locale == 'ar' ? 'الصفقات' : 'Trades'));
        final swatch = inTable(find.byType(CompareSwatch)).first;
        final count = inTable(find.text('47')).first;
        final label0 = tester.getRect(label), trades0 = tester.getRect(trades);
        final swatch0 = tester.getRect(swatch), count0 = tester.getRect(count);

        await tester.drag(swatch, Offset(dir * 300, 0));
        await tester.pumpAndSettle();

        expect(tester.getRect(label), label0, reason: 'row label pinned');
        expect(tester.getRect(trades), trades0, reason: 'row label pinned');
        final moved = tester.getRect(swatch).left - swatch0.left;
        expect(moved * dir, greaterThan(100), reason: 'values scrolled');
        expect(tester.getRect(count).left - count0.left, moreOrLessEquals(moved, epsilon: 0.5),
            reason: 'every row follows the one dragged');
        // the values never slide under the pinned labels
        final labels = tester.getRect(find.ancestor(of: label, matching: find.byType(SizedBox)).first);
        final visibleSwatch = tester.getRect(inTable(find.byType(CompareSwatch)).last);
        expect(dir < 0 ? visibleSwatch.left >= labels.right : visibleSwatch.right <= labels.left, isTrue);
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('true minus «−» everywhere on the screen, never an ASCII "-" before a digit', (tester) async {
      await _pump(
        tester,
        route(['bt-1', 'bt-2']),
        repo: _repo([_run('bt-1', ret: -5.2, dd: -8.1, avg: -3.4), _run('bt-2', ret: -12.75, dd: -20)]),
      );
      final shown = [
        for (final e in find.byType(RichText).evaluate()) (e.widget as RichText).text.toPlainText(),
        for (final e in find.byType(Semantics).evaluate()) (e.widget as Semantics).properties.label ?? '',
      ];
      final ascii = RegExp(r'-\s?\d');
      expect(shown.where(ascii.hasMatch), isEmpty);
      expect(shown.any((t) => t.contains('−5.2')), isTrue);
      expect(shown.any((t) => t.contains('−8.1')), isTrue);
      expect(compareNumber(-1234.5), '−1,234.5');
      expect(compareNumber(-0.25, decimals: 2), '−0.25');
    });

    test('x-axis step: the labels (with the gap) always fit the width', () {
      for (final span in [1, 7, 30, 60, 120, 365, 900]) {
        for (final width in [120.0, 220.0, 330.0, 600.0]) {
          for (final labelWidth in [30.0, 45.0, 90.0, 140.0]) {
            final step = compareAxisStepDays(spanDays: span, width: width, labelWidth: labelWidth)!;
            expect(step, inInclusiveRange(1, span));
            final labels = span ~/ step + 1;
            // ≥ 2 labels (start/end) only when they fit; otherwise the end one is hidden by the chart
            if (labels > 2) {
              expect(labels * labelWidth + (labels - 1) * kCompareAxisLabelGap, lessThanOrEqualTo(width + 0.001),
                  reason: 'span $span, width $width, label $labelWidth');
            }
          }
        }
      }
      expect(compareAxisStepDays(spanDays: 0, width: 300, labelWidth: 40), isNull);
    });

    for (final locale in ['en', 'ar']) {
      testWidgets('x-axis ($locale): text scale 2.0 gets a wider step than 1.0, labels never overlap', (tester) async {
        // a wider screen (landscape) so more than the two end dates fit at 1.0
        Future<DateTimeAxis> axisAt(double scale) async {
          if (scale != 1) useLargeText(tester, scale: scale);
          await _pump(tester, route(['bt-1', 'bt-2']),
              repo: _repo([_run('bt-1'), _run('bt-2', ret: -4)]), locale: locale);
          tester.view.physicalSize = const Size(900, 4200);
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);
          return tester.widget<DateTimeAxis>(find.byKey(const ValueKey('compare-x-axis')));
        }

        final normal = await axisAt(1);
        expect(normal.interval, isNotNull);
        expect(normal.interval, lessThan(60), reason: 'more than start/end at 1.0 on a wide screen');
        expect(normal.labelIntersectAction, AxisLabelIntersectAction.hide);
        final large = await axisAt(2);
        expect(large.interval, greaterThan(normal.interval!));
        // phone width at 2.0: only as many dates as fit (here start and end)
        tester.view.physicalSize = const Size(375, 4200);
        await tester.pumpAndSettle();
        expect(tester.widget<DateTimeAxis>(find.byKey(const ValueKey('compare-x-axis'))).interval, 60);
        expect(tester.takeException(), isNull);
      });
    }
  });

  group('result screen: Export trades (CSV)', () {
    testWidgets('downloads the bytes and shares them as backtest-<id>-trades.csv, unchanged', (tester) async {
      final sharer = FakeTradesCsvSharer();
      final repo = await _pump(tester, AppRoutes.backtestResult('bt-1'), repo: _repo([_run('bt-1')]), sharer: sharer);
      await tester.ensureVisible(find.text('Export trades (CSV)'));
      await tester.tap(find.text('Export trades (CSV)'));
      await tester.pumpAndSettle();
      expect(repo.calls, contains('csv:bt-1'));
      expect(sharer.shared.single.fileName, 'backtest-bt-1-trades.csv');
      expect(utf8.decode(sharer.shared.single.bytes), kTestTradesCsv);
    });

    testWidgets('not shown while a backtest is still running', (tester) async {
      await _pump(tester, AppRoutes.backtestResult('bt-1'), repo: _repo([_run('bt-1', status: 'running')]));
      expect(find.text('Export trades (CSV)'), findsNothing);
    });

    for (final (error, message) in [
      (const ApiException(ApiErrorKind.notFound, statusCode: 404), 'This backtest is no longer available.'),
      (const ApiException(ApiErrorKind.forbidden, statusCode: 403), 'This backtest is no longer available.'),
      (const ApiException(ApiErrorKind.server, statusCode: 503), 'Backtests are not available on the server right now.'),
      (const ApiException(ApiErrorKind.server, statusCode: 500), 'The trades could not be exported. Please try again.'),
      (const ApiException(ApiErrorKind.network), 'Connect to the internet to export the trades.'),
    ]) {
      testWidgets('${error.statusCode ?? 'offline'}: a calm snackbar, nothing shared', (tester) async {
        final sharer = FakeTradesCsvSharer();
        final repo = _repo([_run('bt-1')])..csvError = error;
        await _pump(tester, AppRoutes.backtestResult('bt-1'), repo: repo, sharer: sharer);
        await tester.ensureVisible(find.text('Export trades (CSV)'));
        await tester.tap(find.text('Export trades (CSV)'));
        await tester.pumpAndSettle();
        expect(find.text(message), findsOneWidget);
        expect(sharer.shared, isEmpty);
      });
    }

    testWidgets('429: the wait in the message', (tester) async {
      final repo = _repo([_run('bt-1')])
        ..csvError = const ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(seconds: 45));
      await _pump(tester, AppRoutes.backtestResult('bt-1'), repo: repo);
      await tester.ensureVisible(find.text('Export trades (CSV)'));
      await tester.tap(find.text('Export trades (CSV)'));
      await tester.pumpAndSettle();
      expect(find.textContaining('45'), findsWidgets);
    });

    testWidgets('offline: the offline line and no request', (tester) async {
      final net = FakeConnectivitySource();
      final repo = await _pump(tester, AppRoutes.backtestResult('bt-1'), repo: _repo([_run('bt-1')]), net: net);
      net.emit(NetworkStatus.offline);
      await tester.pump();
      await tester.pump();
      await tester.ensureVisible(find.text('Export trades (CSV)'));
      await tester.tap(find.text('Export trades (CSV)'));
      await tester.pumpAndSettle();
      expect(find.text('Connect to the internet to export the trades.'), findsOneWidget);
      expect(repo.calls.where((c) => c.startsWith('csv:')), isEmpty);
    });
  });
}
