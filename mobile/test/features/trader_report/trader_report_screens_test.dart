import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/debug_tools.dart';
import 'package:trading_app/core/widgets/app_button.dart';
import 'package:trading_app/features/coach/data/coach_repository.dart';
import 'package:trading_app/features/signals/views/signals_screen.dart';
import 'package:trading_app/features/trader_report/data/report_file.dart';
import 'package:trading_app/features/trader_report/data/saved_reports_repository.dart';
import 'package:trading_app/features/trader_report/data/trader_report_repository.dart';
import 'package:trading_app/features/trader_report/data/trader_reports_database.dart';
import 'package:trading_app/core/database/database_providers.dart';
import 'package:trading_app/features/trader_report/models/trader_report.dart';
import 'package:trading_app/features/trader_report/models/trader_report_failure.dart';
import 'package:trading_app/features/trader_report/views/my_trades_screen.dart';
import 'package:trading_app/features/trader_report/views/trader_report_screen.dart';
import 'package:trading_app/features/trader_report/widgets/trader_labels.dart';
import 'package:trading_app/features/trader_report/widgets/trader_report_link.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_coach.dart';
import '../../helpers/test_app.dart';

// MOBILE-TRADER-REPORT: الكرت بـ Signals، "صفقاتي"، الرفع والتحليل، التقرير،
// الأخطاء - بالفاتح والغامق، بالعربي (RTL)، وبخط ×2

AppLocalizations _l10n(String code) => AppLocalizations(Locale(code));

Map<String, Object?> _asset(String name) => jsonDecode(File('assets/mock/$name').readAsStringSync()) as Map<String, Object?>;

final _html = Uint8List.fromList(utf8.encode('<html><body>r</body></html>'));

/// picker وهمي: بيرجّع [upload] أو بيرمي [problem]
final class _FakePicker implements ReportFilePicker {
  _FakePicker({this.upload, this.problem});

  ReportUpload? upload;
  ReportFileProblem? problem;
  int calls = 0;

  @override
  Future<ReportUpload?> pick() async {
    calls++;
    if (problem case final p?) throw ReportFileException(p);
    return upload;
  }
}

/// خادم تحليل وهمي: [gate] بيمسك الجواب لحد ما الاختبار يقرّر
final class _FakeAnalysis implements TraderReportRepository {
  _FakeAnalysis({this.report, this.failure});

  TraderReport? report;
  TraderReportFailure? failure;
  Completer<void>? gate;
  int calls = 0;
  bool cancelled = false;

  @override
  Future<TraderReport> evaluate(Uint8List bytes, String fileName, CancelToken cancelToken, {void Function()? onUploaded}) async {
    calls++;
    onUploaded?.call();
    if (gate case final g?) {
      await Future.any<Object?>([g.future, cancelToken.whenCancel]);
      if (cancelToken.isCancelled) {
        cancelled = true;
        throw const TraderReportFailure(TraderFailureKind.cancelled);
      }
    }
    if (failure case final f?) throw f;
    return report!;
  }
}

TraderReport _scored() => TraderReport.fromJson(_asset('trader_report.json'))!;
TraderReport _withheld() => TraderReport.fromJson(_asset('trader_report_withheld.json'))!;

TraderReport _unclearOod() {
  final json = _asset('trader_report.json');
  json['trader_type'] = {
    ...(json['trader_type']! as Map<String, Object?>),
    'label': 'Mixed / unclear profile',
    'unclear': true,
    'unclear_reasons': ['out_of_distribution'],
  };
  return TraderReport.fromJson(json)!;
}

/// قاعدة بالذاكرة (نفسها للاختبار وللشاشة) + مستودع للتحضير
({TraderReportsDatabase db, SavedReportsRepository repo}) _store() {
  final db = TraderReportsDatabase.memory();
  addTearDown(db.close);
  var t = DateTime.utc(2026, 12, 1, 9);
  return (
    db: db,
    repo: SavedReportsRepository(db, clock: () => t = t.add(const Duration(hours: 1))),
  );
}

Future<void> _pump(
  WidgetTester tester,
  Widget home, {
  String locale = 'en',
  String theme = 'light',
  double height = 2400,
  TraderReportsDatabase? db,
  _FakePicker? picker,
  _FakeAnalysis? analysis,
  List<Override> overrides = const [],
}) async {
  await tester.pumpWidget(const SizedBox());
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    TestApp(home: home),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      if (db != null) traderReportsDatabaseProvider.overrideWithValue(db),
      reportFilePickerProvider.overrideWithValue(picker ?? _FakePicker()),
      traderReportRepositoryProvider.overrideWithValue(analysis ?? _FakeAnalysis(report: _scored())),
      ...overrides,
    ],
  ));
  await tester.pumpAndSettle();
}

/// يمرّر القائمة لآخرها خطوة خطوة (كل شي بينبني) ويتأكد ما في استثناء
Future<void> _scrollThrough(WidgetTester tester) async {
  final pos = tester.state<ScrollableState>(find.byType(Scrollable).first).position;
  while (pos.pixels < pos.maxScrollExtent) {
    pos.jumpTo((pos.pixels + 200).clamp(0, pos.maxScrollExtent));
    await tester.pump();
    expect(tester.takeException(), isNull);
  }
  pos.jumpTo(0);
  await tester.pumpAndSettle();
}

/// زر "تحليل" بورقة التأكيد (ممكن يكون تحت بالخط الكبير)
Future<void> _tapAnalyse(WidgetTester tester, AppLocalizations l10n) async {
  final button = find.widgetWithText(AppButton, l10n.trAnalyse);
  await tester.ensureVisible(button);
  await tester.pumpAndSettle();
  await tester.tap(button);
}

void main() {
  group('entry card on Signals', () {
    testWidgets('shown in debug, above the coach card, opens My trades', (tester) async {
      await _pump(
        tester,
        const SignalsScreen(),
        overrides: [
          coachRepositoryProvider.overrideWithValue(FakeCoachServer(scenarioList: [coachScenario({})]))
        ],
      );
      expect(find.byType(TraderReportLink), findsOneWidget);
      expect(find.byType(CoachLink), findsOneWidget);
      expect(tester.getTopLeft(find.byType(TraderReportLink)).dy, lessThan(tester.getTopLeft(find.byType(CoachLink)).dy));
      // نفس عرض كرت المدرّب
      expect(tester.getSize(find.byType(TraderReportLink)).width, tester.getSize(find.byType(CoachLink)).width);
      await tester.tap(find.byType(TraderReportLink));
      await tester.pumpAndSettle();
      expect(find.byType(MyTradesScreen), findsOneWidget);
    });

    testWidgets('hidden in release without the flag', (tester) async {
      await _pump(tester, const SignalsScreen(), overrides: [debugToolsEnabledProvider.overrideWithValue(false)]);
      expect(find.byType(TraderReportLink), findsNothing, reason: 'TRADER_REPORT_ENABLED is ${kTraderReportFlag ? 'on' : 'off'}');
    }, skip: kTraderReportFlag);
  });

  group('My trades', () {
    testWidgets('empty state, help sheet', (tester) async {
      final l10n = _l10n('en');
      await _pump(tester, const MyTradesScreen());
      expect(find.text(l10n.trEmptyTitle), findsOneWidget);
      expect(find.text(l10n.trNewAnalysis), findsOneWidget);
      await tester.tap(find.byTooltip(l10n.trHowToExport));
      await tester.pumpAndSettle();
      expect(find.text(l10n.trHelpTitle), findsOneWidget);
      expect(find.text(l10n.trHelpDesktop1), findsOneWidget);
    });

    testWidgets('list newest first; swipe deletes; Undo restores', (tester) async {
      final l10n = _l10n('en');
      final s = _store();
      await s.repo.save('test-user', _scored());
      await s.repo.save('test-user', _withheld());
      await _pump(tester, const MyTradesScreen(), db: s.db);
      final withheldRow = find.text(l10n.trWithheld);
      expect(withheldRow, findsOneWidget);
      final scoredRow = find.text(summaryScoreText(l10n, score: 68.8, grade: 'B', withheld: false));
      expect(scoredRow, findsOneWidget);
      // الأحدث (المحجوبة) أول
      expect(tester.getTopLeft(withheldRow).dy, lessThan(tester.getTopLeft(scoredRow).dy));

      await tester.drag(find.byType(Dismissible).first, const Offset(-600, 0));
      await tester.pumpAndSettle();
      expect(find.text(l10n.trWithheld), findsNothing);
      expect(await s.repo.list('test-user'), hasLength(1));
      expect(find.text(l10n.trDeleted), findsOneWidget);
      await tester.tap(find.text(l10n.undo));
      await tester.pumpAndSettle();
      expect(find.text(l10n.trWithheld), findsOneWidget);
      expect(await s.repo.list('test-user'), hasLength(2));
    });

    testWidgets('a wrong file never reaches the server', (tester) async {
      final l10n = _l10n('en');
      final analysis = _FakeAnalysis(report: _scored());
      await _pump(tester, const MyTradesScreen(), picker: _FakePicker(problem: ReportFileProblem.wrongType), analysis: analysis);
      await tester.tap(find.text(l10n.trNewAnalysis));
      await tester.pumpAndSettle();
      expect(find.text(l10n.trFileWrongType), findsOneWidget);
      expect(analysis.calls, 0);
    });

    testWidgets('pick → confirm → analyse → report saved and shown', (tester) async {
      final l10n = _l10n('en');
      final s = _store();
      final analysis = _FakeAnalysis(report: _scored())..gate = Completer<void>();
      await _pump(
        tester,
        const MyTradesScreen(),
        db: s.db,
        picker: _FakePicker(upload: ReportUpload(bytes: _html, fileName: 'History.html')),
        analysis: analysis,
      );
      await tester.tap(find.text(l10n.trNewAnalysis));
      await tester.pumpAndSettle();
      expect(find.text(l10n.trConfirmTitle), findsOneWidget);
      expect(find.text(l10n.trConfirmNotStored), findsOneWidget);
      expect(find.textContaining('History.html'), findsWidgets);
      await _tapAnalyse(tester, l10n);
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 400));
      expect(find.text(l10n.trAnalysingTitle), findsOneWidget);
      expect(find.text(l10n.trStepAnalysing), findsWidgets);
      expect(find.text(l10n.cancel), findsOneWidget);
      analysis.gate!.complete();
      await tester.pumpAndSettle();
      expect(find.byType(TraderReportScreen), findsOneWidget);
      expect(find.text(l10n.trSavedNotice), findsOneWidget);
      expect(find.text(l10n.trFinalScore), findsOneWidget);
      expect(await s.repo.list('test-user'), hasLength(1));
    });

    testWidgets('Cancel stops the analysis and saves nothing', (tester) async {
      final l10n = _l10n('en');
      final s = _store();
      final analysis = _FakeAnalysis(report: _scored())..gate = Completer<void>();
      await _pump(
        tester,
        const MyTradesScreen(),
        db: s.db,
        picker: _FakePicker(upload: ReportUpload(bytes: _html, fileName: 'a.html')),
        analysis: analysis,
      );
      await tester.tap(find.text(l10n.trNewAnalysis));
      await tester.pumpAndSettle();
      await _tapAnalyse(tester, l10n);
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 400));
      await tester.tap(find.text(l10n.cancel));
      await tester.pumpAndSettle();
      expect(analysis.cancelled, isTrue);
      expect(find.byType(MyTradesScreen), findsOneWidget);
      expect(await s.repo.list('test-user'), isEmpty);
    });

    for (final (failure, title, retry) in [
      (const TraderReportFailure(TraderFailureKind.unsupportedFile), 'trErrFileTitle', false),
      (const TraderReportFailure(TraderFailureKind.busy, retryAfter: Duration(seconds: 30)), 'trErrBusyTitle', true),
      (const TraderReportFailure(TraderFailureKind.offline), 'trErrOfflineTitle', true),
      (const TraderReportFailure(TraderFailureKind.notConfigured), 'trErrUnavailableTitle', false),
    ]) {
      testWidgets('error ${failure.kind.name}: message and the right actions', (tester) async {
        final l10n = _l10n('en');
        final analysis = _FakeAnalysis(failure: failure);
        await _pump(
          tester,
          const MyTradesScreen(),
          picker: _FakePicker(upload: ReportUpload(bytes: _html, fileName: 'a.html')),
          analysis: analysis,
        );
        await tester.tap(find.text(l10n.trNewAnalysis));
        await tester.pumpAndSettle();
        await _tapAnalyse(tester, l10n);
        await tester.pumpAndSettle();
        expect(find.text(l10n.engineText(title)!), findsOneWidget);
        expect(find.text(l10n.tryAgain), retry ? findsOneWidget : findsNothing);
        expect(find.text(l10n.trBackToList), findsOneWidget);
        if (retry) {
          analysis.failure = null;
          analysis.report = _scored();
          await tester.tap(find.text(l10n.tryAgain));
          await tester.pumpAndSettle();
          expect(analysis.calls, 2);
          expect(find.byType(TraderReportScreen), findsOneWidget);
        }
      });
    }
  });

  group('report screen', () {
    Future<String> saved(SavedReportsRepository repo, TraderReport r) async => (await repo.save('test-user', r)).id;

    testWidgets('scored: score, grade, band, type, weak points, what-if, notice', (tester) async {
      final l10n = _l10n('en');
      final s = _store();
      final id = await saved(s.repo, _scored());
      await _pump(tester, TraderReportScreen(reportId: id), db: s.db, height: 6000);
      expect(find.text(l10n.trFinalScore), findsOneWidget);
      expect(find.text(l10n.trGrade('B')), findsWidgets);
      expect(find.text(l10n.trTypeTitle), findsOneWidget);
      expect(find.text(l10n.engineText('tr.type.disciplined')!), findsWidgets);
      expect(find.text(l10n.trWeakTitle), findsOneWidget);
      expect(find.text(l10n.trWhatIfTitle), findsOneWidget);
      expect(find.text(l10n.trWithheldTitle), findsNothing);
      // الأنماط الثمانية مخفية لحد الضغط
      expect(find.text(l10n.engineText('tr.type.martingale')!), findsNothing);
      await tester.tap(find.text(l10n.trShowTypes));
      await tester.pumpAndSettle();
      expect(find.text(l10n.engineText('tr.type.martingale')!), findsOneWidget);
    });

    testWidgets('withheld: rule score, withheld note, no final score', (tester) async {
      final l10n = _l10n('en');
      final s = _store();
      final id = await saved(s.repo, _withheld());
      await _pump(tester, TraderReportScreen(reportId: id), db: s.db, height: 6000);
      expect(find.text(l10n.trWithheldTitle), findsOneWidget);
      expect(find.text(l10n.trRuleScore), findsOneWidget);
      expect(find.text(l10n.trWithheld), findsWidgets);
      expect(find.text(l10n.trUnclear), findsWidgets);
      expect(find.text(l10n.trUnclearLow), findsOneWidget);
      expect(find.text(l10n.trWeakNone), findsOneWidget);
    });

    testWidgets('unclear (out of distribution)', (tester) async {
      final l10n = _l10n('en');
      final s = _store();
      final id = await saved(s.repo, _unclearOod());
      await _pump(tester, TraderReportScreen(reportId: id), db: s.db, height: 6000);
      expect(find.text(l10n.trUnclear), findsWidgets);
      expect(find.text(l10n.trUnclearOod), findsOneWidget);
    });

    // الرصيد: status = mismatch + رمز balance_mismatch = نفس الملاحظة، سطر واحد بس
    for (final withCode in [true, false]) {
      testWidgets('balance mismatch shows once on About the data (issue code $withCode)', (tester) async {
        final l10n = _l10n('en');
        final json = _asset('trader_report.json');
        final quality = json['data_quality']! as Map<String, Object?>;
        quality['balance_chain'] = {'status': 'mismatch', 'ok': false};
        if (withCode) {
          quality['issues'] = [
            ...(quality['issues']! as List),
            {'code': 'balance_mismatch', 'severity': 'warning', 'section': 'deals', 'row': 3, 'message': 'synthetic'},
            {'code': 'balance_mismatch', 'severity': 'warning', 'section': 'deals', 'row': 9, 'message': 'synthetic'},
          ];
        }
        final s = _store();
        final id = await saved(s.repo, TraderReport.fromJson(json)!);
        await _pump(tester, TraderReportScreen(reportId: id), db: s.db, height: 6000);
        expect(l10n.trBalanceMismatch, l10n.engineText('tr.issue.balance_mismatch'));
        expect(find.text(l10n.trBalanceMismatch), findsOneWidget);
        expect(find.text(l10n.engineText('tr.issue.contract_size_disagreement')!), findsOneWidget);
      });
    }

    testWidgets('a deleted report: not found', (tester) async {
      final l10n = _l10n('en');
      await _pump(tester, const TraderReportScreen(reportId: 'gone'));
      expect(find.text(l10n.trReportMissingTitle), findsOneWidget);
    });
  });

  // ── light/dark × en/ar × text scale 2.0 ─────────────────────
  for (final locale in ['en', 'ar']) {
    for (final theme in ['light', 'dark']) {
      testWidgets('text scale 2.0, $theme ($locale): list, report (scored + withheld), errors', (tester) async {
        useLargeText(tester);
        final l10n = _l10n(locale);
        final s = _store();
        final scoredId = (await s.repo.save('test-user', _scored())).id;
        final withheldId = (await s.repo.save('test-user', _withheld())).id;

        await _pump(tester, const MyTradesScreen(), locale: locale, theme: theme, height: 812, db: s.db);
        expect(tester.takeException(), isNull);
        expect(Directionality.of(tester.element(find.byType(MyTradesScreen))), locale == 'ar' ? TextDirection.rtl : TextDirection.ltr);
        await _scrollThrough(tester);
        await tester.tap(find.byTooltip(l10n.trHowToExport));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        for (final id in [scoredId, withheldId]) {
          await _pump(tester, TraderReportScreen(reportId: id, fresh: true), locale: locale, theme: theme, height: 812, db: s.db);
          expect(tester.takeException(), isNull);
          await _scrollThrough(tester);
        }

        await _pump(
          tester,
          const MyTradesScreen(),
          locale: locale,
          theme: theme,
          height: 812,
          picker: _FakePicker(upload: ReportUpload(bytes: _html, fileName: 'History.html')),
          analysis: _FakeAnalysis(failure: const TraderReportFailure(TraderFailureKind.busy, retryAfter: Duration(seconds: 30))),
        );
        await tester.tap(find.text(l10n.trNewAnalysis));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        await _tapAnalyse(tester, l10n);
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.text(l10n.trErrBusyTitle), findsOneWidget);
      });
    }
  }

  testWidgets('Arabic report reads Arabic labels', (tester) async {
    final ar = _l10n('ar');
    final s = _store();
    final id = (await s.repo.save('test-user', _scored())).id;
    await _pump(tester, TraderReportScreen(reportId: id), locale: 'ar', db: s.db, height: 6000);
    expect(find.text(ar.trFinalScore), findsOneWidget);
    expect(find.text('المنضبط'), findsWidgets);
    expect(tester.takeException(), isNull);
  });

  test('mock assets are listed in pubspec', () {
    expect(File('pubspec.yaml').readAsStringSync(), contains('assets/mock/'));
  });
}
