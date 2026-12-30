import 'package:flutter/foundation.dart';

/// حدود `ClassifyRequest` (backend/app/schemas/news.py): حتى 32 عنوان بالطلب،
/// كل عنوان 1-1000 حرف ومش فاضي. كلفة الطلب بحدّ الطلبات: 5 (`EXPENSIVE`).
abstract final class HeadlineLimits {
  static const int maxHeadlines = 32;
  static const int maxLength = 1000;
}

/// أثر العنوان على سعر الذهب (`SentimentLabel`): مش نبرة النص
enum GoldImpact {
  positive,
  negative,
  neutral;

  static GoldImpact? fromApi(String? value) => switch (value) {
        'positive' => positive,
        'negative' => negative,
        'neutral' => neutral,
        _ => null,
      };
}

/// عنوان واحد وتصنيفه. الاحتمالات ما بتنعرض (docs/news-nlp.md: "the product
/// shows the label only, never a confidence percentage").
@immutable
final class HeadlineVerdict {
  const HeadlineVerdict({required this.text, required this.impact});

  final String text;
  final GoldImpact impact;
}

/// جواب `POST /news/sentiment/classify`: اسم النموذج كما رجع + نتيجة لكل عنوان
/// بنفس الترتيب
@immutable
final class HeadlineCheckResult {
  const HeadlineCheckResult({required this.model, required this.verdicts});

  final String model;
  final List<HeadlineVerdict> verdicts;
}

/// العناوين من النص الملصوق: سطر = عنوان، الأسطر الفاضية بتنشال
List<String> splitHeadlines(String input) => [
      for (final line in input.split('\n'))
        if (line.trim() case final t when t.isNotEmpty) t,
    ];

/// مشكلة بالحدود قبل الإرسال (null = تمام)
sealed class HeadlineInputIssue {
  const HeadlineInputIssue();
}

final class TooManyHeadlines extends HeadlineInputIssue {
  const TooManyHeadlines();
}

/// [line] = رقم العنوان (من 1)
final class HeadlineTooLong extends HeadlineInputIssue {
  const HeadlineTooLong(this.line);

  final int line;
}

HeadlineInputIssue? headlineInputIssue(List<String> headlines) {
  if (headlines.length > HeadlineLimits.maxHeadlines) return const TooManyHeadlines();
  for (final (i, h) in headlines.indexed) {
    if (h.length > HeadlineLimits.maxLength) return HeadlineTooLong(i + 1);
  }
  return null;
}
