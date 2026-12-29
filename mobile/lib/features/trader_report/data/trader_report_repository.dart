import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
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

/// دايمًا الخادم
final traderReportRepositoryProvider = Provider<TraderReportRepository>((ref) => ApiTraderReportRepository(ref.watch(apiClientProvider)));

/// MOBILE-TRADER-REPORT: بوابة الإصدار. مسار الخادم (`ai/trader-backend`) لسّا مش شغّال،
/// فالكرت مخفي بنسخ release افتراضيًا. لما يصير شغّال: `true` هون (سطر واحد).
const bool kTraderReportEnabledByDefault = false;

/// `--dart-define=TRADER_REPORT_ENABLED=true|false` بيغلب [kTraderReportEnabledByDefault]
const bool kTraderReportFlag = bool.fromEnvironment('TRADER_REPORT_ENABLED', defaultValue: kTraderReportEnabledByDefault);

/// كرت "تحليل صفقاتي" ظاهر: [kTraderReportFlag]، أو نسخة debug
final traderReportEnabledProvider = Provider<bool>((ref) => kTraderReportFlag || ref.watch(debugToolsEnabledProvider));
