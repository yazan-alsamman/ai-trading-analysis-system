import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/debug_tools.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../models/trader_report.dart';
import '../models/trader_report_failure.dart';

// ═══════════════════════════════════════════════════════════
// TraderReportRepository - تحليل تقرير MT5 عالخادم
// ═══════════════════════════════════════════════════════════
//
// `POST /me/trader/evaluate` (multipart، حقل واحد `file`، بلا query). الجواب
// JSON التقرير (gzip، dio بيفكّه لحاله). الخادم ما بيخزّن شي. ولا مرة منسجّل
// الجواب ولا البايتات ولا اسم الملف.

abstract interface class TraderReportRepository {
  /// بيرمي [TraderReportFailure] (كمان لما [cancelToken] ينلغى: `cancelled`).
  /// [onUploaded]: آخر بايت انبعت (الخادم عم يحلّل هلق).
  Future<TraderReport> evaluate(Uint8List bytes, String fileName, CancelToken cancelToken, {void Function()? onUploaded});
}

final class ApiTraderReportRepository implements TraderReportRepository {
  ApiTraderReportRepository(this._client);

  final ApiClient _client;

  static const String path = '/me/trader/evaluate';
  static const String field = 'file';

  /// متل تحليل صورة الشارت (Nginx 150 ث): الإرسال والاستلام لهالطلب بس
  static const Duration sendTimeout = Duration(seconds: 150);
  static const Duration receiveTimeout = Duration(seconds: 150);

  static String contentTypeFor(String fileName) =>
      fileName.toLowerCase().endsWith('.xlsx') ? 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' : 'text/html';

  @override
  Future<TraderReport> evaluate(Uint8List bytes, String fileName, CancelToken cancelToken, {void Function()? onUploaded}) async {
    var uploaded = false;
    try {
      return await _client.multipart<TraderReport>(
        path,
        files: [ApiFile(field: field, bytes: bytes, fileName: fileName, contentType: contentTypeFor(fileName))],
        options: Options(sendTimeout: sendTimeout, receiveTimeout: receiveTimeout),
        cancelToken: cancelToken,
        onSendProgress: (sent, total) {
          if (!uploaded && total > 0 && sent >= total) {
            uploaded = true;
            onUploaded?.call();
          }
        },
        decode: (raw) => TraderReport.fromJson(raw) ?? (throw const ApiException(ApiErrorKind.server, message: 'Trader report response not readable')),
      );
    } on ApiException catch (e) {
      if (cancelToken.isCancelled) throw const TraderReportFailure(TraderFailureKind.cancelled);
      throw traderFailureFrom(e);
    } catch (e) {
      if (cancelToken.isCancelled) throw const TraderReportFailure(TraderFailureKind.cancelled);
      throw traderFailureFrom(e);
    }
  }
}

/// أداة التطوير (debug بس): شو بيرجّع التحليل الوهمي
enum TraderMockMode {
  /// الخادم الحقيقي (الافتراضي)
  off,

  /// تقرير بدرجة
  scored,

  /// درجة محجوبة (`prices_unavailable`)
  withheld,

  /// خطأ (`analysis_failed`)
  error,
}

/// تقرير وهمي من `assets/mock/` (قيم مصطنعة بشكل تقرير المحرّك) بعد تأخير قصير.
/// موجود بس ورا [debugToolsEnabledProvider] ([traderReportRepositoryProvider]).
final class MockTraderReportRepository implements TraderReportRepository {
  MockTraderReportRepository(this.mode, {AssetBundle? bundle, this.delay = const Duration(milliseconds: 1200)}) : _bundle = bundle ?? rootBundle;

  final TraderMockMode mode;
  final AssetBundle _bundle;
  final Duration delay;

  static const String scoredAsset = 'assets/mock/trader_report.json';
  static const String withheldAsset = 'assets/mock/trader_report_withheld.json';

  @override
  Future<TraderReport> evaluate(Uint8List bytes, String fileName, CancelToken cancelToken, {void Function()? onUploaded}) async {
    await Future.any<Object?>([Future<Object?>.delayed(delay ~/ 3), cancelToken.whenCancel]);
    if (cancelToken.isCancelled) throw const TraderReportFailure(TraderFailureKind.cancelled);
    onUploaded?.call();
    await Future.any<Object?>([Future<Object?>.delayed(delay), cancelToken.whenCancel]);
    if (cancelToken.isCancelled) throw const TraderReportFailure(TraderFailureKind.cancelled);
    if (mode == TraderMockMode.error) throw const TraderReportFailure(TraderFailureKind.analysisFailed);
    final text = await _bundle.loadString(mode == TraderMockMode.withheld ? withheldAsset : scoredAsset);
    final report = TraderReport.fromJson(jsonDecode(text));
    if (report == null) throw const TraderReportFailure(TraderFailureKind.generic);
    return report;
  }
}

/// مفتاح التطوير: بنسخ الـ debug بس (release = دايمًا [TraderMockMode.off])
final traderMockModeProvider = StateProvider<TraderMockMode>((ref) => TraderMockMode.off);

/// حقيقي افتراضيًا؛ الوهمي بس لما أدوات التطوير شغّالة والمفتاح مختار
final traderReportRepositoryProvider = Provider<TraderReportRepository>((ref) {
  final mode = ref.watch(debugToolsEnabledProvider) ? ref.watch(traderMockModeProvider) : TraderMockMode.off;
  if (mode != TraderMockMode.off) return MockTraderReportRepository(mode);
  return ApiTraderReportRepository(ref.watch(apiClientProvider));
});

/// MOBILE-TRADER-REPORT: كرت "تحليل صفقاتي" ظاهر؟ `--dart-define=TRADER_REPORT_ENABLED=true`
/// أو نسخة debug. لما يصير مسار الخادم شغّال: بدّل [kTraderReportFlag] لـ `true`
/// (سطر واحد) أو مرّر الـ define بأمر البناء.
const bool kTraderReportFlag = bool.fromEnvironment('TRADER_REPORT_ENABLED');

final traderReportEnabledProvider = Provider<bool>((ref) => kTraderReportFlag || ref.watch(debugToolsEnabledProvider));
