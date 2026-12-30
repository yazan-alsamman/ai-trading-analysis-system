// فحص العناوين بالذاكرة (الاختبارات بس). كل عنوان فيه "rise" / "يرتفع" =
// إيجابي، "fall" / "ينخفض" = سلبي، غير هيك محايد. [unavailable] = 503 متل
// المصنّف المطفي. الجواب بيمرق بالـ parser الحقيقي ([parseHeadlineCheck]).

import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/assistant/data/headline_check_repository.dart';
import 'package:trading_app/features/assistant/models/headline_check.dart';

class FakeHeadlineCheck implements HeadlineCheckRepository {
  FakeHeadlineCheck({this.unavailable = false, this.error});

  bool unavailable;
  ApiException? error;
  final calls = <List<String>>[];

  static String _label(String text) {
    final t = text.toLowerCase();
    if (t.contains('rise') || t.contains('يرتفع')) return 'positive';
    if (t.contains('fall') || t.contains('ينخفض')) return 'negative';
    return 'neutral';
  }

  @override
  Future<HeadlineCheckResult> classify(List<String> headlines) async {
    calls.add(headlines);
    if (unavailable) throw const ApiException(ApiErrorKind.server, statusCode: 503, message: 'classifier is off');
    if (error case final e?) throw e;
    return parseHeadlineCheck({
      'model': 'finbert-gold-v1',
      'results': [
        for (final h in headlines)
          {
            'text': h,
            'label': _label(h),
            'probabilities': {'negative': 0.1, 'neutral': 0.2, 'positive': 0.7},
            'score': 0.6
          },
      ],
    }, headlines);
  }
}
