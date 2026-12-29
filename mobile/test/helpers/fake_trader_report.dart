import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:trading_app/features/trader_report/data/trader_report_repository.dart';
import 'package:trading_app/features/trader_report/models/trader_report.dart';
import 'package:trading_app/features/trader_report/models/trader_report_failure.dart';

// MOBILE-TRADER-REPORT: أدوات الاختبار بس (ولا شي منها بالتطبيق ولا بالـ assets).

/// تقرير مصطنع بشكل تقرير المحرّك (test/fixtures/trader_report/<name>.json، قيم مخترعة)
Map<String, Object?> traderFixture(String name) => jsonDecode(File('test/fixtures/trader_report/$name.json').readAsStringSync()) as Map<String, Object?>;

/// خادم تحليل بالذاكرة: [report] أو [failure]؛ [gate] بيمسك الجواب لحد ما الاختبار يقرّر
final class FakeTraderAnalysis implements TraderReportRepository {
  FakeTraderAnalysis({this.report, this.failure});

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
