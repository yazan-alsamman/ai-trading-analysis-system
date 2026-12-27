import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/trader_report/data/report_file.dart';
import 'package:trading_app/features/trader_report/models/trader_report.dart';
import 'package:trading_app/features/trader_report/models/trader_report_failure.dart';
import 'package:trading_app/l10n/app_localizations.dart';

// MOBILE-TRADER-REPORT: قراءة التقرير (الشكلين)، القصّ قبل الحفظ، فحص الملف قبل
// الرفع، أخطاء الخادم، وتطابق النصوص (إنجليزي / عربي)

Map<String, Object?> _asset(String name) => jsonDecode(File('assets/mock/$name').readAsStringSync()) as Map<String, Object?>;

Map<String, Object?> scoredJson() => _asset('trader_report.json');
Map<String, Object?> withheldJson() => _asset('trader_report_withheld.json');

/// شكل الخدمة الوهمية (docs/api/ai-service-examples/trader/evaluate-response.json بفرع الـ backend)
Map<String, Object?> fakeServiceJson() => {
      'fake': true,
      'schema_version': 3,
      'account': {
        'currency': 'USD',
        'period': {'from': '2026-01-05', 'to': '2026-03-27'},
        'closed_positions': 64,
      },
      'rule_score': {'status': 'scored', 'value': 66.0, 'confidence': 'full', 'trades': 64},
      'outcome_score': {'status': 'scored', 'value': 61.0},
      'final_score': {
        'status': 'scored',
        'value': 63.5,
        'grade': 'C',
        'band': {'low': 55.0, 'high': 71.0}
      },
      'trader_type': {'status': 'classified', 'label': 'Intraday', 'top_type': null, 'unclear': false},
      'narrative': {'mode': 'template', 'text': 'Fake narrative.', 'lang': 'en'},
    };

void main() {
  group('TraderReport.fromJson', () {
    test('scored mock: scores, type, weak points, what-if, warnings', () {
      final r = TraderReport.fromJson(scoredJson())!;
      final f = r.scores.finalScore!;
      expect(f.isScored, isTrue);
      expect(f.value, 68.8);
      expect(f.grade, 'B');
      expect(f.hasBand, isTrue);
      expect(r.scores.rule!.total, 71.4);
      expect(r.scores.rule!.axes.map((a) => a.id), containsAll(['risk', 'discipline', 'psychology', 'entry_quality', 'performance']));
      expect(r.scores.outcome!.value, 66.2);
      expect(r.closedTrades, 148);
      expect(r.isWithheld, isFalse);
      expect(r.isInsufficientHistory, isFalse);
      expect(r.lowConfidence, isFalse);
      expect(r.traderType!.topType, 'disciplined');
      expect(r.traderType!.unclear, isFalse);
      expect(r.traderType!.probabilities.keys.toSet(), kTraderTypes.toSet());
      expect(r.weakPoints.items.map((w) => w.adviceKey), ['seg_after_loss', 'seg_session', 'model_risk_cv', 'det_grid']);
      expect(r.weakPoints.items[1].segmentValue, 'late');
      expect(r.weakPoints.items.last.skipReason, 'no_balance');
      expect(r.whatIf, hasLength(2));
      expect(r.narrative!.text, isNotEmpty);
      expect(r.narrative!.byModel, isFalse);
      expect(r.warnings.otherSymbols, 6);
      expect(r.warnings.issues.map((i) => i.code), contains('contract_size_disagreement'));
      expect(r.warnings.insufficientEvidence, 2);
      expect(r.input.accountMasked, '****4821');
      expect(r.period.from, DateTime.utc(2026, 3, 2));
      expect(r.period.to, DateTime.utc(2026, 11, 27));
      expect(r.engine.version, startsWith('trader-eval/'));
      expect(r.fake, isFalse);
    });

    test('withheld mock: rule score only, unclear type, low confidence', () {
      final r = TraderReport.fromJson(withheldJson())!;
      expect(r.isWithheld, isTrue);
      expect(r.withheldReason, 'prices_unavailable');
      expect(r.scores.finalScore!.isScored, isFalse);
      expect(r.scores.finalScore!.priceCoverage, 0.42);
      expect(r.scores.rule!.isScored, isTrue);
      expect(r.scores.rule!.axes.firstWhere((a) => a.id == 'entry_quality').score, isNull);
      expect(r.lowConfidence, isTrue);
      expect(r.traderType!.unclear, isTrue);
      expect(r.traderType!.unclearReasons, ['low_probability']);
      expect(r.traderType!.topType, 'aggressive');
      expect(r.weakPoints.items, isEmpty);
      expect(r.whatIf.where((w) => !w.isComputed).single.reason, 'too_few_trades');
      expect(r.isInsufficientHistory, isFalse);
    });

    test('fewer than 10 trades: not scored, insufficient history', () {
      final json = scoredJson();
      final scores = json['scores']! as Map<String, Object?>;
      scores['final_score'] = {'status': 'not_scored', 'value': null, 'reason': 'fewer than 10 closed trades'};
      scores['outcome_score'] = {'status': 'not_scored', 'value': null, 'reason': 'fewer than 10 closed trades'};
      scores['rule_score'] = {'status': 'not_scored', 'reason': 'fewer than 10 closed trades (6)', 'trades': 6, 'total': null};
      json['trader_type'] = {'status': 'insufficient_trades', 'reason': 'fewer than 10 closed trades'};
      json['weak_points'] = {'status': 'not_assessed', 'reason': 'too_few_trades', 'items': <Object?>[]};
      final r = TraderReport.fromJson(json)!;
      expect(r.isInsufficientHistory, isTrue);
      expect(r.isWithheld, isFalse);
      expect(r.closedTrades, 6);
      expect(r.traderType!.isClassified, isFalse);
      expect(r.weakPoints.status, 'not_assessed');
    });

    test('out-of-distribution type is unclear', () {
      final json = scoredJson();
      json['trader_type'] = {
        ...(json['trader_type']! as Map<String, Object?>),
        'label': 'Mixed / unclear profile',
        'unclear': true,
        'unclear_reasons': ['out_of_distribution'],
      };
      final t = TraderReport.fromJson(json)!.traderType!;
      expect(t.unclear, isTrue);
      expect(t.unclearReasons, ['out_of_distribution']);
    });

    test('unknown keys and missing fields are tolerated', () {
      final r = TraderReport.fromJson({
        'scores': {
          'final_score': {'status': 'scored', 'value': 50, 'grade': 'C', 'future_field': 1},
        },
        'trader_type': {
          'status': 'classified',
          'unclear_reasons': ['brand_new_reason'],
          'probabilities': {'novice': 'x'}
        },
        'weak_points': {
          'status': 'assessed',
          'items': [
            {'id': 'x'},
            'not an object'
          ]
        },
        'what_if': [
          {'nonsense': true}
        ],
        'brand_new_section': {'a': 1},
      })!;
      expect(r.scores.finalScore!.value, 50);
      expect(r.scores.rule, isNull);
      expect(r.traderType!.unclearReasons, ['brand_new_reason']);
      expect(r.traderType!.probabilities, isEmpty);
      expect(r.whatIf, isEmpty);
      expect(r.narrative, isNull);
      expect(r.warnings.otherSymbols, 0);
      expect(r.period.from, isNull);
    });

    test('not a report: null', () {
      expect(TraderReport.fromJson(null), isNull);
      expect(TraderReport.fromJson('text'), isNull);
      expect(TraderReport.fromJson(<Object?>[]), isNull);
      expect(TraderReport.fromJson({'unrelated': 1}), isNull);
    });

    test('fake service shape (backend fixture) is readable', () {
      final r = TraderReport.fromJson(fakeServiceJson())!;
      expect(r.fake, isTrue);
      expect(r.scores.finalScore!.value, 63.5);
      expect(r.scores.finalScore!.grade, 'C');
      expect(r.scores.rule!.total, 66.0);
      expect(r.scores.outcome!.value, 61.0);
      expect(r.period.from, DateTime.utc(2026, 1, 5));
      expect(r.closedTrades, 64);
      expect(r.narrative!.text, 'Fake narrative.');
      expect(r.narrative!.byModel, isFalse);
    });
  });

  group('trimReportJson', () {
    test('drops raw data, keeps what the screen shows', () {
      final full = scoredJson();
      final trimmed = trimReportJson(full);
      for (final key in kTrimmedReportKeys) {
        expect(full.containsKey(key), isTrue, reason: 'mock should include $key');
        expect(trimmed.containsKey(key), isFalse, reason: key);
      }
      expect(trimmed.containsKey('other_symbols'), isFalse);
      expect(trimmed['other_symbols_count'], 6);
      expect(jsonEncode(trimmed), isNot(contains('trade_ids')));
      expect(jsonEncode(trimmed).length, lessThan(jsonEncode(full).length));
      // التقرير المقصوص بينقرا متل الأصل
      final a = TraderReport.fromJson(full)!;
      final b = TraderReport.fromJson(trimmed)!;
      expect(b.scores.finalScore!.value, a.scores.finalScore!.value);
      expect(b.weakPoints.items.length, a.weakPoints.items.length);
      expect(b.weakPoints.items.first.evidence!.trades, a.weakPoints.items.first.evidence!.trades);
      expect(b.warnings.otherSymbols, a.warnings.otherSymbols);
      expect(b.whatIf.length, a.whatIf.length);
      expect(b.narrative!.text, a.narrative!.text);
    });
  });

  group('report file checks', () {
    Uint8List bytes(String s) => Uint8List.fromList(utf8.encode(s));

    test('extension', () {
      expect(hasReportExtension('History.html'), isTrue);
      expect(hasReportExtension('History.HTM'), isTrue);
      expect(hasReportExtension('ReportHistory.xlsx'), isTrue);
      expect(hasReportExtension('report.pdf'), isFalse);
      expect(hasReportExtension('report.xls'), isFalse);
      expect(hasReportExtension('html'), isFalse);
    });

    test('html sniff (UTF-8 and UTF-16)', () {
      expect(sniffReport(bytes('<!DOCTYPE html><html>'), 'a.html'), isTrue);
      expect(sniffReport(bytes('  <html><head>'), 'a.htm'), isTrue);
      final utf16 = Uint8List.fromList([
        0xFF,
        0xFE,
        for (final c in '<html>'.codeUnits) ...[c, 0]
      ]);
      expect(sniffReport(utf16, 'a.html'), isTrue);
      expect(sniffReport(bytes('just text'), 'a.html'), isFalse);
      expect(sniffReport(bytes('${' ' * 3000}<html>'), 'a.html'), isFalse);
    });

    test('xlsx sniff: zip header', () {
      expect(sniffReport(Uint8List.fromList([0x50, 0x4B, 3, 4, 0]), 'a.xlsx'), isTrue);
      expect(sniffReport(bytes('<html>'), 'a.xlsx'), isFalse);
    });

    test('checkReportFile', () {
      expect(checkReportFile(bytes('<html>'), 'a.html').fileName, 'a.html');
      expect(() => checkReportFile(bytes('<html>'), 'a.pdf'),
          throwsA(isA<ReportFileException>().having((e) => e.problem, 'problem', ReportFileProblem.wrongType)));
      expect(() => checkReportFile(bytes('hello'), 'a.html'),
          throwsA(isA<ReportFileException>().having((e) => e.problem, 'problem', ReportFileProblem.notReport)));
      expect(() => checkReportFile(Uint8List(kMaxReportBytes + 1), 'a.xlsx'),
          throwsA(isA<ReportFileException>().having((e) => e.problem, 'problem', ReportFileProblem.tooLarge)));
    });

    test('upload toString never shows content', () {
      final upload = ReportUpload(bytes: bytes('<html>secret</html>'), fileName: 'a.html');
      expect(upload.toString(), isNot(contains('secret')));
      expect(upload.contentType, 'text/html');
      expect(ReportUpload(bytes: Uint8List(1), fileName: 'b.XLSX').contentType, contains('spreadsheetml'));
    });
  });

  group('traderFailureFrom', () {
    TraderFailureKind kindOf(int status, [String? code]) => traderFailureFrom(ApiException(ApiErrorKind.server, statusCode: status, code: code)).kind;

    test('codes', () {
      expect(kindOf(503, 'not_configured'), TraderFailureKind.notConfigured);
      expect(kindOf(400, 'invalid_request'), TraderFailureKind.invalidRequest);
      expect(kindOf(413, 'file_too_large'), TraderFailureKind.fileTooLarge);
      expect(kindOf(422, 'unsupported_file'), TraderFailureKind.unsupportedFile);
      expect(kindOf(429, 'busy'), TraderFailureKind.busy);
      expect(kindOf(503, 'analysis_timeout'), TraderFailureKind.analysisTimeout);
      expect(kindOf(502, 'analysis_failed'), TraderFailureKind.analysisFailed);
      expect(kindOf(503, 'trader_unavailable'), TraderFailureKind.traderUnavailable);
    });

    test('status without a code', () {
      expect(kindOf(401), TraderFailureKind.unauthorized);
      expect(kindOf(403), TraderFailureKind.forbidden);
      expect(kindOf(413), TraderFailureKind.fileTooLarge);
      expect(kindOf(429), TraderFailureKind.busy);
      expect(kindOf(500), TraderFailureKind.generic);
    });

    test('network, timeout, retry-after', () {
      expect(traderFailureFrom(const ApiException(ApiErrorKind.network)).kind, TraderFailureKind.offline);
      expect(traderFailureFrom(const ApiException(ApiErrorKind.timeout)).kind, TraderFailureKind.timeout);
      final busy = traderFailureFrom(const ApiException(ApiErrorKind.rateLimited, statusCode: 429, code: 'busy', retryAfter: Duration(seconds: 20)));
      expect(busy.retryAfter, const Duration(seconds: 20));
      expect(busy.canRetry, isTrue);
      expect(traderFailureFrom(DioException(requestOptions: RequestOptions())).kind, isNot(TraderFailureKind.offline));
    });

    test('which failures offer retry or another file', () {
      expect(const TraderReportFailure(TraderFailureKind.unsupportedFile).needsAnotherFile, isTrue);
      expect(const TraderReportFailure(TraderFailureKind.unsupportedFile).canRetry, isFalse);
      expect(const TraderReportFailure(TraderFailureKind.notConfigured).canRetry, isFalse);
      expect(const TraderReportFailure(TraderFailureKind.offline).canRetry, isTrue);
    });
  });

  group('l10n', () {
    test('every English key has an Arabic twin and back', () {
      final en = AppLocalizations.keysFor('en');
      final ar = AppLocalizations.keysFor('ar');
      final tr = en.where((k) => k.startsWith('tr')).toSet();
      expect(tr.length, greaterThan(200));
      expect(tr.difference(ar), isEmpty);
      expect(ar.where((k) => k.startsWith('tr')).toSet().difference(en), isEmpty);
    });

    test('placeholders match between languages', () {
      final en = AppLocalizations(const Locale('en'));
      final ar = AppLocalizations(const Locale('ar'));
      final placeholder = RegExp(r'\{(\w+)\}');
      for (final key in AppLocalizations.keysFor('en').where((k) => k.startsWith('tr'))) {
        Set<String> names(AppLocalizations l) => {for (final m in placeholder.allMatches(l.engineText(key)!)) m.group(1)!};
        expect(names(ar), names(en), reason: key);
      }
    });

    test('engine labels cover every type, issue and advice key', () {
      final ar = AppLocalizations(const Locale('ar'));
      for (final t in kTraderTypes) {
        expect(ar.engineText('tr.type.$t'), isNotNull, reason: t);
      }
      expect(ar.engineText('tr.type.disciplined'), 'المنضبط');
      for (final key in ['seg_after_loss', 'seg_session', 'det_grid', 'whatif_fixed_1pct_risk', 'whatif_no_trade_30min_after_loss']) {
        expect(ar.engineText('tr.label.$key'), isNotNull, reason: key);
        expect(ar.engineText('tr.advice.$key'), isNotNull, reason: key);
      }
      expect(ar.engineText('tr.featureLabel.risk_cv'), isNotNull);
      expect(ar.engineText('tr.issue.contract_size_disagreement'), isNotNull);
      expect(ar.engineText('tr.type.unknown_type'), isNull);
      expect(ar.engineText('tr.session.late', const {'x': 'y'}), isNotNull);
    });

    test('spec wording', () {
      final ar = AppLocalizations(const Locale('ar'));
      expect(ar.trTitle, 'تحليل صفقاتي');
      expect(ar.trListTitle, 'صفقاتي');
      expect(ar.trNewAnalysis, 'تحليل تقرير جديد');
      expect(ar.trWithheld, 'محجوبة');
      expect(ar.trUnclear, 'غير واضح');
      expect(ar.trStepUploading, 'جارٍ الرفع…');
      expect(ar.trStepAnalysing, 'جارٍ التحليل، قد يستغرق حتى دقيقة');
      expect(ar.trConfirmGoldOnly('XAUUSD'), contains('XAUUSD'));
    });
  });
}
