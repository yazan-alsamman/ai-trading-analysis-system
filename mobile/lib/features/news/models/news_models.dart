import 'package:flutter/material.dart';

import '../../../core/links/external_link_launcher.dart';
import '../../../l10n/app_localizations.dart';

/// تقييم النموذج لنبرة الخبر - نفس `SentimentLabel` بالـ backend.
/// ناتج نموذج، فلونه بنفسجي دايمًا (مش أخضر/أحمر: هدول للاتجاه بس).
enum Sentiment {
  positive,
  neutral,
  negative;

  static Sentiment? fromApi(String? value) => switch (value) {
        'positive' => positive,
        'neutral' => neutral,
        'negative' => negative,
        _ => null,
      };

  String label(AppLocalizations l10n) => switch (this) {
        positive => l10n.sentimentPositive,
        neutral => l10n.sentimentNeutral,
        negative => l10n.sentimentNegative,
      };

  IconData get icon => switch (this) {
        positive => Icons.sentiment_satisfied_alt_outlined,
        neutral => Icons.sentiment_neutral_outlined,
        negative => Icons.sentiment_dissatisfied_outlined,
      };
}

/// خبر واحد (immutable) - حقول `ArticleRead` بالـ backend
@immutable
final class NewsArticle {
  const NewsArticle({
    required this.id,
    required this.source,
    required this.title,
    required this.summary,
    required this.publishedAt,
    required this.symbols,
    required this.commentsCount,
    this.sentiment,
    this.analysed = true,
    this.url,
  });

  final String id;

  /// اسم المصدر للعرض (`source.name`)
  final String source;
  final String title;

  /// الملخص كما رجع (صفحة الخبر بتعرضه بس: ما في نص كامل، والتطبيق ما بيألّف نص)
  final String summary;
  final DateTime publishedAt;

  /// الأدوات المرتبطة (`instruments[].symbol`) - من أدوات المنتج بس
  final List<String> symbols;
  final int commentsCount;

  /// النبرة كما رجعت. null مع [analysed] = false → "Not analysed yet"؛
  /// null مع [analysed] = true → قيمة ما منعرفها (ما منخمّن: ما في شارة)
  final Sentiment? sentiment;

  /// الخادم حلّل الخبر (`sentiment` مش null)
  final bool analysed;

  /// رابط المقال الأصلي كما رجع من الخادم (`url`)
  final String? url;

  /// "Open original" (القارئ): رابط http/https صالح بس، غير هيك null
  Uri? get originalUri => safeHttpUrl(url);

  NewsArticle withCommentsCount(int count) => NewsArticle(
        id: id,
        source: source,
        title: title,
        summary: summary,
        publishedAt: publishedAt,
        symbols: symbols,
        commentsCount: count < 0 ? 0 : count,
        sentiment: sentiment,
        analysed: analysed,
        url: url,
      );
}

/// Y2: نافذة `GET /news/sentiment?window=` (العقد: `1h` / `24h` / `7d`)
enum MoodWindow {
  day('24h'),
  week('7d');

  const MoodWindow(this.api);

  final String api;

  static MoodWindow fromApi(String? value) => value == week.api ? week : day;
}

/// مزاج السوق خلال 24 ساعة - `SentimentAggregate.overall` بالـ backend
@immutable
final class MarketMood {
  const MarketMood({
    required this.positive,
    required this.neutral,
    required this.negative,
    required this.meanScore,
    this.window = MoodWindow.day,
  });

  final int positive;
  final int neutral;
  final int negative;

  /// Y2: نافذة الأعداد (`window` بالجواب): 24 ساعة عادةً، 7 أيام لما الـ 24
  /// ساعة صفر (ويكند بلا أخبار ذهب)
  final MoodWindow window;

  /// -1 (سلبي جدًا) .. 1 (إيجابي جدًا) - null لما ما في أخبار مقيّمة
  final double? meanScore;

  int get scored => positive + neutral + negative;

  /// الميل العام: أبعد من ±0.15 بيعتبر ميل، غير هيك "مختلط"
  Sentiment? get leaning {
    final score = meanScore;
    if (score == null || scored == 0) return null;
    if (score > 0.15) return Sentiment.positive;
    if (score < -0.15) return Sentiment.negative;
    return Sentiment.neutral;
  }
}

/// صفحة أخبار (`Page[ArticleRead]`): [nextOffset] بيحسب العناصر يلي انرمت كمان
@immutable
final class NewsPage {
  const NewsPage({required this.items, required this.hasMore, required this.nextOffset});

  final List<NewsArticle> items;
  final bool hasMore;
  final int nextOffset;
}

/// قائمة قسم News (المزاج لحاله: `newsMoodProvider` - القائمة ما بتستنّاه)
@immutable
final class NewsFeed {
  const NewsFeed({
    required this.articles,
    this.hasMore = false,
    this.nextOffset = 0,
    this.language = 'en',
  });

  final List<NewsArticle> articles;

  /// في صفحة كمان ("Show more")
  final bool hasMore;
  final int nextOffset;

  /// N1: اللغة يلي رجّعها الخادم فعلًا (لغة الواجهة، أو `en` لما صفحتها الأولى
  /// فاضية) - الصفحات الجاية والكاش بنفس اللغة
  final String language;

  NewsFeed copyWith({List<NewsArticle>? articles, bool? hasMore, int? nextOffset}) => NewsFeed(
        articles: articles ?? this.articles,
        hasMore: hasMore ?? this.hasMore,
        nextOffset: nextOffset ?? this.nextOffset,
        language: language,
      );
}

/// مصدر أخبار للفلتر (`SourceRead`): [key] بيروح لـ `GET /news?source=`،
/// و[name] بينعرض كما رجع من الخادم
@immutable
final class NewsSourceOption {
  const NewsSourceOption({required this.key, required this.name});

  final String key;
  final String name;

  @override
  bool operator ==(Object other) => other is NewsSourceOption && other.key == key && other.name == name;

  @override
  int get hashCode => Object.hash(key, name);
}
