import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../models/headline_check.dart';

/// `ClassifyResult` → domain. اسم النموذج لازم، ونتيجة لكل عنوان بنفس العدد،
/// وكل `label` معروف؛ غير هيك [FormatException] (خطأ خادم). [sent] = العناوين
/// يلي انبعتت (النص بالجواب بيرجع نفسه، بس منعرض يلي بعتناه).
HeadlineCheckResult parseHeadlineCheck(Object? raw, List<String> sent) {
  final json = Json.from(raw);
  final model = json?.string('model')?.trim();
  final results = json?.objects('results');
  if (json == null || model == null || model.isEmpty || results == null || results.length != sent.length) {
    throw const FormatException('Classify response not readable');
  }
  return HeadlineCheckResult(
    model: model,
    verdicts: [
      for (final (i, r) in results.indexed)
        HeadlineVerdict(
          text: sent[i],
          impact: GoldImpact.fromApi(r.string('label')) ?? (throw const FormatException('Unknown label')),
        ),
    ],
  );
}

/// فحص أثر العناوين على الذهب (docs/news-nlp.md). ما في شي بينحفظ (لا بالخادم
/// ولا بالجهاز). الاختبارات: `test/helpers/fake_headline_check.dart`.
abstract interface class HeadlineCheckRepository {
  /// 503 = المصنّف مطفي أو نموذجه مش محمّل ([ApiException.statusCode])
  Future<HeadlineCheckResult> classify(List<String> headlines);
}

//   POST /news/sentiment/classify {texts: [...]}   → ClassifyResult
//   (login؛ 1-32 عنوان، كل واحد 1-1000 حرف؛ كلفة 5 بحد الطلبات؛ 503 = مطفي)
class ApiHeadlineCheckRepository implements HeadlineCheckRepository {
  ApiHeadlineCheckRepository(this._client);

  final ApiClient _client;

  @override
  Future<HeadlineCheckResult> classify(List<String> headlines) {
    if (headlines.isEmpty || headlineInputIssue(headlines) != null) {
      throw ArgumentError.value(headlines.length, 'headlines', 'outside the server limits');
    }
    return _client.post<HeadlineCheckResult>(
      '/news/sentiment/classify',
      body: {'texts': headlines},
      decode: (raw) {
        try {
          return parseHeadlineCheck(raw, headlines);
        } on FormatException {
          throw const ApiException(ApiErrorKind.server, message: 'Classify response not readable');
        }
      },
    );
  }
}

final headlineCheckRepositoryProvider = Provider<HeadlineCheckRepository>(
  (ref) => ApiHeadlineCheckRepository(ref.watch(apiClientProvider)),
);
