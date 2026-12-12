import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../models/chart_analysis.dart';
import '../models/usage_quota.dart';
import 'chart_analysis_dto.dart';

/// R7b: تحليل صور الشارت - حقيقي دايمًا (ما في `USE_REAL_API` ولا محاكاة).
/// docs/chart-analysis.md §3: `POST /analysis/chart-image` (multipart)،
/// `GET /analysis/chart-image/quota`، `GET /analysis/chart-image/{id}`.
/// الصورة ما بتنحفظ على الجهاز وما في كاش (الخادم بيرجّع نفس الصورة خلال 24
/// ساعة بلا حساب، `cached`). ما منسجّل الصورة ولا النتيجة ولا العنوان الكامل.
abstract interface class ChartAnalysisRepository {
  /// الحصة اليومية (يوم UTC). بيرمي [ChartAnalysisFailure] لما ما بتنقرا.
  Future<UsageQuota> quota();

  /// تحليل [image] بلغة [language] (`ar` / `en`). بيرمي [ChartAnalysisFailure].
  Future<ChartAnalysisResult> analyze(ChartImageUpload image, {required String language});

  /// تحليل سابق من حسابك؛ null = مش موجود (404).
  Future<ChartAnalysisResult?> byId(String id);
}

final class ApiChartAnalysisRepository implements ChartAnalysisRepository {
  ApiChartAnalysisRepository(this._client);

  final ApiClient _client;

  static const String path = '/analysis/chart-image';

  /// Nginx + الخادم بيستنّوا لحد 150 ثانية (TRIAD + نصه، docs §5)
  static const Duration sendTimeout = Duration(seconds: 60);
  static const Duration receiveTimeout = Duration(seconds: 150);

  /// حقول الطلب (openapi `Body_analyse_chart_image_api_v1_analysis_chart_image_post`):
  /// `image` (إجباري) + `language`. `symbol` و`timeframe` تلميحات اختيارية ما
  /// منبعتها (الصورة ممكن تكون لأداة غير سياق المحادثة).
  static Map<String, Object?> formFields({required String language}) => {'language': language == 'ar' ? 'ar' : 'en'};

  @override
  Future<UsageQuota> quota() async {
    try {
      return await _client.get<UsageQuota>(
        '$path/quota',
        decode: (raw) =>
            UsageQuota.fromJson(Json.from(raw)) ??
            (throw const ApiException(ApiErrorKind.server, message: 'Chart quota response not readable')),
      );
    } catch (e) {
      throw chartFailureFrom(e);
    }
  }

  @override
  Future<ChartAnalysisResult> analyze(ChartImageUpload image, {required String language}) async {
    try {
      return await _client.multipart<ChartAnalysisResult>(
        path,
        fields: formFields(language: language),
        files: [
          ApiFile(field: 'image', bytes: image.bytes, fileName: image.fileName, contentType: image.type.mime),
        ],
        options: Options(sendTimeout: sendTimeout, receiveTimeout: receiveTimeout),
        decode: (raw) {
          final result = chartAnalysisFromJson(Json.from(raw));
          if (result == null || !result.isOk) {
            throw const ApiException(ApiErrorKind.server, message: 'Chart analysis response not readable');
          }
          return result;
        },
      );
    } catch (e) {
      throw chartFailureFrom(e);
    }
  }

  @override
  Future<ChartAnalysisResult?> byId(String id) async {
    try {
      return await _client.get<ChartAnalysisResult>(
        '$path/${Uri.encodeComponent(id)}',
        decode: (raw) =>
            chartAnalysisFromJson(Json.from(raw)) ??
            (throw const ApiException(ApiErrorKind.server, message: 'Chart analysis response not readable')),
      );
    } on ApiException catch (e) {
      if (e.kind == ApiErrorKind.notFound) return null;
      throw chartFailureFrom(e);
    }
  }
}

/// العميل نفسه بيحمل جلسة الحساب الحالي (تبديل الحساب = طلبات الحساب الجديد)
final chartAnalysisRepositoryProvider = Provider<ChartAnalysisRepository>(
  (ref) => ApiChartAnalysisRepository(ref.watch(apiClientProvider)),
);

/// النتائج يلي انحلّلت بهالجلسة (بالذاكرة بس، لكل حساب): شاشة النتيجة بتفتح
/// منها بلا طلب، وإلا بتطلب `GET /analysis/chart-image/{id}`.
class ChartResultsStore extends Notifier<Map<String, ChartAnalysisResult>> {
  @override
  Map<String, ChartAnalysisResult> build() {
    ref.watch(cacheOwnerProvider);
    return const {};
  }

  void put(ChartAnalysisResult result) => state = {...state, result.id: result};
}

final chartResultsProvider =
    NotifierProvider<ChartResultsStore, Map<String, ChartAnalysisResult>>(ChartResultsStore.new);

/// نتيجة واحدة لشاشة النتيجة: من الجلسة، وإلا من الخادم. null = مش موجودة.
final chartAnalysisDetailProvider = FutureProvider.autoDispose.family<ChartAnalysisResult?, String>((ref, id) async {
  final known = ref.watch(chartResultsProvider.select((m) => m[id]));
  if (known != null) return known;
  return ref.watch(chartAnalysisRepositoryProvider).byId(id);
});
