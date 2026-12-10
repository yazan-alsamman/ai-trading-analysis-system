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
    required this.body,
    required this.publishedAt,
    required this.symbols,
    required this.commentsCount,
    this.sentiment,
    this.analysed = true,
    this.url,
    this.simulated = false,
  });

  final String id;

  /// اسم المصدر للعرض (`source.name`)
  final String source;
  final String title;
  final String summary;

  /// النص المعروض بصفحة الخبر (فقرات مفصولة بسطر فاضي). الخادم (R6a-news):
  /// = الملخص بس (ما في نص كامل، والتطبيق ما بيألّف نص). المحاكاة: نص جاهز.
  final String body;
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

  /// خبر محاكاة (شارة "Simulated"، بدون "Open original")
  final bool simulated;

  /// "Open original": خبر حقيقي برابط http/https صالح بس، غير هيك null
  Uri? get originalUri => simulated ? null : safeHttpUrl(url);

  NewsArticle withCommentsCount(int count) => NewsArticle(
        id: id,
        source: source,
        title: title,
        summary: summary,
        body: body,
        publishedAt: publishedAt,
        symbols: symbols,
        commentsCount: count < 0 ? 0 : count,
        sentiment: sentiment,
        analysed: analysed,
        url: url,
        simulated: simulated,
      );
}

/// مزاج السوق خلال 24 ساعة - `SentimentAggregate.overall` بالـ backend
@immutable
final class MarketMood {
  const MarketMood({
    required this.positive,
    required this.neutral,
    required this.negative,
    required this.meanScore,
  });

  final int positive;
  final int neutral;
  final int negative;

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

/// كل يلي بيحتاجه قسم News
@immutable
final class NewsFeed {
  const NewsFeed({
    required this.articles,
    required this.mood,
    this.hasMore = false,
    this.nextOffset = 0,
    this.simulated = false,
  });

  final List<NewsArticle> articles;
  final MarketMood mood;

  /// في صفحة كمان ("Show more")
  final bool hasMore;
  final int nextOffset;

  /// أخبار محاكاة (سطر المزاج بيحمل شارة "Simulated")
  final bool simulated;

  NewsFeed copyWith({List<NewsArticle>? articles, bool? hasMore, int? nextOffset}) => NewsFeed(
        articles: articles ?? this.articles,
        mood: mood,
        hasMore: hasMore ?? this.hasMore,
        nextOffset: nextOffset ?? this.nextOffset,
        simulated: simulated,
      );
}
