import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/clock.dart';
import '../../../core/format/formatters.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../l10n/app_localizations.dart';
import '../models/news_models.dart';

/// شارة النبرة: أيقونة + كلمة بالبنفسجي (ناتج نموذج، مش اتجاه سعر)
class SentimentTag extends StatelessWidget {
  const SentimentTag(this.sentiment, {super.key});

  final Sentiment sentiment;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final label = sentiment.label(l10n);
    return Semantics(
      label: l10n.sentimentLabel(label),
      excludeSemantics: true,
      child: DecoratedBox(
        decoration: BoxDecoration(color: c.forecastSoft, borderRadius: AppRadii.badge),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: AppSpacing.xxs / 2),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(sentiment.icon, size: AppSizes.iconSm - 2, color: c.forecast),
              const SizedBox(width: AppSpacing.xxs),
              Text(label, style: context.textTheme.labelSmall!.copyWith(color: c.forecast)),
            ],
          ),
        ),
      ),
    );
  }
}

/// R6a-news: الخادم لسّا ما حلّل الخبر (`sentiment: null`) - شارة محايدة
/// (مش بنفسجي: ما في ناتج نموذج، وما منخمّن)
class NotAnalysedTag extends StatelessWidget {
  const NotAnalysedTag({super.key});

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    return Semantics(
      label: l10n.sentimentLabel(l10n.sentimentNotAnalysed),
      excludeSemantics: true,
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: c.inset,
          borderRadius: AppRadii.badge,
          border: Border.all(color: c.hairline),
        ),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: AppSpacing.xxs / 2),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.hourglass_empty_rounded, size: AppSizes.iconSm - 2, color: c.fg3),
              const SizedBox(width: AppSpacing.xxs),
              Flexible(
                child: Text(l10n.sentimentNotAnalysed, style: context.textTheme.labelSmall!.copyWith(color: c.fg2)),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// شارة النبرة كما رجعت: معروفة → [SentimentTag]؛ ما انحلّلت → [NotAnalysedTag]؛
/// قيمة ما منعرفها → ولا شي
Widget? newsToneTag(NewsArticle article) => switch (article.sentiment) {
      final Sentiment s => SentimentTag(s),
      null when !article.analysed => const NotAnalysedTag(),
      null => null,
    };

/// نص النبرة للـ semantics (نفس قاعدة [newsToneTag])
String? newsToneLabel(AppLocalizations l10n, NewsArticle article) => switch (article.sentiment) {
      final Sentiment s => l10n.sentimentLabel(s.label(l10n)),
      null when !article.analysed => l10n.sentimentLabel(l10n.sentimentNotAnalysed),
      null => null,
    };

/// رمز أداة صغير. بالبطاقة مش قابل للضغط (البطاقة كلها هي الزر)؛ بصفحة الخبر
/// [onTap] بيفتح شاشة الأداة (أدوات الكاتالوج بس، هدف 48 dp).
class SymbolTag extends StatelessWidget {
  const SymbolTag(this.symbol, {super.key, this.onTap});

  final String symbol;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final tag = _tag(context);
    final onTap = this.onTap;
    if (onTap == null) return tag;
    final l10n = AppLocalizations.of(context)!;
    return Semantics(
      container: true,
      button: true,
      label: symbol,
      hint: l10n.openChartHint,
      excludeSemantics: true,
      onTap: onTap,
      child: InkWell(
        onTap: onTap,
        borderRadius: AppRadii.badge,
        child: ConstrainedBox(
          constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
          child: Align(widthFactor: 1, heightFactor: 1, child: tag),
        ),
      ),
    );
  }

  Widget _tag(BuildContext context) {
    final c = context.colors;
    return DecoratedBox(
      decoration: BoxDecoration(
        color: c.inset,
        borderRadius: AppRadii.badge,
        border: Border.all(color: c.hairline),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: AppSpacing.xxs / 2),
        child: Text(symbol, style: context.type.numSmall.copyWith(color: c.fg2), textDirection: TextDirection.ltr),
      ),
    );
  }
}

/// "ForexLive · 2h ago"
String newsByline(AppLocalizations l10n, NewsArticle article, DateTime now) =>
    '${article.source} · ${relativeTime(l10n, article.publishedAt, now)}';

/// N1: أقصى طول للملخص بالبطاقة قبل الـ layout (سطرين بس بيبيّنوا؛ ملخص خادم
/// طويل جدًا كان بينقاس كلّه بكل بطاقة)
const int kNewsCardSummaryChars = 280;

/// بطاقة خبر بالقائمة: المصدر والوقت، العنوان، الملخص (سطرين)، وتحت
/// النبرة + الأدوات + عدد التعليقات. الضغط بيفتح الخبر كامل.
class NewsCard extends ConsumerWidget {
  const NewsCard({super.key, required this.article, required this.onTap});

  final NewsArticle article;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final text = context.textTheme;
    final l10n = AppLocalizations.of(context)!;
    final now = ref.watch(clockProvider).valueOrNull ?? DateTime.now();

    return AppCard(
      onTap: onTap,
      semanticLabel: [
        article.title,
        newsByline(l10n, article, now),
        if (newsToneLabel(l10n, article) case final tone?) tone,
        l10n.commentsTitle('${article.commentsCount}'),
      ].join(', '),
      child: ExcludeSemantics(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(newsByline(l10n, article, now), style: text.bodySmall),
            const SizedBox(height: AppSpacing.xxs),
            Text(article.title, style: text.titleMedium),
            if (article.summary.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.xxs),
              Text(
                article.summary.length > kNewsCardSummaryChars
                    ? article.summary.characters.take(kNewsCardSummaryChars).string
                    : article.summary,
                style: text.bodyMedium!.copyWith(color: c.fg2),
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
              ),
            ],
            const SizedBox(height: AppSpacing.sm),
            Row(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Expanded(
                  child: Wrap(
                    spacing: AppSpacing.xs,
                    runSpacing: AppSpacing.xs,
                    children: [
                      if (newsToneTag(article) case final tone?) tone,
                      for (final symbol in article.symbols) SymbolTag(symbol),
                    ],
                  ),
                ),
                const SizedBox(width: AppSpacing.sm),
                Icon(Icons.mode_comment_outlined, size: AppSizes.iconSm, color: c.fg3),
                const SizedBox(width: AppSpacing.xxs),
                Text('${article.commentsCount}', style: context.type.numSmall.copyWith(color: c.fg2)),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
