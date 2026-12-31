import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/format/text_direction.dart';
import 'package:trading_app/core/format/unit_text.dart';
import 'package:trading_app/features/trader_report/data/saved_reports_repository.dart';
import 'package:trading_app/features/trader_report/data/trader_reports_database.dart';
import 'package:trading_app/core/database/database_providers.dart';
import 'package:trading_app/features/trader_report/models/trader_report.dart';
import 'package:trading_app/features/trader_report/views/my_trades_screen.dart';
import 'package:trading_app/features/trader_report/views/trader_report_screen.dart';
import 'package:trading_app/features/trader_report/widgets/trader_labels.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_trader_report.dart';
import '../../helpers/test_app.dart';

// MOBILE-TRADER-REPORT: إصلاحات العرض بعد أول تقرير حقيقي من الخادم:
// ترتيب "ماذا لو" (السيناريو قبل "بدلًا من")، إشارة السالب بالـ RTL، سطرا الثقة
// ما بيتناقضوا، أسباب "تعذّر تقييم"، وأرقام لاتينية بالتواريخ.
// كل القيم مخترعة (ولا رقم من تقرير حقيقي).

AppLocalizations _l10n(String code) => AppLocalizations(Locale(code));

const double _actualNet = -250.45;
const double _scenarioNet = -1200.75;

/// تقرير يوم واحد، 40 صفقة، بلا نطاق ثقة، "ماذا لو" بسالب، وعناصر ما انقدرت تتقيّم
Map<String, Object?> _oneDayJson() {
  final json = traderFixture('trader_report');
  final input = Map<String, Object?>.from(json['input_summary']! as Map);
  input['period'] = {'first_deal': '2026-12-23', 'last_deal': '2026-12-23', 'basis': 'deals'};
  json['input_summary'] = input;
  final scores = Map<String, Object?>.from(json['scores']! as Map);
  final rule = Map<String, Object?>.from(scores['rule_score']! as Map)
    ..['trades'] = 40
    ..['confidence'] = 'full';
  final finalScore = Map<String, Object?>.from(scores['final_score']! as Map)
    ..['value'] = 41.5
    ..['grade'] = 'D'
    ..['band'] = {'low': null, 'high': null, 'reason': 'too_few_trading_days'};
  scores['rule_score'] = rule;
  scores['final_score'] = finalScore;
  json['scores'] = scores;
  json['what_if'] = [
    {
      'rule': 'fixed_1pct_risk',
      'advice_key': 'whatif_fixed_1pct_risk',
      'status': 'computed',
      'trades_affected': 40,
      'net_pnl_before': _actualNet,
      'net_pnl_after': _scenarioNet,
      'max_drawdown_before': 0.031,
      'max_drawdown_after': 0.112,
    },
  ];
  json['insufficient_evidence'] = [
    {'source': 'context', 'window': 'all', 'item': 'C01', 'status': 'not_assessable_no_candles', 'needed': <String>[], 'positions': 40},
    {'source': 'context', 'window': 'all', 'item': 'C05', 'status': 'insufficient_evidence', 'needed': ['20 trading days of spreads'], 'positions': 40},
    {'source': 'profile', 'window': 'overall', 'item': 'recovery', 'status': 'insufficient_evidence', 'needed': ['recovery: needs 2 more complete active days']},
    {'source': 'profile', 'window': 'overall', 'item': 'style: hold', 'status': 'insufficient', 'needed': ['needs 5 more cycles']},
    {'source': 'rules', 'window': 'all', 'item': 'S01', 'status': 'insufficient_evidence', 'needed': ['at least one complete day with entries'], 'positions': 1},
  ];
  return json;
}

TraderReport _oneDay() => TraderReport.fromJson(_oneDayJson())!;

/// كل النصوص الظاهرة (Text و Text.rich) بلا علامات العزل
String _visibleText(WidgetTester tester) => [
      for (final t in tester.widgetList<Text>(find.byType(Text))) stripBidiIsolates(t.data ?? t.textSpan?.toPlainText() ?? ''),
    ].join('\n');

Future<String> _pumpReport(WidgetTester tester, TraderReport report, String locale) async {
  final db = TraderReportsDatabase.memory();
  addTearDown(db.close);
  final repo = SavedReportsRepository(db);
  final id = (await repo.save('test-user', report)).id;
  usePhoneSize(tester, height: 8000);
  await tester.pumpWidget(await testScope(
    TestApp(home: TraderReportScreen(reportId: id)),
    locale: locale,
    overrides: [traderReportsDatabaseProvider.overrideWithValue(db)],
  ));
  await tester.pumpAndSettle();
  expect(tester.takeException(), isNull);
  return _visibleText(tester);
}

void main() {
  group('what-if: scenario value before "instead of"', () {
    test('engine fields: net_pnl_after / max_drawdown_after = scenario, *_before = actual', () {
      final w = _oneDay().whatIf.single;
      expect(w.netAfter, _scenarioNet);
      expect(w.netBefore, _actualNet);
      expect(w.drawdownAfter, 0.112);
      expect(w.drawdownBefore, 0.031);
    });

    for (final code in ['ar', 'en']) {
      testWidgets('$code: the line reads "<scenario> instead of <actual>"', (tester) async {
        final l10n = _l10n(code);
        final u = UnitText(l10n);
        final text = await _pumpReport(tester, _oneDay(), code);
        final net = stripBidiIsolates(l10n.trNetChange(after: moneyText(u, _scenarioNet, 'USD', signed: true), before: moneyText(u, _actualNet, 'USD', signed: true)));
        expect(text, contains(net));
        final scenario = stripBidiIsolates(moneyText(u, _scenarioNet, 'USD'));
        final actual = stripBidiIsolates(moneyText(u, _actualNet, 'USD'));
        final insteadOf = code == 'ar' ? 'بدلًا من' : 'instead of';
        expect(net.indexOf(scenario), lessThan(net.indexOf(insteadOf)));
        expect(net.indexOf(actual), greaterThan(net.indexOf(insteadOf)));
        final dd = stripBidiIsolates(l10n.trDrawdownChange(after: shareText(u, 0.112), before: shareText(u, 0.031)));
        expect(text, contains(dd));
        expect(dd.indexOf('11.2%'), lessThan(dd.indexOf(insteadOf)));
        expect(dd.indexOf('3.1%'), greaterThan(dd.indexOf(insteadOf)));
      });
    }
  });

  group('minus sign', () {
    test('Arabic: true minus inside the LTR isolate, then a no-break space and the unit', () {
      final u = UnitText(_l10n('ar'));
      expect(moneyText(u, _actualNet, 'USD'), '$kLri−250.45$kPdi$kNoBreakSpaceدولار');
      expect(moneyText(u, _actualNet, 'USD', signed: true), '$kLri−250.45$kPdi$kNoBreakSpaceدولار');
      expect(moneyText(u, 1200.5, 'USD', signed: true), '$kLri+1,200.5$kPdi$kNoBreakSpaceدولار');
    });

    test('English: true minus, number and unit kept together', () {
      final u = UnitText(_l10n('en'));
      expect(moneyText(u, _actualNet, 'USD'), '−250.45${kNoBreakSpace}USD');
      expect(moneyText(u, _actualNet, 'USD'), isNot(contains('-')));
    });
  });

  group('confidence lines', () {
    for (final code in ['ar', 'en']) {
      testWidgets('$code: no band (too few days) and enough trades never contradict', (tester) async {
        final l10n = _l10n(code);
        final text = await _pumpReport(tester, _oneDay(), code);
        expect(text, contains(stripBidiIsolates(l10n.trNoBandFewDays(UnitText(l10n).iso('$kTraderMinBandDays')))));
        expect(text, contains(l10n.trConfidenceFull));
        // الصياغة القديمة المتناقضة راحت
        for (final old in ['لا يوجد نطاق ثقة', 'ثقة كاملة', 'No confidence band', 'Full confidence']) {
          expect(text, isNot(contains(old)));
        }
      });
    }

    test('band reason other than too few days: generic "could not calculate"', () {
      final l10n = _l10n('ar');
      expect(bandText(l10n, const FinalScore(status: 'scored', value: 50, bandReason: 'too_few_usable_resamples')), l10n.trNoBand);
      expect(l10n.trNoBand, startsWith('تعذّر'));
    });
  });

  group('not-evaluated reasons', () {
    test('engine status / needed → reason', () {
      expect(evidenceGapOf('not_assessable_no_candles', ''), EvidenceGap.prices);
      expect(evidenceGapOf('candles_missing_before_entry', ''), EvidenceGap.prices);
      expect(evidenceGapOf('insufficient_context_grade', 'grade B bars'), EvidenceGap.prices);
      expect(evidenceGapOf('insufficient_evidence', '20 trading days of spreads'), EvidenceGap.days);
      expect(evidenceGapOf('insufficient_evidence', 'recovery: needs 2 more complete active days'), EvidenceGap.days);
      expect(evidenceGapOf('insufficient', 'needs 3 more closed trades'), EvidenceGap.trades);
      expect(evidenceGapOf('not_assessable_no_spread', ''), EvidenceGap.spread);
      expect(evidenceGapOf('unavailable_offset_unresolved', 'a resolved time offset'), EvidenceGap.clock);
      expect(evidenceGapOf('unavailable_no_calendar_coverage', ''), EvidenceGap.calendar);
      expect(evidenceGapOf('not_assessable', 'calendar'), EvidenceGap.calendar);
      expect(evidenceGapOf('insufficient_evidence', 'a stop loss'), EvidenceGap.stop);
      expect(evidenceGapOf('not_assessable_non_usd', ''), EvidenceGap.currency);
      expect(evidenceGapOf('not_assessable_open_position', ''), EvidenceGap.open);
      expect(evidenceGapOf('not_assessable_close_by', ''), EvidenceGap.data);
    });

    test('grouped per source, no duplicates, display order', () {
      final w = _oneDay().warnings;
      expect(w.insufficientEvidence, 5);
      expect(w.gapsBySource['context'], [EvidenceGap.prices, EvidenceGap.days]);
      expect(w.gapsBySource['profile'], [EvidenceGap.days, EvidenceGap.trades]);
      expect(w.gapsBySource['rules'], [EvidenceGap.days]);
    });

    testWidgets('ar: one line per group with its reasons', (tester) async {
      final ar = _l10n('ar');
      final text = await _pumpReport(tester, _oneDay(), 'ar');
      expect(text, contains('تعذّر تقييم 5 من العناصر:'));
      expect(text, contains('سياق السوق: لم تتوفّر بيانات أسعار كافية لهذه الفترة، يلزم عدد أكبر من أيام التداول.'));
      expect(text, contains('نمط التداول: يلزم عدد أكبر من أيام التداول، يلزم عدد أكبر من الصفقات.'));
      expect(text, contains('${ar.trSourceRules}: ${ar.trGapDays}.'));
    });

    testWidgets('en: no reasons in the response → the old summary line', (tester) async {
      final json = _oneDayJson()
        ..['insufficient_evidence'] = [
          {'source': 'rules'},
        ];
      final l10n = _l10n('en');
      final text = await _pumpReport(tester, TraderReport.fromJson(json)!, 'en');
      expect(text, contains(l10n.trInsufficientEvidence('1', l10n.trSourceRules)));
    });
  });

  group('Western digits in dates', () {
    final eastern = RegExp('[\u0660-\u0669\u06F0-\u06F9]');

    testWidgets('ar report: one-day period, Western digits, shown once', (tester) async {
      final text = await _pumpReport(tester, _oneDay(), 'ar');
      final line = text.split('\n').firstWhere((l) => l.startsWith('الفترة:'));
      expect(line, isNot(contains(eastern)));
      expect(line, contains('23'));
      expect(line, isNot(contains('–')));
      expect(text, isNot(contains(eastern)));
    });

    testWidgets('ar report: two-day period, both dates Western', (tester) async {
      final json = _oneDayJson();
      (json['input_summary']! as Map)['period'] = {'first_deal': '2026-12-22', 'last_deal': '2026-12-23'};
      final text = await _pumpReport(tester, TraderReport.fromJson(json)!, 'ar');
      final line = text.split('\n').firstWhere((l) => l.startsWith('الفترة:'));
      expect(line, allOf(contains('22'), contains('23'), contains('–')));
      expect(line, isNot(contains(eastern)));
    });

    testWidgets('ar My trades list: period and "analysed on" in Western digits', (tester) async {
      final db = TraderReportsDatabase.memory();
      addTearDown(db.close);
      await SavedReportsRepository(db, clock: () => DateTime.utc(2026, 12, 24, 9)).save('test-user', _oneDay());
      usePhoneSize(tester, height: 2400);
      await tester.pumpWidget(await testScope(
        const TestApp(home: MyTradesScreen()),
        locale: 'ar',
        overrides: [traderReportsDatabaseProvider.overrideWithValue(db)],
      ));
      await tester.pumpAndSettle();
      final text = _visibleText(tester);
      expect(text, contains('23'));
      expect(text, contains('24'));
      expect(text, isNot(contains(eastern)));
    });
  });
}
