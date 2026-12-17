import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/data/clock.dart';
import '../../../core/data/network_status.dart';
import '../../../core/database/cache_support.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/headings.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/whole_word_title.dart';
import '../../../l10n/app_localizations.dart';
import '../../comments/models/comment.dart';
import '../../comments/widgets/comments_sheet.dart';
import '../view_models/news_view_models.dart';
import '../widgets/news_card.dart';

/// صفحة الخبر: النص بقراءة مريحة (عرض أقصى، فقرات)، النبرة والأدوات فوق،
/// وزر التعليقات ثابت تحت (بيفتح sheet).
///
/// R6a-news: خبر الخادم = الملخص بس (ما في نص من التطبيق) + "Open original"
/// إذا الرابط http/https صالح؛ بدون شارة مصدر. N1: "Open original" بيفتح
/// قارئنا (ArticleReaderScreen، webview_flutter) بالرابط كما رجع.
/// رمز أداة من الكاتالوج بيفتح شاشة الأداة.
class NewsDetailScreen extends ConsumerWidget {
  const NewsDetailScreen({super.key, required this.articleId});

  final String articleId;

  /// عرض النص الأقصى - سطر مقروء على التابلت
  static const double maxTextWidth = 640;

  void _openOriginal(BuildContext context, WidgetRef ref) {
    // بدون اتصال: الزر بيضل، بس الضغط بيقول ليش (وما بينفتح شي)
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(AppLocalizations.of(context)!.apiErrOffline)));
      return;
    }
    AppHaptics.light();
    // ضغطة مزدوجة = قارئ واحد (isTopmostRoute)
    context.pushNewsReader(articleId);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final gutter = AppSpacing.gutter(context);
    final detail = ref.watch(newsArticleDetailProvider(articleId));
    final article = detail.valueOrNull;
    final now = ref.watch(clockProvider).valueOrNull ?? DateTime.now();

    final Widget body;
    if (article == null) {
      body = detail.isLoading
          ? LoadingRegion(
              child: ListView(
                physics: const NeverScrollableScrollPhysics(),
                padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, 0),
                children: [
                  const Skeleton(width: AppSpacing.huge * 3),
                  const SizedBox(height: AppSpacing.sm),
                  const Skeleton(height: AppSpacing.xxl),
                  const SizedBox(height: AppSpacing.lg),
                  for (var i = 0; i < 6; i++) ...[const Skeleton(), const SizedBox(height: AppSpacing.sm)],
                ],
              ),
            )
          : Center(
              child: switch (detail.error) {
                NoSavedDataException() => EmptyState(
                    icon: Icons.cloud_off_outlined,
                    title: l10n.offlineBannerTitle,
                    message: l10n.newsOfflineNoCache,
                  ),
                final Object _ => ErrorState(
                    message: l10n.newsLoadError,
                    onRetry: () {
                      ref.invalidate(newsViewModelProvider);
                      ref.invalidate(newsArticleDetailProvider(articleId));
                    },
                  ),
                null => EmptyState(icon: Icons.article_outlined, title: l10n.newsNotFound),
              },
            );
    } else {
      final paragraphs = article.summary.split(RegExp(r'\n\s*\n')).where((p) => p.trim().isNotEmpty).toList();
      final original = article.originalUri;
      final tone = newsToneTag(article);
      body = ListView(
        padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
        children: [
          Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: maxTextWidth),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Eyebrow(newsByline(l10n, article, now)),
                  const SizedBox(height: AppSpacing.xs),
                  Semantics(header: true, child: WholeWordTitle(article.title, style: text.displaySmall)),
                  const SizedBox(height: AppSpacing.md),
                  Wrap(
                    spacing: AppSpacing.xs,
                    runSpacing: AppSpacing.xs,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      if (tone != null) tone,
                      for (final symbol in article.symbols)
                        // G2: وسم الذهب → تبويب Home (شاشة الذهب)
                        SymbolTag(symbol, onTap: context.goToGold),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.lg),
                  Divider(height: 1, color: c.hairline),
                  const SizedBox(height: AppSpacing.lg),
                  if (paragraphs.isEmpty) ...[
                    Text(l10n.newsNoSummary, style: text.bodyLarge!.copyWith(color: c.fg2)),
                    const SizedBox(height: AppSpacing.md),
                  ],
                  for (final p in paragraphs) ...[
                    Text(p.trim(), style: text.bodyLarge!.copyWith(height: 1.6)),
                    const SizedBox(height: AppSpacing.md),
                  ],
                  if (original != null) ...[
                    const SizedBox(height: AppSpacing.xs),
                    // تلميح للقارئ الصوتي: بيفتح المقال جوّا التطبيق (عقدة وحدة مع الزر)
                    MergeSemantics(
                      child: Semantics(
                        hint: l10n.newsOpenOriginalHint,
                        child: AppButton.secondary(
                        label: l10n.newsOpenOriginal,
                        icon: Icons.open_in_new_rounded,
                        expand: true,
                          onPressed: () => _openOriginal(context, ref),
                        ),
                      ),
                    ),
                    const SizedBox(height: AppSpacing.md),
                  ],
                  if (article.sentiment != null) ...[
                    const SizedBox(height: AppSpacing.xs),
                    Text(l10n.sentimentNote, style: text.bodySmall),
                  ],
                ],
              ),
            ),
          ),
        ],
      );
    }

    return Scaffold(
      bottomNavigationBar: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (article != null)
            DecoratedBox(
              decoration: BoxDecoration(
                color: c.canvas,
                border: Border(top: BorderSide(color: c.hairline)),
              ),
              child: SafeArea(
                top: false,
                child: Padding(
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.sm, gutter, AppSpacing.sm),
                  child: AppButton.secondary(
                    label: l10n.commentsTitle('${article.commentsCount}'),
                    icon: Icons.mode_comment_outlined,
                    expand: true,
                    onPressed: () =>
                        showCommentsSheet(context, thread: (target: CommentTarget.article, id: article.id)),
                  ),
                ),
              ),
            ),
          // H5c: شريط "غير متصل" واحد بس = تبع الـ shell (هالشاشة جوّا فرع)
        ],
      ),
      body: SafeArea(
        bottom: false,
        child: Column(
          children: [
            PageHeader(title: l10n.communityNews, back: const PageBackButton()),
            Expanded(child: body),
          ],
        ),
      ),
    );
  }
}
